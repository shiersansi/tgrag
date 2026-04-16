---
name: event_grounding_skill
description: A full-route skill for questions whose answer depends on grounding one key event window and then filling one missing local fact near that anchor. It is for local actor, relation, state, cause, and nearby before/after questions that do not require global boundary search.
---

# Event Grounding Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The core problem is to ground one key event window first."
  - "The answer usually lies inside that anchor window or its immediate neighborhood."
evidence_pattern:
  - "single anchor"
  - "local fact completion"
  - "local relation or role disambiguation"
best_for:
  - "who did something at a specific moment"
  - "what happened right after a specific event"
  - "where a person or object was in a local scene"
  - "why something happened when the reason is likely near the trigger event"
avoid_for:
  - "the question is mainly about a whole-video theme or overall claim"
  - "the question fundamentally requires first/last/before/after comparison across candidates"
  - "the question requires binding one earlier segment and then retrieving another distant segment"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; does not depend on an already narrowed local interval"
    window_retrieve: "retrieve through the windowed index; depends on an already determined local time window"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "find a reliable local anchor first"
  - "then fill the still-missing local fact"
  - "finish only after that local fact is directly supported"
must_not_do:
  - "do not start with local narrowing before any anchor exists"
  - "do not answer from co-presence alone as if it were direct action evidence"
  - "do not keep re-querying the same event description after the anchor is already reliable"
max_actions: 5
finish_gate:
  - "the anchor is stable"
  - "the answer fact is directly supported inside the anchor window or its immediate neighborhood"
  - "competing options are ruled out by local evidence or are clearly weaker"
```

## 2. Full Execution Policy

The core rule of this skill is:

**First ground the right local event. Then retrieve the missing local fact. Do not answer from vague nearby relevance.**

This skill may execute **at most 5 actions** in total.

### Per-round inputs

Every round should be decided mainly from:

- the target question
- the candidate options
- the global anchor time
- the current blackboard
- the search history

The blackboard and search history are the main memory for this skill.

### Per-round decision order

Before choosing the next action, first decide what is currently missing most.

There are only four common cases:

1. **Missing coverage**
   - No reliable local anchor exists yet.
   - Action preference: `global_retrieve`
   - Range preference: use a broad enough range to discover candidate event windows.

2. **Missing anchor resolution**
   - A candidate event exists, but the correct local anchor is still not stable enough.
   - Action preference: usually `window_retrieve`
   - Range preference: stay near the candidate event window and refine locally.

3. **Missing local fact**
   - The anchor is already mostly reliable, but the answer fact itself is still missing.
   - Action preference: `window_retrieve`
   - Range preference: keep the anchor window and target the missing actor, relation, state, cause, or nearby location.

4. **Evidence is sufficient**
   - The local anchor is stable, the missing local fact has been recovered, and one option is clearly better supported.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Use `global_retrieve` when:

- no reliable local anchor has been found yet
- the blackboard still lacks the event window needed for the question
- the current window is too narrow or too empty to support local reasoning

#### Use `window_retrieve`

Use `window_retrieve` when:

- at least one candidate anchor already exists
- the next step is to stabilize that anchor
- or the next step is to recover the missing local fact around it

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the anchor is already stable enough
- the remaining uncertainty is one visible local fact
- and text evidence alone cannot resolve that fact

### Query-writing rules

When coverage is missing:

- query the event itself
- use action + object + likely participants
- do not query answer option wording directly

When the anchor is still unstable:

- keep the query focused on the same event
- but make the local trigger clearer
- do not repeat the exact same broad query over the same broad range

When the anchor is already stable:

- stop querying the event in general
- query the missing fact itself, such as:
  - who did it
  - who was being helped
  - where the object was
  - why the action happened

### Finish rules

Use `finish` only when all of the following are true:

- a reliable local anchor has been found
- the missing local fact around that anchor has been recovered
- the current evidence directly supports one option better than the others
- the answer is not based only on co-presence, vague similarity, or scene overlap

Hard constraints:

- do not `finish` directly after the first relevant event hit if the actor, relation, or cause is still unclear
- do not `finish` if the current evidence only shows nearby participants but not the asked action or fact
- do not `finish` if the missing piece is still local but unresolved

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
- The next action must target the single most important missing local piece.

## 4. Runtime Note

This skill should be treated as a rule block for the shared planner, not as a detailed state machine.
The blackboard and search history are the main memory. Any internal runtime stage, if present, should be treated as a lightweight progress hint only.

## 5. Blackboard Write Policy

Prefer writing:

- `event_card`
- `relation_card`
- `state_chain_card`
- `causal_card` when needed

Must preserve:

- anchor time
- concrete action
- participant roles
- object or location clues directly tied to the answer

## 6. What This Fixes from Evaluation Failures

This skill mainly addresses:

- `local_event_surface`: stabilize the anchor first, then fill the local missing fact
- `repeated_queries`: once an anchor exists, the next query should target the missing local fact rather than the same event again
- `early_finish`: do not finish before the actor, relation, state, or cause is actually supported

## 7. Worked Examples

The examples below are **synthetic**. They are written in the same style as the planner prompt: current context first, then one JSON response.

### Example 1

Target Question: Who placed the red folder on the desk just now?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_10150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_10150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Coverage is missing. I should first search broadly for the local event of placing the red folder on the desk before deciding who did it.",
  "action": "global_retrieve",
  "query": "place red folder desk put down document",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_10150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_10143000 -> DAY1_10150000] [Episodic]
Actions: Emma and Leo stand by the desk while documents are being sorted. A red folder is visible near the desk.
>>> [DAY1_10150000 -> DAY1_10153000] [Episodic]
Actions: The red folder is now on the desk while the conversation continues.
Search History:
- Round 1 | skill=event_grounding_skill | stage=coverage | action=global_retrieve | query=place red folder desk put down document | time_window=['DAY1_00000000', 'DAY1_10150000']

Response:
{{
  "thought": "A local anchor already exists, but the missing fact is still the actor. The current evidence mainly shows co-presence near the desk, so I should stay local and retrieve who actually placed the folder.",
  "action": "window_retrieve",
  "query": "who place red folder desk hand put down",
  "hypothesis_option": "",
  "time_window": ["DAY1_10143000", "DAY1_10153000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_10143000 -> DAY1_10150000] [Episodic]
Actions: Leo reaches forward and places the red folder on the desk while Emma keeps sorting papers nearby.
Search History:
- Round 1 | skill=event_grounding_skill | stage=coverage | action=global_retrieve | query=place red folder desk put down document | time_window=['DAY1_00000000', 'DAY1_10150000']
- Round 2 | skill=event_grounding_skill | stage=anchor | action=window_retrieve | query=who place red folder desk hand put down | time_window=['DAY1_10143000', 'DAY1_10153000']

Response:
{{
  "thought": "The anchor is stable and the actor is directly supported. No further local retrieval is needed, so finishing is justified.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "",
  "time_window": ["", ""]
}}

### Example 2

Target Question: Why did she stop stirring the soup?
Candidate Options:
A: The phone rang.
B: She spilled water.
C: Someone called her to the door.
D: The stove turned off.
Anchor Time: DAY2_19100000

## Round 1
Current Blackboard State:
>>> [DAY2_19094000 -> DAY2_19101000] [Episodic]
Actions: She is stirring a pot on the stove and then pauses.
Clues: The trigger for stopping is still unclear.
Search History:
No searches performed yet.

Response:
{{
  "thought": "The local anchor already exists, but the missing fact is the nearby cause. I should stay in the local window and retrieve the trigger around the pause event.",
  "action": "window_retrieve",
  "query": "stop stirring soup because trigger call door phone stove",
  "hypothesis_option": "",
  "time_window": ["DAY2_19093000", "DAY2_19103000"]
}}
