"""The Game Master: package distribution and the final verdict.

Distribution and correctness are plain code. The LLM is used only to word the
feedback on the player's reasoning, and it cannot change the verdict.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.agents.character import CharacterAgent
from app.agents.gm_prompt import build_gm_prompt, build_gm_user_message
from app.agents.package import AgentPackage
from app.llm.base import LLMClient, Message
from app.scenario.models import Scenario

FEEDBACK_MAX_TOKENS = 500
FEEDBACK_TEMPERATURE = 0.4


@dataclass(frozen=True)
class Verdict:
    correct: bool
    accused_id: str
    feedback: str


def accuses_culprit(scenario: Scenario, accused_id: str) -> bool:
    """True when the accused is the killer. KeyError for an unknown id."""
    accused = scenario.get_character(accused_id)
    return accused.id == scenario.culprit.id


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
        feedback = self._llm.complete(
            system,
            [Message("user", build_gm_user_message(accused, reasoning))],
            max_tokens=FEEDBACK_MAX_TOKENS,
            temperature=FEEDBACK_TEMPERATURE,
        ).strip()
        return Verdict(correct=correct, accused_id=accused.id, feedback=feedback)
