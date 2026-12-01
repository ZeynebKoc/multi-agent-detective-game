"""Tests for the case file ("Vaka Dosyası"): model rules and parser errors."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from app.scenario.errors import ScenarioParseError
from app.scenario.models import CaseFile, PersonCard, Scenario, VictimCard
from app.scenario.parser import load_scenario, parse_scenario

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"
TEMPLATE_PATH = SCENARIOS_DIR / "_template.md"
SCENARIO_PATH = SCENARIOS_DIR / "gece-postasi.md"


@pytest.fixture(scope="module")
def template_text() -> str:
    return TEMPLATE_PATH.read_text(encoding="utf-8")


def mutate(text: str, old: str, new: str) -> str:
    assert old in text, f"fixture does not contain {old!r}"
    return text.replace(old, new, 1)


def line_of(text: str, needle: str) -> int:
    for number, line in enumerate(text.split("\n"), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not found")


# ---- model ------------------------------------------------------------------


def victim(**overrides) -> VictimCard:
    data = {"name": "Lord Hale", "age": 61, "occupation": "Bankacı", "location": "Vagon"}
    data.update(overrides)
    return VictimCard(**data)


def person(character_id: str = "mary-doyle", **overrides) -> PersonCard:
    data = {
        "character_id": character_id,
        "name": "Mary Doyle",
        "occupation": "Görevli",
        "location": "Koridor",
    }
    data.update(overrides)
    return PersonCard(**data)


def case_file(**overrides) -> CaseFile:
    data = {
        "summary": "Bir lord ölü bulundu.",
        "victim": victim(),
        "people": (person(),),
        "starting_facts": ("Lord Hale ölü bulundu.",),
    }
    data.update(overrides)
    return CaseFile(**data)


def test_valid_case_file_builds_and_is_frozen():
    result = case_file()
    assert result.victim.name == "Lord Hale"
    with pytest.raises(ValidationError):
        result.summary = "Başka"


@pytest.mark.parametrize("age", [0, -3, 121])
def test_victim_age_must_be_plausible(age):
    with pytest.raises(ValidationError):
        victim(age=age)


def test_blank_card_fields_rejected():
    with pytest.raises(ValidationError):
        person(occupation="   ")
    with pytest.raises(ValidationError):
        victim(location="")


def test_person_card_id_must_be_a_slug():
    with pytest.raises(ValidationError):
        person("Mary Doyle")


def test_person_card_has_no_role_field():
    assert "role" not in PersonCard.model_fields


def test_blank_summary_rejected():
    with pytest.raises(ValidationError):
        case_file(summary="  ")


def test_people_and_facts_required():
    with pytest.raises(ValidationError):
        case_file(people=())
    with pytest.raises(ValidationError):
        case_file(starting_facts=())


def test_duplicate_person_cards_rejected():
    with pytest.raises(ValidationError, match="duplicate person card ids: mary-doyle"):
        case_file(people=(person(), person()))


def _scenario_data(template_text: str) -> dict:
    return parse_scenario(template_text).model_dump()


def test_card_for_unknown_character_rejected(template_text):
    data = _scenario_data(template_text)
    data["case_file"]["people"] = (
        *data["case_file"]["people"],
        person("kimse-yok").model_dump(),
    )
    with pytest.raises(
        ValidationError, match="case file: person cards refer to unknown character ids: kimse-yok"
    ):
        Scenario(**data)


def test_character_without_card_rejected(template_text):
    data = _scenario_data(template_text)
    data["case_file"]["people"] = data["case_file"]["people"][:-1]
    with pytest.raises(
        ValidationError, match="case file: no person card for character ids: ornek-masum"
    ):
        Scenario(**data)


# ---- parser: happy path -----------------------------------------------------


def test_template_case_file_is_parsed(template_text):
    scenario = parse_scenario(template_text)
    case = scenario.case_file
    assert case.summary == "Oyuncuya gösterilen kısa vaka özeti."
    assert case.victim.name == "Kurban Adı"
    assert case.victim.age == 50
    assert [p.character_id for p in case.people] == [
        "ornek-tanik",
        "ornek-katil",
        "ornek-masum",
    ]
    assert case.people[0].name == "Birinci Kişi"
    assert len(case.starting_facts) == 1


def test_card_order_comes_from_the_case_file_not_from_characters(template_text):
    scenario = parse_scenario(template_text)
    character_order = [c.id for c in scenario.characters]
    card_order = [p.character_id for p in scenario.case_file.people]
    assert character_order[0] == "ornek-katil"
    assert card_order[0] != character_order[0]


def test_section_order_does_not_matter(template_text):
    start = template_text.index("## Vaka Dosyası")
    end = template_text.index("## Olay Özeti")
    block = template_text[start:end]
    moved = template_text[:start] + template_text[end:].rstrip("\n") + "\n\n" + block
    assert parse_scenario(moved) == parse_scenario(template_text)


def test_ascii_titles_and_keys_match(template_text):
    text = template_text
    for old, new in [
        ("## Vaka Dosyası", "## VAKA DOSYASI"),
        ("### Özet", "### Ozet"),
        ("### Başlangıç Olguları", "### Baslangic Olgulari"),
        ("### Kişiler", "### Kisiler"),
        ("Yaş: 50", "Yas: 50"),
    ]:
        text = mutate(text, old, new)
    assert parse_scenario(text) == parse_scenario(template_text)


def test_real_scenario_cards_cover_all_characters():
    scenario = load_scenario(SCENARIO_PATH)
    assert {p.character_id for p in scenario.case_file.people} == {
        c.id for c in scenario.characters
    }


# ---- parser: errors ---------------------------------------------------------


def test_case_file_section_is_required(template_text):
    start = template_text.index("## Vaka Dosyası")
    end = template_text.index("## Olay Özeti")
    with pytest.raises(ScenarioParseError, match="missing required section 'Vaka Dosyası'"):
        parse_scenario(template_text[:start] + template_text[end:])


def test_unknown_case_subsection_reports_line(template_text):
    text = mutate(template_text, "### Özet", "### Özetx")
    with pytest.raises(ScenarioParseError, match="unknown section 'Özetx'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(text, "### Özetx")


@pytest.mark.parametrize(
    "heading", ["Özet", "Kurban Kartı", "Kişiler", "Başlangıç Olguları"]
)
def test_every_case_subsection_is_required(template_text, heading):
    text = mutate(template_text, f"### {heading}", "### Fazladan")
    with pytest.raises(ScenarioParseError):
        parse_scenario(text)


def test_missing_case_subsection_message(template_text):
    start = template_text.index("### Başlangıç Olguları")
    end = template_text.index("## Olay Özeti")
    with pytest.raises(
        ScenarioParseError,
        match="missing required section 'Başlangıç Olguları' under 'Vaka Dosyası'",
    ):
        parse_scenario(template_text[:start] + template_text[end:])


def test_text_directly_under_case_file_rejected(template_text):
    text = mutate(template_text, "## Vaka Dosyası\n", "## Vaka Dosyası\n\nSerbest metin.\n")
    with pytest.raises(ScenarioParseError, match="unexpected text under 'Vaka Dosyası'"):
        parse_scenario(text)


def test_empty_summary_rejected(template_text):
    text = mutate(template_text, "Oyuncuya gösterilen kısa vaka özeti.", "")
    with pytest.raises(ScenarioParseError, match="section 'Özet' is empty"):
        parse_scenario(text)


def test_victim_card_needs_exactly_one_card(template_text):
    extra = mutate(
        template_text,
        "### Kişiler",
        "#### İkinci Kurban\n\nYaş: 30\nMeslek: x\nYer: y\n\n### Kişiler",
    )
    with pytest.raises(ScenarioParseError, match="needs exactly one card .* found 2"):
        parse_scenario(extra)
    start = template_text.index("#### Kurban Adı")
    end = template_text.index("### Kişiler")
    with pytest.raises(ScenarioParseError, match="needs exactly one card .* found 0"):
        parse_scenario(template_text[:start] + template_text[end:])


def test_victim_age_must_be_a_number(template_text):
    text = mutate(template_text, "Yaş: 50", "Yaş: elli")
    with pytest.raises(ScenarioParseError, match="invalid age 'elli'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(text, "Yaş: elli")


def test_victim_age_range_is_checked(template_text):
    text = mutate(template_text, "Yaş: 50", "Yaş: 0")
    with pytest.raises(ScenarioParseError, match="victim card 'Kurban Adı'"):
        parse_scenario(text)


def test_victim_card_missing_key(template_text):
    text = mutate(template_text, "Yer: Kurbanın bulunduğu yer.\n", "")
    with pytest.raises(ScenarioParseError, match="missing key 'Yer'"):
        parse_scenario(text)


def test_person_card_missing_or_invalid_keys(template_text):
    text = mutate(template_text, "Kimlik: ornek-tanik\n", "")
    with pytest.raises(ScenarioParseError, match="missing key 'Kimlik'"):
        parse_scenario(text)
    text = mutate(template_text, "Kimlik: ornek-tanik", "Kimlik: Örnek Tanık")
    with pytest.raises(ScenarioParseError, match="invalid character id") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(text, "Kimlik: Örnek Tanık")


def test_person_card_must_not_carry_a_role(template_text):
    text = mutate(template_text, "Kimlik: ornek-katil\n", "Kimlik: ornek-katil\nRol: Katil\n")
    with pytest.raises(ScenarioParseError, match="expected a line like"):
        parse_scenario(text)


def test_duplicate_person_card_reports_line(template_text):
    text = mutate(template_text, "Kimlik: ornek-masum", "Kimlik: ornek-tanik")
    with pytest.raises(
        ScenarioParseError, match="duplicate person card for character 'ornek-tanik'"
    ):
        parse_scenario(text)


def test_card_for_unknown_character_points_at_the_case_file(template_text):
    text = mutate(template_text, "Kimlik: ornek-masum", "Kimlik: baska-biri")
    with pytest.raises(ScenarioParseError, match="case file: person cards refer to unknown") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(text, "## Vaka Dosyası")


def test_character_without_card_points_at_the_case_file(template_text):
    start = template_text.index("#### Üçüncü Kişi")
    end = template_text.index("### Başlangıç Olguları")
    text = template_text[:start] + template_text[end:]
    with pytest.raises(ScenarioParseError, match="case file: no person card for character ids: ornek-masum") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(text, "## Vaka Dosyası")


def test_empty_people_and_facts_sections(template_text):
    start = template_text.index("#### Birinci Kişi")
    end = template_text.index("### Başlangıç Olguları")
    with pytest.raises(ScenarioParseError, match="section 'Kişiler' needs at least one card"):
        parse_scenario(template_text[:start] + template_text[end:])
    text = mutate(template_text, "- Herkesçe bilinen bir başlangıç olgusu.", "")
    with pytest.raises(ScenarioParseError, match="needs at least one list item"):
        parse_scenario(text)


def test_starting_facts_require_bullets(template_text):
    text = mutate(
        template_text,
        "- Herkesçe bilinen bir başlangıç olgusu.",
        "Düz metin olgu.",
    )
    with pytest.raises(ScenarioParseError, match="expected a list item"):
        parse_scenario(text)


def test_template_file_still_loads():
    scenario = load_scenario(TEMPLATE_PATH)
    assert scenario.case_file.victim.age == 50
