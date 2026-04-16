---
name: bounded_evidence_skill
description: Use this skill when the answer mainly depends on one dominant bounded evidence span. The main job is to locate that span and then recover the needed detail, relation, participant state, source, destination, or local before/after chain inside it. Do not use it when the answer requires integrating evidence across multiple separated segments, or when the main job is to first resolve the correct temporal reference, occurrence, boundary, or comparison target.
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
5. If the options are discrete entities, roles, objects, reasons, or plans, include option terms when that makes the local query more discriminative.

Option-aware verification:
1. After locating the bounded span, do not stop at "this span seems relevant." Use the local evidence to test which options are supported and which competing options are weakened.
2. For `why`, `plan`, `preference`, `responsibility`, `future action`, and local intention questions, do not finish from one partially relevant clue. Check whether the current span actually separates the leading options.
3. If two or more options still fit the current local evidence, another retrieval is needed. Prefer the next retrieval that most directly separates those live candidates.
4. If a local span strongly supports one option but leaves the strongest competitor untested, the next step should usually verify the competitor before `finish`.

Common failure modes:
1. Stopping after finding a relevant span without actually recovering the asked fact.
2. Repeating broad retrieval even though the dominant bounded span is already visible.
3. Mistaking a local chain or local participant-set question for distributed evidence or temporal-reference resolution.
4. Treating "one locally relevant clue" as enough even though multiple options still remain plausible.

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
