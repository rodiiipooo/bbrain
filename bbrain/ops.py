"""Structured graph operations and their validation/application.

``parse_answer`` (the LLM step) must emit a list of *ops* — validated JSON, never
prose. This module is the deterministic half of that contract: it validates ops
against the schema and applies them to the graph with provenance defaults. The
LLM parser re-prompts when :func:`apply_ops` reports errors; scripted answers go
through the exact same path, so a fake user can never write something the real
parser couldn't.

Op formats::

    {"op": "add_node", "type": "offering", "ref": "o1", "attributes": {...}}
    {"op": "set_attribute", "node": "<id|ref|type>", "name": "stage", "value": "growth"}
    {"op": "add_edge", "source": "<id|ref|type>", "type": "OFFERS", "target": "<id|ref|type>"}

``ref`` is a batch-local alias for a node created earlier in the same op list.
A node reference may be a real id, a ref, or a node *type* when exactly one node
of that type exists (convenience for the singleton ``entity``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .graph import CompanyGraph, Provenance
from .schema import Attribute, Schema


@dataclass
class ApplyResult:
    created_node_ids: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def _coerce_attr_value(attr: Attribute, value: Any) -> tuple[Any, str | None]:
    """Validate/coerce a value against an attribute spec. Returns (value, error)."""
    if value is None:
        return None, f"attribute '{attr.name}' got null"
    if attr.type == "enum":
        if value not in attr.options:
            return value, f"attribute '{attr.name}'={value!r} not in {list(attr.options)}"
        return value, None
    if attr.type == "boolean":
        if isinstance(value, bool):
            return value, None
        if isinstance(value, str) and value.lower() in ("true", "false", "yes", "no"):
            return value.lower() in ("true", "yes"), None
        return value, f"attribute '{attr.name}' expects boolean, got {value!r}"
    if attr.type == "number":
        if isinstance(value, bool):
            return value, f"attribute '{attr.name}' expects number, got boolean"
        if isinstance(value, (int, float)):
            return value, None
        try:
            return float(value), None
        except (TypeError, ValueError):
            return value, f"attribute '{attr.name}' expects number, got {value!r}"
    # string / ref
    return str(value), None


def _resolve_ref(
    token: Any,
    graph: CompanyGraph,
    refs: dict[str, str],
) -> tuple[str | None, str | None]:
    """Resolve a node token (ref / id / unique-type) to a node id."""
    if not isinstance(token, str) or not token:
        return None, f"invalid node reference: {token!r}"
    if token in refs:
        return refs[token], None
    if graph.has_node(token):
        return token, None
    # node type with exactly one instance
    matches = graph.nodes_of_type(token)
    if len(matches) == 1:
        return matches[0].id, None
    if len(matches) > 1:
        return None, f"ambiguous node reference {token!r}: {len(matches)} nodes of that type"
    return None, f"unknown node reference: {token!r}"


def apply_ops(
    graph: CompanyGraph,
    schema: Schema,
    ops: list[dict[str, Any]],
    provenance: Provenance | None = None,
) -> ApplyResult:
    """Validate and apply a batch of ops. All-or-nothing on validation.

    Validation runs first against a dry model; only if every op is valid are the
    mutations committed. This keeps the graph consistent when an LLM emits a
    partially-bad batch.
    """
    result = ApplyResult()
    if not isinstance(ops, list):
        result.errors.append("ops must be a list")
        return result

    prov = provenance or Provenance.from_defaults(schema.provenance_defaults)

    # --- validation pass (no mutation) ---
    pending_refs: set[str] = set()  # refs that WILL exist after add_node ops
    planned: list[dict[str, Any]] = []
    for i, op in enumerate(ops):
        err = _validate_op(op, i, schema, graph, pending_refs)
        if err:
            result.errors.append(err)
        else:
            planned.append(op)
            if op.get("op") == "add_node" and op.get("ref"):
                pending_refs.add(str(op["ref"]))

    if result.errors:
        return result  # do not mutate on any validation error

    # --- mutation pass ---
    refs: dict[str, str] = {}
    for op in planned:
        kind = op["op"]
        if kind == "add_node":
            node = graph.add_node(op["type"], provenance=prov)
            result.created_node_ids.append(node.id)
            if op.get("ref"):
                refs[str(op["ref"])] = node.id
            for name, value in (op.get("attributes") or {}).items():
                attr = schema.node_types[op["type"]].attributes.get(name)
                coerced, _ = _coerce_attr_value(attr, value) if attr else (value, None)
                graph.set_attribute(node.id, name, coerced, provenance=prov)
        elif kind == "set_attribute":
            node_id, _ = _resolve_ref(op["node"], graph, refs)
            node = graph.get_node(node_id)
            attr = schema.node_types[node.type].attributes.get(op["name"])
            coerced, _ = _coerce_attr_value(attr, op["value"]) if attr else (op["value"], None)
            graph.set_attribute(node_id, op["name"], coerced, provenance=prov)
        elif kind == "add_edge":
            source_id, _ = _resolve_ref(op["source"], graph, refs)
            target_id, _ = _resolve_ref(op["target"], graph, refs)
            graph.add_edge(source_id, op["type"], target_id, provenance=prov)

    return result


def _validate_op(
    op: Any,
    index: int,
    schema: Schema,
    graph: CompanyGraph,
    pending_refs: set[str],
) -> str | None:
    where = f"op[{index}]"
    if not isinstance(op, dict) or "op" not in op:
        return f"{where}: not a valid op mapping: {op!r}"
    kind = op["op"]

    if kind == "add_node":
        ntype = op.get("type")
        if ntype not in schema.node_types:
            return f"{where}: add_node unknown type {ntype!r}"
        attrs = op.get("attributes") or {}
        if not isinstance(attrs, dict):
            return f"{where}: add_node attributes must be a mapping"
        nt = schema.node_types[ntype]
        for name, value in attrs.items():
            attr = nt.attributes.get(name)
            if attr is None:
                return f"{where}: {ntype} has no attribute {name!r}"
            _, err = _coerce_attr_value(attr, value)
            if err:
                return f"{where}: {err}"
        return None

    if kind == "set_attribute":
        node_id, err = _resolve_node_for_validation(op.get("node"), graph, pending_refs)
        if err:
            return f"{where}: set_attribute {err}"
        name = op.get("name")
        value = op.get("value")
        if node_id is not None:  # known node -> validate attribute against its type
            node = graph.get_node(node_id)
            nt = schema.node_types.get(node.type)
            attr = nt.attributes.get(name) if nt else None
            if attr is None:
                return f"{where}: node {node.type} has no attribute {name!r}"
            _, verr = _coerce_attr_value(attr, value)
            if verr:
                return f"{where}: {verr}"
        elif not name:
            return f"{where}: set_attribute missing name"
        return None

    if kind == "add_edge":
        if not op.get("type"):
            return f"{where}: add_edge missing type"
        _, e1 = _resolve_node_for_validation(op.get("source"), graph, pending_refs)
        if e1:
            return f"{where}: add_edge source {e1}"
        _, e2 = _resolve_node_for_validation(op.get("target"), graph, pending_refs)
        if e2:
            return f"{where}: add_edge target {e2}"
        return None

    return f"{where}: unknown op kind {kind!r}"


def _resolve_node_for_validation(
    token: Any,
    graph: CompanyGraph,
    pending_refs: set[str],
) -> tuple[str | None, str | None]:
    """Like _resolve_ref but also accepts refs that will be created this batch.

    Returns (node_id_or_None, error). A None id with no error means "valid, but a
    pending ref" — value can't be validated against a concrete node type yet.
    """
    if not isinstance(token, str) or not token:
        return None, f"invalid reference: {token!r}"
    if token in pending_refs:
        return None, None
    if graph.has_node(token):
        return token, None
    matches = graph.nodes_of_type(token)
    if len(matches) == 1:
        return matches[0].id, None
    if len(matches) > 1:
        return None, f"ambiguous reference {token!r}"
    return None, f"unknown reference {token!r}"
