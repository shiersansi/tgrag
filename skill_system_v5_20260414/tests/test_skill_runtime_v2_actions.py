from __future__ import annotations

import asyncio
import json
import re
import sys
import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from skill_runtime_v1.legacy_backend import LegacyTemporalGraphBackend
from skill_runtime_v1.orchestrator import SkillOrchestrator
from skill_runtime_v1.registry import SkillRegistry
from skill_runtime_v1.types import ExecutionInput, QuestionContext, RetrievalObservation, SkillRuntimeState
from skill_runtime_v2.executor import SkillExecutor
from skill_runtime_v2.selector import SkillSelector


class FakeLLM:
    def __init__(self, responses: list[dict]):
        self._responses = [json.dumps(item) for item in responses]

    async def complete(self, prompt: str) -> str:
        if not self._responses:
            raise AssertionError("No fake LLM responses left.")
        return self._responses.pop(0)


@dataclass
class FakeBlackboardEvent:
    id: str
    start_sec: int
    end_sec: int
    scale: str
    raw_content: str
    action_summary: str
    context_clues: str
    source: str
    visual_frame_path: str | None = None


class FakeBlackboard:
    def __init__(self):
        self.events: list[FakeBlackboardEvent] = []

    def add_event(self, event: FakeBlackboardEvent) -> None:
        self.events.append(event)

    def render_planner_view(self) -> str:
        return f"events={len(self.events)}"

    def render_judge_view(self) -> str:
        return "\n".join(event.raw_content for event in self.events)


class FakeLegacy:
    FILTER_PROMPT = "question={question}\noptions={options}\nchunks={formatted_chunks}"
    LOCAL_WINDOW_READ_PROMPT = (
        "question={question}\noptions={options}\nquery={query}\nwindow={time_window}\nraw={local_window_raw_block}"
    )
    DEFAULT_EPISODIC_SCALE = "minute"
    BlackboardEvent = FakeBlackboardEvent
    re = re

    def __init__(self):
        self.visual_calls: list[dict] = []

    @staticmethod
    def seconds_to_time_str(seconds: int) -> str:
        hours = seconds // 3600
        minutes = (seconds % 3600) // 60
        secs = seconds % 60
        return f"DAY1_{hours:02d}{minutes:02d}{secs:02d}"

    @staticmethod
    def time_str_to_seconds(time_str: str) -> int:
        match = re.match(r"DAY\d+_(\d{2})(\d{2})(\d{2})", time_str)
        if not match:
            return 0
        hours, minutes, secs = map(int, match.groups())
        return hours * 3600 + minutes * 60 + secs

    @staticmethod
    def get_scale_duration_sec(scale: str) -> int:
        return {"minute": 60, "hour": 3600}.get(scale, 60)

    async def execute_four_graphs_concurrently(self, graphs: dict, query: str, time_range: list[int]) -> str:
        return "unused"

    @staticmethod
    def prepare_chunks_for_filter(raw_chunks_str: str) -> dict[str, str]:
        return {
            "chunk_a": "[Scale: minute] DAY1_00050000 Noah inserts a spare battery into the flashlight.",
            "chunk_b": "[Scale: minute] DAY1_00040000 Noah takes the spare battery from the backpack front pocket.",
        }

    async def call_qwen(self, prompt: str, images: list) -> str:
        if "local_window_raw_block" in prompt or "raw=" in prompt:
            return json.dumps(
                {
                    "action_summary": "Noah handles the spare battery in one short local window before insertion.",
                    "context_clues": "The local window centers on the battery source and the immediate pre-insertion chain.",
                }
            )
        return json.dumps(
            {
                "selected_chunks": [
                    {
                        "id": "chunk_a",
                        "action_summary": "Finds the insertion event.",
                        "context_clues": "Local anchor for the battery question.",
                    }
                ]
            }
        )

    @staticmethod
    def parse_json_from_response(text: str) -> dict:
        return json.loads(text)

    @staticmethod
    def _compress_text_for_blackboard(text: str, max_chars: int = 220) -> str:
        clean = re.sub(r"\s+", " ", text.strip())
        if len(clean) <= max_chars:
            return clean
        return clean[: max_chars - 4].rstrip() + " ..."

    @staticmethod
    def get_text_chunk_segments_in_window_from_store(chunk_store_path: str, t_start: int, t_end: int) -> list[dict]:
        with open(chunk_store_path, "r", encoding="utf-8") as f:
            store = json.load(f)
        segments = []
        for chunk_id, item in store.items():
            start_sec = FakeLegacy.time_str_to_seconds(f"{item['date']}_{item['start_time']}")
            end_sec = FakeLegacy.time_str_to_seconds(f"{item['date']}_{item['end_time']}")
            if end_sec <= t_start or start_sec >= t_end:
                continue
            segments.append(
                {
                    "chunk_id": chunk_id,
                    "full_doc_id": item.get("full_doc_id", ""),
                    "chunk_order_index": item.get("chunk_order_index", 0),
                    "date": item["date"],
                    "start_sec": start_sec,
                    "end_sec": end_sec,
                    "raw_text": item.get("raw_text") or item.get("content") or "",
                }
            )
        segments.sort(key=lambda x: (x["start_sec"], x["end_sec"], x["chunk_order_index"]))
        return segments

    @staticmethod
    def build_local_window_raw_block_from_segments(
        segments: list[dict],
        *,
        scale_name: str,
        search_query: str,
        t_start: int,
        t_end: int,
    ) -> str:
        lines = [
            f"[Interval Read Query] {search_query}",
            f"[Interval Read Window] {FakeLegacy.seconds_to_time_str(t_start)} -> {FakeLegacy.seconds_to_time_str(t_end)}",
            f"[Source Scale] {scale_name}",
        ]
        for idx, segment in enumerate(segments, start=1):
            lines.extend(
                [
                    f"[Segment {idx}]",
                    segment["raw_text"],
                ]
            )
        return "\n".join(lines)

    async def execute_visual_completion(self, **kwargs) -> None:
        self.visual_calls.append(kwargs)
        blackboard = kwargs["blackboard"]
        blackboard.add_event(
            FakeBlackboardEvent(
                id="visual_1",
                start_sec=kwargs["t_start"],
                end_sec=kwargs["t_end"],
                scale="minute",
                raw_content="Visual evidence confirms the unresolved visible fact.",
                action_summary="Visual verification.",
                context_clues="Image-grounded fact.",
                source="visual",
            )
        )


class FakeBackend:
    def __init__(self):
        self.calls: list[tuple[str, str, list[str], str]] = []

    async def run(self, action: str, query: str, time_window: list[str], note: str = "") -> RetrievalObservation:
        self.calls.append((action, query, time_window, note))
        return RetrievalObservation(
            action=action,
            query=query,
            time_window=time_window,
            blackboard_delta=f"[{action}] ok",
            raw_payload={"blackboard_state_override": "events=1"},
        )


class SkillRuntimeV2ActionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.registry = SkillRegistry(REPO_ROOT / "skill_runtime_v2" / "skill_registry_v4_adaptive.json")
        self.question = QuestionContext(
            question="Where was the spare battery before Noah inserted it into the flashlight?",
            options={
                "A": "In the side pouch",
                "B": "In the desk drawer",
                "C": "In the backpack front pocket",
                "D": "In the plastic basket",
            },
            anchor_time_str="DAY1_00100000",
        )
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8")
        json.dump(
            {
                "chunk_1": {
                    "content": "Noah takes the spare battery from the backpack front pocket.",
                    "full_doc_id": "doc_1",
                    "chunk_order_index": 0,
                    "date": "DAY1",
                    "start_time": "00040000",
                    "end_time": "00043000",
                    "raw_text": "Noah takes the spare battery from the backpack front pocket.",
                },
                "chunk_2": {
                    "content": "Noah inserts the spare battery into the flashlight.",
                    "full_doc_id": "doc_2",
                    "chunk_order_index": 0,
                    "date": "DAY1",
                    "start_time": "00050000",
                    "end_time": "00053000",
                    "raw_text": "Noah inserts the spare battery into the flashlight.",
                },
            },
            tmp,
            ensure_ascii=False,
        )
        tmp.close()
        self.min_scale_chunk_store_path = tmp.name

    def tearDown(self) -> None:
        Path(self.min_scale_chunk_store_path).unlink(missing_ok=True)

    def test_executor_accepts_new_actions_and_finish(self) -> None:
        llm = FakeLLM(
            [
                {
                    "decision": "retrieve",
                    "thought": "Need broad discovery first.",
                    "action": "text_retrieve",
                    "query": "Noah flashlight battery insert source",
                    "time_window": ["DAY1_00000000", "DAY1_00100000"],
                },
                {
                    "decision": "retrieve",
                    "thought": "A local anchor exists, so read the interval.",
                    "action": "interval_read",
                    "query": "battery source before insert backpack pocket",
                    "time_window": ["DAY1_00040000", "DAY1_00060000"],
                },
                {
                    "decision": "retrieve",
                    "thought": "Only one visible fact remains.",
                    "action": "visual_retrieve",
                    "query": "flashlight spare battery",
                    "time_window": ["DAY1_00050000", "DAY1_00060000"],
                },
                {
                    "decision": "finish",
                    "thought": "The evidence is already sufficient.",
                    "query": "",
                    "time_window": ["", ""],
                },
            ]
        )
        executor = SkillExecutor(self.registry, llm)
        state = SkillRuntimeState.from_template("bounded_evidence_skill", {"stage": "coverage"})

        results = []
        history = []
        for _ in range(4):
            result = asyncio.run(
                executor.step(
                    ExecutionInput(
                        question=self.question,
                        blackboard_state="events=0",
                        search_history=history,
                        skill_state=state,
                    )
                )
            )
            results.append(result)
            state = result.updated_skill_state
            history.append(
                type(
                    "HistoryRecord",
                    (),
                    {
                        "round_index": len(history),
                        "skill_name": state.skill_name,
                        "stage": state.stage,
                        "action": result.action,
                        "query": result.query,
                        "time_window": result.time_window,
                        "note": result.thought,
                    },
                )()
            )

        self.assertEqual([item.action for item in results], ["text_retrieve", "interval_read", "visual_retrieve", "finish"])

    def test_backend_runs_all_actions(self) -> None:
        legacy = FakeLegacy()
        blackboard = FakeBlackboard()
        backend = LegacyTemporalGraphBackend(
            legacy=legacy,
            graphs={},
            blackboard=blackboard,
            question_text=self.question.question,
            options_text="\n".join(f"{k}: {v}" for k, v in self.question.options.items()),
            abs_seconds=600,
            visual_memory=object(),
            min_scale_chunk_store_path=self.min_scale_chunk_store_path,
            min_scale_name="30s",
        )

        text_obs = asyncio.run(
            backend.run(
                "text_retrieve",
                "Noah flashlight battery insert source",
                ["DAY1_00000000", "DAY1_00100000"],
            )
        )
        interval_obs = asyncio.run(
            backend.run(
                "interval_read",
                "battery source before insert backpack pocket",
                ["DAY1_00040000", "DAY1_00060000"],
            )
        )
        visual_obs = asyncio.run(
            backend.run(
                "visual_retrieve",
                "flashlight spare battery",
                ["DAY1_00050000", "DAY1_00060000"],
                note="Need one final visible fact.",
            )
        )
        finish_obs = asyncio.run(
            backend.run(
                "finish",
                "",
                ["", ""],
            )
        )

        self.assertEqual(text_obs.action, "text_retrieve")
        self.assertEqual(interval_obs.action, "interval_read")
        self.assertEqual(visual_obs.action, "visual_retrieve")
        self.assertEqual(finish_obs.action, "finish")
        self.assertTrue(legacy.visual_calls)
        self.assertGreaterEqual(len(blackboard.events), 3)
        window_events = [event for event in blackboard.events if event.scale == "window"]
        self.assertEqual(len(window_events), 1)
        self.assertIn("spare battery", window_events[0].raw_content)

    def test_orchestrator_runs_selector_executor_backend_chain(self) -> None:
        llm = FakeLLM(
            [
                {
                    "skill_name": "bounded_evidence_skill",
                    "reason": "One bounded span should decide the answer.",
                },
                {
                    "decision": "retrieve",
                    "thought": "Need to locate the bounded event first.",
                    "action": "text_retrieve",
                    "query": "Noah flashlight battery insert source",
                    "time_window": ["DAY1_00000000", "DAY1_00100000"],
                },
                {
                    "decision": "finish",
                    "thought": "The current evidence is already sufficient.",
                    "query": "",
                    "time_window": ["", ""],
                },
            ]
        )
        selector = SkillSelector(self.registry, llm)
        executor = SkillExecutor(self.registry, llm)
        orchestrator = SkillOrchestrator(selector, executor)
        backend = FakeBackend()

        result = asyncio.run(
            orchestrator.run(
                question=self.question,
                blackboard_state="events=0",
                backend=backend,
                max_rounds=3,
            )
        )

        self.assertEqual(result.selection.skill_name, "bounded_evidence_skill")
        self.assertEqual([step.action for step in result.execution_trace], ["text_retrieve", "finish"])
        self.assertEqual(len(backend.calls), 1)


if __name__ == "__main__":
    unittest.main()
