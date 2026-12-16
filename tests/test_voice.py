import io
import os
import tempfile
import unittest
import zipfile

from tuxkeys import voice


class VoiceTest(unittest.TestCase):
    def test_signs_and_capitals(self):
        self.assertEqual(voice.write_down("olá vírgula tudo bem ponto de interrogação sim ponto final", "pt", True), ("Olá, tudo bem? Sim.", True))
        self.assertEqual(voice.write_down("o ponto de ônibus", "pt", False), ("o ponto de ônibus", False))
        self.assertEqual(voice.write_down("first new line second", "en_GB", True), ("First\nSecond", False))
        self.assertEqual(voice.write_down("", "pt", True), ("", True))
        self.assertEqual(voice.write_down("привет мир", "ru", True), ("Привет мир", False))

    def test_every_language_has_its_sum(self):
        for name, size, wanted in voice.LANGUAGES.values():
            self.assertTrue(name.startswith("vosk-model-small-") and size > 2e7 and len(wanted) == 32)
        for address, size, wanted in voice.ENGINES.values():
            self.assertTrue(address.startswith("https://files.pythonhosted.org/") and len(wanted) == 64)

    def test_archives_stay_in_their_folder(self):
        content = io.BytesIO()
        with zipfile.ZipFile(content, "w") as archive:
            for name in ("model/am/final.mdl", "model/../../evil", "/etc/evil", "model/conf/mfcc.conf"):
                archive.writestr(name, "x")
        with tempfile.TemporaryDirectory() as folder:
            before, voice.HOME = voice.HOME, os.path.join(folder, "a", "voice")
            try:
                voice.unpack_model(content.getvalue(), "pt")
                found = sorted(os.path.relpath(os.path.join(root, name), folder) for root, _d, names in os.walk(folder) for name in names)
            finally:
                voice.HOME = before
        self.assertEqual([f for f in found if not f.startswith("a/voice/pt/")], [])
        self.assertIn("a/voice/pt/am/final.mdl", found)


if __name__ == "__main__":
    unittest.main()
