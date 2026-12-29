"""Run a bounded checkout experiment and export measurements separately from labels."""
import argparse
import asyncio
import csv
import os
import random
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

import httpx

ROLES = ["order", "inventory", "payment"]


def stop(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


async def experiment(out, runs, seed, port, *, workload=None):
    rng = random.Random(seed)
    run = uuid4().hex
    out.mkdir(parents=True, exist_ok=False)
    urls = [f"http://127.0.0.1:{port+i}" for i in range(3)]
    with ExitStack() as stack:
        procs = []
        for i, role in enumerate(ROLES):
            log = stack.enter_context((out / f"{role}.jsonl").open("w"))
            proc = subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "shopflow.service:app",
                 "--host", "127.0.0.1", "--port", str(port+i),
                 "--timeout-keep-alive", "30", "--no-access-log", "--log-level", "warning"],
                stdout=log, env=dict(os.environ, SHOP_ROLE=role, SHOP_PORT=str(port), SHOP_RUN=run)
            )
            stack.callback(stop, proc)
            procs.append(proc)

        async with httpx.AsyncClient(timeout=20, trust_env=False) as client:
            for url, proc in zip(urls, procs):
                for _ in range(200):
                    if proc.poll() is not None:
                        raise RuntimeError(f"Cannot start {url}. Check port or dependencies.")
                    try:
                        if (await client.get(url + "/health", timeout=1)).json().get("run") == run:
                            break
                    except (httpx.RequestError, ValueError):
                        pass
                    await asyncio.sleep(0.1)
                else:
                    raise RuntimeError(f"Startup timeout at {url}")

            def writer(filename, header):
                stream = stack.enter_context((out / filename).open("w", newline=""))
                target = csv.writer(stream)
                target.writerow(header)
                return target

            data = writer("features.csv", ["trace_id", "timestamp", "order_ms", "inventory_ms",
                                           "payment_ms", "http_status"])
            labels = writer("labels.csv", ["trace_id", "scenario", "is_anomaly"])
            if workload:
                await workload(client, urls[0], rng, data, labels)
            else:
                cases = ["normal"] * 7 + ["slow_inventory", "slow_payment", "payment_failure"]
                for _ in range(runs):
                    rng.shuffle(cases)
                    for case in cases:
                        trace = uuid4().hex
                        payload = dict(trace_id=trace, sku=rng.choice(["book", "bag", "pen"]),
                                       quantity=rng.randint(1, 5),
                                       delay_ms=rng.randint(180, 450) if case == "slow_payment" else rng.randint(8, 60),
                                       inventory_delay_ms=rng.randint(180, 450) if case == "slow_inventory" else rng.randint(5, 40),
                                       payment_error=case == "payment_failure")
                        response = await client.post(urls[0] + "/checkout", json=payload)
                        if response.status_code != (503 if payload["payment_error"] else 200):
                            raise RuntimeError(f"Unexpected response {response.status_code} for {trace}")
                        event = response.json()
                        data.writerow([event["trace_id"], event["timestamp"], event["elapsed_ms"],
                                       event["spans"]["inventory"], event["spans"]["payment"], event["status"]])
                        labels.writerow([event["trace_id"], case, int(case != "normal")])
            for role, url in zip(ROLES, urls):
                metrics = (await client.get(url + "/metrics")).raise_for_status()
                (out / f"{role}.prom").write_bytes(metrics.content)
    if workload is None:
        print(f"Saved {runs*10} requests to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batches", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--port", type=int, default=18101)
    args = parser.parse_args()
    if not 1 <= args.batches <= 1000 or not 1024 <= args.port <= 65533:
        parser.error("Use 1-1000 batches and a starting port between 1024 and 65533")
    asyncio.run(experiment(Path("shopflow/runs") / uuid4().hex[:10], args.batches, args.seed, args.port))
