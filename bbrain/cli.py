"""Interactive CLI loop (Build brief, Step 6).

Each turn prints the question, then (after the answer) what coverage it unlocked,
the current coverage %, and proceeds to the next question. On termination it
prints a final coverage summary plus any opportunity / upgrade flags raised.

Run modes:
  python -m bbrain.cli --fake-business          # replay the scripted business, no LLM
  python -m bbrain.cli                          # interactive; template phrasing, no LLM parse
  python -m bbrain.cli --provider anthropic --model <id>   # real LLM phrasing + parsing
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .answers import FakeBusinessAnswerSource, LLMAnswerSource
from .engine import Questionnaire, TurnResult
from .llm import AnswerParser, LLMPhraser, TemplatePhraser, client_from_config
from .schema import SchemaError, load_schema

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCHEMA = ROOT / "schema.yaml"


def _print_turn(turn: TurnResult, idx: int) -> None:
    print(f"\nQ{idx}. {turn.question}")
    if turn.answer_text:
        print(f"    > {turn.answer_text}")
    if turn.errors:
        print(f"    ! could not apply answer: {turn.errors}")
    if turn.unlocked:
        print(f"    ✓ unlocked {len(turn.unlocked)} requirement(s)")
    print(f"    coverage: {turn.coverage_before * 100:.0f}% -> {turn.coverage_after * 100:.0f}%")
    for flag in turn.new_opportunity_flags:
        print(f"    ⚑ opportunity flagged: {flag['payload']} ({flag['rule_id']})")
    for flag in turn.new_upgrade_flags:
        print(f"    ⚑ upgrade available: {flag['payload']} ({flag['rule_id']})")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="bbrain", description="Dynamic deductive questionnaire")
    p.add_argument("--schema", default=str(DEFAULT_SCHEMA), help="path to schema.yaml")
    p.add_argument("--fake-business", nargs="?", const="__default__",
                   help="replay a scripted business (optionally a path to a scenario yaml)")
    p.add_argument("--provider", default=None, help="LLM provider: template|ollama|anthropic")
    p.add_argument("--model", default=None, help="LLM model id (provider-specific)")
    p.add_argument("--endpoint", default=None, help="LLM endpoint (e.g. ollama base url)")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        schema = load_schema(args.schema)
    except SchemaError as exc:
        print(f"schema error: {exc}", file=sys.stderr)
        return 2

    # --- choose the LLM client (none == deterministic template phrasing) ---
    try:
        client = client_from_config(args.provider, args.model, args.endpoint)
    except ValueError as exc:
        print(f"llm config error: {exc}", file=sys.stderr)
        return 2

    phraser = LLMPhraser(client) if client is not None else TemplatePhraser()
    engine = Questionnaire(schema, phraser)

    # --- choose the answer source ---
    if args.fake_business:
        path = None if args.fake_business == "__default__" else args.fake_business
        source = FakeBusinessAnswerSource.from_file(path)
        print(f"Replaying scripted business from "
              f"{path or 'scenarios/fake_business.yaml'} (no LLM)...")
    else:
        if client is None:
            print("Interactive mode without an LLM can't parse free text. "
                  "Re-run with --provider anthropic|ollama, or use --fake-business.",
                  file=sys.stderr)
            return 2
        parser = AnswerParser(client, schema)
        source = LLMAnswerSource(parser)
        print("Interactive questionnaire. Answer in plain language; Ctrl-C to stop.\n")

    # --- run the loop ---
    idx = 0

    def on_turn(turn: TurnResult) -> None:
        nonlocal idx
        idx += 1
        _print_turn(turn, idx)

    try:
        summary = engine.run(source, on_turn=on_turn)
    except KeyboardInterrupt:
        print("\n(stopped)")
        summary = None

    print("\n" + "=" * 60)
    final = engine.assess_now()
    print(f"Coverage: {final.coverage_pct:.0f}% of required value weight "
          f"({final.filled_weight}/{final.total_weight})")
    print(f"Questions asked: {engine.questions_asked}")
    if summary is not None:
        print(f"Stopped because: {summary.stopped_reason}")
    if final.gaps:
        print(f"Remaining low-value gaps below threshold: {len(final.gaps)}")

    if engine.graph.opportunity_flags:
        print("\nOpportunity flags (for the opportunity engine):")
        for f in engine.graph.opportunity_flags:
            print(f"  - {f['payload']}  [{f['rule_id']}] {f['rationale']}")
    if engine.graph.upgrade_flags:
        print("\nUpgrade flags (manual -> live sync):")
        for f in engine.graph.upgrade_flags:
            print(f"  - {f['payload']}  [{f['rule_id']}] {f['rationale']}")

    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
