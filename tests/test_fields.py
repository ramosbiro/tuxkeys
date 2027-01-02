import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from tuxkeys import fields
except (ImportError, ValueError):
    fields = None


class App:
    def __init__(self):
        self.told, self.window = [], mock.Mock(get_visible=lambda: False)

    def later(self, _milliseconds, action): action()
    def field_touched(self): self.told.append("touched")
    def field_left(self): self.told.append("left")
    def field_kept(self): pass


@unittest.skipUnless(fields, "needs GTK")
class FieldsTest(unittest.TestCase):
    def setUp(self):
        self.app, self.active, self.finger = App(), True, True
        self.fields = fields.Fields(self.app, mock.Mock(path="/nowhere/config.json"))
        self.fields.on = True
        self.fields._get = lambda name: self.active
        self.fields._set = lambda name, kind, value: self.app.told.append("rest")
        self.fields._call = lambda *_a: (self.finger,)

    def test_a_touched_field_shows_the_keyboard(self):
        self.fields._changed()
        self.assertEqual(self.app.told, ["touched"])

    def test_a_program_that_opens_in_a_field_does_not(self):
        self.fields.front("new org.kde.kate")
        self.fields._changed()
        self.assertEqual(self.app.told, ["rest"])

    def test_the_mouse_does_not(self):
        self.finger = False
        self.fields._changed()
        self.assertEqual(self.app.told, ["rest"])

    def test_leaving_the_field_hides_it(self):
        self.active = False
        self.fields._changed()
        self.assertEqual(self.app.told, ["left"])

    def test_terminals_are_known(self):
        for program, wanted in (("org.kde.konsole", True), ("gnome-terminal", True), ("org.gnome.Ptyxis", True), ("firefox", False), ("org.kde.kate", False)):
            self.fields.front("old " + program)
            self.assertEqual(self.fields.terminal, wanted, program)


if __name__ == "__main__":
    unittest.main()
