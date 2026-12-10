"""Summarize bench follow-up observations and their return record."""

from math import fsum, sqrt

from ..sensing import natural, real, text


def result_document(doc):
    if not isinstance(doc, dict):
        raise ValueError("work return must be an object")
    verdict = doc.get("verdict")
    if verdict not in ("within-limit", "outside-limit"):
        raise ValueError("unknown follow-up verdict")
    serial = text(doc.get("source"), "measurement source")
    note = text(doc.get("note"), "measurement note")
    values = doc.get("values", [])
    if not isinstance(values, list) or len(values) > 1000:
        raise ValueError("follow-up allows up to 1000 envelope readings")
    readings = [real(value, "envelope deviation") for value in values]
    mean = fsum(readings) / len(readings) if readings else None
    rms = sqrt(fsum(value ** 2 for value in readings) / len(readings)) if readings else None
    independent = doc.get("independent", False)
    if not isinstance(independent, bool):
        raise ValueError("independent acceptance flag must be boolean")
    capture = doc.get("capture")
    if capture is not None:
        capture = text(capture, "evidence capture")
    return dict(verdict=verdict, source=serial, note=note, values=readings, mean=mean, rms=rms,
                independent=independent, capture=capture)


def slot_usage(jobs):
    summary = {"sweep": dict(open=0, returned=0), "piece": dict(open=0, returned=0)}
    for job in jobs:
        status = "open" if job["result"] is None else "returned"
        summary[job["kind"]][status] += 1
    return dict(work=summary, distinct_operators=len({job["operator"] for job in jobs}))


def intervals(schedule):
    if not isinstance(schedule, list):
        raise ValueError("availability schedule must be an array")
    parsed = []
    for item in schedule:
        start = natural(item.get("start"), "start")
        stop = natural(item.get("stop"), "stop")
        if start >= stop:
            raise ValueError("availability block must have positive duration")
        parsed.append((start, stop))
    merged = []
    for start, stop in sorted(parsed):
        if merged and start <= merged[-1][1]:
            start = merged[-1][0]
            stop = max(stop, merged[-1][1])
            merged.pop()
        merged.append((start, stop))
    return [dict(start=start, stop=stop, ticks=stop-start) for start, stop in merged]


def place_intervals(schedule, duration, booked):
    """Find free time ranges on a bench after taking existing appointments out."""
    required = natural(duration, "duration")
    if not required:
        raise ValueError("duration must be positive")
    planned = intervals(schedule)
    outages = intervals(booked)
    possible = []
    for interval in planned:
        cursor = interval["start"]
        end = interval["stop"]
        for used in outages:
            if used["stop"] <= cursor:
                continue
            if used["start"] >= end:
                break
            if used["start"] - cursor >= required:
                possible.append(dict(start=cursor, stop=used["start"], latest_start=used["start"]-required))
            cursor = max(cursor, used["stop"])
            if cursor >= end:
                break
        if end - cursor >= required:
            possible.append(dict(start=cursor, stop=end, latest_start=end-required))
    return possible


def return_summary(jobs):
    outcomes = {}
    for job in jobs:
        result = job["result"]
        if result is None:
            continue
        key = result["source"]
        station = outcomes.setdefault(key, dict(returned=0, cleared=0, held=0, counts=[]))
        station["returned"] += 1
        if result["verdict"] == "within-limit":
            station["cleared"] += 1
        else:
            station["held"] += 1
        station["counts"].append(len(result["values"]))
    return outcomes
