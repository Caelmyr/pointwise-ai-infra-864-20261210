from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from vibe_review.desk import Desk
from vibe_review.diagnostics.recording import REGIME, example


def fitted(desk):
    desk.call("/regimes/register", REGIME)
    desk.call("/models/save", dict(version="reference", slope=0.5))
    desk.call("/models/install", dict(fixture="bench-4", epoch=3, version="reference"))


class LocalDesk(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.path = Path(scratch.name) / "vibration.sqlite3"
        with closing(Desk(self.path)) as desk:
            fitted(desk)

    def call(self, path, **body):
        with closing(Desk(self.path)) as desk:
            return desk.call(path, body)

    def review(self, rows=None):
        return self.call("/review/run", fixture="bench-4", epoch=3, pulses=example() if rows is None else rows)

    def job(self, name="work-a", kind="piece"):
        assessment = self.review()["id"]
        return self.call("/work/open", id=name, assessment=assessment, kind=kind, shift="day", operator="tess")
