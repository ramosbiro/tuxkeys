"""Which layouts the desktop uses right now, and how to switch between them.

Layouts are always ("br", "nodeadkeys")-like pairs. The desktop stays the only
owner of this setting: we follow it, so a key always types what it shows.
"""
import ctypes as C
import json
import os
import re
import shutil
import subprocess

from gi.repository import Gio, GLib

from . import xkb


def _run(*command, patience=2):
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=patience, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def _pairs(layouts, variants):
    layouts = [x.strip() for x in (layouts or "").split(",") if x.strip()]
    variants = [x.strip() for x in (variants or "").split(",")]
    return [(name, variants[i] if i < len(variants) else "") for i, name in enumerate(layouts)]


class Source:
    """Fallback: the system-wide setting, which never changes while we run."""
    can_switch = False   # between the layouts in use
    can_change = False   # which layouts are in use

    def read(self):
        text = _run("localectl", "status")
        layout = re.search(r"X11 Layout: (\S+)", text)
        variant = re.search(r"X11 Variant: (\S+)", text)
        if layout:
            return _pairs(layout[1], variant[1] if variant else ""), 0
        try:
            text = open("/etc/default/keyboard", encoding="utf-8").read()
            values = dict(re.findall(r'^(XKB\w+)="?([^"\n]*)"?', text, re.M))
            return _pairs(values.get("XKBLAYOUT"), values.get("XKBVARIANT")), 0
        except OSError:
            return [("us", "")], 0

    def switch(self, index):
        """Ask the desktop for another layout."""

    def watch(self, changed):
        """Call `changed` whenever the layouts do. False: the caller has to poll."""
        return False

    def change(self, pairs):
        """Ask the desktop to use these layouts, at most four: XKB has no room for more."""


def _joined(pairs):
    return ",".join(layout for layout, _variant in pairs), ",".join(variant for _layout, variant in pairs)


class Plasma(Source):
    can_switch = True
    can_change = bool(shutil.which("kwriteconfig6") or shutil.which("kwriteconfig5"))
    _where = ("org.kde.keyboard", "/Layouts", "org.kde.KeyboardLayouts")

    def __init__(self):
        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION)
        self._call("getLayout")  # raises when Plasma's keyboard daemon is absent

    def _call(self, method, parameters=None):
        return self._bus.call_sync(*self._where, method, parameters, None, Gio.DBusCallFlags.NO_AUTO_START, 1000).unpack()

    def read(self):
        # KWin's own list, not the file: a change takes a moment to apply
        names = [(entry[0], xkb.find_by_name(entry[2])) for entry in self._call("getLayoutsList")[0]]
        return [pair or (short, "") for short, pair in names] or Source.read(self)[0], self._call("getLayout")[0]

    def watch(self, changed):
        self._bus.signal_subscribe(None, self._where[2], None, self._where[1], None, Gio.DBusSignalFlags.NONE, lambda *_a: changed())
        return True

    def switch(self, index):
        self._call("setLayout", GLib.Variant("(u)", (index,)))

    def change(self, pairs):
        layouts, variants = _joined(pairs)
        for key, value in (("Use", "true"), ("DisplayNames", "," * (len(pairs) - 1)), ("VariantList", variants), ("LayoutList", layouts)):
            writer = ["kwriteconfig6"] + ["--notify"] * key.endswith("tList") if shutil.which("kwriteconfig6") else ["kwriteconfig5"]
            _run(*writer, "--file", "kxkbrc", "--group", "Layout", "--key", key, "--", value, patience=15)  # slow on a cold start
        # --notify reaches Plasma 6.8 and later, this signal the earlier ones
        self._bus.emit_signal(None, "/Layouts", "org.kde.keyboard", "reloadConfig", None)


class Gnome(Source):
    can_switch = can_change = True
    _schema = "org.gnome.desktop.input-sources"

    def __init__(self):
        source = Gio.SettingsSchemaSource.get_default()
        if not source or not source.lookup(self._schema, True):
            raise LookupError(self._schema)
        self._settings = Gio.Settings.new(self._schema)

    def _sources(self):
        # ('xkb', 'br+nodeadkeys') is a layout; ('ibus', ...) types through the layout before it
        return [tuple((name + "+").split("+")[:2]) if kind == "xkb" else ("us", "") for kind, name in self._settings.get_value("sources").unpack()]

    def read(self):
        sources, recent = self._settings.get_value("sources").unpack(), self._settings.get_value("mru-sources").unpack()
        if not sources:
            return Source.read(self)
        return self._sources(), sources.index(recent[0]) if recent and recent[0] in sources else 0

    def watch(self, changed):
        self._settings.connect("changed", lambda *_a: changed())
        return True

    def switch(self, index):
        sources = self._settings.get_value("sources").unpack()
        recent = [sources[index]] + [s for i, s in enumerate(sources) if i != index]
        self._settings.set_value("mru-sources", GLib.Variant("a(ss)", recent))
        self._settings.set_value("sources", GLib.Variant("a(ss)", recent))  # the Shell activates the first one

    def change(self, pairs):
        others = [s for s in self._settings.get_value("sources").unpack() if s[0] != "xkb"]  # input methods stay
        sources = [("xkb", "+".join(filter(None, pair))) for pair in pairs] + others
        self._settings.set_value("sources", GLib.Variant("a(ss)", sources))


class Sway(Source):
    can_switch = can_change = True

    def __init__(self):
        if not os.environ.get("SWAYSOCK") or not shutil.which("swaymsg"):
            raise LookupError("sway")

    def read(self):
        for device in json.loads(_run("swaymsg", "-r", "-t", "get_inputs") or "[]"):
            names = device.get("xkb_layout_names")
            if device.get("type") == "keyboard" and names:
                return [xkb.find_by_name(n) or ("us", "") for n in names], device.get("xkb_active_layout_index", 0)
        return Source.read(self)

    def switch(self, index):
        _run("swaymsg", "input", "type:keyboard", "xkb_switch_layout", str(index))

    def change(self, pairs):
        layouts, variants = _joined(pairs)
        _run("swaymsg", f'input type:keyboard xkb_variant ""; input type:keyboard xkb_layout "{layouts}"; input type:keyboard xkb_variant "{variants}"')


class Hyprland(Source):
    can_switch = can_change = True

    def __init__(self):
        if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") or not shutil.which("hyprctl"):
            raise LookupError("hyprland")

    def read(self):
        boards = json.loads(_run("hyprctl", "-j", "devices") or "{}").get("keyboards", [])
        board = next((b for b in boards if b.get("main")), boards[0] if boards else None)
        if not board:
            return Source.read(self)
        found, active = _pairs(board.get("layout"), board.get("variant")), xkb.find_by_name(board.get("active_keymap", ""))
        return found, found.index(active) if active in found else 0

    def switch(self, index):
        _run("hyprctl", "switchxkblayout", "all", str(index))

    def change(self, pairs):
        layouts, variants = _joined(pairs)
        _run("hyprctl", "--batch", f"keyword input:kb_variant ; keyword input:kb_layout {layouts} ; keyword input:kb_variant {variants}")


class X11(Source):
    can_switch = can_change = True

    class _State(C.Structure):
        _fields_ = [("group", C.c_ubyte), ("locked_group", C.c_ubyte), ("base_group", C.c_ushort), ("latched_group", C.c_ushort), ("mods", C.c_ubyte * 12)]

    def __init__(self):
        if os.environ.get("WAYLAND_DISPLAY") or not os.environ.get("DISPLAY") or not shutil.which("setxkbmap"):
            raise LookupError("x11")
        self._x = C.CDLL("libX11.so.6")
        self._x.XOpenDisplay.restype = C.c_void_p
        self._x.XkbGetState.argtypes = [C.c_void_p, C.c_uint, C.POINTER(self._State)]
        self._x.XkbLockGroup.argtypes = [C.c_void_p, C.c_uint, C.c_uint]
        self._x.XFlush.argtypes = [C.c_void_p]
        self._display = self._x.XOpenDisplay(None)
        if not self._display:
            raise LookupError("x11")

    def read(self):
        values = dict(re.findall(r"^(\w+):\s+(\S+)", _run("setxkbmap", "-query"), re.M))
        state = self._State()
        self._x.XkbGetState(self._display, 0x100, C.byref(state))
        return _pairs(values.get("layout"), values.get("variant")) or Source.read(self)[0], state.group

    def switch(self, index):
        self._x.XkbLockGroup(self._display, 0x100, index)
        self._x.XFlush(self._display)

    def change(self, pairs):
        layouts, variants = _joined(pairs)
        _run("setxkbmap", "-layout", layouts, "-variant", variants)


def detect():
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").upper()
    order = [Plasma] if "KDE" in desktop else [Gnome] if "GNOME" in desktop and os.environ.get("WAYLAND_DISPLAY") else []
    for kind in order + [Sway, Hyprland, X11]:
        try:
            source = kind()
            if source.read()[0]:
                return source
        except (LookupError, GLib.Error, OSError, ValueError):
            continue
    return Source()


class Fixed(Source):
    """tuxkeys --layout br: draw one layout regardless of the desktop (previews, screenshots)."""

    def __init__(self, text):
        self._pair = tuple((text + "+").replace(":", "+").split("+")[:2])

    def read(self):
        return [self._pair], 0
