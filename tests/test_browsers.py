import os
import tempfile
import unittest

from tuxkeys.browsers import MARK, OPTION, set_option, with_option

CHROME = "[Desktop Entry]\nName=Chrome\nExec=/usr/bin/google-chrome-stable %U\n\n[Desktop Action new]\nExec=/usr/bin/google-chrome-stable\n"


class BrowsersTest(unittest.TestCase):
    def test_launcher(self):
        text = with_option(CHROME)
        self.assertIn(f"Exec=/usr/bin/google-chrome-stable {OPTION} %U\n", text)
        self.assertTrue(text.endswith(f"Exec=/usr/bin/google-chrome-stable {OPTION}\n"))
        self.assertIn(MARK, text)
        self.assertEqual(with_option("Exec=env A=1 B=2 chromium --x %U"), f"Exec=env A=1 B=2 chromium {OPTION} --x %U")

    def test_on_and_off_leaves_nothing_behind(self):
        with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as system:
            os.makedirs(system + "/applications")
            for name, text in (("google-chrome", CHROME), ("brave-browser", CHROME)):
                with open(f"{system}/applications/{name}.desktop", "w", encoding="utf-8") as file:
                    file.write(text)
            os.makedirs(home + "/.var/app/com.google.Chrome/config")
            os.makedirs(home + "/.local/share/flatpak/app/com.google.Chrome")
            os.makedirs(home + "/.var/app/com.microsoft.Edge/config")
            os.makedirs(home + "/.local/share/flatpak/app/com.microsoft.Edge")
            os.makedirs(home + "/.var/app/org.chromium.Chromium")  # a folder, but no browser
            os.makedirs(home + "/.local/share/applications")
            edge, hand = home + "/.var/app/com.microsoft.Edge/config/edge-flags.conf", home + "/.local/share/applications/brave-browser.desktop"
            for path, text in ((edge, "--my-own\n"), (hand, "mine")):
                with open(path, "w", encoding="utf-8") as file:
                    file.write(text)

            def tree():
                found = {}
                for folder, _folders, files in os.walk(home):
                    for name in files:
                        with open(os.path.join(folder, name), encoding="utf-8") as file:
                            found[os.path.relpath(os.path.join(folder, name), home)] = file.read()
                return found
            before = tree()
            self.assertEqual(set_option(True, home, [system]), 4)
            set_option(True, home, [system])
            after = tree()
            self.assertEqual(after[".var/app/com.google.Chrome/config/chrome-flags.conf"], OPTION + "\n")
            self.assertEqual(after[".var/app/com.microsoft.Edge/config/edge-flags.conf"], "--my-own\n" + OPTION + "\n")
            self.assertIn(OPTION, after[".local/share/applications/google-chrome.desktop"])
            self.assertEqual(after[".local/share/applications/brave-browser.desktop"], "mine")
            set_option(False, home, [system])
            self.assertEqual(tree(), before)


if __name__ == "__main__":
    unittest.main()
