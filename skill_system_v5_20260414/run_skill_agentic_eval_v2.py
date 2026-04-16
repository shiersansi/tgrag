import argparse
import asyncio
import json
import os
import sys
from collections import OrderedDict
from pathlib import Path

from openai import AsyncOpenAI


REPO_ROOT = Path(__file__).resolve().parent
os.chdir(REPO_ROOT)
sys.path.insert(0, str(REPO_ROOT))

import run_agentic_eval_eonlyy as legacy  # noqa: E402
from skill_runtime_v2.executor import SkillExecutor  # noqa: E402
from skill_runtime_v1.legacy_backend import LegacyTemporalGraphBackend  # noqa: E402
from skill_runtime_v1.llm import OpenAICompatibleLLMClient  # noqa: E402
from skill_runtime_v1.orchestrator import SkillOrchestrator  # noqa: E402
from skill_runtime_v1.registry import SkillRegistry  # noqa: E402
from skill_runtime_v2.selector import SkillSelector  # noqa: E402
from skill_runtime_v1.types import QuestionContext  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Standalone skill-based agentic eval runner.")
    parser.add_argument("--dataset-mode", choices=["egolife", "videomme"], default="egolife")
    parser.add_argument("--qa-json-path", default="")
    parser.add_argument("--output-result-path", required=True)
    parser.add_argument("--videomme-graph-root", default=legacy.DEFAULT_VIDEOMME_GRAPH_ROOT)
    parser.add_argument("--egolife-graph-root", default=legacy.DEFAULT_EGOLIFE_GRAPH_ROOT)
    parser.add_argument("--disable-visual-memory", action="store_true")
    parser.add_argument("--base-url", default=legacy.MY_LLM_URL)
    parser.add_argument("--api-key", default=legacy.MY_LLM_KEY)
    parser.add_argument("--model", default=legacy.MODEL_NAME)
    parser.add_argument(
        "--skill-registry",
        default=str(REPO_ROOT / "skill_runtime_v2" / "skill_registry_v4_adaptive.json"),
    )
    parser.add_argument(
        "--force-skill",
        default="",
        help="Force using a specific skill for all questions (skips skill selection).",
    )
    parser.add_argument("--max-rounds", type=int, default=5)
    parser.add_argument("--limit", type=int, default=0)
    return parser


def _override_legacy_llm(base_url: str, api_key: str, model: str) -> None:
    legacy.MY_LLM_URL = base_url
    legacy.MY_LLM_KEY = api_key
    legacy.MODEL_NAME = model
    legacy.llm_client = AsyncOpenAI(api_key=api_key, base_url=base_url)


def _build_options_text(question_data: dict) -> tuple[dict[str, str], str]:
    options_dict = {
        "A": question_data["choice_a"],
        "B": question_data["choice_b"],
        "C": question_data["choice_c"],
        "D": question_data["choice_d"],
    }
    options_text = "\n".join(f"{key}: {value}" for key, value in options_dict.items())
    return options_dict, options_text


async def process_single_question_with_skills(
    *,
    question_data: dict,
    graphs: dict,
    orchestrator: SkillOrchestrator,
    visual_memory=None,
    min_scale_chunk_store_path: str = "",
    min_scale_name: str = "",
    max_rounds: int = 5,
) -> dict:
    q_id = question_data.get("ID", "Unknown")
    question_text = question_data["question"]
    date_str = question_data["query_time"]["date"]
    time_str = question_data["query_time"]["time"]
    abs_seconds = legacy.calculate_absolute_seconds(date_str, time_str)
    anchor_time_str = legacy.seconds_to_time_str(abs_seconds)
    options_dict, options_text = _build_options_text(question_data)

    print("\n" + "=" * 60)
    print(f"🎬 Skill Runtime solving [ID: {q_id}]")
    print(f"❓ {question_text}")
    print("=" * 60)

    if visual_memory is not None:
        worldmm_safe_time = legacy.get_worldmm_until_time(anchor_time_str)
        visual_memory.reset_index()
        visual_memory.index(until_time=worldmm_safe_time)

    blackboard = legacy.TemporalBlackboard(0, abs_seconds)
    backend = LegacyTemporalGraphBackend(
        legacy=legacy,
        graphs=graphs,
        blackboard=blackboard,
        question_text=question_text,
        options_text=options_text,
        abs_seconds=abs_seconds,
        visual_memory=visual_memory,
        min_scale_chunk_store_path=min_scale_chunk_store_path,
        min_scale_name=min_scale_name,
    )
    question = QuestionContext(
        question=question_text,
        options=options_dict,
        anchor_time_str=anchor_time_str,
    )

    run_result = await orchestrator.run(
        question=question,
        blackboard_state=blackboard.render_planner_view(),
        backend=backend,
        max_rounds=max_rounds,
    )

    final_text_evidence, final_image_paths = backend.build_judge_payload()
    judge_text_prompt = legacy.JUDGE_PROMPT.format(
        question=question_text,
        options=options_text,
        anchor_time=anchor_time_str,
        evidence=final_text_evidence,
    )
    judge_user_content = [{"type": "text", "text": judge_text_prompt}]
    for path in final_image_paths:
        judge_user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{legacy.local_path_to_base64(path)}"},
            }
        )
    judge_response = await legacy.call_qwen_multimodal("You are the final reasoning engine.", judge_user_content)
    judge_dict = legacy.parse_json_from_response(judge_response) or {}
    prediction = str(judge_dict.get("answer", ""))
    ground_truth = question_data.get("answer", question_data.get("ground_truth", ""))
    is_correct = prediction == ground_truth

    return {
        "ID": q_id,
        "question": question_text,
        "ground_truth": ground_truth,
        "prediction": prediction,
        "is_correct": is_correct,
        "reasoning": judge_dict,
        "selected_skill": run_result.selection.skill_name,
        "selection_reason": run_result.selection.reason,
        "skill_final_state": run_result.final_skill_state.to_dict(),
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
            for item in run_result.execution_trace
        ],
        "planner_history": [
            {
                "round_index": item.round_index,
                "skill_name": item.skill_name,
                "stage": item.stage,
                "action": item.action,
                "query": item.query,
                "time_window": item.time_window,
                "note": item.note,
            }
            for item in run_result.search_history
        ],
        "blackboard_timeline": final_text_evidence,
    }


async def main(args):
    _override_legacy_llm(args.base_url, args.api_key, args.model)

    registry = SkillRegistry(args.skill_registry)
    runtime_llm = OpenAICompatibleLLMClient(
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
    )
    selector = SkillSelector(registry, runtime_llm)
    executor = SkillExecutor(registry, runtime_llm)
    orchestrator = SkillOrchestrator(selector, executor)

    if args.force_skill:
        try:
            registry.get(args.force_skill)
        except KeyError as e:
            raise ValueError(
                f"--force-skill {args.force_skill!r} not found in registry {args.skill_registry!r}"
            ) from e

        from skill_runtime_v1.types import SelectionResult, SkillRuntimeState  # noqa: E402

        class ForcedSkillSelector:
            def __init__(self, registry: SkillRegistry, skill_name: str):
                self.registry = registry
                self.skill_name = skill_name

            async def select(self, selection_input) -> SelectionResult:  # type: ignore[override]
                spec = self.registry.get(self.skill_name)
                state = SkillRuntimeState.from_template(self.skill_name, spec.state_template)
                return SelectionResult(
                    skill_name=self.skill_name,
                    reason="FORCED",
                    initial_state=state,
                )

        orchestrator = SkillOrchestrator(ForcedSkillSelector(registry, args.force_skill), executor)  # type: ignore[arg-type]

    runtime_args = argparse.Namespace(
        dataset_mode=args.dataset_mode,
        qa_json_path=args.qa_json_path or None,
        output_result_path=args.output_result_path,
        videomme_graph_root=args.videomme_graph_root,
        egolife_graph_root=args.egolife_graph_root,
        disable_visual_memory=args.disable_visual_memory,
    )
    runtime = legacy.get_runtime_settings(runtime_args)
    legacy.set_active_scale_configs(runtime["scale_configs"])

    graphs = {}
    graph_cache = OrderedDict()
    if runtime["use_dynamic_video_graphs"]:
        print(f"⏳ Video-MME mode: mounting per-video graphs from {runtime['videomme_graph_root']} ...")
    else:
        print("⏳ Mounting temporal graphs for skill-based eval ...")
        graphs = legacy.mount_graphs_from_paths(legacy.GRAPH_CONFIGS)

    visual_memory = legacy.load_visual_memory_if_needed(runtime["visual_memory_enabled"])

    with open(runtime["qa_json_path"], "r", encoding="utf-8") as f:
        qa_dataset = json.load(f)
    if args.limit > 0:
        qa_dataset = qa_dataset[: args.limit]

    results_log = []
    correct_count = 0
    min_scale_name = legacy.ACTIVE_SCALE_CONFIGS[0]["scale_name"] if legacy.ACTIVE_SCALE_CONFIGS else ""
    for qa_item in qa_dataset:
        try:
            question_graphs = graphs
            min_scale_chunk_store_path = ""
            if runtime["use_dynamic_video_graphs"]:
                question_graphs = legacy.get_videomme_graphs_for_video(
                    video_id=qa_item.get("video_id", ""),
                    graph_root=runtime["videomme_graph_root"],
                    graph_cache=graph_cache,
                )
                if min_scale_name:
                    min_scale_chunk_store_path = str(
                        Path(runtime["videomme_graph_root"])
                        / qa_item.get("video_id", "")
                        / min_scale_name
                        / "kv_store_text_chunks.json"
                    )
            elif legacy.ACTIVE_SCALE_CONFIGS:
                min_scale_chunk_store_path = str(
                    Path(legacy.ACTIVE_SCALE_CONFIGS[0]["graph_path"]) / "kv_store_text_chunks.json"
                )
            result = await process_single_question_with_skills(
                question_data=qa_item,
                graphs=question_graphs,
                orchestrator=orchestrator,
                visual_memory=visual_memory,
                min_scale_chunk_store_path=min_scale_chunk_store_path,
                min_scale_name=min_scale_name,
                max_rounds=args.max_rounds,
            )
            results_log.append(result)
            if result["is_correct"]:
                correct_count += 1
        except Exception as e:
            results_log.append(
                {
                    "ID": qa_item.get("ID", "Unknown"),
                    "prediction": "ERROR",
                    "is_correct": False,
                    "reasoning": str(e),
                    "selected_skill": "ERROR",
                    "execution_trace": [],
                    "planner_history": [],
                    "blackboard_timeline": "ERROR",
                }
            )
        with open(args.output_result_path, "w", encoding="utf-8") as f:
            json.dump(results_log, f, ensure_ascii=False, indent=2)

    total = len(results_log)
    accuracy = (correct_count / total * 100) if total else 0.0
    print("\n" + "🚀" * 20)
    print(f"📊 Skill eval finished! total={total} accuracy={accuracy:.2f}%")
    print("🚀" * 20)


if __name__ == "__main__":
    asyncio.run(main(build_parser().parse_args()))
