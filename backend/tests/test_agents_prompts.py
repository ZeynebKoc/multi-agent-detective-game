"""Three-layer character prompts: content, isolation and role rules."""

from __future__ import annotations

import re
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
    STRESS_TEXTS,
    WITNESS_RULE,
    build_character_prompt,
    build_stress_layer,
)
from app.agents.stress import MAX_STRESS_LEVEL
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


def test_stress_level_zero_is_neutral_for_every_role(scenario):
    for role in CharacterRole:
        assert build_stress_layer(role, 0) == f"{H_STRESS}\n\n{NEUTRAL_STRESS_TEXT}"
    package = AgentPackage.from_scenario(scenario, "walter-hobbs")
    assert NEUTRAL_STRESS_TEXT in build_character_prompt(package)


def test_stress_layer_changes_with_level_and_role():
    layers = {
        (role, level): build_stress_layer(role, level)
        for role in CharacterRole
        for level in range(MAX_STRESS_LEVEL + 1)
    }
    for (role, level), layer in layers.items():
        assert layer.startswith(H_STRESS)
        if level:
            assert STRESS_TEXTS[role][level - 1] in layer
            assert NEUTRAL_STRESS_TEXT not in layer
    nonzero = [layer for (_, level), layer in layers.items() if level]
    assert len(set(nonzero)) == len(nonzero)


def test_stress_level_above_maximum_is_capped():
    for role in CharacterRole:
        top = build_stress_layer(role, MAX_STRESS_LEVEL)
        assert build_stress_layer(role, MAX_STRESS_LEVEL + 5) == top


def test_only_the_stress_layer_depends_on_the_level(scenario):
    for character in scenario.characters:
        package = AgentPackage.from_scenario(scenario, character.id)
        base = build_character_prompt(package)
        prefix = base[: base.index(H_STRESS)]
        for level in range(1, MAX_STRESS_LEVEL + 1):
            prompt = build_character_prompt(package, stress_level=level)
            assert prompt == prefix + build_stress_layer(character.role, level)


def test_stress_prompts_keep_other_characters_knowledge_out(scenario):
    for level in range(MAX_STRESS_LEVEL + 1):
        for character in scenario.characters:
            package = AgentPackage.from_scenario(scenario, character.id)
            prompt = build_character_prompt(package, stress_level=level)
            for other in scenario.characters:
                if other.id == character.id:
                    continue
                for text in own_texts(other)[1:]:
                    assert text not in prompt, (level, character.id, other.id)


def test_stress_texts_contain_no_scenario_data(scenario):
    names = [c.name for c in scenario.characters] + [scenario.case_file.victim.name]
    for texts in STRESS_TEXTS.values():
        for text in texts:
            for name in names:
                for part in name.split():
                    assert part not in text, (part, text)
            assert not any(ch.isdigit() for ch in text), text


def test_innocent_stress_keeps_honesty_and_secrets():
    for text in STRESS_TEXTS[CharacterRole.INNOCENT][1:]:
        assert "yalan söylemez" in text
        assert "ne doğrular ne yalanlar" in text
        assert "geçiştir" in text
    assert "kendiliğinden de açmazsın" in STRESS_TEXTS[CharacterRole.INNOCENT][2]


def test_innocent_texts_do_not_use_the_word_denial():
    # The model echoed "inkâr" from the prompt into its answers.
    for text in (INNOCENT_RULE, *STRESS_TEXTS[CharacterRole.INNOCENT]):
        assert "inkâr" not in text and "inkar" not in text


def test_innocent_rule_neither_confirms_nor_denies_and_varies():
    assert "ne doğrula ne yalanla" in INNOCENT_RULE
    assert "aynı kalıpla yapma" in INNOCENT_RULE


def test_common_rules_cover_language_scenes_numbers_and_repetition():
    joined = " ".join(COMMON_RULES)
    for phrase in (
        "baştan sona Türkçe",
        "tek bir sözcüğü başka dilde yazma",
        "parantez, yıldız ya da köşeli parantez",
        "bilgi setinde yazıldığı gibi",
        "kendini düzeltir gibi",
        "durak ya da kişi adı uydurma",
        "art arda aynı hitapla",
        "kelimesi kelimesine tekrar etme",
    ):
        assert phrase in joined, phrase


def test_witness_rule_one_fact_per_question():
    for phrase in (
        "yalnızca o sesi anlat",
        "kime ait olduğunu, kime benzediğini ya da kim olduğunu sorarsa",
        "en fazla iki bilgi",
        "en fazla 3 cümle",
        "Kötü yanıt",
        "İyi yanıt",
    ):
        assert phrase in WITNESS_RULE, phrase


def test_killer_rule_forbids_new_alibis():
    assert "yeni bir alibi, yer ya da kişi uydurma" in KILLER_RULE
    assert "hatırlamadığını ya da bilmediğini söyle" in KILLER_RULE


def test_killer_rule_forbids_offering_unlisted_evidence():
    assert "belge, nesne ya da kanıtı göstermeyi" in KILLER_RULE
    assert "sunmayı önerme" in KILLER_RULE


def test_common_rules_forbid_talking_about_languages():
    joined = " ".join(COMMON_RULES)
    assert "Hiçbir dilin adını anma" in joined
    assert "olağan bir soru gibi karşıla" in joined


def test_innocent_rule_forbids_half_admissions_rule_words_and_pointing():
    for phrase in (
        "Yarım kabul de yasak",
        "aramızda bazı şeyler olmuştur",
        "öyle bir şey yok demek istemem",
        "\"doğrulamak\" ya da \"yalanlamak\" sözcüklerini kullanma",
        "Sorulmadıkça başka bir kişiyi şüpheli olarak işaret etme",
        "dedektifi de birine yönlendirme",
    ):
        assert phrase in INNOCENT_RULE, phrase


SCENARIO_WORDS = (
    "tren", "vagon", "kompartıman", "kondüktör", "posta", "peron", "vestibül",
    "kilit", "anahtar", "çan",
)  # fmt: skip


def test_rule_texts_contain_no_scenario_data(scenario):
    names = [c.name for c in scenario.characters] + [scenario.case_file.victim.name]
    # The period rule mentions 1894 on purpose (known open issue).
    rules = [r for r in COMMON_RULES if "1894" not in r]
    for text in (*rules, WITNESS_RULE, INNOCENT_RULE, KILLER_RULE):
        for name in names:
            for part in name.split():
                assert part not in text, (part, text)
        without_counts = re.sub(r"\d+ ile \d+ cümle|en fazla \d+ cümle", "", text)
        assert not any(ch.isdigit() for ch in without_counts), text
        lowered = text.lower()
        for word in SCENARIO_WORDS:
            assert f" {word}" not in f" {lowered}", (word, text)


def test_witness_stress_forbids_lies_and_guesses():
    top = STRESS_TEXTS[CharacterRole.WITNESS][2]
    assert "emin olmadığın" in top
    assert "yalana" in top and "tahmine" in top


def test_killer_stress_allows_only_wording_slips_and_keeps_anchors():
    top = STRESS_TEXTS[CharacterRole.KILLER][2]
    assert "sözcük seçimin" in top
    assert "verdiğin saatler ise aynen kalır" in top
    assert "İtiraf etme" in top and "yeni bir olgu uydurma" in top
    for text in STRESS_TEXTS[CharacterRole.KILLER]:
        assert "dakika" not in text


def test_killer_rule_scopes_consistency_to_lies_story_and_times():
    assert (
        "yanıltıcı ifadelerin, olayın ana çizgisi ve verdiğin saatler konusunda "
        "önceki yanıtınla çelişen hiçbir şey söyleme" in KILLER_RULE
    )
    assert "Hiçbir koşulda itiraf etme" in KILLER_RULE


def test_negative_stress_level_rejected(scenario):
    package = AgentPackage.from_scenario(scenario, "walter-hobbs")
    with pytest.raises(ValueError, match="stress_level"):
        build_character_prompt(package, stress_level=-1)
