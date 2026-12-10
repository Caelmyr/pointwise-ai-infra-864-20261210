"""Export a review trace and encode a bounded set of readings for the bench station."""

import csv
from io import StringIO


def table(report, start, stop, include_masked):
    if type(start) is not int or type(stop) is not int or not 0 <= start <= stop:
        raise ValueError("export range must be a half-open clock interval")
    scope = report["regime"]
    rows = []
    for reading in report["readings"]:
        if not start <= reading["tick"] < stop:
            continue
        if not include_masked and reading["weight"] == 0:
            continue
        rows.append(reading | {"fixture": scope["fixture"], "epoch": scope["epoch"],
                               "specimen": scope["specimen"], "model": report["model"]})
    rows.sort(key=lambda item: (item["tick"], item["key"]))
    return rows


def csv_trace(report, start, stop, include_masked):
    fields = ("fixture", "epoch", "specimen", "model", "key", "tick", "command", "observed", "predicted", "residual", "weight")
    out = StringIO(newline="")
    writer = csv.DictWriter(out, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    rows = table(report, start, stop, include_masked)
    for item in rows:
        # Keep labels inert when an operator opens the trace in a spreadsheet.
        safe = {}
        for field, datum in item.items():
            if isinstance(datum, str) and datum and datum[0] in "=+-@":
                safe[field] = "'" + datum
            else:
                safe[field] = datum
        writer.writerow(safe)
    return {"count": len(rows), "content_type": "text/csv; charset=utf-8", "csv": out.getvalue()}
