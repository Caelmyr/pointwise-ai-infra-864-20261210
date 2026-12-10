"""Drive-aware contrast: pairing, identity conflicts and dual residuals."""

from contextlib import closing

from vibe_review.desk import Desk
from vibe_review.diagnostics.recording import example
from vibe_review.reports import contrast
from vibe_review.sensing import Recording, pair_pulses
from tests.support import LocalDesk


def swap_drive_keys(rows):
    drives = [row for row in rows if row["channel"] == "drive"]
    mapping = {row["key"]: other["key"] for row, other in zip(drives, reversed(drives))}
    return [(row | {"key": mapping[row["key"]]}) if row["channel"] == "drive" else row for row in rows]


class TestPairing(LocalDesk):
    def test_matched_pair_keeps_both_channel_values_and_clock_skew(self):
        recording = Recording.read(example())
        result = pair_pulses(recording.select(), "bench-4", 3, "pad-4")
        self.assertEqual(len(result["pairs"]), 2)
        first = result["pairs"][0]
        self.assertEqual((first["sample_observed"], first["drive_observed"]), (7, 14))
        self.assertEqual(first["clock_skew"], 0)

    def test_clock_one_tick_apart_still_pairs_but_two_ticks_conflicts(self):
        # Only one pulse identity is present, so the skew rule is exercised
        # without any competing drive reference nearby.
        rows = [dict(row) for row in example() if row["key"] == "p1"]
        rows[1]["tick"] = 2  # the only drive reference moves one tick later than its sample
        one_tick = pair_pulses(Recording.read(rows).select(), "bench-4", 3, "pad-4")
        self.assertEqual(one_tick["pairs"][0]["clock_skew"], 1)
        rows[1]["tick"] = 3
        two_ticks = pair_pulses(Recording.read(rows).select(), "bench-4", 3, "pad-4")
        self.assertEqual(two_ticks["conflicts"][0]["reason"], "clock-skew")
        self.assertFalse(two_ticks["pairs"])

    def test_swapping_drive_identities_removes_every_pair(self):
        crossed = swap_drive_keys(example())
        result = pair_pulses(Recording.read(crossed).select(), "bench-4", 3, "pad-4")
        self.assertEqual(len(result["pairs"]), 0)
        self.assertEqual({item["reason"] for item in result["conflicts"]}, {"identity-mismatch"})

    def test_replayed_evidence_is_counted_once(self):
        rows = example()
        rows.append(example()[0].copy())  # identical resubmission of the p1 sample
        recording = Recording.read(rows)
        self.assertEqual(recording.replayed, 1)
        result = pair_pulses(recording.select(), "bench-4", 3, "pad-4")
        self.assertEqual(len(result["pairs"]), 2)

    def test_zero_weight_and_foreign_epoch_are_reported_not_silently_dropped(self):
        rows = [row for row in example() if row["key"] == "p1"]
        rows[0]["quality"] = 0       # the sample cannot act as measured evidence
        rows[1]["epoch"] = 9         # drive reference now belongs to another mounting
        result = pair_pulses(Recording.read(rows).select(), "bench-4", 3, "pad-4")
        self.assertTrue(any(item["reason"] == "zero-weight" for item in result["coverage"]["masked"]))
        ownership = result["coverage"]["ownership"]
        self.assertEqual(ownership[0]["reason"], "ownership")
        self.assertEqual(ownership[0]["scope"]["epoch"], 9)
        self.assertFalse(result["pairs"])


class TestContrast(LocalDesk):
    def contrast(self, rows):
        with closing(Desk(self.path)) as desk:
            regime = desk.regimes.get("bench-4", 3)
            model = desk.models.get("reference")
        return contrast(regime, model, Recording.read(rows))

    def test_actual_drive_14_24_supports_old_specimen_relation(self):
        report = self.contrast(example())
        self.assertEqual(report["conclusion"], "drive-shift")
        self.assertTrue(report["supports_old_relation"])
        self.assertTrue(report["releaseable"])
        self.assertEqual([row["drive_residual"] for row in report["pairs"]], [0, 0])
        self.assertEqual([row["command_residual"] for row in report["pairs"]], [2, 2])

    def test_swapped_drive_identities_block_release_and_shrink_evidence_range(self):
        report = self.contrast(swap_drive_keys(example()))
        self.assertEqual(report["conclusion"], "inconclusive")
        self.assertFalse(report["releaseable"])
        self.assertIn("conflicting-pairing", report["evidence_gaps"])
        self.assertIn("partial-amplitude-coverage", report["evidence_gaps"])

    def test_drive_10_20_makes_the_specimen_itself_out_of_tolerance(self):
        nominal = [row | {"observed": row["command"]} if row["channel"] == "drive" else row
                   for row in example()]
        report = self.contrast(nominal)
        self.assertEqual(report["conclusion"], "specimen-deviation")
        self.assertFalse(report["releaseable"])
        self.assertEqual(report["outside_drive_residual"], ["p1", "p2"])

    def test_partial_amplitude_coverage_cannot_release(self):
        rows = [row for row in example() if row["key"] == "p1"]
        report = self.contrast(rows)
        self.assertFalse(report["releaseable"])
        self.assertIn("partial-amplitude-coverage", report["evidence_gaps"])

    def test_legacy_zero_residual_and_low_weight_behaviour_is_preserved(self):
        # Specimen at model value (0.5x) and drive exactly at the commanded
        # amplitude, so both residual families are zero on a clean mounting.
        clear_rows = []
        for row in example():
            if row["channel"] == "sample":
                clear_rows.append(row | {"observed": row["command"] * 0.5})
            else:
                clear_rows.append(row | {"observed": row["command"]})
        report = self.contrast(clear_rows)
        self.assertEqual(report["conclusion"], "within-tolerance")
        weighted = self.review(clear_rows)["report"]
        self.assertEqual(weighted["metrics"]["rms"], 0)
        masked = self.review([row | {"quality": 0} for row in example()])["report"]
        self.assertIsNone(masked["metrics"]["mean"])
        self.assertEqual(masked["status"], "insufficient")
