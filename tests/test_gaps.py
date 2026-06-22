"""Step 3 — gap analyzer + coverage ledger tests. The deterministic brain."""

import pytest

from bbrain.deduction import expand
from bbrain.gaps import assess
from bbrain.graph import CompanyGraph
from bbrain.schema import load_schema


@pytest.fixture
def schema():
    return load_schema("schema.yaml")


def _assess(graph, schema):
    return assess(graph, schema, expand(graph, schema))


def test_empty_graph_has_root_gap(schema):
    g = CompanyGraph()
    a = _assess(g, schema)
    # Only the entity-root gap should exist on an empty graph.
    assert len(a.gaps) == 1
    assert a.gaps[0].kind == "node"
    assert a.gaps[0].target_type == "entity"
    assert a.coverage == 0.0


def test_partial_graph_surfaces_attribute_and_relationship_gaps(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})  # name set, stage missing
    a = _assess(g, schema)
    kinds = {(gp.kind, gp.attribute or gp.rel_type) for gp in a.gaps}
    assert ("attribute", "stage") in kinds
    assert ("relationship", "OFFERS") in kinds
    assert ("relationship", "HAS_REVENUE_SOURCE") in kinds
    assert 0.0 < a.coverage < 1.0


def test_gaps_sorted_by_weight_desc(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    a = _assess(g, schema)
    weights = [gp.weight for gp in a.gaps]
    assert weights == sorted(weights, reverse=True)


def test_fully_satisfied_entity_only_has_no_high_gaps(schema):
    # Build a minimal but complete graph and confirm zero required gaps remain.
    g = CompanyGraph()
    e = g.add_node("entity", {"name": "Acme", "stage": "growth"})
    off = g.add_node("offering", {"name": "Widget", "kind": "product", "price_model": "one-off"})
    rev = g.add_node("revenue_source", {"name": "Sales", "kind": "direct_sales"})
    seg = g.add_node("customer_segment", {"name": "SMBs", "description": "small biz"})
    g.add_edge(e.id, "OFFERS", off.id)
    g.add_edge(e.id, "HAS_REVENUE_SOURCE", rev.id)
    g.add_edge(off.id, "SOLD_TO", seg.id)
    g.add_edge(rev.id, "DERIVED_FROM", off.id)
    a = _assess(g, schema)
    assert a.gaps == []
    assert a.coverage == 1.0
    assert a.filled_weight == a.total_weight


def test_coverage_is_weighted(schema):
    # Filling a heavy attribute should move coverage more than a light one.
    g1 = CompanyGraph()
    e1 = g1.add_node("entity")  # nothing filled
    base = _assess(g1, schema).coverage

    g2 = CompanyGraph()
    g2.add_node("entity", {"name": "Acme"})  # name weight 10
    with_name = _assess(g2, schema).coverage

    g3 = CompanyGraph()
    g3.add_node("entity", {"stage": "growth"})  # stage weight 7
    with_stage = _assess(g3, schema).coverage

    assert with_name > with_stage > base
