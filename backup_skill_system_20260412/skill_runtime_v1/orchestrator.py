from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from .executor import SkillExecutor
from .selector import SkillSelector
from .types import (
    ExecutionInput,
    ExecutionResult,
    QuestionContext,
    RetrievalObservation,
    SearchRecord,
    SelectionInput,
    SelectionResult,
    SkillRuntimeState,
)


class ActionBackend(Protocol):
    async def run(
        self,
        action: str,
        query: str,
        time_window: list[str],
        note: str = "",
    ) -> RetrievalObservation:
        ...


@dataclass
class OrchestratorRunResult:
    selection: SelectionResult
    final_skill_state: SkillRuntimeState
    execution_trace: list[ExecutionResult] = field(default_factory=list)
    search_history: list[SearchRecord] = field(default_factory=list)
    blackboard_state: str = ""


class SkillOrchestrator:
    def __init__(self, selector: SkillSelector, executor: SkillExecutor):
        self.selector = selector
        self.executor = executor

    async def run(
        self,
        question: QuestionContext,
        blackboard_state: str,
        backend: ActionBackend,
        max_rounds: int = 5,
    ) -> OrchestratorRunResult:
        search_history: list[SearchRecord] = []
        selection = await self.selector.select(
            SelectionInput(
                question=question,
                blackboard_state=blackboard_state,
                search_history=search_history,
            )
        )
        skill_state = selection.initial_state
        execution_trace: list[ExecutionResult] = []

        for round_index in range(max_rounds):
            result = await self.executor.step(
                ExecutionInput(
                    question=question,
                    blackboard_state=blackboard_state,
                    search_history=search_history,
                    skill_state=skill_state,
                )
            )
            execution_trace.append(result)
            skill_state = result.updated_skill_state

            search_history.append(
                SearchRecord(
                    round_index=round_index,
                    skill_name=skill_state.skill_name,
                    stage=skill_state.stage,
                    action=result.action,
                    query=result.query,
                    time_window=result.time_window,
                    note=result.thought,
                )
            )

            if result.action == "finish":
                break

            observation = await backend.run(
                result.action,
                result.query,
                result.time_window,
                note=result.thought,
            )
            override_state = observation.raw_payload.get("blackboard_state_override", "")
            if override_state:
                blackboard_state = str(override_state)
            elif observation.blackboard_delta:
                blackboard_state = blackboard_state + "\n\n" + observation.blackboard_delta

        return OrchestratorRunResult(
            selection=selection,
            final_skill_state=skill_state,
            execution_trace=execution_trace,
            search_history=search_history,
            blackboard_state=blackboard_state,
        )
