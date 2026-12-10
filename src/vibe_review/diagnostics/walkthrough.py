"""End-to-end business walk-through for the drive-aware anomaly strategy.

The script reproduces every case requested for ``burst-cycle.csv``:

1. The sample envelopes stay on the old transfer relationship when the matched
   actual drive envelopes are 14/24 instead of the commanded 10/20.
2. Swapping the two drive pulse identities breaks pairing and removes the
   release, proving pairing identity is part of the evidence range.
3. Drive envelopes equal to the command (10/20) restore a genuine specimen
   over-tolerance conclusion.
4. A recording with one valid new-epoch sample, an old-epoch drive reference and
   a zero-weight row lacks evidence; the single extra slot is reserved as a
   ``sweep`` and returned with evidence matching that scope.
5. After a remount registers the same specimen name on a new epoch, returning the
   old ticket still audits against the original ownership and cannot touch the
   new epoch's disposition or availability.
"""

import json
from pathlib import Path

from ..docket.reservation import choose_action
from ..sensing import Recording, pair_pulses
from .recording import REGIME


def _read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        return Recording.csv(stream)


def _swap_drive_identities(recording):
    rows = [pulse.wire() for pulse in recording.select()]
    drive_rows = [row for row in rows if row["channel"] == "drive"]
    keys = [row["key"] for row in drive_rows]
    swapped = {id(row): new_key for row, new_key in zip(drive_rows, reversed(keys))}
    rebuilt = []
    for row in rows:
        if row["channel"] == "drive":
            row = {**row, "key": swapped[id(row)]}
        rebuilt.append(row)
    return Recording.read(rebuilt)


def _drive_actual(recording, observed_by_key):
    rows = []
    for pulse in recording.select():
        row = pulse.wire()
        if pulse.channel == "drive":
            row["observed"] = observed_by_key[pulse.key]
        rows.append(row)
    return Recording.read(rows)


def run_walkthrough(desk, recording_path, out_path=None):
    recording = _read_csv(recording_path)
    desk.call("/regimes/register", REGIME)
    desk.call("/models/save", dict(version="reference", slope=0.5))
    desk.call("/models/install", dict(fixture="bench-4", epoch=3, version="reference"))

    # --- Case 1: measured drive 14/24, does the old specimen relationship hold? ---
    shifted = desk.call("/review/contrast", dict(fixture="bench-4", epoch=3,
                                                 pulses=[p.wire() for p in recording.select()]))
    pair_values = [dict(key=p["key"], command=p["command"], drive_observed=p["drive_observed"],
                        sample_observed=p["sample_observed"], command_residual=p["command_residual"],
                        drive_residual=p["drive_residual"])
                   for p in shifted["pairs"]]

    # --- Case 2: swap the two drive pulse identities. ---
    crossed = _swap_drive_identities(recording)
    crossed_report = desk.call("/review/contrast",
                               dict(fixture="bench-4", epoch=3, pulses=[p.wire() for p in crossed.select()]))
    raw_cross = pair_pulses(crossed.select(), "bench-4", 3, "pad-4")

    # --- Case 3: actual drive readings 10/20 -> genuine specimen over-tolerance. ---
    nominal = _drive_actual(recording, {"p1": 10, "p2": 20})
    nominal_report = desk.call("/review/contrast",
                               dict(fixture="bench-4", epoch=3, pulses=[p.wire() for p in nominal.select()]))

    # --- Case 4: deficient new-epoch recording, reservation and scoped return. ---
    desk.call("/regimes/register", dict(REGIME, epoch=4, min_pulses=1))
    desk.call("/models/install", dict(fixture="bench-4", epoch=4, version="reference"))
    deficient = [
        dict(REGIME, key="n1", tick=1, channel="sample", command=10, observed=7, quality=1, epoch=4),
        dict(REGIME, key="n1", tick=1, channel="drive", command=10, observed=14, quality=1, epoch=3),
        dict(REGIME, key="n2", tick=2, channel="sample", command=20, observed=12, quality=0, epoch=4),
        dict(REGIME, key="n2", tick=2, channel="drive", command=20, observed=24, quality=0, epoch=4),
    ]
    deficient_report = desk.call("/review/contrast",
                                 dict(fixture="bench-4", epoch=4, pulses=deficient))
    decision = choose_action(deficient_report, ["sweep", "piece"])
    review4 = desk.call("/review/run", dict(fixture="bench-4", epoch=4, pulses=deficient))
    reservation = desk.call("/work/reserve", dict(id="extra-slot", assessment=review4["id"],
                                                  demands=["sweep", "piece"], shift="night",
                                                  operator="rae", pulses=deficient))
    # A second competing demand cannot spend the slot again, even after "restart".
    duplicate_error = None
    try:
        desk.call("/work/open", dict(id="second-slot", assessment=review4["id"], kind="piece",
                                     shift="night", operator="sam"))
    except ValueError as exc:
        duplicate_error = str(exc)
    sweep_capture = [
        dict(REGIME, key="s1", tick=1, channel="sample", command=10, observed=7, quality=1, epoch=4),
        dict(REGIME, key="s1", tick=1, channel="drive", command=10, observed=14, quality=1, epoch=4),
        dict(REGIME, key="s2", tick=2, channel="sample", command=20, observed=12, quality=1, epoch=4),
        dict(REGIME, key="s2", tick=2, channel="drive", command=20, observed=24, quality=1, epoch=4),
    ]
    saved = desk.call("/recording/save", dict(id="sweep-epoch4", pulses=sweep_capture))
    sweep_report = desk.call("/review/contrast",
                             dict(fixture="bench-4", epoch=4, capture="sweep-epoch4"))
    returned = desk.call("/work/return", dict(
        id="extra-slot", operator="rae",
        result=dict(verdict="within-limit", source="bench-4-drive-cell", note="two-amplitude recertification",
                    values=[], capture="sweep-epoch4")))
    disposition4 = desk.call("/work/disposition", dict(fixture="bench-4", epoch=4))
    reread = desk.call("/work/show", dict(id="extra-slot"))

    # --- Case 5: remount under epoch 5 with the same specimen name, old ticket returns. ---
    desk.call("/regimes/register", dict(REGIME, epoch=5, specimen="pad-4", mounting="remount"))
    desk.call("/models/install", dict(fixture="bench-4", epoch=5, version="reference"))
    review3 = desk.call("/review/run",
                        dict(fixture="bench-4", epoch=3,
                             pulses=[p.wire() for p in nominal.select()]))
    legacy = desk.call("/work/open", dict(id="legacy-ticket", assessment=review3["id"], kind="piece",
                                          shift="morning", operator="lee"))
    legacy_return = desk.call("/work/return", dict(
        id="legacy-ticket", operator="lee",
        result=dict(verdict="outside-limit", source="ref-17", note="independent acceptance retest",
                    values=[2.5, 3.0], independent=True)))
    epoch3 = desk.call("/work/disposition", dict(fixture="bench-4", epoch=3))
    epoch5 = desk.call("/work/disposition", dict(fixture="bench-4", epoch=5))

    result = dict(
        case1_drive_shift=dict(
            conclusion=shifted["conclusion"], releaseable=shifted["releaseable"],
            supports_old_relation=shifted["supports_old_relation"], pairs=pair_values),
        case2_swapped_identities=dict(
            conclusion=crossed_report["conclusion"], releaseable=crossed_report["releaseable"],
            conflicts=crossed_report["conflicts"], raw_pair_pairs=len(raw_cross["pairs"]),
            evidence_gaps=crossed_report["evidence_gaps"]),
        case3_nominal_drive=dict(
            conclusion=nominal_report["conclusion"], releaseable=nominal_report["releaseable"],
            outside_drive_residual=nominal_report["outside_drive_residual"],
            pairs=[dict(key=p["key"], drive_residual=p["drive_residual"]) for p in nominal_report["pairs"]]),
        case4_deficient_evidence=dict(
            conclusion=deficient_report["conclusion"], evidence_gaps=deficient_report["evidence_gaps"],
            coverage=deficient_report["coverage"], decision=decision,
            quota_rejection=duplicate_error, sweep_capture=saved, sweep_conclusion=sweep_report["conclusion"],
            job=reread, disposition_epoch4=disposition4,
            returned_epoch=returned["updated_epoch"]),
        case5_remount=dict(
            legacy_job_scope=legacy["scope"], legacy_updated_epoch=legacy_return["updated_epoch"],
            disposition_epoch3=epoch3, disposition_epoch5=epoch5),
    )
    if out_path:
        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf-8")
    return result
