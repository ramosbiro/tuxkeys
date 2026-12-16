"""The About page: what the keyboard can do, and how to help it."""
import math
import time

from gi.repository import Gtk, Pango, PangoCairo

from . import __version__, emoji, i18n, theme, xkb
from .i18n import _

# one key from each corner of the world
CAPS = "ãЖعあñ한üहçΩש中ğกљøǝბåԱßيღőমłทאёவéЩカþతęفăĸ語ýЦאπ"
FEATURES = (("ç", "f_layouts"), ("F1", "f_keys"), ("abc", "f_words"), ("😀", "f_emoji"), ("⎘", "f_clipboard"), ("◎", "f_touchpad"), ("✛", "f_joystick"), ("▮", "f_voice"), ("✱", "f_accounts"), ("Ctrl", "f_shortcuts"), ("⇔", "f_tools"), ("Aa", "f_custom"), ("⟲", "f_backup"), ("⌁", "f_private"))


def _cap(cr, text, x, y, side, fill, ink, size=.42):
    theme.rounded(cr, x, y, side, side, side * .2)
    cr.set_source_rgba(*fill)
    cr.fill()
    layout = PangoCairo.create_layout(cr)
    font = Pango.FontDescription("Sans Bold")
    font.set_absolute_size(side * size * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_text(text, -1)
    box = layout.get_pixel_extents()[1]
    cr.move_to(x + (side - box.width) / 2 - box.x, y + (side - box.height) / 2 - box.y)
    cr.set_source_rgba(*ink)
    PangoCairo.show_layout(cr, layout)


class Hero(Gtk.DrawingArea):
    """A keyboard of every alphabet; a wave of light crosses it."""
    BLUE, KEY, GOLD = (.078, .153, .353), (.137, .247, .498), (1, .796, .341)

    def __init__(self):
        super().__init__(height_request=196)
        self._start = time.monotonic()
        self.connect("draw", self._draw)
        if self.get_settings().get_property("gtk-enable-animations"):
            self.add_tick_callback(lambda w, _c: w.queue_draw() or True)

    def _draw(self, _widget, cr):
        width, height, now = self.get_allocated_width(), self.get_allocated_height(), time.monotonic() - self._start
        theme.rounded(cr, 0, 0, width, height, 14)
        cr.clip()
        cr.set_source_rgb(*self.BLUE)
        cr.paint()
        side, step = 46, 52
        for row in range(height // step + 2):
            for column in range(width // step + 2):
                x, y = column * step - (row % 2) * step * .5 - 14, row * step - 16
                glow = max(0, math.cos((x * .9 + y * 1.6) / 190 - now * 1.15)) ** 7
                fill = tuple(k + (g - k) * glow for k, g in zip(self.KEY, self.GOLD))
                _cap(cr, CAPS[(row * 17 + column) % len(CAPS)], x, y - 3 * glow, side, (*fill, .55 + .45 * glow), (*((.08, .15, .35) if glow > .5 else (.96, .97, .98)), .30 + .70 * glow))
        shade = 232
        theme.rounded(cr, (width - shade * 1.5) / 2, height / 2 - 52, shade * 1.5, 104, 18)
        cr.set_source_rgba(*self.BLUE, .93)
        cr.fill()
        layout = PangoCairo.create_layout(cr)
        for text, font, y, color in (("TuxKeys", "Sans ExtraBold 30", height / 2 - 12, (.96, .97, .98)), (f"{__version__}", "Sans 12", height / 2 + 28, self.GOLD)):
            layout.set_font_description(Pango.FontDescription(font))
            layout.set_text(text, -1)
            box = layout.get_pixel_extents()[1]
            cr.move_to((width - box.width) / 2, y - box.height / 2)
            cr.set_source_rgb(*color)
            PangoCairo.show_layout(cr, layout)


def build_about(app, updates):
    from .settings import box, card, label
    page = box(16)
    page.pack_start(Hero(), False, False, 0)

    numbers = box(12, True, homogeneous=True)
    for amount, text in ((len(list(xkb.catalog())), "n_layouts"), (emoji.count(), "n_emoji"), (len(i18n.available()), "n_languages")):
        value, caption = label(f"{amount:n}", "number"), label(_(text), "soft")
        value.set_xalign(.5)
        caption.set_xalign(.5)
        numbers.pack_start(card(value, caption, spacing=0), True, True, 0)
    page.pack_start(numbers, False, False, 0)

    help_us, words, give = box(20, True), box(4), Gtk.Button(label=_("donate") + "  ♥", valign=Gtk.Align.CENTER)
    help_us.get_style_context().add_class("donate")
    words.pack_start(label(_("donate_title"), "heading"), False, False, 0)
    words.pack_start(label(_("donate_text"), wrap=True), False, False, 0)
    give.connect("clicked", lambda _b: app.donate())
    help_us.pack_start(words, True, True, 0)
    help_us.pack_end(give, False, False, 0)
    page.pack_start(help_us, False, False, 0)

    features = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, min_children_per_line=2, homogeneous=True, column_spacing=12, row_spacing=12)
    for sign, name in FEATURES:
        picture = Gtk.DrawingArea(width_request=46, height_request=46, valign=Gtk.Align.START)
        picture.connect("draw", lambda _a, cr, s=sign: _cap(cr, s, 1, 1, 44, (*Hero.BLUE, 1), (*Hero.GOLD, 1), .30 if len(s) > 2 else .44))
        row, text = box(14, True), box(2)
        text.pack_start(label(_({"f_words": "suggestions", "f_touchpad": "touchpad", "f_joystick": "joystick", "f_voice": "voice", "f_accounts": "accounts"}.get(name, name)), "heading", wrap=True), False, False, 0)
        text.pack_start(label(_(name + "_d"), "soft", wrap=True), False, False, 0)
        row.pack_start(picture, False, False, 0)
        row.pack_start(text, True, True, 0)
        for child in text.get_children():
            child.set_max_width_chars(22)
        features.add(card(row))
    page.pack_start(features, False, False, 0)

    links = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=3, column_spacing=8, row_spacing=8)
    for text, address in (("website", app.WEBSITE), ("code", app.CODE), ("report", app.CODE + "/issues/new/choose")):
        button = Gtk.Button(label=_(text))
        button.connect("clicked", lambda _b, a=address: app.open_link(a))
        links.add(button)
    page.pack_start(updates, False, False, 0)
    page.pack_start(links, False, False, 0)
    page.pack_start(label(_("license"), "soft", wrap=True), False, False, 0)
    return page
