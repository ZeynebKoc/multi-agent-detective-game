import pytest

from app.config import Settings
from app.deps import get_llm_client
from app.llm import FakeLLMClient


def test_fake_provider_returns_fake_client():
    client = get_llm_client(Settings(_env_file=None, llm_provider="fake"))
    assert isinstance(client, FakeLLMClient)


def test_anthropic_provider_not_available_yet():
    with pytest.raises(NotImplementedError):
        get_llm_client(Settings(_env_file=None, llm_provider="anthropic"))
