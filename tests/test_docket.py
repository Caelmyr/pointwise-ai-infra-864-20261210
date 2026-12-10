from vibe_review.docket import place_intervals, result_document
from vibe_review.diagnostics.recording import example
from tests.support import LocalDesk


def signed(**update):
    return dict(verdict="within-limit", source="bench-12", note="isolated check",
                values=[0.1,-0.1], independent=True) | update


class TestDocket(LocalDesk):
    def test_qualified_work_return_changes_disposition(self):
        opened = self.job()
        self.assertEqual(opened["kind"], "piece")
        self.assertIsNone(opened["result"])
        response = self.call("/work/return", id=opened["id"], operator="tess", result=signed())
        self.assertEqual(response["updated_epoch"], 3)
        self.assertEqual(response["result"]["mean"], 0)
        outcome = self.call("/work/disposition", fixture="bench-4", epoch=3)
        self.assertEqual(outcome, [dict(status="cleared", specimen="pad-4", job=opened["id"])])

    def test_identical_retry_is_idempotent_and_conflict_is_explicit(self):
        opened = self.job()
        doc = dict(id=opened["id"], operator="tess", result=signed())
        original = self.call("/work/return", **doc)
        again = self.call("/work/return", **doc)
        self.assertEqual(original, again)
        with self.assertRaisesRegex(ValueError, "different content"):
            self.call("/work/return", **(doc | {"result": signed(note="different")}))
        shift = self.call("/work/shift", shift="day")
        self.assertEqual(shift["usage"]["work"]["piece"]["returned"], 1)

    def test_mismatched_operator_cannot_complete_job(self):
        opened = self.job()
        with self.assertRaisesRegex(ValueError, "another operator"):
            self.call("/work/return", id=opened["id"], operator="sam", result=signed())
        reread = self.call("/work/show", id=opened["id"])
        self.assertIsNone(reread["result"])
        self.assertEqual(self.call("/work/disposition", fixture="bench-4", epoch=3), [])

    def test_insufficient_review_cannot_open_a_work_order(self):
        result = self.review([row | {"quality": 0} for row in example()])
        with self.assertRaisesRegex(ValueError, "review assessment"):
            self.call("/work/open", id="invalid", assessment=result["id"], kind="piece", shift="day", operator="r")
        self.assertEqual(self.call("/work/shift", shift="day")["jobs"], [])

    def test_available_time_excludes_other_bookings(self):
        workday = [dict(start=0, stop=8), dict(start=8, stop=20), dict(start=24, stop=30)]
        booked = [dict(start=0, stop=2), dict(start=10, stop=13), dict(start=12, stop=14)]
        found = place_intervals(workday, 5, booked)
        self.assertEqual(found, [dict(start=2, stop=10, latest_start=5),
                                 dict(start=14, stop=20, latest_start=15), dict(start=24, stop=30, latest_start=25)])
        with self.assertRaisesRegex(ValueError, "duration"):
            place_intervals(workday, 0, booked)

    def test_return_evidence_records_empty_and_negative_readings(self):
        blank = result_document(signed(values=[]))
        self.assertIsNone(blank["mean"])
        self.assertIsNone(blank["rms"])
        result = result_document(signed(values=[-3, 3]))
        self.assertEqual(result["rms"], 3)
        with self.assertRaisesRegex(ValueError, "finite"):
            result_document(signed(values=[float("inf")]))
