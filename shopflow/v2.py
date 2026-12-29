"""Temporal fault injection using the existing local ShopFlow services."""
import argparse
import asyncio
import json
from pathlib import Path
from uuid import uuid4

from shopflow.demo import experiment

FAULTS = ("slow_inventory", "slow_payment", "payment_failure",
          "gradual_degradation", "cascade", "multiple_failures", "intermittent")


def plan(rng, cycles, concurrency):
    """Yield concurrent groups. Keep labels separate from HTTP inputs."""
    for _ in range(cycles):
        for fault in rng.sample(FAULTS, len(FAULTS)):
            for phase, length in (("normal", rng.randint(6, 12)),
                                  ("traffic_spike", 2),
                                  (fault, rng.randint(6, 10)),
                                  ("recovery", 4)):
                group = []
                for i in range(length):
                    inv = rng.randint(6, 55)
                    pay = rng.randint(8, 70)
                    error = False
                    active = phase == fault
                    if phase == "traffic_spike":
                        inv += rng.randint(0, 55)
                        pay += rng.randint(0, 55)
                    elif phase == "recovery":
                        pay += (3 - i) * 8
                    elif phase == "slow_inventory":
                        inv += rng.randint(35, 230)
                    elif phase == "slow_payment":
                        pay += rng.randint(35, 230)
                    elif phase == "gradual_degradation":
                        pay += int(190 * (i + 1) / length)
                    elif phase == "payment_failure":
                        error = True
                    elif phase == "cascade":
                        # Payment stalls and returns 503, propagated by order.
                        pay += rng.randint(180, 350)
                        error = True
                    elif phase == "multiple_failures":
                        inv += rng.randint(50, 175)
                        pay += rng.randint(50, 175)
                    elif phase == "intermittent":
                        active = error = i == 0 or (i > 1 and rng.random() < 0.4)
                    payload = dict(sku=rng.choice(["book", "bag", "pen"]),
                                   quantity=rng.randint(1, 5), delay_ms=pay,
                                   inventory_delay_ms=inv, payment_error=error)
                    group.append((phase, int(active), payload))
                yield group if phase != "traffic_spike" else [
                    (name, label, dict(body)) for name, label, body in group
                    for _ in range(concurrency)
                ]


async def run(out, cycles, seed, port, concurrency):
    count = 0

    async def workload(client, url, rng, data, labels):
        nonlocal count

        async def send(case):
            nonlocal count
            phase, label, body = case
            trace = str(uuid4())
            response = await client.post(url + "/checkout", json=dict(body, trace_id=trace))
            expected = 503 if body["payment_error"] else 200
            if response.status_code != expected:
                raise RuntimeError(
                    f"Checkout {trace} phase={phase} expected={expected} "
                    f"actual={response.status_code} response={response.text[:500]}"
                )
            event = response.json()
            if event["trace_id"] != trace:
                raise ValueError("Mismatched trace")
            spans = event["spans"]
            data.writerow([trace, event["timestamp"], event["elapsed_ms"],
                           spans["inventory"], spans["payment"], event["status"]])
            labels.writerow([trace, phase, label])
            count += 1

        for group in plan(rng, cycles, concurrency):
            width = concurrency if group[0][0] == "traffic_spike" else 1
            for start in range(0, len(group), width):
                await asyncio.gather(*(send(x) for x in group[start:start + width]))

    await experiment(out, cycles, seed, port, workload=workload)
    metadata = dict(version=2, seed=seed, cycles=cycles, concurrency=concurrency, rows=count)
    (out / "complete.json").write_text(json.dumps(metadata, indent=2))
    print(f"Saved {count} requests to {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cycles", type=int, default=1)
    parser.add_argument("--seed", type=int, default=303)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--port", type=int, default=18201)
    args = parser.parse_args()
    if not (1 <= args.cycles <= 100 and 1 <= args.concurrency <= 8
            and 1024 <= args.port <= 65533):
        parser.error("Use 1-100 cycles, concurrency 1-8 and port 1024-65533")
    folder = Path("shopflow/runs_v2") / uuid4().hex[:10]
    asyncio.run(run(folder, args.cycles, args.seed, args.port, args.concurrency))
