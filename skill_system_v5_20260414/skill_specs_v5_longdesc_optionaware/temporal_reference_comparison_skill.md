---
name: temporal_reference_comparison_skill
description: Use this skill when the answer cannot be recovered until the correct temporal reference, occurrence, boundary, or comparison target has been resolved first. This includes first, last, previous, next, compared-to-first, compared-to-last, this-time-versus-that-time, and change-before/after questions. Do not use it when one dominant local span already contains the decisive evidence, or when the main job is broader evidence integration rather than temporal reference resolution.
---

# Rules

Core route:
First resolve the correct temporal reference, occurrence, or comparison target. Only then recover the local fact or state needed for the answer.

Action preferences:
- `text_retrieve`: use when the correct occurrence, boundary, or comparison target is not stable yet.
- `interval_read`: use when the reference side or comparison side is already identified and the next step is local verification inside a small window.
- `visual_retrieve`: use only when the temporal reference is already stable and only one visible fact remains unresolved.
- `finish`: use only when the reference resolution and the needed fact or comparison are already strong enough to distinguish the options.

Priority rules:
1. Do not answer from a plausible occurrence until you have enough reason to believe it is the correct reference for the question.
2. For first, last, previous, next, before, after, and compared-to-first/last questions, the first retrieval should usually target candidate occurrence discovery rather than local fact recovery.
3. For comparison questions, keep the reference side and the comparison side separate. Once the reference side is stable enough, move to the comparison side instead of re-querying the same side.
4. When a candidate occurrence is already known, the next step should usually either verify the relevant temporal side or read the local window around the occurrence with `interval_read`.
5. Do not merge temporal reference selection and detailed fact recovery into one vague retrieval step when the reference is still uncertain.

Option-aware verification:
1. After identifying the candidate occurrence, use the evidence inside that occurrence to test which options actually fit it.
2. If the question is a temporal comparison plus option choice, do not finish after selecting the reference alone. The correct occurrence must still separate the live options.
3. For this-time-vs-last-time and change questions, keep track of which option is supported by the reference side and which option is weakened by the comparison side.
4. If the current reference side supports multiple options, retrieve the missing comparison-side evidence before `finish`.

Common failure modes:
1. Repeating the reference-side search even after the reference is already stable enough.
2. Treating the first plausible occurrence as the answer without verifying that it is truly the required one.
3. Comparing two states after observing only one side.
4. Finishing after resolving the occurrence but before using that occurrence to eliminate the remaining candidate options.

# Examples

### Example 1

Target Question: What happened right after the last time Olivia handed me the blue folder?
Candidate Options:
A: Checked the seating chart
B: Started cleaning the table
C: Went downstairs
D: Opened the supply box
Anchor Time: DAY3_18300000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_18300000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "I first need the candidate handover occurrences and must identify which one is truly the last valid reference.",
  "action": "text_retrieve",
  "query": "Olivia hand me blue folder pass document",
  "time_window": ["DAY1_00000000", "DAY3_18300000"]
}

### Example 2

Target Question: Who is missing compared to when we first started the puzzle?
Candidate Options:
A: Emma
B: Leo
C: Nora
D: David
Anchor Time: DAY1_12462700

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_12462700: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "This is a temporal comparison problem. I need the reference-side participant set from the first puzzle-start occurrence before I can compare it to the current state.",
  "action": "text_retrieve",
  "query": "first puzzle start participant set people together",
  "time_window": ["DAY1_00000000", "DAY1_12462700"]
}
