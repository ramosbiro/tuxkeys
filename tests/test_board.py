import unittest

from tuxkeys.board import Board
from tuxkeys.keycodes import KEYS

NAMES = {code: name for name, code in KEYS.items()}


class Recorder:
    def __init__(self):
        self.log, self.down = [], set()

    def press(self, code):
        self.down.add(code)
        self.log.append("+" + NAMES[code])

    def release(self, code):
        self.down.discard(code)
        self.log.append("-" + NAMES[code])

    def release_all(self):
        self.down.clear()


class BoardTest(unittest.TestCase):
    def setUp(self):
        self.device = Recorder()
        self.board = Board(self.device)

    def tap(self, *names):
        for name in names:
            self.board.press(name)
            self.board.release()
        return " ".join(self.device.log)

    def test_plain_key(self):
        self.assertEqual(self.tap("A"), "+A -A")

    def test_modifiers_add_up_and_serve_one_key(self):
        self.assertEqual(self.tap("LEFTCTRL", "LEFTSHIFT", "T", "A"), "+LEFTCTRL +LEFTSHIFT +T -T -LEFTSHIFT -LEFTCTRL +A -A")

    def test_second_touch_takes_a_modifier_back(self):
        self.assertEqual(self.tap("LEFTCTRL", "LEFTCTRL", "A"), "+A -A")

    def test_super_twice_is_super_alone(self):
        self.assertEqual(self.tap("LEFTMETA", "LEFTMETA"), "+LEFTMETA -LEFTMETA")

    def test_both_shifts_are_the_same(self):
        self.assertEqual(self.tap("RIGHTSHIFT", "A"), "+LEFTSHIFT +A -A -LEFTSHIFT")

    def test_held_modifier_serves_many_keys(self):
        self.board.press("LEFTSHIFT", 1)
        for name in "AB":
            self.board.press(name, 2)
            self.board.release(2)
        self.board.release(1)
        self.assertEqual(self.device.down, set())
        self.assertEqual(self.board.latched, [])
        self.assertEqual([x for x in self.device.log if x[1:] in "AB"], ["+A", "-A", "+B", "-B"])

    def test_fast_typing_overlaps(self):
        self.board.press("A", 1)
        self.board.press("B", 2)
        self.board.release(1)
        self.board.release(2)
        self.assertEqual(self.device.log, ["+A", "+B", "-A", "-B"])

    def test_latched_shift_does_not_leak_into_an_overlapping_key(self):
        self.tap("LEFTSHIFT")
        self.board.press("A", 1)
        self.board.press("B", 2)
        self.assertNotIn(KEYS["LEFTSHIFT"], self.device.down)
        self.board.release(1)
        self.board.release(2)
        self.assertEqual(self.device.down, set())

    def test_games_hold_every_key(self):
        self.board.direct = True
        self.board.press("LEFTSHIFT", 1)
        self.board.press("W", 2)
        self.board.press("SPACE", 3)
        self.assertEqual(self.device.down, {KEYS["LEFTSHIFT"], KEYS["W"], KEYS["SPACE"]})
        for pointer in (2, 1, 3):
            self.board.release(pointer)
        self.assertEqual((self.device.down, self.board.latched), (set(), []))
        self.assertEqual(self.tap("LEFTMETA").count("META"), 0)

    def test_cancel_releases_everything(self):
        self.tap("LEFTCTRL")
        self.board.press("A", 1)
        self.board.cancel()
        self.assertEqual((self.device.down, self.board.wanted()), (set(), []))


if __name__ == "__main__":
    unittest.main()
