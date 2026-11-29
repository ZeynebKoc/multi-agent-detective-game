"""Deterministic LLM client for tests and offline development."""

from __future__ import annotations

from collections import deque
from typing import Callable, Iterable, Sequence

from app.llm.base import LLMClient, LLMRequest, Message

Responder = Callable[[LLMRequest], str]


class FakeLLMClient(LLMClient):
    """Returns scripted replies and records every request it receives.

    Reply selection order:
    1. ``responder`` callable, if given;
    2. next item of ``responses`` (FIFO);
    3. ``default_response``.
    """

    def __init__(
        self,
        responses: Iterable[str] | None = None,
        *,
        default_response: str = "[fake] Yanıt.",
        responder: Responder | None = None,
    ) -> None:
        self._queue: deque[str] = deque(responses or [])
        self._default = default_response
        self._responder = responder
        self.calls: list[LLMRequest] = []

    def complete(
        self,
        system: str,
        messages: Sequence[Message],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> str:
        request = LLMRequest(
            system=system,
            messages=tuple(messages),
            max_tokens=max_tokens,
            temperature=temperature,
        )
        self.calls.append(request)
        if self._responder is not None:
            return self._responder(request)
        if self._queue:
            return self._queue.popleft()
        return self._default
