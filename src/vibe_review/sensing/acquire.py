"""Load the raw pulse envelopes and isolate rejected rows with provenance."""

from collections import Counter
import csv
from math import fsum

from .pulses import Pulse, coverage


class Recording:
    def __init__(self):
        self._seen = {}
        self.issues = []
        self.replayed = 0

    def add(self, raw, line):
        try:
            pulse = Pulse.read(raw)
            previous = self._seen.get(pulse.identity)
            if previous is None:
                self._seen[pulse.identity] = pulse
            elif previous == pulse:
                self.replayed += 1
            else:
                raise ValueError("changed content for the same pulse channel")
        except ValueError as exc:
            self.issues.append(dict(line=line, cause=str(exc)))

    @classmethod
    def read(cls, rows):
        if not isinstance(rows, list):
            raise ValueError("pulses must be an array")
        recording = cls()
        for line, record in enumerate(rows, 1):
            recording.add(record, line)
        return recording

    @classmethod
    def csv(cls, stream):
        columns = ["key", "fixture", "specimen", "epoch", "tick", "channel", "command", "observed", "quality", "units"]
        reader = csv.DictReader(stream, strict=True)
        if reader.fieldnames != columns:
            raise ValueError("unexpected recording columns")
        recording = cls()
        for row in reader:
            try:
                if None in row or any(value is None for value in row.values()):
                    raise ValueError("incomplete row")
                for key in ("epoch", "tick"):
                    row[key] = int(row[key])
                for key in ("command", "observed", "quality"):
                    row[key] = float(row[key])
            except ValueError as exc:
                recording.issues.append(dict(line=reader.line_num, cause=str(exc)))
                continue
            recording.add(row, reader.line_num)
        return recording

    def select(self, fixture=None, specimen=None, epoch=None, start=0, stop=2**63):
        if not 0 <= start <= stop:
            raise ValueError("invalid time interval")
        return tuple(pulse for pulse in self._seen.values() if start <= pulse.tick < stop
                     and (fixture is None or pulse.fixture == fixture)
                     and (specimen is None or pulse.specimen == specimen)
                     and (epoch is None or pulse.epoch == epoch))

    def report(self):
        pulses = self.select()
        groups = Counter((pulse.fixture, pulse.epoch) for pulse in pulses)
        return dict(issues=list(self.issues), replayed=self.replayed, channels=coverage(pulses),
                    active=sum(pulse.quality > 0 for pulse in pulses), quality=fsum(pulse.quality for pulse in pulses),
                    scopes=[dict(fixture=fixture, epoch=epoch, pulses=count)
                            for (fixture, epoch), count in sorted(groups.items())])


def clocks(recording, channel, jump):
    """Report jumps and duplicate ticks per recorded scope."""
    if channel not in ("drive", "sample") or type(jump) is not int or jump < 1:
        raise ValueError("scope requires a pulse channel and a positive tick jump")
    groups = {}
    for pulse in recording.select():
        if pulse.channel != channel:
            continue
        key = pulse.fixture, pulse.epoch, pulse.specimen
        groups.setdefault(key, []).append((pulse.tick, pulse.key))
    report = []
    for scope, events in sorted(groups.items()):
        ordered = sorted(events)
        gaps = []
        duplicates = []
        for (last, a), (now, b) in zip(ordered, ordered[1:]):
            if now == last:
                duplicates.append(dict(tick=now, older=a, newer=b))
            if now - last > jump:
                gaps.append(dict(start=last, stop=now, missing=now-last-1))
        fixture, epoch, specimen = scope
        report.append(dict(fixture=fixture, epoch=epoch, specimen=specimen,
                           count=len(events), gaps=gaps, overlaps=duplicates))
    return report
