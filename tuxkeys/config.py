"""User settings, one small JSON file in ~/.config/tuxkeys."""
import json
import os

from gi.repository import GLib

from . import gamepad
from .pad import clean_buttons

DEFAULTS = {
    # look
    "theme": "black", "colors": {}, "fill": "solid", "image": "", "opacity": 100, "key_opacity": 100,
    "corners": 17, "spacing": 3, "border": 1, "raised": False, "font": "Sans", "bold": False, "letter_size": 100,
    # keys
    "emoji_row": True, "emoji_open": True, "function_row": True, "show_shift": True, "show_altgr": True, "enlarge": False, "hold_accents": True, "swipe_space": True, "game": False,
    # place
    "place": "full",  # full, top, split, float, left or right; heights in % of the screen, float_shape is the width in % of the height
    "height": 35, "float_height": 35, "float_shape": 245, "reserve_space": True, "position": None,
    "on_top": False, "ghost": 45, "fit": False,  # above full-screen windows too; how much of it is seen there, in %; or the game above the keyboard
    # touchpad
    "touchpad": "off", "pad_side": "right", "pad_speed": 14, "pad_fine": 35, "pad_scroll": 10, "pad_double": 260, "pad_halves": True, "pad_natural": True, "pad_three": "drag",  # off, left or right; speeds in tenths, fine aim in % of it, time for the second touch in ms; three fingers: drag or swipe
    "pad_buttons": [["back", []], ["forward", []], ["lock", []], ["fine", []], ["keys", [["LEFTCTRL", "C"]]], ["keys", [["LEFTCTRL", "V"]]], ["keys", [["LEFTCTRL", "Z"]]], ["", []]],
    # gamepad
    "joy_place": "over", "joy_style": "xbox", "joy_layouts": {}, "joy_saved": {}, "joy_opacity": 60, "joy_fill": 25, "joy_colors": {}, "joy_faces": True, "joy_cross": "disc",  # layouts: what the user moved, by place; saved: by the name of a game
    "joy_stick": "fixed", "joy_dead": 5, "joy_precision": 13, "joy_reach": 62, "joy_tap_click": True, "joy_diagonals": 80, "joy_slide": "move", "joy_mouse": 12, "joy_shake": True, "joy_snap": False,  # dead zone and travel in % of the stick, precision in tenths
    # behavior
    "dictionaries": None, "my_words": [], "suggestions": True, "voice_key": True,  # None: the languages in use
    "auto_show": None,  # None: only when the computer has a touch screen
    "recent_emoji": [], "favorite_emoji": [], "clipboard_history": True, "updates": True, "update_checked": 0, "starts": 0, "donation_seen": False,
    "plasma_keyboard": None,  # what Plasma's own keyboard was set to before it was paused
}
LIMITS = {"opacity": (0, 100), "key_opacity": (10, 100), "corners": (0, 50), "spacing": (0, 10), "border": (0, 4), "letter_size": (60, 150), "height": (20, 65), "float_height": (16, 65), "float_shape": (80, 400), "ghost": (10, 100), "pad_speed": (3, 40), "pad_fine": (10, 80), "pad_scroll": (3, 40), "pad_double": (150, 600),
          "joy_opacity": (10, 100), "joy_fill": (0, 100), "joy_dead": (0, 40), "joy_precision": (10, 30), "joy_reach": (35, 100), "joy_diagonals": (0, 100), "joy_mouse": (3, 40)}
CHOICES = {"joy_place": gamepad.PLACES, "joy_style": gamepad.STYLES, "joy_cross": ("disc", "arms"), "joy_stick": ("fixed", "floating"), "joy_slide": ("first", "move", "add")}
LOOK = ("theme", "colors", "fill", "image", "opacity", "key_opacity", "corners", "spacing", "border", "raised", "font", "bold", "letter_size")


class Config(dict):
    def __init__(self, path=None):
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        self.path = path or os.path.join(GLib.get_user_config_dir(), "tuxkeys", "config.json")
        try:
            with open(self.path, encoding="utf-8") as file:
                self.load(json.load(file))
        except (OSError, ValueError):
            pass

    def load(self, saved):
        """A hand-edited file or a backup may hold anything: keep only values of the right type."""
        if isinstance(saved, dict):
            for key, value in saved.items():
                default = DEFAULTS.get(key)
                if key in DEFAULTS and (default is None or isinstance(value, type(default)) or type(default) is int and isinstance(value, float)):
                    self[key] = value
        for key, (low, high) in LIMITS.items():
            self[key] = min(high, max(low, self[key]))
        for key, options in CHOICES.items():
            if self[key] not in options:
                self[key] = options[0]
        self["pad_buttons"] = clean_buttons(self["pad_buttons"])
        self["joy_layouts"] = {place: good for place, good in ((p, gamepad.clean(c)) for p, c in self["joy_layouts"].items() if p in gamepad.PLACES) if good}
        self["joy_saved"] = {str(name)[:40]: {"place": one["place"], "controls": gamepad.clean(one["controls"])} for name, one in self["joy_saved"].items()
                             if isinstance(one, dict) and one.get("place") in gamepad.PLACES and gamepad.clean(one.get("controls"))}

    def change(self, **values):
        self.update(values)
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as file:
                json.dump(self, file, indent=2, ensure_ascii=False)
            os.replace(self.path + ".new", self.path)
        except OSError:
            pass  # read-only home: the keyboard still works

    def reset_look(self):
        self.change(**{key: json.loads(json.dumps(DEFAULTS[key])) for key in LOOK})
