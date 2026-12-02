"""Stress engine: topic matching, level rules and per-character counters."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.agents.stress import (
    MAX_STRESS_LEVEL,
    ROLE_SENSITIVITY,
    StressTracker,
    base_level,
    match_topics,
    stress_level,
)
from app.scenario.models import CharacterRole, Topic
from app.scenario.parser import load_scenario

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "scenarios" / "gece-postasi.md"

TOPICS = (
    Topic(name="Anahtar", keywords=("anahtar", "kilit")),
    Topic(name="Gece", keywords=("22:30", "posta vagon")),
    Topic(name="Borç", keywords=("borç",)),
)


# ---- match_topics -----------------------------------------------------------


@pytest.mark.parametrize(
    "question", ["Anahtarınız nerede?", "Yedek ANAHTARI kim aldı?", "Kapı kilitli miydi?"]
)
def test_suffixes_and_case_are_ignored(question):
    assert match_topics(TOPICS, question) == ("Anahtar",)


def test_consonant_mutation_is_not_handled():
    # Known limit: "kilit" -> "kilidi"; the scenario must list such stems itself.
    assert match_topics(TOPICS, "Kilidin sesini duydunuz mu?") == ()


def test_turkish_characters_are_folded():
    assert match_topics(TOPICS, "BORÇLARINIZ var mı?") == ("Borç",)
    assert match_topics(TOPICS, "borclariniz var mi") == ("Borç",)


def test_keyword_must_start_a_word():
    assert match_topics(TOPICS, "Yanahtarı mı dediniz?") == ()
    assert match_topics(TOPICS, "Bu bir ödünçborç değil") == ()


def test_multi_word_and_clock_keywords():
    assert match_topics(TOPICS, "Saat 22.30'da neredeydiniz?") == ("Gece",)
    assert match_topics(TOPICS, "22:30 sularında?") == ("Gece",)
    assert match_topics(TOPICS, "Posta vagonunda mıydınız?") == ("Gece",)
    assert match_topics(TOPICS, "Gece Postası'nda mıydınız?") == ()
    assert match_topics(TOPICS, "22:35'te ne oldu?") == ()


def test_multiple_topics_in_scenario_order():
    question = "Borcunuz için anahtarı 22:30'da mı aldınız?"
    assert match_topics(TOPICS, question) == ("Anahtar", "Gece", "Borç")


def test_no_match_and_no_topics():
    assert match_topics(TOPICS, "Hava nasıldı?") == ()
    assert match_topics((), "Anahtarınız nerede?") == ()


def test_match_is_deterministic():
    question = "Anahtar ve borç"
    assert match_topics(TOPICS, question) == match_topics(TOPICS, question)


def test_gece_postasi_topics_match_typical_questions():
    topics = load_scenario(SCENARIO_PATH).topics
    assert match_topics(topics, "Peterborough'da kiminle tartıştınız?") == (
        "Peterborough tartışması",
    )
    assert match_topics(topics, "Sessiz bir geceydi, değil mi?") == ()
    assert match_topics(topics, "Adımı biliyor musunuz?") == ()
    assert match_topics(topics, "Koridorda adımlar duydunuz mu?") == (
        "Sesler ve adımlar",
    )


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Kapının kilidi sağlam mıydı?", "Anahtarlar ve kilit"),
        ("Saatlerin kaybı ne zaman fark edildi?", "Kayıp eşya"),
        ("Referans mektubunuzu kim yazdı?", "Referans"),
        ("Borcunuzu ödediniz mi?", "Borç"),  # ç -> c is folded, no extra stem
        ("Ödüncü geri verdiniz mi?", "Borç"),
    ],
)
def test_gece_postasi_topics_match_softened_forms(question, topic):
    assert topic in match_topics(load_scenario(SCENARIO_PATH).topics, question)


def test_softened_stem_false_positive_is_known():
    # "kayb" also catches kaybetmek/kaybolmak; accepted, see DURUM.md.
    topics = load_scenario(SCENARIO_PATH).topics
    assert match_topics(topics, "Onu gözden kaybettiniz mi?") == ("Kayıp eşya",)


# ---- levels -----------------------------------------------------------------


@pytest.mark.parametrize(("previous", "level"), [(0, 0), (1, 1), (2, 2), (3, 3), (9, 3)])
def test_base_level_follows_repetitions(previous, level):
    assert base_level(previous) == level


def test_base_level_rejects_negative():
    with pytest.raises(ValueError):
        base_level(-1)


def test_no_matched_topic_is_level_zero_for_every_role():
    for role in CharacterRole:
        assert stress_level(role, []) == 0


def test_role_sensitivity():
    assert ROLE_SENSITIVITY[CharacterRole.INNOCENT] == 1
    assert stress_level(CharacterRole.WITNESS, [0]) == 0
    assert stress_level(CharacterRole.KILLER, [2]) == 2
    assert stress_level(CharacterRole.INNOCENT, [0]) == 1
    assert stress_level(CharacterRole.INNOCENT, [2]) == 3
    assert stress_level(CharacterRole.INNOCENT, [3]) == MAX_STRESS_LEVEL


def test_highest_topic_wins():
    assert stress_level(CharacterRole.KILLER, [0, 2, 1]) == 2


# ---- tracker ----------------------------------------------------------------


def test_tracker_levels_for_first_to_fourth_question():
    tracker = StressTracker()
    levels = []
    for _ in range(5):
        levels.append(tracker.level("hobbs", CharacterRole.KILLER, ["Anahtar"]))
        tracker.record("hobbs", ["Anahtar"])
    assert levels == [0, 1, 2, 3, 3]


def test_tracker_innocent_starts_higher():
    tracker = StressTracker()
    levels = []
    for _ in range(4):
        levels.append(tracker.level("vance", CharacterRole.INNOCENT, ["Borç"]))
        tracker.record("vance", ["Borç"])
    assert levels == [1, 2, 3, 3]


def test_tracker_counts_are_per_character_and_per_topic():
    tracker = StressTracker()
    tracker.record("hobbs", ["Anahtar", "Gece"])
    tracker.record("hobbs", ["Anahtar"])
    assert tracker.count("hobbs", "Anahtar") == 2
    assert tracker.count("hobbs", "Gece") == 1
    assert tracker.count("pell", "Anahtar") == 0
    assert tracker.level("pell", CharacterRole.WITNESS, ["Anahtar"]) == 0
    assert tracker.level("hobbs", CharacterRole.KILLER, ["Gece", "Anahtar"]) == 2
    assert tracker.level("hobbs", CharacterRole.KILLER, ["Borç"]) == 0


def test_reading_a_level_does_not_count():
    tracker = StressTracker()
    for _ in range(3):
        assert tracker.level("hobbs", CharacterRole.KILLER, ["Anahtar"]) == 0
    assert tracker.count("hobbs", "Anahtar") == 0
