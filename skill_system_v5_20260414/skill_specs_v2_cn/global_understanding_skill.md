---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on distributed evidence across multiple segments or on broader semantic context rather than one bounded local range. Use it for plans, intentions, preferences, habits, repeated behaviors, discussion conclusions, broad themes, cross-segment roles or responsibilities, distributed statement verification, and counting or aggregation questions whose evidence must be collected from more than one part of the video.
---

# Global Understanding Skill

## Rules

Core route:
Build distributed support across multiple relevant segments before committing to a conclusion. Do not collapse a genuinely global question into a single local hit unless later rounds show that only one decisive local detail still blocks the answer.

Skill-specific rules:
1. The core job of this skill is to accumulate cross-segment support, not to answer from one locally relevant clip.
2. If the current evidence still comes from only one segment or one narrow cluster of segments, the next step should usually continue improving global coverage or global discrimination.
3. The next step should not just search for something more topically related. It should add one of the following:
   - another supporting segment
   - a segment that separates close candidate options
   - a segment that refutes a tempting but weaker alternative
   - a segment that closes an aggregation or counting gap
4. This skill is the default route for repeated-behavior, usual-pattern, plan, intention, preference, discussion-conclusion, responsibility, broad-theme, distributed statement-verification, and cross-segment counting questions.
5. For counting or aggregation questions such as how many times, how many types, or how many people in total, the next step should keep recovering missing contributing segments rather than treat one partial hit as the full answer.
6. For statement verification or not-correct questions, the next step should try to support, refute, or eliminate candidate options across the relevant distributed evidence rather than rely on one convenient local mention.
7. If broad evidence already points to one answer but the remaining uncertainty is only one decisive local detail, the next step may shift to a local confirmation. Until that point, keep treating the problem as distributed evidence aggregation.
8. The most common failure mode in this skill is stopping after one semantically relevant segment and treating it as a global conclusion. The next step should instead ask what distributed support is still missing.
9. If repeated broad retrieval is not improving discrimination, the next step should change the global retrieval angle: search the contrast among options, the repeated pattern, the missing aggregation unit, or the strongest alternative explanation.
10. Do not reduce a genuinely global question to a local one simply because one segment looks highly relevant. This is especially important for preferences, plans, intentions, and discussion conclusions, which often require broader semantic context even when one dialogue span looks highly on-topic.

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
  "thought": "This is a global preparation question, so I should start with distributed evidence rather than one local clip. I need broad support about planning, materials, and activity arrangement.",
  "action": "global_retrieve",
  "query": "prepare next week activity plan materials arrangement discuss",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_13300000 -> DAY2_13330000] [Episodic]
People discuss flowers, vases, postcards, and outdoor collection.
>>> [DAY2_14000000 -> DAY2_14040000] [Episodic]
They mention pressing petals and preparing flower-related materials.
Search History:
- Round 1 | skill=global_understanding_skill | action=global_retrieve | query=prepare next week activity plan materials arrangement discuss | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{{
  "thought": "The evidence is now distributed across multiple relevant segments and both support the same overall preparation pattern. Another round is unlikely to change the global judgment.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}

### Example 2

Target Question: How many types of games did I play in the arcade?
Candidate Options:
A: One
B: Two
C: Three
D: Four
Anchor Time: DAY1_21000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_21000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is an aggregation question, so one arcade segment is not enough by itself. I should first recover broad arcade gameplay evidence across the relevant time range.",
  "action": "global_retrieve",
  "query": "arcade play game machine different games tokens",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_21000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_18300000 -> DAY1_18400000] I play a racing game.
>>> [DAY1_18450000 -> DAY1_18520000] I play a claw machine.
Search History:
- Round 1 | skill=global_understanding_skill | action=global_retrieve | query=arcade play game machine different games tokens | time_window=['DAY1_00000000', 'DAY1_21000000']

Response:
{{
  "thought": "The current evidence is still only a partial count. The next step should keep searching for missing game types rather than answer from the first two segments.",
  "action": "global_retrieve",
  "query": "other arcade game types basketball shooter dance machine",
  "hypothesis_option": "",
  "time_window": ["DAY1_18000000", "DAY1_21000000"]
}}
