"""Pulse samples exported by the vibration test bench."""

from dataclasses import asdict, dataclass
from math import fsum


def text(value, field):
    if not isinstance(value, str) or not 1 <= len(value) <= 64 or any(ord(c) < 32 for c in value):
        raise ValueError(f"invalid {field}")
    return value


def natural(value, field):
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError(f"{field} must be a nonnegative 63-bit integer")
    return value


def real(value, field, limit=1e8):
    if type(value) not in (int, float) or not -limit <= value <= limit:
        raise ValueError(f"{field} must be a finite number within ±{limit:g}")
    return float(value)


@dataclass(frozen=True, slots=True)
class Pulse:
    key: str
    fixture: str
    specimen: str
    epoch: int
    tick: int
    channel: str
    command: float
    observed: float
    quality: float
    units: str

    @classmethod
    def read(cls, record):
        if not isinstance(record, dict):
            raise ValueError("pulse must be an object")
        key = text(record.get("key"), "pulse key")
        fixture = text(record.get("fixture"), "fixture")
        specimen = text(record.get("specimen"), "specimen")
        epoch = natural(record.get("epoch"), "epoch")
        tick = natural(record.get("tick"), "tick")
        channel = record.get("channel")
        if channel not in ("drive", "sample"):
            raise ValueError("channel must be drive or sample")
        command = real(record.get("command"), "command")
        observed = real(record.get("observed"), "observed")
        quality = real(record.get("quality", 1), "quality", 1)
        if quality < 0 or command < 0 or observed < 0:
            raise ValueError("pulse envelopes and confidence must be nonnegative")
        units = record.get("units", "relative")
        if units not in ("relative", "milli"):
            raise ValueError("unexpected envelope units")
        factor = 0.001 if units == "milli" else 1.0
        return cls(key, fixture, specimen, epoch, tick, channel, command * factor,
                   observed * factor, quality, "relative")

    def wire(self):
        return asdict(self)

    @property
    def identity(self):
        return self.key, self.fixture, self.specimen, self.epoch, self.channel


def coverage(pulses):
    channels = {"drive": [], "sample": []}
    for pulse in pulses:
        channels[pulse.channel].append(pulse)
    report = {}
    for label, rows in channels.items():
        ticks = [row.tick for row in rows if row.quality > 0]
        report[label] = dict(available=len(ticks), count=len(rows), lo=min(ticks, default=None),
                             hi=max(ticks, default=None), quality=fsum(row.quality for row in rows))
    return report
