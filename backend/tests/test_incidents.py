import pytest

from uuid import UUID, uuid4


BASE_URL = "/api/v1/incidents"


# ---------------- CREATE INCIDENT ----------------

def test_create_incident(client, sample_incident):

    response = client.post(
        BASE_URL,
        json=sample_incident
    )

    assert response.status_code == 201

    data = response.json()

    assert data["title"] == sample_incident["title"]
    assert data["severity"] == "HIGH"
    assert data["status"] == "OPEN"
    assert data["source"] == "MANUAL"

    assert "id" in data
    assert "created_at" in data

    UUID(data["id"])


# ---------------- SERVICE NAME NORMALIZATION ----------------

def test_service_name_normalization(client, sample_incident):

    sample_incident["service_name"] = "PAYMENT-SERVICE"

    response = client.post(
        BASE_URL,
        json=sample_incident
    )

    assert response.status_code == 201
    assert response.json()["service_name"] == "payment-service"


# ---------------- INVALID INPUT VALIDATION ----------------

@pytest.mark.parametrize(
    "field, value",
    [
        ("title", "Hi"),
        ("title", ""),
        ("description", "Short"),
        ("severity", "BANANA"),
        ("service_name", ""),
        ("reported_by", "A"),
    ]
)
def test_invalid_incident_data(
    client,
    sample_incident,
    field,
    value
):

    sample_incident[field] = value

    response = client.post(
        BASE_URL,
        json=sample_incident
    )

    assert response.status_code == 422


# ---------------- MISSING REQUIRED FIELD ----------------

def test_missing_required_field(client, sample_incident):

    del sample_incident["title"]

    response = client.post(
        BASE_URL,
        json=sample_incident
    )

    assert response.status_code == 422


# ---------------- EXTRA FIELD VALIDATION ----------------

def test_extra_field(client, sample_incident):

    sample_incident["unknown_field"] = "invalid"

    response = client.post(
        BASE_URL,
        json=sample_incident
    )

    assert response.status_code == 422


# ---------------- GET ALL INCIDENTS ----------------

def test_get_all_incidents(client, created_incident):

    response = client.get(BASE_URL)

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == created_incident["id"]


# ---------------- EMPTY INCIDENT LIST ----------------

def test_empty_incident_list(client):

    response = client.get(BASE_URL)

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 0
    assert data["items"] == []


# ---------------- GET INCIDENT BY ID ----------------

def test_get_incident_by_id(client, created_incident):

    incident_id = created_incident["id"]

    response = client.get(
        f"{BASE_URL}/{incident_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == incident_id


# ---------------- INCIDENT NOT FOUND ----------------

def test_incident_not_found(client):

    response = client.get(
        f"{BASE_URL}/{uuid4()}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Incident not found"


# ---------------- INVALID UUID ----------------

def test_invalid_uuid(client):

    response = client.get(
        f"{BASE_URL}/invalid-id"
    )

    assert response.status_code == 422


# ---------------- UPDATE INCIDENT ----------------

def test_update_incident(client, created_incident):

    incident_id = created_incident["id"]

    update_data = {
        "severity": "CRITICAL",
        "status": "INVESTIGATING"
    }

    response = client.patch(
        f"{BASE_URL}/{incident_id}",
        json=update_data
    )

    assert response.status_code == 200

    data = response.json()

    assert data["severity"] == "CRITICAL"
    assert data["status"] == "INVESTIGATING"

    # Verify unchanged fields
    assert data["title"] == created_incident["title"]
    assert data["id"] == created_incident["id"]

    # Verify persisted update
    saved = client.get(f"{BASE_URL}/{incident_id}")

    assert saved.json()["severity"] == "CRITICAL"


# ---------------- EMPTY UPDATE ----------------

def test_empty_update(client, created_incident):

    incident_id = created_incident["id"]

    response = client.patch(
        f"{BASE_URL}/{incident_id}",
        json={}
    )

    assert response.status_code == 422


# ---------------- NULL UPDATE ----------------

def test_null_update(client, created_incident):

    incident_id = created_incident["id"]

    response = client.patch(
        f"{BASE_URL}/{incident_id}",
        json={"severity": None}
    )

    assert response.status_code == 422


# ---------------- UPDATE NONEXISTENT INCIDENT ----------------

def test_update_nonexistent_incident(client):

    response = client.patch(
        f"{BASE_URL}/{uuid4()}",
        json={"severity": "HIGH"}
    )

    assert response.status_code == 404


# ---------------- DELETE INCIDENT ----------------

def test_delete_incident(client, created_incident):

    incident_id = created_incident["id"]

    response = client.delete(
        f"{BASE_URL}/{incident_id}"
    )

    assert response.status_code == 204
    assert response.content == b""

    check_response = client.get(
        f"{BASE_URL}/{incident_id}"
    )

    assert check_response.status_code == 404


# ---------------- DELETE NONEXISTENT INCIDENT ----------------

def test_delete_nonexistent_incident(client):

    response = client.delete(
        f"{BASE_URL}/{uuid4()}"
    )

    assert response.status_code == 404


# ---------------- FILTER BY SEVERITY ----------------

def test_filter_by_severity(client, sample_incident):

    client.post(BASE_URL, json=sample_incident)

    sample_incident["severity"] = "CRITICAL"

    client.post(BASE_URL, json=sample_incident)

    response = client.get(
        BASE_URL,
        params={"severity": "CRITICAL"}
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 1
    assert data["items"][0]["severity"] == "CRITICAL"


# ---------------- FILTER BY STATUS ----------------

def test_filter_by_status(client, created_incident):

    response = client.get(
        BASE_URL,
        params={"status": "OPEN"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = client.get(
        BASE_URL,
        params={"status": "CLOSED"}
    )

    assert response.json()["total"] == 0


# ---------------- FILTER BY SERVICE ----------------

def test_filter_by_service(client, created_incident):

    response = client.get(
        BASE_URL,
        params={"service_name": "PAYMENT-SERVICE"}
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1

    response = client.get(
        BASE_URL,
        params={"service_name": "inventory-service"}
    )

    assert response.json()["total"] == 0


# ---------------- PAGINATION ----------------

def test_pagination(client, sample_incident):

    for i in range(5):

        sample_incident["title"] = f"Payment Failure {i}"

        response = client.post(
            BASE_URL,
            json=sample_incident
        )

        assert response.status_code == 201

    response = client.get(
        BASE_URL,
        params={
            "offset": 1,
            "limit": 2
        }
    )

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 5
    assert data["offset"] == 1
    assert data["limit"] == 2
    assert len(data["items"]) == 2


# ---------------- INVALID PAGINATION ----------------

@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
    ]
)
def test_invalid_pagination(client, params):

    response = client.get(
        BASE_URL,
        params=params
    )

    assert response.status_code == 422