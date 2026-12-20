import io
import os
import tarfile
import tempfile
import unittest

from tuxkeys import update
from tuxkeys.fetch import Damaged

SUMS = "\n".join(letter * 64 + "  " + name for letter, name in (("a", "tuxkeys-0.10.0-1.noarch.rpm"), ("b", "tuxkeys-0.10.0.tar.gz"), ("c", "tuxkeys_0.10.0_all.deb"), ("d", "../tuxkeys_9.0_all.deb")))


class UpdateTest(unittest.TestCase):
    def test_reads_the_release(self):
        self.assertEqual(update.newest(SUMS, "rpm"), ("0.10.0", "tuxkeys-0.10.0-1.noarch.rpm", "a" * 64))
        self.assertEqual(update.newest(SUMS, "home")[1], "tuxkeys-0.10.0.tar.gz")
        self.assertEqual(update.newest(SUMS, "deb")[0], "0.10.0")
        self.assertIsNone(update.newest("<html>not found</html>", "deb"))

    def test_ten_comes_after_nine(self):
        self.assertGreater(update.numbers("0.10.0"), update.numbers("0.9.2"))

    def test_a_checkout_is_left_alone(self):
        self.assertIsNone(update.kind_of("/nowhere/tuxkeys"))

    def test_home_copy(self):
        def archive(*names):
            data = io.BytesIO()
            with tarfile.open(fileobj=data, mode="w:gz") as tar:
                for name in names:
                    info = tarfile.TarInfo(name)
                    info.size = 3
                    tar.addfile(info, io.BytesIO(b"new"))
            return data.getvalue()
        with tempfile.TemporaryDirectory() as home:
            folder = os.path.join(home, "tuxkeys")
            os.mkdir(folder)
            with open(os.path.join(folder, "app.py"), "w", encoding="utf-8") as file:
                file.write("old")
            with self.assertRaises(Damaged):
                update.replace_home(archive("tuxkeys-2/README.md", "tuxkeys-2/tuxkeys/../../evil"), folder)
            with open(os.path.join(folder, "app.py"), encoding="utf-8") as file:
                self.assertEqual(file.read(), "old")
            update.replace_home(archive("tuxkeys-2/tuxkeys/app.py", "tuxkeys-2/tuxkeys/i18n/en.json", "tuxkeys-2/Makefile"), folder)
            self.assertEqual(sorted(os.listdir(folder)), ["app.py", "i18n"])
            self.assertEqual(os.listdir(home), ["tuxkeys"])

    def test_root_takes_only_a_newer_version_number(self):
        for wrong in ("", "0.0.1", "9; reboot", "../9.0", "9", update.__version__):
            self.assertEqual(update.install(wrong), 2)


class ProgressTest(unittest.TestCase):
    def test_tells_each_hundredth_once(self):
        told = []
        tell, sized = update.share(told.append)
        sized(1000)
        for _piece in range(100):
            tell(10)
        self.assertEqual(told, [n / 100 for n in range(1, 101)])

    def test_silent_without_the_size(self):
        told = []
        tell, _sized = update.share(told.append)
        tell(10)
        self.assertEqual(told, [])


class WaitingTest(unittest.TestCase):
    """The new version waits for the screen to be free."""

    def setUp(self):
        class Saved(dict):
            def change(self, **values):
                self.update(values)
        self.free, self.log = False, []
        self.updater = update.Updater(Saved(updates=True, update_checked=0), lambda: self.free, lambda v: self.log.append(("notify", v)), lambda: self.log.append("restart"))
        self.updater.install = lambda: self.log.append("install")
        self.timeout, update.GLib.timeout_add_seconds = update.GLib.timeout_add_seconds, lambda *_a: 0

    def tearDown(self):
        update.GLib.timeout_add_seconds = self.timeout

    def test_waits_for_quiet(self):
        self.updater._found(False, "ready", "9.0", b"new")
        for _second in range(20):
            self.assertTrue(self.updater._wait())
        self.free = True
        for _check in range(update.QUIET - 1):
            self.assertTrue(self.updater._wait())
        self.free = False  # opened again just before
        self.assertTrue(self.updater._wait())
        self.assertEqual(self.log, [])
        self.free = True
        while self.updater._wait():
            pass
        self.assertEqual(self.log, ["install"])

    def test_switched_off_while_waiting(self):
        self.updater._found(False, "ready", "9.0", b"new")
        self.updater.config["updates"], self.free = False, True
        self.assertFalse(self.updater._wait())
        self.assertEqual(self.log, [])

    def test_package_asks_once(self):
        self.updater._found(False, "ready", "9.0", None)
        self.assertEqual(self.log, [("notify", "9.0")])
        self.assertGreater(self.updater.config["update_checked"], 0)

    def test_no_internet_tries_again_in_an_hour(self):
        self.updater._found(False, "failed", None, None)
        left = self.updater.config["update_checked"] + update.EVERY - update.time.time()
        self.assertTrue(3500 < left <= 3600)


if __name__ == "__main__":
    unittest.main()


class TestBuilds(__import__("unittest").TestCase):
    def test_the_newest_release_of_all_with_sums(self):
        import json
        from tuxkeys.update import newest_tag
        listing = json.dumps([{"tag_name": "v0.1.93", "draft": False, "prerelease": True, "assets": [{"name": "SHA256SUMS"}]},
                              {"tag_name": "v0.2.0", "draft": True, "assets": [{"name": "SHA256SUMS"}]},
                              {"tag_name": "v0.1.95", "draft": False, "assets": []},
                              {"tag_name": "v0.1.1", "draft": False, "prerelease": False, "assets": [{"name": "SHA256SUMS"}]}])
        self.assertEqual(newest_tag(listing), "0.1.93")
        self.assertIsNone(newest_tag("[]"))
