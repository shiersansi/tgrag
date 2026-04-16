---
name: global_understanding_skill
description: A whole-problem route skill for questions whose answers depend on global coverage, distributed evidence aggregation, overall plans, preferences, habits, frequency, or broad thematic judgment. It requires global retrieval first and gradual aggregation, rather than early narrowing into a local window.
---

# Global Understanding Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "This question cannot be solved by one local clip alone."
  - "The answer depends on an overall judgment supported by multiple distributed clips."
evidence_pattern:
  - "global coverage"
  - "distributed evidence aggregation"
  - "overall judgment"
best_for:
  - "what the whole video is mainly about"
  - "what someone usually likes, often does, or tends to prefer"
  - "what we are likely to do next"
  - "how something is usually arranged or what the overall plan is"
  - "frequency, habits, long-range trends, or broad themes"
avoid_for:
  - "the answer mainly lies inside one local event window"
  - "the question is mainly about first/last/earliest/latest boundary comparison"
  - "the question only needs one local anchor and one nearby detail before or after it"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; does not depend on an already narrowed local interval"
    window_retrieve: "retrieve through the windowed index; use only when global evidence has already pointed to one key local segment"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "build global coverage first"
  - "then aggregate distributed evidence"
  - "only enter local confirmation when necessary"
  - "finish after the overall judgment becomes stable"
must_not_do:
  - "do not narrow into a local window at the beginning"
  - "do not substitute one local clip for a global judgment"
  - "do not mistake local relevance for a global conclusion"
  - "do not finish before a stable overall pattern has formed"
max_actions: 5
finish_gate:
  - "enough distributed support evidence has been gathered"
  - "one option has clearly stronger overall support than the others"
  - "the remaining uncertainty no longer requires new global coverage or a key local confirmation"
```

## 2. Full Execution Policy

The core rule of this skill is:

**Build global coverage first, then form the overall judgment. Do not treat one relevant local clip as the answer to the whole question.**

This skill may execute **at most 5 actions** in total.

### Per-round inputs

Each round should be decided mainly from:

- the target question
- the candidate options
- the global anchor time
- the current blackboard
- the search history

The blackboard and search history are the main memory for this skill.

### Per-round decision order

Before choosing the next action, first decide what is currently missing most.

There are four common missing cases in this skill:

1. **Missing global coverage**
   - There is not yet enough distributed evidence.
   - Action preference: `global_retrieve`
   - Range preference: keep a broad enough range and prioritize coverage rather than narrowing.

2. **Missing overall pattern**
   - The blackboard already contains several relevant clips, but they still do not form a stable overall judgment.
   - Action preference: usually still `global_retrieve`
   - Query preference: switch to a retrieval target that better fills in the overall pattern, rather than repeating the same keyword set.

3. **Missing a key local confirmation**
   - The global judgment is already mostly formed, but one local fact is still needed to distinguish between two close options.
   - Action preference: `window_retrieve`
   - Range preference: narrow only after the key local segment is already known.

4. **Evidence is sufficient**
   - One option already has clearly stronger overall support.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Prefer `global_retrieve` when:

- global coverage is still missing
- the evidence is distributed and cannot be judged from one local clip
- the current blackboard contains only scattered local clues and no stable overall pattern yet
- broader or complementary global evidence is still needed

#### Use `window_retrieve`

`window_retrieve` is **not typically used** in this skill.

Use `window_retrieve` only when a truly necessary local confirmation is needed, and that local confirmation serves only to support an already mostly formed global judgment.

In other words, the following conditions should all be mostly satisfied:

- global retrieval has already pointed to one key local segment
- the overall judgment is already mostly formed, but one local detail is still needed to separate the options
- the local confirmation is serving the overall conclusion rather than collapsing the whole problem into a local question

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the global route is already mostly complete
- the remaining uncertainty is one visible local fact
- text evidence alone cannot resolve that final ambiguity

### Query-writing rules

When global coverage is missing:

- the query should express the core topic of the question, such as plans, preferences, habits, activity goals, or frequency cues
- do not copy the natural-language question directly
- do not stuff answer options directly into the query

When the overall pattern is still missing:

- the next query should switch to another angle that helps complete the overall evidence
- for example, shift from "what to buy" to "what to prepare", "what is being planned", or "how it is usually arranged"
- do not mechanically repeat the same query over the same broad range

When only a key local confirmation is missing:

- the query should target that precise local gap
- for example, one specific object, person, location, or action

### Finish rules

Use `finish` only when all of the following are true:

- global coverage is already sufficient
- distributed evidence has formed a stable overall judgment
- one option is clearly better supported than the others
- the remaining uncertainty is no longer worth another round of global retrieval

Hard constraints:

- do not finish just because one local clip looks like the answer
- do not finish before the overall pattern becomes stable
- do not treat a local keyword hit as global evidence

## 3. Response Style

The executor should output exactly one decision per round, in the same style as the planner: one short thought, one action, one query, and one time window.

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
- Each round should target the single most important global gap.

## 4. Runtime Note

This skill should be treated as a rule block for the shared planner, not as a complex state machine.
The blackboard and search history are the main memory. Any internal stage, if present, should be treated only as a lightweight progress hint.

## 5. Blackboard Write Policy

Prefer writing:

- `summary_card`
- `plan_card`
- `habit_card`
- `preference_card`
- `evidence_cluster_card`

Must preserve:

- key people
- key objects
- planning or thematic clues
- cross-segment evidence that supports the overall judgment
- the approximate time location of each supporting clue

## 6. What This Fixes from Evaluation Failures

This skill mainly aims to address:

- `local_overreach`: do not reduce a global question into a local one
- `premature_finish`: do not conclude from one local hit alone
- `fragmented_evidence`: organize distributed evidence before answering

## 7. Worked Examples

The examples below are **synthetic**. They are not benchmark questions. The format follows the planner style.

### Example 1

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
  "thought": "This is an overall planning question, so I should not narrow into a local clip first. I need global coverage over distributed evidence about preparation items, activity arrangement, materials, and roles.",
  "action": "global_retrieve",
  "query": "prepare next week activity plan materials schedule discuss",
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
- Round 1 | skill=global_understanding_skill | stage=coverage | action=global_retrieve | query=prepare next week activity plan materials schedule discuss | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{{
  "thought": "Distributed evidence for a flower workshop is already appearing, but the overall pattern is not fully complete yet. I should continue global retrieval from the angle of arrangement and materials rather than finishing early.",
  "action": "global_retrieve",
  "query": "flowers workshop plan materials petals vase postcards prepare",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY2_13300000 -> DAY2_13330000] [Episodic]
Flowers, vases, postcards, and preparation are discussed repeatedly.
>>> [DAY2_14000000 -> DAY2_14040000] [Episodic]
The group discusses petals, preparation steps, and next-week arrangement.
>>> [DAY2_14100000 -> DAY2_14130000] [Episodic]
They confirm the workshop-style activity and required materials.
Search History:
- Round 1 | skill=global_understanding_skill | stage=coverage | action=global_retrieve | query=prepare next week activity plan materials schedule discuss | time_window=['DAY1_00000000', 'DAY2_14150000']
- Round 2 | skill=global_understanding_skill | stage=coverage | action=global_retrieve | query=flowers workshop plan materials petals vase postcards prepare | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{{
  "thought": "The global pattern is now stable: multiple distributed clips support the flower workshop and its preparation. One option is clearly stronger than the others, so no more retrieval is needed.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
