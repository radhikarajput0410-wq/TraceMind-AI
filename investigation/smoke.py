"""Run in a separate process with an isolated incident store."""

import os


def main():
    os.environ["TRACEMIND_DEMO_DB"] = "sqlite+aiosqlite:///:memory:"
    os.environ["TRACEMIND_POSTGRES"] = "0"
    os.environ.pop("TRACEMIND_OLLAMA_MODEL", None)
    from fastapi.testclient import TestClient
    from investigation.api import app, local_db
    from investigation.diagnose import check

    app.router.lifespan_context = local_db

    with TestClient(app, base_url="http://testserver/api/v1/") as client:

        def call(method, path, data=None):
            return client.request(method, path, json=data).raise_for_status().json()

        check(client)
        rows = call("GET", "runs/example")["rows"]
        trace = next(row for row in rows if row["http_status"] == 503)
        trace = {k: v for k, v in trace.items() if k not in ("alert", "score")}
        result = call("POST", "investigate", trace)
        if result["runbook"]["id"] != "PAY-503" or call("GET", "incidents")["total"]:
            raise RuntimeError("Unexpected diagnosis or automatic ticket creation")
        ticket = call("POST", "review", trace)["id"]
        if (
            call("POST", "review", trace)["id"] != ticket
            or call("GET", "incidents")["total"] != 1
        ):
            raise RuntimeError("Duplicate review created a second ticket")
        link = "incidents/" + ticket
        call("PATCH", link, {"status": "RESOLVED"})
        if call("GET", link)["status"] != "RESOLVED":
            raise RuntimeError("Failed to resolve ticket")
        print(
            "PASS | PAY-503 investigation, duplicate protection and resolution (in memory)"
        )


if __name__ == "__main__":
    main()
