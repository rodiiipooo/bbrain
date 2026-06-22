# Business-Builder Skill — Refinement Brainstorm

Grounded in the current skill (concept → competitor matrix → SWOT → incentive structure) and in the gaps the retrospective exposed. The current skill is strong on *analyzing an idea*. Its blind spots are everything *after* the analysis: how to build it, how to sequence it, and how to evaluate the tools and constraints that determine whether it's buildable at all. Several turns of this very conversation were spent on work the skill doesn't currently cover.

The recommendations are split into **new artifacts** (extend the four-part deliverable) and **methodology upgrades** (sharpen how it already works).

---

## A. New artifacts the skill should be able to produce

### A1. The Build-vs-Buy Layer Map *(highest value)*
The single most reused artifact in this conversation, and the skill has no equivalent. A map that decomposes the venture into layers (edge/commodity vs. core/proprietary) and assigns build-vs-buy per layer. This would have pre-empted ~8 turns of tool circling.

Add a reference `references/layer-map.md` and a workflow step: *after* the concept is refined, decompose it into capability layers, classify each as commodity-buy or proprietary-build, and produce the grid. The rule to encode: **build-vs-buy is a per-layer decision, never a per-product one.**

### A2. The Wedge / Minimum Shippable Subset
The skill picks a beachhead *segment* (incentive structure) but never a beachhead *build* — the smallest subset that ships and earns. These are different: one is "who do we sell to first," the other is "what's the least we can build and still get paid." The WhatsApp+Stripe subset of Business Brain is the example. Add this as an explicit output: name the smallest revenue-generating subset, and show how it nests inside the full vision.

### A3. Constraint Register (applied as a filter)
A short, explicit list of hard constraints — data-residency/security posture, regulatory regime, team size, budget, on-device requirements — captured *early* and used to **filter** tool and architecture choices before evaluating them individually. The retrospective's clearest lesson: hard constraints eliminate whole categories; apply them first. The skill currently never asks about them.

### A4. Build Sequencing / Roadmap
The skill ends at strategy and explicitly disclaims product spec — but "what do I build first?" is the question that actually unblocks a founder. A lightweight roadmap artifact (not a Gantt chart) that orders the build by dependency and de-risking value, picking the first buildable piece. This is the bridge from the skill's strategy output to actually starting.

### A5. The Completeness Pass (off-system + proactive layers)
Two questions the skill should always ask of any venture, because they're the most-missed and most-valuable:
- *What parts of this business live outside any system?* (the human/off-computer layer)
- *What should this surface that no one asked for?* (the opportunity-detection layer)

These two additions transformed the Business Brain spec. Bake them into the concept-refinement or SWOT step as mandatory probes.

---

## B. Methodology upgrades to the existing skill

### B1. Enforce phase ordering: Spec → Constraints → Frame → Stack → Sequence
The retrospective's core finding. The skill should explicitly run, and resist interleaving, these phases. Add a one-line gate before tool/stack discussion: *"Are the constraints and the layer frame established? If not, do those first."* This single discipline prevents revisiting the spec after stack decisions (which happened here — opportunity/human-action layers were added *after* tooling was discussed).

### B2. "Externalize the frame on repetition" heuristic
Add to the anti-patterns section: *when the same answer recurs across variations of a question, stop and build the decision table; evaluate against it thereafter.* This is a general reasoning-economy rule the skill could apply to competitor evaluation, tool selection, and segment prioritization alike.

### B3. Tool/stack evaluation as a sub-capability
The skill currently has nothing on evaluating the build stack, yet that's where most of this conversation lived. Add a reference covering: the edge-vs-core layer test, the "no-code tool tops out at the proprietary middle" pattern, and the build-vs-buy-per-layer rule. Not an exhaustive tool catalog (those go stale — and the skill already knows to web-search current facts) but the *evaluation method*.

### B4. Make the security/data-residency posture a first-class concept-refinement input
Right now "what's defensible" is one of four concept sub-sections. For any data-touching venture, *where the data lives and who can reach it* is both a constraint (A3) and often the moat itself (as it was here — "data never leaves the building" was the differentiator). Elevate it from an afterthought to a standard probe in concept refinement.

### B5. Add a "smallest disprovable test" alongside SWOT threats
Every idea has a load-bearing assumption (the skill says so). Go one step further: for the single most existential assumption, specify the *cheapest experiment that would disprove it*. This turns the SWOT's "name the load-bearing assumption" from a statement into an action.

---

## C. Suggested concrete changes to the skill files

| File | Change |
|------|--------|
| `SKILL.md` | Add phase-ordering gate (B1); add Steps for Layer Map (A1), Wedge (A2), Constraint Register (A3), Sequencing (A4); add the two completeness probes (A5) to Step 3; add B2 to anti-patterns. |
| `references/concept-refinement.md` | Elevate data-residency/security posture to a standard probe (B4); add the off-system + proactive-layer questions (A5). |
| `references/swot.md` | Add "smallest disprovable test" for the load-bearing assumption (B5). |
| `references/layer-map.md` *(new)* | Build-vs-buy layer methodology + the edge/core test (A1, B3). |
| `references/wedge-and-roadmap.md` *(new)* | Minimum shippable subset + dependency-ordered sequencing (A2, A4). |
| `references/constraints.md` *(new)* | The constraint register and how to apply it as a pre-filter (A3). |

---

## D. The one-line summary of the whole brainstorm

> The current skill is excellent at deciding **whether an idea is good**. The refinement makes it equally good at deciding **how to build it, in what order, on what stack, under what constraints, and what's the least you can ship** — which is exactly the work this conversation actually did by hand, and which a robust business-builder should automate.
