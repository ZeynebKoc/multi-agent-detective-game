"""Test-wide guards: no test ever talks to the real Anthropic API.

1. Before any test module (and so ``app.main``) is imported, LLM_PROVIDER is
   forced to "fake" in the process environment. Environment variables win
   over the .env file in pydantic-settings, so a developer .env with
   LLM_PROVIDER=anthropic, or the same variable set in the shell, has no
   effect on the tests. The settings cache is cleared in case it was filled.
2. ``create_sdk_client`` is replaced for every test, so even an explicitly
   built AnthropicClient without an injected fake SDK cannot open a
   connection; it fails loudly instead.
"""

from __future__ import annotations

import os

import pytest

os.environ["LLM_PROVIDER"] = "fake"

from app import deps  # noqa: E402  (must come after the environment override)
from app.llm import anthropic_client  # noqa: E402

deps.get_settings.cache_clear()


class RealAnthropicClientInTests(RuntimeError):
    pass


def _no_real_sdk_client(*args, **kwargs):
    raise RealAnthropicClientInTests(
        "tests must inject a fake SDK client (sdk_client=...)"
    )


@pytest.fixture(autouse=True)
def _block_real_anthropic_client(monkeypatch):
    monkeypatch.setattr(anthropic_client, "create_sdk_client", _no_real_sdk_client)
    deps._shared_anthropic_client.cache_clear()
    yield
    deps._shared_anthropic_client.cache_clear()
