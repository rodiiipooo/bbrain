# Business Brain — Dynamic Deductive Questionnaire

The highest-leverage piece of the Business Brain system: a questionnaire that
builds a structured **Company Graph** of a business by asking only the questions
that matter, branching intelligently as it learns. It works with **zero
connectors** — pure IP behind a clean interface.

## The core idea

The control loop is **deterministic**. The LLM is used for **exactly two fuzzy
steps**: phrasing a question and parsing a free-text answer into structured graph
data. The LLM never decides *what* to ask next — the gap analyzer does. That is
what makes the questionnaire **provably converge, never repeat a question, and
always terminate**.

```
pick top gap → phrase question → get answer → parse to ops
   → apply with provenance → run deduction expander → recompute gaps → repeat
```

…until no gap exceeds `stop_below_weight` or `max_questions` is hit.

All the business knowledge lives in one editable file — [`schema.yaml`](schema.yaml).
The engine contains none of it.

## Quick start

```bash
pip install -r requirements.txt          # just PyYAML

# Replay a scripted business end-to-end, no LLM, no user:
python -m bbrain.cli --fake-business

# Interactive, with deterministic template phrasing but no answer parsing,
# you'd need an LLM — so use a provider for real free-text sessions:
python -m bbrain.cli --provider anthropic --model <model-id>     # needs ANTHROPIC_API_KEY
python -m bbrain.cli --provider ollama --model <model> --endpoint http://localhost:11434

# Run the tests (deterministic parts, LLM mocked):
pip install -r requirements-dev.txt
python -m pytest
```

`--fake-business` reaches **100% of required value weight in 9 questions**,
firing every deduction rule and emitting opportunity + upgrade flags.

## Architecture (four parts + a loop)

| Part | Module | Deterministic? | Tested |
|------|--------|----------------|--------|
| 1. Target schema (data, not code) | [`schema.yaml`](schema.yaml) + [`bbrain/schema.py`](bbrain/schema.py) | — | ✓ loader/validator |
| 2. Graph state + coverage ledger | [`bbrain/graph.py`](bbrain/graph.py), [`bbrain/gaps.py`](bbrain/gaps.py) | yes | ✓ heavily |
| 3. Deduction expander | [`bbrain/deduction.py`](bbrain/deduction.py) | yes | ✓ each rule |
| 4. Two thin LLM wrappers | [`bbrain/llm.py`](bbrain/llm.py) | **no** (the only fuzzy parts) | ✓ LLM mocked |
| 5. The loop | [`bbrain/engine.py`](bbrain/engine.py), [`bbrain/cli.py`](bbrain/cli.py) | yes | ✓ e2e convergence |

Supporting: [`bbrain/ops.py`](bbrain/ops.py) validates/applies structured graph
operations (the deterministic half of answer-parsing); [`bbrain/answers.py`](bbrain/answers.py)
provides the scripted fake user and the interactive LLM-backed answer source.

### Why the graph is behind an interface

`CompanyGraph` is a pure in-memory data structure. The gap analyzer, deduction
expander, and loop only touch it through its methods, so swapping it for Postgres
later is a change to one file — nothing else moves.

## Editing the questionnaire — no code required

Everything you tune lives in [`schema.yaml`](schema.yaml):

- **`node_types`** — the node types, their attributes (`required` + value
  `weight`), and required `relationships`. *Required vs. optional is the whole
  game; weight is how the gap analyzer ranks what to ask first.*
- **`deduction_rules`** — `trigger` (a condition over the graph) → `effect`
  (`require_node` / `require_relationship` / `require_attribute`, or
  `flag_opportunity` / `flag_upgrade`). This is what makes the questionnaire
  branch instead of reading a fixed list. Example: a finance system that mentions
  *payroll* implies employees exist, so the roster question appears later.
- **`coverage`** — `roots` (which node type bootstraps the graph),
  `stop_below_weight` (higher = shorter questionnaire), `max_questions` (a hard
  ceiling so it can never loop forever).
- **`provenance_defaults`** — stamped on every node the questionnaire creates
  (`source: manual_questionnaire`, `freshness: snapshot`) so downstream advice can
  flag stale manual input or upgrade a manual node to live sync.

The loader **fails loudly** on a malformed schema (e.g. a rule referencing an
unknown node type), so authoring mistakes never reach the loop.

## The two LLM wrappers (and running without a model)

- `generate_question(gap, graph)` — phrase one natural question for the gap.
- `parse_answer(question, gap, answer)` — return **validated JSON ops**, never
  prose; re-prompt on invalid output (capped retries).

Endpoints and model names are **never hard-coded** — they come from
`--provider/--model/--endpoint` or `BBRAIN_LLM_*` / `ANTHROPIC_*` env vars.
A deterministic `TemplatePhraser` lets the engine run and be tested with **no
model at all**.

## Acceptance criteria — all met

- ✅ A scripted run fully populates the graph through questions alone → coverage
  reads **100%** of required weight (`tests/test_loop.py`).
- ✅ Never asks a redundant question; terminates at `stop_below_weight`.
- ✅ Answering a deduction trigger (payroll) makes the implied question
  (employees/roster) appear later.
- ✅ Manual nodes carry `source: manual_questionnaire`, `freshness: snapshot`.
- ✅ `flag_opportunity` and `flag_upgrade` records are emitted where rules fire.
- ✅ All deterministic parts pass unit tests with the LLM mocked (**51 tests**).

## Out of scope (by design, per the build brief)

CLI only (no GUI), in-memory graph (no Postgres), `flag_upgrade` records the
opportunity but performs no real sync, and opportunity *classification/ranking*
is a separate later build — this engine only *emits* the flags.
