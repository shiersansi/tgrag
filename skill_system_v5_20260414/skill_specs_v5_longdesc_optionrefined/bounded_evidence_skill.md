---
name: bounded_evidence_skill
description: The first thing that must be resolved is not cross-segment aggregation, and not selecting the correct occurrence among multiple same-kind events. The main bottleneck is locating one dominant local evidence span. Once that span is found, the answer can be recovered from that span itself or from its immediate local neighborhood.

Use this skill when:
- the answer depends on person, object, or action attribution inside one local event
- the answer depends on a local interaction, handoff, source, destination, or transfer relation
- the answer depends on the participant set, state, or detail inside one local span
- once the correct local span is found, the answer can be read directly or nearly directly
- the real difficulty is "find the local span first, then recover the local fact"

Choose this skill over other skills when:
Once the correct local span is found, the answer is largely constrained inside that span. In such cases, "local span localization + local fact recovery" is more primary than cross-segment aggregation, occurrence selection, or candidate-option elimination.

Typical question patterns:
- Who placed this item on the table?
- Who originally used these scissors?
- Who helped whom?
- Where did this object come from?
- Who said this sentence?
- Who participated in this local event?
- What exactly was the reward, number, or item name at that moment?
---

# Rules

Core route:
First locate the dominant bounded span. Once that span is reasonably stable, recover the missing detail from inside it or directly around it.

Action preferences:
- `text_retrieve`: use when the dominant bounded span is not stable yet.
- `interval_read`: use when a likely bounded span already exists and the next step is local fact recovery or local verification inside that span.
- `visual_retrieve`: use only when the bounded span is already stable and the remaining uncertainty is one directly visible fact.
- `finish`: use only when the local evidence already distinguishes among the options.

Priority rules:
1. If one bounded span could answer the question, do not keep doing broad retrieval after that span is already identifiable.
2. Once a useful anchor exists, the next step should usually move from `text_retrieve` to `interval_read`.
3. Use this route for local facts, local relations, participant state inside one span, source/destination, and local before/after chains that stay inside the same bounded span.
4. Local time words such as before, after, just now, or later do not automatically make the problem temporal-reference driven. If they still point to one bounded span, stay in this route.
5. If the options are discrete entities or objects, include option terms when that makes the local query more discriminative.
6. A relevant local window is not automatically the target window. Treat a window as stable only when it aligns with the asked action, relation, transfer, source, destination, state change, or before/after detail itself.
7. Do not switch to `interval_read` just because one plausible local clip appeared. If multiple nearby or same-topic local windows are still plausible, continue `text_retrieve` until the target bounded event is more clearly isolated.
8. If the bounded window is already mostly stable, the next retrieval must target one explicit missing local fact such as actor, source, destination, participant set, prior state, direct cause, or quoted statement.
9. Do not use `finish` until the asked local fact itself has been recovered. Related context, participant presence, or topical relevance is not enough.
10. For source/destination, handoff, help, carry, placement, previous-location, previous-state, and local-cause questions, require the concrete relation or state transition itself, not just mention of the same people or objects.

Common failure modes:
1. Stopping after finding a relevant span without actually recovering the asked fact.
2. Repeating broad retrieval even though the dominant bounded span is already visible.
3. Mistaking a local chain or local participant-set question for distributed evidence or temporal-reference resolution.
4. Treating a semantically related local clip as the answer window even though the asked action or relation is still missing.
5. Entering `interval_read` too early before the target local event has been isolated from nearby alternatives.
6. Finishing after recovering background context but before the asked actor, relation, source, destination, prior state, or cause has been directly resolved.

# Examples

### Example 1

Target Question: Where was the spare battery before Noah inserted it into the flashlight?
Candidate Options:
A: In the side pouch
B: In the desk drawer
C: In the backpack front pocket
D: In the plastic basket
Anchor Time: DAY3_19150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_19150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "The answer should come from one bounded local span around the battery insertion event. I first need to locate that span before checking the battery's immediate source.",
  "action": "text_retrieve",
  "query": "Noah flashlight battery insert spare battery source",
  "time_window": ["DAY1_00000000", "DAY3_19150000"]
}

### Example 2

Target Question: Where was the spare battery before Noah inserted it into the flashlight?
Candidate Options:
A: In the side pouch
B: In the desk drawer
C: In the backpack front pocket
D: In the plastic basket
Anchor Time: DAY3_19150000

## Round 2
Current Blackboard State:
>>> [DAY3_19120000 -> DAY3_19152000] Noah inserts a spare battery into the flashlight.
Search History:
- Round 1 | skill=bounded_evidence_skill | action=text_retrieve | query=Noah flashlight battery insert spare battery source | time_window=['DAY1_00000000', 'DAY3_19150000']

Response:
{
  "decision": "retrieve",
  "thought": "The dominant span is already stable. The next job is local recovery of the battery's source inside that bounded interval.",
  "action": "interval_read",
  "query": "battery source before insert pouch drawer backpack basket",
  "time_window": ["DAY3_19090000", "DAY3_19152000"]
}
