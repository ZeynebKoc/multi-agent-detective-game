"""FastAPI dependencies."""

from __future__ import annotations

from functools import lru_cache

from fastapi import Depends

from app.config import Settings
from app.llm import FakeLLMClient, LLMClient


@lru_cache
def get_settings() -> Settings:
    return Settings()


def get_llm_client(settings: Settings = Depends(get_settings)) -> LLMClient:
    if settings.llm_provider == "fake":
        return FakeLLMClient()
    # AnthropicClient is added in Step 8.
    raise NotImplementedError("Anthropic provider is not implemented yet (Step 8).")
