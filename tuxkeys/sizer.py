"""Changes the height of a docked keyboard with a finger. A window that shrinks and grows under the finger that moves it
is a trap: some compositors count the touch from where the window was, others from where it is, and the size runs away.
So the finger is followed by a still and transparent window over the whole screen, and the keyboard, which shows the hint, only obeys."""
from gi.repository import Gdk, GLib, Gtk

from .scroller import SLOP

try:
    from gi.repository import GtkLayerShell
except ImportError:
    GtkLayerShell = None

LEAST, MOST = 20, 65     # the limits of the setting


def height_after(start, size, moved, upside_down=False):
    """The new setting, so that the edge of the keyboard stays under the finger: `size` pixels were `start`, and the
    finger went `moved` pixels down. At the top of the screen, down means larger."""
    wanted = start * (size + (moved if upside_down else -moved)) / max(1, size)
    return min(MOST, max(LEAST, round(wanted, 1)))


class Sizer(Gtk.Window):
    def __init__(self, keyboard):
        super().__init__(title="TuxKeys", application=keyboard.app, decorated=False, resizable=True, skip_taskbar_hint=True, skip_pager_hint=True, accept_focus=False, focus_on_map=False)
        self.keyboard, self._finger, self._moved, self._wanted, self._timer = keyboard, None, False, None, 0
        self.set_app_paintable(True)
        self.set_visual(keyboard.get_visual())
        if keyboard.layered:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_namespace(self, "tuxkeys-size")
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_exclusive_zone(self, -1)
            for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
                GtkLayerShell.set_anchor(self, edge, True)
        else:
            screen = keyboard._monitor()
            self.set_type_hint(Gdk.WindowTypeHint.DOCK)
            self.set_keep_above(True)
            self.set_default_size(screen.width, screen.height)
            self.move(screen.x, screen.y)
        area, mask = Gtk.DrawingArea(), Gdk.EventMask
        area.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.TOUCH_MASK | mask.BUTTON1_MOTION_MASK)
        for signal, handler in (("button-press-event", self._mouse), ("button-release-event", self._mouse), ("motion-notify-event", self._mouse), ("touch-event", self._touch)):
            area.connect(signal, handler)
        self.add(area)
        self.connect("destroy", lambda _w: self._timer and GLib.source_remove(self._timer))
        self.show_all()

    # ---- the finger ------------------------------------------------------

    def _mouse(self, _area, event):
        {Gdk.EventType.BUTTON_PRESS: self._down, Gdk.EventType.BUTTON_RELEASE: self._up}.get(event.type, self._move)("mouse", event.y)
        return True

    def _touch(self, _area, event):
        finger = str(hash(event.get_event_sequence()))
        _known, _x, y = event.get_coords()
        {Gdk.EventType.TOUCH_BEGIN: self._down, Gdk.EventType.TOUCH_UPDATE: self._move}.get(event.type, self._up)(finger, y)
        return True

    def _down(self, finger, y):
        if self._finger is None:
            self._finger, self._moved = (finger, y, self.keyboard.config["height"], self.keyboard._size[1]), False

    def _move(self, finger, y):
        if self._finger and self._finger[0] == finger:
            _finger, start, height, size = self._finger
            self._moved = self._moved or abs(y - start) > SLOP
            if self._moved:
                self._wanted = height_after(height, size, y - start, self.keyboard.config["place"] == "top")
                self._timer = self._timer or GLib.timeout_add(16, self._obey)  # once for each frame, however many events come

    def _obey(self):
        self._timer = 0
        if self._wanted is not None and self._wanted != self.keyboard.config["height"]:
            self.keyboard.config["height"] = self._wanted
            self.keyboard.place()
        self._wanted = None
        return False

    def _up(self, finger, _y):
        if self._finger and self._finger[0] == finger:
            self._finger = None
            if self._moved:
                self._obey()
                self.keyboard.config.change(height=round(self.keyboard.config["height"]))
            else:
                self.keyboard.stop_resizing()  # a plain touch: done
