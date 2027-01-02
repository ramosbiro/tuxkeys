"""The keyboard follows the finger, like on a phone, on KDE Plasma with Wayland: a text field that is touched shows it, leaving the
field hides it, and a program that opens with the cursor already in a field shows nothing.

KWin knows all of this. It tells when a text field is in use and if the last thing used was a touch screen, as long as it has an
input method. Ours is a program that does nothing: nobody reads what is typed, and the touches stay in KWin. A field that got no
keyboard is given back right away (`rest`), so the next touch on it is told again."""
import os
import subprocess
import tempfile
import time

from gi.repository import Gio, GLib

from .lift import possible

WHERE, FACE = ("org.kde.KWin", "/VirtualKeyboard"), "org.kde.kwin.VirtualKeyboard"
TOUCH = 1                             # the mode of KWin that shows a keyboard for fingers and pens, not for the mouse
OTHERS = ("plasma.keyboard", "maliit")  # keyboards like this one. Input methods that write (fcitx, ibus) are left alone
NEW, BACK = 1.3, .12                  # seconds in which a window that opens, or comes to the front, moves the cursor by itself
TERMINALS = ("konsole", "yakuake", "terminal", "ptyxis", "console", "alacritty", "kitty", "foot", "xterm", "wezterm", "ghostty", "terminator", "tilix", "rio")
NAME = "tuxkeys-fields"
ENTRY = "[Desktop Entry]\nType=Application\nName=TuxKeys\nNoDisplay=true\nExec=true\nX-KDE-Wayland-VirtualKeyboard=true\n"
SCRIPT = """
var ours = %d, born = {};
workspace.windowAdded.connect(function (w) { born[String(w.internalId)] = Date.now(); });
workspace.windowRemoved.connect(function (w) { delete born[String(w.internalId)]; });
workspace.windowActivated.connect(function (w) {
    if (w && w.pid !== ours)
        callDBus("%s", "%s", "org.gtk.Actions", "Activate", "front", [(Date.now() - (born[String(w.internalId)] || 0) < 1500 ? "new " : "old ") + w.resourceClass], {});
});
"""


class Fields:
    def __init__(self, app, config):
        self.app, self.config, self.on, self._signal = app, config, False, None
        self.terminal = False       # the window in use is one, and there Enter does not end the writing
        self._front = (0, BACK)     # when a window came to the front, and for how long it may move the cursor
        self.path = os.path.join(os.path.dirname(config.path), "input.desktop")

    # ---- KWin --------------------------------------------------------------

    @staticmethod
    def _call(where, interface, method, arguments=None):
        try:
            return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.kde.KWin", where, interface, method, arguments, None, Gio.DBusCallFlags.NO_AUTO_START, 1000).unpack()
        except GLib.Error:
            return None

    def _get(self, name):
        return (self._call(WHERE[1], "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (FACE, name))) or (None,))[0]

    def _set(self, name, kind, value):
        self._call(WHERE[1], "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (FACE, name, GLib.Variant(kind, value))))

    @staticmethod
    def _config(program, *words):
        try:
            return subprocess.run([program, "--file", "kwinrc", "--group", "Wayland", "--key", "InputMethod", *words], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return None

    # ---- on and off ----------------------------------------------------------

    def start(self):
        """True when KWin takes care of the fields."""
        if self.on or not possible():
            return self.on
        now = self._config("kreadconfig6")
        if now is None or now and now != self.path and not any(name in now for name in OTHERS):
            return False
        if self._call(WHERE[1], FACE, "willShowOnActive") is None:
            return False
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path, "w", encoding="utf-8") as file:
                file.write(ENTRY)
        except OSError:
            return False
        if now != self.path:
            self.config.change(input_method=now)
            self._config("kwriteconfig6", "--notify", self.path)
        mode = self._get("mode")
        if mode is None:                       # before Plasma 6.8
            if not self._get("enabled"):
                self._set("enabled", "b", True)
        elif mode != TOUCH:
            self._set("mode", "i", TOUCH)
        self._signal = Gio.bus_get_sync(Gio.BusType.SESSION).signal_subscribe("org.kde.KWin", FACE, "activeChanged", WHERE[1], None, Gio.DBusSignalFlags.NONE, self._changed)
        self._load()
        self.on = True
        return True

    def stop(self):
        if not self.on:
            return
        self.on = False
        Gio.bus_get_sync(Gio.BusType.SESSION).signal_unsubscribe(self._signal)
        self._unload()
        if self._config("kreadconfig6") == self.path:
            self._config("kwriteconfig6", "--notify", *([self.config["input_method"]] if self.config["input_method"] else ["--delete", ""]))

    def _unload(self):
        self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (NAME,)))

    def _load(self):
        self._unload()
        for _again in range(20):  # KWin lets go of it a moment later
            if not (self._call("/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded", GLib.Variant("(s)", (NAME,))) or (False,))[0]:
                break
            time.sleep(.02)
        name = self.app.get_application_id()
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as file:
            file.write(SCRIPT % (os.getpid(), name, "/" + name.replace(".", "/")))
        self._call("/Scripting", "org.kde.kwin.Scripting", "loadScript", GLib.Variant("(ss)", (file.name, NAME)))
        self._call("/Scripting", "org.kde.kwin.Scripting", "start")
        self.app.later(3000, lambda: os.path.exists(file.name) and os.unlink(file.name))

    # ---- what happens --------------------------------------------------------

    def front(self, news):
        kind, _space, program = news.partition(" ")
        self._front = (time.monotonic(), NEW if kind == "new" else BACK)
        self.terminal = program.lower().rpartition(".")[2].removesuffix("-terminal") in TERMINALS or program.lower().endswith("terminal")

    @property
    def by_itself(self):
        """A window has just opened or come to the front: the cursor went to the field without anybody touching it."""
        when, long = self._front
        return time.monotonic() - when < long

    @property
    def knows(self):
        """The program in use tells KWin about its fields. Old ones, and the ones of X11, do not."""
        return self.on and bool(self._get("activeClientSupportsTextInput"))

    def rest(self):
        """The field gets no keyboard for now. The program does not notice."""
        if self.on and self._get("active"):
            self._set("active", "b", False)

    def _changed(self, *_signal):
        active, alone = self._get("active"), self.by_itself
        if not active:
            self.app.field_left()
        elif self._call(WHERE[1], FACE, "willShowOnActive") == (True,) and not alone:
            self.app.later(40, self._touched)  # the news about the window may come a little after the ones about its field
        else:
            self.app.field_kept()
            if not self.app.window.get_visible():
                self.rest()

    def _touched(self):
        if not self._get("active"):
            return
        if self.by_itself and not self.app.window.get_visible():
            self.rest()
        else:
            self.app.field_touched()
