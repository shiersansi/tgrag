---
name: temporal_boundary_skill
description: A whole-problem route skill for questions that truly depend on temporal boundary comparison. It handles first, last, earliest, latest, originally, finally, and other cases where the system must confirm which occurrence is the correct temporal boundary point among multiple candidates.
---

# Temporal Boundary Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The core problem is not just finding one event, but confirming which temporal candidate is the true boundary point."
  - "The system must compare multiple occurrences and avoid missing earlier or later competing candidates."
evidence_pattern:
  - "multiple occurrences"
  - "boundary comparison"
  - "earlier/later verification"
best_for:
  - "who did something first"
  - "when something happened last"
  - "earliest, latest, originally, finally, or whether something had already started"
  - "questions that require checking whether an earlier or later competing candidate still exists"
avoid_for:
  - "the question only needs one local anchor plus one nearby detail"
  - "the question mainly depends on global themes, plans, habits, or frequency"
  - "the question contains before/after language but does not require comparing multiple occurrences"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; used to discover multiple temporal candidates"
    window_retrieve: "retrieve through the windowed index; used to continue verification on the earlier or later side, or to recover local details around the final boundary point"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "find multiple occurrence candidates first"
  - "then verify whether an earlier-side or later-side competing candidate still exists"
  - "after the boundary point is stable, decide whether any local detail still needs to be recovered"
must_not_do:
  - "do not treat the first found candidate as first/last immediately"
  - "do not stay only around the current candidate while ignoring the earlier or later side"
  - "do not mechanically repeat the same query and the same time window"
max_actions: 5
finish_gate:
  - "the boundary point is stable"
  - "the earlier side or later side has been sufficiently checked, or there is no more useful new evidence to gain"
  - "one option fits first/last/originally/finally clearly better than the others"
```

## 2. Full Execution Policy

The core rule of this skill is:

**Find temporal candidates first, then continue verifying the earlier side or later side until the boundary point becomes stable. Do not mistake one candidate for the true temporal boundary too early.**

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

1. **Missing candidate coverage**
   - Not enough occurrence candidates have been found yet.
   - Action preference: `global_retrieve`
   - Range preference: keep a broad enough range to discover candidates.

2. **Missing boundary verification**
   - A candidate already exists, but it is still unclear whether it is truly first/last.
   - Action preference: usually `window_retrieve`
   - Range preference: continue searching toward the earlier side or later side rather than repeating in place.

3. **Missing local detail around the boundary**
   - The boundary point is already mostly stable, but local answer details such as actor, state, or location are still missing.
   - Action preference: `window_retrieve`
   - Range preference: perform local refinement around the final boundary point.

4. **Evidence is sufficient**
   - The boundary point is stable, and one option is clearly stronger.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Prefer `global_retrieve` when:

- there are no temporal candidates yet
- the system does not yet know where occurrences are distributed
- multiple candidates must be discovered before comparison can begin

#### Use `window_retrieve`

Prefer `window_retrieve` when:

- one or more occurrence candidates already exist
- the next step is to verify the earlier side or later side
- the next step is to recover a local fact around the final boundary point

Key requirements:

- if the question asks about `first / earliest / originally`, the next round must reflect either continued verification toward the earlier side, or a justified conclusion that no earlier candidate remains
- if the question asks about `last / latest / finally`, the next round must reflect either continued verification toward the later side, or a justified conclusion that no later candidate remains
- starting from round 2, the `query` and `time_window` must not both remain identical to the previous round

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the temporal boundary is already stable
- the remaining uncertainty is one visible local fact near the boundary point
- text evidence alone is not enough to resolve it

### Query-writing rules

When candidate coverage is missing:

- the query should describe the event itself together with the temporal comparison target
- for example: action + object + participants + the semantic core of first/last
- do not copy the natural-language question directly

When boundary verification is missing:

- the query should still stay on the same class of occurrences
- but the next step must explicitly reflect continued search toward the earlier side or later side
- do not repeat the same query over the same time range

When the boundary point is already stable:

- if the answer is simply that occurrence itself, you may finish directly
- if one local fact is still missing, rewrite the query to target that local gap

### Finish rules

Use `finish` only when all of the following are true:

- a reliable boundary candidate has been found
- the earlier side or later side has already been checked, or continuing would no longer provide more useful evidence
- the current evidence supports one option clearly better than the others

Hard constraints:

- do not finish immediately after finding one candidate
- do not finish before earlier/later competing candidates have been checked
- do not repeat retrieval while keeping both the query and time window unchanged

## 3. Response Style

The executor should output exactly one decision per round, in the same style as the planner.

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
- Each round should target the single most important temporal-boundary gap.

## 4. Runtime Note

This skill should be treated as a temporal-boundary rule block for the shared planner, not as a state machine.
The blackboard and search history are the main memory. Any internal stage, if present, should be treated only as a lightweight progress hint.

## 5. Blackboard Write Policy

Prefer writing:

- `event_card`
- `state_chain_card`
- `boundary_candidate_card`
- `timeline_compare_card`

Must preserve:

- the time of each candidate occurrence
- the temporal ordering among candidates
- which candidates have already been ruled out
- the key answer fact near the final boundary point

## 6. What This Fixes from Evaluation Failures

This skill mainly aims to address:

- `first_hit_bias`: do not treat the first candidate as the final boundary
- `boundary_miss`: continue checking the earlier side or later side when needed
- `duplicate_retrieval`: do not mechanically repeat the same query under the same time window

## 7. Worked Examples

The examples below are **synthetic**. They are not benchmark questions.

### Example 1

Target Question: Who used the screwdriver first?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_18300000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_18300000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is a first-boundary question. What is missing now is occurrence candidate coverage, so I should start with broad retrieval to find all likely screwdriver-use events.",
  "action": "global_retrieve",
  "query": "use screwdriver turn tighten fix hold",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_18300000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_18200000 -> DAY1_18203000] [Episodic]
Leo tightens a screw with a screwdriver.
>>> [DAY1_18240000 -> DAY1_18243000] [Episodic]
Emma uses a screwdriver on another part.
Search History:
- Round 1 | skill=temporal_boundary_skill | stage=coverage | action=global_retrieve | query=use screwdriver turn tighten fix hold | time_window=['DAY1_00000000', 'DAY1_18300000']

Response:
{{
  "thought": "A candidate now exists, but I cannot treat Leo as first yet. I need to continue checking the earlier side to see whether any screwdriver use exists before DAY1_18200000.",
  "action": "window_retrieve",
  "query": "earlier screwdriver use turn tighten before Leo",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_18200000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_18150000 -> DAY1_18153000] [Episodic]
No screwdriver use; tools are only being prepared.
>>> [DAY1_18200000 -> DAY1_18203000] [Episodic]
Leo tightens a screw with a screwdriver.
>>> [DAY1_18240000 -> DAY1_18243000] [Episodic]
Emma uses a screwdriver on another part.
Search History:
- Round 1 | skill=temporal_boundary_skill | stage=coverage | action=global_retrieve | query=use screwdriver turn tighten fix hold | time_window=['DAY1_00000000', 'DAY1_18300000']
- Round 2 | skill=temporal_boundary_skill | stage=coverage | action=window_retrieve | query=earlier screwdriver use turn tighten before Leo | time_window=['DAY1_00000000', 'DAY1_18200000']

Response:
{{
  "thought": "The earlier side has now been checked and no earlier screwdriver use is found. Leo is the stable first occurrence, so no more local refinement is needed.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
