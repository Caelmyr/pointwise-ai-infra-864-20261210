from vibe_review.diagnostics.recording import REGIME, example
from vibe_review.regimes import compare_programs, phase_check, stage_windows, verify_program
from vibe_review.sensing import Recording
from tests.support import LocalDesk


class TestRegimes(LocalDesk):
    def test_regime_is_immutable_and_compatible_repeat_succeeds(self):
        self.assertEqual(self.call("/regimes/register", **REGIME)["epoch"], 3)
        change = REGIME | {"mounting": "tilted"}
        with self.assertRaisesRegex(ValueError, "already registered"):
            self.call("/regimes/register", **change)
        history = self.call("/regimes/history", fixture=REGIME["fixture"])
        self.assertEqual(history["regimes"][0]["mounting"], "standard")

    def test_history_distinguishes_gap_from_material_change(self):
        self.call("/regimes/register", **(REGIME | {"epoch": 6, "specimen": "pad-c"}))
        facts = self.call("/regimes/history", fixture="bench-4", pulses=example())
        self.assertEqual(facts["changes"]["bench-4"][1]["missed"], 2)
        self.assertTrue(facts["changes"]["bench-4"][1]["remounted"])
        self.assertEqual([scope["observations"] for scope in facts["coverage"]], [4, 0])

    def test_drive_program_keeps_separate_channel_counts(self):
        rows = example()
        rows[-1]["quality"] = 0
        found = verify_program([10, 20], Recording.read(rows).select())
        self.assertEqual(found["sample_missing"], {})
        self.assertEqual(found["drive_missing"], {20: 1})
        self.assertEqual(found["additional"], {})

    def test_fixed_program_checks_order_despite_equal_summary(self):
        substituted = compare_programs([10, 20], [20, 10])
        self.assertTrue(substituted["same_histogram"])
        self.assertEqual(len(substituted["substituted"]), 2)
        report = phase_check(Recording.read(example()).select(), [20, 10])
        self.assertFalse(report["passed"])
        self.assertEqual(report["difference"], dict(index=0, planned=20, observed=10))

    def test_gaps_reset_consecutive_gate(self):
        windows = [dict(start=0, stop=5, sufficient=True), dict(start=5, stop=10, sufficient=True),
                   dict(start=15, stop=20, sufficient=True), dict(start=20, stop=25, sufficient=False)]
        found = stage_windows(windows, 2)
        self.assertEqual([row["consecutive"] for row in found], [1, 2, 1, 0])
        self.assertEqual([row["continuous"] for row in found], [False, True, False, False])
