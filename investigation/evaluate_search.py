"""Small reproducible development benchmark. Run from the repository root."""
from investigation.knowledge import retrieve

CASES = {
    "PAY-503": ["payment provider unavailable", "gateway rejected charge", "payment returned 503", "retrying a charge"],
    "PAY-SLOW": ["slow card authorization", "payment connection pool", "gateway latency", "waiting for a free connection"],
    "INV-SLOW": ["delayed stock lookup", "inventory database slow", "cache hit rate", "query plans for the same item"],
    "BOTH": ["both dependencies slow", "shared saturation", "inventory payment simultaneous", "common network path"],
    "ORDER": ["checkout overhead", "order worker queue", "checkout self time", "queue depth"],
    "UNKNOWN": ["printer offline", "weather forecast", "slow", "missing downstream evidence", "payment", "latency"],
}


def evaluate(search):
    failures = []
    total = 0
    for expected, queries in CASES.items():
        for query in queries:
            total += 1
            actual = search(query)["id"]
            if actual != expected:
                failures.append((query, expected, actual))
    return total, failures


if __name__ == "__main__":
    total, failures = evaluate(retrieve)
    print(f"Top-1 correct (including abstentions) {total-len(failures)}/{total}")
    for case in failures:
        print("Query, expected, predicted", case)
