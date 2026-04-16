---
name: temporal_boundary_skill
description: A whole-problem route skill for questions whose answers depend on choosing the boundary-correct occurrence, temporal reference, or relative order before the answer can be recovered. Use it for first or last style questions, before or after reasoning, comparison against an earlier or later occurrence, and order reconstruction. It is also the right route when the system must first identify the correct reference occurrence and only then recover a local fact inside or around that occurrence.
---

# Temporal Boundary Skill

## Rules

Core route:
First recover the correct temporal reference or candidate occurrence set. Then determine which occurrence satisfies the required boundary, order, or temporal relation. Only after the boundary-correct occurrence is established should the next step recover any local fact inside or around that occurrence.

Skill-specific rules:
1. The central job of this skill is not just to find a relevant event, but to find the boundary-correct event.
2. When the question is first, last, before, after, previously, originally, compared to first, or compared to last, the next step should prioritize clarifying the temporal reference or candidate occurrence set before trying to answer local details.
3. The first relevant hit is not yet the answer. After a candidate occurrence appears, the next step should usually test whether an earlier, later, or more correct competing occurrence still exists.
4. When a candidate occurrence already exists, the next step should normally do one of these jobs:
   - verify the relevant temporal side of that candidate
   - compare it against another candidate occurrence
   - recover the local fact only after the boundary-correct occurrence is already stable
5. If the question asks for a fact such as who, what, where, or what happened after the last or first time something occurred, do not merge boundary selection and local fact recovery into one step. First stabilize the target occurrence, then recover the local fact around it.
6. For questions comparing current versus first or current versus last, the next step should keep both the reference occurrence and the comparison occurrence conceptually separate. Do not answer from only one side of the comparison.
7. For order questions, the next step should recover or verify the relative positions of all required items rather than answer from a single early partial ordering clue.
8. When the boundary is still uncertain, the query should continue targeting occurrence identity, reference alignment, or temporal-side verification rather than jump early to a local actor or object detail.
9. When the boundary is already stable, the next step should stop re-searching the temporal phrase itself and instead recover the missing local fact inside or around the established occurrence.
10. The most common failure mode in this skill is stopping after a relevant candidate appears without adequately checking the temporal side that matters. The next step should explicitly reduce that boundary uncertainty.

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
  "thought": "This question cannot be solved from the anchor neighborhood alone. I first need the same-kind occurrences of Olivia handing me the blue folder and must determine which one satisfies the required last relation.",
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
  "thought": "There are now multiple same-kind occurrences. Before recovering the follow-up action, I need to verify whether the DAY3 handover is really the correct last valid occurrence.",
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
  "thought": "The boundary-correct occurrence is now stable. The next missing step is no longer boundary verification but the local follow-up after that occurrence.",
  "action": "window_retrieve",
  "query": "after hand blue folder discuss seating chart clean table downstairs open supply box",
  "hypothesis_option": "",
  "time_window": ["DAY3_17450000", "DAY3_18050000"]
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
  "thought": "This question requires a reference occurrence and a current comparison state. I should first recover the early puzzle-start occurrence rather than answer from the current scene alone.",
  "action": "global_retrieve",
  "query": "start puzzle first begin puzzle people together",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_12462700"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_12190000 -> DAY1_12230000] Emma, Leo, and Nora begin the puzzle together.
Search History:
- Round 1 | skill=temporal_boundary_skill | action=global_retrieve | query=start puzzle first begin puzzle people together | time_window=['DAY1_00000000', 'DAY1_12462700']

Response:
{{
  "thought": "The reference occurrence is now found, but the question is a comparison against the current occurrence. The next step should recover the current participant set rather than answer from the reference side only.",
  "action": "window_retrieve",
  "query": "current puzzle who present now compare reference",
  "hypothesis_option": "",
  "time_window": ["DAY1_12390000", "DAY1_12462700"]
}}
