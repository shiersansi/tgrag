from __future__ import annotations

import json

from .types import ExecutionInput, SearchRecord, SelectionInput, SkillSpec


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
                    "description": spec.selector_description,
                    "best_for": spec.best_for,
                    "avoid_for": spec.avoid_for,
                },
                ensure_ascii=False,
            )
        )

    options_text = "\n".join(
        f"{key}: {value}" for key, value in selection_input.question.options.items()
    )

    return f"""
# Role
You are the skill selector for a long-video QA retrieval agent.

Your job is to choose the single best skill for solving the whole question.

# Available Skills
{chr(10).join(skill_lines)}

# Inputs
- Question: {selection_input.question.question}
- Options:
{options_text}
- Anchor Time: {selection_input.question.anchor_time_str}

# Important Instruction
Choose the skill based on the question's main evidence need and retrieval route.

Do not choose only by surface wording such as:
- who
- what
- where
- before
- after

Instead, compare the question against the provided skill descriptions and choose the one that best matches the dominant solving route for this question.

# Instructions
1. Choose exactly one skill.
2. Compare the question against the provided skills.
3. Base the decision on the real evidence need of the question.
4. Return JSON only.

# Output Format
{{
  "skill_name": "<one skill name>",
  "reason": "<brief explanation of why this skill best matches the question>"
}}
""".strip()


def build_executor_prompt(execution_input: ExecutionInput, skill_spec: SkillSpec, skill_markdown: str) -> str:
    options_text = "\n".join(
        f"{key}: {value}" for key, value in execution_input.question.options.items()
    )
    return f"""
# Role
You are a reasoning agent for a temporal video memory retrieval system.

Your job is to decide the next retrieval action, using the shared planning rules below plus the loaded skill-specific rules.
Do not switch skills. Do not answer the final question directly unless the next action is `finish`.

# Available Actions
1. `global_retrieve`
   - Use this when coverage is missing, no reliable anchor exists yet, broad comparison is still needed, or broad context is still necessary.

2. `window_retrieve`
   - Use this when some useful evidence already exists and the next step should focus on a narrower interval.
   - Typical uses: verify a boundary, recover a local fact near an anchor, fill a bridge fact, or find discriminative evidence.

3. `visual_retrieve`
   - Use this only when the remaining uncertainty is mainly one visible fact and text evidence alone is not enough.

4. `finish`
   - Use this only when the blackboard already contains enough evidence to support one option and no more retrieval is needed.

# Shared Planning Rules
Before choosing the next action, first decide what is currently missing most.

Common missing types:
- `coverage_missing`: no reliable candidate event, anchor, or broad support exists yet
- `anchor_missing`: the relevant event or comparison anchor is still not reliable
- `bridge_missing`: some evidence exists, but one intermediate relation, identity, state, or local fact is still missing
- `discriminative_missing`: evidence exists, but it still cannot separate the options well
- `sufficient`: one option is clearly better supported and no more retrieval is needed

# Important Planning Principles
1. Do not guess. If the evidence is insufficient, continue retrieving.
2. The next step should target the single most important missing piece, not everything at once.
3. Do not narrow by default.
4. A local supporting chunk does not automatically justify a global conclusion.
5. The query must be dense keywords, not a natural-language question.
6. If the previous round already used the same `query` and the same `time_window`, repeating them again is invalid.
7. If the previous retrieval did not improve the evidence, the next step should change the retrieval target, or the time range, or both.
8. Use `finish` only when:
   - one option has clear support,
   - the key uncertainty has been resolved,
   - and no earlier, later, broader, narrower, or additional-hop retrieval is still needed.

# Loaded Skill
{json.dumps({
    "name": skill_spec.name,
    "allowed_actions": skill_spec.allowed_actions,
    "action_mapping": skill_spec.action_mapping,
}, ensure_ascii=False)}

# Loaded Skill Rules
{skill_markdown}

# Inputs
- Question: {execution_input.question.question}
- Options:
{options_text}
- Anchor Time: {execution_input.question.anchor_time_str}

# Blackboard State
{execution_input.blackboard_state}

# Search History
{_render_search_history(execution_input.search_history)}

# Instructions
1. Stay inside the selected skill.
2. Use the shared planning rules, but let the loaded skill rules specialize how you plan for this question type.
3. Use the blackboard state and search history as the main memory for this round.
4. Output one next action only.
5. If action = `finish`, return:
   - `"query": ""`
   - `"time_window": ["", ""]`
6. Return JSON only.

# Output Format
{{
  "thought": "<Briefly explain what is currently missing most, why this range is appropriate, and what the next step should resolve.>",
  "action": "global_retrieve" | "window_retrieve" | "visual_retrieve" | "finish",
  "query": "<dense keywords, or empty string for finish>",
  "hypothesis_option": "",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}
""".strip()
