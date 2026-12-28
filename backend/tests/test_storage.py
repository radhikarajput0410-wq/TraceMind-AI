from fastapi.testclient import TestClient

from backend.app.main import app


def test_persistence_across_restart(test_store, sample_incident):
    path = "/api/v1/incidents"
    with TestClient(app) as first:
        record = first.post(path, json=sample_incident)
        assert record.status_code == 201
        url = f"{path}/{record.json()['id']}"
        assert first.patch(url, json={"status": "RESOLVED"}).status_code == 200
    with TestClient(app) as second:
        assert second.get(url).json()["status"] == "RESOLVED"
        assert second.patch(url, json={"status": "OPEN"}).json()["status"] == "OPEN"


def test_missing_database_configuration(monkeypatch):
    import pytest
    from backend.app.core.config import settings
    from backend.app.db.session import database_url

    monkeypatch.setattr(settings, "DATABASE_URL", None)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        database_url()
