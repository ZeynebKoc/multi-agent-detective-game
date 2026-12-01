import datetime as dt

import pytest
from pydantic import ValidationError

from app.scenario.models import (
    HINT_COUNT,
    CaseFile,
    Character,
    CharacterRole,
    PersonCard,
    Scenario,
    TimelineEvent,
    VictimCard,
)


def make_character(character_id: str, role: CharacterRole, **overrides) -> Character:
    data = {
        "id": character_id,
        "name": character_id.replace("-", " ").title(),
        "role": role,
        "personality": "Sakin ve ölçülü konuşur.",
        "backstory": "Yıllardır ailenin hizmetinde.",
        "known_facts": ("Akşam yemeği saat sekizde verildi.",),
    }
    if role is CharacterRole.KILLER:
        data["secrets"] = ("Kasadaki parayı o aldı.",)
        data["misleading_statements"] = ("Gece boyunca odamdan çıkmadım.",)
    data.update(overrides)
    return Character(**data)


def make_case_file() -> CaseFile:
    return CaseFile(
        summary="Gece treninde bir lord ölü bulundu.",
        victim=VictimCard(
            name="Lord Hale", age=60, occupation="Bankacı", location="Birinci vagon"
        ),
        people=tuple(
            PersonCard(
                character_id=character_id,
                name=character_id.replace("-", " ").title(),
                occupation="Yolcu",
                location="Birinci vagon",
            )
            for character_id in ("arthur-pell", "mary-doyle", "clara-hale")
        ),
        starting_facts=("Lord Hale ölü bulundu.",),
    )


def make_scenario(**overrides) -> Scenario:
    data = {
        "id": "gece-treni",
        "title": "Gece Treninde Cinayet",
        "language": "tr",
        "case_file": make_case_file(),
        "setting": "Birinci sınıf vagon.",
        "victim": "Lord Hale",
        "true_story": "Katip, Lord Hale'i vagonda öldürdü.",
        "timeline": (TimelineEvent(at=dt.time(21, 0), description="Tren hareket eder."),),
        "characters": (
            make_character("arthur-pell", CharacterRole.KILLER),
            make_character("mary-doyle", CharacterRole.WITNESS),
            make_character("clara-hale", CharacterRole.INNOCENT),
        ),
        "hints": ("İpucu 1", "İpucu 2", "İpucu 3"),
    }
    data.update(overrides)
    return Scenario(**data)


def test_valid_scenario_builds():
    scenario = make_scenario()
    assert scenario.id == "gece-treni"
    assert len(scenario.characters) == 3
    assert len(scenario.hints) == HINT_COUNT


def test_culprit_is_the_killer():
    assert make_scenario().culprit.id == "arthur-pell"


def test_get_character():
    scenario = make_scenario()
    assert scenario.get_character("mary-doyle").role is CharacterRole.WITNESS
    with pytest.raises(KeyError):
        scenario.get_character("nobody")


def test_models_are_frozen():
    scenario = make_scenario()
    with pytest.raises(ValidationError):
        scenario.title = "Başka"


def test_strings_are_stripped():
    assert make_scenario(title="  Başlık  ").title == "Başlık"


@pytest.mark.parametrize("bad_id", ["Arthur-Pell", "arthur pell", "-arthur", "arthur--pell", ""])
def test_invalid_character_id_rejected(bad_id):
    with pytest.raises(ValidationError):
        make_character(bad_id, CharacterRole.WITNESS)


def test_invalid_scenario_id_rejected():
    with pytest.raises(ValidationError):
        make_scenario(id="Gece Treni")


def test_invalid_language_rejected():
    with pytest.raises(ValidationError):
        make_scenario(language="turkish")


def test_empty_timeline_rejected():
    with pytest.raises(ValidationError):
        make_scenario(timeline=())


def test_killer_requires_secrets():
    with pytest.raises(ValidationError, match="at least one secret"):
        make_character("arthur-pell", CharacterRole.KILLER, secrets=())


def test_killer_requires_misleading_statements():
    with pytest.raises(ValidationError, match="misleading statement"):
        make_character("arthur-pell", CharacterRole.KILLER, misleading_statements=())


def test_witness_must_be_honest():
    with pytest.raises(ValidationError, match="witness must be honest"):
        make_character("mary-doyle", CharacterRole.WITNESS, secrets=("Bir sır.",))
    with pytest.raises(ValidationError, match="witness must be honest"):
        make_character(
            "mary-doyle", CharacterRole.WITNESS, misleading_statements=("Yalan.",)
        )


def test_innocent_may_have_secrets():
    character = make_character(
        "clara-hale", CharacterRole.INNOCENT, secrets=("Gizli bir borcu var.",)
    )
    assert character.secrets == ("Gizli bir borcu var.",)


def test_known_facts_required():
    with pytest.raises(ValidationError):
        make_character("mary-doyle", CharacterRole.WITNESS, known_facts=())


def test_too_few_characters_rejected():
    characters = (
        make_character("arthur-pell", CharacterRole.KILLER),
        make_character("mary-doyle", CharacterRole.WITNESS),
    )
    with pytest.raises(ValidationError, match="at least 3 characters"):
        make_scenario(characters=characters)


def test_duplicate_character_ids_rejected():
    characters = (
        make_character("arthur-pell", CharacterRole.KILLER),
        make_character("mary-doyle", CharacterRole.WITNESS),
        make_character("mary-doyle", CharacterRole.INNOCENT),
    )
    with pytest.raises(ValidationError, match="duplicate character ids: mary-doyle"):
        make_scenario(characters=characters)


def test_zero_killers_rejected():
    characters = (
        make_character("mary-doyle", CharacterRole.WITNESS),
        make_character("clara-hale", CharacterRole.INNOCENT),
        make_character("john-reed", CharacterRole.INNOCENT),
    )
    with pytest.raises(ValidationError, match="exactly one killer is required, found 0"):
        make_scenario(characters=characters)


def test_two_killers_rejected():
    characters = (
        make_character("arthur-pell", CharacterRole.KILLER),
        make_character("john-reed", CharacterRole.KILLER),
        make_character("mary-doyle", CharacterRole.WITNESS),
        make_character("clara-hale", CharacterRole.INNOCENT),
    )
    with pytest.raises(ValidationError, match="exactly one killer is required, found 2"):
        make_scenario(characters=characters)


def test_missing_witness_rejected():
    characters = (
        make_character("arthur-pell", CharacterRole.KILLER),
        make_character("clara-hale", CharacterRole.INNOCENT),
        make_character("john-reed", CharacterRole.INNOCENT),
    )
    with pytest.raises(ValidationError, match="at least one witness"):
        make_scenario(characters=characters)


def test_missing_innocent_rejected():
    characters = (
        make_character("arthur-pell", CharacterRole.KILLER),
        make_character("mary-doyle", CharacterRole.WITNESS),
        make_character("john-reed", CharacterRole.WITNESS),
    )
    with pytest.raises(ValidationError, match="at least one innocent"):
        make_scenario(characters=characters)


@pytest.mark.parametrize("count", [0, 2, 4])
def test_hint_count_must_be_exactly_three(count):
    hints = tuple(f"İpucu {i}" for i in range(count))
    with pytest.raises(ValidationError, match="exactly 3 hints"):
        make_scenario(hints=hints)


def test_blank_hint_rejected():
    with pytest.raises(ValidationError):
        make_scenario(hints=("İpucu 1", "   ", "İpucu 3"))
