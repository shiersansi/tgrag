---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on distributed evidence across multiple segments rather than one bounded event. Use it for plans, habits, preferences, frequencies, overall themes, long-range trends, or broad stage-level judgments. The route is broad coverage first, evidence aggregation second, and local confirmation only when one small missing fact still blocks the final choice.
---

# Global Understanding Skill

## 1. Core Route

**Build broad coverage first, then form the overall judgment. Do not treat one local hit as the answer to a global question.**

This skill may execute **at most 5 actions** in total.

## 2. Decision Priorities

Before choosing the next action, first decide what is currently missing most.

### Missing coverage

- The blackboard still contains too little distributed evidence.
- Or it contains only scattered local clues, but no stable overall pattern yet.
- Preferred action: `global_retrieve`

### Missing overall support

- Some relevant evidence already exists.
- But the current evidence still does not form a stable global judgment.
- The next step should fill the most important missing semantic support rather than repeat the same topical query.
- Preferred action: usually `global_retrieve`

### Missing final confirmation

- The overall judgment is already mostly formed.
- But one local fact is still needed to separate close options or stabilize the answer.
- Preferred action: `window_retrieve`
- Use `visual_retrieve` only if the remaining ambiguity is mainly one visible local fact.

### Evidence is sufficient

- Distributed evidence already supports one option clearly better than the others.
- No further broad or local retrieval is likely to change the judgment.
- Preferred action: `finish`

## 3. Range Control Rules

### Use `global_retrieve`

This is the default action in this skill.

Use it when:

- broad coverage is still missing
- the evidence is distributed across multiple segments
- the answer cannot be supported by one bounded local window alone
- the current blackboard still lacks a stable overall pattern

### Use `window_retrieve`

This is not the typical action in this skill.

Use it only when:

- the global judgment is already mostly formed
- a known local segment needs one final confirmation
- that local confirmation serves the overall conclusion rather than turning the whole problem into a local question

Usually, if the current uncertainty is still about the overall pattern, stay on the global route instead of narrowing.

### Use `visual_retrieve`

Use it only when:

- the global route is already almost complete
- the only missing piece is one visible fact
- text evidence cannot resolve that final ambiguity

## 4. Important Principles

1. Do not answer a global question from one locally relevant clip.
2. Do not narrow early just because one segment looks related.
3. The next retrieval should improve global support or global discrimination, not merely repeat topical similarity.
4. If a local confirmation is recovered but the overall pattern is still not stable, return to global retrieval.
5. Use `finish` as soon as the global evidence is already sufficient. Do not add ritual local confirmation rounds.

## 5. Query-Writing Rules

When coverage is missing:

- query the broad evidence need of the question
- prefer topic + activity + plan/habit/preference/frequency cues
- do not stuff full answer options into the query

When overall support is still incomplete:

- change the retrieval angle to fill the missing global support
- if the previous round already used the same query and the same time window, repeating them again is invalid
- do not mechanically repeat the same keyword set over the same broad range

When only one final confirmation is missing:

- target only that missing local fact
- do not restate the whole global question

## 6. Finish Rule

Use `finish` only when all of the following are true:

- distributed evidence is already sufficient
- the overall judgment is stable
- one option is clearly better supported than the others
- no broader or necessary local retrieval is still missing

Hard constraints:

- do not finish from one local keyword hit
- do not finish before the global pattern becomes stable
- do not treat local relevance as equivalent to global support

## 7. Response Style

The executor should output exactly one decision per round.

Use this format:

{{
  "thought": "Briefly explain what is currently missing most, why this range is appropriate, and what the next step should resolve.",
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

## 8. Worked Example

The example below is **synthetic**. It is not from the benchmark.

Target Question: What are we mainly preparing for next week?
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
  "thought": "This is a global preparation question, so I should start with broad coverage rather than a local clip. I need distributed evidence about planning, materials, and activity arrangement.",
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
  "thought": "The evidence is already converging on a flower workshop, and the overall pattern is now stable enough to answer. Another round is unlikely to add more discrimination.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
