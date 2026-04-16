---
name: local_zoom_in_skill
description: A whole-problem route skill for questions whose answers mainly depend on one bounded evidence span. Use it when the main job is to locate the right local range and then recover the missing fact inside that range or directly around it. Time cues may help localize the span, but the route does not require comparing multiple same-kind occurrences to choose a temporal boundary.
---

# Local Zoom-in Skill

## 1. Core Route

First locate the right local range. Then recover the missing fact inside that range or directly around it. If the current range already answers the question, finish directly. If the current range is stable but the answer is still missing, retrieve the missing local fact rather than re-searching the whole event again.

This skill may execute **at most 5 actions** in total.

## 2. Available Actions

- `global_retrieve`
  - Use it to find the right local range when no reliable range has been established yet.
  - Use it when the current candidate range is still too weak or too ambiguous.
  - The goal is to locate the correct local evidence span, not to answer from a vaguely related clip.

- `window_retrieve`
  - Use it when the current range is already useful and the next step should stay inside or directly around that range.
  - It may be used to narrow the range, move to a finer granularity, recover the missing fact inside the current range, or recover a directly related earlier-or-later fact around the current range.
  - It does not mean forced shrinking. If the current range is already sufficient, there is no need to shrink only for formality.

- `visual_retrieve`
  - Use it only when the local range is already stable and the remaining uncertainty is mainly one visible detail.
  - It does not replace local range recovery or missing-fact recovery from text evidence.

- `finish`
  - Use it only when a reliable local range has been established and the asked fact is already directly supported inside that range or directly around it.

## 3. Core Rules

1. First find the right local range, then answer from that range.  
   The central job of this skill is to locate the bounded evidence span that the question truly depends on. Do not answer from a vaguely related clip before the relevant local range is stable enough.

2. If the local range is still missing or too weak, continue recovering the range first.  
   When no reliable local range has been found, or the current candidate range is still too ambiguous, do not rush into answering from partial overlap alone.

3. Do not answer from co-presence alone.  
   The fact that a person, object, or scene appears in the same segment is not enough. The asked relation, state, action detail, source, result, or local meaning must be directly supported.

4. Once the right local range is already found, do not keep doing broad whole-question retrieval unless later evidence shows that range was wrong.  
   Broad search is for locating the correct range, not for repeating the whole problem after the local target is already clear.

5. If the current range is stable but the answer is still missing, first identify the missing local fact and retrieve that gap directly.  
   The missing fact may be identity, relation, state, source, action detail, location, plan, next step, cause, result, or another directly related nearby fact.

6. `window_retrieve` should stay tied to the same local target.  
   Once a useful range exists, the next query should become more discriminative about the trigger, object, relation, state, or nearby result inside that same local target, rather than restarting broad search.

7. Do not keep re-searching the same event description after the local range is already stable.  
   If the previous round already used the same query and the same time window, repeating them again is invalid. Switch to the missing fact itself or to a directly related nearby fact.

8. Do not shrink only for formality.  
   If the current range already directly supports the answer, finish. Shrinking or moving to a finer scale is useful only when it adds missing discriminative evidence.

9. Time cues may appear in this skill, but they are serving local recovery here rather than occurrence-level temporal comparison.  
   A question may still mention before, after, or a nearby temporal relation, but if the main task is to recover a fact inside one local range or directly around it, it still belongs to this skill.

10. If the current range already contains the answer, do not force another action just because a smaller scale might exist.  
    Extra narrowing is only justified when the current evidence is still too weak or still misses the asked fact.

11. Use `finish` only when all of the following are true:
    - a reliable local range has been found
    - the asked fact has been directly recovered in that range or directly around it
    - one option is clearly better supported than the others
    - further shrinking or extra retrieval is unlikely to add useful discriminative evidence

12. Do not `finish` in any of the following cases:
    - the local range is still unstable
    - identity, relation, state, source, or action detail is still missing
    - the current evidence only shows scene overlap or object co-presence without the asked fact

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

## 5. Worked Examples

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
