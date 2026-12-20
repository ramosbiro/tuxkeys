import unittest
from types import SimpleNamespace

from tuxkeys import gamemode


def row(y, names, width=10, height=10, x=0):
    return [(x + i * width, y, width, height, SimpleNamespace(name=n)) for i, n in enumerate(names)]


KEYS = row(0, "QWERTYUIOP") + row(10, "ASDFGHJKL", x=5) + row(20, "ZXCVBNM", x=15) + [(0, 30, 100, 10, SimpleNamespace(name="SPACE"))]


class Mark(unittest.TestCase):
    def test_starts_on_g(self):
        self.assertEqual(gamemode.marked(KEYS, None)[4].name, "G")

    def test_keeps_the_same_key_after_a_resize(self):
        self.assertEqual(gamemode.marked(KEYS, ("K", 999, 999))[4].name, "K")

    def test_sideways_goes_round_the_row(self):
        p = next(k for k in KEYS if k[4].name == "P")
        self.assertEqual(gamemode.step(KEYS, p, "ui_right")[4].name, "Q")
        q = next(k for k in KEYS if k[4].name == "Q")
        self.assertEqual(gamemode.step(KEYS, q, "ui_left")[4].name, "P")

    def test_up_and_down_take_the_nearest_key(self):
        g = next(k for k in KEYS if k[4].name == "G")
        self.assertEqual(gamemode.step(KEYS, g, "ui_down")[4].name, "V")
        self.assertEqual(gamemode.step(KEYS, g, "ui_up")[4].name, "T")
        b = next(k for k in KEYS if k[4].name == "B")
        self.assertEqual(gamemode.step(KEYS, b, "ui_down")[4].name, "SPACE")

    def test_empty_names_are_never_marked(self):
        keys = KEYS + [(200, 0, 10, 10, SimpleNamespace(name=""))]
        p = next(k for k in keys if k[4].name == "P")
        self.assertEqual(gamemode.step(keys, p, "ui_right")[4].name, "Q")


class Steam(unittest.TestCase):
    def test_the_hook_is_switched_by_the_choice(self):
        self.assertIn("@ON@", gamemode.HOOK)
        self.assertTrue(gamemode.chosen({}))
        self.assertTrue(gamemode.chosen({"game_keyboard": "tuxkeys"}))
        self.assertFalse(gamemode.chosen({"game_keyboard": "steam"}))

    def test_restore_without_a_note_does_nothing(self):
        gamemode.STATE = "/nonexistent/tuxkeys/intercept.json"
        self.assertEqual(gamemode.restore(), 0)


if __name__ == "__main__":
    unittest.main()
