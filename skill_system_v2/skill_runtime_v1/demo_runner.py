from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from .executor import SkillExecutor
from .llm import OpenAICompatibleLLMClient
from .orchestrator import SkillOrchestrator
from .registry import SkillRegistry
from .selector import SkillSelector
from .stub_backend import EchoBackend
from .types import QuestionContext


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Standalone skill runtime demo.")
    parser.add_argument("--question", required=True)
    parser.add_argument("--choice-a", default="")
    parser.add_argument("--choice-b", default="")
    parser.add_argument("--choice-c", default="")
    parser.add_argument("--choice-d", default="")
    parser.add_argument("--anchor-time", default="")
    parser.add_argument("--blackboard", default="[EMPTY BLACKBOARD]")
    parser.add_argument("--base-url", required=True)
    parser.add_argument("--api-key", default="EMPTY")
    parser.add_argument("--model", required=True)
    parser.add_argument(
        "--registry",
        default=str(Path(__file__).with_name("skill_registry_v2.json")),
    )
    parser.add_argument("--max-rounds", type=int, default=3)
    return parser


async def _main() -> None:
    args = build_parser().parse_args()
    registry = SkillRegistry(args.registry)
    llm = OpenAICompatibleLLMClient(
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
    )
    selector = SkillSelector(registry, llm)
    executor = SkillExecutor(registry, llm)
    orchestrator = SkillOrchestrator(selector, executor)

    question = QuestionContext(
        question=args.question,
        options={
            "A": args.choice_a,
            "B": args.choice_b,
            "C": args.choice_c,
            "D": args.choice_d,
        },
        anchor_time_str=args.anchor_time,
    )
    result = await orchestrator.run(
        question=question,
        blackboard_state=args.blackboard,
        backend=EchoBackend(),
        max_rounds=args.max_rounds,
    )
    payload = {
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
                "updated_skill_state": item.updated_skill_state.to_dict(),
            }
            for item in result.execution_trace
        ],
        "search_history": [record.__dict__ for record in result.search_history],
        "blackboard_state": result.blackboard_state,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(_main())
