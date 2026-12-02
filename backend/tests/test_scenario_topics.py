"""The optional "## Konular" section: parsing, validation and model rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.scenario.errors import ScenarioParseError
from app.scenario.models import Scenario, Topic
from app.scenario.parser import parse_scenario
from app.scenario.text import normalize_phrase
from tests.test_scenario_parser import VALID_MD, line_of

TOPICS_MD = """
## Konular

### Kasa

- kasa
- para

### Koridor ve gölge

- koridor
- gölge
- 23:15
"""

WITH_TOPICS = VALID_MD + TOPICS_MD


def with_topics(old: str, new: str) -> str:
    assert old in WITH_TOPICS, old
    return WITH_TOPICS.replace(old, new, 1)


def test_topics_are_optional():
    assert parse_scenario(VALID_MD).topics == ()


def test_topics_are_parsed_in_order():
    scenario = parse_scenario(WITH_TOPICS)
    assert scenario.topics == (
        Topic(name="Kasa", keywords=("kasa", "para")),
        Topic(name="Koridor ve gölge", keywords=("koridor", "gölge", "23:15")),
    )


def test_topics_do_not_change_the_rest_of_the_scenario():
    with_t = parse_scenario(WITH_TOPICS)
    without = parse_scenario(VALID_MD)
    assert with_t.model_copy(update={"topics": ()}) == without


def test_section_title_matches_without_diacritics():
    text = WITH_TOPICS.replace("## Konular", "## KONULAR")
    assert parse_scenario(text).topics == parse_scenario(WITH_TOPICS).topics


def test_normalize_phrase_treats_punctuation_as_space():
    assert normalize_phrase("22:30") == normalize_phrase("22.30") == "22 30"
    assert normalize_phrase("Peterborough'da") == "peterborough da"
    assert normalize_phrase("  Gölge_Şişe!! ") == "golge sise"


def test_duplicate_topic_name_reported_with_line():
    text = with_topics("### Koridor ve gölge", "### KASA")
    with pytest.raises(ScenarioParseError, match="duplicate topic 'KASA'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("### KASA", text)


def test_topic_without_keywords_reported():
    text = with_topics("- kasa\n- para\n", "")
    with pytest.raises(ScenarioParseError, match="needs at least one list item") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("### Kasa", text)


def test_empty_topics_section_reported():
    text = VALID_MD + "\n## Konular\n"
    with pytest.raises(ScenarioParseError, match="needs at least one topic") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("## Konular", text)


@pytest.mark.parametrize("keyword", ["ab", "a.b", "--"])
def test_short_keyword_reported_with_line(keyword):
    text = with_topics("- para", f"- {keyword}")
    with pytest.raises(ScenarioParseError, match="too short") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of(f"- {keyword}", text)


def test_duplicate_keyword_within_topic_reported():
    text = with_topics("- para", "- KASA")
    with pytest.raises(ScenarioParseError, match="duplicate keyword 'KASA'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("- KASA", text)


def test_duplicate_keyword_across_topics_is_normalised():
    text = with_topics("- gölge", "- Gölge\n- PARA")
    message = r"duplicate keyword 'PARA' \(already used in topic 'Kasa'\)"
    with pytest.raises(ScenarioParseError, match=message) as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("- PARA", text)


def test_free_text_under_topics_rejected():
    text = with_topics("## Konular\n", "## Konular\n\nAçıklama metni.\n")
    with pytest.raises(ScenarioParseError, match="unexpected text under 'Konular'"):
        parse_scenario(text)


def test_free_text_inside_topic_rejected():
    text = with_topics("### Kasa\n", "### Kasa\n\nAçıklama.\n")
    with pytest.raises(ScenarioParseError, match="expected a list item"):
        parse_scenario(text)


def test_duplicate_topics_section_rejected():
    text = WITH_TOPICS + TOPICS_MD
    with pytest.raises(ScenarioParseError, match="duplicate section 'Konular'"):
        parse_scenario(text)


# ---- model rules (independent of the parser) --------------------------------


def test_model_rejects_empty_keyword_list():
    with pytest.raises(ValidationError):
        Topic(name="Kasa", keywords=())


def test_model_rejects_short_and_duplicate_keywords():
    with pytest.raises(ValidationError, match="at least 3 characters"):
        Topic(name="Kasa", keywords=("ab",))
    with pytest.raises(ValidationError, match="duplicate keywords"):
        Topic(name="Kasa", keywords=("kasa", "KASA"))


def test_model_rejects_duplicates_across_topics():
    data = parse_scenario(VALID_MD).model_dump()
    kasa = Topic(name="Kasa", keywords=("kasa",))
    same_name = Topic(name="KASA", keywords=("para",))
    same_keyword = Topic(name="Para", keywords=("Kasa",))
    with pytest.raises(ValidationError, match="duplicate topic names"):
        Scenario.model_validate({**data, "topics": [kasa, same_name]})
    with pytest.raises(ValidationError, match="duplicate keywords across topics"):
        Scenario.model_validate({**data, "topics": [kasa, same_keyword]})
