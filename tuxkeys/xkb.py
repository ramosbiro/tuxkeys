"""Key labels for every layout in the system's XKB database, through libxkbcommon.

Nothing is hard-coded: what the compositor types is what we draw, because both
read the same database (xkeyboard-config).
"""
import ctypes as C
import functools
import gettext
import os
import unicodedata
import xml.etree.ElementTree as ET
from collections import namedtuple

_lib = None
_RULES = ("/usr/share/X11/xkb/rules", "/usr/share/xkeyboard-config-2/rules", "/usr/local/share/X11/xkb/rules")
_EVDEV_OFFSET = 8  # XKB key code = evdev code + 8

Label = namedtuple("Label", "text dead")
EMPTY = Label("", False)

# keysyms that print nothing but still deserve a legend
_NAMED = {
    "nobreakspace": "⍽", "space": "", "Multi_key": "⎄", "Compose": "⎄", "ISO_Level3_Shift": "AltGr", "Mode_switch": "Alt", "ISO_Level5_Shift": "⇮",
    "Hangul": "한/영", "Hangul_Hanja": "한자", "Zenkaku_Hankaku": "半/全", "Henkan_Mode": "変換", "Henkan": "変換", "Muhenkan": "無変換", "Hiragana_Katakana": "かな",
    "Eisu_toggle": "英数", "U200C": "ZWNJ", "U200D": "ZWJ", "U200E": "LRM", "U200F": "RLM", "U202F": "⍽",
}
_DEAD = {
    "grave": "`", "acute": "´", "circumflex": "^", "tilde": "~", "perispomeni": "~", "macron": "¯", "breve": "˘", "abovedot": "˙", "diaeresis": "¨",
    "abovering": "˚", "doubleacute": "˝", "caron": "ˇ", "cedilla": "¸", "ogonek": "˛", "iota": "ͺ", "voiced_sound": "゛", "semivoiced_sound": "゜",
    "belowdot": "․", "hook": "̉", "horn": "̛", "stroke": "/", "abovecomma": "᾿", "psili": "᾿", "abovereversedcomma": "῾", "dasia": "῾",
    "doublegrave": "̏", "belowring": "̥", "belowmacron": "ˍ", "belowcircumflex": "̭", "belowtilde": "̰", "belowbreve": "̮", "belowdiaeresis": "̤",
    "invertedbreve": "̑", "belowcomma": ",", "currency": "¤", "greek": "µ", "lowline": "_", "aboveverticalline": "̍", "belowverticalline": "̩", "longsolidusoverlay": "̸",
}


class _Names(C.Structure):
    _fields_ = [(n, C.c_char_p) for n in ("rules", "model", "layout", "variant", "options")]


def _load():
    global _lib
    if _lib is None:
        lib = C.CDLL("libxkbcommon.so.0")
        pointer = C.c_void_p
        lib.xkb_context_new.restype = pointer
        lib.xkb_context_new.argtypes = [C.c_int]
        lib.xkb_context_set_log_level.argtypes = [pointer, C.c_int]
        lib.xkb_keymap_new_from_names.restype = pointer
        lib.xkb_keymap_new_from_names.argtypes = [pointer, C.POINTER(_Names), C.c_int]
        lib.xkb_keymap_unref.argtypes = [pointer]
        lib.xkb_keymap_num_levels_for_key.argtypes = [pointer, C.c_uint32, C.c_uint32]
        lib.xkb_keymap_num_levels_for_key.restype = C.c_uint32
        lib.xkb_keymap_key_get_syms_by_level.argtypes = [pointer, C.c_uint32, C.c_uint32, C.c_uint32, C.POINTER(C.POINTER(C.c_uint32))]
        lib.xkb_keysym_get_name.argtypes = [C.c_uint32, C.c_char_p, C.c_size_t]
        lib.xkb_keysym_to_utf8.argtypes = [C.c_uint32, C.c_char_p, C.c_size_t]
        lib.context = lib.xkb_context_new(0)
        lib.xkb_context_set_log_level(lib.context, 10)  # critical only: some rare variants warn
        _lib = lib
    return _lib


def _label(sym):
    lib, buffer = _load(), C.create_string_buffer(64)
    lib.xkb_keysym_get_name(sym, buffer, 64)
    name = buffer.value.decode()
    if name in ("NoSymbol", "VoidSymbol"):
        return EMPTY
    if name.startswith("dead_"):
        return Label(_visible(_DEAD.get(name[5:], name[5:6])), True)
    if name in _NAMED:
        return Label(_NAMED[name], False)
    lib.xkb_keysym_to_utf8(sym, buffer, 64)
    text = buffer.value.decode("utf-8", "replace")
    if not text or ord(text[0]) < 32 or ord(text[0]) == 127:
        return EMPTY
    if unicodedata.category(text[0]) == "Cf":  # invisible control, e.g. directional marks
        return Label(_NAMED.get(name, unicodedata.name(text[0], "").split(" ")[0][:4]), False)
    return Label(_visible(text), False)


def _visible(text):
    """Combining marks need a base to be seen."""
    return "◌" + text if text and unicodedata.combining(text[0]) or text and unicodedata.category(text[0]) in ("Mn", "Mc") else text


@functools.lru_cache(maxsize=16)
def labels(layout, variant=""):
    """{evdev code: (base, shift, altgr, shift+altgr)} for one layout, or None if XKB does not know it."""
    lib = _load()
    names = _Names(b"evdev", b"pc105", layout.encode(), variant.encode(), b"")
    keymap = lib.xkb_keymap_new_from_names(lib.context, C.byref(names), 0)
    if not keymap:
        return None
    result, syms = {}, C.POINTER(C.c_uint32)()
    try:
        for code in range(1, 130):
            key, row = code + _EVDEV_OFFSET, []
            for level in range(min(4, lib.xkb_keymap_num_levels_for_key(keymap, key, 0))):
                count = lib.xkb_keymap_key_get_syms_by_level(keymap, key, 0, level, C.byref(syms))
                row.append(_label(syms[0]) if count > 0 else EMPTY)
            if row:
                result[code] = tuple(row + [EMPTY] * (4 - len(row)))
    finally:
        lib.xkb_keymap_unref(keymap)
    return result


Layout = namedtuple("Layout", "layout variant name languages countries")


@functools.lru_cache(maxsize=1)
def catalog():
    """Every layout and variant installed, with its English name."""
    for folder in (os.environ.get("XKB_CONFIG_ROOT", "") + "/rules",) + _RULES:
        path = os.path.join(folder, "evdev.xml")
        if os.path.exists(path):
            break
    else:
        return []
    found = []
    for node in ET.parse(path).getroot().iter("layout"):
        item = node.find("configItem")
        layout = item.findtext("name")
        if layout == "custom":
            continue
        languages = [x.text for x in item.iter("iso639Id")]
        countries = [x.text for x in item.iter("iso3166Id")]
        found.append(Layout(layout, "", item.findtext("description"), languages, countries))
        for variant in node.iter("variant"):
            sub = variant.find("configItem")
            found.append(Layout(layout, sub.findtext("name"), sub.findtext("description"), [x.text for x in sub.iter("iso639Id")] or languages, [x.text for x in sub.iter("iso3166Id")] or countries))
    return found


def display_name(layout, variant="", language=None):
    """Layout name in the user's language: xkeyboard-config ships its own translations."""
    for entry in catalog():
        if (entry.layout, entry.variant) == (layout, variant):
            for folder in (None, "/usr/share/locale", "/usr/share/locale-langpack"):
                try:
                    return gettext.translation("xkeyboard-config", folder, [language] if language else None).gettext(entry.name)
                except OSError:
                    continue
            return entry.name
    return f"{layout} ({variant})" if variant else layout


@functools.lru_cache(maxsize=64)
def find_by_name(name):
    """Compositors such as Sway and Hyprland only report the English name."""
    return next(((e.layout, e.variant) for e in catalog() if e.name == name), None)


def key_for(character, layout, variant=""):
    """The evdev code that types a Latin letter; shortcuts such as Ctrl+Z move with the layout."""
    return next((code for code, levels in (labels(layout, variant) or {}).items() if levels[0].text == character), None)


@functools.lru_cache(maxsize=8)
def typeable(layout, variant=""):
    """Character -> the (key code, shift) strokes that type it, accents through dead keys included."""
    direct, dead = {" ": ((57, False),)}, {}
    for code, levels in (labels(layout, variant) or {}).items():
        for shift, label in enumerate(levels[:2]):
            target = dead if label.dead else direct
            if len(label.text) == 1:
                target.setdefault(label.text, ((code, bool(shift)),))
    marks = {"\u0301": "´", "\u0300": "`", "\u0302": "^", "\u0303": "~", "\u0308": "¨", "\u030c": "ˇ", "\u0327": "¸", "\u030a": "˚"}
    composed = {}
    for mark, sign in marks.items():
        if sign in dead:
            for letter, stroke in direct.items():
                whole = unicodedata.normalize("NFC", letter + mark)
                if len(whole) == 1 and whole not in direct:
                    composed[whole] = dead[sign] + stroke
    return {**composed, **direct}
