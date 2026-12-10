"""Reservation strategy, machine-time quota and ownership-scoped returns."""

import unittest

from vibe_review.diagnostics.recording import REGIME, example
from vibe_review.docket import choose_action
from tests.support import LocalDesk


def drive_shift_diagnosis():
    return dict(conclusion="drive-shift", releaseable=True, evidence_gaps=[], conflicts=[])


def specimen_diagnosis():
    return dict(conclusion="specimen-deviation", releaseable=False, evidence_gaps=[], conflicts=[])


def deficient_diagnosis():
    return dict(conclusion="inconclusive", releaseable=False,
                evidence_gaps=["missing-drive-reference", "partial-amplitude-coverage"], conflicts=[])


class TestStrategy(unittest.TestCase):
    def test_incomplete_mounting_evidence_takes_the_sweep(self):
        decision = choose_action(deficient_diagnosis(), ["sweep", "piece"])
        self.assertEqual(decision["action"], "sweep")

    def test_drive_change_recertifies_the_mounting_with_a_sweep(self):
        decision = choose_action(drive_shift_diagnosis(), ["sweep", "piece"])
        self.assertEqual(decision["action"], "sweep")

    def test_proven_specimen_deviation_uses_the_single_piece_retest(self):
        decision = choose_action(specimen_diagnosis(), ["sweep", "piece"])
        self.assertEqual(decision["action"], "piece")

    def test_unknown_or_empty_demands_are_rejected(self):
        with self.assertRaises(ValueError):
            choose_action(specimen_diagnosis(), [])
        with self.assertRaises(ValueError):
            choose_action(specimen_diagnosis(), ["rewrite-ledger"])


class TestReservationDesk(LocalDesk):
    def _review(self, rows=None):
        return self.review(rows)

    def test_one_machine_slot_per_fixture_and_shift_is_consumed_once(self):
        assessment = self._review()["id"]
        first = self.call("/work/reserve", id="slot-1", assessment=assessment,
                          demands=["sweep", "piece"], shift="night", operator="rae",
                          pulses=example())
        self.assertEqual(first["reservation"]["kind"], "sweep")
        with self.assertRaisesRegex(ValueError, "already consumed"):
            self.call("/work/open", id="slot-2", assessment=assessment, kind="piece",
                      shift="night", operator="sam")
        quota = self.call("/work/quota", fixture="bench-4", shift="night")
        self.assertEqual(quota, dict(fixture="bench-4", shift="night", consumed=True, job="slot-1"))
        # Retrying the same reservation after a restart is idempotent.
        again = self.call("/work/open", id="slot-1", assessment=assessment, kind="sweep",
                          shift="night", operator="rae")
        self.assertEqual(again["id"], "slot-1")
        self.assertEqual(self.call("/work/quota", fixture="bench-4", shift="night")["job"], "slot-1")

    def test_piece_requires_independent_instrument_and_actual_readings(self):
        assessment = self._review()["id"]
        ticket = self.call("/work/open", id="piece-1", assessment=assessment, kind="piece",
                           shift="day", operator="tess")
        with self.assertRaisesRegex(ValueError, "independent acceptance instrument"):
            self.call("/work/return", id="piece-1", operator="tess",
                      result=dict(verdict="within-limit", source="bench-cell", note="no", values=[0.1]))
        with self.assertRaisesRegex(ValueError, "measured envelope readings"):
            self.call("/work/return", id="piece-1", operator="tess",
                      result=dict(verdict="within-limit", source="ref-9", note="approval only",
                                  values=[], independent=True))
        done = self.call("/work/return", id="piece-1", operator="tess",
                         result=dict(verdict="within-limit", source="ref-9", note="independent",
                                     values=[0.2, -0.2], independent=True))
        self.assertEqual(done["scope"], dict(fixture="bench-4", epoch=3, specimen="pad-4"))

    def test_sweep_return_validates_two_channel_evidence_scope_and_verdict(self):
        assessment = self._review()["id"]
        ticket = self.call("/work/reserve", id="sweep-1", assessment=assessment,
                           demands=["sweep"], shift="day", operator="rae", pulses=example())
        self.assertEqual(ticket["reservation"]["kind"], "sweep")
        self.call("/recording/save", id="sweep-shot", pulses=example())
        # Approval text without evidence is refused.
        with self.assertRaisesRegex(ValueError, "measured evidence"):
            self.call("/work/return", id="sweep-1", operator="rae",
                      result=dict(verdict="within-limit", source="bench-cell", note="trust me", values=[]))
        done = self.call("/work/return", id="sweep-1", operator="rae",
                         result=dict(verdict="within-limit", source="bench-cell",
                                     note="two amplitude sweep", values=[], capture="sweep-shot"))
        self.assertEqual(done["updated_epoch"], 3)

    def test_old_ticket_returns_against_original_epoch_after_remount(self):
        assessment = self._review()["id"]
        ticket = self.call("/work/open", id="old", assessment=assessment, kind="piece",
                           shift="day", operator="lee")
        # The fixture is remounted; same specimen name appears under a new epoch.
        self.call("/regimes/register", **(REGIME | {"epoch": 7, "mounting": "remount"}))
        self.call("/models/install", fixture="bench-4", epoch=7, version="reference")
        returned = self.call("/work/return", id="old", operator="lee",
                             result=dict(verdict="outside-limit", source="ref-17",
                                         note="independent acceptance", values=[2.0, 3.0],
                                         independent=True))
        self.assertEqual(returned["updated_epoch"], 3)
        self.assertEqual(returned["scope"]["epoch"], 3)
        self.assertEqual(self.call("/work/disposition", fixture="bench-4", epoch=3),
                         [dict(specimen="pad-4", status="hold", job="old")])
        # The new epoch is untouched and remains available for its own work.
        self.assertEqual(self.call("/work/disposition", fixture="bench-4", epoch=7), [])
        reread = self.call("/work/show", id="old")
        self.assertEqual(reread["scope"]["epoch"], 3)
        self.assertTrue(reread["result"]["independent"])

    def test_sweep_evidence_from_another_epoch_is_rejected(self):
        assessment = self._review()["id"]
        self.call("/work/reserve", id="sweep-x", assessment=assessment, demands=["sweep"],
                  shift="day", operator="rae", pulses=example())
        other_epoch = [row | {"epoch": 8} for row in example()]
        self.call("/regimes/register", **(REGIME | {"epoch": 8}))
        self.call("/models/install", fixture="bench-4", epoch=8, version="reference")
        self.call("/recording/save", id="other-epoch", pulses=other_epoch)
        with self.assertRaisesRegex(ValueError, "different mounting epoch"):
            self.call("/work/return", id="sweep-x", operator="rae",
                      result=dict(verdict="within-limit", source="bench-cell", note="x",
                                  values=[], capture="other-epoch"))

    def test_proven_specimen_deviation_reserves_a_piece_ticket(self):
        nominal = [row | {"observed": row["command"]} if row["channel"] == "drive" else row
                   for row in example()]
        assessment = self.review(nominal)["id"]
        reservation = self.call("/work/reserve", id="piece-slot", assessment=assessment,
                                demands=["sweep", "piece"], shift="evening", operator="tess",
                                pulses=nominal)
        self.assertEqual(reservation["reservation"]["kind"], "piece")
        self.assertEqual(reservation["decision"]["action"], "piece")
        done = self.call("/work/return", id="piece-slot", operator="tess",
                         result=dict(verdict="outside-limit", source="ref-17",
                                     note="independent acceptance instrument",
                                     values=[2.1, 2.4], independent=True))
        self.assertEqual(done["updated_epoch"], 3)
        # Replaying the identical return after a restart is idempotent.
        again = self.call("/work/return", id="piece-slot", operator="tess",
                          result=dict(verdict="outside-limit", source="ref-17",
                                      note="independent acceptance instrument",
                                      values=[2.1, 2.4], independent=True))
        self.assertEqual(again, done)
        self.assertEqual(self.call("/work/disposition", fixture="bench-4", epoch=3),
                         [dict(specimen="pad-4", status="hold", job="piece-slot")])
