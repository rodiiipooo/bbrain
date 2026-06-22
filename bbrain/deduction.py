"""Deduction expander (Build brief, Step 4).

When the graph changes, re-evaluate every deduction rule. A fired rule either:

* adds a *new required gap* (``require_relationship`` / ``require_node`` /
  ``require_attribute``) — surfaced as an :class:`InducedRequirement` that the
  gap analyzer treats exactly like a schema requirement; or
* writes a *flag* (``flag_opportunity`` / ``flag_upgrade``) onto the graph for a
  later engine to consume, instead of asking a question.

The function is **deterministic and idempotent**: it is a pure function of the
graph for induced requirements, and flags are de-duplicated by signature so
re-running never double-writes. This is what makes "answer X spawns gap Y"
testable.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .graph import CompanyGraph
from .schema import Schema


@dataclass(frozen=True)
class InducedRequirement:
    """A requirement added by a fired deduction rule (not present in the base schema)."""

    kind: str               # 'relationship' | 'node' | 'attribute'
    rule_id: str
    weight: int
    # relationship
    from_type: str | None = None
    rel_type: str | None = None
    target_type: str | None = None
    min: int = 1
    # node
    node_type: str | None = None
    with_attribute: tuple[tuple[str, Any], ...] | None = None
    hint: str | None = None
    # attribute
    attr_name: str | None = None


# ---------------------------------------------------------------------------
# Trigger evaluation
# ---------------------------------------------------------------------------
def _node_mentions(node, terms: list[str]) -> bool:
    """True if every term appears (case-insensitive) in any string attribute of the node."""
    haystack = " ".join(
        str(v).lower() for v in node.attributes.values() if isinstance(v, (str, int, float))
    )
    return all(str(t).lower() in haystack for t in terms)


def _trigger_matches(graph: CompanyGraph, trigger: dict[str, Any]) -> bool:
    node_type = trigger["node"]
    attribute = trigger.get("attribute")
    equals = trigger.get("equals")
    mentions = trigger.get("and_mentions")

    for node in graph.nodes_of_type(node_type):
        if attribute is not None and node.attributes.get(attribute) != equals:
            continue
        if mentions and not _node_mentions(node, list(mentions)):
            continue
        return True
    return False


# ---------------------------------------------------------------------------
# Effect application
# ---------------------------------------------------------------------------
def _flag_signature(kind: str, rule_id: str, payload: dict[str, Any]) -> tuple:
    return (kind, rule_id, tuple(sorted(payload.items())))


def expand(graph: CompanyGraph, schema: Schema) -> list[InducedRequirement]:
    """Evaluate all deduction rules against the graph.

    Returns the list of induced requirements. Flags are written onto the graph
    (idempotently). Safe to call repeatedly every loop iteration.
    """
    induced: list[InducedRequirement] = []

    existing_opps = {
        _flag_signature("opportunity", f["rule_id"], f["payload"]) for f in graph.opportunity_flags
    }
    existing_upgrades = {
        _flag_signature("upgrade", f["rule_id"], f["payload"]) for f in graph.upgrade_flags
    }

    for rule in schema.deduction_rules:
        if not _trigger_matches(graph, rule.trigger):
            continue
        (kind, body), = rule.effect.items()

        if kind == "require_relationship":
            induced.append(
                InducedRequirement(
                    kind="relationship",
                    rule_id=rule.id,
                    weight=int(body.get("weight", 1)),
                    from_type=body["from"],
                    rel_type=body["type"],
                    target_type=body["target"],
                    min=int(body.get("min", 1)),
                )
            )
        elif kind == "require_node":
            with_attr = body.get("with_attribute")
            induced.append(
                InducedRequirement(
                    kind="node",
                    rule_id=rule.id,
                    weight=int(body.get("weight", 1)),
                    node_type=body["type"],
                    min=int(body.get("min", 1)),
                    with_attribute=tuple(sorted(with_attr.items())) if with_attr else None,
                    hint=body.get("hint"),
                )
            )
        elif kind == "require_attribute":
            induced.append(
                InducedRequirement(
                    kind="attribute",
                    rule_id=rule.id,
                    weight=int(body.get("weight", 1)),
                    node_type=body["node"],
                    attr_name=body["name"],
                )
            )
        elif kind == "flag_opportunity":
            payload = dict(body)
            sig = _flag_signature("opportunity", rule.id, payload)
            if sig not in existing_opps:
                graph.opportunity_flags.append(
                    {"rule_id": rule.id, "rationale": rule.rationale, "payload": payload}
                )
                existing_opps.add(sig)
        elif kind == "flag_upgrade":
            payload = dict(body)
            sig = _flag_signature("upgrade", rule.id, payload)
            if sig not in existing_upgrades:
                graph.upgrade_flags.append(
                    {"rule_id": rule.id, "rationale": rule.rationale, "payload": payload}
                )
                existing_upgrades.add(sig)

    return induced
