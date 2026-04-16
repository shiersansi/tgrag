#!/usr/bin/env python3
"""
Run the first 3 questions from a QA JSON using skill_runtime_v1 demo (EchoBackend).

Usage:
    cd /home2/gyt/project08/Temporal-GraphRAG
    python run_demo_3q.py \
        --qa-json /home2/gyt/projectCCC/WorldMM/data/EgoLife/EgoLifeQA/01.json \
        --output demo_3q_result.json
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO_ROOT))

from skill_runtime_v1.executor import SkillExecutor
from skill_runtime_v1.llm import OpenAICompatibleLLMClient
from skill_runtime_v1.orchestrator import SkillOrchestrator
from skill_runtime_v1.registry import SkillRegistry
from skill_runtime_v1.selector import SkillSelector
from skill_runtime_v1.stub_backend import EchoBackend
from skill_runtime_v1.types import QuestionContext

DEFAULT_BASE_URL = "http://10.82.1.147:9252/v1"
DEFAULT_API_KEY = "EMPTY"
DEFAULT_MODEL = "Qwen3-VL-32B-Instruct"
DEFAULT_REGISTRY = str(REPO_ROOT / "skill_runtime_v1" / "skill_registry_v2.json")


def make_anchor_time(date_str: str, time_str: str) -> str:
    """Convert DAY1 + 11210217 → DAY1_112102 (drop last 2 digits = frame)."""
    hhmmss = str(time_str).zfill(8)[:6]  # take first 6 digits
    return f"{date_str}_{hhmmss}"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Demo: run first N questions with EchoBackend.")
    p.add_argument("--qa-json", required=True, help="Path to QA JSON file (e.g. 01.json)")
    p.add_argument("--output", default="demo_3q_result.json", help="Output result file")
    p.add_argument("--limit", type=int, default=3, help="Number of questions to process")
    p.add_argument("--base-url", default=DEFAULT_BASE_URL)
    p.add_argument("--api-key", default=DEFAULT_API_KEY)
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--registry", default=DEFAULT_REGISTRY)
    p.add_argument("--max-rounds", type=int, default=5)
    return p


async def run_question(orchestrator: SkillOrchestrator, q: dict, max_rounds: int) -> dict:
    anchor_time = make_anchor_time(
        q["query_time"]["date"], q["query_time"]["time"]
    )
    question_ctx = QuestionContext(
        question=q["question"],
        options={
            "A": q["choice_a"],
            "B": q["choice_b"],
            "C": q["choice_c"],
            "D": q["choice_d"],
        },
        anchor_time_str=anchor_time,
    )
    result = await orchestrator.run(
        question=question_ctx,
        blackboard_state="[EMPTY BLACKBOARD]",
        backend=EchoBackend(),
        max_rounds=max_rounds,
    )
    return {
        "ID": q["ID"],
        "question": q["question"],
        "anchor_time": anchor_time,
        "ground_truth": q.get("answer", ""),
        "selected_skill": result.selection.skill_name,
        "selection_reason": result.selection.reason,
        "final_skill_state": result.final_skill_state.to_dict(),
        "execution_trace": [
            {
                "thought": item.thought,
                "action": item.action,
                "query": item.query,
                "time_window": item.time_window,
                "candidate_answer": item.candidate_answer,
                "answer_ready": item.answer_ready,
            }
            for item in result.execution_trace
        ],
        "search_history": [r.__dict__ for r in result.search_history],
        "blackboard_state": result.blackboard_state,
    }


async def main() -> None:
    args = build_parser().parse_args()

    with open(args.qa_json, encoding="utf-8") as f:
        questions = json.load(f)

    questions = questions[: args.limit]
    print(f"Processing {len(questions)} questions from {args.qa_json}")

    registry = SkillRegistry(args.registry)
    llm = OpenAICompatibleLLMClient(
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
    )
    selector = SkillSelector(registry, llm)
    executor = SkillExecutor(registry, llm)
    orchestrator = SkillOrchestrator(selector, executor)

    results = []
    for q in questions:
        qid = q.get("ID", "?")
        print(f"\n--- Q{qid}: {q['question']} ---")
        print(f"    anchor_time: {make_anchor_time(q['query_time']['date'], q['query_time']['time'])}")
        try:
            r = await run_question(orchestrator, q, args.max_rounds)
            pred = r["final_skill_state"].get("candidate_answer", "")
            gt = r["ground_truth"]
            print(f"    selected_skill: {r['selected_skill']}")
            print(f"    prediction: {pred}  |  ground_truth: {gt}")
            results.append(r)
        except Exception as e:
            print(f"    ERROR: {e}")
            results.append({"ID": qid, "error": str(e)})

    output_path = Path(args.output)
    output_path.write_text(json.dumps(results, ensure_ascii=False, indent=2))
    print(f"\nResults saved to {output_path}")


if __name__ == "__main__":
    asyncio.run(main())
