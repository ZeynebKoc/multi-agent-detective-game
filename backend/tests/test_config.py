import pytest
from pydantic import ValidationError

from app.config import ConfigError, Settings

GAME_ENV = (
    "GAME_TIME_LIMIT_SECONDS",
    "WRONG_ACCUSATION_PENALTY_SECONDS",
    "MAX_WRONG_ACCUSATIONS",
)


def test_game_rule_defaults(monkeypatch):
    for name in GAME_ENV:
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert s.game_time_limit_seconds == 600
    assert s.wrong_accusation_penalty_seconds == 120
    assert s.max_wrong_accusations == 2


def test_game_rules_from_env(monkeypatch):
    monkeypatch.setenv("GAME_TIME_LIMIT_SECONDS", "300")
    monkeypatch.setenv("WRONG_ACCUSATION_PENALTY_SECONDS", "0")
    monkeypatch.setenv("MAX_WRONG_ACCUSATIONS", "1")
    s = Settings(_env_file=None)
    assert (s.game_time_limit_seconds, s.wrong_accusation_penalty_seconds) == (300, 0)
    assert s.max_wrong_accusations == 1


@pytest.mark.parametrize(
    "field, value",
    [
        ("game_time_limit_seconds", 0),
        ("wrong_accusation_penalty_seconds", -1),
        ("max_wrong_accusations", 0),
    ],
)
def test_invalid_game_rules_rejected(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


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


def test_llm_call_defaults(monkeypatch):
    for name in ("LLM_TIMEOUT_SECONDS", "LLM_MAX_RETRIES"):
        monkeypatch.delenv(name, raising=False)
    s = Settings(_env_file=None)
    assert (s.llm_timeout_seconds, s.llm_max_retries) == (30, 1)


@pytest.mark.parametrize(
    "field, value", [("llm_timeout_seconds", 0), ("llm_max_retries", -1)]
)
def test_invalid_llm_call_settings_rejected(field, value):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: value})


@pytest.mark.parametrize("key", [None, "", "   "])
def test_anthropic_provider_requires_key(monkeypatch, key):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    kwargs = {} if key is None else {"anthropic_api_key": key}
    with pytest.raises(ConfigError) as info:
        Settings(_env_file=None, llm_provider="anthropic", **kwargs)
    assert str(info.value) == "LLM_PROVIDER=anthropic requires ANTHROPIC_API_KEY to be set"


def test_anthropic_provider_with_key_loads(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value")
    s = Settings(_env_file=None, llm_provider="anthropic")
    assert "sk-secret-value" not in repr(s)


def test_api_key_is_not_printed(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-secret-value")
    s = Settings(_env_file=None)
    assert "sk-secret-value" not in repr(s)
    assert s.anthropic_api_key.get_secret_value() == "sk-secret-value"
