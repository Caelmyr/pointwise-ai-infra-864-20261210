from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys

from vibe_review.desk import Desk
from vibe_review.diagnostics.recording import demo, example
from tests.support import LocalDesk


class TestWorkflow(LocalDesk):
    def test_recipe_from_cli_runs_same_persistent_review_workflow(self):
        root = Path(__file__).resolve().parents[1]
        args = [sys.executable, '-m', 'vibe_review', '--db', str(self.path), 'review-csv', 'bench-4', '3',
                'sample_data/burst-cycle.csv']
        completed = subprocess.run(args, cwd=root, env=dict(os.environ, PYTHONPATH='src'), capture_output=True,
                                   check=True, text=True)
        report = json.loads(completed.stdout)
        self.assertEqual(report["report"]["metrics"]["mean"], 2)
        self.assertEqual(self.call("/review/get", id=report["id"])["status"], "review")
        issue = self.call("/work/open", id="follow", kind="sweep", shift="next", operator="rae", assessment=report["id"])
        self.assertEqual(issue["parent"], report["id"])
        self.assertIsNone(issue["result"])

    def test_demo_uses_review_then_actual_disposition(self):
        with closing(Desk(":memory:")) as desk:
            result = demo(desk)
        self.assertEqual(result["review"]["report"]["status"], "review")
        self.assertEqual(result["received"]["result"]["rms"], 0.2)
        self.assertEqual(result["disposition"][0]["status"], "cleared")

    def test_review_accepts_clear_control_but_work_queue_refuses_it(self):
        samples = [row | {"observed": row["command"] * 0.5} if row["channel"] == "sample" else row
                   for row in example()]
        report = self.review(samples)
        self.assertEqual(report["report"]["status"], "clear")
        self.assertEqual(report["report"]["metrics"]["rms"], 0)
        self.assertFalse(self.call("/work/shift", shift="none")["jobs"])

    def test_export_contains_exact_real_readings_and_source_scope(self):
        import csv
        from io import StringIO
        events = example()
        events[0]["key"] = "=literal"
        events[2]["quality"] = 0
        report = self.review(events)
        output = self.call("/review/csv", id=report["id"])
        items = list(csv.DictReader(StringIO(output["csv"])))
        self.assertEqual(output["count"], 1)
        self.assertEqual(items[0]["key"], "'=literal")
        self.assertEqual(items[0]["model"], "reference")
        self.assertEqual(items[0]["epoch"], "3")
        self.assertEqual(float(items[0]["residual"]), 2)
        complete = self.call("/review/csv", id=report["id"], include_masked=True)
        self.assertEqual(complete["count"], 2)

    def test_shape_report_retains_requested_probability_order_and_effective_mass(self):
        events = example()
        events[0]["observed"] = 3
        events[0]["quality"] = 0.25
        events[2]["observed"] = 15
        report = self.review(events)
        output = self.call("/review/quantiles", id=report["id"], probabilities=[1, 0, 0.2, 0.5], cutoffs=[0, 2, 5])
        self.assertEqual(output["summary"]["mass"], 1.25)
        self.assertEqual([row["residual"] for row in output["summary"]["quantiles"]], [5, -2, -2, 5])
        self.assertEqual([row["fraction"] for row in output["tails"]], [1, 0.8, 0])

    def test_empty_slice_exports_schema_and_no_masked_data(self):
        report = self.review()
        empty = self.call("/review/csv", id=report["id"], start=5, stop=5)
        self.assertEqual(empty["count"], 0)
        self.assertIn("fixture,epoch,specimen", empty["csv"])
        metrics = self.call("/review/quantiles", id=report["id"], start=5, stop=5, cutoffs=[1])
        self.assertEqual(metrics["summary"]["count"], 0)
        self.assertIsNone(metrics["tails"][0]["fraction"])

    def test_archive_refuses_mixed_mountings_without_writing_a_row(self):
        events = example()
        events[-1]["epoch"] = 12
        with self.assertRaisesRegex(ValueError, "single bench mounting"):
            self.call("/recording/save", id="mixed", pulses=events)
        with self.assertRaises(KeyError):
            self.call("/recording/get", id="mixed")
        self.assertEqual(self.call("/recording/list", fixture="bench-4"), [])

    def test_review_version_listing_preserves_approved_threshold_context(self):
        baseline = self.review()
        measured = baseline["report"]
        recalled = self.call("/review/get", id=baseline["id"])
        self.assertEqual(recalled["regime"], measured["regime"])
        self.assertEqual(recalled["model"], measured["model"])
        self.assertEqual(recalled["metrics"]["mean"], measured["metrics"]["mean"])
