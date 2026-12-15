import pytest
from fastapi.testclient import TestClient

from prprdk_api.config import Settings
from prprdk_api.main import app, create_app


def test_health_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_application_title_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRPRDK_API_TITLE", "PRPRDK Test API")

    assert create_app().title == "PRPRDK Test API"


def test_health_remains_available_without_database_configuration() -> None:
    with TestClient(create_app(Settings())) as client:
        assert client.get("/health").status_code == 200
        response = client.post("/api/v1/tasks", json={"title": "Test task"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Database unavailable"}
