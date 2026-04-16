---
name: local_zoom_in_skill
description: A whole-problem route skill for questions whose answers mainly depend on one local event window. It first finds a usable anchor over a broad range, then resolves the remaining local fact around that anchor, or locates the next directly related local anchor if needed.
---

# Local Zoom-in Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The answer mainly lies inside one local event window."
  - "First find a usable anchor, then recover the still-missing local fact around it."
evidence_pattern:
  - "single anchor"
  - "local refinement"
  - "anchor-driven local reasoning"
best_for:
  - "who did something at a specific moment"
  - "what object, person, place, relation, or state is involved in one local event"
  - "find one local anchor first, then recover the missing information around it"
  - "move from one local anchor to the next directly related local anchor"
  - "the answer depends on local chained evidence rather than global coverage or boundary comparison"
avoid_for:
  - "the question mainly requires first/last/earliest/latest boundary comparison"
  - "the question mainly depends on distributed global evidence aggregation"
  - "the answer requires habits, preferences, themes, or frequency-based judgment"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; used to find the initial local anchor"
    window_retrieve: "retrieve through the windowed index; used to refine around the anchor or move to the next directly related local anchor"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "find a usable local anchor first"
  - "if the current anchor is already sufficient, finish directly"
  - "if information is still missing, refine around the anchor or locate the next directly related local anchor"
  - "only narrow the time range or move to a finer scale when it is truly necessary"
  - "finish after the evidence becomes stable"
must_not_do:
  - "do not guess the actor or location before finding an anchor"
  - "do not mistake local co-presence for the asked action or relation"
  - "do not return to aimless broad search after the anchor is already stable"
max_actions: 5
finish_gate:
  - "the local anchor is stable"
  - "the answer fact is directly supported inside the anchor window or its immediate related span"
  - "competing options are ruled out by local evidence or are clearly weaker"
```

## 2. Full Execution Policy

The core rule of this skill is:

**First find the correct local anchor over a broad enough range. If the current anchor is already sufficient, finish directly. If information is still missing, recover the missing local fact around that anchor, or locate the next local anchor directly linked to it.**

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

1. **Missing anchor**
   - No reliable local event window has been found yet.
   - Action preference: `global_retrieve`
   - Range preference: use a broad enough range to discover candidate events.

2. **Missing anchor stability**
   - A candidate segment exists, but it is still unclear whether this is the correct local anchor.
   - Action preference: `window_retrieve`
   - Range preference: refine around the candidate event, or move from that anchor to a closely related local segment.

3. **Missing local fact**
   - The anchor is already stable, but the actor, object, location, relation, or state is still incomplete.
   - Action preference: `window_retrieve`
   - Range preference: first decide whether the missing piece is a nearby local detail, an earlier/later linked state, or a previous/next related anchor. Do not assume the missing fact must lie immediately adjacent to the current anchor.

4. **Evidence is sufficient**
   - The anchor is stable, and the answer fact is already directly supported by local evidence.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Prefer `global_retrieve` when:

- there is no anchor at all
- the current blackboard does not yet contain the relevant local event
- the first step is to locate the event roughly

#### Use `window_retrieve`

Prefer `window_retrieve` when:

- one or more candidate anchors already exist
- the next step is to recover a missing local fact near the candidate window
- the next step is to follow the current anchor to a directly related event or state

Additional notes:

- `window_retrieve` does not mean you must re-find the exact same event at a finer scale
- if the anchor is already reliable at the current scale, there is no need to shrink only for formality
- after finding the current anchor, do not assume the next step must always be a very short local window
- only shrink the time range, move to a finer scale, or search for the next related local segment when a key piece of information is still missing
- if the question is missing an earlier state, a previous location, a previous holder, or another local anchor directly related to the current one, the next round may still use a relatively broad forward or backward range instead of immediately collapsing into a tiny window

Every `window_retrieve` should satisfy at least one of the following:

- it is more focused than the previous round
- it fills a different local gap
- it searches for the next local anchor directly linked to the current anchor

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the local anchor is already stable
- the remaining uncertainty is mainly one visible fact
- text evidence cannot resolve that uncertainty

### Query-writing rules

When the anchor is missing:

- the query should describe the event itself
- use action + object + participants + scene cues
- do not inject one answer option into the query from the beginning

When the anchor is still unstable:

- the query should still stay on the same event
- but it should become more focused so the trigger action or object is clearer
- do not mechanically repeat the same event description over the same broad range

When the anchor is already stable:

- do not return to broad retrieval for the whole event
- if the current anchor already directly supports the answer, you may `finish`
- first determine which kind of local gap remains:
  - a nearby local detail
  - an earlier or later linked state
  - the next local anchor directly related to the current one
- the query should directly target that remaining local gap
- for example:
  - who was holding it
  - where it was before
  - who helped whom
  - where the object came from
  - where it went after the anchor

### Finish rules

Use `finish` only when all of the following are true:

- a reliable local anchor has been found
- the missing local fact has been recovered
- the current evidence directly supports one option
- the answer is not based on co-presence alone, vague similarity, or weak association

Additional note:

- it is not required to find the same event again at a finer time scale before finishing
- if the current anchor is already sufficient and finer-scale retrieval would not add new discriminative evidence, you may `finish` directly

Hard constraints:

- do not finish before the anchor is stable
- do not finish while the actor, relation, location, or state is still unclear
- do not treat “appearing in the same scene” as “doing the asked action”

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
- Each round should target the single most important local gap.

## 4. Runtime Note

This skill should be treated as a local reasoning rule block for the shared planner, not as a state machine.
The blackboard and search history are the main memory. Any internal stage, if present, should be treated only as a lightweight progress hint.

## 5. Blackboard Write Policy

Prefer writing:

- `event_card`
- `relation_card`
- `state_chain_card`
- `location_card`
- `object_card`

Must preserve:

- the anchor time
- the key action
- participant roles
- the local fact that is actually being asked
- the key clues in the anchor span and its directly related neighboring span

## 6. What This Fixes from Evaluation Failures

This skill mainly aims to address:

- `early_candidate_lock`: do not lock one actor too early and then self-confirm it
- `bad_local_jump`: find the anchor first instead of jumping directly to the answer
- `local_fact_missing`: after the anchor is found, continue to recover the missing local fact

## 7. Worked Examples

The examples below are **synthetic**. They are not benchmark questions.

### Example 1

Target Question: Which room did Noah enter right after picking up the blue umbrella?
Candidate Options:
A: the kitchen
B: the study
C: the garage
D: the bedroom
Anchor Time: DAY2_18050000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_18050000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "The core of this question is to first find the local anchor where Noah picks up the blue umbrella, and then recover the room he enters after that anchor. No anchor has been found yet, so I should start with broad retrieval.",
  "action": "global_retrieve",
  "query": "Noah pick up blue umbrella hold take",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_18050000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_18043000 -> DAY2_18050000] [Episodic]
Noah takes the blue umbrella from the hallway stand and turns away from the entrance.
Search History:
- Round 1 | skill=local_zoom_in_skill | stage=coverage | action=global_retrieve | query=Noah pick up blue umbrella hold take | time_window=['DAY1_00000000', 'DAY2_18050000']

Response:
{{
  "thought": "A local anchor is now available. The remaining gap is not an earlier state but the next destination after the anchor. I should retrieve the following local segment around this anchor to see which room Noah enters next.",
  "action": "window_retrieve",
  "query": "Noah after pick up blue umbrella enter room kitchen study garage bedroom",
  "hypothesis_option": "",
  "time_window": ["DAY2_18043000", "DAY2_18100000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY2_18043000 -> DAY2_18050000] [Episodic]
Noah takes the blue umbrella from the hallway stand.
>>> [DAY2_18050000 -> DAY2_18053000] [Episodic]
Noah walks directly into the garage while holding the blue umbrella.
Search History:
- Round 1 | skill=local_zoom_in_skill | stage=coverage | action=global_retrieve | query=Noah pick up blue umbrella hold take | time_window=['DAY1_00000000', 'DAY2_18050000']
- Round 2 | skill=local_zoom_in_skill | stage=coverage | action=window_retrieve | query=Noah after pick up blue umbrella enter room kitchen study garage bedroom | time_window=['DAY2_18043000', 'DAY2_18100000']

Response:
{{
  "thought": "The current anchor and its directly following local segment now directly support the answer. Noah enters the garage after picking up the umbrella, so no more retrieval is needed.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "C",
  "time_window": ["", ""]
}}

### Example 2

Target Question: Who placed the silver key into the drawer after opening the cabinet?
Candidate Options:
A: Mia
B: Oliver
C: Ethan
D: Chloe
Anchor Time: DAY2_09300000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_09300000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This is still a local question, but no usable local anchor exists yet. I should first find a broad anchor for the cabinet-opening event before deciding whether finer-grained local retrieval is needed.",
  "action": "global_retrieve",
  "query": "open cabinet drawer silver key",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY2_09300000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_09200000 -> DAY2_09500000] [Episodic] 
People sort tools near a cabinet. One segment mentions the cabinet being opened and a silver key being handled, but the actor is still unclear.
Search History:
- Round 1 | skill=local_zoom_in_skill | stage=coverage | action=global_retrieve | query=open cabinet drawer silver key | time_window=['DAY1_00000000', 'DAY2_09300000']

Response:
{{
  "thought": "A usable anchor has already been found at a coarse scale, but the 1h-level evidence is still not enough to identify who placed the silver key into the drawer. I should now move into finer-grained retrieval inside this coarse anchor span rather than returning to broad global search.",
  "action": "window_retrieve",
  "query": "who place silver key into drawer after open cabinet",
  "hypothesis_option": "",
  "time_window": ["DAY2_09200000", "DAY2_09500000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY2_09284000 -> DAY2_09291000] [Episodic] 
Oliver opens the cabinet while Mia stands nearby.
>>> [DAY2_09291000 -> DAY2_09294000] [Episodic] 
Oliver places the silver key into the drawer and closes it.
Search History:
- Round 1 | skill=local_zoom_in_skill | stage=coverage | action=global_retrieve | query=open cabinet drawer silver key | time_window=['DAY1_00000000', 'DAY2_09300000']
- Round 2 | skill=local_zoom_in_skill | stage=coverage | action=window_retrieve | query=who place silver key into drawer after open cabinet | time_window=['DAY2_09200000', 'DAY2_09500000']

Response:
{{
  "thought": "The coarse anchor has now been resolved into fine-grained local evidence, and the fine-grained evidence directly gives the actor. Oliver opens the cabinet and then places the silver key into the drawer, so no more retrieval is needed.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
