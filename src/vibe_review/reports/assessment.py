"""Turn a mounted specimen's recording into an actionable review."""

from ..baseline import predictions
from ..envelopes import bands, consecutive, scan, variation
from ..regimes import stage_windows, verify_program


def assess(regime, model, recording, program=None):
    pulses = recording.select(regime.fixture, regime.specimen, regime.epoch)
    readings = list(predictions(model, pulses))
    metrics = scan((row["residual"], row["weight"]) for row in readings)
    available = [row for row in readings if row["weight"] > 0]
    windows = variation(((row["tick"], row["residual"], row["weight"]) for row in available),
                        regime.time_span, regime.min_pulses)
    if recording.issues:
        status = "invalid"
    elif metrics["count"] < regime.min_pulses:
        status = "insufficient"
    elif abs(metrics["mean"]) >= regime.limit:
        status = "review"
    else:
        status = "clear"
    by_amplitude = bands(((row["command"], row["residual"], row["weight"]) for row in readings), [10, 20])
    return dict(regime=regime.wire(), model=model.version, readings=readings, metrics=metrics,
                status=status, windows=stage_windows(windows, 2), bands=by_amplitude,
                excursions=consecutive(((row["tick"], row["residual"]) for row in available),
                                       regime.limit, regime.min_pulses),
                program=verify_program(program, pulses) if program is not None else None,
                intake=recording.report(), outside=len(recording.select()) - len(pulses))


def compare(before, after):
    a = before["metrics"]
    b = after["metrics"]
    stats = {metric: b[metric] - a[metric] if a[metric] is not None and b[metric] is not None else None
             for metric in ("mean", "spread", "rms")}
    old = {row["key"]: row for row in before["readings"] if row["weight"] > 0}
    new = {row["key"]: row for row in after["readings"] if row["weight"] > 0}
    affected = []
    for key in sorted(old.keys() & new.keys()):
        previous, current = old[key], new[key]
        if (previous["residual"], previous["command"]) != (current["residual"], current["command"]):
            affected.append(dict(key=key, prior=previous["residual"], current=current["residual"],
                                 same_command=previous["command"] == current["command"]))
    return dict(delta=stats, changed=affected, before_only=sorted(old.keys() - new.keys()),
                after_only=sorted(new.keys() - old.keys()),
                same_fixture=before["regime"]["fixture"] == after["regime"]["fixture"],
                same_epoch=before["regime"]["epoch"] == after["regime"]["epoch"])


def excursion_log(report, command_lower, command_upper, cutoff):
    """Return active outlying residual readings in a command range."""
    if command_lower > command_upper or cutoff < 0:
        raise ValueError("invalid deviation envelope")
    visible = []
    tested = 0
    for row in report["readings"]:
        if row["weight"] == 0 or not command_lower <= row["command"] < command_upper:
            continue
        tested += 1
        if abs(row["residual"]) >= cutoff:
            visible.append(dict(key=row["key"], tick=row["tick"], residual=row["residual"],
                                command=row["command"], direction="high" if row["residual"] >= 0 else "low"))
    visible.sort(key=lambda item: (item["tick"], item["key"]))
    return dict(tested=tested, threshold=cutoff, outliers=visible,
                fraction=len(visible) / tested if tested else None)


def spread_history(reports, minimum):
    if type(minimum) is not int or minimum < 1:
        raise ValueError("minimum residual count must be positive")
    groups = {}
    for row in reports:
        scope = row["regime"]
        key = scope["fixture"], scope["epoch"], row["model"]
        summary = row["metrics"]
        outcomes = groups.setdefault(key, dict(fixture=key[0], epoch=key[1], model=key[2],
                                              omitted=0, cohorts=[]))
        if summary["count"] < minimum:
            outcomes["omitted"] += 1
        else:
            outcomes["cohorts"].append(dict(specimen=scope["specimen"], mean=summary["mean"],
                                             spread=summary["spread"], count=summary["count"]))
    return [groups[key] for key in sorted(groups)]


def chronology(report, maximum_gap):
    from ..envelopes import relative_noise

    rows = report["readings"]
    positive = []
    negative = []
    for reading in rows:
        if reading["weight"] > 0:
            if reading["residual"] > 0:
                positive.append(reading["tick"])
            elif reading["residual"] < 0:
                negative.append(reading["tick"])
    transitions = relative_noise(((r["tick"], r["residual"], r["weight"]) for r in rows), maximum_gap)
    return dict(fixture=report["regime"]["fixture"], epoch=report["regime"]["epoch"],
                model=report["model"], positive=positive, negative=negative, transitions=transitions)
