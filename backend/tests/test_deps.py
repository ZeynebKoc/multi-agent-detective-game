from types import SimpleNamespace

from pydantic import SecretStr

from app.config import Settings
from app.deps import get_llm_client, get_settings
from app.llm import FakeLLMClient
from app.llm import anthropic_client as ac
from app.llm.anthropic_client import AnthropicClient


def test_tests_always_run_with_the_fake_provider():
    # conftest forces LLM_PROVIDER=fake, whatever .env or the shell says.
    settings = get_settings()
    assert settings.llm_provider == "fake"
    assert isinstance(get_llm_client(settings), FakeLLMClient)


def test_fake_provider_returns_a_new_fake_client_each_time():
    settings = Settings(_env_file=None, llm_provider="fake")
    first, second = get_llm_client(settings), get_llm_client(settings)
    assert isinstance(first, FakeLLMClient)
    assert first is not second


def test_anthropic_provider_returns_one_shared_client(monkeypatch):
    built = []

    def factory(api_key, *, timeout, max_retries):
        built.append((timeout, max_retries))
        return SimpleNamespace(messages=None)

    monkeypatch.setattr(ac, "create_sdk_client", factory)
    settings = Settings(
        _env_file=None,
        llm_provider="anthropic",
        anthropic_api_key=SecretStr("sk-test"),
        anthropic_model="claude-haiku-5-5",
        llm_timeout_seconds=7,
        llm_max_retries=0,
    )
    first, second = get_llm_client(settings), get_llm_client(settings)
    assert isinstance(first, AnthropicClient)
    assert first is second
    assert built == [(7, 0)]
