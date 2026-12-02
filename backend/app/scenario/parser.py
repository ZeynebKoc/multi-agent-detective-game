"""Parser for Markdown scenario files.

File layout (section titles are game content, so they are Turkish; matching
ignores case and diacritics, so ``İpuçları`` and ``ipuclari`` are the same):

    # <scenario title>
    ## Meta                      -> "Kimlik: <slug>" and "Dil: <code>" lines
    ## Vaka Dosyası              -> the player-facing case file: ### Özet,
                                   ### Kurban Kartı (one "####" card with
                                   Yaş/Meslek/Yer lines), ### Kişiler (one
                                   "####" card per character with
                                   Kimlik/Meslek/Yer lines), ### Başlangıç
                                   Olguları (bullet list)
    ## Olay Özeti               -> ### Mekân, Kurban, Gerçek Olay Örgüsü,
                                      Zaman Çizelgesi ("- HH:MM | text" items)
    ## Karakterler              -> one "### <name>" per character, each with
                                   "Kimlik:" and "Rol:" lines and "####"
                                   sections Kişilik, Arka Plan, Bilinenler,
                                   Gizlenecekler, Yanıltıcı İfadeler
    ## İpuçları                 -> bullet list of hints
    ## Konular                  -> optional; one "### <topic>" per topic, each a
                                   bullet list of keyword roots used by the
                                   stress engine (server side only)

HTML comments (``<!-- ... -->``) are ignored and may be used for notes.
Parsing is strict: unknown or duplicate sections are errors, so typos are
caught instead of silently dropping content.

Only the standard library and Pydantic are used.
"""

from __future__ import annotations

import datetime as dt
import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from app.scenario.errors import ScenarioParseError
from app.scenario.models import (
    LANGUAGE_PATTERN,
    MIN_KEYWORD_LENGTH,
    SLUG_PATTERN,
    CaseFile,
    Character,
    CharacterRole,
    PersonCard,
    Scenario,
    TimelineEvent,
    Topic,
    VictimCard,
)
from app.scenario.text import normalize_key, normalize_phrase, phrase_length

__all__ = [
    "discover_scenario_files",
    "load_scenario",
    "load_scenarios",
    "normalize_key",
    "parse_scenario",
]

# Canonical (Turkish) section and key names used in scenario files.
S_META = "Meta"
S_CASE = "Vaka Dosyası"
S_EVENT = "Olay Özeti"
S_CHARACTERS = "Karakterler"
S_HINTS = "İpuçları"
S_TOPICS = "Konular"
S_SUMMARY = "Özet"
S_VICTIM_CARD = "Kurban Kartı"
S_PEOPLE = "Kişiler"
S_FACTS = "Başlangıç Olguları"
S_SETTING = "Mekân"
S_VICTIM = "Kurban"
S_STORY = "Gerçek Olay Örgüsü"
S_TIMELINE = "Zaman Çizelgesi"
S_PERSONALITY = "Kişilik"
S_BACKSTORY = "Arka Plan"
S_KNOWN = "Bilinenler"
S_SECRETS = "Gizlenecekler"
S_MISLEADING = "Yanıltıcı İfadeler"
K_ID = "Kimlik"
K_LANGUAGE = "Dil"
K_ROLE = "Rol"
K_AGE = "Yaş"
K_OCCUPATION = "Meslek"
K_PLACE = "Yer"

_REQUIRED_TOP_SECTIONS = (S_META, S_CASE, S_EVENT, S_CHARACTERS, S_HINTS)
_TOP_SECTIONS = (*_REQUIRED_TOP_SECTIONS, S_TOPICS)
_CASE_SECTIONS = (S_SUMMARY, S_VICTIM_CARD, S_PEOPLE, S_FACTS)
_EVENT_SECTIONS = (S_SETTING, S_VICTIM, S_STORY, S_TIMELINE)
_CHARACTER_SECTIONS = (S_PERSONALITY, S_BACKSTORY, S_KNOWN, S_SECRETS, S_MISLEADING)

_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(\S.*?)[ \t]*$")
_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_BULLET_RE = re.compile(r"^[-*+][ \t]+(\S.*)$")
_AGE_RE = re.compile(r"^\d{1,3}$")
_TIMELINE_RE = re.compile(r"^(\d{1,2}):(\d{2})[ \t]*\|[ \t]*(\S.*)$")

_ROLES = {
    "katil": CharacterRole.KILLER,
    "tanik": CharacterRole.WITNESS,
    "masum": CharacterRole.INNOCENT,
    "masum supheli": CharacterRole.INNOCENT,
}


@dataclass
class _Section:
    level: int
    title: str
    line: int
    body: list[tuple[int, str]] = field(default_factory=list)
    children: list[_Section] = field(default_factory=list)


def _describe(exc: ValidationError) -> str:
    messages = []
    for err in exc.errors():
        message = err["msg"].removeprefix("Value error, ")
        location = ".".join(str(part) for part in err["loc"])
        messages.append(f"{location}: {message}" if location else message)
    return "; ".join(messages)


class _Parser:
    def __init__(self, source: str) -> None:
        self.source = source

    def error(self, message: str, line: int | None = None) -> ScenarioParseError:
        return ScenarioParseError(message, source=self.source, line=line)

    # ---- document structure -------------------------------------------------

    def parse(self, text: str) -> Scenario:
        lines = self._prepare(text)
        title = self._build_tree(lines)
        return self._build_scenario(title)

    def _prepare(self, text: str) -> list[str]:
        text = text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        text = unicodedata.normalize("NFC", text)
        # Blank out comments but keep their newlines so line numbers stay valid.
        cleaned = _COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)
        position = cleaned.find("<!--")
        if position != -1:
            raise self.error(
                "unterminated HTML comment", cleaned.count("\n", 0, position) + 1
            )
        return cleaned.split("\n")

    def _build_tree(self, lines: list[str]) -> _Section:
        root = _Section(level=0, title="", line=0)
        stack = [root]
        for number, raw in enumerate(lines, start=1):
            match = _HEADING_RE.match(raw)
            if match is None:
                if stack[-1] is root and raw.strip():
                    raise self.error("text before the title heading", number)
                stack[-1].body.append((number, raw))
                continue
            level = len(match.group(1))
            while stack[-1].level >= level:
                stack.pop()
            parent = stack[-1]
            if parent is root and level != 1:
                raise self.error("the first heading must be a title ('# ...')", number)
            if level > parent.level + 1:
                raise self.error(
                    f"heading level jumps from {parent.level} to {level}", number
                )
            section = _Section(level=level, title=match.group(2), line=number)
            parent.children.append(section)
            stack.append(section)
        if not root.children:
            raise self.error("missing title heading ('# ...')", 1)
        if len(root.children) > 1:
            raise self.error(
                "only one level-1 heading (the title) is allowed",
                root.children[1].line,
            )
        return root.children[0]

    # ---- section helpers ----------------------------------------------------

    def _children(
        self, parent: _Section, names: Sequence[str], required: Sequence[str]
    ) -> dict[str, _Section]:
        known = {normalize_key(name): name for name in names}
        found: dict[str, _Section] = {}
        for child in parent.children:
            canonical = known.get(normalize_key(child.title))
            if canonical is None:
                raise self.error(
                    f"unknown section '{child.title}' (expected one of: "
                    f"{', '.join(names)})",
                    child.line,
                )
            if canonical in found:
                raise self.error(f"duplicate section '{canonical}'", child.line)
            found[canonical] = child
        for name in required:
            if name not in found:
                raise self.error(
                    f"missing required section '{name}' under '{parent.title}'",
                    parent.line,
                )
        return found

    def _ensure_no_body(self, section: _Section) -> None:
        for number, raw in section.body:
            if raw.strip():
                raise self.error(
                    f"unexpected text under '{section.title}'; put content in a "
                    "subsection (use an HTML comment for notes)",
                    number,
                )

    def _ensure_leaf(self, section: _Section) -> None:
        if section.children:
            child = section.children[0]
            raise self.error(
                f"section '{section.title}' cannot contain subsection '{child.title}'",
                child.line,
            )

    def _text(self, section: _Section) -> str:
        self._ensure_leaf(section)
        out: list[str] = []
        for _, raw in section.body:
            line = raw.strip()
            if not line and (not out or out[-1] == ""):
                continue
            out.append(line)
        while out and out[-1] == "":
            out.pop()
        if not out:
            raise self.error(f"section '{section.title}' is empty", section.line)
        return "\n".join(out)

    def _items(self, section: _Section) -> list[tuple[int, str]]:
        """Bullet items as (line, text). Wrapped lines continue the previous item."""
        self._ensure_leaf(section)
        items: list[tuple[int, str]] = []
        for number, raw in section.body:
            stripped = raw.strip()
            if not stripped:
                continue
            bullet = _BULLET_RE.match(stripped)
            if bullet:
                items.append((number, bullet.group(1).strip()))
            elif items:
                first_line, current = items[-1]
                items[-1] = (first_line, f"{current} {stripped}")
            else:
                raise self.error(
                    f"expected a list item starting with '- ' but found '{stripped}'",
                    number,
                )
        if not items:
            raise self.error(
                f"section '{section.title}' needs at least one list item", section.line
            )
        return items

    def _scalars(
        self, section: _Section, names: Sequence[str], required: Sequence[str]
    ) -> dict[str, tuple[int, str]]:
        """'Key: value' lines in a section body as {canonical key: (line, value)}."""
        known = {normalize_key(name): name for name in names}
        found: dict[str, tuple[int, str]] = {}
        for number, raw in section.body:
            stripped = raw.strip()
            if not stripped:
                continue
            key, separator, value = stripped.partition(":")
            canonical = known.get(normalize_key(key)) if separator else None
            if canonical is None:
                expected = ", ".join(f"'{n}: ...'" for n in names)
                raise self.error(
                    f"expected a line like {expected} but found '{stripped}'", number
                )
            if canonical in found:
                raise self.error(f"duplicate key '{canonical}'", number)
            if not value.strip():
                raise self.error(f"key '{canonical}' has no value", number)
            found[canonical] = (number, value.strip())
        for name in required:
            if name not in found:
                raise self.error(
                    f"missing key '{name}' under '{section.title}'", section.line
                )
        return found

    def _slug(self, number: int, value: str, what: str) -> str:
        if not re.fullmatch(SLUG_PATTERN, value):
            raise self.error(
                f"invalid {what} '{value}': use lowercase letters, digits and "
                "single hyphens (e.g. 'ada-ricci')",
                number,
            )
        return value

    # ---- scenario assembly --------------------------------------------------

    def _build_scenario(self, title: _Section) -> Scenario:
        self._ensure_no_body(title)
        top = self._children(title, _TOP_SECTIONS, required=_REQUIRED_TOP_SECTIONS)

        meta_section = top[S_META]
        self._ensure_leaf(meta_section)
        meta = self._scalars(meta_section, (K_ID, K_LANGUAGE), (K_ID, K_LANGUAGE))
        scenario_id = self._slug(*meta[K_ID], what="scenario id")
        language_line, language = meta[K_LANGUAGE]
        if not re.fullmatch(LANGUAGE_PATTERN, language):
            raise self.error(
                f"invalid language '{language}': use a two-letter lowercase "
                "code such as 'tr'",
                language_line,
            )

        event_section = top[S_EVENT]
        self._ensure_no_body(event_section)
        event = self._children(event_section, _EVENT_SECTIONS, required=_EVENT_SECTIONS)
        setting = self._text(event[S_SETTING])
        victim = self._text(event[S_VICTIM])
        true_story = self._text(event[S_STORY])
        timeline = self._timeline(event[S_TIMELINE])

        characters = self._characters(top[S_CHARACTERS])
        hints = tuple(text for _, text in self._items(top[S_HINTS]))
        case_file = self._case_file(top[S_CASE])
        topics = self._topics(top[S_TOPICS]) if S_TOPICS in top else ()

        try:
            return Scenario(
                id=scenario_id,
                title=title.title,
                language=language,
                case_file=case_file,
                setting=setting,
                victim=victim,
                true_story=true_story,
                timeline=timeline,
                characters=characters,
                hints=hints,
                topics=topics,
            )
        except ValidationError as exc:
            description = _describe(exc)
            # Case file / character mismatches point at the case file section;
            # other cross-part rules (e.g. "exactly one killer") have no line.
            line = top[S_CASE].line if description.startswith("case file") else None
            raise self.error(description, line) from exc

    def _case_file(self, section: _Section) -> CaseFile:
        self._ensure_no_body(section)
        parts = self._children(section, _CASE_SECTIONS, required=_CASE_SECTIONS)
        summary = self._text(parts[S_SUMMARY])
        victim = self._victim_card(parts[S_VICTIM_CARD])
        people = self._people(parts[S_PEOPLE])
        facts = tuple(text for _, text in self._items(parts[S_FACTS]))
        try:
            return CaseFile(
                summary=summary, victim=victim, people=people, starting_facts=facts
            )
        except ValidationError as exc:
            raise self.error(f"case file: {_describe(exc)}", section.line) from exc

    def _victim_card(self, section: _Section) -> VictimCard:
        self._ensure_no_body(section)
        if len(section.children) != 1:
            raise self.error(
                f"section '{section.title}' needs exactly one card "
                f"('#### <name>'), found {len(section.children)}",
                section.line,
            )
        card = section.children[0]
        self._ensure_leaf(card)
        scalars = self._scalars(
            card, (K_AGE, K_OCCUPATION, K_PLACE), (K_AGE, K_OCCUPATION, K_PLACE)
        )
        age_line, age_text = scalars[K_AGE]
        if not _AGE_RE.fullmatch(age_text):
            raise self.error(
                f"invalid age '{age_text}': use a whole number such as '61'", age_line
            )
        try:
            return VictimCard(
                name=card.title,
                age=int(age_text),
                occupation=scalars[K_OCCUPATION][1],
                location=scalars[K_PLACE][1],
            )
        except ValidationError as exc:
            raise self.error(
                f"victim card '{card.title}': {_describe(exc)}", card.line
            ) from exc

    def _people(self, section: _Section) -> tuple[PersonCard, ...]:
        self._ensure_no_body(section)
        if not section.children:
            raise self.error(
                f"section '{section.title}' needs at least one card", section.line
            )
        cards: list[PersonCard] = []
        seen: set[str] = set()
        for card in section.children:
            self._ensure_leaf(card)
            scalars = self._scalars(
                card, (K_ID, K_OCCUPATION, K_PLACE), (K_ID, K_OCCUPATION, K_PLACE)
            )
            character_id = self._slug(*scalars[K_ID], what="character id")
            if character_id in seen:
                raise self.error(
                    f"duplicate person card for character '{character_id}'",
                    scalars[K_ID][0],
                )
            seen.add(character_id)
            try:
                cards.append(
                    PersonCard(
                        character_id=character_id,
                        name=card.title,
                        occupation=scalars[K_OCCUPATION][1],
                        location=scalars[K_PLACE][1],
                    )
                )
            except ValidationError as exc:
                raise self.error(
                    f"person card '{card.title}': {_describe(exc)}", card.line
                ) from exc
        return tuple(cards)

    def _timeline(self, section: _Section) -> tuple[TimelineEvent, ...]:
        events = []
        for number, text in self._items(section):
            match = _TIMELINE_RE.match(text)
            if match is None:
                raise self.error(
                    "timeline entry must look like 'HH:MM | description' "
                    f"but found '{text}'",
                    number,
                )
            try:
                at = dt.time(int(match.group(1)), int(match.group(2)))
            except ValueError:
                raise self.error(
                    f"invalid time '{match.group(1)}:{match.group(2)}'", number
                ) from None
            events.append(TimelineEvent(at=at, description=match.group(3)))
        return tuple(events)

    def _topics(self, section: _Section) -> tuple[Topic, ...]:
        """Topics with their keyword roots.

        Rules are checked here (not only in the model) so errors carry a line:
        unique topic names, at least one keyword per topic, keywords of at
        least MIN_KEYWORD_LENGTH characters, no keyword repeated anywhere in
        the section. Names and keywords are compared in normalised form.
        """
        self._ensure_no_body(section)
        if not section.children:
            raise self.error(
                f"section '{section.title}' needs at least one topic ('### <name>')",
                section.line,
            )
        topics: list[Topic] = []
        names: set[str] = set()
        keywords: dict[str, str] = {}  # normalised keyword -> topic name
        for child in section.children:
            name_key = normalize_key(child.title)
            if name_key in names:
                raise self.error(f"duplicate topic '{child.title}'", child.line)
            names.add(name_key)
            items = self._items(child)
            for number, keyword in items:
                normalized = normalize_phrase(keyword)
                if phrase_length(keyword) < MIN_KEYWORD_LENGTH:
                    raise self.error(
                        f"keyword '{keyword}' in topic '{child.title}' is too "
                        f"short (at least {MIN_KEYWORD_LENGTH} characters)",
                        number,
                    )
                if normalized in keywords:
                    raise self.error(
                        f"duplicate keyword '{keyword}' (already used in topic "
                        f"'{keywords[normalized]}')",
                        number,
                    )
                keywords[normalized] = child.title
            try:
                topics.append(
                    Topic(name=child.title, keywords=tuple(k for _, k in items))
                )
            except ValidationError as exc:
                raise self.error(
                    f"topic '{child.title}': {_describe(exc)}", child.line
                ) from exc
        return tuple(topics)

    def _characters(self, section: _Section) -> tuple[Character, ...]:
        self._ensure_no_body(section)
        if not section.children:
            raise self.error("no characters defined", section.line)
        return tuple(self._character(child) for child in section.children)

    def _character(self, section: _Section) -> Character:
        scalars = self._scalars(section, (K_ID, K_ROLE), (K_ID, K_ROLE))
        parts = self._children(
            section,
            _CHARACTER_SECTIONS,
            required=(S_PERSONALITY, S_BACKSTORY, S_KNOWN),
        )
        character_id = self._slug(*scalars[K_ID], what="character id")
        role_line, role_text = scalars[K_ROLE]
        role = _ROLES.get(normalize_key(role_text))
        if role is None:
            raise self.error(
                f"unknown role '{role_text}' (expected: Katil, Tanık, Masum Şüpheli)",
                role_line,
            )

        def optional_items(name: str) -> tuple[str, ...]:
            if name not in parts:
                return ()
            return tuple(text for _, text in self._items(parts[name]))

        try:
            return Character(
                id=character_id,
                name=section.title,
                role=role,
                personality=self._text(parts[S_PERSONALITY]),
                backstory=self._text(parts[S_BACKSTORY]),
                known_facts=tuple(t for _, t in self._items(parts[S_KNOWN])),
                secrets=optional_items(S_SECRETS),
                misleading_statements=optional_items(S_MISLEADING),
            )
        except ValidationError as exc:
            raise self.error(
                f"character '{section.title}': {_describe(exc)}", section.line
            ) from exc


def parse_scenario(text: str, *, source: str = "<string>") -> Scenario:
    """Parse scenario Markdown text. Raises ScenarioParseError on any problem."""
    return _Parser(source).parse(text)


def load_scenario(path: str | Path) -> Scenario:
    """Read and parse one scenario file (UTF-8, BOM tolerated)."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ScenarioParseError("file is not valid UTF-8", source=str(path)) from exc
    return parse_scenario(text, source=str(path))


def discover_scenario_files(directory: str | Path) -> list[Path]:
    """Scenario files in a directory: ``*.md`` not starting with ``_``, sorted.

    Files starting with an underscore (such as ``_template.md``) are ignored.
    """
    directory = Path(directory)
    if not directory.is_dir():
        raise FileNotFoundError(f"scenarios directory not found: {directory}")
    return sorted(
        p for p in directory.glob("*.md") if p.is_file() and not p.name.startswith("_")
    )


def load_scenarios(directory: str | Path) -> dict[str, Scenario]:
    """Load every scenario in a directory, keyed by scenario id."""
    scenarios: dict[str, Scenario] = {}
    origins: dict[str, Path] = {}
    for path in discover_scenario_files(directory):
        scenario = load_scenario(path)
        if scenario.id in scenarios:
            raise ScenarioParseError(
                f"duplicate scenario id '{scenario.id}' (also defined in "
                f"{origins[scenario.id]})",
                source=str(path),
            )
        scenarios[scenario.id] = scenario
        origins[scenario.id] = path
    return scenarios
