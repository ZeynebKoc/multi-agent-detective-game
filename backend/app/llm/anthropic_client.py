"""LLM client backed by the Anthropic Messages API (sync SDK)."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Sequence

import anthropic
from pydantic import SecretStr

from app.llm.base import LLMClient, LLMError, Message

# How to turn extended thinking off differs per model. Both models think by default when the
# ``thinking`` field is left out. Haiku 5.5 accepts "disabled" (at effort
# "high" or below; its default effort is "medium"); Sonnet 5.5 rejects
# "disabled" and uses "between_tools" (at effort "high" or below; default
# "high"). Effort is not sent, so the model default applies.
THINKING_OFF: dict[str, dict[str, str]] = {
    "claude-haiku-5-5": {"type": "disabled"},
    "claude-sonnet-5-5": {"type": "between_tools"},
}


def thinking_off_config(model: str) -> dict[str, str]:
    """The ``thinking`` value that turns thinking off for ``model``."""
    try:
        return dict(THINKING_OFF[model])
    except KeyError:
        supported = ", ".join(sorted(THINKING_OFF))
        raise ValueError(
            f"unsupported model {model!r}; supported models: {supported}"
        ) from None


def create_sdk_client(
    api_key: str, *, timeout: float, max_retries: int
) -> anthropic.Anthropic:
    """Build the vendor client. Tests replace this function (no network)."""
    return anthropic.Anthropic(api_key=api_key, timeout=timeout, max_retries=max_retries)


@dataclass(frozen=True)
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class AnthropicClient(LLMClient):
    """Real client. Thread-safe: the SDK client is, and the usage counter is locked.

    The API key is passed straight to the SDK; it is never stored on this
    object, written to ``os.environ`` or put in an error message.
    """

    def __init__(
        self,
        api_key: SecretStr,
        model: str,
        *,
        timeout: float,
        max_retries: int,
        sdk_client: Any | None = None,
    ) -> None:
        self._thinking = thinking_off_config(model)
        self._model = model
        if sdk_client is None:
            key = api_key.get_secret_value() if api_key is not None else ""
            if not key.strip():
                raise ValueError("an Anthropic API key is required")
            sdk_client = create_sdk_client(key, timeout=timeout, max_retries=max_retries)
        self._sdk = sdk_client
        self._lock = threading.Lock()
        self._usage = Usage()

    def __repr__(self) -> str:
        return f"AnthropicClient(model={self._model!r})"

    @property
    def model(self) -> str:
        return self._model

    @property
    def usage(self) -> Usage:
        """Totals over all successful calls so far."""
        with self._lock:
            return self._usage

    def complete(
        self,
        system: str,
        messages: Sequence[Message],
        *,
        max_tokens: int = 1024,
        temperature: float = 0.7,  # ignored: API 2026-10-21 rejects sampling params
    ) -> str:
        try:
            response = self._sdk.messages.create(
                model=self._model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": m.role, "content": m.content} for m in messages],
                thinking=self._thinking,
            )
        except anthropic.APIStatusError as exc:
            raise LLMError(
                f"Anthropic API error ({type(exc).__name__}, status {exc.status_code})",
                status_code=exc.status_code,
                error_type=_error_type(getattr(exc, "body", None)),
                request_id=getattr(exc, "request_id", None),
            ) from exc
        except anthropic.AnthropicError as exc:
            raise LLMError(f"Anthropic request failed ({type(exc).__name__})") from exc

        self._record_usage(getattr(response, "usage", None))
        if getattr(response, "stop_reason", None) == "refusal":
            raise LLMError("the model refused to answer", error_type="refusal")
        text = "".join(
            block.text for block in response.content if getattr(block, "type", None) == "text"
        ).strip()
        if not text:
            raise LLMError("the model returned an empty reply", error_type="empty_reply")
        return text

    def _record_usage(self, usage: Any) -> None:
        input_tokens = sum(
            getattr(usage, name, None) or 0
            for name in (
                "input_tokens",
                "cache_creation_input_tokens",
                "cache_read_input_tokens",
            )
        )
        output_tokens = getattr(usage, "output_tokens", None) or 0
        with self._lock:
            u = self._usage
            self._usage = Usage(
                calls=u.calls + 1,
                input_tokens=u.input_tokens + input_tokens,
                output_tokens=u.output_tokens + output_tokens,
            )


def _error_type(body: object) -> str | None:
    """The API's error type (e.g. ``invalid_request_error``), if the body has one."""
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("type"), str):
            return error["type"]
    return None
