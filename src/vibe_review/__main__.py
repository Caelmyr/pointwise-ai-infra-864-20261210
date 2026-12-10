"""Operate a vibration bench without dependencies."""

import argparse
from contextlib import closing
import json
import sys

from .desk import Desk, serve
from .diagnostics.performance import bench, bench_curve, fault_replay, polarity, responses, translation
from .diagnostics.recording import demo
from .diagnostics.walkthrough import run_walkthrough
from .sensing import Recording


def main():
    cli = argparse.ArgumentParser(prog="vibe_review")
    cli.add_argument("--db", default="vibration.sqlite3")
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("demo")
    api = commands.add_parser("request")
    api.add_argument("route")
    api.add_argument("body", nargs="?", default="{}")
    listen = commands.add_parser("serve")
    listen.add_argument("--host", default="127.0.0.1")
    listen.add_argument("--port", type=int, default=8080)
    load = commands.add_parser("review-csv")
    load.add_argument("fixture")
    load.add_argument("epoch", type=int)
    load.add_argument("recording")
    contrast_csv = commands.add_parser("contrast-csv")
    contrast_csv.add_argument("fixture")
    contrast_csv.add_argument("epoch", type=int)
    contrast_csv.add_argument("recording")
    walk = commands.add_parser("walkthrough")
    walk.add_argument("--out")
    walk.add_argument("--recording", default="sample_data/burst-cycle.csv")
    diagnostics = {"bench": bench, "fault-replay": fault_replay, "scaling": bench_curve,
                   "polarity": polarity, "noise": responses, "translation": translation}
    for key in diagnostics:
        task = commands.add_parser(key)
        task.add_argument("--count", type=int, default=147)
        task.add_argument("--seed", type=int, default=53)
        task.add_argument("--trials", type=int, default=5)
    args = cli.parse_args()
    try:
        if args.command == "serve":
            serve(args.db, args.host, args.port)
            return 0
        if args.command in diagnostics:
            if args.command == "polarity":
                data = polarity(args.count, args.seed, [-2, 0, 2])
            elif args.command == "noise":
                data = responses(args.count, args.seed, [0, 0.25, 1])
            elif args.command == "translation":
                data = translation(args.count, args.seed, 0, 1e6)
            else:
                data = diagnostics[args.command](args.count, args.seed, args.trials)
        else:
            with closing(Desk(args.db)) as desk:
                if args.command == "demo":
                    data = demo(desk)
                elif args.command == "request":
                    data = desk.call(args.route, json.loads(args.body))
                elif args.command == "walkthrough":
                    data = run_walkthrough(desk, args.recording, args.out)
                else:
                    with open(args.recording, encoding="utf-8-sig", newline="") as stream:
                        capture = Recording.csv(stream)
                    if args.command == "contrast-csv":
                        data = desk.review_contrast(
                            {"fixture": args.fixture, "epoch": args.epoch}, capture)
                    else:
                        data = desk.review({"fixture": args.fixture, "epoch": args.epoch}, capture)
        print(json.dumps(data, ensure_ascii=False, allow_nan=False))
        return int(isinstance(data, dict) and data.get("matched") is False)
    except (TypeError, ValueError, KeyError, AttributeError, OSError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
