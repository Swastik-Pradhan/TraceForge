"""API validation and live Relate-backed endpoint tests."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health_endpoint_reports_relate_primary():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["app"] == "TRACEFORGE API"
    assert data["graph_backend"] == "relate"
    assert data["relate"]["connected"] is True
    assert data["relate"]["version"] == "1.5.0"
    assert data["relate"]["persistent"] is True
    assert data["status"] == "ok"


def test_settings_endpoint_never_exposes_api_key():
    resp = client.get("/api/settings")
    assert resp.status_code == 200
    data = resp.json()
    assert data["graph_backend"] == "relate"
    assert data["relate_connected"] is True
    assert "llm_api_key" not in data
    assert "llm_api_key_configured" in data


def test_rejects_malicious_github_url():
    resp = client.post(
        "/api/repositories/analyze",
        json={"github_url": "file:///etc/passwd"},
    )
    assert resp.status_code == 400
    assert "https://github.com" in resp.json()["detail"]
