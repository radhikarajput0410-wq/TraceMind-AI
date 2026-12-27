# ---------------- ROOT ENDPOINT ----------------

def test_root_endpoint(client):

    response = client.get("/")

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "Welcome to TraceMind AI"
    assert "version" in data


# ---------------- HEALTH CHECK ----------------

def test_health_endpoint(client):

    response = client.get("/health")

    assert response.status_code == 200

    data = response.json()

    assert data["status"] == "healthy"
    assert data["service"] == "tracemind-api"


# ---------------- APPLICATION INFO ----------------

def test_application_info(client):

    response = client.get("/api/v1/info")

    assert response.status_code == 200

    data = response.json()

    assert "application" in data
    assert "version" in data
    assert "environment" in data


# ---------------- INVALID ENDPOINT ----------------

def test_invalid_endpoint(client):

    response = client.get("/invalid-endpoint")

    assert response.status_code == 404


# ---------------- INVALID HTTP METHOD ----------------

def test_invalid_method(client):

    response = client.post("/health")

    assert response.status_code == 405