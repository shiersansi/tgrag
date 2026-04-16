---
name: local_zoom_in_skill
description: A whole-problem route skill for questions whose answers mainly depend on one dominant local evidence region. Use it when the decisive evidence is concentrated in one local event, one local dialogue window, one bounded operation process, or one bounded explanation or demonstration segment, and the main job is to first locate that region and then recover the missing fact inside it or directly around it. Do not use it for preferences, plans, intentions, discussion conclusions, habits, repeated behaviors, or questions that still depend on evidence distributed across multiple segments.
---

# Local Zoom-In Skill

## Rules

Core route:
First locate the dominant local evidence region. After that region is stable, recover the missing fact inside it or directly around it.

Skill-specific rules:
1. Do not answer from a vaguely related clip. First locate the local region that the question truly depends on.
2. Before the dominant local region is stable, prioritize locating that region rather than jumping to local detail recovery.
3. Once the dominant local region is stable, stop treating the problem as broad retrieval and target the single missing local fact.
4. Use this skill for local verification only when the supporting and refuting evidence is mainly concentrated in the same dominant local region.
5. The common failure mode in this skill is stopping at a relevant local clip without recovering the asked fact itself.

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
  "thought": "I first need the dominant local event region around Noah inserting the battery into the flashlight. No reliable local region exists yet.",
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
  "thought": "The dominant local region is now stable. The missing fact is the battery source before insertion, so the next step should recover that local pre-state.",
  "action": "window_retrieve",
  "query": "battery before insert flashlight source pouch drawer backpack basket",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY3_19152000"]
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
  "thought": "This depends on one bounded demonstration segment, so I should first locate that dominant local region.",
  "action": "global_retrieve",
  "query": "mixing demonstration beaker add ingredient first experiment",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_23595900"]
}}

