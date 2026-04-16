---
name: temporal_boundary_skill
description: A whole-problem route skill for questions that require selecting the correct occurrence under a temporal boundary or reference condition from multiple same-kind candidates. Use it when the answer depends on first, last, earliest, latest, previous, next, before, or after style occurrence comparison, or when a reference anchor must be found before recovering the detail inside the selected occurrence.
---

# Temporal Boundary Skill

## 1. Core Route

First determine the temporal boundary or temporal reference that the question truly depends on. Then recover the comparable same-kind occurrences and decide which occurrence satisfies that boundary. If the question ultimately asks not only which occurrence it is, but also a detail inside that occurrence or an immediate before-or-after result around it, continue recovering that local fact after the correct occurrence is selected.

This skill may execute **at most 5 actions** in total.

## 2. Available Actions

- `global_retrieve`
  - Use it to recover the temporal reference, reference event, inclusion condition, or exclusion condition.
  - Use it to improve global coverage of same-kind occurrences.
  - Prefer it when the comparison set is still unclear or the temporal reference is still missing.

- `window_retrieve`
  - Use it to verify a boundary around a known anchor, reference point, or candidate occurrence.
  - Use it to check whether there is still a better candidate on one side of the boundary.
  - Use it to recover the missing local fact once the correct occurrence is already established.

- `visual_retrieve`
  - Use it only when the correct occurrence is already mostly stable and the remaining uncertainty is mainly one visible detail.
  - It does not replace reference recovery, candidate recovery, or boundary comparison.

- `finish`
  - Use it only when the temporal reference, candidate set, boundary decision, and any required internal detail are already sufficiently supported.

## 3. Core Rules

1. First define the candidates, then judge the temporal boundary.  
   First determine what counts as a comparable same-kind occurrence for this question, and only then decide which one satisfies the required temporal boundary relation or its equivalent expression. A related event that is temporally close to the reference point is not automatically the answer.

2. If the temporal reference is still unclear, recover the reference first.  
   When the reference anchor, reference event, inclusion condition, or exclusion condition is still unclear, do not rush into comparison. Recover the time reference that the question actually depends on first.

3. If same-kind occurrence coverage is still incomplete, recover more coverage first.  
   When there are not yet enough same-kind occurrences, or it is still unclear which occurrences belong to the comparison set, do not conclude too early that one current candidate already satisfies the boundary.

4. Boundary verification must make progress rather than repeat itself.  
   Each additional retrieval round should do at least one of the following:
   - recover a new same-kind occurrence
   - check a boundary direction that has not yet been checked
   - rule out a remaining competing candidate
   - recover one genuinely missing fact inside the selected occurrence

5. If the previous round already used the same query and the same time window, repeating them again is invalid.  
   Do not keep testing the same candidate in the same range with the same kind of check.

6. Do not switch to local detail recovery too early.  
   As long as the main uncertainty is still which occurrence satisfies the required boundary, keep solving the boundary problem first instead of prematurely filling in internal details of one occurrence.

7. If the correct occurrence is already mostly established but the question still asks for a detail inside it or an immediate before-or-after result around it, do not finish yet.  
   Recover that local fact around the selected occurrence instead of continuing broad temporal comparison.

8. Interpret the temporal boundary from question meaning rather than surface wording alone.  
   The actual boundary may depend on tense, reference structure, inclusion conditions, and exclusion conditions. Do not mechanically treat the nearest related event to the anchor as the answer.

9. Distinguish real event time from narrated, recalled, or reported time.  
   If a memory mentions a past event, that does not mean the event happened at the current memory timestamp. Do not confuse discussed past events with the current occurrence.

10. If no new competing candidate is found and the remaining uncertainty is no longer about boundary selection, stop broad boundary search.  
    At that point, either recover the remaining local fact inside the selected occurrence or finish.

11. Use `finish` only when all of the following are true:
    - the temporal reference is clear
    - the comparison set is sufficiently clear
    - the correct occurrence under the required boundary has been established
    - if the question asks for an internal detail, that detail has also been recovered
    - another round would mainly repeat the same comparison without adding useful evidence

12. Do not `finish` in any of the following cases:
    - it is still unclear whether the current occurrence should be included or excluded
    - real time and narrated time are still conflated
    - only one related occurrence has been found but the question still fundamentally requires comparison
    - the selected occurrence is known but the asked detail is still missing

## 4. Response Style

The executor should output exactly one decision per round.

Use this format:

{{
  "thought": "Briefly explain what temporal information is still missing, why this step moves the problem forward, and what the next step should verify or recover.",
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

## 5. Worked Example

### Example 1

Target Question: Who unlocked the supply cabinet first?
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
  "thought": "The core task is to find the earliest occurrence among multiple same-kind cabinet-unlock events, so I should first recover broad candidate coverage.",
  "action": "global_retrieve",
  "query": "unlock supply cabinet open key storage room take tools",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_18000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_10150000 -> DAY1_10162000] Emma unlocks the supply cabinet and takes out cleaning tools.
>>> [DAY1_16400000 -> DAY1_16412000] Noah unlocks the same cabinet and removes a cable box.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=unlock supply cabinet open key storage room take tools | time_window=['DAY1_00000000', 'DAY2_18000000']

Response:
{{
  "thought": "There are already same-kind candidates, but the earliest boundary is not yet secure. I need to check whether any earlier valid cabinet-unlock occurrence exists before Emma.",
  "action": "window_retrieve",
  "query": "earlier valid supply cabinet unlock before Emma",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_10162000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_10150000 -> DAY1_10162000] Emma unlocks the supply cabinet and takes out cleaning tools.
>>> [DAY1_16400000 -> DAY1_16412000] Noah unlocks the same cabinet and removes a cable box.
No earlier valid cabinet-unlock event is found before Emma.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=unlock supply cabinet open key storage room take tools | time_window=['DAY1_00000000', 'DAY2_18000000']
- Round 2 | skill=temporal_boundary_skill | action=window_retrieve | query=earlier valid supply cabinet unlock before Emma | time_window=['DAY1_00000000', 'DAY1_10162000']

Response:
{{
  "thought": "The earliest valid occurrence is now established, and another comparison round would only repeat the same boundary check.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "A",
  "time_window": ["", ""]
}}

### Example 2

Target Question: What did they do right after the last time Olivia handed me the blue folder?
Candidate Options:
A: Checked the seating chart
B: Started cleaning the table
C: Went downstairs
D: Opened the supply box
Anchor Time: DAY3_18300000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_18300000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "I cannot answer from the anchor neighborhood alone. I first need the same-kind occurrences of Olivia handing me the blue folder and must determine which one satisfies the required boundary.",
  "action": "global_retrieve",
  "query": "Olivia hand me blue folder give pass document",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_18300000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_11400000 -> DAY2_11412000] Olivia hands me the blue folder near the printer table.
>>> [DAY3_17450000 -> DAY3_17462000] Olivia hands me the blue folder outside the meeting room.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=Olivia hand me blue folder give pass document | time_window=['DAY1_00000000', 'DAY3_18300000']

Response:
{{
  "thought": "There are now multiple same-kind occurrences, but I still need to verify whether the DAY3 handover is the correct last valid occurrence. If it is, the next step should recover what happened immediately after it.",
  "action": "window_retrieve",
  "query": "later valid blue folder handover after DAY3_174500 before anchor",
  "hypothesis_option": "",
  "time_window": ["DAY3_17462000", "DAY3_18300000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY2_11400000 -> DAY2_11412000] Olivia hands me the blue folder near the printer table.
>>> [DAY3_17450000 -> DAY3_17462000] Olivia hands me the blue folder outside the meeting room.
No later valid folder-handover occurrence is found before the anchor.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=Olivia hand me blue folder give pass document | time_window=['DAY1_00000000', 'DAY3_18300000']
- Round 2 | skill=temporal_boundary_skill | action=window_retrieve | query=later valid blue folder handover after DAY3_174500 before anchor | time_window=['DAY3_17462000', 'DAY3_18300000']

Response:
{{
  "thought": "The final valid handover occurrence is established, but the question asks what happened after that occurrence, so I should now recover the local follow-up rather than finish.",
  "action": "window_retrieve",
  "query": "after hand blue folder discuss seating chart clean table downstairs open supply box",
  "hypothesis_option": "",
  "time_window": ["DAY3_17450000", "DAY3_18050000"]
}}

## Round 4
Current Blackboard State:
>>> [DAY3_17450000 -> DAY3_17462000] Olivia hands me the blue folder outside the meeting room.
>>> [DAY3_17462000 -> DAY3_17510000] They check the seating chart together right after that.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=Olivia hand me blue folder give pass document | time_window=['DAY1_00000000', 'DAY3_18300000']
- Round 2 | skill=temporal_boundary_skill | action=window_retrieve | query=later valid blue folder handover after DAY3_174500 before anchor | time_window=['DAY3_17462000', 'DAY3_18300000']
- Round 3 | skill=temporal_boundary_skill | action=window_retrieve | query=after hand blue folder discuss seating chart clean table downstairs open supply box | time_window=['DAY3_17450000', 'DAY3_18050000']

Response:
{{
  "thought": "The correct boundary occurrence is established and the immediate follow-up action has also been recovered, so the answer is now stable.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "A",
  "time_window": ["", ""]
}}
