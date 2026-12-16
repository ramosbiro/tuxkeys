"""The keyboard window: drawing, touch, mouse and placement."""
import math

import cairo
import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango, PangoCairo  # noqa: E402

try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ValueError, ImportError):
    GtkLayerShell = None

from . import emoji, geometry, theme, xkb  # noqa: E402
from .geometry import Key  # noqa: E402
from .i18n import _  # noqa: E402
from .keycodes import KEYS  # noqa: E402
from .scroller import SLOP, Scroller, draw_emoji  # noqa: E402

HANDLE = 22                       # grip of the compact keyboard
LONG_PRESS = 450                  # ms
EMOJI_ROW, SHORT_ROW = .86, .74   # height of these rows compared with a letter row
SYMBOLS = "←↑↓→❖⌫⇧☰↵␣"


def layer_shell_available():
    return bool(GtkLayerShell and GtkLayerShell.is_supported())


class KeyboardWindow(Gtk.Window):
    def __init__(self, app, board, source, config):
        super().__init__(title="TuxKeys", application=app, decorated=False, resizable=True, skip_taskbar_hint=True, skip_pager_hint=True, accept_focus=False, focus_on_map=False)
        self.app, self.board, self.source, self.config = app, board, source, config
        self.layouts, self.current = source.read()
        self.inserter = emoji.Inserter(board.device)
        self.keys, self.actions, self.scrolls = [], {}, {}
        self.drag, self.timer, self.gliding = None, 0, None
        self.panel, self.tab = False, 1   # the emoji panel and its category
        self.strip, self.grid = Scroller(vertical=False), Scroller(vertical=True)
        self.unit, self._image = 40, (None, None)
        self.layered = layer_shell_available()
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        if self.layered:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_namespace(self, "tuxkeys")
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.TOP)
            GtkLayerShell.set_keyboard_mode(self, GtkLayerShell.KeyboardMode.NONE)
        else:
            self.set_type_hint(Gdk.WindowTypeHint.DOCK)
            self.set_keep_above(True)
            self.stick()
        self.style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.area = Gtk.DrawingArea()
        mask = Gdk.EventMask
        self.area.add_events(mask.BUTTON_PRESS_MASK | mask.BUTTON_RELEASE_MASK | mask.TOUCH_MASK | mask.BUTTON1_MOTION_MASK | mask.SCROLL_MASK | mask.SMOOTH_SCROLL_MASK)
        for signal, handler in (("draw", self._draw), ("button-press-event", self._button), ("button-release-event", self._button), ("motion-notify-event", self._motion),
                                ("touch-event", self._touch), ("scroll-event", self._wheel)):
            self.area.connect(signal, handler)
        self.area.connect("size-allocate", lambda *_a: self._measure())
        self.add(self.area)
        self.connect("hide", lambda *_a: self._hidden())
        self.connect("delete-event", lambda *_a: self.hide() or True)
        Gdk.Keymap.get_for_display(self.get_display()).connect("state-changed", lambda *_a: self.area.queue_draw())
        self.place()

    # ---- placement -------------------------------------------------------

    def _monitor(self):
        display = self.get_display()
        monitor = display.get_monitor_at_window(self.get_window()) if self.get_window() else None
        return (monitor or display.get_primary_monitor() or display.get_monitor(0)).get_geometry()

    def restyle(self):
        """After any change of look. Cheap enough to follow a slider."""
        colors = theme.colors(self.config)
        self.style.load_from_data("""
            popover.tuxkeys, popover.tuxkeys > arrow {{ background: {key}; color: {text}; border: 1px solid {line}; border-radius: 12px; box-shadow: none; }}
            popover.tuxkeys label {{ color: {text}; }}
            popover.tuxkeys button {{ background: {key}; color: {text}; border: 1px solid {line}; border-radius: 8px; box-shadow: none; text-shadow: none; min-height: 36px; }}
            popover.tuxkeys button:hover, popover.tuxkeys button:active {{ background: {special}; }}
            popover.tuxkeys button.on {{ background: alpha({accent}, .18); border-color: {accent}; }}
        """.format(**colors).encode())
        self.area.queue_draw()

    def place(self):
        config = self.config
        self.restyle()
        screen, full = self._monitor(), config["full_width"]
        height = screen.height * config["height"] / 100
        width = screen.width if full else min(screen.width, round(height * 2.45))
        if full:
            height = min(height, width * .46)  # portrait screens: keys stay squarish
        if config["emoji_row"]:
            height *= 1 + EMOJI_ROW / (5 + SHORT_ROW)
        if not config["function_row"]:
            height *= 1 - SHORT_ROW / (5 + SHORT_ROW)
        height = round(min(height, screen.height * .72)) + (0 if full else HANDLE)
        x, y = (0, 0) if full else config["position"] or [(screen.width - width) // 2, 24]
        self.position = [max(0, min(x, screen.width - width)), max(0, min(y, screen.height - height))]
        self.area.set_size_request(1, height)
        if self.layered:
            edge = GtkLayerShell.Edge
            GtkLayerShell.set_anchor(self, edge.BOTTOM, True)
            GtkLayerShell.set_anchor(self, edge.LEFT, True)
            GtkLayerShell.set_anchor(self, edge.RIGHT, full)
            self._margins()
            GtkLayerShell.set_exclusive_zone(self, height if full and config["reserve_space"] else 0)
            self.set_size_request(-1 if full else width, height)
            self.resize(1 if full else width, height)
        else:
            self.set_size_request(width, height)
            self.resize(width, height)
            self._move(screen, height)
        self._measure()
        self.area.queue_draw()

    def _margins(self):
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.LEFT, self.position[0])
        GtkLayerShell.set_margin(self, GtkLayerShell.Edge.BOTTOM, self.position[1])

    def _move(self, screen=None, height=None):
        screen, height = screen or self._monitor(), height or self.get_allocated_height()
        self.move(screen.x + self.position[0], screen.y + screen.height - height - self.position[1])

    # ---- layout ----------------------------------------------------------

    def refresh_layout(self):
        """Called by a timer while visible: the desktop may have switched layouts."""
        if self.get_visible():
            state = self.source.read()
            if state != (self.layouts, self.current):
                self.layouts, self.current = state
                self._measure()
                self.area.queue_draw()
                self.app.layouts_changed()
        return True

    @property
    def layout(self):
        return self.layouts[min(self.current, len(self.layouts) - 1)] if self.layouts else ("us", "")

    def next_layout(self):
        if len(self.layouts) > 1 and self.source.can_switch:
            self.switch_layout((self.current + 1) % len(self.layouts))
        else:
            self.open_layouts()

    def switch_layout(self, index):
        self.source.switch(index)
        GLib.timeout_add(120, lambda: self.refresh_layout() and False)

    def _measure(self):
        """Turn the 1600-unit rows into rectangles."""
        config = self.config
        width, height = self.area.get_allocated_width(), self.area.get_allocated_height()
        top = 0 if config["full_width"] else HANDLE
        pad = max(2, round(height * .012))
        inner = width - 2 * pad
        rows = geometry.rows(geometry.standard_for(self.layout[0]), config["function_row"])
        weights = [SHORT_ROW] * config["function_row"] + [1] * 5
        strip = EMOJI_ROW if config["emoji_row"] or self.panel else 0
        self.unit = (height - top - 2 * pad) / (sum(weights) + strip)
        y = top + pad
        self.keys = []
        if strip:
            line = self.unit * strip
            button = inner * 100 / 1600
            if self.panel:
                for index, sign in enumerate(emoji.TABS):
                    w = (inner - button) / len(emoji.TABS)
                    self.keys.append((pad + index * w, y, w, line, Key(f"@tab:{index}", 0, "tab", sign)))
            else:
                self.strip.place(pad, y, inner - button, line, max(line * 1.05, 40))
            self.keys.append((pad + inner - button, y, button, line, Key("@panel", 0, "action", "keyboard" if self.panel else "emoji")))
            y += line
        if self.panel:
            side, rest = inner * 130 / 1600, height - pad - y
            self.grid.place(pad, y + 2, inner - side, rest - 2, max(self.unit * 1.02, 44))
            for index, key in enumerate((Key("BACKSPACE", 0, "func", "⌫"), Key("SPACE", 0, "func", "␣"), Key("ENTER", 0, "func", "↵"))):
                self.keys.append((pad + inner - side, y + index * rest / 3, side, rest / 3, key))
            return
        for row, weight in zip(rows, weights):
            x, line = pad, self.unit * weight
            for key in row:
                w = inner * key.weight / 1600
                self.keys.append((x, y, w, line, key))
                x += w
            y += line

    def _key_at(self, x, y):
        return next((hit for hit in self.keys if hit[0] <= x < hit[0] + hit[2] and hit[1] <= y < hit[1] + hit[3]), None)

    # ---- emoji -----------------------------------------------------------

    def refresh_emoji(self):
        """Not while typing: the row must not move under the finger."""
        groups, recent = emoji.data()["groups"], self.config["recent_emoji"]
        self.strip.show(recent[:12] + [e for e in groups[0] + groups[1][:48] if e not in recent[:12]])

    def _show_tab(self, tab):
        if tab == 0 and not self.config["recent_emoji"]:
            tab = 1
        self.tab = tab
        self.grid.show(self.config["recent_emoji"] if tab == 0 else emoji.data()["groups"][tab - 1])

    def toggle_panel(self):
        self.panel = not self.panel
        self.board.cancel()
        if self.panel:
            self._show_tab(0 if len(self.config["recent_emoji"]) > 8 else 1)
        else:
            self.refresh_emoji()
        self._measure()

    def _insert(self, text):
        self.inserter.insert(text)
        emoji.remember(self.config, text)

    def _open_tones(self, scroller, index, x, y):
        choices = [e for e in [scroller.items[index]] + emoji.tones(scroller.items[index])]
        flow = Gtk.Grid(row_spacing=4, column_spacing=4, border_width=8)
        for position, choice in enumerate(choices):
            button = Gtk.Button(label=choice)
            button.get_child().set_markup(f'<span font="{round(self.unit * .42)}px">{choice}</span>')
            button.connect("clicked", lambda _b, e=choice: (popover.popdown(), self._insert(e)))
            # 25 combinations of a couple fit a 5 by 5 square, under the neutral one
            flow.attach(button, (position - 1) % 5 + 1 if position else 0, (position - 1) // 5 if position else 0, 1, 1)
        popover = self._popover((x, y, 1, 1), flow)

    # ---- input -----------------------------------------------------------

    def _button(self, _widget, event):
        if event.get_source_device().get_source() == Gdk.InputSource.TOUCHSCREEN:
            return True  # already handled as touch
        if event.type == Gdk.EventType.BUTTON_PRESS:
            self._down(event.x, event.y, "mouse", event.button == 3)
        elif event.type == Gdk.EventType.BUTTON_RELEASE:
            self._up("mouse")
        return True

    def _motion(self, _widget, event):
        self._moved(event.x, event.y, "mouse")
        return True

    def _touch(self, _widget, event):
        pointer = event.get_event_sequence()
        pointer = str(hash(pointer)) if pointer else "touch"
        known, x, y = event.get_coords()
        if event.type == Gdk.EventType.TOUCH_BEGIN and known:
            self._down(x, y, pointer)
        elif event.type == Gdk.EventType.TOUCH_UPDATE:
            self._moved(x, y, pointer)
        elif event.type in (Gdk.EventType.TOUCH_END, Gdk.EventType.TOUCH_CANCEL):
            self._up(pointer)
        return True

    def _wheel(self, _widget, event):
        scroller = self._scroller_at(event.x, event.y)
        if scroller:
            smooth, dx, dy = event.get_scroll_deltas()
            if not smooth:
                dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.LEFT: -1}.get(event.direction, 1)
            scroller.scroll((dx + dy) * scroller.cell)
            self.area.queue_draw()
        return True

    def _scroller_at(self, x, y):
        active = self.grid if self.panel else self.strip if self.config["emoji_row"] else None
        return active if active and active.contains(x, y) else None

    def _wait(self, action, *arguments):
        self._forget_timer()

        def run():
            self.timer = 0
            action(*arguments)
            self.area.queue_draw()
            return False
        self.timer = GLib.timeout_add(LONG_PRESS, run)

    def _forget_timer(self):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = 0

    def _down(self, x, y, pointer, secondary=False):
        if not self.config["full_width"] and y < HANDLE:
            self.drag = (pointer, x, y)
            return
        scroller = self._scroller_at(x, y)
        if scroller:
            self.gliding = None
            scroller.grab(x, y)
            index = scroller.item_at(x, y)
            self.scrolls[pointer] = [scroller, index, x, y, False]
            if index is not None and emoji.tones(scroller.items[index]):
                self._wait(self._long_emoji, pointer)
        else:
            hit = self._key_at(x, y)
            if not hit:
                return
            key = hit[4]
            if key.kind in ("action", "tab"):
                self.actions[pointer] = key.name
                if key.name == "@layout":
                    if secondary:
                        self._long_layout(pointer)
                    else:
                        self._wait(self._long_layout, pointer)
            else:
                self.board.press(key.name, pointer)
        self.area.queue_draw()

    def _long_layout(self, pointer):
        if self.actions.pop(pointer, None):
            self.open_layouts()

    def _long_emoji(self, pointer):
        state = self.scrolls.pop(pointer, None)
        if state:
            self._open_tones(state[0], state[1], state[2], state[3])

    def _moved(self, x, y, pointer):
        if self.drag and self.drag[0] == pointer:
            self._dragged(x, y)
            return
        state = self.scrolls.get(pointer)
        if state:
            if not state[4] and math.hypot(x - state[2], y - state[3]) > SLOP:
                state[4] = True
                self._forget_timer()
            if state[4]:
                state[0].drag(x, y)
                self.area.queue_draw()

    def _up(self, pointer):
        if self.drag and self.drag[0] == pointer:
            self.drag = None
            self.config.change(position=self.position)
            return
        self._forget_timer()
        action, state = self.actions.pop(pointer, None), self.scrolls.pop(pointer, None)
        if state:
            scroller, index, _x, _y, moved = state
            if moved and scroller.drop():
                self.gliding = scroller
                self.area.add_tick_callback(self._glide)
            elif not moved and index is not None:
                self._insert(scroller.items[index])
        elif action and action.startswith("@tab:"):
            self._show_tab(int(action[5:]))
        elif action:
            {"@layout": self.next_layout, "@size": self.toggle_width, "@settings": self.app.open_settings, "@hide": self.hide, "@panel": self.toggle_panel}[action]()
        else:
            self.board.release(pointer)
        self.area.queue_draw()

    def _glide(self, _widget, _clock):
        moving = self.gliding is not None and self.gliding.glide()
        if not moving:
            self.gliding = None
        self.area.queue_draw()
        return moving

    def _dragged(self, x, y):
        screen = self._monitor()
        width, height = self.get_allocated_width(), self.get_allocated_height()
        self.position = [round(max(0, min(self.position[0] + x - self.drag[1], screen.width - width))), round(max(0, min(self.position[1] - (y - self.drag[2]), screen.height - height)))]
        if self.layered:
            self._margins()
        else:
            self._move(screen, height)

    def _hidden(self):
        self.drag, self.gliding, self.actions, self.scrolls = None, None, {}, {}
        self._forget_timer()
        self.board.cancel()
        if self.panel:
            self.toggle_panel()

    def toggle_width(self):
        self.config.change(full_width=not self.config["full_width"])
        self.place()

    def _popover(self, where, content):
        popover = Gtk.Popover.new(self.area)
        popover.get_style_context().add_class("tuxkeys")
        rectangle = Gdk.Rectangle()
        rectangle.x, rectangle.y, rectangle.width, rectangle.height = (round(v) for v in where)
        popover.set_pointing_to(rectangle)
        popover.set_position(Gtk.PositionType.TOP)
        popover.add(content)
        content.show_all()
        popover.connect("closed", lambda p: GLib.idle_add(p.destroy))
        popover.popup()
        return popover

    def open_layouts(self):
        """The layouts in use, and the way to all the others."""
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4, border_width=8)
        for index, pair in enumerate(self.layouts):
            button = Gtk.Button(label=xkb.display_name(*pair))
            if index == self.current:
                button.get_style_context().add_class("on")
            button.connect("clicked", lambda _b, i=index: (popover.popdown(), self.switch_layout(i)))
            column.pack_start(button, False, False, 0)
        more = Gtk.Button(label=_("add_layout") + "…")
        more.connect("clicked", lambda _b: (popover.popdown(), self.app.open_settings("layouts")))
        column.pack_start(more, False, False, 0)
        x, y, w, _h, _key = next(hit for hit in self.keys if hit[4].name == "@layout")
        popover = self._popover((x, y, w, 1), column)

    # ---- drawing ---------------------------------------------------------

    def _legend(self, key, marks, shift, altgr, caps):
        """(center, top right, bottom right, is a dead key)."""
        levels = marks.get(KEYS[key.name])
        if not levels:
            return "", "", "", False
        base, upper, third, fourth = levels
        letter = base.text.upper() == upper.text and base.text != upper.text and len(base.text) == 1
        if altgr:
            mark = fourth if shift and fourth.text else third
            return mark.text, "", "", mark.dead
        if letter:
            extra = third.text if third.text != base.text else ""
            return (upper if shift != caps else base).text, "", extra, False
        if shift and upper.text:
            return upper.text, "", "", upper.dead
        return base.text, upper.text if upper.text != base.text else "", third.text if third.text not in (base.text, upper.text) else "", base.dead

    def _background(self, cr, width, height, colors):
        config, alpha = self.config, self.config["opacity"] / 100
        theme.rounded(cr, 0, 0, width, height, 0 if config["full_width"] else 14)
        if config["fill"] == "image" and config["image"]:
            wanted = (config["image"], width, height)
            if self._image[0] != wanted:
                try:
                    picture = GdkPixbuf.Pixbuf.new_from_file(config["image"])
                    ratio = max(width / picture.get_width(), height / picture.get_height())
                    self._image = (wanted, picture.scale_simple(math.ceil(picture.get_width() * ratio), math.ceil(picture.get_height() * ratio), GdkPixbuf.InterpType.BILINEAR))
                except GLib.Error:
                    self._image = (wanted, None)
            picture = self._image[1]
            if picture:
                cr.save()
                cr.clip()
                Gdk.cairo_set_source_pixbuf(cr, picture, (width - picture.get_width()) / 2, (height - picture.get_height()) / 2)
                cr.paint_with_alpha(alpha)
                cr.restore()
                return
        if config["fill"] == "gradient":
            pattern = cairo.LinearGradient(0, 0, width, height)
            pattern.add_color_stop_rgba(0, *colors["background"], alpha)
            pattern.add_color_stop_rgba(1, *colors["background2"], alpha)
            cr.set_source(pattern)
        else:
            cr.set_source_rgba(*colors["background"], alpha)
        cr.fill()

    def _draw(self, _widget, cr):
        config = self.config
        colors = {part: theme.rgb(value) for part, value in theme.colors(config).items()}
        width, height, scale = self.area.get_allocated_width(), self.area.get_allocated_height(), self.area.get_scale_factor()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        self._background(cr, width, height, colors)
        if not config["full_width"]:
            theme.rounded(cr, width / 2 - 28, HANDLE / 2 - 1, 56, 4, 2)
            cr.set_source_rgba(*colors["soft"], .8)
            cr.fill()
        marks = xkb.labels(*self.layout) or xkb.labels("us")
        wanted = self.board.wanted()
        modifiers = ("LEFTSHIFT" in wanted, "RIGHTALT" in wanted, Gdk.Keymap.get_for_display(self.get_display()).get_caps_lock_state())
        touched = None
        for hit in self.keys:
            if self._draw_key(cr, hit, colors, marks, wanted, modifiers, scale) and hit[4].kind == "char":
                touched = hit
        scroller = self.grid if self.panel else self.strip if config["emoji_row"] else None
        if scroller:
            pressed = next((s[1] for s in self.scrolls.values() if not s[4]), None)
            scroller.draw(cr, pressed, (*colors["accent"], .35), scale)
        if touched and config["enlarge"] and not self.panel:
            self._bubble(cr, touched, colors, marks, modifiers, width)
        if not self.board.device.ready:
            self._banner(cr, width, height, colors)

    def _draw_key(self, cr, hit, colors, marks, wanted, modifiers, scale):
        config = self.config
        x, y, w, h, key = hit
        gap = config["spacing"] / 2
        x, y, w, h = x + gap, y + gap, w - 2 * gap, h - 2 * gap
        pressed = self.board.is_pressed(key.name) or key.name in self.actions.values()
        on = self.board.canonical(key.name) in wanted or key.name == "CAPSLOCK" and modifiers[2] or key.name == f"@tab:{self.tab}"
        fill, alpha = colors["key" if key.kind == "char" else "special"], config["key_opacity"] / 100
        radius, edge = self.unit * config["corners"] / 100, config["border"]
        if key.kind != "tab" or on or pressed:
            if config["raised"]:
                depth = max(2, self.unit * .07)
                theme.rounded(cr, x, y + depth, w, h - depth, radius)
                cr.set_source_rgba(*(c * .55 for c in fill), alpha)
                cr.fill()
                h -= depth
                y += depth * .7 if pressed else 0
            theme.rounded(cr, x, y, w, h, radius)
            cr.set_source_rgba(*fill, alpha)
            cr.fill_preserve()
            if on or pressed:
                cr.set_source_rgba(*colors["accent"], .34 if pressed else .18)
                cr.fill_preserve()
            if on or edge:
                cr.set_source_rgba(*colors["accent" if on else "line"], 1 if on else alpha)
                cr.set_line_width(max(2, edge) if on else edge)
                cr.stroke()
            cr.new_path()
        if key.kind == "tab":
            draw_emoji(cr, key.legend, x + w / 2, y + h / 2, min(h * .52, w * .6), scale)
        elif key.kind == "action":
            self._icon(cr, key.legend, x + w / 2, y + h / 2, self.unit * .30, colors["text"])
        elif key.kind == "char":
            center, top, bottom, dead = self._legend(key, marks, *modifiers)
            top, bottom = top if config["show_shift"] else "", bottom if config["show_altgr"] else ""
            size, corner = self.unit * (.36 if len(center) < 3 else .22), self.unit * .20
            offset = 0 if not (top or bottom) or len(center) > 2 else -w * .08
            self._text(cr, center, x + w / 2 + offset, y + h / 2, size, colors["accent" if dead else "text"], w * .94)
            self._text(cr, top, x + w - corner * .95, y + corner * .95, corner, colors["soft"], w * .4)
            self._text(cr, bottom, x + w - corner * .95, y + h - corner * .95, corner, colors["soft"], w * .4)
        else:
            self._text(cr, key.legend, x + w / 2, y + h / 2, self.unit * (.36 if key.legend in SYMBOLS else .25), colors["text"], w * .92)
        return pressed

    def _bubble(self, cr, hit, colors, marks, modifiers, width):
        """The touched character, above the finger."""
        x, y, w, h, key = hit
        text = self._legend(key, marks, *modifiers)[0]
        if not text:
            return
        side = h * 1.35
        x, y = max(2, min(x + w / 2 - side / 2, width - side - 2)), max(2, y - side - 4)
        theme.rounded(cr, x, y, side, side, side * .22)
        cr.set_source_rgb(*colors["accent"])
        cr.fill()
        self._text(cr, text, x + side / 2, y + side / 2, side * .52, (0, 0, 0) if theme.is_light(theme.colors(self.config)["accent"]) else (1, 1, 1), side * .9)

    def _text(self, cr, text, cx, cy, size, color, room):
        if not text:
            return
        size *= self.config["letter_size"] / 100
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription(self.config["font"])
        if self.config["bold"]:
            font.set_weight(Pango.Weight.BOLD)
        font.set_absolute_size(size * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        logical = layout.get_pixel_extents()[1]
        if logical.width > room:
            font.set_absolute_size(size * room / logical.width * Pango.SCALE)
            layout.set_font_description(font)
            logical = layout.get_pixel_extents()[1]
        cr.set_source_rgb(*color)
        cr.move_to(cx - logical.width / 2 - logical.x, cy - logical.height / 2 - logical.y)
        PangoCairo.show_layout(cr, layout)

    @staticmethod
    def _icon(cr, name, cx, cy, s, color):
        turn = 2 * math.pi
        cr.save()
        cr.set_source_rgb(*color)
        cr.set_line_width(max(1.4, s * .13))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.translate(cx, cy)
        r = s * .62
        if name == "layout":  # globe
            cr.arc(0, 0, r, 0, turn)
            cr.move_to(-r, 0)
            cr.line_to(r, 0)
            cr.stroke()
            cr.save()
            cr.scale(.45, 1)
            cr.arc(0, 0, r, 0, turn)
            cr.restore()
        elif name == "size":  # double arrow
            cr.move_to(-r, 0)
            cr.line_to(r, 0)
            for side in (-1, 1):
                cr.move_to(side * r * .5, -r * .5)
                cr.line_to(side * r, 0)
                cr.line_to(side * r * .5, r * .5)
        elif name == "settings":  # sliders
            for y, knob in ((-r * .62, .35), (0, -.35), (r * .62, .2)):
                cr.move_to(-r, y)
                cr.line_to(r, y)
                cr.stroke()
                cr.arc(knob * r, y, s * .14, 0, turn)
                cr.fill()
        elif name == "hide":  # keyboard going down
            cr.rectangle(-r, -r * .85, 2 * r, r)
            cr.move_to(-r * .4, r * .5)
            cr.line_to(0, r * .9)
            cr.line_to(r * .4, r * .5)
        elif name == "keyboard":
            cr.rectangle(-r * 1.15, -r * .7, 2.3 * r, 1.4 * r)
            cr.move_to(-r * .5, r * .32)
            cr.line_to(r * .5, r * .32)
            for x in (-.7, -.23, .23, .7):
                cr.move_to(x * r, -r * .25)
                cr.line_to(x * r, -r * .25)
        elif name == "emoji":  # smile, in the color of the theme
            cr.arc(0, 0, r, 0, turn)
            cr.new_sub_path()
            cr.arc(0, r * .05, r * .52, .15 * math.pi, .85 * math.pi)
            for x in (-.34, .34):
                cr.move_to(x * r, -r * .25)
                cr.line_to(x * r, -r * .22)
        cr.stroke()
        cr.restore()

    def _banner(self, cr, width, height, colors):
        cr.set_source_rgba(*colors["background"], .88)
        cr.rectangle(0, height * .3, width, height * .34)
        cr.fill()
        self._text(cr, _("no_access"), width / 2, height * .41, height * .05, colors["text"], width * .94)
        self._text(cr, _("no_access_fix"), width / 2, height * .53, height * .04, colors["soft"], width * .94)
