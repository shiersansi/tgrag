from __future__ import annotations

import json
from pathlib import Path

from .types import SkillSpec


class SkillRegistry:
    def __init__(self, registry_path: str | Path):
        self.registry_path = Path(registry_path).resolve()
        self.root_dir = self.registry_path.parent
        self._specs = self._load()

    def _load(self) -> dict[str, SkillSpec]:
        data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        specs: dict[str, SkillSpec] = {}
        for item in data["skills"]:
            md_path = (self.root_dir / item["executor_md_path"]).resolve()
            specs[item["name"]] = SkillSpec(
                name=item["name"],
                selector_description=item["selector_description"],
                best_for=list(item.get("best_for", [])),
                avoid_for=list(item.get("avoid_for", [])),
                allowed_actions=list(item["allowed_actions"]),
                executor_md_path=str(md_path),
                state_template=dict(item["state_template"]),
                action_mapping=dict(item["action_mapping"]),
            )
        return specs

    def get(self, skill_name: str) -> SkillSpec:
        return self._specs[skill_name]

    def list(self) -> list[SkillSpec]:
        return list(self._specs.values())

    def load_executor_markdown(self, skill_name: str) -> str:
        spec = self.get(skill_name)
        return Path(spec.executor_md_path).read_text(encoding="utf-8")

