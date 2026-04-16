---
name: temporal_boundary_skill
description: A whole-problem route skill for questions whose answers depend on first establishing the correct temporal reference, boundary-correct occurrence, or relative order before the answer can be recovered. Use it for first or last questions, before or after reasoning, compared-to-first or compared-to-last questions, and order reconstruction. Do not use it when the main job is simply local fact recovery inside one bounded span, or when the answer depends mainly on broader semantic context across segments.
---

# Temporal Boundary Skill

## Rules

Core route:
First establish the temporal reference or candidate occurrence set. Only after the target occurrence or order relation is stable should the next step recover the fact inside or around it.

Skill-specific rules:
1. The main job is to determine the correct reference occurrence or order relation, not just to find one related event.
2. A relevant occurrence is not automatically the target occurrence. Keep separating candidate discovery from target confirmation.
3. If the temporal relation is still uncertain, the next step should continue clarifying the reference, boundary, or order relation rather than jump to local detail recovery.
4. Once the target occurrence is stable, shift from temporal selection to the missing fact inside or around that occurrence.
5. The common failure mode in this skill is treating a plausible candidate as the final reference too early.

## Examples

### Example 1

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
  "thought": "I first need the set of same-kind occurrences and must determine which one satisfies the required last relation.",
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
  "thought": "I now have candidate occurrences, but the target occurrence is not yet stable. The next step should clarify whether a later valid handover still exists.",
  "action": "window_retrieve",
  "query": "later valid blue folder handover after DAY3_174500 before anchor",
  "hypothesis_option": "",
  "time_window": ["DAY3_17462000", "DAY3_18300000"]
}}

### Example 2

Target Question: Who is missing this time compared with when we first started the puzzle?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_12462700

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_12462700: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This question requires a reference occurrence and a current comparison state. I should recover the first puzzle-start occurrence before trying to answer from the current scene.",
  "action": "global_retrieve",
  "query": "start puzzle first begin puzzle people together",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_12462700"]
}}

