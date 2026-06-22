# Process Retrospective — How We Built This So Far

An honest look at the path from "produce a build prompt" to "build the questionnaire next." The goal is to extract methodology, not to assign blame — the conversation went well, but several patterns recurred that a tighter process would have front-loaded.

---

## What we actually did, in sequence

1. Produced the Business Brain build prompt (full app spec).
2. Bolted on dual onboarding modes (manual deductive questionnaire + live sync).
3. Asked what resources/tools could build it → got a layered stack recommendation.
4. Asked, in series, whether each of seven tools could do it: sell-as-module, per-tenant GUIs + security, "which AI tool meets requirements," Softr, Lovable, WhatsApp+Stripe agent, Zapier, n8n, "what app builder then," Claude Code.
5. Combined the additions into one prompt + added opportunity detection and a human-action layer.
6. Produced a tool-to-component grid.
7. Chose to build the questionnaire first.

The work is sound. But look at step 4: that's **ten separate turns spent circling the same conclusion** — "the valuable middle is custom code; the tools only cover the edges." That circling is the single biggest time sink, and it was avoidable.

---

## The recurring pattern (and the lesson)

Every "can tool X do this?" question resolved to the **same answer shape**: *yes for the edge layers (auth, payments, comms, front end, glue), no for the core (graph, indexing, reasoning, autonomy), because the core is your IP.* We re-derived that answer ten times against ten tools.

**The methodology fix: build the decision frame once, then evaluate tools against it.** Before evaluating any tool, we should have drawn the layer map (edges vs. core) and stated the invariant: *"the proprietary middle is custom code regardless of tool; the question for any tool is only which edge layer it fills."* Every subsequent tool question then becomes a 2-line lookup against the frame instead of a fresh essay. The grid we eventually produced **is** that frame — it should have come *third*, not fifteenth.

This generalizes: **when you notice you're giving the same answer to variations of one question, stop and externalize the decision frame.** The frame turns N essays into N table lookups.

---

## Where time could have been saved

**1. Front-load the layer map.** The edges-vs-core grid is the organizing artifact for the entire tooling discussion. Producing it after the first "what tools?" question would have pre-answered Softr, Lovable, Zapier, n8n, and "what app builder" in one stroke. *Time saved: ~8 turns.*

**2. Recognize the wedge earlier.** The WhatsApp+Stripe agent is the natural first product — narrow, revenue-generating, and a strict subset (two connectors) of the full system. This emerged late as an aside. A "what's the smallest shippable subset?" pass at the start would have surfaced it immediately and possibly reordered the whole effort around it. *Strategic, not just time.*

**3. Separate "spec the system" from "choose the stack" from "sequence the build."** These three got interleaved. They're distinct phases with distinct outputs (a spec, a stack decision, a roadmap). Interleaving them is why we revisited the spec (adding opportunity/human-action layers) *after* already discussing tools to build the earlier spec.

**4. State the security posture as a constraint up front.** The "data never leaves the building" / on-device requirement is a hard constraint that *eliminates* whole categories of tool (anything cloud-only). We discovered it mid-stream and then had to re-filter tools through it (e.g., Lovable's hosted default "fights" the posture). Had it been a stated constraint from turn one, several tool evaluations would have been shorter or skipped.

---

## What could have been done proactively

- **Offered the layer map unprompted** after the first stack question, as the reusable decision frame.
- **Flagged the wedge unprompted** — "before you evaluate tools for the whole thing, note that a 2-connector subset is shippable now."
- **Surfaced the spec gaps earlier.** Opportunity detection and the human-action/off-computer layer are foundational, not afterthoughts — a completeness pass on the original spec ("what about the parts of the business that aren't in any system?") would have caught them before the tooling discussion, not after.
- **Named the sequencing question sooner.** "Which piece first?" is the question that actually unblocks building. It arrived at the end; it could have been offered as soon as the spec stabilized.

---

## Refinement methodologies to carry forward

A compact playbook distilled from the above, usable on any future build-the-business effort:

1. **Spec → Constraints → Frame → Stack → Sequence, in that order.** Don't evaluate tools before the constraints (security, budget, team size) and the layer frame exist. Don't sequence the build before the spec is stable.

2. **Externalize the decision frame the moment you repeat yourself.** Same answer twice = build the table. Evaluate against the table thereafter.

3. **Find the wedge before tooling.** Ask "what's the smallest subset that ships and earns?" The answer reorders everything and de-risks the build.

4. **Hard constraints are filters, applied first.** On-device / data-residency / regulatory constraints eliminate tool categories — apply them before evaluating individual tools, not after.

5. **Build-vs-buy is a per-layer decision, never a per-product one.** The product is always a mix. The useful question is which *layers* to buy, and the layer map answers it permanently.

6. **Completeness pass on the spec before the stack.** Specifically: "what parts of this business live outside any system?" (the human/off-computer layer) and "what should this surface that no one asked for?" (the opportunity layer). These are the most-often-missed and most-valuable additions.

7. **Keep the proprietary core behind an interface from day one.** Every tool discussion confirmed the core is yours; designing it as a service with a clean API (which the questionnaire brief does) means the edge tools stay swappable forever.
