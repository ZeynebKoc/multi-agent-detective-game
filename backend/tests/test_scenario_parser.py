import datetime as dt

import pytest

from app.scenario.errors import ScenarioParseError
from app.scenario.models import CharacterRole
from app.scenario.parser import (
    discover_scenario_files,
    load_scenario,
    load_scenarios,
    normalize_key,
    parse_scenario,
)

# The case file section sits at the end of the fixture on purpose: the parser
# does not care about section order, and this keeps the first occurrence of
# names such as "### Arthur Pell" in the character section for the mutations.
VALID_MD = """\
# Gece Treninde Cinayet

## Meta

Kimlik: gece-treni
Dil: tr

## Olay Özeti

### Mekân

Londra'dan kuzeye giden gece treninin birinci sınıf vagonu.

### Kurban

Lord Edmund Hale, emekli bir bankacı.

### Gerçek Olay Örgüsü

Katip Arthur Pell, zimmetin ortaya çıkacağını anlayınca Lord Hale'i öldürdü.
Ardından kanıtları yaktı.

Sonra kompartımanına döndü.

### Zaman Çizelgesi

- 21:00 | Tren Londra'dan hareket eder.
- 22:30 | Pell, Lord Hale'in kompartımanına girer.
- 23:15 | Hale ölü bulunur.

## Karakterler

### Arthur Pell

Kimlik: arthur-pell
Rol: Katil

#### Kişilik

Soğukkanlı ve kibar.

#### Arka Plan

Lord Hale'in katibi.

#### Bilinenler

- Akşam yemeğinde vagondaydı.
- Lord Hale'in programını bilir.

#### Gizlenecekler

- Kasadaki parayı o aldı.

#### Yanıltıcı İfadeler

- Gece boyunca kompartımanımdan çıkmadım.

### Mary Doyle

Kimlik: mary-doyle
Rol: Tanık

#### Kişilik

Meraklı ve konuşkan.

#### Arka Plan

Vagon görevlisi.

#### Bilinenler

- Koridorda saat on bir sularında biri gördü.

### Clara Hale

Kimlik: clara-hale
Rol: Masum Şüpheli

#### Kişilik

Gergin ve savunmacı.

#### Arka Plan

Lord Hale'in yeğeni.

#### Bilinenler

- Amcasıyla yemekte tartıştı.

#### Gizlenecekler

- Gizlice borçlanmıştı.

## İpuçları

- Kompartımanın şömine külünde yanmış kâğıt kalıntısı var.
- Mary, koridorda bir gölge gördüğünü söylüyor
  ama yüzünü hatırlamıyor.
- Kasanın kilidi zorlanmamış.

## Vaka Dosyası

### Özet

Gece treninde bir bankacı ölü bulundu. Kompartımanın kapısı kilitliydi.

### Kurban Kartı

#### Lord Edmund Hale

Yaş: 67
Meslek: Emekli bankacı
Yer: Birinci sınıf vagon

### Kişiler

#### Mary Doyle

Kimlik: mary-doyle
Meslek: Vagon görevlisi
Yer: Koridor

#### Arthur Pell

Kimlik: arthur-pell
Meslek: Katip
Yer: Birinci sınıf vagon

#### Clara Hale

Kimlik: clara-hale
Meslek: Yeğen
Yer: Birinci sınıf vagon

### Başlangıç Olguları

- Lord Hale tren varışta ölü bulundu.
"""


def mutate(old: str, new: str, text: str = VALID_MD) -> str:
    assert old in text, f"fixture does not contain {old!r}"
    return text.replace(old, new, 1)


def line_of(needle: str, text: str = VALID_MD) -> int:
    for number, line in enumerate(text.split("\n"), start=1):
        if needle in line:
            return number
    raise AssertionError(f"{needle!r} not found")


# ---- happy path -------------------------------------------------------------


def test_parses_valid_scenario():
    scenario = parse_scenario(VALID_MD)
    assert scenario.id == "gece-treni"
    assert scenario.title == "Gece Treninde Cinayet"
    assert scenario.language == "tr"
    assert scenario.setting.startswith("Londra")
    assert scenario.victim.startswith("Lord Edmund Hale")
    assert [e.at for e in scenario.timeline] == [
        dt.time(21, 0),
        dt.time(22, 30),
        dt.time(23, 15),
    ]
    assert scenario.timeline[1].description == "Pell, Lord Hale'in kompartımanına girer."
    assert scenario.culprit.id == "arthur-pell"
    assert [c.role for c in scenario.characters] == [
        CharacterRole.KILLER,
        CharacterRole.WITNESS,
        CharacterRole.INNOCENT,
    ]


def test_paragraphs_are_preserved_in_text_sections():
    scenario = parse_scenario(VALID_MD)
    assert scenario.true_story == (
        "Katip Arthur Pell, zimmetin ortaya çıkacağını anlayınca Lord Hale'i öldürdü.\n"
        "Ardından kanıtları yaktı.\n"
        "\n"
        "Sonra kompartımanına döndü."
    )


def test_character_lists_and_optional_sections():
    scenario = parse_scenario(VALID_MD)
    killer = scenario.get_character("arthur-pell")
    assert killer.known_facts == (
        "Akşam yemeğinde vagondaydı.",
        "Lord Hale'in programını bilir.",
    )
    assert killer.secrets == ("Kasadaki parayı o aldı.",)
    assert killer.misleading_statements == ("Gece boyunca kompartımanımdan çıkmadım.",)
    witness = scenario.get_character("mary-doyle")
    assert witness.secrets == ()
    assert witness.misleading_statements == ()
    assert witness.name == "Mary Doyle"


def test_wrapped_list_item_is_joined():
    scenario = parse_scenario(VALID_MD)
    assert scenario.hints[1] == (
        "Mary, koridorda bir gölge gördüğünü söylüyor ama yüzünü hatırlamıyor."
    )
    assert len(scenario.hints) == 3


def test_crlf_and_bom_are_tolerated():
    text = "\ufeff" + VALID_MD.replace("\n", "\r\n")
    assert parse_scenario(text) == parse_scenario(VALID_MD)


def test_ascii_headings_and_values_match():
    text = VALID_MD
    for old, new in [
        ("## Olay Özeti", "## OLAY OZETI"),
        ("### Mekân", "### Mekan"),
        ("### Gerçek Olay Örgüsü", "### Gercek Olay Orgusu"),
        ("#### Yanıltıcı İfadeler", "#### Yaniltici Ifadeler"),
        ("## İpuçları", "## Ipuclari"),
        ("Rol: Tanık", "Rol: tanik"),
        ("Rol: Masum Şüpheli", "Rol: MASUM SUPHELI"),
    ]:
        text = mutate(old, new, text)
    assert parse_scenario(text) == parse_scenario(VALID_MD)


def test_normalize_key():
    assert normalize_key("  İPUÇLARI ") == "ipuclari"
    assert normalize_key("Yanıltıcı   İfadeler") == "yaniltici ifadeler"
    assert normalize_key("Mekân") == "mekan"


def test_comments_are_ignored_and_line_numbers_survive():
    commented = (
        "<!--\nçok satırlı\nnot\n-->\n"
        + mutate("Kimlik: gece-treni", "Kimlik: gece-treni <!-- satır içi -->")
    )
    assert parse_scenario(commented) == parse_scenario(VALID_MD)
    broken = commented.replace("Rol: Tanık", "Rol: Bilinmeyen")
    with pytest.raises(ScenarioParseError) as excinfo:
        parse_scenario(broken)
    assert excinfo.value.line == line_of("Rol: Bilinmeyen", broken)


# ---- structural errors ------------------------------------------------------


def test_missing_title():
    with pytest.raises(ScenarioParseError, match="missing title heading"):
        parse_scenario("\n\n")


def test_text_before_title():
    with pytest.raises(ScenarioParseError, match="text before the title") as excinfo:
        parse_scenario("giriş metni\n" + VALID_MD)
    assert excinfo.value.line == 1


def test_first_heading_must_be_title():
    text = VALID_MD.replace("# Gece Treninde Cinayet\n", "", 1)
    with pytest.raises(ScenarioParseError, match="first heading must be a title"):
        parse_scenario(text)


def test_second_title_rejected():
    text = VALID_MD + "\n# Başka Başlık\n"
    with pytest.raises(ScenarioParseError, match="only one level-1 heading"):
        parse_scenario(text)


def test_text_directly_under_title_rejected():
    text = mutate("# Gece Treninde Cinayet\n", "# Gece Treninde Cinayet\n\nSerbest metin.\n")
    with pytest.raises(ScenarioParseError, match="unexpected text under"):
        parse_scenario(text)


def test_heading_level_skip_rejected():
    text = mutate("#### Kişilik", "##### Kişilik")
    with pytest.raises(ScenarioParseError, match="heading level jumps from 3 to 5"):
        parse_scenario(text)


def test_unknown_section_rejected_with_line():
    text = mutate("### Kurban", "### Kurbann")
    with pytest.raises(ScenarioParseError, match="unknown section 'Kurbann'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("### Kurbann", text)


def test_duplicate_section_rejected():
    text = mutate("## İpuçları", "## Meta\n\nKimlik: x\nDil: tr\n\n## İpuçları")
    with pytest.raises(ScenarioParseError, match="duplicate section 'Meta'"):
        parse_scenario(text)


def test_missing_required_section():
    text = mutate("### Kurban\n\nLord Edmund Hale, emekli bir bankacı.\n\n", "")
    with pytest.raises(ScenarioParseError, match="missing required section 'Kurban'"):
        parse_scenario(text)


def test_missing_character_subsection():
    text = mutate("#### Arka Plan\n\nVagon görevlisi.\n\n", "")
    with pytest.raises(ScenarioParseError, match="missing required section 'Arka Plan'"):
        parse_scenario(text)


def test_empty_text_section_rejected():
    text = mutate("Lord Edmund Hale, emekli bir bankacı.", "")
    with pytest.raises(ScenarioParseError, match="section 'Kurban' is empty"):
        parse_scenario(text)


def test_leaf_section_cannot_have_children():
    text = mutate("Lord Edmund Hale, emekli bir bankacı.", "Metin.\n\n#### Alt Bölüm")
    with pytest.raises(ScenarioParseError, match="cannot contain subsection"):
        parse_scenario(text)


def test_no_characters():
    start = VALID_MD.index("### Arthur Pell")
    end = VALID_MD.index("## İpuçları")
    with pytest.raises(ScenarioParseError, match="no characters defined"):
        parse_scenario(VALID_MD[:start] + VALID_MD[end:])


def test_unterminated_comment():
    with pytest.raises(ScenarioParseError, match="unterminated HTML comment") as excinfo:
        parse_scenario(VALID_MD + "\n<!-- açık kalan\n")
    assert excinfo.value.line is not None


# ---- key/value and list errors ----------------------------------------------


def test_bad_meta_line():
    text = mutate("Dil: tr", "Dil: tr\nYazar: ben")
    with pytest.raises(ScenarioParseError, match="expected a line like"):
        parse_scenario(text)


def test_missing_meta_key():
    text = mutate("Dil: tr\n", "")
    with pytest.raises(ScenarioParseError, match="missing key 'Dil'"):
        parse_scenario(text)


def test_duplicate_key():
    text = mutate("Dil: tr", "Dil: tr\nDil: en")
    with pytest.raises(ScenarioParseError, match="duplicate key 'Dil'"):
        parse_scenario(text)


def test_empty_key_value():
    text = mutate("Dil: tr", "Dil:")
    with pytest.raises(ScenarioParseError, match="key 'Dil' has no value"):
        parse_scenario(text)


def test_invalid_scenario_id():
    text = mutate("Kimlik: gece-treni", "Kimlik: Gece Treni")
    with pytest.raises(ScenarioParseError, match="invalid scenario id") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("Kimlik: Gece Treni", text)


def test_invalid_language():
    text = mutate("Dil: tr", "Dil: turkce")
    with pytest.raises(ScenarioParseError, match="invalid language"):
        parse_scenario(text)


def test_unknown_role_reports_line():
    text = mutate("Rol: Tanık", "Rol: Dedektif")
    with pytest.raises(ScenarioParseError, match="unknown role 'Dedektif'") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("Rol: Dedektif", text)


def test_invalid_character_id():
    text = mutate("Kimlik: mary-doyle", "Kimlik: Mary_Doyle")
    with pytest.raises(ScenarioParseError, match="invalid character id 'Mary_Doyle'"):
        parse_scenario(text)


def test_list_section_requires_bullets():
    text = mutate("## İpuçları\n", "## İpuçları\n\nDüz metin.\n")
    with pytest.raises(ScenarioParseError, match="expected a list item"):
        parse_scenario(text)


def test_empty_optional_list_section_rejected():
    text = mutate("- Kasadaki parayı o aldı.", "")
    with pytest.raises(ScenarioParseError, match="needs at least one list item"):
        parse_scenario(text)


@pytest.mark.parametrize("entry", ["Saat yok", "9 | eksik", "21.00 | nokta", "21:00 |"])
def test_bad_timeline_entry(entry):
    text = mutate("- 21:00 | Tren Londra'dan hareket eder.", f"- {entry}")
    with pytest.raises(ScenarioParseError, match="timeline entry must look like"):
        parse_scenario(text)


@pytest.mark.parametrize("clock", ["24:00", "12:60"])
def test_invalid_time_value(clock):
    text = mutate("21:00 |", f"{clock} |")
    with pytest.raises(ScenarioParseError, match="invalid time"):
        parse_scenario(text)


# ---- model rules surface as parse errors ------------------------------------


def test_converted_killer_without_secrets_reported():
    text = mutate("Rol: Tanık", "Rol: Katil")
    with pytest.raises(ScenarioParseError, match="a killer must have at least one secret"):
        parse_scenario(text)


def test_two_killers_reported():
    text = mutate("Rol: Tanık", "Rol: Katil")
    text = mutate(
        "- Koridorda saat on bir sularında biri gördü.",
        "- Koridorda saat on bir sularında biri gördü.\n\n"
        "#### Gizlenecekler\n\n- Bir sır.\n\n"
        "#### Yanıltıcı İfadeler\n\n- Bir yalan.",
        text,
    )
    with pytest.raises(ScenarioParseError, match="exactly one killer is required, found 2") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line is None


def test_witness_with_secret_reported_with_line():
    text = mutate(
        "- Koridorda saat on bir sularında biri gördü.",
        "- Koridorda saat on bir sularında biri gördü.\n\n#### Gizlenecekler\n\n- Bir sır.",
    )
    with pytest.raises(ScenarioParseError, match="witness must be honest") as excinfo:
        parse_scenario(text)
    assert excinfo.value.line == line_of("### Mary Doyle", text)


def test_wrong_hint_count_reported():
    text = mutate("- Kasanın kilidi zorlanmamış.\n", "")
    with pytest.raises(ScenarioParseError, match="exactly 3 hints are required, found 2"):
        parse_scenario(text)


def test_duplicate_character_ids_reported():
    text = mutate("Kimlik: clara-hale", "Kimlik: mary-doyle")
    with pytest.raises(ScenarioParseError, match="duplicate character ids: mary-doyle"):
        parse_scenario(text)


def test_error_string_contains_source_and_line():
    text = mutate("Rol: Tanık", "Rol: Dedektif")
    with pytest.raises(ScenarioParseError) as excinfo:
        parse_scenario(text, source="x.md")
    assert str(excinfo.value).startswith(f"x.md:{line_of('Rol: Dedektif', text)}: ")


# ---- files ------------------------------------------------------------------


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_load_scenario_reads_utf8(tmp_path):
    path = write(tmp_path / "a.md", VALID_MD)
    assert load_scenario(path) == parse_scenario(VALID_MD)


def test_load_scenario_reports_file_name(tmp_path):
    path = write(tmp_path / "bad.md", mutate("Rol: Tanık", "Rol: Dedektif"))
    with pytest.raises(ScenarioParseError) as excinfo:
        load_scenario(path)
    assert excinfo.value.source == str(path)


def test_load_scenario_rejects_non_utf8(tmp_path):
    path = tmp_path / "latin.md"
    path.write_bytes("# Başlık\n".encode("cp1254"))
    with pytest.raises(ScenarioParseError, match="not valid UTF-8"):
        load_scenario(path)


def test_discover_skips_underscore_and_non_markdown(tmp_path):
    write(tmp_path / "b.md", VALID_MD)
    write(tmp_path / "a.md", VALID_MD)
    write(tmp_path / "_template.md", "x")
    write(tmp_path / "notes.txt", "x")
    assert [p.name for p in discover_scenario_files(tmp_path)] == ["a.md", "b.md"]


def test_discover_missing_directory(tmp_path):
    with pytest.raises(FileNotFoundError):
        discover_scenario_files(tmp_path / "yok")


def test_load_scenarios_keyed_by_id(tmp_path):
    write(tmp_path / "a.md", VALID_MD)
    write(tmp_path / "b.md", mutate("Kimlik: gece-treni", "Kimlik: ikinci"))
    write(tmp_path / "_template.md", "geçersiz içerik")
    assert list(load_scenarios(tmp_path)) == ["gece-treni", "ikinci"]


def test_load_scenarios_rejects_duplicate_ids(tmp_path):
    write(tmp_path / "a.md", VALID_MD)
    write(tmp_path / "b.md", VALID_MD)
    with pytest.raises(ScenarioParseError, match="duplicate scenario id 'gece-treni'"):
        load_scenarios(tmp_path)
