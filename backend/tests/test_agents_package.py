"""AgentPackage: one character's data and nothing else."""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from app.agents.package import AgentPackage
from app.scenario.models import CharacterRole, Scenario
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"


@pytest.fixture(scope="module")
def scenario() -> Scenario:
    return load_scenario(SCENARIO_PATH)


def test_package_copies_the_characters_own_data(scenario):
    for character in scenario.characters:
        package = AgentPackage.from_scenario(scenario, character.id)
        assert package.character_id == character.id
        assert package.name == character.name
        assert package.role is character.role
        assert package.personality == character.personality
        assert package.backstory == character.backstory
        assert package.known_facts == character.known_facts
        assert package.secrets == character.secrets
        assert package.misleading_statements == character.misleading_statements


def test_package_carries_only_the_common_case_file_knowledge(scenario):
    package = AgentPackage.from_scenario(scenario, "septimus-pell")
    assert package.victim_name == "Rufus Callender"
    assert package.starting_facts == scenario.case_file.starting_facts


def test_package_has_no_reference_to_the_scenario_or_the_plot(scenario):
    package = AgentPackage.from_scenario(scenario, "walter-hobbs")
    allowed = (str, tuple, CharacterRole)
    for field in dataclasses.fields(package):
        value = getattr(package, field.name)
        assert isinstance(value, allowed), field.name
        if isinstance(value, tuple):
            assert all(isinstance(item, str) for item in value), field.name
    text = repr(package)
    assert scenario.true_story not in text
    assert scenario.setting not in text
    assert not any(hint in text for hint in scenario.hints)


def test_package_does_not_contain_other_characters_knowledge(scenario):
    for character in scenario.characters:
        text = repr(AgentPackage.from_scenario(scenario, character.id))
        for other in scenario.characters:
            if other.id == character.id:
                continue
            for value in (
                other.personality,
                other.backstory,
                *other.known_facts,
                *other.secrets,
                *other.misleading_statements,
            ):
                assert value not in text, (character.id, other.id, value)


def test_package_is_frozen(scenario):
    package = AgentPackage.from_scenario(scenario, "eleanor-vance")
    with pytest.raises(dataclasses.FrozenInstanceError):
        package.name = "Başkası"


def test_unknown_character_id_raises_key_error(scenario):
    with pytest.raises(KeyError):
        AgentPackage.from_scenario(scenario, "kimse-yok")
