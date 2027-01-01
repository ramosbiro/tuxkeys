"""The icon in the notification area: a touch shows or hides the keyboard, and the right button opens a short menu.

StatusNotifierItem is what Plasma, Xfce, Cinnamon, MATE, LXQt, Budgie and waybar read, and GNOME with the AppIndicator
extension. It is only D-Bus, so there is no library to install."""
import os

from gi.repository import Gio, GLib

from . import APP_ID
from .i18n import _

ITEM, MENU = "/StatusNotifierItem", "/StatusNotifierItem/Menu"
WATCHER = "org.kde.StatusNotifierWatcher"
XML = """<node>
<interface name="org.kde.StatusNotifierItem">
  <property name="Category" type="s" access="read"/><property name="Id" type="s" access="read"/>
  <property name="Title" type="s" access="read"/><property name="Status" type="s" access="read"/>
  <property name="IconName" type="s" access="read"/><property name="IconThemePath" type="s" access="read"/>
  <property name="ToolTip" type="(sa(iiay)ss)" access="read"/>
  <property name="ItemIsMenu" type="b" access="read"/><property name="Menu" type="o" access="read"/>
  <method name="Activate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="SecondaryActivate"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="ContextMenu"><arg type="i" direction="in"/><arg type="i" direction="in"/></method>
  <method name="Scroll"><arg type="i" direction="in"/><arg type="s" direction="in"/></method>
</interface>
<interface name="com.canonical.dbusmenu">
  <property name="Version" type="u" access="read"/><property name="Status" type="s" access="read"/>
  <property name="TextDirection" type="s" access="read"/><property name="IconThemePath" type="as" access="read"/>
  <method name="GetLayout"><arg type="i" direction="in"/><arg type="i" direction="in"/><arg type="as" direction="in"/><arg type="u" direction="out"/><arg type="(ia{sv}av)" direction="out"/></method>
  <method name="GetGroupProperties"><arg type="ai" direction="in"/><arg type="as" direction="in"/><arg type="a(ia{sv})" direction="out"/></method>
  <method name="GetProperty"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="out"/></method>
  <method name="Event"><arg type="i" direction="in"/><arg type="s" direction="in"/><arg type="v" direction="in"/><arg type="u" direction="in"/></method>
  <method name="EventGroup"><arg type="a(isvu)" direction="in"/><arg type="ai" direction="out"/></method>
  <method name="AboutToShow"><arg type="i" direction="in"/><arg type="b" direction="out"/></method>
  <method name="AboutToShowGroup"><arg type="ai" direction="in"/><arg type="ai" direction="out"/><arg type="ai" direction="out"/></method>
  <signal name="LayoutUpdated"><arg type="u"/><arg type="i"/></signal>
</interface></node>"""


class Tray:
    """`toggle` answers a touch. `entries()` gives the menu: (text, action, checked), with checked None for a plain entry, and None for a line."""

    def __init__(self, toggle, entries):
        self._toggle, self._entries, self._bus, self._watch, self._revision = toggle, entries, None, 0, 0
        # An icon that came with an update is not in the cache of a running desktop: say where it is.
        icons = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons")
        self._icons = icons if os.path.isdir(icons) else ""

    def start(self):
        if self._bus:
            return
        try:  # a connection of its own: the panel takes the icon away only when the name behind it leaves the bus
            self._bus = Gio.DBusConnection.new_for_address_sync(Gio.dbus_address_get_for_bus_sync(Gio.BusType.SESSION, None),
                                                                Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        except GLib.Error:
            return
        self._bus.set_exit_on_close(False)
        for path, interface in zip((ITEM, MENU), Gio.DBusNodeInfo.new_for_xml(XML).interfaces):
            self._bus.register_object(path, interface, self._called, self._property, None)
        # also when the panel starts later, or starts again
        self._watch = Gio.bus_watch_name_on_connection(self._bus, WATCHER, Gio.BusNameWatcherFlags.NONE, self._introduce, None)

    def stop(self):
        if self._bus:
            Gio.bus_unwatch_name(self._watch)
            self._bus.close_sync(None)
            self._bus = None

    def _introduce(self, *_arguments):
        self._bus.call(WATCHER, "/StatusNotifierWatcher", WATCHER, "RegisterStatusNotifierItem", GLib.Variant("(s)", (self._bus.get_unique_name(),)),
                       None, Gio.DBusCallFlags.NONE, -1, None, None)

    def _property(self, _bus, _sender, _path, interface, name):
        if interface == "com.canonical.dbusmenu":
            return {"Version": GLib.Variant("u", 3), "Status": GLib.Variant("s", "normal"), "TextDirection": GLib.Variant("s", "ltr"), "IconThemePath": GLib.Variant("as", [])}[name]
        return {"Category": GLib.Variant("s", "Hardware"), "Id": GLib.Variant("s", "tuxkeys"), "Title": GLib.Variant("s", "TuxKeys"), "Status": GLib.Variant("s", "Active"),
                "IconName": GLib.Variant("s", APP_ID + "-symbolic"), "IconThemePath": GLib.Variant("s", self._icons), "ToolTip": GLib.Variant("(sa(iiay)ss)", ("", [], "TuxKeys", "")),
                "ItemIsMenu": GLib.Variant("b", False), "Menu": GLib.Variant("o", MENU)}[name]

    # ---- the menu ----------------------------------------------------------

    def properties(self, number):
        """Entry 0 is the menu itself; the others follow the order of `entries()`, from 1."""
        if number == 0:
            return {"children-display": GLib.Variant("s", "submenu")}
        entry = self._entries()[number - 1]
        if entry is None:
            return {"type": GLib.Variant("s", "separator")}
        text, _action, checked = entry
        found = {"label": GLib.Variant("s", text.replace("_", "__"))}
        if checked is not None:
            found.update({"toggle-type": GLib.Variant("s", "checkmark"), "toggle-state": GLib.Variant("i", int(checked))})
        return found

    def _numbers(self):
        return range(len(self._entries()) + 1)

    def _layout(self, number):
        children = [GLib.Variant("(ia{sv}av)", (one, self.properties(one), [])) for one in self._numbers()[1:]] if number == 0 else []
        return (number, self.properties(number), children)

    def _chosen(self, number, event):
        entries = self._entries()
        if event == "clicked" and 0 < number <= len(entries) and entries[number - 1]:
            GLib.idle_add(lambda: entries[number - 1][1]() and False)  # after the answer: one of them quits

    def _called(self, _bus, _sender, _path, _interface, method, values, call):
        values, answer = values.unpack(), None
        if method == "Activate":
            GLib.idle_add(lambda: self._toggle() and False)
        elif method == "GetLayout":
            self._revision += 1
            number = values[0] if values[0] in self._numbers() else 0
            answer = GLib.Variant("(u(ia{sv}av))", (self._revision, self._layout(number)))
        elif method == "GetGroupProperties":
            answer = GLib.Variant("(a(ia{sv}))", ([(one, self.properties(one)) for one in values[0] or self._numbers() if one in self._numbers()],))
        elif method == "GetProperty":
            found = self.properties(values[0]).get(values[1]) if values[0] in self._numbers() else None
            answer = GLib.Variant("(v)", (found or GLib.Variant("s", ""),))
        elif method == "Event":
            self._chosen(values[0], values[1])
        elif method == "EventGroup":
            for number, event, _data, _time in values[0]:
                self._chosen(number, event)
            answer = GLib.Variant("(ai)", ([],))
        elif method == "AboutToShow":
            answer = GLib.Variant("(b)", (True,))  # the marks may have changed: read it again
        elif method == "AboutToShowGroup":
            answer = GLib.Variant("(aiai)", (values[0], []))
        call.return_value(answer)
