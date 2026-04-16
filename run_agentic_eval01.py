# import asyncio
# import json
# import re
# import os
# from openai import AsyncOpenAI
# import logging

# # =====================================================================
# # 1. 配置参数
# # =====================================================================
# MY_LLM_URL = "http://10.82.1.145:9252/v1"
# MY_LLM_KEY = "EMPTY"
# MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# # QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/a.json"
# OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results16.json"

# GRAPH_CONFIGS = {
#     "30s": "./graph_output_30s_v2",
#     "3m": "./graph_output_3min_v1",
#     "10m": "./graph_output_10min_v2",
#     "1h": "./graph_output_1h_v2"
# }

# from tgrag import create_temporal_graphrag_from_config
# from tgrag.src.core.types import QueryParam

# llm_client = AsyncOpenAI(api_key=MY_LLM_KEY, base_url=MY_LLM_URL)
# logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')

# # =====================================================================
# # 2. 修复后的系统 Prompt (注意所有的 {{ 和 }} 转义)
# # =====================================================================
# # PLANNER_PROMPT = """
# # # Role
# # You are a top-tier long-video dynamic reasoning agent. Your objective is to find the perfect chain of evidence through multiple "think-act-observe" iterations.

# # # RAG Survival Rules (CRITICAL)
# # 1. IDENTITY MAPPING: The video is recorded from a first-person perspective. "I", "me", "my", or "mine" in the transcripts ALWAYS refer to "JAKE". If an option says "Me" or "Jake", they are the EXACT SAME person!
# # 2. SYNONYMS ARE KEY: Video transcripts often use different words. "marker" = "pen", "clapperboard" = "director's slate", "second floor" = "upstairs".
# # 3. STRICT TEMPORAL CAUSALITY: The `anchor_time` is your CURRENT PRESENT. You CANNOT look into the future (t_end MUST be <= anchor_time).
# #    - For "before" / "first": search the broad past -> [0, anchor_time].
# #    - For "next" / "plan to" / "what will happen": DO NOT look into the future! Instead, search the RECENT PAST to find their discussions, plans, or intentions -> [anchor_time - 1800, anchor_time] (look at the last 30 minutes).

# # # Action Space
# # 1. "search": Initiate a retrieval. Provide `query` and `time_window`.
# # 2. "finish": Call this when evidence is sufficient.

# # # Output Format (Strictly valid JSON)
# # {{
# #   "thought": "1. Resolve Jake/Me identity and synonyms; 2. Enforce Causality: how to find clues without exceeding anchor_time; 3. Strategy selection",
# #   "action": "search or finish", 
# #   "query": "A broad search phrase including synonyms",
# #   "time_window": [0, 42000] 
# # }}
# # """

# # FILTER_PROMPT = """
# # # Role
# # You are an expert retrieval re-ranker. Select ONLY the most relevant chunks based on the Target Question and Options.

# # # Task Context
# # - Target Question: {question}
# # - Candidate Options:
# # {options}

# # # Retrieved Raw Chunks (JSON Format)
# # {formatted_chunks}

# # # Extraction Rules (DO NOT OVER-FILTER)
# # 1. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options. This is extremely important!
# # 2. SYNONYMS: Look out for words like "pen" for "marker", "upstairs" for "second floor", "slate" for "clapperboard".
# # 3. PREDICTIVE CLUES: If the question asks about "next" or "plans", extract any dialogue where characters discuss their upcoming intentions, even if the action hasn't happened yet.
# # 4. Keep chunks that contain partial context. Select up to 5 most relevant chunk IDs.

# # # Output Format
# # Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# # """

# # JUDGE_PROMPT = """
# # # Role
# # You are the final case judge. This is a STRICT SINGLE-CHOICE question. You must select exactly ONE uniquely correct answer.

# # # Task Context
# # - Question: {question}
# # - Options:
# # {options}

# # # Evidence (Raw Video Transcripts)
# # =============================
# # {evidence}
# # =============================

# # # Judgment Rules (CRITICAL)
# # 1. PRONOUN RESOLUTION: "I", "my", "me" in transcripts EXACTLY EQUALS Option "Me", "Mine", or "Jake".
# # 2. TEMPORAL SORTING: Mentally sort events chronologically based on their timestamps.
# #    - For "first", pick the event with the EARLIEST timestamp.
# #    - For "next" or "plan", find the latest discussion/intention expressed right BEFORE the current time, and deduce what they will logically do next.
# # 3. EXACT MATCHING: If multiple options occurred, pick the one whose exact wording best matches the evidence and the question's core verb.
# # 4. SINGLE LETTER: Your final answer MUST be a single uppercase letter.

# # # Output Format (Strictly valid JSON)
# # {{
# #   "reasoning": "Step 1: Resolve Jake/Me pronouns. Step 2: Temporal sorting and logic. Step 3: Deduction and final choice.",
# #   "answer": "A" 
# # }}
# # """


# # 修改后v1
# # PLANNER_PROMPT = """
# # # Role
# # You are a top-tier long-video dynamic reasoning agent. Your objective is to find the perfect chain of evidence through multiple "think-act-observe" iterations.

# # # RAG Survival Rules (CRITICAL)
# # 1. VISUAL ACTION TRANSLATION (Overcome Semantic Gap): DO NOT search for abstract verbs like "help", "plan", or "prepare". Translate them into concrete visual/physical actions (e.g., instead of "helped with flowers", search "carry box", "pass flowers", "put on table").
# # 2. MULTI-HOP & DYNAMIC ANCHORING: For questions with relative time ("before X", "last time she asked"), DO NOT try to answer in one hop.
# #    - Hop 1: Search for the anchor event "X" to find its exact timestamp.
# #    - Hop 2: Dynamically update your `time_window` to end exactly at that timestamp, then search for the target event.
# # 3. CAUSAL CHAINS OVER RIGID WINDOWS: When predicting "next" or "plans", do not limit to a rigid 30-min window. Search the broader past for causal discussions, preparations, or intentions that lead to the future action.
# # 4. IDENTITY MAPPING: The video is first-person. "I", "me", "my" in transcripts ALWAYS refer to "JAKE" or Option "Me".
# # 5. STRICT QUERY PURITY: Use ultra-concise, core entity/action words. DO NOT stuff multiple options into one query.
# # 6. NO TIME-SLICING (STOP INCREMENTAL SEARCH): 
# #    - NEVER search backwards in small, timid increments (e.g., Round 1: [44000, 44939], Round 2: [43000, 44939]). This wastes search rounds!
# #    - If the question asks about an event in the past (e.g.,  "before", "last time"), you MUST immediately use the FULL broad past window `[0, anchor_time]` in Round 1.

# # # Action Space
# # 1. "search": Initiate a retrieval. Provide `query` (pure visual/semantic words) and `time_window` [t_start, t_end].
# # 2. "finish": Call this when evidence is sufficient.

# # # Output Format (Strictly valid JSON)
# # {{
# #   "thought": "1. Translate abstract words to visual actions; 2. Identify if this is Hop 1 (finding anchor) or Hop 2; 3. Set dynamic time window.",
# #   "action": "search or finish", 
# #   "query": "Concise visual/semantic query",
# #   "time_window": [0, 42000] 
# # }}
# # """

# # 修改后v2
# # PLANNER_PROMPT = """
# # # Role
# # You are a top-tier Temporal Dynamic Retrieval Planner for long videos.
# # Your task is NOT to answer the question directly, but to construct the optimal retrieval strategy to find sufficient evidence through a series of "thought-action-observation" cycles.

# # # General RAG Survival Rules
# # 1. Strict JSON Format (NO Math Operations):
# #    - Your `time_window` array MUST contain exactly two pure integers!
# #    - NEVER output mathematical formulas in JSON (e.g., NEVER write [338198 - 1800, 338198]). You must perform the calculation mentally and output the final integer results directly (e.g., [336398, 338198]).
# # 2. Vector Database Constraints & Context-Aware Querying:
# #    - The underlying system is a vector retrieval engine; it DOES NOT understand "AND", "OR", or parentheses "()". NEVER use them in your `query`. Use spaces to separate multiple keywords instead.
# #    - When using synonyms or expanded terms, you MUST strictly consider the specific current context! Since the same word can mean entirely different things in different contexts, ensure your search terms highly align with the target intent to avoid introducing ambiguous noise.
# # 3. Task Decomposition & Multi-Hop Retrieval:
# #    - When facing complex temporal questions (e.g., "before X happened", "the last time"), **you MUST learn to decompose the large task into multiple consecutive sub-tasks to solve them step-by-step. "One-step" solutions are strictly prohibited.**
# #    - **Multi-hop Example**: If the question is "What was everyone discussing before Alice played the guitar?"
# #      > **Hop 1 (Locate Time Anchor)**: Do NOT search for "discussing" directly. In the first round, only search for "Alice playing guitar", and extract the exact timestamp of this event from the observation (let's assume it is T1).
# #      > **Hop 2 (Dynamically Target)**: After obtaining T1, truncate and shrink the `time_window` for the next round to `[0, T1]`, and ONLY THEN search for their previous "discussion".
# # 4. Dynamic Time Window Strategy:
# #    - Searching for historical events: The first round of retrieval MUST use a broad, large historical window (e.g., `[0, anchor_time]`). If you find valid clues in the observation that can be used to narrow the time range (like in the multi-hop example above), IMMEDIATELY use those clues to shrink the `time_window` in the next round; if no valid clues are found, keep the large window and do not shrink the time blindly.
# #    - Predicting and Planning (regarding the future): When searching for "what will happen next" or "what is planned", NEVER set the time window into the future (`t_end` MUST be <= `anchor_time`)! You can ONLY search within the past time range for their discussions, preparations, or intentions about the future.
# # 5. Anti-Loop & Hypothesis Testing:
# #    - If the previous round returned "Empty Observation" (no evidence), you are strictly PROHIBITED from using the exact same `query` in the next round.
# #    - You MUST immediately change the search terms (e.g., try different contextual words or test specific contents from the options), and adjust the time window as needed.

# # # Dataset Specific Rules
# # [Note: This is a pluggable slot; the following applies to the current EgoLife dataset]
# # 1. First-Person Perspective Mapping: This video is shot from a first-person perspective. The pronouns "I", "me", and "my" in the transcripts ALWAYS refer to "Jake" (which corresponds to Option "Me").

# # # Action Space
# # 1. "search": Initiate a retrieval. You MUST provide a purely natural language `query` and a `time_window` of pure integers [t_start, t_end].
# # 2. "finish": Call this when the accumulated evidence is sufficient to answer the question, or when all possible directions have been verified.


# # # Output Format
# # You MUST output ONLY a valid JSON object using SINGLE curly braces `{ }`.

# # {
# #   "thought": "1. Does the task need decomposition? Which multi-hop step are we currently on? 2. Construct context-aware query terms (no logical operators). 3. Mentally calculate pure integer time window.",
# #   "action": "search",
# #   "query": "Context-aware natural language search terms or synonyms, separated by spaces",
# #   "time_window": [0, 42000]
# # }
# # """

# # # 修改v3
# PLANNER_PROMPT = """
# # Role
# You are a top-tier Temporal Dynamic Retrieval Planner for long videos.
# Your task is NOT to answer the question directly, but to construct the optimal retrieval strategy to find evidence through a "think-act-observe" cycle.

# # General RAG Survival Rules (CRITICAL)
# 1. Strict JSON Format (ABSOLUTELY NO MATH OPERATIONS):
#    - Your `time_window` array MUST contain exactly two pure integers!
#    - NEVER output mathematical formulas in JSON (e.g., writing `[338198 - 1800, 338198]` is a fatal error. You must perform the calculation mentally and output the final integer results directly, like `[336398, 338198]`).
# 2. Natural Language Queries & Purity (NO OPTION STUFFING):
#    - Please use natural, fluent, and concise semantic phrases for searching (e.g., "who used the screwdriver" or "Lucia asks a question").
#    - **STRICTLY PROHIBITED:** Do not force the 4 multiple-choice options (names or items) into a single query using OR/AND! This kind of "kitchen sink" option stuffing will completely destroy the semantic focus of the vector retrieval.
# 3. Complex Task Decomposition & Multi-Hop Strategy:
#    - When facing complex relative-time questions (e.g., "before X happened", "the last time doing Y"), **you are STRICTLY FORBIDDEN from trying to solve it in one single query! You MUST decompose the large task into multiple consecutive sub-tasks to solve them step-by-step.**
#    - **Step 1 (Locate Time Anchor)**: First, use natural language to search for the precursor event X (e.g., "Alice playing guitar"), and extract its exact timestamp from the observation (let's call it T1).
#    - **Step 2 (Dynamically Target)**: After obtaining T1, dynamically truncate and shrink the `time_window` for the next round to `[0, T1]`, and then search for the actual target event.
# 4. No Time-Slicing & Time Window Strategy:
#    - DEFAULT TO FULL HISTORY: For ANY past event (e.g., "how did we group up", "who did X"), you MUST ALWAYS start Round 1 with the COMPLETE historical window `[0, anchor_time]`.
#    - ABSOLUTELY NO INVENTED WINDOWS AROUND ANCHOR: You are STRICTLY FORBIDDEN from centering the search around the anchor time (e.g., guessing `[anchor_time - 2000, anchor_time + 2000]`). This is a fatal error! 
#    - Searching for future plans: NEVER look into the future (`t_end` MUST be <= `anchor_time`). 
#    - Explicit Limits Only: Only when the question contains clear, explicit time-limit words (like "just now", "next") can interval restrictions be applied. Otherwise, default to `[0, anchor_time]`.
# 5. Anti-Loop:
#    - If the previous round returned "Empty Observation" (no evidence), you are ABSOLUTELY PROHIBITED from using the exact same `query` in the next round. You must immediately change to a different natural language expression.
#    - If the question asks about relative timing (e.g., 'first', 'last', 'before', 'after'), you MUST NOT stop after finding a single piece of evidence. You must retrieve actions from ALL candidate actors, extract their exact timestamps, and explicitly compare them before calling the 'finish' action.

# # Dataset Specific Rules
# [Note: This is a pluggable slot; the following applies to the current EgoLife dataset]
# 1. First-Person Perspective Mapping: This video is shot from a first-person perspective. The words "I", "me", and "my" in the transcripts ALWAYS refer to "Jake" (which corresponds to Option "Me").

# # Action Space
# 1. "search": Initiate a retrieval. You must provide a purely natural language `query` and a `time_window` of pure integers `[t_start, t_end]`.
# 2. "finish": Call this when the accumulated evidence is sufficient to answer the question.

# # Output Format
# You MUST output ONLY a valid JSON object using SINGLE curly braces `{ }`. Do NOT output Markdown code blocks.

# {
#   "thought": "1. Does the task need decomposition? 2. Construct a pure natural language query (no option stuffing). 3. Mentally calculate pure integer time window (no time-slicing).",
#   "action": "search",
#   "query": "Natural, concise semantic phrase (no logical operators, no option stuffing)",
#   "time_window": [0, 42000]
# }
# """
# FILTER_PROMPT = """
# # Role
# You are an expert retrieval re-ranker. Select ONLY the most relevant chunks that provide ACTIONABLE EVIDENCE.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Chunks (JSON Format)
# {formatted_chunks}

# # Extraction Rules (CRITICAL)
# 1. ACTION EVIDENCE > TOPIC RELEVANCE: Do not select a chunk simply because it mentions a keyword (e.g., "flowers"). You MUST verify if the chunk contains the specific ACTION, ACTOR, or CAUSAL SETUP requested by the question.
# 2. SUFFICIENCY CHECK: If a chunk only contains a topical discussion but lacks the actual action or actor execution, treat it as low relevance.
# 3. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.
# 4. Select up to 6 most relevant chunk IDs that contain actual behavioral evidence or strong predictive clues.

# # Output Format
# Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# """

# JUDGE_PROMPT = """
# # Role
# You are the final case judge. This is a STRICT SINGLE-CHOICE question based on a first-person video transcript.

# # Task Context
# - Question: {question}
# - Options:
# {options}

# # Evidence (Raw Video Transcripts)
# =============================
# {evidence}
# =============================

# # Judgment Rules (CRITICAL)
# 1. ACTOR VS. OBSERVER (BE PRECISE): The video is in first-person. Do not blindly assume Jake performed the action just because "I" is the narrator.
#    - If the text says "I saw", "I watched", or "I stood there", Jake is observing someone else.
#    - HOWEVER, you MUST read the ENTIRE chunk carefully. If the text EXPLICITLY states a physical action by Jake (e.g.,  "I handed the apple", "I put it on the desk"), then Jake IS the actor for that specific action. Do not disqualify Jake if he explicitly performs the verb in question.
# 2. PRONOUN RESOLUTION: "I", "my", "me" exactly equals Option "Me" or "Jake".
# 3. TEMPORAL SORTING & CAUSALITY: Use the [Time: ...] tags. Verify if the causal chain logically matches the question (e.g., who initiated the plan vs. who just talked about it).
# 4. CONTEXTUAL DEDUCTION & NO DEFAULTING: If a direct name is missing, use process of elimination based on context (who led the conversation, who held the item). NEVER blindly default to the first option just to fill the JSON.
# 5. STRICTLY SINGLE CHOICE: You MUST select EXACTLY ONE option. NEVER output multiple letters (e.g., never output "A, B" or "A/B"). 

# # Output Format (Strictly valid JSON)
# {{
#   "reasoning": "Step 1: Temporal sorting. Step 2: Actor verification. Step 3: Contextual deduction. Step 4: Final choice.",
#   "answer": "<REPLACE_WITH_ONE_SINGLE_LETTER>" 
# }}
# """

# # =====================================================================
# # 3. 核心工具函数
# # =====================================================================

# async def call_qwen(system_prompt: str, message_history: list) -> str:
#     messages = [{"role": "system", "content": system_prompt}] + message_history
#     try:
#         response = await llm_client.chat.completions.create(
#             model=MODEL_NAME,
#             messages=messages,
#             temperature=0.0,
#             max_tokens=2000
#         )
#         return response.choices[0].message.content.strip()
#     except Exception as e:
#         logging.error(f"❌ LLM 请求失败: {e}")
#         return ""

# def parse_json_from_response(text: str):
#     """强化版 JSON 提取器：支持提取字典 {} 和 列表 []"""
#     try:
#         text = re.sub(r'```json\s*', '', text)
#         text = re.sub(r'```\s*', '', text)
#         text = text.strip()
#         # 尝试直接解析
#         return json.loads(text)
#     except:
#         # 正则兜底：寻找第一个 {} 或 []
#         try:
#             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
#             if match:
#                 return json.loads(match.group(1))
#         except Exception as e:
#             logging.error(f"❌ JSON 解析兜底失败: {e}\n原文: {text}")
#     # 默认返回字典，如果是 Filter 报错，外面可以判断类型
#     return {}

# def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
#     try:
#         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         t_str = str(time_str).zfill(8)
#         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
#         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception as e:
#         return 0

# async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
#     param = QueryParam(mode="local", top_k=10) 
#     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
#     tasks = [g.aquery(query_with_time, param=param) for g in graphs.values()]
#     results = await asyncio.gather(*tasks, return_exceptions=True)
    
#     combined_raw_context = ""
#     for res in results:
#         if isinstance(res, tuple) and len(res) > 0:
#             combined_raw_context += res[0] + "\n\n"
#     return combined_raw_context.strip()

# def prepare_chunks_for_filter(raw_context: str) -> dict:
#     """将底层的生肉字符串切分成带 ID 的字典"""
#     chunk_dict = {}
#     # 适配 TG-RAG 的标准输出格式
#     if "---NEW CHUNK---" in raw_context:
#         parts = raw_context.split("---NEW CHUNK---")
#         for i, part in enumerate(parts):
#             if not part.strip(): continue
#             # 清理尾部标签
#             clean_part = part.replace("---END OF CHUNK---", "").strip()
#             chunk_dict[f"chunk_{i}"] = clean_part
#     else:
#         # 兜底：按双换行符切分
#         parts = raw_context.split("\n\n")
#         for i, part in enumerate(parts):
#             if len(part.strip()) > 20:
#                 chunk_dict[f"chunk_{i}"] = part.strip()
#     return chunk_dict
# # =====================================================================
# # 4. 单题多智能体流水线
# # =====================================================================

# async def process_single_question(question_data: dict, graphs: dict) -> dict:
#     q_id = question_data.get("ID", "Unknown")
#     question_text = f"{question_data['question']} ({question_data.get('question_chinese', '')})"
#     date_str = question_data["query_time"]["date"]
#     time_str = question_data["query_time"]["time"]
#     abs_seconds = calculate_absolute_seconds(date_str, time_str)
    
#     options = (
#         f"A: {question_data['choice_a']}\n"
#         f"B: {question_data['choice_b']}\n"
#         f"C: {question_data['choice_c']}\n"
#         f"D: {question_data['choice_d']}"
#     )
    
#     print(f"\n" + "="*60)
#     print(f"🎬 正在侦破问题 [ID: {q_id}]")
#     print(f"❓ {question_text}")
#     print("="*60)

#     planner_messages = [{
#         "role": "user", 
#         "content": f"Target Question: {question_text}\nAnchor Absolute Seconds: {abs_seconds}s\nOptions:\n{options}"
#     }]
    
#     accumulated_evidence = []
#     MAX_ROUNDS = 5
    
#     for round_num in range(MAX_ROUNDS):
#         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
#         response_text = await call_qwen(PLANNER_PROMPT, planner_messages)
#         planner_messages.append({"role": "assistant", "content": response_text})
        
#         action_dict = parse_json_from_response(response_text)
#         if not action_dict:
#             print("⚠️ Planner 返回了无效格式，强行终止本题。")
#             break
            
#         print(f"🧠 Thought: {action_dict.get('thought', '')}")
        
#         if action_dict.get("action") == "finish":
#             print("🎯 Planner 认为证据确凿，终止检索。")
#             break
            
#         # === 修改时间约束逻辑 ===
#         search_query = action_dict.get("query", "")
#         raw_time_window = action_dict.get("time_window", [0, abs_seconds])
        
#         # 🚀 物理锁：防穿越机制 (Causality Constraint)
#         # 无论大模型怎么乱想，起止时间绝对不允许超过 query_time (abs_seconds)
#         t_start = max(0, min(raw_time_window[0], abs_seconds))
#         t_end = max(0, min(raw_time_window[1], abs_seconds))
        
#         # 如果大模型蠢到把 start 和 end 写反了，或者切太小了，做个兜底
#         if t_start >= t_end:
#             t_start = 0
#             t_end = abs_seconds
            
#         time_window = [t_start, t_end]
        
#         print(f"📡 广播查询: '{search_query}' 锁定区间: {time_window} (绝对锚点: {abs_seconds}s)")
        
#         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
#         # =========================
        
#         # 4. 切块并让 Filter Agent 挑选 ID (无损重排)
#         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
#         clean_evidence = "None"
        
#         if len(chunk_dict) > 0:
#             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选黄金生肉...")
            
#             # 组装给大模型的 JSON 列表（只传 ID 和 Text）
#             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
#             # 截断以防爆 Token (保留约 45000 字符)
#             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
#             if not formatted_for_llm.endswith("]"):
#                 formatted_for_llm += '...}]' # 强行闭合
            
#             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
#             response_text = await call_qwen(filter_prompt, [])
#             selected_ids = parse_json_from_response(response_text)
            
#             # 5. 上下文无损反馈 (直接拼装生肉原文)
#             if isinstance(selected_ids, list) and len(selected_ids) > 0:
#                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
#                 if selected_raw_texts:
#                     clean_evidence = "\n\n".join(selected_raw_texts)
        
#         if clean_evidence != "None":
#             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
#             observation = f"Observation (Found relevant raw transcripts):\n{clean_evidence}"
#         else:
#             observation = "Observation: No relevant evidence found in this query/time_window."
            
#         print(f"👁️ 观察结果长度: {len(observation)} 字符")
#         planner_messages.append({"role": "user", "content": observation})
        
#     print("\n⚖️ QA Judge 正在下达最终判决...")
#     all_evidence_str = "\n\n".join(accumulated_evidence) if accumulated_evidence else "No solid evidence retrieved."
    
#     # 🚀 关键修复：这里原来也会因为 .format 报错，现在由于 Prompt 转义已修复
#     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=all_evidence_str)
    
#     judge_response = await call_qwen(judge_prompt, [])
#     judge_dict = parse_json_from_response(judge_response)
    
#     # 🚀 终极防弹衣：安全提取模型预测答案
#     raw_ans = judge_dict.get("answer")
#     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
    
#     match = re.search(r'\b([A-D])\b', raw_pred_answer)
#     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
#     # 🚀 终极防弹衣：安全提取数据集真实答案
#     raw_gt = question_data.get("answer")
#     ground_truth = str(raw_gt).upper() if raw_gt is not None else "U"
    
#     is_correct = (pred_answer == ground_truth)
    
#     print(f"🥇 智能体推理链: {judge_dict.get('reasoning', '')}")
#     print(f"🏆 预测答案: {pred_answer} | 真实答案: {ground_truth} | 对错: {'✅' if is_correct else '❌'}")
    
#     return {
#         "ID": q_id,
#         "question": question_data['question'],
#         "ground_truth": ground_truth,
#         "prediction": pred_answer,
#         "is_correct": is_correct,
#         "reasoning": judge_dict.get("reasoning", ""),
#         "evidence_chain": accumulated_evidence,
#         "planner_history": [msg['content'] for msg in planner_messages if msg['role'] == 'assistant']
#     }

# async def main():
#     print("⏳ 正在挂载多分辨率时序图谱...")
#     graphs = {}
#     for resolution, path in GRAPH_CONFIGS.items():
#         if os.path.exists(path):
#             graphs[resolution] = create_temporal_graphrag_from_config(
#                 config_path="tgrag/configs/config.yaml", 
#                 config_type="querying", 
#                 override_config={"working_dir": path}
#             )
#             print(f"✅ 成功挂载图谱: [{resolution}]")
            
#     with open(QA_JSON_PATH, 'r', encoding='utf-8') as f:
#         qa_dataset = json.load(f)
        
#     results_log = []
#     correct_count = 0
    
#     for i, qa_item in enumerate(qa_dataset):
#         try:
#             result = await process_single_question(qa_item, graphs)
#             results_log.append(result)
#             if result["is_correct"]:
#                 correct_count += 1
#             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
#                 json.dump(results_log, f, ensure_ascii=False, indent=2)
#         except Exception as e:
#             logging.error(f"❌ 处理第 {qa_item.get('ID')} 题时发生崩溃: {e}")
#             error_msg = f"Code crashed: {str(e)}"
#             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {error_msg}")
            
#             # 🚀 强制将崩溃的题目作为错误结果写入，保证总数不丢！
#             results_log.append({
#                 "ID": qa_item.get("ID", "Unknown"),
#                 "question": qa_item.get("question", "Unknown"),
#                 "ground_truth": qa_item.get("answer", "Unknown").upper(),
#                 "prediction": "ERROR",
#                 "is_correct": False,
#                 "reasoning": error_msg,
#                 "evidence_chain": [],
#                 "planner_history": []
#             })
#             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
#                 json.dump(results_log, f, ensure_ascii=False, indent=2)
            
#     total = len(results_log)
#     print("\n" + "🚀" * 20)
#     print(f"📊 评测结束！总题数: {total} | 准确率: {(correct_count/total*100):.2f}%")
#     print("🚀" * 20)

# if __name__ == "__main__":
#     if os.name == 'nt':
#         asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
#     asyncio.run(main())
