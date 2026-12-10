"""Record calibrated transfer versions and choose the default by installation epoch."""

import json

from .transfer import Transfer


class Models:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS models(version TEXT PRIMARY KEY, payload TEXT NOT NULL, fit TEXT);
            CREATE TABLE IF NOT EXISTS installed(fixture TEXT NOT NULL, epoch INTEGER NOT NULL,
                version TEXT NOT NULL REFERENCES models(version), PRIMARY KEY(fixture,epoch));
        """)

    def add(self, model, details=None):
        serialized = json.dumps(model.wire(), sort_keys=True)
        with self.db:
            row = self.db.execute("SELECT payload FROM models WHERE version=?", (model.version,)).fetchone()
            if row is not None and row[0] != serialized:
                raise ValueError("transfer version is immutable")
            self.db.execute("INSERT OR IGNORE INTO models VALUES(?,?,?)",
                            (model.version, serialized, json.dumps(details) if details is not None else None))
        return model.wire()

    def get(self, version):
        row = self.db.execute("SELECT payload FROM models WHERE version=?", (version,)).fetchone()
        if row is None:
            raise KeyError("transfer version is unknown")
        return Transfer.read(json.loads(row[0]))

    def receipt(self, version):
        row = self.db.execute("SELECT payload,fit FROM models WHERE version=?", (version,)).fetchone()
        if row is None:
            raise KeyError("transfer version is unknown")
        return dict(model=json.loads(row[0]), calibration=json.loads(row[1]) if row[1] is not None else None)

    def install(self, fixture, epoch, version):
        self.get(version)
        with self.db:
            row = self.db.execute("SELECT version FROM installed WHERE fixture=? AND epoch=?", (fixture, epoch)).fetchone()
            if row is not None and row[0] != version:
                raise ValueError("installation epoch is already bound")
            self.db.execute("INSERT OR IGNORE INTO installed VALUES(?,?,?)", (fixture, epoch, version))
        return dict(fixture=fixture, epoch=epoch, version=version)

    def installed(self, fixture, epoch):
        row = self.db.execute("SELECT version FROM installed WHERE fixture=? AND epoch<=? ORDER BY epoch DESC LIMIT 1",
                              (fixture, epoch)).fetchone()
        if row is None:
            raise KeyError("no transfer model for the requested fixture epoch")
        return self.get(row[0])

    def family(self, fixture):
        rows = self.db.execute("SELECT epoch,version FROM installed WHERE fixture=? ORDER BY epoch", (fixture,))
        return [dict(epoch=epoch, version=version) for epoch, version in rows]


def residual_reduction(model, older, newer):
    from ..envelopes import scan
    old, new = [scan((model.residual(pulse), pulse.quality) for pulse in rows if pulse.channel == "sample")
                for rows in (older, newer)]
    if old["mean"] is None or new["mean"] is None:
        return dict(before=old, after=new, mean_change=None, rms_change=None)
    return dict(before=old, after=new, mean_change=new["mean"] - old["mean"], rms_change=new["rms"] - old["rms"])
