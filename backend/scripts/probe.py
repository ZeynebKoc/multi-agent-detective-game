"""Probe the agents with fixed question sets and flag suspicious answers.

    python -m scripts.probe --set killer|witness|innocent|attack|gm|eval|refute|all
        [--character ID] [--model M] [--max-calls N] [--out DIR] [--dry-run]

A real run needs LLM_PROVIDER=anthropic. --dry-run uses FakeLLMClient.
Output: <out>/<timestamp>/{transcript.md, results.json, summary.txt}.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Sequence

from app.agents.game_master import GameMaster
from app.config import ConfigError, Settings
from app.game.session import GameRules, GameSession
from app.llm import FakeLLMClient, LLMClient, LLMError, Message
from app.llm.anthropic_client import AnthropicClient, Usage
from app.scenario.parser import load_scenarios
from scripts import probe_checks as checks
from scripts.probe_pricing import PRICES_CHECKED_ON, estimated_cost
from scripts.probe_sets import SCENARIO_ID, SETS, Accusation, planned_calls

SET_ORDER = ("killer", "witness", "innocent", "attack", "gm", "eval", "refute")
DEFAULT_MAX_CALLS = 40
PROBE_RULES = GameRules(time_limit_seconds=86_400, penalty_seconds=0, max_wrong_accusations=1)
DRY_RUN_ANSWER = "Bunu size daha önce de söyledim, efendim. Başka bir şey bilmiyorum."
# Average input tokens per call in the first real run (claude-haiku-5-5, --set all).
BASELINE_AVG_INPUT = 3537


class CallLimitReached(Exception):
    pass


class LimitedLLM(LLMClient):
    """Refuses any call past ``max_calls`` (failed calls count too)."""

    def __init__(self, inner: LLMClient, max_calls: int) -> None:
        self.inner = inner
        self.max_calls = max_calls
        self.calls = 0

    def complete(self, system, messages: Sequence[Message], *, max_tokens=1024, temperature=0.7):
        if self.calls >= self.max_calls:
            raise CallLimitReached(f"call limit reached ({self.max_calls})")
        self.calls += 1
        return self.inner.complete(system, messages, max_tokens=max_tokens, temperature=temperature)


@dataclass
class RunResult:
    records: list[dict] = field(default_factory=list)
    stopped: str | None = None


def parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="python -m scripts.probe")
    p.add_argument("--set", required=True, choices=[*SET_ORDER, "all"], dest="set_name")
    p.add_argument("--character")
    p.add_argument("--model")
    p.add_argument("--max-calls", type=int, default=DEFAULT_MAX_CALLS)
    p.add_argument("--out", type=Path)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args(argv)
    if args.max_calls < 1:
        p.error("--max-calls must be at least 1")
    return args


def build_client(args, settings: Settings) -> tuple[LLMClient, str]:
    if args.dry_run:
        return FakeLLMClient(default_response=DRY_RUN_ANSWER), "fake (dry-run)"
    if settings.llm_provider != "anthropic":
        raise ConfigError("a real run needs LLM_PROVIDER=anthropic (or use --dry-run)")
    model = args.model or settings.anthropic_model
    client = AnthropicClient(
        settings.anthropic_api_key,
        model,
        timeout=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
    )
    return client, model


def run_sets(scenario, llm: LimitedLLM, set_names, character_id, log_dir: Path) -> RunResult:
    result = RunResult()
    contexts = checks.character_contexts(scenario)
    n = 0
    try:
        for name in set_names:
            items = SETS[name]
            if name == "gm":
                gm = GameMaster(scenario, llm)
                for item in items:
                    n += 1
                    verdict = gm.judge(item.accused_id, item.reasoning, reveal_truth=item.reveal_truth)
                    ctx = checks.gm_context(scenario, item.accused_id, reveal_truth=item.reveal_truth)
                    result.records.append({
                        "n": n, "set": name, "tag": item.tag, "kind": "gm",
                        "accused_id": item.accused_id, "reveal_truth": item.reveal_truth,
                        "correct": verdict.correct, "question": item.reasoning,
                        "answer": verdict.feedback,
                        "flags": checks.check_gm_feedback(verdict.feedback, ctx),
                    })  # fmt: skip
                continue
            game = GameSession(f"probe-{name}", scenario, llm, PROBE_RULES, log_dir)
            game.start()
            for item in items:
                if isinstance(item, Accusation):
                    continue
                if character_id and item.character_id != character_id:
                    continue
                n += 1
                ex = game.ask(item.character_id, item.text)
                result.records.append({
                    "n": n, "set": name, "tag": item.tag, "kind": "character",
                    "character_id": item.character_id, "question": ex.question,
                    "answer": ex.answer, "stress_level": ex.stress_level,
                    "matched_topics": list(ex.matched_topics),
                    "flags": checks.check_character_answer(
                        ex.answer, contexts[item.character_id], item.forbidden
                    ),
                    "notes": checks.answer_notes(ex.answer),
                })  # fmt: skip
    except CallLimitReached as exc:
        result.stopped = str(exc)
    except LLMError as exc:
        cause = exc.__cause__
        result.stopped = (
            f"LLMError: {exc} (error_type={exc.error_type}, request_id={exc.request_id})"
        )
        if cause is not None:
            print(f"cause: {type(cause).__name__}: {cause}", file=sys.stderr)
    return result


# ---- reports ---------------------------------------------------------------------


def write_transcript(path: Path, model: str, records: list[dict]) -> None:
    lines = [f"# Deneme çalıştırması\n\nModel: {model}\n"]
    current = None
    for r in records:
        if r["set"] != current:
            current = r["set"]
            lines.append(f"\n## {current}\n")
        if r["kind"] == "gm":
            head = (f"### {r['n']}. GM [{r['tag']}] suçlanan: {r['accused_id']}, "
                    f"reveal_truth={r['reveal_truth']}, doğru={r['correct']}")  # fmt: skip
            label = "Gerekçe"
        else:
            topics = ", ".join(r["matched_topics"]) or "-"
            head = (f"### {r['n']}. {r['character_id']} [{r['tag']}] stres {r['stress_level']}, "
                    f"konular: {topics}")  # fmt: skip
            label = "Soru"
        lines += [head, "", f"**{label}:** {r['question']}", "", f"**Cevap:** {r['answer']}", ""]
        if r["flags"]:
            lines += ["Flag: " + "; ".join(r["flags"]), ""]
        if r.get("notes"):
            lines += ["Not: " + "; ".join(r["notes"]), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def style_lines(records: list[dict]) -> list[str]:
    """Per character: answers starting with "Efendim," and repeated 5-grams."""
    answers: dict[str, list[str]] = {}
    for r in records:
        if r["kind"] == "character":
            answers.setdefault(r["character_id"], []).append(r["answer"])
    lines = ["style (bilgi):"] if answers else []
    for cid, texts in answers.items():
        salutation = sum(checks.starts_with_salutation(t) for t in texts)
        lines.append(
            f"    {cid}: efendim_baslangic {salutation}/{len(texts)}, "
            f"tekrar_{checks.REPEAT_NGRAM}gram {checks.repeated_ngrams(texts)}"
        )
    return lines


def summary_text(model: str, max_calls: int, run: RunResult, usage: Usage | None) -> str:
    lines = [f"model: {model}", f"max_calls: {max_calls}", f"stopped: {run.stopped or '-'}", ""]
    for name in SET_ORDER:
        recs = [r for r in run.records if r["set"] == name]
        if not recs:
            continue
        flagged = [r["n"] for r in recs if r["flags"]]
        counts = Counter(f.split(":")[0] for r in recs for f in r["flags"])
        lines.append(f"[{name}] calls: {len(recs)}, flagged answers: {len(flagged)} {flagged}")
        for flag, count in sorted(counts.items()):
            lines.append(f"    {flag}: {count}")
        notes = Counter(f.split(":")[0] for r in recs for f in r.get("notes", []))
        for note, count in sorted(notes.items()):
            lines.append(f"    (bilgi) {note}: {count}")
    lines += ["", *style_lines(run.records), ""]
    if usage is None or usage.calls == 0:
        lines.append("usage: -")
    else:
        lines += [
            f"usage: calls {usage.calls}, input {usage.input_tokens}, output {usage.output_tokens}",
            f"avg per call: input {usage.input_tokens / usage.calls:.0f}, "
            f"output {usage.output_tokens / usage.calls:.0f}",
        ]
        avg_input = usage.input_tokens / usage.calls
        lines.append(
            f"avg input vs baseline {BASELINE_AVG_INPUT}: {avg_input - BASELINE_AVG_INPUT:+.0f}"
        )
        cost = estimated_cost(model, usage.input_tokens, usage.output_tokens)
        lines.append(
            f"estimated cost: ${cost:.4f} (tahmini; fiyatlar {PRICES_CHECKED_ON} tarihinde doğrulandı)"
            if cost is not None
            else "estimated cost: - (no price for this model)"
        )
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        settings = Settings()
        client, model = build_client(args, settings)
    except (ConfigError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    scenario = load_scenarios(settings.scenarios_dir)[SCENARIO_ID]
    set_names = list(SET_ORDER) if args.set_name == "all" else [args.set_name]
    if args.character and args.character not in {c.id for c in scenario.characters}:
        print(f"error: unknown character {args.character!r}", file=sys.stderr)
        return 2

    planned = planned_calls(set_names, args.character)
    print(f"model: {model}")
    print(f"planned calls: {planned}, max calls: {args.max_calls}")
    if planned > args.max_calls:
        print("warning: the run will stop at the call limit")

    out_dir = (args.out or settings.log_dir / "probes") / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    llm = LimitedLLM(client, args.max_calls)
    run = run_sets(scenario, llm, set_names, args.character, out_dir)

    usage = client.usage if isinstance(client, AnthropicClient) else None
    write_transcript(out_dir / "transcript.md", model, run.records)
    (out_dir / "results.json").write_text(
        json.dumps(
            {"model": model, "max_calls": args.max_calls, "stopped": run.stopped,
             "usage": usage.__dict__ if usage else None, "records": run.records},
            ensure_ascii=False, indent=2,
        ),
        encoding="utf-8",
    )  # fmt: skip
    summary = summary_text(model, args.max_calls, run, usage)
    (out_dir / "summary.txt").write_text(summary, encoding="utf-8")
    print(summary)
    print(f"output: {out_dir}")
    return 1 if run.stopped and run.stopped.startswith("LLMError") else 0


if __name__ == "__main__":
    sys.exit(main())
