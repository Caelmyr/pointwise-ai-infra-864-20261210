"""Summaries for a small holdout where the whole residual trace is available."""

from math import fsum, isfinite


def quantiles(readings, probabilities):
    if not isinstance(probabilities, list) or any(type(p) not in (int, float) or not 0 <= p <= 1 for p in probabilities):
        raise ValueError("quantiles must be probabilities")
    active = [(value, mass) for value, mass in readings if mass > 0]
    active.sort()
    quantiles_found = [dict(probability=p, residual=None) for p in probabilities]
    if not active:
        return dict(count=0, mass=0, quantiles=quantiles_found)
    total = fsum(mass for _, mass in active)
    requested = sorted(range(len(probabilities)), key=probabilities.__getitem__)
    head = 0
    cumulative = active[0][1]
    for index in requested:
        target = probabilities[index] * total
        while target > cumulative and head < len(active)-1:
            head += 1
            cumulative += active[head][1]
        quantiles_found[index]["residual"] = active[head][0]
    return dict(count=len(active), mass=total, quantiles=quantiles_found)


def exceedances(readings, thresholds):
    if (not isinstance(thresholds, list)
            or any(type(t) not in (int, float) or not isfinite(t) or t < 0 for t in thresholds)):
        raise ValueError("thresholds must be finite and nonnegative")
    if len(thresholds) > 100:
        raise ValueError("too many exceedance thresholds")
    active = [(value, weight) for value, weight in readings if weight > 0]
    total = fsum(weight for _, weight in active)
    bands = []
    for threshold in thresholds:
        low = [(value, weight) for value, weight in active if value < -threshold]
        high = [(value, weight) for value, weight in active if value > threshold]
        lower_mass = fsum(weight for _, weight in low)
        upper_mass = fsum(weight for _, weight in high)
        proportion = (lower_mass + upper_mass) / total if total else None
        bands.append(dict(threshold=threshold, below=len(low), above=len(high),
                          below_weight=lower_mass, above_weight=upper_mass, fraction=proportion))
    return bands
