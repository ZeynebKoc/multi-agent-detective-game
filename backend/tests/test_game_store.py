"""SessionStore: ids, scenarios, one client per session, per-session locking."""

from __future__ import annotations

import re
import threading
import time
from pathlib import Path

import pytest

from app.game.session import GameRules, NoHintsLeftError
from app.game.store import ScenarioNotFoundError, SessionNotFoundError, SessionStore
from app.llm.fake import FakeLLMClient
from app.scenario.models import Scenario
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"
RULES = GameRules(time_limit_seconds=600, penalty_seconds=120, max_wrong_accusations=2)
QUESTION = "Ana anahtarınız nerede?"


@pytest.fixture(scope="module")
def scenario() -> Scenario:
    return load_scenario(SCENARIO_PATH)


@pytest.fixture
def store(scenario, tmp_path) -> SessionStore:
    return SessionStore({scenario.id: scenario}, RULES, tmp_path, clock=lambda: 0.0)


def start_game(store, llm):
    game = store.create(llm)
    game.start()
    return game


def test_create_uses_a_random_hex_id_and_the_default_scenario(store, scenario):
    game = store.create(FakeLLMClient())
    assert re.fullmatch(r"[0-9a-f]{32}", game.session_id)
    assert game.scenario_id == scenario.id
    assert len(store) == 1
    with store.locked(game.session_id) as found:
        assert found is game


def test_session_ids_are_unique(store):
    ids = {store.create(FakeLLMClient()).session_id for _ in range(50)}
    assert len(ids) == 50


def test_explicit_and_unknown_scenario(store, scenario):
    assert store.create(FakeLLMClient(), scenario.id).scenario_id == scenario.id
    with pytest.raises(ScenarioNotFoundError):
        store.create(FakeLLMClient(), "yok-boyle-senaryo")
    assert len(store) == 1


def test_default_scenario_is_the_first_id(scenario, tmp_path):
    other = scenario.model_copy(update={"id": "a-senaryo"})
    store = SessionStore({scenario.id: scenario, other.id: other}, RULES, tmp_path)
    assert store.default_scenario_id == "a-senaryo"


def test_empty_scenarios_rejected(tmp_path):
    with pytest.raises(ValueError):
        SessionStore({}, RULES, tmp_path)


def test_unknown_session(store):
    with pytest.raises(SessionNotFoundError):
        with store.locked("0" * 32):
            pass


def test_each_session_keeps_its_own_client(store):
    first_llm, second_llm = FakeLLMClient(), FakeLLMClient()
    first = start_game(store, first_llm)
    second = start_game(store, second_llm)
    with store.locked(first.session_id) as game:
        game.ask("walter-hobbs", QUESTION)
        game.accuse("eleanor-vance", "Gerekçe.")
    assert len(first_llm.calls) == 2
    assert second_llm.calls == []
    with store.locked(second.session_id) as game:
        game.ask("septimus-pell", QUESTION)
    assert len(first_llm.calls) == 2 and len(second_llm.calls) == 1


def test_concurrent_hint_requests_give_exactly_three(store):
    game = start_game(store, FakeLLMClient())
    results: list[str] = []
    start = threading.Barrier(6)

    def worker():
        start.wait()
        with store.locked(game.session_id) as locked:
            try:
                results.append(locked.request_hint())
            except NoHintsLeftError:
                results.append("refused")

    threads = [threading.Thread(target=worker) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("refused") == 3
    assert sorted(r for r in results if r != "refused") == sorted(game.given_hints)
    assert game.hints_used == 3


def test_requests_to_one_session_run_one_at_a_time(store):
    state = {"active": 0, "overlap": False}
    guard = threading.Lock()

    def slow(request):
        with guard:
            state["active"] += 1
            state["overlap"] |= state["active"] > 1
        time.sleep(0.05)
        with guard:
            state["active"] -= 1
        return "Yanıt."

    game = start_game(store, FakeLLMClient(responder=slow))

    def worker(character_id):
        with store.locked(game.session_id) as locked:
            locked.ask(character_id, QUESTION)

    threads = [
        threading.Thread(target=worker, args=(c,))
        for c in ("walter-hobbs", "septimus-pell", "eleanor-vance")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert state["overlap"] is False


def test_different_sessions_do_not_wait_for_each_other(store):
    # Both calls must be inside the LLM at the same time to pass the barrier;
    # if one session blocked the other, the barrier would time out.
    meet = threading.Barrier(2, timeout=5)
    errors: list[BaseException] = []

    def responder(request):
        meet.wait()
        return "Yanıt."

    games = [start_game(store, FakeLLMClient(responder=responder)) for _ in range(2)]

    def worker(session_id):
        try:
            with store.locked(session_id) as locked:
                locked.ask("walter-hobbs", QUESTION)
        except BaseException as exc:  # noqa: BLE001 - reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(g.session_id,)) for g in games]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
