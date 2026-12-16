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
var fit = %s, name = "activeWindow" in workspace ? "activeWindow" : "activeClient";
var windows = "windowList" in workspace ? workspace.windowList() : workspace.clientList(), w = workspace[name];
function marked(one) { return one.noBorder && !one.fullScreen && one.frameGeometry && String(one.internalId) === %s; }
if (fit) {
    if (w && w.fullScreen && w.resourceClass !== "tuxkeys") {
        w.fullScreen = false;
        w.noBorder = true;
        var area = workspace.clientArea(KWin.FullScreenArea, w);
        w.frameGeometry = { x: area.x + %d, y: area.y + %d, width: %d, height: %d };
        w.keepAbove = true;
        callDBus("%s", "%s", "org.gtk.Actions", "Activate", "fitted", [String(w.internalId)], {});
    }
} else {
    for (var i = 0; i < windows.length; i++) {
        if (marked(windows[i])) {
            windows[i].keepAbove = false;
            windows[i].noBorder = false;
            windows[i].fullScreen = true;
        }
    }
}
"""


class Arranger:
    def __init__(self, app):
        self.app, self.fitted = app, None    # what to put back: a KWin id, an X11 window or a command

    @property
    def exact(self):
        """KWin puts the game anywhere, over the panel too. Others only respect the space a panel reserves."""
        return "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()

    def fit(self, x, y, width, height):
        """The room for the game, from the corner of the screen. Called once the keyboard has its place,
        so that the desktop knows how much is left."""
        if self.fitted:
            return
        if self.exact:
            self._kwin(True, room=(x, y, width, height))
        elif os.environ.get("SWAYSOCK") and shutil.which("swaymsg"):
            if self._sway_full():
                self._run("swaymsg", "fullscreen", "disable")
                self.fitted = ("swaymsg", "fullscreen", "enable")
        elif os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and shutil.which("hyprctl"):
            self._run("hyprctl", "dispatch", "fullscreenstate", "0")
            self.fitted = ("hyprctl", "dispatch", "fullscreenstate", "2")
        else:
            self._x11(x, y, width, height)

    def restore(self):
        fitted, self.fitted = self.fitted, None
        if isinstance(fitted, tuple):
            self._run(*fitted)
        elif isinstance(fitted, str):
            self._kwin(False, fitted)
        elif fitted:
            fitted.fullscreen()
            fitted.get_display().sync()  # this may be the last thing that the program does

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

    def _x11(self, x, y, width, height):
        """X11, and the X11 programs of any other desktop, which is what most games are."""
        screen = Gdk.Screen.get_default()
        if hasattr(screen, "get_active_window") and "X11" in type(screen).__name__:
            window = screen.get_active_window()
            if window and self._covers(window):
                screen = window.get_display().get_monitor_at_window(window).get_geometry()
                x, y = x + screen.x, y + screen.y
                window.unfullscreen()
                self.fitted = window

                def place():
                    if self.fitted is window:  # the title bar, if it has one, needs room too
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

    def _kwin(self, fit, identity="", room=(0, 0, 0, 0)):
        """A short script, run once. It tells which window it changed through an action of this program."""
        path = "/" + self.app.get_application_id().replace(".", "/")
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as file:
            file.write(_KWIN % (json.dumps(fit), json.dumps(identity), *room, self.app.get_application_id(), path))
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
