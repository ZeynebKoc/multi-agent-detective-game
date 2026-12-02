"""Stress engine: repeated questions on the same topic raise a character's stress.

Plain code, no LLM. A question is matched against the scenario's topics by
keyword roots; a per-character, per-topic counter of earlier questions gives
the base level, and the character's role adds its sensitivity. The resulting
level (0..MAX_STRESS_LEVEL) is passed to the prompt builder as layer 3.
"""

from __future__ import annotations

from collections.abc import Iterable

from app.scenario.models import CharacterRole, Topic
from app.scenario.text import normalize_phrase

# All tunable numbers live here.
MAX_STRESS_LEVEL = 3
ROLE_SENSITIVITY: dict[CharacterRole, int] = {
    CharacterRole.KILLER: 0,
    CharacterRole.WITNESS: 0,
    CharacterRole.INNOCENT: 1,
}


def match_topics(scenario_topics: Iterable[Topic], question: str) -> tuple[str, ...]:
    """Names of the topics the question touches, in scenario order.

    Question and keywords are normalised (case, Turkish diacritics and
    punctuation ignored). A keyword matches when some word of the question
    starts with it; a multi-word keyword matches when that phrase starts at a
    word boundary. Both rules are the same check: " " + keyword is a
    substring of " " + question.
    """
    text = " " + normalize_phrase(question)
    return tuple(
        topic.name
        for topic in scenario_topics
        if any(" " + normalize_phrase(k) in text for k in topic.keywords)
    )


def base_level(previous_questions: int) -> int:
    """0 for the first question on a topic, 1 for the second, ... capped."""
    if previous_questions < 0:
        raise ValueError(f"previous_questions must be >= 0, got {previous_questions}")
    return min(previous_questions, MAX_STRESS_LEVEL)


def stress_level(role: CharacterRole, previous_counts: Iterable[int]) -> int:
    """Level for one question, given the earlier-question count of each matched topic.

    No matched topic means level 0. Otherwise the highest base level among
    the matched topics plus the role's sensitivity, capped.
    """
    counts = list(previous_counts)
    if not counts:
        return 0
    level = max(base_level(n) for n in counts) + ROLE_SENSITIVITY[role]
    return min(level, MAX_STRESS_LEVEL)


class StressTracker:
    """Per-character, per-topic counters of answered questions.

    ``level`` only reads; ``record`` is called by the caller after the agent
    answered successfully, so a failed LLM call never moves the counters.
    """

    def __init__(self) -> None:
        self._counts: dict[tuple[str, str], int] = {}

    def count(self, character_id: str, topic: str) -> int:
        return self._counts.get((character_id, topic), 0)

    def level(self, character_id: str, role: CharacterRole, topics: Iterable[str]) -> int:
        return stress_level(role, (self.count(character_id, t) for t in topics))

    def record(self, character_id: str, topics: Iterable[str]) -> None:
        for topic in topics:
            key = (character_id, topic)
            self._counts[key] = self._counts.get(key, 0) + 1
