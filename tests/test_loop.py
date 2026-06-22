"""Step 7 — convergence + no-repeat end-to-end tests.

These map 1:1 to the build brief's acceptance criteria. The LLM is replaced by a
deterministic TemplatePhraser + scripted FakeBusinessAnswerSource, so the loop is
fully exercised with no live endpoint.
"""

import pytest

from bbrain.answers import FakeBusinessAnswerSource
from bbrain.engine import Answer, AnswerSource, Questionnaire
from bbrain.gaps import Gap
from bbrain.graph import CompanyGraph
from bbrain.llm import TemplatePhraser
from bbrain.schema import load_schema


@pytest.fixture
def schema():
    return load_schema("schema.yaml")


@pytest.fixture
def run(schema):
    engine = Questionnaire(schema, TemplatePhraser())
    source = FakeBusinessAnswerSource.from_file()
    summary = engine.run(source)
    return engine, summary


def test_terminates(run):
    engine, summary = run
    assert summary.questions_asked < engine.schema.coverage.max_questions
    assert "stop_below_weight" in summary.stopped_reason


def test_fully_populates_graph_from_questions_alone(run):
    # Acceptance: a scripted run reaches ~100% of required weight, no connectors.
    engine, summary = run
    assert summary.coverage_pct == 100.0
    assert summary.final_assessment.gaps == []


def test_never_asks_the_same_gap_twice(run):
    engine, summary = run
    keys = [t.gap.key for t in summary.turns]
    assert len(keys) == len(set(keys)), "a gap was asked more than once"


def test_deduction_spawned_gap_gets_asked(run):
    # Acceptance: mentioning payroll causes the employees/roster question to appear.
    engine, summary = run
    asked_rels = {(t.gap.rel_type, t.gap.target_type) for t in summary.turns if t.gap.kind == "relationship"}
    assert ("EMPLOYS", "person") in asked_rels
    # and the person actually got created
    assert engine.graph.nodes_of_type("person")


def test_manual_nodes_carry_snapshot_provenance(run):
    engine, summary = run
    for node in engine.graph.nodes():
        assert node.provenance.source == "manual_questionnaire"
        assert node.provenance.freshness == "snapshot"


def test_opportunity_and_upgrade_flags_emitted(run):
    engine, summary = run
    assert any(f["payload"].get("type") == "PROCESS_EFFICIENCY" for f in engine.graph.opportunity_flags)
    assert any(f["payload"].get("to") == "live_sync" for f in engine.graph.upgrade_flags)


def test_coverage_is_monotonic_nondecreasing_per_unlock(run):
    # Each answered turn should not reduce coverage (new requirements can appear,
    # but filling a gap never lowers the ratio below where it started that turn).
    engine, summary = run
    for turn in summary.turns:
        if turn.unlocked:
            assert turn.coverage_after >= turn.coverage_before


def test_loop_stops_when_only_low_value_gaps_remain(schema):
    # An answer source that declines everything: the loop must still terminate,
    # asking each gap at most once (no infinite loop on unfilled gaps).
    class Decliner(AnswerSource):
        def answer(self, gap, question, graph, schema):
            return Answer(ops=[], text="(skip)")

    engine = Questionnaire(schema, TemplatePhraser())
    summary = engine.run(Decliner())
    keys = [t.gap.key for t in summary.turns]
    assert len(keys) == len(set(keys))
    assert engine.questions_asked <= schema.coverage.max_questions


def test_resilient_to_partial_seed(schema):
    # Seed the graph with a pre-existing entity; the loop should fill the rest.
    g = CompanyGraph()
    g.add_node("entity", {"name": "Prefilled", "stage": "mature"})
    engine = Questionnaire(schema, TemplatePhraser(), graph=g)
    summary = engine.run(FakeBusinessAnswerSource.from_file())
    assert summary.coverage_pct == 100.0
    # the entity question should never have been asked (already satisfied)
    assert not any(t.gap.target_type == "entity" and t.gap.kind == "node" for t in summary.turns)
