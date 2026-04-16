---
name: option_discrimination_skill
description: Use this skill only when the question itself asks for statement-level, explanation-level, or conclusion-level judgment, and the options must be evaluated as whole propositions. The dominant bottleneck is whole-option verification, not ordinary fact recovery. Do not use it for normal who / what / where / when / why / which-person / which-object / which-time / how-many questions when the answer can be obtained by locating evidence and recovering the underlying fact, even if the final answer is selected from multiple options.
---

# Rules

Core route:
Organize retrieval around whole candidate propositions. The goal is to support, refute, or eliminate entire option-level claims as efficiently as possible.

Action preferences:
- `text_retrieve`: default action for finding support, contradiction, or elimination evidence for whole candidate propositions.
- `interval_read`: use when the proposition-level contrast has already narrowed to one bounded local window that needs direct checking.
- `visual_retrieve`: use only when the final distinction among whole options depends on one visible fact.
- `finish`: use only when the current evidence clearly separates the best-supported proposition from its strongest competitors.

Priority rules:
1. Use this skill only when the question stem itself asks for statement judgment, explanation judgment, conclusion judgment, inconsistency detection, or best-supported interpretation.
2. If the options are merely candidate answers to an underlying fact question, do not use this route. That belongs to bounded, temporal, or distributed evidence solving.
3. If one option currently leads, the next step should usually test its strongest missing support or its strongest possible refutation.
4. Make the key proposition-level contrast explicit in the retrieval query. Focus on what would separate whole options, not on generic topic words.
5. Do not keep this route once the problem has collapsed into one bounded factual span; switch to local verification.

Common failure modes:
1. Recasting a normal fact question as proposition-level discrimination just because it has four options.
2. Searching only for support for the current intuitive option.
3. Ignoring the strongest competing option.
4. Staying in option-level retrieval even after the problem has collapsed into one factual verification window.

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
  "thought": "This is a proposition-level option judgment problem. I should retrieve evidence that supports or refutes the candidate statements rather than chase one isolated fact.",
  "action": "text_retrieve",
  "query": "flower materials postcards vases outdoor collect food only",
  "time_window": ["DAY1_00000000", "DAY2_14150000"]
}

### Example 2

Target Question: Which explanation is best supported by the video evidence?
Candidate Options:
A: They delayed because one person was missing.
B: They delayed because the room was still being cleaned.
C: They delayed because the package had not arrived.
D: They delayed because the key item was broken.
Anchor Time: DAY3_18000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY3_18000000: UNEXPLORED]
Search History:
No searches performed yet.

Response:
{
  "decision": "retrieve",
  "thought": "This asks for explanation-level judgment among whole competing claims. I need retrieval that separates these explanations rather than just one local fact.",
  "action": "text_retrieve",
  "query": "delay missing person room cleaning package not arrived item broken explanation",
  "time_window": ["DAY1_00000000", "DAY3_18000000"]
}
