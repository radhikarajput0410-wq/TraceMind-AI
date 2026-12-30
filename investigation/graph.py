"""Evidence-first incident triage. The optional LLM cannot trigger actions."""

import os
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from sklearn.feature_extraction.text import TfidfVectorizer

from investigation.assistant import draft

BOOKS = {
    "PAY-503": (
        "payment failure upstream 503",
        "Check payment provider health and retry volume. Verify idempotency before replaying a charge.",
    ),
    "PAY-SLOW": (
        "payment latency slow",
        "Compare payment spans with gateway latency and connection pool wait time.",
    ),
    "INV-SLOW": (
        "inventory latency slow",
        "Inspect inventory query duration, lock waits and cache hit rate.",
    ),
    "BOTH": (
        "inventory payment simultaneous latency",
        "Check shared resource saturation and network delay across both dependencies.",
    ),
    "ORDER": (
        "order checkout overhead latency",
        "Compare order self time with queue depth and worker saturation.",
    ),
    "UNKNOWN": (
        "unknown error checkout evidence",
        "Collect downstream status and compare neighbouring traces before assigning a cause.",
    ),
}


# Each entry is an authored troubleshooting note, not observed telemetry.
GUIDES = {
    "PAY-503": ("Payment unavailable", "gateway unavailable provider rejected charge service unavailable",
                "Match the checkout and gateway response codes. Check whether a charge was recorded before retrying."),
    "PAY-SLOW": ("Payment delays", "slow gateway connection pool waits card authorization delay",
                 "Compare gateway duration with time waiting for a free connection. A long wait can delay an otherwise fast payment."),
    "INV-SLOW": ("Inventory delays", "slow stock lookup database locks cache misses",
                 "Compare a slow stock lookup with a healthy one for the same item. Look for a change in query time or cache hits."),
    "BOTH": ("Shared slowdown", "both services slow together shared saturation dependencies",
             "Compare both spans over the same time window. Look for a common network path or worker pool before attributing the delay."),
    "ORDER": ("Checkout overhead", "order queue worker checkout self time",
              "Check for overlapping spans before attributing the remaining time to checkout. Compare queue and worker timings."),
    "UNKNOWN": ("Insufficient evidence", "unknown incomplete missing evidence",
                "Collect the missing downstream response and compare adjacent traces. A checkout error alone cannot identify a failing dependency."),
}


def _index():
    docs = [keywords + " " + GUIDES[key][1] for key, (keywords, _) in BOOKS.items()]
    words = TfidfVectorizer(ngram_range=(1, 2))
    chars = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    return [(weight, vectorizer, vectorizer.fit_transform(docs))
            for weight, vectorizer in [(0.7, words), (0.3, chars)]]


INDEX = _index()


def retrieve(query):
    scores = sum(weight * (matrix @ vectorizer.transform([query]).T).toarray().ravel()
                 for weight, vectorizer, matrix in INDEX)
    first, second = scores.argsort()[-2:][::-1]
    key = list(BOOKS)[first]
    if scores[first] < 0.13 or scores[first] - scores[second] < 0.035:
        key = "UNKNOWN"
    title, _, check = GUIDES[key]
    return {"id": key, "action": BOOKS[key][1], "title": title, "check": check,
            "source": f"ShopFlow operations guide · {key}"}


class State(TypedDict, total=False):
    trace: dict
    service: str
    reason: str
    query: str
    evidence: list[str]
    runbook: dict
    summary: str
    generation: str
    provider: str
    history: list[dict]
    similar: list[dict]


def localize(state):
    t = state["trace"]
    inv, pay = t["inventory_ms"], t["payment_ms"]
    extra = t["order_ms"] - inv - pay
    proof = [
        f"Checkout HTTP {t['http_status']}",
        f"Checkout total {t['order_ms']:.1f} ms",
        f"Inventory {inv:.1f} ms",
        f"Payment {pay:.1f} ms",
        f"Unattributed time {extra:.1f} ms",
    ]
    if t.get("payment_status") is not None:
        proof.append(f"Payment HTTP {t['payment_status']}")
    if t["http_status"] >= 500:
        if t.get("payment_status") == 503:
            result = (
                "payment",
                "Payment returned 503 during checkout",
                "payment failure upstream 503",
            )
        else:
            result = (
                "order",
                "Checkout error, downstream cause unconfirmed",
                "unknown error checkout evidence",
            )
    elif inv > 110 and pay > 120:
        result = (
            "multiple",
            "Both downstream calls were slow",
            "inventory payment simultaneous latency",
        )
    elif extra > max(inv, pay, 80):
        result = (
            "order",
            "Time outside measured spans dominates",
            "order checkout overhead latency",
        )
    elif max(inv, pay) < 80:
        result = (
            "order",
            "No clear latency bottleneck",
            "unknown error checkout evidence",
        )
    elif inv > pay:
        result = (
            "inventory",
            "Inventory is the longest downstream call",
            "inventory latency slow",
        )
    else:
        result = (
            "payment",
            "Payment is the longest downstream call",
            "payment latency slow",
        )
    service, reason, query = result
    return {"service": service, "reason": reason, "query": query, "evidence": proof}


def related(state):
    """Rank only local, resolved incidents. Never include ticket text in a prompt."""
    cases = [x for x in state.get("history", []) if x["service"] == state["service"]]
    if not cases:
        return {"similar": []}
    docs = [x["title"] + " " + x["description"] for x in cases]
    query = state["reason"] + " " + state["query"]
    scores = 0
    for analyzer, bounds, weight in [("word", (1, 2), 0.7), ("char_wb", (3, 5), 0.3)]:
        matrix = TfidfVectorizer(analyzer=analyzer, ngram_range=bounds).fit_transform(
            docs + [query]
        )
        scores += weight * (matrix[:-1] @ matrix[-1].T).toarray().ravel()
    return {
        "similar": [
            {
                "id": cases[i]["id"],
                "title": cases[i]["title"],
                "similarity": round(float(scores[i]), 3),
            }
            for i in scores.argsort()[::-1][:3]
            if scores[i] >= 0.12
        ]
    }


def explain(state):
    fallback = {
        "summary": state["reason"] + ". " + state["runbook"]["action"],
        "generation": "Evidence template",
    }
    model = os.getenv("TRACEMIND_OLLAMA_MODEL")
    provider = state.get("provider", "local")
    if provider == "off" or (provider == "local" and not model):
        return fallback
    prompt = (
        "Write two short sentences. First describe the observed symptom only. "
        "Do not repeat numbers or timings. They appear separately in the UI. "
        "Second, suggest only checks from the runbook as next steps. "
        "Never present checks as observed facts or possible causes. "
        "The underlying cause is unconfirmed. "
        f"Observation: {state['reason']}. Measurements: {state['evidence']}. "
        f"Recommended checks: {state['runbook']['action']} {state['runbook']['check']}"
    )
    if provider != "local":
        try:
            return {
                "summary": draft(provider, prompt),
                "generation": f"{provider} draft",
            }
        except (
            KeyError,
            IndexError,
            AttributeError,
            ValueError,
            TypeError,
            httpx.HTTPError,
        ):
            return {
                **fallback,
                "generation": f"{provider} unavailable • evidence template",
            }
    try:
        with httpx.Client(trust_env=False, timeout=25) as client:
            answer = client.post(
                "http://127.0.0.1:11434/api/generate",
                json={
                    "model": model,
                    "prompt": prompt,
                    "stream": False,
                    "options": {"temperature": 0, "num_predict": 140},
                },
            )
            text = answer.raise_for_status().json()["response"].strip()
            if text:
                return {"summary": text[:700], "generation": "Local Ollama draft"}
    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError):
        pass
    return dict(fallback, generation="Ollama unavailable • evidence template")


builder = StateGraph(State)
builder.add_node("localize", localize)
builder.add_node("retrieve", lambda s: {"runbook": retrieve(s["query"])})
builder.add_node("history_search", related)
builder.add_node("explain", explain)
builder.add_edge(START, "localize")
builder.add_edge("localize", "retrieve")
builder.add_edge("localize", "history_search")
builder.add_edge(["retrieve", "history_search"], "explain")
builder.add_edge("explain", END)
graph = builder.compile()
