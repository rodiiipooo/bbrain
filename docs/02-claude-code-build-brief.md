# Claude Code Build Brief — Dynamic Deductive Questionnaire

Paste this into a Claude Code session as the build plan. It assumes `01-target-schema-spec.md` exists and will be turned into an editable schema file. Build standalone first — no GUI, no connectors, no real database — just the engine plus a CLI loop you can talk to.

---

## Prime directive for the agent

> The control loop is **deterministic**. The LLM is used for **exactly two fuzzy steps**: phrasing a question, and parsing a free-text answer into structured graph data. The LLM never decides *what* to ask next — the gap analyzer does. This is what makes the questionnaire provably converge, never repeat a question, and always terminate.

Before writing code, run discovery: confirm the Python version, available package manager, and whether an LLM endpoint (local Ollama on the Spark, or the Claude API) is reachable. Prompt for confirmation on these rather than hardcoding. Do not hardcode model names, endpoints, or paths.

---

## Architecture (four parts + a loop)

1. **Target schema (data, not code)** — the editable spec of node types, required attributes/weights, deduction rules, and coverage/termination config. Derive it from `01-target-schema-spec.md`. Make it a single YAML/JSON file the user can edit without touching engine code.

2. **Graph state + coverage ledger (deterministic, fully tested)** — an in-memory Company Graph object, and a gap analyzer that diffs the graph against the schema (plus any gaps added by fired deduction rules) and returns a ranked list of gaps with value scores. **This is the part that must be correct — write thorough unit tests here.**

3. **Deduction expander (deterministic, tested)** — when a node/attribute is added, re-evaluate all deduction rules and add any newly-required gaps (or opportunity/upgrade flags). Test that "answer X spawns gap Y."

4. **Two thin LLM wrappers (the only fuzzy parts)** —
   - `generate_question(gap, graph_context) -> str`: phrase one natural question targeting this specific gap, aware of what's already known.
   - `parse_answer(question, gap, answer_text) -> structured ops`: extract nodes/edges/attribute-sets as **validated JSON**, never prose. Reject and re-prompt on invalid output.

5. **The loop** — pick top gap → generate question → get answer → parse → apply ops with provenance defaults → run deduction expander → recompute gaps → repeat until no gap exceeds `stop_below_weight` or `max_questions` hit. Surface, per turn, the coverage just unlocked and the next question (your acceptance criterion).

---

## Build order (do not skip — later steps depend on earlier ones)

### Step 1 — Schema loader
Turn `01-target-schema-spec.md` into an editable `schema.yaml` and write a loader + validator. The loader must fail loudly on a malformed schema (e.g. a deduction rule referencing an unknown node type). Write tests for the loader.

### Step 2 — Graph state object
A `CompanyGraph` holding nodes (typed, with attributes + provenance) and edges. Methods: add_node, set_attribute, add_edge, query by type, snapshot. No business logic — pure data structure. Tests.

### Step 3 — Gap analyzer + coverage ledger
Given graph + schema, return `[Gap(target, kind, weight, reason)]` sorted by weight, and a weighted coverage % (filled-required-weight / total-required-weight). This is the deterministic brain. **Test heavily**: empty graph, partially-filled graph, fully-satisfied graph (must return zero gaps), and weighting correctness.

### Step 4 — Deduction expander
Evaluate all deduction rules against the graph; apply `require_*` effects by adding gaps, and `flag_opportunity` / `flag_upgrade` effects by writing flag records. Idempotent (re-running doesn't double-add). Test each rule from `01-target-schema-spec.md` fires correctly and only when its trigger holds.

### Step 5 — LLM wrappers (thin, strict)
Implement `generate_question` and `parse_answer` against the confirmed endpoint. `parse_answer` must return schema-valid JSON ops; validate against the schema and re-prompt on failure (cap retries). Keep prompts in a separate editable file. Mock the LLM in tests so the loop is testable without a live endpoint.

### Step 6 — The CLI loop
Tie it together as an interactive terminal session. Each turn prints: the question, (after answer) what coverage it unlocked, current coverage %, and the next question. Stops on termination condition and prints a final coverage summary + any opportunity/upgrade flags raised. Add a `--fake-business` seed so you can replay scenarios.

### Step 7 — Convergence + no-repeat tests
End-to-end tests with a scripted answerer (deterministic fake "user") proving: (a) it terminates, (b) it never asks the same gap twice, (c) it can fully populate the graph from questions alone, (d) deduction-spawned gaps actually get asked. These map 1:1 to the acceptance criteria below.

---

## Acceptance criteria (the engine is done when)

- A scripted run fully populates the Company Graph through questions alone — no connectors — and the coverage ledger reads ~100% of required weight.
- The questionnaire never asks a redundant or irrelevant question, and terminates when no gap exceeds `stop_below_weight`.
- Answering a deduction trigger (e.g. mentioning payroll) causes the implied question (employees/roster) to appear later in the run.
- Manual nodes are written with `source: manual_questionnaire`, `freshness: snapshot` provenance, so they can later be flagged stale or upgraded to sync.
- `flag_opportunity` and `flag_upgrade` records are emitted where rules fire, ready for the opportunity engine and the manual→sync upgrade flow you'll build next.
- All deterministic parts (schema, graph, gap analyzer, deduction) pass unit tests with the LLM mocked.

---

## Explicitly out of scope for this session (don't let it sprawl)

- No GUI — CLI only. The front end wraps this engine later, unchanged.
- No Postgres/pgvector — in-memory graph for now; persistence is a later swap behind the same interface.
- No real connectors — `flag_upgrade` just records the opportunity; actual sync is later.
- No opportunity *engine* — this session only *emits* opportunity flags; classifying/ranking them is a separate build.

Keep the graph behind a clean interface so the in-memory store swaps for Postgres later with no change to the gap analyzer, deduction, or loop.
