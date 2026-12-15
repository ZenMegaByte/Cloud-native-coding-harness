import pytest
from fastapi.testclient import TestClient

from prprdk_api.main import app, create_app


def test_health_returns_ok() -> None:
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_application_title_reads_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRPRDK_API_TITLE", "PRPRDK Test API")

    assert create_app().title == "PRPRDK Test API"
