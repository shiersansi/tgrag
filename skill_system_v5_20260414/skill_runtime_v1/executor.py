from __future__ import annotations

from .json_utils import parse_json_from_response
from .prompts import build_executor_prompt
from .registry import SkillRegistry
from .types import ExecutionInput, ExecutionResult, SkillRuntimeState


def _infer_stage(action: str, thought: str, previous_stage: str) -> str:
    action = str(action or "")
    thought_l = str(thought or "").lower()
    if action == "finish":
        return "finish"
    if action == "global_retrieve":
        return "coverage"
    if action == "visual_retrieve":
        return "local_answer"
    if action == "window_retrieve":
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

        action = str(parsed["action"])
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
