from __future__ import annotations

from .json_utils import parse_json_from_response
from .prompts import build_selector_prompt
from .registry import SkillRegistry
from .types import SelectionInput, SelectionResult, SkillRuntimeState


class SkillSelector:
    def __init__(self, registry: SkillRegistry, llm_client):
        self.registry = registry
        self.llm_client = llm_client

    async def select(self, selection_input: SelectionInput) -> SelectionResult:
        prompt = build_selector_prompt(selection_input, self.registry.list())
        raw_text = await self.llm_client.complete(prompt)
        parsed = parse_json_from_response(raw_text)
        if not parsed:
            raise ValueError("Skill selector returned invalid JSON.")

        skill_name = parsed["skill_name"]
        spec = self.registry.get(skill_name)
        state = SkillRuntimeState.from_template(skill_name, spec.state_template)
        return SelectionResult(
            skill_name=skill_name,
            reason=str(parsed.get("reason", "")),
            initial_state=state,
        )
