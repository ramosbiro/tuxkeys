"""Games beside the keyboard instead of under it: the window in use leaves full screen and fills what is left.

No protocol lets a program resize the window of another, so each desktop is asked in its own way. Games that
only know full screen at a fixed size may refuse; for those there is "always on top".
"""
import json
import os
import shutil
import subprocess
import tempfile

from gi.repository import Gdk, Gio, GLib

_KWIN = """
var what = %s, mark = %s, any = %s, ours = %d, name = "activeWindow" in workspace ? "activeWindow" : "activeClient";
var windows = "windowList" in workspace ? workspace.windowList() : workspace.clientList();
function at(w) { return w.frameGeometry; }
function here(w) { return !w.desktops || !w.desktops.length || w.desktops.indexOf(workspace.currentDesktop) >= 0; }
function good(w) { return w && w.normalWindow && !w.minimized && w.pid !== ours && here(w) && (w.fullScreen || any); }
function put(w, area) { w.frameGeometry = { x: area.x + %d, y: area.y + %d, width: %d, height: %d }; }
if (what === "fit") {
    var w = workspace[name], stack = workspace.stackingOrder || windows;
    for (var i = stack.length - 1; i >= 0 && !good(w); i--)
        w = stack[i];  // the window in use may be our own settings: then the one under it
    if (good(w)) {
        var g = at(w), full = w.fullScreen, area = workspace.clientArea(KWin.FullScreenArea, w), most = workspace.clientArea(KWin.MaximizeArea, w);
        var maximized = !full && g.width >= most.width && g.height >= most.height;
        var before = [String(w.internalId), full ? 1 : 0, maximized ? 1 : 0, w.noBorder ? 1 : 0, g.x, g.y, g.width, g.height].join("|");
        w.fullScreen = false;
        w.setMaximize(false, false);
        w.noBorder = true;
        put(w, area);
        w.keepAbove = true;
        callDBus("%s", "%s", "org.gtk.Actions", "Activate", "fitted", [before], {});
    }
} else {
    var old = mark.split("|");
    for (var i = 0; i < windows.length; i++) {
        var w = windows[i];
        if (String(w.internalId) !== old[0])
            continue;
        if (what === "move") {
            put(w, workspace.clientArea(KWin.FullScreenArea, w));
            continue;
        }
        w.keepAbove = false;
        w.noBorder = old[3] === "1";
        if (old[1] === "1")
            w.fullScreen = true;
        else if (old[2] === "1")
            w.setMaximize(true, true);
        else
            w.frameGeometry = { x: Number(old[4]), y: Number(old[5]), width: Number(old[6]), height: Number(old[7]) };
    }
}
"""


class Arranger:
    def __init__(self, app):
        self.app, self.fitted = app, None    # what to put back: the state of a KWin window, an X11 window with its place, or a command

    @property
    def exact(self):
        """KWin puts the game anywhere, over the panel too. Others only respect the space a panel reserves."""
        return "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()

    def fit(self, x, y, width, height, any_window=False):
        """The room for the game, from the corner of the screen. Called once the keyboard has its place,
        so that the desktop knows how much is left. `any_window` takes one that is not in full screen too."""
        if self.fitted:
            self._move(x, y, width, height)
        elif self.exact:
            self._kwin("fit", any_window=any_window, room=(x, y, width, height))
        elif os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
            if any_window:
                full = self._sway_full()
                self._run("swaymsg", f"fullscreen disable, floating enable, border none, resize set {width} {height}, move absolute position {x} {y}")
                self.fitted = ("swaymsg", "border normal, floating disable" + (", fullscreen enable" if full else ""))
            elif self._sway_full():
                self._run("swaymsg", "fullscreen", "disable")
                self.fitted = ("swaymsg", "fullscreen", "enable")
        elif os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
            self._run("hyprctl", "dispatch", "fullscreenstate", "0")
            self.fitted = ("hyprctl", "dispatch", "fullscreenstate", "2")
        else:
            self._x11(x, y, width, height, any_window)

    def restore(self):
        fitted, self.fitted = self.fitted, None
        if isinstance(fitted, tuple):
            self._run(*fitted)
        elif isinstance(fitted, str):
            self._kwin("restore", fitted)
        elif fitted:
            window, was = fitted
            if was == "full":
                window.fullscreen()
            elif was == "maximized":
                window.maximize()
            else:
                window.move_resize(*was)
            window.get_display().sync()  # this may be the last thing that the program does

    def _move(self, x, y, width, height):
        """Already beside us: the room has changed."""
        if isinstance(self.fitted, str):
            self._kwin("move", self.fitted, room=(x, y, width, height))
        elif isinstance(self.fitted, tuple) and self.fitted[0] == "swaymsg":
            self._run("swaymsg", f"resize set {width} {height}, move absolute position {x} {y}")
        elif isinstance(self.fitted, list):
            self._x11_place(self.fitted[0], x, y, width, height)

    @staticmethod
    def _run(*command):
        try:
            return subprocess.run(command, capture_output=True, timeout=2, check=False).stdout
        except (OSError, subprocess.TimeoutExpired):
            return b""

    def _sway_full(self):
        def search(node):
            return node.get("focused") and node.get("fullscreen_mode") or any(search(n) for n in node.get("nodes", []) + node.get("floating_nodes", []))
        try:
            return search(json.loads(self._run("swaymsg", "-t", "get_tree")))
        except ValueError:
            return False

    def _x11(self, x, y, width, height, any_window):
        """X11, and the X11 programs of any other desktop, which is what most games are."""
        screen = Gdk.Screen.get_default()
        if hasattr(screen, "get_active_window") and "X11" in type(screen).__name__:
            window = screen.get_active_window()
            if not window or not (any_window or self._covers(window)):
                return
            monitor = window.get_display().get_monitor_at_window(window)
            frame, place, work = window.get_frame_extents(), window.get_geometry(), monitor.get_workarea()
            full = self._covers(window)
            self.fitted = [window, "full" if full else "maximized" if frame.width >= work.width and frame.height >= work.height else (frame.x, frame.y, place.width, place.height)]
            (window.unfullscreen if full else window.unmaximize)()
            self._x11_place(window, x + monitor.get_geometry().x, y + monitor.get_geometry().y, width, height)

    def _x11_place(self, window, x, y, width, height):
        def place():
            if self.fitted and self.fitted[0] is window:  # the title bar, if it has one, needs room too
                frame, (left, top) = window.get_frame_extents(), window.get_origin()[1:]
                pushed = frame.y - y if 0 < frame.y - y < 100 else 0  # by the bar at the top of the screen
                window.move_resize(x, y, width - 2 * (left - frame.x), height - pushed - (top - frame.y) - (left - frame.x))
        for wait in (200, 600, 1000):  # some only obey after they have finished leaving full screen
            self.app.later(wait, place)

    @staticmethod
    def _covers(window):
        """GDK does not know the state of the windows of others, but a full-screen one is as large as its monitor."""
        frame, monitor = window.get_frame_extents(), window.get_display().get_monitor_at_window(window).get_geometry()
        return frame.width >= monitor.width and frame.height >= monitor.height

    def _kwin(self, what, mark="", any_window=False, room=(0, 0, 0, 0)):
        """A short script, run once. It tells which window it changed through an action of this program."""
        path = "/" + self.app.get_application_id().replace(".", "/")
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as file:
            file.write(_KWIN % (json.dumps(what), json.dumps(mark), json.dumps(any_window), os.getpid(), *room, self.app.get_application_id(), path))
        try:
            bus = Gio.bus_get_sync(Gio.BusType.SESSION)

            def call(where, interface, method, arguments=None, reply=None):
                return bus.call_sync("org.kde.KWin", where, interface, method, arguments, reply, Gio.DBusCallFlags.NONE, 3000, None)
            name = "tuxkeys-" + os.path.basename(file.name)
            number = call("/Scripting", "org.kde.kwin.Scripting", "loadScript", GLib.Variant("(ss)", (file.name, name))).unpack()[0]
            for where in (f"/Scripting/Script{number}", f"/{number}"):  # Plasma 6, Plasma 5
                try:
                    call(where, "org.kde.kwin.Script", "run")
                    break
                except GLib.Error:
                    continue
            call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (name,)))
        except GLib.Error:
            pass
        finally:
            os.unlink(file.name)
