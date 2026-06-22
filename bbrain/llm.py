"""The two thin LLM wrappers — the only fuzzy parts of the system (Build brief, Step 5).

* :class:`QuestionPhraser` — phrase one natural question for a gap.
* :class:`AnswerParser` — turn a free-text answer into validated JSON ops,
  re-prompting on invalid output (capped retries).

Everything else in the system is deterministic. The LLM *never* decides what to
ask next. Endpoints and model names are **never hard-coded** — they come from
config/flags/env (:func:`client_from_config`). A deterministic
:class:`TemplatePhraser` lets the engine run with no model at all.
"""

from __future__ import annotations

import json
import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Callable

from .gaps import Gap
from .graph import CompanyGraph
from .schema import Schema

PROMPTS_DIR = Path(__file__).resolve().parent.parent / "prompts"


def _load_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text()


# ---------------------------------------------------------------------------
# LLM clients (provider-agnostic; HTTP via stdlib only)
# ---------------------------------------------------------------------------
class LLMClient(ABC):
    @abstractmethod
    def complete(self, prompt: str, *, system: str | None = None) -> str:
        ...


class OllamaClient(LLMClient):
    """Local Ollama endpoint (e.g. on the Spark). No model name is assumed."""

    def __init__(self, endpoint: str, model: str, timeout: float = 60.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout = timeout

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        import urllib.request

        body = {"model": self.model, "prompt": prompt, "stream": False}
        if system:
            body["system"] = system
        req = urllib.request.Request(
            f"{self.endpoint}/api/generate",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            return json.loads(resp.read().decode()).get("response", "")


class AnthropicClient(LLMClient):
    """Claude API. base_url/api_key/model all come from config — nothing hard-coded."""

    def __init__(self, api_key: str, model: str, base_url: str = "https://api.anthropic.com",
                 timeout: float = 60.0, max_tokens: int = 1024) -> None:
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_tokens = max_tokens

    def complete(self, prompt: str, *, system: str | None = None) -> str:
        import urllib.request

        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system:
            body["system"] = system
        req = urllib.request.Request(
            f"{self.base_url}/v1/messages",
            data=json.dumps(body).encode(),
            headers={
                "content-type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
        )
        with urllib.request.urlopen(req, timeout=self.timeout) as resp:
            data = json.loads(resp.read().decode())
        parts = [b.get("text", "") for b in data.get("content", []) if b.get("type") == "text"]
        return "".join(parts)


def client_from_config(
    provider: str | None = None,
    model: str | None = None,
    endpoint: str | None = None,
    api_key: str | None = None,
) -> LLMClient | None:
    """Build an LLM client from explicit args, falling back to env. Returns None for 'template'.

    Env vars (all optional): BBRAIN_LLM_PROVIDER, BBRAIN_LLM_MODEL,
    BBRAIN_LLM_ENDPOINT, ANTHROPIC_API_KEY / BBRAIN_API_KEY, ANTHROPIC_BASE_URL.
    Nothing is assumed — if required pieces are missing we raise a clear error.
    """
    provider = (provider or os.environ.get("BBRAIN_LLM_PROVIDER") or "template").lower()
    model = model or os.environ.get("BBRAIN_LLM_MODEL")
    endpoint = endpoint or os.environ.get("BBRAIN_LLM_ENDPOINT")

    if provider == "template":
        return None
    if provider == "ollama":
        if not endpoint or not model:
            raise ValueError("ollama provider needs --endpoint and --model (or BBRAIN_LLM_* env)")
        return OllamaClient(endpoint, model)
    if provider == "anthropic":
        key = api_key or os.environ.get("BBRAIN_API_KEY") or os.environ.get("ANTHROPIC_API_KEY")
        base = os.environ.get("ANTHROPIC_BASE_URL", "https://api.anthropic.com")
        if not key or not model:
            raise ValueError("anthropic provider needs an API key and --model (or BBRAIN_LLM_MODEL)")
        return AnthropicClient(api_key=key, model=model, base_url=base)
    raise ValueError(f"unknown LLM provider: {provider!r} (use template|ollama|anthropic)")


# ---------------------------------------------------------------------------
# Shared context rendering
# ---------------------------------------------------------------------------
def graph_context(graph: CompanyGraph, limit: int = 40) -> str:
    lines = []
    for node in graph.nodes()[:limit]:
        attrs = ", ".join(f"{k}={v}" for k, v in node.attributes.items()) or "(no attributes yet)"
        lines.append(f"- [{node.id}] {node.type}: {attrs}")
    return "\n".join(lines) if lines else "(the graph is empty)"


def gap_description(gap: Gap) -> str:
    if gap.kind == "attribute":
        return f"Set attribute '{gap.attribute}' on node {gap.node_id} (type {gap.node_type}). {gap.reason}"
    if gap.kind == "relationship":
        return (
            f"Create at least {gap.min} '{gap.rel_type}' edge(s) from {gap.node_id} "
            f"({gap.node_type}) to new/existing {gap.target_type} node(s). {gap.reason}"
        )
    # node
    extra = f" with attributes {gap.with_attribute}" if gap.with_attribute else ""
    hint = f" Hint: {gap.hint}." if gap.hint else ""
    return f"Create at least {gap.min} node(s) of type {gap.target_type}{extra}. {gap.reason}{hint}"


def schema_summary(schema: Schema) -> str:
    out = []
    for nt in schema.node_types.values():
        attrs = []
        for a in nt.attributes.values():
            spec = a.type
            if a.type == "enum":
                spec = "enum[" + "|".join(a.options) + "]"
            attrs.append(f"{a.name}:{spec}" + ("*" if a.required else ""))
        out.append(f"{nt.name}({', '.join(attrs)})")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Wrapper 1: phrase a question
# ---------------------------------------------------------------------------
class QuestionPhraser(ABC):
    @abstractmethod
    def phrase(self, gap: Gap, graph: CompanyGraph) -> str:
        ...


class TemplatePhraser(QuestionPhraser):
    """Deterministic, model-free phrasing. Good default; lets the engine run offline."""

    def phrase(self, gap: Gap, graph: CompanyGraph) -> str:
        if gap.kind == "attribute":
            opts = ""
            if gap.attr_spec is not None and gap.attr_spec.type == "enum":
                opts = " (" + " / ".join(gap.attr_spec.options) + ")"
            subject = _node_label(gap, graph)
            return f"What is the {gap.attribute.replace('_', ' ')} of {subject}?{opts}"
        if gap.kind == "relationship":
            subject = _node_label(gap, graph)
            tgt = gap.target_type.replace("_", " ")
            if gap.rel_type == "OFFERS":
                return f"What product or service does {subject} offer?"
            if gap.rel_type == "HAS_REVENUE_SOURCE":
                return f"How does {subject} make money — what are its revenue sources?"
            if gap.rel_type == "SOLD_TO":
                return f"Who is {subject} sold to — which customer segment?"
            if gap.rel_type == "EMPLOYS":
                return f"Who works at {subject}? Please name a person and their role."
            if gap.rel_type == "DERIVED_FROM":
                return f"Which offering does the revenue source {subject} come from?"
            return f"Tell me about the {tgt} that {subject} needs (at least {gap.min})."
        # node
        label = gap.target_type.replace("_", " ")
        if gap.target_type == "entity":
            return "What is the name of your business?"
        if gap.with_attribute:
            return f"Please describe a {label} ({gap.with_attribute})."
        if gap.hint:
            return f"Please describe a {label} — {gap.hint}."
        return f"Please describe a {label} for the business."


def _node_label(gap: Gap, graph: CompanyGraph) -> str:
    if gap.node_id and graph.has_node(gap.node_id):
        node = graph.get_node(gap.node_id)
        name = node.attributes.get("name")
        return f"{name!s}" if name else f"your {node.type.replace('_', ' ')}"
    return f"your {(gap.node_type or 'business').replace('_', ' ')}"


class LLMPhraser(QuestionPhraser):
    def __init__(self, client: LLMClient, template: str | None = None) -> None:
        self.client = client
        self.template = template or _load_prompt("generate_question.txt")
        self._fallback = TemplatePhraser()

    def phrase(self, gap: Gap, graph: CompanyGraph) -> str:
        options = ""
        if gap.attr_spec is not None and gap.attr_spec.type == "enum":
            options = ", ".join(gap.attr_spec.options)
        prompt = self.template.format(
            graph_context=graph_context(graph),
            gap_description=gap_description(gap),
            options=options or "(not an enumerated attribute)",
        )
        try:
            text = self.client.complete(prompt).strip()
        except Exception:
            return self._fallback.phrase(gap, graph)
        return text or self._fallback.phrase(gap, graph)


# ---------------------------------------------------------------------------
# Wrapper 2: parse an answer into validated ops
# ---------------------------------------------------------------------------
_JSON_ARRAY_RE = re.compile(r"\[.*\]", re.DOTALL)


def extract_json_array(text: str) -> list[dict[str, Any]]:
    """Pull a JSON array out of an LLM response, tolerating fences/preamble."""
    text = text.strip()
    if text.startswith("```"):
        text = text.strip("`")
        text = re.sub(r"^json", "", text, flags=re.IGNORECASE).strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        m = _JSON_ARRAY_RE.search(text)
        if not m:
            raise
        data = json.loads(m.group(0))
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("parsed answer is not a JSON array of ops")
    return data


class AnswerParser:
    """LLM-backed: free text -> validated ops, with capped re-prompting on errors."""

    def __init__(
        self,
        client: LLMClient,
        schema: Schema,
        template: str | None = None,
        max_retries: int = 2,
    ) -> None:
        self.client = client
        self.schema = schema
        self.template = template or _load_prompt("parse_answer.txt")
        self.max_retries = max_retries

    def parse(
        self,
        question: str,
        gap: Gap,
        answer_text: str,
        graph: CompanyGraph,
        validate: Callable[[list[dict[str, Any]]], list[str]],
    ) -> list[dict[str, Any]]:
        """Return validated ops. ``validate`` returns a list of error strings (empty = ok)."""
        error_feedback = ""
        last_errors: list[str] = []
        for _ in range(self.max_retries + 1):
            prompt = self.template.format(
                question=question,
                gap_description=gap_description(gap),
                graph_context=graph_context(graph),
                schema_summary=schema_summary(self.schema),
                answer_text=answer_text,
                error_feedback=error_feedback,
            )
            try:
                raw = self.client.complete(prompt)
                ops = extract_json_array(raw)
            except (json.JSONDecodeError, ValueError) as exc:
                last_errors = [f"output was not valid JSON ops: {exc}"]
                error_feedback = "\nYour previous output was invalid: " + last_errors[0] + "\n"
                continue
            errors = validate(ops)
            if not errors:
                return ops
            last_errors = errors
            error_feedback = "\nYour previous ops failed validation:\n- " + "\n- ".join(errors) + "\n"
        raise ValueError(
            "could not parse a valid answer after retries: " + "; ".join(last_errors)
        )
