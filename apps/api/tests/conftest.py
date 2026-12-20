import pytest


@pytest.fixture(autouse=True)
def isolate_control_settings(monkeypatch):
    monkeypatch.delenv("PRPRDK_CONTROL_USERS", raising=False)
    monkeypatch.delenv("PRPRDK_FRONTEND_DIST", raising=False)
