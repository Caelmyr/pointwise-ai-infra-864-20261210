"""Persist review records and make scoped results available for follow-up."""

import hashlib
import json


def canonical(report):
    return json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Reviews:
    def __init__(self, db):
        self.db = db
        db.executescript("""
            CREATE TABLE IF NOT EXISTS assessments(
                id TEXT PRIMARY KEY, fixture TEXT NOT NULL, epoch INTEGER NOT NULL, specimen TEXT NOT NULL,
                result TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS assess_scope ON assessments(fixture,epoch,specimen,id);
        """)

    def put(self, report):
        scope = report["regime"]
        document = canonical(report)
        identity = hashlib.blake2b(document.encode(), digest_size=24).hexdigest()
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO assessments VALUES(?,?,?,?,?,?)",
                            (identity, scope["fixture"], scope["epoch"], scope["specimen"], report["status"], document))
        return identity

    def get(self, identity):
        row = self.db.execute("SELECT payload FROM assessments WHERE id=?", (identity,)).fetchone()
        if row is None:
            raise KeyError("no such assessment")
        document = row[0]
        if hashlib.blake2b(document.encode(), digest_size=24).hexdigest() != identity:
            raise ValueError("assessment integrity check failed")
        return json.loads(document)

    def find(self, fixture, epoch, after="", status=None, limit=60):
        if type(limit) is not int or not 1 <= limit <= 300:
            raise ValueError("assessment page must contain 1–300 items")
        rows = self.db.execute("""
            SELECT id,specimen,result FROM assessments
            WHERE fixture=? AND epoch=? AND id>? AND (? IS NULL OR result=?) ORDER BY id LIMIT ?
        """, (fixture, epoch, after, status, status, limit))
        return [dict(id=identity, specimen=specimen, status=result) for identity, specimen, result in rows]

    def state_counts(self, fixture):
        rows = self.db.execute("SELECT epoch,result,count(*) FROM assessments WHERE fixture=? GROUP BY epoch,result ORDER BY epoch,result",
                               (fixture,))
        summary = {}
        for epoch, result, count in rows:
            summary.setdefault(epoch, {})[result] = count
        return [dict(epoch=epoch, statuses=counts) for epoch, counts in summary.items()]

    def verify(self, identity, epoch, specimen):
        report = self.get(identity)
        scope = report["regime"]
        return dict(identity=identity, matches=(epoch, specimen) == (scope["epoch"], scope["specimen"]),
                    registered_epoch=scope["epoch"], registered_specimen=scope["specimen"])
