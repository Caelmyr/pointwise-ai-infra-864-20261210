"""Schedule a bench follow-up and save its disposition.

A work order is bound at reservation time to the assessment's mounting scope
(fixture, epoch, specimen). Returns are always audited against that original
ownership, never against whatever mounting is currently registered, so a
re-mounted fixture or a same-named specimen in a new epoch cannot be rewritten
by an old ticket. One reservation consumes one machine-time slot per fixture and
shift; retries and restarts reuse the same order and never spend the slot twice.
"""

import json

from ..sensing import text
from .reservation import SWEEP, sweep_evidence_ok
from .returning import result_document


class Board:
    def __init__(self, db, reviews, regimes):
        self.db = db
        self.reviews = reviews
        self.regimes = regimes
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS jobs(
                id TEXT PRIMARY KEY, parent TEXT NOT NULL REFERENCES assessments(id),
                kind TEXT NOT NULL, shift TEXT NOT NULL, responsible TEXT NOT NULL,
                return_body TEXT, updated_epoch INTEGER,
                fixture TEXT NOT NULL, owned_epoch INTEGER NOT NULL,
                owned_specimen TEXT NOT NULL, requirement TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS machine_quota(
                fixture TEXT NOT NULL, shift TEXT NOT NULL, job TEXT NOT NULL,
                PRIMARY KEY(fixture, shift));
            CREATE TABLE IF NOT EXISTS disposition(
                fixture TEXT NOT NULL, epoch INTEGER NOT NULL, specimen TEXT NOT NULL,
                status TEXT NOT NULL, job TEXT NOT NULL REFERENCES jobs(id),
                PRIMARY KEY(fixture,epoch,specimen));
        """)
        # Migrate desks created before ownership scoping existed.
        columns = {row[1] for row in self.db.execute("PRAGMA table_info(jobs)")}
        for name, ddl in (
            ("fixture", "ALTER TABLE jobs ADD COLUMN fixture TEXT"),
            ("owned_epoch", "ALTER TABLE jobs ADD COLUMN owned_epoch INTEGER"),
            ("owned_specimen", "ALTER TABLE jobs ADD COLUMN owned_specimen TEXT"),
            ("requirement", "ALTER TABLE jobs ADD COLUMN requirement TEXT"),
        ):
            if name not in columns:
                self.db.execute(ddl)
        self.db.execute("CREATE TABLE IF NOT EXISTS machine_quota("
                        "fixture TEXT NOT NULL, shift TEXT NOT NULL, job TEXT NOT NULL, "
                        "PRIMARY KEY(fixture, shift))")

    def open(self, identity, assessment, kind, shift, operator):
        identity = text(identity, "work order")
        shift = text(shift, "shift")
        operator = text(operator, "operator")
        if kind not in ("sweep", "piece"):
            raise ValueError("unknown follow-up action")
        report = self.reviews.get(assessment)
        if report["status"] != "review":
            raise ValueError("a review assessment is needed")
        scope = report["regime"]
        requirement = json.dumps(dict(
            kind=kind,
            fixture=scope["fixture"], epoch=scope["epoch"], specimen=scope["specimen"],
            min_amplitudes=2 if kind == SWEEP else 1,
            needs_two_channel=kind == SWEEP,
            needs_independent_instrument=kind == "piece",
        ), sort_keys=True)
        contents = (identity, assessment, kind, shift, operator)
        with self.db:
            row = self.db.execute("SELECT id,parent,kind,shift,responsible FROM jobs WHERE id=?",
                                  (identity,)).fetchone()
            if row is not None and tuple(row) != contents:
                raise ValueError("work order already reserved with different data")
            existing = self.db.execute("SELECT job FROM machine_quota WHERE fixture=? AND shift=?",
                                       (scope["fixture"], shift)).fetchone()
            if existing is not None and existing[0] != identity:
                raise ValueError("machine slot for this fixture and shift is already consumed")
            self.db.execute("INSERT OR IGNORE INTO jobs VALUES(?,?,?,?,?,NULL,NULL,?,?,?,?)",
                            contents + (scope["fixture"], scope["epoch"], scope["specimen"], requirement))
            self.db.execute("INSERT OR IGNORE INTO machine_quota VALUES(?,?,?)",
                            (scope["fixture"], shift, identity))
        return self.get(identity)

    def get(self, identity):
        row = self.db.execute("SELECT * FROM jobs WHERE id=?", (identity,)).fetchone()
        if row is None:
            raise KeyError("work order unavailable")
        (identity, parent, kind, shift, responsible, result, epoch,
         fixture, owned_epoch, owned_specimen, requirement) = row
        if fixture is None:  # row written before ownership scoping was persisted
            origin = self.reviews.get(parent)["regime"]
            fixture, owned_epoch, owned_specimen = origin["fixture"], origin["epoch"], origin["specimen"]
            requirement = json.dumps(dict(
                kind=kind, fixture=fixture, epoch=owned_epoch, specimen=owned_specimen,
                min_amplitudes=2 if kind == SWEEP else 1,
                needs_two_channel=kind == SWEEP, needs_independent_instrument=kind == "piece"),
                sort_keys=True)
        return dict(id=identity, parent=parent, kind=kind, shift=shift, operator=responsible,
                    result=json.loads(result) if result is not None else None,
                    updated_epoch=epoch,
                    scope=dict(fixture=fixture, epoch=owned_epoch, specimen=owned_specimen),
                    requirement=json.loads(requirement) if isinstance(requirement, str) else requirement)

    def receive(self, identity, operator, data, evidence=None):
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
            scope = job["scope"]
            requirement = job["requirement"]
            self._validate_evidence(job["kind"], body, requirement, evidence, scope)
            status = "cleared" if body["verdict"] == "within-limit" else "hold"
            # The ticket only ever acts on its original mounting scope, even when
            # the fixture has since been remounted under a newer epoch.
            self.db.execute("UPDATE jobs SET return_body=?, updated_epoch=? WHERE id=?",
                            (serialized, scope["epoch"], identity))
            self.db.execute("INSERT OR REPLACE INTO disposition VALUES(?,?,?,?,?)",
                            (scope["fixture"], scope["epoch"], scope["specimen"], status, identity))
        return self.get(identity)

    def _validate_evidence(self, kind, body, requirement, evidence, scope):
        if requirement["fixture"] != scope["fixture"] or requirement["epoch"] != scope["epoch"] \
                or requirement["specimen"] != scope["specimen"]:
            raise ValueError("return scope does not match the reserved mounting ownership")
        if kind == "piece":
            if not body["independent"]:
                raise ValueError("piece retest requires an independent acceptance instrument")
            if not body["values"]:
                raise ValueError("piece retest requires measured envelope readings")
            return
        if body["capture"] is None and not body["values"] and evidence is None:
            raise ValueError("return requires measured evidence, not approval text")
        if body["capture"] is None:
            raise ValueError("sweep return must cite the archived evidence capture")
        if evidence is None:
            raise ValueError("sweep return needs conflict-free two-channel evidence at two amplitudes")
        observed_scope = evidence.get("scope", {})
        if (observed_scope.get("fixture"), observed_scope.get("epoch"), observed_scope.get("specimen")) != (
                scope["fixture"], scope["epoch"], scope["specimen"]):
            raise ValueError("sweep evidence belongs to a different mounting epoch")
        if not sweep_evidence_ok(evidence):
            raise ValueError("sweep return needs conflict-free two-channel evidence at two amplitudes")
        within = evidence.get("conclusion") != "specimen-deviation"
        if (body["verdict"] == "within-limit") != within:
            raise ValueError("return verdict contradicts the measured two-channel evidence")

    def disposition(self, fixture, epoch):
        rows = self.db.execute("SELECT specimen,status,job FROM disposition WHERE fixture=? AND epoch=?",
                               (fixture, epoch))
        return [dict(specimen=specimen, status=status, job=job) for specimen, status, job in rows]

    def shift(self, code):
        rows = self.db.execute("SELECT id FROM jobs WHERE shift=? ORDER BY id", (code,))
        return [self.get(identity) for identity, in rows]

    def quota(self, fixture, shift):
        row = self.db.execute("SELECT job FROM machine_quota WHERE fixture=? AND shift=?",
                              (fixture, shift)).fetchone()
        return dict(fixture=fixture, shift=shift, consumed=row is not None, job=row[0] if row else None)
