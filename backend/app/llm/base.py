"""LLM client interface shared by the real and the fake implementations."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Literal, Sequence

Role = Literal["user", "assistant"]


@dataclass(frozen=True)
class Message:
    """A single chat message. The system prompt is passed separately."""

    role: Role
    content: str


@dataclass(frozen=True)
class LLMRequest:
    """Immutable record of one completion request (used by the fake client)."""

    system: str
    messages: tuple[Message, ...]
    max_tokens: int
    temperature: float


class LLMError(Exception):
    """A completion request failed (network, API error, empty or refused reply).

    The message never contains the API key, the prompt or the player's text;
    the vendor exception, if any, is kept as ``__cause__``.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_type: str | None = None,
        request_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_type = error_type
        self.request_id = request_id


class LLMClient(ABC):
    """Minimal interface every agent talks to.

    Agents never see the vendor SDK; this keeps tests deterministic and the
    provider replaceable.
    """

    @abstractmethod
    def complete(
        self,
        system: str,
        messages: Sequence[Message],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,
    ) -> str:
        """Return the assistant reply text for the given system prompt and history."""
