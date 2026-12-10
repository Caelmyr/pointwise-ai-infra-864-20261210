"""Deterministic choice for the single extra measurement appointment.

The duty officer has one extra machine slot. Two legal demands compete:

* ``sweep`` re-exercises the existing mounting at at least two controlled
  amplitudes with valid two-channel evidence and can re-certify the whole
  mounting epoch for later reviews;
* ``piece`` re-measures one unloaded specimen on an independent acceptance
  instrument and can only update that specimen's disposition.

The mounting-level action wins whenever the queue evidence cannot release the
mounting (conflicts, missing references or partial amplitude coverage), because
the uncertainty attaches to the certified mounting rather than to one serial
number. A single-specimen ``piece`` is chosen only when complete, conflict-free
two-channel evidence shows the specimen itself is outside the model -- then the
mounting needs no further bench time.
"""

SWEEP = "sweep"
PIECE = "piece"


def choose_action(diagnosis, demands):
    """Return the one reservation allowed by the strategy and its rationale."""
    allowed = {SWEEP, PIECE}
    if not isinstance(demands, list) or not demands or any(item not in allowed for item in demands):
        raise ValueError("at least one legal follow-up action is required")
    demands = list(dict.fromkeys(demands))
    if diagnosis is None or not isinstance(diagnosis, dict):
        raise ValueError("a contrast diagnosis is required")
    mount_clear = diagnosis.get("releaseable") is True and not diagnosis.get("evidence_gaps")
    specimen_only = (diagnosis.get("conclusion") == "specimen-deviation"
                     and not mount_clear and not diagnosis.get("conflicts"))
    if specimen_only and PIECE in demands:
        chosen = PIECE
        rationale = ("complete two-channel evidence localises the excess to the specimen; "
                     "an independent piece retest can settle its destination without bench time")
    elif SWEEP in demands:
        chosen = SWEEP
        if diagnosis.get("conclusion") == "drive-shift":
            rationale = ("the specimen still follows the old transfer model under the measured "
                         "drive; re-sweep the mounting to recertify the epoch under actual drive")
        else:
            rationale = ("the mounting evidence is conflicting or incomplete; a two-amplitude "
                         "sweep is the only action that can renew the mounting epoch's applicability")
    elif PIECE in demands:
        chosen = PIECE
        rationale = "no bench sweep was offered; the single legal action is a piece retest"
    else:  # pragma: no cover - guarded by the demand validation above
        raise ValueError("no legal follow-up action available")
    return dict(action=chosen, rationale=rationale,
                considered=demands, conclusion=diagnosis.get("conclusion"),
                evidence_gaps=list(diagnosis.get("evidence_gaps", [])),
                releaseable=diagnosis.get("releaseable", False))


def sweep_evidence_ok(diagnosis):
    """A sweep needs conflict-free pairs spanning at least two amplitudes."""
    if diagnosis is None or diagnosis.get("conflicts"):
        return False
    coverage = diagnosis.get("coverage", {})
    return len(coverage.get("amplitudes", [])) >= 2 and coverage.get("paired", 0) >= 2
