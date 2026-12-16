"""A virtual keyboard on top of /dev/uinput, standard library only.

The kernel sees a real keyboard, so shortcuts, key repeat, input methods and
games work everywhere: Wayland, X11, any desktop, even a text console.
"""
import fcntl
import os
import struct

from .keycodes import KEYS

_UI_SET_EVBIT, _UI_SET_KEYBIT = 0x40045564, 0x40045565
_UI_DEV_SETUP, _UI_DEV_CREATE, _UI_DEV_DESTROY = 0x405C5503, 0x5501, 0x5502
_EV_SYN, _EV_KEY, _EV_REP = 0, 1, 0x14
_EVENT = struct.Struct("llHHi")
_BUS_VIRTUAL = 0x06
NAME = "TuxKeys virtual keyboard"


class UInputError(OSError):
    """/dev/uinput is missing or this user may not open it."""


class VirtualKeyboard:
    def __init__(self, path="/dev/uinput"):
        self._down = set()
        try:
            self._fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as error:
            self._fd = -1
            raise UInputError(error.errno, error.strerror, path) from error
        for event_type in (_EV_KEY, _EV_REP):
            fcntl.ioctl(self._fd, _UI_SET_EVBIT, event_type)
        for code in KEYS.values():
            fcntl.ioctl(self._fd, _UI_SET_KEYBIT, code)
        setup = struct.pack("HHHH80sI", _BUS_VIRTUAL, 0x0001, 0x0001, 1, NAME.encode(), 0)
        fcntl.ioctl(self._fd, _UI_DEV_SETUP, setup)
        fcntl.ioctl(self._fd, _UI_DEV_CREATE)

    def _emit(self, code, value):
        os.write(self._fd, _EVENT.pack(0, 0, _EV_KEY, code, value) + _EVENT.pack(0, 0, _EV_SYN, 0, 0))

    def press(self, code):
        if code not in self._down:
            self._down.add(code)
            self._emit(code, 1)

    def release(self, code):
        if code in self._down:
            self._down.discard(code)
            self._emit(code, 0)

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
