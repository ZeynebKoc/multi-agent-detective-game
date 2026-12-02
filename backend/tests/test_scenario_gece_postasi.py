"""Validation tests for the gece-postasi scenario.

These tests check that the scenario parses cleanly, follows the template
structure exactly, respects the per-role knowledge rules, keeps its timeline
chronological and anchored to fixed clock times, and does not leak one
character's secrets into another character's known facts.
"""

from __future__ import annotations

import re
from datetime import time
from pathlib import Path

import pytest

from app.scenario.parser import (
    discover_scenario_files,
    load_scenario,
    load_scenarios,
)
from app.scenario.text import normalize_phrase

REPO_ROOT = Path(__file__).resolve().parents[2]
SCENARIOS_DIR = REPO_ROOT / "scenarios"
SCENARIO_PATH = SCENARIOS_DIR / "gece-postasi.md"
TEMPLATE_PATH = SCENARIOS_DIR / "_template.md"

# Fixed clock anchors: station times and the victim's travelling clock.
ANCHORS = (
    time(19, 30),  # departure from King's Cross
    time(21, 10),  # arrival at Peterborough
    time(21, 15),  # Peterborough departure bell
    time(22, 0),  # arrival at Grantham
    time(22, 5),  # Grantham departure bell
    time(22, 30),  # half-hour strike of the victim's travelling clock
    time(22, 50),  # Doncaster arrival bell
    time(23, 35),  # arrival at York
)

# Words that must only appear in their owner's knowledge.
KILLER_ONLY_MARKERS = ("pirinç", "fener", "ana anahtar", "ensesine")
SECRET_MARKERS_BY_OWNER = {
    "julian-archer": ("kumar", "rehin"),
    "eleanor-vance": ("sahte", "ilaç hatası", "kızlık"),
}

EXPECTED_TOPICS = (
    "Anahtarlar ve kilit",
    "22:30 ile 22:50 arası",
    "Peterborough tartışması",
    "Kayıp eşya",
    "Borç",
    "Referans",
    "Sesler ve adımlar",
)

# Roots that match too many unrelated words under word-prefix matching
# ("ses" -> "sessiz", "adım" -> "adımı" = "my name", "alacak" -> future tense).
TRAP_KEYWORDS = ("ses", "adim", "saat", "duy", "alacak")

PLACEHOLDER_TOKENS =("<!--", "todo", "buraya", "örnek", "yer tutucu", "lorem")

HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
ROLE_LINE = re.compile(r"^Rol:\s*(.+?)\s*$")


@pytest.fixture(scope="module")
def scenario():
    return load_scenario(SCENARIO_PATH)


@pytest.fixture(scope="module")
def characters(scenario):
    return {c.id: c for c in scenario.characters}


def _strip_comments(text: str) -> str:
    return re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)


def _outline(text: str):
    """Return (top_headings, character_blocks) for a scenario file.

    Character names and the scenario title are replaced by placeholders so
    that only the template structure is compared.
    """
    top: list[tuple[int, str]] = []
    blocks: list[dict] = []
    section = None
    for line in _strip_comments(text).splitlines():
        heading = HEADING.match(line)
        if heading:
            level, title = len(heading.group(1)), heading.group(2)
            if level == 1:
                top.append((1, "<title>"))
            elif level == 2:
                section = title
                top.append((2, title))
            elif level == 3 and section == "Karakterler":
                blocks.append({"role": None, "sections": []})
            elif level == 3 and section == "Konular":
                # Topic names and counts are scenario-specific; only the
                # presence and position of the section are compared.
                continue
            elif level == 3:
                top.append((3, title))
            elif level == 4 and blocks:
                blocks[-1]["sections"].append(title)
            continue
        role = ROLE_LINE.match(line)
        if role and blocks and blocks[-1]["role"] is None:
            blocks[-1]["role"] = role.group(1)
    return top, blocks


def test_scenario_parses_and_has_expected_identity(scenario):
    assert scenario.id == "gece-postasi"
    assert scenario.language == "tr"
    assert scenario.title == "Gece Postası"
    assert scenario.setting.strip()
    assert scenario.victim.strip()
    assert scenario.true_story.strip()


def test_scenario_is_discoverable_and_loadable_from_directory():
    names = [Path(p).name for p in discover_scenario_files(SCENARIOS_DIR)]
    assert "gece-postasi.md" in names
    assert "_template.md" not in names
    assert "gece-postasi" in load_scenarios(SCENARIOS_DIR)


def test_role_distribution(scenario):
    roles = [str(c.role) for c in scenario.characters]
    assert roles.count("killer") == 1
    assert roles.count("witness") == 1
    assert roles.count("innocent") == 2
    assert len(roles) >= 3


def test_culprit_is_the_conductor(scenario):
    assert scenario.culprit.id == "walter-hobbs"


def test_exactly_three_hints(scenario):
    assert len(scenario.hints) == 3
    assert all(hint.strip() for hint in scenario.hints)


def test_every_character_has_core_fields(scenario):
    for character in scenario.characters:
        assert character.name.strip()
        assert character.personality.strip()
        assert character.backstory.strip()
        assert character.known_facts, character.id


def test_knowledge_sets_follow_role_rules(scenario):
    for character in scenario.characters:
        role = str(character.role)
        if role == "killer":
            assert character.secrets
            assert character.misleading_statements
        elif role == "witness":
            assert not character.secrets
            assert not character.misleading_statements
        else:
            assert character.secrets
            assert not character.misleading_statements


def test_timeline_is_chronological_and_anchored_to_fixed_times(scenario):
    times = [event.at for event in scenario.timeline]
    assert times == sorted(times)
    assert len(set(times)) == len(times)
    assert set(times) == set(ANCHORS)


def test_witness_testimony_is_concrete_and_clock_bound(characters):
    testimony = "\n".join(characters["septimus-pell"].known_facts)
    for token in ("22:05", "22:30", "22:50", "Doncaster", "iki tur"):
        assert token in testimony, token


def test_an_innocent_character_also_has_door_access(characters, scenario):
    vance = characters["eleanor-vance"]
    assert str(vance.role) == "innocent"
    assert any("yedek anahtar" in fact for fact in vance.known_facts)
    assert str(scenario.culprit.role) == "killer"
    assert scenario.culprit.id != vance.id


@pytest.mark.parametrize("marker", KILLER_ONLY_MARKERS)
def test_killer_only_details_do_not_leak_into_other_known_facts(
    scenario, marker
):
    for character in scenario.characters:
        if character.id == scenario.culprit.id:
            continue
        for fact in character.known_facts:
            assert marker not in fact.lower(), (character.id, fact)


def test_secrets_do_not_leak_into_other_characters_known_facts(scenario):
    for owner, markers in SECRET_MARKERS_BY_OWNER.items():
        for character in scenario.characters:
            if character.id == owner:
                continue
            for fact in character.known_facts:
                for marker in markers:
                    assert marker not in fact.lower(), (character.id, fact)


def test_backstories_do_not_contain_secrets(scenario):
    for owner, markers in SECRET_MARKERS_BY_OWNER.items():
        backstory = scenario.get_character(owner).backstory.lower()
        for marker in markers:
            assert marker not in backstory, (owner, marker)


def test_scenario_file_has_no_placeholder_text():
    text = SCENARIO_PATH.read_text(encoding="utf-8").lower()
    for token in PLACEHOLDER_TOKENS:
        assert token not in text, token


def test_structure_matches_template_exactly():
    scenario_top, scenario_blocks = _outline(
        SCENARIO_PATH.read_text(encoding="utf-8")
    )
    template_top, template_blocks = _outline(
        TEMPLATE_PATH.read_text(encoding="utf-8")
    )
    assert scenario_top == template_top

    sections_by_role = {block["role"]: block["sections"] for block in template_blocks}
    role_order = [block["role"] for block in template_blocks]

    scenario_roles = [block["role"] for block in scenario_blocks]
    assert set(scenario_roles) <= set(role_order)
    positions = [role_order.index(role) for role in scenario_roles]
    assert positions == sorted(positions)

    for block in scenario_blocks:
        assert block["sections"] == sections_by_role[block["role"]], block["role"]


def test_topics_are_defined(scenario):
    assert tuple(t.name for t in scenario.topics) == EXPECTED_TOPICS
    assert all(topic.keywords for topic in scenario.topics)


def test_topic_keywords_do_not_leak_secrets_or_killer_details(scenario):
    markers = list(KILLER_ONLY_MARKERS)
    markers += [m for owned in SECRET_MARKERS_BY_OWNER.values() for m in owned]
    markers += ["müfettiş"]
    for topic in scenario.topics:
        for keyword in topic.keywords:
            for marker in markers:
                assert marker not in keyword.lower(), (topic.name, keyword)


def test_topic_keywords_avoid_obvious_prefix_traps(scenario):
    keywords = {normalize_phrase(k) for t in scenario.topics for k in t.keywords}
    for trap in TRAP_KEYWORDS:
        assert trap not in keywords, trap


def test_vance_describes_the_wound_she_saw_at_york(characters):
    facts = "\n".join(characters["eleanor-vance"].known_facts)
    for token in ("23:35", "ensesinde", "yara", "sert bir cisim", "kalp damlalarıyla"):
        assert token in facts, token


def test_hobbs_knowledge_of_the_spare_key_handover_is_a_secret(characters):
    hobbs = characters["walter-hobbs"]
    assert not any("gözetle" in fact for fact in hobbs.known_facts)
    assert any(
        "yedek anahtar" in s and "gözetle" in s for s in hobbs.secrets
    )
    # He may still know who opened the door at York with the spare key.
    assert any("yedek anahtar" in fact for fact in hobbs.known_facts)


def test_pell_does_not_name_the_walker_but_likens_the_gait_to_the_conductor(
    characters,
):
    facts = characters["septimus-pell"].known_facts
    gait = [f for f in facts if "sahibini bilmez" in f]
    assert len(gait) == 1
    for token in ("tahmin yürütmez", "kondüktör", "emin olmadığını"):
        assert token in gait[0], token
    assert not any("Hobbs" in f for f in facts)
    assert any("bastonun sahibini tanımaz" in f for f in facts)


def test_setting_states_the_empty_train(scenario):
    setting = scenario.setting
    for token in (
        "dört yolcu",
        "3, 6, 7 ve 8 numaralı",
        "İkinci mevki vagonları da boştur",
        "görevli memur yoktur",
        "mühürlü çuvallar",
    ):
        assert token in setting, token


def test_only_occupied_compartments_appear_in_story_content(scenario):
    occupied = {"1", "2", "4", "5"}
    texts = [scenario.victim, scenario.true_story]
    texts += [event.description for event in scenario.timeline]
    for character in scenario.characters:
        texts += [character.personality, character.backstory]
        texts += list(character.known_facts)
        texts += list(character.secrets)
        texts += list(character.misleading_statements)
    mentioned = {m for text in texts for m in re.findall(r"(\d) numara", text)}
    assert mentioned <= occupied, mentioned - occupied


def test_true_story_explains_callenders_belief_and_why_he_opened_the_door(scenario):
    story = scenario.true_story
    assert "sahipsiz kayıp eşya sanıyordu" in story
    assert "çalınan malı olduğunu gösterince korktu" in story
    assert "kayıtları gösterip her şeyi anlatacağını" in story
    assert "Callender kapıyı kendi anahtarıyla açar" in story


def test_archer_holds_no_key_and_hides_nothing_about_door_access(characters):
    archer = characters["julian-archer"]
    assert str(archer.role) == "innocent"
    for text in (*archer.known_facts, *archer.secrets, archer.backstory):
        assert "anahtar" not in text.lower(), text


def test_sealed_sacks_are_consistent_with_the_hiding_place(characters, scenario):
    hobbs = characters["walter-hobbs"]
    assert any("mühürlü çuvalların arasına" in s for s in hobbs.secrets)
    assert "mühürlü çuvalların arasına" in scenario.true_story


def test_hobbs_alibi_matches_the_sealed_sack_setting(characters):
    lie = characters["walter-hobbs"].misleading_statements[0]
    assert "posta vagonunda çuvalları istifleyip mühürlerini kontrol ettiğini" in lie
    assert "birinci mevki vagonuna adım atmadığını" in lie


def test_no_sorting_wording_remains_in_the_scenario():
    text = SCENARIO_PATH.read_text(encoding="utf-8").lower()
    assert "tasnif" not in text


def test_every_sack_mention_fits_the_sealed_unstaffed_van(scenario):
    text = SCENARIO_PATH.read_text(encoding="utf-8")
    allowed = (
        "mühürlü çuvalların arasına",
        "mühürlü çuvallar",
        "posta çuvallarının yüklenmesini",
        "posta çuvallarının yanında",
        "çuvalları istifleyip",
    )
    remainder = text
    for phrase in sorted(allowed, key=len, reverse=True):
        remainder = remainder.replace(phrase, "")
    assert "çuval" not in remainder
    assert "görevli memur yoktur" in scenario.setting
