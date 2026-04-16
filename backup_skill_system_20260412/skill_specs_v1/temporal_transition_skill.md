---
name: temporal_transition_skill
description: A full-route skill for questions whose answer depends on a temporal boundary. It is for first/last/before/after/originally/previously questions, and for questions that must first verify the correct occurrence and then recover what happened around that occurrence.
---

# Temporal Transition Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The core problem is to verify the correct temporal boundary before answering."
  - "The answer cannot be taken from the first relevant hit if an earlier, later, or boundary-correct occurrence may still exist."
evidence_pattern:
  - "candidate occurrences"
  - "boundary verification"
  - "anchor-centered recovery"
best_for:
  - "first / earliest / originally"
  - "last / latest"
  - "before / after / previously"
  - "questions that first need the correct occurrence, then a local fact around it"
avoid_for:
  - "the answer is just one local fact at one local event window"
  - "the question is mainly about habitual preference, usual behavior, or overall summary"
  - "the answer requires stitching two distant segments through an intermediate bridge entity"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; does not depend on an already narrowed local interval"
    window_retrieve: "retrieve through the windowed index; depends on an already determined local time window"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "judge what is currently missing"
  - "search toward the relevant temporal side"
  - "only after boundary evidence is sufficient, recover the local answer"
must_not_do:
  - "do not answer from the first relevant occurrence"
  - "do not treat a temporal-boundary question as an ordinary local-event question"
  - "do not keep repeating the same broad query after a candidate boundary already exists"
max_actions: 5
finish_gate:
  - "the temporal boundary is stable"
  - "the requested before/after/state/action fact has been recovered around that boundary"
  - "no earlier, later, or stronger competing occurrence is still likely"
```

## 2. Full Execution Policy

The core rule of this skill is:

**Do not answer from the first relevant hit. First verify the correct temporal boundary, then recover the answer around that boundary.**

This skill may execute **at most 5 actions** in total.

### Per-round inputs

Every round should be decided mainly from:

- the target question
- the candidate options
- the global anchor time
- the current blackboard
- the search history

Do not rely on complicated internal bookkeeping. The blackboard and search history are the main memory for this skill.

### Per-round decision order

Before choosing the next action, first decide what is currently missing most.

There are only four common cases:

1. **Missing coverage**
   - No reliable candidate occurrence has been found yet.
   - Action preference: `global_retrieve`
   - Range preference: keep a broad range.

2. **Missing boundary verification**
   - A candidate occurrence already exists, but an earlier, later, or more correct occurrence may still exist.
   - Action preference: usually `window_retrieve`
   - Range preference: search toward the relevant side of the current candidate.

3. **Missing local answer around a verified boundary**
   - The correct occurrence is mostly stable, but the answer fact itself is still missing.
   - Action preference: `window_retrieve`
   - Range preference: keep a local window around the verified occurrence.

4. **Evidence is sufficient**
   - The boundary has been checked enough, the requested local fact has been recovered, and one option is now clearly better supported.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Use `global_retrieve` when:

- no reliable occurrence has been found yet
- coverage is still missing
- the question still needs broad comparison across the timeline
- the current window is too narrow to support a first/last/originally decision

#### Use `window_retrieve`

Use `window_retrieve` when:

- at least one candidate occurrence already exists
- the next step is to check the earlier or later side of that candidate
- or the next step is to recover the answer fact around that candidate

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the temporal boundary is already stable enough
- the remaining gap is one visible fact
- and text evidence alone cannot resolve that visible fact

### Temporal-side rules

If the question is `first / earliest / originally`:

- once the current best candidate is at `T1`, the next search should prefer the earlier side, such as `0 - T1`
- do not finish until the earlier side has been checked enough

If the question is `last / latest`:

- once the current best candidate is at `T1`, the next search should prefer the later side, such as `T1 - end`
- do not finish until the later side has been checked enough

If the question is `before X`:

- first locate `X`
- then search the earlier side of `X`
- only after that recover the required state, object, place, or person

If the question is `after X`:

- first locate `X`
- then search the later side of `X`
- only after that recover the required state, object, place, or person

### Query-writing rules

When coverage is missing:

- query the event or object itself
- do not query the answer option wording directly

When boundary verification is missing:

- query the same event more precisely
- but change the range toward the relevant temporal side
- do not keep issuing the same broad query over the same broad range

When the boundary is already stable:

- stop querying the original temporal phrase
- query the missing result itself, such as the actor, destination, object state, or local action

### Anti-loop rules

From round 2 onward, the next step must not fully repeat the previous step.

This means:

- `query` and `time_window` must not both stay the same as the previous round
- at least one of them must change

Acceptable changes include:

- keep the same query idea but narrow or shift the time window
- keep the same time window but change the retrieval target
- change both query and time window

If the previous step did not produce better evidence, the next step must change something material rather than repeating the same move.

### Finish rules

Use `finish` only when all of the following are true:

- at least one candidate occurrence has been found and checked against the relevant temporal side
- the current boundary is stable enough for the question
- the requested local fact around that boundary has been recovered
- one option is better supported than the others
- no earlier, later, or better competing occurrence is still likely

Hard constraints:

- do not `finish` directly after the first relevant hit
- do not `finish` while the earlier or later side that matters has not been checked
- do not `finish` if the current evidence only shows a related event but not the boundary-correct one

Additional stopping rule:

- if a usable candidate already exists, and continued retrieval is no longer bringing more useful evidence, `finish` is allowed
- do not keep retrieving only to fill the action budget when the best candidate is already stable enough

## 3. Response Style

The executor should respond in the same style as the planner: one action decision per round, with a short reason, one action, one query, and one time window.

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
- The next action must target the single most important missing piece.

## 4. Runtime Note

This skill should be treated as a rule block for the shared planner, not as a detailed state machine.
The blackboard and search history are the main memory. Any internal runtime stage, if present, should be treated as a lightweight progress hint only.

## 5. Blackboard Write Policy

Prefer writing:

- `timeline_compare_card`
- `event_card`
- `state_chain_card`

Must preserve:

- each candidate time
- which side of the boundary was searched
- why a candidate was kept or replaced
- what local fact was finally recovered around the verified anchor

## 6. What This Fixes from Evaluation Failures

This skill mainly addresses:

- `early_finish`: do not stop at the first relevant hit
- `wrong_boundary`: do not answer before checking the earlier/later side that still matters
- `repeated_queries`: once a candidate boundary exists, the next step should become directional search rather than blind re-querying
- `anchor_confusion`: separate "which occurrence is correct" from "what happened around that occurrence"

## 7. Worked Examples

The examples below are **synthetic**. They are written in the same style as the planner prompt: current context first, then one JSON response.

### Example 1

Target Question: Who originally used the silver scissors?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_14000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_14000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Coverage is missing. I should first search broadly for occurrences of using the silver scissors before deciding who used them originally.",
  "action": "global_retrieve",
  "query": "use silver scissors cut trim hold",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_14000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_11100000 -> DAY1_11103000] [Episodic]
Actions: Leo uses a pair of silver scissors while preparing materials.
>>> [DAY1_13240000 -> DAY1_13243000] [Episodic]
Actions: Emma later uses the same silver scissors at the table.
Search History:
- Round 1 | skill=temporal_transition_skill | stage=coverage | action=global_retrieve | query=use silver scissors cut trim hold | time_window=['DAY1_00000000', 'DAY1_14000000']

Response:
{{
  "thought": "A candidate earliest occurrence already exists, but boundary verification is still missing. I should search the earlier side of the current earliest candidate to check whether an even earlier valid occurrence exists.",
  "action": "window_retrieve",
  "query": "silver scissors use cut trim",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_11100000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_11100000 -> DAY1_11103000] [Episodic]
Actions: Leo uses a pair of silver scissors while preparing materials.
Clues: No earlier silver-scissors use has been found in the searched earlier range.
Search History:
- Round 1 | skill=temporal_transition_skill | stage=coverage | action=global_retrieve | query=use silver scissors cut trim hold | time_window=['DAY1_00000000', 'DAY1_14000000']
- Round 2 | skill=temporal_transition_skill | stage=anchor | action=window_retrieve | query=silver scissors use cut trim | time_window=['DAY1_00000000', 'DAY1_11100000']

Response:
{{
  "thought": "The earliest boundary is now stable enough, and the actor at that verified occurrence is already clear. No earlier competing occurrence is still likely, so finishing is justified.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "",
  "time_window": ["", ""]
}}

### Example 2

Target Question: After she picked up the red notebook, where did she go?
Candidate Options:
A: Kitchen
B: Balcony
C: Bedroom
D: Study
Anchor Time: DAY2_10150000

## Round 1
Current Blackboard State:
[GAP: DAY2_00000000 TO DAY2_10150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Coverage is missing. I should first search broadly for candidate occurrences of picking up the red notebook before tracing where she went after it.",
  "action": "global_retrieve",
  "query": "pick up red notebook take notebook hold",
  "hypothesis_option": "",
  "time_window": ["DAY2_00000000", "DAY2_10150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_10092000 -> DAY2_10095000] [Episodic]
Actions: She picks up a red notebook near the sofa.
Clues: She then walks away from the sofa area.
Search History:
- Round 1 | skill=temporal_transition_skill | stage=coverage | action=global_retrieve | query=pick up red notebook take notebook hold | time_window=['DAY2_00000000', 'DAY2_10150000']

Response:
{{
  "thought": "The anchor event is already reliable enough, but the local answer after the anchor is still missing. I should stay near this occurrence and retrieve the immediate afterward segment.",
  "action": "window_retrieve",
  "query": "after pick up red notebook go walk enter room",
  "hypothesis_option": "",
  "time_window": ["DAY2_10092000", "DAY2_10110000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY2_10092000 -> DAY2_10095000] [Episodic]
Actions: She picks up a red notebook near the sofa.
>>> [DAY2_10095000 -> DAY2_10105000] [Episodic]
Actions: She walks directly into the study after picking it up.
Search History:
- Round 1 | skill=temporal_transition_skill | stage=coverage | action=global_retrieve | query=pick up red notebook take notebook hold | time_window=['DAY2_00000000', 'DAY2_10150000']
- Round 2 | skill=temporal_transition_skill | stage=local_answer | action=window_retrieve | query=after pick up red notebook go walk enter room | time_window=['DAY2_10092000', 'DAY2_10110000']

Response:
{{
  "thought": "The anchor is clear, the required after-relation is preserved, and the destination is directly supported. No additional boundary search is needed, so finishing is justified.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "",
  "time_window": ["", ""]
}}
