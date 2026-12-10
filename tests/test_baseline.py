from vibe_review.baseline import Transfer, fit, holdout, profile
from vibe_review.diagnostics.recording import REGIME, example
from vibe_review.sensing import Recording
from tests.support import LocalDesk


class TestBaseline(LocalDesk):
    def test_calibration_recovers_gain_and_reference(self):
        model, receipt = fit("trial", Recording.read(example()).select())
        self.assertEqual(model.slope, 0.5)
        self.assertEqual(model.estimate(10), 7)
        self.assertEqual(model.estimate(20), 12)
        self.assertEqual(receipt["training_power"], 0)

    def test_calibration_rejects_constant_stimulus(self):
        constant = [row | {"command": 10} for row in example()]
        with self.assertRaisesRegex(ValueError, "insufficient spread"):
            fit("trial", Recording.read(constant).select())
        entries = self.call("/models/receipt", version="reference")
        self.assertIsNone(entries["calibration"])

    def test_holdout_is_chronological_and_does_not_write_model(self):
        rows = example()
        rows.append(rows[-2] | {"key": "held", "tick": 3, "observed": 20})
        result = holdout("temporary", Recording.read(rows), 3)
        self.assertEqual(result["calibration"]["used"], 2)
        self.assertEqual(result["model"]["slope"], 0.5)
        self.assertEqual(result["validation"]["versions"][0]["metrics"]["mean"], 8)
        with self.assertRaises(KeyError):
            self.call("/models/receipt", version="temporary")

    def test_install_resolves_historical_version(self):
        self.call("/regimes/register", **(REGIME | {"epoch": 5}))
        self.call("/models/save", version="replacement", slope=0.7)
        self.call("/models/install", fixture="bench-4", epoch=5, version="replacement")
        original = self.review()
        newest = self.call("/review/run", fixture="bench-4", epoch=5, pulses=[r | {"epoch": 5} for r in example()])
        self.assertEqual(original["report"]["model"], "reference")
        self.assertEqual(newest["report"]["model"], "replacement")
        self.assertEqual(original["report"]["metrics"]["mean"], 2)

    def test_profile_marks_floor_and_repeat_commands(self):
        model = Transfer.read(dict(version="trial", slope=0.5, intercept=-1, floor=1))
        points = profile(model, [0, 0, 6])["points"]
        self.assertEqual([item["on_floor"] for item in points], [True, True, False])
        self.assertEqual([item["gain"] for item in points], [None, None, 1/6])
