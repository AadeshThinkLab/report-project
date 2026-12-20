"""Tests for the /health endpoint."""

from fastapi.testclient import TestClient

from backend.main import API_VERSION, app

# TestClient calls our app directly in memory, with no real server needed.
client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "civiclens-api"
    assert body["version"] == API_VERSION
