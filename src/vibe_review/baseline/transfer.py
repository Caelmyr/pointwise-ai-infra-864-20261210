"""Versioned transfer baseline for vibration envelopes."""

from dataclasses import asdict, dataclass
from math import fsum

from ..sensing import real, text


@dataclass(frozen=True, slots=True)
class Transfer:
    version: str
    slope: float
    intercept: float
    reference: float
    floor: float

    @classmethod
    def read(cls, doc):
        version = text(doc.get("version"), "model version")
        slope = real(doc.get("slope"), "slope", 1000)
        intercept = real(doc.get("intercept", 0), "intercept")
        reference = real(doc.get("reference", 0), "reference")
        floor = real(doc.get("floor", 0), "floor")
        if slope < 0 or floor < 0:
            raise ValueError("model slope and floor must be nonnegative")
        return cls(version, slope, intercept, reference, floor)

    def wire(self):
        return asdict(self)

    def estimate(self, drive):
        return max(self.floor, self.intercept + (drive - self.reference) * self.slope)

    def residual(self, pulse):
        return pulse.observed - self.estimate(pulse.command)


def fit(version, pulses):
    data = [pulse for pulse in pulses if pulse.channel == "sample" and pulse.quality > 0]
    if len(data) < 2:
        raise ValueError("calibration requires at least two sample pulses")
    mass = fsum(item.quality for item in data)
    origin = data[0].command
    baseline = data[0].observed
    xm = fsum((item.command - origin) * item.quality for item in data) / mass
    ym = fsum((item.observed - baseline) * item.quality for item in data) / mass
    dxx = fsum(item.quality * ((item.command - origin) - xm) ** 2 for item in data)
    if dxx < 1e-16 * mass:
        raise ValueError("calibration stimuli have insufficient spread")
    dxy = fsum(item.quality * ((item.command - origin) - xm) * ((item.observed - baseline) - ym)
               for item in data)
    model = Transfer.read(dict(version=version, slope=dxy / dxx, intercept=baseline + ym, reference=origin + xm))
    losses = [model.residual(item) ** 2 * item.quality for item in data]
    return model, dict(weight=mass, used=len(data), training_power=fsum(losses) / mass)


def predictions(model, pulses):
    for sample in pulses:
        if sample.channel == "sample":
            expected = model.estimate(sample.command)
            yield dict(key=sample.key, tick=sample.tick, command=sample.command, observed=sample.observed,
                       predicted=expected, residual=sample.observed - expected, weight=sample.quality)


def candidates(models, pulses):
    """Rank calibrated versions against one controlled set of held-out observations."""
    from ..envelopes import scan

    if not models:
        raise ValueError("provide at least one baseline version")
    tested = []
    for model in models:
        residual = list(predictions(model, pulses))
        stats = scan((point["residual"], point["weight"]) for point in residual)
        if stats["count"]:
            floor = sum(point["weight"] > 0 and point["predicted"] == model.floor for point in residual)
            tested.append(dict(version=model.version, metrics=stats, floor_count=floor))
    tested.sort(key=lambda row: (row["metrics"]["rms"], row["version"]))
    return {"inspected": len(models), "effort": len(pulses), "versions": tested,
            "best": tested[0]["version"] if tested else None}


def holdout(model_version, recording, cutoff, fixture=None):
    if type(cutoff) is not int or cutoff < 1:
        raise ValueError("calibration cutoff must be an integer greater than zero")
    if recording.issues:
        raise ValueError("holdout requires a clean recording")
    first = recording.select(fixture=fixture, stop=cutoff)
    later = recording.select(fixture=fixture, start=cutoff)
    model, receipt = fit(model_version, first)
    checked = candidates([model], later)
    return dict(cutoff=cutoff, model=model.wire(), calibration=receipt, validation=checked)


def profile(model, commands):
    if not isinstance(commands, list) or not 1 <= len(commands) <= 1000:
        raise ValueError("profile needs 1–1000 drive amplitudes")
    points = []
    previous = None
    for raw in commands:
        amplitude = real(raw, "drive amplitude")
        if amplitude < 0:
            raise ValueError("drive amplitude must not be negative")
        reading = model.estimate(amplitude)
        if previous is not None and previous["command"] != amplitude:
            gain = (reading - previous["predicted"]) / (amplitude - previous["command"])
        else:
            gain = None
        current = dict(command=amplitude, predicted=reading, on_floor=reading == model.floor, gain=gain)
        points.append(current)
        previous = current
    return dict(version=model.version, points=points)
