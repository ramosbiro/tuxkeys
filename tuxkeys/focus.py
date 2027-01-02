"""Notices which field gets the focus, through the accessibility bus (AT-SPI), and tells what kind of field it is."""
import time
from collections import namedtuple
from urllib.parse import urlsplit

from gi.repository import Gio, GLib

# place: "https://shop.example" on the web, the name of the program elsewhere. key: what the page calls the field.
Field = namedtuple("Field", "editable secret place key hint")
ELSEWHERE = Field(False, False, "", "", "")


def origin(address):
    """What tells one site from another: the scheme, the host and the port. Nothing for files and inner pages."""
    parts = urlsplit(address or "")
    return f"{parts.scheme}://{parts.netloc.rpartition('@')[2]}".lower() if parts.scheme in ("http", "https") and parts.hostname else ""


class FocusWatcher:
    """`callback(field, text)` at each change of focus, with what the field before had if `reads(field)` wanted it.
    The methods ask about the field that has the focus now."""

    EVENTS = ("object:state-changed:focused", "window:activate", "window:deactivate", "document:load-complete")

    def __init__(self, callback, reads=lambda field: False):
        self._callback, self._reads, self._listener, self._source, self.field = callback, reads, None, None, ELSEWHERE
        self._front = 0  # when a window or a page opened: the cursor may go to a field by itself

    @property
    def by_itself(self):
        return time.monotonic() - self._front < 1.2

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
            Atspi.set_timeout(400, 2000)  # a program that hangs must not hang the keyboard
            self._atspi = Atspi
            self._listener = Atspi.EventListener.new(self._event)
            for name in self.EVENTS:
                self._listener.register(name)
        except (ImportError, ValueError, GLib.Error):
            self._listener = None  # no accessibility stack: opening by hand still works

    def stop(self):
        if self._listener:
            for name in self.EVENTS:
                self._listener.deregister(name)
            self._listener = None

    def _event(self, event, *_data):
        try:
            if event.type.startswith(("window:activate", "document:load")):
                self._front = time.monotonic()
            if event.type.startswith("object:state-changed"):
                if event.detail1 and event.source:
                    self._change(event.source, self._describe(event.source))
                elif event.source and event.source == self._source:
                    self._change(None, ELSEWHERE)
            elif self._source and event.type.startswith("window:deactivate"):
                if event.source.get_process_id() == self._source.get_process_id():
                    self._change(None, ELSEWHERE)  # the next window may not tell anything
        except GLib.Error:
            self._change(None, ELSEWHERE)  # the application went away meanwhile

    def _change(self, source, field):
        before = self.field
        text = self.text() if before.editable and not before.secret and self._reads(before) else ""
        self._source, self.field = source, field
        if field != before or source:
            self._callback(field, text)

    def _describe(self, source):
        editable, role = source.get_state_set().contains(self._atspi.StateType.EDITABLE), source.get_role()
        if not editable:
            return ELSEWHERE._replace(place=self._place(source))
        known = source.get_attributes() or {}
        words = [known.get(name, "") for name in ("html-input-name", "name", "id", "text-input-type", "placeholder-text", "placeholder")] + [source.get_name() or ""]
        return Field(True, role == self._atspi.Role.PASSWORD_TEXT, self._place(source), known.get("html-input-name") or known.get("name") or known.get("id") or source.get_name() or "",
                     " ".join(word for word in words if word))

    def _place(self, source):
        document = source
        for _step in range(80):
            if document is None:
                break
            if document.get_role() in (self._atspi.Role.DOCUMENT_WEB, self._atspi.Role.DOCUMENT_FRAME):
                known = self._atspi.Document.get_attributes(document) if hasattr(self._atspi.Document, "get_attributes") else self._atspi.Document.get_document_attributes(document)
                known = known or {}
                return origin(known.get("DocURL") or known.get("URI") or known.get("docurl"))
            document = document.get_parent()
        program = source.get_application()
        return (program.get_name() or "") if program else ""

    # ---- about the field that has the focus ------------------------------

    def still(self, field):
        """Before typing a secret: is that field the one with the focus, in the same place? Asked anew, not remembered."""
        try:
            if not self._source or field[:3] != self.field[:3]:  # browsers may complete the names of a field later on
                return False
            self._source.clear_cache()
            return self._source.get_state_set().contains(self._atspi.StateType.FOCUSED) and self._describe(self._source)[:3] == field[:3]
        except GLib.Error:
            return False

    def length(self):
        """How many characters the field has, also when it shows only dots. None when nobody knows."""
        try:
            count = self._atspi.Text.get_character_count(self._source) if self._source else -1
            return count if count >= 0 else None
        except GLib.Error:
            return None

    def goes_on(self):
        """Does Enter start another line in it? So it is in texts and terminals."""
        try:
            return bool(self._source) and (self._source.get_role() == self._atspi.Role.TERMINAL or self._source.get_state_set().contains(self._atspi.StateType.MULTI_LINE))
        except GLib.Error:
            return False

    def text(self):
        """What is written in it. Never asked of a password field."""
        if self.field.secret or not self._source:
            return ""
        try:
            return (self._atspi.Text.get_text(self._source, 0, -1) or "").replace("￼", "").strip()
        except GLib.Error:
            return ""

    def _around(self):
        """What contains the field, from the closest on, up to its page: beyond it are the address bar and the other tabs."""
        here = self._source
        for _step in range(6):
            here = here.get_parent() if here else None
            if not here:
                return
            yield here
            if here.get_role() in (self._atspi.Role.DOCUMENT_WEB, self._atspi.Role.DOCUMENT_FRAME, self._atspi.Role.FRAME):
                return

    def reveal(self):
        """Asks the program to show the field, that the keyboard may have left out of the window. Not all of them obey."""
        try:
            if self._source and self.field.editable:
                self._atspi.Component.scroll_to(self._source, self._atspi.ScrollType.ANYWHERE)
        except (GLib.Error, AttributeError):
            pass

    def text_before(self):
        """The field right before the password, when the page or the browser had already filled it."""
        try:
            for around in self._around():
                found = self._last_text(around, 0)[0]
                if found is not None:
                    return found
        except GLib.Error:
            pass
        return ""

    def to_password(self):
        """Moves the focus to the password field of the same form."""
        try:
            for around in self._around():
                found = self._password_in(around, 0)
                if found:
                    return self._atspi.Component.grab_focus(found)
        except GLib.Error:
            pass
        return False

    def _password_in(self, parent, depth):
        for index in range(min(parent.get_child_count(), 40)):
            child = parent.get_child_at_index(index)
            if child is None:
                continue
            if child.get_role() == self._atspi.Role.PASSWORD_TEXT and child.get_state_set().contains(self._atspi.StateType.SHOWING):
                return child
            found = self._password_in(child, depth + 1) if depth < 4 else None
            if found:
                return found
        return None

    def _last_text(self, parent, depth):
        """(the text of the last field before the focused one, None without any; was the focused one reached)."""
        found = None
        for index in range(min(parent.get_child_count(), 40)):
            child = parent.get_child_at_index(index)
            if child is None:
                continue
            if child == self._source:
                return found, True
            if child.get_role() == self._atspi.Role.ENTRY:
                found = (self._atspi.Text.get_text(child, 0, -1) or "").replace("￼", "").strip()
            elif depth < 4:
                text, reached = self._last_text(child, depth + 1)
                found = found if text is None else text
                if reached:
                    return found, True
        return found, False
