from math import sqrt
import unittest

from vibe_review.envelopes import Moments, bands, consecutive, relative_noise, scan, variation


class TestEnvelopes(unittest.TestCase):
    def test_constant_at_large_offset_has_exact_zero_spread(self):
        result = scan([(1e8, 1), (1e8, 0.5), (1e8, 0.125)])
        self.assertEqual(result["mean"], 1e8)
        self.assertEqual(result["rms"], 1e8)
        self.assertEqual(result["spread"], 0)
        self.assertGreater(result["effective"], 1)

    def test_merge_and_translate_preserve_spread(self):
        parts = [Moments(), Moments()]
        for value in (1, 2):
            parts[0].add(value + 1e7, 1)
        for value in (3, 4):
            parts[1].add(value + 1e7, 1)
        parts[0].merge(parts[1])
        estimate = parts[0].wire()
        self.assertEqual(estimate["mean"], 1e7 + 2.5)
        self.assertEqual(estimate["spread"], sqrt(1.25))
        self.assertEqual(estimate["range"], [1e7+1, 1e7+4])

    def test_tiny_weights_have_effective_count_despite_squared_underflow(self):
        result = scan([(1, 1e-300), (3, 1e-300), (99, 0)])
        self.assertEqual(result["effective"], 2)
        self.assertEqual(result["mean"], 2)
        self.assertEqual(result["spread"], 1)
        self.assertEqual(result["count"], 2)

    def test_time_and_level_boundaries_are_half_open(self):
        points = [(0, 1, 1), (9, 1, 1), (10, 3, 1), (20, 5, 1)]
        windows = variation(points, 10, 2)
        self.assertEqual([row["metrics"]["count"] for row in windows], [2, 1, 1])
        self.assertFalse(windows[1]["sufficient"])
        grouped = bands(points, [10, 20])
        self.assertEqual([row["metrics"]["mean"] for row in grouped], [1, 3, 5])

    def test_excursions_split_at_sign_change_and_in_bounds(self):
        rows = [(1, 2), (2, 2.5), (3, -2.5), (4, -2), (5, 0), (6, -4)]
        excursions = consecutive(rows, 1, 2)
        self.assertEqual([row["start"] for row in excursions], [1, 3])
        self.assertEqual([row["sign"] for row in excursions], [1, -1])
        self.assertEqual([row["peak"] for row in excursions], [2.5, 2.5])

    def test_noise_rate_skips_duplicate_clock_and_long_discontinuity(self):
        report = relative_noise([(1, 1, 1), (2, 3, 1), (2, 4, 1), (3, 0, 0), (7, 7, 1)], 2)
        self.assertEqual(report["summary"]["count"], 1)
        self.assertEqual(report["summary"]["mean"], 2)
        self.assertEqual(report["discontinuities"], [[2, 2], [2, 7]])
        self.assertEqual(report["skipped"], 1)
