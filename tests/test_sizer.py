import unittest

from tuxkeys.sizer import LEAST, MOST, height_after


class HeightTest(unittest.TestCase):
    def test_the_edge_follows_the_finger(self):
        self.assertEqual(height_after(40, 400, 100), 30)     # 100 pixels down: 300 pixels are left
        self.assertEqual(height_after(40, 400, -100), 50)

    def test_at_the_top_it_is_the_other_way_around(self):
        self.assertEqual(height_after(40, 400, 100, upside_down=True), 50)

    def test_never_too_small_nor_too_large(self):
        self.assertEqual(height_after(40, 400, 5000), LEAST)
        self.assertEqual(height_after(40, 400, -5000), MOST)


if __name__ == "__main__":
    unittest.main()
