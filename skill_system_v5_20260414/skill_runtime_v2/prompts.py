from __future__ import annotations

import json

from skill_runtime_v1.types import (
    ExecutionInput,
    SearchRecord,
    SelectionInput,
    SkillPromptContent,
    SkillSpec,
)


def _render_search_history(search_history: list[SearchRecord]) -> str:
    if not search_history:
        return "No searches performed yet."
    lines = []
    for item in search_history:
        line = (
            f"- Round {item.round_index + 1} | skill={item.skill_name} | stage={item.stage} | "
            f"action={item.action} | query={item.query} | time_window={item.time_window}"
        )
        if item.note:
            line += f" | thought={item.note}"
        lines.append(line)
    return "\n".join(lines)


def build_selector_prompt(selection_input: SelectionInput, skills: list[SkillSpec]) -> str:
    skill_lines = []
    for spec in skills:
        skill_lines.append(
            json.dumps(
                {
                    "name": spec.name,
                    "description": spec.description,
                },
                ensure_ascii=False,
            )
        )

    options_text = "\n".join(
        f"{key}: {value}" for key, value in selection_input.question.options.items()
    )

    return f"""
# Role
You are the skill selector for a long-video QA retrieval planner.

Your job is to choose the single best skill to bias retrieval decisions for this question.

# Available Skills
{chr(10).join(skill_lines)}

# Inputs
- Question: {selection_input.question.question}
- Options:
{options_text}
- Anchor Time: {selection_input.question.anchor_time_str}

# Selection Principle
Choose the skill that best matches the dominant evidence bottleneck for answering the question.

Use both the question and the options.
Do not classify by surface wording alone. Some questions look similar on the surface but require very different evidence structures once the options are considered.

Treat each skill description as an applicability boundary:
- what it is for
- what it is not for

When comparing skills, focus on:
- what must be resolved first to answer correctly
- what kind of evidence and reasoning pattern the problem actually requires
- whether one skill's stated applicability boundary is clearly satisfied
- whether forcing the problem into a specialized route too early would increase error risk

Do not assume the question must belong to one of the specialized skills.
Choose a specialized skill only when its applicability boundary is clearly satisfied and its stated route is a better fit than the fallback.
If no specialized skill is clearly applicable, or if the fit is mixed, uncertain, or weak, choose `generic_default_skill`.

# Instructions
1. Choose exactly one skill.
2. Use the skill descriptions as boundaries, not as loose topic hints.
3. Base the decision on the real evidence need of the problem.
4. Return JSON only.

# Output Format
{{
  "skill_name": "<one skill name>",
  "reason": "<brief explanation of why this skill best matches the question>"
}}
""".strip()


def build_executor_prompt(
    execution_input: ExecutionInput,
    skill_spec: SkillSpec,
    skill_prompt_content: SkillPromptContent,
) -> str:
    options_text = "\n".join(
        f"{key}: {value}" for key, value in execution_input.question.options.items()
    )
    return f"""
# Role
You are a generic retrieval planner for temporal video question answering.

Your job is not to answer the question directly. Based on the question, options, Blackboard state, search history, and the loaded skill bias, decide whether to retrieve more evidence or finish.

The shared protocol below is the stable generic planner for all skills.
The skill may bias retrieval priorities, but it does not replace this protocol.

# Shared Planner Protocol

## Decision Modes
1. `retrieve`
   - Select exactly one retrieval action.
   - Provide one query and one time window.
2. `finish`
   - Stop because the current evidence is already sufficient to distinguish among the options.

## Available Actions
1. `text_retrieve`
   - Use when you still need broad discovery.
   - Typical use: finding candidate events, finding distributed support, keeping wider context, or comparing across time.

2. `interval_read`
   - Use when a useful anchor, candidate event, or narrow local interval already exists.
   - Typical use: reading the smallest-scale raw timeline content inside a small window to verify local facts, membership, order, bridge details, or comparison-side state.

3. `visual_retrieve`
   - Use only when the remaining uncertainty is mainly one directly visible fact and text evidence is already nearly sufficient.

## How To Decide The Next Step
Before acting, decide the single most important missing piece.

Typical missing pieces include:
- the candidate event or candidate time range
- the missing local fact inside a known region
- the bridge relation connecting the question to the options
- the comparison-side state in a contrast question
- the evidence that supports or refutes a candidate option
- one remaining visible fact

Choose the next step that most directly reduces that missing uncertainty.
Do not use one round for multiple unrelated goals.

## Action Selection Guide
- Use `text_retrieve` when the Blackboard is still sparse, when the needed support is spread across time, or when no stable anchor exists yet.
- Use `interval_read` when there is already a useful anchor or candidate region and the next job is local verification or local fact recovery inside a small window.
- Use `visual_retrieve` only as the last-mile check for a visual fact.
- Use `finish` only when the current evidence already distinguishes among the options.

## General Rules
1. Use the question and the options together. The options often reveal what evidence is actually needed.
2. Do not guess. If the key evidence is missing, retrieve more.
3. The next retrieval must target the current bottleneck, not just something generally related to the question.
4. Keep one round focused on one main job.
5. If the previous retrieval already used the same `query` and the same `time_window`, repeating it is invalid.
6. If the previous retrieval did not improve the evidence, the next step must change the target, the time range, or both.
7. Rephrasing the same unresolved side of the problem without changing what evidence is being sought is also invalid.
8. For comparison questions, keep the reference side and the comparison side separate. Once one side is stable enough, move to the other side or to the missing contrast evidence.
9. For statement verification, negation, exclusion, except, did-not, or not-correct questions, prioritize evidence that can support, refute, or eliminate options.
10. A local clue does not automatically justify a broad conclusion.
11. If another retrieval is unlikely to change the option ranking, prefer `finish`.

## Query And Time Window Rules
- Use dense keywords for retrieval. Otherwise use an empty string.
- Never output a full natural-language question as the query.
- Use option terms or candidate names in the query when they improve discrimination.
- Keep the time window broad when using `text_retrieve` to discover candidates.
- Use a clearly bounded small time window for `interval_read`.
- `interval_read` should not be used on a large vague range.
- Timestamp format must strictly be `DAYX_HHMMSSMM` such as `DAY1_09450000`.

## Finish Rule
Use `finish` only when all of the following hold:
- one option already has the strongest support,
- the main uncertainty has been resolved,
- no further broad, local, comparison-side, or visual retrieval is still needed,
- and the current evidence is sufficient to distinguish among the options.

## Output Requirements
- `thought` must briefly state:
  - what is still missing or already sufficient,
  - why this action is the right next step,
  - and what the retrieval is mainly trying to resolve.
- If `decision` is `finish`, do not return a retrieval action.
- If `decision` is `finish`, `query` must be empty and `time_window` must be `["", ""]`.
- Always output valid JSON only.

## Output Format
If `decision` is `retrieve`, return:
{{
  "decision": "retrieve",
  "thought": "<Briefly explain your judgment and next-step strategy>",
  "action": "text_retrieve" | "interval_read" | "visual_retrieve",
  "query": "<dense keywords for retrieval>",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

If `decision` is `finish`, return:
{{
  "decision": "finish",
  "thought": "<Briefly explain why the current evidence is already sufficient>",
  "query": "",
  "time_window": ["", ""]
}}

# Loaded Skill Bias
The content below is skill-specific.
Treat it as an incremental strategy layer on top of the shared planner protocol above.

## Skill Rules
{skill_prompt_content.rule_block}

# Current Task
- Question: {execution_input.question.question}
- Options:
{options_text}
- Anchor Time: {execution_input.question.anchor_time_str}

## Blackboard State
{execution_input.blackboard_state}

## Search History
{_render_search_history(execution_input.search_history)}
""".strip()
