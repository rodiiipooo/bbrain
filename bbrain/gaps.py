"""Gap analyzer + coverage ledger (Build brief, Step 3).

The deterministic brain. Given the graph, the schema, and any induced
requirements from fired deduction rules, it produces:

* a ranked list of :class:`Gap` (highest value weight first), and
* a weighted coverage % = filled-required-weight / total-required-weight.

It contains no business knowledge — every requirement comes from the schema or
from a deduction rule. This is the part that must be correct, so it is built as
a single pass over an explicit list of *requirement items*: gaps are the
unsatisfied items, coverage is satisfied-weight over total-weight. The two can
never disagree because they read the same list.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .deduction import InducedRequirement
from .graph import CompanyGraph
from .schema import Attribute, Schema


@dataclass(frozen=True)
class Gap:
    """A single missing, required thing in the graph."""

    kind: str                       # 'attribute' | 'relationship' | 'node'
    weight: int
    reason: str
    key: tuple                      # stable identity for no-repeat + coverage
    source: str = "schema"          # 'schema' or a deduction rule id
    # targeting / context for the question generator
    node_type: str | None = None
    node_id: str | None = None
    attribute: str | None = None
    attr_spec: Attribute | None = None
    rel_type: str | None = None
    target_type: str | None = None
    min: int = 1
    hint: str | None = None
    with_attribute: dict[str, Any] | None = None


@dataclass
class _Item:
    """A required item — satisfied or not — used for both gaps and coverage."""

    key: tuple
    weight: int
    satisfied: bool
    gap: Gap | None  # populated only when not satisfied


@dataclass(frozen=True)
class Assessment:
    gaps: list[Gap]
    total_weight: int
    filled_weight: int

    @property
    def coverage(self) -> float:
        if self.total_weight == 0:
            return 1.0
        return self.filled_weight / self.total_weight

    @property
    def coverage_pct(self) -> float:
        return round(self.coverage * 100, 1)


def _attr_present(value: Any) -> bool:
    return value is not None and value != ""


def _node_matches_attrs(node, attrs: dict[str, Any]) -> bool:
    return all(node.attributes.get(k) == v for k, v in attrs.items())


def assess(
    graph: CompanyGraph,
    schema: Schema,
    induced: list[InducedRequirement] | None = None,
) -> Assessment:
    """Single source of truth for both gaps and coverage."""
    induced = induced or []
    items: list[_Item] = []

    # -- 1. Root node existence ------------------------------------------------
    for root in schema.coverage.roots:
        count = len(graph.nodes_of_type(root.type))
        satisfied = count >= root.min
        key = ("root", root.type)
        gap = None
        if not satisfied:
            gap = Gap(
                kind="node",
                weight=root.weight,
                reason=f"No {root.type} exists yet; every business needs at least one.",
                key=key,
                node_type=root.type,
                target_type=root.type,
                min=root.min,
            )
        items.append(_Item(key, root.weight, satisfied, gap))

    # -- 2. Per-node schema requirements --------------------------------------
    for node in graph.nodes():
        nt = schema.node_types.get(node.type)
        if nt is None:
            continue
        # required attributes
        for attr in nt.required_attributes():
            present = _attr_present(node.attributes.get(attr.name))
            key = ("attribute", node.id, attr.name)
            gap = None
            if not present:
                gap = Gap(
                    kind="attribute",
                    weight=attr.weight,
                    reason=f"{node.type} is missing required attribute '{attr.name}'.",
                    key=key,
                    node_type=node.type,
                    node_id=node.id,
                    attribute=attr.name,
                    attr_spec=attr,
                )
            items.append(_Item(key, attr.weight, present, gap))
        # required relationships
        for rel in nt.relationships:
            if rel.min < 1:
                continue
            count = graph.count_edges(node.id, rel.type, rel.target)
            satisfied = count >= rel.min
            key = ("relationship", node.id, rel.type, rel.target)
            gap = None
            if not satisfied:
                gap = Gap(
                    kind="relationship",
                    weight=rel.weight,
                    reason=f"{node.type} needs at least {rel.min} {rel.type} -> {rel.target}.",
                    key=key,
                    node_type=node.type,
                    node_id=node.id,
                    rel_type=rel.type,
                    target_type=rel.target,
                    min=rel.min,
                )
            items.append(_Item(key, rel.weight, satisfied, gap))

    # -- 3. Induced requirements (from fired deduction rules) -----------------
    for req in induced:
        items.extend(_induced_items(graph, req))

    # De-duplicate by key (an induced requirement can mirror a schema one, or
    # two rules can induce the same thing). Keep the highest weight; a key is
    # satisfied if any contributor says so.
    merged: dict[tuple, _Item] = {}
    for item in items:
        existing = merged.get(item.key)
        if existing is None:
            merged[item.key] = item
            continue
        existing.satisfied = existing.satisfied or item.satisfied
        if item.weight > existing.weight:
            existing.weight = item.weight
            if item.gap is not None:
                existing.gap = item.gap
        if existing.satisfied:
            existing.gap = None

    total_weight = sum(i.weight for i in merged.values())
    filled_weight = sum(i.weight for i in merged.values() if i.satisfied)
    gaps = [i.gap for i in merged.values() if not i.satisfied and i.gap is not None]
    # Highest weight first; tie-break on key for deterministic ordering.
    gaps.sort(key=lambda g: (-g.weight, str(g.key)))

    return Assessment(gaps=gaps, total_weight=total_weight, filled_weight=filled_weight)


def _induced_items(graph: CompanyGraph, req: InducedRequirement) -> list[_Item]:
    items: list[_Item] = []
    if req.kind == "relationship":
        for node in graph.nodes_of_type(req.from_type):
            count = graph.count_edges(node.id, req.rel_type, req.target_type)
            satisfied = count >= req.min
            key = ("relationship", node.id, req.rel_type, req.target_type)
            gap = None
            if not satisfied:
                gap = Gap(
                    kind="relationship",
                    weight=req.weight,
                    reason=f"Deduction '{req.rule_id}': {req.from_type} should have "
                    f"{req.min} {req.rel_type} -> {req.target_type}.",
                    key=key,
                    source=req.rule_id,
                    node_type=req.from_type,
                    node_id=node.id,
                    rel_type=req.rel_type,
                    target_type=req.target_type,
                    min=req.min,
                )
            items.append(_Item(key, req.weight, satisfied, gap))

    elif req.kind == "node":
        want_attrs = dict(req.with_attribute) if req.with_attribute else {}
        matching = [
            n for n in graph.nodes_of_type(req.node_type)
            if _node_matches_attrs(n, want_attrs)
        ]
        satisfied = len(matching) >= req.min
        key = ("node", req.node_type, req.with_attribute or ())
        gap = None
        if not satisfied:
            reason = f"Deduction '{req.rule_id}': need {req.min} {req.node_type}"
            if want_attrs:
                reason += f" with {want_attrs}"
            gap = Gap(
                kind="node",
                weight=req.weight,
                reason=reason + ".",
                key=key,
                source=req.rule_id,
                node_type=req.node_type,
                target_type=req.node_type,
                min=req.min,
                hint=req.hint,
                with_attribute=want_attrs or None,
            )
        items.append(_Item(key, req.weight, satisfied, gap))

    elif req.kind == "attribute":
        for node in graph.nodes_of_type(req.node_type):
            present = _attr_present(node.attributes.get(req.attr_name))
            key = ("attribute", node.id, req.attr_name)
            gap = None
            if not present:
                gap = Gap(
                    kind="attribute",
                    weight=req.weight,
                    reason=f"Deduction '{req.rule_id}': {req.node_type} needs '{req.attr_name}'.",
                    key=key,
                    source=req.rule_id,
                    node_type=req.node_type,
                    node_id=node.id,
                    attribute=req.attr_name,
                )
            items.append(_Item(key, req.weight, present, gap))

    return items
