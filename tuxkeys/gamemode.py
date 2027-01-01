"""TuxKeys in the game mode of Steam (gamescope): the keyboard button of Steam opens TuxKeys above the game.

How it fits together:
  - `tuxkeys gamemode` is a small user service. On the desktop it only waits; when a gamescope session is open it
    starts the keyboard on that display, and when that ends it gives the gamepad back (see `restore`).
  - Steam is reached through its debugging port (steamui.py). A hook in its keyboard manager sends us "button",
    "field" and "close" instead of opening its own keyboard. Without a sign of life from us for 6 seconds, or with
    "Steam keyboard" chosen in the settings, Steam goes on with its own. Its side menus always keep its own.
  - While the keyboard is open, InputPlumber hands the gamepad to us (InterceptMode 2) and gives it back after.
    The mode it had before is written down, so `restore` puts back the right one even after a crash.
  - The window covers the screen, transparent, with the keyboard drawn at the bottom: gamescope places a small
    overlay window badly.
Nothing here runs on the desktop, and nothing turns on the debugging port of Steam.
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

STATE = os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"), "tuxkeys", "intercept.json")
SERVICE = "tuxkeys-gamemode.service"
PLUMBER, DEVICE = "org.shadowblip.InputPlumber", "org.shadowblip.Input.CompositeDevice"
GLOW = (.24, .68, .96)

# Steam side. @ON@ is true when TuxKeys is the chosen keyboard. It answers with the requests since the last call.
HOOK = r'''(()=>{
 const w=SteamUIStore.WindowStore.GamepadUIMainWindowInstance,k=w&&w.m_VirtualKeyboardManager; if(!k) return new Promise(r=>setTimeout(()=>r([]),2000));
 const p=Object.getPrototypeOf(k);
 if(!p.__tuxkeys){
  const t=window.__tuxkeys=window.__tuxkeys||{fila:[],ligado:false,vivo:0}; p.__tuxkeys=true;
  t.manda=e=>{t.fila.push(e); if(t.acorda) t.acorda()};
  const o=p.SetVirtualKeyboardShownInternal, s=p.ShowVirtualKeyboard;
  p.ShowVirtualKeyboard=function(...a){t.campo=true; try{return s.apply(this,a)} finally{t.campo=false}};
  p.SetVirtualKeyboardShownInternal=function(v){
   const i=this.m_Instance, menu=!!(i&&i.m_MenuStore&&i.m_MenuStore.IsAnySideMenuVisible&&i.m_MenuStore.IsAnySideMenuVisible());
   if(!t.ligado||Date.now()-t.vivo>6000||this.BUseVRKeyboard()||menu||this.m_bIsInlineVirtualKeyboardOpen.Value) return o.call(this,v);
   if(v){ clearTimeout(t.hf); if(this.m_KeyboardOwners.size==0) return o.call(this,v); t.manda(t.campo?'field':'button'); setTimeout(()=>{try{SteamClient.Input.ModalKeyboardDismissed()}catch(e){}},150); }
   else { o.call(this,v); clearTimeout(t.hf); t.hf=setTimeout(()=>t.manda('close'),150); }
  };
  const pw=Object.getPrototypeOf(w), nav=pw.NavigateWithoutChangingFocus;
  pw.NavigateWithoutChangingFocus=function(c,...a){
   if(t.ligado&&Date.now()-t.vivo<=6000&&typeof c=='string'&&c==='/keyboard'){ clearTimeout(t.hf); t.manda('button'); setTimeout(()=>{try{SteamClient.Input.ModalKeyboardDismissed()}catch(e){}},150); return; }
   return nav.call(this,c,...a);
  };
 }
 const t=window.__tuxkeys; t.ligado=@ON@; t.vivo=Date.now();
 return new Promise(r=>{const f=()=>{clearTimeout(h);t.acorda=null;t.vivo=Date.now();r(t.fila.splice(0))}; const h=setTimeout(f,2500); if(t.fila.length) f(); else t.acorda=f;});
})()'''
UNHOOK = "(()=>{if(window.__tuxkeys)window.__tuxkeys.ligado=false;return 1})()"

# InputPlumber events -> what they do. Directions move the mark; A types the marked key (held: accents).
KEYS_OF = {"ui_action": "BACKSPACE", "ui_context": "SPACE", "ui_r2": "ENTER", "ui_l1": "LEFT", "ui_r1": "RIGHT", "ui_l3": "CAPSLOCK", "ui_menu": "ENTER"}
REPEATED = ("BACKSPACE", "LEFT", "RIGHT", "SPACE")
DIRECTIONS = {"ui_left": (-1, 0), "ui_right": (1, 0), "ui_up": (0, -1), "ui_down": (0, 1)}
CLOSERS = ("ui_guide", "ui_quick", "ui_osk")


# ---- where the mark goes (no GTK: tested alone) --------------------------------------------------

def _centre(hit):
    return hit[0] + hit[2] / 2, hit[1] + hit[3] / 2


def marked(keys, mark):
    """The key under the mark: the same name nearest to where it was (sizes change), or G at the start."""
    keys = [hit for hit in keys if hit[4].name]
    if not keys:
        return None
    if mark:
        name, x, y = mark
        same = [hit for hit in keys if hit[4].name == name] or keys
        return min(same, key=lambda hit: abs(_centre(hit)[0] - x) + abs(_centre(hit)[1] - y))
    return next((hit for hit in keys if hit[4].name == "G"), keys[len(keys) // 2])


def step(keys, current, direction):
    """The next key in a direction: sideways it goes round the row; up and down it takes the nearest key of the next row."""
    keys = [hit for hit in keys if hit[4].name]
    dx, dy = DIRECTIONS[direction]
    cx, cy = _centre(current)
    if dx:
        row = sorted((hit for hit in keys if abs(_centre(hit)[1] - cy) < min(hit[3], current[3]) / 2), key=lambda hit: hit[0])
        index = next((i for i, hit in enumerate(row) if hit is current), 0)
        return row[(index + dx) % len(row)] if row else current
    others = [hit for hit in keys if (_centre(hit)[1] - cy) * dy > min(hit[3], current[3]) / 2] or [hit for hit in keys if hit is not current]
    if not others:
        return current
    target = min(hit[1] * dy for hit in others)
    row = [hit for hit in others if abs(hit[1] * dy - target) < 3]
    return min(row, key=lambda hit: max(hit[0] - cx, cx - hit[0] - hit[2], 0) * 10 + abs(_centre(hit)[0] - cx) / 100)


# ---- the gamepad, through InputPlumber -----------------------------------------------------------

def _devices(bus):
    from gi.repository import Gio, GLib
    import xml.etree.ElementTree as tree
    try:
        xml = bus.call_sync(PLUMBER, "/org/shadowblip/InputPlumber", "org.freedesktop.DBus.Introspectable", "Introspect", None, None, Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
    except GLib.Error:
        return []
    return ["/org/shadowblip/InputPlumber/" + node.get("name") for node in tree.fromstring(xml).findall("node") if node.get("name", "").startswith("CompositeDevice")]


def _mode(bus, path, value=None):
    from gi.repository import Gio, GLib
    if value is None:
        return bus.call_sync(PLUMBER, path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (DEVICE, "InterceptMode")), None, Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
    bus.call_sync(PLUMBER, path, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (DEVICE, "InterceptMode", GLib.Variant("u", value))), None, Gio.DBusCallFlags.NONE, 1500, None)


def restore():
    """Gives the gamepad back with the mode each device had before TuxKeys took it. Safe to call any time."""
    try:
        with open(STATE, encoding="utf-8") as file:
            before = json.load(file)
    except (OSError, ValueError):
        return 0
    try:
        from gi.repository import Gio
        bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        for path, value in before.items():
            if _mode(bus, path) == 2 and value != 2:
                _mode(bus, path, value)
    except Exception as error:  # noqa: BLE001 -- a service stopping must not fail
        print("gamepad not given back:", error, file=sys.stderr)
        return 1
    os.remove(STATE)
    return 0


class Gamepad:
    """Typing with the gamepad, as on the keyboard of Steam, while the keyboard is open. The game does not see it meanwhile."""

    def __init__(self, window):
        from gi.repository import Gio
        self.window, self.mark, self.repeats, self.down, self.before = window, None, {}, set(), {}
        self.bus = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        self.bus.signal_subscribe(PLUMBER, "org.shadowblip.Input.DBusDevice", "InputEvent", None, None, Gio.DBusSignalFlags.NONE, lambda *a: self.event(*a[5].unpack()))
        window.over = self.draw
        window.connect("show", lambda *_a: self.take())
        window.connect("hide", lambda *_a: self.give_back())

    def take(self):
        from gi.repository import GLib
        self.mark = None
        for path in _devices(self.bus):
            try:
                mode = _mode(self.bus, path)
                if mode != 2:
                    self.before[path] = mode
                _mode(self.bus, path, 2)
            except GLib.Error as error:
                print("gamepad not taken:", error.message, file=sys.stderr)
        if self.before:
            os.makedirs(os.path.dirname(STATE), exist_ok=True)
            with open(STATE + ".new", "w", encoding="utf-8") as file:
                json.dump(self.before, file)
            os.replace(STATE + ".new", STATE)

    def give_back(self):
        for name in list(self.repeats):
            self._stop(name)
        for name in list(self.down):
            self.window._up("pad:" + name)
        self.down.clear()
        if self.before:
            restore()
            self.before = {}

    def _keys(self):
        return self.window.keys

    def _set(self, hit):
        self.mark = (hit[4].name, *_centre(hit))
        self.window.area.queue_draw()

    def move(self, direction):
        current = marked(self._keys(), self.mark)
        if current:
            self._set(step(self._keys(), current, direction))

    def _stop(self, name):
        from gi.repository import GLib
        source = self.repeats.pop(name, None)
        if source:
            GLib.source_remove(source)

    def _repeat(self, name, action, first=420):
        from gi.repository import GLib
        self._stop(name)

        def again():
            action()
            self.repeats[name] = GLib.timeout_add(85, again)
            return False
        self.repeats[name] = GLib.timeout_add(first, again)

    def type(self, name):
        from .keycodes import KEYS
        device = self.window.board.device
        device.press(KEYS[name])
        device.release(KEYS[name])

    def event(self, name, value):
        if not self.window.get_visible():
            return
        pressed = value >= .5
        if pressed == (name in self.down):
            return
        (self.down.add if pressed else self.down.discard)(name)
        if name in DIRECTIONS:
            if pressed:
                self.move(name)
                self._repeat(name, lambda: self.move(name))
            else:
                self._stop(name)
        elif name == "ui_accept":
            if pressed:
                hit = marked(self._keys(), self.mark)
                if hit:
                    self._set(hit)
                    self.window._down(*_centre(hit), "pad:" + name)
            else:
                self.window._up("pad:" + name)
        elif name == "ui_back":
            if not pressed:  # on release: the game never sees the B
                self.window.hide()
        elif name == "ui_l2":
            (self.window.board.press("LEFTSHIFT", "pad:l2") if pressed else self.window.board.release("pad:l2"))
            self.window.area.queue_draw()
        elif name in KEYS_OF:
            key = KEYS_OF[name]
            if pressed:
                self.type(key)
                if key in REPEATED:
                    self._repeat(name, lambda: self.type(key))
            else:
                self._stop(name)
        elif name in CLOSERS and pressed:
            self.window.hide()

    def draw(self, cr):
        hit = marked(self._keys(), self.mark)
        if not hit:
            return
        x, y = hit[0] + self.window._origin[0], hit[1] + self.window._origin[1]
        width, height = hit[2], hit[3]
        radius, inset = min(width, height) * .2, 4
        cr.new_sub_path()
        for cx, cy, angle in ((x + width - radius - inset, y + radius + inset, -1.5708), (x + width - radius - inset, y + height - radius - inset, 0),
                              (x + radius + inset, y + height - radius - inset, 1.5708), (x + radius + inset, y + radius + inset, 3.1416)):
            cr.arc(cx, cy, radius, angle, angle + 1.5708)
        cr.close_path()
        cr.set_source_rgba(*GLOW, .35)
        cr.fill_preserve()
        cr.set_source_rgba(.45, .82, 1, 1)
        cr.set_line_width(5)
        cr.stroke()


# ---- the service ---------------------------------------------------------------------------------

def gamescope_display():
    """The X display of an open gamescope session (the one with GAMESCOPE_FOCUSED_APP), or None."""
    running = subprocess.run(["pgrep", "-x", "gamescope|gamescope-wl"], capture_output=True).returncode == 0
    if not running or not shutil.which("xprop"):
        return None
    for display in (":0", ":1", ":2"):
        found = subprocess.run(["xprop", "-root", "GAMESCOPE_FOCUSED_APP"], env={**os.environ, "DISPLAY": display}, capture_output=True, text=True)
        if "=" in found.stdout:
            return display
    return None


def gamescope_layout():
    """gamescope reads XKB_DEFAULT_LAYOUT when it starts: the keys drawn must be the same."""
    for pid in os.listdir("/proc"):
        try:
            if pid.isdigit() and open(f"/proc/{pid}/comm").read().strip() in ("gamescope", "gamescope-wl"):
                for value in open(f"/proc/{pid}/environ", "rb").read().split(b"\0"):
                    if value.startswith(b"XKB_DEFAULT_LAYOUT="):
                        return value.split(b"=", 1)[1].decode().split(",")[0] or None
        except OSError:
            continue
    return None


def _clean_environment(display):
    env = {key: value for key, value in os.environ.items() if key not in ("LD_PRELOAD", "WAYLAND_DISPLAY")}
    env.update(DISPLAY=display, GDK_BACKEND="x11")
    return env


def supervise():
    """`tuxkeys gamemode`: waits for a gamescope session and keeps the keyboard there while it lasts."""
    while True:
        display = gamescope_display()
        if display:
            subprocess.run([sys.executable, "-m", "tuxkeys", "gamemode-run"], env=_clean_environment(display), cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            restore()
        time.sleep(5)


def chosen(config):
    return config.get("game_keyboard", "tuxkeys") != "steam"


def run():
    """The keyboard inside the gamescope session (started by `supervise`, already with DISPLAY and GDK_BACKEND set)."""
    from gi.repository import Gio, GLib
    from .app import App
    from . import steamui

    class GameMode(App):
        covers_screen = True
        opened_at = 0

        def set_tray(self, active, remember=True):
            if remember:  # there is no notification area here; it is for the desktop
                self.config.change(tray=active)
                self._wait_from_login(active or self.auto_show)

        def set_auto_show(self, active, remember=True):
            if remember:  # only when the person changes it; here it never opens by itself
                super().set_auto_show(active)

        def _field_focused(self, field, text):
            self.logins.moved(field, text)

        def do_startup(self):
            App.do_startup(self)
            self.window.connect("realize", self._layer)
            if self.window.get_realized():
                self._layer()
            self._watch = Gio.File.new_for_path(self.config.path).monitor(Gio.FileMonitorFlags.WATCH_MOVES, None)
            self._watch.connect("changed", self._changed)
            self._waiting = 0
            self.pad = Gamepad(self.window)
            threading.Thread(target=self._steam, daemon=True).start()

        def _layer(self, *_a):
            """Above the game: the finger goes to the keyboard and the typing goes on to the game."""
            xid = self.window.get_window().get_xid()
            for name, value in (("STEAM_OVERLAY", "1"), ("STEAM_INPUT_FOCUS", "2"), ("_NET_WM_WINDOW_OPACITY", "0xffffffff")):
                subprocess.run(["xprop", "-id", str(xid), "-f", name, "32c", "-set", name, value], capture_output=True)

        def _changed(self, *_a):
            """The settings window may run apart (from the shortcut in Steam): its changes are followed here."""
            if self._waiting:
                return

            def read():
                self._waiting = 0
                try:
                    with open(self.config.path, encoding="utf-8") as file:
                        fresh = json.load(file)
                    if any(fresh.get(key) != self.config.get(key) for key in fresh if key in self.config):
                        self.config.load(fresh)
                        self.window.place()
                        self.window.restyle()
                except (OSError, ValueError):
                    pass
                return False
            self._waiting = GLib.timeout_add(400, read)

        def asked(self, request):
            visible, now = self.window.get_visible(), time.monotonic()
            if request == "close":
                if visible and now - self.opened_at > .6:
                    self.window.hide()
            elif visible and request == "button":
                if now - self.opened_at > .4:
                    self.window.hide()
            elif not visible:
                self.opened_at = now
                self.show()
            return False

        def _steam(self):
            while True:
                try:
                    for request in steamui.evaluate(HOOK.replace("@ON@", "true" if chosen(self.config) else "false")) or []:
                        GLib.idle_add(self.asked, request)
                except Exception:  # noqa: BLE001 -- Steam restarting, the port closed: try again soon
                    time.sleep(3)

        def do_shutdown(self):
            self.pad.give_back()
            try:
                steamui.evaluate(UNHOOK, timeout=3)
            except Exception:  # noqa: BLE001
                pass
            App.do_shutdown(self)

    return GameMode(gamescope_layout(), unique=False).run([sys.argv[0], "--background"])


def settings():
    """`tuxkeys settings` inside gamescope (the shortcut in Steam): only the settings, full screen and large."""
    from .app import App

    class Settings(App):
        def set_tray(self, active, remember=True):
            if remember:  # there is no notification area here; it is for the desktop
                self.config.change(tray=active)
                self._wait_from_login(active or self.auto_show)

        def set_auto_show(self, active, remember=True):
            if remember:
                super().set_auto_show(active)

        def do_command_line(self, _line):
            self.open_settings("keys")
            self.settings.connect("destroy", lambda _w: self.quit())
            self.settings.fullscreen()
            return 0

    return Settings(unique=False).run([sys.argv[0]])


def install_service(command):
    """Puts the game mode service in place for this user, once, where there is a gamescope session to serve."""
    if not (shutil.which("gamescope") or os.path.exists("/usr/share/gamescope-session-plus") or shutil.which("gamescope-session")) or not shutil.which("systemctl"):
        return False
    folder = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "systemd", "user")
    unit = ("[Unit]\nDescription=TuxKeys in the game mode of Steam (the keyboard button opens TuxKeys)\n\n"
            f"[Service]\nExecStart={command} gamemode\nExecStopPost={command} gamemode-restore\nRestart=always\nRestartSec=5\n\n"
            "[Install]\nWantedBy=default.target\n")
    path = os.path.join(folder, SERVICE)
    try:
        with open(path, encoding="utf-8") as file:
            if file.read() == unit:
                return True
    except OSError:
        pass
    os.makedirs(folder, exist_ok=True)
    with open(path + ".new", "w", encoding="utf-8") as file:
        file.write(unit)
    os.replace(path + ".new", path)
    subprocess.run(["systemctl", "--user", "daemon-reload"], capture_output=True)
    subprocess.run(["systemctl", "--user", "enable", "--now", SERVICE], capture_output=True)
    subprocess.run(["systemctl", "--user", "restart", SERVICE], capture_output=True)
    return True
