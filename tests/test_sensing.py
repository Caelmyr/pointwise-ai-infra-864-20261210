import io
import unittest

from vibe_review.diagnostics.recording import example
from vibe_review.sensing import Pulse, Recording, clocks
from tests.support import LocalDesk


class TestSensing(LocalDesk):
    def test_convert_milli_and_preserve_id_and_clock(self):
        source = example()[0] | dict(key="0032", tick=2**60, command=10000, observed=7000, units="milli")
        decoded = Pulse.read(source)
        self.assertEqual(decoded.key, "0032")
        self.assertEqual(decoded.tick, 2**60)
        self.assertEqual(decoded.observed, 7)
        self.assertEqual(decoded.command, 10)
        self.assertEqual(decoded.units, "relative")

    def test_duplicate_and_changed_evidence_are_reported(self):
        a, b = example()[:2]
        rows = Recording.read([a, b, a.copy(), a | {"observed": 2}])
        self.assertEqual(len(rows.select()), 2)
        self.assertEqual(rows.replayed, 1)
        self.assertEqual(rows.issues[0]["line"], 4)
        self.assertIn("changed content", rows.issues[0]["cause"])

    def test_csv_does_not_promote_bad_numeric_rows(self):
        data = io.StringIO("key,fixture,specimen,epoch,tick,channel,command,observed,quality,units\r\n"
                           "1,a,b,0,0,sample,10,3,1,relative\r\n"
                           "2,a,b,0,1,sample,10,NaN,1,relative\n"
                           "3,a,b,0,2,drive,10,16,1,relative\n")
        rows = Recording.csv(data)
        self.assertEqual([row.key for row in rows.select()], ["1", "3"])
        self.assertEqual(rows.issues[0]["line"], 3)
        self.assertEqual(rows.report()["channels"]["sample"]["available"], 1)

    def test_clock_gaps_and_collisions_preserve_scope(self):
        events = example()
        events[2]["tick"] = 50
        events.append(events[0] | {"key": "repeat-clock"})
        scope, = clocks(Recording.read(events), "sample", 5)
        self.assertEqual(scope["gaps"], [dict(start=1, stop=50, missing=48)])
        self.assertEqual(scope["overlaps"], [dict(tick=1, older="p1", newer="repeat-clock")])
        self.assertEqual(scope["epoch"], 3)

    def test_archive_reopens_with_canonical_order_and_timing(self):
        rows = example()
        one = self.call("/recording/save", id="new", pulses=rows)
        again = self.call("/recording/save", id="new", pulses=list(reversed(rows)))
        self.assertEqual(one["digest"], again["digest"])
        read = self.call("/recording/get", id="new", start=2, stop=3)
        self.assertEqual([row["channel"] for row in read["pulses"]], ["drive", "sample"])
        around = self.call("/recording/list", fixture="bench-4", first=3, last=4)
        self.assertEqual(around[0]["digest"], one["digest"])
        self.assertEqual(self.call("/recording/list", fixture="bench-4", first=0, last=3), [])

    def test_archive_conflicting_name_cannot_replace_saved_recording(self):
        first = example()
        self.call("/recording/save", id="new", pulses=first)
        with self.assertRaisesRegex(ValueError, "already used"):
            self.call("/recording/save", id="new", pulses=example("piece"))
        all_rows = self.call("/recording/get", id="new")["pulses"]
        original_drive = next(r for r in all_rows if r["key"] == "p1" and r["channel"] == "drive")
        self.assertEqual(original_drive["observed"], 14)
