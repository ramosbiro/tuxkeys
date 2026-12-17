"""Logins kept in the keyring of the desktop (GNOME Keyring, KWallet, KeePassXC), through the Secret Service.

A password is only read at the moment it is typed, compared or shown because somebody asked. It never goes to a file
or to the clipboard, and it is not in the backup either.
"""
from collections import namedtuple

from gi.repository import Gio, GLib

# place: the address or the program it belongs to, empty for one that is only typed by hand. key: the field of the login
Account = namedtuple("Account", "path name login place key", defaults=("", ""))
_BUS, _ROOT, _SERVICE = "org.freedesktop.secrets", "/org/freedesktop/secrets", "org.freedesktop.Secret.Service"
_MARK = {"application": "tuxkeys", "kind": "account"}
PATIENCE = 120      # seconds for the user to unlock the keyring


class NoKeyring(Exception):
    """This desktop has no keyring, or the user did not unlock it."""


class Accounts:
    def __init__(self):
        self._bus, self._session = None, None

    def _call(self, path, interface, method, arguments=None, reply=None):
        try:
            self._bus = self._bus or Gio.bus_get_sync(Gio.BusType.SESSION)
            return self._bus.call_sync(_BUS, path, interface, method, arguments, GLib.VariantType.new(reply) if reply else None, Gio.DBusCallFlags.NONE, 8000, None)
        except GLib.Error as error:
            raise NoKeyring(error.message) from error

    def _open(self):
        if not self._session:
            self._session = self._call(_ROOT, _SERVICE, "OpenSession", GLib.Variant("(sv)", ("plain", GLib.Variant("s", ""))), "(vo)").unpack()[1]
        return self._session

    def _ask(self, prompt):
        """Shows the question of the keyring and waits; the keyboard goes on working, it may be needed for the answer."""
        if prompt == "/":
            return None
        loop, answer = GLib.MainLoop(), []

        def completed(_bus, _sender, _path, _interface, _signal, arguments):
            answer.append(arguments)
            loop.quit()
        follow = self._bus.signal_subscribe(_BUS, "org.freedesktop.Secret.Prompt", "Completed", prompt, None, Gio.DBusSignalFlags.NONE, completed)
        limit = GLib.timeout_add_seconds(PATIENCE, loop.quit)
        try:
            self._call(prompt, "org.freedesktop.Secret.Prompt", "Prompt", GLib.Variant("(s)", ("",)))
            loop.run()
        finally:
            self._bus.signal_unsubscribe(follow)
            if answer:
                GLib.source_remove(limit)
        if not answer or answer[0].unpack()[0]:
            raise NoKeyring("dismissed")
        return answer[0].get_child_value(1).get_variant()

    def _unlock(self, paths):
        done, prompt = self._call(_ROOT, _SERVICE, "Unlock", GLib.Variant("(ao)", (paths,)), "(aoo)").unpack()
        if prompt != "/":
            self._ask(prompt)
        return done

    def _property(self, path, interface, name):
        return self._call(path, "org.freedesktop.DBus.Properties", "Get", GLib.Variant("(ss)", (interface, name)), "(v)").unpack()[0]

    def _collection(self):
        path = self._call(_ROOT, _SERVICE, "ReadAlias", GLib.Variant("(s)", ("default",)), "(o)").unpack()[0]
        if path == "/":  # a fresh computer: the keyring asks for its master password
            path, prompt = self._call(_ROOT, _SERVICE, "CreateCollection",
                                      GLib.Variant("(a{sv}s)", ({"org.freedesktop.Secret.Collection.Label": GLib.Variant("s", "Default")}, "default")), "(oo)").unpack()
            if path == "/":
                path = self._ask(prompt).unpack()
        if self._property(path, "org.freedesktop.Secret.Collection", "Locked"):
            self._unlock([path])
        return path

    def list(self):
        """Every account, by name. Names may be read without unlocking anything."""
        free, locked = self._call(_ROOT, _SERVICE, "SearchItems", GLib.Variant("(a{ss})", (_MARK,)), "(aoao)").unpack()
        found = []
        for path in free + locked:
            attributes = self._property(path, "org.freedesktop.Secret.Item", "Attributes")
            found.append(Account(path, attributes.get("name", "?"), attributes.get("login", ""), attributes.get("place", ""), attributes.get("field", "")))
        return sorted(found, key=lambda account: (account.name.casefold(), account.login))

    def add(self, name, login, password, place="", key=""):
        """The same name and login replace the old password."""
        session, collection = self._open(), self._collection()
        properties = {"org.freedesktop.Secret.Item.Label": GLib.Variant("s", f"TuxKeys: {name}"),
                      "org.freedesktop.Secret.Item.Attributes": GLib.Variant("a{ss}", {**_MARK, "name": name, "login": login, **({"place": place, "field": key} if place else {})})}
        secret = (session, b"", password.encode(), "text/plain; charset=utf8")
        _path, prompt = self._call(collection, "org.freedesktop.Secret.Collection", "CreateItem", GLib.Variant("(a{sv}(oayays)b)", (properties, secret, True)), "(oo)").unpack()
        self._ask(prompt)

    def change(self, account, login, password):
        """New login or password for the same place. Attributes tell one item from another, so the old one leaves at the end."""
        self.add(account.name, login, password, account.place, account.key)
        if login != account.login:
            self.remove(account)

    def remove(self, account):
        self._ask(self._call(account.path, "org.freedesktop.Secret.Item", "Delete", None, "(o)").unpack()[0])

    def password(self, account):
        session = self._open()
        if self._property(account.path, "org.freedesktop.Secret.Item", "Locked"):
            self._unlock([account.path])
        secret = self._call(account.path, "org.freedesktop.Secret.Item", "GetSecret", GLib.Variant("(o)", (session,)), "((oayays))").unpack()[0]
        return bytes(secret[2]).decode("utf-8", "replace")
