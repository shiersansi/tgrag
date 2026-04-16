---
name: multi_hop_verification_skill
description: A full-route skill for questions that must first recover hop-1 and then retrieve hop-2 from that result. It is for questions that need an intermediate entity or a time anchor before the final answer can be retrieved and verified.
---

# Multi-hop Verification Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The question cannot be solved from one local window alone."
  - "Hop-1 must be recovered first, and hop-2 must then be retrieved from the pivot produced by hop-1."
evidence_pattern:
  - "two-hop retrieval"
  - "pivot binding"
  - "cross-segment verification"
best_for:
  - "questions that first identify a person or object and then ask what happened later"
  - "questions that first locate an event and then ask what happened before or after it"
  - "questions that require stitching an earlier segment with a later result"
avoid_for:
  - "the answer lies entirely inside one local event window"
  - "the question is only doing ordinary first/last/before/after comparison"
  - "the question is purely about a global theme or title"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; does not depend on an already narrowed local interval"
    window_retrieve: "retrieve through the windowed index; depends on an already determined local time window"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "recover hop-1 first"
  - "bind the pivot explicitly"
  - "run hop-2 using that pivot rather than the original vague description"
must_not_do:
  - "do not jump to hop-2 before hop-1 is stable"
  - "do not keep using the original vague description after the pivot has been bound"
  - "do not collapse a true two-hop problem into a one-window problem"
max_actions: 5
finish_gate:
  - "hop-1 is stable"
  - "the pivot is clear"
  - "hop-2 evidence has been retrieved under that pivot"
  - "the two-hop chain supports one answer directly"
```

## 2. Full Execution Policy

The core rule of this skill is:

**Recover hop-1 first. Bind the pivot clearly. Then retrieve hop-2 under that pivot.**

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

There are only five common cases:

1. **Missing hop-1 coverage**
   - The first required event, person, or anchor segment has not been found yet.
   - Action preference: `global_retrieve`

2. **Missing pivot binding**
   - Hop-1 evidence exists, but the pivot is still vague.
   - Action preference: usually `window_retrieve`

3. **Missing hop-2 retrieval**
   - The pivot is already clear, but the second hop has not been retrieved yet.
   - Action preference:
     - often `global_retrieve` for entity pivots
     - often `window_retrieve` for time-anchor pivots

4. **Missing consistency verification**
   - Both hops are partly visible, but the chain still needs local confirmation or disambiguation.
   - Action preference: `window_retrieve`, or `visual_retrieve` if only a visible fact remains

5. **Evidence is sufficient**
   - The two-hop chain is stable enough and one answer is clearly better supported.
   - Action preference: `finish`

### Pivot rules

There are only two common pivot types:

- `entity pivot`
- `time-anchor pivot`

If the pivot is an entity:

- hop-2 must explicitly use that entity in the next query
- do not keep querying the original vague description

If the pivot is a time anchor:

- hop-2 should search before or after around that time anchor
- do not switch back to broad, anchor-free searching unless the anchor was not actually stable

### Range control rules

#### Use `global_retrieve`

Use `global_retrieve` when:

- hop-1 is still missing
- the entity pivot is already bound and hop-2 still needs to be found somewhere else in the timeline
- broad search is still necessary to discover the next segment

#### Use `window_retrieve`

Use `window_retrieve` when:

- hop-1 exists and the pivot still needs local binding
- the pivot is a time anchor and hop-2 depends on before/after around that anchor
- hop-2 evidence already exists but still needs local confirmation

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the two-hop chain is already mostly stable
- the remaining uncertainty is one visible fact
- and that visible fact matters to the final chain

### Query-writing rules

When hop-1 is missing:

- query the first described event, person, or identifying attribute

When the pivot is still vague:

- query the local evidence needed to bind the pivot clearly

When the pivot is already bound:

- change the query to use the pivot explicitly
- do not keep the original vague wording as the main retrieval handle

### Finish rules

Use `finish` only when all of the following are true:

- hop-1 is no longer vague
- the pivot is not guessed
- hop-2 was retrieved under that pivot
- the two-hop chain directly supports one option better than the others

Hard constraints:

- do not `finish` before the pivot is clear
- do not `finish` if hop-2 still depends on an unbound entity or unbound time anchor
- do not `finish` if the later evidence is only topically related but not truly linked through the pivot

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
- The next action must target the single most important missing hop or missing link.

## 4. Runtime Note

This skill should be treated as a rule block for the shared planner, not as a detailed state machine.
The blackboard and search history are the main memory. Any internal runtime stage, if present, should be treated as a lightweight progress hint only.

## 5. Blackboard Write Policy

Prefer writing:

- `event_card`
- `relation_card`
- one explicit cross-hop link note when possible

Must preserve:

- what hop-1 is
- how the pivot was derived
- whether the pivot is an entity or a time anchor
- how hop-2 was retrieved under that pivot
- why the two-hop connection holds

## 6. What This Fixes from Evaluation Failures

This skill mainly addresses:

- `repeated_queries`: hop-2 must use the pivot rather than repeat the original vague description
- `hop_skip`: do not jump to the final answer before hop-1 is bound
- `wrong_pivot_mode`: if hop-2 mainly depends on time anchor, do not force entity-style retrieval, and vice versa
- `chain_confusion`: the two hops must be linked explicitly rather than only thematically

## 7. Worked Examples

The examples below are **synthetic**. They are written in the same style as the planner prompt: current context first, then one JSON response.

### Example 1

Target Question: Who did the person handing out the materials at the beginning later give the key to?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_18000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_18000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Hop-1 is still missing. I should first retrieve the beginning segment where the materials were being handed out before trying to answer the later key-transfer part.",
  "action": "global_retrieve",
  "query": "beginning hand out materials pass papers distribute",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_18000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_00150000 -> DAY1_00200000] [Episodic]
Actions: Leo distributes printed materials to the group at the beginning.
Search History:
- Round 1 | skill=multi_hop_verification_skill | stage=coverage | action=global_retrieve | query=beginning hand out materials pass papers distribute | time_window=['DAY1_00000000', 'DAY1_18000000']

Response:
{{
  "thought": "Hop-1 is now stable enough and the pivot is an entity: Leo. The next step is hop-2 retrieval, so I should use the bound entity directly to search for the later key-giving event.",
  "action": "global_retrieve",
  "query": "Leo give key later hand over key",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_18000000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY1_15450000 -> DAY1_15500000] [Episodic]
Actions: Leo hands a key to Nora near the doorway.
Search History:
- Round 1 | skill=multi_hop_verification_skill | stage=coverage | action=global_retrieve | query=beginning hand out materials pass papers distribute | time_window=['DAY1_00000000', 'DAY1_18000000']
- Round 2 | skill=multi_hop_verification_skill | stage=bridge | action=global_retrieve | query=Leo give key later hand over key | time_window=['DAY1_00000000', 'DAY1_18000000']

Response:
{{
  "thought": "The entity pivot is clear, hop-2 has been retrieved under that pivot, and the receiver is directly supported. Finishing is justified.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "",
  "time_window": ["", ""]
}}

### Example 2

Target Question: First locate the segment where the host announced the result, then ask who left the room before that.
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY2_20500000

## Round 1
Current Blackboard State:
[GAP: DAY2_00000000 TO DAY2_20500000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Hop-1 is still missing. I should first retrieve the event where the host announced the result before trying to answer who left earlier.",
  "action": "global_retrieve",
  "query": "host announce result reveal winner",
  "hypothesis_option": "",
  "time_window": ["DAY2_00000000", "DAY2_20500000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_20300000 -> DAY2_20330000] [Episodic]
Actions: The host announces the result to the group in the main room.
Search History:
- Round 1 | skill=multi_hop_verification_skill | stage=coverage | action=global_retrieve | query=host announce result reveal winner | time_window=['DAY2_00000000', 'DAY2_20500000']

Response:
{{
  "thought": "Hop-1 is stable and the pivot is now a time anchor. Hop-2 depends on before-evidence around that anchor, so I should search the earlier side of that announcement window.",
  "action": "window_retrieve",
  "query": "before announcement leave room exit",
  "hypothesis_option": "",
  "time_window": ["DAY2_20250000", "DAY2_20330000"]
}}
