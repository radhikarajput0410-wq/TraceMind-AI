"""Evidence-first incident triage. The optional LLM cannot trigger actions."""

import os
from typing import TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from sklearn.feature_extraction.text import TfidfVectorizer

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


def retrieve(query):
    docs = [text for text, _ in BOOKS.values()]
    vectors = TfidfVectorizer().fit_transform(docs + [query])
    scores = (vectors[:-1] @ vectors[-1].T).toarray().ravel()
    key = list(BOOKS)[scores.argmax()] if scores.max() else "UNKNOWN"
    return {"id": key, "action": BOOKS[key][1]}


class State(TypedDict, total=False):
    trace: dict
    service: str
    reason: str
    query: str
    evidence: list[str]
    runbook: dict
    summary: str
    generation: str


def localize(state):
    t = state["trace"]
    inv, pay = t["inventory_ms"], t["payment_ms"]
    extra = t["order_ms"] - inv - pay
    proof = [
        f"Checkout HTTP {t['http_status']}",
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


def explain(state):
    fallback = {
        "summary": state["reason"] + ". " + state["runbook"]["action"],
        "generation": "Evidence template",
    }
    model = os.getenv("TRACEMIND_OLLAMA_MODEL")
    if not model:
        return fallback
    prompt = (
        "Summarize in two short sentences. Use only supplied evidence. "
        "Describe the hypothesis as tentative. Do not suggest actions beyond this runbook. "
        + str([state["reason"], state["evidence"], state["runbook"]])
    )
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
builder.add_node("explain", explain)
builder.add_edge(START, "localize")
builder.add_edge("localize", "retrieve")
builder.add_edge("retrieve", "explain")
builder.add_edge("explain", END)
graph = builder.compile()
