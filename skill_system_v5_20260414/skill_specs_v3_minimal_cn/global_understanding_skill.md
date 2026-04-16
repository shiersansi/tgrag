---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on distributed evidence across multiple segments or on broader semantic context rather than one bounded local range. Use it for plans, intentions, preferences, habits, repeated behaviors, discussion conclusions, broad themes, distributed statement verification, and aggregation questions. Do not use it when one dominant local region already contains the decisive evidence, or when the main job is to first determine a boundary-correct occurrence.
---

# Global Understanding Skill

## Rules

Core route:
Accumulate enough distributed support before committing to a conclusion. Treat broader semantic context as the main target, not one locally relevant clip.

Skill-specific rules:
1. Start from broad coverage when the answer depends on distributed support or broader semantic context.
2. If the current evidence still comes from only one segment or one narrow cluster, keep improving global coverage or global discrimination.
3. For plans, intentions, preferences, and discussion conclusions, do not collapse the problem into a local route merely because one dialogue span looks relevant.
4. Shift to local confirmation only when the global judgment is already mostly stable and one small local blocker still remains.
5. The common failure mode in this skill is treating one relevant segment as a global conclusion. The next step should ask what broader support is still missing.

## Examples

### Example 1

Target Question: What are they mainly preparing for next week?
Candidate Options:
A: a sports competition
B: a flower workshop
C: a coding interview
D: a cooking livestream
Anchor Time: DAY2_14150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_14150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is a broader preparation question, so I should begin with distributed evidence instead of trying to answer from one local clip.",
  "action": "global_retrieve",
  "query": "prepare next week activity plan materials arrangement discuss",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_13300000 -> DAY2_13330000] People discuss flowers, vases, postcards, and outdoor collection.
>>> [DAY2_14000000 -> DAY2_14040000] They mention pressing petals and preparing flower-related materials.
Search History:
- Round 1 | skill=global_understanding_skill | action=global_retrieve | query=prepare next week activity plan materials arrangement discuss | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{{
  "thought": "The support is now distributed across multiple segments and points to the same overall preparation pattern. Another round is unlikely to change the ranking.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}

### Example 2

Target Question: What mineral water does Shure like to drink?
Candidate Options:
A: Nongfu Spring
B: Yibao
C: Baisui Mountain
D: Binglu
Anchor Time: DAY3_20264300

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_20264300: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is a preference question, so I should preserve broader semantic context instead of assuming one anchor-local dialogue span will be sufficient.",
  "action": "global_retrieve",
  "query": "Shure drink mineral water preference brand favorite Yibao",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_20264300"]
}}

