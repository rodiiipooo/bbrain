# Target Schema & Deduction Rules — Specification

This is the spine of the dynamic deductive questionnaire. It declares **what a complete Company Graph looks like** and **what each answer implies**. The questionnaire engine does not contain business knowledge — it reads this spec and loops over the gap between it and the current graph.

Keep this as **data, not code**. It must be editable without touching engine logic, because you will tune it constantly. A YAML or JSON file is ideal; the format below is illustrative.

---

## 1. Design principles

- **Start small.** Ship with 6–8 core node types. Let deduction rules grow the graph, not a giant upfront taxonomy. A bloated schema makes the gap analyzer noisy and the questionnaire exhausting.
- **Required vs. optional is the whole game.** "What's missing" only has meaning relative to what's required. Be deliberate about which attributes are load-bearing.
- **Deduction is what makes it feel intelligent.** The magic is that answering one question spawns the *next required thing* — "we run payroll" → employees exist → who/where is the roster.
- **Every required field carries a value weight.** The gap analyzer ranks by this. Knowing revenue model unblocks more downstream reasoning than knowing the office address.

---

## 2. Node type definition

Each node type declares its attributes, which are required, each required attribute's value weight, and the relationships it must have.

```yaml
node_types:

  entity:                      # the business itself / legal entities
    description: "A legal or operating entity of the business."
    attributes:
      name:            { required: true,  weight: 10, type: string }
      legal_structure: { required: false, weight: 4,  type: enum,   options: [sole_prop, llc, c_corp, s_corp, partnership, other] }
      jurisdiction:    { required: false, weight: 3,  type: string }
      stage:           { required: true,  weight: 7,  type: enum,   options: [idea, pre_revenue, early_revenue, growth, mature] }
    relationships:
      - { type: HAS_REVENUE_SOURCE, target: revenue_source, min: 1, weight: 9 }
      - { type: OFFERS,             target: offering,       min: 1, weight: 9 }

  offering:                    # product or service sold
    description: "A product or service the business sells."
    attributes:
      name:        { required: true,  weight: 8, type: string }
      kind:        { required: true,  weight: 6, type: enum, options: [product, service, subscription, marketplace, other] }
      price_model: { required: true,  weight: 7, type: string }
    relationships:
      - { type: SOLD_TO, target: customer_segment, min: 1, weight: 7 }

  customer_segment:
    description: "A distinct group the business sells to."
    attributes:
      name:        { required: true,  weight: 7, type: string }
      description: { required: true,  weight: 5, type: string }
      acquisition: { required: false, weight: 4, type: string }   # how they're reached

  revenue_source:
    description: "A channel or mechanism through which money comes in."
    attributes:
      name:    { required: true,  weight: 7, type: string }
      kind:    { required: true,  weight: 6, type: enum, options: [direct_sales, subscription, marketplace_fee, ads, licensing, other] }
      share:   { required: false, weight: 3, type: number }       # % of total revenue, if known

  process:
    description: "A repeatable operational workflow."
    attributes:
      name:       { required: true,  weight: 5, type: string }
      owner:      { required: false, weight: 4, type: ref, target: person }
      is_manual:  { required: false, weight: 3, type: boolean }

  person:
    description: "A human associated with the business."
    attributes:
      name: { required: true,  weight: 5, type: string }
      role: { required: true,  weight: 5, type: string }

  system:
    description: "A software system or tool the business uses (sync candidate)."
    attributes:
      name:     { required: true,  weight: 5, type: string }
      category: { required: true,  weight: 5, type: enum, options: [finance, crm, comms, storage, ops, other] }
      syncable: { required: false, weight: 6, type: boolean }     # flags upgrade-to-sync opportunity

  goal:
    description: "A stated objective driving strategy."
    attributes:
      statement: { required: true,  weight: 6, type: string }
      horizon:   { required: false, weight: 3, type: enum, options: [now, quarter, year, multi_year] }
```

---

## 3. Deduction rules

Rules fire when a node is created or an attribute is set, and they **add new required gaps** to the graph. This is what makes the questionnaire branch intelligently instead of reading a fixed list.

A rule has: a **trigger** (a condition over the graph), and an **effect** (require a node/relationship/attribute that wasn't required before).

```yaml
deduction_rules:

  - id: payroll_implies_employees
    trigger: { node: system, attribute: category, equals: finance, and_mentions: [payroll] }
    effect:  { require_relationship: { from: entity, type: EMPLOYS, target: person, min: 1, weight: 8 } }
    rationale: "Running payroll implies employees exist; ask who they are."

  - id: marketplace_implies_two_sides
    trigger: { node: offering, attribute: kind, equals: marketplace }
    effect:  { require_node: { type: customer_segment, min: 2, weight: 8 } }
    rationale: "A marketplace has at least two distinct sides; one segment is not enough."

  - id: subscription_implies_retention_goal
    trigger: { node: offering, attribute: kind, equals: subscription }
    effect:  { require_node: { type: goal, with_attribute: { horizon: year }, weight: 5 } }
    rationale: "Subscription economics hinge on retention; surface a retention-oriented goal."

  - id: crm_present_implies_sales_process
    trigger: { node: system, attribute: category, equals: crm }
    effect:  { require_node: { type: process, hint: "sales / pipeline", weight: 5 } }
    rationale: "A CRM implies a sales motion worth mapping."

  - id: revenue_source_implies_offering_link
    trigger: { node: revenue_source }
    effect:  { require_relationship: { from: revenue_source, type: DERIVED_FROM, target: offering, min: 1, weight: 6 } }
    rationale: "Every revenue source should trace to something sold."

  - id: manual_process_implies_automation_opportunity
    trigger: { node: process, attribute: is_manual, equals: true }
    effect:  { flag_opportunity: { type: PROCESS_EFFICIENCY, weight: 4 } }
    rationale: "Manual processes are automation candidates — surface as opportunity, not a question."

  - id: syncable_system_implies_upgrade_prompt
    trigger: { node: system, attribute: syncable, equals: true }
    effect:  { flag_upgrade: { from: manual, to: live_sync, weight: 6 } }
    rationale: "If a manually-described system is syncable, proactively offer to connect it."
```

Note two special effect types beyond `require_*`:
- `flag_opportunity` — writes an opportunity node instead of asking a question (feeds the opportunity engine you'll build later).
- `flag_upgrade` — marks a manual answer that overlaps a syncable source, so the system can offer the manual→live-sync upgrade from your spec.

---

## 4. Coverage & termination config

```yaml
coverage:
  # A node type is "sufficiently determined" when all required attributes
  # and minimum relationships are present.
  sufficiency: all_required_present

  # The questionnaire stops when no remaining gap exceeds this weight.
  # Higher = shorter questionnaire, lower = more thorough.
  stop_below_weight: 4

  # Hard ceiling so it can never loop forever even with mis-authored rules.
  max_questions: 40

  # Coverage % reported to the user = required-fields-filled / required-fields-total,
  # weighted by each field's value weight.
  report_weighted: true
```

---

## 5. Provenance & freshness (carry-through to the graph)

Every node/attribute created by the questionnaire is tagged so downstream advice can weight it:

```yaml
provenance_defaults:
  source: manual_questionnaire
  freshness: snapshot          # vs. "live" for synced sources
  confidence: stated           # vs. "inferred" for deduction-created placeholders
  captured_at: <timestamp>
```

This is what lets the advice engine later flag a recommendation as "based on potentially stale manual input," and what lets a manual node be upgraded to live sync without re-entering data.

---

## 6. How the engine uses this file (one paragraph)

The engine loads this spec once. The gap analyzer diffs the live graph against the `node_types` requirements plus any gaps added by fired `deduction_rules`, scores each gap by weight, and hands the top gap to the LLM question generator. When an answer is ingested, the answer parser writes nodes/edges with the `provenance_defaults`, then the deduction engine re-evaluates all rules against the updated graph, possibly adding new gaps. The loop recomputes and continues until no gap exceeds `stop_below_weight` or `max_questions` is hit. **The engine contains none of the business logic above — all of it lives in this editable file.**
