import random
import unittest

from vibe_review.diagnostics.performance import bench, bench_curve, fault_replay, polarity, responses, translation
from vibe_review.diagnostics.recording import simulated


class TestDiagnostics(unittest.TestCase):
    def test_simulated_rows_reproduce_without_global_random_side_effects(self):
        state = random.getstate()
        first = list(simulated(13, 39))
        self.assertEqual(first, list(simulated(13, 39)))
        self.assertNotEqual(first, list(simulated(13, 49)))
        self.assertEqual(len(first), 26)
        self.assertEqual(random.getstate(), state)

    def test_translation_of_samples_and_baseline_does_not_change_residual(self):
        result = translation(23, 123, 0.25, 1e6)
        self.assertEqual(result["status_before"], result["status_after"])
        self.assertEqual(result["before"], result["after"])

    def test_fault_replay_uses_variable_chunks_and_nonzero_anchor(self):
        result = fault_replay(17, 9, 5)
        self.assertTrue(result["matched"])
        self.assertEqual(len(result["changes"]), 5)
        self.assertGreater(len({row["chunk"] for row in result["changes"]}), 1)
        self.assertLess(result["max_error"], 1e-6)

    def test_polarity_produces_signed_location_and_actions(self):
        results = polarity(20, 96, [-2, 0, 2])
        self.assertEqual([row["status"] for row in results], ["review", "clear", "review"])
        self.assertLess(results[0]["observed"], -1)
        self.assertGreater(results[2]["observed"], 1)

    def test_bench_measures_real_latency_memory_and_rows(self):
        result = bench(5, 9, 2)
        self.assertEqual(result["rows"], 10)
        self.assertGreater(result["p95_ms"], 0)
        self.assertGreater(result["peak_bytes"], 0)
        self.assertGreater(result["rows_per_second"], 0)
        series = bench_curve(3, 19, 1, 2)
        self.assertEqual([row["rows"] for row in series], [6, 12])
        self.assertGreater(series[1]["p95_ns_per_row"], 0)

    def test_noise_changes_spread_without_altering_active_count(self):
        result = responses(59, 19, [0, 3])
        self.assertEqual(result[0]["metrics"]["count"], result[1]["metrics"]["count"])
        self.assertGreater(result[1]["metrics"]["spread"], result[0]["metrics"]["spread"])
        self.assertEqual(result[0]["realized_offset"], 0)
