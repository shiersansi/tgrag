---
name: local_zoom_in_skill
description: A whole-problem route skill for questions whose answers mainly depend on one bounded evidence span. Use it when the main job is to locate the right local range and then recover the missing fact inside that range or directly around it. Time cues may help localize the span, but the route does not require comparing multiple same-kind occurrences to choose a temporal boundary.
---

# Local Zoom-in Skill

## 1. Core Route

**First locate the right local range. Then recover the missing fact inside that range or directly around it. If the current range already answers the question, finish directly.**

This skill may execute **at most 5 actions** in total.

## 2. Decision Priorities

Before choosing the next action, first decide what is currently missing most.

### Missing local range

- No reliable local range has been found yet.
- Or a candidate range exists, but it is still unclear whether the question truly depends on it.
- Preferred action: usually `global_retrieve`

### Missing local anchor stability

- A promising local range exists.
- But the current evidence still does not stably identify the right local context.
- The next step should make the range clearer rather than restart the whole problem.
- Preferred action: `global_retrieve` or `window_retrieve`, depending on whether the current range is already useful

### Missing local fact

- The main local range is already known.
- But one fact is still missing, such as identity, relation, state, action detail, location, or a directly related earlier/later fact.
- Preferred action: `window_retrieve`
- Use `visual_retrieve` only if the remaining ambiguity is mainly one visible fact.

### Evidence is sufficient

- The relevant local range is stable.
- The asked fact has already been recovered.
- One option is clearly better supported than the others.
- Preferred action: `finish`

## 3. Range Control Rules

### Use `global_retrieve`

Use it when:

- the correct local range is still missing
- the current candidate range is too weak or too ambiguous
- broader search is still needed to find the right local context

The goal here is to find the right local range, not to answer from a vague related clip.

### Use `window_retrieve`

Use it when:

- the current range is already useful
- the next step should stay in or directly around that range
- the main missing piece is now local

`window_retrieve` does not mean forced shrinking.
It may be used to:

- narrow the range
- move to a finer granularity
- recover the missing fact inside the current range
- recover a directly related earlier/later fact around the current range

- if the previous round already used the same query and the same time window, repeating them again is invalid
Do not keep re-searching the same event description after the local range is already stable. Switch to the missing fact itself.

### Use `visual_retrieve`

Use it only when:

- the local range is already stable
- the remaining uncertainty is one visible detail
- text evidence alone cannot resolve that detail

## 4. Important Principles

1. Do not answer from co-presence alone.
2. Do not keep doing broad whole-question retrieval after the right local range is already found, unless later evidence shows that range was wrong.
3. Do not shrink only for formality. If the current range already answers the question, finish.
4. If the current range is stable but the answer is still missing, query the missing local fact or the directly related nearby fact, not the whole event again.
5. Once the local range is stable, first identify what local fact is still missing, such as identity, relation, source, action detail, plan, next step, cause, or result, and then retrieve that gap directly.
6. Time words may appear in this skill, but they are serving local recovery here, not occurrence-level temporal comparison across multiple same-kind events.

## 5. Query-Writing Rules

When the range is still missing:

- query the event, state, interaction, or scene that should be localized
- prefer action + object + related people + scene cues
- do not inject one answer option too early

When the range is already useful but not fully stable:

- keep the query tied to the same local target
- make the trigger, object, relation, or scene clue more discriminative
- do not repeat the same broad query over the same broad range

When the range is already stable and only the fact is missing:

- query only the missing fact
- for example: identity, relation, state, action detail, location, or a directly related earlier/later result
- do not restate the whole question

## 6. Finish Rule

Use `finish` only when all of the following are true:

- a reliable local range has been found
- the asked fact has been directly recovered in that range or directly around it
- one option is clearly better supported than the others
- further shrinking or extra retrieval is unlikely to add discriminative evidence

Hard constraints:

- do not finish while the local range is still unstable
- do not finish while identity, relation, state, or action detail is still missing
- do not treat scene overlap as proof of the asked fact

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

## 8. Worked Examples

The examples below are **synthetic**. They are not from the benchmark.

### Example 1

Target Question: Before Noah inserted the spare battery into the flashlight at the campsite, where had the battery been stored?
Candidate Options:
A: in the small metal box beside the stove
B: in the left pocket of the green jacket
C: in the inner mesh pocket of the tool bag
D: in the plastic basket under the folding table
Anchor Time: DAY3_19150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_19150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "I still need the right local event range, so I should first locate the battery-insertion event rather than guess from object mentions alone.",
  "action": "global_retrieve",
  "query": "camping flashlight spare battery insert install Noah",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_19150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY3_19130000 -> DAY3_19152000] [Episodic]
At the campsite, Noah opens the flashlight and inserts a spare battery. A tool bag and a jacket are nearby.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=camping flashlight spare battery insert install Noah | time_window=['DAY1_00000000', 'DAY3_19150000']

Response:
{{
  "thought": "The local event is already found. The missing fact is the battery's source before insertion, so I should stay around this event and recover the directly related pre-state.",
  "action": "window_retrieve",
  "query": "battery before insert flashlight source pouch pocket mesh bag box basket",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_19152000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY3_19130000 -> DAY3_19152000] [Episodic]
Noah inserts the spare battery into the flashlight.
>>> [DAY3_19124000 -> DAY3_19132000] [Episodic]
Noah opens the inner mesh pocket of the tool bag and takes out the spare battery.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=camping flashlight spare battery insert install Noah | time_window=['DAY1_00000000', 'DAY3_19150000']
- Round 2 | skill=local_zoom_in_skill | action=window_retrieve | query=battery before insert flashlight source pouch pocket mesh bag box basket | time_window=['DAY1_00000000', 'DAY3_19152000']

Response:
{{
  "thought": "The local range is stable, and the directly related pre-state now supports the tool bag mesh pocket. No further narrowing is needed.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "C",
  "time_window": ["", ""]
}}

### Example 2

Target Question: After Ethan reconnected the projector cable in the meeting room, who reminded everyone to close the curtains?
Candidate Options:
A: Emma
B: Sophia
C: Liam
D: Daniel
Anchor Time: DAY4_10360000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY4_10360000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "I first need the right local event chain, so I should locate the meeting-room segment where Ethan reconnects the projector cable.",
  "action": "global_retrieve",
  "query": "meeting room projector cable reconnect Ethan screen",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY4_10360000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY4_10290000 -> DAY4_10400000] [Episodic]
Ethan reconnects the projector cable and the screen comes back on. People continue talking about the screen and room lighting.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=meeting room projector cable reconnect Ethan screen | time_window=['DAY1_00000000', 'DAY4_10360000']

Response:
{{
  "thought": "The local range is already useful. The missing fact is who made the curtain reminder after the cable was reconnected, so I should stay inside this range and recover that speaker.",
  "action": "window_retrieve",
  "query": "after projector cable reconnect who said close curtains glare screen",
  "hypothesis_option": "",
  "time_window": ["DAY4_10290000", "DAY4_10400000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY4_10302000 -> DAY4_10312000] [Episodic]
Ethan reconnects the projector cable and the screen returns.
>>> [DAY4_10312000 -> DAY4_10322000] [Episodic]
Sophia says, "Close the curtains first, otherwise there is too much glare."
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=meeting room projector cable reconnect Ethan screen | time_window=['DAY1_00000000', 'DAY4_10360000']
- Round 2 | skill=local_zoom_in_skill | action=window_retrieve | query=after projector cable reconnect who said close curtains glare screen | time_window=['DAY4_10290000', 'DAY4_10400000']

Response:
{{
  "thought": "The local range is stable and the answer fact is directly supported. Another retrieval round would only repeat the same local event.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "B",
  "time_window": ["", ""]
}}
