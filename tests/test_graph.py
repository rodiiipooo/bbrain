"""Step 2 — CompanyGraph data-structure tests."""

import pytest

from bbrain.graph import CompanyGraph, Provenance


def test_add_node_and_query():
    g = CompanyGraph()
    n = g.add_node("entity", {"name": "Acme"})
    assert g.has_node(n.id)
    assert g.get_node(n.id).attributes["name"] == "Acme"
    assert g.nodes_of_type("entity") == [n]
    assert g.nodes_of_type("offering") == []


def test_set_attribute():
    g = CompanyGraph()
    n = g.add_node("entity")
    g.set_attribute(n.id, "stage", "growth")
    assert g.get_node(n.id).attributes["stage"] == "growth"


def test_add_edge_and_counting():
    g = CompanyGraph()
    e = g.add_node("entity")
    o1 = g.add_node("offering")
    o2 = g.add_node("offering")
    g.add_edge(e.id, "OFFERS", o1.id)
    g.add_edge(e.id, "OFFERS", o2.id)
    assert g.count_edges(e.id, "OFFERS", "offering") == 2
    assert g.count_edges(e.id, "OFFERS", "person") == 0
    assert len(g.edges_from(e.id)) == 2


def test_edge_requires_existing_nodes():
    g = CompanyGraph()
    e = g.add_node("entity")
    with pytest.raises(KeyError):
        g.add_edge(e.id, "OFFERS", "missing")


def test_duplicate_node_id_rejected():
    g = CompanyGraph()
    g.add_node("entity", node_id="entity:fixed")
    with pytest.raises(ValueError):
        g.add_node("entity", node_id="entity:fixed")


def test_provenance_defaults():
    prov = Provenance.from_defaults({"source": "manual_questionnaire", "freshness": "snapshot"})
    assert prov.source == "manual_questionnaire"
    assert prov.freshness == "snapshot"
    assert prov.captured_at  # timestamp populated


def test_snapshot_shape():
    g = CompanyGraph()
    e = g.add_node("entity", {"name": "Acme"})
    snap = g.snapshot()
    assert snap["nodes"][0]["attributes"]["name"] == "Acme"
    assert "edges" in snap and "opportunity_flags" in snap
