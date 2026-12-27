import pytest

from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.services.incident_service import incidents_db


# ---------------- TEST CLIENT ----------------

@pytest.fixture
def client():

    with TestClient(app) as test_client:
        yield test_client


# ---------------- DATABASE RESET ----------------

@pytest.fixture(autouse=True)
def reset_database():

    incidents_db.clear()

    yield

    incidents_db.clear()


# ---------------- SAMPLE INCIDENT DATA ----------------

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