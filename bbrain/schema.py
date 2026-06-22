"""Schema loader + validator (Build brief, Step 1).

The schema is *data, not code*. This module turns ``schema.yaml`` into typed,
validated objects and fails loudly on a malformed spec (e.g. a deduction rule
referencing an unknown node type). The engine reads these objects; it never
hard-codes any of the business knowledge they carry.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class SchemaError(ValueError):
    """Raised when a schema file is malformed or internally inconsistent."""


_VALID_ATTR_TYPES = {"string", "number", "boolean", "enum", "ref"}


@dataclass(frozen=True)
class Attribute:
    name: str
    required: bool
    weight: int
    type: str
    options: tuple[str, ...] = ()      # for type == "enum"
    target: str | None = None          # for type == "ref"


@dataclass(frozen=True)
class Relationship:
    type: str
    target: str          # target node type
    min: int
    weight: int


@dataclass(frozen=True)
class NodeType:
    name: str
    description: str
    attributes: dict[str, Attribute]
    relationships: tuple[Relationship, ...] = ()

    def required_attributes(self) -> list[Attribute]:
        return [a for a in self.attributes.values() if a.required]


@dataclass(frozen=True)
class Root:
    type: str
    min: int
    weight: int


@dataclass(frozen=True)
class DeductionRule:
    id: str
    trigger: dict[str, Any]
    effect: dict[str, Any]
    rationale: str = ""


@dataclass(frozen=True)
class Coverage:
    roots: tuple[Root, ...]
    sufficiency: str
    stop_below_weight: int
    max_questions: int
    report_weighted: bool


@dataclass(frozen=True)
class Schema:
    node_types: dict[str, NodeType]
    deduction_rules: tuple[DeductionRule, ...]
    coverage: Coverage
    provenance_defaults: dict[str, str]

    # -- convenience lookups ------------------------------------------------
    def node_type(self, name: str) -> NodeType:
        try:
            return self.node_types[name]
        except KeyError as exc:  # pragma: no cover - guarded by validation
            raise SchemaError(f"unknown node type: {name!r}") from exc

    def has_node_type(self, name: str) -> bool:
        return name in self.node_types

    def relationship(self, from_type: str, rel_type: str) -> Relationship | None:
        for rel in self.node_types[from_type].relationships:
            if rel.type == rel_type:
                return rel
        return None


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------
def _parse_attribute(name: str, raw: dict[str, Any]) -> Attribute:
    if not isinstance(raw, dict):
        raise SchemaError(f"attribute {name!r} must be a mapping, got {type(raw).__name__}")
    atype = raw.get("type", "string")
    if atype not in _VALID_ATTR_TYPES:
        raise SchemaError(
            f"attribute {name!r} has unknown type {atype!r}; "
            f"valid types: {sorted(_VALID_ATTR_TYPES)}"
        )
    if "weight" not in raw:
        raise SchemaError(f"attribute {name!r} is missing a weight")
    options = tuple(raw.get("options", []) or ())
    if atype == "enum" and not options:
        raise SchemaError(f"enum attribute {name!r} must declare options")
    return Attribute(
        name=name,
        required=bool(raw.get("required", False)),
        weight=int(raw["weight"]),
        type=atype,
        options=options,
        target=raw.get("target"),
    )


def _parse_relationship(node_type: str, raw: dict[str, Any]) -> Relationship:
    for key in ("type", "target", "min", "weight"):
        if key not in raw:
            raise SchemaError(f"relationship on {node_type!r} missing {key!r}: {raw}")
    return Relationship(
        type=str(raw["type"]),
        target=str(raw["target"]),
        min=int(raw["min"]),
        weight=int(raw["weight"]),
    )


def _parse_node_type(name: str, raw: dict[str, Any]) -> NodeType:
    attrs_raw = raw.get("attributes", {}) or {}
    attributes = {a: _parse_attribute(a, spec) for a, spec in attrs_raw.items()}
    rels = tuple(_parse_relationship(name, r) for r in (raw.get("relationships", []) or []))
    return NodeType(
        name=name,
        description=str(raw.get("description", "")),
        attributes=attributes,
        relationships=rels,
    )


def _parse_coverage(raw: dict[str, Any]) -> Coverage:
    roots_raw = raw.get("roots", []) or []
    roots = tuple(
        Root(type=str(r["type"]), min=int(r.get("min", 1)), weight=int(r["weight"]))
        for r in roots_raw
    )
    return Coverage(
        roots=roots,
        sufficiency=str(raw.get("sufficiency", "all_required_present")),
        stop_below_weight=int(raw.get("stop_below_weight", 4)),
        max_questions=int(raw.get("max_questions", 40)),
        report_weighted=bool(raw.get("report_weighted", True)),
    )


def _validate(schema: Schema) -> None:
    """Cross-reference checks. Fail loudly so authoring mistakes never reach the loop."""
    types = set(schema.node_types)

    # Relationship targets and ref-attribute targets must be known node types.
    for nt in schema.node_types.values():
        for rel in nt.relationships:
            if rel.target not in types:
                raise SchemaError(
                    f"node {nt.name!r} relationship {rel.type!r} targets unknown node type {rel.target!r}"
                )
        for attr in nt.attributes.values():
            if attr.type == "ref" and attr.target not in types:
                raise SchemaError(
                    f"node {nt.name!r} attribute {attr.name!r} refs unknown node type {attr.target!r}"
                )

    # Roots must reference known node types.
    for root in schema.coverage.roots:
        if root.type not in types:
            raise SchemaError(f"coverage root references unknown node type {root.type!r}")

    # Deduction rules must reference known node types in triggers and effects.
    seen_ids: set[str] = set()
    for rule in schema.deduction_rules:
        if rule.id in seen_ids:
            raise SchemaError(f"duplicate deduction rule id {rule.id!r}")
        seen_ids.add(rule.id)
        _validate_rule(rule, types)


def _validate_rule(rule: DeductionRule, types: set[str]) -> None:
    trig_node = rule.trigger.get("node")
    if trig_node is None:
        raise SchemaError(f"rule {rule.id!r} trigger missing 'node'")
    if trig_node not in types:
        raise SchemaError(f"rule {rule.id!r} trigger references unknown node type {trig_node!r}")

    effect = rule.effect
    if not isinstance(effect, dict) or len(effect) != 1:
        raise SchemaError(f"rule {rule.id!r} effect must be a single-key mapping")
    (kind, body), = effect.items()
    if kind == "require_relationship":
        for key in ("from", "type", "target"):
            if key not in body:
                raise SchemaError(f"rule {rule.id!r} require_relationship missing {key!r}")
        for t in (body["from"], body["target"]):
            if t not in types:
                raise SchemaError(f"rule {rule.id!r} require_relationship references unknown node type {t!r}")
    elif kind == "require_node":
        if body.get("type") not in types:
            raise SchemaError(f"rule {rule.id!r} require_node references unknown node type {body.get('type')!r}")
    elif kind == "require_attribute":
        if body.get("node") not in types:
            raise SchemaError(f"rule {rule.id!r} require_attribute references unknown node type {body.get('node')!r}")
    elif kind in ("flag_opportunity", "flag_upgrade"):
        pass  # free-form payloads consumed by downstream engines
    else:
        raise SchemaError(f"rule {rule.id!r} has unknown effect kind {kind!r}")


def load_schema(path: str | Path) -> Schema:
    """Load and validate a schema YAML file. Raises :class:`SchemaError` on any problem."""
    path = Path(path)
    if not path.exists():
        raise SchemaError(f"schema file not found: {path}")
    try:
        raw = yaml.safe_load(path.read_text())
    except yaml.YAMLError as exc:
        raise SchemaError(f"could not parse YAML in {path}: {exc}") from exc
    return load_schema_dict(raw)


def load_schema_dict(raw: dict[str, Any]) -> Schema:
    if not isinstance(raw, dict):
        raise SchemaError("schema root must be a mapping")
    nt_raw = raw.get("node_types")
    if not nt_raw:
        raise SchemaError("schema must define at least one node type")

    node_types = {name: _parse_node_type(name, spec) for name, spec in nt_raw.items()}
    rules = tuple(
        DeductionRule(
            id=str(r["id"]),
            trigger=dict(r.get("trigger", {})),
            effect=dict(r.get("effect", {})),
            rationale=str(r.get("rationale", "")),
        )
        for r in (raw.get("deduction_rules", []) or [])
    )
    coverage = _parse_coverage(raw.get("coverage", {}) or {})
    provenance = dict(raw.get("provenance_defaults", {}) or {})

    schema = Schema(
        node_types=node_types,
        deduction_rules=rules,
        coverage=coverage,
        provenance_defaults=provenance,
    )
    _validate(schema)
    return schema
