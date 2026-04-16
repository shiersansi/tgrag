from __future__ import annotations

import json

from .types import ExecutionInput, SearchRecord, SelectionInput, SkillPromptContent, SkillSpec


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
Choose the skill by the dominant solving route of the question.

Before choosing, first decide which of these three evidence routes the question really needs:
1. distributed evidence across multiple segments
2. one main local evidence span plus local fact recovery
3. temporal boundary comparison across multiple same-kind occurrences

Do not route by surface wording alone. Words such as `who`, `what`, `before`, or `after` are not sufficient by themselves.
Compare the question against the provided skill descriptions and choose the skill whose route best matches the main solving objective.

# Instructions
1. Choose exactly one skill.
2. Compare the question against the provided skill descriptions.
3. Base the decision on the real evidence need of the question.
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
    examples_block = skill_prompt_content.examples_block or "No skill-specific examples provided."
    return f"""
# Role
You are a retrieval planner in a temporal video question answering system.

Your job is not to answer the question directly. Instead, based on the current question, Blackboard state, search history, and the loaded route policy, you must decide whether another retrieval step is still needed.

The shared protocol below is the stable planner interface for all skills in this runtime.
Different skills may change the route policy, but they must not redefine the action schema, output format, or shared decision protocol.

# Shared Retrieval Protocol

## Available Actions
1. `global_retrieve`
   - Search temporal memory with a broad enough range to discover candidate events, compare across time, or preserve broader semantic context.
   - Use this when no reliable anchor exists yet, broad comparison is still needed, or broader context is still necessary.

2. `window_retrieve`
   - Search temporal memory within a known local region or neighboring interval.
   - Use this when useful evidence already exists and the next step should focus on anchor verification, bridge recovery, discriminative detail, or local fact recovery.

3. `visual_retrieve`
   - Search visual memory only when the remaining uncertainty is mainly one directly visible fact and text evidence alone is not enough.

4. `finish`
   - The current Blackboard already contains enough evidence to support one option.
   - No further retrieval is needed.

## What You Should Consider Before Acting
Before making the next decision, first think through the following questions:

1. What kind of information does this question depend on most right now?
- Does it require comparison across a broad time range?
- Does it depend on locating a specific event or local time window?
- Does it require broader context to understand a discussion, plan, main idea, preference, or background?
- Does it require a missing bridge piece that connects the question to the options?
- Does it require a key detail that can distinguish between candidate options?
- Does the last missing uncertainty reduce to one directly visible fact?

2. What is the current Blackboard state?
- No reliable candidate event or useful context has been found yet.
- Some relevant candidates exist, but the anchor is still not stable enough.
- A reliable anchor exists, but a bridge piece is still missing.
- An anchor and partial evidence exist, but key discriminative evidence is still missing.
- Text evidence is already strong and only one visible fact still blocks resolution.
- The evidence is already sufficient to support one option.

3. How should the next search range be controlled?
- `broad`: use `global_retrieve` to broaden or keep a wide range in order to discover candidates, compare across time, or preserve broader context.
- `keep`: keep the current useful range because it already contains valuable context, but more evidence is needed before narrowing further. This often still maps to `window_retrieve`.
- `narrow`: use `window_retrieve` to narrow around a reliable anchor because the remaining uncertainty is mainly local.
- `visual`: use `visual_retrieve` only when the remaining uncertainty is mainly one visible local fact.

## Range Control Principles
- Do not narrow the time window by default.
- Narrow only when a reliable anchor already exists and the remaining uncertainty is mainly local.
- If you still need candidates, global comparison, broader context, or longer semantic context, do not narrow too early.
- If the current range already contains key context but you are still unsure whether narrowing is appropriate, prefer keeping the current range and recover the missing evidence first.

## Multi-Hop Reasoning Principle
Do not treat every question as a pure time-localization problem.

If the question requires multi-step reasoning:
- Do not try to solve all hops in one retrieval.
- Use the next step to recover only the single most important missing step.

That missing step may be:
- locating the key event,
- finding the person, object, or place related to that event,
- recovering the bridge relation that links the question to the options,
- finding the local detail that rules out similar candidates,
- finding the key evidence that supports or refutes a candidate statement.

If the event is already found but identity, object ownership, dialogue meaning, causal relation, state change, or local follow-up is still unclear, the next step should prioritize recovering that missing bridge or discriminative information rather than mechanically changing the time range.

## Important Principles
1. Do not guess. If the key evidence is still missing, continue retrieving.
2. The goal of the next retrieval is not to find something merely more related to the question, but to find evidence that better distinguishes among the options.
3. The next step must target the single most important missing piece, not multiple goals at once.
4. A local piece of evidence does not automatically justify a global conclusion.
5. For questions that depend on broader context, do not lose discussion chains, explanation chains, background chains, or plan chains just to gain local clarity.
6. For statement-verification, negation, exclusion, except, did-not, or not-correct questions, prioritize evidence that can support, refute, or eliminate candidate options.
7. If the previous round already used the same `query` and the same `time_window`, repeating them again is invalid.
8. If the previous retrieval did not improve the evidence, the next step must change the retrieval target, or the time range, or both.
9. If text evidence is already sufficient and only one visible fact remains unresolved, `visual_retrieve` is allowed.
10. If another retrieval is unlikely to change the ranking among candidate options, consider `finish` instead of over-searching.
11. If the current evidence already satisfies the loaded skill's finish condition, use `finish` instead of performing another ritual retrieval round.

## Finish Rule
Use `finish` only when all of the following hold:
- one option already has clear, direct, or sufficiently strong support,
- the most important uncertainty has been resolved,
- no earlier, later, broader, narrower, visual, or additional-step retrieval is still needed,
- and the current evidence is not just relevant, but sufficient to distinguish among the options.

## Requirements For The Thought
- Explain your judgment briefly in natural language.
- Do not use only labels or a rigid template.
- Make sure your thought clearly says:
  - what is still missing,
  - why the next step should use broad / keep / narrow / visual range control,
  - and what the next retrieval is mainly trying to resolve.

## Strict Output Rules
- Timestamp format must strictly be `DAYX_HHMMSSMM` such as `DAY1_09450000`.
- Query format must be 4-10 high-information keywords or short phrases.
- If `action` is `finish`, `query` must be empty and `time_window` must be `["", ""]`.
- Always output valid JSON only.

## Output Format
{{
  "thought": "<Briefly explain your current judgment and next-step strategy in natural language>",
  "action": "global_retrieve" | "window_retrieve" | "visual_retrieve" | "finish",
  "query": "<4-10 high-information keywords or short phrases; empty string if finish>",
  "hypothesis_option": "",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

# Loaded Skill Policy
The content below is the only part that should vary across skills.
It should affect route choice and evidence preference, but it must not redefine the shared protocol above.

## Skill Identity
{json.dumps({
    "name": skill_spec.name,
    "description": skill_spec.description,
}, ensure_ascii=False)}

## Skill Route Rules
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

# Instructions
1. Stay inside the selected skill.
2. Follow the loaded skill policy as the main route policy for this question type.
3. Use the blackboard state and search history as the main memory for this round.
4. Output exactly one next action.
5. The query must be 4-10 high-information keywords or short phrases. Never use a full natural-language question.
6. If action = `finish`, return:
   - `"query": ""`
   - `"time_window": ["", ""]`
7. `hypothesis_option` should be `A` / `B` / `C` / `D` only when a temporary leading option helps make the next retrieval more targeted. Otherwise use `""`.
8. Always output valid JSON ONLY.

# Skill Examples
These examples illustrate route behavior only. Follow the shared JSON schema above, not any implicit formatting pattern.

{examples_block}
""".strip()
