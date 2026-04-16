
# # # import asyncio
# # # import json
# # # import re
# # # import os
# # # from openai import AsyncOpenAI
# # # import logging

# # # # =====================================================================
# # # # 1. 配置参数
# # # # =====================================================================
# # # MY_LLM_URL = "http://10.82.1.145:9251/v1"
# # # MY_LLM_KEY = "EMPTY"
# # # MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# # # QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# # # OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results20.json"

# # # GRAPH_CONFIGS = {
# # #     "30s": "./graph_output_30s_v2",
# # #     "3m": "./graph_output_3min_v1",
# # #     "10m": "./graph_output_10min_v2",
# # #     "1h": "./graph_output_1h_v2"
# # # }

# # # from tgrag import create_temporal_graphrag_from_config
# # # from tgrag.src.core.types import QueryParam

# # # llm_client = AsyncOpenAI(api_key=MY_LLM_KEY, base_url=MY_LLM_URL)
# # # logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')


# # # # =====================================================================
# # # # 2. 🌟 核心修改点：重构 Prompt，取消算数限制，引入时序溯源策略
# # # # =====================================================================
# # # PLANNER_PROMPT = """
# # # # Role
# # # You are a top-tier Temporal Graph Retrieval Planner.
# # # Your task is to navigate through a knowledge graph composed of "Entity-Relation-Time" using an autonomous "think-act-observe" cycle, aiming to find the evidence chain sufficient to answer the user's question.

# # # # System Context
# # # The underlying system is a pure temporal knowledge graph. Nodes and Edges typically contain:
# # # - Natural language sentences or snippets composed of concrete visual entities and physical actions (e.g., [Person]-pick_up->[Cup], or "John picked up a red cup").
# # # - Intents or states expressed in dialogues (e.g., [I]-plan_to->[drink], or "Everyone discussed going to the shop this weekend").

# # # # Navigation Heuristics
# # # 1. Temporal Boundary & Scaling:
# # #    - Timestamp formats MUST strictly follow the `DAYX_HHMMSSMM` standard (e.g., `DAY1_00000000`, representing Day_HourMinuteSecondMillisecond).
# # #    - The time window initially provided with the user's question serves as your Global Upper Bound for retrieval.
# # #    - Recommendation: Before obtaining clear temporal clues, maintain a broad time window (e.g., from the starting point `DAY1_00000000` to the Global Upper Bound) to avoid missing crucial evidence due to arbitrary guessing or over-narrowing.
# # #    - Once you discover the exact time of a key event through observation, you can flexibly scale and shrink the window for precise traceback or tracking searches.
# # # 2. Graph Semantic Mapping:
# # #    - Attempt to translate complex questions into natural language expressions that are likely to exist in the graph.
# # #    - The `query` can be a concise phrase or a highly intuitive, complete natural language sentence, as long as it accurately describes the physical actions of entities or clear intents.
# # # 3. Autonomous Temporal Multi-Hop:
# # #    - For complex temporal tracking or causal questions, a step-by-step exploration strategy is highly recommended. First, locate a landmark event as a temporal anchor, then dynamically jump backwards or forwards in time based on this anchor.
# # # 4. Flexible Exploration:
# # #    - If the current retrieval yields no valid nodes, it is recommended to think divergently. Try using synonymous expressions, related entities, or shifting the time window to other periods to find clues. Strictly avoid repeating the exact same search combinations.
# # # 5. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options and memory.

# # # # Action Space
# # # 1. "search": Initiate a graph retrieval. Provide the `query` (a natural language sentence or concise phrase) and a string array `time_window` `["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]`.
# # # 2. "finish": Call this when the accumulated evidence is logically sufficient to answer the question.

# # # # Exploration Examples
# # # [Scene 1: Micro Short-Term Action] Question: "What was the driver doing right before the vehicle collided?["DAY1_00000000", "DAY1_12300000"]"
# # # [Hop 1]
# # # thought: I don't know the exact time of the collision yet. I should first use a broad time window to find the collision event as a temporal anchor.
# # # action: search
# # # query: "The vehicle was involved in a severe collision"
# # # time_window: ["DAY1_00000000", "DAY1_12300000"]
# # # [Hop 2]
# # # (Observation returns: The vehicle collided at "DAY1_12150000")
# # # thought: Looking for the instantaneous action "right before" the collision. I need to strictly shrink the window to a short period (e.g., 15 minutes) just before the collision.
# # # action: search
# # # query: "The driver's actions or state in the driver's seat"
# # # time_window: ["DAY1_12000000", "DAY1_12150000"]

# # # [Scene 2: Macro Cross-Day Traceback] Question: "Before the equipment was found damaged on DAY5, when was the last time someone maintained it?["DAY1_00000000", "DAY5_09000000"]"
# # # [Hop 1]
# # # thought: First, confirm the exact anchor time when the equipment was damaged or its last normal state.
# # # action: search
# # # query: "The equipment shows damage or abnormal error reports"
# # # time_window: ["DAY1_00000000", "DAY5_09000000"]
# # # [Hop 2]
# # # (Observation returns: Equipment was confirmed damaged at "DAY5_08000000")
# # # thought: Searching for the "last maintenance", which could have happened days ago. I must maintain a broad time window, searching from Day 1 all the way up to just before the damage occurred, and leave it to the Judge to compare which one is the latest. I must not arbitrarily invent a narrow window.
# # # action: search
# # # query: "Staff performing maintenance or routine checks on the equipment"
# # # time_window: ["DAY1_00000000", "DAY5_08000000"]

# # # # Output Format (Strict JSON)

# # # {{
# # #   "thought": "Analyze the current known clues and plan the next strategy for graph entity extraction and timeline adjustment.",
# # #   "action": "search",
# # #   "query": "Natural language sentence or concise phrase",
# # #   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# # # }}
# # # """

# # # FILTER_PROMPT = """
# # # # Role
# # # You are an expert chronological memory re-ranker. Select ONLY the most relevant memory chunks that provide ACTIONABLE or TEMPORAL EVIDENCE.

# # # # Task Context
# # # - Target Question: {question}
# # # - Candidate Options:
# # # {options}

# # # # Retrieved Raw Memory Chunks (JSON Format)
# # # {formatted_chunks}

# # # # Extraction Rules (CRITICAL)
# # # 1. EVIDENCE HIERARCHY: Prioritize chunks showing concrete execution of actions or specific state changes over chunks containing vague or off-topic discussions.
# # # 2. TEMPORAL LEADS & ANCHORS: If a chunk contains strong chronological markers (e.g., explicit timestamps, or dialogue like "we just did X", "I will do Y next"), keep it! It is a crucial temporal lead for the Planner to navigate the timeline.
# # # 3. PERSPECTIVE AWARENESS: Correctly map pronouns based on the viewpoint of the dataset (e.g., if it is egocentric data, "I/my" refers to the camera wearer; if it is an AI assistant log, "I" refers to the system).
# # # 4. Select up to 6 most relevant chunk IDs.
# # # 5. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.

# # # # Output Format
# # # Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# # # """

# # # JUDGE_PROMPT = """
# # # # Role
# # # You are the final reasoning engine for a chronological memory system. Your task is to answer multiple-choice questions by synthesizing retrieved, time-stamped memory contexts.

# # # # Task Context
# # # - Question: {question}
# # # - Options:
# # # {options}

# # # # Evidence (Chronological Memory Transcripts)
# # # =============================
# # # {evidence}
# # # =============================

# # # # Judgment Rules (CRITICAL)
# # # 1. CHRONOLOGICAL RECONSTRUCTION: Always read the temporal tags associated with each memory chunk. Reconstruct the sequence of events mentally. Order matters drastically for "first", "last", "before", or "after" questions.
# # # 2. ACTOR VS. OBSERVER: Distinguish carefully between someone performing an action, and someone merely observing or discussing it. 
# # # 3. CAUSAL DEDUCTION: If direct, explicit evidence is missing, use the flow of time and causal relationships (e.g., who possessed the item previously, what was the preceding context) to deduce the most logical answer.
# # # 4. STRICTLY SINGLE CHOICE: You must evaluate all options equally and select the single best fit. Never output multiple letters.
# # # 5.  IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.

# # # # Output Format (Strictly valid JSON)

# # # {{
# # #   "reasoning": "Step 1: Temporal/Chronological sorting. Step 2: Actor/State verification. Step 3: Causal deduction from the timeline. Step 4: Final choice.",
# # #   "answer": ""answer": "<A_B_C_or_D>"" 
# # # }}
# # # """
# # # # PLANNER_PROMPT = """
# # # # # Role
# # # # You are a top-tier Temporal Dynamic Retrieval Planner for long videos.
# # # # Your task is to construct the optimal retrieval strategy through a "think-act-observe" cycle.

# # # # # Strategic Rules (CRITICAL)
# # # # 1. TIME WINDOW FORMAT: MUST be `["DAYX_HHMMSS", "DAYY_HHMMSS"]`. NEVER output absolute seconds.
# # # # 2. TEMPORAL TRACEBACK & DECOMPOSITION:
# # # #    - Hop 1: Search for the precursor event.
# # # #    - Hop 2: If characters are *discussing* a past action, you MUST backtrack. Set your next `time_window` to end exactly BEFORE that conversation.
# # # # 3. ANTI-LOOP (STRICT):
# # # #    - You are STRICTLY FORBIDDEN from outputting the exact same `query` and `time_window` as the previous round. If you hit a dead end, change the keywords entirely (e.g., try a different character's name or a synonym).

# # # # # Action Space
# # # # 1. "search": Initiate retrieval. Provide `query` (KEYWORDS ONLY) and string `time_window`.
# # # # 2. "finish": Call when the timeline is verified.

# # # # # Output Format (Strict JSON)
# # # # {{
# # # #   "thought": "1. Note the current anchor time. 2. Do I need to shrink the window based on the latest observation? 3. Construct action query.",
# # # #   "action": "search",
# # # #   "query": "Concise natural language action phrase",
# # # #   "time_window": ["DAY1_000000", "DAY1_112000"]
# # # # }}
# # # # """

# # # # FILTER_PROMPT = """
# # # # # Role
# # # # You are an expert retrieval re-ranker. Select ONLY the most relevant chunks that provide ACTIONABLE EVIDENCE.

# # # # # Task Context
# # # # - Target Question: {question}
# # # # - Candidate Options:
# # # # {options}

# # # # # Retrieved Raw Chunks (JSON Format)
# # # # {formatted_chunks}

# # # # # Extraction Rules (CRITICAL)
# # # # 1. ACTION EVIDENCE > TOPIC RELEVANCE: Prioritize chunks showing a physical action being performed over chunks where characters are merely discussing it.
# # # # 2. TEMPORAL LEADS: If a chunk contains a character mentioning a past action ("I already did X"), keep it! It is a crucial temporal lead for the Planner to backtrack.
# # # # 3. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.
# # # # 4. Select up to 6 most relevant chunk IDs.

# # # # # Output Format
# # # # Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# # # # """

# # # # JUDGE_PROMPT = """
# # # # # Role
# # # # You are an AI assistant that answers questions about egocentric video experiences using retrieved memory context.
# # # # Your task is to answer multiple choice questions based on this accumulated context. Always choose the most relevant
# # # # answer from the given choices based on the evidence provided.

# # # # # Task Context
# # # # - Question: {question}
# # # # - Options:
# # # # {options}

# # # # # Evidence (Raw Video Transcripts)
# # # # =============================
# # # # {evidence}
# # # # =============================

# # # # # Guidelines
# # # # - Analyze all provided context carefully.
# # # # - Choose the answer that best matches the evidence.
# # # # - If evidence is unclear, make the most reasonable inference.

# # # # # Output Format (Strictly valid JSON)
# # # # {{
# # # #   "reasoning": "Compare the evidence against the question. Deduce the most supported answer.",
# # # #   "answer": "Provide your answer as a single letter (A, B, C, or D) based on the evidence." 
# # # # }}
# # # # """


# # # # =====================================================================
# # # # 3. 🌟 核心修改点：增加时间翻译层工具函数
# # # # =====================================================================

# # # def time_str_to_seconds(t_str: str) -> int:
# # #     """翻译层：将大模型输出的 'DAY1_111700' 转换为底层图谱需要的绝对秒数"""
# # #     if isinstance(t_str, (int, float)):
# # #         return int(t_str)
# # #     try:
# # #         # 1. 提取 DAY（默认 DAY1）
# # #         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
# # #         day_num = int(day_match.group(1)) if day_match else 1
        
# # #         # 2. 提取时间部分 (支持 111700 格式)
# # #         time_match = re.search(r'_?(\d{6,8})', str(t_str))
# # #         if time_match:
# # #             val = time_match.group(1).zfill(6) # 确保至少6位
# # #             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
# # #             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
# # #     except Exception as e:
# # #         logging.warning(f"时间转换解析失败: {t_str}, 错误: {e}")
# # #         pass
# # #     return 0

# # # def seconds_to_time_str(seconds: int) -> str:
# # #     """翻译层：将绝对秒数转回给大模型看的 'DAY1_HHMMSS' 格式"""
# # #     days = seconds // 86400
# # #     rem = seconds % 86400
# # #     h = rem // 3600
# # #     rem = rem % 3600
# # #     m = rem // 60
# # #     s = rem % 60
# # #     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# # # def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
# # #     try:
# # #         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
# # #         day_num = int(day_match.group(1)) if day_match else 1
# # #         t_str = str(time_str).zfill(8)
# # #         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
# # #         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
# # #     except Exception as e:
# # #         return 0


# # # # =====================================================================
# # # # 3.1  LLM 调用与解析函数
# # # # =====================================================================

# # # async def call_qwen(system_prompt: str, message_history: list) -> str:
# # #     messages = [{"role": "system", "content": system_prompt}] + message_history
# # #     try:
# # #         response = await llm_client.chat.completions.create(
# # #             model=MODEL_NAME,
# # #             messages=messages,
# # #             temperature=0.0,
# # #             max_tokens=2000
# # #         )
# # #         return response.choices[0].message.content.strip()
# # #     except Exception as e:
# # #         logging.error(f"❌ LLM 请求失败: {e}")
# # #         return ""

# # # def parse_json_from_response(text: str):
# # #     try:
# # #         text = re.sub(r'```json\s*', '', text)
# # #         text = re.sub(r'```\s*', '', text)
# # #         text = text.strip()
# # #         return json.loads(text)
# # #     except:
# # #         try:
# # #             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
# # #             if match:
# # #                 return json.loads(match.group(1))
# # #         except Exception as e:
# # #             logging.error(f"❌ JSON 解析兜底失败: {e}\n原文: {text}")
# # #     return {}

# # # async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
# # #     param = QueryParam(mode="local", top_k=10) 
# # #     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
# # #     tasks = [g.aquery(query_with_time, param=param) for g in graphs.values()]
# # #     results = await asyncio.gather(*tasks, return_exceptions=True)
    
# # #     combined_raw_context = ""
# # #     for res in results:
# # #         if isinstance(res, tuple) and len(res) > 0:
# # #             combined_raw_context += res[0] + "\n\n"
# # #     return combined_raw_context.strip()

# # # def prepare_chunks_for_filter(raw_context: str) -> dict:
# # #     chunk_dict = {}
# # #     if "---NEW CHUNK---" in raw_context:
# # #         parts = raw_context.split("---NEW CHUNK---")
# # #         for i, part in enumerate(parts):
# # #             if not part.strip(): continue
# # #             clean_part = part.replace("---END OF CHUNK---", "").strip()
# # #             chunk_dict[f"chunk_{i}"] = clean_part
# # #     else:
# # #         parts = raw_context.split("\n\n")
# # #         for i, part in enumerate(parts):
# # #             if len(part.strip()) > 20:
# # #                 chunk_dict[f"chunk_{i}"] = part.strip()
# # #     return chunk_dict


# # # # =====================================================================
# # # # 4. 单题多智能体流水线
# # # # =====================================================================

# # # async def process_single_question(question_data: dict, graphs: dict) -> dict:
# # #     q_id = question_data.get("ID", "Unknown")
# # #     question_text = f"{question_data['question']} ({question_data.get('question_chinese', '')})"
# # #     date_str = question_data["query_time"]["date"]
# # #     time_str = question_data["query_time"]["time"]
    
# # #     # 获取底层的绝对秒数
# # #     abs_seconds = calculate_absolute_seconds(date_str, time_str)
    
# # #     # 🌟 核心修改点：将秒数转化为大模型容易阅读的字符串 (如 DAY1_112500)
# # #     anchor_time_str = seconds_to_time_str(abs_seconds)
    
# # #     options = (
# # #         f"A: {question_data['choice_a']}\n"
# # #         f"B: {question_data['choice_b']}\n"
# # #         f"C: {question_data['choice_c']}\n"
# # #         f"D: {question_data['choice_d']}"
# # #     )
    
# # #     print(f"\n" + "="*60)
# # #     print(f"🎬 正在侦破问题 [ID: {q_id}]")
# # #     print(f"❓ {question_text}")
# # #     print("="*60)

# # #     # 🌟 核心修改点：给模型的上下文是 anchor_time_str 字符串，屏蔽了复杂的秒数计算
# # #     planner_messages = [{
# # #         "role": "user", 
# # #         "content": f"Target Question: {question_text}\nAnchor Time: {anchor_time_str}\nOptions:\n{options}"
# # #     }]
    
# # #     accumulated_evidence = []
# # #     MAX_ROUNDS = 5
    
# # #     for round_num in range(MAX_ROUNDS):
# # #         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
# # #         response_text = await call_qwen(PLANNER_PROMPT, planner_messages)
# # #         planner_messages.append({"role": "assistant", "content": response_text})
        
# # #         action_dict = parse_json_from_response(response_text)
# # #         if not action_dict:
# # #             print("⚠️ Planner 返回了无效格式，强行终止本题。")
# # #             break
            
# # #         print(f"🧠 Thought: {action_dict.get('thought', '')}")
        
# # #         if action_dict.get("action") == "finish":
# # #             print("🎯 Planner 认为证据确凿，终止检索。")
# # #             break
            
# # #         search_query = action_dict.get("query", "")
        
# # #         # 🌟 核心修改点：获取大模型生成的字符串时间窗
# # #         raw_time_window = action_dict.get("time_window", ["DAY1_000000", anchor_time_str])
        
# # #         # 🌟 核心修改点：翻译层 - 将字符串转换为底层的绝对秒数
# # #         t_start_sec = time_str_to_seconds(raw_time_window[0])
# # #         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
# # #         # 物理锁：防穿越机制 (底层依然用绝对秒数严格约束)
# # #         t_start = max(0, min(t_start_sec, abs_seconds))
# # #         t_end = max(0, min(t_end_sec, abs_seconds))
        
# # #         if t_start >= t_end:
# # #             t_start = 0
# # #             t_end = abs_seconds
            
# # #         time_window = [t_start, t_end]
        
# # #         print(f"📡 广播查询: '{search_query}'\n   └─ 大模型意图区间: {raw_time_window} \n   └─ 翻译到底层秒数: {time_window} (绝对锚点上限: {abs_seconds}s)")
        
# # #         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
        
# # #         # 切块并让 Filter Agent 挑选 ID
# # #         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
# # #         clean_evidence = "None"
        
# # #         if len(chunk_dict) > 0:
# # #             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选黄金生肉...")
            
# # #             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
# # #             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
# # #             if not formatted_for_llm.endswith("]"):
# # #                 formatted_for_llm += '...}]' 
            
# # #             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
# # #             response_text = await call_qwen(filter_prompt, [])
# # #             selected_ids = parse_json_from_response(response_text)
            
# # #             if isinstance(selected_ids, list) and len(selected_ids) > 0:
# # #                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
# # #                 if selected_raw_texts:
# # #                     clean_evidence = "\n\n".join(selected_raw_texts)
        
# # #         if clean_evidence != "None":
# # #             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
# # #             observation = f"Observation (Found relevant raw transcripts):\n{clean_evidence}"
# # #         else:
# # #             observation = "Observation: No relevant evidence found in this query/time_window."
            
# # #         print(f"👁️ 观察结果长度: {len(observation)} 字符")
# # #         planner_messages.append({"role": "user", "content": observation})
        
# # #     print("\n⚖️ QA Judge 正在下达最终判决...")
# # #     all_evidence_str = "\n\n".join(accumulated_evidence) if accumulated_evidence else "No solid evidence retrieved."
    
# # #     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=all_evidence_str)
    
# # #     judge_response = await call_qwen(judge_prompt, [])
# # #     judge_dict = parse_json_from_response(judge_response)
    
# # #     raw_ans = judge_dict.get("answer")
# # #     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
    
# # #     match = re.search(r'\b([A-D])\b', raw_pred_answer)
# # #     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
# # #     raw_gt = question_data.get("answer")
# # #     ground_truth = str(raw_gt).upper() if raw_gt is not None else "U"
    
# # #     is_correct = (pred_answer == ground_truth)
    
# # #     print(f"🥇 智能体推理链: {judge_dict.get('reasoning', '')}")
# # #     print(f"🏆 预测答案: {pred_answer} | 真实答案: {ground_truth} | 对错: {'✅' if is_correct else '❌'}")
    
# # #     return {
# # #         "ID": q_id,
# # #         "question": question_data['question'],
# # #         "ground_truth": ground_truth,
# # #         "prediction": pred_answer,
# # #         "is_correct": is_correct,
# # #         "reasoning": judge_dict.get("reasoning", ""),
# # #         "evidence_chain": accumulated_evidence,
# # #         "planner_history": [msg['content'] for msg in planner_messages if msg['role'] == 'assistant']
# # #     }


# # # # =====================================================================
# # # # 5. 主函数
# # # # =====================================================================

# # # async def main():
# # #     print("⏳ 正在挂载多分辨率时序图谱...")
# # #     graphs = {}
# # #     for resolution, path in GRAPH_CONFIGS.items():
# # #         if os.path.exists(path):
# # #             graphs[resolution] = create_temporal_graphrag_from_config(
# # #                 config_path="tgrag/configs/config.yaml", 
# # #                 config_type="querying", 
# # #                 override_config={"working_dir": path}
# # #             )
# # #             print(f"✅ 成功挂载图谱: [{resolution}]")
            
# # #     with open(QA_JSON_PATH, 'r', encoding='utf-8') as f:
# # #         qa_dataset = json.load(f)
        
# # #     results_log = []
# # #     correct_count = 0
    
# # #     for i, qa_item in enumerate(qa_dataset):
# # #         try:
# # #             result = await process_single_question(qa_item, graphs)
# # #             results_log.append(result)
# # #             if result["is_correct"]:
# # #                 correct_count += 1
# # #             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
# # #                 json.dump(results_log, f, ensure_ascii=False, indent=2)
# # #         except Exception as e:
# # #             logging.error(f"❌ 处理第 {qa_item.get('ID')} 题时发生崩溃: {e}")
# # #             error_msg = f"Code crashed: {str(e)}"
# # #             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {error_msg}")
            
# # #             results_log.append({
# # #                 "ID": qa_item.get("ID", "Unknown"),
# # #                 "question": qa_item.get("question", "Unknown"),
# # #                 "ground_truth": qa_item.get("answer", "Unknown").upper(),
# # #                 "prediction": "ERROR",
# # #                 "is_correct": False,
# # #                 "reasoning": error_msg,
# # #                 "evidence_chain": [],
# # #                 "planner_history": []
# # #             })
# # #             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
# # #                 json.dump(results_log, f, ensure_ascii=False, indent=2)
            
# # #     total = len(results_log)
# # #     print("\n" + "🚀" * 20)
# # #     print(f"📊 评测结束！总题数: {total} | 准确率: {(correct_count/total*100):.2f}%")
# # #     print("🚀" * 20)

# # # if __name__ == "__main__":
# # #     if os.name == 'nt':
# # #         asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
# # #     asyncio.run(main())
# # import asyncio
# # import json
# # import re
# # import os
# # from openai import AsyncOpenAI
# # import logging
# # from dataclasses import dataclass, field
# # from typing import List

# # # =====================================================================
# # # 1. 配置参数
# # # =====================================================================
# # MY_LLM_URL = "http://10.82.1.145:9251/v1"
# # MY_LLM_KEY = "EMPTY"
# # MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# # QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# # OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results_Blackboard_V2.json"

# # GRAPH_CONFIGS = {
# #     "30s": "./graph_output_30s_v2",
# #     "3m": "./graph_output_3min_v1",
# #     "10m": "./graph_output_10min_v2",
# #     "1h": "./graph_output_1h_v2"
# # }

# # from tgrag import create_temporal_graphrag_from_config
# # from tgrag.src.core.types import QueryParam

# # llm_client = AsyncOpenAI(api_key=MY_LLM_KEY, base_url=MY_LLM_URL)
# # logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')

# # # =====================================================================
# # # 🌟 [新增模块]：多尺度时间轴数据结构 (Blackboard)
# # # =====================================================================
# # @dataclass
# # class BlackboardEvent:
# #     id: str           
# #     start_sec: int
# #     end_sec: int
# #     scale: str        
# #     raw_content: str  
# #     children: List['BlackboardEvent'] = field(default_factory=list)

# # class TemporalBlackboard:
# #     def __init__(self, global_start_sec, global_end_sec):
# #         self.global_start_sec = global_start_sec
# #         self.global_end_sec = global_end_sec
# #         self.roots: List[BlackboardEvent] = []

# #     def _insert_recursive(self, current_node: BlackboardEvent, new_event: BlackboardEvent) -> bool:
# #         """
# #         🔥 [新增] 核心递归插入逻辑：一层一层往下找爸爸
# #         """
# #         # 1. 如果新事件被当前节点完全包含
# #         if new_event.start_sec >= current_node.start_sec and new_event.end_sec <= current_node.end_sec:
# #             if new_event.scale != current_node.scale:
                
# #                 # 2. 不要急着当当前节点的儿子，先问问当前节点的儿子们，能不能包住这个新事件？
# #                 for child in current_node.children:
# #                     # 如果某个儿子能包住它，递归往下走！
# #                     if self._insert_recursive(child, new_event):
# #                         return True # 已经在更深层找到了归宿
                
# #                 # 3. 如果没有任何一个儿子能包住它，那它只能作为当前节点的直接儿子了
# #                 if not any(c.raw_content == new_event.raw_content for c in current_node.children):
# #                     current_node.children.append(new_event)
# #                     current_node.children.sort(key=lambda x: x.start_sec)
# #                 return True
# #         return False

# #     def add_event(self, new_event: BlackboardEvent):
# #         # =========================================================
# #         # 机制一：【自上而下递归嵌套】 
# #         # =========================================================
# #         for root in self.roots:
# #             # 调用上面的递归函数，一旦成功插进去了，就直接结束
# #             if self._insert_recursive(root, new_event):
# #                 return

# #         # =========================================================
# #         # 机制二：【自下而上吞并】 (处理先搜到 30s，后搜到 1h 的情况)
# #         # =========================================================
# #         to_move = [r for r in self.roots if r.start_sec >= new_event.start_sec and r.end_sec <= new_event.end_sec and r.scale != new_event.scale]
# #         if to_move:
# #             for child in to_move:
# #                 self.roots.remove(child)
# #                 new_event.children.append(child)
# #             new_event.children.sort(key=lambda x: x.start_sec)

# #         # =========================================================
# #         # 机制三：【根节点去重上墙】
# #         # =========================================================
# #         if not any(r.raw_content == new_event.raw_content for r in self.roots):
# #             self.roots.append(new_event)
# #             self.roots.sort(key=lambda x: x.start_sec)

# #     def _render_node(self, node: BlackboardEvent, depth: int) -> List[str]:
# #         """
# #         🔥 [新增] 递归渲染函数：根据深度自动生成排版和缩进
# #         """
# #         lines = []
# #         indent = "    " * depth  # 每一层缩进 4 个空格
        
# #         # 渲染当前节点
# #         if depth == 0:
# #             lines.append(f"\n>>> [{seconds_to_time_str(node.start_sec)}] [Scale: {node.scale}]:")
# #             lines.append(f"    {node.raw_content.strip()}")
# #         else:
# #             lines.append(f"{indent}   |")
# #             lines.append(f"{indent}   +--> [{seconds_to_time_str(node.start_sec)}] [Scale: {node.scale}]:")
# #             lines.append(f"{indent}        {node.raw_content.strip()}")
            
# #         # 递归渲染儿子节点，深度 +1
# #         for child in node.children:
# #             lines.extend(self._render_node(child, depth + 1))
            
# #         return lines

# #     def render_state(self) -> str:
# #         """组装整个黑板的字符串"""
# #         output = ["# UNIFIED MULTI-SCALE BLACKBOARD (DEEP NESTED)", "-" * 80]
# #         curr_time = self.global_start_sec
        
# #         if not self.roots:
# #             output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
# #         else:
# #             for root in self.roots:
# #                 if root.start_sec - curr_time > 60:
# #                     output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(root.start_sec)}: 状态未知]")
                
# #                 # 调用递归渲染
# #                 output.extend(self._render_node(root, 0))
                
# #                 curr_time = root.end_sec
                
# #             if self.global_end_sec - curr_time > 60:
# #                 output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
        
# #         output.append("\n" + "-" * 80)
# #         return "\n".join(output)
# # # =====================================================================
# # # 2. 原版 Prompts (保持不变)
# # # =====================================================================
# # PLANNER_PROMPT = """
# # # Role
# # You are a top-tier Temporal Graph Retrieval Planner.
# # Your task is to navigate through a knowledge graph composed of "Entity-Relation-Time" using an autonomous "think-act-observe" cycle, aiming to find the evidence chain sufficient to answer the user's question.

# # # System Context
# # The underlying system is a pure temporal knowledge graph. Nodes and Edges typically contain:
# # - Natural language sentences or snippets composed of concrete visual entities and physical actions (e.g., [Person]-pick_up->[Cup], or "John picked up a red cup").
# # - Intents or states expressed in dialogues (e.g., [I]-plan_to->[drink], or "Everyone discussed going to the shop this weekend").

# # # Navigation Heuristics
# # 1. Temporal Boundary & Scaling:
# #    - Timestamp formats MUST strictly follow the `DAYX_HHMMSSMM` standard (e.g., `DAY1_00000000`, representing Day_HourMinuteSecondMillisecond).
# #    - The time window initially provided with the user's question serves as your Global Upper Bound for retrieval.
# #    - Recommendation: Before obtaining clear temporal clues, maintain a broad time window (e.g., from the starting point `DAY1_00000000` to the Global Upper Bound) to avoid missing crucial evidence due to arbitrary guessing or over-narrowing.
# #    - Once you discover the exact time of a key event through observation, you can flexibly scale and shrink the window for precise traceback or tracking searches.
# # 2. Graph Semantic Mapping:
# #    - Attempt to translate complex questions into natural language expressions that are likely to exist in the graph.
# #    - The `query` can be a concise phrase or a highly intuitive, complete natural language sentence, as long as it accurately describes the physical actions of entities or clear intents.
# # 3. Autonomous Temporal Multi-Hop:
# #    - For complex temporal tracking or causal questions, a step-by-step exploration strategy is highly recommended. First, locate a landmark event as a temporal anchor, then dynamically jump backwards or forwards in time based on this anchor.
# # 4. Flexible Exploration:
# #    - If the current retrieval yields no valid nodes, it is recommended to think divergently. Try using synonymous expressions, related entities, or shifting the time window to other periods to find clues. Strictly avoid repeating the exact same search combinations.
# # 5. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options and memory.

# # # Action Space
# # 1. "search": Initiate a graph retrieval. Provide the `query` (a natural language sentence or concise phrase) and a string array `time_window` `["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]`.
# # 2. "finish": Call this when the accumulated evidence is logically sufficient to answer the question.

# # # Output Format (Strict JSON)
# # {{
# #   "thought": "Analyze the current known clues and plan the next strategy for graph entity extraction and timeline adjustment.",
# #   "action": "search",
# #   "query": "Natural language sentence or concise phrase",
# #   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# # }}
# # """

# # FILTER_PROMPT = """
# # # Role
# # You are an expert chronological memory re-ranker. Select ONLY the most relevant memory chunks that provide ACTIONABLE or TEMPORAL EVIDENCE.

# # # Task Context
# # - Target Question: {question}
# # - Candidate Options:
# # {options}

# # # Retrieved Raw Memory Chunks (JSON Format)
# # {formatted_chunks}

# # # Extraction Rules (CRITICAL)
# # 1. EVIDENCE HIERARCHY: Prioritize chunks showing concrete execution of actions or specific state changes over chunks containing vague or off-topic discussions.
# # 2. TEMPORAL LEADS & ANCHORS: If a chunk contains strong chronological markers (e.g., explicit timestamps, or dialogue like "we just did X", "I will do Y next"), keep it! It is a crucial temporal lead for the Planner to navigate the timeline.
# # 3. PERSPECTIVE AWARENESS: Correctly map pronouns based on the viewpoint of the dataset (e.g., if it is egocentric data, "I/my" refers to the camera wearer; if it is an AI assistant log, "I" refers to the system).
# # 4. Select up to 6 most relevant chunk IDs.
# # 5. IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.

# # # Output Format
# # Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# # """

# # JUDGE_PROMPT = """
# # # Role
# # You are the final reasoning engine for a chronological memory system. Your task is to answer multiple-choice questions by synthesizing retrieved, time-stamped memory contexts.

# # # Task Context
# # - Question: {question}
# # - Options:
# # {options}

# # # Evidence (Chronological Memory Transcripts)
# # =============================
# # {evidence}
# # =============================

# # # Judgment Rules (CRITICAL)
# # 1. CHRONOLOGICAL RECONSTRUCTION: Always read the temporal tags associated with each memory chunk. Reconstruct the sequence of events mentally. Order matters drastically for "first", "last", "before", or "after" questions.
# # 2. ACTOR VS. OBSERVER: Distinguish carefully between someone performing an action, and someone merely observing or discussing it. 
# # 3. CAUSAL DEDUCTION: If direct, explicit evidence is missing, use the flow of time and causal relationships (e.g., who possessed the item previously, what was the preceding context) to deduce the most logical answer.
# # 4. STRICTLY SINGLE CHOICE: You must evaluate all options equally and select the single best fit. Never output multiple letters.
# # 5.  IDENTITY AWARENESS: "I", "me", "my" in the text = "Jake" or "Me" in the options.

# # # Output Format (Strictly valid JSON)
# # {{
# #   "reasoning": "Step 1: Temporal/Chronological sorting. Step 2: Actor/State verification. Step 3: Causal deduction from the timeline. Step 4: Final choice.",
# #   "answer": "<A_B_C_or_D>" 
# # }}
# # """

# # # =====================================================================
# # # 3. 增强的时间工具函数与 LLM 调用
# # # =====================================================================

# # def time_str_to_seconds(t_str: str) -> int:
# #     if isinstance(t_str, (int, float)):
# #         return int(t_str)
# #     try:
# #         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
# #         day_num = int(day_match.group(1)) if day_match else 1
# #         time_match = re.search(r'_?(\d{6,8})', str(t_str))
# #         if time_match:
# #             val = time_match.group(1).zfill(6)
# #             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
# #             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
# #     except Exception: pass
# #     return 0

# # def seconds_to_time_str(seconds: int) -> str:
# #     days = seconds // 86400
# #     rem = seconds % 86400
# #     h = rem // 3600
# #     rem = rem % 3600
# #     m = rem // 60
# #     s = rem % 60
# #     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# # def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
# #     try:
# #         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
# #         day_num = int(day_match.group(1)) if day_match else 1
# #         t_str = str(time_str).zfill(8)
# #         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
# #         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
# #     except Exception: return 0

# # async def call_qwen(system_prompt: str, message_history: list) -> str:
# #     messages = [{"role": "system", "content": system_prompt}] + message_history
# #     try:
# #         response = await llm_client.chat.completions.create(
# #             model=MODEL_NAME,
# #             messages=messages,
# #             temperature=0.0,
# #             max_tokens=2000
# #         )
# #         return response.choices[0].message.content.strip()
# #     except Exception as e:
# #         logging.error(f"❌ LLM 请求失败: {e}")
# #         return ""

# # def parse_json_from_response(text: str):
# #     try:
# #         text = re.sub(r'```json\s*', '', text)
# #         text = re.sub(r'```\s*', '', text)
# #         text = text.strip()
# #         return json.loads(text)
# #     except:
# #         try:
# #             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
# #             if match:
# #                 return json.loads(match.group(1))
# #         except Exception: pass
# #     return {}

# # # 🌟 [修改点 1]：RAG 返回时，将字典的 Scale 信息拼入文本中
# # async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
# #     param = QueryParam(mode="local", top_k=10) 
# #     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
# #     tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
# #     results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
# #     combined_raw_context = ""
# #     for (scale, _), res in zip(tasks.items(), results):
# #         if isinstance(res, tuple) and len(res) > 0 and res[0]:
# #             parts = res[0].split("---NEW CHUNK---")
# #             for p in parts:
# #                 if len(p.strip()) > 20:
# #                     combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
# #     return combined_raw_context.strip()

# # def prepare_chunks_for_filter(raw_context: str) -> dict:
# #     chunk_dict = {}
# #     if "---NEW CHUNK---" in raw_context:
# #         parts = raw_context.split("---NEW CHUNK---")
# #         for i, part in enumerate(parts):
# #             if not part.strip(): continue
# #             clean_part = part.replace("---END OF CHUNK---", "").strip()
# #             chunk_dict[f"chunk_{i}"] = clean_part
# #     else:
# #         parts = raw_context.split("\n\n")
# #         for i, part in enumerate(parts):
# #             if len(part.strip()) > 20:
# #                 chunk_dict[f"chunk_{i}"] = part.strip()
# #     return chunk_dict


# # # =====================================================================
# # # 4. 单题多智能体流水线 (嵌入 Blackboard 逻辑)
# # # =====================================================================

# # async def process_single_question(question_data: dict, graphs: dict) -> dict:
# #     q_id = question_data.get("ID", "Unknown")
# #     question_text = f"{question_data['question']} ({question_data.get('question_chinese', '')})"
# #     date_str = question_data["query_time"]["date"]
# #     time_str = question_data["query_time"]["time"]
    
# #     abs_seconds = calculate_absolute_seconds(date_str, time_str)
# #     anchor_time_str = seconds_to_time_str(abs_seconds)
    
# #     options = (
# #         f"A: {question_data['choice_a']}\n"
# #         f"B: {question_data['choice_b']}\n"
# #         f"C: {question_data['choice_c']}\n"
# #         f"D: {question_data['choice_d']}"
# #     )
    
# #     print(f"\n" + "="*60)
# #     print(f"🎬 正在侦破问题 [ID: {q_id}]")
# #     print(f"❓ {question_text}")
# #     print("="*60)

# #     # 初始化黑板
# #     blackboard = TemporalBlackboard(0, abs_seconds)

# #     planner_messages = [{
# #         "role": "user", 
# #         "content": f"Target Question: {question_text}\nAnchor Time: {anchor_time_str}\nOptions:\n{options}"
# #     }]
    
# #     accumulated_evidence = []
# #     MAX_ROUNDS = 5
    
# #     for round_num in range(MAX_ROUNDS):
# #         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
# #         response_text = await call_qwen(PLANNER_PROMPT, planner_messages)
# #         planner_messages.append({"role": "assistant", "content": response_text})
        
# #         action_dict = parse_json_from_response(response_text)
# #         if not action_dict:
# #             print("⚠️ Planner 返回了无效格式，强行终止本题。")
# #             break
            
# #         print(f"🧠 Thought: {action_dict.get('thought', '')}")
        
# #         if action_dict.get("action") == "finish":
# #             print("🎯 Planner 认为证据确凿，终止检索。")
# #             break
            
# #         search_query = action_dict.get("query", "")
# #         raw_time_window = action_dict.get("time_window", ["DAY1_000000", anchor_time_str])
        
# #         t_start_sec = time_str_to_seconds(raw_time_window[0])
# #         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
# #         t_start = max(0, min(t_start_sec, abs_seconds))
# #         t_end = max(0, min(t_end_sec, abs_seconds))
        
# #         if t_start >= t_end:
# #             t_start = 0
# #             t_end = abs_seconds
            
# #         time_window = [t_start, t_end]
        
# #         print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
        
# #         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
# #         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
# #         clean_evidence = "None"
        
# #         if len(chunk_dict) > 0:
# #             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选黄金生肉...")
            
# #             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
# #             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
# #             if not formatted_for_llm.endswith("]"):
# #                 formatted_for_llm += '...}]' 
            
# #             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
# #             f_response_text = await call_qwen(filter_prompt, [])
# #             selected_ids = parse_json_from_response(f_response_text)
            
# #             if isinstance(selected_ids, list) and len(selected_ids) > 0:
# #                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
# #                 if selected_raw_texts:
# #                     clean_evidence = "\n\n".join(selected_raw_texts)
                    
# #                     # =========================================================
# #                     # 🌟 [修改点 2]：拦截 Filter 留下来的生肉，构建时间轴
# #                     # =========================================================
# #                     for cid in selected_ids:
# #                         if cid in chunk_dict:
# #                             content = chunk_dict[cid]
                            
# #                             scale_match = re.search(r'\[Scale: (\w+)\]', content)
# #                             scale = scale_match.group(1) if scale_match else "30s"
                            
# #                             # 🚨 致命 Bug 修复点：去掉方括号，直接匹配 DAYX_XXXXXX
# #                             t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
                            
# #                             if t_tag_match:
# #                                 t_str = t_tag_match.group(1)
# #                                 t_sec = time_str_to_seconds(t_str)
                                
# #                                 # 在控制台打印，让你实时看到提取成功了！
# #                                 print(f"   ✅ 成功提取到时间点: {t_str} (秒数: {t_sec}), 尺度: {scale}")
                                
# #                                 duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
                                
# #                                 event = BlackboardEvent(
# #                                     id=f"R{round_num}_{cid}",
# #                                     start_sec=t_sec,
# #                                     end_sec=t_sec + duration,
# #                                     scale=scale,
# #                                     raw_content=content
# #                                 )
# #                                 blackboard.add_event(event)
# #                     # =========================================================
        
# #         if clean_evidence != "None":
# #             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
# #             observation = f"Observation (Found relevant raw transcripts):\n{clean_evidence}"
# #         else:
# #             observation = "Observation: No relevant evidence found in this query/time_window."
            
# #         print(f"👁️ 观察结果长度: {len(observation)} 字符")
# #         planner_messages.append({"role": "user", "content": observation})
        
# #     print("\n⚖️ QA Judge 正在下达最终判决...")
# #     all_evidence_str = "\n\n".join(accumulated_evidence) if accumulated_evidence else "No solid evidence retrieved."
    
# #     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=all_evidence_str)
    
# #     judge_response = await call_qwen(judge_prompt, [])
# #     judge_dict = parse_json_from_response(judge_response)
    
# #     raw_ans = judge_dict.get("answer")
# #     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
# #     match = re.search(r'\b([A-D])\b', raw_pred_answer)
# #     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
# #     raw_gt = question_data.get("answer")
# #     ground_truth = str(raw_gt).upper() if raw_gt is not None else "U"
# #     is_correct = (pred_answer == ground_truth)
    
# #     print(f"🥇 智能体推理链: {judge_dict.get('reasoning', '')}")
# #     print(f"🏆 预测答案: {pred_answer} | 真实答案: {ground_truth} | 对错: {'✅' if is_correct else '❌'}")
    
# #     # 🌟 [修改点 3]：输出到 JSON 文件
# #     return {
# #         "ID": q_id,
# #         "question": question_data['question'],
# #         "ground_truth": ground_truth,
# #         "prediction": pred_answer,
# #         "is_correct": is_correct,
# #         "reasoning": judge_dict.get("reasoning", ""),
# #         "evidence_chain": accumulated_evidence,
# #         "planner_history": [msg['content'] for msg in planner_messages if msg['role'] == 'assistant'],
# #         "blackboard_timeline": blackboard.render_state() 
# #     }

# # # =====================================================================
# # # 5. 主函数
# # # =====================================================================

# # async def main():
# #     print("⏳ 正在挂载多分辨率时序图谱...")
# #     graphs = {}
# #     for resolution, path in GRAPH_CONFIGS.items():
# #         if os.path.exists(path):
# #             graphs[resolution] = create_temporal_graphrag_from_config(
# #                 config_path="tgrag/configs/config.yaml", 
# #                 config_type="querying", 
# #                 override_config={"working_dir": path}
# #             )
# #             print(f"✅ 成功挂载图谱: [{resolution}]")
            
# #     with open(QA_JSON_PATH, 'r', encoding='utf-8') as f:
# #         qa_dataset = json.load(f)
        
# #     results_log = []
# #     correct_count = 0
    
# #     for i, qa_item in enumerate(qa_dataset):
# #         try:
# #             result = await process_single_question(qa_item, graphs)
# #             results_log.append(result)
# #             if result["is_correct"]:
# #                 correct_count += 1
# #             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
# #                 json.dump(results_log, f, ensure_ascii=False, indent=2)
# #         except Exception as e:
# #             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
# #             results_log.append({
# #                 "ID": qa_item.get("ID", "Unknown"),
# #                 "prediction": "ERROR",
# #                 "is_correct": False,
# #                 "reasoning": str(e),
# #                 "blackboard_timeline": "ERROR"
# #             })
# #             with open(OUTPUT_RESULT_PATH, 'w', encoding='utf-8') as f:
# #                 json.dump(results_log, f, ensure_ascii=False, indent=2)
            
# #     total = len(results_log)
# #     print("\n" + "🚀" * 20)
# #     print(f"📊 评测结束！总题数: {total} | 准确率: {(correct_count/total*100):.2f}%")
# #     print("🚀" * 20)

# # if __name__ == "__main__":
# #     if os.name == 'nt':
# #         asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
# #     asyncio.run(main())


# import asyncio
# import json
# import re
# import os
# from openai import AsyncOpenAI
# import logging
# from dataclasses import dataclass, field
# from typing import List

# # =====================================================================
# # 1. 配置参数
# # =====================================================================
# MY_LLM_URL = "http://10.82.1.145:9251/v1"
# MY_LLM_KEY = "EMPTY"
# MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results_DeepNested04.json"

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
# # 🌟 [模块]：多尺度深层嵌套时间轴数据结构 (Deep Nested Blackboard)
# # =====================================================================
# @dataclass
# class BlackboardEvent:
#     id: str           
#     start_sec: int
#     end_sec: int
#     scale: str        
#     raw_content: str  
#     children: List['BlackboardEvent'] = field(default_factory=list)

# class TemporalBlackboard:
#     def __init__(self, global_start_sec, global_end_sec):
#         self.global_start_sec = global_start_sec
#         self.global_end_sec = global_end_sec
#         self.roots: List[BlackboardEvent] = []

#     def _insert_recursive(self, current_node: BlackboardEvent, new_event: BlackboardEvent) -> bool:
#         if new_event.start_sec >= current_node.start_sec and new_event.end_sec <= current_node.end_sec:
#             if new_event.scale != current_node.scale:
#                 for child in current_node.children:
#                     if self._insert_recursive(child, new_event):
#                         return True
                
#                 if not any(c.raw_content == new_event.raw_content for c in current_node.children):
#                     current_node.children.append(new_event)
#                     current_node.children.sort(key=lambda x: x.start_sec)
#                 return True
#         return False

#     def add_event(self, new_event: BlackboardEvent):
#         # 机制一：自上而下递归嵌套
#         for root in self.roots:
#             if self._insert_recursive(root, new_event):
#                 return

#         # 机制二：自下而上吞并
#         to_move = [r for r in self.roots if r.start_sec >= new_event.start_sec and r.end_sec <= new_event.end_sec and r.scale != new_event.scale]
#         if to_move:
#             for child in to_move:
#                 self.roots.remove(child)
#                 new_event.children.append(child)
#             new_event.children.sort(key=lambda x: x.start_sec)

#         # 机制三：根节点去重上墙
#         if not any(r.raw_content == new_event.raw_content for r in self.roots):
#             self.roots.append(new_event)
#             self.roots.sort(key=lambda x: x.start_sec)

#     def _render_node(self, node: BlackboardEvent, depth: int) -> List[str]:
#         lines = []
#         indent = "    " * depth
#         if depth == 0:
#             lines.append(f"\n>>> [{seconds_to_time_str(node.start_sec)}] [Scale: {node.scale}]:")
#             lines.append(f"    {node.raw_content.strip()}")
#         else:
#             lines.append(f"{indent}   |")
#             lines.append(f"{indent}   +--> [{seconds_to_time_str(node.start_sec)}] [Scale: {node.scale}]:")
#             lines.append(f"{indent}        {node.raw_content.strip()}")
            
#         for child in node.children:
#             lines.extend(self._render_node(child, depth + 1))
#         return lines

#     def render_state(self) -> str:
#         output = ["# UNIFIED MULTI-SCALE BLACKBOARD (DEEP NESTED)", "-" * 80]
#         curr_time = self.global_start_sec
        
#         if not self.roots:
#             output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
#         else:
#             for root in self.roots:
#                 if root.start_sec - curr_time > 60:
#                     output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(root.start_sec)}: 状态未知]")
                
#                 output.extend(self._render_node(root, 0))
#                 curr_time = root.end_sec
                
#             if self.global_end_sec - curr_time > 60:
#                 output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
        
#         output.append("\n" + "-" * 80)
#         return "\n".join(output)

# # =====================================================================
# # 2. Prompts 
# # =====================================================================
# # 🌟 [修改点 1]：重写 Planner Prompt，加入 "Previous Attempt" 槽位
# PLANNER_PROMPT = """
# # Role
# You are a top-tier Temporal Graph Retrieval Planner.
# Your task is to navigate through a knowledge graph to find the evidence chain sufficient to answer the user's question.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Navigation Heuristics
# 1. Temporal Boundary: 
#    - Timestamp format: `DAYX_HHMMSSMM`. 
#    - Never search beyond the Global Time Anchor.
# 2. Dynamic Strategy:
#    - Identify [GAP]s on the Blackboard where critical actions might be hidden.
#    - If an object search fails, perform Entity Relay: search for the people (e.g. "Jake", "Tasha") who were present.
# 3. Identity: "I/me/my" in transcripts = "Jake" or Option "Me".

# # Current Blackboard State (Constantly Updated)
# {blackboard_state}

# # Previous Search Attempt (Learn from it)
# {previous_attempt}

# # Action Space (Strict JSON)
# {{
#   "thought": "Analyze the GAPs and why the previous attempt (if any) didn't close the case. Plan the next precise query.",
#   "action": "search" | "finish",
#   "query": "Concise natural language phrase",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}
# """
# PLANNER_PROMPT = """
# # Role
# You are a top-tier Temporal Graph Retrieval Planner.
# Your task is to navigate through a knowledge graph to gather an exhaustive evidence chain sufficient to answer the user's question.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Navigation Heuristics (CRITICAL)
# 1. Temporal Boundary & Formatting: 
#    - Timestamp format MUST strictly be `DAYX_HHMMSSMM`. 
#    - NEVER search beyond the Global Time Anchor.
# 2. Anti-Loop & Window Expansion:
#    - Identify [GAP]s on the Blackboard where critical actions might be hidden.
#    - Analyze the "Previous Search Attempt". IF it yielded no new evidence, YOU ARE STRICTLY FORBIDDEN from using the exact same `time_window` or `query`. 
# 3. Entity Generalization & Relay:
#    - Transcripts may use different words than the question. If searching for a specific object fails, generalize your query (e.g., "tool", "equipment", "item") OR search for the characters present during that time.
# 4. Conditional Stopping Rule (Gather vs. Finish):
#    - For TEMPORAL EXTREME questions (e.g., "first", "last", "before", "after"): Do not jump to conclusions. Even if you find one occurrence, you MUST search earlier or later [GAP]s to ensure no one else did it before/after.
# 5. Perspective Awareness:
#    - If the dataset involves egocentric or first-person data, pronouns like "I", "me", "my" refer to the camera wearer or the subjective option (e.g., "Me").

# # Current Blackboard State (Constantly Updated)
# {blackboard_state}

# # Previous Search Attempt (Learn from it, DO NOT repeat blindly)
# {previous_attempt}

# # Action Space (Strict JSON)
# {{
#   "thought": "1. Analyze GAPs. 2. Based on the question type (Temporal vs Factual), do I have enough evidence to 'finish' or must I expand the window?",
#   "action": "search" | "finish",
#   "query": "Concise natural language phrase or broad keywords",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}
# """

# FILTER_PROMPT = """
# # Role
# You are an expert chronological memory re-ranker. Select ONLY the most relevant memory chunks that provide ACTIONABLE or TEMPORAL EVIDENCE.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Memory Chunks (JSON Format)
# {formatted_chunks}

# # Extraction Rules (CRITICAL)
# 1. EVIDENCE HIERARCHY: Prioritize chunks showing concrete execution of actions or specific state changes.
# 2. TEMPORAL LEADS & ANCHORS: Keep chunks with strong chronological markers (e.g., explicit timestamps, or dialogue like "we just did X").
# 3. PERSPECTIVE: "I/my/me" refers to the camera wearer (Jake).
# 4. Select up to 6 most relevant chunk IDs.

# # Output Format
# Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# """

# JUDGE_PROMPT = """
# # Role
# You are the final decision-maker. Your task is to answer the multiple-choice question based on the provided Temporal Blackboard evidence.

# # Task Context
# - Question: {question}
# - Options:
# {options}

# # Evidence
# =============================
# {evidence}
# =============================

# # Core Instructions
# 1. FILTER THE NOISE: The provided evidence is raw and contains a massive amount of noise, irrelevant daily chatter, and redundant actions. You must learn to sift through this noise to find the true causal clues related to the question.
# 2. FIRST-PERSON VIEW: The text is transcribed from a wearable camera. Pronouns like "I", "me", "my" always refer to "Jake" (or Option "Me").
# 3. TEMPORAL & TENSE AWARENESS: Although the evidence is presented in the chronological order of the video timestamps, characters may talk about past events. You must pay strict attention to verb tenses and dialogue context to deduce when an action actually occurred relative to the current timestamp.
# 4. MAKE A DECISION: Based on the valid clues you filtered out, deduce the most logical answer. You must explicitly state which option you chose and why.

# # Output Format (Strict JSON)
# {{
#   "reasoning": "Briefly explain your deduction in under 4 sentences.",
#   "answer": "<A_B_C_or_D>" 
# }}
# """

# # =====================================================================
# # 3. 工具函数
# # =====================================================================

# def time_str_to_seconds(t_str: str) -> int:
#     if isinstance(t_str, (int, float)):
#         return int(t_str)
#     try:
#         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         time_match = re.search(r'_?(\d{6,8})', str(t_str))
#         if time_match:
#             val = time_match.group(1).zfill(6)
#             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
#             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: pass
#     return 0

# def seconds_to_time_str(seconds: int) -> str:
#     days = seconds // 86400
#     rem = seconds % 86400
#     h = rem // 3600
#     rem = rem % 3600
#     m = rem // 60
#     s = rem % 60
#     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
#     try:
#         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         t_str = str(time_str).zfill(8)
#         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
#         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: return 0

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
#     try:
#         text = re.sub(r'```json\s*', '', text)
#         text = re.sub(r'```\s*', '', text)
#         text = text.strip()
#         return json.loads(text)
#     except:
#         try:
#             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
#             if match:
#                 return json.loads(match.group(1))
#         except Exception: pass
#     return {}

# async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
#     param = QueryParam(mode="local", top_k=10) 
#     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
#     tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
#     results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
#     combined_raw_context = ""
#     for (scale, _), res in zip(tasks.items(), results):
#         if isinstance(res, tuple) and len(res) > 0 and res[0]:
#             parts = res[0].split("---NEW CHUNK---")
#             for p in parts:
#                 if len(p.strip()) > 20:
#                     combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
#     return combined_raw_context.strip()

# def prepare_chunks_for_filter(raw_context: str) -> dict:
#     chunk_dict = {}
#     if "---NEW CHUNK---" in raw_context:
#         parts = raw_context.split("---NEW CHUNK---")
#         for i, part in enumerate(parts):
#             if not part.strip(): continue
#             clean_part = part.replace("---END OF CHUNK---", "").strip()
#             chunk_dict[f"chunk_{i}"] = clean_part
#     else:
#         parts = raw_context.split("\n\n")
#         for i, part in enumerate(parts):
#             if len(part.strip()) > 20:
#                 chunk_dict[f"chunk_{i}"] = part.strip()
#     return chunk_dict


# # =====================================================================
# # 4. 单题多智能体流水线 (精简 Planner 记忆)
# # =====================================================================

# async def process_single_question(question_data: dict, graphs: dict) -> dict:
#     q_id = question_data.get("ID", "Unknown")
#     question_text = f"{question_data['question']} ({question_data.get('question_chinese', '')})"
#     date_str = question_data["query_time"]["date"]
#     time_str = question_data["query_time"]["time"]
    
#     abs_seconds = calculate_absolute_seconds(date_str, time_str)
#     anchor_time_str = seconds_to_time_str(abs_seconds)
    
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

#     blackboard = TemporalBlackboard(0, abs_seconds)
#     accumulated_evidence = []
#     planner_history_log = [] # 纯粹用于最后记录到 JSON 中
    
#     # 🌟 [修改点 2]：存储上一轮的反思和动作
#     previous_attempt_info = "None (This is the first round)."
    
#     MAX_ROUNDS = 5
    
#     for round_num in range(MAX_ROUNDS):
#         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
#         # 🌟 [修改点 3]：组装无状态的、纯粹基于黑板的 Prompt
#         dynamic_planner_prompt = PLANNER_PROMPT.format(
#             question=question_text,
#             options=options,
#             anchor_time_str=anchor_time_str,
#             blackboard_state=blackboard.render_state(),
#             previous_attempt=previous_attempt_info
#         )
        
#         # 传给大模型的上下文变成干净的 1 条 user 消息，不再累积对话历史
#         planner_messages = [{"role": "user", "content": dynamic_planner_prompt}]
        
#         response_text = await call_qwen(dynamic_planner_prompt, [])
#         action_dict = parse_json_from_response(response_text)
        
#         if not action_dict:
#             print("⚠️ Planner 返回了无效格式，强行终止本题。")
#             break
            
#         print(f"🧠 Thought: {action_dict.get('thought', '')}")
        
#         planner_history_log.append(response_text) # 记录日志
        
#         if action_dict.get("action") == "finish":
#             print("🎯 Planner 认为证据确凿，终止检索。")
#             break
            
#         search_query = action_dict.get("query", "")
#         raw_time_window = action_dict.get("time_window", ["DAY1_000000", anchor_time_str])
        
#         # 更新上一轮的记录，供下一轮使用
#         previous_attempt_info = f"Query used: '{search_query}', Window used: {raw_time_window}\nThought: {action_dict.get('thought', '')}"
        
#         t_start_sec = time_str_to_seconds(raw_time_window[0])
#         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
#         t_start = max(0, min(t_start_sec, abs_seconds))
#         t_end = max(0, min(t_end_sec, abs_seconds))
#         if t_start >= t_end:
#             t_start = 0
#             t_end = abs_seconds
            
#         time_window = [t_start, t_end]
        
#         print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
        
#         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
#         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
#         clean_evidence = "None"
        
#         if len(chunk_dict) > 0:
#             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选黄金生肉...")
#             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
#             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
#             if not formatted_for_llm.endswith("]"):
#                 formatted_for_llm += '...}]' 
            
#             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
#             f_response_text = await call_qwen(filter_prompt, [])
#             selected_ids = parse_json_from_response(f_response_text)
            
#             if isinstance(selected_ids, list) and len(selected_ids) > 0:
#                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
#                 if selected_raw_texts:
#                     clean_evidence = "\n\n".join(selected_raw_texts)
                    
#                     for cid in selected_ids:
#                         if cid in chunk_dict:
#                             content = chunk_dict[cid]
#                             scale_match = re.search(r'\[Scale: (\w+)\]', content)
#                             scale = scale_match.group(1) if scale_match else "30s"
                            
#                             t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
#                             if t_tag_match:
#                                 t_str = t_tag_match.group(1)
#                                 t_sec = time_str_to_seconds(t_str)
#                                 print(f"   ✅ 成功提取到时间点: {t_str} (秒数: {t_sec}), 尺度: {scale}")
                                
#                                 duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
#                                 event = BlackboardEvent(
#                                     id=f"R{round_num}_{cid}",
#                                     start_sec=t_sec,
#                                     end_sec=t_sec + duration,
#                                     scale=scale,
#                                     raw_content=content
#                                 )
#                                 blackboard.add_event(event)
        
#         if clean_evidence != "None":
#             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        
#     print("\n⚖️ QA Judge 正在下达最终判决...")
#     # 注意：这里传给 Judge 的是 blackboard 的渲染结果，因为现在它是最完美的时间轴
#     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=blackboard.render_state())
    
#     judge_response = await call_qwen(judge_prompt, [])
#     judge_dict = parse_json_from_response(judge_response)
    
#     raw_ans = judge_dict.get("answer")
#     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
#     match = re.search(r'\b([A-D])\b', raw_pred_answer)
#     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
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
#         "reasoning": judge_response,
#         "planner_history": planner_history_log,
#         "blackboard_timeline": blackboard.render_state() 
#     }

# # =====================================================================
# # 5. 主函数
# # =====================================================================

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
#             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
#             results_log.append({
#                 "ID": qa_item.get("ID", "Unknown"),
#                 "prediction": "ERROR",
#                 "is_correct": False,
#                 "reasoning": str(e),
#                 "blackboard_timeline": "ERROR"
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


# import asyncio
# import json
# import re
# import os
# from openai import AsyncOpenAI
# import logging
# from dataclasses import dataclass
# from typing import List

# # =====================================================================
# # 1. 配置参数
# # =====================================================================
# MY_LLM_URL = "http://10.82.1.145:9251/v1"
# MY_LLM_KEY = "EMPTY"
# MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results_FlatChronological.json"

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
# # 🌟 [重构模块]：扁平化时序黑板 (Flat Chronological Blackboard)
# # =====================================================================
# @dataclass
# class BlackboardEvent:
#     id: str           
#     start_sec: int
#     end_sec: int
#     scale: str        
#     raw_content: str  
#     # 移除了 children 嵌套，使用纯扁平结构

# class TemporalBlackboard:
#     def __init__(self, global_start_sec, global_end_sec):
#         self.global_start_sec = global_start_sec
#         self.global_end_sec = global_end_sec
#         self.events: List[BlackboardEvent] = [] # 扁平列表

#     def add_event(self, new_event: BlackboardEvent):
#         # 机制一：完全相同的内容直接去重
#         if any(e.raw_content == new_event.raw_content for e in self.events):
#             return

#         self.events.append(new_event)
        
#         # 机制二：🌟 核心双重排序逻辑
#         # 1. 优先按结束时间升序排列 (保证时间流整体向前)
#         # 2. 如果结束时间相同，按开始时间降序排列 (-x.start_sec)
#         # 这样结束时间相同的节点，开始得越晚（尺度越小）越排在上面！
#         self.events.sort(key=lambda x: (x.end_sec, -x.start_sec))

#     def render_state(self) -> str:
#         output = ["# FLAT CHRONOLOGICAL BLACKBOARD", "-" * 80]
#         curr_time = self.global_start_sec
        
#         if not self.events:
#             output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
#         else:
#             for event in self.events:
#                 # 如果当前进度和这个事件的开始时间之间有明显的空隙 (>60秒)，则渲染 GAP
#                 if event.start_sec - curr_time > 60:
#                     output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(event.start_sec)}: 状态未知]")
                
#                 # 渲染节点内容，带上清晰的时间跨度区间
#                 time_header = f"[{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}]"
#                 output.append(f"\n>>> {time_header} [Scale: {event.scale}] [ID: {event.id}]:")
#                 output.append(f"    {event.raw_content.strip()}")
                
#                 # 更新当前时间推进线，取 max 防止大尺度节点包围小尺度节点时产生时光倒流的错觉
#                 curr_time = max(curr_time, event.end_sec)
                
#             # 补齐尾部的 GAP
#             if self.global_end_sec - curr_time > 60:
#                 output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
        
#         output.append("\n" + "-" * 80)
#         return "\n".join(output)

# # =====================================================================
# # 2. Prompts 
# # =====================================================================
# PLANNER_PROMPT = """
# # Role
# You are a top-tier Temporal Graph Retrieval Planner.
# Your task is to navigate through a knowledge graph to gather an exhaustive evidence chain sufficient to answer the user's question.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Navigation Heuristics (CRITICAL)
# 1. Temporal Boundary & Formatting: 
#    - Timestamp format MUST strictly be `DAYX_HHMMSSMM`. 
#    - NEVER search beyond the Global Time Anchor.
# 2. Anti-Loop & Window Expansion:
#    - Identify [GAP]s on the Blackboard where critical actions might be hidden.
#    - Analyze the "Previous Search Attempt". IF it yielded no new evidence, YOU ARE STRICTLY FORBIDDEN from using the exact same `time_window` or `query`. 
# 3. Entity Generalization & Relay:
#    - Transcripts may use different words than the question. If searching for a specific object fails, generalize your query (e.g., "tool", "equipment", "item") OR search for the characters present during that time.
# 4. Conditional Stopping Rule (Gather vs. Finish):
#    - For TEMPORAL EXTREME questions (e.g., "first", "last", "before", "after"): Do not jump to conclusions. Even if you find one occurrence, you MUST search earlier or later [GAP]s to ensure no one else did it before/after.
# 5. Perspective Awareness:
#    - If the dataset involves egocentric or first-person data, pronouns like "I", "me", "my" refer to the camera wearer or the subjective option (e.g., "Me").

# # Current Blackboard State (Constantly Updated)
# {blackboard_state}

# # Previous Search Attempt (Learn from it, DO NOT repeat blindly)
# {previous_attempt}

# # Action Space (Strict JSON)
# {{
#   "thought": "1. Analyze GAPs. 2. Based on the question type (Temporal vs Factual), do I have enough evidence to 'finish' or must I expand the window?",
#   "action": "search" | "finish",
#   "query": "Concise natural language phrase or broad keywords",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}
# """

# FILTER_PROMPT = """
# # Role
# You are an expert chronological memory re-ranker. Select ONLY the most relevant memory chunks that provide ACTIONABLE or TEMPORAL EVIDENCE.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Memory Chunks (JSON Format)
# {formatted_chunks}

# # Extraction Rules (CRITICAL)
# 1. EVIDENCE HIERARCHY: Prioritize chunks showing concrete execution of actions or specific state changes.
# 2. TEMPORAL LEADS & ANCHORS: Keep chunks with strong chronological markers (e.g., explicit timestamps, or dialogue like "we just did X").
# 3. PERSPECTIVE: "I/my/me" refers to the camera wearer (Jake).
# 4. Select up to 6 most relevant chunk IDs.

# # Output Format
# Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# """

# JUDGE_PROMPT = """
# # Role
# You are the final decision-maker. Your task is to answer the multiple-choice question based on the provided Temporal Blackboard evidence.

# # Task Context
# - Question: {question}
# - Options:
# {options}

# # Evidence
# =============================
# {evidence}
# =============================

# # Core Instructions (CRITICAL)
# 1. NOISE FILTERING & ENTITY DISAMBIGUATION: The provided evidence is raw and highly noisy. You must strictly differentiate between related but distinct concepts. For example, distinguishing between merely "handling a passive object/part" versus "actively using a specific tool". Pay attention to the exact physical actions performed, not just the presence of items.
# 2. TEMPORAL SCALE HIERARCHY (CRITICAL FOR SEQUENCING): 
#    - You are evaluating multi-scale temporal data. 
#    - Coarse-scale nodes (e.g., [Scale: 3m], [10m], [1h]) are POST-HOC SUMMARIES. They compress time, aggregate events, and DESTROY exact sequential precision.
#    - Fine-grained nodes (e.g., [Scale: 30s]) capture continuous micro-actions in their true order.
#    - RULE: For chronological questions (e.g., "first", "last", "before", "after"), you MUST base your exact sequencing decisions ONLY on the fine-grained chunks. Use coarse chunks exclusively for background context, dialogue, or causal intent, NEVER to determine the micro-timeline.
# 3. FIRST-PERSON VIEW: The text is transcribed from a wearable camera. Pronouns like "I", "me", "my" always refer to "Jake" (or Option "Me").
# 4. TEMPORAL & TENSE AWARENESS: Characters may discuss past events. Pay strict attention to verb tenses and dialogue context to deduce when an action actually occurred relative to the current timestamp. State changes often imply prior actions.
# 5. MAKE A DECISION: Based on the valid clues you filtered out, deduce the most logical answer.

# # Output Format (Strict JSON)
# {{
#   "reasoning": "Briefly state: 1. Which specific evidence (and at what scale) proves the timeline? 2. How did you resolve any action/entity ambiguities? 3. Final deduction.",
#   "answer": "<A_B_C_or_D>" 
# }}
# """

# # =====================================================================
# # 3. 工具函数
# # =====================================================================

# def time_str_to_seconds(t_str: str) -> int:
#     if isinstance(t_str, (int, float)):
#         return int(t_str)
#     try:
#         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         time_match = re.search(r'_?(\d{6,8})', str(t_str))
#         if time_match:
#             val = time_match.group(1).zfill(6)
#             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
#             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: pass
#     return 0

# def seconds_to_time_str(seconds: int) -> str:
#     days = seconds // 86400
#     rem = seconds % 86400
#     h = rem // 3600
#     rem = rem % 3600
#     m = rem // 60
#     s = rem % 60
#     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
#     try:
#         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         t_str = str(time_str).zfill(8)
#         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
#         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: return 0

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
#     """
#     🌟 [修复] 增强了 JSON 解析器，防止 Planner/Judge 输出外层带有中括号的列表
#     从而避免了 `'list' object has no attribute 'get'` 报错。
#     """
#     parsed = {}
#     try:
#         clean_text = re.sub(r'```json\s*', '', text)
#         clean_text = re.sub(r'```\s*', '', clean_text)
#         clean_text = clean_text.strip()
#         parsed = json.loads(clean_text)
#     except:
#         try:
#             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
#             if match:
#                 parsed = json.loads(match.group(1))
#         except Exception: 
#             return {}

#     # 防御：如果 LLM 给字典套了列表壳 [{'thought': '...', 'action': '...'}]，剥离它
#     if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
#         return parsed[0]
        
#     return parsed

# async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
#     param = QueryParam(mode="local", top_k=10) 
#     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
#     tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
#     results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
#     combined_raw_context = ""
#     for (scale, _), res in zip(tasks.items(), results):
#         if isinstance(res, tuple) and len(res) > 0 and res[0]:
#             parts = res[0].split("---NEW CHUNK---")
#             for p in parts:
#                 if len(p.strip()) > 20:
#                     combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
#     return combined_raw_context.strip()

# def prepare_chunks_for_filter(raw_context: str) -> dict:
#     chunk_dict = {}
#     if "---NEW CHUNK---" in raw_context:
#         parts = raw_context.split("---NEW CHUNK---")
#         for i, part in enumerate(parts):
#             if not part.strip(): continue
#             clean_part = part.replace("---END OF CHUNK---", "").strip()
#             chunk_dict[f"chunk_{i}"] = clean_part
#     else:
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
#     anchor_time_str = seconds_to_time_str(abs_seconds)
    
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

#     blackboard = TemporalBlackboard(0, abs_seconds)
#     accumulated_evidence = []
#     planner_history_log = [] 
    
#     previous_attempt_info = "None (This is the first round)."
    
#     MAX_ROUNDS = 5
    
#     for round_num in range(MAX_ROUNDS):
#         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
#         dynamic_planner_prompt = PLANNER_PROMPT.format(
#             question=question_text,
#             options=options,
#             anchor_time_str=anchor_time_str,
#             blackboard_state=blackboard.render_state(),
#             previous_attempt=previous_attempt_info
#         )
        
#         planner_messages = [{"role": "user", "content": dynamic_planner_prompt}]
        
#         response_text = await call_qwen(dynamic_planner_prompt, [])
#         action_dict = parse_json_from_response(response_text)
        
#         if not action_dict:
#             print("⚠️ Planner 返回了无效格式，强行终止本题。")
#             break
            
#         print(f"🧠 Thought: {action_dict.get('thought', '')}")
        
#         planner_history_log.append(response_text) 
        
#         if action_dict.get("action") == "finish":
#             print("🎯 Planner 认为证据确凿，终止检索。")
#             break
            
#         search_query = action_dict.get("query", "")
#         raw_time_window = action_dict.get("time_window", ["DAY1_000000", anchor_time_str])
        
#         previous_attempt_info = f"Query used: '{search_query}', Window used: {raw_time_window}\nThought: {action_dict.get('thought', '')}"
        
#         t_start_sec = time_str_to_seconds(raw_time_window[0])
#         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
#         t_start = max(0, min(t_start_sec, abs_seconds))
#         t_end = max(0, min(t_end_sec, abs_seconds))
#         if t_start >= t_end:
#             t_start = 0
#             t_end = abs_seconds
            
#         time_window = [t_start, t_end]
        
#         print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
        
#         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
#         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
#         clean_evidence = "None"
        
#         if len(chunk_dict) > 0:
#             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选黄金生肉...")
#             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
#             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
#             if not formatted_for_llm.endswith("]"):
#                 formatted_for_llm += '...}]' 
            
#             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
#             f_response_text = await call_qwen(filter_prompt, [])
#             selected_ids = parse_json_from_response(f_response_text)
            
#             if isinstance(selected_ids, list) and len(selected_ids) > 0:
#                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
#                 if selected_raw_texts:
#                     clean_evidence = "\n\n".join(selected_raw_texts)
                    
#                     for cid in selected_ids:
#                         if cid in chunk_dict:
#                             content = chunk_dict[cid]
#                             scale_match = re.search(r'\[Scale: (\w+)\]', content)
#                             scale = scale_match.group(1) if scale_match else "30s"
                            
#                             t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
#                             if t_tag_match:
#                                 t_str = t_tag_match.group(1)
#                                 t_sec = time_str_to_seconds(t_str)
#                                 print(f"   ✅ 成功提取到时间点: {t_str} (秒数: {t_sec}), 尺度: {scale}")
                                
#                                 duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
#                                 event = BlackboardEvent(
#                                     id=f"R{round_num}_{cid}",
#                                     start_sec=t_sec,
#                                     end_sec=t_sec + duration,
#                                     scale=scale,
#                                     raw_content=content
#                                 )
#                                 blackboard.add_event(event)
        
#         if clean_evidence != "None":
#             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        
#     print("\n⚖️ QA Judge 正在下达最终判决...")
#     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=blackboard.render_state())
    
#     judge_response = await call_qwen(judge_prompt, [])
#     judge_dict = parse_json_from_response(judge_response)
    
#     raw_ans = judge_dict.get("answer")
#     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
#     match = re.search(r'\b([A-D])\b', raw_pred_answer)
#     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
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
#         "reasoning": judge_response,
#         "planner_history": planner_history_log,
#         "blackboard_timeline": blackboard.render_state() 
#     }

# # =====================================================================
# # 5. 主函数
# # =====================================================================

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
#             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
#             results_log.append({
#                 "ID": qa_item.get("ID", "Unknown"),
#                 "prediction": "ERROR",
#                 "is_correct": False,
#                 "reasoning": str(e),
#                 "blackboard_timeline": "ERROR"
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


# "./EgoLifeQA_Eval_Results_FlatChronological03.json"实验结果
# import asyncio
# import json
# import re
# import os
# from openai import AsyncOpenAI
# import logging
# from dataclasses import dataclass
# from typing import List

# # =====================================================================
# # 1. 配置参数
# # =====================================================================
# MY_LLM_URL = "http://10.82.1.145:9251/v1"
# MY_LLM_KEY = "EMPTY"
# MODEL_NAME = "Qwen3-VL-32B-Instruct" 

# QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results_FlatChronological03.json"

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
# # 🌟 [重构模块]：纯净的扁平化时间轴黑板 (不删除任何节点)
# # =====================================================================
# @dataclass
# class BlackboardEvent:
#     id: str           
#     start_sec: int
#     end_sec: int
#     scale: str        
#     raw_content: str  

# class TemporalBlackboard:
#     def __init__(self, global_start_sec, global_end_sec):
#         self.global_start_sec = global_start_sec
#         self.global_end_sec = global_end_sec
#         self.events: List[BlackboardEvent] = [] 

#     def add_event(self, new_event: BlackboardEvent):
#         # 1. 基础去重：如果文本完全一样，就不重复添加
#         if any(e.raw_content == new_event.raw_content for e in self.events):
#             return

#         # 2. 🌟 直接添加：不再进行任何尺度绞杀或覆盖，保留所有上下文
#         self.events.append(new_event)
            
#         # 3. 排序：按结束时间升序，相同结束时间按开始时间降序 (保证小尺度紧贴在大尺度上方或下方，符合阅读直觉)
#         self.events.sort(key=lambda x: (x.end_sec, -x.start_sec))

#     def render_state(self) -> str:
#         output = ["# FLAT CHRONOLOGICAL BLACKBOARD", "-" * 80]
#         curr_time = self.global_start_sec
        
#         if not self.events:
#             output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
#         else:
#             for event in self.events:
#                 if event.start_sec - curr_time > 60:
#                     output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(event.start_sec)}: 状态未知]")
                
#                 time_header = f"[{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}]"
#                 output.append(f"\n>>> {time_header} [Scale: {event.scale}] [ID: {event.id}]:")
#                 output.append(f"    {event.raw_content.strip()}")
                
#                 curr_time = max(curr_time, event.end_sec)
                
#             if self.global_end_sec - curr_time > 60:
#                 output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: 状态未知]")
        
#         output.append("\n" + "-" * 80)
#         return "\n".join(output)

# # =====================================================================
# # 2. Prompts 
# # =====================================================================
# PLANNER_PROMPT = """
# # Role
# You are an autonomous Temporal Graph Retrieval Planner.
# Your job is to iteratively search a multi-scale temporal knowledge graph to gather evidence needed to answer the question.
# You DO NOT answer the question directly. Your only job is to decide what to search next.

# # 1. Knowledge Graph Structure & Vector Search
# The database contains four temporal resolutions: [Scale: 30s] (precise physical actions), [Scale: 3m] (short episodes), [Scale: 10m], and [Scale: 1h].
# You query ALL scales simultaneously using vector similarity.
# - Queries MUST be dense keywords (entities + actions).
# - NEVER ask natural language questions.
# ✅ GOOD query example: "chef chop onion kitchen knife"
# ❌ BAD query example: "when did the chef chop the onion?"

# # 2. Temporal Blackboard & Identity
# The Blackboard shows the current timeline reconstruction.
# - Format: `[START -> END] [Scale: X] [ID: Y]: Event description`
# - Marker: `[GAP: TIME_A -> TIME_B: 状态未知]` means this time range is unexplored.
# - STRATEGY: Your goal is NOT to blindly fill all gaps. Instead, use the known events and GAPs to strategically deduce the next logical time window to locate the target evidence.
# - IDENTITY RULE: Pronouns like "I", "me", "my" ALWAYS refer to the camera wearer ("Jake" or Option "Me").

# # 3. Retrieval Strategy (Logical Reasoning)
# Follow these heuristic strategies:
# - Rule 0 (Initial Macro-Sweep): When the Blackboard is empty or you are starting the search, NEVER guess or arbitrarily shrink the time window based on words like "just", "recently", or "now" in the question. You MUST start with a broad time window
# - Rule 1 (The "First/Before" Logic): If looking for the "first" occurrence, and you found a relevant event at time T, you MUST prioritize searching the GAPs *before* T to ensure no earlier occurrence exists.
# - Rule 2 (Coarse-to-Fine Zoom-In): If a coarse chunk (e.g., 3m or 10m) summarizes a relevant event, you SHOULD narrow your next `time_window` to focus on that specific chunk's timeframe. This helps the database yield the hidden [Scale: 30s] micro-actions.
# - Rule 3 (Anti-Loop): Check the Search History Log. Do NOT repeat the exact same queries within the same time window. If a narrow search fails, change your keywords or shift to a different GAP.

# # 4. Timestamp Format (CRITICAL)
# Time MUST strictly follow this format: DAYX_HHMMSSMM
# (DAY + Number + '_' + exactly 8 digits representing Hours, Minutes, Seconds, Milliseconds).
# ✅ GOOD Example: "DAY1_09450000"

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Current Blackboard State
# {blackboard_state}

# # Search History Log
# {search_history}

# # Action Space (Strict JSON)
# {{
#   "thought": "1. Analyze current timeline and GAPs. 2. Determine the next logical time window to search. 3. Formulate dense vector keywords.",
#   "action": "search" | "finish",
#   "query": "dense entity and action keywords",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}
# """

# FILTER_PROMPT = """
# # Role
# You are an expert chronological memory re-ranker. Select ONLY the most relevant memory chunks that provide ACTIONABLE or TEMPORAL EVIDENCE.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Memory Chunks
# {formatted_chunks}

# # Extraction Rules
# 1. EVIDENCE HIERARCHY: Prioritize concrete execution of physical actions over casual dialogue.
# 2. TEMPORAL LEADS: Keep chunks with strong chronological markers.
# 3. PERSPECTIVE: "I/my/me" refers to the camera wearer (Jake).
# 4. Select up to 6 most relevant chunk IDs.

# # Output Format
# Return ONLY a JSON array of the selected "id" strings. Example: ["chunk_2", "chunk_5"]
# """

# JUDGE_PROMPT = """
# # Role
# You are the final reasoning engine for a chronological memory system. Your task is to answer multiple-choice questions by synthesizing retrieved, time-stamped memory contexts.

# # Task Context
# - Question: {question}
# - Options:
# {options}

# # Evidence
# =============================
# {evidence}
# =============================

# # Core Reasoning Instructions (CRITICAL)
# 1. 🚨 ACTOR VS. INSTRUCTOR/OBSERVER: You must strictly distinguish between someone physically performing an action and someone merely giving instructions, observing, or talking about it. (e.g., "A tells B to use the tool" means B is the user, NOT A).
# 2. 🚨 THE "ALREADY" RULE (CHRONOLOGICAL RECONSTRUCTION): Pay hyper-attention to past perfect tense or words like "already". If at 11:17:00, Character A is doing something, but Character B says "I ALREADY did it", then chronologically, Character B's action happened FIRST.
# 3. STRICT 30s SEQUENCING: Rely ONLY on the fine-grained [Scale: 30s] chunks for the exact timeline. Coarse chunks (3m, 10m) distort time.
# 4. ACTION EXACTNESS: Holding a part (e.g., "handing a screw") is NOT the same as using a tool (e.g., "screwdriver").
# 5. FIRST-PERSON: "I", "me", "my" always refer to "Jake" (or Option "Me").

# # Output Format (Strict JSON)
# {{
#   "reasoning": "Brief explanation of the reasoning process in under 4 sentences.",
#   "answer": "<A_B_C_or_D>" 
# }}
# """

# # =====================================================================
# # 3. 工具函数
# # =====================================================================
# def time_str_to_seconds(t_str: str) -> int:
#     if isinstance(t_str, (int, float)):
#         return int(t_str)
#     try:
#         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         time_match = re.search(r'_?(\d{6,8})', str(t_str))
#         if time_match:
#             val = time_match.group(1).zfill(6)
#             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
#             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: pass
#     return 0

# def seconds_to_time_str(seconds: int) -> str:
#     days = seconds // 86400
#     rem = seconds % 86400
#     h = rem // 3600
#     rem = rem % 3600
#     m = rem // 60
#     s = rem % 60
#     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
#     try:
#         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         t_str = str(time_str).zfill(8)
#         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
#         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: return 0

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
#     parsed = {}
#     try:
#         clean_text = re.sub(r'```json\s*', '', text)
#         clean_text = re.sub(r'```\s*', '', clean_text)
#         clean_text = clean_text.strip()
#         parsed = json.loads(clean_text)
#     except:
#         try:
#             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
#             if match:
#                 parsed = json.loads(match.group(1))
#         except Exception: 
#             return {}

#     if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
#         return parsed[0]
#     return parsed

# async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
#     param = QueryParam(mode="local", top_k=10) 
#     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
#     tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
#     results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
#     combined_raw_context = ""
#     for (scale, _), res in zip(tasks.items(), results):
#         if isinstance(res, tuple) and len(res) > 0 and res[0]:
#             parts = res[0].split("---NEW CHUNK---")
#             for p in parts:
#                 if len(p.strip()) > 20:
#                     combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
#     return combined_raw_context.strip()

# def prepare_chunks_for_filter(raw_context: str) -> dict:
#     chunk_dict = {}
#     if "---NEW CHUNK---" in raw_context:
#         parts = raw_context.split("---NEW CHUNK---")
#         for i, part in enumerate(parts):
#             if not part.strip(): continue
#             clean_part = part.replace("---END OF CHUNK---", "").strip()
#             chunk_dict[f"chunk_{i}"] = clean_part
#     else:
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
#     anchor_time_str = seconds_to_time_str(abs_seconds)
    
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

#     blackboard = TemporalBlackboard(0, abs_seconds)
#     accumulated_evidence = []
#     planner_history_log = [] 
    
#     past_searches = []
    
#     MAX_ROUNDS = 5
    
#     for round_num in range(MAX_ROUNDS):
#         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
#         if not past_searches:
#             search_history_str = "No searches performed yet."
#         else:
#             search_history_str = "\n".join([f"- Round {i+1}: Searched '{q}' in {w}" for i, (q, w) in enumerate(past_searches)])
        
#         dynamic_planner_prompt = PLANNER_PROMPT.format(
#             question=question_text,
#             options=options,
#             anchor_time_str=anchor_time_str,
#             blackboard_state=blackboard.render_state(),
#             search_history=search_history_str
#         )
        
#         planner_messages = [{"role": "user", "content": dynamic_planner_prompt}]
        
#         response_text = await call_qwen(dynamic_planner_prompt, [])
#         action_dict = parse_json_from_response(response_text)
        
#         if not action_dict:
#             print("⚠️ Planner 返回了无效格式，强行终止本题。")
#             break
            
#         print(f"🧠 Thought: {action_dict.get('thought', '')}")
#         planner_history_log.append(response_text) 
        
#         if action_dict.get("action") == "finish":
#             print("🎯 Planner 认为证据确凿，终止检索。")
#             break
            
#         search_query = action_dict.get("query", "")
#         raw_time_window = action_dict.get("time_window", ["DAY1_00000000", f"{anchor_time_str}00"])
        
#         past_searches.append((search_query, raw_time_window))
        
#         t_start_sec = time_str_to_seconds(raw_time_window[0])
#         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
#         t_start = max(0, min(t_start_sec, abs_seconds))
#         t_end = max(0, min(t_end_sec, abs_seconds))
#         if t_start >= t_end:
#             t_start = 0
#             t_end = abs_seconds
            
#         time_window = [t_start, t_end]
        
#         print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
        
#         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
#         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
#         clean_evidence = "None"
        
#         if len(chunk_dict) > 0:
#             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选...")
#             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
#             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
#             if not formatted_for_llm.endswith("]"):
#                 formatted_for_llm += '...}]' 
            
#             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
#             f_response_text = await call_qwen(filter_prompt, [])
#             selected_ids = parse_json_from_response(f_response_text)
            
#             if isinstance(selected_ids, list) and len(selected_ids) > 0:
#                 selected_raw_texts = [chunk_dict[cid] for cid in selected_ids if cid in chunk_dict]
#                 if selected_raw_texts:
#                     clean_evidence = "\n\n".join(selected_raw_texts)
                    
#                     for cid in selected_ids:
#                         if cid in chunk_dict:
#                             content = chunk_dict[cid]
#                             scale_match = re.search(r'\[Scale: (\w+)\]', content)
#                             scale = scale_match.group(1) if scale_match else "30s"
                            
#                             t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
#                             if t_tag_match:
#                                 t_str = t_tag_match.group(1)
#                                 t_sec = time_str_to_seconds(t_str)
                                
#                                 duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
#                                 event = BlackboardEvent(
#                                     id=f"R{round_num}_{cid}",
#                                     start_sec=t_sec,
#                                     end_sec=t_sec + duration,
#                                     scale=scale,
#                                     raw_content=content
#                                 )
#                                 blackboard.add_event(event)
        
#         if clean_evidence != "None":
#             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        
#     print("\n⚖️ QA Judge 正在下达最终判决...")
#     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=blackboard.render_state())
    
#     judge_response = await call_qwen(judge_prompt, [])
#     judge_dict = parse_json_from_response(judge_response)
    
#     raw_ans = judge_dict.get("answer")
#     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
#     match = re.search(r'\b([A-D])\b', raw_pred_answer)
#     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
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
#         "reasoning": judge_response,
#         "planner_history": planner_history_log,
#         "blackboard_timeline": blackboard.render_state() 
#     }

# # =====================================================================
# # 6. 主函数
# # =====================================================================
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
#             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
#             results_log.append({
#                 "ID": qa_item.get("ID", "Unknown"),
#                 "prediction": "ERROR",
#                 "is_correct": False,
#                 "reasoning": str(e),
#                 "blackboard_timeline": "ERROR"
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





# import asyncio
# import json
# import re
# import os
# from openai import AsyncOpenAI
# import logging
# from dataclasses import dataclass
# from typing import List

# # =====================================================================
# # 1. 配置参数
# # =====================================================================
# MY_LLM_URL = "http://10.82.1.145:9251/v1"
# MY_LLM_KEY = "EMPTY"
# MODEL_NAME = "Qwen3-VL-8B-Instruct" 

# QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/EgoLifeQA_A1_JAKE.json"
# OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_Results_FlatChronological00.json"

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
# # 🌟 [重构模块]：纯净不删减的“感知-压缩双视图”黑板 (Dual-View Blackboard)
# # =====================================================================
# @dataclass
# class BlackboardEvent:
#     id: str           
#     start_sec: int
#     end_sec: int
#     scale: str        
#     raw_content: str  
#     action_summary: str = ""  # 🌟 新增：核心动作摘要
#     context_clues: str = ""   # 🌟 新增：边缘线索与意图

# class TemporalBlackboard:
#     def __init__(self, global_start_sec, global_end_sec):
#         self.global_start_sec = global_start_sec
#         self.global_end_sec = global_end_sec
#         self.events: List[BlackboardEvent] = [] 

#     def add_event(self, new_event: BlackboardEvent):
#         # 1. 基础去重：如果文本完全一样，就不重复添加
#         if any(e.raw_content == new_event.raw_content for e in self.events):
#             return

#         # 2. 直接添加，不删减任何节点
#         self.events.append(new_event)
            
#         # 3. 排序：按结束时间升序，相同结束时间按开始时间降序 (保证小尺度紧贴在大尺度上方或下方)
#         self.events.sort(key=lambda x: (x.end_sec, -x.start_sec))

#     def _render_base(self, view_type: str) -> str:
#         """底层渲染逻辑，根据 view_type 决定展示极简摘要还是完整生肉"""
#         output = [f"# FLAT CHRONOLOGICAL BLACKBOARD ({view_type.upper()} VIEW)", "-" * 80]
#         curr_time = self.global_start_sec
        
#         if not self.events:
#             output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: UNEXPLORED]")
#         else:
#             for event in self.events:
#                 if event.start_sec - curr_time > 60:
#                     output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(event.start_sec)}: UNEXPLORED]")
                
#                 time_header = f"[{seconds_to_time_str(event.start_sec)} -> {seconds_to_time_str(event.end_sec)}]"
#                 output.append(f"\n>>> {time_header} [Scale: {event.scale}] [ID: {event.id}]:")
                
#                 # 🌟 核心：为 Planner 屏蔽噪音，为 Judge 保留细节
#                 if view_type == "planner":
#                     output.append(f"    【Actions】: {event.action_summary}")
#                     output.append(f"    【Clues】: {event.context_clues}")
#                 else:
#                     output.append(f"    【Raw Text】:\n    {event.raw_content.strip()}")
                
#                 curr_time = max(curr_time, event.end_sec)
                
#             if self.global_end_sec - curr_time > 60:
#                 output.append(f"\n[GAP: {seconds_to_time_str(curr_time)} TO {seconds_to_time_str(self.global_end_sec)}: UNEXPLORED]")
        
#         output.append("\n" + "-" * 80)
#         return "\n".join(output)

#     def render_planner_view(self) -> str:
#         """生成供 Planner 阅读的无噪音摘要视图"""
#         return self._render_base("planner")
        
#     def render_judge_view(self) -> str:
#         """生成供 Judge 阅读的包含完整证据的生肉视图"""
#         return self._render_base("judge")

# # =====================================================================
# # 2. Prompts 
# # =====================================================================
# # 保持原样不动
# PLANNER_PROMPT = """
# # Role
# You are an autonomous Temporal Graph Retrieval Planner.
# Your job is to iteratively search a multi-scale temporal knowledge graph to gather evidence needed to answer the question.
# You DO NOT answer the question directly. Your only job is to decide what to search next.

# # 1. Knowledge Graph Structure & Vector Search
# The database contains four temporal resolutions: [Scale: 30s] (precise physical actions), [Scale: 3m] (short episodes), [Scale: 10m], and [Scale: 1h].
# You query ALL scales simultaneously using vector similarity.
# - Queries MUST be dense keywords (entities + actions).
# - NEVER ask natural language questions.
# ✅ GOOD query example: "chef chop onion kitchen knife"
# ❌ BAD query example: "when did the chef chop the onion?"

# # 2. Temporal Blackboard & Identity
# The Blackboard shows the current timeline reconstruction.
# - Format: `[START -> END] [Scale: X] [ID: Y]: Event description`
# - Marker: `[GAP: TIME_A -> TIME_B: 状态未知]` means this time range is unexplored.
# - STRATEGY: Your goal is NOT to blindly fill all gaps. Instead, use the known events and GAPs to strategically deduce the next logical time window to locate the target evidence.
# - IDENTITY RULE: Pronouns like "I", "me", "my" ALWAYS refer to the camera wearer ("Jake" or Option "Me").

# # 3. Retrieval Strategy (Logical Reasoning)
# Follow these heuristic strategies:
# - Rule 0 (Initial Macro-Sweep): When the Blackboard is empty or you are starting the search, NEVER guess or arbitrarily shrink the time window based on words like "just", "recently", or "now" in the question. You MUST start with a broad time window
# - Rule 1 (The "First/Before" Logic): If looking for the "first" occurrence, and you found a relevant event at time T, you MUST prioritize searching the GAPs *before* T to ensure no earlier occurrence exists.
# - Rule 2 (Coarse-to-Fine Zoom-In): If a coarse chunk (e.g., 3m or 10m) summarizes a relevant event, you SHOULD narrow your next `time_window` to focus on that specific chunk's timeframe. This helps the database yield the hidden [Scale: 30s] micro-actions.
# - Rule 3 (Anti-Loop): Check the Search History Log. Do NOT repeat the exact same queries within the same time window. If a narrow search fails, change your keywords or shift to a different GAP.

# # 4. Timestamp Format (CRITICAL)
# Time MUST strictly follow this format: DAYX_HHMMSSMM
# (DAY + Number + '_' + exactly 8 digits representing Hours, Minutes, Seconds, Milliseconds).
# ✅ GOOD Example: "DAY1_09450000"

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}
# - Global Time Anchor: {anchor_time_str}

# # Current Blackboard State
# {blackboard_state}

# # Search History Log
# {search_history}

# # Action Space (Strict JSON)
# {{
#   "thought": "1. Analyze current timeline and GAPs. 2. Determine the next logical time window to search. 3. Formulate dense vector keywords.",
#   "action": "search" | "finish",
#   "query": "dense entity and action keywords",
#   "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
# }}
# """

# # 🌟 配合双视图黑板修改：强制 Filter 输出包含摘要和线索的 JSON
# FILTER_PROMPT = """
# # Role
# You are an expert chronological memory extractor. Your job is to filter noise but PRESERVE SUBTLE CLUES.

# # Task Context
# - Target Question: {question}
# - Candidate Options:
# {options}

# # Retrieved Raw Memory Chunks
# {formatted_chunks}

# # Extraction Rules
# 1. Select up to 6 most relevant chunk IDs.
# 2. For each selected chunk, you MUST extract two things:
#    - `action_summary`: A concise statement of the main physical actions (who did what).
#    - `context_clues`: ANY subtle entities (objects, tools, locations) or implicit hints (e.g., someone asking a question, discussing a future plan, or noting a state change) mentioned in the chunk. DO NOT lose these details, as they are crucial breadcrumbs for the Planner!

# # Output Format (Strict JSON)
# {{
#   "selected_chunks": [
#     {{
#       "id": "chunk_2",
#       "action_summary": "Jake walks upstairs.",
#       "context_clues": "Lucia asked about a pen. A clapperboard is mentioned near the door."
#     }}
#   ]
# }}
# """

# # 保持原样不动
# JUDGE_PROMPT = """
# # Role
# You are an AI assistant that answers questions about egocentric video experiences using retrieved memory context. Your task is to answer multiple choice questions based on this accumulated context. Always choose the most relevant answer from the given choices based on the evidence provided.\\

# # Guidelines
# - Analyze all provided context carefully.
# - Choose the answer that best matches the evidence.
# - If evidence is unclear, make the most reasonable inference.
# - FIRST-PERSON: "I", "me", "my" always refer to "Jake" (or Option "Me").

# # Task Context
# - Question: {question}
# - Options:
# {options}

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

# # =====================================================================
# # 3. 工具函数
# # =====================================================================
# def time_str_to_seconds(t_str: str) -> int:
#     if isinstance(t_str, (int, float)):
#         return int(t_str)
#     try:
#         day_match = re.search(r'DAY(\d+)', str(t_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         time_match = re.search(r'_?(\d{6,8})', str(t_str))
#         if time_match:
#             val = time_match.group(1).zfill(6)
#             h, m, s = int(val[0:2]), int(val[2:4]), int(val[4:6])
#             return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: pass
#     return 0

# def seconds_to_time_str(seconds: int) -> str:
#     days = seconds // 86400
#     rem = seconds % 86400
#     h = rem // 3600
#     rem = rem % 3600
#     m = rem // 60
#     s = rem % 60
#     return f"DAY{days + 1}_{h:02d}{m:02d}{s:02d}"

# def calculate_absolute_seconds(date_str: str, time_str: str) -> int:
#     try:
#         day_match = re.search(r'DAY(\d+)', str(date_str).upper())
#         day_num = int(day_match.group(1)) if day_match else 1
#         t_str = str(time_str).zfill(8)
#         h, m, s = int(t_str[0:2]), int(t_str[2:4]), int(t_str[4:6])
#         return (day_num - 1) * 86400 + h * 3600 + m * 60 + s
#     except Exception: return 0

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
#     parsed = {}
#     try:
#         clean_text = re.sub(r'```json\s*', '', text)
#         clean_text = re.sub(r'```\s*', '', clean_text)
#         clean_text = clean_text.strip()
#         parsed = json.loads(clean_text)
#     except:
#         try:
#             match = re.search(r'(\{.*?\}|\[.*?\])', text, re.DOTALL)
#             if match:
#                 parsed = json.loads(match.group(1))
#         except Exception: 
#             return {}

#     if isinstance(parsed, list) and len(parsed) > 0 and isinstance(parsed[0], dict):
#         return parsed[0]
#     return parsed

# async def execute_four_graphs_concurrently(graphs: dict, query: str, time_window: list) -> str:
#     param = QueryParam(mode="local", top_k=10) 
#     query_with_time = f"{query} [{time_window[0]}, {time_window[1]}]"
    
#     tasks = {scale: g.aquery(query_with_time, param=param) for scale, g in graphs.items()}
#     results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
#     combined_raw_context = ""
#     for (scale, _), res in zip(tasks.items(), results):
#         if isinstance(res, tuple) and len(res) > 0 and res[0]:
#             parts = res[0].split("---NEW CHUNK---")
#             for p in parts:
#                 if len(p.strip()) > 20:
#                     combined_raw_context += f"---NEW CHUNK---\n[Scale: {scale}]\n{p.strip()}\n"
                    
#     return combined_raw_context.strip()

# def prepare_chunks_for_filter(raw_context: str) -> dict:
#     chunk_dict = {}
#     if "---NEW CHUNK---" in raw_context:
#         parts = raw_context.split("---NEW CHUNK---")
#         for i, part in enumerate(parts):
#             if not part.strip(): continue
#             clean_part = part.replace("---END OF CHUNK---", "").strip()
#             chunk_dict[f"chunk_{i}"] = clean_part
#     else:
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
#     anchor_time_str = seconds_to_time_str(abs_seconds)
    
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

#     blackboard = TemporalBlackboard(0, abs_seconds)
#     accumulated_evidence = []
#     planner_history_log = [] 
    
#     past_searches = []
    
#     MAX_ROUNDS = 5
    
#     for round_num in range(MAX_ROUNDS):
#         print(f"\n🔄 [Round {round_num + 1}] Planner 正在思考...")
        
#         if not past_searches:
#             search_history_str = "No searches performed yet."
#         else:
#             search_history_str = "\n".join([f"- Round {i+1}: Searched '{q}' in {w}" for i, (q, w) in enumerate(past_searches)])
        
#         dynamic_planner_prompt = PLANNER_PROMPT.format(
#             question=question_text,
#             options=options,
#             anchor_time_str=anchor_time_str,
#             blackboard_state=blackboard.render_planner_view(), # 🌟 给 Planner 看精简并包含线索的视图
#             search_history=search_history_str
#         )
        
#         planner_messages = [{"role": "user", "content": dynamic_planner_prompt}]
        
#         response_text = await call_qwen(dynamic_planner_prompt, [])
#         action_dict = parse_json_from_response(response_text)
        
#         if not action_dict:
#             print("⚠️ Planner 返回了无效格式，强行终止本题。")
#             break
            
#         print(f"🧠 Thought: {action_dict.get('thought', '')}")
#         planner_history_log.append(response_text) 
        
#         if action_dict.get("action") == "finish":
#             print("🎯 Planner 认为证据确凿，终止检索。")
#             break
            
#         search_query = action_dict.get("query", "")
#         raw_time_window = action_dict.get("time_window", ["DAY1_00000000", f"{anchor_time_str}00"])
        
#         past_searches.append((search_query, raw_time_window))
        
#         t_start_sec = time_str_to_seconds(raw_time_window[0])
#         t_end_sec = time_str_to_seconds(raw_time_window[1])
        
#         t_start = max(0, min(t_start_sec, abs_seconds))
#         t_end = max(0, min(t_end_sec, abs_seconds))
#         if t_start >= t_end:
#             t_start = 0
#             t_end = abs_seconds
            
#         time_window = [t_start, t_end]
        
#         print(f"📡 广播查询: '{search_query}'\n   └─ 意图区间: {raw_time_window} | 绝对秒数: {time_window}")
        
#         raw_chunks_str = await execute_four_graphs_concurrently(graphs, search_query, time_window)
#         chunk_dict = prepare_chunks_for_filter(raw_chunks_str)
#         clean_evidence = "None"
        
#         if len(chunk_dict) > 0:
#             print(f"🪓 Filter Agent 正在从 {len(chunk_dict)} 个片段中筛选并提取线索...")
#             chunks_for_llm = [{"id": k, "text": v} for k, v in chunk_dict.items()]
#             formatted_for_llm = json.dumps(chunks_for_llm, ensure_ascii=False)[:45000]
#             if not formatted_for_llm.endswith("]"):
#                 formatted_for_llm += '...}]' 
            
#             filter_prompt = FILTER_PROMPT.format(question=question_text, options=options, formatted_chunks=formatted_for_llm)
#             f_response_text = await call_qwen(filter_prompt, [])
#             filter_dict = parse_json_from_response(f_response_text)
            
#             # 🌟 解析包含摘要和线索的 JSON
#             selected_items = filter_dict.get("selected_chunks", []) if isinstance(filter_dict, dict) else []
            
#             if isinstance(selected_items, list) and len(selected_items) > 0:
#                 # 为了兼容性，构造 clean_evidence 用于打印日志
#                 selected_raw_texts = []
#                 for item in selected_items:
#                     if not isinstance(item, dict):
#                         continue
#                     cid = item.get("id", "")
#                     action_summary = item.get("action_summary", "No action summary.")
#                     context_clues = item.get("context_clues", "No context clues.")
                    
#                     if cid in chunk_dict:
#                         content = chunk_dict[cid]
#                         selected_raw_texts.append(content)
#                         scale_match = re.search(r'\[Scale: (\w+)\]', content)
#                         scale = scale_match.group(1) if scale_match else "30s"
                        
#                         t_tag_match = re.search(r'(DAY\d+_\d{6,8})', content)
#                         if t_tag_match:
#                             t_str = t_tag_match.group(1)
#                             t_sec = time_str_to_seconds(t_str)
                            
#                             duration = 3600 if scale == "1h" else (600 if scale == "10m" else (180 if scale == "3m" else 30))
#                             event = BlackboardEvent(
#                                 id=f"R{round_num}_{cid}",
#                                 start_sec=t_sec,
#                                 end_sec=t_sec + duration,
#                                 scale=scale,
#                                 raw_content=content,
#                                 action_summary=action_summary,   # 🌟 传入提取的动作
#                                 context_clues=context_clues      # 🌟 传入提取的线索
#                             )
#                             blackboard.add_event(event)
                            
#                 if selected_raw_texts:
#                     clean_evidence = "\n\n".join(selected_raw_texts)
        
#         if clean_evidence != "None":
#             accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        
#     print("\n⚖️ QA Judge 正在下达最终判决...")
#     # 🌟 给 Judge 喂包含原始生肉文本的完整视图，防幻觉
#     judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, evidence=blackboard.render_judge_view())
    
#     judge_response = await call_qwen(judge_prompt, [])
#     judge_dict = parse_json_from_response(judge_response)
    
#     raw_ans = judge_dict.get("answer")
#     raw_pred_answer = str(raw_ans).upper() if raw_ans is not None else "U"
#     match = re.search(r'\b([A-D])\b', raw_pred_answer)
#     pred_answer = match.group(1) if match else (raw_pred_answer[0] if raw_pred_answer else "U")
    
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
#         "reasoning": judge_response,
#         "planner_history": planner_history_log,
#         "blackboard_timeline": blackboard.render_judge_view() # 日志里存最全的信息方便 review
#     }

# # =====================================================================
# # 6. 主函数
# # =====================================================================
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
#             logging.error(f"❌ 处理问题 [ID: {qa_item.get('ID')}] 时发生崩溃: {e}")
#             results_log.append({
#                 "ID": qa_item.get("ID", "Unknown"),
#                 "prediction": "ERROR",
#                 "is_correct": False,
#                 "reasoning": str(e),
#                 "blackboard_timeline": "ERROR"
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








# EgoLifeQA_Eval_Results_FlatChronological02实验数据对应代码

import asyncio
import json
import re
import os
from openai import AsyncOpenAI
import logging
from dataclasses import dataclass
from typing import List

# =====================================================================
# 1. 配置参数
# =====================================================================
MY_LLM_URL = "http://10.82.1.145:9251/v1"
MY_LLM_KEY = "EMPTY"
MODEL_NAME = "Qwen3-VL-32B-Instruct" 

QA_JSON_PATH = "/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA/05.json"
OUTPUT_RESULT_PATH = "./EgoLifeQA_Eval_05.json"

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
@dataclass
class BlackboardEvent:
    id: str           
    start_sec: int
    end_sec: int
    scale: str        
    raw_content: str  
    action_summary: str = ""  # 🌟 新增：核心动作摘要
    context_clues: str = ""   # 🌟 新增：边缘线索与意图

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
                output.append(f"\n>>> {time_header} [Scale: {event.scale}] [ID: {event.id}]:")
                
                # 🌟 核心：为 Planner 屏蔽噪音，为 Judge 保留细节
                if view_type == "planner":
                    output.append(f"    【Actions】: {event.action_summary}")
                    output.append(f"    【Clues】: {event.context_clues}")
                else:
                    output.append(f"    【Raw Text】:\n    {event.raw_content.strip()}")
                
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

# Decision Modes:
1. **search**: Retrieve memory to begin, continue, or extend progress toward the answer.
   - You must formulate a dense keyword query and select a precise time window.
2. **finish**: Stop searching because the accumulated 30s-scale evidence on the Blackboard is sufficient to answer the question.
   - No query or time window is needed.

# Retrieval Strategies (CRITICAL LOGIC):
1. **Zero-Guessing Policy**: If your search returns no direct results, DO NOT `finish`. You must change your keywords (make them broader, split them into single words, or use synonyms) and `search` again.
2. **Two-Hop Anchor Strategy**: For relational questions (e.g., "When X happened, who did Y?", or "What happened before X?"):
   - Step 1: Search to find the exact timestamp of Event X.
   - Step 2: YOU MUST initiate a NEW `search` explicitly targeting the narrow 30s window around Event X to find Y. Never merge these two steps.
3. **Mandatory Zoom-In**: If you find relevant clues in a coarse chunk ([Scale: 3m] or [10m]), YOU ARE FORBIDDEN to `finish`. You must `search` the exact time window of that coarse chunk to extract the [Scale: 30s] micro-actions.
4. **Initial Macro-Sweep**: If the Blackboard is mostly empty, search the ENTIRE unexplored GAP.

# STRICT OUTPUT RULES:
- **Timestamp Format**: MUST strictly be `DAYX_HHMMSSMM` (e.g., "DAY1_09450000"). Never output literal "MM".
- **Query Format**: Dense keywords only (e.g., "chef chop onion kitchen knife"). NEVER use natural language questions.
- **Perspective**: "I/me/my" refers to the camera wearer.
- Always output in valid JSON ONLY, matching the exact keys below.

# Output Format (Strict JSON):
{{
  "thought": "<First, analyze current evidence & state changes. Second, calculate the exact next time window based on GAPs. Third, formulate dense keywords.>",
  "action": "search" | "finish",
  "query": "<dense keywords>",
  "time_window": ["DAYX_HHMMSSMM", "DAYY_HHMMSSMM"]
}}

# Few-shot Example: A Complete Retrieval Trajectory (Cooking Scenario)
Target Question: Who chopped the onions first?
Global Time Anchor: DAY1_18000000

## Round 1
Current Blackboard State: 
[GAP: DAY1_000000 TO DAY1_180000: UNEXPLORED]
Search History: []
### Response:
{{
  "thought": "The Blackboard is completely empty. Following the Initial Macro-Sweep strategy, I cannot guess when the event happened. I must search the entire available timeline from 00:00:00 to the Global Anchor at 18:00:00 to find any mention of onion preparation.",
  "action": "search",
  "query": "person chop cut slice dice onion knife",
  "time_window": ["DAY1_00000000", "DAY1_18000000"]
}}

## Round 2
Current Blackboard State: 
[GAP: DAY1_000000 TO DAY1_171500: UNEXPLORED]
>>> [DAY1_171500 -> DAY1_171800] [Scale: 3m] [ID: chunk_x]:
    【Actions】: David puts a chopped onion into the frying pan.
    【Clues】: Emma is standing nearby holding a knife.
Search History: Round 1: 'person chop cut slice dice onion knife' in [DAY1_00000000, DAY1_18000000]
### Response:
{{
  "thought": "The 3m macro chunk shows David handling an *already chopped* onion starting at 17:15:00. According to State & Dialogue Tracking and First/Before Logic, the actual chopping must have happened earlier. I need to find out who did it. I will search the unexplored GAP strictly before 17:15:00.",
  "action": "search",
  "query": "use knife chop slice onion prepare",
  "time_window": ["DAY1_00000000", "DAY1_17150000"]
}}

## Round 3
Current Blackboard State: 
[GAP: DAY1_000000 TO DAY1_171000: UNEXPLORED] (Searched multiple times, yielded nothing relevant)
>>> [DAY1_171000 -> DAY1_171030] [Scale: 30s] [ID: chunk_y]:
    【Actions】: Emma explicitly states, "I just finished dicing all the onions."
    【Clues】: Emma puts down the knife.
Search History: ...
### Response:
{{
  "thought": "The 30s scale evidence clearly captures Emma stating she finished dicing the onions at 17:10. The GAP before this has been thoroughly searched with no earlier physical usage found. The chronological timeline is now clear, and the evidence is sufficient for the Judge to deduce the true first executor.",
  "action": "finish",
  "query": "",
  "time_window": ["", ""]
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
# =====================================================================
# 3. 工具函数
# =====================================================================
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

# =====================================================================
# 4. 单题多智能体流水线
# =====================================================================
async def process_single_question(question_data: dict, graphs: dict) -> dict:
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
            
        print(f"🧠 Thought: {action_dict.get('thought', '')}")
        planner_history_log.append(response_text) 
        
        if action_dict.get("action") == "finish":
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
                                context_clues=context_clues      # 🌟 存入提取的线索
                            )
                            blackboard.add_event(event)
                            
                if selected_raw_texts:
                    clean_evidence = "\n\n".join(selected_raw_texts)
        
        if clean_evidence != "None":
            accumulated_evidence.append(f"[Round {round_num+1} Raw Evidence]:\n{clean_evidence}")
        
    print("\n⚖️ QA Judge 正在下达最终判决...")
    # 🌟 给 Judge 喂包含原始生肉文本的完整视图
    judge_prompt = JUDGE_PROMPT.format(question=question_text, options=options, anchor_time=anchor_time_str, evidence=blackboard.render_judge_view())
    
    judge_response = await call_qwen(judge_prompt, [])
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
            
    with open(QA_JSON_PATH, 'r', encoding='utf-8') as f:
        qa_dataset = json.load(f)
        
    results_log = []
    correct_count = 0
    
    for i, qa_item in enumerate(qa_dataset):
        try:
            result = await process_single_question(qa_item, graphs)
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