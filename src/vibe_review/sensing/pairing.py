"""Pair specimen and drive pulses that share one bench observation identity.

A usable contrast requires the same fixture, specimen, mounting epoch and pulse
key on both channels, with the two clocks at most one tick apart and both
confidence weights strictly positive. The functions here are pure data matching:
model-based interpretation lives in :mod:`vibe_review.reports.contrast`.
"""


def _scope(pulse):
    return dict(fixture=pulse.fixture, specimen=pulse.specimen, epoch=pulse.epoch)


def pair_pulses(pulses, fixture, epoch, specimen=None, max_skew=1):
    """Return matched sample/drive pairs and every reason a pulse cannot pair.

    ``pulses`` is an iterable of :class:`~vibe_review.sensing.pulses.Pulse`
    objects (for example :meth:`Recording.select`). Pulses outside the requested
    mounting are kept as ownership conflicts instead of being silently dropped,
    and zero-weight pulses are reported separately so low confidence never acts
    as measured evidence.
    """
    if type(max_skew) is not int or max_skew < 0:
        raise ValueError("maximum clock skew must be a nonnegative integer")
    sample_rows = []
    drive_rows = []
    masked = []
    ownership = []
    for pulse in pulses:
        if pulse.quality <= 0:
            masked.append(dict(key=pulse.key, channel=pulse.channel, reason="zero-weight",
                               tick=pulse.tick, scope=_scope(pulse)))
            continue
        in_scope = (pulse.fixture == fixture and pulse.epoch == epoch
                    and (specimen is None or pulse.specimen == specimen))
        if not in_scope:
            reason = "ownership" if pulse.fixture == fixture else "foreign-fixture"
            ownership.append(dict(key=pulse.key, channel=pulse.channel, reason=reason,
                                  tick=pulse.tick, scope=_scope(pulse)))
            continue
        if pulse.channel == "sample":
            sample_rows.append(pulse)
        else:
            drive_rows.append(pulse)
    drives_by_key = {}
    for drive in drive_rows:
        drives_by_key.setdefault(drive.key, []).append(drive)
    pairs = []
    conflicts = []
    missing = []
    paired_drive_keys = set()
    conflict_keys = set()
    for sample in sorted(sample_rows, key=lambda row: (row.tick, row.key)):
        identified = drives_by_key.get(sample.key, ())
        if not identified:
            foreign = [item for item in ownership
                       if item["channel"] == "drive" and item["key"] == sample.key]
            missing.append(dict(key=sample.key, tick=sample.tick,
                                reason="ownership" if foreign else "missing-reference",
                                foreign_scope=foreign[0]["scope"] if foreign else None))
            continue
        drive = identified[0]
        skew = abs(drive.tick - sample.tick)
        if skew > max_skew:
            conflicts.append(dict(key=sample.key, reason="clock-skew",
                                  sample_tick=sample.tick, drive_tick=drive.tick, skew=skew))
            conflict_keys.add(sample.key)
            continue
        # The keyed drive must be the unique nearest reference on the sample's
        # clock. Another pulse identity at the same or smaller distance means the
        # correspondence is crossed (for example two drive rows swapped), while
        # a keyed reference one tick late with no nearer rival still pairs.
        rivals = [candidate for candidate in drive_rows
                  if candidate.key != sample.key
                  and abs(candidate.tick - sample.tick) <= skew]
        if rivals:
            conflicts.append(dict(key=sample.key, reason="identity-mismatch",
                                  sample_tick=sample.tick, identified_tick=drive.tick,
                                  rival_keys=sorted(candidate.key for candidate in rivals)))
            conflict_keys.add(sample.key)
            continue
        paired_drive_keys.add(drive.key)
        pairs.append(dict(key=sample.key, sample_tick=sample.tick, drive_tick=drive.tick,
                          clock_skew=drive.tick - sample.tick,
                          command=sample.command, drive_command=drive.command,
                          sample_observed=sample.observed, drive_observed=drive.observed,
                          sample_weight=sample.quality, drive_weight=drive.quality))
    drive_only = [dict(key=drive.key, tick=drive.tick) for drive in drive_rows
                  if drive.key not in paired_drive_keys and drive.key not in conflict_keys]
    amplitudes = sorted({pair["command"] for pair in pairs})
    coverage = dict(paired=len(pairs), amplitudes=amplitudes,
                    paired_keys=[pair["key"] for pair in pairs],
                    sample_active=len(sample_rows), drive_active=len(drive_rows),
                    drive_only=drive_only, missing_references=missing,
                    masked=masked, ownership=ownership)
    return dict(pairs=pairs, conflicts=conflicts, coverage=coverage)
