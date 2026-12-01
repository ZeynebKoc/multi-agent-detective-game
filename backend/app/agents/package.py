"""The knowledge package handed to one character agent.

An ``AgentPackage`` holds only plain strings and a role: no reference to the
``Scenario``, to other characters, or to the true plot. The prompt builder
receives a package and nothing else, so a character prompt cannot contain
another character's knowledge by construction.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.scenario.models import CharacterRole, Scenario


@dataclass(frozen=True)
class AgentPackage:
    character_id: str
    name: str
    role: CharacterRole
    # Common knowledge from the case file: shared by every character.
    victim_name: str
    starting_facts: tuple[str, ...]
    # The character's own role description and knowledge set.
    personality: str
    backstory: str
    known_facts: tuple[str, ...]
    secrets: tuple[str, ...] = ()
    misleading_statements: tuple[str, ...] = ()

    @classmethod
    def from_scenario(cls, scenario: Scenario, character_id: str) -> AgentPackage:
        """Copy one character's data (KeyError for an unknown id)."""
        character = scenario.get_character(character_id)
        return cls(
            character_id=character.id,
            name=character.name,
            role=character.role,
            victim_name=scenario.case_file.victim.name,
            starting_facts=scenario.case_file.starting_facts,
            personality=character.personality,
            backstory=character.backstory,
            known_facts=character.known_facts,
            secrets=character.secrets,
            misleading_statements=character.misleading_statements,
        )
