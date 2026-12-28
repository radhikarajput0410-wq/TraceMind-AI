"""Check dataset integrity and summarize the most recent completed experiment."""
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import median


def verify(folder):
    def rows(name):
        with (folder / name).open(newline="") as stream:
            return list(csv.DictReader(stream))

    data, labels = rows("features.csv"), rows("labels.csv")
    events = {r["trace_id"]: r for r in data}
    truth = {r["trace_id"]: r["scenario"] for r in labels}
    assert len(data) == len(events) == len(labels) == len(truth) > 0
    assert events.keys() == truth.keys()
    for role in ("order", "inventory", "payment"):
        logs = [json.loads(line) for line in (folder / f"{role}.jsonl").read_text().splitlines()]
        assert len(logs) == len(data)
        assert {r["trace_id"] for r in logs} == set(events)
        assert "shopflow_duration_seconds_bucket" in (folder / f"{role}.prom").read_text()
    for key, row in events.items():
        assert int(row["http_status"]) == (503 if truth[key] == "payment_failure" else 200)
    for case, count in Counter(truth.values()).items():
        values = [float(events[k]["order_ms"]) for k in truth if truth[k] == case]
        print(f"{case:20} {count:5} requests, median checkout {median(values):.1f} ms")
    print(f"Verified {len(events)} checkouts in {folder}")


if __name__ == "__main__":
    latest = max(Path("shopflow/runs").glob("*/payment.prom"), key=lambda p: p.stat().st_mtime)
    verify(latest.parent)
