---
name: generic_default_skill
description: Use this fallback skill when no specialized skill has a clearly satisfied applicability boundary, or when the problem is mixed, underspecified, or structurally unclear before the first retrieval round. Its purpose is to avoid forcing the question too early into an ill-fitting specialized route. Do not use it when a specialized skill is clearly applicable.
---

# Generic Default Skill

## Rules

Core route:
Do not commit too early to a specialized route. Start flexibly, then let the first useful evidence reveal whether the real structure is bounded, temporal-reference driven, distributed, or still mixed.

Action preferences:
- `text_retrieve`: default action when the real structure of the problem is still unclear.
- `interval_read`: use when the first evidence already exposes one useful bounded window worth checking directly.
- `visual_retrieve`: use only when the remaining uncertainty collapses to one visible fact.
- `finish`: use only when the current evidence already distinguishes among the options.

Priority rules:
1. Use this route when no specialized skill clearly fits from the question and options alone.
2. The first retrieval should usually maximize structure discovery rather than commit to a narrow theory too early.
3. If later evidence clearly exposes a bounded local span, a temporal reference problem, or a distributed pattern, the next step should follow that structure.
4. Generic fallback is for uncertainty, not for permanent vagueness. Once the structure is clearer, exploit it.
5. If the evidence is still mixed and underdetermined, keep retrieving rather than forcing an early finish.

Option-aware verification:
1. Even in fallback mode, use the options to shape retrieval. Prefer queries that can separate the leading candidates rather than only retrieve broadly related context.
2. After each retrieval, ask which options gained support, which options lost support, and what evidence is still missing to separate the top candidates.
3. Do not finish while multiple options remain similarly plausible.
4. For `why`, `plan`, `preference`, `responsibility`, and future-action questions, require one extra round of candidate separation if the current evidence still fits more than one option.

Common failure modes:
1. Inventing a specialized structure too early and over-committing to it.
2. Staying vague for too long after a useful structure has already appeared.
3. Using generic fallback as a substitute for making a sharper second-round decision.
4. Treating a generally relevant clue as sufficient without checking whether it actually separates the options.

## Examples

### Example 1

Target Question: What were we mainly trying to sort out in that conversation?
Candidate Options:
A: a seating arrangement
B: a lunch order
C: a delivery delay
D: a lost key
Anchor Time: DAY2_15450000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_15450000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "The real bottleneck is not yet clear from the question alone, so I should start with a flexible retrieval that exposes the surrounding discussion structure.",
  "action": "text_retrieve",
  "query": "conversation discuss problem arrange order delay key",
  "time_window": ["DAY1_00000000", "DAY2_15450000"]
}

### Example 2

Target Question: What were we mainly trying to sort out in that conversation?
Candidate Options:
A: a seating arrangement
B: a lunch order
C: a delivery delay
D: a lost key
Anchor Time: DAY2_15450000

## Round 2
Current Blackboard State:
>>> [DAY2_15380000 -> DAY2_15450000] One short local discussion window now appears to contain the decisive decision.
Search History:
- Round 1 | skill=generic_default_skill | action=text_retrieve | query=conversation discuss problem arrange order delay key | time_window=['DAY1_00000000', 'DAY2_15450000']

Response:
{
  "decision": "retrieve",
  "thought": "The first round has now exposed a bounded local anchor, so direct interval reading is the best next step.",
  "action": "interval_read",
  "query": "seating lunch order discussion exact decision",
  "time_window": ["DAY2_15380000", "DAY2_15450000"]
}
