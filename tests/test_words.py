import time
import unittest

from tuxkeys import words


class WordsTest(unittest.TestCase):
    def ask(self, typed, *languages, mine=()):
        return words.Suggester({"dictionaries": list(languages), "my_words": list(mine)}).suggest(typed, ("us", ""))

    def test_completes(self):
        self.assertIn("brasileiro", self.ask("brasil", "pt_BR"))
        self.assertIn("keyboard", self.ask("keyb", "en"))

    def test_gives_the_accents_back(self):
        self.assertEqual(self.ask("voce", "pt_BR")[0], "você")
        self.assertEqual(self.ask("tambem", "pt_BR")[0], "também")

    def test_mends_a_slip(self):
        self.assertIn("because", self.ask("becuase", "en"))

    def test_keeps_the_case(self):
        self.assertEqual(self.ask("Voce", "pt_BR")[0], "Você")
        self.assertEqual(self.ask("VOCE", "pt_BR")[0], "VOCÊ")
        self.assertIn("Häuser", self.ask("häus", "de"))

    def test_my_words_come_first(self):
        self.assertEqual(self.ask("tuxk", "en", mine=["TuxKeys"])[0], "TuxKeys")

    def test_every_language_is_readable_and_fast(self):
        self.assertGreater(len(words.available()), 40)
        for name in words.available():
            entries, _best, _all = words._load(name)
            self.assertGreater(len(entries), 5000, name)
            suggester, typed = words.Suggester({"dictionaries": [name], "my_words": []}), entries[len(entries) // 2][0][:4]
            start = time.perf_counter()
            suggester.suggest(typed, ("us", ""))
            self.assertLess(time.perf_counter() - start, .25, name)


if __name__ == "__main__":
    unittest.main()
