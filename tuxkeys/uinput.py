"""A virtual keyboard, mouse, touchpad and gamepad on top of /dev/uinput, standard library only.

The kernel sees real devices, so shortcuts, key repeat, input methods and
games work everywhere: Wayland, X11, any desktop, even a text console.
"""
import fcntl
import os
import select
import struct
import threading

from .keycodes import KEYS

_UI_SET_EVBIT, _UI_SET_KEYBIT, _UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
_UI_SET_ABSBIT, _UI_SET_PROPBIT, _UI_ABS_SETUP = 0x40045567, 0x4004556E, 0x401C5504
_UI_DEV_SETUP, _UI_DEV_CREATE, _UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
_EV_SYN, _EV_KEY, _EV_REL, _EV_ABS, _EV_REP = 0, 1, 2, 3, 0x14
_REL_X, _REL_Y, _REL_HWHEEL, _REL_WHEEL, _REL_WHEEL_FINE, _REL_HWHEEL_FINE = 0, 1, 6, 8, 11, 12
_EVENT = struct.Struct("llHHi")
_BUS_VIRTUAL = 0x06
_UI_SET_FFBIT, _UI_SET_PHYS = 0x4004556B, 0x4008556C
_UI_FF_UPLOAD, _UI_FF_UPLOADED, _UI_FF_ERASE, _UI_FF_ERASED = 0xC06855C8, 0x406855C9, 0xC00C55CA, 0x400C55CB
_EV_FF, _EV_UINPUT, _FF_RUMBLE, _FF_EFFECTS = 0x15, 0x0101, 0x50, 16
_ABS_X, _ABS_Y, _ABS_SLOT, _ABS_MT_X, _ABS_MT_Y, _ABS_MT_ID = 0, 1, 0x2F, 0x35, 0x36, 0x39
NAME, MOUSE_NAME, TOUCHPAD_NAME = "TuxKeys virtual keyboard", "TuxKeys virtual mouse", "TuxKeys virtual touchpad"
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112, "back": 0x113, "forward": 0x114}


class UInputError(OSError):
    """/dev/uinput is missing or this user may not open it."""


class _Device:
    """Something that can be pressed and released, by its kernel code."""
    events, codes, relative, absolute = (), (), (), {}
    name, product = "", 0

    def __init__(self, path="/dev/uinput"):
        self._down = set()
        try:
            self._fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as error:
            self._fd = -1
            raise UInputError(error.errno, error.strerror, path) from error
        for event_type in self.events:
            fcntl.ioctl(self._fd, _UI_SET_EVBIT, event_type)
        for code in self.codes:
            fcntl.ioctl(self._fd, _UI_SET_KEYBIT, code)
        for axis in self.relative:
            fcntl.ioctl(self._fd, _UI_SET_RELBIT, axis)
        for axis, (low, high, resolution) in self.absolute.items():
            fcntl.ioctl(self._fd, _UI_SET_ABSBIT, axis)
            fcntl.ioctl(self._fd, _UI_ABS_SETUP, struct.pack("H2xiiiiii", axis, 0, low, high, *((16, 128) if low == -32768 else (0, 0)), resolution))
        self._create()

    def _create(self):
        if self.absolute:
            for what in (0, 2):  # it moves the pointer, it is not a screen; and it is all one button
                fcntl.ioctl(self._fd, _UI_SET_PROPBIT, what)
        fcntl.ioctl(self._fd, _UI_DEV_SETUP, struct.pack("HHHH80sI", _BUS_VIRTUAL, 0x0001, self.product, 1, self.name.encode(), 0))
        fcntl.ioctl(self._fd, _UI_DEV_CREATE)

    def _send(self, *events):
        os.write(self._fd, b"".join(_EVENT.pack(0, 0, *event) for event in events) + _EVENT.pack(0, 0, _EV_SYN, 0, 0))

    def press(self, code):
        if code not in self._down:
            self._down.add(code)
            self._send((_EV_KEY, code, 1))

    def release(self, code):
        if code in self._down:
            self._down.discard(code)
            self._send((_EV_KEY, code, 0))

    def release_all(self):
        """A stuck key would repeat forever, so nothing may ever stay down."""
        for code in list(self._down):
            self.release(code)

    def close(self):
        if self._fd >= 0:
            self.release_all()
            fcntl.ioctl(self._fd, _UI_DEV_DESTROY)
            os.close(self._fd)
            self._fd = -1


class VirtualKeyboard(_Device):
    events, codes, name, product = (_EV_KEY, _EV_REP), tuple(KEYS.values()), NAME, 0x0001


class VirtualMouse(_Device):
    """Buttons go by name. The wheel counts in 1/120 of a notch, like the kernel."""
    events, codes, name, product = (_EV_KEY, _EV_REL), tuple(BUTTONS.values()), MOUSE_NAME, 0x0002
    relative = (_REL_X, _REL_Y, _REL_HWHEEL, _REL_WHEEL, _REL_WHEEL_FINE, _REL_HWHEEL_FINE)

    def __init__(self, path="/dev/uinput"):
        self._turned = {False: 0, True: 0}
        super().__init__(path)

    def press(self, name):
        super().press(BUTTONS.get(name, name))

    def release(self, name):
        super().release(BUTTONS.get(name, name))

    def move(self, dx, dy):
        self._send(*((_EV_REL, axis, value) for axis, value in ((_REL_X, dx), (_REL_Y, dy)) if value))

    def nudge(self):
        """Back and forth, going nowhere."""
        for step in (1, -1):
            self._send((_EV_REL, _REL_X, step))

    def wheel(self, units, sideways=False):
        """Old programs only know whole notches, new ones the fine movement: both are told."""
        fine, whole = (_REL_HWHEEL_FINE, _REL_HWHEEL) if sideways else (_REL_WHEEL_FINE, _REL_WHEEL)
        events, self._turned[sideways] = [(_EV_REL, fine, units)], self._turned[sideways] + units
        notches = int(self._turned[sideways] / 120)
        if notches:
            self._turned[sideways] -= notches * 120
            events.append((_EV_REL, whole, notches))
        self._send(*events)


class VirtualTouchpad(_Device):
    """Only for gestures of several fingers, such as pinching: the desktop and the programs understand
    them by themselves, as they do with the touchpad of a laptop. 120 by 80 mm, 20 units for each mm."""
    WIDE, TALL, MM, FINGERS = 2400, 1600, 20, 5
    _TOUCH, _TOOLS = 0x14A, {1: 0x145, 2: 0x14D, 3: 0x14E, 4: 0x14F, 5: 0x148}
    events, name, product = (_EV_KEY, _EV_ABS), TOUCHPAD_NAME, 0x0003
    codes = (0x110, _TOUCH, *_TOOLS.values())
    absolute = {_ABS_X: (0, WIDE, MM), _ABS_Y: (0, TALL, MM), _ABS_SLOT: (0, FINGERS - 1, 0), _ABS_MT_X: (0, WIDE, MM), _ABS_MT_Y: (0, TALL, MM), _ABS_MT_ID: (0, 65535, 0)}

    def __init__(self, path="/dev/uinput"):
        self._fingers, self._next = 0, 1
        super().__init__(path)

    def touch(self, points):
        """All the fingers at once, in units from the middle. None lifts them."""
        events = []
        if not points:
            for slot in range(self._fingers):
                events += [(_EV_ABS, _ABS_SLOT, slot), (_EV_ABS, _ABS_MT_ID, -1)]
            if self._fingers:
                self._send(*events, (_EV_KEY, self._TOUCH, 0), (_EV_KEY, self._TOOLS[self._fingers], 0))
            self._fingers = 0
            return
        points = points[:self.FINGERS] if not self._fingers else points[:self._fingers]
        for slot, point in enumerate(points):
            x, y = (max(0, min(limit, round(limit / 2 + v))) for v, limit in zip(point, (self.WIDE, self.TALL)))
            events.append((_EV_ABS, _ABS_SLOT, slot))
            if not self._fingers:
                events.append((_EV_ABS, _ABS_MT_ID, self._next))
                self._next = self._next % 65535 + 1
            events += [(_EV_ABS, _ABS_MT_X, x), (_EV_ABS, _ABS_MT_Y, y)]
            if not slot:
                events += [(_EV_ABS, _ABS_X, x), (_EV_ABS, _ABS_Y, y)]
        if not self._fingers:
            self._fingers = len(points)
            events += [(_EV_KEY, self._TOUCH, 1), (_EV_KEY, self._TOOLS[self._fingers], 1)]
        self._send(*events)

    def release_all(self):
        self.touch(None)
        super().release_all()


class VirtualGamepad(_Device):
    """The very declaration of the kernel driver for the Xbox 360 controller, the one every game knows.
    One button more or less would shift the numbers games count them by. Sticks go from -1 to 1, up and right."""
    ANSWERS = {"A": 0x130, "B": 0x131, "X": 0x133, "Y": 0x134, "LB": 0x136, "RB": 0x137, "VIEW": 0x13A, "MENU": 0x13B, "GUIDE": 0x13C, "LS": 0x13D, "RS": 0x13E}
    TRIGGERS, STICKS, _HAT = {"LT": 2, "RT": 5}, {"left": (0, 1), "right": (3, 4)}, (0x10, 0x11)
    CROSS = {"UP": (0x11, -1), "DOWN": (0x11, 1), "LEFT": (0x10, -1), "RIGHT": (0x10, 1)}
    BUTTONS = (*ANSWERS, *TRIGGERS, *CROSS)
    events, codes, name, product = (_EV_KEY, _EV_ABS, _EV_FF), tuple(ANSWERS.values()), "Microsoft X-Box 360 pad", 0x028E
    absolute = {**{axis: (-32768, 32767, 0) for pair in STICKS.values() for axis in pair}, **{axis: (0, 255, 0) for axis in TRIGGERS.values()}, **{axis: (-1, 1, 0) for axis in _HAT}}

    def __init__(self, path="/dev/uinput", rumble=None):
        """`rumble(strong, weak)` gets 0 to 1 from another thread."""
        self._at, self._rumble, self._effects = {}, rumble, {}
        super().__init__(path)
        threading.Thread(target=self._answer, args=(self._fd,), daemon=True).start()

    def _create(self):
        fcntl.ioctl(self._fd, _UI_SET_FFBIT, _FF_RUMBLE)
        fcntl.ioctl(self._fd, _UI_SET_PHYS, b"tuxkeys/gamepad\0")
        fcntl.ioctl(self._fd, _UI_DEV_SETUP, struct.pack("HHHH80sI", 0x03, 0x045E, self.product, 0x0110, self.name.encode(), _FF_EFFECTS))
        fcntl.ioctl(self._fd, _UI_DEV_CREATE)

    def _set(self, values):
        """Only what changed, in one report."""
        events = [(_EV_ABS, axis, value) for axis, value in values.items() if self._at.get(axis, 0) != value]
        self._at.update(values)
        if events:
            self._send(*events)

    def press(self, name):
        if name in self.TRIGGERS:
            self.trigger(name, 1)
        elif name in self.CROSS:
            self._set(dict([self.CROSS[name]]))
        else:
            super().press(self.ANSWERS.get(name, name))

    def release(self, name):
        if name in self.TRIGGERS:
            self.trigger(name, 0)
        elif name in self.CROSS:
            self._set({self.CROSS[name][0]: 0})
        else:
            super().release(self.ANSWERS.get(name, name))

    def trigger(self, name, value):
        self._set({self.TRIGGERS[name]: round(255 * max(0, min(1, value)))})

    def stick(self, name, x, y):
        self._set({axis: max(-32768, min(32767, round(32767 * v))) for axis, v in zip(self.STICKS[name], (x, -y))})

    def hat(self, x, y):
        self._set(dict(zip(self._HAT, (x, -y))))

    def release_all(self):
        self._set({axis: 0 for axis in self.absolute})
        super().release_all()

    def _answer(self, fd):
        """Games upload an effect and then play it by number. The upload waits for this answer, so it is never left for later."""
        poll = select.poll()
        poll.register(fd, select.POLLIN)
        while self._fd == fd:
            try:
                if not poll.poll(500):
                    continue
                kind, code, value = _EVENT.unpack(os.read(fd, _EVENT.size))[2:]
                if kind == _EV_UINPUT and code == 1:
                    request = bytearray(struct.pack("Ii", value, 0) + bytes(96))
                    fcntl.ioctl(fd, _UI_FF_UPLOAD, request)
                    effect, number = struct.unpack_from("Hh", request, 8)
                    self._effects[number] = struct.unpack_from("HH", request, 24) if effect == _FF_RUMBLE else (0, 0)
                    fcntl.ioctl(fd, _UI_FF_UPLOADED, request)
                elif kind == _EV_UINPUT and code == 2:
                    request = bytearray(struct.pack("IiI", value, 0, 0))
                    fcntl.ioctl(fd, _UI_FF_ERASE, request)
                    self._effects.pop(struct.unpack_from("I", request, 8)[0], None)
                    fcntl.ioctl(fd, _UI_FF_ERASED, request)
                elif kind == _EV_FF and self._rumble:
                    strong, weak = self._effects.get(code, (0, 0)) if value else (0, 0)
                    self._rumble(strong / 65535, weak / 65535)
            except (OSError, struct.error):
                if self._fd != fd:
                    return
