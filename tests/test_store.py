import os
import tempfile
import unittest
import zipfile
from unittest import mock

from tuxkeys import store
from tuxkeys.config import Config


class StoreTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        for name in ("FOLDER", "STICKERS", "COPIES", "BACKGROUNDS"):
            where = mock.patch.object(store, name, os.path.join(self.folder, "data", {"FOLDER": "", "STICKERS": "stickers", "COPIES": "clipboard.json", "BACKGROUNDS": "backgrounds"}[name]))
            where.start()
            self.addCleanup(where.stop)
        self.config = Config(os.path.join(self.folder, "config.json"))

    def test_everything_comes_back(self):
        self.config.change(theme="plum", colors={"key": "#123456"}, favorite_emoji=["🐧"], starts=9)
        store.save_copies([("text/plain", "olá ✓".encode())], [("image/png", b"\x89PNG\x00\xff")])
        sticker = store.add_sticker(b"GIF89a-test", ".gif")
        path = os.path.join(self.folder, "x.tuxkeys")
        store.back_up(path, self.config)
        self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        os.remove(sticker)
        os.remove(store.COPIES)
        fresh = Config(os.path.join(self.folder, "other.json"))
        store.restore(path, fresh)
        self.assertEqual((fresh["theme"], fresh["colors"], fresh["favorite_emoji"], fresh["starts"]), ("plum", {"key": "#123456"}, ["🐧"], 0))
        self.assertEqual(Config(fresh.path)["theme"], "plum")
        self.assertEqual(store.load_copies(), ([("text/plain", "olá ✓".encode())], [("image/png", b"\x89PNG\x00\xff")]))
        self.assertEqual(store.stickers(), [sticker])

    def test_photos_of_the_themes(self):
        from gi.repository import GdkPixbuf
        photo = os.path.join(self.folder, "huge.png")
        picture = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 4000, 1000)
        picture.fill(0x336699FF)
        picture.savev(photo, "png", [], [])
        ours = store.keep_picture(photo)
        os.remove(photo)
        kept = GdkPixbuf.Pixbuf.new_from_file(ours)
        self.assertEqual((kept.get_width(), kept.get_height()), (2560, 640))
        self.config.update(fill="image", image=ours)
        self.config.add_theme("Photo")
        self.config.reset_look("light")
        path = os.path.join(self.folder, "y.tuxkeys")
        store.back_up(path, self.config)
        self.assertEqual(self.config["my_themes"][0]["look"]["image"], ours)  # the backup changes nothing here
        os.remove(ours)
        fresh = Config(os.path.join(self.folder, "other.json"))
        store.restore(path, fresh)
        self.assertEqual((fresh["image"], fresh["theme"]), ("", "light"))
        fresh.use_theme("Photo")
        self.assertTrue(os.path.exists(fresh["image"]))

    def test_strangers_are_refused(self):
        path = os.path.join(self.folder, "bad")
        with open(path, "wb") as file:
            file.write(b"hello")
        with self.assertRaises(store.NotABackup):
            store.restore(path, self.config)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("config.json", '{"theme": 5, "height": 9000, "unknown": 1}')
            archive.writestr("stickers/../../../escape.png", "x")
            archive.writestr("stickers/evil.sh", "x")
        store.restore(path, self.config)
        self.assertEqual((self.config["theme"], self.config["height"], "unknown" in self.config), ("black", 65, False))
        everything = [name for _d, _s, names in os.walk(self.folder) for name in names]
        self.assertFalse([n for n in everything if "escape" in n or n.endswith(".sh")])


if __name__ == "__main__":
    unittest.main()
