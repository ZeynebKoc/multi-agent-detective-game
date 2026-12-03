"""AnthropicClient against a fake SDK client. No network."""

from __future__ import annotations

import os
import threading
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from pydantic import SecretStr

from app.llm import LLMError, Message
from app.llm import anthropic_client as ac
from app.llm.anthropic_client import AnthropicClient, thinking_off_config

SECRET = "sk-ant-test-SECRET-123456"
HAIKU = "claude-haiku-5-5"
SONNET = "claude-sonnet-5-5"
REQUEST = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")


def text_block(text):
    return SimpleNamespace(type="text", text=text)


def response(*blocks, stop_reason="end_turn", input_tokens=10, output_tokens=5):
    return SimpleNamespace(
        content=list(blocks),
        stop_reason=stop_reason,
        usage=SimpleNamespace(
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cache_creation_input_tokens=None,
            cache_read_input_tokens=None,
        ),
    )


class FakeSDK:
    """Mimics ``client.messages.create``; replies or raises from a script."""

    def __init__(self, *results):
        self._results = list(results)
        self.calls: list[dict] = []
        self._lock = threading.Lock()
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        with self._lock:
            self.calls.append(kwargs)
            result = self._results.pop(0) if len(self._results) > 1 else self._results[0]
        if isinstance(result, BaseException):
            raise result
        return result


def make_client(*results, model=HAIKU):
    sdk = FakeSDK(*results)
    return AnthropicClient(
        SecretStr(SECRET), model, timeout=30, max_retries=1, sdk_client=sdk
    ), sdk


def status_error(cls, code, error_type="invalid_request_error"):
    resp = httpx2.Response(code, request=REQUEST, headers={"request-id": "req_42"})
    body = {"type": "error", "error": {"type": error_type, "message": "detail from API"}}
    return cls("detail from API", response=resp, body=body)


# ---- parameters -------------------------------------------------------------------


def test_passes_parameters_and_omits_temperature():
    client, sdk = make_client(response(text_block("Buyurun efendim.")))
    history = [Message("user", "İlk soru"), Message("assistant", "İlk yanıt"), Message("user", "İkinci")]
    client.complete("SİSTEM", history, max_tokens=321, temperature=0.4)
    (call,) = sdk.calls
    assert call["model"] == HAIKU
    assert call["system"] == "SİSTEM"
    assert call["max_tokens"] == 321
    assert call["messages"] == [
        {"role": "user", "content": "İlk soru"},
        {"role": "assistant", "content": "İlk yanıt"},
        {"role": "user", "content": "İkinci"},
    ]
    assert "temperature" not in call
    assert "top_p" not in call and "top_k" not in call


@pytest.mark.parametrize(
    "model, thinking",
    [(HAIKU, {"type": "disabled"}), (SONNET, {"type": "between_tools"})],
)
def test_thinking_turned_off_per_model(model, thinking):
    client, sdk = make_client(response(text_block("Evet.")), model=model)
    client.complete("s", [Message("user", "q")])
    assert sdk.calls[0]["thinking"] == thinking
    assert "output_config" not in sdk.calls[0]


def test_unknown_model_lists_supported_models():
    with pytest.raises(ValueError) as info:
        thinking_off_config("claude-opus-5-5")
    assert HAIKU in str(info.value) and SONNET in str(info.value)
    with pytest.raises(ValueError):
        AnthropicClient(SecretStr(SECRET), "claude-opus-5-5", timeout=1, max_retries=0, sdk_client=FakeSDK())


# ---- reply text -------------------------------------------------------------------


def test_joins_text_blocks_and_skips_others():
    client, _ = make_client(
        response(
            SimpleNamespace(type="thinking", thinking=""),
            text_block("Birinci kısım. "),
            text_block("İkinci kısım."),
        )
    )
    assert client.complete("s", [Message("user", "q")]) == "Birinci kısım. İkinci kısım."


@pytest.mark.parametrize("blocks", [(), (text_block("   "),), (SimpleNamespace(type="thinking", thinking="x"),)])
def test_empty_reply_is_an_error(blocks):
    client, _ = make_client(response(*blocks))
    with pytest.raises(LLMError) as info:
        client.complete("s", [Message("user", "q")])
    assert info.value.error_type == "empty_reply"


def test_refusal_is_an_error():
    client, _ = make_client(response(text_block("..."), stop_reason="refusal"))
    with pytest.raises(LLMError) as info:
        client.complete("s", [Message("user", "q")])
    assert info.value.error_type == "refusal"


def test_max_tokens_stop_still_returns_text():
    client, _ = make_client(response(text_block("Yarım kalan"), stop_reason="max_tokens"))
    assert client.complete("s", [Message("user", "q")]) == "Yarım kalan"


# ---- error wrapping ---------------------------------------------------------------


@pytest.mark.parametrize(
    "exc, status",
    [
        (status_error(anthropic.BadRequestError, 400), 400),
        (status_error(anthropic.AuthenticationError, 401, "authentication_error"), 401),
        (status_error(anthropic.RateLimitError, 429, "rate_limit_error"), 429),
        (status_error(anthropic.InternalServerError, 500, "api_error"), 500),
        (anthropic.APIConnectionError(request=REQUEST), None),
        (anthropic.APITimeoutError(REQUEST), None),
    ],
)
def test_sdk_errors_are_wrapped(exc, status):
    client, _ = make_client(exc)
    prompt, question = "GİZLİ İSTEM METNİ", "oyuncunun özel sorusu"
    with pytest.raises(LLMError) as info:
        client.complete(prompt, [Message("user", question)])
    err = info.value
    assert err.__cause__ is exc
    assert err.status_code == status
    text = str(err) + repr(err)
    for forbidden in (SECRET, prompt, question, "detail from API"):
        assert forbidden not in text
    if status is not None:
        assert err.request_id == "req_42"
        assert err.error_type is not None


def test_failed_call_does_not_count_usage():
    client, _ = make_client(status_error(anthropic.BadRequestError, 400))
    with pytest.raises(LLMError):
        client.complete("s", [Message("user", "q")])
    assert client.usage.calls == 0


# ---- API key ----------------------------------------------------------------------


def test_key_goes_only_to_the_sdk_factory(monkeypatch):
    seen = {}

    def factory(api_key, *, timeout, max_retries):
        seen.update(api_key=api_key, timeout=timeout, max_retries=max_retries)
        return FakeSDK(status_error(anthropic.AuthenticationError, 401, "authentication_error"))

    monkeypatch.setattr(ac, "create_sdk_client", factory)
    client = AnthropicClient(SecretStr(SECRET), HAIKU, timeout=12.5, max_retries=1)
    assert seen == {"api_key": SECRET, "timeout": 12.5, "max_retries": 1}
    assert SECRET not in repr(client) and SECRET not in str(client)
    assert SECRET not in repr(vars(client))
    assert SECRET not in os.environ.values()
    with pytest.raises(LLMError) as info:
        client.complete("s", [Message("user", "q")])
    assert SECRET not in str(info.value) and SECRET not in repr(info.value)


@pytest.mark.parametrize("key", [None, SecretStr(""), SecretStr("   ")])
def test_missing_key_is_rejected(key):
    with pytest.raises(ValueError):
        AnthropicClient(key, HAIKU, timeout=1, max_retries=0)


def test_conftest_blocks_real_sdk_client():
    with pytest.raises(RuntimeError, match="fake SDK"):
        AnthropicClient(SecretStr(SECRET), HAIKU, timeout=1, max_retries=0)


# ---- usage ------------------------------------------------------------------------


def test_usage_totals():
    client, _ = make_client(response(text_block("a"), input_tokens=100, output_tokens=7))
    client.complete("s", [Message("user", "q")])
    client.complete("s", [Message("user", "q")])
    u = client.usage
    assert (u.calls, u.input_tokens, u.output_tokens) == (2, 200, 14)


def test_usage_counts_cache_tokens_as_input():
    r = response(text_block("a"), input_tokens=10, output_tokens=1)
    r.usage.cache_creation_input_tokens = 5
    r.usage.cache_read_input_tokens = 3
    client, _ = make_client(r)
    client.complete("s", [Message("user", "q")])
    assert client.usage.input_tokens == 18


def test_usage_is_thread_safe():
    client, _ = make_client(response(text_block("a"), input_tokens=3, output_tokens=2))

    def work():
        for _ in range(200):
            client.complete("s", [Message("user", "q")])

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    u = client.usage
    assert (u.calls, u.input_tokens, u.output_tokens) == (800, 2400, 1600)
