"""Game session endpoints.

Every response has an explicit model, so nothing beyond the listed fields can
reach the client. Before the game ends no response names the killer or carries
hidden scenario text; errors use fixed codes and never echo scenario data.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, StringConstraints

from app.agents.gm_prompt import MAX_REASONING_CHARS
from app.deps import get_llm_client, get_session_store
from app.game.session import (
    GameOverError,
    GameSession,
    GameStateError,
    GameStatus,
    NoHintsLeftError,
    NotStartedError,
    TimeUpError,
)
from app.game.store import ScenarioNotFoundError, SessionNotFoundError, SessionStore
from app.llm.base import LLMClient, LLMError
from app.scenario.models import SLUG_PATTERN

MAX_QUESTION_CHARS = 1000

router = APIRouter(prefix="/sessions", tags=["sessions"])

SlugIn = Annotated[str, StringConstraints(pattern=SLUG_PATTERN, max_length=64)]
QuestionIn = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUESTION_CHARS),
]
ReasoningIn = Annotated[
    str, StringConstraints(strip_whitespace=True, max_length=MAX_REASONING_CHARS)
]

_STATE_ERRORS: dict[type[GameStateError], str] = {
    NotStartedError: "not_started",
    GameOverError: "game_over",
    TimeUpError: "time_up",
    NoHintsLeftError: "no_hints_left",
}


# ---- request / response models ------------------------------------------------


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CreateSessionRequest(_Request):
    scenario_id: SlugIn | None = None


class CreateSessionResponse(BaseModel):
    session_id: str
    scenario_id: str
    time_limit_seconds: int
    remaining_seconds: int


class SessionStateResponse(BaseModel):
    started: bool
    status: GameStatus
    remaining_seconds: int
    wrong_accusations: int
    hints_used: int
    hints_remaining: int
    # Only the hints already given, in the order they were given.
    hints: list[str]
    penalty_seconds: int
    max_wrong_accusations: int


class VictimCardOut(BaseModel):
    name: str
    age: int
    occupation: str
    location: str


class PersonCardOut(BaseModel):
    character_id: str
    name: str
    occupation: str
    location: str


class CaseFileResponse(BaseModel):
    title: str
    summary: str
    victim: VictimCardOut
    people: list[PersonCardOut]
    starting_facts: list[str]


class AskRequest(_Request):
    character_id: SlugIn
    question: QuestionIn


class AskResponse(BaseModel):
    answer: str
    remaining_seconds: int


class HintResponse(BaseModel):
    hint: str
    hints_remaining: int


class AccuseRequest(_Request):
    character_id: SlugIn
    reasoning: ReasoningIn = ""


class AccuseResponse(BaseModel):
    correct: bool
    feedback: str
    status: GameStatus
    remaining_seconds: int
    # Left out of the response (not null) until the game is over.
    culprit_id: str | None = None


# ---- helpers ----------------------------------------------------------------------


def _error(code: int, detail: str) -> HTTPException:
    return HTTPException(status_code=code, detail=detail)


@contextmanager
def _open_game(store: SessionStore, session_id: str) -> Iterator[GameSession]:
    """Lock the session and translate game errors into fixed HTTP errors."""
    try:
        with store.locked(session_id) as game:
            yield game
    except SessionNotFoundError:
        raise _error(status.HTTP_404_NOT_FOUND, "session_not_found") from None
    except GameStateError as exc:
        raise _error(status.HTTP_409_CONFLICT, _STATE_ERRORS[type(exc)]) from None
    except LLMError:
        raise _error(status.HTTP_502_BAD_GATEWAY, "llm_error") from None


def _character_not_found() -> HTTPException:
    return _error(status.HTTP_404_NOT_FOUND, "character_not_found")


def _state_response(game: GameSession) -> SessionStateResponse:
    return SessionStateResponse(
        started=game.started,
        status=game.status,
        remaining_seconds=game.remaining_seconds,
        wrong_accusations=game.wrong_accusations,
        hints_used=game.hints_used,
        hints_remaining=game.hints_remaining,
        hints=list(game.given_hints),
        penalty_seconds=game.rules.penalty_seconds,
        max_wrong_accusations=game.rules.max_wrong_accusations,
    )


StoreDep = Annotated[SessionStore, Depends(get_session_store)]


# ---- endpoints --------------------------------------------------------------------


@router.post(
    "",
    response_model=CreateSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_session(
    store: StoreDep,
    llm: Annotated[LLMClient, Depends(get_llm_client)],
    body: CreateSessionRequest | None = None,
) -> CreateSessionResponse:
    scenario_id = body.scenario_id if body else None
    try:
        game = store.create(llm, scenario_id)
    except ScenarioNotFoundError:
        raise _error(status.HTTP_404_NOT_FOUND, "scenario_not_found") from None
    return CreateSessionResponse(
        session_id=game.session_id,
        scenario_id=game.scenario_id,
        time_limit_seconds=game.rules.time_limit_seconds,
        remaining_seconds=game.remaining_seconds,
    )


@router.get("/{session_id}", response_model=SessionStateResponse)
def get_session(session_id: str, store: StoreDep) -> SessionStateResponse:
    with _open_game(store, session_id) as game:
        return _state_response(game)


@router.post("/{session_id}/start", response_model=SessionStateResponse)
def start(session_id: str, store: StoreDep) -> SessionStateResponse:
    with _open_game(store, session_id) as game:
        game.start()
        return _state_response(game)


@router.get("/{session_id}/case-file", response_model=CaseFileResponse)
def get_case_file(session_id: str, store: StoreDep) -> CaseFileResponse:
    with _open_game(store, session_id) as game:
        case = game.case_file
        return CaseFileResponse(
            title=game.scenario_title,
            summary=case.summary,
            victim=VictimCardOut(
                name=case.victim.name,
                age=case.victim.age,
                occupation=case.victim.occupation,
                location=case.victim.location,
            ),
            people=[
                PersonCardOut(
                    character_id=p.character_id,
                    name=p.name,
                    occupation=p.occupation,
                    location=p.location,
                )
                for p in case.people
            ],
            starting_facts=list(case.starting_facts),
        )


@router.post("/{session_id}/ask", response_model=AskResponse)
def ask(session_id: str, body: AskRequest, store: StoreDep) -> AskResponse:
    with _open_game(store, session_id) as game:
        try:
            exchange = game.ask(body.character_id, body.question)
        except KeyError:
            raise _character_not_found() from None
        # Role and stress level stay on the server.
        return AskResponse(answer=exchange.answer, remaining_seconds=game.remaining_seconds)


@router.post("/{session_id}/hint", response_model=HintResponse)
def hint(session_id: str, store: StoreDep) -> HintResponse:
    with _open_game(store, session_id) as game:
        text = game.request_hint()
        return HintResponse(hint=text, hints_remaining=game.hints_remaining)


@router.post(
    "/{session_id}/accuse",
    response_model=AccuseResponse,
    response_model_exclude_none=True,
)
def accuse(session_id: str, body: AccuseRequest, store: StoreDep) -> AccuseResponse:
    with _open_game(store, session_id) as game:
        try:
            result = game.accuse(body.character_id, body.reasoning)
        except KeyError:
            raise _character_not_found() from None
        return AccuseResponse(
            correct=result.correct,
            feedback=result.feedback,
            status=result.status,
            remaining_seconds=result.remaining_seconds,
            culprit_id=result.culprit_id,
        )
