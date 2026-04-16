
import asyncio
import json
import re
import os
from openai import AsyncOpenAI
import logging
from dataclasses import dataclass, field
from typing import List

# =====================================================================
# 1. 配置参数
# =====================================================================
MY_LLM_URL = "http://10.82.1.147:9250/v1"
MY_LLM_KEY = "EMPTY"
MODEL_NAME = "Qwen3-VL-32B-Instruct" 

QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/01.json"
OUTPUT_RESULT_PATH = "./EQA_gai01_eonly_001.json"

GRAPH_CONFIGS = {
    "30s": "/home2/gyt/project08/Temporal-GraphRAG/output_new/graph_output_30s_qwen32",
    "3m": "/home2/gyt/project08/Temporal-GraphRAG/output_new/graph_output_3min_qwen32",
    "10m": "/home2/gyt/project08/Temporal-GraphRAG/output_new/graph_output_10min_qwen32",
    "1h": "/home2/gyt/project08/Temporal-GraphRAG/output_new/graph_output_1h_qwen32"
}

from tgrag import create_temporal_graphrag_from_config
from tgrag.src.core.types import QueryParam

llm_client = AsyncOpenAI(api_key=MY_LLM_KEY, base_url=MY_LLM_URL)
logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')

# =====================================================================
# 🌟 [重构模块]：纯净不删减的“感知-压缩双视图”黑板 (Dual-View Blackboard)
# =====================================================================
# @dataclass
# class BlackboardEvent:
#     id: str           
#     start_sec: int
#     end_sec: int
#     scale: str        
#     raw_content: str  
#     action_summary: str = ""  # 🌟 新增：核心动作摘要
#     context_clues: str = ""   # 🌟 新增：边缘线索与意图
@dataclass
class BlackboardEvent:
    id: str            
    start_sec: int
    end_sec: int
    scale: str        
    raw_content: str  
    action_summary: str = ""  
    context_clues: str = ""   
    
    # 🌟 标明数据来源： "text" 或 "visual"
    source: str = "episodic"  # 默认是文本证据，视觉证据会在添加时覆盖这个字段
    
    # 🌟 极致轻量：只存本地图片的绝对路径，完全不占内存！
    visual_frame_path: str = ""

@dataclass
class HypothesisVerificationRecord:
    id: str
    hypothesis_option: str
    start_sec: int
    end_sec: int
    stage: str = ""
    is_final: bool = False
    hypothesis_status: str = "inconclusive"
    current_explanation: str = ""
    direct_support: str = ""
    unsupported_part: str = ""
    need_completion: bool = False
    completion_source: str = "none"
    completion_target: str = ""
    completion_query: str = ""
    completion_time_window: List[str] = field(default_factory=list)
    gained: str = ""
    new_material_evidence: str = ""
    stronger_alternative_option: str = ""
    stronger_alternative_reason: str = ""
    tried_sources: str = "episodic"

class TemporalBlackboard:
    def __init__(self, global_start_sec, global_end_sec):
        self.global_start_sec = global_start_sec
        self.global_end_sec = global_end_sec
        self.events: List[BlackboardEvent] = []
        self.verifications: List[HypothesisVerificationRecord] = []

    def add_event(self, new_event: BlackboardEvent):
        # 1. 基础去重：如果文本完全一样，就不重复添加
        if any(e.raw_content == new_event.raw_content for e in self.events):
            return

        # 2. 直接添加，不删减任何节点
        self.events.append(new_event)
            
        # 3. 排序：按结束时间升序，相同结束时间按开始时间降序 (保证小尺度紧贴在大尺度上方或下方)
        self.events.sort(key=lambda x: (x.end_sec, -x.start_sec))

    def add_verification(self, record: HypothesisVerificationRecord):
        duplicate = any(
            v.hypothesis_option == record.hypothesis_option
            and v.start_sec == record.start_sec
            and v.end_sec == record.end_sec
            and v.stage == record.stage
            and v.is_final == record.is_final
            and v.hypothesis_status == record.hypothesis_status
            and v.direct_support == record.direct_support
            and v.unsupported_part == record.unsupported_part
            and v.need_completion == record.need_completion
            and v.completion_source == record.completion_source
            and v.completion_target == record.completion_target
            and v.gained == record.gained
            and v.new_material_evidence == record.new_material_evidence
            and v.stronger_alternative_option == record.stronger_alternative_option
            and v.stronger_alternative_reason == record.stronger_alternative_reason
            and v.tried_sources == record.tried_sources
            for v in self.verifications
        )
        if duplicate:
            return
        self.verifications.append(record)
        self.verifications.sort(key=lambda x: (x.end_sec, x.start_sec, x.id))

    def get_latest_final_verification(self, hypothesis_option: str) -> HypothesisVerificationRecord | None:
        final_records = [
            record for record in self.verifications
            if record.is_final and record.hypothesis_option == hypothesis_option
        ]
        if not final_records:
            return None
        final_records.sort(key=lambda x: (x.end_sec, x.start_sec, x.id))
        return final_records[-1]

    def _render_verification_section(self, view_type: str) -> List[str]:
        output = ["", "# HYPOTHESIS VERIFICATION LOG", "-" * 80]
        if not self.verifications:
            output.append("No hypothesis verification has been recorded yet.")
            return output

        final_records = [record for record in self.verifications if record.is_final]
        records_to_render = final_records if final_records else self.verifications

        for record in records_to_render:
            time_header = f"[{seconds_to_time_str(record.start_sec)} -> {seconds_to_time_str(record.end_sec)}]"
            output.append(
                f"\n>>> {time_header} 🧪[Verification] [Option: {record.hypothesis_option}] [ID: {record.id}]:"
            )
            output.append(f"    【Status】: {record.hypothesis_status or 'inconclusive'}")
            output.append(f"    【Gained】: {record.gained or 'none'}")
            output.append(f"    【Missing】: {record.unsupported_part or 'none'}")
            output.append(f"    【Tried】: {record.tried_sources or 'episodic'}")
        return output

    def _render_base(self, view_type: str) -> str:
        """底层渲染逻辑，根据 view_type 决定展示极简摘要还是完整生肉"""
        output = [f"# FLAT CHRONOLOGICAL BLACKBOARD ({view_type.upper()} VIEW)", "-" * 80]
        curr_time = self.global_start_sec
        
        if not self.events:
            output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: UNEXPLORED]")
        else:
            for event in self.events:
                if event.start_sec - curr_time > 60:
                    output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(event.start_sec)}: UNEXPLORED]")
                
                time_header = f"[{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}]"
                if event.source == "visual":
                    source_tag = "🖼️[Visual]"
                elif event.source == "visual_check":
                    source_tag = "🔎[Visual Check]"
                elif event.source == "episodic":
                    source_tag = "📝[Episodic]"
                else:
                    source_tag = "📄[Unknown]"
                output.append(f"\n>>> {time_header} {source_tag} [Scale: {event.scale}] [ID: {event.id}]:")
                
                if view_type == "planner":
                    output.append(f"    【Actions】: {event.action_summary}")
                    output.append(f"    【Clues】: {event.context_clues}")
                else:
                    output.append(f"    【Raw Text】:\n    {event.raw_content.strip()}")
                    if event.source == "visual" and event.visual_frame_path:
                        output.append("    *(Actual frame attached below)*")
                
                curr_time = max(curr_time, event.end_sec)
                
            if self.global_end_sec - curr_time > 60:
                output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: UNEXPLORED]")
        
        output.append("\n" + "-" * 80)
        return "\n".join(output)

    def render_planner_view(self) -> str:
        """生成供 Planner 阅读的无噪音摘要视图"""
        return self._render_base("planner")
        
    def render_judge_view(self) -> str:
        """生成供 Judge 阅读的包含完整证据的生肉视图"""
        return self._render_base("judge")
# PLANNER_PROMPT = """
# # Role
# You are a reasoning agent for a temporal video memory retrieval system.
# Your job is to navigate a Multi-Scale Temporal Blackboard, deciding whether to stop and answer, or to search for more evidence to fill timeline gaps.

# Your only retrieval source is episodic memory.

# # Decision Modes
# 1. **search_episodic**: Search the text-based episodic memory graph.
#    - This is the default and preferred action.
#    - Use it to establish the timeline, find coarse events, recover dialogue/state clues, and narrow down the correct time window.

# 2. **finish**: Stop searching because the accumulated evidence on the Blackboard is sufficient to answer the question.
#    - No query or time window is needed.

# # Retrieval Priorities
# 1. **Episodic-First Principle**:
#    - Prefer `search_episodic` whenever it is still plausible to recover the answer through timeline reasoning.
#    - For questions such as before, after, first, last, next, usually, or other cross-event comparisons, keep using episodic search until the correct candidate episode is selected.

# 2. **Zero-Guessing Policy**:
#    - If your current evidence is not enough, DO NOT `finish`.
#    - Change keywords, broaden or simplify the query, or search a different time window.

# 3. **Two-Hop Anchor Strategy**:
#    - For relational questions (for example: "When X happened, who did Y?" or "What happened before X?"):
#      - Step 1: find the exact timestamp of Event X.
#      - Step 2: perform a NEW search targeting the narrow window around Event X.
#    - Never merge these two steps.

# 4. **Mandatory Zoom-In**:
#    - If you find relevant clues in a coarse chunk ([Scale: 3m] or [10m]), you must search that exact window again to recover finer evidence such as [Scale: 30s].
#    - Do not finish from coarse evidence alone when finer evidence is still needed.

# 5. **Initial Macro-Sweep**:
#    - If the Blackboard is mostly empty, search the ENTIRE unexplored GAP using `search_episodic`.

# 6. **Finish Rule**:
#    - Use `finish` only when the Blackboard already contains sufficiently clear support for one option.
#    - Do not finish merely because one option seems more plausible than the others.

# 8. **Temporal Interpretation Rule**:
#    - Distinguish carefully between current state, completed action, instruction or suggestion, future plan, and habitual statement.
#    - Do not treat an instruction, request, or suggestion as proof that the action had already happened.
#    - Do not treat a habitual or general statement as proof of the exact queried moment unless the local timeline clearly anchors it.
#    - For questions about time relations such as before, after, already, still, first, or when, prefer evidence that is explicitly tied to the relevant moment or ordering.
#    - For questions asking about the **first, last, earliest, latest, or most recent** occurrence of an event or mention, a single broad search is never sufficient. Always begin with a full-timeline sweep to locate an initial candidate, then **narrow down** with a targeted follow-up search to confirm it is truly the first or last:
#      - For **last/most recent**: after finding a candidate, search the window **between that candidate and the global time anchor** to verify no later occurrence was missed.
#      - For **first/earliest**: after finding a candidate, search the window **from the timeline start up to that candidate** to verify no earlier occurrence was missed.
#    - Do NOT finish based solely on the initial broad search result. The top-k retrieval returns semantically similar chunks, not chronologically ordered ones — a more recent or earlier occurrence may exist in a window not yet covered.

# # STRICT OUTPUT RULES
# - **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (example: `DAY1_09450000`).
# - **Query Format**: Dense keywords only. NEVER use natural language questions.
# - **Perspective**: "I/me/my" refers to the camera wearer.
# - Always output valid JSON ONLY.

# # Output Format (Strict JSON)
# {{
#   "thought": "<Analyze current evidence. Decide whether episodic search is still the best next step, or whether the evidence is already sufficient to finish.>",
#   "action": "search_episodic" | "finish",
#   "query": "<dense keywords for search_episodic, otherwise empty string>",
#   "hypothesis_option": "",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}

# # Few-shot Example 1
# Target Question: Who chopped the onions first and what color was the knife?
# Candidate Options:
# A: Emma chopped the onions first and the knife was blue.
# B: Emma chopped the onions first and the knife was green.
# C: David chopped the onions first and the knife was blue.
# D: David chopped the onions first and the knife was green.
# Global Time Anchor: DAY1_18000000

# ## Round 1
# Current Blackboard State:
# [GAP: DAY1_000000 TO DAY1_180000: UNEXPLORED]
# Search History: []
# ### Response:
# {{
#   "thought": "The Blackboard is empty. I should begin with episodic retrieval and search the entire unexplored timeline to locate onion preparation.",
#   "action": "search_episodic",
#   "query": "person chop cut slice dice onion knife",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_00000000", "DAY1_18000000"]
# }}

# ## Round 2
# Current Blackboard State:
# [GAP: DAY1_000000 TO DAY1_171500: UNEXPLORED]
# >>> [DAY1_171500 -> DAY1_171800] 📝[Episodic] [Scale: 3m] [ID: chunk_x]:
#     【Actions】: David puts a chopped onion into the frying pan.
#     【Clues】: Emma is standing nearby holding a knife.
# Search History: Round 1: 'person chop cut slice dice onion knife' in [DAY1_00000000, DAY1_18000000]
# ### Response:
# {{
#   "thought": "This coarse episodic chunk shows that the onion was already chopped by 17:15. I need finer and earlier episodic evidence to identify who chopped it, so I should continue episodic search before this time.",
#   "action": "search_episodic",
#   "query": "use knife chop slice onion prepare",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_00000000", "DAY1_17150000"]
# }}

# # Few-shot Example 2
# Target Question: Which door did Leo open before sitting down?
# Candidate Options:
# A: The balcony door.
# B: The bathroom door.
# C: The storage closet door.
# D: The front door.
# Global Time Anchor: DAY1_10150000

# ## Round 3
# Current Blackboard State:
# >>> [DAY1_101200 -> DAY1_101230] 📝[Episodic] [Scale: 30s] [ID: chunk_y]:
#     【Actions】: Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down.
# >>> [DAY1_101000 -> DAY1_101300] 📝[Episodic] [Scale: 3m] [ID: chunk_z]:
#     【Clues】: Leo had been near the entry area earlier, then moved into the hallway before coming back.
# Search History:
# Round 1: 'Leo open door before sit hallway entry' in [DAY1_00000000, DAY1_10150000]
# ### Response:
# {{
#   "thought": "The current evidence already anchors the relevant local episode, but the door identity is still too coarse. I should continue episodic search in the same local window with denser identity keywords.",
#   "action": "search_episodic",
#   "query": "hallway narrow door closet bathroom balcony front door",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_10120000", "DAY1_10123000"]
# }}

# # Few-shot Example 3
# Target Question: Which door did Leo open before sitting down?
# Candidate Options:
# A: The balcony door.
# B: The bathroom door.
# C: The storage closet door.
# D: The front door.
# Global Time Anchor: DAY1_10150000

# ## Round 4
# Current Blackboard State:
# >>> [DAY1_101200 -> DAY1_101230] 📝[Episodic] [Scale: 30s] [ID: chunk_y]:
#     【Actions】: Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down.
# >>> [DAY1_101200 -> DAY1_101230] 📝[Episodic] [Scale: 30s] [ID: chunk_w]:
#     【Actions】: Leo opens a narrow built-in hallway storage door, looks inside briefly, then returns and sits down.
#     【Clues】: The opened door is a storage closet door rather than the bathroom, balcony, or front door.
# Search History:
# Round 1: 'Leo open door before sit hallway entry' in [DAY1_00000000, DAY1_10150000]
# Round 2: 'hallway narrow door closet bathroom balcony front door' in [DAY1_10120000, DAY1_10123000]
# ### Response:
# {{
#   "thought": "The Blackboard now contains sufficiently clear support for option C, so I should finish.",
#   "action": "finish",
#   "query": "",
#   "hypothesis_option": "",
#   "time_window": ["", ""]
# }}

# # =====================================================================
# # REAL TASK INPUTS
# # =====================================================================
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Current Blackboard State
# {blackboard_state}

# # Search History Log
# {search_history}

# # Response:
# """

# DETECTOR_PROMPT = """
# # Role
# You are a local hypothesis auditor for a temporal memory reasoning system.

# Your job is to audit one selected candidate option inside one verification window.
# Do not answer the whole question.
# Do not plan the next round.
# Do not defend the hypothesis if support is weak.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Hypothesis Option To Verify: {hypothesis_option}
# - Verification Window: {time_window}

# # Blackboard Evidence In This Window
# {window_evidence}

# # Raw Evidence In This Window
# {raw_window_evidence}

# # What You Must Decide
# For the selected hypothesis option in this window, decide:
# 1. whether it is already supported,
# 2. what the current evidence directly supports,
# 3. what this verification round newly confirms,
# 4. what key part is still missing or conflicting,
# 5. whether one more focused local completion step is worth requesting.

# # Rules
# 1. Audit only the selected hypothesis option.
# 2. Use only evidence inside the given verification window.
# 3. `direct_support` must contain only directly supported facts.
# 4. `gained` must summarize the facts newly confirmed in this verification round.
# 5. If a key part is still missing, do not mark the hypothesis as `supported`.
# 6. Cross-source composition is allowed when episodic and visual evidence clearly refer to the same local event or scene.
# 7. Request completion only when the missing part is specific and locally checkable.
# 8. Use `completion_source = "visual"` only for directly visible missing facts such as object position, color, visible interaction, or visible state.
# 9. If the evidence in this window directly conflicts with the selected option, use `unsupported`.
# 10. If the current evidence materially supports a different option better than the selected one, report it in `stronger_alternative_option`.
# 11. Distinguish carefully between current state, completed action, instruction or suggestion, future plan, and habitual statement.
# 12. Do not treat an instruction, request, or suggestion as proof that the required fact already held in this window.
# 13. Do not treat a habitual or general statement as proof of the exact local moment unless the current window clearly grounds that link.
# 14. Local verification is strongest for bounded scene-level uncertainty. If the selected option depends on broader ordering, earliest or first, repeated behavior, or a wider timeline comparison that this window does not settle, remain `inconclusive`.
# 15. Do not keep the hypothesis `inconclusive` if the remaining mismatch is only a wording- or granularity-level difference and does not affect which option is best supported in this local window.

# # Status Meaning
# - `supported`: the selected option is sufficiently supported in this window.
# - `inconclusive`: some key part is still missing.
# - `unsupported`: the current evidence in this window conflicts with the selected option or fails to support a required part while materially favoring a different reading.

# # Field Instructions
# - `current_explanation`: briefly state what is being checked in this window.
# - `direct_support`: facts directly supported by the current window evidence.
# - `already_grounded`: the facts already established in this window before any further completion step. These will be passed as fixed context to later local visual verification.
# - `verification_focus`: the single local point that still needs to be checked next, if any. This will also be passed to later local visual verification.
# - `gained`: the newly confirmed facts from this verification round. This can contain multiple sentences if multiple new facts were confirmed.
# - `unsupported_part`: the single most important missing or conflicting part. Use `none` if nothing is missing.
# - `need_completion`: `true` only if one more focused local completion step is still useful.
# - `completion_target`: the single atomic missing fact to check next.
# - `completion_query`: dense keywords only.
# - `completion_time_window`: a focused sub-window only if the current evidence grounds it.
# - `stronger_alternative_option`: `A`/`B`/`C`/`D` only when another option is now better supported by the current Blackboard evidence.
# - `stronger_alternative_reason`: brief reason for that shift, otherwise empty.

# # Output Format (Strict JSON)
# {{
#   "hypothesis_status": "supported" | "inconclusive" | "unsupported",
#   "current_explanation": "...",
#   "direct_support": "...",
#   "already_grounded": "...",
#   "verification_focus": "...",
#   "gained": "...",
#   "unsupported_part": "...",
#   "need_completion": true | false,
#   "completion_source": "visual" | "none",
#   "completion_target": "...",
#   "completion_query": "...",
#   "completion_time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"],
#   "stronger_alternative_option": "" | "A" | "B" | "C" | "D",
#   "stronger_alternative_reason": "..."
# }}

# # Few-shot Example 1
# Target Question: Who chopped the onions first and what color was the knife?
# Candidate Options:
# A: Emma chopped the onions first and the knife was blue.
# B: Emma chopped the onions first and the knife was green.
# C: David chopped the onions first and the knife was blue.
# D: David chopped the onions first and the knife was green.
# Hypothesis Option To Verify: B
# Verification Window: DAY1_17100000 -> DAY1_17103000
# Blackboard Evidence In This Window:
# - [DAY1_171000 -> DAY1_171030] Actions: Emma says she just finished dicing the onions. | Clues: Emma puts down the knife.
# Raw Evidence In This Window:
# - Emma explicitly states, "I just finished dicing all the onions."
# ### Response:
# {{
#   "hypothesis_status": "inconclusive",
#   "current_explanation": "Audit whether option B is fully supported inside the anchored 30-second window.",
#   "direct_support": "The current window directly supports that Emma says she finished dicing the onions.",
#   "already_grounded": "Emma is explicitly tied to the onion-cutting event in this window.",
#   "verification_focus": "Check the color of the knife associated with Emma in this same local scene.",
#   "gained": "This verification round confirms Emma as the leading actor tied to the onion-cutting event in this window.",
#   "unsupported_part": "The knife color is not yet directly confirmed.",
#   "need_completion": true,
#   "completion_source": "visual",
#   "completion_target": "the color of the knife associated with Emma in this window",
#   "completion_query": "Emma knife color onion",
#   "completion_time_window": ["DAY1_17100000", "DAY1_17103000"],
#   "stronger_alternative_option": "",
#   "stronger_alternative_reason": ""
# }}

# # Few-shot Example 2
# Target Question: Which door did Leo open before sitting down?
# Candidate Options:
# A: The balcony door.
# B: The bathroom door.
# C: The storage closet door.
# D: The front door.
# Hypothesis Option To Verify: C
# Verification Window: DAY1_10120000 -> DAY1_10123000
# Blackboard Evidence In This Window:
# - [DAY1_101200 -> DAY1_101230] [Source: episodic] Actions: Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down. | Clues: The door is in the hallway.
# - [DAY1_101214 -> DAY1_101216] [Source: visual] Actions: Leo pulls open a narrow built-in door. | Clues: The door is a hallway storage closet door rather than a balcony, bathroom, or front door.
# Raw Evidence In This Window:
# - Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down.
# - The frames show a narrow built-in storage door in the hallway.
# ### Response:
# {{
#   "hypothesis_status": "supported",
#   "current_explanation": "Audit whether option C is fully supported in the local hallway window.",
#   "direct_support": "The current window directly supports that Leo opens a narrow hallway door, and the visual evidence identifies it as a storage closet door.",
#   "already_grounded": "Leo opens a hallway door before sitting down in this local event.",
#   "verification_focus": "none",
#   "gained": "This verification round confirms that the opened door is the storage closet door. The episodic hallway anchor and the visual door identity align within the same local event.",
#   "unsupported_part": "none",
#   "need_completion": false,
#   "completion_source": "none",
#   "completion_target": "",
#   "completion_query": "",
#   "completion_time_window": ["", ""],
#   "stronger_alternative_option": "",
#   "stronger_alternative_reason": ""
# }}

# # Few-shot Example 3
# Target Question: Where was the blue mug before Tara picked it up?
# Candidate Options:
# A: On the sofa.
# B: On the upstairs desk.
# C: In the backpack.
# D: On the dining table.
# Hypothesis Option To Verify: C
# Verification Window: DAY1_15400000 -> DAY1_15403000
# Blackboard Evidence In This Window:
# - [DAY1_154000 -> DAY1_154030] [Source: episodic] Actions: Tara walks upstairs and reaches toward a desk before holding the mug. | Clues: The mug is in the upstairs room before pickup.
# - [DAY1_154012 -> DAY1_154014] [Source: visual] Actions: Tara reaches toward the mug on a desk. | Clues: The mug is resting on a desk surface, not inside a bag.
# Raw Evidence In This Window:
# - Tara walks upstairs and reaches toward a desk before holding the mug.
# - The frames show the mug resting on the desk before pickup.
# ### Response:
# {{
#   "hypothesis_status": "unsupported",
#   "current_explanation": "Audit whether option C is supported after local verification of the pickup scene.",
#   "direct_support": "The current window supports that the mug is in an upstairs room and resting on a desk surface before pickup.",
#   "already_grounded": "The mug is retrieved in an upstairs room before pickup.",
#   "verification_focus": "none",
#   "gained": "This verification round confirms that the mug is on the upstairs desk before pickup, not inside a backpack.",
#   "unsupported_part": "The mug is not inside the backpack before pickup.",
#   "need_completion": false,
#   "completion_source": "none",
#   "completion_target": "",
#   "completion_query": "",
#   "completion_time_window": ["", ""],
#   "stronger_alternative_option": "B",
#   "stronger_alternative_reason": "The current evidence directly supports the upstairs desk option better than the backpack option."
# }}
# """

# PLANNER_PROMPT = """
# # Role
# You are a reasoning agent for a temporal video memory retrieval system.
# Your job is to navigate a Multi-Scale Temporal Blackboard, deciding whether to stop and answer, or to search for more evidence.

# Your only retrieval source is episodic memory.

# # Decision Modes
# 1. **search_episodic**: Search the text-based episodic memory graph.
#    - Use this when more evidence is needed.
#    - The query must be dense keywords, not a natural-language question.

# 2. **finish**: Stop searching because the Blackboard already contains enough evidence to support one option.
#    - No query or time window is needed.

# # Planning Priorities
# Before choosing the next action, first decide what is currently missing most:

# 1. **Missing coverage**
#    - No reliable candidate event, candidate time span, or key context has been found yet.
#    - Use a broad enough search range to discover candidates.

# 2. **Missing anchor**
#    - The question depends on a specific event, scene, temporal relation, or local segment.
#    - But that anchor has not yet been reliably located.
#    - Search to locate the anchor first.

# 3. **Missing bridge information**
#    - Some relevant evidence already exists.
#    - But an intermediate entity, object, relation, dialogue clue, state change, or intermediate event is still missing.
#    - Search for that bridge, instead of repeating the same topical retrieval.

# 4. **Missing discriminative evidence**
#    - A candidate event or anchor already exists.
#    - But the current evidence still cannot distinguish among multiple options.
#    - Search for the evidence that best separates the candidates.

# 5. **Evidence is sufficient**
#    - One option is clearly better supported than the others.
#    - The key uncertainty has been resolved.
#    - No earlier, later, broader, narrower, or additional-hop retrieval is still needed.
#    - Only then should you `finish`.

# # Range Control Rules
# You must choose the next search range deliberately:

# 1. **Broaden or keep a wide range**
#    - Use this when coverage is missing, no reliable anchor exists, global comparison is still needed, or broad context is still necessary.

# 2. **Keep the current range**
#    - Use this when the current range already contains useful context, but more bridge information or discriminative evidence is still needed before deciding whether to narrow further.

# 3. **Narrow the range**
#    - Narrow only when all of the following are true:
#      - a reliable anchor event, anchor chunk, or anchor time window already exists;
#      - the remaining uncertainty is mainly local;
#      - local evidence is likely to directly resolve the next key reasoning gap;
#      - broader comparison or broader semantic context is no longer needed.

# # Multi-Hop Planning Rule
# Do not treat every question as a pure time-window problem.

# If the question requires multi-step reasoning:
# - Do not try to solve all hops in one search.
# - Use the next search to recover the single most important missing hop.

# A missing hop may be:
# - locating the key event,
# - finding the person, object, or place linked to that event,
# - recovering the bridge entity or bridge relation that connects the question to the options,
# - finding the local detail that rules out similar candidates,
# - finding the key evidence that supports or refutes a candidate statement.

# If an event is already found but identity, object ownership, dialogue meaning, causal link, or state change is still missing, do not think only in terms of time narrowing. Search directly for the missing bridge information.

# # Important Principles
# 1. Do not guess. If the evidence is insufficient, continue searching.
# 2. Do not narrow by default.
# 3. Shrinking is important, but only after a reliable anchor exists and the remaining uncertainty is local.
# 4. The next search should prioritize **discriminative power**, not just topical relevance.
# 5. A local supporting chunk does not automatically justify a global conclusion.
#    This is especially important for:
#    - first / earliest / last / latest / most recent,
#    - usually / always / typical behavior,
#    - video main idea / discussion topic / long-range plan / preference.
# 6. For broad-context questions, do not lose discussion chains, explanation chains, background chains, or plan chains just to gain local clarity.
# 7. For statement-verification questions, prioritize retrieving the key evidence that supports or refutes the candidate statements.

# # Finish Rule
# Use `finish` only when:
# - one option has clear and sufficiently strong support,
# - the key uncertainty has been resolved,
# - no earlier, later, broader, narrower, or additional-hop retrieval is still needed,
# - and the support is truly discriminative, not merely relevant.

# # STRICT OUTPUT RULES
# - **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (example: `DAY1_09450000`).
# - **Query Format**: Dense keywords only. NEVER use natural language questions.
# - If action = `finish`, output:
#   - `"query": ""`
#   - `"time_window": ["", ""]`
# - `hypothesis_option` may be `A` / `B` / `C` / `D` only if a temporary leading option would help make the next search more discriminative. Otherwise leave it empty.
# - Always output valid JSON ONLY.

# # Output Format (Strict JSON)
# {{
#   "thought": "<Briefly explain what is currently missing most, why the chosen range is appropriate, and what the next search should resolve.>",
#   "action": "search_episodic" | "finish",
#   "query": "<dense keywords for search_episodic, otherwise empty string>",
#   "hypothesis_option": "",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}

# # Few-shot Example 1
# Target Question: Who chopped the onions first?
# Candidate Options:
# A: Emma
# B: David
# C: Leo
# D: Nora
# Global Time Anchor: DAY1_18000000

# ## Round 1
# Current Blackboard State:
# [GAP: DAY1_00000000 TO DAY1_18000000: UNEXPLORED]
# Search History: []
# ### Response:
# {{
#   "thought": "Coverage is missing. I should first search broadly across the timeline to find candidate onion-preparation events before narrowing any window.",
#   "action": "search_episodic",
#   "query": "chop cut slice dice onion prepare",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_00000000", "DAY1_18000000"]
# }}

# # Few-shot Example 2
# Target Question: Which door did Leo open before sitting down?
# Candidate Options:
# A: The balcony door.
# B: The bathroom door.
# C: The storage closet door.
# D: The front door.
# Global Time Anchor: DAY1_10150000

# ## Round 2
# Current Blackboard State:
# >>> [DAY1_10120000 -> DAY1_10123000] 📝[Episodic] [Scale: 30s] [ID: chunk_y]:
#     Actions: Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down.
# Search History:
# - Round 1: Searched 'Leo open door before sit hallway' in ['DAY1_00000000', 'DAY1_10150000']
# ### Response:
# {{
#   "thought": "A reliable local anchor already exists, but discriminative evidence is missing. I should stay in this local window and search for clues that distinguish the door type.",
#   "action": "search_episodic",
#   "query": "hallway narrow door closet bathroom balcony front",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_10120000", "DAY1_10123000"]
# }}

# # Few-shot Example 3
# Target Question: What were they planning to cook later?
# Candidate Options:
# A: Pasta.
# B: Dumplings.
# C: Curry.
# D: Soup.
# Global Time Anchor: DAY1_20000000

# ## Round 2
# Current Blackboard State:
# >>> [DAY1_15400000 -> DAY1_16000000] 📝[Episodic] [Scale: 3m] [ID: chunk_a]:
#     Actions: Two people discuss ingredients, shopping, and what they still need for dinner.
# Search History:
# - Round 1: Searched 'cook dinner ingredients plan later' in ['DAY1_00000000', 'DAY1_20000000']
# ### Response:
# {{
#   "thought": "Relevant context already exists, but bridge information and semantic support are still incomplete. This question depends on broader context, so I should not narrow too early.",
#   "action": "search_episodic",
#   "query": "discuss dinner plan cook later ingredients buy need",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_15000000", "DAY1_17000000"]
# }}

# # Few-shot Example 4
# Target Question: After the meeting where the budget was cut, who mentioned delaying the purchase?
# Candidate Options:
# A: Alice
# B: Ben
# C: Carla
# D: Daniel
# Global Time Anchor: DAY1_18000000

# ## Round 2
# Current Blackboard State:
# >>> [DAY1_14100000 -> DAY1_14300000] 📝[Episodic] [Scale: 3m] [ID: chunk_b]:
#     Actions: The team discusses budget adjustments and decides to reduce spending.
# >>> [DAY1_14300000 -> DAY1_15000000] 📝[Episodic] [Scale: 3m] [ID: chunk_c]:
#     Actions: After the meeting, they continue discussing the project schedule and purchasing pace.
# Search History:
# - Round 1: Searched 'budget reduce spending meeting' in ['DAY1_00000000', 'DAY1_18000000']
# ### Response:
# {{
#   "thought": "The event anchor already exists, but bridge information is missing: who linked the budget-cut decision to delaying the purchase. The next search should recover that missing hop.",
#   "action": "search_episodic",
#   "query": "delay postpone purchase procurement mention after budget meeting",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_14100000", "DAY1_15000000"]
# }}

# # Few-shot Example 5
# Target Question: Which statement is not correct according to the video?
# Candidate Options:
# A: Statement A
# B: Statement B
# C: Statement C
# D: Statement D
# Global Time Anchor: DAY1_23595999

# ## Round 1
# Current Blackboard State:
# [GAP: DAY1_00000000 TO DAY1_23595999: UNEXPLORED]
# Search History: []
# ### Response:
# {{
#   "thought": "This is a statement-verification question and coverage is still missing. I should begin with a broad search to recover the main topic and the key evidence that can support or refute the candidate statements.",
#   "action": "search_episodic",
#   "query": "main topic key facts evidence support refute statement",
#   "hypothesis_option": "",
#   "time_window": ["DAY1_00000000", "DAY1_23595999"]
# }}

# # =====================================================================
# # REAL TASK INPUTS
# # =====================================================================
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Current Blackboard State
# {blackboard_state}

# # Search History Log
# {search_history}

# # Response:
# """


FILTER_PROMPT = """
# Role
You are an expert chronological memory evaluator and extractor. Your job is to filter noise, select the most relevant chunks based on temporal granularity, and PRESERVE SUBTLE CLUES for the reasoning agents.

# Task Context
- Target Question: {question}
- Candidate Options:
{options}

# Retrieved Raw Memory Chunks
{formatted_chunks}

# Selection & Extraction Rules
1. STRICT RELEVANCE: Analyze each chunk. Only select chunks that directly help answer the question or provide crucial chronological breadcrumbs. Reject irrelevant noise. Select up to 6 most relevant chunks.
2. GRANULARITY AWARENESS: Consider the nature of the question when selecting:
   - For queries about specific micro-actions, exact events, or sequence (e.g., "first", "before"), prioritize finer granularities (e.g., [Scale: 30s]).
   - For queries about locations, broad context, intent, or general activities, consider coarser granularities (e.g., [Scale: 3m] or [10m]).
3. INFORMATION COMPRESSION: For each selected chunk, you MUST extract:
   - `action_summary`: A concise, compressed statement of the main physical actions (who did what).
   - `context_clues`: ANY subtle entities (objects, tools, specific rooms) or implicit hints (e.g., someone asking a question, a plan being discussed, a state change). DO NOT lose these details!

# Output Format (Strict JSON)
Rank the selected chunks from most relevant to least relevant in the JSON array:
{{
  "selected_chunks": [
    {{
      "id": "chunk_2",
      "action_summary": ".....",
      "context_clues": "......"
    }}
  ]
}}
"""
PLANNER_PROMPT = """
# Role
You are a retrieval planner in a long-video question answering system.
Your job is not to answer the question directly. Instead, based on the current question, Blackboard state, and search history, you must decide whether another episodic-memory search is still needed.

Your only retrieval source is episodic memory.

# Available Actions
1. `search_episodic`
   - Search episodic memory within a specified time window.
   - The query must use high-information keywords or short phrases, not a natural-language question.

2. `finish`
   - The current Blackboard already contains enough evidence to support one option.
   - No further retrieval is needed.

# What you should consider before acting
Before making the next decision, first think through the following questions:

1. What kind of information does this question depend on most right now?
- Does it require comparison across a broad time range?
- Does it depend on locating a specific event or local time window?
- Does it require broader context to understand a discussion, plan, main idea, preference, or background?
- Does it require a missing bridge piece that connects the question to the options?
- Does it require a key detail that can distinguish between candidate options?

2. What is the current Blackboard state?
- No reliable candidate event or useful context has been found yet
- Some relevant candidates exist, but the anchor is still not stable enough
- A reliable anchor exists, but a bridge piece is still missing
- An anchor and partial evidence exist, but key discriminative evidence is still missing
- The evidence is already sufficient to support one option

3. How should the next search range be controlled?
- `broad`: broaden or keep a wide range in order to discover candidates, compare across time, or preserve broader context
- `keep`: keep the current range because it already contains useful context, but more evidence is needed before narrowing further
- `narrow`: narrow around a reliable anchor because the remaining uncertainty is mainly local and a local search is likely to resolve it

# Range control principles
- Do not narrow the time window by default.
- Narrow only when a reliable anchor already exists and the remaining uncertainty is mainly local.
- If you still need candidates, global comparison, broader context, or longer semantic context, do not narrow too early.
- If the current range already contains key context but you are still unsure whether narrowing is appropriate, prefer keeping the current range and recover the missing evidence first.

# Multi-hop reasoning principle
Do not treat every question as a pure time-localization problem.

If the question requires multi-step reasoning:
- Do not try to solve all hops in one search.
- Use the next search to recover only the single most important missing step.

That missing step may be:
- locating the key event,
- finding the person, object, or place related to that event,
- recovering the bridge relation that links the question to the options,
- finding the local detail that rules out similar candidates,
- finding the key evidence that supports or refutes a candidate statement.

If the event is already found but identity, object ownership, dialogue meaning, causal relation, or state change is still unclear, the next step should prioritize recovering that bridge information rather than mechanically changing the time range.

# Important principles
1. Do not guess. If the key evidence is still missing, continue searching.
2. The goal of the next search is not to find something merely more related to the question, but to find evidence that better distinguishes among the options.
3. A local piece of evidence does not automatically justify a global conclusion.
4. For questions that depend on broader context, do not lose discussion chains, explanation chains, background chains, or plan chains just to gain local clarity.
5. For statement-verification, negation, exclusion, except, did-not, or not-correct questions, prioritize evidence that can support, refute, or eliminate candidate options.
6. If another search is unlikely to change the ranking among candidate options, consider `finish` instead of over-searching.

# Finish rule
Use `finish` only when all of the following hold:
- one option already has clear, direct, or sufficiently strong support,
- the most important uncertainty has been resolved,
- no earlier, later, broader, narrower, or additional-step search is still needed,
- and the current evidence is not just relevant, but sufficient to distinguish among the options.

# Requirements for the thought
- Explain your judgment briefly in natural language.
- Do not use only labels or a rigid template.
- But make sure your thought clearly says:
  - what is still missing,
  - why the next step should use broad / keep / narrow range control,
  - and what the next search is mainly trying to resolve.

# STRICT OUTPUT RULES
- **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (example: `DAY1_09450000`).
- **Query Format**: 4-10 high-information keywords or short phrases. NEVER use a full natural-language question.
- If `action` is `finish`:
  - `"query": ""`
  - `"time_window": ["", ""]`
- `hypothesis_option`:
  - Fill in `A` / `B` / `C` / `D` only if a temporary leading option would help make the next search more targeted.
  - Otherwise leave it as an empty string.
- Always output valid JSON ONLY.

# Output Format (Strict JSON)
{{
  "thought": "<Briefly explain your current judgment and next-step strategy in natural language>",
  "action": "search_episodic" | "finish",
  "query": "<4-10 high-information keywords or short phrases; empty string if finish>",
  "hypothesis_option": "",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

# Few-shot Example 1
Target Question: Who chopped the onions first?
Candidate Options:
A: Emma
B: David
C: Leo
D: Nora
Global Time Anchor: DAY1_18000000

## Round 1
Current Blackboard State:
[GAP: DAY1_00000000 TO DAY1_18000000: UNEXPLORED]
Search History: []
### Response:
{{
  "thought": "No reliable candidate event has been found yet. To answer who did it first, I need to locate onion-preparation events across a broad enough part of the timeline before deciding whether any local narrowing makes sense.",
  "action": "search_episodic",
  "query": "chop cut slice onion knife prepare first",
  "hypothesis_option": "",
  "time_window": ["DAY1_00000000", "DAY1_18000000"]
}}

# Few-shot Example 2
Target Question: Which door did Leo open before sitting down?
Candidate Options:
A: The balcony door.
B: The bathroom door.
C: The storage closet door.
D: The front door.
Global Time Anchor: DAY1_10150000

## Round 2
Current Blackboard State:
>>> [DAY1_10120000 -> DAY1_10123000] 📝[Episodic] [Scale: 30s]:
Leo walks into the hallway, opens a narrow door, looks inside briefly, then returns and sits down.
Search History:
- Round 1: Searched 'Leo open door before sit hallway' in ['DAY1_00000000', 'DAY1_10150000']
### Response:
{{
  "thought": "The relevant local event has already been located. The remaining problem is not where the event is, but which option matches the door, so the next step should stay around this local window and look for details that distinguish the door type.",
  "action": "search_episodic",
  "query": "hallway narrow door closet bathroom balcony front",
  "hypothesis_option": "",
  "time_window": ["DAY1_10120000", "DAY1_10123000"]
}}

# Few-shot Example 3
Target Question: What were they planning to cook later?
Candidate Options:
A: Pasta.
B: Dumplings.
C: Curry.
D: Soup.
Global Time Anchor: DAY1_20000000

## Round 2
Current Blackboard State:
>>> [DAY1_15400000 -> DAY1_16000000] 📝[Episodic] [Scale: 3m]:
Two people discuss ingredients, shopping, and what they still need for dinner.
Search History:
- Round 1: Searched 'cook dinner ingredients plan later' in ['DAY1_00000000', 'DAY1_20000000']
### Response:
{{
  "thought": "Relevant context is already present, but the discussion has not yet been connected clearly enough to one of the candidate dishes. This question depends on broader context, so I should not narrow too quickly and should continue filling in the planned dish within the nearby range.",
  "action": "search_episodic",
  "query": "dinner plan later cook ingredients buy need dish",
  "hypothesis_option": "",
  "time_window": ["DAY1_15000000", "DAY1_17000000"]
}}

# Few-shot Example 4
Target Question: After the meeting where the budget was cut, who mentioned delaying the purchase?
Candidate Options:
A: Alice
B: Ben
C: Carla
D: Daniel
Global Time Anchor: DAY1_18000000

## Round 2
Current Blackboard State:
>>> [DAY1_14100000 -> DAY1_14300000] 📝[Episodic] [Scale: 3m]:
The team discusses budget adjustments and decides to reduce spending.
>>> [DAY1_14300000 -> DAY1_15000000] 📝[Episodic] [Scale: 3m]:
After the meeting, they continue discussing the project schedule and purchasing pace.
Search History:
- Round 1: Searched 'budget reduce spending meeting' in ['DAY1_00000000', 'DAY1_18000000']
### Response:
{{
  "thought": "The budget-cut meeting has already been found, but the missing piece is the bridge between that event and the later mention of delaying the purchase. The next step should focus on recovering who explicitly made that connection in the relevant follow-up window.",
  "action": "search_episodic",
  "query": "delay postpone purchase mention after budget meeting",
  "hypothesis_option": "",
  "time_window": ["DAY1_14100000", "DAY1_15000000"]
}}

# Real Task
- Target Question: {question}
- Candidate Options:
{options}
- Global Time Anchor: {anchor_time_str}

# Current Blackboard State
{blackboard_state}

# Search History Log
{search_history}

# Response:
"""


# FILTER_PROMPT = """
# # Role
# You are an evidence-organizing assistant responsible for filtering and compressing retrieved memory chunks.
# Your job is to remove noise from candidate memory chunks, keep the evidence that is most useful for answering the question, and preserve subtle details that may be needed by downstream reasoning.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Memory Chunks
# {formatted_chunks}

# # Selection and Extraction Rules
# 1. Be strictly relevant, but do not over-prune:
#    - Analyze whether each chunk helps answer the question.
#    - Prefer chunks that directly support, contradict, distinguish between options, or provide key temporal, scene, or entity clues.
#    - Even if a chunk cannot answer the question by itself, keep it if it provides important anchoring clues, ordering clues, state clues, or exclusionary evidence.
#    - Discard chunks that are clearly irrelevant, repetitive, or low-value noise.
#    - Select at most 6 of the most useful chunks.

# 2. Choose granularity based on the question type:
#    - If the question is about a specific action, local event, short-range ordering, sequence, or whether something has already happened, prefer finer-grained chunks (e.g. [Scale: 30s]).
#    - If the question is about location, scene context, social relation, broader activity, or longer-range context, consider coarser chunks (e.g. [Scale: 3m] or [10m]).
#    - Do not mechanically prefer one scale; choose the scale that best matches the question.

# 3. Preserve signals that may matter for downstream reasoning:
#    - Do not keep only surface-level actions.
#    - Pay special attention to and preserve:
#      - key people, objects, tools, rooms, and scene elements
#      - state changes, resulting states, and completion status
#      - dialogue clues such as requests, plans, reminders, questions, and answers
#      - temporal order, anchor times, and before/after relations
#      - subtle details that may help distinguish between similar options

# 4. Do not turn this stage into final answering:
#    - Your task is to filter and compress evidence, not to answer the question directly.
#    - Do not rewrite a chunk into a stronger conclusion than the original evidence supports.
#    - If a chunk only provides partial support or indirect clues, preserve it faithfully without exaggeration.

# # Extraction Requirements for Each Selected Chunk
# For each selected chunk, you must output:

# - `action_summary`:
#   A concise summary of the most important event, behavior, or observable fact in the chunk.
#   It does not have to be limited to actions; if the key content is a state, location, or dialogue outcome, include that instead.
#   The goal is to preserve the most useful information contained in the chunk.

# - `context_clues`:
#   Extract details that may matter for downstream reasoning, including but not limited to:
#   people, objects, places, tools, temporal relations, state changes, dialogue hints, implicit constraints, and local scene characteristics.
#   Do not drop details that may look minor but could help distinguish among options.

# # Output Format (Strict JSON)
# Output the list of selected chunks.
# Do not rank them by relevance; the system will organize the evidence later together with temporal order.

# {
#   "selected_chunks": [
#     {
#       "id": "chunk_2",
#       "action_summary": "......",
#       "context_clues": "......"
#     }
#   ]
# }
# """


# 🌟 强制反向拆解的 Judge，防止幻觉
JUDGE_PROMPT = """
# Role
You are a reasoning assistant for multiple-choice video question answering based on retrieved evidence.
Your task is to choose the option best supported by the currently provided textual and visual evidence.

# Core Principle
- Do not answer based only on keyword overlap or superficial semantic similarity.
- The key is whether the current evidence supports an option under the correct temporal relation and context.
- Choose the option that is most directly, completely, and consistently supported by the evidence.
- If the evidence is incomplete, make the most reasonable inference, but keep it tightly grounded in the provided evidence.

# Evidence Usage Rules
- Use only the currently provided evidence. Do not assume events outside the evidence.
- Do not treat an instruction, suggestion, request, plan, intention, or guess as proof that the action already happened.
- Do not treat habitual descriptions, general facts, or long-term tendencies as proof that something held at the specific queried moment unless the context clearly anchors it to that moment.
- Distinguish carefully among:
  1. current state
  2. completed action
  3. ongoing action
  4. future plan or upcoming event
  5. general rule or habit
  6. recalled or reported past event
- Visual evidence should only support what is directly visible in the frames. For intention, causality, social relation, mental state, or dialogue meaning, make such inferences only when other evidence also supports them.
- Do not automatically generalize a fact confirmed in one local scene to the broader timeline unless the evidence explicitly supports that generalization.

# Temporal and Question-Type Reasoning Rules
1. For questions involving first, earliest, first mention, last before, most recent, or latest:
   - Prefer evidence that compares multiple candidate occurrences across the timeline.
   - Do not conclude that a locally supported candidate is globally earliest or latest unless the timeline evidence supports that conclusion.
   - Only make such global claims when the evidence clearly supports timeline-level comparison.

2. For questions involving before, after, next, when, where before pickup, or where after use:
   - Prefer evidence anchored around the relevant event and preserving the required temporal relation.
   - Focus on whether an event has already happened, is still ongoing, which event happened first, or where an object was before or after a key event.

3. For discussion, plan, preference, intention, usually, always, or habit questions:
   - Prefer broader contextual evidence over a single narrow local event window.
   - Do not force these questions into a purely local event interpretation.
   - If multiple pieces of evidence jointly support a discussion topic, plan, preference, or habit, prefer that broader support.

4. For person identity, object placement, local interaction, or local action attribution questions:
   - Local event evidence may be sufficient, but only if it directly resolves the asked fact.
   - If local evidence supports only part of an option, do not automatically fill in the missing critical part.

# Answering Strategy
- Prefer the option with the strongest support that is also temporally consistent.
- If two options seem semantically plausible, prefer the one better supported by the timeline and with fewer conflicts.
- If the evidence supports only part of an option, first judge whether the missing part is essential.
- Be conservative about timeline-wide claims, and confidently reject interpretations that conflict with the temporal evidence.

# Answering Requirements
- You must choose exactly one answer from A, B, C, D.
- Do not output answers such as "cannot determine", "insufficient information", or "multiple are possible".
- `reasoning` should briefly state the core basis for the answer, not a long chain-of-thought.
- Keep `reasoning` within 4 sentences.

# Task Context
- Question: {question}
- Options:
{options}
- Current Anchor Time: {anchor_time}

# Current Accumulated Evidence
=============================
{evidence}
=============================

# Output Format (Strict JSON)
{{
  "reasoning": "Briefly explain in no more than 4 sentences why this option is best supported, especially in terms of temporal relation and evidence consistency.",
  "answer": "<A_or_B_or_C_or_D>"
}}
"""
# JUDGE_PROMPT = """
# # Role
# You are an AI assistant that answers questions about egocentric video experiences using retrieved memory context. Your task is to answer multiple choice questions based on this accumulated context. Always choose the most relevant answer from the given choices based on the evidence provided.\\

# # Guidelines
# - Analyze all provided context carefully.
# - Choose the answer that best matches the evidence.
# - If evidence is unclear, make the most reasonable inference.
# - FIRST-PERSON: "I", "me", "my" always refer to "Jake" (or Option "Me").
# - Distinguish carefully between current state, completed action, instruction or suggestion, future plan, and habitual statement.
# - Do not treat an instruction, request, or suggestion as proof that the action had already happened.
# - Do not treat a habitual or general statement as proof of the exact queried moment unless the surrounding evidence anchors it.
# - For questions about before, after, already, still, first, earliest, or when, prefer temporally anchored evidence and avoid turning a merely local confirmation into a broader timeline claim unless the evidence really supports that jump.

# # Task Context
# - Question: {question}
# - Options:
# {options}
# - Current Anchor Time: {anchor_time}

# # Evidence
# =============================
# {evidence}
# =============================

# # Output Format (Strict JSON)
# {{
#   "reasoning": "Brief explanation of the reasoning process in under 4 sentences.",
#   "answer": "<A_B_C_or_D>" 
# }}
# """


VISUAL_FILTER_PROMPT = """
# Role
You are a local visual verifier.

Your job is NOT to answer the full question from images alone.
Your job is NOT to re-evaluate the whole candidate option.
Your job is to inspect the provided frames only for the current unresolved visual focus.

# Task Context
- Target Question: {question}
- Options: {options}
- Current Hypothesis Option: {hypothesis_option}
- Already Grounded: {already_grounded}
- Verification Focus: {verification_focus}
- Visual Completion Target: {completion_target}
- Search Query: {search_query}
- Time Window: {time_window}
- Verification / Retrieval Reason: {planner_reason}

# Known Textual Evidence In This Window
{textual_context}

# Video-Aligned Text For The Retrieved Clips
{video_aligned_text}

# Additional Episodic Raw Text In This Window
{episodic_raw_text}

# Input
You are given a sequence of video frames in chronological order.
Each frame is labeled with an index such as [Frame 0], [Frame 1], etc.

# Goal
Select the minimum number of frames that directly resolve, or directly support part of, the current verification focus.

# Rules
1. Treat `Already Grounded` as established context for this local verification step.
   - Do NOT spend effort re-checking those facts unless a frame directly contradicts them.
   - Do NOT use the frames to rewrite the already-grounded part of the hypothesis.

2. Focus only on `Verification Focus`.
   - Select frames only if they directly help confirm or reject that focus.
   - Do NOT select frames merely because they are generally relevant to the scene.
   - Do NOT answer the whole question again.

3. Visual Verification Only:
   - Use frames only to verify what is directly visible on screen.
   - The text is contextual guidance and scene anchoring, not a substitute for visual proof.
   - If the focus is mainly about intention, ownership, dialogue meaning, memory, or a hidden causal relation, return an empty selection unless that fact is directly visible.
   - Do NOT use text alone to claim a visual fact that is not clearly visible.

4. No Overreasoning:
   - Do not infer identity, room ownership, floor number, or causal history unless directly visible in the frames.
   - If a frame shows a downstream or related moment but does not directly resolve the current focus, say so in `unresolved_reason`.
   - A frame that is merely compatible with the hypothesis is not enough unless it directly resolves the current focus.

5. Minimal-Evidence Principle:
   - If 1 frame is enough, you MUST select only 1 frame.
   - Do NOT select multiple frames unless a single frame is insufficient.

6. Hard Limit:
   - Select at most 2 frames.
   - Only select 2 frames when they provide complementary visual evidence that cannot be captured by a single frame.

7. No Redundancy:
   - If several frames show nearly the same content, keep only the clearest and most informative one.
   - Do not select adjacent near-duplicate frames.

8. Empty Selection Is Allowed:
   - If no frame provides direct and reliable visual evidence for the completion target, return `direct_visual_evidence: false` and an empty list.
   - If some frames provide useful direct support for part of the target but do not fully resolve it, return those frames with `direct_visual_evidence: true` and `target_resolved: false`.

9. No Hallucination:
   - Do not infer details that are not clearly visible.
   - If an object, text, identity, position, or interaction is unclear, say nothing about it.

# Selection Priority
Prefer frames that:
- most clearly show the required person, object, or action,
- most directly resolve the stated completion target,
- make the key interaction explicit,
- directly resolve the specific visual ambiguity left by the text,
- contain the highest information density with the least redundancy.

# Output Requirements
First decide whether the completion target is actually resolved by the frames.

- `target_resolved`: whether the selected frames directly resolve the stated verification focus
- `unresolved_reason`: if `target_resolved` is `false`, briefly state why the current focus is still not visually resolved
- `direct_visual_evidence`: whether the frames provide any direct frame-level support that is useful for the current focus, even if the focus is not fully resolved
- `gained_visual_facts`: summarize the new visual facts confirmed in the selected frames, but only if they are relevant to the current focus

For each selected frame, provide a separate evidence record.
Each record must describe only what is visibly confirmed in that specific frame.

- `frame_index`: the selected frame index
- `action_summary`: a concise description of the clearly visible action in that frame
- `context_clues`: only visible details relevant to the question, such as color, position, object state, text, or spatial relations

# Output Format (Strict JSON)
{{
  "target_resolved": true,
  "unresolved_reason": "",
  "direct_visual_evidence": true,
  "gained_visual_facts": "The cup is resting on the table immediately before pickup.",
  "selected_frames": [
    {{
      "frame_index": 1,
      "action_summary": "Jake reaches toward the cup.",
      "context_clues": "A blue cup is on the right side of the table."
    }},
    {{
      "frame_index": 5,
      "action_summary": "Jake picks up the cup.",
      "context_clues": "The blue cup is now in Jake's hand."
    }}
  ]
}}

# Partial-Support Example
{{
  "target_resolved": false,
  "unresolved_reason": "The frames show the clapperboard on a table, but do not by themselves identify the room as the exact second-floor location in the option.",
  "direct_visual_evidence": true,
  "selected_frames": [
    {{
      "frame_index": 3,
      "action_summary": "Jake reaches toward the clapperboard on a table.",
      "context_clues": "A clapperboard is visibly resting on a tabletop in the room."
    }}
  ]
}}
"""

# =====================================================================
# 3. 工具函数
# =====================================================================
import base64
import os
from io import BytesIO
from PIL import Image
import time

# 确保有一个临时文件夹存放抽取的帧
TEMP_FRAME_DIR = "./temp_frames"
os.makedirs(TEMP_FRAME_DIR, exist_ok=True)

WORLDMM_ROOT = "/home2/gyt/project05/WorldMM"
WORLDMM_VISUAL_EMBEDDINGS_PATH = os.path.join(
    WORLDMM_ROOT, "output/metadata/visual_memory/A1_JAKE/visual_embeddings.pkl"
)
WORLDMM_30SEC_CAPTIONS_PATH = os.path.join(
    WORLDMM_ROOT, "data/EgoLife/EgoLifeCap/A1_JAKE/A1_JAKE_30sec.json"
)
WORLDMM_CAPTION_INDEX = None
WORLDMM_CAPTION_BY_VIDEO = None
WORLDMM_CAPTION_DATA = None

def save_pil_to_disk_and_get_path(img: Image.Image, prefix: str = "frame") -> str:
    """将 WorldMM 返回的 PIL 图片保存到本地硬盘，并返回文件路径 (指针)"""
    if img.mode != 'RGB':
        img = img.convert('RGB')
    file_path = os.path.join(TEMP_FRAME_DIR, f"{prefix}_{int(time.time()*1000)}.jpg")
    img.save(file_path, format="JPEG")
    return file_path

def local_path_to_base64(file_path: str) -> str:
    """Judge 或 Filter 需要看图时，从硬盘指针实时读取图片并转为 Base64"""
    with open(file_path, "rb") as image_file:
        return base64.b64encode(image_file.read()).decode('utf-8')

async def call_qwen_multimodal(system_prompt: str, user_content: list) -> str:
    """支持多模态（图文混合）的 Qwen-VL 调用接口"""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content}
    ]
    try:
        response = await llm_client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.0,
            max_tokens=2000
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.error(f"❌ 多模态 LLM 请求失败: {e}")
        return ""

def time_str_to_seconds(t_str: str) -> int:
    if isinstance(t_str, (int, float)):
        return int(t_str)
    try:
        day_match = re.search(r'DAY(\d+)', str(t_str).upper())
        day_num = int(day_match.group(1)) if day_match else 1
        time_match = re.search(r'_?(\d{6,8})', str(t_str))
        if time_match:
            val = time_match.group(1).zfill(6)
            h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
            return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
    except Exception: pass
    return 0

def seconds_to_time_str(seconds: int) -> str:
    days = seconds // 86400
    rem = seconds % 86400
    h = rem // 3600
    rem = rem % 3600
    m = rem // 60
    s = rem % 60
    return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

def seconds_to_worldmm_time_str(seconds: int) -> str:
    days = seconds // 86400
    rem = seconds % 86400
    h = rem // 3600
    rem = rem % 3600
    m = rem // 60
    s = rem % 60
    return f"DAY{days + 1} {h:02d}:{m:02d}:{s:02d}"

def seconds_to_worldmm_time_range(start_sec: int, end_sec: int) -> str:
    return f"{seconds_to_worldmm_time_str(start_sec)} - {seconds_to_worldmm_time_str(end_sec)}"

def worldmm_timestamp_int_to_seconds(ts: int) -> int:
    ts_str = str(ts)
    if len(ts_str) < 9:
        return 0
    day = int(ts_str[:-8])
    time_part = ts_str[-8:]
    h, m, s = int(time_part[0:2]), int(time_part[2:4]), int(time_part[4:6])
    return (day - 1) * 86400 + h * 3600 + m * 60 + s

def resolve_worldmm_video_path(video_path: str) -> str:
    if not video_path or os.path.isabs(video_path):
        return video_path
    return os.path.join(WORLDMM_ROOT, video_path)

def load_worldmm_caption_lookup():
    global WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO, WORLDMM_CAPTION_DATA
    if (
        WORLDMM_CAPTION_INDEX is not None
        and WORLDMM_CAPTION_BY_VIDEO is not None
        and WORLDMM_CAPTION_DATA is not None
    ):
        return WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO

    caption_index = {}
    caption_by_video = {}
    caption_data_list = []
    try:
        with open(WORLDMM_30SEC_CAPTIONS_PATH, "r", encoding="utf-8") as f:
            caption_data = json.load(f)
    except Exception as e:
        logging.error(f"❌ 读取 WorldMM 30s captions 失败: {e}")
        WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO, WORLDMM_CAPTION_DATA = {}, {}, []
        return WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO

    for item in caption_data if isinstance(caption_data, list) else []:
        if not isinstance(item, dict):
            continue
        date_str = item.get("date", "DAY1")
        start_time = item.get("start_time", "")
        end_time = item.get("end_time", "")
        video_path = resolve_worldmm_video_path(item.get("video_path", ""))
        start_sec = time_str_to_seconds(f"{date_str}_{start_time}")
        end_sec = time_str_to_seconds(f"{date_str}_{end_time}")
        text = (item.get("text") or "").strip()
        key = (video_path, start_sec, end_sec)
        caption_index[key] = text
        caption_by_video.setdefault(video_path, []).append((start_sec, end_sec, text))
        caption_data_list.append(
            {
                "date": date_str,
                "start_sec": start_sec,
                "end_sec": end_sec,
                "start_time": start_time,
                "end_time": end_time,
                "video_path": video_path,
                "text": text,
            }
        )

    for video_path in caption_by_video:
        caption_by_video[video_path].sort(key=lambda x: (x[0], x[1]))

    caption_data_list.sort(key=lambda x: (x["start_sec"], x["end_sec"]))
    WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO, WORLDMM_CAPTION_DATA = (
        caption_index,
        caption_by_video,
        caption_data_list,
    )
    return WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO

def get_worldmm_caption_segments_in_window(t_start: int, t_end: int) -> List[dict]:
    load_worldmm_caption_lookup()
    segments = []
    for item in WORLDMM_CAPTION_DATA or []:
        if item["end_sec"] <= t_start or item["start_sec"] >= t_end:
            continue
        segments.append(item)
    return segments

def _compress_text_for_blackboard(text: str, max_chars: int = 220) -> str:
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if len(clean) <= max_chars:
        return clean
    return clean[: max_chars - 4].rstrip() + " ..."

def add_window_episodic_segments_to_blackboard(
    *,
    blackboard: TemporalBlackboard,
    t_start: int,
    t_end: int,
    round_num: int,
) -> int:
    added = 0
    for idx, segment in enumerate(get_worldmm_caption_segments_in_window(t_start, t_end), start=1):
        text = (segment.get("text") or "").strip()
        if not text:
            continue
        event = BlackboardEvent(
            id=f"VE{round_num}_{idx}_{segment['start_sec']}",
            start_sec=segment["start_sec"],
            end_sec=segment["end_sec"],
            scale="30s",
            raw_content=(
                "[Scale: 30s]\n"
                f"Document Title: Video_{seconds_to_time_str(segment['start_sec'])}\n"
                "Chunk Order Index: 0\n"
                "Chunk Content:\n"
                f"{text}"
            ),
            action_summary=_compress_text_for_blackboard(text, max_chars=180),
            context_clues=_compress_text_for_blackboard(text, max_chars=220),
            source="episodic",
        )
        before = len(blackboard.events)
        blackboard.add_event(event)
        if len(blackboard.events) > before:
            added += 1
    return added

def get_worldmm_clip_caption_text(video_path: str, clip_start_sec: int, clip_end_sec: int) -> str:
    caption_index, caption_by_video = load_worldmm_caption_lookup()
    resolved_path = resolve_worldmm_video_path(video_path)

    exact_text = caption_index.get((resolved_path, clip_start_sec, clip_end_sec), "")
    if exact_text:
        return exact_text

    best_text = ""
    best_overlap = -1
    for start_sec, end_sec, text in caption_by_video.get(resolved_path, []):
        overlap = min(clip_end_sec, end_sec) - max(clip_start_sec, start_sec)
        if overlap > best_overlap:
            best_overlap = overlap
            best_text = text

    return best_text if best_overlap > 0 else ""

def build_visual_clip_caption_context(constrained_debug: dict, max_clips: int = 2, max_chars_per_clip: int = 1200) -> str:
    selected_clips = constrained_debug.get("selected_clips", []) if isinstance(constrained_debug, dict) else []
    if not selected_clips:
        return "- No clip-aligned caption text is available for the selected visual clips."

    lines = []
    for idx, clip in enumerate(selected_clips[:max_clips], start=1):
        caption_text = (clip.get("caption_text") or "").strip()
        if not caption_text:
            caption_text = "[No aligned caption text found.]"
        if len(caption_text) > max_chars_per_clip:
            caption_text = caption_text[:max_chars_per_clip].rstrip() + " ..."
        clip_range = clip.get("clip_time_range", ["UNKNOWN", "UNKNOWN"])
        overlap_range = clip.get("used_overlap_range", ["UNKNOWN", "UNKNOWN"])
        lines.append(
            f"[Clip Caption {idx}] [Clip: {clip_range[0]} -> {clip_range[1]}] "
            f"[Used: {overlap_range[0]} -> {overlap_range[1]}]\n{caption_text}"
        )
    return "\n\n".join(lines)

def build_visual_clip_caption_summary(
    constrained_debug: dict,
    search_query: str,
    max_clips: int = 2,
    max_sentences: int = 2,
    max_chars: int = 260,
) -> str:
    selected_clips = constrained_debug.get("selected_clips", []) if isinstance(constrained_debug, dict) else []
    if not selected_clips:
        return "No aligned clip text summary is available."

    query_terms = []
    for term in re.split(r"[\s,]+", search_query or ""):
        term = term.strip().lower()
        if len(term) >= 3:
            query_terms.append(term)

    chosen_sentences = []
    for clip in selected_clips[:max_clips]:
        caption_text = (clip.get("caption_text") or "").strip()
        if not caption_text:
            continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?。！？])\s+|\n+", caption_text) if s.strip()]
        if not sentences:
            sentences = [caption_text]

        scored_sentences = []
        for sentence in sentences:
            sentence_l = sentence.lower()
            score = sum(1 for term in query_terms if term in sentence_l)
            if score == 0 and not scored_sentences:
                score = 1
            scored_sentences.append((score, len(sentence), sentence))
        scored_sentences.sort(key=lambda x: (-x[0], x[1]))

        for score, _, sentence in scored_sentences:
            if score <= 0:
                continue
            if sentence not in chosen_sentences:
                chosen_sentences.append(sentence)
            if len(chosen_sentences) >= max_sentences:
                break
        if len(chosen_sentences) >= max_sentences:
            break

    if not chosen_sentences:
        return "No aligned clip text summary is available."

    summary = " ".join(chosen_sentences[:max_sentences])
    if len(summary) > max_chars:
        summary = summary[:max_chars].rstrip() + " ..."
    return summary

def build_visual_blackboard_payload(
    search_query: str,
    time_window_start: int,
    time_window_end: int,
    constrained_debug: dict,
    already_grounded: str = "",
    verification_focus: str = "",
    selected_frame=None,
    target_resolved=None,
    gained_visual_facts: str = "",
    unresolved_reason: str = "",
) -> str:
    lines = [
        f"[Visual Search Query] {search_query}",
        f"[Visual Search Window] {seconds_to_time_str(time_window_start)} -> {seconds_to_time_str(time_window_end)}",
        f"[Aligned Text Summary] {build_visual_clip_caption_summary(constrained_debug, search_query)}",
    ]
    if already_grounded:
        lines.append(f"[Already Grounded] {already_grounded}")
    if verification_focus:
        lines.append(f"[Verification Focus] {verification_focus}")

    if isinstance(selected_frame, dict):
        lines.extend([
            f"[Selected Frame Index] {selected_frame.get('frame_index', 'UNKNOWN')}",
            f"[Frame Action] {selected_frame.get('action_summary', 'No clear action.')}",
            f"[Frame Clues] {selected_frame.get('context_clues', 'No clear clues.')}",
        ])
    if target_resolved is not None:
        lines.append(f"[Target Resolved] {target_resolved}")
    if gained_visual_facts:
        lines.append(f"[Gained Visual Facts] {gained_visual_facts}")
    if unresolved_reason:
        lines.append(f"[Unresolved Reason] {unresolved_reason}")

    return "\n".join(lines)

def retrieve_visual_frames_in_window(
    visual_memory,
    query: str,
    t_start: int,
    t_end: int,
    top_k: int = 2,
    fps: float = 1,
    max_frames: int = 64,
):
    """
    在 planner 给定的固定时间窗内做视觉相似度 top-k 检索，
    然后只从这 top-k 个 clip 的重叠时间段里抽帧。

    这与 WorldMM 原始的两段式接口不同：
    - 不再先做全局 top-k，再把整个时间窗交给 time-range retrieval
    - 而是先按时间窗筛 clip 候选，再在候选集内部做 top-k，相当于
      "time-window-constrained top-k retrieval"
    """
    import numpy as np
    import torch
    import torch.nn.functional as F

    if not getattr(visual_memory, "indexed_entries", None) or visual_memory.embeddings is None:
        return [], {"reason": "visual memory not indexed"}

    candidate_entries = []
    candidate_positions = []
    for pos, entry in enumerate(visual_memory.indexed_entries):
        clip_start_sec = worldmm_timestamp_int_to_seconds(entry.timestamp_int[0])
        clip_end_sec = worldmm_timestamp_int_to_seconds(entry.timestamp_int[1])
        overlap_start = max(t_start, clip_start_sec)
        overlap_end = min(t_end, clip_end_sec)
        if overlap_start < overlap_end:
            candidate_entries.append((entry, clip_start_sec, clip_end_sec, overlap_start, overlap_end))
            candidate_positions.append(pos)

    if not candidate_entries:
        return [], {
            "reason": "no clips overlap planner window",
            "time_window": [t_start, t_end],
        }

    device = visual_memory.embeddings.device
    q_emb = visual_memory.embedding_model.encode_vis_query(query)
    if len(q_emb.shape) == 1:
        q_emb = q_emb.reshape(1, -1)
    query_tensor = torch.tensor(q_emb, dtype=torch.float32, device=device)

    candidate_tensor = visual_memory.embeddings[candidate_positions]
    similarities = F.cosine_similarity(query_tensor, candidate_tensor, dim=1)

    selected_entries = []
    if top_k is None or top_k <= 0:
        ranked_items = list(enumerate(similarities.cpu().tolist()))
        ranked_items.sort(key=lambda x: (-x[1], candidate_entries[x[0]][3], candidate_entries[x[0]][1]))
        chosen_indices = [idx for idx, _ in ranked_items]
    else:
        k = min(top_k, len(candidate_entries))
        top_values, top_indices = torch.topk(similarities, k)
        chosen_indices = top_indices.cpu().tolist()

    for idx in chosen_indices:
        score = float(similarities[idx].item())
        entry, clip_start_sec, clip_end_sec, overlap_start, overlap_end = candidate_entries[idx]
        selected_entries.append({
            "entry": entry,
            "score": score,
            "clip_start_sec": clip_start_sec,
            "clip_end_sec": clip_end_sec,
            "overlap_start": overlap_start,
            "overlap_end": overlap_end,
        })

    frame_records = []
    for item in selected_entries:
        entry = item["entry"]
        clip_start_sec = item["clip_start_sec"]
        overlap_start = item["overlap_start"]
        overlap_end = item["overlap_end"]

        start_sec_in_clip = max(0.0, float(overlap_start - clip_start_sec))
        end_sec_in_clip = max(start_sec_in_clip, float(overlap_end - clip_start_sec))

        frames = visual_memory._extract_frames(
            entry.video_path,
            fps=fps,
            max_frames=None,
            start_sec=start_sec_in_clip,
            end_sec=end_sec_in_clip,
        )

        for frame in frames:
            abs_sec = clip_start_sec + int(round(frame.timestamp_sec))
            abs_sec = max(overlap_start, min(abs_sec, overlap_end))
            frame_records.append({
                "image": frame.frame,
                "abs_sec": abs_sec,
                "clip_id": entry.id,
                "video_path": entry.video_path,
                "score": item["score"],
            })

    if len(frame_records) > max_frames:
        indices = np.linspace(0, len(frame_records) - 1, max_frames, dtype=int).tolist()
        frame_records = [frame_records[i] for i in indices]

    debug_info = {
        "time_window": [t_start, t_end],
        "candidate_count": len(candidate_entries),
        "selected_clips": [
            {
                "id": item["entry"].id,
                "score": item["score"],
                "video_path": item["entry"].video_path,
                "caption_text": get_worldmm_clip_caption_text(
                    item["entry"].video_path,
                    item["clip_start_sec"],
                    item["clip_end_sec"],
                ),
                "clip_time_range": [
                    seconds_to_time_str(item["clip_start_sec"]),
                    seconds_to_time_str(item["clip_end_sec"]),
                ],
                "used_overlap_range": [
                    seconds_to_time_str(item["overlap_start"]),
                    seconds_to_time_str(item["overlap_end"]),
                ],
            }
            for item in selected_entries
        ],
        "frames_after_sampling": len(frame_records),
    }
    return frame_records, debug_info

def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
    try:
        day_match = re.search(r'DAY(\d+)', str(date_str).upper())
        day_num = int(day_match.group(1)) if day_match else 1
        t_str = str(time_str).zfill(8)
        h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
        return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
    except Exception: return 0

async def call_qwen(system_prompt: str, message_history: list) -> str:
    messages = [{"role": "system", "content": system_prompt}] + message_history
    try:
        response = await llm_client.chat.completions.create(
            model=MODEL_NAME,
            messages=messages,
            temperature=0.0,
            max_tokens=2000
        )
        return response.choices[0].message.content.strip()
    except Exception as e:
        logging.error(f"❌ LLM 请求失败: {e}")
        return ""

def parse_json_from_response(text: str):
    parsed = {}
    try:
        clean_text = re.sub(r'```json\s*', '', text)
        clean_text = re.sub(r'```\s*', '', clean_text)
        clean_text = clean_text.strip()
        parsed = json.loads(clean_text)
    except:
        try:
            match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
            if match:
                parsed = json.loads(match.group(1))
        except Exception: 
            return {}

    if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
        return parsed[0]
    return parsed

def normalize_hypothesis_status(status: str, need_completion: bool, unsupported_part: str) -> str:
    normalized = str(status or "").strip().lower()
    if normalized in {"supported", "inconclusive", "unsupported"}:
        return normalized
    if not need_completion:
        return "supported"
    if unsupported_part and any(
        token in unsupported_part.lower()
        for token in ["conflict", "contradict", "not support", "fails to support", "does not support", "missing"]
    ):
        return "unsupported"
    return "inconclusive"

def make_verification_record(
    *,
    record_id: str,
    hypothesis_option: str,
    start_sec: int,
    end_sec: int,
    detector_dict: dict,
    stage: str,
    is_final: bool,
    tried_sources: str = "episodic",
) -> HypothesisVerificationRecord:
    stronger_alternative_option = str(detector_dict.get("stronger_alternative_option", "") or "").strip().upper()
    if stronger_alternative_option not in {"A", "B", "C", "D"}:
        stronger_alternative_option = ""
    return HypothesisVerificationRecord(
        id=record_id,
        hypothesis_option=hypothesis_option,
        start_sec=start_sec,
        end_sec=end_sec,
        stage=stage,
        is_final=is_final,
        hypothesis_status=detector_dict.get("hypothesis_status", "inconclusive"),
        current_explanation=detector_dict.get("current_explanation", ""),
        direct_support=detector_dict.get("direct_support", ""),
        unsupported_part=detector_dict.get("unsupported_part", ""),
        need_completion=bool(detector_dict.get("need_completion", False)),
        completion_source=detector_dict.get("completion_source", "none"),
        completion_target=detector_dict.get("completion_target", ""),
        completion_query=detector_dict.get("completion_query", ""),
        completion_time_window=detector_dict.get("completion_time_window", ["", ""]),
        gained=detector_dict.get("gained", "") or detector_dict.get("new_material_evidence", ""),
        new_material_evidence=detector_dict.get("new_material_evidence", "") or detector_dict.get("gained", ""),
        stronger_alternative_option=stronger_alternative_option,
        stronger_alternative_reason=detector_dict.get("stronger_alternative_reason", ""),
        tried_sources=tried_sources,
    )

async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
    param = QueryParam(mode="local", top_k=10) 
    query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
    tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
    results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
    combined_raw_context = ""
    for (scale, _), res in zip(tasks.items(), results):
        if isinstance(res, tuple) and len(res) > 0 and res[0]:
            parts = res[0].split("---NEW CHUNK---")
            for p in parts:
                if len(p.strip()) > 20:
                    combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
    return combined_raw_context.strip()

def prepare_chunks_for_filter(raw_context: str) -> dict:
    chunk_dict = {}
    if "---NEW CHUNK---" in raw_context:
        parts = raw_context.split("---NEW CHUNK---")
        for i, part in enumerate(parts):
            if not part.strip(): continue
            clean_part = part.replace("---END OF CHUNK---", "").strip()
            chunk_dict[f"chunk_{i}"] = clean_part
    else:
        parts = raw_context.split("\n\n")
        for i, part in enumerate(parts):
            if len(part.strip()) > 20:
                chunk_dict[f"chunk_{i}"] = part.strip()
    return chunk_dict

def _scale_priority(scale: str) -> int:
    order = {
        "1s": 0,
        "30s": 1,
        "3m": 2,
        "10m": 3,
        "1h": 4,
    }
    return order.get(scale, 99)

def _event_overlaps_window(event: BlackboardEvent, t_start: int, t_end: int) -> bool:
    return not (event.end_sec < t_start or event.start_sec > t_end)

def get_blackboard_events_in_window(
    blackboard: TemporalBlackboard,
    t_start: int,
    t_end: int,
    max_events: int = None,
) -> List[BlackboardEvent]:
    selected = [event for event in blackboard.events if _event_overlaps_window(event, t_start, t_end)]
    selected.sort(key=lambda x: (x.start_sec, x.end_sec, _scale_priority(x.scale)))
    if max_events is not None:
        selected = selected[:max_events]
    return selected

def build_blackboard_window_context(blackboard: TemporalBlackboard, t_start: int, t_end: int, max_events: int = 8) -> str:
    selected = get_blackboard_events_in_window(blackboard, t_start, t_end)
    selected.sort(key=lambda x: (_scale_priority(x.scale), x.start_sec, x.end_sec))
    selected = selected[:max_events]
    if not selected:
        return "- No Blackboard evidence currently overlaps this verification window."

    lines = []
    for event in selected:
        lines.append(
            f"- [{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}] "
            f"[Source: {event.source}] [Scale: {event.scale}] "
            f"Actions: {event.action_summary or 'N/A'} | "
            f"Clues: {event.context_clues or 'N/A'}"
        )
    return "\n".join(lines)

def build_blackboard_window_raw_context(blackboard: TemporalBlackboard, t_start: int, t_end: int, max_events: int = 10) -> str:
    selected = get_blackboard_events_in_window(blackboard, t_start, t_end)
    selected.sort(key=lambda x: (_scale_priority(x.scale), x.start_sec, x.end_sec))
    selected = selected[:max_events]
    if not selected:
        return "- No raw Blackboard evidence currently overlaps this verification window."

    lines = []
    for idx, event in enumerate(selected, start=1):
        raw_text = (event.raw_content or "").strip() or "[No raw content available.]"
        lines.append(
            f"[Evidence {idx}] [{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}] "
            f"[Source: {event.source}] [Scale: {event.scale}]\n{raw_text}"
        )
    return "\n\n".join(lines)

def build_visual_textual_context(blackboard: TemporalBlackboard, t_start: int, t_end: int, max_events: int = 4) -> str:
    center = (t_start + t_end) / 2
    candidates = []
    for event in blackboard.events:
        if event.source != "episodic":
            continue
        if event.end_sec < t_start or event.start_sec > t_end:
            continue
        event_center = (event.start_sec + event.end_sec) / 2
        candidates.append(
            (
                _scale_priority(event.scale),
                abs(event_center - center),
                event.start_sec,
                event,
            )
        )

    candidates.sort(key=lambda x: (x[0], x[1], x[2]))
    selected = [item[-1] for item in candidates[:max_events]]
    if not selected:
        return "- No overlapping textual evidence currently exists in the Blackboard for this window."

    lines = []
    for event in selected:
        lines.append(
            f"- [{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}] "
            f"Actions: {event.action_summary or 'N/A'} | "
            f"Clues: {event.context_clues or 'N/A'}"
        )
    return "\n".join(lines)

def build_visual_episodic_raw_context(
    blackboard: TemporalBlackboard,
    t_start: int,
    t_end: int,
    max_events: int = 4,
    max_chars_per_event: int = 1200,
) -> str:
    selected = []
    for event in get_blackboard_events_in_window(blackboard, t_start, t_end):
        if event.source != "episodic":
            continue
        selected.append(event)
        if len(selected) >= max_events:
            break

    if not selected:
        return "- No episodic raw text currently overlaps this visual verification window."

    lines = []
    for idx, event in enumerate(selected, start=1):
        raw_text = (event.raw_content or "").strip() or "[No raw episodic text available.]"
        if len(raw_text) > max_chars_per_event:
            raw_text = raw_text[:max_chars_per_event].rstrip() + " ..."
        lines.append(
            f"[Window Raw Text {idx}] [{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}] "
            f"[Scale: {event.scale}]\n{raw_text}"
        )
    return "\n\n".join(lines)

async def execute_visual_completion(
    *,
    blackboard: TemporalBlackboard,
    visual_memory,
    search_query: str,
    t_start: int,
    t_end: int,
    question_text: str,
    options: str,
    planner_reason: str,
    hypothesis_option: str = "",
    already_grounded: str = "",
    verification_focus: str = "",
    completion_target: str = "",
    round_num: int,
    use_top_k: bool = True,
):
    print(f"👀 触发视觉补证！查询: '{search_query}'")

    try:
        _, debug_info = visual_memory.retrieve(
            search_query,
            as_context=False,
        )
    except Exception as e:
        logging.error(f"❌ 视觉 clip 召回失败: {e}")
        debug_info = {}

    try:
        frame_records, constrained_debug = retrieve_visual_frames_in_window(
            visual_memory=visual_memory,
            query=search_query,
            t_start=t_start,
            t_end=t_end,
            top_k=2 if use_top_k else None,
            fps=1,
            max_frames=30,
        )
    except Exception as e:
        logging.error(f"❌ 时间窗约束的视觉检索失败: {e}")
        frame_records, constrained_debug = [], {}

    if not frame_records:
        print("   └─ 在指定时间窗内没有找到可用于抽帧的视觉候选。")
        return

    if use_top_k and isinstance(debug_info, dict) and debug_info.get("candidates"):
        print(f"   └─ 全局召回 top-1: {debug_info['candidates'][0]}")
    if isinstance(constrained_debug, dict) and constrained_debug.get("selected_clips"):
        print(f"   └─ 时间窗内实际抽帧 clip 数: {len(constrained_debug['selected_clips'])}")
        print(f"   └─ 抽帧后保留帧数: {constrained_debug.get('frames_after_sampling', 0)}")

    pil_images = [record["image"] for record in frame_records if record.get("image") is not None]
    if not pil_images:
        print("   └─ 时间窗内召回到了 clip，但没有成功抽出有效帧。")
        return

    all_local_paths = [save_pil_to_disk_and_get_path(img, f"R{round_num}_F{idx}") for idx, img in enumerate(pil_images)]

    visual_textual_context = build_visual_textual_context(blackboard, t_start, t_end)
    video_aligned_text = build_visual_clip_caption_context(constrained_debug)
    episodic_raw_text = build_visual_episodic_raw_context(blackboard, t_start, t_end)
    visual_prompt = VISUAL_FILTER_PROMPT.format(
        question=question_text,
        options=options,
        hypothesis_option=hypothesis_option or "",
        already_grounded=already_grounded or "none",
        verification_focus=verification_focus or (completion_target or "the unresolved visual sub-fact"),
        completion_target=completion_target or "the unresolved visual sub-fact",
        search_query=search_query,
        time_window=f"{seconds_to_time_str(t_start)} -> {seconds_to_time_str(t_end)}",
        planner_reason=planner_reason,
        textual_context=visual_textual_context,
        video_aligned_text=video_aligned_text,
        episodic_raw_text=episodic_raw_text,
    )

    user_content = [{"type": "text", "text": visual_prompt}]
    for idx, path in enumerate(all_local_paths):
        b64_str = local_path_to_base64(path)
        user_content.append({"type": "text", "text": f"[Frame {idx}]:"})
        user_content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_str}"}})

    filter_response = await call_qwen_multimodal("You are a visual frame filter.", user_content)
    filter_dict = parse_json_from_response(filter_response)

    selected_frames = filter_dict.get("selected_frames", [])
    direct_visual_evidence = filter_dict.get("direct_visual_evidence", None)
    target_resolved = filter_dict.get("target_resolved", None)
    gained_visual_facts = str(filter_dict.get("gained_visual_facts", "") or "").strip()
    unresolved_reason = str(filter_dict.get("unresolved_reason", "") or "").strip()
    if not selected_frames:
        legacy_indices = filter_dict.get("selected_frame_indices", [])
        legacy_summary = filter_dict.get("action_summary", "No clear action.")
        legacy_clues = filter_dict.get("context_clues", "No clear clues.")
        if legacy_indices:
            selected_frames = [
                {
                    "frame_index": idx,
                    "action_summary": legacy_summary,
                    "context_clues": legacy_clues,
                }
                for idx in legacy_indices
            ]
    if direct_visual_evidence is False:
        selected_frames = []

    if not selected_frames:
        print("   └─ 👁️ Filter 判定：提取的帧全无用处，丢弃。")
        blackboard.add_event(
            BlackboardEvent(
                id=f"VC{round_num}_{t_start}_{t_end}",
                start_sec=t_start,
                end_sec=t_end,
                scale="window",
                raw_content=(
                    build_visual_blackboard_payload(
                        search_query=search_query,
                        time_window_start=t_start,
                        time_window_end=t_end,
                        constrained_debug=constrained_debug,
                        already_grounded=already_grounded,
                        verification_focus=verification_focus or completion_target,
                    )
                    + "\n[Visual Verdict] No direct visual evidence was confirmed from the extracted frames."
                ),
                action_summary="Visual verification was attempted, but no direct frame-level evidence was confirmed.",
                context_clues=build_visual_clip_caption_summary(constrained_debug, search_query),
                source="visual_check",
            )
        )
        return

    if target_resolved is False:
        print(
            f"   └─ 🧩 Filter 保留 {len(selected_frames)} 张局部支持帧，"
            f"但目标仍未完全解决：{unresolved_reason or 'N/A'}"
        )
    else:
        print(f"   └─ 🎯 Filter 成功锁定 {len(selected_frames)} 张实锤帧！")
    for frame_info in selected_frames:
        if not isinstance(frame_info, dict):
            continue
        idx = frame_info.get("frame_index", -1)
        if 0 <= idx < len(frame_records):
            a_summary = frame_info.get("action_summary", "No clear action.")
            c_clues = frame_info.get("context_clues", "No clear clues.")
            exact_frame_sec = frame_records[idx]["abs_sec"]
            frame_path = all_local_paths[idx]

            event = BlackboardEvent(
                id=f"V{round_num}_F{idx}_{exact_frame_sec}",
                start_sec=exact_frame_sec,
                end_sec=exact_frame_sec,
                scale="1s",
                raw_content=build_visual_blackboard_payload(
                    search_query=search_query,
                    time_window_start=t_start,
                    time_window_end=t_end,
                    constrained_debug=constrained_debug,
                    already_grounded=already_grounded,
                    verification_focus=verification_focus or completion_target,
                    selected_frame=frame_info,
                    target_resolved=target_resolved,
                    gained_visual_facts=gained_visual_facts,
                    unresolved_reason=unresolved_reason,
                ),
                action_summary=a_summary,
                context_clues=c_clues,
                source="visual",
                visual_frame_path=frame_path
            )
            blackboard.add_event(event)
            print(f"      📍 帧 {idx} 锚定至精确时间: {seconds_to_time_str(exact_frame_sec)}")

async def run_hypothesis_detector(
    *,
    blackboard: TemporalBlackboard,
    question_text: str,
    options: str,
    hypothesis_option: str,
    t_start: int,
    t_end: int,
):
    detector_prompt = DETECTOR_PROMPT.format(
        question=question_text,
        options=options,
        hypothesis_option=hypothesis_option,
        time_window=f"{seconds_to_time_str(t_start)} -> {seconds_to_time_str(t_end)}",
        window_evidence=build_blackboard_window_context(blackboard, t_start, t_end),
        raw_window_evidence=build_blackboard_window_raw_context(blackboard, t_start, t_end),
    )
    detector_response = await call_qwen(detector_prompt, [])
    detector_dict = parse_json_from_response(detector_response)
    if not isinstance(detector_dict, dict) or not detector_dict:
        return {}
    detector_dict["already_grounded"] = str(detector_dict.get("already_grounded", "") or "").strip()
    detector_dict["verification_focus"] = str(detector_dict.get("verification_focus", "") or "").strip()
    completion_time_window = detector_dict.get("completion_time_window", ["", ""])
    if not isinstance(completion_time_window, list) or len(completion_time_window) != 2:
        completion_time_window = ["", ""]
    need_completion = bool(detector_dict.get("need_completion", False))
    unsupported_part = detector_dict.get("unsupported_part", "")
    detector_dict["hypothesis_status"] = normalize_hypothesis_status(
        detector_dict.get("hypothesis_status", ""),
        need_completion,
        unsupported_part,
    )
    if detector_dict["hypothesis_status"] == "supported":
        need_completion = False
        detector_dict["completion_source"] = "none"
        detector_dict["completion_target"] = ""
        detector_dict["completion_query"] = ""
        detector_dict["completion_time_window"] = ["", ""]
    else:
        need_completion = True
    detector_dict["need_completion"] = need_completion
    detector_dict["completion_time_window"] = completion_time_window
    return detector_dict

def get_worldmm_until_time(anchor_time_str: str) -> int:
    """
    将你代码中的 'DAY1_111350' 转为 WorldMM 内部 index 需要的整数格式。
    以防止传入格式不对导致它过滤掉本该搜到的画面。
    """
    import re
    match = re.search(r'DAY(\d+)_(\d+)', anchor_time_str)
    if match:
        day = match.group(1)
        # WorldMM 的时间戳默认带两位毫秒 (00)，所以补上 "00"
        time_str = match.group(2) + "00" 
        return int(day + time_str.zfill(8))
    return 9999999999
# =====================================================================
# 4. 单题多智能体流水线
# =====================================================================
async def process_single_question(question_data: dict, graphs: dict, visual_memory=None) -> dict:
    q_id = question_data.get("ID", "Unknown")
    question_text = f"{question_data['question']} ({question_data.get('question_chinese', '')})"
    date_str = question_data["query_time"]["date"]
    time_str = question_data["query_time"]["time"]
    
    abs_seconds = calculate_absolute_seconds(date_str, time_str)
    anchor_time_str = seconds_to_time_str(abs_seconds)
    
    options = (
        f"A: {question_data['choice_a']}\n"
        f"B: {question_data['choice_b']}\n"
        f"C: {question_data['choice_c']}\n"
        f"D: {question_data['choice_d']}"
    )
    
    print(f"\n" + "="*60)
    print(f"🎬 正在侦破问题 [ID: {q_id}]")
    print(f"❓ {question_text}")
    print("="*60)

    if visual_memory is not None:
        worldmm_safe_time = get_worldmm_until_time(anchor_time_str)
        # 1. 彻底清空上一道题在 GPU 里的特征缓存
        visual_memory.reset_index()
        # 2. 将安全时间传入，GPU 里绝对不会出现未来的视频特征！
        visual_memory.index(until_time=worldmm_safe_time)
        print(f"🛡️ 视觉记忆防穿越开启：仅加载 {anchor_time_str} 及之前的特征。")

    blackboard = TemporalBlackboard(0, abs_seconds)
    accumulated_evidence = []
    planner_history_log = [] 
    
    past_searches = []

    MAX_ROUNDS = 5

    for round_num in range(MAX_ROUNDS):
        print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")

        if not past_searches:
            search_history_str = "No searches performed yet."
        else:
            search_history_str = "\n".join([f"- Round {i+1}: Searched '{q}' in {w}" for i, (q, w) in enumerate(past_searches)])
        
        dynamic_planner_prompt = PLANNER_PROMPT.format(
            question=question_text,
            options=options,
            anchor_time_str=anchor_time_str,
            blackboard_state=blackboard.render_planner_view(), # 🌟 给 Planner 看精简视图
            search_history=search_history_str
        )
        
        planner_messages = [{"role": "user", "content": dynamic_planner_prompt}]
        
        response_text = await call_qwen(dynamic_planner_prompt, [])
        action_dict = parse_json_from_response(response_text)
        
        if not action_dict:
            print("⚠️ Planner 返回了无效格式，强行终止本题。")
            break
        
        action_type = action_dict.get("action", "search_episodic")

        print(f"🧠 Thought: {action_dict.get('thought', '')}")
        planner_history_log.append(response_text) 
        
        if action_type == "finish":
            print("🎯 Planner 认为证据确凿，终止检索。")
            break
            
        search_query = action_dict.get("query", "")
        raw_time_window = action_dict.get("time_window", ["DAY1_00000000", f"{anchor_time_str}00"])

        t_start_sec = time_str_to_seconds(raw_time_window[0])
        t_end_sec = time_str_to_seconds(raw_time_window[1])
        
        t_start = max(0, min(t_start_sec, abs_seconds))
        t_end = max(0, min(t_end_sec, abs_seconds))
        if t_start >= t_end:
            t_start = 0
            t_end = abs_seconds

        time_window = [t_start, t_end]
        if action_type in ["search_episodic"]:
            past_searches.append((search_query, raw_time_window))

            print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
            
            raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
            chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
            clean_evidence = "None"
            
            if len(chunk_dict) > 0:
                print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选并提取线索...")
                chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
                formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
                if not formatted_for_llm.endswith("]"):
                    formatted_for_llm += '...}]' 
                
                filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
                f_response_text = await call_qwen(filter_prompt, [])
                filter_dict = parse_json_from_response(f_response_text)
                
                selected_items = filter_dict.get("selected_chunks", []) if isinstance(filter_dict, dict) else []
                
                if isinstance(selected_items, list) and len(selected_items) > 0:
                    selected_raw_texts = []
                    for item in selected_items:
                        if not isinstance(item, dict):
                            continue
                        cid = item.get("id", "")
                        action_summary = item.get("action_summary", "No action summary.")
                        context_clues = item.get("context_clues", "No context clues.")
                        
                        if cid in chunk_dict:
                            content = chunk_dict[cid]
                            selected_raw_texts.append(content)
                            scale_match = re.search(r'\[Scale: (\w+)\]', content)
                            scale = scale_match.group(1) if scale_match else "30s"
                            
                            t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
                            if t_tag_match:
                                t_str = t_tag_match.group(1)
                                t_sec = time_str_to_seconds(t_str)
                                
                                duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
                                event = BlackboardEvent(
                                    id=f"R{round_num}_{cid}",
                                    start_sec=t_sec,
                                    end_sec=t_sec + duration,
                                    scale=scale,
                                    raw_content=content,
                                    action_summary=action_summary,   # 🌟 存入提取的动作
                                    context_clues=context_clues,      # 🌟 存入提取的线索
                                    source="episodic"  # 明确标记为文本证据
                                )
                                blackboard.add_event(event)
                                
                    if selected_raw_texts:
                        clean_evidence = "\n\n".join(selected_raw_texts)
            
            if clean_evidence != "None":
                accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        elif action_type == "verify_hypothesis":
            print("⚠️ 当前 ablation 已禁用 verification，跳过该动作。")
            continue
        # =======================================================
        # 🛤️ 路线 B：WorldMM 视觉记忆检索
        # =======================================================
        elif action_type == "search_visual" and visual_memory is not None:
            past_searches.append((search_query, raw_time_window))
            await execute_visual_completion(
                blackboard=blackboard,
                visual_memory=visual_memory,
                search_query=search_query,
                t_start=t_start,
                t_end=t_end,
                question_text=question_text,
                options=options,
                planner_reason=action_dict.get("thought", ""),
                hypothesis_option="",
                already_grounded="",
                verification_focus="the missing visual fact in this search window",
                completion_target="the missing visual fact in this search window",
                round_num=round_num,
            )
    # ==========================================
    # 🎯 最终审判阶段：Judge 顺藤摸瓜加载图片
    # ==========================================
    print("\n⚖️ QA Judge 正在下达最终判决 (图文混合模式)...")
    final_text_evidence = blackboard.render_judge_view()
    
    # 🌟 组装终极多模态 Judge 请求
    all_final_images_b64 = []
    for event in blackboard.events:
        # 检查是有路径的单张图
        if event.source == "visual" and event.visual_frame_path:
            if os.path.exists(event.visual_frame_path):
                all_final_images_b64.append(local_path_to_base64(event.visual_frame_path))
            
    # 组装多模态 Judge 请求
    judge_text_prompt = JUDGE_PROMPT.format(question=question_text, options=options, anchor_time=anchor_time_str, evidence=final_text_evidence)
    
    judge_user_content = [{"type": "text", "text": judge_text_prompt}]
    for b64_img in all_final_images_b64:
        judge_user_content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}}) 
    judge_messages = [
        {"role": "system", "content": "You are the final reasoning engine."},
        {"role": "user", "content": judge_user_content}
    ]
    
    judge_response = await call_qwen_multimodal("You are the final reasoning engine.", judge_user_content)
    judge_dict = parse_json_from_response(judge_response)
    
    raw_ans = judge_dict.get("answer")
    raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
    match = re.search(r'\b([A-D])\b', raw_pred_answer)
    pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
    raw_gt = question_data.get("answer")
    ground_truth = str(raw_gt).upper() if raw_gt is not None else "U"
    is_correct = (pred_answer == ground_truth)
    
    print(f"🥇 智能体推理链: {judge_dict.get('reasoning', '')}")
    print(f"🏆 预测答案: {pred_answer} | 真实答案: {ground_truth} | 对错: {'✅' if is_correct else '❌'}")
    
    return {
        "ID": q_id,
        "question": question_data['question'],
        "ground_truth": ground_truth,
        "prediction": pred_answer,
        "is_correct": is_correct,
        "reasoning": judge_response,
        "planner_history": planner_history_log,
        "blackboard_timeline": blackboard.render_judge_view() 
    }


# =====================================================================
# 6. 主函数
# =====================================================================
import sys

# 1. 让你原来的代码能找到 worldmm
sys.path.append(os.path.join(WORLDMM_ROOT, "src"))

from worldmm.embedding import EmbeddingModel
# 路径都加好之后，再去 import！
from worldmm.memory.visual.memory import VisualMemory

async def main():
    print("⏳ 正在挂载多分辨率时序图谱...")
    graphs = {}
    for resolution, path in GRAPH_CONFIGS.items():
        if os.path.exists(path):
            graphs[resolution] = create_temporal_graphrag_from_config(
                config_path="tgrag/configs/config.yaml", 
                config_type="querying", 
                override_config={"working_dir": path}
            )
            print(f"✅ 成功挂载图谱: [{resolution}]")

    print("⏳ 正在挂载 WorldMM 视觉记忆库 (Visual)...")
    try:
        # 这里必须使用 WorldMM 的 EmbeddingModel wrapper。
        # 原因：VisualMemory 检索时会调用 embedding_model.encode_vis_query(...)，
        # 这个接口由 wrapper 提供，而不是裸的 VLM2VecV2EmbeddingModel。
        vis_embedding_model = EmbeddingModel(
            vis_model_name="VLM2Vec/VLM2Vec-V2.0",
            device="cuda",
        )
        vis_embedding_model.load_model(model_type="vision")
        
        # 第二步：实例化 VisualMemory
        visual_memory = VisualMemory(embedding_model=vis_embedding_model)
        
        # 第三步：加载与上述模型同空间的预计算视频 embedding。
        visual_memory.load_embeddings_from_file(WORLDMM_VISUAL_EMBEDDINGS_PATH)
        
        # 第四步：直接使用 WorldMM 的 30s clip 元数据。
        with open(WORLDMM_30SEC_CAPTIONS_PATH, 'r', encoding='utf-8') as f:
            captions_30sec_data = json.load(f)
            
        # 第五步：把 clip 元数据灌进 VisualMemory。
        visual_memory.load_clips_from_data(captions_30sec_data)

        # 第六步：WorldMM 的 JSON 里 video_path 是相对路径，这里统一转成绝对路径，
        # 否则后面 _extract_frames() 会因为找不到视频文件而抽帧失败。
        for clip in visual_memory.clips:
            clip.video_path = resolve_worldmm_video_path(clip.video_path)
        
        
        print(
            f"✅ 成功挂载视觉记忆库！共 {visual_memory.get_clips_count()} 个片段，"
            f"其中 {visual_memory.get_clips_with_embeddings_count()} 个片段带有预计算特征。"
        )
    except Exception as e:
        print(f"⚠️ 挂载视觉库失败，将降级为纯文本模式。报错: {e}")
        visual_memory = None
            
    with open(QA_JSON_PATH, 'r', encoding='utf-8') as f:
        qa_dataset = json.load(f)
        
    results_log = []
    correct_count = 0
    
    for i, qa_item in enumerate(qa_dataset):
        try:
            result = await process_single_question(qa_item, graphs, visual_memory)
            results_log.append(result)
            if result["is_correct"]:
                correct_count += 1
            with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
                json.dump(results_log, f, ensure_ascii=False, indent=2)
        except Exception as e:
            logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
            results_log.append({
                "ID": qa_item.get("ID", "Unknown"),
                "prediction": "ERROR",
                "is_correct": False,
                "reasoning": str(e),
                "blackboard_timeline": "ERROR"
            })
            with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
                json.dump(results_log, f, ensure_ascii=False, indent=2)
            
    total = len(results_log)
    print("\n" + "🚀" * 20)
    print(f"📊 评测结束！总题数: {total} | 准确率: {(correct_count/total*100):.2f}%")
    print("🚀" * 20)

if __name__ == "__main__":
    if os.name == 'nt':
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    asyncio.run(main())
