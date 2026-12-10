"""Fixture register and review settings."""

from dataclasses import asdict, dataclass
import json

from ..sensing import natural, real, text


@dataclass(frozen=True, slots=True)
class Regime:
    fixture: str
    epoch: int
    specimen: str
    limit: float
    min_pulses: int
    time_span: int
    mounting: str

    @classmethod
    def read(cls, doc):
        fixture = text(doc.get("fixture"), "fixture")
        epoch = natural(doc.get("epoch"), "epoch")
        specimen = text(doc.get("specimen"), "specimen")
        limit = real(doc.get("limit", 1), "limit")
        min_pulses = natural(doc.get("min_pulses", 2), "min_pulses")
        time_span = natural(doc.get("time_span", 10), "time_span")
        mounting = text(doc.get("mounting", "standard"), "mounting")
        if limit <= 0 or min_pulses < 1 or time_span < 1:
            raise ValueError("regime thresholds must be positive")
        return cls(fixture, epoch, specimen, limit, min_pulses, time_span, mounting)

    def wire(self):
        return asdict(self)


class Regimes:
    def __init__(self, conn):
        self.db = conn
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS regimes(
                fixture TEXT NOT NULL, epoch INTEGER NOT NULL, settings TEXT NOT NULL,
                PRIMARY KEY (fixture,epoch)
            );
        """)

    def record(self, regime):
        config = json.dumps(regime.wire(), sort_keys=True)
        with self.db:
            row = self.db.execute("SELECT settings FROM regimes WHERE fixture=? AND epoch=?",
                                  (regime.fixture, regime.epoch)).fetchone()
            if row:
                if row[0] != config:
                    raise ValueError("mounting epoch already registered with different details")
            else:
                self.db.execute("INSERT INTO regimes VALUES(?,?,?)", (regime.fixture, regime.epoch, config))
        return regime.wire()

    def get(self, fixture, epoch):
        row = self.db.execute("SELECT settings FROM regimes WHERE fixture=? AND epoch=?", (fixture, epoch)).fetchone()
        if row is None:
            raise KeyError("fixture epoch not registered")
        return Regime.read(json.loads(row[0]))

    def current(self, fixture):
        row = self.db.execute("SELECT settings FROM regimes WHERE fixture=? ORDER BY epoch DESC LIMIT 1", (fixture,)).fetchone()
        if row is None:
            raise KeyError("fixture not registered")
        return Regime.read(json.loads(row[0]))

    def history(self, fixture):
        rows = self.db.execute("SELECT settings FROM regimes WHERE fixture=? ORDER BY epoch", (fixture,))
        return [json.loads(row[0]) for row in rows]
