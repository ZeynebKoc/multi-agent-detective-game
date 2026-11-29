import pytest

from app.llm import FakeLLMClient, LLMClient, LLMRequest, Message


def test_fake_client_implements_interface():
    assert isinstance(FakeLLMClient(), LLMClient)


def test_interface_cannot_be_instantiated():
    with pytest.raises(TypeError):
        LLMClient()  # type: ignore[abstract]


def test_returns_default_when_no_script():
    client = FakeLLMClient(default_response="varsayılan")
    assert client.complete("sys", [Message("user", "merhaba")]) == "varsayılan"


def test_returns_scripted_responses_in_order_then_default():
    client = FakeLLMClient(["bir", "iki"], default_response="son")
    msgs = [Message("user", "x")]
    assert [client.complete("s", msgs) for _ in range(3)] == ["bir", "iki", "son"]


def test_responder_takes_priority_over_queue():
    client = FakeLLMClient(["kuyruk"], responder=lambda req: req.system.upper())
    assert client.complete("abc", [Message("user", "x")]) == "ABC"


def test_records_requests_immutably():
    client = FakeLLMClient()
    history = [Message("user", "ilk soru")]
    client.complete("sistem", history, max_tokens=50, temperature=0.1)
    history.append(Message("assistant", "sonradan eklendi"))

    assert len(client.calls) == 1
    call = client.calls[0]
    assert isinstance(call, LLMRequest)
    assert call.system == "sistem"
    assert call.max_tokens == 50
    assert call.temperature == 0.1
    assert call.messages == (Message("user", "ilk soru"),)


def test_instances_do_not_share_state():
    a, b = FakeLLMClient(), FakeLLMClient()
    a.complete("s", [Message("user", "x")])
    assert len(a.calls) == 1
    assert b.calls == []
