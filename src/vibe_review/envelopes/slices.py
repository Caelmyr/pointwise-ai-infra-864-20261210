"""Reading traces over half-open time windows and controlled amplitude bins."""

from bisect import bisect_right
from collections import deque

from .moments import Moments


def variation(series, span, min_count=1):
    if type(span) is not int or span < 1:
        raise ValueError("window span must be positive")
    if type(min_count) is not int or min_count < 1:
        raise ValueError("minimum count must be positive")
    start = None
    state = Moments()
    result = []
    for tick, value, weight in sorted(series):
        bucket = tick // span * span
        if bucket != start:
            if start is not None:
                result.append(_window(start, span, state, min_count))
            state = Moments()
            start = bucket
        state.add(value, weight)
    if start is not None:
        result.append(_window(start, span, state, min_count))
    return result


def _window(start, span, state, min_count):
    return dict(start=start, stop=start + span, sufficient=state.count >= min_count, metrics=state.wire())


def bands(series, edges):
    if not isinstance(edges, list) or any(a >= b for a, b in zip(edges, edges[1:])):
        raise ValueError("amplitude edges must be a sorted list of unique values")
    groups = [Moments() for _ in range(len(edges) + 1)]
    for amplitude, value, weight in series:
        group = bisect_right(edges, amplitude)
        groups[group].add(value, weight)
    limits = [None, *edges, None]
    return [dict(start=lo, stop=hi, metrics=group.wire())
            for lo, hi, group in zip(limits[:-1], limits[1:], groups, strict=True)]


def consecutive(series, threshold, min_count):
    if type(min_count) is not int or min_count < 1 or threshold < 0:
        raise ValueError("invalid excursion settings")
    run = deque()
    rays = []
    for tick, value in sorted(series):
        sign = 1 if value > threshold else -1 if value < -threshold else 0
        if run and (sign == 0 or sign != run[-1][2]):
            if len(run) >= min_count:
                rays.append(_run(run))
            run.clear()
        if sign:
            run.append((tick, value, sign))
    if len(run) >= min_count:
        rays.append(_run(run))
    return rays


def _run(items):
    return dict(start=items[0][0], end=items[-1][0], count=len(items), sign=items[0][2],
                peak=max(abs(row[1]) for row in items))


def relative_noise(series, width):
    """Compute changes between consecutive active observations within a clock window."""
    if type(width) is not int or width < 1:
        raise ValueError("maximum interval must be positive")
    previous = None
    positive = negative = skipped = 0
    metric = Moments()
    gap_ticks = []
    changes = []
    for tick, position, confidence in sorted(series):
        if confidence <= 0:
            skipped += 1
            continue
        if previous is not None:
            elapsed = tick - previous[0]
            if elapsed == 0 or elapsed > width:
                gap_ticks.append([previous[0], tick])
            else:
                slope = (position - previous[1]) / elapsed
                weight = min(confidence, previous[2])
                metric.add(slope, weight)
                positive += slope > 0
                negative += slope < 0
                changes.append(dict(end=tick, rate=slope, weight=weight))
        previous = (tick, position, confidence)
    return dict(rates=changes, summary=metric.wire(), positive=positive,
                negative=negative, skipped=skipped, discontinuities=gap_ticks)
