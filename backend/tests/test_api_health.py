import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.deps import get_settings
from app.main import app


@pytest.fixture
def client():
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, llm_provider="fake", anthropic_api_key="sk-secret-value"
    )
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health_ok(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "llm_provider": "fake", "debug": False}


def test_health_does_not_leak_secrets(client):
    assert "sk-secret-value" not in client.get("/api/health").text
