"""Plasma brings a keyboard of its own. Two at once would fight for the screen, so
it rests while TuxKeys runs, and gets its setting back afterwards, even after a crash."""
from gi.repository import Gio, GLib

_WHERE = ("org.kde.KWin", "/VirtualKeyboard", "org.freedesktop.DBus.Properties")
_INTERFACE = "org.kde.kwin.VirtualKeyboard"
_OFF = {"mode": GLib.Variant("i", 0), "enabled": GLib.Variant("b", False)}  # Plasma 6.8 and later, and before


class PlasmaKeyboard:
    def __init__(self, config):
        self._config = config

    def _call(self, method, *arguments):
        signature = "(ss)" if method == "Get" else "(ssv)"
        return Gio.bus_get_sync(Gio.BusType.SESSION).call_sync(*_WHERE, method, GLib.Variant(signature, (_INTERFACE, *arguments)), None, Gio.DBusCallFlags.NO_AUTO_START, 1000)

    def pause(self):
        if self._config["plasma_keyboard"]:
            return  # already resting
        for name, off in _OFF.items():
            try:
                before = self._call("Get", name).unpack()[0]
                if before != off.unpack():
                    self._call("Set", name, off)
                    self._config.change(plasma_keyboard=[name, before])
                return
            except GLib.Error:
                continue  # not Plasma, or the other property name

    def resume(self):
        saved = self._config["plasma_keyboard"]
        if saved:
            name, before = saved
            try:
                self._call("Set", name, GLib.Variant(_OFF[name].get_type_string(), before))
            except (GLib.Error, KeyError, TypeError):
                pass
            self._config.change(plasma_keyboard=None)
