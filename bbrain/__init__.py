"""Business Brain — dynamic deductive questionnaire engine.

The proprietary core (graph, gap analyzer, deduction expander, loop) lives here
behind a clean interface. The LLM is used for exactly two fuzzy steps (phrasing a
question, parsing an answer); everything else is deterministic.
"""

from .schema import Schema, load_schema, SchemaError
from .graph import CompanyGraph, Node, Edge, Provenance
from .gaps import Gap, Assessment, assess
from .deduction import expand, InducedRequirement
from .engine import Questionnaire, AnswerSource, Answer, TurnResult, RunSummary

__all__ = [
    "Schema", "load_schema", "SchemaError",
    "CompanyGraph", "Node", "Edge", "Provenance",
    "Gap", "Assessment", "assess",
    "expand", "InducedRequirement",
    "Questionnaire", "AnswerSource", "Answer", "TurnResult", "RunSummary",
]

__version__ = "0.1.0"
