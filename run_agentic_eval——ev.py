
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
MY_LLM_URL = "http://10.82.1.145:9251/v1"
MY_LLM_KEY = "EMPTY"
MODEL_NAME = "Qwen3-VL-32B-Instruct" 

QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/01.json"
OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_ev_8.json"

GRAPH_CONFIGS = {
    "30s": "./graph_output_30s_qwen32",
    "3m": "./graph_output_3min_qwen32",
    "10m": "./graph_output_10min_qwen32",
    "1h": "./graph_output_1h_qwen32"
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

class TemporalBlackboard:
    def __init__(self, global_start_sec, global_end_sec):
        self.global_start_sec = global_start_sec
        self.global_end_sec = global_end_sec
        self.events: List[BlackboardEvent] = [] 

    def add_event(self, new_event: BlackboardEvent):
        # 1. 基础去重：如果文本完全一样，就不重复添加
        if any(e.raw_content == new_event.raw_content for e in self.events):
            return

        # 2. 直接添加，不删减任何节点
        self.events.append(new_event)
            
        # 3. 排序：按结束时间升序，相同结束时间按开始时间降序 (保证小尺度紧贴在大尺度上方或下方)
        self.events.sort(key=lambda x: (x.end_sec, -x.start_sec))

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
PLANNER_PROMPT = """
# Role
You are a reasoning agent for a temporal video memory retrieval system.
Your job is to navigate a Multi-Scale Temporal Blackboard, deciding whether to stop and answer, or to search for more evidence to fill timeline gaps.

Your primary retrieval source is episodic memory.
Visual memory is an optional supporting memory source that may be used when appropriate, but it should not disrupt a strong episodic retrieval chain.

# Decision Modes
1. **search_episodic**: Search the text-based episodic memory graph.
   - This is the default and preferred action.
   - Use it to establish the timeline, find coarse events, recover dialogue/state clues, and narrow down the correct time window.

2. **search_visual**: Search the raw visual memory.
   - Use it as a supporting memory source when visual evidence may help resolve the remaining uncertainty.
   - It may be used either:
     - after a short relevant time window has already been identified, or
     - when episodic search has not produced enough useful evidence and the missing fact is mainly visual.
   - Visual search is most useful for directly visible facts such as:
     - who physically performed an action,
     - object color, position, placement, or visible state,
     - what the scene visibly looks like.
   - Do NOT rely on visual search for mainly non-visual facts such as:
     - intention, plan, ownership, purchase history, dialogue meaning, memory, or who noticed something,
     unless that fact is directly visible on screen.

3. **finish**: Stop searching because the accumulated evidence on the Blackboard is sufficient to answer the question.
   - No query or time window is needed.

# Retrieval Priorities
1. **Episodic-First Principle**:
   - Prefer `search_episodic` whenever it is still plausible to recover the answer through timeline reasoning.
   - Do not switch to visual search too early.

2. **Zero-Guessing Policy**:
   - If your current evidence is not enough, DO NOT `finish`.
   - Change keywords, broaden or simplify the query, or search a different time window.

3. **Two-Hop Anchor Strategy**:
   - For relational questions (for example: "When X happened, who did Y?" or "What happened before X?"):
     - Step 1: find the exact timestamp of Event X.
     - Step 2: perform a NEW search targeting the narrow window around Event X.
   - Never merge these two steps.

4. **Mandatory Zoom-In**:
   - If you find relevant clues in a coarse chunk ([Scale: 3m] or [10m]), you must search that exact window again to recover finer evidence such as [Scale: 30s].
   - Do not finish from coarse evidence alone when finer evidence is still needed.

5. **Initial Macro-Sweep**:
   - If the Blackboard is mostly empty, search the ENTIRE unexplored GAP using `search_episodic`.

6. **Visual Use Rule**:
   - Use `search_visual` only when it is likely to contribute new visible evidence.
   - If episodic evidence already directly answers the question, prefer `finish`.
   - If the missing fact is not visually observable, continue with `search_episodic` instead.

7. **Visual Evidence Caution**:
   - Relevant-looking visual results do not automatically prove the answer.
   - If visual evidence is weak, ambiguous, or does not directly show the required person, action, object, or time, do NOT `finish`.

# STRICT OUTPUT RULES
- **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (example: `DAY1_09450000`).
- **Query Format**: Dense keywords only. NEVER use natural language questions.
- **Perspective**: "I/me/my" refers to the camera wearer.
- Always output valid JSON ONLY.

# Output Format (Strict JSON)
{{
  "thought": "<Analyze current evidence. Decide whether episodic search is still the best next step. Only choose visual if it is likely to contribute directly useful visible evidence. Then produce the next query and time window.>",
  "action": "search_episodic" | "search_visual" | "finish",
  "query": "<dense keywords>",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

# Few-shot Example
Target Question: Who chopped the onions first and what color was the knife?
Global Time Anchor: DAY1_18000000

## Round 1
Current Blackboard State:
[GAP: DAY1_000000 TO DAY1_180000: UNEXPLORED]
Search History: []
### Response:
{{
  "thought": "The Blackboard is empty. I should begin with episodic retrieval and search the entire unexplored timeline to locate onion preparation.",
  "action": "search_episodic",
  "query": "person chop cut slice dice onion knife",
  "time_window": ["DAY1_00000000", "DAY1_18000000"]
}}

## Round 2
Current Blackboard State:
[GAP: DAY1_000000 TO DAY1_171500: UNEXPLORED]
>>> [DAY1_171500 -> DAY1_171800] 📝[Episodic] [Scale: 3m] [ID: chunk_x]:
    【Actions】: David puts a chopped onion into the frying pan.
    【Clues】: Emma is standing nearby holding a knife.
Search History: Round 1: 'person chop cut slice dice onion knife' in [DAY1_00000000, DAY1_18000000]
### Response:
{{
  "thought": "This coarse episodic chunk shows that the onion was already chopped by 17:15. I need finer and earlier episodic evidence to identify who chopped it, so I should continue episodic search before this time.",
  "action": "search_episodic",
  "query": "use knife chop slice onion prepare",
  "time_window": ["DAY1_00000000", "DAY1_17150000"]
}}

## Round 3
Current Blackboard State:
[GAP: DAY1_000000 TO DAY1_171000: UNEXPLORED]
>>> [DAY1_171000 -> DAY1_171030] 📝[Episodic] [Scale: 30s] [ID: chunk_y]:
    【Actions】: Emma explicitly states, "I just finished dicing all the onions."
    【Clues】: Emma puts down the knife.
Search History: ...
### Response:
{{
  "thought": "The 30s episodic evidence identifies Emma as the onion cutter. The remaining missing fact is the knife's visible color, which is directly visual, so visual search may help within this exact 30s window.",
  "action": "search_visual",
  "query": "Emma knife color",
  "time_window": ["DAY1_17100000", "DAY1_17103000"]
}}

# =====================================================================
# REAL TASK INPUTS
# =====================================================================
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


# PLANNER_PROMPT = """
# # Role
# You are a reasoning agent for a temporal video memory retrieval system. 
# Your job is to navigate a Multi-Scale Temporal Blackboard, deciding whether to stop and answer, or to search for more evidence to fill timeline gaps.

# # Decision Modes (UPDATED FOR DUAL-MODALITY):
# 1. **search_episodic**: Search the text-based episodic memory graph. Use this to establish the baseline timeline, find coarse events, and extract dialogue/state clues.
# 2. **search_visual**: Search the RAW VISUAL memory. Use this only after you have already narrowed down a specific short time window and the Blackboard text still cannot directly distinguish the final answer.
#    - Treat `search_visual` as a final visual verification step, not as a replacement for strong 30s textual evidence.
#    - If the current 30s text already directly answers the question, prefer `finish` instead of `search_visual`.
#    - Use visual search only when the missing fact is directly observable on screen, such as who physically did something, what visible action someone was doing, where an object was placed, or what the environment looked like.
#    - Do NOT use `search_visual` when the missing fact is mainly about intention, plan, ownership, purchase history, dialogue meaning, memory, or who noticed something, unless that fact is directly visible.
# 3. **finish**: Stop searching because the accumulated 30s-scale or visual evidence on the Blackboard is sufficient to answer the question.
#    - No query or time window is needed.

# # Retrieval Strategies (CRITICAL LOGIC):
# 1. **Zero-Guessing Policy**: If your search returns no direct results, DO NOT `finish`. You must change your keywords (make them broader, split them into single words, or use synonyms) and `search_episodic` or `search_visual` again.
# 2. **Two-Hop Anchor Strategy**: For relational questions (e.g., "When X happened, who did Y?", or "What happened before X?"):
#    - Step 1: Search to find the exact timestamp of Event X.
#    - Step 2: YOU MUST initiate a NEW search explicitly targeting the narrow 30s window around Event X to find Y. Never merge these two steps.
# 3. **Mandatory Zoom-In**: If you find relevant clues in a coarse chunk ([Scale: 3m] or [10m]), YOU ARE FORBIDDEN to `finish`. You must search the exact time window of that coarse chunk to extract the [Scale: 30s] micro-actions.
# 4. **Initial Macro-Sweep**: If the Blackboard is mostly empty, search the ENTIRE unexplored GAP using `search_episodic`.
# 5. **Visual Boundary Rule**: If the missing fact is not directly observable on screen, you should continue with `search_episodic` instead of `search_visual`.
# 6. **Visual Evidence Rule**: If visual evidence is weak, ambiguous, or does not directly show the required person, action, object, or time, DO NOT `finish`. Continue searching instead of guessing from the frames.

# # STRICT OUTPUT RULES:
# - **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (e.g., "DAY1_09450000"). Never output literal "MM".
# - **Query Format**: Dense keywords only (e.g., "chef chop onion kitchen knife"). NEVER use natural language questions.
# - **Perspective**: "I/me/my" refers to the camera wearer.
# - Always output in valid JSON ONLY, matching the exact keys below.

# # Output Format (Strict JSON):
# {{
#   "thought": "<First, analyze current evidence & state changes. Second, calculate the exact next time window based on GAPs. Third, determine if you need text or visual search, and formulate keywords.>",
#   "action": "search_episodic" | "search_visual" | "finish",
#   "query": "<dense keywords>",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}

# # Few-shot Example: A Complete Retrieval Trajectory (Cooking Scenario)
# Target Question: Who chopped the onions first and what color was the knife?
# Global Time Anchor: DAY1_18000000

# ## Round 1
# Current Blackboard State: 
# [GAP: DAY1_000000 TO DAY1_180000: UNEXPLORED]
# Search History: []
# ### Response:
# {{
#   "thought": "The Blackboard is completely empty. Following the Initial Macro-Sweep strategy, I cannot guess when the event happened. I must search the entire available timeline from 00:00:00 to the Global Anchor at 18:00:00 to find any mention of onion preparation.",
#   "action": "search_episodic",
#   "query": "person chop cut slice dice onion knife",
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
#   "thought": "The 3m macro chunk shows David handling an *already chopped* onion starting at 17:15:00. According to State & Dialogue Tracking and First/Before Logic, the actual chopping must have happened earlier. I need to find out who did it. I will search the unexplored GAP strictly before 17:15:00.",
#   "action": "search_episodic",
#   "query": "use knife chop slice onion prepare",
#   "time_window": ["DAY1_00000000", "DAY1_17150000"]
# }}

# ## Round 3
# Current Blackboard State: 
# [GAP: DAY1_000000 TO DAY1_171000: UNEXPLORED]
# >>> [DAY1_171000 -> DAY1_171030] 📝[Episodic] [Scale: 30s] [ID: chunk_y]:
#     【Actions】: Emma explicitly states, "I just finished dicing all the onions."
#     【Clues】: Emma puts down the knife.
# Search History: ...
# ### Response:
# {{
#   "thought": "The 30s text evidence captures Emma stating she diced the onions at 17:10. However, the text still lacks the specific visual fact asked by the question: the knife's visible color. This missing fact is directly observable on screen, so I need to initiate a visual search within this exact 30s window.",
#   "action": "search_visual",
#   "query": "Emma knife color",
#   "time_window": ["DAY1_17100000", "DAY1_17103000"]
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

# 🌟 强制反向拆解的 Judge，防止幻觉
JUDGE_PROMPT = """
# Role
You are an AI assistant that answers questions about egocentric video experiences using retrieved memory context. Your task is to answer multiple choice questions based on this accumulated context. Always choose the most relevant answer from the given choices based on the evidence provided.\\

# Guidelines
- Analyze all provided context carefully.
- Choose the answer that best matches the evidence.
- If evidence is unclear, make the most reasonable inference.
- FIRST-PERSON: "I", "me", "my" always refer to "Jake" (or Option "Me").

# Task Context
- Question: {question}
- Options:
{options}
- Current Anchor Time: {anchor_time}

# Evidence
=============================
{evidence}
=============================

# Output Format (Strict JSON)
{{
  "reasoning": "Brief explanation of the reasoning process in under 4 sentences.",
  "answer": "<A_B_C_or_D>" 
}}
"""

# 🌟 新增：专门给多模态 Filter 看图写摘要并挑选关键帧的 Prompt
# VISUAL_FILTER_PROMPT = """
# # Role
# You are an expert visual memory extractor and frame filter.

# # Task Context
# - Target Question: {question}
# - Options: {options}

# # Task
# You are provided with a sequence of raw video frames. Each frame is labeled with an index (e.g., [Frame 0], [Frame 1]).
# Your job is to identify if the objects or actions relevant to the target question are clearly visible.

# 1. If nothing relevant is visible, return an empty list for `selected_frame_indices`.
# 2. If relevant evidence is found, select ONLY the indices of the specific frames that clearly show the evidence.
# 3. Compress the visual information:
#    - `action_summary`: A concise statement of the main physical actions visible in those frames.
#    - `context_clues`: ANY subtle entities (object colors, exact placement, text on screens) visible that relate to the question. DO NOT hallucinate.

# # Output Format (Strict JSON)
# {{
#   "selected_frame_indices": [1, 2],
#   "action_summary": "Jake puts the black marker on the table.",
#   "context_clues": "The table is brown. A notebook is next to the marker."
# }}
# """
VISUAL_FILTER_PROMPT = """
# Role
You are a visual evidence verifier and compressor.

Your job is NOT to answer the full question from images alone.
Your job is to decide whether the provided frames directly verify the missing visual fact that remains unresolved after textual retrieval.

# Task Context
- Target Question: {question}
- Options: {options}
- Search Query: {search_query}
- Time Window: {time_window}
- Planner Reason For Visual Search: {planner_reason}

# Known Textual Evidence In This Window
{textual_context}

# Relevant Raw Text In This Window
{raw_text_context}

# Input
You are given a sequence of video frames in chronological order.
Each frame is labeled with an index such as [Frame 0], [Frame 1], etc.

# Goal
Select the minimum number of frames that directly verify the missing visual fact.

# Rules
1. Visual Verification Only:
   - Use frames only to verify what is directly visible on screen.
   - Do not use frames to replace strong textual evidence.
   - If the missing fact is mainly about intention, plan, ownership, purchase history, dialogue meaning, memory, or who noticed something, return an empty selection unless it is directly visible.

2. No Overreasoning:
   - Do not overreason beyond what is directly visible.
   - Someone being present does NOT mean they performed the action.
   - Holding or touching an object does NOT mean buying, choosing, owning, or bringing it unless the action is directly shown.
   - Being nearby does NOT mean helping, noticing, or participating unless the action is directly shown.

3. Minimal-Evidence Principle:
   - If 1 frame is enough, you MUST select only 1 frame.
   - Do NOT select multiple frames unless a single frame is insufficient.

4. Hard Limit:
   - Select at most 2 frames.
   - Only select 2 frames when they provide complementary visual evidence that cannot be captured by a single frame.

5. No Redundancy:
   - If several frames show nearly the same content, keep only the clearest and most informative one.
   - Do not select adjacent near-duplicate frames.

6. Empty Selection Is Allowed:
   - If no frame provides direct and reliable visual evidence, return `direct_visual_evidence: false` and an empty list.

7. No Hallucination:
   - Do not infer details that are not clearly visible.
   - If an object, text, identity, position, or interaction is unclear, say nothing about it.

# Selection Priority
Prefer frames that:
- most clearly show the required person, object, or action,
- make the key interaction explicit,
- directly resolve the specific visual ambiguity left by the text,
- contain the highest information density with the least redundancy.

# Output Requirements
For each selected frame, provide a separate evidence record.
Each record must describe only what is visibly confirmed in that specific frame.

- `frame_index`: the selected frame index
- `action_summary`: a concise description of the clearly visible action in that frame
- `context_clues`: only visible details relevant to the question, such as color, position, object state, text, or spatial relations

# Output Format (Strict JSON)
{{
  "direct_visual_evidence": true,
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
    global WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO
    if WORLDMM_CAPTION_INDEX is not None and WORLDMM_CAPTION_BY_VIDEO is not None:
        return WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO

    caption_index = {}
    caption_by_video = {}
    try:
        with open(WORLDMM_30SEC_CAPTIONS_PATH, "r", encoding="utf-8") as f:
            caption_data = json.load(f)
    except Exception as e:
        logging.error(f"❌ 读取 WorldMM 30s captions 失败: {e}")
        WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO = {}, {}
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

    for video_path in caption_by_video:
        caption_by_video[video_path].sort(key=lambda x: (x[0], x[1]))

    WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO = caption_index, caption_by_video
    return WORLDMM_CAPTION_INDEX, WORLDMM_CAPTION_BY_VIDEO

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
    selected_frame=None,
) -> str:
    lines = [
        f"[Visual Search Query] {search_query}",
        f"[Visual Search Window] {seconds_to_time_str(time_window_start)} -> {seconds_to_time_str(time_window_end)}",
        f"[Aligned Text Summary] {build_visual_clip_caption_summary(constrained_debug, search_query)}",
    ]

    if isinstance(selected_frame, dict):
        lines.extend([
            f"[Selected Frame Index] {selected_frame.get('frame_index', 'UNKNOWN')}",
            f"[Frame Action] {selected_frame.get('action_summary', 'No clear action.')}",
            f"[Frame Clues] {selected_frame.get('context_clues', 'No clear clues.')}",
        ])

    return "\n".join(lines)

def retrieve_visual_frames_in_window(
    visual_memory,
    query: str,
    t_start: int,
    t_end: int,
    top_k: int = 2,
    fps: float = 0.5,
    max_frames: int = 20,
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

    k = min(top_k, len(candidate_entries))
    top_values, top_indices = torch.topk(similarities, k)

    selected_entries = []
    for score, idx in zip(top_values.cpu().tolist(), top_indices.cpu().tolist()):
        entry, clip_start_sec, clip_end_sec, overlap_start, overlap_end = candidate_entries[idx]
        selected_entries.append({
            "entry": entry,
            "score": float(score),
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
        
        past_searches.append((search_query, raw_time_window))
        
        t_start_sec = time_str_to_seconds(raw_time_window[0])
        t_end_sec = time_str_to_seconds(raw_time_window[1])
        
        t_start = max(0, min(t_start_sec, abs_seconds))
        t_end = max(0, min(t_end_sec, abs_seconds))
        if t_start >= t_end:
            t_start = 0
            t_end = abs_seconds
            
        time_window = [t_start, t_end]
        if action_type in ["search_episodic"]:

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
        # =======================================================
        # 🛤️ 路线 B：WorldMM 视觉记忆检索
        # =======================================================
        elif action_type == "search_visual" and visual_memory is not None:
            print(f"👀 Planner 触发视觉验证！查询: '{search_query}'")
            
            try:
                # 先做一次全局召回，只保留 debug 参考。
                clip_results, debug_info = visual_memory.retrieve(
                    search_query,
                    as_context=False,
                )
            except Exception as e:
                logging.error(f"❌ 视觉 clip 召回失败: {e}")
                clip_results, debug_info = [], {}

            try:
                # 真正用于抽帧的逻辑：
                # 先按 planner 给定时间窗筛候选 clip，再在候选集内部做 top-k，
                # 最后只从这些 top-k clip 的重叠时间段里抽帧。
                frame_records, constrained_debug = retrieve_visual_frames_in_window(
                    visual_memory=visual_memory,
                    query=search_query,
                    t_start=t_start,
                    t_end=t_end,
                    top_k=2,
                    fps=0.5,
                    max_frames=30,
                )
            except Exception as e:
                logging.error(f"❌ 时间窗约束的视觉检索失败: {e}")
                frame_records, constrained_debug = [], {}

            if frame_records:
                if isinstance(debug_info, dict) and debug_info.get("candidates"):
                    print(f"   └─ 全局召回 top-1: {debug_info['candidates'][0]}")
                if isinstance(constrained_debug, dict) and constrained_debug.get("selected_clips"):
                    print(f"   └─ 时间窗内实际抽帧 clip 数: {len(constrained_debug['selected_clips'])}")
                    print(f"   └─ 抽帧后保留帧数: {constrained_debug.get('frames_after_sampling', 0)}")

                pil_images = [record["image"] for record in frame_records if record.get("image") is not None]
                
                if pil_images:
                    # 1. 临时全部落盘
                    all_local_paths = [save_pil_to_disk_and_get_path(img, f"R{round_num}_F{idx}") for idx, img in enumerate(pil_images)]
                    
                    visual_textual_context = build_visual_textual_context(blackboard, t_start, t_end)
                    visual_raw_text_context = build_visual_clip_caption_context(constrained_debug)
                    visual_prompt = VISUAL_FILTER_PROMPT.format(
                        question=question_text,
                        options=options,
                        search_query=search_query,
                        time_window=f"{seconds_to_time_str(t_start)} -> {seconds_to_time_str(t_end)}",
                        planner_reason=action_dict.get("thought", ""),
                        textual_context=visual_textual_context,
                        raw_text_context=visual_raw_text_context,
                    )

                    # 2. 让 Filter 挑图
                    user_content = [{"type": "text", "text": visual_prompt}]
                    for idx, path in enumerate(all_local_paths):
                        b64_str = local_path_to_base64(path)
                        user_content.append({"type": "text", "text": f"[Frame {idx}]:"})
                        user_content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_str}"}})
                    
                    filter_response = await call_qwen_multimodal("You are a visual frame filter.", user_content)
                    filter_dict = parse_json_from_response(filter_response)

                    # 新 prompt 按逐帧结构返回，便于每张帧各自绑定自己的证据描述。
                    # 这里顺手兼容旧格式，避免模型偶尔输出旧 schema 时整段逻辑直接失效。
                    selected_frames = filter_dict.get("selected_frames", [])
                    direct_visual_evidence = filter_dict.get("direct_visual_evidence", None)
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
                                    )
                                    + "\n[Visual Verdict] No direct visual evidence was confirmed from the extracted frames."
                                ),
                                action_summary="Visual verification was attempted, but no direct frame-level evidence was confirmed.",
                                context_clues=build_visual_clip_caption_summary(constrained_debug, search_query),
                                source="visual_check",
                            )
                        )
                        continue
                        
                    print(f"   └─ 🎯 Filter 成功锁定 {len(selected_frames)} 张实锤帧！")
                    
                    # 3. 逐帧写入黑板：每张被选中的帧都使用自己对应的 summary / clues。
                    for frame_info in selected_frames:
                        if not isinstance(frame_info, dict):
                            continue
                        idx = frame_info.get("frame_index", -1)
                        if 0 <= idx < len(frame_records):
                            a_summary = frame_info.get("action_summary", "No clear action.")
                            c_clues = frame_info.get("context_clues", "No clear clues.")
                            exact_frame_sec = frame_records[idx]["abs_sec"]
                            frame_path = all_local_paths[idx]
                            
                            # 🌟 创建一个“瞬间状态”的原子事件
                            event = BlackboardEvent(
                                id=f"V{round_num}_F{idx}_{exact_frame_sec}",
                                start_sec=exact_frame_sec,
                                end_sec=exact_frame_sec, # 🌟 开始和结束时间相同，代表单帧！
                                scale="1s",              # 🌟 尺度直接写 1s 或 frame
                                raw_content=build_visual_blackboard_payload(
                                    search_query=search_query,
                                    time_window_start=t_start,
                                    time_window_end=t_end,
                                    constrained_debug=constrained_debug,
                                    selected_frame=frame_info,
                                ),
                                action_summary=a_summary,
                                context_clues=c_clues,
                                source="visual",
                                visual_frame_path=frame_path  # 🌟 只存单张路径！
                            )
                            # 因为黑板自带按时间排序的功能，单帧事件会完美插入到时间轴的精确位置
                            blackboard.add_event(event)
                            print(f"      📍 帧 {idx} 锚定至精确时间: {seconds_to_time_str(exact_frame_sec)}")
                else:
                    print("   └─ 时间窗内召回到了 clip，但没有成功抽出有效帧。")
            else:
                print("   └─ 在 planner 指定时间窗内没有找到可用于抽帧的视觉候选。")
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
