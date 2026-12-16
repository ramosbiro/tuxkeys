import math
import unittest

from tuxkeys import gamepad
from tuxkeys.gamepad import Gamepad, clean, directions, preset
from tuxkeys.keycodes import KEYS

from test_pad import Recorder

CONFIG = {"joy_size": 100, "joy_active": "", "joy_saved": {}, "joy_place": "over", "joy_style": "xbox", "joy_layouts": {}, "joy_stick": "fixed", "joy_tap_click": True, "joy_reach": 60, "joy_dead": 5, "joy_precision": 10,
          "joy_diagonals": 80, "joy_slide": "move", "joy_mouse": 12}


class GamepadTest(unittest.TestCase):
    def setUp(self):
        self.pad, self.mouse, self.keys, self.waiting, self.opened = Recorder(), Recorder(), Recorder(), [], []
        self.config = {**CONFIG, "joy_layouts": {}, "joy_saved": {}}
        self.joy = Gamepad(self.pad, self.mouse, self.keys, self.config, lambda ms, act: self.waiting.append(act), self.opened.append)
        self.joy.place(1280, 800)

    def find(self, what):
        return next(i for i, c in enumerate(self.joy.controls) if c["does"] in (what, [["pad:" + what]]))

    def spot(self, what):
        return self.joy.boxes[self.find(what)][:2]

    def test_nothing_overlaps_and_all_fits(self):
        for place in gamepad.PLACES:
            for style in gamepad.STYLES:
                for width, height, size in ((1280, 800, 100), (1920, 1080, 100), (2560, 1600, 67), (1164, 727, 67), (1280, 800, 45), (3440, 1440, 80)):
                    self.config.update(joy_place=place, joy_style=style, joy_size=size)
                    self.joy.place(width, height)
                    shapes = [(c["kind"] != "button" or c["shape"] == "round", b) for c, b in zip(self.joy.controls, self.joy.boxes)]
                    for i, (round_, (x, y, w, h)) in enumerate(shapes):
                        self.assertTrue(x - w / 2 >= 0 and x + w / 2 <= width and y - h / 2 >= 0 and y + h / 2 <= height, (place, style, width, self.joy.controls[i]))
                        for j, (other, (a, b, c, d)) in enumerate(shapes[:i]):
                            apart = math.hypot(x - a, y - b) >= (w + c) / 2 - 1 if round_ and other else abs(x - a) >= (w + c) / 2 - 1 or abs(y - b) >= (h + d) / 2 - 1
                            self.assertTrue(apart, (place, style, (width, height), self.joy.controls[i], self.joy.controls[j]))

    def test_button_and_two_at_once(self):
        self.joy.down(*self.spot("A"), 1, 0)
        self.joy.up(1, .1)
        self.assertEqual(self.pad.take(), [("press", "A"), ("release", "A")])
        (ax, ay), (bx, by) = self.spot("A"), self.spot("B")
        self.joy.down((ax + bx) / 2, (ay + by) / 2, 1, 1)
        self.assertEqual({name for _what, name in self.pad.take()}, {"A", "B"})

    def test_sliding_between_buttons(self):
        for how, held in (("first", ["A"]), ("move", ["B"]), ("add", ["A", "B"])):
            self.config["joy_slide"] = how
            self.joy.down(*self.spot("A"), 1, 0)
            self.joy.moved(*self.spot("B"), 1)
            self.assertEqual([self.joy.controls[i]["does"][0][0][4:] for i in self.joy.fingers[1]["held"]], held)
            self.joy.up(1, 1)
            self.assertFalse(+self.joy._names)

    def test_stick(self):
        x, y = self.spot("left")
        wide = self.joy.boxes[self.find("left")][2]
        self.joy.down(x, y, 1, 0)
        self.joy.moved(x + wide, y, 1)
        what, name, right, up = self.pad.take()[-1]
        self.assertEqual((what, name), ("stick", "left"))
        self.assertAlmostEqual(right, 1)
        self.assertAlmostEqual(up, 0)
        self.joy.moved(x - wide, y - wide, 1)
        self.assertAlmostEqual(math.hypot(*self.pad.take()[-1][2:]), 1)
        self.joy.moved(x + 1, y, 1)
        self.assertEqual(self.pad.take()[-1][2:], (0, 0))
        self.joy.up(1, 3)
        self.assertEqual(self.pad.take()[-1][2:], (0, 0))

    def test_rim_pushes_at_once_and_floating_does_not(self):
        x, y = self.spot("right")
        wide = self.joy.boxes[self.find("right")][2]
        self.joy.down(x + wide * .45, y, 1, 0)
        self.assertGreater(self.pad.take()[-1][2], .7)
        self.joy.up(1, 1)
        self.config["joy_stick"] = "floating"
        self.pad.take()
        self.joy.down(x + wide * .6, y, 1, 2)
        self.assertEqual(self.pad.take()[-1][2:], (0, 0))

    def test_tap_then_hold_clicks_the_stick_and_moves(self):
        x, y = self.spot("left")
        self.joy.down(x, y, 1, 0)
        self.joy.up(1, .08)
        self.pad.take()
        self.joy.down(x, y, 1, .2)
        self.joy.moved(x + 200, y, 1)
        self.joy.up(1, 2)
        log = self.pad.take()
        self.assertEqual(log[0], ("press", "LS"))
        self.assertIn(("release", "LS"), log)
        self.assertTrue(any(m[0] == "stick" and m[2] > .9 for m in log))

    def test_directions(self):
        self.assertEqual(directions(0, -5, 80), (True, False, False, False))
        self.assertEqual(directions(5, 5, 80), (False, True, False, True))
        self.assertEqual(sum(directions(5, 5.1, 0)), 1)
        seen = [sum(directions(math.cos(math.radians(a)), math.sin(math.radians(a)), 50)) for a in range(90)]
        self.assertAlmostEqual(seen.count(2), 30, delta=1)

    def test_cross(self):
        x, y = self.spot("hat")
        self.joy.down(x, y - 60, 1, 0)
        self.joy.moved(x + 60, y - 60, 1)
        self.joy.up(1, 1)
        self.assertEqual(self.pad.take(), [("hat", 0, 1), ("hat", 1, 1), ("hat", 0, 0)])

    def test_any_function(self):
        self.joy.edit()
        index = self.joy.add({"kind": "button", "does": [["LEFTCTRL", "C"]], "side": 0, "x": 0, "y": .5, "size": .1, "shape": "round", "mode": "hold"})
        self.joy.down(640, 400, 1, 0)
        self.joy.up(1, .1)
        self.assertEqual(self.keys.take(), [("press", KEYS["LEFTCTRL"]), ("press", KEYS["C"]), ("release", KEYS["C"]), ("release", KEYS["LEFTCTRL"])])
        self.joy.controls[index]["does"] = [["pad:X"], ["mouse:right"]]
        self.joy.down(640, 400, 1, 1)
        while self.waiting:
            self.waiting.pop(0)()
        self.assertEqual(self.pad.take(), [("press", "X"), ("release", "X")])
        self.assertEqual(self.mouse.take(), [("press", "right"), ("release", "right")])

    def test_toggle_and_turbo(self):
        self.joy.edit()
        index = self.find("LT")
        self.joy.controls[index]["mode"] = "toggle"
        for expected in ("press", "release"):
            self.joy.down(*self.joy.boxes[index][:2], 1, 0)
            self.joy.up(1, .1)
            self.assertEqual(self.pad.take(), [(expected, "LT")])
        self.joy.controls[index]["mode"] = "turbo"
        self.joy.down(*self.joy.boxes[index][:2], 1, 0)
        for _beat in range(5):
            self.waiting.pop(0)()
        self.joy.up(1, .5)
        while self.waiting:
            self.waiting.pop(0)()
        log = [what for what, _name in self.pad.take()]
        self.assertEqual(log, ["press", "release"] * 3)

    def test_editing(self):
        undo = self.joy.edit()
        index = self.find("A")
        self.joy.move(index, 100, 500)
        self.assertEqual((self.joy.controls[index]["side"], [round(v) for v in self.joy.boxes[index][:2]]), (-1, [100, 500]))
        self.joy.place(1920, 1080)
        self.assertLess(self.joy.boxes[index][0], 200)
        self.joy.place(1280, 800)
        undo()
        self.assertEqual(self.config["joy_layouts"], {})
        self.assertGreater(self.spot("A")[0], 1000)

    def test_our_menu_is_always_there(self):
        self.assertEqual(clean([{"kind": "stick", "does": "left", "side": 0, "x": 0, "y": .5, "size": .3}])[-1]["does"], gamepad.OURS)
        index = next(i for i, c in enumerate(self.joy.controls) if c["does"] == gamepad.OURS)
        self.joy.down(*self.joy.boxes[index][:2], 1, 0)
        self.assertEqual(self.opened, [])
        self.joy.up(1, .1)
        self.assertEqual(self.opened, ["menu"])

    def test_moved_controls_stay_where_they_were_left(self):
        for place in gamepad.PLACES:
            for size in (45, 67, 100):
                self.config.update(joy_place=place, joy_size=size)
                self.joy.edit()
                self.joy.place(1280, 800)
                index = self.find("A")
                for spot in ((200, 100), (640, 400), (1100, 740), (90, 730)):
                    self.joy.move(index, *spot)
                    self.assertEqual([round(v) for v in self.joy.boxes[index][:2]], list(spot))

    def test_layouts_with_a_name(self):
        self.joy.edit()
        self.joy.move(self.find("A"), 300, 200)
        self.joy.save("Race")
        self.joy.reset()
        self.assertEqual((self.config["joy_active"], self.config["joy_size"]), ("", 0))
        self.assertGreater(self.spot("A")[0], 900)
        self.config["joy_place"] = "sides"
        self.joy.use("Race")
        self.assertEqual(([round(v) for v in self.spot("A")], self.config["joy_place"], self.config["joy_size"]), ([300, 200], "over", 100))
        self.joy.move(self.find("A"), 400, 300)  # the saved one does not change by itself
        self.assertNotEqual(self.config["joy_saved"]["Race"]["controls"], self.joy.controls)
        self.joy.rename("Race", "Cars")
        self.assertEqual((list(self.config["joy_saved"]), self.config["joy_active"]), (["Cars"], "Cars"))
        self.joy.forget("Cars")
        self.assertEqual((self.config["joy_saved"], self.config["joy_active"]), ({}, ""))

    def test_size_in_centimeters(self):
        self.config["joy_size"] = 0
        for millimeters in (118, 150):  # a handheld and a tablet
            self.joy.suit(millimeters)
            self.joy.place(1280, 800)
            self.assertAlmostEqual(self.joy.boxes[0][2] / 800 * millimeters, 27, delta=1)
        self.joy.suit(0)
        self.assertEqual(self.joy.scale, .7)

    def test_system_buttons_are_at_the_bottom(self):
        for place in ("over", "sides"):
            self.config.update(joy_place=place, joy_size=67)
            self.joy.place(1280, 800)
            for index, control in enumerate(self.joy.controls):
                if control["kind"] == "button" and control["does"][0][0] in ("pad:GUIDE", "pad:VIEW", "pad:MENU", "tux:menu"):
                    self.assertGreater(self.joy.boxes[index][1], 740)

    def test_cancel_releases(self):
        self.joy.down(*self.spot("A"), 1, 0)
        self.joy.cancel()
        self.assertEqual(self.pad.take()[-2:], [("release", "A"), ("release_all",)])

    def test_bad_files(self):
        self.assertEqual(clean("x"), [])
        self.assertEqual(clean([{"kind": "stick", "does": "rocket", "side": 1, "x": 0, "y": 0, "size": 1}, 5, {"kind": "button"}]), [])
        good = clean([{"kind": "button", "does": [["pad:A", "rm -rf"], []], "side": 9, "x": "0.2", "y": 7, "size": 99, "mode": "?"}])
        self.assertEqual(good[:1], [{"kind": "button", "does": [["pad:A"]], "side": 1, "x": .2, "y": 3., "size": .8, "shape": "round", "mode": "hold", "low": False}])
        for place in gamepad.PLACES:
            self.assertEqual(clean(preset(place, "xbox")), preset(place, "xbox"))


if __name__ == "__main__":
    unittest.main()
