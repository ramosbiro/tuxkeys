"""The keyboard window: drawing, touch, mouse and placement."""
import math
import os
import time
import unicodedata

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

from . import accents, clipboard, emoji, geometry, store, theme, voice, xkb  # noqa: E402
from .accounts import Accounts, NoKeyring  # noqa: E402
from .geometry import Key  # noqa: E402
from .i18n import _, language  # noqa: E402
from .keycodes import KEYS  # noqa: E402
from .words import Suggester, belongs  # noqa: E402
from .pad import Pad  # noqa: E402
from .scroller import SLOP, Cards, Scroller, Stickers, draw_emoji  # noqa: E402
from .sizer import Sizer  # noqa: E402

FRAME, HANDLE, EDGE = 12, 20, 9   # floating keyboard: room for the corner grips, top bar, other sides
CORNER, GRIPS = 34, 3000          # size of a corner grip, and for how long they show (ms)
PAD_SHARE, PAD_LEAST = .34, 350     # share of the keyboard for the touchpad; narrower than this, it gets half
LEAST_KEY, THUMB_PANE = 33, .37    # narrowest useful key in pixels; share of the screen for each thumb
LONG_PRESS = 400                  # ms, less than any key repeat delay
SLIDE = .18                       # seconds for the emoji to leave the bar
FORGET = 25                       # seconds after which a half-typed word is forgotten
PACE = 7                          # ms between the keys of a text written by the keyboard itself
TAP = 130                         # ms: after this a touched space bar is held, not tapped
EMOJI_ROW, SHORT_ROW = .86, .74   # height of these rows compared with a letter row
SYMBOLS = "←↑↓→❖⌫⇧☰↵␣⇤⇥⇇⇉"
TOOLS = (("full", "full"), ("float", "float"), ("split", "split"), ("one_hand", "hand"),
         ("resize", "resize"), ("edit", "edit"), ("undo", "undo"), ("game", "game"),
         ("joystick", "joystick"), ("touchpad", "pad"), ("pad_side", "pad_side"), ("clipboard", "clipboard"), ("stickers", "sticker"),
         ("voice", "mic"), ("accounts", "key"), ("on_top", "pin"), ("ghost", "ghost"), ("fit", "fit"), ("themes", "theme"), ("settings", "settings"), ("about", "heart"))
COLUMNS = -(-len(TOOLS) // 3)
EDIT = ((("HOME", "⇤"), ("UP", "↑"), ("END", "⇥"), ("@edit:all", "select_all"), ("@edit:copy", "copy")),
        (("LEFT", "←"), ("@edit:select", "select"), ("RIGHT", "→"), ("@edit:cut", "cut"), ("@edit:paste", "paste")),
        (("@edit:word_left", "⇇"), ("DOWN", "↓"), ("@edit:word_right", "⇉"), ("@edit:undo", "undo"), ("BACKSPACE", "⌫")))
ACCENTS = {"´": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", "¨": "\u0308", "ˇ": "\u030c", "¸": "\u0327", "˛": "\u0328", "˝": "\u030b", "˚": "\u030a", "˙": "\u0307", "¯": "\u0304", "˘": "\u0306"}
GAME = {**dict.fromkeys(("W", "A", "S", "D", "UP", "LEFT", "DOWN", "RIGHT"), 1),  # by position: ZQSD on a French keyboard
        **dict.fromkeys(("Q", "E", "R", "F", "SPACE", "LEFTSHIFT", "LEFTCTRL", "TAB", "ESC", "1", "2", "3", "4", "5"), .4)}
MOVES = ("HOME", "END", "UP", "DOWN", "LEFT", "RIGHT")


def layer_shell_available():
    return bool(GtkLayerShell and GtkLayerShell.is_supported())


class KeyboardWindow(Gtk.Window):
    def __init__(self, app, board, source, config):
        super().__init__(title="TuxKeys", application=app, decorated=False, resizable=True, skip_taskbar_hint=True, skip_pager_hint=True, accept_focus=False, focus_on_map=False)
        self.app, self.board, self.source, self.config = app, board, source, config
        self.layouts, self.current = source.read()
        self.clipboard = clipboard.Clipboard(board.device, config)
        self.keys, self.actions, self.scrolls = [], {}, {}
        self.drag, self.timer, self.gliding = None, 0, None
        self.grips, self.docking = 0, None   # timer of the corner grips; where the keyboard would dock
        self.panel, self.tab = None, 1   # None, "emoji", "clipboard", "tools" or "edit"; the emoji category
        self.selecting, self.sizer, self.space, self.symbols, self.level = False, None, None, False, geometry.WHOLE
        self._seen = self._ink = self._edge = 1
        self._banner_text, self._strokes = None, []
        self.ghosting = None    # [pointer, where it started, the value then, has it moved]
        self.strip, self.grid, self.cards = Scroller(vertical=False), Scroller(vertical=True), Cards()
        self.stickers = Stickers()
        self.pad, self.padded, self._spinning = Pad(app.mouse, app.touchpad, board.device, config, app.later), False, 0
        self.words, self.typed, self._typed_at, self._after_word = Suggester(config), "", 0, False
        self.listener, self.heard, self._sentence, self._said = voice.Listener(self._heard, self._listened), "", True, False
        self.accounts, self.kept, self.logins = Accounts(), [], None  # logins: the bar, given by the application
        self._dead, self.slots, self.offers, self._hidden_emoji, self._slide_from = "", (0, 0, 1, 1), [], 0 if config["emoji_open"] else 1, None
        self.unit, self._pad, self._image, self._awaited = 40, 0, (None, None), None
        self.over = None  # drawn above the keys, in window coordinates
        self._origin, self._size, self._raw = (0, 0), (1, 1), (0, 0)  # of the keyboard inside the window; where the finger is on the screen
        self.layered, self.drawn, self.free, self._shown = layer_shell_available(), False, 0, False  # free: the panel under it
        self.set_app_paintable(True)
        visual = self.get_screen().get_rgba_visual()
        if visual:
            self.set_visual(visual)
        if self.layered:
            GtkLayerShell.init_for_window(self)
            GtkLayerShell.set_namespace(self, "tuxkeys")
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
        self.board.direct = config["game"]
        self.place()

    # ---- placement -------------------------------------------------------

    def _gdk_monitor(self):
        display = self.get_display()
        return display.get_monitor_at_window(self.get_window()) if self.get_window() and self.get_visible() else None

    def _monitor(self):
        display = self.get_display()
        monitor = display.get_monitor_at_window(self.get_window()) if self.get_window() else None
        return (monitor or display.get_primary_monitor() or display.get_monitor(0)).get_geometry()

    def set_free(self, free):
        """How far from the edge of the screen the strip is: the height of the panel."""
        if free != self.free and 0 <= free < self._monitor().height / 3:
            self.free = free
            self.place()

    @property
    def split(self):
        """Two halves, one for each thumb. The panels use the whole width."""
        return self.config["place"] == "split" and not self.panel

    @property
    def _pad_side(self):
        """"left", "right" or None. The panels use the whole width."""
        return self.config["touchpad"] if self.config["touchpad"] != "off" and not self.panel else None

    def set_touchpad(self, side):
        self.pad.cancel()
        self.config.change(touchpad=side)
        self.place()

    @property
    def _strip_height(self):
        """The bar with emoji or suggestions, unless it is switched off in the settings."""
        return EMOJI_ROW if self.config["emoji_row"] or self._chips else 0

    @property
    def _chips(self):
        """Logins to choose from, or the answers to a question."""
        return self.logins.chips if self.logins and not self.panel else []

    @property
    def _see_through(self):
        """Over other windows, they show behind the keys as much as the user wants."""
        return self.config[self.ghost_key] / 100 if not self.panel else 1

    @property
    def ghost_key(self):
        """The opacity in use. Over a game one wants to see through; everywhere else the keyboard starts solid."""
        config = self.config
        return "ghost" if config["on_top"] or self.app.playing or config["game"] and not config["fit"] else "ghost_plain"

    def set_on_top(self, active):
        self.app.arranger.restore()
        self.config.change(on_top=active, fit=False)
        self.place()

    def set_fit(self, active):
        """The game goes above the keyboard, and back to full screen when this ends."""
        self.app.arranger.restore()
        self.config.change(fit=active, on_top=False)
        self.place()
        self.fit()

    def fit(self):
        if self.config["fit"] and not self.floating:
            self.app.later(250, lambda: self.get_visible() and self.config["fit"] and self.app.arranger.fit(*self._room()))

    def _room(self):
        """What is left of the screen for a game."""
        screen, height = self._monitor(), self._size[1]
        return 0, height if self.config["place"] == "top" else 0, screen.width, screen.height - height

    def stop_resizing(self):
        if self.sizer:
            self.sizer.destroy()
            self.sizer = None
            if self.get_visible():
                self.place()  # the other windows find out now, once
                self.fit()

    def set_ghost(self, value):
        self.config[self.ghost_key] = round(min(100, max(0, value)))
        self.area.queue_draw()

    @property
    def floating(self):
        return self.config["place"] == "float"

    def set_place(self, place):
        self.config.change(place=place)
        self.place()

    def set_game(self, active):
        self.config.change(game=active)
        self.board.cancel()
        self.board.direct = active
        self.place()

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
        if config["touchpad"] != "off":
            self.app.mouse.connect()
            self.app.touchpad.connect()
        self.restyle()
        covers = config["fit"] and self.app.arranger.exact or (config["on_top"] or config["game"] or self.app.playing) and not config["fit"]
        settings = bool(self.app.settings)  # they go above the keyboard, so it takes its own room while they are open
        covers = covers and not settings
        screen, full, floating = self._monitor(), config["place"] in ("full", "top", "split"), self.floating
        height = screen.height * config["float_height" if floating else "height"] / 100
        width = screen.width if full else min(screen.width, round(height * (config["float_shape"] if floating else 245) / 100))
        if full:
            height = min(height, width * .46)  # portrait screens: keys stay squarish
        height *= 1 + self._strip_height / (5 + SHORT_ROW)
        if not config["function_row"]:
            height *= 1 - SHORT_ROW / (5 + SHORT_ROW)
        height = round(min(height, screen.height * .72)) + (HANDLE + EDGE + 2 * FRAME if floating else 0)
        width += 2 * FRAME if floating else 0
        x, y = (0, 0) if not floating else config["position"] or [(screen.width - width) // 2, 24]
        if config["place"] == "right":
            x = screen.width - width
        elif config["place"] == "top":
            y = screen.height - height
        self.position = [max(0, min(x, screen.width - width)), max(0, min(y, screen.height - height))]
        self._size = width, height
        if self.layered:
            edge, overlay, reserve = GtkLayerShell.Edge, floating, config["place"] in ("full", "top") and config["reserve_space"]
            # On Plasma it goes over the menus too, and a strip in the layer of the panels keeps the room (lift.py)
            over = self.app.lift.able and not floating and not covers and not config["fit"]
            keeps = over and (reserve or full and settings)
            # OVERLAY is above full-screen windows, but there a docked keyboard would push the panel over itself
            GtkLayerShell.set_layer(self, GtkLayerShell.Layer.OVERLAY if floating or covers or over and not settings else GtkLayerShell.Layer.TOP)
            # Floating, the window covers the screen and the keyboard moves inside it: compositors
            # disagree about touch coordinates in a window that moves under the finger.
            self._origin = (self.position[0], screen.height - height - self.position[1]) if overlay else (0, 0)
            for side, anchored in ((edge.BOTTOM, config["place"] != "top"), (edge.TOP, overlay or config["place"] == "top"), (edge.LEFT, True), (edge.RIGHT, overlay or full)):
                GtkLayerShell.set_anchor(self, side, anchored)
            GtkLayerShell.set_margin(self, edge.LEFT, 0 if overlay else self.position[0])
            for side in (edge.BOTTOM, edge.TOP):  # past the panel, that the strip already is
                GtkLayerShell.set_margin(self, side, self.free if keeps and (side == edge.TOP) == (config["place"] == "top") else 0)
            # forced on top, it covers: the game keeps its size
            if not self.sizer:  # while a finger changes the size, the other windows stay as they are
                GtkLayerShell.set_exclusive_zone(self, -1 if overlay or covers or keeps else height if config["fit"] or reserve or full and settings else 0)
                if keeps and self._shown:
                    self.app.lift.keep(height, config["place"] == "top", self._gdk_monitor())
                else:
                    self.app.lift.drop()
            self.area.set_size_request(1, 1 if overlay else height)
            self.set_size_request(-1 if full or overlay else width, -1 if overlay else height)
            self.resize(1 if full or overlay else width, 1 if overlay else height)
        else:
            self.area.set_size_request(1, height)
            self.set_size_request(width, height)
            self.resize(width, height)
            self.move(screen.x + self.position[0], screen.y + screen.height - height - self.position[1])
        if getattr(self.app, "covers_screen", False):
            # game mode: gamescope puts a small overlay window in the wrong place, so it covers the screen, see-through,
            # with the keyboard drawn at the bottom
            self._origin = (self.position[0], screen.height - height - self.position[1])
            self.area.set_size_request(1, 1)
            self.set_size_request(screen.width, screen.height)
            self.resize(screen.width, screen.height)
            self.move(screen.x, screen.y)
        self._measure()
        self.area.queue_draw()
        if settings and not self.sizer:
            self.app.settings.mold()

    def _extent(self):
        """Size of the keyboard itself. The window may be larger: it covers the screen when floating
        on Wayland, and X11 window managers do not always let a dock shrink."""
        if self.layered and not self.floating:
            return self.area.get_allocated_width(), self.area.get_allocated_height()
        return self._size

    # ---- layout ----------------------------------------------------------

    def refresh_layout(self):
        """The desktop may have switched layouts."""
        if self.get_visible():
            try:
                state = self.source.read()
            except (GLib.Error, OSError, ValueError):
                return True  # the desktop is busy or restarting: keep what we know
            if state != (self.layouts, self.current):
                self.layouts, self.current = state
                self._measure()
                self.area.queue_draw()
                self.app.layouts_changed()
            if self._awaited in self.layouts:
                index, self._awaited = self.layouts.index(self._awaited), None
                if index != self.current:
                    self.switch_layout(index)
        return True

    def use_layouts(self, pairs, current):
        """Give the desktop a new list; it may take a second to accept it."""
        self._awaited = current
        self.source.change(pairs)
        for wait in (400, 1500, 4000):
            self.app.later(wait, self.refresh_layout)

    @property
    def layout(self):
        return self.layouts[min(self.current, len(self.layouts) - 1)] if self.layouts else ("us", "")

    def next_layout(self):
        if len(self.layouts) > 1 and self.source.can_switch:
            self.switch_layout((self.current + 1) % len(self.layouts))
        else:
            self.open_layouts()

    def switch_layout(self, index):
        try:
            self.source.switch(index)
        except GLib.Error:
            return
        GLib.timeout_add(120, lambda: self.refresh_layout() and False)

    def _measure(self):
        """Turn the 1600-unit rows into rectangles."""
        config = self.config
        width, height = self._extent()
        top, pad = (HANDLE - EDGE, EDGE + FRAME) if self.floating else (0, max(2, round(height * .012)))
        inner, self._pad = width - 2 * pad, pad
        pane = inner * THUMB_PANE if self.split else inner
        marks = xkb.labels(*self.layout) or {}
        standard = geometry.standard_for(self.layout[0])
        side, typing = self._pad_side, pane
        self.padded = bool(side)
        if side and not self.split:
            typing = inner - max(inner * PAD_SHARE, min(PAD_LEAST, inner * .5))
        self.level = geometry.level_for(typing, LEAST_KEY) if not self.split else geometry.PHONE
        if self.level == geometry.WHOLE:
            rows = geometry.rows(standard, config["function_row"])
        elif config["game"] and self.split:
            rows = geometry.game_rows()
        elif self.level == geometry.SMALL:
            rows = geometry.small_rows(standard)
        else:
            rows = geometry.phone_rows(lambda name: any(label.text[:1].isalpha() for label in marks.get(KEYS[name], ())[:2]), self.symbols)
        weights = [SHORT_ROW] * (self.level == geometry.WHOLE and config["function_row"]) + [1] * (len(rows) - (self.level == geometry.WHOLE and config["function_row"]))
        strip = EMOJI_ROW if self.panel else self._strip_height
        self.unit = (height - top - 2 * pad) / (sum(weights) + strip)
        y = top + pad
        self.keys = []
        if strip:
            line = self.unit * strip
            button = max(inner * 100 / 1600, 38)
            # in the keyboard, the smile shows and hides the emoji; the arrow next to it opens them all
            buttons = [("clipboard", "keyboard" if self.panel == "clipboard" else "clipboard"), ("emoji", "keyboard" if self.panel == "emoji" else "emoji") if self.panel else ("smile", "emoji"),
                       ("tools", "keyboard" if self.panel in ("tools", "edit") else "tools")] + [("hide", "hide")] * bool(self.panel)
            if not self.panel and voice.available() and config["voice_key"]:
                buttons.insert(0, ("voice", "mic"))
            if not self.panel and not self.split:
                buttons.insert(0, ("touchpad", "pad"))
            if config["game"] and not self.panel:  # no emoji in the middle of a game: what it needs is to be out of the way
                buttons = [("ghost", "ghost")] * (not config["fit"]) + [("on_top", "pin"), ("fit", "fit"), buttons[-1]]
            if self._chips and self.logins.title:
                buttons = []  # the question needs the whole bar
            left = inner - button * len(buttons)
            if self.panel == "emoji":
                for index, sign in enumerate(emoji.TABS):
                    w = left / len(emoji.TABS)
                    self.keys.append((pad + index * w, y, w, line, Key(f"@tab:{index}", 0, "tab", sign)))
            elif self.panel == "clipboard":
                self.keys.append((pad, y, left * .3, line, Key("@clear", 0, "func", _("clear"))))
            elif self.panel:
                self.keys.append((pad, y, left, line, Key("", 0, "title", _(self.panel))))
            else:
                room = pane if self.split else left
                self.strip.place(pad, y, room, line, max(line * 1.05, 40))
                self.slots = (pad, y, room, line)
            for index, (name, icon) in enumerate(buttons):
                self.keys.append((pad + left + index * button, y, button, line, Key("@" + name if name in ("smile", "ghost", "on_top", "fit", "voice", "touchpad") else "@panel:" + name, 0, "action", icon)))
            y += line
        if self.panel:
            self._let_through(None)
        if self.panel in ("tools", "edit"):
            table = [[Key("@tool:" + name, 0, "tile", (icon, _(name))) for name, icon in TOOLS[row * COLUMNS:row * COLUMNS + COLUMNS]] for row in range(3)] if self.panel == "tools" else \
                [[Key(name, 0, "func", _(text) if name.startswith("@") and len(text) > 1 else text) for name, text in row] for row in EDIT]
            h = (height - pad - y) / 3
            for row, line in enumerate(table):
                w = inner / len(line)
                self.keys += [(pad + column * w, y + row * h, w, h, key) for column, key in enumerate(line)]
            return
        if self.panel == "accounts":
            self._place_accounts(pad, y, inner, height - pad - y)
            return
        if self.panel:
            side, rest = inner * 130 / 1600, height - pad - y
            for scroller in (self.grid, self.cards, self.stickers):
                scroller.place(pad, y + 2, inner - side, rest - 2, max(self.unit * 1.02, 44))
            for index, key in enumerate((Key("BACKSPACE", 0, "func", "⌫"), Key("SPACE", 0, "func", "␣"), Key("ENTER", 0, "func", "↵"))):
                self.keys.append((pad + inner - side, y + index * rest / 3, side, rest / 3, key))
            return
        if side:  # in two halves, the touchpad takes the place of one of them
            wide = pane if self.split else inner - typing - self.unit * .12
            self.pad.place(pad if side == "left" else pad + inner - wide, y, wide, height - pad - y, gap=max(2, config["spacing"]))
        widest = max(sum(key.weight for key in row) for row in rows)
        start = pad + (inner - typing if side == "left" and not self.split else 0)
        for row, weight in zip(rows, weights):
            line = self.unit * weight
            if self.split:
                left, right = geometry.halves(row, widest)
                for x, half, taken in ((pad, left, side == "left"), (pad + inner - pane, right, side == "right")):
                    if not taken:
                        self._place_row(half, x, y, line, pane / sum(key.weight for key in half))
            else:
                scale = typing / widest
                self._place_row(row, start + (typing - sum(key.weight for key in row) * scale) / 2, y, line, scale)
            y += line
        self._let_through(pane + pad if self.split and not config["fit"] else None)

    def _place_accounts(self, x, y, width, height):
        """One row for each account: its name, then what to type. The last key adds another."""
        shown = self.kept[:7]
        line = height / max(4, len(shown) + 1)
        for index, account in enumerate(shown):
            top = y + index * line
            parts = (("", .40, (account.name, account.login)), ("login", .20, _("login")), ("password", .20, _("password")), ("both", .20, _("both")))
            left = x
            for what, share, text in parts:
                self.keys.append((left, top, width * share, line, Key(f"@account:{index}:{what}" if what else "", 0, "func" if what else "account", text)))
                left += width * share
        self.keys.append((x, y + len(shown) * line, width, line, Key("@account:add", 0, "func", "＋ " + _("account_add"))))

    def _place_row(self, row, x, y, line, scale):
        for key in row:
            self.keys.append((x, y, key.weight * scale, line, key))
            x += key.weight * scale

    def _let_through(self, pane):
        """Between the two halves the window below stays visible and usable."""
        if not self.get_window():
            return
        width, height = self._extent()
        parts = [cairo.RectangleInt(0, 0, int(pane), height), cairo.RectangleInt(int(width - pane), 0, int(pane) + 1, height)] if pane else [cairo.RectangleInt(*(round(v) for v in self._origin), width, height)]
        self.get_window().input_shape_combine_region(cairo.Region(parts), 0, 0)

    def _key_at(self, x, y):
        return next((hit for hit in self.keys if hit[0] <= x < hit[0] + hit[2] and hit[1] <= y < hit[1] + hit[3]), None)

    # ---- emoji -----------------------------------------------------------

    def refresh_emoji(self):
        """Not while typing: the row must not move under the finger."""
        groups, mine = emoji.data()["groups"], emoji.first(self.config)
        mine = mine[:max(12, len(self.config["favorite_emoji"]))]
        self.strip.show(mine + [e for e in groups[0] + groups[1][:48] if e not in mine])

    def _show_tab(self, tab):
        mine = emoji.first(self.config)
        self.tab = tab = 1 if tab == 0 and not mine else tab
        if tab == emoji.MINE:
            self.stickers.show(store.stickers())
        else:
            self.grid.show(mine if tab == 0 else emoji.data()["groups"][tab - 1])

    def toggle_panel(self, name=None):
        self.panel = None if name == self.panel else name
        self.board.cancel()
        self.pad.cancel()
        if self.panel == "emoji":
            self._show_tab(0 if len(emoji.first(self.config)) > 8 else 1)
        elif self.panel == "clipboard":
            self.cards.show(self.clipboard.items)
        elif self.panel == "accounts":
            try:
                self.kept = self.accounts.list()
            except NoKeyring:
                self.kept = []
        elif not self.panel:
            self.refresh_emoji()
        self.selecting = False
        self._measure()

    def _insert(self, text):
        self.clipboard.insert(text)
        emoji.remember(self.config, text)

    def _use_sticker(self, path):
        if path:
            self.clipboard.insert_sticker(path)
        else:
            self.app.choose_file(_("sticker_add"), self._add_sticker, pictures=True)

    def _add_sticker(self, path):
        with open(path, "rb") as file:
            store.add_sticker(file.read(), os.path.splitext(path)[1])
        self._show_tab(emoji.MINE)
        self.area.queue_draw()

    def _open_sticker(self, path, x, y):
        button = Gtk.Button(label=_("remove"), margin=8)

        def remove(_button):
            popover.popdown()
            os.remove(path)
            self._show_tab(emoji.MINE)
            self.area.queue_draw()
        button.connect("clicked", remove)
        popover = self._popover((x, y, 1, 1), button)

    def _open_copy(self, item, x, y):
        """Pin or remove one copy."""
        pinned, row = item in self.clipboard.pinned, Gtk.Box(spacing=6, border_width=8)

        def done(action, *arguments):
            popover.popdown()
            action(*arguments)
            self.cards.show(self.clipboard.items)
            self.area.queue_draw()
        choices = [(_("unpin" if pinned else "pin"), self.clipboard.pin, (item, not pinned)), (_("remove"), self.clipboard.forget, (item,))]
        if item[0] == clipboard.IMAGE:
            choices.insert(1, (_("sticker_save"), store.add_sticker, (item[1],)))
        for text, action, arguments in choices:
            button = Gtk.Button(label=text)
            button.connect("clicked", lambda _b, a=action, more=arguments: done(a, *more))
            row.pack_start(button, False, False, 0)
        popover = self._popover((x, y, 1, 1), row)

    def _open_tones(self, scroller, index, x, y):
        choices = [e for e in [scroller.items[index]] + emoji.tones(scroller.items[index])]
        flow = Gtk.Grid(row_spacing=4, column_spacing=4, border_width=8)
        for position, choice in enumerate(choices):
            button = Gtk.Button(label=choice)
            button.get_child().set_markup(f'<span font="{round(self.unit * .42)}px">{choice}</span>')
            button.connect("clicked", lambda _b, e=choice: (popover.popdown(), self._insert(e)))
            # 25 combinations of a couple fit a 5 by 5 square, under the neutral one
            flow.attach(button, (position - 1) % 5 + 1 if position else 0, (position - 1) // 5 if position else 0, 1, 1)
        star = Gtk.Button(label="★" if choices[0] in self.config["favorite_emoji"] else "☆")
        star.connect("clicked", lambda _b: (popover.popdown(), emoji.toggle_favorite(self.config, choices[0]), None if self.panel else self.refresh_emoji()))
        flow.attach(star, 0, 1, 1, 1)
        popover = self._popover((x, y, 1, 1), flow)

    # ---- input -----------------------------------------------------------

    def _locate(self, event, x, y):
        """Screen coordinates are kept for dragging; returns them inside the keyboard."""
        self._raw = (x, y) if self.layered else event.get_root_coords()[1:]
        return x - self._origin[0], y - self._origin[1]

    def _button(self, _widget, event):
        if event.get_source_device().get_source() == Gdk.InputSource.TOUCHSCREEN:
            return True  # already handled as touch
        if event.type == Gdk.EventType.BUTTON_PRESS:
            self._down(*self._locate(event, event.x, event.y), "mouse", event.button == 3)
        elif event.type == Gdk.EventType.BUTTON_RELEASE:
            self._up("mouse")
        return True

    def _motion(self, _widget, event):
        self._moved(*self._locate(event, event.x, event.y), "mouse")
        return True

    def _touch(self, _widget, event):
        pointer = event.get_event_sequence()
        pointer = str(hash(pointer)) if pointer else "touch"
        known, x, y = event.get_coords()
        x, y = self._locate(event, x, y)
        if event.type == Gdk.EventType.TOUCH_BEGIN and known:
            self._down(x, y, pointer)
        elif event.type == Gdk.EventType.TOUCH_UPDATE:
            self._moved(x, y, pointer)
        elif event.type in (Gdk.EventType.TOUCH_END, Gdk.EventType.TOUCH_CANCEL):
            self._up(pointer)
        return True

    def _wheel(self, _widget, event):
        scroller = self._scroller_at(event.x - self._origin[0], event.y - self._origin[1])
        if scroller:
            smooth, dx, dy = event.get_scroll_deltas()
            if not smooth:
                dy = {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.LEFT: -1}.get(event.direction, 1)
            scroller.scroll((dx + dy) * scroller.cell)
            self.area.queue_draw()
        return True

    def _scroller(self):
        if not self.panel and (self._chips or self.listener.active or self._showing_words or not self.config["emoji_open"] or self.config["game"]):
            return None
        if self.panel:
            return {"clipboard": self.cards, "emoji": self.stickers if self.tab == emoji.MINE else self.grid}.get(self.panel)
        return self.strip if self.config["emoji_row"] else None

    def _scroller_at(self, x, y):
        active = self._scroller()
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
        if self.floating:
            width, height = self._extent()
            side, level = (x > width - CORNER) - (x < CORNER), (y > height - CORNER) - (y < CORNER)
            if y < FRAME + HANDLE or not FRAME + EDGE < x < width - FRAME - EDGE or y > height - FRAME - EDGE:
                self.drag = (pointer, self._raw, tuple(self.position), (width, height), (side, level) if side and level else None)
                self.show_grips()
                return
        if self.padded and self.pad.contains(x, y):
            if pointer != "mouse":  # the mouse would be moving itself
                if self.pad.down(x, y, pointer, time.monotonic()) == "empty":
                    self.app.open_settings("touchpad")
                self._refresh_pad()
            return
        slot = self._slot_at(x, y)
        if slot is not None:
            self.actions[pointer] = f"@word:{slot}"
            self.area.queue_draw()
            return
        scroller = self._scroller_at(x, y)
        if scroller:
            self.gliding = None
            scroller.grab(x, y)
            index = scroller.item_at(x, y)
            self.scrolls[pointer] = [scroller, index, x, y, False]
            if index is not None and scroller.items[index] is not None:
                self._wait(self._long_item, pointer)
        else:
            hit = self._key_at(x, y)
            if not hit or not hit[4].name:  # a title or the name of an account
                return
            key = hit[4]
            if self.config["game"] and not self.panel and not key.name.startswith("@"):
                self.board.press(key.name, pointer)
                self._refresh(hit)
                return
            if key.name.startswith("@"):
                self.actions[pointer] = key.name
                if key.name == "@ghost":
                    self.ghosting = [pointer, x, self.config[self.ghost_key], False]
                elif key.name == "@smile":
                    self._wait(self._all_emoji, pointer)
                elif key.name == "@layout":
                    if secondary:
                        self._long_layout(pointer)
                    else:
                        self._wait(self._long_layout, pointer)
            elif key.name == "SPACE" and self.config["swipe_space"] and not self.config["game"] and not self.space:
                self.space = [pointer, x, GLib.timeout_add(TAP, self._hold_space), False]
            else:
                if self.selecting and key.name in MOVES:
                    self.board.latched = ["LEFTSHIFT"]
                wanted = self.board.wanted()
                shown = self._legend(key, xkb.labels(*self.layout) or {}, "LEFTSHIFT" in wanted, "RIGHTALT" in wanted, self._caps()) if key.kind == "char" else ("", "", "", False)
                self.board.press(key.name, pointer)
                self._follow_key(key.name, shown, wanted)
                if key.kind == "char" and self.config["hold_accents"] and not self.app.watcher.field.secret and not self.config["game"] and not set(self.board.wanted()) - {"LEFTSHIFT"}:
                    shown = self._shown(key)
                    if accents.related(shown):
                        self._wait(self._open_accents, hit, shown, pointer)
        self.area.queue_draw()

    def _refresh(self, hit):
        """Games: the less there is to draw, the sooner the next touch is read."""
        x, y = hit[0] + self._origin[0], hit[1] + self._origin[1]
        self.area.queue_draw_area(int(x) - 2, int(y) - 2, int(hit[2]) + 4, int(hit[3]) + 4)

    def _refresh_pad(self, box=None):
        x, y, w, h = box or self.pad.box
        self.area.queue_draw_area(int(x + self._origin[0]) - 2, int(y + self._origin[1]) - 2, int(w) + 4, int(h) + 4)

    def _spin(self, _widget, clock):
        """The wheel goes on turning after the finger leaves it."""
        now = clock.get_frame_time() / 1e6
        before, self._spinning = self._spinning or now, now
        going = self.pad.spin(min(.05, now - before)) and self.padded
        self._refresh_pad(self.pad.wheel_box)
        if not going:
            self._spinning = 0
        return going

    def _hold_space(self):
        self.space[2] = 0
        self.board.press("SPACE", self.space[0])
        self._follow_key("SPACE", (" ", "", "", False), ())
        self.area.queue_draw()
        return False

    def _swipe_space(self, x):
        """The space bar moves the cursor, like on a phone."""
        pointer, start, timer, moved = self.space
        step = max(10, self.unit * .30)
        if not moved and timer and abs(x - start) > SLOP:
            GLib.source_remove(timer)
            self.space[1:] = [x, 0, True]
        while self.space[3] and abs(x - self.space[1]) >= step:
            forward = x > self.space[1]
            self.board.chord("RIGHT" if forward else "LEFT")
            self.space[1] += step if forward else -step

    def _shown(self, key):
        wanted = self.board.wanted()
        shift = "LEFTSHIFT" in wanted or "LEFTSHIFT" in self.board.applied
        return self._legend(key, xkb.labels(*self.layout) or {}, shift, False, self._caps())[0]

    def _caps(self):
        return Gdk.Keymap.get_for_display(self.get_display()).get_caps_lock_state()

    def _open_accents(self, hit, shown, pointer):
        self.board.release(pointer)
        row = Gtk.Box(spacing=4, border_width=6)

        def choose(_button, letter):
            popover.popdown()
            self.board.chord("BACKSPACE")
            self.clipboard.insert(letter)
            if self.typed:
                self.typed = self.typed[:-1] + letter
                self._offer()
        for letter in accents.related(shown):
            button = Gtk.Button(label=letter)
            button.get_child().set_markup(f'<span font="{round(self.unit * .36)}px">{GLib.markup_escape_text(letter)}</span>')
            button.connect("clicked", choose, letter)
            row.pack_start(button, False, False, 0)
        popover = self._popover((hit[0], hit[1], hit[2], 1), row)

    def _tool(self, name):
        place = self.config["place"]
        if name in ("full", "float", "split", "one_hand"):
            self.toggle_panel()
            self.set_place(name if name != "one_hand" else "left" if place == "right" else "right")
        elif name == "resize":
            self.toggle_panel()
            if self.floating:
                self.show_grips()
            else:
                self.sizer = self.sizer or Sizer(self)
        elif name in ("edit", "clipboard", "accounts"):
            self.toggle_panel(name)
        elif name == "stickers":
            self.toggle_panel("emoji")
            self._show_tab(emoji.MINE)
            self.area.queue_draw()
        elif name == "voice":
            self.toggle_panel()
            self.toggle_voice()
        elif name == "undo":
            self._edit(name)
        elif name == "game":
            self.toggle_panel()
            self.set_game(not self.config["game"])
        elif name == "on_top":
            self.toggle_panel()
            self.set_on_top(not self.config["on_top"])
        elif name == "fit":
            self.toggle_panel()
            self.set_fit(not self.config["fit"])
        elif name == "ghost":
            self.toggle_panel()  # the keys come back, to see what changes
            self._open_quick("@panel:tools")
        elif name == "joystick":
            self.toggle_panel()
            self.app.open_joystick()
        elif name == "touchpad":
            self.toggle_panel()
            self.set_touchpad("off" if self.config["touchpad"] != "off" else self.config["pad_side"])
        elif name == "pad_side":
            side = "left" if self.config["pad_side"] == "right" else "right"
            self.toggle_panel()
            self.config.change(pad_side=side)
            self.set_touchpad(side)
        else:
            self.toggle_panel()  # the keys come back, to see what changes
            self.app.open_settings({"themes": "appearance", "settings": "keys"}.get(name, name))

    def _open_quick(self, button):
        """What one wants to change in the middle of a game, without leaving it."""
        table, rows = Gtk.Grid(row_spacing=2, column_spacing=14, border_width=14), [(self.ghost_key, 0, 100), ("key_opacity", 0, 100), ("opacity", 0, 100)]
        names = {self.ghost_key: _("ghost"), "key_opacity": f'{_("ghost")}: {_("keys")}', "opacity": f'{_("ghost")}: {_("background")}'}
        if self.config["touchpad"] != "off":
            rows += [("pad_speed", 3, 40), ("pad_fine", 10, 80), ("pad_scroll", 3, 40), ("pad_double", 150, 600)]

        saving = [0]

        def save():
            self.config.keep_theme()
            self.config.change()

        def changed(scale, name):
            self.config[name] = int(scale.get_value())
            self.area.queue_draw()
            saving[0] += 1
            self.app.later(400, lambda turn=saving[0]: turn == saving[0] and save())
        for line, (name, low, high) in enumerate(rows):
            scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, 1)
            scale.set_size_request(230, 34)
            scale.set_draw_value(False)
            scale.set_value(self.config[name])
            scale.connect("value-changed", changed, name)
            table.attach(Gtk.Label(label=names.get(name) or _(name), xalign=0), 0, line, 1, 1)
            table.attach(scale, 1, line, 1, 1)
        x, y, w, _h, _key = next((hit for hit in self.keys if hit[4].name == button), (self._extent()[0] / 2, 0, 1, 1, None))
        self._popover((x, y, w, 1), table).connect("closed", lambda _p: save())

    def _letter(self, letter):
        """The key of a shortcut letter in the current layout."""
        code = xkb.key_for(letter, *self.layout)
        return next((name for name, value in KEYS.items() if value == code), letter.upper())

    def _edit(self, name):
        shift = ["LEFTSHIFT"] if self.selecting else []
        if name == "select":
            self.selecting = not self.selecting
        elif name == "paste":
            self.clipboard.paste()
        else:
            # Ctrl+Insert and Shift+Delete copy and cut everywhere, and never interrupt a terminal
            self.board.chord(*{"all": ("LEFTCTRL", self._letter("a")), "copy": ("LEFTCTRL", "INSERT"), "cut": ("LEFTSHIFT", "DELETE"),
                               "undo": ("LEFTCTRL", self._letter("z")), "redo": ("LEFTCTRL", "LEFTSHIFT", self._letter("z")),
                               "word_left": ("LEFTCTRL", *shift, "LEFT"), "word_right": ("LEFTCTRL", *shift, "RIGHT")}[name])
            if name in ("copy", "cut"):
                self.selecting = False

    def _all_emoji(self, pointer):
        if self.actions.pop(pointer, None):
            self.toggle_panel("emoji")

    def _long_layout(self, pointer):
        if self.actions.pop(pointer, None):
            self.open_layouts()

    def _long_item(self, pointer):
        state = self.scrolls.pop(pointer, None)
        if state and state[0] is self.cards:
            self._open_copy(state[0].items[state[1]], state[2], state[3])
        elif state and state[0] is self.stickers:
            self._open_sticker(state[0].items[state[1]], state[2], state[3])
        elif state:
            self._open_tones(state[0], state[1], state[2], state[3])

    def _moved(self, x, y, pointer):
        if self.drag and self.drag[0] == pointer:
            self._dragged()
            return
        if self.ghosting and self.ghosting[0] == pointer:
            _pointer, start, value, moved = self.ghosting
            if moved or abs(x - start) > SLOP:
                self.ghosting[3] = True
                self.set_ghost(value + (x - start) / max(2, self.unit * .05))
            return
        if self.pad.owns(pointer):
            turned = self.pad.wheel.angle
            self.pad.moved(x, y, pointer, time.monotonic())
            if turned != self.pad.wheel.angle:
                self._refresh_pad(self.pad.wheel_box)
            return
        if self.space and self.space[0] == pointer:
            self._swipe_space(x)
            return
        if self.config["game"] and not self.panel and self.board.holds(pointer):
            hit = self._key_at(x, y)  # sliding from W to D changes keys without lifting the finger
            if hit and hit[4].kind != "action" and hit[4].name != self.board.holds(pointer):
                into = min(x - hit[0], hit[0] + hit[2] - x, y - hit[1], hit[1] + hit[3] - y)
                if into > min(hit[2], hit[3]) * .12:  # well inside, so that a resting finger never flickers
                    before = self.board.holds(pointer)
                    self.board.press(hit[4].name, pointer)
                    for other in self.keys:
                        if other is hit or other[4].name == before:
                            self._refresh(other)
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
            self.drag, docking, self.docking = None, self.docking, None
            self.config.change(position=self.position)
            self.area.queue_draw()
            if docking:
                self.config.change(position=None)
                self.set_place(docking)
            return
        if self.pad.owns(pointer):
            if self.pad.up(pointer, time.monotonic()) and not self._spinning:
                self.area.add_tick_callback(self._spin)
            self.app.mouse.wake()
            self._refresh_pad()
            return
        if self.config["game"] and not self.panel and self.board.holds(pointer):
            name = self.board.holds(pointer)
            self.board.release(pointer)
            for hit in self.keys:
                if hit[4].name == name:
                    self._refresh(hit)
            return
        if self.space and self.space[0] == pointer:
            _pointer, _x, timer, moved = self.space
            self.space = None
            if timer:
                GLib.source_remove(timer)
                self.board.press("SPACE", pointer)
                self._follow_key("SPACE", (" ", "", "", False), ())
            if not moved:
                self.board.release(pointer)
            self.area.queue_draw()
            return
        self._forget_timer()
        action, state = self.actions.pop(pointer, None), self.scrolls.pop(pointer, None)
        if state:
            scroller, index, _x, _y, moved = state
            if moved and scroller.drop():
                self.gliding = scroller
                self.area.add_tick_callback(self._glide)
            elif not moved and index is not None:
                if scroller is self.cards:
                    self.clipboard.insert(scroller.items[index])
                elif scroller is self.stickers:
                    self._use_sticker(scroller.items[index])
                else:
                    self._insert(scroller.items[index])
        elif action and action.startswith("@account:"):
            self._use_account(*action.split(":")[1:])
        elif action == "@voice":
            self.toggle_voice()
        elif action == "@touchpad":
            self.set_touchpad("off" if self.config["touchpad"] != "off" else self.config["pad_side"])
        elif action == "@ghost":
            moved, self.ghosting = self.ghosting[3], None
            if moved:
                self.config.change()
            else:
                self._open_quick("@ghost")
        elif action == "@on_top":
            self.set_on_top(not self.config["on_top"])
        elif action == "@fit":
            self.set_fit(not self.config["fit"])
        elif action and action.startswith("@word:"):
            if self._chips:
                if int(action[6:]) < len(self.logins.chips):
                    self.logins.touch(int(action[6:]))
            elif int(action[6:]) < len(self.offers):
                self._choose_word(int(action[6:]))
        elif action and action.startswith("@tab:"):
            self._show_tab(int(action[5:]))
        elif action and action.startswith("@panel:"):
            self.toggle_panel(action[7:])
        elif action and action.startswith("@tool:"):
            self._tool(action[6:])
        elif action and action.startswith("@edit:"):
            self._edit(action[6:])
        elif action == "@symbols":
            self.symbols = not self.symbols
            self._measure()
        elif action == "@clear":
            self.clipboard.clear()
            self.cards.show(self.clipboard.items)
        elif action:
            {"@layout": self.next_layout, "@size": self.toggle_width, "@settings": self.app.open_settings, "@hide": self.hide, "@smile": self.toggle_emoji}[action]()
        else:
            ended = self.board.holds(pointer) in ("ENTER", "KPENTER") and not self.board.wanted()
            self.board.release(pointer)
            if ended:
                self.app.entered()
        self.area.queue_draw()

    def _glide(self, _widget, _clock):
        moving = self.gliding is not None and self.gliding.glide()
        if not moving:
            self.gliding = None
        self.area.queue_draw()
        return moving

    def show_grips(self):
        if self.grips:
            GLib.source_remove(self.grips)

        def hide():
            self.grips = 0
            if self.drag:
                self.show_grips()
            self.area.queue_draw()
            return False
        self.grips = GLib.timeout_add(GRIPS, hide)
        self.area.queue_draw()

    def _dragged(self):
        screen = self._monitor()
        _pointer, start, (left, bottom), (width, height), corner = self.drag
        right, up = self._raw[0] - start[0], start[1] - self._raw[1]
        if corner:
            self._pull_corner(corner, left, bottom, width, height, right, up, screen)
        else:
            left, bottom = left + right, bottom + up
            # let go against an edge and it docks: bottom and top the whole width, the sides one half each, the low corners one hand
            at_left, at_right, low, high = left <= 0, left >= screen.width - width, bottom <= 0, bottom >= screen.height - height
            self.docking = ("left" if at_left else "right" if at_right else "full") if low else "top" if high else "split" if at_left or at_right else None
            self.config["position"] = [round(left), round(bottom)]
        self.place()

    def _pull_corner(self, corner, left, bottom, width, height, right, up, screen):
        """The opposite corner stays where it is."""
        side, level = corner
        wanted_w, wanted_h = width + right * side, height - up * level
        config = self.config
        rows = (1 + self._strip_height / (5 + SHORT_ROW)) * (1 - SHORT_ROW / (5 + SHORT_ROW) * (not config["function_row"]))
        config["float_height"] = min(65, max(16, (wanted_h - HANDLE - EDGE - 2 * FRAME) / rows * 100 / screen.height))
        config["float_shape"] = min(400, max(80, (wanted_w - 2 * FRAME) * 10000 / (config["float_height"] * screen.height)))
        self.place()
        new_w, new_h = self._size
        config["position"] = [left + width - new_w if side < 0 else left, bottom + height - new_h if level > 0 else bottom]

    def _hidden(self):
        self.drag, self.docking, self.gliding, self.actions, self.scrolls = None, None, None, {}, {}
        self.stop_resizing()
        if self.space and self.space[2]:
            GLib.source_remove(self.space[2])
        self.space = None
        self._forget_timer()
        self.board.cancel()
        self.pad.cancel()
        self.listener.stop()
        self.app.arranger.restore()
        self._shown = False
        self.app.lift.drop()
        self.symbols, self.typed, self.offers = False, "", []
        if self.logins:
            self.logins.hidden()
        if self.panel:
            self.toggle_panel()
        self.app.keyboard_hidden()

    def toggle_emoji(self):
        """The emoji slide out to the right and leave the bar to the words; again, and they come back."""
        self.config.change(emoji_open=not self.config["emoji_open"])
        if self.config["emoji_open"]:
            self.refresh_emoji()
        self._slide_from = (time.monotonic(), self._hidden_emoji)
        self.area.add_tick_callback(self._slide)

    def _slide(self, _widget, _clock):
        start, before = self._slide_from
        wanted = 0 if self.config["emoji_open"] else 1
        passed = min(1, (time.monotonic() - start) / SLIDE)
        self._hidden_emoji = before + (wanted - before) * (1 - (1 - passed) ** 3)
        self.area.queue_draw()
        return passed < 1

    # ---- accounts --------------------------------------------------------

    def _use_account(self, index, what=""):
        if index == "add":
            self.toggle_panel()
            self.app.open_settings("accounts")
            return
        account = self.kept[int(index)]
        try:
            password = self.accounts.password(account) if what != "login" else ""
        except NoKeyring:
            return
        self.toggle_panel()
        typed = what == "password" or self._type(account.login)
        if typed and what == "both":
            self._send("TAB")
        if what != "login" and not (typed and self._type(password)):
            self.tell(_("account_layout"))  # nothing secret is ever pasted: the clipboard has a history
        self.typed, self.offers = "", []

    # ---- voice -----------------------------------------------------------

    def voice_code(self):
        """The language of the layout in use, then the one of the interface."""
        return voice.choose([*self.words.languages(self.layout), language()])

    def toggle_voice(self):
        if self.listener.active:
            self.listener.stop()
        elif not voice.available() or not self.voice_code():
            self.app.open_settings("voice")
        else:
            self.typed, self.offers, self.heard, self._sentence, self._said = "", [], "", True, False
            self.listener.start(self.voice_code())
            GLib.timeout_add(80, self._pulse)
        self.area.queue_draw()

    def _pulse(self):
        self.area.queue_draw()
        return self.listener.active

    def _heard(self, text, final):
        """Words show in the bar while they may still change, and go to the text when they are settled."""
        if final and text:
            written, self._sentence = voice.write_down(text, self.listener.code, self._sentence)
            if written:
                self._write((" " if self._said and written[0] not in ".,;:!?\n" else "") + written)
                self._said = not written.endswith("\n")
        self.heard = "" if final else text
        self.area.queue_draw()

    def _listened(self, worked):
        self.heard = ""
        if not worked:
            self._banner_text = _("voice_failed")
            self.app.later(5000, lambda: (setattr(self, "_banner_text", None), self.area.queue_draw()))
        self.area.queue_draw()

    def _draw_voice(self, cr, colors):
        left, top, width, height = self.slots
        radius = height * (.10 + .16 * self.listener.level)
        cr.arc(left + height * .5, top + height / 2, radius, 0, 2 * math.pi)
        cr.set_source_rgb(*colors["accent"])
        cr.fill()
        text = self.heard or _("voice_listening")
        while len(text) > 12 and self._measure_text(cr, text, self.unit * .34) > width - height * 1.4:
            text = "…" + text.lstrip("…").split(" ", 1)[-1] if " " in text else text[2:]
        self._text(cr, text, left + height + (width - height * 1.3) / 2, top + height / 2, self.unit * .34, colors["text" if self.heard else "soft"], width - height * 1.3)

    def _measure_text(self, cr, text, size):
        layout = PangoCairo.create_layout(cr)
        font = Pango.FontDescription(self.config["font"])
        font.set_absolute_size(size * self.config["letter_size"] / 100 * Pango.SCALE)
        layout.set_font_description(font)
        layout.set_text(text, -1)
        return layout.get_pixel_extents()[1].width

    # ---- words -----------------------------------------------------------

    @property
    def suggesting(self):
        return self.config["suggestions"] and self.config["emoji_row"] and not self.config["game"] and not self.panel and not self.app.watcher.field.secret

    def _follow_key(self, name, shown, wanted):
        if self.logins:
            self.logins.key(name, shown, wanted)
        if self.suggesting:
            self._track(name, shown, wanted)

    def _track(self, name, shown, wanted):
        """Follows what is being typed, which is all a keyboard can know about the text."""
        now = time.monotonic()
        if now - self._typed_at > FORGET:
            self.typed = ""
        self._typed_at, after_word, self._after_word = now, self._after_word, False
        if name in ("LEFTSHIFT", "RIGHTSHIFT", "RIGHTALT", "CAPSLOCK"):
            self._after_word = after_word
            return
        if set(wanted) & {"LEFTCTRL", "LEFTALT", "LEFTMETA"}:
            self.typed = ""
        elif name == "BACKSPACE":
            self.typed = self.typed[:-1]
        elif shown[3]:
            self._dead = shown[0]
            return
        elif shown[0] and len(shown[0]) == 1 and belongs(shown[0]) and (self.typed or shown[0].isalpha()):
            letter, self._dead = unicodedata.normalize("NFC", shown[0] + ACCENTS.get(self._dead, "")), ""
            self.typed += letter
        else:
            if after_word and shown[0] and shown[0] in ".,;:!?…)":  # no space before it
                self.board.device.press(KEYS["BACKSPACE"])
                self.board.device.release(KEYS["BACKSPACE"])
            self.typed = ""
        self._offer()

    def _offer(self):
        self.offers = self.words.suggest(self.typed, self.layout) if self.suggesting and len(self.typed) > 1 else []
        if self.suggesting and len(self.typed) > 2 and len(self.offers) < 4 and not self.words.knows(self.typed, self.layout):
            self.offers.append(None)  # a new word, which can be added
        self.area.queue_draw()

    def _choose_word(self, index):
        word = self.offers[index]
        if word is None:
            self.words.add(self.typed)
        else:
            same = 0
            while same < min(len(word), len(self.typed)) and word[same] == self.typed[same]:
                same += 1
            for _letter in self.typed[same:]:
                self.board.chord("BACKSPACE")
            self._write(word[same:] + " ")
            self.typed, self._after_word = "", True
        self._offer()

    def _write(self, text):
        """With keys when the layout has them, which no application can tell from typing; else pasted."""
        for index, line in enumerate(text.split("\n")):
            if index:
                self._send("ENTER")
            if line and not self._type(line):
                self.clipboard.insert(line)

    def _type(self, text):
        """With keys alone. Returns False, with nothing typed, if the layout lacks a character."""
        keys = xkb.typeable(*self.layout)
        strokes = []
        for character in unicodedata.normalize("NFC", text):
            stroke = keys.get(character)
            if not stroke:
                return False
            strokes += stroke
        caps = self._caps()
        names = {value: name for name, value in KEYS.items()}
        for code, shift in strokes:
            if caps and names[code] in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
                shift = not shift
            self._send(*["LEFTSHIFT"] * shift, names[code])
        return True

    def _send(self, *names):
        """One after the other at the pace of a very fast typist: programs lose keys that come all at once."""
        self._strokes.append(names)
        if len(self._strokes) == 1:
            GLib.timeout_add(PACE, self._send_next)

    def _send_next(self):
        self.board.chord(*self._strokes[0])
        del self._strokes[0]
        return bool(self._strokes)

    def _slot_at(self, x, y):
        """Which suggestion is there, if the bar is showing words."""
        if self._chips:
            return next((index for index, (left, top, width, height) in enumerate(self._chip_boxes()) if left <= x < left + width and top <= y < top + height), None)
        if not self._showing_words or not self.offers:
            return None
        left, top, width, height = self.slots
        if left <= x < left + width and top <= y < top + height:
            return min(len(self.offers) - 1, int((x - left) * len(self.offers) / width))
        return None

    @property
    def _showing_words(self):
        return self.suggesting and not self.panel and (bool(self.offers) or not self.config["emoji_open"])

    def _draw_words(self, cr, colors, pressed):
        left, top, width, height = self.slots
        if not self.offers:
            return
        room = width / len(self.offers)
        for index, word in enumerate(self.offers):
            x = left + index * room
            if index == pressed:
                theme.rounded(cr, x + 2, top + 3, room - 4, height - 6, 8)
                cr.set_source_rgba(*colors["accent"], .30)
                cr.fill()
            if index:
                cr.rectangle(x - .5, top + height * .28, 1, height * .44)
                cr.set_source_rgb(*colors["line"])
                cr.fill()
            self._text(cr, "＋ " + _("add_word") if word is None else word, x + room / 2, top + height / 2, self.unit * .34, colors["accent" if word is None else "text"], room * .9)

    def _chip_boxes(self):
        """The question takes the left; the chips share the rest, each as wide as its text wants and no wider than it can."""
        left, top, width, height = self.slots
        asked = width * .44 if self.logins.title else 0
        room, gap = width - asked, 6
        wanted = [min(room, (len(chip.text) + (3 if chip.icon else 1)) * self.unit * .21 + self.unit * .5) for chip in self.logins.chips]
        share = min(1, (room - gap * len(wanted)) / max(1, sum(wanted)))
        boxes, x = [], left + asked + (0 if self.logins.title else gap / 2)
        for one in wanted:
            boxes.append((x, top + height * .10, one * share, height * .80))
            x += one * share + gap
        return boxes

    def _draw_chips(self, cr, colors, touched):
        left, top, width, height = self.slots
        if self.logins.title:
            self._text(cr, self.logins.title, left + width * .22, top + height / 2, self.unit * .34, colors["text"], width * .42)
        for index, (chip, (x, y, w, h)) in enumerate(zip(self.logins.chips, self._chip_boxes())):
            main = chip.icon == "check"
            theme.rounded(cr, x, y, w, h, h / 2)
            cr.set_source_rgba(*colors["accent" if main or index == touched else "special"], .9 if main else .4 if index == touched else 1)
            cr.fill_preserve()
            cr.set_source_rgba(*colors["accent"], self._edge)
            cr.set_line_width(1.5)
            cr.stroke()
            ink = ((0, 0, 0) if theme.is_light(theme.colors(self.config)["accent"]) else (1, 1, 1)) if main else colors["special_text"]
            side = h * .5 if chip.icon else 0
            if chip.icon:
                self._icon(cr, chip.icon, x + side * .95, y + h / 2, h * .2, ink if main else colors["accent"])
            self._text(cr, chip.text, x + side * 1.2 + (w - side * 1.2) / 2, y + h / 2, self.unit * .33, ink, w - side * 1.2 - h * .4)

    def bar_changed(self):
        if self.config["emoji_row"]:
            self._measure()
            self.area.queue_draw()
        elif self.get_visible():
            self.place()  # the bar comes just for this

    def select_all(self):
        self._send("LEFTCTRL", self._letter("a"))

    def write_keys(self, text):
        return self._type(text)

    def tell(self, text):
        """A short notice over the keys."""
        self._banner_text = text
        self.area.queue_draw()
        self.app.later(5000, lambda: (setattr(self, "_banner_text", None), self.area.queue_draw()))

    def toggle_width(self):
        self.set_place("full" if self.config["place"] != "full" else "float")

    def _popover(self, where, content):
        popover = Gtk.Popover.new(self.area)
        popover.get_style_context().add_class("tuxkeys")
        rectangle = Gdk.Rectangle()
        rectangle.x, rectangle.y, rectangle.width, rectangle.height = (round(v) for v in (where[0] + self._origin[0], where[1] + self._origin[1], *where[2:]))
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
        config, alpha = self.config, self.config["opacity"] / 100 * self._seen
        if self.split and not config["fit"]:
            pane = (width - 2 * self._pad) * THUMB_PANE + 2 * self._pad
            for x in (0, width - pane):
                theme.rounded(cr, x, 0, pane, height, 14)
                cr.set_source_rgba(*colors["background"], alpha)
                cr.fill()
            return
        edge = FRAME if self.floating else 0
        theme.rounded(cr, edge, edge, width - 2 * edge, height - 2 * edge, 16 if self.floating else 0)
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

    def _draw(self, widget, cr):
        cr.save()
        self._draw_keyboard(widget, cr)
        cr.restore()
        if self.over:  # the mark of the gamepad in game mode (gamemode.py)
            self.over(cr)

    def _draw_keyboard(self, _widget, cr):
        self.drawn = True
        config = self.config
        colors = {part: theme.rgb(value) for part, value in theme.colors(config).items()}
        if config["game"]:
            colors["accent"] = colors["game"]
        (width, height), scale = self._extent(), self.area.get_scale_factor()
        cr.set_operator(cairo.OPERATOR_CLEAR)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        if self.docking and self.layered:
            self._landing(cr, colors)
        cr.translate(*self._origin)
        self._seen = self._see_through       # the keys fade away, their letters much less: they still have to be found
        self._ink, self._edge = .45 + .55 * self._seen, .75 + .25 * self._seen  # and their borders least of all
        self._background(cr, width, height, colors)
        if self.floating:
            theme.rounded(cr, width / 2 - 28, FRAME + HANDLE / 2 - 2, 56, 4, 2)
            cr.set_source_rgba(*colors["soft"], .8)
            cr.fill()
            if self.grips:
                self._draw_grips(cr, width, height, colors)
        marks = xkb.labels(*self.layout) or xkb.labels("us")
        wanted = self.board.wanted()
        modifiers = ("LEFTSHIFT" in wanted, "RIGHTALT" in wanted, self._caps())
        touched = None
        left, top, right, bottom = cr.clip_extents()
        for hit in self.keys:
            if hit[0] > right or hit[0] + hit[2] < left or hit[1] > bottom or hit[1] + hit[3] < top:
                continue  # in games only the touched key is redrawn
            if self._draw_key(cr, hit, colors, marks, wanted, modifiers, scale) and hit[4].kind == "char":
                touched = hit
        if self.padded:
            self._draw_pad(cr, colors, (left, top, right, bottom))
        scroller, pressed = self._scroller(), next((s[1] for s in self.scrolls.values() if not s[4]), None)
        if scroller is self.cards:
            font = Pango.FontDescription(config["font"])
            font.set_absolute_size(max(13, self.unit * .27) * config["letter_size"] / 100 * Pango.SCALE)
            scroller.paint(cr, pressed, colors, (font, self.unit * config["corners"] / 100, config["border"]), len(self.clipboard.pinned), clipboard.picture)
            if not scroller.items:
                self._text(cr, _("clipboard_empty"), scroller.x + scroller.width / 2, scroller.y + scroller.height / 2, self.unit * .36, colors["soft"], scroller.width * .9)
        elif scroller is self.stickers:
            scroller.paint(cr, pressed, colors, self.unit * config["corners"] / 100)
            if not any(scroller.items):  # only the one that adds
                self._text(cr, _("sticker_add"), scroller.x + scroller.width / 2, scroller.y + scroller.height / 2, self.unit * .36, colors["soft"], scroller.width * .6)
        elif scroller is self.strip or not self.panel and self._hidden_emoji < 1 and not self.offers and config["emoji_row"] and not config["game"] and not self.listener.active and not self._chips:
            cr.save()
            cr.rectangle(*self.slots)
            cr.clip()
            cr.translate(self.slots[2] * self._hidden_emoji, 0)
            self.strip.draw(cr, pressed, (*colors["accent"], .35), scale)
            cr.restore()
        elif scroller:
            scroller.draw(cr, pressed, (*colors["accent"], .35), scale)
        if self._chips:
            self._draw_chips(cr, colors, next((int(a[6:]) for a in self.actions.values() if a.startswith("@word:")), None))
        elif self.listener.active and not self.panel and config["emoji_row"]:
            self._draw_voice(cr, colors)
        elif self._showing_words:
            chosen = next((int(a[6:]) for a in self.actions.values() if a.startswith("@word:")), None)
            self._draw_words(cr, colors, chosen)
        if touched and config["enlarge"] and not self.panel:
            self._bubble(cr, touched, colors, marks, modifiers, width)
        if self.docking and not self.layered:
            self._docking_hint(cr, width, height, colors)
        if self.sizer:
            self._resize_hint(cr, width, height, colors)
        if not self.board.device.ready:
            self._banner(cr, width, height, colors, _("no_access"), _("no_access_fix"))
        elif self._banner_text:
            self._banner(cr, width, height, colors, self._banner_text)

    @staticmethod
    def _group(key, marks):
        """0: letters and numbers of this layout, 1: the other characters, 2: the keys that do something."""
        if key.kind != "char":
            return 2
        return 0 if any(mark.text[:1].isalnum() for mark in (marks.get(KEYS[key.name]) or ())[:2]) else 1

    def _draw_key(self, cr, hit, colors, marks, wanted, modifiers, scale):
        config = self.config
        x, y, w, h, key = hit
        gap = config["spacing"] / 2
        x, y, w, h = x + gap, y + gap, w - 2 * gap, h - 2 * gap
        pressed = self.board.is_pressed(key.name) or key.name in self.actions.values()
        on = self.board.canonical(key.name) in wanted or key.name == "CAPSLOCK" and modifiers[2] or key.name == f"@tab:{self.tab}" or \
            key.name == "@edit:select" and self.selecting or key.name == "@smile" and config["emoji_open"] or key.name == "@tool:game" and config["game"] or key.name in ("@tool:on_top", "@on_top") and config["on_top"] or key.name in ("@tool:fit", "@fit") and config["fit"] or key.name in ("@tool:voice", "@voice") and self.listener.active or key.name in ("@tool:touchpad", "@touchpad") and config["touchpad"] != "off" or key.name == {"full": "@tool:full", "top": "@tool:full", "float": "@tool:float", "split": "@tool:split"}.get(config["place"], "@tool:one_hand")
        fill, ink, line = (colors[part] for part in theme.GROUPS[self._group(key, marks)])
        alpha = config["key_opacity"] / 100 * self._seen
        radius, edge = self.unit * config["corners"] / 100, config["border"]
        if key.kind not in ("tab", "title", "account") or on or pressed:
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
            lit = GAME.get(key.name, 0) * (.3 + .7 * self._seen) if config["game"] and not self.panel else 0
            if on or pressed:
                cr.set_source_rgba(*colors["accent"], .34 if pressed else .18)
                cr.fill_preserve()
            if lit and not pressed:  # backlit, like a gaming keyboard
                glow = cairo.RadialGradient(x + w / 2, y + h / 2, 0, x + w / 2, y + h / 2, max(w, h) * .75)
                glow.add_color_stop_rgba(0, *colors["accent"], .85 * lit)
                glow.add_color_stop_rgba(1, *colors["accent"], .30 * lit)
                cr.set_source(glow)
                cr.fill_preserve()
                on = True
            leave = key.name == "@hide"  # always with a border, so that it is found at once: in the color chosen for borders, or in the accent of the theme
            if on or edge or leave:
                cr.set_source_rgba(*(colors["accent"] if on or leave and not {"line", "special_line"} & set(config["colors"]) else line), self._edge)
                cr.set_line_width(max(2, edge) if on or leave else edge)
                cr.stroke()
            cr.new_path()
        if key.kind == "tab":
            draw_emoji(cr, key.legend, x + w / 2, y + h / 2, min(h * .52, w * .6), scale)
        elif key.kind == "title":
            self._text(cr, key.legend, x + w / 2, y + h / 2, self.unit * .34, colors["text"], w * .9)
        elif key.kind == "account":
            self._text(cr, key.legend[0], x + w / 2, y + h * .34, self.unit * .30, ink, w * .9)
            self._text(cr, key.legend[1], x + w / 2, y + h * .72, self.unit * .22, colors["soft"], w * .9)
        elif key.kind == "tile":
            self._icon(cr, key.legend[0], x + w / 2, y + h * .36, self.unit * .38, colors["accent"] if on else ink)
            self._text(cr, key.legend[1], x + w / 2, y + h * .76, self.unit * .27, ink, w * .9)
        elif key.name == "@ghost":
            self._text(cr, f'{config[self.ghost_key]}%', x + w / 2, y + h / 2, self.unit * .28, ink, w * .9)
        elif key.kind == "action":
            self._icon(cr, key.legend, x + w / 2, y + h / 2, min(self.unit * .30, h * .44), ink)
        elif key.kind == "char":
            center, top, bottom, dead = self._legend(key, marks, *modifiers)
            top, bottom = top if config["show_shift"] else "", bottom if config["show_altgr"] else ""
            size, corner = self.unit * (.36 if len(center) < 3 else .22), self.unit * .20
            offset = 0 if not (top or bottom) or len(center) > 2 else -w * .08
            self._text(cr, center, x + w / 2 + offset, y + h / 2, size, colors["accent"] if dead and "sym_text" not in config["colors"] else ink, w * .94)
            self._text(cr, top, x + w - corner * .95, y + corner * .95, corner, colors["soft"], w * .4)
            self._text(cr, bottom, x + w - corner * .95, y + h - corner * .95, corner, colors["soft"], w * .4)
        else:
            self._text(cr, key.legend, x + w / 2, y + h / 2, self.unit * (.36 if key.legend in SYMBOLS else .25), ink, w * .92)
        return pressed

    def _pad_part(self, cr, box, colors, pressed, fill="special"):
        """A piece of the touchpad, with the look of the keys. Returns its inner rectangle."""
        config = self.config
        gap, radius, alpha = config["spacing"] / 2, self.unit * config["corners"] / 100, config["key_opacity"] / 100 * self._seen
        x, y, w, h = box[0] + gap, box[1] + gap, box[2] - 2 * gap, box[3] - 2 * gap
        theme.rounded(cr, x, y, w, h, min(radius, w / 2))
        cr.set_source_rgba(*colors[fill], alpha)
        cr.fill_preserve()
        if pressed:
            cr.set_source_rgba(*colors["accent"], .34)
            cr.fill_preserve()
        if pressed or config["border"]:
            cr.set_source_rgba(*colors["accent" if pressed else "special_line"], 1 if pressed else self._edge)
            cr.set_line_width(max(2, config["border"]) if pressed else config["border"])
            cr.stroke()
        cr.new_path()
        return x, y, w, h

    def _draw_pad(self, cr, colors, clip):
        pad, size = self.pad, min(self.unit * .30, self.pad.boxes[0][2] * .30)

        def seen(box):
            return box[0] < clip[2] and box[0] + box[2] > clip[0] and box[1] < clip[3] and box[1] + box[3] > clip[1]
        for index, box in enumerate(pad.boxes):
            if not seen(box):
                continue
            x, y, w, h = self._pad_part(cr, box, colors, pad.pressed(index))
            action, macro = pad.actions[index]
            if action == "keys":
                self._text(cr, " ".join(self.macro_name(step) for step in macro), x + w / 2, y + h / 2, self.unit * .25, colors["special_text"], w * .88)
            else:
                self._icon(cr, "pad_" + action if action else "plus", x + w / 2, y + h / 2, size, colors["special_text" if action else "soft"])
        if not seen(pad.surface):
            return
        x, y, w, h = self._pad_part(cr, pad.surface, colors, False, "key")
        click = (w - pad.wheel_box[2]) / 2
        for side, left in (("left", x), ("right", x + w - click)):
            if pad.clicking(side) or side == "left" and pad.locked:
                cr.save()
                theme.rounded(cr, x, y, w, h, self.unit * self.config["corners"] / 100)
                cr.clip()
                cr.rectangle(left, pad.bar, click, h)
                cr.set_source_rgba(*colors["accent"], .34)
                cr.fill()
                cr.restore()
            self._icon(cr, "pad_" + side, left + click / 2, pad.bar + (y + h - pad.bar) / 2, size, colors["soft"])
        cr.set_source_rgba(*colors["line"], self._seen)
        cr.rectangle(x + w * .04, pad.bar, w * .92, 1)
        cr.fill()
        self._draw_wheel(cr, colors)

    def _draw_wheel(self, cr, colors):
        """As small as the one of a mouse, and quiet until it turns. The ridges crowd together where it curves away."""
        x, y, w, h = self.pad.wheel_box
        wide, tall, ridges = min(26, w * .38), min(h * .80, 96), 9
        left, top, turning = x + (w - wide) / 2, y + (h - tall) / 2, self.pad.turning
        cr.save()
        theme.rounded(cr, left, top, wide, tall, wide / 2)
        cr.clip()
        shade = cairo.LinearGradient(0, top, 0, top + tall)
        for stop, light in ((0, .06), (.5, .24), (1, .06)):
            shade.add_color_stop_rgba(stop, *colors["text"], light)
        cr.set_source(shade)
        cr.paint()
        turn = self.pad.wheel.angle % 1
        for ridge in range(-ridges // 2, ridges // 2 + 2):
            angle = (ridge - turn) / ridges * math.pi
            if abs(angle) < math.pi / 2:
                depth = math.cos(angle)
                cr.set_source_rgba(*colors["accent" if turning else "soft"], (.15 + .65 * depth) * self._ink)
                cr.rectangle(left + wide * .2, top + tall / 2 + math.sin(angle) * tall / 2, wide * .6, max(.6, 1.6 * depth))
                cr.fill()
        cr.restore()
        cr.new_path()

    def macro_name(self, step):
        """LEFTCTRL and C are written Ctrl+C, with the letters of the layout in use."""
        marks, names = xkb.labels(*self.layout) or {}, []
        fixed = {key.name: key.legend for row in geometry.rows("iso") for key in row if key.kind in ("func", "mod")}
        for name in step:
            label = marks.get(KEYS[name])
            names.append("Space" if name == "SPACE" else fixed.get(name) or (label[0].text.upper() if label and label[0].text else name.title()))
        return "+".join(names)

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
        cr.set_source_rgba(*color, self._ink)
        cr.move_to(cx - logical.width / 2 - logical.x, cy - logical.height / 2 - logical.y)
        PangoCairo.show_layout(cr, layout)

    def _icon(self, cr, name, cx, cy, s, color):
        turn = 2 * math.pi
        cr.save()
        cr.set_source_rgba(*color, self._ink)
        cr.set_line_width(max(1.4, s * .13))
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.translate(cx, cy)
        r = s * .62
        if name == "sticker":  # a square with a smile and a corner that peels off
            k = r * .95
            cr.move_to(k, -k * .1)
            cr.line_to(k, -k * .65)
            cr.curve_to(k, -k, k, -k, k * .65, -k)
            cr.line_to(-k * .65, -k)
            cr.curve_to(-k, -k, -k, -k, -k, -k * .65)
            cr.line_to(-k, k * .65)
            cr.curve_to(-k, k, -k, k, -k * .65, k)
            cr.line_to(-k * .1, k)
            cr.line_to(k, -k * .1)
            cr.line_to(k * .25, -k * .1)
            cr.curve_to(-k * .1, -k * .1, -k * .1, -k * .1, -k * .1, k * .25)
            cr.line_to(-k * .1, k)
            cr.stroke()
            for dot in (-.5, .12):
                cr.arc(k * dot, -k * .5, k * .07, 0, turn)
                cr.stroke()
        elif name == "joystick":
            cr.arc(0, -r * .55, r * .42, 0, turn)
            cr.move_to(0, -r * .13)
            cr.line_to(0, r * .45)
            cr.stroke()
            theme.rounded(cr, -r, r * .45, 2 * r, r * .5, r * .2)
            cr.stroke()
        elif name == "layout":  # globe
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
        elif name == "clipboard":
            cr.rectangle(-r * .72, -r * .78, 1.44 * r, 1.75 * r)
            cr.move_to(-r * .3, -r * .78)
            cr.line_to(r * .3, -r * .78)
            for y in (-.15, .25, .6):
                cr.move_to(-r * .36, y * r)
                cr.line_to(r * .36, y * r)
            cr.stroke()
            cr.rectangle(-r * .34, -r * 1.02, r * .68, r * .4)
            cr.fill()
        elif name == "tools":
            for x in (-.55, .55):
                for y in (-.55, .55):
                    cr.rectangle((x - .34) * r, (y - .34) * r, .68 * r, .68 * r)
        elif name in ("pad", "pad_side"):  # touchpad with its two clicks
            cr.rectangle(-r * 1.2, -r * .9, 2.4 * r, 1.8 * r)
            cr.move_to(-r * 1.2, r * .4)
            cr.line_to(r * 1.2, r * .4)
            cr.move_to(0, r * .4)
            cr.line_to(0, r * .9)
            if name == "pad_side":
                for side in (-1, 1):
                    cr.move_to(side * r * .45, -r * .6)
                    cr.line_to(side * r * .8, -r * .25)
                    cr.line_to(side * r * .45, r * .1)
                cr.move_to(-r * .8, -r * .25)
                cr.line_to(r * .8, -r * .25)
        elif name == "mic":
            cr.arc(0, -r * .55, r * .38, math.pi, 2 * math.pi)
            cr.arc(0, 0, r * .38, 0, math.pi)
            cr.close_path()
            cr.stroke()
            cr.arc(0, -r * .02, r * .75, 0, math.pi)
            cr.move_to(0, r * .73)
            cr.line_to(0, r)
        elif name == "check":
            cr.move_to(-r * .8, 0)
            cr.line_to(-r * .2, r * .6)
            cr.line_to(r * .9, -r * .7)
            cr.stroke()
        elif name == "key":
            cr.arc(-r * .5, 0, r * .45, 0, turn)
            cr.move_to(-r * .05, 0)
            cr.line_to(r, 0)
            cr.line_to(r, r * .4)
            cr.move_to(r * .55, 0)
            cr.line_to(r * .55, r * .32)
        elif name == "pin":
            cr.move_to(-r * .45, -r)
            cr.line_to(r * .45, -r)
            cr.move_to(-r * .3, -r)
            cr.line_to(-r * .3, -r * .25)
            cr.line_to(-r * .7, r * .2)
            cr.line_to(r * .7, r * .2)
            cr.line_to(r * .3, -r * .25)
            cr.line_to(r * .3, -r)
            cr.move_to(0, r * .2)
            cr.line_to(0, r)
        elif name == "fit":  # a window above the keyboard
            cr.rectangle(-r * 1.1, -r, 2.2 * r, 1.15 * r)
            cr.stroke()
            cr.rectangle(-r * 1.1, r * .45, 2.2 * r, r * .6)
            cr.fill()
        elif name == "ghost":  # half full, half clear
            cr.arc(0, 0, r, 0, turn)
            cr.stroke()
            cr.arc(0, 0, r, math.pi / 2, math.pi * 1.5)
            cr.close_path()
            cr.fill()
        elif name == "plus":
            cr.move_to(-r * .6, 0)
            cr.line_to(r * .6, 0)
            cr.move_to(0, -r * .6)
            cr.line_to(0, r * .6)
        elif name == "pad_fine":  # crosshair
            cr.arc(0, 0, r * .7, 0, turn)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                cr.move_to(dx * r * .45, dy * r * .45)
                cr.line_to(dx * r * 1.1, dy * r * 1.1)
        elif name in ("pad_back", "pad_forward"):
            side = -1 if name == "pad_back" else 1
            cr.move_to(side * r * .9, 0)
            cr.line_to(-side * r * .9, 0)
            cr.move_to(side * r * .2, -r * .65)
            cr.line_to(side * r * .9, 0)
            cr.line_to(side * r * .2, r * .65)
        elif name == "pad_lock":
            cr.rectangle(-r * .75, -r * .1, 1.5 * r, 1.05 * r)
            cr.move_to(-r * .45, -r * .1)
            cr.line_to(-r * .45, -r * .45)
            cr.arc(0, -r * .45, r * .45, math.pi, 2 * math.pi)
            cr.line_to(r * .45, -r * .1)
        elif name in ("pad_left", "pad_right", "pad_middle", "pad_double"):  # a mouse, with the button that works filled
            def body():
                cr.new_path()
                cr.arc(0, -r * .35, r * .7, math.pi, 2 * math.pi)
                cr.arc(0, r * .35, r * .7, 0, math.pi)
                cr.close_path()
            body()
            cr.save()
            cr.clip()
            if name == "pad_middle":
                cr.rectangle(-r * .16, -r * .8, r * .32, r * .65)
            else:
                cr.rectangle(0 if name == "pad_right" else -r, -r * 1.2, r, r * 1.15)
            cr.fill()
            cr.restore()
            body()
            cr.move_to(-r * .7, -r * .05)
            cr.line_to(r * .7, -r * .05)
            cr.move_to(0, -r * 1.05)
            cr.line_to(0, -r * .05)
            if name == "pad_double":
                cr.stroke()
                for radius in (1.15, 1.5):
                    cr.arc(-r * .35, -r * .5, r * radius, 1.02 * math.pi, 1.4 * math.pi)
                    cr.stroke()
        elif name in ("full", "float", "hand", "split", "top"):
            cr.rectangle(-r * 1.3, -r, 2.6 * r, 2 * r)
            cr.stroke()
            cr.rectangle(*{"full": (-r * 1.3, r * .15, 2.6 * r, r * .85), "float": (-r * .75, -r * .25, 1.5 * r, r * .8), "hand": (0, r * .15, 1.3 * r, r * .85), "top": (-r * 1.3, -r, 2.6 * r, r * .85),
                            "split": (-r * 1.3, r * .15, r * .85, r * .85)}[name])
            if name == "split":
                cr.rectangle(r * .45, r * .15, r * .85, r * .85)
            cr.fill()
        elif name == "resize":
            cr.move_to(0, -r)
            cr.line_to(0, r)
            for side in (-1, 1):
                cr.move_to(-r * .5, side * r * .5)
                cr.line_to(0, side * r)
                cr.line_to(r * .5, side * r * .5)
        elif name == "edit":  # text cursor between arrows
            cr.move_to(0, -r * .9)
            cr.line_to(0, r * .9)
            for side in (-1, 1):
                cr.move_to(-r * .3, side * r * .9)
                cr.line_to(r * .3, side * r * .9)
                cr.move_to(side * r * .7, -r * .35)
                cr.line_to(side * r * 1.1, 0)
                cr.line_to(side * r * .7, r * .35)
        elif name in ("undo", "redo"):
            if name == "redo":
                cr.scale(-1, 1)
            cr.move_to(-r * .5, -r)
            cr.line_to(-r, -r * .45)
            cr.line_to(-r * .5, r * .1)
            cr.move_to(-r, -r * .45)
            cr.line_to(r * .3, -r * .45)
            cr.arc(r * .3, r * .2, r * .65, -math.pi / 2, math.pi / 2)
            cr.line_to(-r * .4, r * .85)
        elif name == "game":
            cr.move_to(-r * .55, -r * .55)
            cr.line_to(r * .55, -r * .55)
            cr.curve_to(r * 1.2, -r * .55, r * 1.45, r * .9, r * 1.05, r * .9)
            cr.curve_to(r * .75, r * .9, r * .65, r * .4, r * .4, r * .4)
            cr.line_to(-r * .4, r * .4)
            cr.curve_to(-r * .65, r * .4, -r * .75, r * .9, -r * 1.05, r * .9)
            cr.curve_to(-r * 1.45, r * .9, -r * 1.2, -r * .55, -r * .55, -r * .55)
            cr.stroke()
            cr.move_to(-r * .75, -r * .08)
            cr.line_to(-r * .25, -r * .08)
            cr.move_to(-r * .5, -r * .33)
            cr.line_to(-r * .5, r * .17)
            cr.stroke()
            cr.arc(r * .5, -r * .08, r * .14, 0, turn)
            cr.fill()
        elif name == "theme":  # palette
            cr.arc(0, 0, r, .2 * math.pi, 1.9 * math.pi)
            cr.curve_to(r * .9, r * .2, r * .2, 0, r * .25, r * .45)
            cr.curve_to(r * .3, r * .8, r * .6, r * .5, r * .78, r * .6)
            cr.stroke()
            for x, y in ((-.5, .15), (-.35, -.4), (.2, -.55)):
                cr.arc(x * r, y * r, r * .13, 0, turn)
                cr.fill()
        elif name == "heart":
            cr.move_to(0, r * .9)
            cr.curve_to(-r * 1.7, -r * .2, -r * .7, -r * 1.3, 0, -r * .4)
            cr.curve_to(r * .7, -r * 1.3, r * 1.7, -r * .2, 0, r * .9)
        elif name == "emoji":  # smile, in the color of the theme
            cr.arc(0, 0, r, 0, turn)
            cr.new_sub_path()
            cr.arc(0, r * .05, r * .52, .15 * math.pi, .85 * math.pi)
            for x in (-.34, .34):
                cr.move_to(x * r, -r * .25)
                cr.line_to(x * r, -r * .22)
        cr.stroke()
        cr.restore()

    @staticmethod
    def _draw_grips(cr, width, height, colors):
        radius, quarter = 22, math.pi / 2
        cr.set_source_rgb(*colors["accent"])
        cr.set_line_width(5)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        for x, y, start in ((radius + 4, radius + 4, 2), (width - radius - 4, radius + 4, 3), (width - radius - 4, height - radius - 4, 0), (radius + 4, height - radius - 4, 1)):
            cr.new_sub_path()
            cr.arc(x, y, radius, (start + .08) * quarter, (start + .92) * quarter)
        cr.stroke()

    def _landing(self, cr, colors):
        """Shows on the screen where the keyboard will dock."""
        width, height = self.area.get_allocated_width(), self.area.get_allocated_height()
        tall = min(height * .72, height * self.config["height"] / 100 * (1 + self._strip_height / (5 + SHORT_ROW)))
        hand = min(width, height * self.config["height"] / 100 * 2.45)
        places = {"full": [(0, height - tall, width)], "top": [(0, 0, width)], "left": [(0, height - tall, hand)], "right": [(width - hand, height - tall, hand)],
                  "split": [(0, height - tall, width * THUMB_PANE), (width * (1 - THUMB_PANE), height - tall, width * THUMB_PANE)]}
        for x, y, wide in places[self.docking]:
            theme.rounded(cr, x + 3, y + 3, wide - 6, tall - 6, 16)
            cr.set_source_rgba(*colors["accent"], .28)
            cr.fill_preserve()
            cr.set_source_rgb(*colors["accent"])
            cr.set_line_width(3)
            cr.stroke()

    def _docking_hint(self, cr, width, height, colors):
        theme.rounded(cr, FRAME, FRAME, width - 2 * FRAME, height - 2 * FRAME, 16)
        cr.set_source_rgba(*colors["background"], .70)
        cr.fill_preserve()
        cr.set_source_rgb(*colors["accent"])
        cr.set_line_width(4)
        cr.stroke()
        cr.save()
        if self.docking == "left":
            cr.translate(width, 0)
            cr.scale(-1, 1)
        self._icon(cr, "hand" if self.docking in ("left", "right") else self.docking, width / 2, height / 2, height * .24, colors["accent"])
        cr.restore()

    def _resize_hint(self, cr, width, height, colors):
        cr.set_source_rgba(*colors["background"], .72)
        cr.paint()
        theme.rounded(cr, 3, 3, width - 6, height - 6, 12)
        cr.set_source_rgb(*colors["accent"])
        cr.set_line_width(4)
        cr.stroke()
        self._icon(cr, "resize", width / 2, height * .42, height * .2, colors["accent"])
        self._text(cr, _("resize_hint"), width / 2, height * .68, height * .06, colors["text"], width * .9)

    def _banner(self, cr, width, height, colors, text, more=""):
        cr.set_source_rgba(*colors["background"], .88)
        cr.rectangle(0, height * .3, width, height * .34)
        cr.fill()
        self._text(cr, text, width / 2, height * (.41 if more else .47), height * .05, colors["text"], width * .94)
        self._text(cr, more, width / 2, height * .53, height * .04, colors["soft"], width * .94)
