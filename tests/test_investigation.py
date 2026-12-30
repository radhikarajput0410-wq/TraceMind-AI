import json
from uuid import uuid4

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from investigation import api
from investigation.detection import score, validate
from investigation.experiment import evaluate, train
from investigation.graph import retrieve


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACEMIND_DEMO_DB", "sqlite+aiosqlite:///:memory:")
    monkeypatch.delenv("TRACEMIND_OLLAMA_MODEL", raising=False)
    monkeypatch.setattr(api, "MODEL", tmp_path / "absent.joblib")
    monkeypatch.setattr(api.app.router, "lifespan_context", api.local_db)
    with TestClient(api.app) as session:
        yield session


def test_review(client):
    data = client.get("/api/v1/runs/example").json()
    assert data["alerts"] == 5
    assert data["threshold"] is None
    trace = data["rows"][7]
    trace.pop("alert")
    trace.pop("score")
    result = client.post("/api/v1/investigate", json=trace).json()
    assert result["runbook"]["id"] == "PAY-503"
    assert client.get("/api/v1/incidents").json()["total"] == 0
    for _ in range(2):
        key = client.post("/api/v1/review", json=trace).json()["id"]
    assert client.get("/api/v1/incidents").json()["total"] == 1
    link = "/api/v1/incidents/" + key
    assert (
        client.patch(link, json={"status": "RESOLVED"}).json()["status"] == "RESOLVED"
    )
    assert client.get(link).json()["status"] == "RESOLVED"
    del trace["payment_status"]
    assert (
        client.post("/api/v1/investigate", json=trace).json()["runbook"]["id"]
        == "UNKNOWN"
    )


def test_detect(client):
    rows = json.loads(api.demo().to_json(orient="records", date_format="iso"))
    assert client.post("/api/v1/detect", json={"rows": rows}).json()["alerts"] == 5
    assert client.post("/api/v1/detect", json={"rows": rows + rows}).status_code == 422
    rows[0]["scenario"] = "normal"
    assert client.post("/api/v1/detect", json={"rows": rows}).status_code == 422
    assert client.get("/api/v1/runs/bad").status_code == 404


def test_history():
    df = api.demo()
    before = validate(df)
    df.loc[6, "payment_ms"] = 900
    after = validate(df)
    pd.testing.assert_frame_equal(before.iloc[:6], after.iloc[:6])
    assert before.payment_ms_mean_10[6] == after.payment_ms_mean_10[6]


def test_training(tmp_path):
    path = tmp_path / "local.joblib"
    for name in ["train", "test"]:
        folder = tmp_path / name
        folder.mkdir()
        df = api.demo()
        df["trace_id"] = [str(uuid4()) for _ in range(len(df))]
        df.to_csv(folder / "features.csv", index=False)
        df["is_anomaly"] = (df.order_ms > 180).astype(int)
        df[["trace_id", "is_anomaly"]].to_csv(folder / "labels.csv", index=False)
        (folder / "complete.json").write_text(json.dumps({"rows": len(df)}))
    train(tmp_path / "train", path)
    with pytest.raises(ValueError):
        evaluate(tmp_path / "train", path)
    metrics, params = evaluate(tmp_path / "test", path)
    assert params["threshold"] == 0.54
    assert metrics["tp"] >= 1
    assert score(api.demo(), path)[0].alert.iloc[7]


@pytest.mark.parametrize(
    "symptoms,key",
    [
        ("inventory slow", "INV-SLOW"),
        ("payment latency slow", "PAY-SLOW"),
        ("payment failure 503", "PAY-503"),
        ("unknown", "UNKNOWN"),
        ("order overhead", "ORDER"),
        ("inventory payment simultaneous", "BOTH"),
    ],
)
def test_runbooks(symptoms, key):
    assert retrieve(symptoms)["id"] == key


def test_replay(client, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "RUNS", tmp_path)
    folder = tmp_path / "ab12121212"
    folder.mkdir()
    frame = api.demo().drop(columns="payment_status")
    frame.to_csv(folder / "features.csv", index=False)
    (folder / "complete.json").write_text('{"rows":12}')
    (folder / "payment.jsonl").write_text(
        json.dumps({"trace_id": frame.trace_id[7], "status": 503})
    )
    # A replay requires no labels, even when the run was used to evaluate a model.
    result = client.get("/api/v1/runs/ab12121212").json()
    assert result["rows"][7]["payment_status"] == 503
    assert result["rows"][0]["payment_status"] is None


def test_ollama_unavailable(client, monkeypatch):
    import httpx

    def fail(*args, **kwargs):
        raise httpx.ConnectError("Offline")

    monkeypatch.setenv("TRACEMIND_OLLAMA_MODEL", "test")
    monkeypatch.setattr(httpx.Client, "post", fail)
    result = api.graph.invoke({"trace": api.demo().iloc[7].to_dict()})
    assert "unavailable" in result["generation"]
    assert result["runbook"]["id"] == "PAY-503"


def test_related_incidents(client):
    rows = json.loads(api.demo().to_json(orient="records", date_format="iso"))
    key = client.post("/api/v1/review", json=rows[4]).json()["id"]
    assert client.post("/api/v1/investigate", json=rows[5]).json()["similar"] == []
    client.patch("/api/v1/incidents/" + key, json={"status": "RESOLVED"})
    result = client.post("/api/v1/investigate", json=rows[5]).json()
    assert result["similar"][0]["id"] == key
    assert "history" not in result
    assert not client.post("/api/v1/investigate", json=rows[4]).json()["similar"]


@pytest.mark.parametrize("provider", ["gemini", "groq"])
def test_optional_draft(client, monkeypatch, provider):
    import httpx
    from pydantic import SecretStr

    from investigation.assistant import ENDPOINTS, settings

    row = json.loads(api.demo().to_json(orient="records", date_format="iso"))[7]
    monkeypatch.setenv("TRACEMIND_" + provider.upper() + "_MODEL", "example-model")
    monkeypatch.setattr(settings, provider.upper() + "_API_KEY", SecretStr("mock"))
    sent = []

    def mock_post(self, url, **kwargs):
        sent.append(url)
        assert row["trace_id"] not in str(kwargs["json"])
        assert "295.0 ms" in str(kwargs["json"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": "Review upstream."}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", mock_post)
    result = client.request(
        "POST", "/api/v1/investigate?provider=" + provider, json=row
    ).json()
    assert result["summary"] == "Review upstream."
    client.request("POST", "/api/v1/review", json=row)
    assert sent == [ENDPOINTS[provider]]


def test_diagnostics(client, capsys):
    from investigation.diagnose import check

    client.base_url = "http://testserver/api/v1/"
    check(client)
    assert "PASS" in capsys.readouterr().out


def test_inventory_timing_attribution(client):
    row = json.loads(api.demo().to_json(orient="records", date_format="iso"))[4]
    row.update(order_ms=307.1, inventory_ms=222.0, payment_ms=69.4)
    report = client.post("/api/v1/investigate", json=row).raise_for_status().json()
    assert report["runbook"]["id"] == "INV-SLOW"
    assert report["service"] == "inventory"
    assert {
        "Checkout total 307.1 ms",
        "Inventory 222.0 ms",
        "Payment 69.4 ms",
        "Unattributed time 15.7 ms",
    }.issubset(report["evidence"])


def test_dashboard_port_fallback(monkeypatch):
    import socket
    from investigation.start import dashboard_port

    def busy_first(self, address):
        if address[1] == 8501:
            raise OSError("busy")

    monkeypatch.setattr(socket.socket, "bind", busy_first)
    assert dashboard_port("127.0.0.1") == 8502
    with pytest.raises(SystemExit):
        dashboard_port("0.0.0.0")


def test_timeline_counts():
    from investigation.timeline import timeline

    html = timeline([True] * 4 + [False] * 8, [503] + [200] * 11)
    assert "HTTP 5xx (1)" in html and "Latency (3)" in html
    assert html.count("height:112.0px") == 4
    assert "No alerts" in timeline([False], [200])
    grouped = timeline([True] * 101, [200] * 100 + [503])
    assert "Request 100–101 · HTTP 5xx 1 · Latency 1" in grouped


@pytest.mark.parametrize("query, expected", [
    ("stock lookup delayed", "INV-SLOW"),
    ("inventry slow", "INV-SLOW"),
    ("gateway unavailable", "PAY-503"),
    ("connection pool waits", "PAY-SLOW"),
    ("worker queue", "ORDER"),
    ("both services slow together", "BOTH"),
    ("printer jam", "UNKNOWN"),
    ("latency", "UNKNOWN"),
    ("payment", "UNKNOWN"),
    ("", "UNKNOWN"),
])
def test_runbook_search(query, expected):
    guide = retrieve(query)
    assert guide["id"] == expected
    assert expected in guide["source"]
    assert guide["check"]


def test_pdf_citations():
    from investigation.knowledge import GUIDES, VECTORS
    assert VECTORS.shape == (18, 8)
    assert len({g["id"] for g in GUIDES}) == 6
    for number, guide in enumerate(GUIDES, 1):
        assert guide["source"].endswith(f"p. {number}")
        assert guide["follow"] and retrieve(guide["terms"]) == guide
    assert "query plans" in retrieve("stock lookup delayed")["follow"]
    assert "p. 1" in retrieve("gateway unavailable")["source"]


def test_copilot_context(client):
    from investigation.copilot import answer
    trace = client.get("/api/v1/runs/example").json()["rows"][7]
    payload = {k: v for k, v in trace.items() if k not in ("alert", "score")}
    report = client.post("/api/v1/investigate", json=payload).json()
    first = answer(report, "Why is checkout slow?")
    assert "295.0 ms" in first["text"] and "503" in first["text"]
    other = answer(report, "And inventory?", first)
    assert "35.0 ms" in other["text"] and "different symptom" in other["text"]
    follow = answer(report, "What should I check next?", other)
    assert "p. 3" in follow["guide"]["source"] and "cache" in follow["text"]
    assert answer(report, "What about checkout?", follow)["guide"]["id"] == "PAY-503"
    assert answer(report, "delete all tickets", follow) is None


def test_vector_search():
    from investigation.evaluate_search import evaluate
    from investigation.knowledge import VECTORS, nearest
    import numpy as np

    assert np.allclose(nearest(VECTORS, VECTORS[0]),
                       (VECTORS @ VECTORS[0]).reshape(-1, 3).max(axis=1), atol=1e-6)
    assert evaluate(retrieve) == (26, [])


def test_groq_conversation(client, monkeypatch):
    import httpx
    from investigation import assistant

    trace = client.get("/api/v1/runs/example").json()["rows"][7]
    body = {"trace": {k: v for k, v in trace.items() if k not in ("alert", "score")},
            "previous": ["And inventory?"], "question": "What should I check next?"}
    calls = []

    def generate(provider, prompt):
        calls.append(prompt)
        assert provider == "groq"
        assert trace["trace_id"] not in prompt
        assert "295.0 ms" in prompt and "cache" in prompt and "And inventory?" in prompt
        return "Check the inventory cache."

    monkeypatch.setattr(assistant, "draft", generate)
    url = "/api/v1/copilot"
    result = client.post(url, json=body).json()
    assert result["draft"] and result["guide"]["id"] == "INV-SLOW"
    monkeypatch.setattr(api, "PUBLIC", True)
    assert client.post(url, json=body).status_code == 403
    assert len(calls) == 1
    monkeypatch.setattr(api, "PUBLIC", False)

    def unavailable(*args):
        raise httpx.TimeoutException("offline")

    monkeypatch.setattr(assistant, "draft", unavailable)
    result = client.post(url, json=body).json()
    assert result["draft"] is None and "cache" in result["text"]
    assert client.post(url, json=dict(body, previous=["q"] * 4)).status_code == 422


def test_stream_window_and_recovery(client):
    from investigation.monitor import advance, WINDOW

    def detect(path, body):
        assert len(body["rows"]) <= 26
        return client.post("/api/v1" + path, json=body).json()

    state = {}
    advance(state, "Payment outage", detect)
    assert [r["severity"] for r in state["samples"][:3]] == ["High", "High", "Critical"]
    advance(state, "Normal load", detect)
    assert state["streak"] == 0 and state["samples"][-1]["severity"] == "Normal"
    for _ in range(17):
        advance(state, "Slow inventory", detect)
    rows = state["samples"]
    assert len(rows) == len({r["trace_id"] for r in rows}) == WINDOW
    assert rows[-1]["severity"] == "Medium"
    assert rows[-1]["request"] == state["total"] == 132
    assert len(state["tail"]) == 20


def test_stream_dashboard(client, monkeypatch):
    from pathlib import Path
    from streamlit.testing.v1 import AppTest
    import httpx

    def request(method, url, json=None, **kwargs):
        return client.request(method, url.split("8010")[-1], json=json)

    monkeypatch.setattr(httpx, "request", request)
    monkeypatch.setattr(api, "PUBLIC", True)
    ui = AppTest.from_file(str(Path(api.__file__).with_name("dashboard.py")), default_timeout=45).run()
    ui.toggle[0].set_value(True).run()
    assert not ui.exception and not ui.error
    ui.selectbox[0].select("Payment outage").run()
    assert ui.metric[1].value == "22"
    next(b for b in ui.button if b.label == "Investigate alert").click().run()
    assert any("PAY-503" in c.value for c in ui.caption)
    ui.toggle[1].set_value(True).run()
    assert not ui.exception and not ui.error
    assert not any(b.label == "Investigate alert" for b in ui.button)


def test_trace_layout():
    from investigation.trace_view import breakdown, dependency_map, waterfall
    row = dict(order_ms=348, inventory_ms=35, payment_ms=295, http_status=503, payment_status=503)
    assert breakdown(row) == (348, 35, 295, 18)
    assert dependency_map(row).count("HTTP 503") == 2
    assert "Status unavailable" in dependency_map(row)
    assert "84.8% of checkout" in waterfall(row)
    assert "margin-left:10.05747%" in waterfall(row)
    assert waterfall(row, True).count("margin-left:0.00000%") == 4
    row.pop("payment_status")
    assert dependency_map(row).count("Status unavailable") == 2
    row["order_ms"] = 200
    assert waterfall(row).count("margin-left:0.00000%") == 3
    assert "Other" not in waterfall(row)
    assert "nan" not in waterfall(dict(order_ms=0, payment_ms=0, inventory_ms=0))
    with pytest.raises(ValueError):
        breakdown(dict(row, payment_ms=-1))
