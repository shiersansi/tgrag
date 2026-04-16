from __future__ import annotations

import json
import re
from pathlib import Path

from .types import SkillPromptContent, SkillSpec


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
                description=item["description"],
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

    def load_prompt_content(self, skill_name: str) -> SkillPromptContent:
        raw_text = self.load_executor_markdown(skill_name)
        body = self._strip_front_matter(raw_text)
        sections = self._split_sections(body)

        rule_block = sections.get("rules") or sections.get("rule") or body.strip()
        examples_block = sections.get("examples") or sections.get("example") or ""
        return SkillPromptContent(
            rule_block=rule_block.strip(),
            examples_block=examples_block.strip(),
        )

    @staticmethod
    def _strip_front_matter(text: str) -> str:
        if not text.startswith("---"):
            return text

        lines = text.splitlines()
        if not lines or lines[0].strip() != "---":
            return text

        for idx in range(1, len(lines)):
            if lines[idx].strip() == "---":
                return "\n".join(lines[idx + 1 :]).strip()
        return text

    @staticmethod
    def _split_sections(body: str) -> dict[str, str]:
        heading_re = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.MULTILINE)
        matches = list(heading_re.finditer(body))
        sections: dict[str, str] = {}

        for idx, match in enumerate(matches):
            level = len(match.group(1))
            title = match.group(2).strip().lower()
            start = match.end()
            end = len(body)
            for later in matches[idx + 1 :]:
                if len(later.group(1)) <= level:
                    end = later.start()
                    break
            sections[title] = body[start:end].strip()

        return sections
