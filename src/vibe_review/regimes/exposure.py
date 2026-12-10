"""Track which requested stimulus regimes were exercised."""

from collections import Counter

from ..sensing import real


def verify_program(program, pulses):
    if not isinstance(program, list) or not program:
        raise ValueError("drive program requires commanded amplitudes")
    expected = Counter(real(item, "amplitude") for item in program)
    sample = Counter(row.command for row in pulses if row.channel == "sample" and row.quality > 0)
    driver = Counter(row.command for row in pulses if row.channel == "drive" and row.quality > 0)
    return dict(request=dict(expected), sample=dict(sample), drive=dict(driver),
                sample_missing=dict(expected - sample), drive_missing=dict(expected - driver),
                additional=dict((sample | driver) - expected))


def fixture_spans(regimes, observed):
    counts = Counter((pulse.fixture, pulse.epoch) for pulse in observed if pulse.quality > 0)
    results = []
    previous = {}
    for regime in sorted(regimes, key=lambda item: (item.fixture, item.epoch)):
        last = previous.get(regime.fixture)
        if last:
            changed = sorted(name for name in ("specimen", "limit", "min_pulses", "time_span", "mounting")
                             if getattr(last, name) != getattr(regime, name))
        else:
            changed = []
        regions = (regime.fixture, regime.epoch)
        results.append(dict(fixture=regime.fixture, epoch=regime.epoch, observations=counts[regions], changed=changed))
        previous[regime.fixture] = regime
    return results


def stage_windows(windows, amount):
    if type(amount) is not int or amount < 1:
        raise ValueError("consecutive windows required must be positive")
    result = []
    streak = 0
    last_end = None
    for bucket in windows:
        if last_end != bucket["start"] or not bucket["sufficient"]:
            streak = 0
        if bucket["sufficient"]:
            streak += 1
        last_end = bucket["stop"]
        result.append(bucket | {"consecutive": streak, "continuous": streak >= amount})
    return result


def phase_check(pulses, expected):
    """Tell the technician whether a programmed sequence actually ran."""
    if not isinstance(expected, list) or not expected:
        raise ValueError("commanded phase order must be a nonempty array")
    parsed = [real(x, "phase amplitude") for x in expected]
    sample = sorted((item.tick, item.key, item.command) for item in pulses
                    if item.channel == "sample" and item.quality > 0)
    batches = []
    for tick, key, command in sample:
        if batches and batches[-1]["command"] == command:
            batches[-1]["count"] += 1
            batches[-1]["stop_tick"] = tick
        else:
            batches.append(dict(command=command, start_tick=tick, stop_tick=tick, first_key=key, count=1))
    actual = [item["command"] for item in batches]
    divergence = None
    for position in range(max(len(actual), len(parsed))):
        planned = parsed[position] if position < len(parsed) else None
        observed = actual[position] if position < len(actual) else None
        if planned != observed:
            divergence = dict(index=position, planned=planned, observed=observed)
            break
    return dict(passed=divergence is None, difference=divergence, phases=batches)


def regime_transitions(regimes):
    by_fixture = {}
    for item in sorted(regimes, key=lambda regime: (regime.fixture, regime.epoch)):
        batch = by_fixture.setdefault(item.fixture, [])
        if batch:
            last = batch[-1]
            batch.append(dict(epoch=item.epoch, mounting=item.mounting, specimen=item.specimen,
                              missed=max(0, item.epoch - last["epoch"] - 1),
                              remounted=last["mounting"] != item.mounting or last["specimen"] != item.specimen))
        else:
            batch.append(dict(epoch=item.epoch, mounting=item.mounting, specimen=item.specimen,
                              missed=0, remounted=False))
    return by_fixture


def compare_programs(first, following):
    """Identify command-sequence substitutions even with the same drive histogram."""
    if not isinstance(first, list) or not isinstance(following, list):
        raise ValueError("programs must be arrays")
    old = [real(value, "amplitude") for value in first]
    new = [real(value, "amplitude") for value in following]
    changes = [dict(index=index, before=left, after=right)
               for index, (left, right) in enumerate(zip(old, new)) if left != right]
    return dict(same_histogram=Counter(old) == Counter(new), substituted=changes,
                removed=old[len(new):], added=new[len(old):])
