"""Persistent vibration review desk and JSON service."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3

from .baseline import Models, Transfer, candidates, fit, holdout, profile, residual_reduction
from .envelopes import exceedances, quantiles
from .docket import Board, place_intervals, return_summary, slot_usage
from .regimes import Regime, Regimes, compare_programs, fixture_spans, phase_check, regime_transitions
from .reports import Reviews, assess, chronology, compare, csv_trace, excursion_log, spread_history, table
from .sensing import Archive, Recording, clocks


class Desk:
    def __init__(self, database):
        if str(database) != ":memory:":
            Path(database).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(database)
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.execute("PRAGMA journal_mode=WAL")
        self.archive = Archive(self.db)
        self.regimes = Regimes(self.db)
        self.models = Models(self.db)
        self.reviews = Reviews(self.db)
        self.board = Board(self.db, self.reviews, self.regimes)
        self.routes = {
            "/regimes/register": lambda d: self.regimes.record(Regime.read(d)),
            "/regimes/history": self.regime_history,
            "/regimes/program-diff": lambda d: compare_programs(d["before"], d["after"]),
            "/recording/save": lambda d: self.archive.save(d["id"], Recording.read(d["pulses"])),
            "/recording/list": self.recording_list,
            "/recording/get": self.raw_recording,
            "/recording/clocks": lambda d: clocks(Recording.read(d["pulses"]), d["channel"], d["jump"]),
            "/recording/phases": lambda d: phase_check(Recording.read(d["pulses"]).select(), d["expected"]),
            "/models/save": lambda d: self.models.add(Transfer.read(d)),
            "/models/calibrate": self.calibrate,
            "/models/install": self.install,
            "/models/receipt": lambda d: self.models.receipt(d["version"]),
            "/models/profile": lambda d: profile(self.models.get(d["version"]), d["commands"]),
            "/models/compare": self.compare_models,
            "/models/holdout": lambda d: holdout(d["version"], Recording.read(d["pulses"]), d["cutoff"], d.get("fixture")),
            "/review/run": self.review,
            "/review/get": lambda d: self.reviews.get(d["id"]),
            "/review/list": self.find_reviews,
            "/review/compare": lambda d: compare(self.reviews.get(d["before"]), self.reviews.get(d["after"])),
            "/review/summary": lambda d: self.reviews.state_counts(d["fixture"]),
            "/review/history": lambda d: spread_history([self.reviews.get(i) for i in d["ids"]], d.get("min_count", 2)),
            "/review/deviations": self.deviations,
            "/review/csv": self.export_review,
            "/review/quantiles": self.quantiles,
            "/review/chronology": lambda d: chronology(self.reviews.get(d["id"]), d["gap"]),
            "/work/open": self.open_work,
            "/work/return": lambda d: self.board.receive(d["id"], d["operator"], d["result"]),
            "/work/disposition": lambda d: self.board.disposition(d["fixture"], d["epoch"]),
            "/work/show": lambda d: self.board.get(d["id"]),
            "/work/shift": self.shift,
            "/work/slots": lambda d: place_intervals(d["schedule"], d["duration"], d.get("booked", [])),
        }

    def close(self):
        self.db.close()

    def call(self, path, data):
        if path == "/healthz":
            self.db.execute("SELECT count(*) FROM regimes").fetchone()
            return {"status": "ok"}
        if path == "/routes":
            return dict(get=["/healthz", "/routes"], post=sorted(self.routes))
        if not isinstance(data, dict):
            raise ValueError("request needs a JSON object")
        return self.routes[path](data)

    def raw_recording(self, data):
        recording = self.archive.get(data["id"])
        rows = recording.select(start=data.get("start", 0), stop=data.get("stop", 2**63))
        return dict(id=data["id"], count=len(rows), pulses=[pulse.wire() for pulse in rows])

    def recording_list(self, data):
        return self.archive.between(data["fixture"], data.get("first", 0), data.get("last", 2**63-1), data.get("limit", 100))

    def regime_history(self, data):
        records = [Regime.read(row) for row in self.regimes.history(data["fixture"])]
        measured = Recording.read(data.get("pulses", [])).select()
        return dict(regimes=[row.wire() for row in records], changes=regime_transitions(records),
                    coverage=fixture_spans(records, measured))

    def calibrate(self, data):
        recording = Recording.read(data["pulses"])
        if recording.issues:
            raise ValueError("cannot calibrate against a rejected pulse")
        model, receipt = fit(data["version"], recording.select(data.get("fixture"), epoch=data.get("epoch")))
        self.models.add(model, receipt)
        return self.models.receipt(model.version)

    def compare_models(self, data):
        available = [self.models.get(label) for label in data["versions"]]
        first = Recording.read(data["before"])
        second = Recording.read(data["after"])
        if first.issues or second.issues:
            raise ValueError("comparison requires two accepted captures")
        before, after = first.select(), second.select()
        return dict(fit=candidates(available, after), movement={model.version: residual_reduction(model, before, after)
                                                              for model in available})

    def install(self, data):
        fixture = data["fixture"]
        epoch = data["epoch"]
        self.regimes.get(fixture, epoch)
        return self.models.install(fixture, epoch, data["version"])

    def review(self, data, recording=None):
        regime = self.regimes.get(data["fixture"], data["epoch"])
        model = self.models.installed(regime.fixture, regime.epoch)
        if recording is None:
            recording = self.archive.get(data["capture"]) if "capture" in data else Recording.read(data["pulses"])
        report = assess(regime, model, recording, data.get("program"))
        return {"id": self.reviews.put(report), "report": report}

    def find_reviews(self, data):
        return self.reviews.find(data["fixture"], data["epoch"], data.get("after", ""),
                                 data.get("status"), data.get("limit", 60))

    def export_review(self, data):
        report = self.reviews.get(data["id"])
        return csv_trace(report, data.get("start", 0), data.get("stop", 2**63), data.get("include_masked", False))

    def quantiles(self, data):
        report = self.reviews.get(data["id"])
        readings = table(report, data.get("start", 0), data.get("stop", 2**63), False)
        values = [(row["residual"], row["weight"]) for row in readings]
        return dict(summary=quantiles(values, data.get("probabilities", [0.05, 0.5, 0.95])),
                    tails=exceedances(values, data.get("cutoffs", [])))

    def deviations(self, data):
        return excursion_log(self.reviews.get(data["id"]), data["lower"], data["upper"], data["cutoff"])

    def open_work(self, data):
        return self.board.open(data["id"], data["assessment"], data["kind"], data["shift"], data["operator"])

    def shift(self, data):
        jobs = self.board.shift(data["shift"])
        return dict(jobs=jobs, usage=slot_usage(jobs), evidence=return_summary(jobs))


def serve(database, host, port):
    class VibrationHTTP(BaseHTTPRequestHandler):
        def respond(self, status, message):
            blob = json.dumps(message, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(blob)))
            self.end_headers()
            self.wfile.write(blob)

        def call(self, value):
            local = Desk(database)
            try:
                response = local.call(self.path, value)
            except KeyError as exc:
                self.respond(404, {"error": str(exc)})
            except (ValueError, TypeError, AttributeError) as exc:
                self.respond(400, {"error": str(exc)})
            else:
                self.respond(200, response)
            finally:
                local.close()

        def do_GET(self):
            if self.path in ("/healthz", "/routes"):
                self.call({})
            else:
                self.respond(404, {"error": "route is not a service status"})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 8 * 1024 * 1024:
                    raise ValueError("request needs a JSON body of at most 8 MiB")
                request = json.loads(self.rfile.read(length))
            except ValueError as exc:
                self.respond(400, {"error": str(exc)})
            else:
                self.call(request)

    with ThreadingHTTPServer((host, port), VibrationHTTP) as service:
        service.serve_forever()
