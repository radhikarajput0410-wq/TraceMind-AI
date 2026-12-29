"""Check a running API without opening an incident or contacting an LLM."""

import httpx


def check(client):
    runs = client.get("/runs").raise_for_status().json()
    result = client.get("/runs/example").raise_for_status().json()
    rows = result["rows"]
    failed = next(r for r in rows if r["http_status"] == 503)
    if not failed["alert"]:
        raise ValueError("HTTP 503 was missed")
    if runs["model_present"] and any(r["score"] is None for r in rows):
        raise ValueError("No model scores returned")
    client.get("/incidents?limit=1").raise_for_status()
    print("Detector:", result["mode"])
    print("Threshold:", result["threshold"])
    print("ShopFlow runs:", len(runs["runs"]) - 1)
    print("PASS | 503 alert and incident database read")
    if not runs["model_present"]:
        print(
            "Demo rules only. Place your trusted bundle in ml_engine/artifacts/anomaly_detector_v2.joblib."
        )


if __name__ == "__main__":
    try:
        with httpx.Client(
            base_url="http://127.0.0.1:8010/api/v1", trust_env=False, timeout=30
        ) as api:
            check(api)
    except httpx.HTTPStatusError as exc:
        raise SystemExit(f"API check failed: {exc.response.text[:300]}")
    except httpx.RequestError:
        raise SystemExit(
            "Start python -m investigation.start in another terminal first."
        )
