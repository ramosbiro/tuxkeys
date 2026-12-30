"""Which keys exist and where.

The whole PC keyboard has rows of 1600 units. Smaller windows get fewer keys
instead of tiny ones: first without the function and navigation keys, then the
letters alone, like a phone, with a second page for everything else.
"""
from collections import namedtuple

from .keycodes import KEYS

# kind: char (legend from XKB), func (fixed legend), mod (latches), action (handled by the window)
Key = namedtuple("Key", "name weight kind legend")

# Countries whose standard keyboard has no extra key next to the left Shift
ANSI = {"us", "ph", "in", "th", "tw", "cn", "vn", "my", "id", "kh", "la", "mm", "bd", "np", "lk", "pk", "bt", "mn", "ge", "am", "il", "ara", "eg", "ir", "iq", "af", "sy",
        "et", "ng", "gh", "ke", "tz", "cm", "sn", "ml", "gn", "cd", "bw", "za", "nec_vndr/jp", "kr", "au", "nz", "ru", "ua", "by", "kz", "kg", "uz", "tj", "tm", "az", "mv", "epo", "brai", "trans", "apl", "latam_us"}


def standard_for(layout):
    """ABNT2 for Brazil, JIS for Japan, KS for Korea, ANSI or ISO elsewhere."""
    return {"br": "abnt2", "jp": "jis", "kr": "ks"}.get(layout, "ansi" if layout in ANSI else "iso")


def _char(*names, weight=100):
    return [Key(n, weight, "char", "") for n in names]


def _func(name, legend, weight=100):
    return Key(name, weight, "func", legend)


def _mod(name, legend, weight):
    return Key(name, weight, "mod", legend)


def _row_top():
    return [_func("ESC", "Esc")] + [_func(f"F{i}", f"F{i}") for i in range(1, 13)] + [_func("HOME", "Home", 150), _func("END", "End", 150)]


def _arrow(standard):
    """How wide the arrows are. "Up" stands on "down", and Page Down on "right" and on the key that hides the keyboard."""
    return 84 if standard == "iso" else 80


def _row_bottom(standard):
    left = [_mod("LEFTCTRL", "Ctrl", 125), _mod("LEFTMETA", "❖", 125), _mod("LEFTALT", "Alt", 125), Key("@layout", 100, "action", "layout")]
    space, altgr = [Key("SPACE", 0, "char", "")], _mod("RIGHTALT", "AltGr", 100)
    if standard == "jis":
        middle = [_func("MUHENKAN", "無変換", 80)] + space + [_func("HENKAN", "変換", 80), _func("KATAKANAHIRAGANA", "かな", 80), altgr._replace(weight=80)]
    elif standard == "ks":
        middle = [_func("HANJA", "한자", 80)] + space + [_func("HANGEUL", "한/영", 100), altgr._replace(weight=80)]
    else:
        middle = space + [altgr]
    side = _arrow(standard)
    right = [Key(f"@{name}", 90, "action", name) for name in ("size", "settings")] + [_func("COMPOSE", "☰", 90)]
    right += [_func("LEFT", "←", side), _func("DOWN", "↓", side), _func("RIGHT", "→", side), Key("@hide", side, "action", "hide")]
    row = left + middle + right
    spare = 1600 - sum(k.weight for k in row)  # the space bar takes whatever is left
    return [k._replace(weight=spare) if k.name == "SPACE" else k for k in row]


def rows(standard, functions=True):
    """Without the function row, Esc moves down next to the digits."""
    result = _rows(standard)
    if functions:
        return result
    second = [_func("ESC", "Esc")] + [k._replace(weight=100) if k.name == "BACKSPACE" and k.weight > 100 else k for k in result[1]]
    spare = 1600 - sum(k.weight for k in second)  # JIS has one key more: the wide keys give way
    if spare < 0:
        second = [k._replace(weight=k.weight - 50) if k.name in ("ESC", "INSERT") else k for k in second]
    return [second] + result[2:]


def _rows(standard):
    backspace = Key("BACKSPACE", 200, "func", "⌫")
    digits = ["GRAVE"] + list("1234567890") + ["MINUS", "EQUAL"]
    extra = []
    if standard == "jis":
        extra, backspace = ["YEN"], backspace._replace(weight=100)
    second = _char(*digits, *extra) + [backspace, _func("INSERT", "Ins")]
    third = [_func("TAB", "Tab ⇥", 135)] + _char(*"QWERTYUIOP", "LEFTBRACE", "RIGHTBRACE") + _char("BACKSLASH", weight=165) + [_func("DELETE", "Del")]
    fourth = [Key("CAPSLOCK", 158, "mod", "Caps")] + _char(*"ASDFGHJKL", "SEMICOLON", "APOSTROPHE") + [_func("ENTER", "Enter ↵", 242), _func("PAGEUP", "PgUp")]
    letters = _char(*"ZXCVBNM", "COMMA", "DOT", "SLASH")
    before = _char("102ND") if standard in ("iso", "abnt2") else []
    after = _char("RO") if standard in ("abnt2", "jis") else []
    side = _arrow(standard)
    spare = 1600 - sum(k.weight for k in before + letters + after) - 3 * side
    left = 180 if standard == "jis" else spare // 2  # both the same; the Japanese one has no key beside the left Shift, and Z has to stay under S
    right = spare - left
    fifth = [_mod("LEFTSHIFT", "⇧", left)] + before + letters + after + [_mod("RIGHTSHIFT", "⇧", right), _func("UP", "↑", side), _func("PAGEDOWN", "PgDn", 2 * side)]
    return [_row_top(), second, third, fourth, fifth, _row_bottom(standard)]


def code(key):
    return KEYS.get(key.name)


WHOLE, SMALL, PHONE = range(3)
WIDTH = {WHOLE: 1600, SMALL: 1430, PHONE: 1000}   # units in the widest row
TOP, MIDDLE, LOW = list("QWERTYUIOP") + ["LEFTBRACE", "RIGHTBRACE"], list("ASDFGHJKL") + ["SEMICOLON", "APOSTROPHE"], ["102ND"] + list("ZXCVBNM") + ["COMMA", "DOT", "SLASH", "RO"]


def level_for(width, least, allowed=PHONE):
    """The richest keyboard whose keys are at least this many pixels wide."""
    return next((level for level in (WHOLE, SMALL, PHONE) if level >= allowed or width * 100 / WIDTH[level] >= least), allowed)


def small_rows(standard):
    """No function row, no navigation column."""
    rows = [[key for key in row if key.name not in ("INSERT", "DELETE", "PAGEUP", "PAGEDOWN", "UP", "COMPOSE")] for row in _rows(standard)[1:]]
    last = [key._replace(weight=90) if key.kind in ("mod", "action") else key for key in rows[-1] if key.name not in ("LEFT", "DOWN", "RIGHT", "@size", "@hide")]
    rows[-1] = last + [_func(name, sign, 80) for name, sign in (("LEFT", "←"), ("UP", "↑"), ("DOWN", "↓"), ("RIGHT", "→"))] + [Key("@hide", 90, "action", "hide")]
    return [_stretch(row, 1430, "SPACE") for row in rows]


def phone_rows(is_letter, symbols=False):
    """Only what this language writes with; `is_letter` knows which keys are letters."""
    if symbols:
        rows = [_char(*"1234567890"), _char("GRAVE", "MINUS", "EQUAL", "LEFTBRACE", "RIGHTBRACE", "BACKSLASH", "SEMICOLON", "APOSTROPHE", "SLASH", "102ND"),
                [_func("ESC", "Esc"), _func("TAB", "Tab"), _mod("LEFTCTRL", "Ctrl", 100), _mod("LEFTMETA", "❖", 100), _mod("LEFTALT", "Alt", 100), _mod("RIGHTALT", "AltGr", 100),
                 _func("INSERT", "Ins"), _func("DELETE", "Del"), _func("HOME", "Home"), _func("END", "End")],
                [_mod("LEFTSHIFT", "⇧", 150)] + [_func(name, sign) for name, sign in (("LEFT", "←"), ("UP", "↑"), ("DOWN", "↓"), ("RIGHT", "→"), ("PAGEUP", "PgUp"), ("PAGEDOWN", "PgDn"), ("CAPSLOCK", "Caps"))]
                + [_func("BACKSPACE", "⌫", 150)]]
    else:
        letters = [[name for name in row if len(name) == 1 or is_letter(name)] for row in (TOP, MIDDLE, LOW)]
        rows = [_char(*"1234567890"), _char(*letters[0]), _char(*letters[1]), [_mod("LEFTSHIFT", "⇧", 150)] + _char(*letters[2]) + [_func("BACKSPACE", "⌫", 150)]]
    widest = max(sum(key.weight for key in row) for row in rows)
    low = [name for name in ("COMMA", "DOT") if symbols or name not in letters[2]]
    rows.append(_stretch([Key("@symbols", 130, "func", "ABC" if symbols else "?123"), Key("@layout", 100, "action", "layout")] + _char(*low[:1]) + [Key("SPACE", 0, "char", "")] + _char(*low[1:])
                         + [Key("@size", 100, "action", "size"), Key("@hide", 100, "action", "hide"), _func("ENTER", "↵", 130)], widest, "SPACE"))
    return rows


def game_rows():
    """Split, for games: the left hand on W A S D, the right one on the arrows."""
    left = [[_func("ESC", "Esc"), *_char(*"12345")], [_func("TAB", "Tab"), *_char(*"QWERT")], [_func("LEFTSHIFT", "⇧"), *_char(*"ASDFG")], [_func("LEFTCTRL", "Ctrl"), *_char(*"ZXCVB")],
            [_func("LEFTALT", "Alt"), Key("SPACE", 500, "char", "")]]
    right = [[*_char(*"67890"), _func("BACKSPACE", "⌫")], [*_char(*"YUIOP"), _func("ENTER", "↵")], [*_char(*"HJKL"), Key("@size", 100, "action", "size"), Key("@hide", 100, "action", "hide")],
             [*_char(*"NM"), *_char("COMMA"), _func("UP", "↑"), *_char("DOT", "SLASH")], [Key("SPACE", 200, "char", ""), _func("LEFT", "←"), _func("DOWN", "↓"), _func("RIGHT", "→"), _func("RIGHTSHIFT", "⇧")]]
    return [a + b for a, b in zip(left, right)]


def _stretch(row, width, name):
    spare = width - sum(key.weight for key in row)
    if name in [key.name for key in row]:
        return [key._replace(weight=key.weight + spare) if key.name == name else key for key in row]
    return [key._replace(weight=key.weight * width / (width - spare)) for key in row]


def halves(row, widest):
    """For two thumbs: (left, right), each key on its side, the space bar on both."""
    left, right, x = [], [], (widest - sum(key.weight for key in row)) / 2
    for key in row:
        middle, end = widest / 2, x + key.weight
        if x < middle < end and key.name == "SPACE":
            left.append(key._replace(weight=middle - x))
            right.append(key._replace(weight=end - middle))
        else:
            (left if x + key.weight / 2 <= middle else right).append(key)
        x = end
    return left, right
