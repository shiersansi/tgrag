from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Any

from .types import RetrievalObservation


@dataclass
class LegacyTemporalGraphBackend:
    legacy: Any
    graphs: dict
    blackboard: Any
    question_text: str
    options_text: str
    abs_seconds: int
    visual_memory: Any = None
    min_scale_chunk_store_path: str = ""
    min_scale_name: str = ""

    def _normalize_time_window(self, raw_time_window: list[str]) -> tuple[list[str], int, int]:
        if not raw_time_window or len(raw_time_window) != 2:
            raw_time_window = ["DAY1_00000000", self.legacy.seconds_to_time_str(self.abs_seconds) + "00"]

        t_start_sec = self.legacy.time_str_to_seconds(raw_time_window[0])
        t_end_sec = self.legacy.time_str_to_seconds(raw_time_window[1])
        t_start = max(0, min(t_start_sec, self.abs_seconds))
        t_end = max(0, min(t_end_sec, self.abs_seconds))
        if t_start >= t_end:
            t_start = 0
            t_end = self.abs_seconds

        normalized_window = [
            self.legacy.seconds_to_time_str(t_start) + "00",
            self.legacy.seconds_to_time_str(t_end) + "00",
        ]
        return normalized_window, t_start, t_end

    async def _run_text_retrieval(
        self,
        action: str,
        query: str,
        raw_time_window: list[str],
    ) -> RetrievalObservation:
        normalized_window, t_start, t_end = self._normalize_time_window(raw_time_window)

        raw_chunks_str = await self.legacy.execute_four_graphs_concurrently(
            self.graphs,
            query,
            [t_start, t_end],
        )
        chunk_dict = self.legacy.prepare_chunks_for_filter(raw_chunks_str)
        selected_count = 0

        if chunk_dict:
            chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
            formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
            if not formatted_for_llm.endswith("]"):
                formatted_for_llm += "...}]"
            filter_prompt = self.legacy.FILTER_PROMPT.format(
                question=self.question_text,
                options=self.options_text,
                formatted_chunks=formatted_for_llm,
            )
            filter_response = await self.legacy.call_qwen(filter_prompt, [])
            filter_dict = self.legacy.parse_json_from_response(filter_response) or {}
            selected_items = filter_dict.get("selected_chunks", [])

            for item in selected_items if isinstance(selected_items, list) else []:
                if not isinstance(item, dict):
                    continue
                cid = item.get("id", "")
                if cid not in chunk_dict:
                    continue
                content = chunk_dict[cid]
                action_summary = item.get("action_summary", "No action summary.")
                context_clues = item.get("context_clues", "No context clues.")
                scale_match = self.legacy.re.search(r"\[Scale: (\w+)\]", content)
                scale = scale_match.group(1) if scale_match else self.legacy.DEFAULT_EPISODIC_SCALE
                t_tag_match = self.legacy.re.search(r"(DAY\d+_\d{6,8})", content)
                if not t_tag_match:
                    continue
                t_str = t_tag_match.group(1)
                t_sec = self.legacy.time_str_to_seconds(t_str)
                duration = self.legacy.get_scale_duration_sec(scale)
                event = self.legacy.BlackboardEvent(
                    id=f"{action}_{cid}_{t_sec}",
                    start_sec=t_sec,
                    end_sec=t_sec + duration,
                    scale=scale,
                    raw_content=content,
                    action_summary=action_summary,
                    context_clues=context_clues,
                    source="episodic",
                )
                before = len(self.blackboard.events)
                self.blackboard.add_event(event)
                if len(self.blackboard.events) > before:
                    selected_count += 1

        return RetrievalObservation(
            action=action,
            query=query,
            time_window=normalized_window,
            blackboard_delta=f"[{action}] added_events={selected_count}",
            raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
        )

    async def _run_interval_read(
        self,
        action: str,
        query: str,
        raw_time_window: list[str],
    ) -> RetrievalObservation:
        normalized_window, t_start, t_end = self._normalize_time_window(raw_time_window)

        segments = []
        if self.min_scale_chunk_store_path:
            segments = self.legacy.get_text_chunk_segments_in_window_from_store(
                self.min_scale_chunk_store_path,
                t_start,
                t_end,
            )

        if not segments:
            return RetrievalObservation(
                action=action,
                query=query,
                time_window=normalized_window,
                blackboard_delta=f"[{action}] added_events=0",
                raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
            )

        local_window_raw_block = self.legacy.build_local_window_raw_block_from_segments(
            segments,
            scale_name=self.min_scale_name or self.legacy.DEFAULT_EPISODIC_SCALE,
            search_query=query or "interval read",
            t_start=t_start,
            t_end=t_end,
        )
        local_prompt = self.legacy.LOCAL_WINDOW_READ_PROMPT.format(
            question=self.question_text,
            options=self.options_text,
            query=query or "",
            time_window=f"{normalized_window[0]} -> {normalized_window[1]}",
            local_window_raw_block=local_window_raw_block,
        )
        local_response = await self.legacy.call_qwen(local_prompt, [])
        local_dict = self.legacy.parse_json_from_response(local_response) or {}

        all_raw_text = "\n".join(segment.get("raw_text", "") for segment in segments).strip()
        action_summary = str(local_dict.get("action_summary", "") or "").strip()
        context_clues = str(local_dict.get("context_clues", "") or "").strip()
        if not action_summary:
            action_summary = self.legacy._compress_text_for_blackboard(all_raw_text, max_chars=220)
        if not context_clues:
            context_clues = self.legacy._compress_text_for_blackboard(all_raw_text, max_chars=280)

        event = self.legacy.BlackboardEvent(
            id=f"{action}_{t_start}_{t_end}",
            start_sec=t_start,
            end_sec=t_end,
            scale="window",
            raw_content=local_window_raw_block,
            action_summary=action_summary,
            context_clues=context_clues,
            source="episodic",
        )
        before = len(self.blackboard.events)
        self.blackboard.add_event(event)
        added_count = 1 if len(self.blackboard.events) > before else 0

        return RetrievalObservation(
            action=action,
            query=query,
            time_window=normalized_window,
            blackboard_delta=f"[{action}] added_events={added_count}",
            raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
        )

    async def _run_visual_retrieval(
        self,
        query: str,
        raw_time_window: list[str],
        note: str,
    ) -> RetrievalObservation:
        normalized_window, t_start, t_end = self._normalize_time_window(raw_time_window)
        if self.visual_memory is None:
            return RetrievalObservation(
                action="visual_retrieve",
                query=query,
                time_window=normalized_window,
                blackboard_delta="[visual_retrieve] visual memory unavailable",
                raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
            )

        await self.legacy.execute_visual_completion(
            blackboard=self.blackboard,
            visual_memory=self.visual_memory,
            search_query=query,
            t_start=t_start,
            t_end=t_end,
            question_text=self.question_text,
            options=self.options_text,
            planner_reason=note or "skill executor requested visual verification",
            hypothesis_option="",
            already_grounded="",
            verification_focus="the unresolved visual fact",
            completion_target="the unresolved visual fact",
            round_num=len(self.blackboard.events),
        )
        return RetrievalObservation(
            action="visual_retrieve",
            query=query,
            time_window=normalized_window,
            blackboard_delta="[visual_retrieve] visual verification executed",
            raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
        )

    async def run(
        self,
        action: str,
        query: str,
        time_window: list[str],
        note: str = "",
    ) -> RetrievalObservation:
        aliases = {
            "global_retrieve": "text_retrieve",
            "window_retrieve": "interval_read",
        }
        action = aliases.get(action, action)
        if action == "text_retrieve":
            return await self._run_text_retrieval(action, query, time_window)
        if action == "interval_read":
            return await self._run_interval_read(action, query, time_window)
        if action == "visual_retrieve":
            return await self._run_visual_retrieval(query, time_window, note)
        return RetrievalObservation(
            action=action,
            query=query,
            time_window=time_window,
            blackboard_delta="",
            raw_payload={"blackboard_state_override": self.blackboard.render_planner_view()},
        )

    def build_judge_payload(self) -> tuple[str, list[str]]:
        final_text_evidence = self.blackboard.render_judge_view()
        final_image_paths: list[str] = []
        for event in self.blackboard.events:
            if event.source == "visual" and event.visual_frame_path and os.path.exists(event.visual_frame_path):
                final_image_paths.append(event.visual_frame_path)
        return final_text_evidence, final_image_paths
