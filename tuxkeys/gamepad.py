"""The gamepad on the screen: where its controls are and what the fingers do to them. No GTK here, so it can be tested alone.

Places and sizes are in heights of the screen, measured from a side and from the bottom: each half stays under
its thumb on any screen. All of it is then made smaller or larger, towards the thumbs, by one scale: what feels
right is a size in centimeters, not a share of the screen. A control is a stick, a directional pad or a button, and a button does anything:

    {"kind": "button", "does": [["pad:A"]], "side": 1, "x": .22, "y": .44, "size": .13}

`does` has steps, played one after the other, each with the names pressed together: "pad:A", "mouse:left", "LEFTCTRL".
A single step lasts as long as the finger. "tux:menu" is the small button that opens our own menu: there is always one.
"""
import copy
import math
from collections import Counter

from .keycodes import KEYS
from .uinput import BUTTONS as MOUSE_BUTTONS, VirtualGamepad

PLACES, STYLES = ("over", "sides", "below"), ("xbox", "playstation", "nintendo")
STICK_DOES, CROSS_DOES, MODES = ("left", "right", "mouse", "wasd", "arrows"), ("hat", "wasd", "arrows"), ("hold", "toggle", "turbo")
COLUMN, STRIP = .36, .44                         # heights of the screen that the gamepad takes at each side, or below the game
SMALLEST, LARGEST, MOST, MOST_STEPS = .05, .8, 60, 12
TAP, AGAIN, CLICK, TURBO = .18, .30, 34, 45       # seconds a tap lasts, seconds to the second one; ms of a step in a macro and of half a turbo beat
GROW, AROUND, FLOATING = 1.4, 1.12, 1.7           # how far beyond its drawing a button, a stick and a floating stick still feel the finger
LOW, THUMB, STICK_MM = .16, .5, 27                # below this, a control keeps to the bottom edge; height where the thumbs rest; a real stick is this wide
RECENTER = .35                                  # part of a fixed stick where the thumb may land without pushing it
_KEYS_OF = {"wasd": ("W", "S", "A", "D"), "arrows": ("UP", "DOWN", "LEFT", "RIGHT")}  # up, down, left, right
WHEEL = {"wheel_up": 120, "wheel_down": -120}
LABELS = {"xbox": {}, "playstation": {"A": "✕", "B": "○", "X": "□", "Y": "△", "LB": "L1", "RB": "R1", "LT": "L2", "RT": "R2", "LS": "L3", "RS": "R3"},
          "nintendo": {"A": "B", "B": "A", "X": "Y", "Y": "X", "LB": "L", "RB": "R", "LT": "ZL", "RT": "ZR"}}  # by position, as games expect


OURS = [["tux:menu"]]


def known(name):
    kind, _colon, what = name.partition(":")
    return name in KEYS or kind == "pad" and what in VirtualGamepad.BUTTONS or kind == "mouse" and (what in MOUSE_BUTTONS or what in WHEEL) or name in ("tux:keyboard", "tux:menu")


def _button(name, side, x, y, size, shape="round"):
    return {"kind": "button", "does": name if isinstance(name, list) else [["pad:" + name]], "side": side, "x": x, "y": y, "size": size, "shape": shape, "mode": "hold"}


def _stick(does, side, x, y, size):
    return {"kind": "stick", "does": does, "side": side, "x": x, "y": y, "size": size}


def preset(place, style):
    """The sticks change places between an Xbox and a PlayStation controller; the rest stays."""
    spots = {"over": ((.23, .56, .34), (.43, .22, .28), (.12, .13), ((.11, .90, .15), (.30, .90, .15)), (.075, .30, .095)),
             "sides": ((.18, .66, .32), (.18, .32, .28), (.10, .115), ((.10, .92, .14), (.27, .92, .14)), (.06, .07, .085)),
             "below": ((.22, .18, .32), (.52, .15, .25), (.093, .105), ((.08, .395, .12), (.25, .395, .12)), (.39, .39, .085))}[place]
    high, low, (apart, face), (trigger, shoulder), click = spots
    first, second = (high, low) if style != "playstation" else (low, high)
    cross = {"kind": "dpad", "does": "hat", "side": -1, "x": second[0], "y": second[1], "size": low[2] if style != "playstation" else high[2] * .9}
    controls = [_stick("left", -1, *first[:2], first[2]), cross, _stick("right", 1, *low)]
    for name, dx, dy in (("A", 0, -1), ("B", -1, 0), ("X", 1, 0), ("Y", 0, 1)):  # x grows towards the middle of the screen
        controls.append(_button(name, 1, round(high[0] + dx * apart, 3), round(high[1] + dy * apart, 3), face))
    for side, names in ((-1, ("LT", "LB", "LS")), (1, ("RT", "RB", "RS"))):
        controls += [_button(names[0], side, *trigger, "wide"), _button(names[1], side, *shoulder, "wide"), _button(names[2], side, *click)]
    quick = [["pad:GUIDE", "pad:A"]]  # what opens the quick menu of Steam on any controller
    if place == "sides":  # what is not for playing stays small, at the bottom
        extra, ours, size = (("GUIDE", -1, .255, .07), ("VIEW", -1, .16, .07), ("MENU", 1, .16, .07), (quick, 1, .25, .07)), (1, .325, .07, .06), .085
    elif place == "over":
        extra, ours, size = (("GUIDE", 0, -.22, .055), ("VIEW", 0, -.115, .055), ("MENU", 0, .115, .055), (quick, 0, .22, .055)), (0, 0, .055, .075), .09
    else:
        extra, ours, size = (("GUIDE", 0, -.055, .165), ("VIEW", 0, -.055, .26), ("MENU", 0, .055, .26), (quick, 0, .055, .165)), (0, 0, .06, .07), .085
    controls += [_button(name, side, x, y, size) for name, side, x, y in extra] + [_button(OURS, *ours)]
    for control in controls:
        control["low"] = place == "below" or control["y"] < LOW
    return controls


def clean(controls):
    """A hand-edited file or a backup may hold anything."""
    good = []
    for one in controls if isinstance(controls, list) else ():
        try:
            kind, does = one["kind"], one["does"]
            fixed = {"kind": kind, "side": max(-1, min(1, int(one["side"]))), "x": max(-3., min(3., float(one["x"]))), "y": max(-2., min(3., float(one["y"]))), "low": bool(one.get("low", float(one["y"]) < LOW)), "size": max(SMALLEST, min(LARGEST, float(one["size"])))}
            if kind == "button":
                steps = [[name for name in step if known(name)] for step in does[:MOST_STEPS]]
                fixed.update(does=[step for step in steps if step], shape="wide" if one.get("shape") == "wide" else "round", mode=one.get("mode") if one.get("mode") in MODES else "hold")
                if isinstance(one.get("label"), str) and one["label"]:
                    fixed["label"] = one["label"][:12]
            elif does in {"stick": STICK_DOES, "dpad": CROSS_DOES}[kind]:
                fixed["does"] = does
            else:
                continue
            good.append(fixed)
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    good = good[:MOST]
    if good and not any(c["does"] == OURS for c in good):
        good.append({**_button(OURS, 0, 0, .055, .075), "low": True})
    return good


def directions(x, y, diagonals):
    """Up, down, left and right of a finger, y downwards. 50 of `diagonals` makes them 30 degrees wide, 100 as wide as the others."""
    if not x and not y:
        return (False,) * 4
    wide = math.radians(90 * diagonals / (100 + diagonals))
    angle = math.atan2(abs(y), abs(x))
    both = abs(angle - math.pi / 4) < wide / 2
    tall, flat = both or angle > math.pi / 4, both or angle <= math.pi / 4
    return tall and y < 0, tall and y > 0, flat and x < 0, flat and x > 0


class Gamepad:
    """`pad`, `mouse` and `keyboard` are virtual devices; `later(ms, action)` calls back; `ours("menu")` and `ours("keyboard")` are for us."""

    def __init__(self, pad, mouse, keyboard, config, later, ours):
        self.pad, self.mouse, self.keyboard, self.config, self.later, self._ours = pad, mouse, keyboard, config, later, ours
        self.boxes, self.size, self.unit, self.natural = [], (1, 1), 1, .7  # the scale that suits this screen
        self.fingers, self.latched, self.sticks, self.crosses = {}, set(), {}, {}  # finger: what it holds; stick: (x, y) from -1 to 1; cross: its four directions
        self._names, self._tapped, self._turbo, self._part = Counter(), {}, set(), [0., 0.]

    # ---- the controls ------------------------------------------------------

    @property
    def place_name(self):
        return self.config["joy_place"]

    @property
    def controls(self):
        layouts = self.config["joy_layouts"]
        if self.place_name not in layouts:
            return self._preset()
        return layouts[self.place_name]

    def _preset(self):
        key = self.place_name, self.config["joy_style"]
        if getattr(self, "_made", (None,))[0] != key:
            self._made = key, preset(*key)
        return self._made[1]

    def edit(self):
        """From here on the controls belong to the user. Returns a way back."""
        keys = ("joy_layouts", "joy_size", "joy_active", "joy_place")
        before = copy.deepcopy({key: self.config[key] for key in keys})
        self.config["joy_layouts"][self.place_name] = copy.deepcopy(self.controls)

        def undo():
            self.cancel()
            self.config.update(before)
            self.place(*self.size)
        return undo

    def reset(self):
        """The layout it came with. The ones that were saved stay saved."""
        self.cancel()
        self.config.update(joy_size=0, joy_active="")
        self.config["joy_layouts"][self.place_name] = copy.deepcopy(self._preset())
        self.place(*self.size)

    # ---- layouts with a name -------------------------------------------------

    def save(self, name):
        """What is on the screen: where it is, the controls and the size of them all."""
        self.config["joy_saved"][name] = {"place": self.place_name, "size": round(self.scale * 100), "controls": copy.deepcopy(self.controls)}
        self.config["joy_active"] = name

    def use(self, name):
        one = self.config["joy_saved"][name]
        self.cancel()
        self.config.update(joy_place=one["place"], joy_size=one["size"], joy_active=name)
        self.config["joy_layouts"][one["place"]] = copy.deepcopy(one["controls"])
        self.place(*self.size)

    def rename(self, old, new):
        saved = self.config["joy_saved"]
        saved[new] = saved.pop(old)
        if self.config["joy_active"] == old:
            self.config["joy_active"] = new

    def forget(self, name):
        self.config["joy_saved"].pop(name, None)
        if self.config["joy_active"] == name:
            self.config["joy_active"] = ""

    def place(self, width, height):
        """Rectangles, from the middle of each control."""
        self.size, self.unit = (width, height), min(height, width / 1.25)
        self.boxes = [self._box(control) for control in self.controls]

    def suit(self, millimeters):
        """From the height of the screen: sticks as wide as the real ones, on a handheld or on a large tablet."""
        self.natural = max(.45, min(1, STICK_MM / .34 / millimeters)) if 50 < millimeters < 2000 else .7

    @property
    def scale(self):
        return self.config["joy_size"] / 100 if self.config["joy_size"] else self.natural

    def _box(self, control):
        unit, (width, height), scale = self.unit, self.size, self.scale
        x = control["x"] * scale * unit
        x = {-1: x, 0: width / 2 + x, 1: width - x}[control["side"]]
        up = control["y"] * scale if control["low"] else THUMB + (control["y"] - THUMB) * scale
        tall = control["size"] * scale * unit
        return x, height - up * unit, tall, tall * (.62 if control.get("shape") == "wide" else 1)

    def move(self, index, x, y, snap=0):
        """Kept from the nearest side, or from the middle, so that it stays there on another screen."""
        control, (width, height), unit = self.controls[index], self.size, self.unit
        w, h = self.boxes[index][2:]
        x, y = max(w / 2, min(width - w / 2, x)), max(h / 2, min(height - h / 2, y))
        side = -1 if x < width * .4 else 1 if x > width * .6 else 0
        far = {-1: x, 0: x - width / 2, 1: width - x}[side] / unit
        up = (height - y) / unit
        if snap:
            far, up = round(far / snap) * snap, round(up / snap) * snap
        low, scale = self.place_name == "below" or up < LOW, self.scale
        control.update(side=side, low=low, x=round(far / scale, 4), y=round(up / scale if low else THUMB + (up - THUMB) / scale, 4))
        self.boxes[index] = self._box(control)

    def resize(self, index, size):
        self.controls[index]["size"] = round(max(SMALLEST, min(LARGEST, size)), 4)
        self.boxes[index] = self._box(self.controls[index])

    def add(self, control):
        if len(self.controls) < MOST:
            control.setdefault("low", False)
            self.controls.append(control)
            self.boxes.append(self._box(control))
        return len(self.controls) - 1

    def remove(self, index):
        self.cancel()
        del self.controls[index], self.boxes[index]

    def at(self, x, y):
        """For the editor: the control under the finger, the smallest first."""
        hits = [i for i, (cx, cy, w, h) in enumerate(self.boxes) if abs(x - cx) < max(w / 2, 22) and abs(y - cy) < max(h / 2, 22)]
        return min(hits, key=lambda i: self.boxes[i][2], default=None)

    def reach(self, index):
        """Half width and half height of where it feels the finger."""
        w, h = self.boxes[index][2:]
        kind = self.controls[index]["kind"]
        grow = GROW if kind == "button" else FLOATING if kind == "stick" and self.config["joy_stick"] == "floating" else AROUND
        return w / 2 * grow, h / 2 * grow

    def _feels(self, index, x, y):
        """0 in the middle, 1 at the limit, None outside."""
        (cx, cy), (w, h) = self.boxes[index][:2], self.reach(index)
        if self.controls[index].get("shape") == "wide":
            far = max(abs(x - cx) / w, abs(y - cy) / h)
        else:
            far = math.hypot(x - cx, y - cy) / w
        return far if far < 1 else None

    # ---- fingers -------------------------------------------------------------

    def down(self, x, y, finger, now):
        """Returns False when there is nothing there."""
        hits = sorted((far, i) for far, i in ((self._feels(i, x, y), i) for i in range(len(self.boxes))) if far is not None)
        if not hits:
            return False
        buttons = [i for far, i in hits if self.controls[i]["kind"] == "button"]
        best = hits[0][1]
        if self.controls[best]["kind"] != "button" and not (buttons and self._feels(buttons[0], x, y) * GROW < 1):  # on the drawing of a button, it is the button
            return self._down_big(best, x, y, finger, now)
        self.fingers[finger] = held = {"kind": "buttons", "held": []}
        for index in buttons[:2]:  # between two buttons, both
            held["held"].append(index)
            self._press(index)
        return True

    def _down_big(self, index, x, y, finger, now):
        if any(f.get("index") == index for f in self.fingers.values()):
            return False
        control, (cx, cy, w) = self.controls[index], self.boxes[index][:3]
        held = self.fingers[finger] = {"kind": control["kind"], "index": index, "since": now, "from": (x, y), "far": 0, "click": None}
        if control["kind"] == "stick":
            if self.config["joy_stick"] == "floating":
                held["middle"] = x, y
            else:  # the middle comes to the thumb, but only a little: at the rim it still pushes
                far, free = math.hypot(x - cx, y - cy), w / 2 * RECENTER
                share = min(1, free / far) if far else 0
                held["middle"] = cx + (x - cx) * share, cy + (y - cy) * share
            if self.config["joy_tap_click"] and now - self._tapped.get(index, -9) < AGAIN and control["does"] in ("left", "right", "mouse"):
                held["click"] = {"left": "pad:LS", "right": "pad:RS", "mouse": "mouse:left"}[control["does"]]
                self._name(held["click"], True)
        self.moved(x, y, finger, now)
        return True

    def moved(self, x, y, finger, _now=0):
        held = self.fingers.get(finger)
        if not held:
            return
        if held["kind"] == "buttons":
            self._slide(held, x, y)
            return
        held["far"] = max(held["far"], math.hypot(x - held["from"][0], y - held["from"][1]))
        index = held["index"]
        cx, cy, w, _h = self.boxes[index]
        if held["kind"] == "dpad":
            dx, dy = x - cx, y - cy
            self._cross(index, directions(dx, dy, self.config["joy_diagonals"]) if math.hypot(dx, dy) > w * .08 else (False,) * 4)
            return
        (mx, my), full = held["middle"], w / 2 * self.config["joy_reach"] / 100
        dx, dy = x - mx, y - my
        far = math.hypot(dx, dy)
        if self.config["joy_stick"] == "floating" and far > full * 1.6:  # it follows the thumb, so that turning back is quick
            held["middle"] = mx, my = x - dx / far * full * 1.6, y - dy / far * full * 1.6
        self._tilt(index, *self.bend(dx / full, dy / full))

    def bend(self, x, y):
        """Dead zone, precision near the middle, and never outside the circle."""
        far, dead = min(1, math.hypot(x, y)), self.config["joy_dead"] / 100
        if far <= dead:
            return 0., 0.
        push = ((far - dead) / (1 - dead)) ** (self.config["joy_precision"] / 10) / math.hypot(x, y)
        return x * push, y * push

    def _slide(self, held, x, y):
        how = self.config["joy_slide"]
        if how == "first":
            return
        hits = [i for _far, i in sorted((far, i) for far, i in ((self._feels(i, x, y), i) for i, c in enumerate(self.controls) if c["kind"] == "button") if far is not None)][:2]
        if not hits:
            return  # a thumb that drifts away does not let go
        for index in hits:
            if index not in held["held"]:
                held["held"].append(index)
                self._press(index)
        if how == "move":
            for index in [i for i in held["held"] if i not in hits]:
                held["held"].remove(index)
                self._release(index)

    def up(self, finger, now):
        held = self.fingers.pop(finger, None)
        if not held:
            return
        if held["kind"] == "buttons":
            for index in held["held"]:
                self._release(index)
        elif held["kind"] == "dpad":
            self._cross(held["index"], (False,) * 4)
        else:
            if held["click"]:
                self._name(held["click"], False)
            elif now - held["since"] < TAP and held["far"] < self.boxes[held["index"]][2] * .08:
                self._tapped[held["index"]] = now
            self._tilt(held["index"], 0., 0.)

    def cancel(self):
        """Nothing may stay pressed."""
        self.fingers.clear()
        self.latched.clear()
        self._turbo.clear()
        self.sticks.clear()
        self.crosses.clear()
        for name in [n for n, times in self._names.items() if times > 0 and not n.startswith("tux:")]:
            self._names[name] = 1
            self._name(name, False)
        self._names.clear()
        self.pad.release_all()

    # ---- what they do ----------------------------------------------------------

    def _tilt(self, index, x, y):
        does, self.sticks[index] = self.controls[index]["does"], (x, y)
        if does in VirtualGamepad.STICKS:
            self.pad.stick(does, x, -y)
        elif does in _KEYS_OF:
            self._cross(index, directions(x, y, 80) if math.hypot(x, y) > .35 else (False,) * 4)

    def _cross(self, index, now):
        before, self.crosses[index] = self.crosses.get(index, (False,) * 4), now
        if now == before:
            return
        does = self.controls[index]["does"]
        if does == "hat":
            self.pad.hat(now[3] - now[2], now[0] - now[1])
        else:
            for name, was, is_ in zip(_KEYS_OF[does], before, now):
                if was != is_:
                    self._name(name, is_)

    @property
    def steering(self):
        """Is a stick moving the mouse? Then `spin` must be called at each frame."""
        return any(self.controls[i]["does"] == "mouse" and any(v) for i, v in self.sticks.items() if i < len(self.controls))

    def spin(self, seconds):
        for index, (x, y) in self.sticks.items():
            if self.controls[index]["does"] == "mouse":
                for axis, value in enumerate((x, y)):
                    self._part[axis] += value * abs(value) * seconds * self.config["joy_mouse"] * 100
        whole = [int(v) for v in self._part]
        if any(whole):
            self._part = [v - w for v, w in zip(self._part, whole)]
            self.mouse.move(*whole)
        return self.steering

    def pressed(self, index):
        return index in self.latched or any(index in f.get("held", ()) or f.get("index") == index for f in self.fingers.values())

    def _press(self, index):
        control = self.controls[index]
        if control["mode"] == "toggle":
            if index in self.latched:
                self.latched.discard(index)
                self._act(control, False)
            else:
                self.latched.add(index)
                self._act(control, True)
        elif control["mode"] == "turbo":
            self._turbo.add(index)
            self._beat(index, True)
        else:
            self._act(control, True)

    def _release(self, index):
        control = self.controls[index]
        if control["mode"] == "turbo":
            self._turbo.discard(index)
        elif control["mode"] == "hold":
            self._act(control, False)

    def _beat(self, index, press):
        """Turbo: pressed and released over and over, always ending released."""
        if press and index not in self._turbo or index >= len(self.controls):
            return
        self._act(self.controls[index], press)
        self.later(TURBO, lambda: self._beat(index, not press))

    def _act(self, control, press):
        steps = control["does"]
        if len(steps) == 1:
            for name in steps[0] if press else reversed(steps[0]):
                self._name(name, press)
        elif press and steps:
            self._play(list(steps))

    def _play(self, steps):
        step = steps.pop(0)
        for name in step:
            self._name(name, True)

        def done():
            for name in reversed(step):
                self._name(name, False)
            if steps:
                self.later(CLICK, lambda: self._play(steps))
        self.later(CLICK, done)

    def _name(self, name, press):
        """Two controls may hold the same button: it is released with the last one."""
        before = self._names[name]
        self._names[name] = max(0, before + (1 if press else -1))
        if bool(before) == bool(self._names[name]):
            return
        kind, _colon, what = name.partition(":")
        if kind == "pad":
            (self.pad.press if press else self.pad.release)(what)
        elif what in WHEEL:
            if press:
                self.mouse.wheel(WHEEL[what])
        elif kind == "mouse":
            (self.mouse.press if press else self.mouse.release)(what)
        elif kind == "tux":
            if not press:  # what opens may cover this very button
                self._ours(what)
        else:
            (self.keyboard.press if press else self.keyboard.release)(KEYS[name])
