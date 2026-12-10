"""Save raw recordings so the bench operator can reopen them for review."""

from hashlib import sha256
import json

from .acquire import Recording
from .pulses import text


def encoded(content):
    return json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


class Archive:
    def __init__(self, db):
        self.db = db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS captures (
                capture TEXT PRIMARY KEY, fixture TEXT NOT NULL, specimen TEXT NOT NULL,
                epoch INTEGER NOT NULL, digest TEXT NOT NULL, content TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS capture_filter ON captures(fixture,epoch,capture);
        """)

    def save(self, name, source):
        name = text(name, "recording capture")
        pulses = source.select()
        if not pulses or source.issues:
            raise ValueError("only complete, nonempty recordings may be archived")
        membership = {(pulse.fixture, pulse.specimen, pulse.epoch) for pulse in pulses}
        if len(membership) != 1:
            raise ValueError("recordings must belong to a single bench mounting")
        fixture, specimen, epoch = next(iter(membership))
        canonical = [pulse.wire() for pulse in sorted(pulses, key=lambda item: (item.tick, item.key, item.channel))]
        content = encoded(canonical)
        digest = sha256(content.encode()).hexdigest()
        with self.db:
            old = self.db.execute("SELECT digest FROM captures WHERE capture=?", (name,)).fetchone()
            if old is not None and old[0] != digest:
                raise ValueError("recording capture identity already used")
            self.db.execute("INSERT OR IGNORE INTO captures VALUES (?,?,?,?,?,?)",
                            (name, fixture, specimen, epoch, digest, content))
        return dict(id=name, fixture=fixture, specimen=specimen, epoch=epoch, digest=digest, count=len(canonical))

    def get(self, name):
        row = self.db.execute("SELECT digest,content FROM captures WHERE capture=?", (name,)).fetchone()
        if row is None:
            raise KeyError("raw recording was not found")
        expected, content = row
        if expected != sha256(content.encode()).hexdigest():
            raise ValueError("raw recording digest mismatch")
        return Recording.read(json.loads(content))

    def between(self, fixture, first, last, limit=100):
        if not 0 <= first <= last or type(limit) is not int or not 1 <= limit <= 500:
            raise ValueError("invalid recording list bounds")
        rows = self.db.execute("""
            SELECT capture,specimen,epoch,digest FROM captures
            WHERE fixture=? AND epoch>=? AND epoch<? ORDER BY epoch,capture LIMIT ?
        """, (fixture, first, last, limit))
        return [dict(id=name, specimen=specimen, epoch=epoch, digest=digest) for name, specimen, epoch, digest in rows]
