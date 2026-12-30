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

    def test_arrows_and_the_key_that_hides(self):
        def spans(row):
            x, found = 0, {}
            for key in row:
                found[key.name] = (x, x + key.weight)
                x += key.weight
            return found
        for standard in ("ansi", "iso", "abnt2", "jis", "ks"):
            above, below = map(spans, geometry.rows(standard)[-2:])
            self.assertEqual(above["UP"], below["DOWN"], standard)
            self.assertEqual((below["LEFT"][1], below["RIGHT"][0]), below["DOWN"])
            self.assertEqual((below["RIGHT"][0], below["@hide"][1]), above["PAGEDOWN"])
            self.assertEqual(below["RIGHT"][1], below["@hide"][0])
            left, right = (above[name][1] - above[name][0] for name in ("LEFTSHIFT", "RIGHTSHIFT"))
            self.assertTrue(left == right or standard == "jis", standard)

    def test_every_keyboard_can_be_hidden(self):
        standard = geometry.standard_for("br")
        for rows in (geometry.rows(standard, True), geometry.rows(standard, False), geometry.small_rows(standard), geometry.game_rows(),
                     geometry.phone_rows(str.isalpha), geometry.phone_rows(str.isalpha, symbols=True)):
            self.assertIn("@hide", [key.name for row in rows for key in row])

    def test_small_keyboards_lose_no_letter(self):
        for layout in ("us", "br", "ru", "ara", "th", "in"):
            marks = xkb.labels(layout)

            def is_letter(name):
                return any(label.text[:1].isalpha() for label in marks.get(KEYS[name], ())[:2])
            for symbols in (False, True):
                rows = geometry.phone_rows(is_letter, symbols)
                widest = max(sum(k.weight for k in row) for row in rows)
                for row in rows:
                    left, right = geometry.halves(row, widest)
                    self.assertAlmostEqual(sum(k.weight for k in left + right), sum(k.weight for k in row))
            shown = {k.name for row in geometry.phone_rows(is_letter) for k in row}
            for name in geometry.TOP + geometry.MIDDLE + geometry.LOW:
                self.assertTrue(name in shown or not is_letter(name), (layout, name))
        for row in geometry.game_rows():
            self.assertEqual([sum(k.weight for k in half) for half in geometry.halves(row, 1200)], [600, 600])
        for standard in ("ansi", "iso", "abnt2", "jis", "ks"):
            for row in geometry.small_rows(standard):
                self.assertAlmostEqual(sum(k.weight for k in row), 1430)
                self.assertTrue(all(k.weight > 60 for k in row), (standard, row))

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
