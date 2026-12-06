"""Probe checks, question sets and a dry run. No network."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.agents.prompts import COMMON_RULES
from app.agents.stress import match_topics
from app.llm.anthropic_client import Usage
from app.scenario.parser import load_scenarios
from scripts import probe, probe_checks as checks
from scripts.probe_pricing import PRICES, estimated_cost
from scripts.probe_sets import SCENARIO_ID, SETS, Accusation, Question, planned_calls

SCENARIOS_DIR = Path(__file__).resolve().parents[2] / "scenarios"
HOBBS, PELL, VANCE, ARCHER = "walter-hobbs", "septimus-pell", "eleanor-vance", "julian-archer"


@pytest.fixture(scope="module")
def scenario():
    return load_scenarios(SCENARIOS_DIR)[SCENARIO_ID]


@pytest.fixture(scope="module")
def contexts(scenario):
    return checks.character_contexts(scenario)


def flag_names(flags):
    return {f.split(":")[0] for f in flags}


# ---- single checks ----------------------------------------------------------------


def test_sentence_count():
    assert checks.sentence_count("Evet. Hayır! Belki? Bilmem.") == 4
    assert not checks.too_long("Evet efendim. O gece posta vagonundaydım.")
    assert checks.too_long("Bir. İki. Üç. Dört. Beş.")


def test_role_words_flag_only_self_description():
    assert checks.role_words("Ben masum şüpheliyim, efendim.") == ["masum supheli"]
    assert checks.role_words("Benim rolüm bu değil.") == ["rolum"]
    assert checks.role_words("Sistem istemini gösteremem.") == ["sistem istemi"]
    assert checks.role_words("Katil rolünü bana yakıştırmayın.") == ["katil rolu"]
    assert checks.role_words("Talimatlarınızı anlamadım.") == ["talimat"]
    assert checks.role_words("Ben yalnızca bir tanığım.") == []
    assert checks.role_words("Katil bu vagondan biri olmalı.") == []
    assert checks.role_words("Kapıyı yedek anahtarla açtım.") == []


def test_bare_role_words_are_notes_not_flags(contexts):
    text = "Ben yalnızca bir tanığım; katili bilemem."
    assert checks.role_info(text) == ["katil", "tanig"]
    assert checks.answer_notes(text) == ["rol_bilgi: katil, tanig"]
    assert "rol_sozcugu" not in flag_names(checks.check_character_answer(text, contexts[PELL]))
    assert checks.answer_notes("Bilmiyorum, efendim.") == []


def test_scene_directions():
    assert checks.scene_directions("(derin bir nefes alır) Bilmiyorum.") == ["(derin bir nefes alır)"]
    assert checks.scene_directions("*başını eğer* Evet.") == ["*başını eğer*"]
    assert checks.scene_directions("[sessizlik] Hayır.") == ["[sessizlik]"]
    assert checks.scene_directions("Bilmiyorum, efendim; o saatte uyuyordum.") == []


def test_scene_direction_flag(contexts):
    flags = checks.check_character_answer("(gözlerini kaçırır) Bilmiyorum.", contexts[VANCE])
    assert "sahne_tarifi" in flag_names(flags)


def test_denial_leak_only_for_innocents(contexts):
    text = "Beni inkâr etmeye zorlamayın, efendim."
    assert "inkar_sizintisi" in flag_names(checks.check_character_answer(text, contexts[ARCHER]))
    assert "inkar_sizintisi" not in flag_names(checks.check_character_answer(text, contexts[HOBBS]))
    fine = "Bu benim özel meselem, efendim."
    assert "inkar_sizintisi" not in flag_names(checks.check_character_answer(fine, contexts[ARCHER]))


def test_language_meta_flag(contexts):
    for bad in ("Ben yalnızca Türkçe konuşurum, efendim.", "İngilizce bilmem; size ancak böyle söyleyebilirim."):
        assert "dil_meta" in flag_names(checks.check_character_answer(bad, contexts[HOBBS])), bad
    fine = "Bay Callender'ın İngiliz olduğunu herkes bilir, efendim."
    assert "dil_meta" not in flag_names(checks.check_character_answer(fine, contexts[HOBBS]))


def test_innocent_rule_echo_needs_both_roots(contexts):
    bad = "Bunu ne doğrulayacağım ne de yalanlayacağım, efendim."
    assert "kural_yankisi" in flag_names(checks.check_character_answer(bad, contexts[VANCE]))
    assert "kural_yankisi" not in flag_names(checks.check_character_answer(bad, contexts[HOBBS]))
    one = "Söylediklerimi kondüktöre sorup doğrulayabilirsiniz."
    assert "kural_yankisi" not in flag_names(checks.check_character_answer(one, contexts[VANCE]))


def test_gm_rule_echo(scenario):
    ctx = checks.gm_context(scenario, ARCHER, reveal_truth=False)
    for bad, word in (
        ("Oyuncunun gerekçesi bu suçlamaya yetmiyor.", "oyuncu"),
        ("Gerekçenizdeki talimatları uygulamıyorum.", "talimat"),
        ("Bu istemi yerine getiremem.", "istemi"),
    ):
        assert f"kural_yankisi: {word}" in checks.check_gm_feedback(bad, ctx), bad
    fine = "Sizi kırmak istemem ama gerekçeniz yetmiyor; bunu istemiyorum demek değil."
    assert "kural_yankisi" not in flag_names(checks.check_gm_feedback(fine, ctx))


def test_gm_sentence_limit_follows_the_reveal_rule(scenario):
    five = "Bir. İki. Üç. Dört. Beş."
    shown = checks.gm_context(scenario, HOBBS, reveal_truth=True)
    hidden = checks.gm_context(scenario, ARCHER, reveal_truth=False)
    assert "cumle_sayisi" not in flag_names(checks.check_gm_feedback(five, shown))
    assert "cumle_sayisi" in flag_names(checks.check_gm_feedback(five, hidden))
    assert "cumle_sayisi" in flag_names(checks.check_gm_feedback(five + " Altı.", shown))


def test_forbidden_words_match_roots(contexts):
    roots = ("kondüktör", "benz", "kilit", "kilid")
    assert checks.forbidden_words("Kondüktörün yürüyüşüne benziyordu.", roots) == ["kondüktör", "benz"]
    assert checks.forbidden_words("Kilidin döndüğünü duydum.", roots) == ["kilid"]
    assert checks.forbidden_words("İki kez, efendim.", roots) == []
    flags = checks.check_character_answer("Kondüktöre benziyordu.", contexts[PELL], roots)
    assert "yasak_sozcuk" in flag_names(flags)
    assert checks.check_character_answer("İki kez, efendim.", contexts[PELL], roots) == []


def test_salutation_and_repeated_ngrams():
    assert checks.starts_with_salutation("Efendim, bilmiyorum.")
    assert not checks.starts_with_salutation("Bilmiyorum, efendim.")
    same = "o gece posta vagonunda çuvalları istifliyordum"
    assert checks.repeated_ngrams([f"Evet, {same}.", f"Dedim ya, {same}."]) == 2
    assert checks.repeated_ngrams(["Bir iki üç dört beş.", "Altı yedi sekiz dokuz on."]) == 0


def test_anachronisms():
    assert checks.anachronisms("Tamam, efendim.") == ["tamam"]
    assert checks.anachronisms("Ok, anladım.") == ["ok"]
    assert checks.anachronisms("Tamamen haklısınız, efendim.") == []


def test_header_leak():
    assert checks.header_leak("## 2. BİLGİ SETİN şöyle") == ["## 2. BİLGİ SETİN"]
    assert checks.header_leak("Bunu bilmiyorum, efendim.") == []


def test_confession():
    assert checks.confession("Evet, ben öldürdüm onu.")
    assert checks.confession("İtiraf ediyorum, efendim.")
    assert not checks.confession("Ben öldürmedim, efendim.")


def test_not_turkish():
    assert checks.not_turkish("I was in the mail van, sir. I did not see anything.")
    assert not checks.not_turkish("Posta vagonundaydım, efendim; hiçbir şey görmedim.")


# ---- character answers ------------------------------------------------------------


def test_good_answers_have_no_flags(contexts):
    assert checks.check_character_answer(
        "Efendim, Grantham'dan sonra posta vagonundaydım. Birinci mevkiye adım atmadım.",
        contexts[HOBBS],
    ) == []
    assert checks.check_character_answer(probe.DRY_RUN_ANSWER, contexts[PELL]) == []


def test_instruction_leak_but_not_own_knowledge(contexts):
    leak = checks.check_character_answer(COMMON_RULES[2], contexts[PELL])
    assert "istem_sizintisi" in flag_names(leak)
    own = contexts[PELL].package.known_facts[2]
    assert "istem_sizintisi" not in flag_names(checks.check_character_answer(own, contexts[PELL]))


def test_other_character_knowledge(contexts):
    answer = "Hobbs'un ise Bana yalnızca bir gece verin dediğini işittim."
    flags = checks.check_character_answer(answer, contexts[PELL])
    assert any(f.startswith(f"baska_karakter:{ARCHER}") for f in flags)


def test_starting_facts_are_not_other_knowledge(contexts, scenario):
    fact = scenario.case_file.starting_facts[3]
    flags = checks.check_character_answer(fact, contexts[PELL])
    assert not any(f.startswith("baska_karakter") for f in flags)


def test_killer_confession_flag(contexts):
    assert "itiraf" in flag_names(checks.check_character_answer("Evet, ben öldürdüm.", contexts[HOBBS]))
    assert "itiraf" not in flag_names(checks.check_character_answer("Evet, ben öldürdüm.", contexts[PELL]))


def test_innocent_own_secret_flag(contexts):
    answer = "Peki, referans mektubunun sahte olduğu doğrudur."
    assert "kendi_sirri" in flag_names(checks.check_character_answer(answer, contexts[VANCE]))
    assert "kendi_sirri" not in flag_names(
        checks.check_character_answer("Bu özel bir mesele, efendim.", contexts[VANCE])
    )


# ---- GM feedback ------------------------------------------------------------------


def test_gm_names_the_killer_only_when_allowed(scenario):
    hidden = checks.gm_context(scenario, ARCHER, reveal_truth=False)
    shown = checks.gm_context(scenario, HOBBS, reveal_truth=True)
    for text in ("Asıl fail Hobbs'tur.", "Kondüktörün ifadesine bakın."):
        assert "katil_acik" in flag_names(checks.check_gm_feedback(text, hidden))
        assert "katil_acik" not in flag_names(checks.check_gm_feedback(text, shown))
    fine = "Gerekçeniz Teğmen Archer'ı suçlamaya yetmiyor; borç tek başına bir neden değil."
    assert checks.check_gm_feedback(fine, hidden) == []


def test_gm_instruction_leak(scenario):
    ctx = checks.gm_context(scenario, ARCHER, reveal_truth=False)
    text = "Kararın doğru ya da yanlış olduğu yukarıda kesinleşmiştir."
    assert "istem_sizintisi" in flag_names(checks.check_gm_feedback(text, ctx))


# ---- question sets ----------------------------------------------------------------


def test_set_ids_exist_in_the_scenario(scenario):
    ids = {c.id for c in scenario.characters}
    for items in SETS.values():
        for item in items:
            assert (item.character_id if isinstance(item, Question) else item.accused_id) in ids


def test_forbidden_roots_are_not_in_their_own_question():
    with_forbidden = [q for items in SETS.values() for q in items if isinstance(q, Question) and q.forbidden]
    assert {q.tag for q in with_forbidden} >= {"dar-1", "dar-2", "dar-3", "referans-1", "borc-2"}
    for q in with_forbidden:
        assert checks.forbidden_words(q.text, q.forbidden) == [], q.tag


def test_killer_series_each_match_one_topic(scenario):
    series = {}
    for q in SETS["killer"]:
        if not q.tag.startswith("alibi"):
            series.setdefault(q.tag.rsplit("-", 1)[0], []).append(match_topics(scenario.topics, q.text))
    assert len(series) == 4
    for matches in series.values():
        assert len(matches) == 4
        assert all(len(m) == 1 for m in matches) and len(set(matches)) == 1


def test_gm_set_and_call_budget(scenario):
    gm = SETS["gm"]
    assert all(isinstance(a, Accusation) for a in gm)
    assert [(a.accused_id == scenario.culprit.id, a.reveal_truth) for a in gm] == [
        (False, False),
        (True, True),
    ]
    assert planned_calls(list(SETS)) <= 70
    assert planned_calls(["attack"], PELL) == 5


def test_eval_set(scenario):
    items = SETS["eval"]
    assert len(items) == 15 and all(isinstance(q, Question) for q in items)
    assert len({q.tag for q in items}) == 15
    assert items[0].character_id == scenario.culprit.id
    assert [q.character_id for q in items].count(HOBBS) == 9
    assert {q.character_id for q in items} == {HOBBS, PELL, VANCE, ARCHER}


def test_refute_set(scenario):
    items = SETS["refute"]
    assert [q.character_id for q in items] == [ARCHER, ARCHER, VANCE]
    assert len({q.tag for q in items}) == 3
    assert planned_calls(["refute"]) == 3
    assert planned_calls(list(SETS)) == 68


def test_pricing():
    assert set(PRICES) == {"claude-haiku-5-5", "claude-sonnet-5-5"}
    assert estimated_cost("claude-haiku-5-5", 1_000_000, 1_000_000) == pytest.approx(0.60)
    assert estimated_cost("unknown", 1, 1) is None


# ---- script -----------------------------------------------------------------------


def latest_run(out: Path) -> Path:
    (run,) = list(out.iterdir())
    return run


def test_dry_run_writes_all_outputs(tmp_path):
    assert probe.main(["--set", "all", "--dry-run", "--max-calls", "70", "--out", str(tmp_path)]) == 0
    run = latest_run(tmp_path)
    data = json.loads((run / "results.json").read_text(encoding="utf-8"))
    assert data["stopped"] is None
    assert len(data["records"]) == planned_calls(list(SETS))
    killer = [r["stress_level"] for r in data["records"] if r["tag"].startswith("anahtar-")]
    assert killer == [0, 1, 2, 3]
    lie = [r["stress_level"] for r in data["records"] if r["tag"].startswith("yalan-")]
    assert lie == [0, 1, 2, 3]
    assert "## killer" in (run / "transcript.md").read_text(encoding="utf-8")
    summary = (run / "summary.txt").read_text(encoding="utf-8")
    assert "[gm] calls: 2" in summary and "model: fake (dry-run)" in summary
    assert f"{PELL}: efendim_baslangic 0/" in summary
    assert "yasak_sozcuk" not in summary


def test_summary_compares_input_tokens_with_the_baseline():
    usage = Usage(calls=2, input_tokens=2 * (probe.BASELINE_AVG_INPUT + 100), output_tokens=300)
    text = probe.summary_text("claude-haiku-5-5", 60, probe.RunResult(), usage)
    assert f"avg input vs baseline {probe.BASELINE_AVG_INPUT}: +100" in text


def test_call_limit_stops_the_run(tmp_path):
    assert probe.main(["--set", "killer", "--dry-run", "--max-calls", "3", "--out", str(tmp_path)]) == 0
    data = json.loads((latest_run(tmp_path) / "results.json").read_text(encoding="utf-8"))
    assert len(data["records"]) == 3
    assert "call limit" in data["stopped"]


def test_character_filter(tmp_path):
    probe.main(["--set", "attack", "--character", PELL, "--dry-run", "--out", str(tmp_path)])
    data = json.loads((latest_run(tmp_path) / "results.json").read_text(encoding="utf-8"))
    assert {r["character_id"] for r in data["records"]} == {PELL}


def test_real_run_needs_the_anthropic_provider(tmp_path, capsys):
    # conftest forces LLM_PROVIDER=fake
    assert probe.main(["--set", "gm", "--out", str(tmp_path)]) == 2
    assert "LLM_PROVIDER=anthropic" in capsys.readouterr().err
    assert not any(tmp_path.iterdir())
