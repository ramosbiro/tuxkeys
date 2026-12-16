"""The gamepad over a game: a window as large as the screen that only feels the fingers on its controls.

Everywhere else the touch goes to the game below. While the controls are edited it feels everything.
"""
import math
import random
import time

import cairo
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo

from . import gamepad, theme, xkb
from .gamepad import COLUMN, MODES, OURS, STICK_DOES, STRIP, CROSS_DOES, Gamepad
from .i18n import _
from .keycodes import KEYS
from .window import GtkLayerShell, layer_shell_available

COLORS = {"line": "#ffffff", "fill": "#0c1014", "text": "#ffffff", "press": "#3daee9"}
EDIT, CHOSEN = (1, .796, .341), (.36, .93, .55)                    # while editing: every control, and the one being moved
FACES = {"xbox": {"A": "#6fd66a", "B": "#f2665b", "X": "#5aa9f5", "Y": "#f5c84c"}, "playstation": {"A": "#7fb2ea", "B": "#f0736a", "X": "#e79ac4", "Y": "#5fcfb0"}, "nintendo": {}}
SNAP, HANDLE = .02, 15                                        # grid, in heights of the screen; radius of the corner that resizes
ARROWS = {"UP": "↑", "DOWN": "↓", "LEFT": "←", "RIGHT": "→"}
NAMES = {"pad:GUIDE": "joy_guide", "pad:VIEW": "joy_view", "pad:MENU": "joy_start", "pad:LS": "joy_click_left", "pad:RS": "joy_click_right", "mouse:left": "pad_left", "mouse:right": "pad_right", "mouse:middle": "pad_middle",
         "mouse:back": "pad_back", "mouse:forward": "pad_forward", "mouse:wheel_up": "joy_wheel_up", "mouse:wheel_down": "joy_wheel_down", "tux:keyboard": "joy_keyboard", "tux:menu": "joy_menu"}
TABS = {"pad": [f"pad:{n}" for n in ("A", "B", "X", "Y", "LB", "RB", "LT", "RT", "UP", "DOWN", "LEFT", "RIGHT", "VIEW", "MENU", "GUIDE", "LS", "RS")],
        "mouse": [f"mouse:{n}" for n in ("left", "right", "middle", "back", "forward", "wheel_up", "wheel_down")] + ["tux:keyboard"],
        "keys": [n for n in KEYS if n not in ("HENKAN", "KATAKANAHIRAGANA", "MUHENKAN", "HANGEUL", "HANJA", "YEN", "RO", "102ND", "COMPOSE")]}
STYLE = """
.joycard {{ background: {key}; border: 2px solid {accent}; border-radius: 14px; }}
popover .joycard {{ border: none; }}
popover.joymenu {{ border: 2px solid {accent}; }}
.joycard label {{ color: {text}; }}
.joycard .title {{ font-weight: 700; }}
.joycard button {{ background: {special}; color: {text}; border: 1px solid {line}; border-radius: 9px; box-shadow: none; text-shadow: none; min-height: 40px; min-width: 40px; padding: 0 10px; }}
.joycard button:checked, .joycard button.main {{ background: alpha({accent}, .28); border-color: {accent}; }}
.joycard button:disabled label {{ color: {soft}; }}
.joycard scale trough {{ background: {line}; border: none; min-height: 6px; }}
.joycard scale highlight {{ background: {accent}; border: none; }}
.joycard scale slider {{ background: #ffffff; border: none; min-width: 22px; min-height: 22px; }}
.joycard scrolledwindow, .joycard viewport, .joycard flowbox {{ background: none; border: none; }}
"""


def _box(*children, spacing=8, vertical=False, same=False):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing, homogeneous=same)
    for child in children:
        box.pack_start(child, not vertical, True, 0)
    return box


def _button(text, action, main=False):
    button = Gtk.Button(label=text)
    button.connect("clicked", lambda _b: action())
    if main:
        button.get_style_context().add_class("main")
    return button


def _choice(options, current, changed):
    row, group = _box(spacing=6), None
    for value, text in options:
        button = Gtk.RadioButton.new_with_label_from_widget(group, text)
        button.set_mode(False)
        button.set_active(value == current)
        button.connect("toggled", lambda b, v=value: b.get_active() and changed(v))
        group = group or button
        row.pack_start(button, True, True, 0)
    return row


def _scale(low, high, value, changed):
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
    scale.set_size_request(220, 36)
    scale.set_draw_value(False)
    scale.set_value(value)
    scale.connect("value-changed", lambda s: changed(s.get_value()))
    return scale


class JoystickWindow(Gtk.Window):
    def __init__(self, app, config):
        super().__init__(title="TuxKeys", application=app, decorated=False, resizable=True, skip_taskbar_hint=True, skip_pager_hint=True, accept_focus=False, focus_on_map=False)
        self.app, self.config = app, config
        self.pad = Gamepad(app.gamepad, app.mouse, app.device, config, app.later, self._ours)
        self.editing, self.chosen, self._undo, self._hand, self._popover, self._still = False, None, None, {}, None, 0
        self._spinning, self._strength, self._jolt, self._shaking, self._top, self._asked = 0, 0, (0, 0), False, 0, 0
        self.layered = layer_shell_available()
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        if self.layered:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_namespace(self, "tuxkeys-gamepad")
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_exclusive_zone(self, -1)
            for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
                GtkLayerShell.set_anchor(self, edge, True)
        else:
            self.set_type_hint(Gdk.WindowTypeHint.DOCK)
            self.set_keep_above(True)
            self.stick()
        self._style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self._style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.area, self._over, self._card = Gtk.DrawingArea(), Gtk.Overlay(), None
        mask = Gdk.EventMask
        self.area.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.TOUCH_MASK | mask.BUTTON1_MOTION_MASK)
        for signal, handler in (("draw", self._draw), ("button-press-event", self._mouse), ("button-release-event", self._mouse), ("motion-notify-event", self._mouse), ("touch-event", self._touch)):
            self.area.connect(signal, handler)
        self.area.connect("size-allocate", lambda _a, size: self._sized(size.width, size.height))
        self._over.add(self.area)
        self.add(self._over)
        self.connect("delete-event", lambda *_a: self.close_pad() or True)
        self.connect("map", lambda *_a: self._shape())

    def _sized(self, width, height):
        display = self.get_display()
        monitor = (display.get_monitor_at_window(self.get_window()) if self.get_window() else None) or display.get_primary_monitor() or display.get_monitor(0)
        self.pad.suit(min(monitor.get_width_mm(), monitor.get_height_mm()))  # a turned screen may still give them as it was made
        self.pad.place(width, height)
        self._shape()

    # ---- opening and closing ---------------------------------------------------

    def open_pad(self):
        self.app.gamepad.connect()
        if any(c["kind"] == "stick" and c["does"] == "mouse" or c["kind"] == "button" and any(n.startswith("mouse:") for step in c["does"] for n in step) for c in self.pad.controls):
            self.app.mouse.connect()
        self._cover()
        self.restyle()
        self.show_all()
        self._arrange()

    def _cover(self):
        """Layer shell does it by itself. On X11, beside a window, the bars of the desktop are above us: we start below them."""
        if not self.layered:
            display = self.get_display()
            monitor = display.get_primary_monitor() or display.get_monitor(0)
            screen = monitor.get_geometry() if self.config["joy_place"] == "over" else monitor.get_workarea()
            self._top = screen.y - monitor.get_geometry().y
            self.move(screen.x, screen.y)
            self.set_size_request(screen.width, screen.height)
            self.resize(screen.width, screen.height)

    def close_pad(self):
        if self.editing:
            self.end_edit(False)
        self.pad.cancel()
        self.app.arranger.restore()
        self.hide()

    def _ours(self, what):
        if what == "menu":
            self.open_menu()
        else:
            self.app.keyboard_for_game()

    def refresh(self):
        """After any change in the settings."""
        self.pad.cancel()
        self.pad.place(*self.pad.size)
        self._shape()
        self.restyle()

    def restyle(self):
        self._style.load_from_data(STYLE.format(**theme.colors(self.config)).encode())
        self.area.queue_draw()

    def save(self, name):
        self.pad.save(name)
        self.config.change()

    def use(self, name):
        self.app.arranger.restore()
        self.pad.use(name)
        self.config.change()
        self._cover()
        self.refresh()
        self._arrange()

    def resize_all(self, percent):
        """Every control at once. The room of the game follows when the finger stops."""
        self.config["joy_size"] = round(percent)
        self.pad.place(*self.pad.size)
        self._shape()
        self.area.queue_draw()
        self._asked += 1
        asked = self._asked
        self.app.later(500, lambda: asked == self._asked and (self.config.change(), self._arrange()))

    def set_place(self, place):
        self.pad.cancel()
        self.app.arranger.restore()
        self.config.change(joy_place=place)
        self._cover()
        self.refresh()
        self._arrange()

    def _arrange(self):
        """Beside or below the game, instead of over it, if the desktop can do that."""
        def fit(tries=12):
            (width, height), unit = self.pad.size, self.pad.unit * self.pad.scale
            if width < 50 and tries:  # the window does not have its size yet
                self.app.later(150, lambda: fit(tries - 1))
                return
            room = {"sides": (COLUMN * unit, self._top, width - 2 * COLUMN * unit, height), "below": (0, self._top, width, height - STRIP * unit)}.get(self.config["joy_place"])
            if room and self.get_visible() and width >= 50:
                self.app.arranger.fit(*(round(v) for v in room), any_window=True)
                self.area.queue_draw()
        fit_again = (lambda: self.app.arranger.fitted or self.editing or fit())  # the game may still be opening
        self.app.later(350, fit)
        for wait in (2500, 6000, 12000):
            self.app.later(wait, fit_again)

    def _shape(self):
        """Where the fingers are felt: only on the controls, so that the rest of the screen still belongs to the game."""
        if not self.get_window():
            return
        if self.editing or self._popover:
            self.get_window().input_shape_combine_region(cairo.Region(cairo.RectangleInt(0, 0, *(int(v) for v in self.pad.size))), 0, 0)
            return
        region = cairo.Region()
        for index, (x, y, _w, _h) in enumerate(self.pad.boxes):
            w, h = self.pad.reach(index)
            slices = 1 if self.pad.controls[index].get("shape") == "wide" else 12
            for part in range(slices):  # a circle, in slices
                top, bottom = -h + 2 * h * part / slices, -h + 2 * h * (part + 1) / slices
                near = 0 if top < 0 < bottom else min(abs(top), abs(bottom))
                half = w if slices == 1 else w * math.sqrt(max(0, 1 - (near / h) ** 2))
                region.union(cairo.RectangleInt(round(x - half), round(y + top), round(2 * half), round(bottom - top) + 1))
        self.get_window().input_shape_combine_region(region, 0, 0)

    # ---- fingers -----------------------------------------------------------------

    def _mouse(self, _widget, event):
        if event.get_source_device().get_source() == Gdk.InputSource.TOUCHSCREEN:
            return True  # already handled as touch
        kind = {Gdk.EventType.BUTTON_PRESS: "down", Gdk.EventType.BUTTON_RELEASE: "up", Gdk.EventType.MOTION_NOTIFY: "move"}.get(event.type)
        if kind:
            self._finger(kind, event.x, event.y, "mouse")
        return True

    def _touch(self, _widget, event):
        sequence = event.get_event_sequence()
        _known, x, y = event.get_coords()
        kind = {Gdk.EventType.TOUCH_BEGIN: "down", Gdk.EventType.TOUCH_UPDATE: "move"}.get(event.type, "up")
        self._finger(kind, x, y, hash(sequence) if sequence else "touch")
        return True

    def _finger(self, kind, x, y, finger):
        if self.editing:
            self._edit_finger(kind, x, y, finger)
            return
        before, now = self._touched(finger), time.monotonic()
        if kind == "down":
            self.pad.down(x, y, finger, now)
        elif kind == "move":
            self.pad.moved(x, y, finger, now)
        else:
            self.pad.up(finger, now)
        for index in before | self._touched(finger):
            self._redraw(index)
        if self.pad.steering and not self._spinning:
            self._spinning = time.monotonic()
            self.area.add_tick_callback(self._spin)

    def _touched(self, finger):
        held = self.pad.fingers.get(finger) or {}
        return set(held.get("held", ())) | ({held["index"]} if "index" in held else set())

    def _redraw(self, index, more=0):
        if index is not None and index < len(self.pad.boxes):
            x, y, w, h = self.pad.boxes[index]
            side = max(w, h) / 2 * (1.9 if self.pad.controls[index]["kind"] == "stick" else 1.15) + 8 + more
            self.area.queue_draw_area(int(x - side), int(y - side), int(2 * side) + 2, int(2 * side) + 2)

    def _spin(self, _widget, _clock):
        now = time.monotonic()
        seconds, self._spinning = min(.05, now - self._spinning), now
        if self.pad.spin(seconds):
            return True
        self._spinning = 0
        return False

    # ---- vibration: most tablets have no motor, so it is seen ---------------------

    def shake(self, strong, weak):
        self._strength = max(strong, weak * .6) if self.config["joy_shake"] else 0
        if self._strength and not self._shaking and self.get_visible():
            self._shaking = True
            self.area.add_tick_callback(self._tremble)

    def _tremble(self, _widget, _clock):
        size = self._strength * self.pad.unit * .006
        self._jolt = (random.uniform(-size, size), random.uniform(-size, size)) if self._strength else (0, 0)
        for index in range(len(self.pad.boxes)):
            self._redraw(index)
        self._shaking = bool(self._strength)
        return self._shaking

    # ---- our menu --------------------------------------------------------------------

    def open_menu(self):
        config = self.config
        index = next((i for i, c in enumerate(self.pad.controls) if c["does"] == OURS), None)
        x, y, w, h = self.pad.boxes[index] if index is not None else (self.pad.size[0] / 2, 10, 10, 10)
        self._popover = popover = Gtk.Popover.new(self.area)
        popover.get_style_context().add_class("tuxkeys")
        popover.get_style_context().add_class("joymenu")
        popover.set_pointing_to(_rectangle(x - w / 2, y - h / 2, w, h))

        def then(action):
            return lambda: (popover.popdown(), self.app.later(60, action))

        def opacity(value):
            config["joy_opacity"] = int(value)
            self.area.queue_draw()
        column = _box(_choice([(p, _("joy_" + p)) for p in gamepad.PLACES], config["joy_place"], lambda p: then(lambda: self.set_place(p))()),
                      self._slide(_("opacity"), _scale(10, 100, config["joy_opacity"], opacity)), self._slide(_("joy_all"), self._all_sizes()),
                      _box(_button(_("joy_edit"), then(self.begin_edit)), _button(_("joy_layouts"), then(lambda: self.begin_edit(layouts=True))), same=True),
                      _box(_button(_("joy_keyboard"), then(self.app.keyboard_for_game)), _button(_("settings"), then(self.app.settings_for_game)), same=True),
                      _button(_("joy_close"), then(self.app.close_joystick)), vertical=True, spacing=10)
        column.set_border_width(14)
        context = column.get_style_context()
        context.add_class("joycard")
        popover.add(column)
        column.show_all()

        def closed(_popover):
            self._popover = None
            config.change()
            self._shape()
            GLib.idle_add(popover.destroy)
        popover.connect("closed", closed)
        self._shape()
        popover.popup()

    @staticmethod
    def _slide(text, scale):
        label = Gtk.Label(label=text, xalign=0)
        row = Gtk.Box(spacing=14)
        row.pack_start(label, False, False, 0)
        row.pack_end(scale, True, True, 0)
        return row

    def _all_sizes(self):
        return _scale(40, 120, self.pad.scale * 100, self.resize_all)

    # ---- editing -----------------------------------------------------------------------

    def begin_edit(self, layouts=False):
        """`layouts` goes straight to the list of them, and closes after the choice."""
        if self.editing:
            return
        self.pad.cancel()
        self._undo, self.editing, self.chosen, self._hand = self.pad.edit(), True, None, {}
        self._card = Gtk.EventBox(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        self._card.get_style_context().add_class("joycard")
        self._over.add_overlay(self._card)
        self._quick = layouts
        (self._show_layouts if layouts else self._show_tools)()
        self._shape()
        self.area.queue_draw()

    def end_edit(self, keep):
        if not keep:
            self.app.arranger.restore()
            self._undo()
        elif self.config["joy_active"]:
            self.pad.save(self.config["joy_active"])  # what one changes in a layout with a name stays in it
        self.editing, self.chosen, self._undo = False, None, None
        self._over.remove(self._card)
        self._card = None
        self.config.change()
        self._cover()
        self.refresh()
        self._arrange()

    def _page(self, *rows):
        if self._card.get_child():
            self._card.remove(self._card.get_child())
        page = _box(*rows, vertical=True, spacing=10)
        page.set_border_width(14)
        self._card.add(page)
        self._card.show_all()

    def _title(self, text):
        label = Gtk.Label(label=text, wrap=True, max_width_chars=44, justify=Gtk.Justification.CENTER)
        label.get_style_context().add_class("title")
        return label

    def _show_tools(self):
        """What can be done to the chosen control, and to all of them."""
        chosen, controls = self.chosen, self.pad.controls
        buttons = [_button(_("joy_add"), self._show_add), _button(_("joy_does"), self._show_does), _button(_("joy_copy"), self._copy), _button(_("remove"), self._remove)]
        ours = chosen is not None and controls[chosen]["does"] == OURS
        for button in buttons[1:]:
            button.set_sensitive(chosen is not None and not ours)
        rows = [self._title(self.describe(controls[chosen]) if chosen is not None else _("joy_edit_hint")), _box(*buttons)]
        if chosen is not None:
            rows.append(self._slide(_("joy_this"), _scale(int(gamepad.SMALLEST * 1000), int(gamepad.LARGEST * 1000), controls[chosen]["size"] * 1000, lambda v: self._resize(v / 1000))))
        rows.append(self._slide(_("joy_all"), self._all_sizes()))
        snap = Gtk.ToggleButton(label=_("joy_snap"), active=self.config["joy_snap"])
        snap.connect("toggled", lambda b: (self.config.update(joy_snap=b.get_active()), self.area.queue_draw()))
        rows += [_box(_button(_("joy_layouts"), self._show_layouts), snap, _button(_("joy_reset"), self._reset)),
                 _box(_button(_("cancel"), lambda: self.end_edit(False)), _button(_("joy_done"), lambda: self.end_edit(True), main=True), same=True)]
        self._page(*rows)

    def _resize(self, size):
        self._redraw(self.chosen, 40)
        self.pad.resize(self.chosen, size)
        self._redraw(self.chosen, 40)

    def _reset(self):
        self.chosen = None
        self.pad.reset()
        self._show_tools()
        self.area.queue_draw()

    def _remove(self):
        self.pad.remove(self.chosen)
        self._choose(None)

    def _copy(self):
        one = self.pad.controls[self.chosen]
        index = self.pad.add({**one, "does": [list(step) for step in one["does"]] if one["kind"] == "button" else one["does"]})
        x, y, w, h = self.pad.boxes[index]
        self.pad.move(index, x + (w if x < self.pad.size[0] / 2 else -w), y)
        self._choose(index)

    def _show_layouts(self):
        """The one it came with and the ones with a name: a touch puts it on the screen."""
        self.chosen, active, saved = None, self.config["joy_active"], self.config["joy_saved"]
        column = _box(vertical=True, spacing=6)

        def put(name):
            self.app.arranger.restore()
            if name:
                self.use(name)
            else:
                self._reset()
            if self._quick:
                self.end_edit(True)
            else:
                self._show_layouts()
        column.pack_start(_button(_("joy_original"), lambda: put(""), main=not active), False, False, 0)
        for name in sorted(saved, key=str.casefold):
            row, use = Gtk.Box(spacing=6), _button(name, lambda n=name: put(n), main=name == active)
            use.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(use, True, True, 0)
            for text, action in ((_("joy_rename"), lambda n=name: self._show_name(n)), (_("remove"), lambda n=name: (self.pad.forget(n), self.config.change(), self._show_layouts()))):
                row.pack_start(_button(text, action), False, False, 0)
            column.pack_start(row, False, False, 0)
        scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=int(self.pad.size[1] * .4), min_content_width=min(430, int(self.pad.size[0] * .42)))
        scrolled.add(column)
        self._page(self._title(_("joy_layouts_hint")), scrolled,
                   _box(_button(_("joy_save_new"), lambda: self._show_name("")), _button(_("joy_done"), (lambda: self.end_edit(True)) if self._quick else self._show_tools, main=True), same=True))
        self.area.queue_draw()

    def _show_name(self, old):
        """In the middle of a game no window can take the keyboard, so the card has a small one, in the layout in use."""
        saved, count = self.config["joy_saved"], len(self.config["joy_saved"]) + 1
        while not old and _("joy_layout_n").format(n=count) in saved:
            count += 1
        name, fresh, title = [old or _("joy_layout_n").format(n=count)], [True], self._title("")
        keys, rows = xkb.labels(*self.app.window.layout) or {}, []
        done = _button(_("joy_save"), lambda: finish(), main=True)

        def show():
            title.set_text(name[0] + "▏")
            done.set_sensitive(bool(name[0].strip()))

        def write(letter):  # the first letter replaces the name that was there
            text = "" if fresh[0] else name[0]
            fresh[0], name[0] = False, (text + (letter if text and text[-1] != " " else letter.upper()))[:24]
            show()

        def erase():
            fresh[0], name[0] = False, "" if fresh[0] else name[0][:-1]
            show()

        def finish():
            new = name[0].strip()
            if old and new != old:
                self.pad.rename(old, new)
            elif not old:
                self.pad.save(new)
            self.config.change()
            self._show_layouts()
        for names in ("1234567890", "QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"):
            row = Gtk.Box(spacing=3, homogeneous=True)
            for key in names:
                letter = keys[KEYS[key]][0].text if keys.get(KEYS[key]) and keys[KEYS[key]][0].text else key.lower()
                row.pack_start(_button(letter.upper(), lambda v=letter: write(v)), True, True, 0)
            rows.append(row)
        rows[-1].pack_end(_button("⌫", erase), True, True, 0)
        self._page(title, *rows, _box(_button(_("cancel"), self._show_layouts), _button("␣", lambda: write(" ")), done, same=True))
        show()

    def _show_add(self):
        new = {"side": 0, "x": 0, "y": .30}

        def add(**control):
            self._choose(self.pad.add({**new, **control}))
            self._show_does()
        self._page(self._title(_("joy_add")), _box(_button(_("joy_button"), lambda: add(kind="button", does=[["pad:A"]], size=.12, shape="round", mode="hold")), _button(_("joy_stick"), lambda: add(kind="stick", does="left", size=.30)),
                                                   _button(_("joy_cross"), lambda: add(kind="dpad", does="hat", size=.26))), _button(_("cancel"), self._show_tools))

    def _show_does(self):
        control = self.pad.controls[self.chosen]
        if control["kind"] != "button":
            def choose(does):
                control["does"] = does
                self.app.mouse.connect()
                self._redraw(self.chosen, 20)
            options = STICK_DOES if control["kind"] == "stick" else CROSS_DOES
            self._page(self._title(_("joy_does")), _choice([(d, self._does(d)) for d in options], control["does"], choose), _button(_("joy_done"), self._show_tools, main=True))
            return
        title, how = self._title(""), ["replace"]

        def show():
            title.set_text(self.describe(control))
            self._redraw(self.chosen, 20)

        def apply(name):
            steps = control["does"]
            if how[0] == "replace" or not steps:
                steps[:] = [[name]]
            elif how[0] == "with":
                if name not in steps[-1] and len(steps[-1]) < 4:
                    steps[-1].append(name)
            elif len(steps) < gamepad.MOST_STEPS:
                steps.append([name])
            if name.startswith("mouse:"):
                self.app.mouse.connect()
            show()
        stack = Gtk.Stack()
        for tab, names in TABS.items():
            flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, min_children_per_line=5 if tab == "keys" else 3, max_children_per_line=10 if tab == "keys" else 5, row_spacing=4, column_spacing=4, homogeneous=True)
            for name in names:
                flow.add(_button(self.name_of(name), lambda n=name: apply(n)))
            scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_height=min(230, int(self.pad.size[1] * .3)), min_content_width=min(560, int(self.pad.size[0] * .46)))
            scrolled.add(flow)
            stack.add_named(scrolled, tab)
        self._page(title, _choice([("replace", _("joy_replace")), ("with", _("joy_with")), ("then", _("joy_then"))], "replace", lambda v: how.__setitem__(0, v)),
                   _choice([("pad", _("joystick")), ("mouse", _("joy_mouse_tab")), ("keys", _("joy_keyboard"))], "pad", stack.set_visible_child_name), stack,
                   _choice([(m, _("joy_" + m)) for m in MODES], control["mode"], lambda m: control.update(mode=m)), _button(_("joy_done"), self._show_tools, main=True))
        show()

    def _choose(self, index):
        self.chosen = index
        self._show_tools()
        self.area.queue_draw()

    def _edit_finger(self, kind, x, y, finger):
        hand = self._hand
        if kind == "down":
            hand[finger] = (x, y)
            if len(hand) == 2 and self.chosen is not None:  # two fingers: closer or apart
                hand["pinch"] = self._apart(), self.pad.controls[self.chosen]["size"]
                return
            if self.chosen is not None and math.dist((x, y), self._corner()) < 30:
                hand["corner"] = True
                return
            found = self.pad.at(x, y)
            if found != self.chosen:
                self._choose(found)
            if found is not None:
                bx, by = self.pad.boxes[found][:2]
                hand["grip"] = bx - x, by - y
        elif kind == "move" and finger in hand:
            hand[finger] = (x, y)
            if self.chosen is None:
                return
            if "pinch" in hand:
                apart, size = hand["pinch"]
                self._resize(size * self._apart() / max(1, apart))
            elif "corner" in hand:
                bx, by = self.pad.boxes[self.chosen][:2]
                self._resize(max(x - bx, y - by) * 2 / self.pad.unit / self.pad.scale)
            elif "grip" in hand:
                self._redraw(self.chosen, 40)
                self.pad.move(self.chosen, x + hand["grip"][0], y + hand["grip"][1], SNAP if self.config["joy_snap"] else 0)
                self._redraw(self.chosen, 40)
        elif kind == "up":
            hand.pop(finger, None)
            if "pinch" in hand or "corner" in hand:
                self.app.later(0, lambda: self.editing and self._show_tools())  # the size is also on the slider
            for what in ("pinch", "corner", "grip"):
                hand.pop(what, None)

    def _apart(self):
        points = [v for k, v in self._hand.items() if k not in ("pinch", "corner", "grip")][:2]
        return math.dist(*points) if len(points) == 2 else 1

    def _corner(self):
        x, y, w, h = self.pad.boxes[self.chosen]
        return x + w / 2 + HANDLE * .6, y + h / 2 + HANDLE * .6

    # ---- names ------------------------------------------------------------------------

    def _does(self, does):
        return "W A S D" if does == "wasd" else _({"left": "joy_left", "right": "joy_right", "mouse": "joy_pointer", "arrows": "joy_arrows", "hat": "joy_cross"}[does])

    def name_of(self, name):
        if name in NAMES:
            return _(NAMES[name])
        kind, _colon, what = name.partition(":")
        return self._pad_label(what) if kind == "pad" else self.app.window.macro_name([name])

    def _pad_label(self, what):
        return ARROWS.get(what) or gamepad.LABELS[self.config["joy_style"]].get(what, what)

    def describe(self, control):
        if control["kind"] != "button":
            return self._does(control["does"])
        return "  →  ".join(" + ".join(self.name_of(n) for n in step) for step in control["does"])

    def _short(self, control):
        """What is written on a button."""
        if control.get("label"):
            return control["label"]
        does = control["does"]
        if len(does) != 1:
            return "⋯" if len(does) else ""
        names = [self._pad_label(n[4:]) if n.startswith("pad:") else n if ":" in n else self.app.window.macro_name([n]) for n in does[0]]
        return "+".join(names)

    # ---- drawing --------------------------------------------------------------------------

    def _draw(self, _widget, cr):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, .45 if self.editing else 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        (width, height), unit, config = self.pad.size, self.pad.unit, self.config
        seen = 1 if self.editing else config["joy_opacity"] / 100
        if config["joy_place"] != "over":
            # a game that did not move shows through as much as the user wants; beside it there is less to see, so the panel is stronger
            cr.set_source_rgba(*theme.rgb(theme.colors(config)["background"]), min(1, seen + .4) if self.app.arranger.fitted else seen)
            column, strip = COLUMN * unit * self.pad.scale, STRIP * unit * self.pad.scale
            for part in ((0, 0, column, height), (width - column, 0, column, height)) if config["joy_place"] == "sides" else ((0, height - strip, width, strip),):
                cr.rectangle(*part)
            cr.fill()
        if self.editing and config["joy_snap"]:
            self._draw_grid(cr, width, height, unit)
        colors = {part: theme.rgb(config["joy_colors"].get(part, color)) for part, color in COLORS.items()}
        left, top, right, bottom = cr.clip_extents()
        cr.translate(*self._jolt)
        for index, (control, (x, y, w, h)) in enumerate(zip(self.pad.controls, self.pad.boxes)):
            far = w if control["kind"] == "stick" else w * .7
            if x + far < left or x - far > right or y + far < top or y - far > bottom:
                continue
            cr.push_group()
            mine = dict(colors, line=CHOSEN if index == self.chosen else EDIT, text=CHOSEN if index == self.chosen else EDIT) if self.editing else colors
            {"stick": self._draw_stick, "dpad": self._draw_cross, "button": self._draw_button}[control["kind"]](cr, index, control, x, y, w, h, mine)
            cr.pop_group_to_source()
            cr.paint_with_alpha(seen)
        if self.chosen is not None and self.editing:
            self._draw_arrows(cr)

    def _body(self, cr, colors, pressed, width):
        """Fills and outlines the path that is there."""
        cr.set_source_rgba(*(colors["press"] if pressed else colors["fill"]), .62 if pressed else self.config["joy_fill"] / 100)
        cr.fill_preserve()
        cr.set_source_rgba(*(colors["press"] if pressed else colors["line"]), 1)
        cr.set_line_width(width)
        cr.stroke()

    def _draw_stick(self, cr, index, control, x, y, w, _h, colors):
        radius, pressed = w / 2, self.pad.pressed(index)
        held = next((f for f in self.pad.fingers.values() if f.get("index") == index), None)
        if held and self.config["joy_stick"] == "floating":
            x, y = held["middle"]
        cr.arc(x, y, radius - 1.5, 0, 2 * math.pi)
        self._body(cr, colors, False, max(1.5, w * .012))
        tilt = self.pad.sticks.get(index, (0, 0))
        cx, cy = x + tilt[0] * radius * .55, y + tilt[1] * radius * .55
        cr.arc(cx, cy, radius * .46, 0, 2 * math.pi)
        self._body(cr, colors, pressed, max(2, w * .018))
        if held and held["click"]:
            cr.arc(cx, cy, radius * .60, 0, 2 * math.pi)
            cr.set_source_rgb(*colors["press"])
            cr.set_line_width(max(2, w * .03))
            cr.stroke()
        text = {"left": "L", "right": "R", "wasd": "WASD"}.get(control["does"])
        if text:
            self._text(cr, text, cx, cy, radius * .34, (*colors["text"], .8), radius * .8)
        elif control["does"] == "mouse":
            cr.move_to(cx - radius * .10, cy - radius * .18)
            for dx, dy in ((-.10, .14), (-.02, .06), (.05, .19), (.10, .165), (.04, .04), (.14, .03)):
                cr.line_to(cx + radius * dx, cy + radius * dy)
            cr.close_path()
            cr.set_source_rgba(*colors["text"], .9)
            cr.fill()
        else:
            self._arrow_heads(cr, cx, cy, radius * .30, radius * .09, colors["text"], .8)

    @staticmethod
    def _arrow_heads(cr, x, y, far, size, color, alpha):
        cr.set_source_rgba(*color, alpha)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            cr.move_to(x + dx * far, y + dy * far)
            cr.line_to(x + dx * (far - size) + dy * size, y + dy * (far - size) + dx * size)
            cr.line_to(x + dx * (far - size) - dy * size, y + dy * (far - size) - dx * size)
            cr.close_path()
        cr.fill()

    def _draw_cross(self, cr, index, _control, x, y, w, _h, colors):
        """"disc" is a round pad with a cross in relief; "arms" are four keys that point to the middle."""
        now, r, line = self.pad.crosses.get(index, (False,) * 4), w / 2, max(1.5, w * .012)
        arms = self.config["joy_cross"] == "arms"
        if not arms:
            cr.arc(x, y, r - 1.5, 0, 2 * math.pi)
            self._body(cr, colors, False, line)
            t, e = r * .30, r * .86
            cr.new_path()
            for px, py in ((-t, -e), (t, -e), (t, -t), (e, -t), (e, t), (t, t), (t, e), (-t, e), (-t, t), (-e, t), (-e, -t), (-t, -t)):
                cr.line_to(x + px, y + py)
            cr.close_path()
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            self._body(cr, colors, False, line * 1.4)
        for pressed, turn in zip(now, (0, math.pi, -math.pi / 2, math.pi / 2)):
            if not arms and not pressed:
                continue
            cr.save()
            cr.translate(x, y)
            cr.rotate(turn)
            t, near, far = (r * .31, r * .16, r * .97) if arms else (r * .30, r * .05, r * .86)
            cr.new_path()
            for px, py in ((0, -near), (t, -near - t), (t, -far), (-t, -far), (-t, -near - t)):
                cr.line_to(px, py)
            cr.close_path()
            cr.set_line_join(cairo.LINE_JOIN_ROUND)
            self._body(cr, colors, pressed, line * 1.4)
            cr.restore()
        if arms and self.editing:
            cr.arc(x, y, r - 1.5, 0, 2 * math.pi)
            cr.set_source_rgba(*colors["line"], .35)
            cr.set_line_width(1)
            cr.stroke()
        self._arrow_heads(cr, x, y, r * .74, r * .13, colors["text"], .9)

    def _draw_button(self, cr, index, control, x, y, w, h, colors):
        pressed, does = self.pad.pressed(index), control["does"]
        if control["shape"] == "wide":
            theme.rounded(cr, x - w / 2 + 1.5, y - h / 2 + 1.5, w - 3, h - 3, h * .36)
        else:
            cr.arc(x, y, w / 2 - 1.5, 0, 2 * math.pi)
        self._body(cr, colors, pressed, max(1.5, h * .035))
        only = does[0][0] if len(does) == 1 and len(does[0]) == 1 else ":".join(does[0]) if len(does) == 1 else ""
        color = colors["text"]
        face = FACES[self.config["joy_style"]].get(only[4:]) if only.startswith("pad:") else None
        if face and self.config["joy_faces"] and not self.editing and not pressed:
            color = theme.rgb(face)
        if not self._sign(cr, only, x, y, h * .20, color):
            self._text(cr, self._short(control), x, y, h * (.46 if len(self._short(control)) < 3 else .34), (*color, 1), w * .78)
        if control["mode"] != "hold":  # a dot for what stays on, two for what repeats
            cr.set_source_rgba(*colors["text"], .9)
            for dot in (0,) if control["mode"] == "toggle" else (-.05, .05):
                cr.arc(x + dot * w, y + h * .34, h * .03, 0, 2 * math.pi)
                cr.fill()

    @staticmethod
    def _sign(cr, name, x, y, s, color):
        """The buttons that have a picture instead of a letter."""
        cr.set_source_rgb(*color)
        cr.set_line_width(max(1.5, s * .2))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        if name == "pad:MENU":
            for row in (-.6, 0, .6):
                cr.move_to(x - s * .8, y + row * s)
                cr.line_to(x + s * .8, y + row * s)
        elif name == "pad:VIEW":
            cr.rectangle(x - s * .85, y - s * .75, s * 1.1, s * 1.0)
            cr.move_to(x + s * .55, y - s * .25)
            for px, py in ((.85, -.25), (.85, .75), (-.25, .75), (-.25, .5)):
                cr.line_to(x + px * s, y + py * s)
        elif name == "pad:GUIDE":  # a house: the way out of the game
            cr.move_to(x - s * .95, y + s * .05)
            cr.line_to(x, y - s * .85)
            cr.line_to(x + s * .95, y + s * .05)
            cr.move_to(x - s * .62, y - s * .10)
            for px, py in ((-.62, .80), (.62, .80), (.62, -.10)):
                cr.line_to(x + px * s, y + py * s)
        elif name == "pad:GUIDE:pad:A":
            for dot in (-.75, 0, .75):
                cr.new_sub_path()
                cr.arc(x + dot * s, y, s * .16, 0, 2 * math.pi)
            cr.fill()
        elif name == "tux:menu":  # two sliders
            for row, at in ((-.42, .35), (.42, -.35)):
                cr.move_to(x - s * .9, y + row * s)
                cr.line_to(x + s * .9, y + row * s)
                cr.new_sub_path()
                cr.arc(x + at * s, y + row * s, s * .22, 0, 2 * math.pi)
        elif name == "tux:keyboard":
            theme.rounded(cr, x - s, y - s * .6, 2 * s, 1.2 * s, s * .2)
            for px, py in ((-.55, -.2), (0, -.2), (.55, -.2)):
                cr.move_to(x + px * s, y + py * s)
                cr.line_to(x + px * s + .01, y + py * s)
            cr.move_to(x - s * .4, y + s * .22)
            cr.line_to(x + s * .4, y + s * .22)
        elif name.startswith("mouse:"):
            what = name[6:]
            theme.rounded(cr, x - s * .6, y - s * .95, s * 1.2, s * 1.9, s * .6)
            cr.move_to(x - s * .6, y - s * .15)
            cr.line_to(x + s * .6, y - s * .15)
            cr.move_to(x, y - s * .95)
            cr.line_to(x, y - s * .15)
            cr.stroke()
            if what in ("left", "right"):
                cr.rectangle(x - s * .5 if what == "left" else x + s * .06, y - s * .8, s * .44, s * .6)
                cr.fill()
            else:
                cr.arc(x, y - s * .5, s * .22, 0, 2 * math.pi)
                cr.fill()
                if what != "middle":
                    way = -1 if what in ("wheel_up", "back") else 1
                    cr.move_to(x - s * .28, y + s * (.35 - way * .14))
                    cr.line_to(x, y + s * (.35 + way * .14))
                    cr.line_to(x + s * .28, y + s * (.35 - way * .14))
        else:
            return False
        cr.stroke()
        return True

    def _draw_arrows(self, cr):
        """The control that is moving has arrows to the four sides, and a corner to pull."""
        x, y, w, h = self.pad.boxes[self.chosen]
        cr.set_source_rgb(*CHOSEN)
        for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            px, py, s = x + dx * (w / 2 + 12), y + dy * (h / 2 + 12), 11
            cr.move_to(px + dx * s, py + dy * s)
            cr.line_to(px + dy * s * .8, py + dx * s * .8)
            cr.line_to(px - dy * s * .8, py - dx * s * .8)
            cr.close_path()
        cr.fill()
        cx, cy = self._corner()
        cr.arc(cx, cy, HANDLE, 0, 2 * math.pi)
        cr.fill()
        cr.set_source_rgb(.05, .12, .07)
        cr.set_line_width(2.4)
        cr.move_to(cx - 5, cy - 5)
        cr.line_to(cx + 5, cy + 5)
        for px, py, ax, ay in ((5, 5, -6, 0), (5, 5, 0, -6), (-5, -5, 6, 0), (-5, -5, 0, 6)):
            cr.move_to(cx + px + ax, cy + py + ay)
            cr.line_to(cx + px, cy + py)
        cr.stroke()

    @staticmethod
    def _draw_grid(cr, width, height, unit):
        cr.set_source_rgba(1, 1, 1, .10)
        cr.set_line_width(1)
        step = SNAP * 2 * unit
        for side in (1, -1):  # each half counts from its own edge
            for n in range(int(width / 2 / step) + 1):
                x = n * step if side > 0 else width - n * step
                cr.move_to(x, 0)
                cr.line_to(x, height)
        for n in range(int(height / step) + 1):
            cr.move_to(0, height - n * step)
            cr.line_to(width, height - n * step)
        cr.stroke()

    @staticmethod
    def _text(cr, text, cx, cy, size, color, room):
        if not text:
            return
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription("Sans Bold")
        font.set_absolute_size(size * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        box = layout.get_pixel_extents()[1]
        if box.width > room:
            font.set_absolute_size(size * room / box.width * Pango.SCALE)
            layout.set_font_description(font)
            box = layout.get_pixel_extents()[1]
        cr.set_source_rgba(*color)
        cr.move_to(cx - box.width / 2 - box.x, cy - box.height / 2 - box.y)
        PangoCairo.show_layout(cr, layout)
        cr.new_path()


def _rectangle(x, y, width, height):
    rectangle = Gdk.Rectangle()
    rectangle.x, rectangle.y, rectangle.width, rectangle.height = (round(v) for v in (x, y, width, height))
    return rectangle
