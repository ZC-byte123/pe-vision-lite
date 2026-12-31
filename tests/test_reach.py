import unittest

from reach import measure
from reach.fixture import fixture


class Ruler(unittest.TestCase):
    def test_known_positions(self):
        for cm in (-15, -10, 0, 5, 10, 14.5, 20, 25, 30, 35):
            with self.subTest(cm=cm):
                score, board = measure(fixture(cm))
                self.assertAlmostEqual(score, cm, delta=.2)
                self.assertEqual(board.shape[:2], (400, 960))

    def test_offset_and_span(self):
        score, _ = measure(fixture(10), span=40, zero=5)
        self.assertAlmostEqual(score, 15, delta=.2)
        with self.assertRaises(ValueError):
            measure(fixture(10), span=40, zero=41)

    def test_missing_marker(self):
        with self.assertRaisesRegex(ValueError, "标记"):
            measure(fixture(10, missing=2))

    def test_ambiguous_slider(self):
        for board in (fixture(None), fixture(4, extra=True)):
            with self.assertRaisesRegex(ValueError, "滑块"):
                measure(board)
