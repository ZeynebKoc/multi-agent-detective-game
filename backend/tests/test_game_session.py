"""GameSession: server-side timer, hints, penalties and the accusation flow."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agents.gm_prompt import NO_REVEAL_RULE, REVEAL_RULE
from app.config import Settings
from app.game.session import (
    GameOverError,
    GameRules,
    GameSession,
    GameStatus,
    NoHintsLeftError,
    NotStartedError,
    TimeUpError,
)
from app.llm.fake import FakeLLMClient
from app.scenario.models import Scenario
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"
RULES = GameRules(time_limit_seconds=600, penalty_seconds=120, max_wrong_accusations=2)
CULPRIT = "walter-hobbs"
INNOCENT = "eleanor-vance"
OTHER_INNOCENT = "julian-archer"
QUESTION = "Ana anahtarınız nerede?"


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(scope="module")
def scenario() -> Scenario:
    return load_scenario(SCENARIO_PATH)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def llm() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def unstarted(scenario, llm, clock, tmp_path) -> GameSession:
    return GameSession("game-1", scenario, llm, RULES, tmp_path, clock=clock)


@pytest.fixture
def game(unstarted) -> GameSession:
    unstarted.start()
    return unstarted


def make_game(scenario, tmp_path, clock, *, llm=None, rules=RULES):
    llm = llm or FakeLLMClient()
    game = GameSession("game-2", scenario, llm, rules, tmp_path, clock=clock)
    game.start()
    return game, llm


# ---- rules ------------------------------------------------------------------


def test_rules_from_settings():
    settings = Settings(
        _env_file=None,
        game_time_limit_seconds=300,
        wrong_accusation_penalty_seconds=30,
        max_wrong_accusations=3,
    )
    assert GameRules.from_settings(settings) == GameRules(300, 30, 3)


@pytest.mark.parametrize("args", [(0, 120, 2), (600, -1, 2), (600, 120, 0)])
def test_invalid_rules_rejected(args):
    with pytest.raises(ValueError):
        GameRules(*args)


# ---- initial state and time -------------------------------------------------


def test_initial_state(game, scenario):
    assert game.session_id == "game-1"
    assert game.scenario_id == scenario.id
    assert game.started
    assert game.status is GameStatus.ACTIVE
    assert game.remaining_seconds == 600
    assert game.wrong_accusations == 0
    assert (game.hints_used, game.hints_remaining) == (0, 3)
    assert game.given_hints == ()
    assert game.case_file == scenario.case_file
    assert not game.is_time_up


def test_unstarted_game_refuses_actions(unstarted, llm):
    assert not unstarted.started
    with pytest.raises(NotStartedError):
        unstarted.ask(CULPRIT, QUESTION)
    with pytest.raises(NotStartedError):
        unstarted.request_hint()
    with pytest.raises(NotStartedError):
        unstarted.accuse(CULPRIT, "Gerekçe.")
    assert llm.calls == []
    assert unstarted.hints_used == 0
    assert not unstarted.log_path.exists()
    assert unstarted.status is GameStatus.ACTIVE


def test_time_does_not_run_before_start(unstarted, clock):
    clock.advance(1000)
    assert unstarted.remaining_seconds == 600
    assert not unstarted.is_time_up
    unstarted.start()
    clock.advance(10)
    assert unstarted.remaining_seconds == 590


def test_start_is_idempotent(game, clock):
    clock.advance(50)
    game.start()
    assert game.remaining_seconds == 550


def test_remaining_time_follows_the_server_clock(game, clock):
    clock.advance(0.5)
    assert game.remaining_seconds == 600
    clock.advance(9.7)
    assert game.remaining_seconds == 590
    clock.advance(589.5)
    assert game.remaining_seconds == 1
    assert not game.is_time_up


def test_time_is_up_at_the_limit_and_never_negative(game, clock):
    clock.advance(600)
    assert game.is_time_up and game.remaining_seconds == 0
    clock.advance(1000)
    assert game.remaining_seconds == 0


def test_time_up_closes_questions_and_hints_without_llm_calls(game, clock, llm):
    clock.advance(600)
    with pytest.raises(TimeUpError):
        game.ask(CULPRIT, QUESTION)
    with pytest.raises(TimeUpError):
        game.request_hint()
    assert llm.calls == []
    assert game.hints_used == 0
    assert not game.log_path.exists()
    assert game.status is GameStatus.ACTIVE


# ---- questions --------------------------------------------------------------


def test_ask_delegates_to_the_interrogation(scenario, clock, tmp_path):
    game, _ = make_game(scenario, tmp_path, clock, llm=FakeLLMClient(["Zincirimde."]))
    exchange = game.ask(CULPRIT, QUESTION)
    assert exchange.answer == "Zincirimde."
    assert exchange.stress_level == 0
    assert game.log_path.exists()
    assert game.character_ids == tuple(c.id for c in scenario.characters)


def test_ask_unknown_character_raises_key_error(game, llm):
    with pytest.raises(KeyError):
        game.ask("sherlock", QUESTION)
    assert llm.calls == []


# ---- hints ------------------------------------------------------------------


def test_hints_come_in_scenario_order_once_each(game, scenario, llm):
    given = [game.request_hint() for _ in range(3)]
    assert given == list(scenario.hints)
    assert game.given_hints == scenario.hints
    assert (game.hints_used, game.hints_remaining) == (3, 0)
    assert llm.calls == []


def test_fourth_hint_is_refused(game):
    for _ in range(3):
        game.request_hint()
    with pytest.raises(NoHintsLeftError):
        game.request_hint()
    assert game.hints_used == 3


def test_given_hints_grow_one_by_one(game, scenario):
    game.request_hint()
    assert game.given_hints == scenario.hints[:1]
    assert game.hints_remaining == 2


# ---- accusations ------------------------------------------------------------


def test_correct_accusation_wins_and_reveals(game, llm):
    result = game.accuse(CULPRIT, "Aksayan adımlar ve ikinci kilitleme.")
    assert result.correct is True
    assert result.status is GameStatus.WON
    assert result.culprit_id == CULPRIT
    assert result.feedback
    assert game.status is GameStatus.WON
    assert game.wrong_accusations == 0
    assert REVEAL_RULE in llm.calls[-1].system


def test_wrong_accusation_costs_time_and_keeps_the_game_going(game, clock, llm):
    clock.advance(100)
    result = game.accuse(INNOCENT, "Anahtar ondaydı.")
    assert result.correct is False
    assert result.status is GameStatus.ACTIVE
    assert result.culprit_id is None
    assert result.remaining_seconds == 600 - 100 - 120
    assert game.wrong_accusations == 1
    assert NO_REVEAL_RULE in llm.calls[-1].system


def test_reaching_the_wrong_accusation_limit_loses(game, llm):
    first = game.accuse(INNOCENT, "Gerekçe.")
    second = game.accuse(OTHER_INNOCENT, "Gerekçe.")
    assert first.status is GameStatus.ACTIVE and first.culprit_id is None
    assert second.status is GameStatus.LOST
    assert second.culprit_id == CULPRIT
    assert game.wrong_accusations == 2
    assert NO_REVEAL_RULE in llm.calls[0].system
    assert REVEAL_RULE in llm.calls[1].system


def test_accusing_the_same_innocent_twice_counts_twice(game):
    game.accuse(INNOCENT, "Gerekçe.")
    result = game.accuse(INNOCENT, "Yine o.")
    assert game.wrong_accusations == 2
    assert result.status is GameStatus.LOST


def test_single_allowed_wrong_accusation_loses_at_once(scenario, clock, tmp_path):
    game, llm = make_game(scenario, tmp_path, clock, rules=GameRules(600, 120, 1))
    result = game.accuse(INNOCENT, "Gerekçe.")
    assert result.status is GameStatus.LOST
    assert result.culprit_id == CULPRIT
    assert REVEAL_RULE in llm.calls[-1].system


def test_penalty_can_end_the_time_but_accusation_stays_open(game, clock):
    clock.advance(500)
    game.accuse(INNOCENT, "Gerekçe.")
    assert game.is_time_up and game.remaining_seconds == 0
    assert game.status is GameStatus.ACTIVE
    with pytest.raises(TimeUpError):
        game.ask(CULPRIT, QUESTION)
    with pytest.raises(TimeUpError):
        game.request_hint()
    assert game.accuse(CULPRIT, "Gerekçe.").status is GameStatus.WON


def test_wrong_accusation_after_time_up_loses(game, clock, llm):
    clock.advance(601)
    result = game.accuse(INNOCENT, "Gerekçe.")
    assert result.status is GameStatus.LOST
    assert result.culprit_id == CULPRIT
    assert game.wrong_accusations == 1
    assert REVEAL_RULE in llm.calls[-1].system


def test_correct_accusation_after_time_up_wins(game, clock):
    clock.advance(601)
    result = game.accuse(CULPRIT, "Gerekçe.")
    assert result.status is GameStatus.WON
    assert result.culprit_id == CULPRIT


def test_unknown_accused_changes_nothing(game, llm):
    with pytest.raises(KeyError):
        game.accuse("sherlock", "Gerekçe.")
    assert llm.calls == []
    assert game.wrong_accusations == 0
    assert game.status is GameStatus.ACTIVE


def test_gm_failure_leaves_the_state_unchanged(scenario, clock, tmp_path):
    fail = {"on": True}

    def responder(request):
        if fail["on"]:
            raise RuntimeError("network down")
        return "Geri bildirim."

    game, _ = make_game(scenario, tmp_path, clock, llm=FakeLLMClient(responder=responder))
    with pytest.raises(RuntimeError):
        game.accuse(INNOCENT, "Gerekçe.")
    assert game.wrong_accusations == 0
    assert game.remaining_seconds == 600
    assert game.status is GameStatus.ACTIVE
    fail["on"] = False
    assert game.accuse(INNOCENT, "Gerekçe.").feedback == "Geri bildirim."
    assert game.wrong_accusations == 1


# ---- after the game ---------------------------------------------------------


@pytest.mark.parametrize("ending", ["won", "lost"])
def test_everything_is_refused_after_the_game(game, llm, ending):
    if ending == "won":
        game.accuse(CULPRIT, "Gerekçe.")
    else:
        game.accuse(INNOCENT, "Gerekçe.")
        game.accuse(INNOCENT, "Gerekçe.")
    calls = len(llm.calls)
    with pytest.raises(GameOverError):
        game.ask(CULPRIT, QUESTION)
    with pytest.raises(GameOverError):
        game.request_hint()
    with pytest.raises(GameOverError):
        game.accuse(CULPRIT, "Gerekçe.")
    assert len(llm.calls) == calls
    assert game.hints_used == 0


def test_clock_freezes_when_the_game_ends(game, clock):
    clock.advance(42)
    game.accuse(CULPRIT, "Gerekçe.")
    assert game.remaining_seconds == 558
    clock.advance(10_000)
    assert game.remaining_seconds == 558
    assert not game.is_time_up


def test_game_over_is_reported_before_time_up(game, clock):
    clock.advance(601)
    game.accuse(INNOCENT, "Gerekçe.")
    assert game.is_time_up
    with pytest.raises(GameOverError):
        game.request_hint()
    with pytest.raises(GameOverError):
        game.ask(CULPRIT, QUESTION)
