import os
import tempfile
import unittest

from tuxkeys import theme
from tuxkeys.config import Config


class ThemesTest(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "config.json")
        self.config = Config(self.path)

    def tearDown(self):
        self.folder.cleanup()

    def change(self, **values):
        """What the settings do."""
        self.config.update(values)
        self.config.keep_theme()
        self.config.change()

    def test_themes_keep_what_was_changed(self):
        self.change(border=0, colors={"key": "#ff0000"})
        self.config.add_theme("Red")
        self.config.reset_look("light")
        self.assertEqual((self.config["theme"], self.config["border"], self.config["my_theme"]), ("light", 1, ""))
        self.config.add_theme("Day")
        self.change(corners=40)
        self.config.use_theme("Red")
        self.assertEqual((self.config["theme"], self.config["border"], self.config["colors"], self.config["corners"]), ("black", 0, {"key": "#ff0000"}, 17))
        again = Config(self.path)
        again.use_theme("Day")
        self.assertEqual((again["theme"], again["corners"], again["border"]), ("light", 40, 1))

    def test_groups_follow_the_letters_until_somebody_chooses(self):
        before = theme.colors(self.config)
        self.assertEqual((before["sym_key"], before["special_text"], before["special_line"]), (before["key"], before["text"], before["line"]))
        self.change(colors={"text": "#112233", "special_text": "#ff8800"})
        after = theme.colors(self.config)
        self.assertEqual((after["text"], after["sym_text"], after["special_text"], after["special"]), ("#112233", "#112233", "#ff8800", before["special"]))

    def test_names(self):
        self.config.add_theme("One")
        self.config.add_theme("One")
        self.assertEqual([one["name"] for one in self.config["my_themes"]], ["One", "One (2)"])
        self.config.rename_theme("One")  # taken
        self.assertEqual(self.config["my_theme"], "One (2)")
        self.config.rename_theme("  Night  ")
        self.assertEqual((self.config["my_theme"], self.config["my_themes"][1]["name"]), ("Night", "Night"))
        self.config.remove_theme()
        self.assertEqual((self.config["my_theme"], len(self.config["my_themes"])), ("", 1))

    def test_bad_files(self):
        self.config.load({"my_themes": [5, {"name": "", "look": {}}, {"name": "Ok", "look": {"border": 900, "font": 3, "rocket": 1}}], "my_theme": "Nobody"})
        self.assertEqual([one["name"] for one in self.config["my_themes"]], ["Ok"])
        self.assertEqual((self.config["my_themes"][0]["look"]["border"], self.config["my_themes"][0]["look"]["font"], self.config["my_theme"]), (4, "Sans", ""))


if __name__ == "__main__":
    unittest.main()
