---
name: local_zoom_in_skill
description: A whole-problem route skill for questions whose answers mainly depend on one dominant local evidence region. Use it when the decisive evidence is concentrated in one local event, one local dialogue window, one bounded operation process, or one bounded explanation or demonstration segment, and the main job is to locate that region and then recover the missing actor, object, source, relation, step, or statement detail inside it or directly around it. Do not use it for broader semantic questions such as overall meaning, preferences, habits, plans, intentions, discussion conclusions, or other questions that still depend on distributed evidence. Do not use it when the main job is to select the boundary-correct occurrence among multiple same-kind events.
---

# Local Zoom-In Skill

## Rules

Core route:
First find the dominant local evidence region that the answer truly depends on. After that region is stable, recover the still-missing local fact inside it or directly around it.

Action preferences:
- `text_retrieve`: use when no reliable dominant local region exists yet.
- `interval_read`: use when a likely local region already exists and the next step should recover the specific missing fact, bridge, or discriminative detail inside or right around that region.
- `visual_retrieve`: use only when the remaining uncertainty is mainly one visible fact inside an already stable local region.
- `finish`: use only when the asked fact is directly supported strongly enough to distinguish among the options.

Skill-specific rules:
1. The core job of this skill is to find the right local evidence region first. The answer should come from that region, not from a vaguely related clip.
2. If no reliable dominant local region exists yet, the next step should still prioritize locating that region rather than answering local details too early.
3. Once a reliable dominant local region already exists, the next step should usually stop repeating broad whole-question retrieval and instead target the most important missing local gap.
4. The most common missing local gaps in this skill are:
   - who did it
   - who joined or helped
   - where an object came from or where it was before
   - what happened immediately before or after inside the same local chain
   - which step happened first inside a bounded process
   - what statement, answer, or option is directly supported inside that local range
   - whether one candidate statement is supported inside that local range
5. Finding the relevant scene is not the same as recovering the asked fact. If the current evidence only shows that the scene is related, but still does not directly support the asked actor, relation, source, state, result, statement content, or local order, the next step should keep filling that gap.
6. After the local range is stable, the query should shift from the whole event description to the missing fact itself, and it should often include option-level contrast terms when they help discrimination.
7. Time cues such as before, after, just now, or later often serve local recovery in this skill rather than occurrence-level temporal comparison. If the main job is still to recover a missing fact inside one local range or directly around it, it remains a local zoom-in problem.
8. Use this skill for verification or not-correct style questions only when the supporting and refuting evidence is mainly concentrated in the same dominant local region. If support and refutation still spread across different segments, the problem is not truly local.
9. The most common failure mode in this skill is stopping at a relevant local clip without recovering the asked fact itself. After the dominant local region is found, the next step should usually target the asked fact directly instead of re-describing the same event.
10. If the previous retrieval already targeted the same local gap and did not improve the evidence, the next step must change the query focus, the local range, or the unresolved slot. Do not loop on near-duplicate local queries.
11. Finishing is justified only when one option is directly supported by the local evidence or when the local evidence clearly eliminates the alternatives. Mere absence in a loosely related clip is not enough.

## Examples

### Example 1

Target Question: Where was the spare battery before Noah inserted it into the flashlight?
Candidate Options:
A: In the side pouch
B: In the desk drawer
C: In the backpack front pocket
D: In the plastic basket
Anchor Time: DAY3_19150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_19150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "I first need the dominant local event region around Noah inserting the battery into the flashlight. Since no reliable region exists yet, I should globally locate that event first.",
  "action": "global_retrieve",
  "query": "Noah flashlight battery insert install spare battery",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_19150000"]
}}

## Round 2
Current Blackboard State:
>>> [DAY3_19120000 -> DAY3_19152000] Noah inserts a spare battery into the flashlight.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=Noah flashlight battery insert install spare battery | time_window=['DAY1_00000000', 'DAY3_19150000']

Response:
{{
  "thought": "The dominant local region is already stable. The missing fact is the battery's source before insertion, so the next step should stop re-searching the whole event and recover that local pre-state directly.",
  "action": "window_retrieve",
  "query": "battery before insert flashlight source pouch drawer backpack basket",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_19152000"]
}}

## Round 3
Current Blackboard State:
>>> [DAY3_19120000 -> DAY3_19152000] Noah inserts a spare battery into the flashlight.
>>> [DAY3_19090000 -> DAY3_19120000] Noah takes the spare battery out of the backpack front pocket.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=Noah flashlight battery insert install spare battery | time_window=['DAY1_00000000', 'DAY3_19150000']
- Round 2 | skill=local_zoom_in_skill | action=window_retrieve | query=battery before insert flashlight source pouch drawer backpack basket | time_window=['DAY1_00000000', 'DAY3_19152000']

Response:
{{
  "thought": "The source fact inside the dominant local region is now recovered, and the answer is stable enough to finish.",
  "action": "finish",
  "query": "",
  "hypothesis_option": "C",
  "time_window": ["", ""]
}}

### Example 2

Target Question: In the mixing demonstration, what ingredient is added to the beaker first?
Candidate Options:
A: Salt
B: Sugar
C: Water
D: Oil
Anchor Time: DAY1_23595900

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_23595900: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{{
  "thought": "This question depends on one bounded demonstration segment, not on distributed evidence across the whole video. I should first locate the local mixing segment.",
  "action": "global_retrieve",
  "query": "mixing demonstration beaker add ingredient first experiment",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_23595900"]
}}

## Round 2
Current Blackboard State:
>>> [DAY1_10150000 -> DAY1_10300000] The video shows a step-by-step beaker mixing demonstration.
Search History:
- Round 1 | skill=local_zoom_in_skill | action=global_retrieve | query=mixing demonstration beaker add ingredient first experiment | time_window=['DAY1_00000000', 'DAY1_23595900']

Response:
{{
  "thought": "The dominant local demonstration region is already found, but the asked fact is still missing: which ingredient is added first. The next step should recover that local step order directly inside this range.",
  "action": "window_retrieve",
  "query": "first add beaker water salt sugar oil order",
  "hypothesis_option": "",
  "time_window": ["DAY1_10150000", "DAY1_10300000"]
}}
