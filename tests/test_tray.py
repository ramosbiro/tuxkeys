import os
import unittest
from unittest import mock

from tuxkeys.tray import Tray


class TrayTest(unittest.TestCase):
    def setUp(self):
        self.done = []
        self.open = False
        self.tray = Tray(lambda: self.done.append("toggle"), lambda: [("Key_board", lambda: self.done.append("keyboard"), self.open), None, ("Quit", lambda: self.done.append("quit"), None)])
        now = mock.patch("tuxkeys.tray.GLib.idle_add", lambda action: action())
        now.start()
        self.addCleanup(now.stop)

    def call(self, method, signature, *values):
        from gi.repository import GLib
        call = mock.Mock()
        self.tray._called(None, None, None, None, method, GLib.Variant(signature, values), call)
        answer = call.return_value.call_args[0][0]
        return answer and answer.unpack()

    def test_a_touch_shows_or_hides(self):
        self.assertIsNone(self.call("Activate", "(ii)", 5, 5))
        self.assertEqual(self.done, ["toggle"])

    def test_the_menu_follows_what_is_open(self):
        _revision, (number, _properties, children) = self.call("GetLayout", "(iias)", 0, -1, [])
        self.assertEqual((number, len(children)), (0, 3))
        self.assertEqual(children[0], (1, {"label": "Key__board", "toggle-type": "checkmark", "toggle-state": 0}, []))
        self.assertEqual(children[1][1], {"type": "separator"})
        self.open = True
        self.assertEqual(self.call("GetGroupProperties", "(aias)", [1], [])[0][0][1]["toggle-state"], 1)

    def test_only_a_click_on_an_entry_does_something(self):
        from gi.repository import GLib
        nothing = GLib.Variant("s", "")
        for number, event in ((3, "hovered"), (2, "clicked"), (0, "clicked"), (9, "clicked"), (-1, "clicked")):
            self.call("Event", "(isvu)", number, event, nothing, 0)
        self.assertEqual(self.done, [])
        self.call("Event", "(isvu)", 3, "clicked", nothing, 0)
        self.assertEqual(self.done, ["quit"])

    def test_every_property_has_its_type(self):
        from gi.repository import Gio
        from tuxkeys.tray import XML
        for interface in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
            for one in interface.properties:
                self.assertEqual(self.tray._property(None, None, None, interface.name, one.name).get_type_string(), one.signature)

    def test_the_drawing_comes_with_the_program(self):
        from tuxkeys import tray
        self.assertTrue(os.path.exists(os.path.join(tray.FOLDER, tray.ICON + ".svg")))
