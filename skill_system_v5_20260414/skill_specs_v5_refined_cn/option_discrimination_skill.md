---
name: option_discrimination_skill
description: Use this skill when the dominant bottleneck is discriminating among candidate options by finding support, contradiction, elimination, or comparison evidence for them. The core job is option-level verification rather than simple fact lookup, simple local span recovery, or pure temporal reference resolution. Do not use it when one bounded span directly answers the question, or when the main job is broader evidence integration or temporal reference resolution.
---

# Rules

Core route:
Organize retrieval around the candidate options. The goal is to increase discrimination among them as efficiently as possible.

Action preferences:
- `text_retrieve`: default action for finding support, contradiction, or elimination evidence for the candidate options.
- `interval_read`: use when one or two candidate options already narrow the problem to a bounded local window that needs direct checking.
- `visual_retrieve`: use only when the final distinction among options depends on one visible fact.
- `finish`: use only when the current evidence clearly ranks the options strongly enough.

Priority rules:
1. If the options reveal the key contrast, make that contrast explicit in the retrieval query.
2. For correct / not correct / true / not true / according to the video questions, consider both support and contradiction rather than searching only for support.
3. If one option currently leads, the next step should often look for its strongest missing support or its strongest possible refutation.
4. If the evidence has already narrowed the problem to one bounded local window, switch to `interval_read` for direct verification.
5. Do not convert an option discrimination problem into a vague theme-summary problem unless the options truly require broader synthesis.

Common failure modes:
1. Searching only for support for the current intuitive option.
2. Ignoring the contrast revealed by the options.
3. Entering local verification too early before the key option differences are clear.

# Examples

### Example 1

Target Question: Which of the following statements is not correct according to the video?
Candidate Options:
A: They discussed flower arranging materials more than once.
B: They only talked about food and never about craft materials.
C: They mentioned postcards and vases during preparation.
D: They discussed collecting items outdoors.
Anchor Time: DAY2_14150000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY2_14150000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "This is an option discrimination problem. I should retrieve evidence that supports or refutes the candidate statements rather than chase one isolated fact.",
  "action": "text_retrieve",
  "query": "flower materials postcards vases outdoor collect food only",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}

### Example 2

Target Question: Which of the following statements is not correct according to the video?
Candidate Options:
A: They discussed flower arranging materials more than once.
B: They only talked about food and never about craft materials.
C: They mentioned postcards and vases during preparation.
D: They discussed collecting items outdoors.
Anchor Time: DAY2_14150000

## Round 2
Current Blackboard State:
>>> [DAY2_13300000 -> DAY2_14040000] The disagreement now centers on one bounded preparation discussion window.
Search History:
- Round 1 | skill=option_discrimination_skill | action=text_retrieve | query=flower materials postcards vases outdoor collect food only | time_window=['DAY1_00000000', 'DAY2_14150000']

Response:
{
  "decision": "retrieve",
  "thought": "The key option contrast now depends on one bounded discussion window, so direct local verification is the most efficient next step.",
  "action": "interval_read",
  "query": "food craft materials discussion exact claim",
  "time_window": ["DAY2_13300000", "DAY2_14040000"]
}
