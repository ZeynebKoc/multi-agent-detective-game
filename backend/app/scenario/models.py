"""Domain models for detective scenarios.

A scenario is the single source of truth for one game: the hidden plot
(only the Game Master may see it), the characters with their knowledge and
secrets, the pool of hints the player can request, and the case file, the only
part written for the player's eyes.

The models validate structural rules that must hold for every scenario,
regardless of how it was produced (hand-written Markdown or generated):
exactly one killer, unique character ids, exactly three hints, and so on.
Whether the story itself is logically consistent (e.g. the timeline) is
checked separately, not here.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.scenario.text import normalize_key, normalize_phrase, phrase_length

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
LANGUAGE_PATTERN = r"^[a-z]{2}$"
HINT_COUNT = 3
MIN_CHARACTERS = 3
MIN_KEYWORD_LENGTH = 3

Slug = Annotated[str, StringConstraints(pattern=SLUG_PATTERN)]
NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class CharacterRole(StrEnum):
    KILLER = "killer"
    WITNESS = "witness"
    INNOCENT = "innocent"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)


class TimelineEvent(_FrozenModel):
    """One entry of the true timeline, as written by the scenario author."""

    at: dt.time
    description: NonEmptyStr


class VictimCard(_FrozenModel):
    """The victim as shown to the player in the case file."""

    name: NonEmptyStr
    age: int = Field(ge=1, le=120)
    occupation: NonEmptyStr
    location: NonEmptyStr


class PersonCard(_FrozenModel):
    """One person as shown to the player in the case file.

    Deliberately has no role: the card must not reveal who the killer or the
    witness is. ``character_id`` links the card to a character of the scenario.
    """

    character_id: Slug
    name: NonEmptyStr
    occupation: NonEmptyStr
    location: NonEmptyStr


class CaseFile(_FrozenModel):
    """Everything the player sees before questioning anyone.

    Written by the scenario author and safe to show: it must never repeat a
    character's secrets, misleading statements, role or the hints. The
    starting facts are also given to every character agent as common
    knowledge, so they must be things anybody on the scene could know.
    """

    summary: NonEmptyStr
    victim: VictimCard
    people: tuple[PersonCard, ...] = Field(min_length=1)
    starting_facts: tuple[NonEmptyStr, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_people(self) -> Self:
        ids = [p.character_id for p in self.people]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"duplicate person card ids: {', '.join(duplicates)}")
        return self


class Character(_FrozenModel):
    """A character agent's knowledge set.

    Role rules:
    - killer: must have secrets to hide and misleading statements to give.
    - witness: honest but incomplete; no secrets, no misleading statements.
    - innocent: may hold unrelated secrets (red herrings).
    """

    id: Slug
    name: NonEmptyStr
    role: CharacterRole
    personality: NonEmptyStr
    backstory: NonEmptyStr
    known_facts: tuple[NonEmptyStr, ...] = Field(min_length=1)
    secrets: tuple[NonEmptyStr, ...] = ()
    misleading_statements: tuple[NonEmptyStr, ...] = ()

    @model_validator(mode="after")
    def _check_role_rules(self) -> Self:
        if self.role is CharacterRole.KILLER:
            if not self.secrets:
                raise ValueError("a killer must have at least one secret to hide")
            if not self.misleading_statements:
                raise ValueError("a killer must have at least one misleading statement")
        elif self.role is CharacterRole.WITNESS and (
            self.secrets or self.misleading_statements
        ):
            raise ValueError(
                "a witness must be honest: no secrets or misleading statements"
            )
        return self


class Topic(_FrozenModel):
    """A subject of questioning, recognised by keyword roots.

    Used by the stress engine to count repeated questions on the same subject.
    Server side only: keywords are never sent to the client. Keywords are
    compared in normalised form (case, Turkish diacritics and punctuation
    ignored).
    """

    name: NonEmptyStr
    keywords: tuple[NonEmptyStr, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_keywords(self) -> Self:
        normalized = [normalize_phrase(k) for k in self.keywords]
        short = [k for k in self.keywords if phrase_length(k) < MIN_KEYWORD_LENGTH]
        if short:
            raise ValueError(
                f"keywords must have at least {MIN_KEYWORD_LENGTH} characters: "
                + ", ".join(short)
            )
        duplicates = sorted({n for n in normalized if normalized.count(n) > 1})
        if duplicates:
            raise ValueError(f"duplicate keywords: {', '.join(duplicates)}")
        return self


class Scenario(_FrozenModel):
    """A complete game scenario. Contains secrets: never send it to the client."""

    id: Slug
    title: NonEmptyStr
    language: str = Field(pattern=LANGUAGE_PATTERN)
    case_file: CaseFile
    setting: NonEmptyStr
    victim: NonEmptyStr
    true_story: NonEmptyStr
    timeline: tuple[TimelineEvent, ...] = Field(min_length=1)
    characters: tuple[Character, ...]
    hints: tuple[NonEmptyStr, ...]
    # Optional: without topics every question gets the base stress level.
    topics: tuple[Topic, ...] = ()

    @model_validator(mode="after")
    def _check_consistency(self) -> Self:
        if len(self.characters) < MIN_CHARACTERS:
            raise ValueError(
                f"at least {MIN_CHARACTERS} characters are required, "
                f"found {len(self.characters)}"
            )
        ids = [c.id for c in self.characters]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"duplicate character ids: {', '.join(duplicates)}")
        roles = Counter(c.role for c in self.characters)
        if roles[CharacterRole.KILLER] != 1:
            raise ValueError(
                f"exactly one killer is required, found {roles[CharacterRole.KILLER]}"
            )
        for role in (CharacterRole.WITNESS, CharacterRole.INNOCENT):
            if roles[role] < 1:
                raise ValueError(f"at least one {role.value} is required")
        if len(self.hints) != HINT_COUNT:
            raise ValueError(
                f"exactly {HINT_COUNT} hints are required, found {len(self.hints)}"
            )
        card_ids = [p.character_id for p in self.case_file.people]
        unknown = sorted(set(card_ids) - set(ids))
        if unknown:
            raise ValueError(
                "case file: person cards refer to unknown character ids: "
                + ", ".join(unknown)
            )
        missing = [i for i in ids if i not in card_ids]
        if missing:
            raise ValueError(
                "case file: no person card for character ids: " + ", ".join(missing)
            )
        self._check_topics()
        return self

    def _check_topics(self) -> None:
        names = [normalize_key(t.name) for t in self.topics]
        duplicates = sorted({n for n in names if names.count(n) > 1})
        if duplicates:
            raise ValueError(f"duplicate topic names: {', '.join(duplicates)}")
        keywords = [normalize_phrase(k) for t in self.topics for k in t.keywords]
        duplicates = sorted({k for k in keywords if keywords.count(k) > 1})
        if duplicates:
            raise ValueError(f"duplicate keywords across topics: {', '.join(duplicates)}")

    @property
    def culprit(self) -> Character:
        return next(c for c in self.characters if c.role is CharacterRole.KILLER)

    def get_character(self, character_id: str) -> Character:
        for character in self.characters:
            if character.id == character_id:
                return character
        raise KeyError(f"unknown character id: {character_id}")
