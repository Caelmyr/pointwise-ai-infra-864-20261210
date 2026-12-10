from vibe_review.diagnostics.recording import example
from tests.support import LocalDesk


class TestReports(LocalDesk):
    def test_review_preserves_scope_and_weighted_residual(self):
        events = example()
        events.extend([r | {"epoch": 4, "observed": 100} for r in example()])
        answer = self.review(events)
        report = answer["report"]
        self.assertEqual(report["status"], "review")
        self.assertEqual(report["outside"], 4)
        self.assertEqual(report["metrics"]["mean"], 2)
        self.assertEqual(report["metrics"]["count"], 2)
        self.assertEqual(self.call("/review/get", id=answer["id"])["model"], "reference")

    def test_empty_scope_returns_insufficient_instead_of_clear(self):
        answer = self.review([row | {"quality": 0} for row in example()])
        self.assertEqual(answer["report"]["status"], "insufficient")
        self.assertIsNone(answer["report"]["metrics"]["mean"])
        self.assertEqual(answer["report"]["windows"], [])
        self.assertEqual(answer["report"]["excursions"], [])

    def test_compare_calls_out_key_even_when_sign_cancels(self):
        earlier = self.review()
        later = example()
        later[0]["observed"] = 4
        later[2]["observed"] = 15
        newer = self.review(later)
        report = self.call("/review/compare", before=earlier["id"], after=newer["id"])
        self.assertEqual(report["delta"]["mean"], 0)
        self.assertEqual([row["key"] for row in report["changed"]], ["p1", "p2"])
        self.assertTrue(report["same_epoch"])
        self.assertEqual(report["delta"]["spread"], 3)

    def test_paged_assessments_only_show_requested_status(self):
        first = self.review()
        self.review([row | {"quality": 0} for row in example()])
        report = self.call("/review/list", fixture="bench-4", epoch=3, status="review", limit=1)
        self.assertEqual(report[0]["id"], first["id"])
        page = self.call("/review/list", fixture="bench-4", epoch=3, status="review", after=first["id"])
        self.assertEqual(page, [])
        summary = self.call("/review/summary", fixture="bench-4")
        self.assertEqual(summary, [dict(epoch=3, statuses={"review": 1, "insufficient": 1})])

    def test_excursion_view_respects_command_cut_and_clock(self):
        first = self.review()
        rows = self.call("/review/deviations", id=first["id"], lower=10, upper=20, cutoff=2)
        self.assertEqual(rows["tested"], 1)
        self.assertEqual(rows["outliers"][0]["key"], "p1")
        report = self.call("/review/chronology", id=first["id"], gap=2)
        self.assertEqual(report["positive"], [1, 2])
        self.assertEqual(report["transitions"]["summary"]["mean"], 0)

    def test_saved_capture_can_feed_same_review_entry(self):
        self.call("/recording/save", id="bench-shot", pulses=example())
        source = self.call("/review/run", fixture="bench-4", epoch=3, capture="bench-shot")
        direct = self.review()
        self.assertEqual(source["report"]["metrics"], direct["report"]["metrics"])
        self.assertEqual(source["report"]["readings"], direct["report"]["readings"])
