"""One game: an interrogation plus the rules around it.

Time is measured on the server with an injectable clock; the client's clock is
never trusted. The clock starts with start(), not on creation. Remaining time = limit - elapsed - wrong accusations * penalty.
When it reaches zero, questions and hints are closed but a final accusation is
still accepted. Correctness of an accusation is decided by code; the Game
Master's LLM only words the feedback.

Not thread-safe: the session store serialises access to one session.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.agents.game_master import GameMaster, accuses_culprit
from app.config import Settings
from app.game.interrogation import Exchange, InterrogationSession
from app.llm.base import LLMClient
from app.scenario.models import CaseFile, Scenario

Clock = Callable[[], float]


class GameStatus(StrEnum):
    ACTIVE = "active"
    WON = "won"
    LOST = "lost"


@dataclass(frozen=True)
class GameRules:
    time_limit_seconds: int
    penalty_seconds: int
    max_wrong_accusations: int

    def __post_init__(self) -> None:
        if self.time_limit_seconds <= 0:
            raise ValueError("time_limit_seconds must be positive")
        if self.penalty_seconds < 0:
            raise ValueError("penalty_seconds must not be negative")
        if self.max_wrong_accusations < 1:
            raise ValueError("max_wrong_accusations must be at least 1")

    @classmethod
    def from_settings(cls, settings: Settings) -> GameRules:
        return cls(
            time_limit_seconds=settings.game_time_limit_seconds,
            penalty_seconds=settings.wrong_accusation_penalty_seconds,
            max_wrong_accusations=settings.max_wrong_accusations,
        )


class GameStateError(Exception):
    """The request is valid but the game state does not allow it."""


class NotStartedError(GameStateError):
    pass


class GameOverError(GameStateError):
    pass


class TimeUpError(GameStateError):
    pass


class NoHintsLeftError(GameStateError):
    pass


@dataclass(frozen=True)
class AccusationResult:
    correct: bool
    feedback: str
    status: GameStatus
    remaining_seconds: int
    # Set only when this accusation ended the game.
    culprit_id: str | None


class GameSession:
    def __init__(
        self,
        session_id: str,
        scenario: Scenario,
        llm: LLMClient,
        rules: GameRules,
        log_dir: str | Path,
        *,
        clock: Clock = time.monotonic,
    ) -> None:
        self._scenario = scenario
        self._rules = rules
        self._clock = clock
        self._game_master = GameMaster(scenario, llm)
        self._interrogation = InterrogationSession(session_id, self._game_master, log_dir)
        self._started_at: float | None = None
        self._ended_at: float | None = None
        self._status = GameStatus.ACTIVE
        self._wrong_accusations = 0
        self._hints_used = 0

    # ---- read-only state -----------------------------------------------------

    @property
    def session_id(self) -> str:
        return self._interrogation.session_id

    @property
    def scenario_id(self) -> str:
        return self._scenario.id

    @property
    def scenario_title(self) -> str:
        return self._scenario.title

    @property
    def case_file(self) -> CaseFile:
        """The only part of the scenario that may be shown to the player."""
        return self._scenario.case_file

    @property
    def rules(self) -> GameRules:
        return self._rules

    @property
    def started(self) -> bool:
        return self._started_at is not None

    @property
    def status(self) -> GameStatus:
        return self._status

    @property
    def wrong_accusations(self) -> int:
        return self._wrong_accusations

    @property
    def hints_used(self) -> int:
        return self._hints_used

    @property
    def hints_remaining(self) -> int:
        return len(self._scenario.hints) - self._hints_used

    @property
    def given_hints(self) -> tuple[str, ...]:
        """Hints already given to the player, in the order they were given."""
        return self._scenario.hints[: self._hints_used]

    @property
    def character_ids(self) -> tuple[str, ...]:
        return self._interrogation.character_ids

    @property
    def log_path(self) -> Path:
        return self._interrogation.log_path

    @property
    def remaining_seconds(self) -> int:
        """Whole seconds left, rounded up, never below zero.

        Rounded up so that 0 is shown only when the time is really up.
        """
        return max(0, math.ceil(self._remaining()))

    @property
    def is_time_up(self) -> bool:
        return self._remaining() <= 0

    # ---- actions -------------------------------------------------------------

    def start(self) -> None:
        """Start the clock. Later calls change nothing."""
        if self._started_at is None:
            self._started_at = self._clock()

    def ask(self, character_id: str, question: str) -> Exchange:
        self._require_playable()
        return self._interrogation.ask(character_id, question)

    def request_hint(self) -> str:
        """Next hint in scenario order (least to most revealing)."""
        self._require_playable()
        if self.hints_remaining <= 0:
            raise NoHintsLeftError("no hints left")
        hint = self._scenario.hints[self._hints_used]
        self._hints_used += 1
        return hint

    def accuse(self, character_id: str, reasoning: str) -> AccusationResult:
        """Judge an accusation and update the game state.

        The game ends on a correct accusation, on any accusation after the time
        is up, or when the wrong accusation limit is reached. Only that final
        accusation may reveal the truth. If the Game Master's call fails, the
        state is left unchanged.
        """
        self._require_active()
        correct = accuses_culprit(self._scenario, character_id)
        ends_game = (
            correct
            or self.is_time_up
            or self._wrong_accusations + 1 >= self._rules.max_wrong_accusations
        )
        verdict = self._game_master.judge(
            character_id, reasoning, reveal_truth=ends_game
        )
        if not correct:
            self._wrong_accusations += 1
        if ends_game:
            self._status = GameStatus.WON if correct else GameStatus.LOST
            self._ended_at = self._clock()
        return AccusationResult(
            correct=correct,
            feedback=verdict.feedback,
            status=self._status,
            remaining_seconds=self.remaining_seconds,
            culprit_id=self._scenario.culprit.id if ends_game else None,
        )

    # ---- internals -----------------------------------------------------------

    def _remaining(self) -> float:
        if self._started_at is None:
            return float(self._rules.time_limit_seconds)
        now = self._ended_at if self._ended_at is not None else self._clock()
        penalty = self._wrong_accusations * self._rules.penalty_seconds
        return self._rules.time_limit_seconds - (now - self._started_at) - penalty

    def _require_active(self) -> None:
        if self._started_at is None:
            raise NotStartedError("the game has not started")
        if self._status is not GameStatus.ACTIVE:
            raise GameOverError("the game is over")

    def _require_playable(self) -> None:
        self._require_active()
        if self.is_time_up:
            raise TimeUpError("time is up")
