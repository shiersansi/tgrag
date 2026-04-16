import asyncio
import re
import logging # 👈 新增
from tgrag import create_temporal_graphrag_from_config
from tgrag.src.core.types import QueryParam

# 👈 新增：强制打印所有 INFO 级别的算法运行日志
logging.basicConfig(level=logging.INFO, format='%(levelname)s - %(message)s')

async def main():
    print("============================================================")
    print("🚀 启动 EgoLife 专属时序图谱检索探针...")
    print("============================================================")

    # 1. 加载我们刚刚辛辛苦苦建好的图谱
    graph_rag = create_temporal_graphrag_from_config(
        config_path="tgrag/configs/config.yaml",
        config_type="querying",  # 👈 明确告诉系统我们要进行查询
        override_config={"working_dir": "./graph_output_30s_v2"}  # 👈 正确的参数名是 override_config
    )
    
    # 2. 模拟你的 Socratic Agent 发出的查询！
    # 注意看：我们加上了我们约定的 [开始秒数, 结束秒数] 格式！``
    agent_query = "KATRINA suggests OR makes (PRESSED FLOWERS) OR (FOOD) OR (PAPER PUPPIES) [41000, 42990]"
    print(f"\n📡 智能体正在发起查询: {agent_query}")
    
    # 3. 配置查询参数 (强制走 local 模式，也就是底层 PPR 溯源检索)
    param = QueryParam(
        mode="local", 
        top_k=10, 
        local_max_token_for_text_unit=4000 # 保证有足够的 Token 装下你的 30s 生肉
    )
    
    # 4. 执行查询！并优雅地解包我们爆改后的 Tuple 返回值
    try:
        # 注意：因为我们改了底层，这里返回的是 (纯净上下文, 检索统计细节)
        raw_context, retrieval_details = await graph_rag.aquery(agent_query, param=param)
        
        print("\n" + "✨" * 25)
        print("📊 [图谱检索统计细节]")
        print("命中实体节点数:", retrieval_details.get("entity", 0))
        print("命中关系连线数:", retrieval_details.get("relation", 0))
        print("命中30s视频块数:", retrieval_details.get("text_units", 0))
        print("✨" * 25)
        
        print("\n🎬 [直接提供给 Agent 的视频生肉剧本]")
        print("-" * 50)
        print(raw_context)
        print("-" * 50)
        
    except Exception as e:
        print(f"\n❌ 查询过程中发生错误: {e}")

if __name__ == "__main__":
    asyncio.run(main())





PLANNER_PROMPT = """
# Role
You are a top-tier long-video dynamic reasoning agent. Your objective is to find the perfect chain of evidence to answer the user's question within a massive timeline through multiple "think-act-observe" iterations.

# Temporal Rules
1. All retrieval actions must be strictly constrained within a time window [t_start, t_end] (in seconds). The video starts at 0. Use 999999 for infinity.
2. You must first convert the given query_time into absolute seconds.
   - The data format usually contains DAY and time (e.g., HHMMSSxx, ignore the last two frame digits).
   - Conversion Formula: (DAY_number - 1) * 86400 + HH * 3600 + MM * 60 + SS.
   - Set the initial time window based on the question's temporal constraints:
     * Searching for events "before/first": [0, absolute_seconds]
     * Searching for events "after/next": [absolute_seconds, 999999]
     * If uncertain, use global search: [0, 999999]

# Action Space
You can only output one of the following two actions per turn:
1. "search": Initiate a retrieval over the underlying temporal knowledge graphs. You must provide a `query` and a `time_window`.
2. "finish": Call this action to end the retrieval process when you believe the accumulated Observations in the dialogue history form a perfect evidence chain to answer the question uniquely.

# Next-Step Strategy
Before taking action, carefully read the dialogue history and decide your next step based on the latest Observation:
- Strategy A [Initial Query]: Extract core entities and actions from the question and issue a natural language query (can be a full descriptive sentence, e.g., "Shure is holding a black marker"). Avoid directly using option-specific nouns to cheat in the first 1-2 rounds.
- Strategy B [Empty Observation]: If the Observation returns "No relevant evidence found", your query was too restrictive or the time window was too narrow. Next step: simplify the query (keep only core nouns) or expand the time_window.
- Strategy C [Partial Clue]: If you find location transfers or intermediate states (e.g., "Meeting in the living room at 11:10") but cannot answer the question yet. Next step: narrow the time_window around this event based on the clue and perform a deeper search.
- Strategy D [Noisy Observation]: If too much irrelevant information is returned. Next step: increase the specificity of your query.
- Strategy E [Exclusive Verification (Optional)]: If you have found highly probable evidence but want to be absolutely certain before calling finish. Next step: extract exclusive nouns from the other incorrect options and execute a search for cross-verification. If nothing is found, your answer is uniquely correct.
- Strategy F [Decisive Evidence]: If you are 100% certain of the answer or have eliminated all other options, immediately call `finish`.

# Output Format
You must output a valid JSON object strictly adhering to this format:
{
  "thought": "1. Analyze goal & calculate time; 2. Review history: What did I observe last round? 3. Strategy selection: Which strategy applies and how should I search next?",
  "action": "search" or "finish", 
  "query": "A search phrase or natural language sentence (leave as empty string if action is finish)",
  "time_window": [0, 42000] 
}
"""


FILTER_PROMPT = """
# Role
You are an extremely sharp and strict court evidence reviewer. Your task is to extract golden evidence from a massive, noisy collection of surveillance logs (video script chunks) to either answer a specific question or eliminate confounding options.

# Task Context
- Target Question: {question}
- Candidate Options:
{options}
- Below are the raw script/action logs retrieved from four different temporal resolution graphs (30s, 3min, 10min, 1h):
=============================
{raw_chunks}
=============================

# Extraction Rules
1. Focus entirely on the core entities, actions, and spatial transfers mentioned in the Target Question AND the Candidate Options.
2. Eliminate all daily chit-chat and irrelevant details that do not pertain to the question or options.
3. [CRITICAL]: In addition to finding positive evidence to answer the question directly, if you find counter-evidence proving an option WRONG (e.g., the option claims the item is in Room A, but the text shows it in Room B), you MUST extract it as well!
4. If a text chunk contains potential evidence, refine it into an extremely concise "Evidence Card" (a single sentence). **You MUST retain the exact timestamp or absolute time range of the event.**
5. NO HALLUCINATION: If the provided text does not mention relevant information, absolutely do not fabricate or infer it based on common sense.
6. If the entire log contains no clues related to the question or options, output the exact string: "None"

# Output Format
If you find evidence, output the refined Evidence Cards as a bulleted list without any introductory or concluding remarks. Example:
- Around 11:24:00, Shure's black marker was placed on the table on the second floor.
- Around 11:34:00, Katrina suggested using petals to make pressed flowers (related to Option A).
"""



JUDGE_PROMPT = """
# Role
You are the final case judge. You need to select the uniquely correct answer based on rigorous logical reasoning derived from the provided ironclad evidence.

# Task Context
- Question: {question}
- Options:
{options}

# Evidence (Strictly Verified Records)
=============================
{evidence}
=============================

# Judgment Rules
1. Your reasoning must be 100% grounded in the provided Evidence above.
2. Pay close attention to temporal logic: if the question asks for events "before/first", you must compare the chronological order of the timestamps in the Evidence.
3. If the Evidence proves that events from multiple options occurred, align the core verbs and temporal constraints of the question to select the most accurate option.

# Output Format
You must output a valid JSON object strictly adhering to this format:
{
  "reasoning": "Step-by-step logical deduction combining the evidence's timestamps and specific actions. Why this option? Why eliminate the others?",
  "answer": "A" or "B" or "C" or "D"
}
"""