"""What happens when keys are touched. No GTK here, so it can be tested alone.

Modifiers latch: touch Ctrl, then Shift, then T, one finger is enough. Holding
one while touching another key works too, like on a real keyboard.
"""
from .keycodes import KEYS

MODIFIERS = ("LEFTCTRL", "LEFTMETA", "LEFTALT", "RIGHTALT", "LEFTSHIFT")


class Board:
    def __init__(self, device):
        self.device = device
        self.direct = False     # games: every key is simply down while touched
        self.latched = []       # modifiers waiting for the next key
        self._held = {}         # pointer -> [modifier, used]
        self._active = {}       # pointer -> key name
        self._down = []         # modifiers physically down at this moment

    @staticmethod
    def canonical(name):
        return "LEFTSHIFT" if name == "RIGHTSHIFT" else name

    def wanted(self):
        """Modifiers that apply to the next key, in a stable order."""
        held = [m for m, _ in self._held.values()]
        return [m for m in MODIFIERS if m in self.latched or m in held]

    @property
    def applied(self):
        """Modifiers physically down, serving the key being touched."""
        return list(self._down)

    def is_pressed(self, name):
        return name in self._active.values() or self.canonical(name) in [m for m, _ in self._held.values()]

    def holds(self, pointer):
        return self._active.get(pointer)

    def press(self, name, pointer=0):
        self.release(pointer)
        if self.direct:
            if name != "LEFTMETA":  # it would leave the game
                self.device.press(KEYS[name])
                self._active[pointer] = name
            return
        if self.canonical(name) in MODIFIERS:
            self._held[pointer] = [self.canonical(name), False]
            return
        wanted = self.wanted()
        for modifier in [m for m in self._down if m not in wanted]:
            self._lift(modifier)
        for modifier in wanted:
            if modifier not in self._down:
                self._down.append(modifier)
                self.device.press(KEYS[modifier])
        for state in self._held.values():
            state[1] = True
        self.device.press(KEYS[name])
        self._active[pointer] = name
        self.latched = []       # one shot: they served this key

    def chord(self, *names):
        """Type a combination at once, such as LEFTCTRL and C."""
        self.cancel()
        for name in names:
            self.device.press(KEYS[name])
        for name in reversed(names):
            self.device.release(KEYS[name])

    def release(self, pointer=0):
        if pointer in self._held:
            modifier, used = self._held.pop(pointer)
            if used:
                if not self._active:
                    self._lift_all()
            elif modifier in self.latched:
                self.latched.remove(modifier)
                if modifier == "LEFTMETA":  # twice: the key by itself, which opens the launcher
                    self.device.press(KEYS[modifier])
                    self.device.release(KEYS[modifier])
            else:
                self.latched.append(modifier)
        elif pointer in self._active:
            name = self._active.pop(pointer)
            if name not in self._active.values():
                self.device.release(KEYS[name])
            if not self._active:
                self._lift_all()

    def cancel(self):
        """Hidden, lost focus, crashed: whatever happens, nothing stays down."""
        self._held.clear()
        self._active.clear()
        self._down.clear()
        self.latched = []
        self.device.release_all()

    def _lift(self, modifier):
        self._down.remove(modifier)
        self.device.release(KEYS[modifier])

    def _lift_all(self):
        for modifier in reversed(list(self._down)):
            self._lift(modifier)
