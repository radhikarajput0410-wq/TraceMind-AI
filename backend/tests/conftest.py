import asyncio

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import create_async_engine

from backend.app.core.config import settings
from backend.app.main import app
from backend.app.models.incident import Incident


@pytest.fixture
def test_store(tmp_path, monkeypatch):
    # Every test gets its own SQLite file, even when .env points at real PostgreSQL.
    url = f"sqlite+aiosqlite:///{(tmp_path / 'test.db').as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", SecretStr(url))

    async def prepare():
        engine = create_async_engine(url)
        async with engine.begin() as connection:
            await connection.run_sync(Incident.metadata.create_all)
        await engine.dispose()

    asyncio.run(prepare())


@pytest.fixture
def client(test_store):
    with TestClient(app) as test_client:
        yield test_client

@pytest.fixture
def sample_incident():

    return {
        "title": "Payment Gateway Failure",
        "description": "Payment gateway is experiencing high latency",
        "service_name": "payment-service",
        "severity": "HIGH",
        "reported_by": "Radhika"
    }


# ---------------- CREATED INCIDENT ----------------

@pytest.fixture
def created_incident(client, sample_incident):

    response = client.post(
        "/api/v1/incidents",
        json=sample_incident
    )

    assert response.status_code == 201

    return response.json()