"""Measure residual pipeline throughput and stress observation invariance."""

from math import ceil, fsum
from random import Random
from time import perf_counter_ns
import tracemalloc

from ..baseline import Transfer
from ..envelopes import Moments
from ..regimes import Regime
from ..reports import assess
from ..sensing import Recording
from .recording import REGIME, simulated


def bench(count, seed, repeats):
    if type(repeats) is not int or not 1 <= repeats <= 30:
        raise ValueError("repeats must be within 1–30")
    rows = list(simulated(count, seed))
    settings = Regime.read(REGIME)
    baseline = Transfer.read(dict(version="fixture", slope=0.5))
    duration = []
    peak = 0
    for _ in range(repeats):
        tracemalloc.start()
        try:
            then = perf_counter_ns()
            review = assess(settings, baseline, Recording.read(rows))
            duration.append((perf_counter_ns() - then) / 1e9)
            peak = max(peak, tracemalloc.get_traced_memory()[1])
        finally:
            tracemalloc.stop()
    return dict(rows=len(rows), p95_ms=1000 * sorted(duration)[ceil(0.95 * repeats)-1],
                rows_per_second=len(rows) * repeats / fsum(duration), peak_bytes=peak, status=review["status"])


def fault_replay(count, seed, trials, shift=1e6):
    if type(trials) is not int or not 1 <= trials <= 100:
        raise ValueError("trials must be within 1–100")
    rows = [(r["observed"], r["quality"]) for r in simulated(count, seed) if r["channel"] == "sample"]
    anchor = Moments()
    for reading, weight in rows:
        anchor.add(reading, weight)
    rng = Random(seed ^ 374)
    deviations = []
    for trial in range(trials):
        work = list(rows)
        rng.shuffle(work)
        size = rng.randint(1, 17)
        total = Moments()
        for begin in range(0, len(rows), size):
            current = Moments()
            for reading, weight in work[begin:begin + size]:
                current.add(reading + shift, weight)
            total.merge(current)
        stats = total.wire()
        original = anchor.wire()
        if stats["spread"] is not None:
            deviations.append(dict(trial=trial, spread=abs(stats["spread"] - original["spread"]),
                                   location=abs(stats["mean"] - shift - original["mean"]), chunk=size))
    maximum = max((max(item["location"], item["spread"]) for item in deviations), default=0)
    return dict(matched=maximum < 1e-6, trials=trials, shift=shift, max_error=maximum, changes=deviations)


def polarity(count, seed, offsets):
    baseline = Transfer.read(dict(version="tech", slope=0.5))
    regime = Regime.read(REGIME)
    output = []
    for bias in offsets:
        rows = list(simulated(count, seed, bias=bias))
        result = assess(regime, baseline, Recording.read(rows))
        output.append(dict(requested_bias=bias, observed=result["metrics"]["mean"], status=result["status"],
                           excursion_count=len(result["excursions"])))
    return output


def responses(count, seed, candidates):
    """Replay the same actuations with deliberate instrument noise levels."""
    if not isinstance(candidates, list) or not 1 <= len(candidates) <= 8:
        raise ValueError("observe 1–8 noise settings")
    model = Transfer.read(dict(version="reference", slope=0.5))
    regime = Regime.read(REGIME)
    reference = list(simulated(count, seed))
    output = []
    for index, scale in enumerate(candidates):
        if type(scale) not in (int, float) or not 0 <= scale <= 10:
            raise ValueError("noise scale must be in [0,10]")
        gen = Random(seed + 405)
        aliases = []
        jitters = []
        for pulse in reference:
            if pulse["channel"] != "sample":
                aliases.append(pulse)
            else:
                amount = gen.choice((-1.0, 1.0)) * scale
                observed = max(0, pulse["observed"] + amount)
                aliases.append(pulse | {"observed": observed})
                if pulse["quality"] > 0:
                    jitters.append(observed - pulse["observed"])
        report = assess(regime, model, Recording.read(aliases))
        output.append(dict(case=index, noise=scale, verdict=report["status"], metrics=report["metrics"],
                           realized_offset=fsum(jitters) / len(jitters) if jitters else None))
    return output


def bench_curve(count, seed, repeats, stages=3):
    if type(stages) is not int or not 2 <= stages <= 6 or count * 2 ** (stages-1) > 250000:
        raise ValueError("unsupported replay size range")
    output = []
    for step in range(stages):
        run = bench(count * 2 ** step, seed, repeats)
        output.append(run | {"peak_bytes_per_row": run["peak_bytes"] / run["rows"],
                             "p95_ns_per_row": run["p95_ms"] * 1e6 / run["rows"]})
    return output


def translation(count, seed, bias, offset):
    origin = Transfer.read(dict(version="origin", slope=0.5))
    lifted = Transfer.read(dict(version="lifted", slope=0.5, intercept=offset))
    regime = Regime.read(REGIME)
    first = assess(regime, origin, Recording.read(list(simulated(count, seed, bias=bias))))
    second = assess(regime, lifted, Recording.read(list(simulated(count, seed, bias=bias, offset=offset))))
    return {"before": first["metrics"], "after": second["metrics"], "status_before": first["status"],
            "status_after": second["status"], "offset": offset}
