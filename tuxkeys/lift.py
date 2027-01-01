"""The window in use goes above the keyboard, on KDE Plasma with Wayland.

The keyboard is over everything, menus too, so it cannot keep the room for itself: a strip that nobody sees does it, in the layer
of the panels, and the maximized windows shrink. For the others a script stays in KWin: it lifts the window in use, makes it smaller
if it does not fit, and puts it back when the strip goes away, even if this program ends badly."""
import os
import tempfile
import time

import gi
from gi.repository import Gdk, Gio, GLib, Gtk

try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ImportError, ValueError):
    GtkLayerShell = None

NAME = "tuxkeys-lift"
GAP = 6  # KWin keeps at the edge what touches it, and would move the window again by itself
SCRIPT = """
var ours = %d, room = null, was = {}, lifted = {}, told = -1, soon = new QTimer();
function list() { return workspace.windowList(); }
function id(w) { return String(w.internalId); }
function copy(g) { return { x: g.x, y: g.y, width: g.width, height: g.height }; }
function same(a, b) { return Math.abs(a.x - b.x) < 2 && Math.abs(a.y - b.y) < 2 && Math.abs(a.width - b.width) < 2 && Math.abs(a.height - b.height) < 2; }
function good(w) { return w && (w.normalWindow || w.dialog || w.utility) && w.pid !== ours && !w.minimized && !w.fullScreen && w.moveable; }
function strip(w) { return w && w.pid === ours && Math.round(w.frameGeometry.height) === 1; }
function tell() {
    var screen = workspace.clientArea(KWin.FullScreenArea, room), g = room.frameGeometry;
    var free = Math.round(g.y - screen.y < screen.height / 2 ? g.y - screen.y : screen.y + screen.height - g.y - g.height);
    if (free !== told) {
        told = free;
        callDBus("%s", "%s", "org.gtk.Actions", "Activate", "free", [String(free)], {});
    }
}
function lift() {
    if (!room)
        return;
    tell();
    var w = workspace.activeWindow;
    if (!good(w) || w.move || w.resize || w.output !== room.output)
        return;
    var area = workspace.clientArea(KWin.MaximizeArea, w), g = copy(w.frameGeometry), end = area.y + area.height;
    var whole = w.maximizeMode === undefined ? g.width >= area.width - 1 && g.height >= area.height - 1 : (w.maximizeMode & 1) === 1;
    if (whole || g.y + g.height <= end + 1 && g.y >= area.y - 1)
        return;  // maximized, that KWin takes care of, or already in the free part
    var height = w.resizeable ? Math.min(g.height, Math.max(w.minSize.height, area.height - GAP * 2)) : g.height;
    var next = { x: g.x, y: Math.max(area.y, Math.min(Math.max(g.y, area.y), end - height - GAP)), width: g.width, height: height };
    var before = lifted[id(w)];
    if (before && !same(before.to, g))
        return;  // the person moved it there
    lifted[id(w)] = { from: before ? before.from : was[id(w)] || g, to: next };
    w.frameGeometry = next;
}
function back() {
    list().forEach(function (w) {
        var one = lifted[id(w)];
        if (one && !w.fullScreen && same(one.to, w.frameGeometry))
            w.frameGeometry = one.from;
    });
    lifted = {}; was = {}; told = -1;
}
function look(w) {
    if (room || !strip(w))
        return;
    room = w;
    list().forEach(function (one) { if (good(one)) was[id(one)] = copy(one.frameGeometry); });
    w.frameGeometryChanged.connect(function () { soon.start(); });
    soon.start();
}
soon.interval = 90; soon.singleShot = true; soon.timeout.connect(lift);
workspace.windowAdded.connect(function (w) { look(w); if (room) soon.start(); });
workspace.windowRemoved.connect(function (w) { if (w === room) { room = null; back(); } });
workspace.windowActivated.connect(function () { if (room) soon.start(); });
list().forEach(look);
""".replace("GAP", str(GAP))


def possible():
    """Plasma 6 on Wayland: the script uses the names of its KWin."""
    return "kde" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower() and os.environ.get("KDE_SESSION_VERSION", "6") == "6" and bool(GtkLayerShell and GtkLayerShell.is_supported())


class Room(Gtk.Window):
    """The strip: one pixel high, without colour, and no finger touches it."""

    def __init__(self):
        super().__init__(title="TuxKeys", decorated=False, accept_focus=False, focus_on_map=False)
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        GtkLayerShell.init_for_window(self)
        GtkLayerShell.set_namespace(self, "tuxkeys-room")
        GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
        self.set_size_request(-1, 1)
        self.connect("draw", self._draw)
        self.connect("realize", self._untouched)

    @staticmethod
    def _draw(_window, context):
        context.set_operator(0)  # clear
        context.paint()
        return True

    @staticmethod
    def _untouched(window):
        import cairo
        window.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def keep(self, height, top=False, monitor=None):
        edge = GtkLayerShell.Edge
        for side, anchored in ((edge.LEFT, True), (edge.RIGHT, True), (edge.TOP, top), (edge.BOTTOM, not top)):
            GtkLayerShell.set_anchor(self, side, anchored)
        if monitor and not self.get_visible():
            GtkLayerShell.set_monitor(self, monitor)
        GtkLayerShell.set_exclusive_zone(self, height)
        self.show()


class Lift:
    def __init__(self, app):
        self.app, self.room, self.able, self._mine = app, None, possible(), False

    def keep(self, height, top=False, monitor=None):
        if not self.room:
            self.room = Room()
        self._load()
        self.room.keep(height, top, monitor)

    def drop(self):
        if self.room:
            self.room.hide()

    def close(self):
        if self.room:
            self.room.destroy()
            self.room = None
            Gdk.Display.get_default().sync()
            time.sleep(.15)  # the windows go back first
            self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (NAME,)))

    @staticmethod
    def _call(where, interface, method, arguments=None):
        try:
            return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.kde.KWin", where, interface, method, arguments, None, Gio.DBusCallFlags.NONE, 1500, None).unpack()
        except GLib.Error:
            return None

    def _there(self): return bool((self._call("/Scripting", "org.kde.kwin.Scripting", "isScriptLoaded", GLib.Variant("(s)", (NAME,))) or (False,))[0])

    def _load(self):
        """Once; again only if KWin started again, or if the one there is of a TuxKeys that is gone."""
        if self._there():
            if self._mine:
                return
            self._call("/Scripting", "org.kde.kwin.Scripting", "unloadScript", GLib.Variant("(s)", (NAME,)))
            for _again in range(20):  # KWin lets go of it a moment later
                if not self._there():
                    break
                time.sleep(.02)
        name = self.app.get_application_id()
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as file:
            file.write(SCRIPT % (os.getpid(), name, "/" + name.replace(".", "/")))
        self._call("/Scripting", "org.kde.kwin.Scripting", "loadScript", GLib.Variant("(ss)", (file.name, NAME)))
        # `start` runs what is loaded and not running. The number that loadScript gives may already be of another script.
        self._call("/Scripting", "org.kde.kwin.Scripting", "start")
        self._mine = True
        self.app.later(3000, lambda: os.path.exists(file.name) and os.unlink(file.name))
