"""The settings window. It opens above the keyboard, which changes while you choose."""
import colorsys
import os
import time

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango

from . import gamepad, pad, store, theme, voice, words, xkb
from .about import build_about
from .accounts import NoKeyring
from .browsers import set_option
from .logins import address, plain, site
from .config import DEFAULTS, LOOK
from .i18n import _, language
from .keycodes import KEYS

MOST_LAYOUTS, MOST_STEPS = 4, 12
MODIFIERS = {"LEFTCTRL", "RIGHTCTRL", "LEFTSHIFT", "RIGHTSHIFT", "LEFTALT", "RIGHTALT", "LEFTMETA"}
STYLE = """
.tux, .tux viewport, .tux list, .tux stack, .tux scrolledwindow {{ background: {base}; color: {text}; }}
window.tux decoration, window.tux decoration:backdrop {{ border-radius: 12px; border: none; box-shadow: 0 0 0 2px {accent}, 0 12px 48px 6px rgba(0,0,0,.65); margin: 24px; }}
.tux headerbar {{ border-radius: 12px 12px 0 0; }}
window.tux.maximized headerbar {{ border-radius: 0; border: 2px solid {accent}; border-bottom: none; }}
window.tux.maximized .whole {{ border: 2px solid {accent}; border-top: none; }}
.tux headerbar {{ background: {side}; color: {text}; border: none; box-shadow: none; min-height: 42px; }}
.tux headerbar button {{ background: none; border: none; box-shadow: none; color: {text}; }}
.tux label {{ color: {text}; text-shadow: none; }}
.tux .soft {{ color: {soft}; }}
.tux .heading {{ font-weight: 700; font-size: 1.12em; }}
.tux .side, .tux .side list {{ background: {side}; }}
.tux .side row {{ padding: 11px 18px; margin: 3px 8px; border-radius: 9px; }}
.tux .side row:selected {{ background: alpha({accent}, .22); }}
.tux .side row:hover {{ background: alpha({accent}, .10); }}
.tux .card {{ background: {card}; border-radius: 12px; padding: 14px 16px; }}
.tux button {{ background: {control}; color: {text}; border: none; border-radius: 8px; box-shadow: none; text-shadow: none; min-height: 36px; padding: 2px 14px; }}
.tux button:hover {{ background: alpha({accent}, .28); }}
.tux button:checked {{ background: {accent}; }}
.tux button:checked label {{ color: {on_accent}; }}
.tux button:disabled label {{ color: {soft}; }}
.tux button.theme {{ padding: 6px; background: none; }}
.tux button.theme:checked {{ background: {accent}; }}
.tux button.more {{ min-height: 62px; border: 2px dashed alpha({accent}, .6); background: none; }}
.tux button.main {{ background: {accent}; }}
.tux button.main label {{ color: {on_accent}; font-weight: 700; }}
.tux button:focus {{ outline: 2px solid {accent}; outline-offset: 2px; }}
.tux entry {{ background: {control}; color: {text}; border: none; border-radius: 8px; box-shadow: none; min-height: 38px; padding: 0 12px; }}
.tux switch {{ background: {control}; border: none; }}
.tux switch:checked {{ background: {accent}; }}
.tux switch slider {{ border: none; box-shadow: none; background: #ffffff; min-width: 24px; min-height: 24px; }}
.tux scale trough {{ background: {control}; border: none; min-height: 6px; }}
.tux progressbar trough, .tux progressbar progress {{ border: none; min-height: 8px; border-radius: 4px; }}
.tux progressbar trough {{ background: {control}; }}
.tux progressbar progress {{ background: {accent}; }}
.tux scale highlight {{ background: {accent}; border: none; }}
.tux scale slider {{ background: #ffffff; border: none; box-shadow: 0 1px 4px rgba(0,0,0,.4); min-width: 20px; min-height: 20px; }}
.tux row {{ border-radius: 8px; }}
.tux .card list {{ background: transparent; }}
.tux .card row:hover {{ background: alpha({accent}, .18); }}
.tux .donate {{ background: {accent}; border-radius: 14px; padding: 18px 20px; }}
.tux .donate label {{ color: {on_accent}; }}
.tux .donate button {{ background: {on_accent}; }}
.tux .donate button label {{ color: {accent}; font-weight: 700; }}
.tux .number {{ font-size: 1.9em; font-weight: 800; }}
"""


def voice_name(code):
    return voice.NAMES.get(code) or words.NAMES.get(code, code)


def box(spacing=8, horizontal=False, **properties):
    return Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if horizontal else Gtk.Orientation.VERTICAL, spacing=spacing, **properties)


def label(text, *classes, wrap=False):
    widget = Gtk.Label(label=text, xalign=0, wrap=wrap)
    if wrap:
        widget.set_max_width_chars(52)
    for name in classes:
        widget.get_style_context().add_class(name)
    return widget


def card(*children, spacing=12):
    column = box(spacing)
    column.get_style_context().add_class("card")
    for child in children:
        column.pack_start(child, False, False, 0)
    return column


def line(text, widget, expand=False):
    row = box(20, True)
    row.pack_start(label(text), not expand, not expand, 0)
    row.pack_end(widget, expand, expand, 0)
    return row


class ColorEditor(Gtk.Box):
    """Saturation and value in a square, hue in a bar, and the hex code."""
    SIDE, BAR, GAP = 168, 26, 12

    def __init__(self, changed):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self._changed, self._hsv, self._part = changed, (0, 0, 0), None
        self._area = Gtk.DrawingArea(width_request=self.SIDE + self.GAP + self.BAR, height_request=self.SIDE)
        self._area.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON1_MOTION_MASK)
        self._area.connect("draw", self._draw)
        self._area.connect("button-press-event", self._press)
        self._area.connect("motion-notify-event", self._move)
        self._entry = Gtk.Entry(width_chars=9, max_length=7, valign=Gtk.Align.START)
        self._entry.connect("changed", self._typed)
        self.pack_start(self._area, False, False, 0)
        self.pack_start(self._entry, False, False, 0)

    def set_color(self, color):
        self._hsv = colorsys.rgb_to_hsv(*theme.rgb(color))
        self._write(color)
        self._area.queue_draw()

    def _write(self, color):
        self._entry.handler_block_by_func(self._typed)
        self._entry.set_text(color)
        self._entry.handler_unblock_by_func(self._typed)

    def _typed(self, entry):
        text = entry.get_text()
        if len(text) == 7 and text[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in text[1:]):
            self._hsv = colorsys.rgb_to_hsv(*theme.rgb(text))
            self._area.queue_draw()
            self._changed(text.lower())

    def _press(self, _widget, event):
        self._part = "square" if event.x <= self.SIDE + self.GAP / 2 else "bar"
        return self._move(None, event)

    def _move(self, _widget, event):
        (hue, saturation, value), side = self._hsv, self.SIDE
        down = min(1, max(0, event.y / side))
        if self._part == "bar":
            hue = min(.9999, down)
        else:
            saturation, value = min(1, max(0, event.x / side)), 1 - down
        self._hsv = hue, saturation, value
        color = "#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hsv_to_rgb(*self._hsv))
        self._write(color)
        self._area.queue_draw()
        self._changed(color)
        return True

    def _draw(self, _widget, cr):
        (hue, saturation, value), side = self._hsv, self.SIDE
        cr.save()
        theme.rounded(cr, 0, 0, side, side, 10)
        cr.clip()
        cr.set_source_rgb(*colorsys.hsv_to_rgb(hue, 1, 1))
        cr.paint()
        for end, color in (((side, 0), (1, 1, 1)), ((0, side), (0, 0, 0))):
            shade = cairo.LinearGradient(0, 0, *end)
            shade.add_color_stop_rgba(0, *color, 1 if end[0] else 0)
            shade.add_color_stop_rgba(1, *color, 0 if end[0] else 1)
            cr.set_source(shade)
            cr.paint()
        cr.restore()
        rainbow = cairo.LinearGradient(0, 0, 0, side)
        for step in range(7):
            rainbow.add_color_stop_rgb(step / 6, *colorsys.hsv_to_rgb(step / 6, 1, 1))
        theme.rounded(cr, side + self.GAP, 0, self.BAR, side, 10)
        cr.set_source(rainbow)
        cr.fill()
        for x, y in ((saturation * side, (1 - value) * side), (side + self.GAP + self.BAR / 2, hue * side)):
            cr.arc(min(x, side + self.GAP + self.BAR - 9), min(side - 9, max(9, y)), 8, 0, 6.2832)
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(4)
            cr.stroke_preserve()
            cr.set_source_rgb(0, 0, 0)
            cr.set_line_width(1.2)
            cr.stroke()


class SettingsWindow(Gtk.Window):
    def __init__(self, app, page):
        super().__init__(title="TuxKeys", application=app, icon_name=app.get_application_id())
        self.app, self.keyboard, self.config = app, app.window, app.config
        self.get_style_context().add_class("tux")
        self.set_titlebar(Gtk.HeaderBar(title=_("settings"), show_close_button=True))
        self._style = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self._style, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        self._restyle()
        self._stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE)
        self._side = Gtk.ListBox(selection_mode=Gtk.SelectionMode.BROWSE)
        self._side.get_style_context().add_class("side")
        self._names, self._recording = [], None
        for name, build in (("appearance", self._appearance), ("keys", self._keys), ("touchpad", self._touchpad), ("joystick", self._joystick), ("layouts", self._layouts), ("voice", self._voice), ("accounts", self._accounts), ("backup", self._backup), ("about", lambda: build_about(app, self._updates()))):
            scrolled = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
            content = build()
            content.set_border_width(18)
            scrolled.add(content)
            self._stack.add_named(scrolled, name)
            self._side.add(label(_(name)))
            self._names.append(name)
        self._side.connect("row-selected", lambda _l, row: row and self._stack.set_visible_child_name(self._names[row.get_index()]))
        content, side = box(0, True), Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        content.get_style_context().add_class("whole")
        side.get_style_context().add_class("side")
        side.add(self._side)
        content.pack_start(side, False, False, 0)
        content.pack_start(self._stack, True, True, 0)
        self.add(content)
        self._molded = None
        self.mold()
        content.show_all()
        self.get_titlebar().show_all()
        self._settle()
        self.open(page)

    def mold(self):
        """Never behind the keyboard: all the room above it on a small screen, part of it on a large one."""
        screen, keyboard = self.keyboard._monitor(), self.keyboard
        taken = keyboard._size[1] if keyboard.get_visible() and not keyboard.floating else 0
        free = screen.height - taken
        if (free, screen.width) == self._molded:
            return
        self._molded = free, screen.width
        width, height = min(900, screen.width - 20), min(640, free - 90)
        if keyboard.layered and free < 760:
            self.set_default_size(width, max(200, height))
            self.maximize()  # the desktop knows what the keyboard left, and follows it when it changes
            return
        self.unmaximize()
        self.resize(width, max(200, height))
        if not keyboard.layered:  # on X11 nobody keeps windows away from the keyboard, so it is up to us
            top = self.get_display().get_primary_monitor() or self.get_display().get_monitor(0)
            self.move(screen.x + (screen.width - width) // 2, top.get_workarea().y + 4 + (taken if self.config["place"] == "top" else 0))

    def open(self, page):
        self._side.select_row(self._side.get_row_at_index(self._names.index(page)))

    def _restyle(self):
        """Readable whatever colors the keyboard gets: only lightness and accent follow it."""
        colors = theme.colors(self.config)
        light, accent = theme.is_light(colors["background"]), colors["accent"]
        base = dict(base="#f4f5f7", side="#e7e9ed", card="#ffffff", control="#dfe3e8", text="#1a1c1f", soft="#5d636b") if light else \
            dict(base="#17191c", side="#101214", card="#212428", control="#33383e", text="#eef0f2", soft="#a2a9b1")
        self._style.load_from_data(STYLE.format(accent=accent, on_accent="#101214" if theme.is_light(accent) else "#ffffff", **base).encode())

    # ---- helpers ---------------------------------------------------------

    def _look(self, **values):
        self.config.update(values)
        self.config.keep_theme()
        self.config.change()
        if hasattr(self, "_offer"):
            self._offer.set_visible(not self.config["my_theme"] and self._changed())
            for preview in self._previews:
                preview.queue_draw()
        self.keyboard.restyle()
        self._restyle()

    def _place(self, **values):
        self.config.change(**values)
        self.keyboard.place()

    def _slider(self, key, low, high, apply, step=1):
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, low, high, step)
        scale.set_value(self.config[key])
        scale.set_draw_value(False)
        scale.set_size_request(260, -1)
        scale.connect("value-changed", lambda s: apply(**{key: int(s.get_value())}))
        return scale

    def _switch(self, text, active, changed):
        switch = Gtk.Switch(active=active, valign=Gtk.Align.CENTER)
        switch.connect("notify::active", lambda s, _p: changed(s.get_active()))
        return line(text, switch)

    @staticmethod
    def _choice(options, current, changed):
        row, group = box(6, True), None
        for value, text in options:
            button = Gtk.RadioButton.new_with_label_from_widget(group, text)
            button.set_mode(False)
            button.set_active(value == current)
            button.connect("toggled", lambda b, v=value: b.get_active() and changed(v))
            group = group or button
            row.pack_start(button, False, False, 0)
        return row

    # ---- appearance ------------------------------------------------------

    def _appearance(self):
        page, config = box(16), self.config
        gallery, group = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=6, column_spacing=6, row_spacing=6, homogeneous=True), None
        self._previews = []
        for mine, name in [(False, name) for name in theme.THEMES] + [(True, one["name"]) for one in config["my_themes"]]:
            button, column = Gtk.RadioButton.new_from_widget(group), box(4)
            button.set_mode(False)
            button.get_style_context().add_class("theme")
            column.pack_start(self._preview(lambda m=mine, n=name: self._colors_of(m, n), lambda m=mine, n=name: self._photo_of(m, n)), False, False, 0)
            self._previews.append(column)
            if mine:
                caption = label(name)
                caption.set_xalign(.5)
                caption.set_ellipsize(Pango.EllipsizeMode.END)
                caption.set_max_width_chars(9)
                column.pack_start(caption, False, False, 0)
            button.add(column)
            button.set_active(name == config["my_theme"] if mine else not config["my_theme"] and name == config["theme"])
            button.connect("clicked", lambda b, m=mine, n=name: b.get_active() and self._choose_theme(m, n))
            group = group or button
            gallery.add(button)
        more = Gtk.Button(valign=Gtk.Align.START)
        more.get_style_context().add_class("more")
        more.add(label("+", "number"))
        more.get_child().set_xalign(.5)
        more.set_tooltip_text(_("theme_save"))
        more.connect("clicked", lambda _b: self._new_theme())
        gallery.add(more)
        themes = card(label(_("themes"), "heading"), gallery)
        self._offer = Gtk.Button(label=_("theme_save"), halign=Gtk.Align.START)
        self._offer.get_style_context().add_class("main")
        self._offer.connect("clicked", lambda _b: self._new_theme())
        themes.pack_start(self._offer, False, False, 0)
        if config["my_theme"]:
            named, remove, row = Gtk.Entry(text=config["my_theme"], max_length=30), Gtk.Button(label=_("remove")), box(10, True)
            named.connect("activate", lambda e: self._rename_theme(e.get_text()))
            named.connect("focus-out-event", lambda e, _v: self._rename_theme(e.get_text()) and False)
            remove.connect("clicked", lambda _b: (config.remove_theme(), self._again()))
            self._named = row
            row.pack_start(label(_("theme_name")), False, False, 0)
            row.pack_start(named, True, True, 0)
            row.pack_start(remove, False, False, 0)
            themes.pack_start(row, False, False, 0)
            themes.pack_start(label(_("theme_note"), "soft", wrap=True), False, False, 0)
        page.pack_start(themes, False, False, 0)

        self._dots, self._samples, self._part, self._file, self._editor_card = {}, [], None, None, None
        if config["my_theme"]:
            self._tools(page)
        return page

    def _tools(self, page):
        """What a theme of one's own is made of."""
        config = self.config
        self._file = Gtk.Button(label=_("choose"))
        self._file.connect("clicked", lambda _b: self._choose_image())
        fills = box(6, True)
        fills.pack_start(self._choice([("solid", _("solid")), ("gradient", _("gradient")), ("image", _("image"))], config["fill"], self._choose_fill), False, False, 0)
        fills.pack_start(self._file, False, False, 0)
        page.pack_start(card(label(_("background"), "heading"), fills, line(_("opacity"), self._slider("opacity", 0, 100, self._look))), False, False, 0)

        dots = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=8, homogeneous=True)
        for part, text in (("background", "background"), ("background2", "gradient"), ("accent", "accent"), ("soft", "symbols"), ("game", "game")):
            dots.add(self._color_button(part, text))
        table = Gtk.Grid(column_spacing=6, row_spacing=6)
        for row, (group, legends) in enumerate(zip(theme.GROUPS, (("A", "1"), (";", "="), ("Ctrl", "⇧")))):
            sample = Gtk.DrawingArea(width_request=112, height_request=44, valign=Gtk.Align.CENTER)
            sample.connect("draw", self._draw_sample, group, legends)
            sample.set_tooltip_text(_("special") if row == 2 else " ".join(legends))
            self._samples.append(sample)
            table.attach(sample, 0, row, 1, 1)
            for column, (part, text) in enumerate(zip(group, ("keys", "letters", "border"))):
                table.attach(self._color_button(part, text), column + 1, row, 1, 1)
        self._editor = ColorEditor(self._recolor)
        self._editor_card = box()
        self._editor_card.pack_start(self._editor, False, False, 6)
        page.pack_start(card(label(_("colors"), "heading"), dots, table, self._editor_card), False, False, 0)

        page.pack_start(card(label(_("keys"), "heading"),
                             line(_("corners"), self._slider("corners", 0, 50, self._look)),
                             line(_("spacing"), self._slider("spacing", 0, 10, self._look)),
                             line(_("border"), self._slider("border", 0, 4, self._look)),
                             line(_("opacity"), self._slider("key_opacity", 0, 100, self._look)),
                             self._switch(_("raised"), config["raised"], lambda v: self._look(raised=v))), False, False, 0)

        fonts = Gtk.ComboBoxText()
        families = sorted({f.get_name() for f in self.get_pango_context().list_families()} | {"Sans"}, key=str.casefold)
        for family in families:
            fonts.append(family, family)
        fonts.set_active_id(config["font"] if config["font"] in families else "Sans")
        fonts.connect("changed", lambda c: self._look(font=c.get_active_id()))
        page.pack_start(card(label(_("letters"), "heading"), line(_("font"), fonts), line(_("size"), self._slider("letter_size", 60, 150, self._look)),
                             self._switch(_("bold"), config["bold"], lambda v: self._look(bold=v))), False, False, 0)

    def _color_button(self, part, text):
        dot = Gtk.DrawingArea(width_request=44, height_request=34, halign=Gtk.Align.CENTER)
        dot.connect("draw", self._draw_dot, part)
        column, button = box(4), Gtk.Button(hexpand=True)
        caption = label(_(text))
        caption.set_xalign(.5)
        caption.set_ellipsize(Pango.EllipsizeMode.END)
        column.pack_start(dot, False, False, 0)
        column.pack_start(caption, False, False, 0)
        button.add(column)
        button.connect("clicked", lambda _b: self._edit(part))
        self._dots[part] = dot
        return button

    def _draw_sample(self, _area, cr, group, legends):
        """Two keys of the group, as they are now."""
        paint, width = theme.colors(self.config), 52
        fill, ink, line = (theme.rgb(paint[part]) for part in group)
        for index, legend in enumerate(legends):
            x = 2 + index * (width + 4)
            theme.rounded(cr, x, 2, width, 40, 40 * self.config["corners"] / 100)
            cr.set_source_rgb(*fill)
            cr.fill_preserve()
            cr.set_source_rgb(*line)
            cr.set_line_width(self.config["border"])
            cr.stroke() if self.config["border"] else cr.new_path()
            self.keyboard._text(cr, legend, x + width / 2, 22, 17, ink, width * .9)

    def _colors_of(self, mine, name):
        """Of a theme in the gallery; the one in use shows what is being changed."""
        if not mine:
            return theme.THEMES[name]
        look = self.config if name == self.config["my_theme"] else next((one["look"] for one in self.config["my_themes"] if one["name"] == name), self.config)
        return theme.colors(look)

    def _photo_of(self, mine, name):
        look = self.config if name == self.config["my_theme"] else next((one["look"] for one in self.config["my_themes"] if one["name"] == name), {})
        return look["image"] if mine and look and look["fill"] == "image" else ""

    def _changed(self):
        """Is this more than a theme of the gallery?"""
        return any(self.config[key] != DEFAULTS[key] for key in LOOK if key != "theme")

    def _choose_theme(self, mine, name):
        if mine:
            self.config.use_theme(name)
        elif self.config["my_theme"]:
            self.config.reset_look(name)  # what was changed belongs to the other theme
        else:
            self.config.change(theme=name, colors={})
        self._again()

    def _new_theme(self):
        self.config.add_theme(_("theme_n").format(n=len(self.config["my_themes"]) + 1))
        self._again(show_tools=True)

    def _rename_theme(self, name):
        if name.strip() != self.config["my_theme"]:
            self.config.rename_theme(name)
            self._again()

    def _again(self, show_tools=False):
        """Everything on this page belongs to the theme: it is written anew, at the same place, or where the tools begin."""
        def build():
            scrolled = self._stack.get_child_by_name("appearance")
            at = scrolled.get_vadjustment().get_value()
            scrolled.remove(scrolled.get_child())
            content = self._appearance()
            content.set_border_width(18)
            scrolled.add(content)
            content.show_all()
            self._settle()

            def place():
                where = self._named.translate_coordinates(content, 0, 0) if show_tools else None
                scrolled.get_vadjustment().set_value(where[1] - 12 if where else at)
            self.app.later(80, place)
        self.keyboard.restyle()
        self._restyle()
        self.app.later(0, build)

    def _settle(self):
        """What is only there at times."""
        if self._editor_card:
            self._editor_card.hide()
            self._file.set_visible(self.config["fill"] == "image")
        self._offer.set_visible(not self.config["my_theme"] and self._changed())

    def _choose_fill(self, fill):
        self._look(fill=fill)
        self._file.set_visible(fill == "image")
        if fill == "image" and not self.config["image"]:
            self._choose_image()

    def _choose_image(self):
        def chosen(path):
            try:
                path = store.keep_picture(path)
            except (GLib.Error, OSError):
                return  # not a picture after all
            self._look(image=path, fill="image", **({"key_opacity": 55} if self.config["key_opacity"] == 100 else {}))  # keys that hide the photo are no use
            self._again()
        self.app.choose_file(_("image"), chosen, pictures=True)

    def _edit(self, part):
        self._part = part
        self._editor.set_color(theme.colors(self.config)[part])
        self._editor_card.show_all()
        for dot in self._dots.values():
            dot.queue_draw()

        def show():
            """On a small screen the editor would open out of sight."""
            scrolled = self._stack.get_child_by_name("appearance")
            at, where = scrolled.get_vadjustment(), self._editor_card.translate_coordinates(scrolled.get_child().get_child(), 0, 0)
            if where and self._editor_card.get_visible():
                low = where[1] + self._editor_card.get_allocated_height() + 14
                if low > at.get_value() + at.get_page_size():
                    at.set_value(min(where[1] - 8, low - at.get_page_size()))
        self.app.later(80, show)

    def _recolor(self, color):
        self._look(colors={**self.config["colors"], self._part: color})
        for area in (*self._dots.values(), *self._samples):  # some follow others
            area.queue_draw()

    def _draw_dot(self, area, cr, part):
        width, height = area.get_allocated_width(), area.get_allocated_height()
        theme.rounded(cr, 1.5, 1.5, width - 3, height - 3, 9)
        cr.set_source_rgb(*theme.rgb(theme.colors(self.config)[part]))
        cr.fill_preserve()
        cr.set_source_rgba(.5, .5, .5, 1 if part == self._part else .55)
        cr.set_line_width(3 if part == self._part else 1)
        cr.stroke()

    @staticmethod
    def _preview(colors, photo=lambda: ""):
        """`colors()` is asked at each drawing: the theme may be changing."""
        area, small = Gtk.DrawingArea(width_request=104, height_request=52, halign=Gtk.Align.CENTER), {}

        def picture(path):
            if path not in small:
                try:
                    whole = GdkPixbuf.Pixbuf.new_from_file_at_scale(path, 160, 160, True)
                    share = max(104 / whole.get_width(), 52 / whole.get_height())
                    small[path] = whole.scale_simple(max(104, round(whole.get_width() * share)), max(52, round(whole.get_height() * share)), GdkPixbuf.InterpType.BILINEAR)
                except GLib.Error:
                    small[path] = None
            return small[path]

        def draw(_area, cr):
            paint = {part: theme.rgb(value) for part, value in colors().items()}
            theme.rounded(cr, 0, 0, 104, 52, 7)
            cr.set_source_rgb(*paint["background"])
            behind = picture(photo()) if photo() else None
            if behind:
                Gdk.cairo_set_source_pixbuf(cr, behind, (104 - behind.get_width()) / 2, (52 - behind.get_height()) / 2)
            cr.fill()
            for row in range(3):
                for column in range(6):
                    special = column in (0, 5) and row
                    theme.rounded(cr, 5 + column * 16, 5 + row * 14.5, 14, 12.5, 3)
                    cr.set_source_rgba(*paint["accent" if (row, column) == (1, 5) else "special" if special else "key"], .6 if behind else 1)
                    cr.fill()
                    if not special:
                        cr.rectangle(10 + column * 16, 10.5 + row * 14.5, 4, 1.8)
                        cr.set_source_rgb(*paint["text"])
                        cr.fill()
        area.connect("draw", draw)
        return area

    # ---- keys ------------------------------------------------------------

    def _keys(self):
        page, config = box(16), self.config
        # first: how the keyboard is called
        opening = [self._switch(_("tray"), config["tray"], self.app.set_tray), label(_("tray_note"), "soft", wrap=True)]
        if "GNOME" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper():  # the only one that shows these icons through an extension
            opening.append(Gtk.LinkButton(uri="https://extensions.gnome.org/extension/615/appindicator-support/", label="GNOME: AppIndicator", halign=Gtk.Align.START))
        page.pack_start(card(*opening, self._switch(_("auto_show"), self.app.auto_show, self.app.set_auto_show)), False, False, 0)
        # which keyboard the game mode of Steam opens (gamemode.py); it takes effect at once
        page.pack_start(card(label(_("game_keyboard"), "heading"),
                             self._choice([("tuxkeys", "TuxKeys"), ("steam", _("steam_keyboard"))], config.get("game_keyboard", "tuxkeys"), lambda v: config.change(game_keyboard=v)),
                             label(_("game_keyboard_note"), "soft", wrap=True)), False, False, 0)
        placing = [label(_("size"), "heading"), self._choice([("full", _("full")), ("top", _("top")), ("float", _("float")), ("split", _("split")), ("left", _("left")), ("right", _("right"))], config["place"], lambda v: self._place(place=v)),
                   line(_("size"), self._slider("height", 20, 65, self._place)), line(f'{_("size")}: {_("float")}', self._slider("float_height", 16, 65, self._place))]
        if self.keyboard.layered:
            placing.append(self._switch(_("reserve"), config["reserve_space"], lambda v: self._place(reserve_space=v)))
        ghost = self._slider(self.keyboard.ghost_key, 0, 100, lambda **value: self._look(**{self.keyboard.ghost_key: next(iter(value.values()))}))
        placing += [self._switch(_("fit"), config["fit"], self.keyboard.set_fit), self._switch(_("on_top"), config["on_top"], lambda v: (self.keyboard.set_on_top(v), ghost.set_value(config[self.keyboard.ghost_key]))), line(_("ghost"), ghost), label(_("on_top_note"), "soft", wrap=True)]
        page.pack_start(card(*placing), False, False, 0)
        page.pack_start(card(label(_("keys"), "heading"),
                             self._switch(_("emoji_row"), config["emoji_row"], lambda v: self._place(emoji_row=v)),
                             self._switch(_("function_row"), config["function_row"], lambda v: self._place(function_row=v)),
                             self._switch(_("show_shift"), config["show_shift"], lambda v: self._look(show_shift=v)),
                             self._switch(_("show_altgr"), config["show_altgr"], lambda v: self._look(show_altgr=v)),
                             self._switch(_("game"), config["game"], self.keyboard.set_game),
                             self._switch(_("enlarge"), config["enlarge"], lambda v: self._look(enlarge=v)),
                             self._switch(_("hold_accents"), config["hold_accents"], lambda v: config.change(hold_accents=v)),
                             self._switch(_("swipe_space"), config["swipe_space"], lambda v: config.change(swipe_space=v))), False, False, 0)
        def remember(active):
            config.change(clipboard_history=active)
            self.keyboard.clipboard.follow()
            if not active:
                self.keyboard.clipboard.clear()
        page.pack_start(card(label(_("clipboard"), "heading"), self._switch(_("clipboard_history"), config["clipboard_history"], remember),
                             label(_("clipboard_note"), "soft", wrap=True)), False, False, 0)
        leave = Gtk.Button(label=_("quit"), halign=Gtk.Align.START)
        leave.connect("clicked", lambda _b: self.app.quit())
        page.pack_start(leave, False, False, 0)
        return page

    # ---- touchpad --------------------------------------------------------

    def _touchpad(self):
        page, config = box(16), self.config

        def choose(side):
            if side != "off":
                config.change(pad_side=side)
            self.keyboard.set_touchpad(side)
        remember = lambda **values: config.change(**values)  # noqa: E731
        page.pack_start(card(label(_("touchpad"), "heading"), self._choice([("off", _("off")), ("left", _("left")), ("right", _("right"))], config["touchpad"], choose),
                             line(_("pad_speed"), self._slider("pad_speed", 3, 40, remember)), line(_("pad_fine"), self._slider("pad_fine", 10, 80, remember)),
                             line(_("pad_scroll"), self._slider("pad_scroll", 3, 40, remember)), line(_("pad_double"), self._slider("pad_double", 150, 600, remember, 10)),
                             self._switch(_("pad_halves"), config["pad_halves"], lambda v: config.change(pad_halves=v)),
                             self._switch(_("pad_natural"), config["pad_natural"], lambda v: config.change(pad_natural=v)),
                             line(_("pad_three"), self._choice([("drag", _("pad_drag")), ("swipe", _("pad_swipe"))], config["pad_three"], lambda v: config.change(pad_three=v))),
                             label(_("pad_note"), "soft", wrap=True)), False, False, 0)
        sides = box(18, True, homogeneous=True)
        for first, name in ((0, "left"), (4, "right")):
            column = box(8)
            column.pack_start(label(_(name), "soft"), False, False, 0)
            for index in range(first, first + 4):
                column.pack_start(self._pad_button(index), False, False, 0)
            sides.pack_start(column, True, True, 0)
        page.pack_start(card(label(_("pad_buttons"), "heading"), sides, label(_("pad_keys_note"), "soft", wrap=True)), False, False, 0)
        return page

    def _pad_button(self, index):
        """What one button does, and the keys it types."""
        buttons, row = self.config["pad_buttons"], box(6)
        chooser, record = Gtk.ComboBoxText(), Gtk.Button()
        for action in pad.ACTIONS:
            chooser.append(action or "none", _("pad_" + {"": "none", "fine": "aim", "double": "twice"}.get(action, action)))
        chooser.set_active_id(buttons[index][0] or "none")

        def show():
            record.set_label(" ".join(self.keyboard.macro_name(step) for step in buttons[index][1]) or _("pad_record"))
            record.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            record.set_visible(chooser.get_active_id() == "keys")
            record.get_style_context().remove_class("main")

        def changed(_chooser):
            action = chooser.get_active_id()
            self.keyboard.pad.cancel()
            buttons[index][0] = "" if action == "none" or action == "keys" and not buttons[index][1] else action
            self._save_buttons()
            show()
            if action == "keys" and not buttons[index][1]:
                self._record(index, record, show)
        chooser.connect("changed", changed)
        record.connect("clicked", lambda _b: self._record(index, record, show))
        record.set_no_show_all(True)
        show()
        row.pack_start(chooser, False, False, 0)
        row.pack_start(record, False, False, 0)
        return row

    def _save_buttons(self):
        self.config.change(pad_buttons=self.config["pad_buttons"])
        self.keyboard.area.queue_draw()

    def _record(self, index, button, show):
        """Listens to the keys of any keyboard, this one included, until the button is touched again."""
        if self._recording:
            self._recording()
            return
        steps, down, alone = [], [], []

        def pressed(_window, event):
            name = {code: key for key, code in KEYS.items()}.get(event.hardware_keycode - 8)
            if name and name not in down:
                down.append(name)
                alone[:] = [name] if name in MODIFIERS else []
                if name not in MODIFIERS and len(steps) < MOST_STEPS:
                    steps.append([key for key in down if key in MODIFIERS] + [name])
                button.set_label(" ".join(self.keyboard.macro_name(step) for step in steps) or "…")
            return True

        def released(_window, event):
            name = {code: key for key, code in KEYS.items()}.get(event.hardware_keycode - 8)
            if name in down:
                down.remove(name)
                if alone == [name] and len(steps) < MOST_STEPS:  # Shift by itself is a key too
                    steps.append([name])
                    button.set_label(" ".join(self.keyboard.macro_name(step) for step in steps))
            return True

        def finish():
            self._recording = None
            for handler in handlers:
                self.disconnect(handler)
            if steps:
                self.config["pad_buttons"][index] = ["keys", steps]
                self._save_buttons()
            show()
        button.set_label(_("pad_listening"))
        button.get_style_context().add_class("main")
        handlers = [self.connect("key-press-event", pressed), self.connect("key-release-event", released)]
        self._recording = finish

    # ---- the gamepad on the screen ------------------------------------------

    def _joystick(self):
        page, config = box(16), self.config

        def change(**values):
            config.change(**values)
            if self.app.joystick:
                self.app.joystick.refresh()

        def choice(key, options):
            return self._choice([(o, _(f"joy_{o}")) for o in options], config[key], lambda v: change(**{key: v}))

        def switch(key, text):
            return self._switch(_(text), config[key], lambda v: change(**{key: v}))
        start = Gtk.Button(label=_("joy_open"), halign=Gtk.Align.START)
        start.get_style_context().add_class("main")
        start.connect("clicked", lambda _b: (self.app.open_joystick(), self.destroy()))
        page.pack_start(card(label(_("joystick"), "heading"), label(_("joy_note"), "soft", wrap=True), start, label(_("joy_icon"), "soft", wrap=True)), False, False, 0)

        place = self._choice([(p, _("joy_" + p)) for p in gamepad.PLACES], config["joy_place"], lambda p: self.app.joystick.set_place(p) if self.app.joystick else config.change(joy_place=p))
        sizes = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 40, 120, 1)
        sizes.set_value(config["joy_size"] or (self.app.joystick.pad.natural * 100 if self.app.joystick else 70))
        sizes.set_draw_value(False)
        sizes.set_size_request(260, -1)
        sizes.connect("value-changed", lambda s: change(joy_size=int(s.get_value())))
        page.pack_start(card(label(_("joy_look"), "heading"), place,
                             self._choice([("xbox", "A B X Y"), ("playstation", "✕ ○ □ △"), ("nintendo", "B A Y X")], config["joy_style"], lambda v: change(joy_style=v)),
                             line(_("joy_cross"), choice("joy_cross", ("disc", "arms"))),
                             line(_("opacity"), self._slider("joy_opacity", 10, 100, change)),
                             line(_("joy_all"), sizes),
                             line(_("joy_fill"), self._slider("joy_fill", 0, 100, change)),
                             switch("joy_faces", "joy_faces"), self._joy_colors(change), switch("joy_shake", "joy_shake")), False, False, 0)
        page.pack_start(card(label(_("joy_sticks"), "heading"), choice("joy_stick", ("fixed", "floating")),
                             line(_("joy_reach"), self._slider("joy_reach", 35, 100, change)), line(_("joy_dead"), self._slider("joy_dead", 0, 40, change)),
                             line(_("joy_precision"), self._slider("joy_precision", 10, 30, change)), line(_("joy_mouse"), self._slider("joy_mouse", 3, 40, change)),
                             switch("joy_tap_click", "joy_tap_click")), False, False, 0)
        page.pack_start(card(label(_("joy_buttons"), "heading"), line(_("joy_diagonals"), self._slider("joy_diagonals", 0, 100, change)),
                             label(_("joy_slide")), self._choice([("first", _("joy_first")), ("move", _("joy_move")), ("add", _("joy_add_to"))], config["joy_slide"], lambda v: change(joy_slide=v))), False, False, 0)
        self._saved = box(6)
        self._fill_saved()
        name, keep = Gtk.Entry(placeholder_text=_("joy_name"), max_length=40), Gtk.Button(label=_("joy_save"))

        def save(_widget):
            from .joystick import JoystickWindow
            text = name.get_text().strip()
            if text:
                (self.app.joystick or JoystickWindow(self.app, config)).save(text)
                name.set_text("")
                self._fill_saved()
        keep.connect("clicked", save)
        name.connect("activate", save)
        row = box(10, True)
        row.pack_start(name, True, True, 0)
        row.pack_start(keep, False, False, 0)
        page.pack_start(card(label(_("joy_saved"), "heading"), label(_("joy_saved_note"), "soft", wrap=True), self._saved, row), False, False, 0)
        return page

    def _joy_colors(self, change):
        """Four colors of its own; the editor opens under them."""
        from .joystick import COLORS
        column, row, chosen = box(10), box(8, True), [None]

        def color(part):
            return self.config["joy_colors"].get(part, COLORS[part])
        editor = ColorEditor(lambda value: (change(joy_colors={**self.config["joy_colors"], chosen[0]: value}), row.queue_draw()))
        editor.set_no_show_all(True)

        def draw(area, cr, part):
            width, height = area.get_allocated_width(), area.get_allocated_height()
            theme.rounded(cr, 1.5, 1.5, width - 3, height - 3, 9)
            cr.set_source_rgb(*theme.rgb(color(part)))
            cr.fill_preserve()
            cr.set_source_rgba(.5, .5, .5, 1)
            cr.set_line_width(3 if part == chosen[0] else 1)
            cr.stroke()

        def edit(part):
            chosen[0] = part
            editor.set_color(color(part))
            editor.set_no_show_all(False)
            editor.show_all()
            row.queue_draw()
        for part, text in (("line", "border"), ("fill", "background"), ("text", "letters"), ("press", "joy_press")):
            dot, inside, button = Gtk.DrawingArea(width_request=44, height_request=30, halign=Gtk.Align.CENTER), box(4), Gtk.Button()
            dot.connect("draw", draw, part)
            caption = label(_(text))
            caption.set_xalign(.5)
            inside.pack_start(dot, False, False, 0)
            inside.pack_start(caption, False, False, 0)
            button.add(inside)
            button.connect("clicked", lambda _b, p=part: edit(p))
            row.pack_start(button, True, True, 0)
        column.pack_start(row, False, False, 0)
        column.pack_start(editor, False, False, 0)
        return column

    def _fill_saved(self):
        for child in self._saved.get_children():
            self._saved.remove(child)

        def use(name):
            self.app.open_joystick()
            self.app.joystick.use(name)
            self.destroy()

        def forget(name):
            del self.config["joy_saved"][name]
            self.config.change()
            self._fill_saved()
        for name in sorted(self.config["joy_saved"], key=str.casefold):
            row = box(8, True)
            text = label(name)
            text.set_ellipsize(Pango.EllipsizeMode.END)
            row.pack_start(text, True, True, 0)
            for caption, action in (("joy_use", use), ("remove", forget)):
                button = Gtk.Button(label=_(caption))
                button.connect("clicked", lambda _b, n=name, a=action: a(n))
                row.pack_end(button, False, False, 0)
            self._saved.pack_start(row, False, False, 0)
        self._saved.show_all()

    # ---- updates ---------------------------------------------------------

    def _updates(self):
        updater, act, told = self.app.updater, Gtk.Button(), label("", wrap=True)
        row = box(14, True)
        row.pack_start(act, False, False, 0)
        row.pack_start(told, True, True, 0)
        bar, busy = Gtk.ProgressBar(), ("looking", "downloading", "installing")
        bar.set_no_show_all(True)

        def pulse():
            """While nobody knows how long it takes, the bar goes from side to side."""
            if updater.watch is not show or updater.state not in busy or updater.progress is not None:
                moving[0] = False
                return False
            bar.pulse()
            return True
        moving = [False]

        def show():
            state, part = updater.state, updater.progress
            bar.set_visible(state in busy or state == "ready")
            if state == "ready" or part is not None:
                bar.set_fraction(1 if state == "ready" else part)
            elif state in busy and not moving[0]:
                moving[0] = True
                GLib.timeout_add(90, pulse)
            act.set_label(_("update_install") if state == "ready" else _("update_look"))
            act.set_sensitive(state not in busy)
            (act.get_style_context().add_class if state == "ready" else act.get_style_context().remove_class)("main")
            text = f"TuxKeys {updater.version}" if state == "downloading" else _("update_" + state).format(version=updater.version) if state else ""
            told.set_text(text if part is None else f"{text}  {part:.0%}")
        act.connect("clicked", lambda _b: updater.install() if updater.state == "ready" else updater.look(asked=True))
        updater.watch = show
        self.connect("destroy", lambda _w: setattr(updater, "watch", None))
        show()
        return card(self._switch(_("update_on"), self.config["updates"], lambda v: self.config.change(updates=v)), self._switch(_("test_builds"), self.config.get("test_builds", False), lambda v: self.config.change(test_builds=v)), row, bar, label(_("update_note"), "soft", wrap=True))

    # ---- voice -----------------------------------------------------------

    def _voice(self):
        page = box(16)
        if not voice.available():
            page.pack_start(card(label(_("voice"), "heading"), label(_("voice_no_recorder"), "soft", wrap=True)), False, False, 0)
            return page
        rows = box(6)
        mine = voice.among([*self.keyboard.words.languages(self.keyboard.layout), language()], voice.LANGUAGES)
        order = list(dict.fromkeys(voice.installed() + mine)) + sorted((code for code in voice.LANGUAGES if code not in mine), key=voice_name)
        for code in dict.fromkeys(order):
            rows.pack_start(self._voice_row(code), False, False, 0)

        def show_key(active):
            self.config.change(voice_key=active)
            self.keyboard.place()
        page.pack_start(card(label(_("voice"), "heading"), label(_("voice_note"), "soft", wrap=True), self._switch(_("voice_key"), self.config["voice_key"], show_key), rows), False, False, 0)
        return page

    def _voice_row(self, code):
        row, button, bar = box(10, True), Gtk.Button(), Gtk.ProgressBar(valign=Gtk.Align.CENTER)
        row.pack_start(label(voice_name(code)), True, True, 0)
        bar.set_no_show_all(True)
        row.pack_start(bar, False, False, 0)
        row.pack_end(button, False, False, 0)
        cancel = [None]

        def show():
            button.set_label(_("remove") if code in voice.installed() else f'{_("download")} ({voice.megabytes(code)} MB)')

        def done(worked):
            cancel[0] = None
            bar.hide()
            show()
            if not worked:
                button.set_label(_("download_failed"))

        def touched(_button):
            if cancel[0]:
                cancel[0]()
                done(True)
            elif code in voice.installed():
                voice.remove(code)
                show()
            else:
                bar.set_fraction(0)
                bar.show()
                button.set_label(_("cancel"))
                cancel[0] = voice.download(code, bar.set_fraction, done)
        button.connect("clicked", touched)
        show()
        return row

    # ---- accounts --------------------------------------------------------

    def _accounts(self):
        """The passwords, by site. One shows only while somebody holds it open, and is read from the keyring at that moment."""
        config, keyring, page, rows, problem = self.config, self.keyboard.accounts, box(16), box(10), label("", "soft", wrap=True)
        find, self._opened = Gtk.SearchEntry(placeholder_text=_("search")), None

        def attempt(action, *arguments):
            try:
                action(*arguments)
                problem.set_text("")
                return True
            except NoKeyring:
                problem.set_text(_("account_no_keyring"))
                return False
            finally:
                self.app.logins.forget()

        def editor(account):
            """Login and password of one account, or of a new one."""
            name, login, password = (Gtk.Entry(placeholder_text=_(text), hexpand=True) for text in ("login_site", "login", "password"))
            password.set_visibility(False)
            password.set_input_purpose(Gtk.InputPurpose.PASSWORD)
            password.set_icon_from_icon_name(Gtk.EntryIconPosition.SECONDARY, "view-reveal-symbolic")
            password.set_icon_tooltip_text(Gtk.EntryIconPosition.SECONDARY, _("login_show"))

            def show(*_event):
                if account and not password.get_text():
                    attempt(lambda: password.set_text(keyring.password(account)))
                password.set_visibility(not password.get_visibility())
            password.connect("icon-press", show)
            save = Gtk.Button(label=_("joy_save"))
            save.get_style_context().add_class("main")

            def keep(_button):
                if account:
                    done = password.get_text() or login.get_text().strip() != account.login
                    done = done and attempt(lambda: keyring.change(account, login.get_text().strip(), password.get_text() or keyring.password(account)))
                else:
                    where = name.get_text().strip()
                    place = address(where)
                    done = where and password.get_text() and attempt(keyring.add, site(place) if place else where, login.get_text().strip(), password.get_text(), place)
                if done or account:
                    self._opened = None
                    self.refresh_accounts()
            save.connect("clicked", keep)
            buttons = box(8, True)
            buttons.pack_start(save, False, False, 0)
            if account:
                login.set_text(account.login)
                remove = Gtk.Button(label=_("remove"))
                remove.connect("clicked", lambda _b: attempt(keyring.remove, account) and (setattr(self, "_opened", None), self.refresh_accounts()))
                buttons.pack_start(remove, False, False, 0)
            column = box(8)
            for widget in ([] if account else [name]) + [login, password, buttons]:
                column.pack_start(widget, False, False, 0)
            return column

        def refresh():
            for child in rows.get_children():
                rows.remove(child)
            found, wanted = self.app.logins.accounts(), plain(find.get_text())
            before = None
            for account in sorted(found, key=lambda one: (one.name.casefold(), one.login)):
                if wanted not in plain(account.name + " " + account.login):
                    continue
                if account.name != before:
                    rows.pack_start(label(account.name), False, False, 0)
                    before = account.name
                button, line_ = Gtk.Button(), box(10, True)
                line_.pack_start(label(account.login or "—"), True, True, 0)
                line_.pack_end(label("••••••", "soft"), False, False, 0)
                button.add(line_)
                button.connect("clicked", lambda _b, path=account.path: (setattr(self, "_opened", None if self._opened == path else path), refresh()))
                rows.pack_start(button, False, False, 0)
                if self._opened == account.path:
                    rows.pack_start(editor(account), False, False, 0)
            for place in config["logins_never"]:
                again, line_ = Gtk.Button(label=_("remove")), box(10, True)
                line_.pack_start(label(f'{site(place)}: {_("login_never").lower()}', "soft"), True, True, 0)
                line_.pack_end(again, False, False, 0)
                again.connect("clicked", lambda _b, p=place: (config.change(logins_never=[one for one in config["logins_never"] if one != p]), refresh()))
                rows.pack_start(line_, False, False, 0)
            find.set_visible(len(found) > 5)
            rows.show_all()

        def browsers(active):
            set_option(active)
            config.change(logins_browsers=active)
        find.set_no_show_all(True)
        find.connect("search-changed", lambda _e: refresh())
        new = box(8)

        def blank():
            for child in new.get_children():
                new.remove(child)
            new.pack_start(editor(None), False, False, 0)
            new.show_all()
        self.refresh_accounts = lambda: (refresh(), blank())
        self.refresh_accounts()
        page.pack_start(card(label(_("accounts"), "heading"), label(_("account_note"), "soft", wrap=True),
                             self._switch(_("logins_on"), config["logins"], self.app.set_logins),
                             self._switch(_("logins_browsers"), config["logins_browsers"], browsers), label(_("logins_browsers_note"), "soft", wrap=True)), False, False, 0)
        page.pack_start(card(find, rows, problem), False, False, 0)
        page.pack_start(card(label(_("account_add"), "heading"), new), False, False, 0)
        return page

    # ---- backup ----------------------------------------------------------

    def _backup(self):
        page, result = box(16), label("", wrap=True)

        def save(path):
            try:
                store.back_up(path if path.endswith(".tuxkeys") else path + ".tuxkeys", self.config)
                result.set_text(_("backup_done"))
            except OSError as error:
                result.set_text(error.strerror)

        def bring_back(path):
            try:
                store.restore(path, self.config)
            except store.NotABackup:
                result.set_text(_("backup_bad"))
                return
            self.keyboard.clipboard.load()
            self.keyboard.refresh_emoji()
            self.keyboard.place()
            self.app.set_tray(self.config["tray"])
            self.app.open_settings("backup", fresh=True)
            self.app.settings.backup_result.set_text(_("restore_done"))
        buttons, keep, back = box(10, True), Gtk.Button(label=_("backup_save")), Gtk.Button(label=_("backup_restore"))
        keep.get_style_context().add_class("main")
        keep.connect("clicked", lambda _b: self.app.choose_file(_("backup_save"), save, save_as=time.strftime("%Y-%m-%d.tuxkeys")))
        back.connect("clicked", lambda _b: self.app.choose_file(_("backup_restore"), bring_back))
        buttons.pack_start(keep, False, False, 0)
        buttons.pack_start(back, False, False, 0)
        self.backup_result = result
        page.pack_start(card(label(_("backup"), "heading"), label(_("backup_note"), "soft", wrap=True), buttons, result), False, False, 0)
        return page

    # ---- layouts ---------------------------------------------------------

    def _layouts(self):
        page = box(16)
        self._used = box(6)
        page.pack_start(card(label(_("layouts"), "heading"), self._used), False, False, 0)
        if self.keyboard.source.can_change:
            search = Gtk.SearchEntry(placeholder_text=_("search"))
            everything = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE, activate_on_single_click=True)
            entries = sorted(((xkb.display_name(e.layout, e.variant), e) for e in xkb.catalog()), key=lambda pair: pair[0].casefold())
            for name, entry in entries:
                row, content = Gtk.ListBoxRow(), box(12, True, border_width=9)
                title = label(name)
                title.set_ellipsize(Pango.EllipsizeMode.END)
                content.pack_start(title, True, True, 0)
                content.pack_end(label(entry.layout, "soft"), False, False, 0)
                row.add(content)
                row.pair, row.words = (entry.layout, entry.variant), f"{name} {entry.name} {entry.layout} {entry.variant}".casefold()
                everything.add(row)
            everything.set_filter_func(lambda row: search.get_text().casefold().strip() in row.words)
            everything.connect("row-activated", lambda _l, row: self._add_layout(row.pair))
            search.connect("search-changed", lambda _s: everything.invalidate_filter())
            page.pack_start(card(label(_("add_layout"), "heading"), search, everything), False, False, 0)
        page.pack_start(self._dictionaries(), False, False, 0)
        page.reorder_child(page.get_children()[-1], 1)
        self.refresh_layouts()
        return page

    def _dictionaries(self):
        """Which languages suggest words. Until the user touches this, those in use."""
        suggester, keyboard, config = self.keyboard.words, self.keyboard, self.config
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=5, column_spacing=4, row_spacing=4, homogeneous=True)
        active = suggester.languages(keyboard.layout)

        def changed(_button):
            config.change(dictionaries=[button.code for button in buttons if button.get_active()])
        buttons = []
        for code in words.available():
            button = Gtk.ToggleButton(label=words.NAMES.get(code, code), active=code in active)
            button.get_child().set_ellipsize(Pango.EllipsizeMode.END)
            button.code = code
            button.connect("toggled", changed)
            buttons.append(button)
            grid.add(button)
        return card(self._switch(_("suggestions"), config["suggestions"], lambda v: self._look(suggestions=v)), grid)

    def refresh_layouts(self):
        keyboard = self.keyboard
        for child in self._used.get_children():
            self._used.remove(child)
        for index, pair in enumerate(keyboard.layouts):
            row, use = box(6, True), Gtk.Button(label=xkb.display_name(*pair))
            use.get_child().set_xalign(0)
            if index == keyboard.current:
                use.get_style_context().add_class("main")
            use.set_sensitive(keyboard.source.can_switch or index == keyboard.current)
            use.connect("clicked", lambda _b, i=index: keyboard.switch_layout(i))
            row.pack_start(use, True, True, 0)
            if keyboard.source.can_change and len(keyboard.layouts) > 1:
                remove = Gtk.Button(label=_("remove"))
                remove.connect("clicked", lambda _b, p=pair: self._remove_layout(p))
                row.pack_end(remove, False, False, 0)
            self._used.pack_start(row, False, False, 0)
        self._used.show_all()

    def _add_layout(self, pair):
        used = list(self.keyboard.layouts)
        if pair in used:
            self.keyboard.switch_layout(used.index(pair))
        else:
            self.keyboard.use_layouts(used[:MOST_LAYOUTS - 1] + [pair], pair)

    def _remove_layout(self, pair):
        left = [other for other in self.keyboard.layouts if other != pair]
        self.keyboard.use_layouts(left, self.keyboard.layout if pair != self.keyboard.layout else left[0])
