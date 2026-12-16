import unittest

from tuxkeys import geometry, xkb
from tuxkeys.keycodes import KEYS


class LayoutTest(unittest.TestCase):
    def test_rows_are_full_and_every_key_is_real(self):
        for standard in ("ansi", "iso", "abnt2", "jis", "ks"):
            for row in geometry.rows(standard) + geometry.rows(standard, functions=False):
                self.assertEqual(sum(k.weight for k in row), 1600, standard)
                for key in row:
                    self.assertGreaterEqual(key.weight, 50)
                    self.assertTrue(key.kind == "action" or key.name in KEYS, key.name)

    def test_known_legends(self):
        for layout, key, level, text in (("br", "SEMICOLON", 0, "ç"), ("de", "Y", 0, "z"), ("fr", "Q", 0, "a"), ("ru", "A", 0, "ф"), ("gr", "A", 0, "α"), ("us", "1", 1, "!")):
            self.assertEqual(xkb.labels(layout)[KEYS[key]][level].text, text, layout)

    def test_every_layout_of_this_system_compiles(self):
        catalog = list(xkb.catalog())
        self.assertGreater(len(catalog), 300)
        for entry in catalog:
            self.assertTrue(xkb.labels(entry[0], entry[1]), entry)


if __name__ == "__main__":
    unittest.main()
