"""Domain models for detective scenarios.

A scenario is the single source of truth for one game: the hidden plot
(only the Game Master may see it), the characters with their knowledge and
secrets, and the pool of hints the player can request.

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

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
LANGUAGE_PATTERN = r"^[a-z]{2}$"
HINT_COUNT = 3
MIN_CHARACTERS = 3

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


class Scenario(_FrozenModel):
    """A complete game scenario. Contains secrets: never send it to the client."""

    id: Slug
    title: NonEmptyStr
    language: str = Field(pattern=LANGUAGE_PATTERN)
    setting: NonEmptyStr
    victim: NonEmptyStr
    true_story: NonEmptyStr
    timeline: tuple[TimelineEvent, ...] = Field(min_length=1)
    characters: tuple[Character, ...]
    hints: tuple[NonEmptyStr, ...]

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
        return self

    @property
    def culprit(self) -> Character:
        return next(c for c in self.characters if c.role is CharacterRole.KILLER)

    def get_character(self, character_id: str) -> Character:
        for character in self.characters:
            if character.id == character_id:
                return character
        raise KeyError(f"unknown character id: {character_id}")
