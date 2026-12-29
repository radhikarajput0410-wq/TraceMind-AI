import csv
import json
import random
import tempfile
import unittest
from pathlib import Path

from shopflow.v2 import FAULTS, plan, run


class WorkloadTest(unittest.IsolatedAsyncioTestCase):
    def test_schedule(self):
        groups = list(plan(random.Random(303), 1, 4))
        self.assertEqual(groups, list(plan(random.Random(303), 1, 4)))
        self.assertEqual({g[0][0] for g in groups}, set(FAULTS) | {
            "normal", "traffic_spike", "recovery"})
        for group in groups:
            phase = group[0][0]
            if phase == "traffic_spike":
                self.assertEqual(len(group), 8)
            for _, label, body in group:
                expected = body["payment_error"] if phase == "intermittent" else phase in FAULTS
                self.assertEqual(label, int(expected))

    async def test_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "run"
            await run(folder, 1, 303, 18301, 4)
            with (folder / "features.csv").open() as f:
                rows = list(csv.DictReader(f))
            with (folder / "labels.csv").open() as f:
                labels = list(csv.DictReader(f))
            self.assertEqual(len(rows), json.loads((folder / "complete.json").read_text())["rows"])
            self.assertEqual(len({r["trace_id"] for r in rows}), len(rows))
            self.assertEqual(set(rows[0]), {"trace_id", "timestamp", "order_ms",
                                          "inventory_ms", "payment_ms", "http_status"})
            for row, label in zip(rows, labels, strict=True):
                self.assertEqual(row["trace_id"], label["trace_id"])
                failed = label["scenario"] in {"cascade", "payment_failure", "intermittent"}
                self.assertEqual(row["http_status"], "503" if failed and label["is_anomaly"] == "1" else "200")
            for role in ("order", "inventory", "payment"):
                self.assertTrue((folder / f"{role}.prom").stat().st_size)
                self.assertEqual(len((folder / f"{role}.jsonl").read_text().splitlines()), len(rows))
