# ShopFlow checkout lab

From the repository root in Anaconda Prompt (Python 3.11+):

    python -m pip install -r shopflow/requirements.txt
    python -m shopflow.demo --batches 10 --seed 42
    python -m shopflow.verify

The demo starts three temporary Uvicorn processes on 127.0.0.1 ports 18101–18103. Use --port 18201 if busy. Order calls inventory, then payment via HTTP. No real stock mutations, payments, PostgreSQL writes or external APIs. Each completed batch has seven normal orders and one each with added inventory delay, added payment delay and simulated payment rejection (503). The seed controls the inputs, while timings, UUIDs and timestamps vary.

During the run each service exposes /health and /metrics. At completion all three stop and their Prometheus snapshots and JSONL logs remain under shopflow/runs/<run-id>. The verifier checks the most recent completed export. Match trace_id across logs to see which stage contributed to total latency. These are correlated logs, not OpenTelemetry spans.

## First EDA

Compare order_ms, inventory_ms and payment_ms using medians and p95. Check the status counts too. A rejected payment may be quick. Labels record injected scenarios, not inferred real-world causes. Keep labels.csv separate until evaluation. Never train on trace_id or scenario. Use an independent seed for evaluation and report metrics per fault type. HTTP status directly exposes simulated payment failures, so compare against a simple status rule. This intentionally simple dataset is for pipeline practice and cannot establish production accuracy.

This lab runs independently of TraceMind's incident API. It does not auto-create incidents or require database credentials.
