"""Exercise a single temporary incident in the configured development database."""
from uuid import uuid4

from fastapi.testclient import TestClient

from backend.app.core.config import settings
from backend.app.main import app


def smoke():
    if settings.APP_ENV != "development":
        raise SystemExit("This check is for development only.")
    path = "/api/v1/incidents"
    service = f"smoke-{uuid4()}"
    with TestClient(app) as client:
        created = client.post(path, json={
            "service_name": service, "title": "Storage check",
            "severity": "HIGH", "description": "Temporary database verification"
        })
        assert created.status_code == 201, created.status_code
        url = f"{path}/{created.json()['id']}"
    with TestClient(app) as client:
        try:
            assert client.get(url).json()["service_name"] == service
            result = client.patch(url, json={"status": "RESOLVED"})
            assert result.json()["status"] == "RESOLVED"
            page = client.get(path, params={"status": "RESOLVED", "service_name": service})
            assert page.json()["total"] == 1
        finally:
            deleted = client.delete(url)
            assert deleted.status_code == 204
        assert client.get(url).status_code == 404
    print("PASS: create, restart, read, update, filter and delete")


if __name__ == "__main__":
    smoke()
