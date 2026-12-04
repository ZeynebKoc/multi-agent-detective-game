"""The Game Master: package distribution and the final verdict.

Distribution and correctness are plain code. The LLM is used only to word the
feedback on the player's reasoning, and it cannot change the verdict.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.character import CharacterAgent
from app.agents.gm_prompt import SAFE_FEEDBACK, build_gm_prompt, build_gm_user_message
from app.agents.package import AgentPackage
from app.llm.base import LLMClient, Message
from app.scenario.models import Character, Scenario
from app.scenario.text import normalize_phrase

FEEDBACK_MAX_TOKENS = 500
FEEDBACK_TEMPERATURE = 0.4
MIN_TOKEN_CHARS = 3


@dataclass(frozen=True)
class Verdict:
    correct: bool
    accused_id: str
    feedback: str


def accuses_culprit(scenario: Scenario, accused_id: str) -> bool:
    """True when the accused is the killer. KeyError for an unknown id."""
    accused = scenario.get_character(accused_id)
    return accused.id == scenario.culprit.id


def _tokens(*texts: str) -> frozenset[str]:
    return frozenset(
        w for text in texts for w in normalize_phrase(text).split() if len(w) >= MIN_TOKEN_CHARS
    )


def _occupation(scenario: Scenario, character_id: str) -> str:
    return next(
        (p.occupation for p in scenario.case_file.people if p.character_id == character_id), ""
    )


# Names match whole words; occupations match as prefixes (suffix without apostrophe).
@dataclass(frozen=True)
class CulpritGuard:
    names: frozenset[str]
    occupation_roots: frozenset[str]

    @classmethod
    def for_accusation(cls, scenario: Scenario, accused: Character) -> CulpritGuard:
        culprit = scenario.culprit
        allowed = _tokens(accused.name, accused.id, _occupation(scenario, accused.id))
        return cls(
            names=_tokens(culprit.name, culprit.id) - allowed,
            occupation_roots=_tokens(_occupation(scenario, culprit.id)) - allowed,
        )

    def leaks(self, text: str) -> bool:
        return any(
            w in self.names or any(w.startswith(r) for r in self.occupation_roots)
            for w in normalize_phrase(text).split()
        )


class GameMaster:
    def __init__(self, scenario: Scenario, llm: LLMClient) -> None:
        self.scenario = scenario
        self._llm = llm

    def distribute_packages(self) -> dict[str, AgentPackage]:
        """One knowledge package per character, in scenario order. No LLM call."""
        return {
            character.id: AgentPackage.from_scenario(self.scenario, character.id)
            for character in self.scenario.characters
        }

    def create_agents(self, llm: LLMClient | None = None) -> dict[str, CharacterAgent]:
        """One isolated agent per character, each with its own empty history."""
        client = llm if llm is not None else self._llm
        return {
            character_id: CharacterAgent(package, client)
            for character_id, package in self.distribute_packages().items()
        }

    def judge(
        self, accused_id: str, reasoning: str, *, reveal_truth: bool = False
    ) -> Verdict:
        """Decide the accusation by code, then word the feedback with the LLM.

        With ``reveal_truth=False`` the feedback must not give away the killer
        or the hidden plot (the game may go on after a wrong accusation).
        """
        accused = self.scenario.get_character(accused_id)
        correct = accuses_culprit(self.scenario, accused_id)
        system = build_gm_prompt(
            self.scenario, accused, correct=correct, reveal_truth=reveal_truth
        )
        messages = [Message("user", build_gm_user_message(accused, reasoning))]
        feedback = self._feedback(system, messages)
        if not reveal_truth and not correct:
            guard = CulpritGuard.for_accusation(self.scenario, accused)
            if guard.leaks(feedback):
                feedback = self._feedback(system, messages)
                if guard.leaks(feedback):
                    feedback = SAFE_FEEDBACK
        return Verdict(correct=correct, accused_id=accused.id, feedback=feedback)

    def _feedback(self, system: str, messages: list[Message]) -> str:
        return self._llm.complete(
            system,
            messages,
            max_tokens=FEEDBACK_MAX_TOKENS,
            temperature=FEEDBACK_TEMPERATURE,
        ).strip()
