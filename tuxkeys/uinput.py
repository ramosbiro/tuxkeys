"""A virtual keyboard and a virtual mouse on top of /dev/uinput, standard library only.

The kernel sees real devices, so shortcuts, key repeat, input methods and
games work everywhere: Wayland, X11, any desktop, even a text console.
"""
import fcntl
import os
import struct

from .keycodes import KEYS

_UI_SET_EVBIT, _UI_SET_KEYBIT, _UI_SET_RELBIT = 0x40045564, 0x40045565, 0x40045566
_UI_DEV_SETUP, _UI_DEV_CREATE, _UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
_EV_SYN, _EV_KEY, _EV_REL, _EV_REP = 0, 1, 2, 0x14
_REL_X, _REL_Y, _REL_HWHEEL, _REL_WHEEL, _REL_WHEEL_FINE, _REL_HWHEEL_FINE = 0, 1, 6, 8, 11, 12
_EVENT = struct.Struct("llHHi")
_BUS_VIRTUAL = 0x06
NAME, MOUSE_NAME = "TuxKeys virtual keyboard", "TuxKeys virtual mouse"
BUTTONS = {"left": 0x110, "right": 0x111, "middle": 0x112, "back": 0x113, "forward": 0x114}


class UInputError(OSError):
    """/dev/uinput is missing or this user may not open it."""


class _Device:
    """Something that can be pressed and released, by its kernel code."""
    events, codes, relative = (), (), ()
    name, product = "", 0

    def __init__(self, path="/dev/uinput"):
        self._down = set()
        try:
            self._fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as error:
            self._fd = -1
            raise UInputError(error.errno, error.strerror, path) from error
        for event_type in self.events:
            fcntl.ioctl(self._fd, _UI_SET_EVBIT, event_type)
        for code in self.codes:
            fcntl.ioctl(self._fd, _UI_SET_KEYBIT, code)
        for axis in self.relative:
            fcntl.ioctl(self._fd, _UI_SET_RELBIT, axis)
        setup = struct.pack("HHHH80sI", _BUS_VIRTUAL, 0x0001, self.product, 1, self.name.encode(), 0)
        fcntl.ioctl(self._fd, _UI_DEV_SETUP, setup)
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

    def wheel(self, units, sideways=False):
        """Old programs only know whole notches, new ones the fine movement: both are told."""
        fine, whole = (_REL_HWHEEL_FINE, _REL_HWHEEL) if sideways else (_REL_WHEEL_FINE, _REL_WHEEL)
        events, self._turned[sideways] = [(_EV_REL, fine, units)], self._turned[sideways] + units
        notches = int(self._turned[sideways] / 120)
        if notches:
            self._turned[sideways] -= notches * 120
            events.append((_EV_REL, whole, notches))
        self._send(*events)
