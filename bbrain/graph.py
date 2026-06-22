"""Company Graph — the in-memory graph state object (Build brief, Step 2).

Pure data structure: typed nodes (with attributes + provenance) and typed edges.
No business logic lives here — the gap analyzer and deduction expander reason
*over* this object, they are not part of it.

Kept behind this small interface on purpose: swapping the in-memory store for
Postgres later changes only this file, not the analyzer / deduction / loop.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Iterable


@dataclass(frozen=True)
class Provenance:
    """Where a node/attribute came from, so advice can weight it later."""

    source: str = "manual_questionnaire"
    freshness: str = "snapshot"          # "snapshot" (manual) vs. "live" (synced)
    confidence: str = "stated"           # "stated" vs. "inferred"
    captured_at: str = ""

    @classmethod
    def from_defaults(cls, defaults: dict[str, str]) -> "Provenance":
        return cls(
            source=defaults.get("source", "manual_questionnaire"),
            freshness=defaults.get("freshness", "snapshot"),
            confidence=defaults.get("confidence", "stated"),
            captured_at=_now(),
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class Node:
    id: str
    type: str
    attributes: dict[str, Any] = field(default_factory=dict)
    provenance: Provenance = field(default_factory=Provenance)
    # provenance per attribute (defaults to the node's provenance when absent)
    attribute_provenance: dict[str, Provenance] = field(default_factory=dict)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "attributes": dict(self.attributes),
            "provenance": vars(self.provenance),
        }


@dataclass
class Edge:
    id: str
    source: str           # source node id
    type: str             # relationship type, e.g. OFFERS
    target: str           # target node id
    provenance: Provenance = field(default_factory=Provenance)

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "type": self.type,
            "target": self.target,
            "provenance": vars(self.provenance),
        }


class CompanyGraph:
    """An in-memory typed graph of a business."""

    def __init__(self) -> None:
        self._nodes: dict[str, Node] = {}
        self._edges: dict[str, Edge] = {}
        self._id_counter = itertools.count(1)
        # Deduction side-effects that are not questions (fed to later engines).
        self.opportunity_flags: list[dict[str, Any]] = []
        self.upgrade_flags: list[dict[str, Any]] = []

    # -- ids ----------------------------------------------------------------
    def _new_id(self, type_: str) -> str:
        return f"{type_}:{next(self._id_counter)}"

    # -- mutation -----------------------------------------------------------
    def add_node(
        self,
        type_: str,
        attributes: dict[str, Any] | None = None,
        provenance: Provenance | None = None,
        node_id: str | None = None,
    ) -> Node:
        node_id = node_id or self._new_id(type_)
        if node_id in self._nodes:
            raise ValueError(f"node id already exists: {node_id}")
        node = Node(
            id=node_id,
            type=type_,
            attributes=dict(attributes or {}),
            provenance=provenance or Provenance(captured_at=_now()),
        )
        self._nodes[node_id] = node
        return node

    def set_attribute(
        self,
        node_id: str,
        name: str,
        value: Any,
        provenance: Provenance | None = None,
    ) -> None:
        node = self._nodes[node_id]
        node.attributes[name] = value
        if provenance is not None:
            node.attribute_provenance[name] = provenance

    def add_edge(
        self,
        source: str,
        type_: str,
        target: str,
        provenance: Provenance | None = None,
        edge_id: str | None = None,
    ) -> Edge:
        if source not in self._nodes:
            raise KeyError(f"edge source not in graph: {source}")
        if target not in self._nodes:
            raise KeyError(f"edge target not in graph: {target}")
        edge_id = edge_id or f"e:{next(self._id_counter)}"
        edge = Edge(
            id=edge_id,
            source=source,
            type=type_,
            target=target,
            provenance=provenance or Provenance(captured_at=_now()),
        )
        self._edges[edge_id] = edge
        return edge

    # -- queries ------------------------------------------------------------
    def get_node(self, node_id: str) -> Node:
        return self._nodes[node_id]

    def has_node(self, node_id: str) -> bool:
        return node_id in self._nodes

    def nodes(self) -> list[Node]:
        return list(self._nodes.values())

    def edges(self) -> list[Edge]:
        return list(self._edges.values())

    def nodes_of_type(self, type_: str) -> list[Node]:
        return [n for n in self._nodes.values() if n.type == type_]

    def edges_from(self, node_id: str, type_: str | None = None) -> list[Edge]:
        return [
            e for e in self._edges.values()
            if e.source == node_id and (type_ is None or e.type == type_)
        ]

    def count_edges(self, source_id: str, rel_type: str, target_type: str) -> int:
        """Edges of ``rel_type`` from ``source_id`` whose target node has ``target_type``."""
        n = 0
        for e in self.edges_from(source_id, rel_type):
            tgt = self._nodes.get(e.target)
            if tgt is not None and tgt.type == target_type:
                n += 1
        return n

    # -- snapshot -----------------------------------------------------------
    def snapshot(self) -> dict[str, Any]:
        return {
            "nodes": [n.snapshot() for n in self._nodes.values()],
            "edges": [e.snapshot() for e in self._edges.values()],
            "opportunity_flags": list(self.opportunity_flags),
            "upgrade_flags": list(self.upgrade_flags),
        }

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return f"CompanyGraph(nodes={len(self._nodes)}, edges={len(self._edges)})"
