---
name: temporal_boundary_skill
description: A whole-problem route skill for questions that require selecting the correct occurrence under a temporal boundary or reference condition from multiple same-kind candidates. Use it when the answer depends on first, last, earliest, latest, previous, next, before, or after style occurrence comparison, or when a reference anchor must be found before recovering the detail inside the selected occurrence.
---

# Temporal Boundary Skill

## 1. Core Route

**First clarify the temporal boundary or temporal reference. Then recover the comparable same-kind occurrences, establish which occurrence satisfies the boundary, and only after that recover any missing detail inside the selected occurrence.**

This skill may execute **at most 5 actions** in total.

## 2. Decision Priorities

Before choosing the next action, first decide what is currently missing most.

### Missing temporal reference

- It is still unclear what the comparison is relative to.
- The reference anchor, reference event, or exclusion condition is still missing.
- Preferred action: usually `global_retrieve`

### Missing candidate occurrence coverage

- There are not yet enough same-kind occurrences to compare.
- Or it is still unclear which occurrences belong to the comparison set.
- Preferred action: usually `global_retrieve`

### Missing temporal comparison result

- Candidate occurrences already exist.
- But it is still unclear which one is earliest, latest, previous, next, before-anchor, after-anchor, or otherwise satisfies the required boundary.
- Preferred action: usually `window_retrieve`

### Missing local fact inside the selected occurrence

- The correct boundary event is already mostly established.
- But the question still asks for a person, location, action detail, discussion content, state, or immediate result inside that selected occurrence.
- Preferred action: `window_retrieve`
- Use `visual_retrieve` only if the remaining ambiguity is mainly one visible detail.

### Evidence is sufficient

- The temporal boundary is clear.
- The correct occurrence has been established.
- If the question also asks for an internal detail, that detail has already been recovered.
- Preferred action: `finish`

## 3. Range Control Rules

### Use `global_retrieve`

Use it when:

- the temporal reference is still unclear
- the reference anchor is still missing
- the same-kind candidate set is still too incomplete to compare

This is the usual way to recover the distribution of comparable events across time.

### Use `window_retrieve`

Use it when:

- a useful anchor or candidate range already exists
- the next step is to compare candidates relative to that anchor or boundary
- or the correct occurrence is already chosen and the remaining gap is inside that occurrence

Typical uses:

- check whether an earlier valid candidate still exists
- check whether a later valid candidate still exists
- verify whether the current occurrence should be excluded
- recover the asked fact inside the selected occurrence

Do not keep repeating the same boundary verification. Once the relevant side of the boundary has been checked, either check the remaining unchecked side, recover the asked detail, or finish.

### Boundary progress rule

When the question still depends on selecting the correct occurrence under a temporal boundary, do not switch to recovering internal details too early.

At the same time, boundary verification must be **progressive rather than repetitive**:

- each additional retrieval should do one of these things:
  - expand candidate coverage
  - check an unchecked side of the boundary
  - rule out a remaining competing candidate
- if the previous round already used the same query and the same time window, repeating them again is invalid
- do not keep re-verifying the same boundary condition over the same candidate without adding new information
- if no new competing candidate is found and the remaining uncertainty is no longer about boundary selection, stop boundary search and either recover the missing internal detail or `finish`
- interpret the boundary from the question meaning, not from the surface time word alone
- for `last` / `previous` / `next` / `before` / `after` style questions, do not treat the nearest candidate to the anchor as the answer until it is clear what the comparison set is, what should be included or excluded, and whether the current candidate actually satisfies that boundary

### Use `visual_retrieve`

Use it only when:

- the correct boundary occurrence is already mostly stable
- the remaining uncertainty is one visible detail inside that occurrence
- text evidence cannot resolve it

## 4. Important Principles

1. Do not finish after finding only one related occurrence if the question still requires comparison.
2. Do not treat a near-anchor occurrence as the answer unless the required boundary has actually been established.
3. Distinguish real event time from narrated or recalled time. A remembered or reported past event is not the same as the time when it is being mentioned.
4. If the question still asks what happened in the selected occurrence, temporal comparison remains primary until that correct occurrence is chosen.
5. Do not finish after selecting the occurrence if the asked local detail is still missing; instead, recover that local fact inside the selected occurrence rather than continuing broad temporal comparison.
6. First define which same-kind occurrences are valid candidates for this question. Only then compare first, last, previous, next, before, or after. A temporally nearby related event is not enough unless it belongs to that candidate set.

## 5. Query-Writing Rules

When the reference or candidate set is missing:

- query the core event type first
- prefer action + object + participants + scene cues
- do not inject one answer option too early

When the comparison result is missing:

- query the current comparison gap directly
- first verify the event type, inclusion condition, or exclusion condition that the boundary depends on
- use observable event words, object words, action words, and state/result words rather than abstract validation phrases alone
- for example: earlier valid candidate, later valid candidate, previous occurrence, next occurrence, exclusion of the current occurrence, or anchor-relative occurrence

When the correct occurrence is already established and only the detail is missing:

- query only the missing detail inside that occurrence
- do not keep querying the whole boundary event in general

## 6. Finish Rule

Use `finish` only when all of the following are true:

- the temporal reference is clear
- the comparison set is sufficiently clear
- the correct occurrence under the required boundary is established
- if the question asks for an internal detail, that detail is also recovered
- another retrieval round would mainly repeat the same comparison

Hard constraints:

- do not finish while it is still unclear whether the current occurrence should be included or excluded
- do not finish while real time and narrated time are still conflated
- do not finish after selecting the occurrence if the asked local detail is still missing
- do not finish just because one candidate is nearest to the anchor, if it is still unclear whether that candidate belongs to the comparison set required by the question

## 7. Response Style

The executor should output exactly one decision per round.

Use this format:

{{
  "thought": "Briefly explain what temporal gap is currently missing, why this range is appropriate, and what the next step should verify or recover.",
  "action": "global_retrieve" | "window_retrieve" | "visual_retrieve" | "finish",
  "query": "dense keywords only, or empty string for finish",
  "hypothesis_option": "",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

Additional rules:

- If action = `finish`, output:
  - `"query": ""`
  - `"time_window": ["", ""]`
- The query must be dense keywords, not a natural-language question.

## 8. Worked Examples

The examples below are **synthetic**. They are not from the benchmark.

### Example 1

Target Question: Who unlocked the storage cabinet first?
Candidate Options:
A: Emma
B: Noah
C: Liam
D: Iris
Anchor Time: DAY2_18000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_18000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This question requires occurrence comparison across time, so I first need broad candidate coverage for same-kind storage-cabinet unlock events.",
  "action": "global_retrieve",
  "query": "unlock storage cabinet key open door tools room",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_18000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_10150000 -> DAY1_10162000] [Episodic]
Emma unlocks the storage cabinet and takes out cleaning tools.
>>> [DAY1_16400000 -> DAY1_16412000] [Episodic]
Noah unlocks the same storage cabinet and removes a cable box.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=unlock storage cabinet key open door tools room | time_window=['DAY1_00000000', 'DAY2_18000000']

Response:
{{
  "thought": "I already have candidates, but the earliest boundary is not yet secure. I should check whether any valid earlier cabinet-unlock event exists before Emma's occurrence.",
  "action": "window_retrieve",
  "query": "earlier storage cabinet unlock before Emma valid same event",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_10162000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_10150000 -> DAY1_10162000] [Episodic]
Emma unlocks the storage cabinet and takes out cleaning tools.
>>> [DAY1_16400000 -> DAY1_16412000] [Episodic]
Noah unlocks the same storage cabinet and removes a cable box.
No earlier valid cabinet-unlock event is found before Emma.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=unlock storage cabinet key open door tools room | time_window=['DAY1_00000000', 'DAY2_18000000']
- Round 2 | skill=temporal_boundary_skill | action=window_retrieve | query=earlier storage cabinet unlock before Emma valid same event | time_window=['DAY1_00000000', 'DAY1_10162000']

Response:
{{
  "thought": "The earliest valid occurrence is now established, and another comparison round would only repeat the same boundary check.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "A",
  "time_window": ["", ""]
}}

### Example 2

Target Question: What did we do right after the last time Emma handed me the blue folder?
Candidate Options:
A: We checked the seating chart
B: We started wiping the table
C: We went downstairs
D: We opened the supply box
Anchor Time: DAY3_18300000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_18300000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "I first need the comparable handover occurrences for Emma giving me the blue folder, because the question depends on selecting the correct last occurrence before recovering what happened after it.",
  "action": "global_retrieve",
  "query": "Emma hand me blue folder give pass document",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_18300000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_11100000 -> DAY2_11112000] [Episodic]
Emma hands me a blue folder near the printer.
>>> [DAY3_17580000 -> DAY3_17592000] [Episodic]
Emma gives me the blue folder beside the meeting table.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=Emma hand me blue folder give pass document | time_window=['DAY1_00000000', 'DAY3_18300000']

Response:
{{
  "thought": "The candidate set now exists. I should verify that the DAY3 handover is the last valid occurrence before the current reference point, and then recover what happened immediately after that selected occurrence.",
  "action": "window_retrieve",
  "query": "last blue folder handover before current valid occurrence after what happened",
  "hypothesis_option": "",
  "time_window": ["DAY3_17580000", "DAY3_18300000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY3_17580000 -> DAY3_17592000] [Episodic]
Emma gives me the blue folder beside the meeting table.
>>> [DAY3_17592000 -> DAY3_18003000] [Episodic]
Right after that, we check the seating chart together.
No later valid blue-folder handover occurs before DAY3_18300000.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=Emma hand me blue folder give pass document | time_window=['DAY1_00000000', 'DAY3_18300000']
- Round 2 | skill=temporal_boundary_skill | action=window_retrieve | query=last blue folder handover before current valid occurrence after what happened | time_window=['DAY3_17580000', 'DAY3_18300000']

Response:
{{
  "thought": "The correct last occurrence is established, and the immediate afterward action is already recovered inside that selected occurrence.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "A",
  "time_window": ["", ""]
}}
