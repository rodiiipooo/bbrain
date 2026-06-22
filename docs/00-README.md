# Business Brain — Build Package

Everything needed to build the dynamic questionnaire next, plus a retrospective and skill-refinement brainstorm.

## Build next: the dynamic deductive questionnaire
The highest-leverage piece — it lets the whole system work with zero connectors, and it's pure IP.

- **`questionnaire/01-target-schema-spec.md`** — the foundation. The declarative, editable spec of what a "complete" Company Graph looks like and what each answer deduces. The engine hangs off this file. **Start here.**
- **`questionnaire/02-claude-code-build-brief.md`** — the ordered build plan to paste into Claude Code. Core principle: deterministic control loop, LLM only for phrasing questions and parsing answers. Standalone CLI engine first; GUI, DB, and connectors are later swaps behind a clean interface.

Build order: turn `01` into an editable `schema.yaml`, then follow `02` step by step.

## Process review
- **`03-process-retrospective.md`** — what we did, where time was lost (mainly: re-deriving the same edge-vs-core answer across ten tool questions), and a 7-point methodology playbook. Headline lesson: *Spec → Constraints → Frame → Stack → Sequence, and externalize the decision frame the moment you repeat yourself.*

## Skill improvement
- **`04-skill-refinement-brainstorm.md`** — concrete additions to the business-builder skill so it covers what this conversation did by hand: the build-vs-buy layer map, the wedge/minimum-shippable-subset, a constraint register applied as a filter, build sequencing, and a completeness pass for off-system and proactive layers.

## Key architectural decision carried throughout
The proprietary core (graph, indexing, questionnaire, opportunity/autonomy engines) is custom code behind a clean API. Edge layers (auth, payments, comms, front end, glue) are bought or wired. Keep the core behind an interface from day one so the edge tools stay swappable.
