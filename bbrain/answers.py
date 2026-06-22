"""Answer sources — how the loop gets answers.

Two implementations:

* :class:`FakeBusinessAnswerSource` — a deterministic "fake user" backed by a
  data file (``scenarios/fake_business.yaml``). It answers whatever gap is posed
  from that data, regardless of ask order, so a scripted run can fully populate
  the graph through questions alone. This is the scripted answerer the
  convergence tests use.
* :class:`LLMAnswerSource` — wraps a real interactive user: read free text, then
  hand it to the LLM :class:`~bbrain.llm.AnswerParser` to turn into ops.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

import yaml

from .engine import Answer, AnswerSource
from .gaps import Gap
from .graph import CompanyGraph
from .ops import apply_ops
from .schema import Schema
from .llm import AnswerParser


# ---------------------------------------------------------------------------
# Interactive, LLM-backed
# ---------------------------------------------------------------------------
class LLMAnswerSource(AnswerSource):
    def __init__(self, parser: AnswerParser, input_fn: Callable[[str], str] = input) -> None:
        self.parser = parser
        self.input_fn = input_fn

    def answer(self, gap: Gap, question: str, graph: CompanyGraph, schema: Schema) -> Answer:
        text = self.input_fn(question)

        def validate(ops: list[dict[str, Any]]) -> list[str]:
            # Validate without mutating, by trying against a throwaway copy.
            from copy import deepcopy

            return apply_ops(deepcopy(graph), schema, ops).errors

        ops = self.parser.parse(question, gap, text, graph, validate)
        return Answer(ops=ops, text=text)


# ---------------------------------------------------------------------------
# Scripted fake user
# ---------------------------------------------------------------------------
DEFAULT_FAKE_BUSINESS_PATH = (
    Path(__file__).resolve().parent.parent / "scenarios" / "fake_business.yaml"
)


class FakeBusinessAnswerSource(AnswerSource):
    """Answers any gap from a structured business description, in any order."""

    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        self._systems_volunteered = False
        self._offerings_used = 0
        self._revsources_used = 0
        self._segments_used = 0
        self._people_used = 0
        self._goals_used = 0
        self._processes_used = 0
        # map a created node's chosen ref alias -> the source record (by name)
        self._offering_names: list[str] = []

    @classmethod
    def from_file(cls, path: str | Path | None = None) -> "FakeBusinessAnswerSource":
        path = Path(path or DEFAULT_FAKE_BUSINESS_PATH)
        data = yaml.safe_load(path.read_text())
        return cls(data)

    # -- main dispatch ------------------------------------------------------
    def answer(self, gap: Gap, question: str, graph: CompanyGraph, schema: Schema) -> Answer:
        if gap.kind == "attribute":
            return self._answer_attribute(gap, graph)
        if gap.kind == "relationship":
            return self._answer_relationship(gap, graph)
        return self._answer_node(gap, graph)

    # -- node gaps ----------------------------------------------------------
    def _answer_node(self, gap: Gap, graph: CompanyGraph) -> Answer:
        t = gap.target_type
        if t == "entity":
            return self._create_entity()
        if t == "goal":
            return self._next_record_answer("goals", "goal", self._take_goal)
        if t == "process":
            return self._next_record_answer("processes", "process", self._take_process)
        if t == "customer_segment":
            return self._next_record_answer(
                "extra_segments", "customer_segment", self._take_segment
            )
        if t == "person":
            return self._next_record_answer("people", "person", self._take_person)
        # generic: create an empty node so attribute gaps can follow
        return Answer(ops=[{"op": "add_node", "type": t}], text="(noted)")

    def _create_entity(self) -> Answer:
        e = self.data.get("entity", {})
        # Deliberately leave 'stage' unset so the loop also exercises an
        # attribute gap; everything else is provided up front.
        attrs = {k: v for k, v in e.items() if k != "stage"}
        ops: list[dict[str, Any]] = [
            {"op": "add_node", "type": "entity", "ref": "entity", "attributes": attrs}
        ]
        ops += self._volunteer_systems()
        text = f"We're {e.get('name', 'the business')}."
        return Answer(ops=ops, text=text)

    def _volunteer_systems(self) -> list[dict[str, Any]]:
        if self._systems_volunteered:
            return []
        self._systems_volunteered = True
        ops = []
        for sys in self.data.get("systems", []):
            attrs = {k: v for k, v in sys.items() if k != "mentions"}
            # fold any 'mentions' hint into the name so triggers like
            # and_mentions:[payroll] can match a real string attribute.
            mentions = sys.get("mentions") or []
            if mentions and "name" in attrs:
                missing = [m for m in mentions if m.lower() not in str(attrs["name"]).lower()]
                if missing:
                    attrs["name"] = f"{attrs['name']} ({', '.join(missing)})"
            ops.append({"op": "add_node", "type": "system", "attributes": attrs})
        return ops

    # -- attribute gaps -----------------------------------------------------
    def _answer_attribute(self, gap: Gap, graph: CompanyGraph) -> Answer:
        node = graph.get_node(gap.node_id)
        value = self._lookup_attribute(node.type, gap.attribute)
        if value is None:
            return Answer(ops=[], text="(not sure)")
        return Answer(
            ops=[{"op": "set_attribute", "node": gap.node_id, "name": gap.attribute, "value": value}],
            text=str(value),
        )

    def _lookup_attribute(self, node_type: str, attr: str) -> Any:
        if node_type == "entity":
            return self.data.get("entity", {}).get(attr)
        return None  # non-entity nodes are created with all required attrs set

    # -- relationship gaps --------------------------------------------------
    def _answer_relationship(self, gap: Gap, graph: CompanyGraph) -> Answer:
        rt = gap.rel_type
        if rt == "OFFERS":
            return self._add_offering(gap)
        if rt == "HAS_REVENUE_SOURCE":
            return self._add_revenue_source(gap)
        if rt == "SOLD_TO":
            return self._add_segment_for_offering(gap)
        if rt == "DERIVED_FROM":
            return self._link_revenue_to_offering(gap, graph)
        if rt == "EMPLOYS":
            return self._add_person(gap)
        # generic
        return Answer(
            ops=[
                {"op": "add_node", "type": gap.target_type, "ref": "t"},
                {"op": "add_edge", "source": gap.node_id, "type": rt, "target": "t"},
            ],
            text="(noted)",
        )

    def _add_offering(self, gap: Gap) -> Answer:
        offerings = self.data.get("offerings", [])
        if self._offerings_used >= len(offerings):
            return Answer(ops=[], text="(that's all we offer)")
        rec = offerings[self._offerings_used]
        self._offerings_used += 1
        attrs = {k: v for k, v in rec.items() if k != "sold_to"}
        self._offering_names.append(rec.get("name", ""))
        ref = f"off{self._offerings_used}"
        return Answer(
            ops=[
                {"op": "add_node", "type": "offering", "ref": ref, "attributes": attrs},
                {"op": "add_edge", "source": gap.node_id, "type": "OFFERS", "target": ref},
            ],
            text=f"We offer {rec.get('name')}.",
        )

    def _add_revenue_source(self, gap: Gap) -> Answer:
        sources = self.data.get("revenue_sources", [])
        if self._revsources_used >= len(sources):
            return Answer(ops=[], text="(that's our revenue)")
        rec = sources[self._revsources_used]
        self._revsources_used += 1
        attrs = {k: v for k, v in rec.items() if k != "derived_from"}
        ref = f"rev{self._revsources_used}"
        return Answer(
            ops=[
                {"op": "add_node", "type": "revenue_source", "ref": ref, "attributes": attrs},
                {"op": "add_edge", "source": gap.node_id, "type": "HAS_REVENUE_SOURCE", "target": ref},
            ],
            text=f"Revenue comes from {rec.get('name')}.",
        )

    def _add_segment_for_offering(self, gap: Gap) -> Answer:
        # gap.node_id is the offering; find its sold_to record by matching name.
        seg = None
        for rec in self.data.get("offerings", []):
            if rec.get("sold_to"):
                seg = rec["sold_to"]
                break
        if seg is None:
            seg = {"name": "Customers", "description": "General customers"}
        ref = "seg"
        return Answer(
            ops=[
                {"op": "add_node", "type": "customer_segment", "ref": ref, "attributes": seg},
                {"op": "add_edge", "source": gap.node_id, "type": "SOLD_TO", "target": ref},
            ],
            text=f"We sell to {seg.get('name')}.",
        )

    def _link_revenue_to_offering(self, gap: Gap, graph: CompanyGraph) -> Answer:
        offerings = graph.nodes_of_type("offering")
        if not offerings:
            return Answer(ops=[], text="(no offering yet)")
        target_id = offerings[0].id
        return Answer(
            ops=[{"op": "add_edge", "source": gap.node_id, "type": "DERIVED_FROM", "target": target_id}],
            text=f"That revenue comes from {offerings[0].attributes.get('name')}.",
        )

    def _add_person(self, gap: Gap) -> Answer:
        people = self.data.get("people", [])
        if self._people_used >= len(people):
            return Answer(ops=[], text="(no one else)")
        rec = people[self._people_used]
        self._people_used += 1
        ref = f"p{self._people_used}"
        return Answer(
            ops=[
                {"op": "add_node", "type": "person", "ref": ref, "attributes": rec},
                {"op": "add_edge", "source": gap.node_id, "type": "EMPLOYS", "target": ref},
            ],
            text=f"{rec.get('name')} ({rec.get('role')}).",
        )

    # -- helpers for plain node records ------------------------------------
    def _next_record_answer(self, key: str, node_type: str, taker) -> Answer:
        rec = taker()
        if rec is None:
            return Answer(ops=[], text="(nothing to add)")
        return Answer(
            ops=[{"op": "add_node", "type": node_type, "attributes": rec}],
            text=str(rec.get("name") or rec.get("statement") or "noted"),
        )

    def _take_goal(self):
        goals = self.data.get("goals", [])
        if self._goals_used >= len(goals):
            return None
        rec = goals[self._goals_used]
        self._goals_used += 1
        return rec

    def _take_process(self):
        procs = self.data.get("processes", [])
        if self._processes_used >= len(procs):
            return None
        rec = procs[self._processes_used]
        self._processes_used += 1
        return rec

    def _take_segment(self):
        segs = self.data.get("extra_segments", [])
        if self._segments_used >= len(segs):
            return None
        rec = segs[self._segments_used]
        self._segments_used += 1
        return rec

    def _take_person(self):
        people = self.data.get("people", [])
        if self._people_used >= len(people):
            return None
        rec = people[self._people_used]
        self._people_used += 1
        return rec
