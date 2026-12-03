"""FastAPI dependencies."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings
from app.game.session import GameRules
from app.game.store import SessionStore
from app.llm import FakeLLMClient, LLMClient
from app.scenario.parser import load_scenarios


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_llm_client(settings: Settings = Depends(get_settings)) -> LLMClient:
    """A new client on every call.

    Only the session-creation endpoint depends on this: the client is stored in
    the new session and reused for all of its requests (one client per session).
    """
    if settings.llm_provider == "fake":
        return FakeLLMClient()
    # AnthropicClient is added in Step 8.
    raise NotImplementedError("Anthropic provider is not implemented yet (Step 8).")


@lru_cache
def get_session_store() -> SessionStore:
    """The process-wide session store; scenarios are loaded once."""
    settings = get_settings()
    return SessionStore(
        load_scenarios(settings.scenarios_dir),
        GameRules.from_settings(settings),
        settings.log_dir,
    )
