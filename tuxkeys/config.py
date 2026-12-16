"""User settings, one small JSON file in ~/.config/tuxkeys."""
import json
import os

from gi.repository import GLib

DEFAULTS = {
    # look
    "theme": "black", "colors": {}, "fill": "solid", "image": "", "opacity": 100, "key_opacity": 100,
    "corners": 17, "spacing": 3, "border": 1, "raised": False, "font": "Sans", "bold": False, "letter_size": 100,
    # keys
    "emoji_row": True, "function_row": True, "show_shift": True, "show_altgr": True, "enlarge": False,
    # place
    "height": 35, "full_width": True, "reserve_space": True, "position": None,
    # behavior
    "auto_show": None,  # None: only when the computer has a touch screen
    "recent_emoji": [], "starts": 0, "donation_seen": False,
}
LIMITS = {"opacity": (0, 100), "key_opacity": (10, 100), "corners": (0, 50), "spacing": (0, 10), "border": (0, 4), "letter_size": (60, 150), "height": (20, 65)}
LOOK = ("theme", "colors", "fill", "image", "opacity", "key_opacity", "corners", "spacing", "border", "raised", "font", "bold", "letter_size")


class Config(dict):
    def __init__(self, path=None):
        super().__init__(json.loads(json.dumps(DEFAULTS)))
        self.path = path or os.path.join(GLib.get_user_config_dir(), "tuxkeys", "config.json")
        try:
            with open(self.path, encoding="utf-8") as file:
                saved = json.load(file)
            # a hand-edited file may hold anything: keep only values of the right type
            self.update({k: v for k, v in saved.items() if k in DEFAULTS and (DEFAULTS[k] is None or isinstance(v, type(DEFAULTS[k])))})
        except (OSError, ValueError, AttributeError):
            pass
        for key, (low, high) in LIMITS.items():
            self[key] = min(high, max(low, self[key]))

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
