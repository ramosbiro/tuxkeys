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
    "my_themes": [], "my_theme": "",  # each has a name and a whole look; the name of the one in use
    # keys
    "emoji_row": True, "emoji_open": True, "function_row": True, "show_shift": True, "show_altgr": True, "enlarge": False, "hold_accents": True, "swipe_space": True, "game": False, "game_keyboard": "tuxkeys",  # which keyboard opens in the game mode of Steam: tuxkeys or steam
    # place
    "place": "full",  # full, top, split, float, left or right; heights in % of the screen, float_shape is the width in % of the height
    "height": 35, "float_height": 35, "float_shape": 245, "reserve_space": True, "position": None,
    "on_top": False, "ghost": 45, "ghost_plain": 100, "fit": False,  # above full-screen windows too; how much of it is seen over them and elsewhere, in %; or the game above the keyboard
    # touchpad
    "touchpad": "off", "pad_side": "right", "pad_speed": 14, "pad_fine": 35, "pad_scroll": 10, "pad_double": 260, "pad_halves": True, "pad_natural": True, "pad_three": "drag",  # off, left or right; speeds in tenths, fine aim in % of it, time for the second touch in ms; three fingers: drag or swipe
    "pad_buttons": [["back", []], ["forward", []], ["lock", []], ["fine", []], ["keys", [["LEFTCTRL", "C"]]], ["keys", [["LEFTCTRL", "V"]]], ["keys", [["LEFTCTRL", "Z"]]], ["", []]],
    # gamepad
    "joy_place": "over", "joy_style": "xbox", "joy_layouts": {}, "joy_saved": {}, "joy_active": "", "joy_size": 0, "joy_opacity": 60, "joy_fill": 25, "joy_colors": {}, "joy_faces": True, "joy_cross": "disc",  # size in %, 0 for the one that suits the screen; layouts: what the user moved, by place; saved: by the name of a game
    "joy_stick": "fixed", "joy_dead": 5, "joy_precision": 13, "joy_reach": 62, "joy_tap_click": True, "joy_diagonals": 80, "joy_slide": "move", "joy_mouse": 12, "joy_shake": True, "joy_snap": False,  # dead zone and travel in % of the stick, precision in tenths
    # behavior
    "dictionaries": None, "my_words": [], "suggestions": True, "voice_key": True,  # None: the languages in use
    "tray": False,  # the icon in the notification area
    "auto_show": None,  # None: only when the computer has a touch screen
    "recent_emoji": [], "favorite_emoji": [], "clipboard_history": True, "updates": True, "test_builds": False, "update_checked": 0, "version": "", "logins": True, "logins_never": [], "logins_browsers": False, "logins_told": False, "starts": 0, "donation_seen": False,
    "input_method": "",       # the input method of KWin before ours (fields.py)
    "plasma_keyboard": None,  # what Plasma's own keyboard was set to before it was paused
}
LIMITS = {"opacity": (0, 100), "key_opacity": (0, 100), "corners": (0, 50), "spacing": (0, 10), "border": (0, 4), "letter_size": (60, 150), "height": (20, 65), "float_height": (16, 65), "float_shape": (80, 400), "ghost": (0, 100), "ghost_plain": (0, 100), "pad_speed": (3, 40), "pad_fine": (10, 80), "pad_scroll": (3, 40), "pad_double": (150, 600),
          "joy_size": (0, 120), "joy_opacity": (10, 100), "joy_fill": (0, 100), "joy_dead": (0, 40), "joy_precision": (10, 30), "joy_reach": (35, 100), "joy_diagonals": (0, 100), "joy_mouse": (3, 40)}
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
        self["my_themes"] = [one for one in (self._theme(one) for one in self["my_themes"]) if one]
        if self["my_theme"] not in [one["name"] for one in self["my_themes"]]:
            self["my_theme"] = ""
        for key, options in CHOICES.items():
            if self[key] not in options:
                self[key] = options[0]
        self["pad_buttons"] = clean_buttons(self["pad_buttons"])
        self["joy_layouts"] = {place: good for place, good in ((p, gamepad.clean(c)) for p, c in self["joy_layouts"].items() if p in gamepad.PLACES) if good}
        if not all(isinstance(one, dict) and isinstance(one.get("size", 0), (int, float)) for one in self["joy_saved"].values()):
            self["joy_saved"] = {}
        self["joy_saved"] = {str(name)[:40]: {"place": one["place"], "size": min(120, max(0, int(one.get("size") or 0))), "controls": gamepad.clean(one["controls"])} for name, one in self["joy_saved"].items()
                             if isinstance(one, dict) and one.get("place") in gamepad.PLACES and gamepad.clean(one.get("controls"))}
        if self["joy_active"] not in self["joy_saved"]:
            self["joy_active"] = ""

    def change(self, **values):
        self.update(values)
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".new", "w", encoding="utf-8") as file:
                json.dump(self, file, indent=2, ensure_ascii=False)
            os.replace(self.path + ".new", self.path)
        except OSError:
            pass  # read-only home: the keyboard still works

    @staticmethod
    def _theme(one):
        if not isinstance(one, dict) or not isinstance(one.get("name"), str) or not one["name"].strip() or not isinstance(one.get("look"), dict):
            return None
        look = {key: json.loads(json.dumps(DEFAULTS[key])) for key in LOOK}
        for key, value in one["look"].items():
            if key in look and isinstance(value, type(DEFAULTS[key])):
                look[key] = min(LIMITS[key][1], max(LIMITS[key][0], value)) if key in LIMITS else value
        return {"name": one["name"].strip()[:30], "look": look}

    # ---- themes of one's own ---------------------------------------------

    def reset_look(self, theme=None):
        self.change(**{key: json.loads(json.dumps(DEFAULTS[key])) for key in LOOK}, my_theme="")
        if theme:
            self.change(theme=theme)

    def look(self):
        return json.loads(json.dumps({key: self[key] for key in LOOK}))

    def add_theme(self, name):
        """From what is on the screen. From then on, what changes stays in it."""
        names, wanted, count = [one["name"] for one in self["my_themes"]], name, 2
        while name in names:
            name, count = f"{wanted} ({count})", count + 1
        self.change(my_themes=[*self["my_themes"], {"name": name, "look": self.look()}], my_theme=name)

    def use_theme(self, name):
        one = next(one for one in self["my_themes"] if one["name"] == name)
        self.change(**json.loads(json.dumps(one["look"])), my_theme=name)

    def keep_theme(self):
        """After each change of look."""
        for one in self["my_themes"]:
            if one["name"] == self["my_theme"]:
                one["look"] = self.look()

    def rename_theme(self, name):
        name = name.strip()[:30]
        if name and name not in [one["name"] for one in self["my_themes"]]:
            for one in self["my_themes"]:
                if one["name"] == self["my_theme"]:
                    one["name"] = name
            self.change(my_theme=name)

    def remove_theme(self):
        """The look stays on the screen; the theme is gone."""
        self.change(my_themes=[one for one in self["my_themes"] if one["name"] != self["my_theme"]], my_theme="")
