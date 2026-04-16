from __future__ import annotations

import re

from skill_runtime_v1.json_utils import parse_json_from_response
from skill_runtime_v1.registry import SkillRegistry
from skill_runtime_v1.types import ExecutionInput, ExecutionResult, SkillRuntimeState

from .prompts import build_executor_prompt


def _infer_stage(action: str, thought: str, previous_stage: str) -> str:
    action = str(action or "")
    thought_l = str(thought or "").lower()
    if action == "finish":
        return "finish"
    if action == "text_retrieve":
        return "coverage"
    if action == "visual_retrieve":
        return "local_answer"
    if action == "interval_read":
        if any(token in thought_l for token in ["bridge", "intermediate", "relation", "identity", "state change"]):
            return "bridge"
        if any(token in thought_l for token in ["discriminative", "distinguish", "separate options"]):
            return "discriminative"
        if any(token in thought_l for token in ["boundary", "earlier", "later", "first", "last", "anchor"]):
            return "anchor"
        if any(token in thought_l for token in ["local answer", "destination", "afterward", "before it", "who was there"]):
            return "local_answer"
        return "anchor" if previous_stage == "coverage" else previous_stage
    return previous_stage or "coverage"


def _normalize_query_tokens(query: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]+", str(query or "").lower())
        if len(token) >= 2
    }


def _is_near_duplicate_step(
    *,
    previous_action: str,
    previous_query: str,
    previous_time_window: list[str],
    action: str,
    query: str,
    time_window: list[str],
) -> bool:
    if action in {"finish", "visual_retrieve"}:
        return False
    if previous_action != action:
        return False
    if list(previous_time_window or []) != list(time_window or []):
        return False

    prev_tokens = _normalize_query_tokens(previous_query)
    curr_tokens = _normalize_query_tokens(query)
    if not prev_tokens or not curr_tokens:
        return False

    overlap = len(prev_tokens & curr_tokens)
    smaller = min(len(prev_tokens), len(curr_tokens))
    union = len(prev_tokens | curr_tokens)
    if smaller == 0 or union == 0:
        return False

    containment = overlap / smaller
    jaccard = overlap / union
    return containment >= 0.8 or jaccard >= 0.7


class SkillExecutor:
    def __init__(self, registry: SkillRegistry, llm_client):
        self.registry = registry
        self.llm_client = llm_client

    async def step(self, execution_input: ExecutionInput) -> ExecutionResult:
        spec = self.registry.get(execution_input.skill_state.skill_name)
        skill_prompt_content = self.registry.load_prompt_content(spec.name)
        prompt = build_executor_prompt(execution_input, spec, skill_prompt_content)
        raw_text = await self.llm_client.complete(prompt)
        parsed = parse_json_from_response(raw_text)
        if not parsed:
            raise ValueError("Skill executor returned invalid JSON.")

        action = self._resolve_action(parsed, spec.allowed_actions)

        if execution_input.search_history:
            last = execution_input.search_history[-1]
            if _is_near_duplicate_step(
                previous_action=last.action,
                previous_query=last.query,
                previous_time_window=last.time_window,
                action=action,
                query=str(parsed.get("query", "")),
                time_window=list(parsed.get("time_window", [])),
            ):
                corrective_prompt = (
                    prompt
                    + "\n\n# Correction\n"
                    + "Your previous proposed step is too similar to the last retrieval step.\n"
                    + "Do not paraphrase the same retrieval target with nearly the same action and time window.\n"
                    + "Return a different next step that changes the unresolved side, the evidence target, or the range control.\n"
                    + "Return JSON only.\n"
                )
                raw_text = await self.llm_client.complete(corrective_prompt)
                parsed = parse_json_from_response(raw_text)
                if not parsed:
                    raise ValueError("Skill executor returned invalid JSON after correction.")
                action = self._resolve_action(parsed, spec.allowed_actions)
        thought = str(parsed.get("thought", ""))
        updated_state_raw = parsed.get("updated_skill_state", {})
        template = spec.state_template | updated_state_raw
        updated_state = SkillRuntimeState.from_template(spec.name, template)
        updated_state.stage = str(updated_state_raw.get("stage") or _infer_stage(action, thought, execution_input.skill_state.stage))
        updated_state.answer_ready = bool(parsed.get("answer_ready", updated_state.answer_ready or action == "finish"))
        updated_state.candidate_answer = str(parsed.get("candidate_answer", updated_state.candidate_answer))

        return ExecutionResult(
            thought=thought,
            action=action,
            query=str(parsed.get("query", "")),
            time_window=list(parsed.get("time_window", [])),
            candidate_answer=str(parsed.get("candidate_answer", "")),
            answer_ready=bool(parsed.get("answer_ready", False)),
            updated_skill_state=updated_state,
        )

    @staticmethod
    def _resolve_action(parsed: dict, allowed_actions: list[str]) -> str:
        decision = str(parsed.get("decision", "")).strip().lower()
        if decision == "finish":
            return "finish"
        action = str(parsed.get("action", "")).strip()
        aliases = {
            "global_retrieve": "text_retrieve",
            "window_retrieve": "interval_read",
        }
        action = aliases.get(action, action)
        if action and action in set(allowed_actions):
            return action
        raise ValueError("Skill executor output did not include a valid action.")
