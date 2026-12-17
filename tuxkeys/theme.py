"""Colors. A theme is eight hex values; the user may replace any of them, give games a color of their own, and tell the
letters and numbers from the symbols and from the special keys."""

PARTS = ("background", "background2", "key", "special", "text", "soft", "accent", "line", "game", "sym_key", "sym_text", "sym_line", "special_text", "special_line")
# the key, its letter and its border, for: letters and numbers, symbols, special keys
GROUPS = (("key", "text", "line"), ("sym_key", "sym_text", "sym_line"), ("special", "special_text", "special_line"))
LIKE = {"sym_key": "key", "sym_text": "text", "sym_line": "line", "special_text": "text", "special_line": "line"}  # until somebody chooses


def _theme(*colors):
    return dict(zip(PARTS, colors))


THEMES = {
    "black":    _theme("#000000", "#1b2a38", "#1b1d20", "#000000", "#ebebeb", "#999999", "#3daee9", "#2b2d30"),
    "graphite": _theme("#24272b", "#3a3f46", "#363a40", "#2b2f34", "#f0f1f2", "#a3a9b0", "#ffb454", "#454a51"),
    "light":    _theme("#e6e8eb", "#c9d3de", "#ffffff", "#d5d9de", "#17191c", "#666b70", "#0b73b8", "#c3c8ce"),
    "paper":    _theme("#d9d2c5", "#c4b8a2", "#f6f1e6", "#c9bfac", "#2d2a24", "#7a7163", "#a8452c", "#b9ae9a"),
    "navy":     _theme("#14275a", "#35518f", "#1f3879", "#182f68", "#f5f7fb", "#9db0dd", "#ffcb57", "#35518f"),
    "teal":     _theme("#05262b", "#0d464d", "#0d3a41", "#07303a", "#eef5f1", "#8fb3b0", "#f0a35a", "#17545c"),
    "plum":     _theme("#2e0f22", "#5c2547", "#4b1c38", "#3a142b", "#fbf3f0", "#c79ab1", "#ff9270", "#6b2f52"),
    "forest":   _theme("#14231a", "#2c4a35", "#22392a", "#1a2d21", "#eaf2e6", "#93ac97", "#a7d46f", "#35523e"),
    "lavender": _theme("#e2dcf2", "#c3b5e8", "#faf8ff", "#d0c6ea", "#2a2140", "#776b96", "#7a4fd0", "#bcb0dc"),
    "rose":     _theme("#f6dde1", "#eab4bf", "#fff8f8", "#edc7ce", "#43202a", "#97666f", "#cc3560", "#dfb0ba"),
    "terminal": _theme("#07100a", "#10301a", "#0d1a11", "#07100a", "#7dfc9b", "#3f9a57", "#e9ff70", "#1d4a2a"),
    "contrast": _theme("#000000", "#000000", "#000000", "#000000", "#ffffff", "#ffff00", "#00ffff", "#ffffff"),
}


def rgb(color):
    return tuple(int(color[i:i + 2], 16) / 255 for i in (1, 3, 5))


def colors(config):
    """The chosen theme with the user's own colors on top, as hex."""
    chosen = dict(THEMES.get(config["theme"], THEMES["black"]))
    chosen.update({part: value for part, value in config["colors"].items() if part in PARTS})
    chosen.setdefault("game", chosen["accent"])
    for part, other in LIKE.items():
        chosen.setdefault(part, chosen[other])
    return chosen


def is_light(color):
    r, g, b = rgb(color)
    return .299 * r + .587 * g + .114 * b > .55


def rounded(cr, x, y, w, h, r):
    r, quarter = max(0, min(r, w / 2, h / 2)), 1.5707963
    cr.new_sub_path()
    for cx, cy, start in ((x + w - r, y + r, -1), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2)):
        cr.arc(cx, cy, r, start * quarter, (start + 1) * quarter)
    cr.close_path()
