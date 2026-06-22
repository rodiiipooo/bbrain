"""Step 4 — deduction expander tests. Each rule fires only when its trigger holds."""

import pytest

from bbrain.deduction import expand
from bbrain.gaps import assess
from bbrain.graph import CompanyGraph
from bbrain.schema import load_schema


@pytest.fixture
def schema():
    return load_schema("schema.yaml")


def _gap_keys(graph, schema):
    return {g.key for g in assess(graph, schema, expand(graph, schema)).gaps}


def test_payroll_implies_employees(schema):
    g = CompanyGraph()
    e = g.add_node("entity", {"name": "Acme", "stage": "growth"})
    before = _gap_keys(g, schema)
    assert not any(k[0] == "relationship" and "EMPLOYS" in k for k in before)

    g.add_node("system", {"name": "Gusto Payroll", "category": "finance"})
    after = _gap_keys(g, schema)
    assert any(k[0] == "relationship" and k[2] == "EMPLOYS" for k in after)


def test_payroll_rule_needs_the_mention(schema):
    g = CompanyGraph()
    g.add_node("entity", {"name": "Acme"})
    # finance system WITHOUT a payroll mention must NOT trigger EMPLOYS
    g.add_node("system", {"name": "QuickBooks", "category": "finance"})
    keys = _gap_keys(g, schema)
    assert not any(k[0] == "relationship" and k[2] == "EMPLOYS" for k in keys)


def test_marketplace_implies_two_segments(schema):
    g = CompanyGraph()
    e = g.add_node("entity", {"name": "Acme"})
    off = g.add_node("offering", {"name": "Market", "kind": "marketplace", "price_model": "fee"})
    induced = expand(g, schema)
    node_reqs = [r for r in induced if r.kind == "node" and r.node_type == "customer_segment"]
    assert node_reqs and node_reqs[0].min == 2


def test_subscription_implies_retention_goal(schema):
    g = CompanyGraph()
    g.add_node("offering", {"name": "SaaS", "kind": "subscription", "price_model": "mrr"})
    induced = expand(g, schema)
    goal_reqs = [r for r in induced if r.kind == "node" and r.node_type == "goal"]
    assert goal_reqs
    assert goal_reqs[0].with_attribute == (("horizon", "year"),)


def test_crm_implies_sales_process(schema):
    g = CompanyGraph()
    g.add_node("system", {"name": "HubSpot", "category": "crm"})
    induced = expand(g, schema)
    assert any(r.kind == "node" and r.node_type == "process" for r in induced)


def test_revenue_source_implies_offering_link(schema):
    g = CompanyGraph()
    g.add_node("revenue_source", {"name": "Sales", "kind": "direct_sales"})
    induced = expand(g, schema)
    assert any(r.kind == "relationship" and r.rel_type == "DERIVED_FROM" for r in induced)


def test_manual_process_flags_opportunity(schema):
    g = CompanyGraph()
    g.add_node("process", {"name": "Invoicing", "is_manual": True})
    expand(g, schema)
    assert any(f["payload"].get("type") == "PROCESS_EFFICIENCY" for f in g.opportunity_flags)


def test_syncable_system_flags_upgrade(schema):
    g = CompanyGraph()
    g.add_node("system", {"name": "Gusto", "category": "finance", "syncable": True})
    expand(g, schema)
    assert g.upgrade_flags
    assert g.upgrade_flags[0]["payload"]["to"] == "live_sync"


def test_flags_are_idempotent(schema):
    g = CompanyGraph()
    g.add_node("process", {"name": "Invoicing", "is_manual": True})
    expand(g, schema)
    expand(g, schema)
    expand(g, schema)
    assert len(g.opportunity_flags) == 1  # not tripled
