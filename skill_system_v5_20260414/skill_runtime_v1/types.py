from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


ActionName = Literal["text_retrieve", "interval_read", "visual_retrieve", "finish"]


@dataclass
class QuestionContext:
    question: str
    options: dict[str, str]
    anchor_time_str: str = ""


@dataclass
class SearchRecord:
    round_index: int
    skill_name: str
    stage: str
    action: str
    query: str
    time_window: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class RetrievalObservation:
    action: str
    query: str
    time_window: list[str]
    blackboard_delta: str
    raw_payload: dict[str, Any] = field(default_factory=dict)


@dataclass
class SkillSpec:
    name: str
    description: str
    allowed_actions: list[str]
    executor_md_path: str
    state_template: dict[str, Any]
    action_mapping: dict[str, str]


@dataclass
class SkillPromptContent:
    rule_block: str
    examples_block: str = ""


@dataclass
class SkillRuntimeState:
    skill_name: str
    stage: str
    answer_ready: bool = False
    candidate_answer: str = ""
    scratchpad: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_template(cls, skill_name: str, template: dict[str, Any]) -> "SkillRuntimeState":
        return cls(
            skill_name=skill_name,
            stage=str(template.get("stage", "coverage")),
            answer_ready=bool(template.get("answer_ready", False)),
            candidate_answer=str(template.get("candidate_answer", "")),
            scratchpad=dict(template.get("scratchpad", {})),
        )

    def to_dict(self) -> dict[str, Any]:
        payload = {
            "skill_name": self.skill_name,
            "stage": self.stage,
            "answer_ready": self.answer_ready,
            "candidate_answer": self.candidate_answer,
        }
        if self.scratchpad:
            payload["scratchpad"] = self.scratchpad
        return payload


@dataclass
class SelectionInput:
    question: QuestionContext
    blackboard_state: str
    search_history: list[SearchRecord]


@dataclass
class SelectionResult:
    skill_name: str
    reason: str
    initial_state: SkillRuntimeState


@dataclass
class ExecutionInput:
    question: QuestionContext
    blackboard_state: str
    search_history: list[SearchRecord]
    skill_state: SkillRuntimeState


@dataclass
class ExecutionResult:
    thought: str
    action: ActionName
    query: str
    time_window: list[str]
    candidate_answer: str
    answer_ready: bool
    updated_skill_state: SkillRuntimeState
