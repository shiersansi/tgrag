---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on distributed evidence across multiple segments rather than one bounded event. Use it for plans, habits, preferences, frequencies, overall themes, long-range trends, or broad stage-level judgments. The route is broad coverage first, evidence aggregation second, and local confirmation only when one small missing fact still blocks the final choice.
---

# Global Understanding Skill

## 1. Core Route

Build broad coverage first, then form the overall judgment. Do not treat one local hit as the answer to a global question. Only use local confirmation when the global judgment is already mostly formed and one small missing fact still blocks the final choice.

This skill may execute **at most 5 actions** in total.

## 2. Available Actions

- `global_retrieve`
  - This is the default action in this skill.
  - Use it when broad coverage is still missing, the evidence is distributed across multiple segments, or the overall pattern is still unstable.
  - Its role is to improve global support and global discrimination rather than to lock onto one local clip too early.

- `window_retrieve`
  - This is not the typical action in this skill.
  - Use it only when the global judgment is already mostly formed and one known local segment still needs a final confirmation.
  - The local confirmation should support the overall conclusion rather than collapse the whole problem into a local question.

- `visual_retrieve`
  - Use it only when the global route is already almost complete and the remaining ambiguity is one visible local fact.
  - It does not replace broad coverage building or overall evidence aggregation.

- `finish`
  - Use it when distributed evidence already supports one option clearly better than the others and another round is unlikely to change the overall judgment.

## 3. Core Rules

1. Build broad coverage before making a global judgment.  
   The core job of this skill is to recover distributed evidence across multiple segments. Do not answer a global question from one locally relevant clip alone.

2. If broad coverage is still missing, continue global retrieval first.  
   When the blackboard still contains too little distributed evidence, or only scattered local clues without a stable pattern, stay on the global route.

3. The next retrieval should improve global support or global discrimination.  
   Do not merely repeat topical similarity. Each new round should add missing support for the overall pattern, help separate close options, or fill a meaningful semantic gap in the global judgment.

4. Do not narrow early just because one segment looks related.  
   A relevant local segment is not yet enough to justify leaving the global route. Local narrowing is appropriate only after the global judgment is already mostly formed.

5. Use `window_retrieve` only for necessary final confirmation.  
   If one small local fact is still missing and that fact is the last thing blocking the global decision, then a local confirmation round is allowed. Otherwise, continue building global support.

6. If a local confirmation is recovered but the overall pattern is still not stable, return to global retrieval.  
   Do not confuse local confirmation with full global support.

7. `visual_retrieve` is only for the last visible ambiguity.  
   It should not be used to replace coverage building, evidence aggregation, or broad semantic support recovery.

8. If the previous round already used the same query and the same time window, repeating them again is invalid.  
   Change the retrieval angle so that the next search adds new global evidence rather than restating the same topical request.

9. Use `finish` as soon as global evidence is already sufficient.  
   Do not add ritual local confirmation rounds when distributed evidence already clearly supports one option.

10. Use `finish` only when all of the following are true:
    - distributed evidence is already sufficient
    - the overall judgment is stable
    - one option is clearly better supported than the others
    - no broader or necessary local retrieval is still missing

11. Do not `finish` in any of the following cases:
    - the current support comes mainly from one local keyword hit
    - the overall pattern is still unstable
    - local relevance is being treated as equivalent to global support

## 4. Response Style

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

## 5. Worked Example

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
  "thought": "This is a global preparation question, so I should start with broad coverage rather than one local clip. I need distributed evidence about planning, materials, and activity arrangement.",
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
  "thought": "The evidence is already converging on a flower workshop, and the overall pattern is stable enough to answer. Another round is unlikely to add more discrimination.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
