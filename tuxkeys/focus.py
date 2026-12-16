"""Notices when a text field gets the focus, through the accessibility bus (AT-SPI)."""
from gi.repository import Gio, GLib


class FocusWatcher:
    def __init__(self, callback):
        self._callback, self._listener = callback, None

    def start(self):
        if self._listener:
            return
        try:
            import gi
            gi.require_version("Atspi", "2.0")
            from gi.repository import Atspi
            # toolkits only publish their widgets once somebody asks for accessibility
            Gio.bus_get_sync(Gio.BusType.SESSION).call_sync("org.a11y.Bus", "/org/a11y/bus", "org.freedesktop.DBus.Properties", "Set",
                                                           GLib.Variant("(ssv)", ("org.a11y.Status", "IsEnabled", GLib.Variant("b", True))), None, 0, 1000)
            self._atspi = Atspi
            self._listener = Atspi.EventListener.new(self._focused)
            self._listener.register("object:state-changed:focused")
        except (ImportError, ValueError, GLib.Error):
            self._listener = None  # no accessibility stack: opening by hand still works

    def stop(self):
        if self._listener:
            self._listener.deregister("object:state-changed:focused")
            self._listener = None

    def _focused(self, event, *_data):
        try:
            if event.detail1 and event.source:
                self._callback(event.source.get_state_set().contains(self._atspi.StateType.EDITABLE))
        except GLib.Error:
            pass  # the application went away meanwhile
