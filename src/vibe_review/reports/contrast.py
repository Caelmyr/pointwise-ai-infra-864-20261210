"""Interpret matched sample/drive evidence against the installed transfer model.

The review report keeps the legacy zero-residual and low-weight behaviour based
on commanded amplitudes. This contrast adds the *actual drive condition*
prediction so the shift can tell a drive excitation change apart from a real
specimen deviation:

* ``command_residual`` compares the specimen reading with the original command
  prediction -- the number that currently feeds the over-tolerance queue.
* ``drive_residual`` compares the specimen reading with the old transfer model
  applied to the measured drive envelope. A small drive residual together with a
  large command residual means the specimen still follows the old relationship;
  the drive itself moved.

No contrast can issue a release while it carries conflicts or insufficient
coverage. Missing references, ownership conflicts and partial amplitude coverage
are reported explicitly instead of being averaged away.
"""

from ..sensing.pairing import pair_pulses


def contrast_pairs(model, pairs, tolerance):
    """Annotate each matched pair with the two predictions and both residuals."""
    annotated = []
    for pair in pairs:
        command_predicted = model.estimate(pair["command"])
        drive_predicted = model.estimate(pair["drive_observed"])
        command_residual = pair["sample_observed"] - command_predicted
        drive_residual = pair["sample_observed"] - drive_predicted
        drive_shift = pair["drive_observed"] - pair["drive_command"]
        annotated.append(pair | dict(
            command_predicted=command_predicted,
            drive_predicted=drive_predicted,
            command_residual=command_residual,
            drive_residual=drive_residual,
            drive_shift=drive_shift,
            command_outside=abs(command_residual) >= tolerance,
            drive_outside=abs(drive_residual) >= tolerance,
        ))
    return annotated


def _reasons(pairing, required_amplitudes):
    reasons = []
    coverage = pairing["coverage"]
    if pairing["conflicts"]:
        reasons.append("conflicting-pairing")
    if coverage["missing_references"]:
        reasons.append("missing-drive-reference")
    if coverage["masked"]:
        reasons.append("zero-weight-evidence")
    if coverage["ownership"]:
        reasons.append("ownership-conflict")
    if len(coverage["amplitudes"]) < required_amplitudes:
        reasons.append("partial-amplitude-coverage")
    return reasons


def contrast(regime, model, recording, program=None, required_amplitudes=2):
    """Build the drive-aware diagnosis for one mounting's recording."""
    if type(required_amplitudes) is not int or required_amplitudes < 1:
        raise ValueError("required amplitude count must be positive")
    pulses = recording.select()
    pairing = pair_pulses(pulses, regime.fixture, regime.epoch, regime.specimen)
    annotated = contrast_pairs(model, pairing["pairs"], regime.limit)
    pairs = annotated
    matched = len(pairs)
    reasons = _reasons(pairing, required_amplitudes)
    blocked = bool(reasons) or matched == 0
    drive_outside = [pair["key"] for pair in pairs if pair["drive_outside"]]
    command_outside = [pair["key"] for pair in pairs if pair["command_outside"]]
    drive_shifted = [pair["key"] for pair in pairs if pair["drive_shift"] != 0]
    if blocked:
        conclusion = "inconclusive"
    elif drive_outside:
        conclusion = "specimen-deviation"
    elif command_outside and drive_shifted:
        conclusion = "drive-shift"
    else:
        conclusion = "within-tolerance"
    supports_old_relation = (not blocked and not drive_outside)
    releaseable = (not blocked and len(pairing["coverage"]["amplitudes"]) >= required_amplitudes
                   and not drive_outside)
    return dict(
        scope=dict(fixture=regime.fixture, epoch=regime.epoch, specimen=regime.specimen),
        model=model.version,
        limit=regime.limit,
        required_amplitudes=required_amplitudes,
        pairs=pairs,
        conflicts=pairing["conflicts"],
        coverage=pairing["coverage"],
        replayed=recording.replayed,
        intake=recording.report(),
        program=program,
        conclusion=conclusion,
        supports_old_relation=supports_old_relation,
        releaseable=releaseable,
        outside_command_residual=command_outside,
        outside_drive_residual=drive_outside,
        evidence_gaps=reasons,
    )
