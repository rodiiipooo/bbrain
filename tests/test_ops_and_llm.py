"""Step 5 — ops application + LLM wrappers (LLM mocked)."""

import json

import pytest

from bbrain.gaps import Gap, assess
from bbrain.deduction import expand
from bbrain.graph import CompanyGraph
from bbrain.llm import AnswerParser, LLMPhraser, TemplatePhraser, extract_json_array
from bbrain.ops import apply_ops
from bbrain.schema import load_schema


@pytest.fixture
def schema():
    return load_schema("schema.yaml")


# ----------------------------- ops ----------------------------------------
def test_apply_ops_creates_nodes_edges_with_provenance(schema):
    g = CompanyGraph()
    ops = [
        {"op": "add_node", "type": "entity", "ref": "e", "attributes": {"name": "Acme"}},
        {"op": "add_node", "type": "offering", "ref": "o",
         "attributes": {"name": "Widget", "kind": "product", "price_model": "one-off"}},
        {"op": "add_edge", "source": "e", "type": "OFFERS", "target": "o"},
    ]
    res = apply_ops(g, schema, ops)
    assert res.ok, res.errors
    ent = g.nodes_of_type("entity")[0]
    assert ent.provenance.source == "manual_questionnaire"
    assert ent.provenance.freshness == "snapshot"
    assert g.count_edges(ent.id, "OFFERS", "offering") == 1


def test_apply_ops_rejects_unknown_type(schema):
    g = CompanyGraph()
    res = apply_ops(g, schema, [{"op": "add_node", "type": "ghost"}])
    assert not res.ok
    assert g.nodes() == []  # no mutation on validation failure


def test_apply_ops_rejects_bad_enum(schema):
    g = CompanyGraph()
    res = apply_ops(g, schema, [
        {"op": "add_node", "type": "offering",
         "attributes": {"name": "X", "kind": "not_a_kind", "price_model": "y"}}
    ])
    assert not res.ok
    assert any("kind" in e for e in res.errors)


def test_apply_ops_resolves_singleton_type_reference(schema):
    g = CompanyGraph()
    apply_ops(g, schema, [{"op": "add_node", "type": "entity", "attributes": {"name": "Acme"}}])
    # reference the entity by its type since exactly one exists
    res = apply_ops(g, schema, [{"op": "set_attribute", "node": "entity", "name": "stage", "value": "growth"}])
    assert res.ok, res.errors
    assert g.nodes_of_type("entity")[0].attributes["stage"] == "growth"


def test_apply_ops_all_or_nothing(schema):
    g = CompanyGraph()
    ops = [
        {"op": "add_node", "type": "entity", "attributes": {"name": "Acme"}},
        {"op": "add_node", "type": "ghost"},  # invalid -> whole batch rejected
    ]
    res = apply_ops(g, schema, ops)
    assert not res.ok
    assert g.nodes() == []


# ----------------------------- phrasing -----------------------------------
def test_template_phraser_enum_lists_options(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    a = assess(g, schema, expand(g, schema))
    stage_gap = next(gp for gp in a.gaps if gp.attribute == "stage")
    q = TemplatePhraser().phrase(stage_gap, g)
    assert "stage" in q.lower()
    assert "growth" in q  # enum option surfaced


class _FakeClient:
    def __init__(self, response):
        self.response = response
        self.prompts = []

    def complete(self, prompt, *, system=None):
        self.prompts.append(prompt)
        return self.response


def test_llm_phraser_uses_client(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    a = assess(g, schema, expand(g, schema))
    gap = a.gaps[0]
    client = _FakeClient("What is your company stage?")
    q = LLMPhraser(client).phrase(gap, g)
    assert q == "What is your company stage?"
    assert client.prompts  # the wrapper actually called the LLM


def test_llm_phraser_falls_back_on_error(schema):
    class Boom:
        def complete(self, prompt, *, system=None):
            raise RuntimeError("endpoint down")

    g = CompanyGraph()
    a = assess(g, schema, expand(g, schema))
    gap = a.gaps[0]
    q = LLMPhraser(Boom()).phrase(gap, g)  # should not raise
    assert isinstance(q, str) and q


# ----------------------------- parsing ------------------------------------
def test_extract_json_array_tolerates_fences():
    text = "```json\n[{\"op\": \"add_node\", \"type\": \"entity\"}]\n```"
    ops = extract_json_array(text)
    assert ops[0]["type"] == "entity"


def test_extract_json_array_tolerates_preamble():
    text = 'Sure! Here you go: [{"op":"add_node","type":"entity"}] hope that helps'
    ops = extract_json_array(text)
    assert ops == [{"op": "add_node", "type": "entity"}]


def test_answer_parser_returns_valid_ops(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    gap = Gap(kind="attribute", weight=7, reason="", key=("attribute", "entity:1", "stage"))
    good = json.dumps([{"op": "set_attribute", "node": "entity", "name": "stage", "value": "growth"}])
    parser = AnswerParser(_FakeClient(good), schema)
    ops = parser.parse("q?", gap, "we're growing fast", g,
                       validate=lambda ops: apply_ops(_copy(g), schema, ops).errors)
    assert ops[0]["value"] == "growth"


def test_answer_parser_reprompts_then_succeeds(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    gap = Gap(kind="attribute", weight=7, reason="", key=("attribute", "entity:1", "stage"))

    class TwoTries:
        def __init__(self):
            self.n = 0

        def complete(self, prompt, *, system=None):
            self.n += 1
            if self.n == 1:
                return json.dumps([{"op": "set_attribute", "node": "entity",
                                    "name": "stage", "value": "bogus"}])  # invalid enum
            return json.dumps([{"op": "set_attribute", "node": "entity",
                                "name": "stage", "value": "growth"}])

    client = TwoTries()
    parser = AnswerParser(client, schema, max_retries=2)
    ops = parser.parse("q?", gap, "growing", g,
                       validate=lambda ops: apply_ops(_copy(g), schema, ops).errors)
    assert ops[0]["value"] == "growth"
    assert client.n == 2  # it re-prompted once


def test_answer_parser_gives_up_after_retries(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    gap = Gap(kind="attribute", weight=7, reason="", key=("attribute", "entity:1", "stage"))
    bad = json.dumps([{"op": "set_attribute", "node": "entity", "name": "stage", "value": "nope"}])
    parser = AnswerParser(_FakeClient(bad), schema, max_retries=1)
    with pytest.raises(ValueError):
        parser.parse("q?", gap, "x", g,
                     validate=lambda ops: apply_ops(_copy(g), schema, ops).errors)


def _copy(g):
    from copy import deepcopy
    return deepcopy(g)
