from unittest.mock import patch
from fastapi.testclient import TestClient


def test_get_health_root_endpoint(client: TestClient):
    """Test top-level GET /health endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database" in data
    assert "environment" in data
    assert "version" in data
    assert data["version"] == "1.0.0"


def test_get_health_v1_endpoint(client: TestClient):
    """Test GET /api/v1/health endpoint."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert "status" in data
    assert "database" in data


def test_health_check_database_disconnected(client: TestClient):
    """Test that health check correctly reports degraded status when database is disconnected without faking."""
    with patch("app.api.v1.endpoints.health.check_database_connection") as mock_check:
        mock_check.return_value = {
            "status": "disconnected",
            "latency_ms": 15.4,
            "engine": "postgresql",
            "database": "document_intelligence",
            "error": "could not connect to server at localhost:5432",
        }
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"] == "disconnected"
        assert data["error"] == "could not connect to server at localhost:5432"
