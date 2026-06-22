"""The loop (Build brief, Step 6 core).

Deterministic control flow:

    pick top gap -> phrase question -> get answer -> parse to ops
        -> apply with provenance -> run deduction expander -> recompute -> repeat

until no gap exceeds ``stop_below_weight`` or ``max_questions`` is hit. The LLM
touches only "phrase question" and "parse answer"; the loop itself — selection,
application, termination — is fully deterministic, which is what makes the
questionnaire provably converge, never repeat a gap, and always terminate.

The engine is answer-source agnostic (real user via an LLM parser, or a scripted
fake user), so the same loop powers the CLI and the convergence tests.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from .deduction import expand
from .gaps import Assessment, Gap, assess
from .graph import CompanyGraph, Provenance
from .ops import apply_ops
from .llm import QuestionPhraser
from .schema import Schema


class AnswerSource(ABC):
    """Produces graph ops for a posed question. The only thing that differs between
    a real interactive session and a scripted test run."""

    @abstractmethod
    def answer(self, gap: Gap, question: str, graph: CompanyGraph, schema: Schema) -> "Answer":
        ...


@dataclass
class Answer:
    ops: list[dict[str, Any]]
    text: str = ""          # the raw user text, when there was any


@dataclass
class TurnResult:
    gap: Gap
    question: str
    answer_text: str
    ops: list[dict[str, Any]]
    errors: list[str]
    coverage_before: float
    coverage_after: float
    unlocked: list[str]                       # requirement keys newly satisfied
    new_opportunity_flags: list[dict[str, Any]]
    new_upgrade_flags: list[dict[str, Any]]


@dataclass
class RunSummary:
    turns: list[TurnResult]
    final_assessment: Assessment
    stopped_reason: str
    questions_asked: int

    @property
    def coverage_pct(self) -> float:
        return self.final_assessment.coverage_pct


class Questionnaire:
    def __init__(
        self,
        schema: Schema,
        phraser: QuestionPhraser,
        graph: CompanyGraph | None = None,
    ) -> None:
        self.schema = schema
        self.phraser = phraser
        self.graph = graph or CompanyGraph()
        self.asked_keys: set[tuple] = set()
        self.questions_asked = 0

    # -- assessment ---------------------------------------------------------
    def assess_now(self) -> Assessment:
        induced = expand(self.graph, self.schema)   # also writes flags (idempotent)
        return assess(self.graph, self.schema, induced)

    def next_gap(self) -> Gap | None:
        """Highest-weight gap above the stop threshold that we haven't asked yet."""
        if self.questions_asked >= self.schema.coverage.max_questions:
            return None
        assessment = self.assess_now()
        for gap in assessment.gaps:
            if gap.key in self.asked_keys:
                continue
            if gap.weight <= self.schema.coverage.stop_below_weight:
                return None  # gaps are sorted desc; nothing below this qualifies
            return gap
        return None

    # -- one turn -----------------------------------------------------------
    def step(self, source: AnswerSource) -> TurnResult | None:
        gap = self.next_gap()
        if gap is None:
            return None

        before = self.assess_now()
        before_keys = {g.key for g in before.gaps}
        opp_before = len(self.graph.opportunity_flags)
        upg_before = len(self.graph.upgrade_flags)

        question = self.phraser.phrase(gap, self.graph)
        self.asked_keys.add(gap.key)
        self.questions_asked += 1

        answer = source.answer(gap, question, self.graph, self.schema)
        prov = Provenance.from_defaults(self.schema.provenance_defaults)
        result = apply_ops(self.graph, self.schema, answer.ops, provenance=prov)

        after = self.assess_now()
        after_keys = {g.key for g in after.gaps}
        unlocked = [str(k) for k in (before_keys - after_keys)]

        return TurnResult(
            gap=gap,
            question=question,
            answer_text=answer.text,
            ops=answer.ops,
            errors=result.errors,
            coverage_before=before.coverage,
            coverage_after=after.coverage,
            unlocked=unlocked,
            new_opportunity_flags=self.graph.opportunity_flags[opp_before:],
            new_upgrade_flags=self.graph.upgrade_flags[upg_before:],
        )

    # -- full run -----------------------------------------------------------
    def run(self, source: AnswerSource, on_turn: Callable[[TurnResult], None] | None = None) -> RunSummary:
        turns: list[TurnResult] = []
        while True:
            turn = self.step(source)
            if turn is None:
                break
            turns.append(turn)
            if on_turn is not None:
                on_turn(turn)

        final = self.assess_now()
        if self.questions_asked >= self.schema.coverage.max_questions and final.gaps:
            reason = f"hit max_questions ({self.schema.coverage.max_questions})"
        else:
            reason = f"no gap exceeds stop_below_weight ({self.schema.coverage.stop_below_weight})"
        return RunSummary(
            turns=turns,
            final_assessment=final,
            stopped_reason=reason,
            questions_asked=self.questions_asked,
        )
