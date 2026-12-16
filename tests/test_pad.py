import unittest

from tuxkeys.keycodes import KEYS
from tuxkeys.pad import NOTCH, Pad, clean_buttons


class Recorder:
    def __init__(self):
        self.log = []

    def __getattr__(self, name):
        return lambda *a, **k: self.log.append((name, *a, *k.values()))

    def take(self):
        log, self.log = self.log, []
        return log


class PadTest(unittest.TestCase):
    def setUp(self):
        self.mouse, self.touchpad, self.keys, self.waiting = Recorder(), Recorder(), Recorder(), []
        self.config = {"pad_speed": 10, "pad_fine": 50, "pad_halves": True, "pad_natural": True, "pad_three": "drag", "pad_scroll": 10, "pad_double": 260, "game": True,
                       "pad_buttons": clean_buttons([["back", []], ["fine", []], ["lock", []], ["double", []], ["keys", [["LEFTCTRL", "C"]]], ["keys", [["A"], ["B"]]]])}
        self.pad = Pad(self.mouse, self.touchpad, self.keys, self.config, lambda ms, act: self.waiting.append(act))
        self.pad.place(0, 0, 600, 300)
        x, y, w, h = self.pad.surface
        self.left, self.right, self.up, self.low = x + w * .25, x + w * .75, y + h * .3, y + h * .95

    def settle(self):
        while self.waiting:
            self.waiting.pop(0)()

    def touch(self, x, y, start=0, for_=.05, pointer="a"):
        self.pad.down(x, y, pointer, start)
        self.pad.up(pointer, start + for_)

    def test_everything_fits_without_overlap(self):
        for width in (330, 420, 700):
            self.pad.place(10, 5, width, 260)
            (x, y, w, h), (wx, wy, ww, wh) = self.pad.surface, self.pad.wheel_box
            self.assertAlmostEqual(wx + ww / 2, x + w / 2)  # between the two clicks
            self.assertTrue(x + 40 < wx and wx + ww < x + w - 40 and wy >= self.pad.bar and wy + wh <= y + h + .01)
            boxes = [*self.pad.boxes, self.pad.surface]
            for i, a in enumerate(boxes):
                self.assertGreater(a[2], 30)
                self.assertTrue(10 <= a[0] and a[0] + a[2] <= 10.01 + width and 5 <= a[1] and a[1] + a[3] <= 265.01)
                for b in boxes[i + 1:]:
                    self.assertFalse(a[0] < b[0] + b[2] - .01 and b[0] < a[0] + a[2] - .01 and a[1] < b[1] + b[3] - .01 and b[1] < a[1] + a[3] - .01)

    def test_each_half_has_its_click(self):
        self.touch(self.left, self.up)
        self.settle()
        self.assertEqual(self.mouse.take(), [("press", "left"), ("release", "left")])
        self.touch(self.right, self.up, 5)
        self.settle()
        self.assertEqual(self.mouse.take(), [("press", "right"), ("release", "right")])
        self.config["pad_halves"] = False
        self.touch(self.right, self.up, 10)
        self.assertEqual(self.mouse.take(), [("press", "left")])

    def test_the_bar_holds_while_another_finger_aims(self):
        self.pad.down(self.left, self.low, "a", 0)
        self.assertEqual(self.mouse.take(), [("press", "left")])
        self.pad.down(self.right, self.up, "b", .1)
        for step in range(1, 6):
            self.pad.moved(self.right + step * 20, self.up, "b", .1 + step * .02)
        self.assertEqual(sum(m[1] for m in self.mouse.take()), 80)  # the first 20 pixels only wake it up
        self.pad.up("b", .4)
        self.pad.up("a", .5)
        self.assertEqual(self.mouse.take(), [("release", "left")])

    def test_tap_then_hold_drags(self):
        self.touch(self.left, self.up)
        self.settle()
        self.mouse.take()
        self.pad.down(self.left, self.up, "a", .2)
        for step in range(1, 4):
            self.pad.moved(self.left + step * 15, self.up, "a", .2 + step * .02)
        self.pad.up("a", 1)
        self.assertEqual(self.mouse.take(), [("press", "left"), ("move", 15, 0), ("move", 15, 0), ("release", "left")])

    def test_a_resting_finger_does_not_shake_the_pointer(self):
        self.pad.down(self.left, self.up, "a", 0)
        self.pad.moved(self.left + 4, self.up + 3, "a", .05)
        self.pad.up("a", .1)
        self.assertNotIn("move", [m[0] for m in self.mouse.take()])

    def test_fine_aim_and_fractions(self):
        x, y, w, h = self.pad.boxes[1]
        self.pad.down(x + 5, y + 5, "thumb", 0)
        self.assertTrue(self.pad.fine)
        self.pad.down(self.left, self.up, "a", 0)
        self.pad.moved(self.left + 10, self.up, "a", .01)
        for step in range(1, 11):
            self.pad.moved(self.left + 10 + step, self.up, "a", .01 + step * .01)
        self.assertEqual(sum(m[1] for m in self.mouse.take()), 5)  # ten pixels at half speed, none lost

    def test_two_fingers_scroll_and_tap(self):
        self.config["game"] = False
        self.pad.down(self.left, self.up, "a", 0)
        self.pad.down(self.right, self.up, "b", .02)
        self.pad.up("a", .08)
        self.pad.up("b", .09)
        self.assertEqual(self.mouse.take(), [("press", "right")])
        self.settle()
        self.mouse.take()
        for name in "ab":
            self.pad.down(self.left if name == "a" else self.right, self.up, name, 1)
        for step in range(1, 12):
            for name, x in (("a", self.left), ("b", self.right)):
                self.pad.moved(x, self.up + step * 10, name, 1 + step * .02)
        log = self.mouse.take()
        self.assertEqual({m[0] for m in log}, {"wheel"})
        self.assertGreater(sum(m[1] for m in log), 120 * 3)  # the page follows the fingers down
        self.assertTrue(self.pad.up("a", 1.23))  # and goes on by itself
        self.assertTrue(self.pad.spin(.016))
        self.assertGreater(self.mouse.take()[0][1], 0)
        self.assertEqual(self.touchpad.take(), [])

    def several(self, paths, start=0, seconds=.3, steps=20):
        """Each path is ((x, y), (x, y)); returns True if something goes on by itself."""
        self.config["game"] = False
        for i, (a, _b) in enumerate(paths):
            self.pad.down(*a, i, start + i * .01)
        for step in range(1, steps + 1):
            for i, (a, b) in enumerate(paths):
                self.pad.moved(*(p + (q - p) * step / steps for p, q in zip(a, b)), i, start + .05 + seconds * step / steps)
        return [self.pad.up(i, start + .4 + seconds) for i in range(len(paths))]

    def test_pinch_and_turn_go_to_the_desktop(self):
        x, y = (self.left + self.right) / 2, self.up
        for paths in ((((x - 20, y), (x - 80, y)), ((x + 20, y), (x + 80, y))),            # apart
                      (((x - 80, y), (x - 20, y)), ((x + 80, y), (x + 20, y))),            # together
                      (((x - 60, y), (x, y - 60)), ((x + 60, y), (x, y + 60))),             # around each other
                      (((x - 60, y), (x - 60, y)), ((x + 10, y), (x + 80, y)))):            # one stays
            self.several(paths)
            log = self.touchpad.take()
            self.assertEqual(log[-1], ("touch", None))
            self.assertTrue(all(len(points) == 2 for _n, points in log[:-1]))
            self.assertGreater(len(log), 10)
            self.assertEqual(self.mouse.take(), [])

    def test_pinch_with_the_wheel_where_the_desktop_interrupts_it(self):
        self.mouse.shy = True
        x, y = (self.left + self.right) / 2, self.up
        self.several((((x - 40, y), (x - 80, y)), ((x + 40, y), (x + 80, y))))
        self.assertEqual(self.keys.take(), [("press", KEYS["LEFTCTRL"]), ("release", KEYS["LEFTCTRL"])])
        units = sum(m[1] for m in self.mouse.take() if m[0] == "wheel")
        self.assertAlmostEqual(units, 873, delta=40)  # twice as wide: seven steps of ten percent
        self.assertEqual(self.touchpad.take(), [])

    def test_three_fingers(self):
        paths = [((self.left + i * 40, self.up), (self.left + i * 40 + 100, self.up + 20)) for i in range(3)]
        self.several(paths)
        log = self.mouse.take()
        self.assertEqual((log[0], log[-1]), (("press", "left"), ("release", "left")))
        self.assertGreater(sum(m[1] for m in log if m[0] == "move"), 50)
        self.config["pad_three"] = "swipe"
        self.several(paths, 5)
        self.assertEqual(self.mouse.take(), [])
        self.assertEqual(len(self.touchpad.take()[0][1]), 3)
        for i in range(3):
            self.pad.down(self.left + i * 40, self.up, i, 9 + i * .01)
        for i in range(3):
            self.pad.up(i, 9.1 + i * .01)
        self.assertEqual(self.mouse.take(), [("press", "middle")])

    def test_four_fingers_never_click(self):
        self.config["game"] = False
        for i in range(4):
            self.pad.down(self.left + i * 30, self.up, i, i * .01)
        for i in range(4):
            self.pad.up(i, .1)
        self.pad.cancel()
        self.assertNotIn("press", [m[0] for m in self.mouse.take()])
        self.touchpad.take()
        self.several([((self.left + i * 30, self.up), (self.left + i * 30 + 90, self.up)) for i in range(4)], 3)
        self.assertEqual(self.mouse.take(), [])
        self.assertEqual(len(self.touchpad.take()[0][1]), 4)

    def test_the_wheel_turns_and_goes_on(self):
        x, y, w, h = self.pad.wheel_box
        self.pad.down(x + 5, 290, "a", 0)
        for step in range(1, 9):  # far above the wheel, and it still turns
            self.pad.moved(x + 5, 290 - step * NOTCH, "a", step * .015)
        turned = sum(m[1] for m in self.mouse.take())
        self.assertEqual(turned, 8 * 120)
        self.assertTrue(self.pad.up("a", .121))
        seconds = 0
        while self.pad.spin(1 / 60):
            seconds += 1 / 60
        self.assertTrue(.5 < seconds < 4, seconds)
        self.assertGreater(sum(m[1] for m in self.mouse.take()), 120 * 5)
        self.config["pad_scroll"] = 5
        self.pad.wheel.grab(290, 8)
        self.pad._roll(self.pad.wheel.drag(290 - NOTCH * 4, 8.1))
        self.assertEqual(sum(m[1] for m in self.mouse.take()), 240)  # half the speed
        self.pad.down(x + 5, 290, "a", 9)
        self.pad.up("a", 9.05)
        self.assertEqual(self.mouse.take(), [("press", "middle")])

    def test_buttons(self):
        def spot(index):
            return self.pad.boxes[index][0] + 5, self.pad.boxes[index][1] + 5
        self.touch(*spot(0))
        self.assertEqual(self.mouse.take(), [("press", "back"), ("release", "back")])
        self.touch(*spot(2))
        self.assertTrue(self.pad.locked)
        self.touch(*spot(2))
        self.assertEqual(self.mouse.take(), [("press", "left"), ("release", "left")])
        self.touch(*spot(3))
        self.settle()
        self.assertEqual([m[0] for m in self.mouse.take()], ["press", "release"] * 2)
        self.pad.down(*spot(4), "a", 0)
        self.assertEqual(self.keys.take(), [("press", KEYS["LEFTCTRL"]), ("press", KEYS["C"])])
        self.pad.up("a", 3)
        self.assertEqual(self.keys.take(), [("release", KEYS["C"]), ("release", KEYS["LEFTCTRL"])])
        self.touch(*spot(5))
        self.settle()
        self.assertEqual(self.keys.take(), [(act, KEYS[k]) for k in "AB" for act in ("press", "release")])
        self.assertEqual(self.pad.down(*spot(7), "a", 0), "empty")

    def test_damaged_settings(self):
        for saved in (None, 5, [1, 2], [["keys", []]], [["keys", [["NOPE"]]]], [["evil", []]], [["left"]] * 20):
            buttons = clean_buttons(saved)
            self.assertEqual(len(buttons), 8)
            for action, macro in buttons:
                self.assertTrue(action != "keys" or macro)


if __name__ == "__main__":
    unittest.main()
