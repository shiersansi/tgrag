---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on distributed evidence across multiple separated segments or on broader semantic context rather than one bounded local range. Use it for overall meaning, plans, intentions, preferences, habits, repeated behaviors, discussion conclusions, broad themes, distributed statement verification, and counting or aggregation questions. Do not use it when one dominant local region already contains the decisive evidence, or when the main job is to first choose the boundary-correct occurrence among multiple same-kind events.
---

# Global Understanding Skill

## Rules

Core route:
Accumulate distributed support before committing to a conclusion. The main job is to build a cross-segment judgment, not to answer from one locally relevant clip.

Action preferences:
- `text_retrieve`: use when the current support is still sparse, one-sided, or confined to one segment or one narrow cluster.
- `interval_read`: use only after a broadly correct global judgment already exists and one remaining local blocker still needs confirmation inside a small local window.
- `visual_retrieve`: use only when the remaining uncertainty has collapsed to one visible fact inside an already well-supported broader judgment.
- `finish`: use only when the current evidence is enough to rank the options without needing another supporting, refuting, or counting segment.

Skill-specific rules:
1. This skill is for problems whose main bottleneck is broader semantic synthesis or multi-segment support, not one local fact lookup.
2. If the current evidence still comes from only one segment or one narrow cluster, the next step should usually continue improving global coverage or global discrimination.
3. The next step should not just search for something more topically related. It should add one of the following:
   - another supporting segment
   - a segment that separates close candidate options
   - a segment that refutes a tempting but weaker alternative
   - a segment that closes an aggregation or counting gap
4. For overall meaning, preference, habit, repeated-behavior, plan, intention, or discussion-conclusion questions, do not collapse the problem into a local route merely because one dialogue span looks relevant.
5. For counting or aggregation questions, keep recovering missing contributing segments rather than treating one partial hit as the full answer.
6. For statement-verification, not-correct, except, or elimination-style questions, compare the options against distributed evidence and look for both support and refutation. Do not rely on one convenient mention if the question still has broader uncertainty.
7. If broad evidence already points to one answer but one decisive local fact still blocks the final ranking, the next step may switch to `interval_read` on a small local window. Until then, keep the problem global.
8. The most common failure mode in this skill is stopping after one semantically relevant segment and treating it as a global conclusion. Ask what broader support is still missing.
9. If repeated broad retrieval is not improving discrimination, change the retrieval angle: search the contrast among options, the repeated pattern, the missing aggregation unit, or the strongest alternative explanation.
10. Finishing is justified only when the current evidence is genuinely enough to distinguish among the options, not merely enough to sound plausible.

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

Target Question: Which statement is not correct according to the video?
Candidate Options:
A: They discussed flower arranging materials more than once.
B: They only talked about food and never about craft materials.
C: They mentioned postcards and vases during preparation.
D: They discussed collecting items outdoors.
Anchor Time: DAY2_14150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_14150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is a distributed statement-verification problem. I should first recover broad preparation evidence rather than trust one local clip.",
  "action": "global_retrieve",
  "query": "flower preparation materials postcards vases outdoor collect",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_13300000 -> DAY2_13330000] People discuss flowers, vases, postcards, and outdoor collection.
>>> [DAY2_14000000 -> DAY2_14040000] They mention pressing petals and preparing flower-related materials.
Search History:
- Round 1 | skill=global_understanding_skill | action=global_retrieve | query=flower preparation materials postcards vases outdoor collect | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{{
  "thought": "The distributed evidence now supports A, C, and D while contradicting B. The ranking is stable enough to finish.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
