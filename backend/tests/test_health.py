"""Tests for /health, the frontend mount and the error format."""

from backend.main import API_VERSION


def test_health_returns_ok(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "civiclens-api",
        "version": API_VERSION,
    }


def test_frontend_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "CivicLens" in response.text


def test_unknown_page_gives_detail(client):
    response = client.get("/api/v1/no-such-thing")
    assert response.status_code == 404
    assert response.json() == {"detail": "Not Found"}
