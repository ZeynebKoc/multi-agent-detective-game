from app.config import Settings


def test_defaults_are_safe(monkeypatch):
    for name in ("LLM_PROVIDER", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL", "DEBUG_MODE", "CORS_ORIGINS"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert s.llm_provider == "fake"
    assert s.anthropic_api_key is None
    assert s.debug_mode is False
    assert s.cors_origin_list == ["http://localhost:5173"]


def test_env_override_and_origin_parsing(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://a.test, http://b.test ,")
    monkeypatch.setenv("DEBUG_MODE", "true")
    s = Settings(_env_file=None)
    assert s.cors_origin_list == ["http://a.test", "http://b.test"]
    assert s.debug_mode is True


def test_api_key_is_not_printed(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value")
    s = Settings(_env_file=None)
    assert "sk-secret-value" not in repr(s)
    assert s.anthropic_api_key.get_secret_value() == "sk-secret-value"
