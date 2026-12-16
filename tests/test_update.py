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


if __name__ == "__main__":
    unittest.main()
