---
name: global_understanding_skill
description: A full-route skill for questions that require broad video coverage before answering. It is for main idea, overall process, habitual behavior, preference, plan, role, and other questions whose answer should not be reduced to one local event window.
---

# Global Understanding Skill

## 1. Selector-Visible Fields

```yaml
skill_kind: route_skill
selector_should_read_first: true
core_problem:
  - "The main bottleneck is insufficient global semantic coverage, not one missing local clip."
  - "Without broad context first, even relevant local evidence is often misleading."
evidence_pattern:
  - "global coverage"
  - "multi-segment support"
  - "broad semantic judgment"
best_for:
  - "main idea"
  - "best title"
  - "overall process or role"
  - "habitual behavior, preference, dislike, or plan"
avoid_for:
  - "the answer mainly depends on one local event window"
  - "the question must first resolve a first/last/before/after boundary"
  - "the question requires explicit two-hop stitching across distant segments"
allowed_actions:
  conceptual: ["global_retrieve", "window_retrieve", "visual_retrieve", "finish"]
  current_executor_mapping:
    global_retrieve: "retrieve through the global index; does not depend on an already narrowed local interval"
    window_retrieve: "retrieve through the windowed index; depends on an already determined local time window"
    visual_retrieve: "search_visual"
    finish: "finish"
route_focus:
  - "build broad coverage first"
  - "form one or two global candidate judgments"
  - "use a local window only if one decisive detail is still missing"
must_not_do:
  - "do not finish from a single local clip alone"
  - "do not narrow into a local window before broad support has formed"
  - "do not repeat the same broad query when coverage is still empty"
max_actions: 5
finish_gate:
  - "at least one stable global judgment already exists"
  - "support comes from multiple distributed segments or repeated broad evidence"
  - "no broader comparison or extra decisive supplementation is still required"
```

## 2. Full Execution Policy

The core rule of this skill is:

**Build broad support first. Do not collapse a global-semantic question into one local event unless only one decisive detail remains.**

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
   - The blackboard does not yet contain enough broad support to characterize the video, behavior pattern, plan, or overall claim.
   - Action preference: `global_retrieve`
   - Range preference: keep broad coverage.

2. **Missing global discrimination**
   - Broad evidence exists, but two or more candidate themes or options are still close.
   - Action preference: usually `global_retrieve`
   - Range preference: continue broad retrieval unless the remaining gap is clearly local.

3. **Missing decisive local detail**
   - Broad support is already mostly stable, but one decisive detail still needs supplementation.
   - Action preference: `window_retrieve`
   - Range preference: use one local interval only after the global skeleton is already formed.

4. **Evidence is sufficient**
   - The blackboard already supports one global judgment better than the others.
   - Action preference: `finish`

### Range control rules

#### Use `global_retrieve`

Use `global_retrieve` when:

- coverage is still missing
- the question is about habit, preference, plan, responsibility, or overall meaning
- the answer requires repeated support across the timeline
- current local evidence is not enough to justify a global claim

#### Use `window_retrieve`

Use `window_retrieve` only when:

- broad support already exists
- the remaining uncertainty has shrunk to one local decisive detail
- the question is not being reduced to one local event by mistake

#### Use `visual_retrieve`

Use `visual_retrieve` only when:

- the broad judgment is already mostly stable
- the last unresolved point is one visible fact
- and that visible fact matters to the final distinction

### Query-writing rules

When coverage is missing:

- query broad repeated activities, roles, topics, plans, or preferences
- prefer broad semantic keywords rather than one narrow event trigger

When global discrimination is still missing:

- query the key difference among the leading candidates
- do not keep repeating the exact same broad query over the same broad range

When only one decisive local detail remains:

- use `window_retrieve` to target that detail
- but do not rewrite the whole problem into a local event problem

### Finish rules

Use `finish` only when all of the following are true:

- broad support already exists
- one option or one global judgment is better supported than the others
- the answer is not based on just one isolated local clip
- no broader comparison or decisive supplementation is still needed

Hard constraints:

- do not `finish` from a single local clip for habit, preference, role, plan, or main-idea questions
- do not `finish` while broad support is still thin or obviously incomplete
- do not narrow early and then treat the narrowed result as if it were a global conclusion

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
- The next action must target the single most important missing global piece.

## 4. Runtime Note

This skill should be treated as a rule block for the shared planner, not as a detailed state machine.
The blackboard and search history are the main memory. Any internal runtime stage, if present, should be treated as a lightweight progress hint only.

## 5. Blackboard Write Policy

Prefer writing:

- `topic_summary_card`
- `habit_or_plan_card`
- a small number of `event_card` entries when needed as support

Must preserve:

- the distribution of segments supporting the judgment
- competing clues that point to a different judgment
- what the beginning, middle, and ending each contribute when relevant

## 6. What This Fixes from Evaluation Failures

This skill mainly addresses:

- `empty_blackboard`: broad coverage must genuinely be built before answering
- `local_overcollapse`: global questions should not be reduced to one local scene too early
- `repeated_queries`: if a broad query added little, the next one should change wording or focus

## 7. Worked Examples

The examples below are **synthetic**. They are written in the same style as the planner prompt: current context first, then one JSON response.

### Example 1

Target Question: What do they usually do after finishing in the kitchen?
Candidate Options:
A: Go to the balcony
B: Sit in the living room
C: Return upstairs
D: Continue eating outside
Anchor Time: DAY2_21000000

## Round 1
Current Blackboard State:
[GAP: DAY2_00000000 TO DAY2_21000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "Coverage is missing. This is a usual-behavior question, so I should begin with broad retrieval for repeated post-kitchen behavior rather than narrowing to one local moment.",
  "action": "global_retrieve",
  "query": "usually after kitchen finish leave go next repeated behavior",
  "hypothesis_option": "",
  "time_window": ["DAY2_00000000", "DAY2_21000000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY2_11300000 -> DAY2_12000000] [Episodic]
Actions: After cleaning up in the kitchen, they go sit in the living room.
>>> [DAY2_18200000 -> DAY2_18300000] [Episodic]
Actions: They finish in the kitchen and then move to the living room again.
Search History:
- Round 1 | skill=global_understanding_skill | stage=coverage | action=global_retrieve | query=usually after kitchen finish leave go next repeated behavior | time_window=['DAY2_00000000', 'DAY2_21000000']

Response:
{{
  "thought": "Broad support already exists and both retrieved segments point to the same repeated pattern. The main uncertainty is resolved, so finishing is justified.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "",
  "time_window": ["", ""]
}}

### Example 2

Target Question: What are they planning to eat for lunch?
Candidate Options:
A: Dumplings
B: Curry rice
C: Sandwiches
D: Noodles
Anchor Time: DAY1_12300000

## Round 1
Current Blackboard State:
>>> [DAY1_12000000 -> DAY1_12150000] [Episodic]
Actions: They discuss lunch, ingredients, and what they still need to buy.
Clues: The specific lunch choice is still not stable enough.
Search History:
No searches performed yet.

Response:
{{
  "thought": "Some broad plan evidence already exists, but the lunch plan is still not specific enough. I should continue broad semantic retrieval around the lunch discussion rather than collapsing too early to one narrow local detail.",
  "action": "global_retrieve",
  "query": "lunch plan eat later buy ingredients discuss decide",
  "hypothesis_option": "",
  "time_window": ["DAY1_11300000", "DAY1_12300000"]
}}
