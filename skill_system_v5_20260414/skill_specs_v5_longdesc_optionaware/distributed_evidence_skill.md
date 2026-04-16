---
name: distributed_evidence_skill
description: Use this skill when the answer mainly depends on integrating evidence from multiple separated segments rather than extracting one detail from one bounded span. It fits repeated behavior, habits, aggregation, cross-segment verification, and broader judgments that genuinely require distributed support. Do not use it when one dominant local span is already decisive, or when the main job is to first resolve the correct temporal reference or occurrence.
---

# Rules

Core route:
Accumulate distributed support before committing to a conclusion. The main job is to build a cross-segment judgment, not to answer from one locally relevant clip.

Action preferences:
- `text_retrieve`: default action for discovering additional supporting, refuting, or aggregating evidence across separated segments.
- `interval_read`: use only when the broader judgment is already mostly stable and one remaining local blocker needs a bounded verification.
- `visual_retrieve`: use only when the broader judgment is already strong and only one visible fact remains unresolved.
- `finish`: use only when the accumulated evidence already distinguishes among the options.

Priority rules:
1. If the current evidence still comes mainly from one segment or one narrow cluster, continue building distributed support.
2. The next retrieval should add one of the following: another supporting segment, a segment that separates close candidates, a segment that refutes a tempting alternative, or a segment that closes an aggregation gap.
3. For habit, repeated behavior, aggregation, and cross-segment verification questions, do not stop after one convenient mention.
4. If repeated broad retrieval is not improving discrimination, change the retrieval angle instead of paraphrasing the same query.
5. Only switch to `interval_read` when the broader judgment is already mostly formed and one bounded local verification remains.

Option-aware verification:
1. Accumulate evidence by candidate option, not only as a free-form summary. Track which options gain support and which options lose support as new segments arrive.
2. If two options are still both compatible with the current multi-segment picture, the next retrieval should target the missing contrast rather than add another generic supporting segment.
3. For habit, preference, plan, summary, and "who usually" questions, do not `finish` until the current distributed evidence clearly separates the leading option from the strongest alternative.
4. If one option is winning only because the other options have not been checked in enough segments, continue retrieving.

Common failure modes:
1. Treating one semantically relevant segment as if it were a global conclusion.
2. Shrinking into a local route too early.
3. Repeating broad retrieval without changing the retrieval angle when discrimination is not improving.
4. Writing a plausible overall summary without actually separating the candidate options.

# Examples

### Example 1

Target Question: What do I usually do after finishing in the kitchen?
Candidate Options:
A: Go back to bed
B: Check my phone at the door
C: Talk with the group in the living room
D: Leave the house immediately
Anchor Time: DAY3_23595900

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_23595900: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "This asks about a repeated pattern rather than one local event. I need distributed support from multiple relevant moments.",
  "action": "text_retrieve",
  "query": "usually after kitchen finish repeated behavior after leaving kitchen",
  "time_window": ["DAY1_00000000", "DAY3_23595900"]
}

### Example 2

Target Question: Which statement is best supported by the overall video evidence?
Candidate Options:
A: They discussed only food once
B: They repeatedly prepared flower-related materials
C: They never talked about gifts
D: They avoided outdoor activities
Anchor Time: DAY2_14150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_14150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "I need support from multiple separated segments to judge which statement is best supported overall.",
  "action": "text_retrieve",
  "query": "flower materials repeated preparation gifts outdoor discussion",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}
