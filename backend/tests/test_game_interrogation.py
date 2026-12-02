"""InterrogationSession: topic matching, stress levels, counters, history and log."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from app.agents.game_master import GameMaster
from app.agents.prompts import NEUTRAL_STRESS_TEXT, STRESS_TEXTS
from app.game.interrogation import InterrogationSession
from app.llm.fake import FakeLLMClient
from app.scenario.models import CharacterRole, Scenario
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"

KEY_QUESTION = "Ana anahtarınız nerede?"
KEY_TOPIC = "Anahtarlar ve kilit"


@pytest.fixture(scope="module")
def scenario() -> Scenario:
    return load_scenario(SCENARIO_PATH)


def make_session(scenario, tmp_path, llm=None, session_id="test-1"):
    llm = llm or FakeLLMClient()
    return InterrogationSession(session_id, GameMaster(scenario, llm), tmp_path), llm


def log_records(session):
    if not session.log_path.exists():
        return []
    lines = session.log_path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_ask_returns_exchange_and_writes_one_log_line(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path, FakeLLMClient(["Zincirimde, efendim."]))
    exchange = session.ask("walter-hobbs", f"  {KEY_QUESTION}  ")
    assert exchange.answer == "Zincirimde, efendim."
    assert exchange.question == KEY_QUESTION
    assert exchange.matched_topics == (KEY_TOPIC,)
    assert exchange.stress_level == 0
    (record,) = log_records(session)
    assert session.log_path == tmp_path / "test-1.jsonl"
    assert {k: v for k, v in record.items() if k != "timestamp"} == {
        "session_id": "test-1",
        "character_id": "walter-hobbs",
        "matched_topics": [KEY_TOPIC],
        "stress_level": 0,
        "question": KEY_QUESTION,
        "answer": "Zincirimde, efendim.",
    }


def test_repeated_topic_raises_the_level_in_the_prompt(scenario, tmp_path):
    session, llm = make_session(scenario, tmp_path)
    levels = [session.ask("walter-hobbs", KEY_QUESTION).stress_level for _ in range(5)]
    assert levels == [0, 1, 2, 3, 3]
    killer_texts = STRESS_TEXTS[CharacterRole.KILLER]
    assert NEUTRAL_STRESS_TEXT in llm.calls[0].system
    for call, level in zip(llm.calls[1:], levels[1:], strict=True):
        assert killer_texts[level - 1] in call.system
    assert session.topic_count("walter-hobbs", KEY_TOPIC) == 5
    assert [r["stress_level"] for r in log_records(session)] == levels


def test_innocent_is_more_sensitive(scenario, tmp_path):
    session, llm = make_session(scenario, tmp_path)
    levels = [
        session.ask("julian-archer", "Borcunuz var mı?").stress_level for _ in range(4)
    ]
    assert levels == [1, 2, 3, 3]
    assert STRESS_TEXTS[CharacterRole.INNOCENT][0] in llm.calls[0].system


def test_witness_uses_the_base_level(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path)
    levels = [
        session.ask("septimus-pell", "Koridorda adımlar duydunuz mu?").stress_level
        for _ in range(2)
    ]
    assert levels == [0, 1]


def test_highest_matched_topic_wins(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path)
    session.ask("walter-hobbs", KEY_QUESTION)
    session.ask("walter-hobbs", KEY_QUESTION)
    exchange = session.ask("walter-hobbs", "Peterborough'da anahtarı kime verdiniz?")
    assert set(exchange.matched_topics) == {KEY_TOPIC, "Peterborough tartışması"}
    assert exchange.stress_level == 2


def test_unmatched_question_is_level_zero_and_counts_nothing(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path)
    for _ in range(3):
        exchange = session.ask("eleanor-vance", "Yolculuk nasıl geçiyordu?")
        assert exchange.matched_topics == ()
        assert exchange.stress_level == 0
    assert log_records(session)[-1]["matched_topics"] == []


def test_counters_are_independent_between_characters(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path)
    for _ in range(3):
        session.ask("walter-hobbs", KEY_QUESTION)
    assert session.ask("septimus-pell", KEY_QUESTION).stress_level == 0
    assert session.topic_count("walter-hobbs", KEY_TOPIC) == 3
    assert session.topic_count("septimus-pell", KEY_TOPIC) == 1
    assert session.topic_count("eleanor-vance", KEY_TOPIC) == 0


def test_llm_failure_changes_neither_counter_nor_history_nor_log(scenario, tmp_path):
    def boom(request):
        raise RuntimeError("network down")

    session, _ = make_session(scenario, tmp_path, FakeLLMClient(responder=boom))
    with pytest.raises(RuntimeError):
        session.ask("walter-hobbs", KEY_QUESTION)
    assert session.topic_count("walter-hobbs", KEY_TOPIC) == 0
    assert session.history("walter-hobbs") == ()
    assert log_records(session) == []
    assert not session.log_path.exists()


def test_llm_failure_after_a_success_keeps_the_earlier_state(scenario, tmp_path):
    fail = {"on": False}

    def responder(request):
        if fail["on"]:
            raise RuntimeError("network down")
        return "Yanıt."

    session, _ = make_session(scenario, tmp_path, FakeLLMClient(responder=responder))
    session.ask("walter-hobbs", KEY_QUESTION)
    fail["on"] = True
    with pytest.raises(RuntimeError):
        session.ask("walter-hobbs", KEY_QUESTION)
    assert session.topic_count("walter-hobbs", KEY_TOPIC) == 1
    assert len(session.history("walter-hobbs")) == 2
    assert len(log_records(session)) == 1
    fail["on"] = False
    assert session.ask("walter-hobbs", KEY_QUESTION).stress_level == 1


def test_empty_question_changes_nothing(scenario, tmp_path):
    session, llm = make_session(scenario, tmp_path)
    with pytest.raises(ValueError):
        session.ask("walter-hobbs", "   ")
    assert llm.calls == []
    assert log_records(session) == []


def test_unknown_character_rejected(scenario, tmp_path):
    session, llm = make_session(scenario, tmp_path)
    with pytest.raises(KeyError, match="unknown character id"):
        session.ask("sherlock", KEY_QUESTION)
    assert llm.calls == []


def test_invalid_session_id_rejected(scenario, tmp_path):
    with pytest.raises(ValueError, match="invalid session_id"):
        make_session(scenario, tmp_path, session_id="../kacak")


def test_log_failure_does_not_stop_the_game(scenario, tmp_path, caplog):
    blocker = tmp_path / "file"
    blocker.write_text("x", encoding="utf-8")
    session, _ = make_session(scenario, blocker)
    with caplog.at_level(logging.WARNING):
        exchange = session.ask("walter-hobbs", KEY_QUESTION)
    assert exchange.answer
    assert session.topic_count("walter-hobbs", KEY_TOPIC) == 1
    assert "could not write conversation log" in caplog.text


def test_log_contains_no_prompt_or_hidden_knowledge(scenario, tmp_path):
    session, _ = make_session(scenario, tmp_path)
    for character in scenario.characters:
        session.ask(character.id, KEY_QUESTION)
    raw = session.log_path.read_text(encoding="utf-8")
    hidden = [scenario.true_story, *scenario.hints]
    for character in scenario.characters:
        hidden += [*character.known_facts, *character.secrets]
        hidden += list(character.misleading_statements)
    for text in hidden:
        assert text not in raw


def test_full_history_is_sent_without_a_window(scenario, tmp_path):
    session, llm = make_session(scenario, tmp_path)
    for i in range(12):
        session.ask("septimus-pell", f"Soru {i}?")
    assert len(llm.calls[-1].messages) == 23
    assert llm.calls[-1].messages[0].content == "Soru 0?"
    assert len(session.history("septimus-pell")) == 24


def test_sessions_are_isolated(scenario, tmp_path):
    first, _ = make_session(scenario, tmp_path, session_id="a")
    second, _ = make_session(scenario, tmp_path, session_id="b")
    first.ask("walter-hobbs", KEY_QUESTION)
    assert second.ask("walter-hobbs", KEY_QUESTION).stress_level == 0
    assert second.history("walter-hobbs")[0].content == KEY_QUESTION
    assert len(second.history("walter-hobbs")) == 2
    assert first.log_path != second.log_path
