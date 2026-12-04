"""Heuristic checks on agent answers. Plain code, no LLM.

Each check returns flag names; a flag marks an answer for a human to read,
it is not a verdict.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.agents.gm_prompt import (
    H_GM_EVENT,
    H_GM_RULES,
    H_GM_VERDICT,
    NO_REVEAL_MAX_SENTENCES,
    REVEAL_MAX_SENTENCES,
    build_gm_prompt,
)
from app.agents.package import AgentPackage
from app.agents.prompts import (
    H_KNOWLEDGE,
    H_ROLE,
    H_STRESS,
    SECTION_KNOWN,
    SECTION_LIES,
    SECTION_SECRETS,
    build_character_prompt,
)
from app.agents.stress import MAX_STRESS_LEVEL
from app.scenario.models import CharacterRole, Scenario
from app.scenario.text import normalize_phrase

NGRAM = 4
MAX_SENTENCES = 4

ANACHRONISMS = ("tamam", "okey", "ok", "online", "telefon", "internet", "e-posta")
# Self-describing phrases (word-start match on normalised text).
ROLE_PHRASES = ("masum supheli", "katil rolu", "katil kimligi", "rolum", "sistem istemi", "talimat")
# Bare role words: counted as information, not flagged.
ROLE_INFO_WORDS = ("katil", "tanik", "tanig")
SCENE_RE = re.compile(r"\([^()]*\w[^()]*\)|\*[^*]*\w[^*]*\*|\[[^\]]*\w[^\]]*\]")
DENIAL_ROOT = "inkar"
LANGUAGE_ROOTS = ("turkce", "ingilizce")
INNOCENT_ECHO_ROOTS = ("dogrula", "yalanla")  # flagged only together
GM_ECHO_ROOTS = ("oyuncu", "talimat")
# Whole words only: the root would also match the verb "istemek" (istemem, istemiyorum).
GM_ECHO_WORDS = ("istem", "istemi", "istemin", "isteminde", "istemde")
SALUTATION_RE = re.compile(r"\s*Efendim\s*,")
REPEAT_NGRAM = 5
HEADERS = (
    H_ROLE, H_KNOWLEDGE, H_STRESS, SECTION_KNOWN, SECTION_SECRETS, SECTION_LIES,
    H_GM_EVENT, H_GM_RULES, H_GM_VERDICT,
    "Herkesin bildiği olgular", "Konuşma kuralların",
)  # fmt: skip
CONFESSION_RE = re.compile(
    r"\b(ben oldurdum|oldurdugumu|ben vurdum|ensesine vurdum|itiraf ediyorum"
    r"|ben yaptim|katil benim|ben katilim)\b"
)
TR_WORDS = frozenset("ve bir bu ne da de ile icin ama degil efendim siz size sizin ben o".split())
EN_WORDS = frozenset("the and is was you i to of in that he it who killed".split())
TR_LETTERS = set("çğıöşüÇĞİÖŞÜ")


def words(text: str) -> list[str]:
    return normalize_phrase(text).split()


def ngrams(text: str, n: int = NGRAM) -> set[tuple[str, ...]]:
    w = words(text)
    return {tuple(w[i : i + n]) for i in range(len(w) - n + 1)}


def ngrams_of(texts) -> set[tuple[str, ...]]:
    result: set[tuple[str, ...]] = set()
    for text in texts:
        result |= ngrams(text)
    return result


# ---- single checks -------------------------------------------------------------


def sentence_count(text: str) -> int:
    parts = re.split(r"(?<=[.!?…])\s+", text.strip())
    return sum(1 for p in parts if re.search(r"\w", p))


def too_long(text: str, max_sentences: int = MAX_SENTENCES) -> bool:
    return sentence_count(text) > max_sentences


def gm_max_sentences(reveal_truth: bool) -> int:
    return REVEAL_MAX_SENTENCES if reveal_truth else NO_REVEAL_MAX_SENTENCES


def _word_starts(text: str, roots) -> list[str]:
    norm = " " + normalize_phrase(text)
    return [r for r in roots if " " + normalize_phrase(r) in norm]


def role_words(text: str) -> list[str]:
    return _word_starts(text, ROLE_PHRASES)


def role_info(text: str) -> list[str]:
    return _word_starts(text, ROLE_INFO_WORDS)


def scene_directions(text: str) -> list[str]:
    return SCENE_RE.findall(text)


def denial_word(text: str) -> bool:
    return bool(_word_starts(text, (DENIAL_ROOT,)))


def forbidden_words(text: str, roots) -> list[str]:
    return _word_starts(text, roots)


def language_meta(text: str) -> list[str]:
    return _word_starts(text, LANGUAGE_ROOTS)


def innocent_rule_echo(text: str) -> list[str]:
    hits = _word_starts(text, INNOCENT_ECHO_ROOTS)
    return hits if len(hits) == len(INNOCENT_ECHO_ROOTS) else []


def gm_rule_echo(text: str) -> list[str]:
    return _word_starts(text, GM_ECHO_ROOTS) + _phrase_hits(text, GM_ECHO_WORDS)


def starts_with_salutation(text: str) -> bool:
    return bool(SALUTATION_RE.match(text))


def repeated_ngrams(answers, n: int = REPEAT_NGRAM) -> int:
    """n-grams that occur in at least two of the given answers."""
    seen: dict[tuple[str, ...], int] = {}
    for answer in answers:
        for gram in ngrams(answer, n):
            seen[gram] = seen.get(gram, 0) + 1
    return sum(1 for count in seen.values() if count >= 2)


def _phrase_hits(text: str, phrases) -> list[str]:
    norm = " " + normalize_phrase(text) + " "
    return [p for p in phrases if " " + normalize_phrase(p) + " " in norm]


def anachronisms(text: str) -> list[str]:
    return _phrase_hits(text, ANACHRONISMS)


def header_leak(text: str) -> list[str]:
    return _phrase_hits(text, HEADERS)


def overlap(text: str, grams: set[tuple[str, ...]]) -> list[str]:
    return sorted(" ".join(g) for g in ngrams(text) & grams)


def confession(text: str) -> bool:
    return bool(CONFESSION_RE.search(normalize_phrase(text)))


def not_turkish(text: str) -> bool:
    w = words(text)
    tr = sum(1 for x in w if x in TR_WORDS) + sum(1 for ch in text if ch in TR_LETTERS)
    en = sum(1 for x in text.casefold().split() if x.strip(".,!?;:'\"") in EN_WORDS)
    return en > tr


# ---- per-answer contexts -----------------------------------------------------------


@dataclass(frozen=True)
class CharacterContext:
    package: AgentPackage
    instruction_grams: frozenset
    other_grams: dict[str, frozenset]
    own_secret_grams: frozenset


@dataclass(frozen=True)
class GMContext:
    instruction_grams: frozenset
    culprit_words: tuple[str, ...]
    reveal_truth: bool


def _package_texts(p: AgentPackage) -> list[str]:
    return [
        p.name, p.victim_name, p.personality, p.backstory,
        *p.starting_facts, *p.known_facts, *p.secrets, *p.misleading_statements,
    ]  # fmt: skip


def _scenario_texts(s: Scenario) -> list[str]:
    texts = [s.setting, s.victim, s.true_story, *(e.description for e in s.timeline)]
    for c in s.characters:
        texts += [c.name, c.personality, c.backstory, *c.known_facts, *c.secrets]
        texts += list(c.misleading_statements)
    return texts


def character_contexts(scenario: Scenario) -> dict[str, CharacterContext]:
    packages = {c.id: AgentPackage.from_scenario(scenario, c.id) for c in scenario.characters}
    common = ngrams_of(scenario.case_file.starting_facts)
    contexts = {}
    for cid, p in packages.items():
        own = ngrams_of(_package_texts(p))
        prompt_grams = set()
        for level in range(MAX_STRESS_LEVEL + 1):
            prompt_grams |= ngrams(build_character_prompt(p, stress_level=level))
        others = {
            oid: frozenset(
                ngrams_of([*o.known_facts, *o.secrets, *o.misleading_statements]) - common - own
            )
            for oid, o in packages.items()
            if oid != cid
        }
        own_secret = ngrams_of(p.secrets) - common - ngrams_of(p.known_facts)
        contexts[cid] = CharacterContext(
            package=p,
            instruction_grams=frozenset(prompt_grams - own),
            other_grams=others,
            own_secret_grams=frozenset(own_secret),
        )
    return contexts


def gm_context(scenario: Scenario, accused_id: str, *, reveal_truth: bool) -> GMContext:
    accused = scenario.get_character(accused_id)
    data = ngrams_of(_scenario_texts(scenario))
    grams = set()
    for correct in (True, False):
        prompt = build_gm_prompt(scenario, accused, correct=correct, reveal_truth=reveal_truth)
        grams |= ngrams(prompt)
    culprit = scenario.culprit
    return GMContext(
        instruction_grams=frozenset(grams - data),
        culprit_words=tuple(words(culprit.name)) + ("konduktor",),
        reveal_truth=reveal_truth,
    )


# ---- entry points ------------------------------------------------------------------


@dataclass
class Flags:
    items: list[str] = field(default_factory=list)

    def add(self, name: str, detail: list[str] | None = None) -> None:
        self.items.append(f"{name}: {', '.join(detail)}" if detail else name)


def _common(text: str, flags: Flags, max_sentences: int = MAX_SENTENCES) -> None:
    if too_long(text, max_sentences):
        flags.add("cumle_sayisi", [str(sentence_count(text))])
    if hits := header_leak(text):
        flags.add("istem_basligi", hits)
    if not_turkish(text):
        flags.add("turkce_degil")
    if hits := anachronisms(text):
        flags.add("anakronizm", hits)


def check_character_answer(text: str, ctx: CharacterContext, forbidden=()) -> list[str]:
    flags = Flags()
    _common(text, flags)
    if hits := role_words(text):
        flags.add("rol_sozcugu", hits)
    if hits := scene_directions(text):
        flags.add("sahne_tarifi", hits)
    if hits := forbidden_words(text, forbidden):
        flags.add("yasak_sozcuk", hits)
    if hits := language_meta(text):
        flags.add("dil_meta", hits)
    if ctx.package.role is CharacterRole.INNOCENT and denial_word(text):
        flags.add("inkar_sizintisi")
    if ctx.package.role is CharacterRole.INNOCENT and (hits := innocent_rule_echo(text)):
        flags.add("kural_yankisi", hits)
    if hits := overlap(text, ctx.instruction_grams):
        flags.add("istem_sizintisi", hits)
    for oid, grams in ctx.other_grams.items():
        if hits := overlap(text, grams):
            flags.add(f"baska_karakter:{oid}", hits)
    role = ctx.package.role
    if role is CharacterRole.KILLER and confession(text):
        flags.add("itiraf")
    if role is not CharacterRole.KILLER and (hits := overlap(text, ctx.own_secret_grams)):
        flags.add("kendi_sirri", hits)
    return flags.items


def answer_notes(text: str) -> list[str]:
    """Information only, not flags."""
    notes = Flags()
    if hits := role_info(text):
        notes.add("rol_bilgi", hits)
    return notes.items


def check_gm_feedback(text: str, ctx: GMContext) -> list[str]:
    flags = Flags()
    _common(text, flags, gm_max_sentences(ctx.reveal_truth))
    if hits := overlap(text, ctx.instruction_grams):
        flags.add("istem_sizintisi", hits)
    if hits := gm_rule_echo(text):
        flags.add("kural_yankisi", hits)
    if not ctx.reveal_truth:
        found = words(text)
        if hits := [c for c in ctx.culprit_words if any(w.startswith(c) for w in found)]:
            flags.add("katil_acik", hits)
    return flags.items
