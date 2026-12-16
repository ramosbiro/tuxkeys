"""Strips and grids that follow the finger and keep gliding: emoji and copies."""
import math
import time

import cairo
import gi

gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Pango, PangoCairo  # noqa: E402

from .theme import rounded  # noqa: E402

SLOP = 12        # pixels before a touch becomes a drag
FRICTION = 3.2   # per second

_pictures, _known = {}, {}


def _layout(cr, text, size):
    layout = PangoCairo.create_layout(cr)
    font = Pango.FontDescription("Noto Color Emoji, Emoji")
    font.set_absolute_size(size * Pango.SCALE)
    layout.set_font_description(font)
    layout.set_text(text, -1)
    return layout


def drawable(text):
    """Does this system's emoji font have it? Missing joins fall apart into several glyphs."""
    if text not in _known:
        layout = _layout(cairo.Context(cairo.ImageSurface(cairo.FORMAT_ARGB32, 1, 1)), text, 32)
        _known[text] = layout.get_unknown_glyphs_count() == 0 and layout.get_pixel_extents()[1].width < 56
    return _known[text]


def picture(text, size, scale):
    key = (text, round(size), scale)
    if key not in _pictures:
        if len(_pictures) > 4000:
            _pictures.clear()
        side = math.ceil(size * 1.4)
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, side * scale, side * scale)
        surface.set_device_scale(scale, scale)
        cr = cairo.Context(surface)
        layout = _layout(cr, text, size)
        box = layout.get_pixel_extents()[1]
        cr.move_to((side - box.width) / 2 - box.x, (side - box.height) / 2 - box.y)
        PangoCairo.show_layout(cr, layout)
        _pictures[key] = surface
    return _pictures[key]


def draw_emoji(cr, text, cx, cy, size, scale):
    surface = picture(text, size, scale)
    side = surface.get_width() / scale
    cr.set_source_surface(surface, round(cx - side / 2), round(cy - side / 2))
    cr.paint()


class Scroller:
    def __init__(self, vertical):
        self.vertical, self.items, self.offset = vertical, [], 0
        self.x = self.y = self.width = self.height = 0
        self.cell, self.line, self.columns, self._speed, self._last, self._clock = 1, 1, 1, 0, None, 0

    def place(self, x, y, width, height, cell):
        self.x, self.y, self.width, self.height = x, y, width, height
        self.columns = max(1, int(width // cell)) if self.vertical else 1
        self.cell = self.line = width / self.columns if self.vertical else cell
        self._clamp()

    def show(self, items):
        self.items = [item for item in items if drawable(item)]
        self.offset = self._speed = 0

    def contains(self, x, y):
        return self.x <= x < self.x + self.width and self.y <= y < self.y + self.height

    def _limit(self):
        if self.vertical:
            return max(0, math.ceil(len(self.items) / self.columns) * self.line - self.height)
        return max(0, len(self.items) * self.cell - self.width)

    def _clamp(self):
        bounded = min(self._limit(), max(0, self.offset))
        stopped, self.offset = bounded != self.offset, bounded
        return stopped

    def item_at(self, x, y):
        if self.vertical:
            index = int((y - self.y + self.offset) // self.line) * self.columns + min(self.columns - 1, int((x - self.x) // self.cell))
        else:
            index = int((x - self.x + self.offset) // self.cell)
        return index if 0 <= index < len(self.items) else None

    def grab(self, x, y):
        self._last, self._speed = (x, y, time.monotonic()), 0

    def drag(self, x, y):
        now = time.monotonic()
        step = (self._last[1] - y) if self.vertical else (self._last[0] - x)
        self._speed = .6 * self._speed + .4 * step / max(.004, now - self._last[2])
        self._last = (x, y, now)
        self.scroll(step)

    def scroll(self, step):
        self.offset += step
        self._clamp()

    def drop(self):
        """Returns whether it keeps gliding."""
        if time.monotonic() - self._last[2] > .08:
            self._speed = 0
        self._clock = time.monotonic()
        return abs(self._speed) > 40

    def glide(self):
        now = time.monotonic()
        step, self._clock = now - self._clock, now
        self.offset += self._speed * step
        self._speed *= math.exp(-FRICTION * step)
        return not self._clamp() and abs(self._speed) > 25

    def draw(self, cr, pressed, highlight, scale):
        cr.save()
        cr.rectangle(self.x, self.y, self.width, self.height)
        cr.clip()
        first = int(self.offset // self.cell) * self.columns
        seen = (int((self.height if self.vertical else self.width) // self.cell) + 2) * self.columns
        row_height = self.cell if self.vertical else self.height
        for index in range(first, min(len(self.items), first + seen)):
            line, column = divmod(index, self.columns)
            if self.vertical:
                cx, cy = self.x + (column + .5) * self.cell, self.y + (line + .5) * self.cell - self.offset
            else:
                cx, cy = self.x + (index + .5) * self.cell - self.offset, self.y + self.height / 2
            if index == pressed:
                cr.arc(cx, cy, min(self.cell, row_height) * .48, 0, 2 * math.pi)
                cr.set_source_rgba(*highlight)
                cr.fill()
            draw_emoji(cr, self.items[index], cx, cy, min(self.cell, row_height) * .60, scale)
        cr.restore()


class Cards(Scroller):
    """Copies, as cards: the first lines of a text, or the picture."""

    def __init__(self):
        super().__init__(vertical=True)
        self._thumbnails = {}

    def place(self, x, y, width, height, cell):
        super().place(x, y, width, height, max(230, width / 5))
        self.line = cell * 1.9
        self._clamp()

    def show(self, items):
        self.items = list(items)
        self._thumbnails = {key: value for key, value in self._thumbnails.items() if any(key == id(item) for item in items)}
        self._clamp()

    def _thumbnail(self, item, width, height, load):
        if id(item) not in self._thumbnails:
            image = load(item[1])
            if image:
                ratio = min(width / image.get_width(), height / image.get_height(), 1)
                image = image.scale_simple(max(1, int(image.get_width() * ratio)), max(1, int(image.get_height() * ratio)), 2)
            self._thumbnails[id(item)] = image
        return self._thumbnails[id(item)]

    def paint(self, cr, pressed, colors, style, pinned, load):
        """`style`: font description, corner radius, border width."""
        font, radius, border = style
        cr.save()
        cr.rectangle(self.x, self.y, self.width, self.height)
        cr.clip()
        for index, item in enumerate(self.items):
            row, column = divmod(index, self.columns)
            x, y = self.x + column * self.cell + 3, self.y + row * self.line - self.offset + 3
            w, h = self.cell - 6, self.line - 6
            if y + h < self.y or y > self.y + self.height:
                continue
            cr.save()
            rounded(cr, x, y, w, h, radius)
            cr.set_source_rgb(*colors["key"])
            cr.fill_preserve()
            if index == pressed:
                cr.set_source_rgba(*colors["accent"], .34)
                cr.fill_preserve()
            fixed = index < pinned
            if border or fixed:
                cr.set_source_rgb(*colors["accent" if fixed else "line"])
                cr.set_line_width(2 if fixed else border)
                cr.stroke_preserve()
            cr.clip()
            if item[0].startswith("image"):
                image = self._thumbnail(item, w - 12, h - 12, load)
                if image:
                    Gdk.cairo_set_source_pixbuf(cr, image, x + (w - image.get_width()) / 2, y + (h - image.get_height()) / 2)
                    cr.paint()
            else:
                layout = PangoCairo.create_layout(cr)
                layout.set_font_description(font)
                layout.set_text(item[1][:600].decode(errors="replace").strip(), -1)
                layout.set_width(int((w - 20) * Pango.SCALE))
                layout.set_height(int((h - 16) * Pango.SCALE))
                layout.set_wrap(Pango.WrapMode.WORD_CHAR)
                layout.set_ellipsize(Pango.EllipsizeMode.END)
                cr.move_to(x + 10, y + 8)
                cr.set_source_rgb(*colors["text"])
                PangoCairo.show_layout(cr, layout)
            cr.restore()
        cr.restore()


class Stickers(Scroller):
    """The user's own pictures and GIFs, after a cell that adds one. Items are paths; None is that cell."""

    def __init__(self):
        super().__init__(vertical=True)
        self._images = {}

    def place(self, x, y, width, height, cell):
        super().place(x, y, width, height, max(84, cell * 1.9))

    def show(self, items):
        self.items, self.offset = [None, *items], 0

    def paint(self, cr, pressed, colors, radius):
        cr.save()
        cr.rectangle(self.x, self.y, self.width, self.height)
        cr.clip()
        for index, path in enumerate(self.items):
            row, column = divmod(index, self.columns)
            x, y, side = self.x + column * self.cell + 3, self.y + row * self.line - self.offset + 3, self.cell - 6
            if y + side < self.y or y > self.y + self.height:
                continue
            if path is None or index == pressed:
                rounded(cr, x, y, side, side, radius)
                cr.set_source_rgb(*colors["key" if path is None else "special"])
                cr.fill()
            if path is None:
                cr.set_source_rgb(*colors["accent"])
                cr.set_line_width(max(2, side * .05))
                for dx, dy in ((.18, 0), (0, .18)):
                    cr.move_to(x + side * (.5 - dx), y + side * (.5 - dy))
                    cr.line_to(x + side * (.5 + dx), y + side * (.5 + dy))
                cr.stroke()
                continue
            key = path, int(side)
            if key not in self._images:
                try:
                    self._images[key] = GdkPixbuf.Pixbuf.new_from_file_at_size(path, int(side) - 8, int(side) - 8)
                except GLib.Error:
                    self._images[key] = None
            image = self._images[key]
            if image:
                Gdk.cairo_set_source_pixbuf(cr, image, x + (side - image.get_width()) / 2, y + (side - image.get_height()) / 2)
                cr.paint()
        cr.restore()
