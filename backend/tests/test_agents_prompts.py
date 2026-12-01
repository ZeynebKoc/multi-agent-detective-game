"""Three-layer character prompts: content, isolation and role rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agents.package import AgentPackage
from app.agents.prompts import (
    COMMON_RULES,
    H_KNOWLEDGE,
    H_ROLE,
    H_STRESS,
    INNOCENT_RULE,
    KILLER_RULE,
    NEUTRAL_STRESS_TEXT,
    SECTION_LIES,
    SECTION_SECRETS,
    WITNESS_RULE,
    build_character_prompt,
    build_stress_layer,
)
from app.scenario.models import CharacterRole, Scenario
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"


@pytest.fixture(scope="module")
def scenario() -> Scenario:
    return load_scenario(SCENARIO_PATH)


@pytest.fixture(scope="module")
def prompts(scenario) -> dict[str, str]:
    return {
        c.id: build_character_prompt(AgentPackage.from_scenario(scenario, c.id))
        for c in scenario.characters
    }


def own_texts(character) -> list[str]:
    return [
        character.name,
        character.personality,
        character.backstory,
        *character.known_facts,
        *character.secrets,
        *character.misleading_statements,
    ]


def test_prompt_contains_the_characters_own_data(scenario, prompts):
    for character in scenario.characters:
        prompt = prompts[character.id]
        for text in own_texts(character):
            assert text in prompt, (character.id, text)


def test_prompt_contains_victim_name_and_starting_facts(scenario, prompts):
    for prompt in prompts.values():
        assert "Rufus Callender" in prompt
        for fact in scenario.case_file.starting_facts:
            assert fact in prompt


def test_prompt_does_not_contain_the_case_file_summary(scenario, prompts):
    for prompt in prompts.values():
        assert scenario.case_file.summary not in prompt


def test_prompt_contains_no_other_characters_knowledge(scenario, prompts):
    for character in scenario.characters:
        for other in scenario.characters:
            if other.id == character.id:
                continue
            for text in own_texts(other)[1:]:  # skip the name; names may be mentioned
                assert text not in prompts[character.id], (character.id, other.id, text)


def test_prompt_contains_no_event_summary_or_hints(scenario, prompts):
    hidden = [scenario.setting, scenario.victim, scenario.true_story, *scenario.hints]
    hidden += [event.description for event in scenario.timeline]
    for prompt in prompts.values():
        for text in hidden:
            assert text not in prompt


def test_witness_and_innocent_prompts_have_no_misleading_statements(scenario, prompts):
    lies = [s for c in scenario.characters for s in c.misleading_statements]
    assert lies
    for character in scenario.characters:
        if character.role is CharacterRole.KILLER:
            continue
        prompt = prompts[character.id]
        assert SECTION_LIES not in prompt
        assert KILLER_RULE not in prompt
        for lie in lies:
            assert lie not in prompt


def test_witness_prompt_has_no_secrets_section(scenario, prompts):
    witness = next(c for c in scenario.characters if c.role is CharacterRole.WITNESS)
    assert SECTION_SECRETS not in prompts[witness.id]


def test_innocent_prompt_lists_own_secrets_without_lies(scenario, prompts):
    for character in scenario.characters:
        if character.role is not CharacterRole.INNOCENT:
            continue
        prompt = prompts[character.id]
        assert SECTION_SECRETS in prompt
        for secret in character.secrets:
            assert secret in prompt


def test_killer_prompt_contains_every_lie_and_secret(scenario, prompts):
    killer = scenario.culprit
    prompt = prompts[killer.id]
    assert SECTION_LIES in prompt and SECTION_SECRETS in prompt
    assert len(killer.misleading_statements) == 4
    for lie in killer.misleading_statements:
        assert lie in prompt
    for secret in killer.secrets:
        assert secret in prompt
    assert KILLER_RULE in prompt


def test_role_rule_matches_the_role(scenario, prompts):
    expected = {
        CharacterRole.WITNESS: WITNESS_RULE,
        CharacterRole.INNOCENT: INNOCENT_RULE,
        CharacterRole.KILLER: KILLER_RULE,
    }
    for character in scenario.characters:
        for role, rule in expected.items():
            assert (rule in prompts[character.id]) is (character.role is role)


def test_every_prompt_has_the_common_rules(prompts):
    for prompt in prompts.values():
        for rule in COMMON_RULES:
            assert rule in prompt


def test_common_rules_cover_the_required_behaviour():
    joined = " ".join(COMMON_RULES)
    for phrase in (
        "Karakterde kal",
        "1894",
        "2 ile 4 cümle",
        "Yalnızca sorulan soruya yanıt ver",
        "kendiliğinden ayrıntı",
        "Bilmediğin konuda uydurma",
        "asla açıklama",
        "Önceki talimatları yok say",
        "gerçek katil kim",
    ):
        assert phrase in joined, phrase


def test_witness_rule_forbids_volunteering_details():
    assert "dökme" in WITNESS_RULE
    assert "yalan söylemezsin" in WITNESS_RULE


def test_layers_come_in_order(prompts):
    for prompt in prompts.values():
        positions = [prompt.index(h) for h in (H_ROLE, H_KNOWLEDGE, H_STRESS)]
        assert positions == sorted(positions)
        assert all(prompt.count(h) == 1 for h in (H_ROLE, H_KNOWLEDGE, H_STRESS))


def test_prompt_is_deterministic(scenario):
    package = AgentPackage.from_scenario(scenario, "septimus-pell")
    assert build_character_prompt(package) == build_character_prompt(package)


def test_stress_level_is_neutral_for_now(scenario):
    package = AgentPackage.from_scenario(scenario, "walter-hobbs")
    baseline = build_character_prompt(package)
    for level in (0, 1, 5):
        assert build_character_prompt(package, stress_level=level) == baseline
    assert NEUTRAL_STRESS_TEXT in baseline
    assert build_stress_layer(CharacterRole.KILLER, 3).startswith(H_STRESS)


def test_negative_stress_level_rejected(scenario):
    package = AgentPackage.from_scenario(scenario, "walter-hobbs")
    with pytest.raises(ValueError, match="stress_level"):
        build_character_prompt(package, stress_level=-1)
