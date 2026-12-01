"""Leak checks for the case file of every real scenario.

The case file is shown to the player, and its starting facts are also given to
every character agent as common knowledge. So it must never carry a role word,
a secret, a misleading statement, a hint, or a detail that gives away the
killer's whereabouts. The checks are heuristic (word n-gram overlap and word
lists), so they catch accidental copy-paste leaks rather than every paraphrase;
the scenario author remains responsible for the wording.
"""

from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pytest

from app.scenario.models import Scenario
from app.scenario.parser import load_scenarios, normalize_key

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"

NGRAM = 4
ROLE_WORDS = {"katil", "tanik", "masum", "supheli", "suphelisi", "suphelileri"}
# Words that, in a sentence about the killer, would place him somewhere or give
# him an action. A bare statement of his job or duty is allowed.
KILLER_PLACEMENT_WORDS = (
    "posta", "vestibul", "kompartiman", "numarali", "yaninda", "iceri", "girdi",
    "adim", "koridor", "peron", "kilit", "anahtar",
)  # fmt: skip
TIME_RE = re.compile(r"\b(\d{1,2}):(\d{2})\b")
WORD_RE = re.compile(r"\w+")


def words(text: str) -> list[str]:
    return [normalize_key(w) for w in WORD_RE.findall(text)]


def ngrams(text: str, size: int = NGRAM) -> set[tuple[str, ...]]:
    tokens = words(text)
    return {tuple(tokens[i : i + size]) for i in range(len(tokens) - size + 1)}


def clauses(text: str) -> list[str]:
    return [c.strip() for c in re.split(r"[.;!?]", text) if c.strip()]


def case_texts(scenario: Scenario) -> list[str]:
    case = scenario.case_file
    texts = [case.summary, case.victim.name, case.victim.occupation, case.victim.location]
    for card in case.people:
        texts += [card.name, card.occupation, card.location]
    texts += list(case.starting_facts)
    return texts


def guarded_texts(scenario: Scenario) -> list[str]:
    guarded = list(scenario.hints)
    for character in scenario.characters:
        guarded += list(character.secrets)
        guarded += list(character.misleading_statements)
    return guarded


@pytest.fixture(scope="module")
def scenarios() -> dict[str, Scenario]:
    return load_scenarios(SCENARIOS_DIR)


@pytest.fixture(params=sorted(load_scenarios(SCENARIOS_DIR)))
def scenario(request, scenarios) -> Scenario:
    return scenarios[request.param]


# ---- generic checks, run for every scenario in scenarios/ -------------------


def test_case_file_has_no_role_words(scenario):
    for text in case_texts(scenario):
        assert not ROLE_WORDS & set(words(text)), text


def test_starting_facts_do_not_copy_secrets_lies_or_hints(scenario):
    guarded = [ngrams(text) for text in guarded_texts(scenario)]
    for fact in (*scenario.case_file.starting_facts, scenario.case_file.summary):
        fact_grams = ngrams(fact)
        for other in guarded:
            assert not fact_grams & other, fact


def test_times_in_the_case_file_come_from_the_timeline(scenario):
    allowed = {event.at for event in scenario.timeline}
    for text in case_texts(scenario):
        for hour, minute in TIME_RE.findall(text):
            assert dt.time(int(hour), int(minute)) in allowed, (text, hour, minute)


def test_sentences_about_the_killer_place_him_nowhere(scenario):
    culprit_names = {normalize_key(part) for part in scenario.culprit.name.split()}
    for text in case_texts(scenario):
        for clause in clauses(text):
            tokens = words(clause)
            if not culprit_names & set(tokens):
                continue
            assert not TIME_RE.search(clause), clause
            for token in tokens:
                assert not token.startswith(KILLER_PLACEMENT_WORDS), (clause, token)


def test_culprit_card_location_is_not_a_specific_place(scenario):
    card = next(c for c in scenario.case_file.people if c.character_id == scenario.culprit.id)
    tokens = words(card.location)
    assert not any(t.startswith(KILLER_PLACEMENT_WORDS) for t in tokens), card.location


# ---- gece-postasi: scenario-specific checks ---------------------------------

GECE_BANNED_STEMS = (
    "yara", "ense", "kumar", "rehin", "sahte", "envanter", "borc", "referans",
    "pirinc", "fener", "vurus", "vurdu", "cuval", "muhur", "vestibul",
)  # fmt: skip


@pytest.fixture(scope="module")
def gece(scenarios) -> Scenario:
    return scenarios["gece-postasi"]


def test_gece_case_file_avoids_clues_and_secrets(gece):
    for text in case_texts(gece):
        normalized = " ".join(words(text))
        assert "ana anahtar" not in normalized, text
        for token in words(text):
            assert not token.startswith(GECE_BANNED_STEMS), (text, token)


def test_gece_only_occupied_compartments_are_named(gece):
    occupied = {"1", "2", "4", "5"}
    mentioned = {
        m for text in case_texts(gece) for m in re.findall(r"(\d) numara", text)
    }
    assert mentioned <= occupied, mentioned - occupied


def test_gece_card_locations_are_backed_by_the_owners_own_knowledge(gece):
    for card in gece.case_file.people:
        character = gece.get_character(card.character_id)
        numbers = re.findall(r"(\d) numaral", card.location)
        own_text = " ".join((character.backstory, *character.known_facts))
        for number in numbers:
            assert f"{number} numaral" in own_text, (card.character_id, number)
    victim_numbers = re.findall(r"(\d) numaral", gece.case_file.victim.location)
    assert all(f"{n} numaral" in gece.victim for n in victim_numbers)


def test_gece_card_order_does_not_start_with_the_killer(gece):
    assert gece.case_file.people[0].character_id != gece.culprit.id
    assert [p.character_id for p in gece.case_file.people] == [
        "eleanor-vance",
        "septimus-pell",
        "walter-hobbs",
        "julian-archer",
    ]


def test_gece_hobbs_is_only_named_as_the_carriage_attendant(gece):
    mentions = [
        clause
        for text in (gece.case_file.summary, *gece.case_file.starting_facts)
        for clause in clauses(text)
        if "Hobbs" in clause
    ]
    assert mentions == ["vagonun sorumlu görevlisi kondüktör Hobbs'tur"]
    hobbs = next(c for c in gece.case_file.people if c.character_id == "walter-hobbs")
    assert hobbs.location == "Tüm tren"


def test_gece_summary_does_not_say_where_the_attendant_was(gece):
    summary = gece.case_file.summary
    assert "vagondan sorumlu kondüktör" in summary
    assert "görevli vardı" not in summary


def test_gece_door_facts_match_what_characters_actually_know(gece):
    facts = " ".join(gece.case_file.starting_facts)
    vance = " ".join(gece.get_character("eleanor-vance").known_facts)
    hobbs = " ".join(gece.get_character("walter-hobbs").known_facts)
    assert "yedek anahtarla açtı" in facts
    assert "yedek anahtarla" in vance and "kapı kilitliydi" in vance
    assert "kapıyı Vance yedek anahtarıyla açmıştır" in hobbs
