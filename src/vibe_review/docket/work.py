"""Schedule a bench follow-up and save its disposition."""

import json

from ..sensing import text
from .returning import result_document


class Board:
    def __init__(self, db, reviews, regimes):
        self.db = db
        self.reviews = reviews
        self.regimes = regimes
        db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES assessments(id),
                kind TEXT NOT NULL, shift TEXT NOT NULL, responsible TEXT NOT NULL,
                return_body TEXT, updated_epoch INTEGER);
            CREATE TABLE IF NOT EXISTS disposition(
                fixture TEXT NOT NULL, epoch INTEGER NOT NULL, specimen TEXT NOT NULL,
                status TEXT NOT NULL, job TEXT NOT NULL REFERENCES jobs(id),
                PRIMARY KEY(fixture,epoch,specimen));
        """)

    def open(self, identity, assessment, kind, shift, operator):
        identity = text(identity, "work order")
        shift = text(shift, "shift")
        operator = text(operator, "operator")
        if kind not in ("sweep", "piece"):
            raise ValueError("unknown follow-up action")
        report = self.reviews.get(assessment)
        if report["status"] != "review":
            raise ValueError("a review assessment is needed")
        contents = (identity, assessment, kind, shift, operator)
        with self.db:
            row = self.db.execute("SELECT id,parent,kind,shift,responsible FROM jobs WHERE id=?", (identity,)).fetchone()
            if row is not None and tuple(row) != contents:
                raise ValueError("work order already reserved with different data")
            self.db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,NULL,NULL)", contents)
        return self.get(identity)

    def get(self, identity):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (identity,)).fetchone()
        if row is None:
            raise KeyError("work order unavailable")
        identity, parent, kind, shift, responsible, result, epoch = row
        return dict(id=identity, parent=parent, kind=kind, shift=shift, operator=responsible,
                    result=json.loads(result) if result is not None else None, updated_epoch=epoch)

    def receive(self, identity, operator, data):
        body = result_document(data)
        serialized = json.dumps(body, sort_keys=True)
        with self.db:
            job = self.get(identity)
            if job["operator"] != operator:
                raise ValueError("result belongs to another operator")
            if job["result"] is not None:
                if job["result"] != body:
                    raise ValueError("previous return has different content")
                return job
            origin = self.reviews.get(job["parent"])["regime"]
            current = self.regimes.current(origin["fixture"])
            status = "cleared" if body["verdict"] == "within-limit" else "hold"
            self.db.execute("UPDATE jobs SET return_body=?, updated_epoch=? WHERE id=?",
                            (serialized, current.epoch, identity))
            self.db.execute("INSERT OR REPLACE INTO disposition VALUES(?,?,?,?,?)",
                            (current.fixture, current.epoch, current.specimen, status, identity))
        return self.get(identity)

    def disposition(self, fixture, epoch):
        rows = self.db.execute("SELECT specimen,status,job FROM disposition WHERE fixture=? AND epoch=?", (fixture, epoch))
        return [dict(specimen=specimen, status=status, job=job) for specimen, status, job in rows]

    def shift(self, code):
        rows = self.db.execute("SELECT id FROM jobs WHERE shift=? ORDER BY id", (code,))
        return [self.get(identity) for identity, in rows]
