"""FastAPI dependencies."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends
from pydantic import SecretStr

from app.config import Settings
from app.game.session import GameRules
from app.game.store import SessionStore
from app.llm import FakeLLMClient, LLMClient
from app.llm.anthropic_client import AnthropicClient
from app.scenario.parser import load_scenarios


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_llm_client(settings: Settings = Depends(get_settings)) -> LLMClient:
    """The LLM client for a new session.

    Only the session-creation endpoint depends on this; the session stores
    the client it got and uses it for all of its requests. Fake: a new client
    per session. Anthropic: one shared client for the process (the SDK client
    is thread-safe, the usage counter is locked, and conversation history
    lives in the agents, not in the client).
    """
    if settings.llm_provider == "fake":
        return FakeLLMClient()
    return _shared_anthropic_client(
        settings.anthropic_api_key,
        settings.anthropic_model,
        settings.llm_timeout_seconds,
        settings.llm_max_retries,
    )


@lru_cache
def _shared_anthropic_client(
    api_key: SecretStr, model: str, timeout: float, max_retries: int
) -> AnthropicClient:
    return AnthropicClient(api_key, model, timeout=timeout, max_retries=max_retries)


@lru_cache
def get_session_store() -> SessionStore:
    """The process-wide session store; scenarios are loaded once."""
    settings = get_settings()
    return SessionStore(
        load_scenarios(settings.scenarios_dir),
        GameRules.from_settings(settings),
        settings.log_dir,
    )
