---
name: distributed_evidence_skill
description: The main difficulty is not locating one local span and not selecting one correct occurrence first. The answer must be supported by integrating evidence across multiple separated time spans.

Use this skill when:
- the question is about habits, preferences, or repeated behavior
- the question is about a broader plan, discussion theme, summary, or main idea
- the question requires checking consistency across multiple separated segments
- the answer requires support accumulated from multiple time points
- no single local span is sufficient on its own, and distributed evidence must be combined

Choose this skill over other skills when:
Evidence aggregation itself is the main and most primary bottleneck. If the question becomes answerable after finding one local span, or after selecting one correct occurrence, then this should not be the preferred skill.

Typical question patterns:
- What are we planning to do overall today?
- What is the main topic of this long discussion?
- What does this person usually prefer?
- Is this behavior repeated over time?
- Which summary best matches the full process?
- Is this statement jointly supported by multiple separated segments?
- What is the longer-term plan, division of labor, preference, or habit?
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

Common failure modes:
1. Treating one semantically relevant segment as if it were a global conclusion.
2. Shrinking into a local route too early.
3. Repeating broad retrieval without changing the retrieval angle when discrimination is not improving.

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
