"""The touchpad beside the keys: what the fingers do to the mouse. No GTK here, so it can be tested alone.

    +---+------------------+-----+---+
    | 1 |                  |     | 5 |
    +---+     surface      |wheel+---+
    | 2 |                  |     | 6 |
    +---+---------+--------+     +---+
    | 3 |  left   | right  |     | 7 |
    | 4 |  click  | click  |     | 8 |
    +---+---------+--------+-----+---+

On the left side of the screen everything is mirrored, so that the wheel stays next to the keys' far edge.
"""
import math

from .keycodes import KEYS

BUTTONS = 8
MOUSE = ("left", "right", "middle", "back", "forward")
ACTIONS = ("", *MOUSE, "double", "lock", "fine", "keys")
TAP_TIME, TAP_AGAIN, TAP_SLOP = .20, .26, 9    # seconds, seconds, pixels
CLICK = 28                                      # ms a click lasts: some games miss anything shorter
CLICK_BAR = .24                                 # share of the surface that clicks at once, for holding and dragging
NOTCH, NOTCH_UNITS = 20, 120                    # pixels of finger and kernel units for each step of the wheel
FRICTION, SLOWEST, FASTEST = 2.4, 26, 5200      # of the wheel left spinning: per second, pixels per second
FINGERS_PER_NOTCH = 26                          # pixels of two fingers for each step


def clean_buttons(saved):
    """What a hand-edited file or a backup may hold, made safe: 8 times [action, macro]."""
    result = []
    for entry in (saved if isinstance(saved, list) else [])[:BUTTONS]:
        action, macro = (list(entry) + ["", []])[:2] if isinstance(entry, (list, tuple)) else ("", [])
        macro = [[name for name in step if name in KEYS] for step in macro if isinstance(step, list)] if isinstance(macro, list) else []
        macro = [step for step in macro if step]
        result.append([action if action in ACTIONS and (action != "keys" or macro) else "", macro])
    return result + [["", []] for _ in range(BUTTONS - len(result))]


class Wheel:
    """A notched wheel that keeps turning when it is let go."""

    def __init__(self):
        self.angle, self.speed, self._rest, self._trace = 0.0, 0.0, 0.0, []

    def grab(self, y, now):
        self.speed, self._trace = 0.0, [(now, y)]

    def drag(self, y, now):
        """Returns the kernel units to send: a finger going up turns the wheel forward."""
        moved = self._trace[-1][1] - y
        self._trace = [t for t in self._trace if now - t[0] < .09][-12:] + [(now, y)]
        return self._turn(moved)

    def drop(self, now):
        recent = [t for t in self._trace if now - t[0] < .09]
        if len(recent) > 1 and recent[-1][0] > recent[0][0]:
            speed = (recent[0][1] - recent[-1][1]) / (recent[-1][0] - recent[0][0])
            self.speed = max(-FASTEST, min(FASTEST, speed))
        if abs(self.speed) < SLOWEST * 4:
            self.speed = 0.0
        return self.speed != 0

    def spin(self, seconds):
        units = self._turn(self.speed * seconds)
        self.speed *= math.exp(-FRICTION * seconds)
        if abs(self.speed) < SLOWEST:
            self.speed = 0.0
        return units

    def _turn(self, pixels):
        self.angle += pixels / NOTCH
        self._rest += pixels * NOTCH_UNITS / NOTCH
        units = int(self._rest)
        self._rest -= units
        return units


class Pad:
    def __init__(self, mouse, keyboard, config, later):
        self.mouse, self.keyboard, self.config, self.later = mouse, keyboard, config, later
        self.wheel = Wheel()
        self.box = self.surface = self.wheel_box = (0, 0, 0, 0)
        self.boxes = []                     # of the 8 buttons
        self.locked = False                 # the left button, held without a finger
        self._fingers = {}                  # pointer -> state
        self._held = {}                     # pointer -> index of a button
        self._tapped = None                 # (when, mouse button) of the last tap
        self._rest = [0.0, 0.0]             # movement smaller than one unit
        self._scroll_rest = [0.0, 0.0]

    # ---- where ------------------------------------------------------------

    def place(self, x, y, width, height, mirrored=False, gap=3):
        self.box = (x, y, width, height)
        column = max(34, min(74, width * .155))
        turn = max(30, min(38, width * .08))     # the wheel is drawn smaller than this: fingers are not
        middle = width - 2 * column - turn - 2 * gap
        left = x + column + gap + (turn + gap if mirrored else 0)
        self.surface = (left, y, middle - gap, height)
        self.wheel_box = (x + column + gap if mirrored else left + middle, y, turn, height)
        tall = height / 4
        self.boxes = [(x + (width - column if index > 3 else 0), y + index % 4 * tall, column, tall) for index in range(BUTTONS)]

    @staticmethod
    def _inside(box, x, y):
        return box[0] <= x < box[0] + box[2] and box[1] <= y < box[1] + box[3]

    def contains(self, x, y):
        return self._inside(self.box, x, y)

    def owns(self, pointer):
        return pointer in self._fingers or pointer in self._held

    @property
    def bar(self):
        """Top of the part that clicks at once."""
        return self.surface[1] + self.surface[3] * (1 - CLICK_BAR)

    def side_of(self, x):
        return "right" if self.config["pad_halves"] and x > self.surface[0] + self.surface[2] / 2 else "left"

    @property
    def actions(self):
        return self.config["pad_buttons"]

    @property
    def turning(self):
        return self.wheel.speed != 0 or any(f["kind"] == "wheel" for f in self._fingers.values())

    def pressed(self, index):
        return index in self._held.values() or self.actions[index][0] == "lock" and self.locked

    def clicking(self, side):
        return any(f.get("button") == side for f in self._fingers.values())

    @property
    def fine(self):
        return any(self.actions[index][0] == "fine" for index in self._held.values())

    # ---- fingers ----------------------------------------------------------

    def down(self, x, y, pointer, now):
        """Returns "empty" when a button without a job was touched."""
        for index, box in enumerate(self.boxes):
            if self._inside(box, x, y):
                return self._press_button(index, pointer)
        if self._inside(self.wheel_box, x, y):
            self.wheel.grab(y, now)
            self._fingers[pointer] = {"kind": "wheel", "start": (x, y), "since": now, "moved": False}
        elif self._inside(self.surface, x, y):
            finger = {"kind": "point", "start": (x, y), "last": (x, y), "at": now, "since": now, "moved": False}
            others = [f for f in self._fingers.values() if f["kind"] == "point" and "button" not in f]
            if y >= self.bar:
                finger["button"] = self.side_of(x)
                self.mouse.press(finger["button"])
            elif self._tapped and now - self._tapped[0] < TAP_AGAIN:  # tap, then hold: drags; tap twice: double click
                finger["button"] = self._tapped[1]
                self.mouse.press(finger["button"])
            elif others and not self.config["game"]:
                for other in others + [finger]:
                    other["kind"] = "scroll"
            self._fingers[pointer] = finger
        self._tapped = None
        return None

    def moved(self, x, y, pointer, now):
        finger = self._fingers.get(pointer)
        if not finger:
            return
        if not finger["moved"]:
            if math.hypot(x - finger["start"][0], y - finger["start"][1]) < TAP_SLOP and now - finger["since"] < TAP_TIME:
                return  # still may be a tap: the pointer must not shake under it
            finger["moved"] = math.hypot(x - finger["start"][0], y - finger["start"][1]) >= TAP_SLOP
            finger["last"], finger["at"] = (x, y), now  # no jump
            return
        if finger["kind"] == "wheel":
            self._roll(self.wheel.drag(y, now))
            return
        dx, dy = x - finger["last"][0], y - finger["last"][1]
        seconds = max(.001, now - finger["at"])
        finger["last"], finger["at"] = (x, y), now
        if finger["kind"] == "scroll":
            self._scroll(dx / 2, dy / 2)
        else:
            self._point(dx, dy, seconds)

    def up(self, pointer, now):
        """Returns True when the wheel goes on turning by itself."""
        if pointer in self._held:
            self._release_button(self._held.pop(pointer))
            return False
        finger = self._fingers.pop(pointer, None)
        if not finger:
            return False
        quick = not finger["moved"] and now - finger["since"] < TAP_TIME
        if "button" in finger:
            self.mouse.release(finger["button"])
        elif finger["kind"] == "wheel":
            if quick:
                self._click("middle")
            return not quick and self.wheel.drop(now)
        elif finger["kind"] == "scroll":
            if quick and not any(f["kind"] == "scroll" for f in self._fingers.values()):
                self._click("right")  # two fingers at once
        elif quick:
            side = self.side_of(finger["start"][0])
            self._click(side)
            self._tapped = (now, side)
        return False

    def spin(self, seconds):
        self._roll(self.wheel.spin(seconds))
        return self.wheel.speed != 0

    def cancel(self):
        self._fingers.clear()
        self._held.clear()
        self.wheel.speed, self.locked, self._tapped = 0.0, False, None
        self.mouse.release_all()

    # ---- what they do -------------------------------------------------------

    def _point(self, dx, dy, seconds):
        """In games the aim follows the finger exactly; on the desktop a fast finger goes further."""
        gain = self.config["pad_speed"] / 10
        if not self.config["game"]:
            gain *= .65 + min(1.75, math.hypot(dx, dy) / seconds / 700)
        if self.fine:
            gain *= self.config["pad_fine"] / 100
        self._rest[0] += dx * gain
        self._rest[1] += dy * gain
        whole = [int(v) for v in self._rest]
        self._rest = [v - w for v, w in zip(self._rest, whole)]
        if any(whole):
            self.mouse.move(*whole)

    def _roll(self, units):
        if units:
            self.mouse.wheel(units)

    def _scroll(self, dx, dy):
        """Two fingers: the page follows them, unless the settings say otherwise."""
        sign = 1 if self.config["pad_natural"] else -1
        for axis, moved in enumerate((-dx * sign, dy * sign)):
            self._scroll_rest[axis] += moved * NOTCH_UNITS / FINGERS_PER_NOTCH
        whole = [int(v) for v in self._scroll_rest]
        self._scroll_rest = [v - w for v, w in zip(self._scroll_rest, whole)]
        if whole[1]:
            self.mouse.wheel(whole[1])
        if whole[0]:
            self.mouse.wheel(whole[0], sideways=True)

    def _click(self, name, times=1):
        self.mouse.press(name)

        def release():
            self.mouse.release(name)
            if times > 1:
                self.later(CLICK, lambda: self._click(name, times - 1))
        self.later(CLICK, release)

    def _press_button(self, index, pointer):
        action, macro = self.actions[index]
        if not action:
            return "empty"
        self._held[pointer] = index
        if action in MOUSE:
            self.mouse.press(action)
        elif action == "double":
            self._click("left", 2)
        elif action == "lock":
            self.locked = not self.locked
            (self.mouse.press if self.locked else self.mouse.release)("left")
        elif action == "keys" and len(macro) == 1:  # one combination: down for as long as the finger is
            for name in macro[0]:
                self.keyboard.press(KEYS[name])
        elif action == "keys":
            self._play(macro)
        return None

    def _release_button(self, index):
        action, macro = self.actions[index]
        if action in MOUSE:
            self.mouse.release(action)
        elif action == "keys" and len(macro) == 1:
            for name in reversed(macro[0]):
                self.keyboard.release(KEYS[name])

    def _play(self, steps):
        """A macro, one combination after the other, slow enough for games to read."""
        if not steps:
            return
        for name in steps[0]:
            self.keyboard.press(KEYS[name])

        def release():
            for name in reversed(steps[0]):
                self.keyboard.release(KEYS[name])
            self.later(CLICK // 2, lambda: self._play(steps[1:]))
        self.later(CLICK, release)
