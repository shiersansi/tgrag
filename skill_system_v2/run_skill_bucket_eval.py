import argparse
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

from openai import AsyncOpenAI


REPO_ROOT = Path(__file__).resolve().parent
os.chdir(REPO_ROOT)
sys.path.insert(0, str(REPO_ROOT))

import run_agentic_eval_eonlyy as legacy  # noqa: E402
from skill_runtime_v1.llm import OpenAICompatibleLLMClient  # noqa: E402
from skill_runtime_v1.registry import SkillRegistry  # noqa: E402
from skill_runtime_v1.selector import SkillSelector  # noqa: E402
from skill_runtime_v1.types import QuestionContext, SelectionInput  # noqa: E402


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Bucket questions by selected skill and run eval in 4 processes.")
    p.add_argument("--dataset-mode", choices=["egolife", "videomme"], default="egolife")
    p.add_argument("--qa-json-path", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--per-skill", type=int, default=10)
    p.add_argument("--max-rounds", type=int, default=5)
    p.add_argument("--base-url", default=legacy.MY_LLM_URL)
    p.add_argument("--api-key", default=legacy.MY_LLM_KEY)
    p.add_argument("--model", default=legacy.MODEL_NAME)
    p.add_argument(
        "--skill-registry",
        default=str(REPO_ROOT / "skill_runtime_v1" / "skill_registry_v2.json"),
    )
    return p


def _override_legacy_llm(base_url: str, api_key: str, model: str) -> None:
    legacy.MY_LLM_URL = base_url
    legacy.MY_LLM_KEY = api_key
    legacy.MODEL_NAME = model
    legacy.llm_client = AsyncOpenAI(api_key=api_key, base_url=base_url)


def _build_options_dict(question_data: dict) -> dict[str, str]:
    return {
        "A": question_data["choice_a"],
        "B": question_data["choice_b"],
        "C": question_data["choice_c"],
        "D": question_data["choice_d"],
    }


async def route_first_n_per_skill(
    *,
    qa_dataset: list[dict],
    registry: SkillRegistry,
    selector: SkillSelector,
    per_skill: int,
) -> tuple[dict[str, list[dict]], list[dict]]:
    target_skills = [spec.name for spec in registry.list()]
    buckets: dict[str, list[dict]] = {name: [] for name in target_skills}
    routed_meta: list[dict] = []

    concurrency = 8

    async def _classify(item: dict) -> tuple[dict, str, str]:
        date_str = item["query_time"]["date"]
        time_str = item["query_time"]["time"]
        abs_seconds = legacy.calculate_absolute_seconds(date_str, time_str)
        anchor_time_str = legacy.seconds_to_time_str(abs_seconds)
        blackboard = legacy.TemporalBlackboard(0, abs_seconds)

        question_text = f"{item['question']} ({item.get('question_chinese', '')})"
        question = QuestionContext(
            question=question_text,
            options=_build_options_dict(item),
            anchor_time_str=anchor_time_str,
        )

        sel = await selector.select(
            SelectionInput(
                question=question,
                blackboard_state=blackboard.render_planner_view(),
                search_history=[],
            )
        )
        return item, sel.skill_name, sel.reason

    it = iter(qa_dataset)
    in_flight: set[asyncio.Task] = set()
    processed = 0

    def _filled() -> bool:
        return all(len(buckets[s]) >= per_skill for s in target_skills)

    async def _spawn_next() -> bool:
        try:
            item = next(it)
        except StopIteration:
            return False
        t = asyncio.create_task(_classify(item))
        in_flight.add(t)
        return True

    for _ in range(concurrency):
        if not await _spawn_next():
            break

    while in_flight:
        done, pending = await asyncio.wait(in_flight, return_when=asyncio.FIRST_COMPLETED)
        in_flight = set(pending)
        for fut in done:
            item, skill_name, reason = await fut
            processed += 1
            routed_meta.append(
                {
                    "ID": item.get("ID", ""),
                    "question": item.get("question", ""),
                    "selected_skill": skill_name,
                    "selection_reason": reason,
                }
            )

            if skill_name in buckets and len(buckets[skill_name]) < per_skill:
                buckets[skill_name].append(item)

            if processed % 10 == 0 or _filled():
                snapshot = {s: len(buckets[s]) for s in target_skills}
                print(f"[bucket-route] processed={processed}/{len(qa_dataset)} buckets={snapshot}")

            if _filled():
                for t in in_flight:
                    t.cancel()
                await asyncio.gather(*in_flight, return_exceptions=True)
                return buckets, routed_meta

        while len(in_flight) < concurrency and not _filled():
            if not await _spawn_next():
                break

    return buckets, routed_meta


def _write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def _spawn_eval_process(
    *,
    python_bin: str,
    skill_name: str,
    dataset_mode: str,
    bucket_path: Path,
    result_path: Path,
    log_path: Path,
    skill_registry: str,
    base_url: str,
    api_key: str,
    model: str,
    max_rounds: int,
) -> tuple[subprocess.Popen, object]:
    cmd = [
        python_bin,
        str(REPO_ROOT / "run_skill_agentic_eval.py"),
        "--dataset-mode",
        dataset_mode,
        "--qa-json-path",
        str(bucket_path),
        "--output-result-path",
        str(result_path),
        "--limit",
        "0",  # bucket file already contains exactly the questions to run
        "--max-rounds",
        str(max_rounds),
        "--skill-registry",
        skill_registry,
        "--base-url",
        base_url,
        "--api-key",
        api_key,
        "--model",
        model,
        "--force-skill",
        skill_name,
    ]
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_f = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        stdout=log_f,
        stderr=subprocess.STDOUT,
        text=True,
    )
    return proc, log_f


async def main(args) -> int:
    _override_legacy_llm(args.base_url, args.api_key, args.model)
    registry = SkillRegistry(args.skill_registry)
    runtime_llm = OpenAICompatibleLLMClient(
        base_url=args.base_url,
        api_key=args.api_key,
        model=args.model,
    )
    selector = SkillSelector(registry, runtime_llm)

    with open(args.qa_json_path, "r", encoding="utf-8") as f:
        qa_dataset = json.load(f)

    out_dir = Path(args.output_dir)
    buckets, routed_meta = await route_first_n_per_skill(
        qa_dataset=qa_dataset,
        registry=registry,
        selector=selector,
        per_skill=args.per_skill,
    )

    buckets_dir = out_dir / "buckets"
    results_dir = out_dir / "results"
    logs_dir = out_dir / "logs"
    buckets_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    _write_json(out_dir / "routing_trace.json", routed_meta)

    procs: list[tuple[str, subprocess.Popen, object]] = []
    python_bin = sys.executable
    for skill_name, items in buckets.items():
        bucket_path = buckets_dir / f"{skill_name}.json"
        result_path = results_dir / f"{skill_name}_results.json"
        log_path = logs_dir / f"{skill_name}.log"
        _write_json(bucket_path, items)
        if not items:
            _write_json(
                result_path,
                [
                    {
                        "warning": "No questions routed to this skill (bucket is empty).",
                        "skill_name": skill_name,
                    }
                ],
            )
            continue

        proc, log_f = _spawn_eval_process(
            python_bin=python_bin,
            skill_name=skill_name,
            dataset_mode=args.dataset_mode,
            bucket_path=bucket_path,
            result_path=result_path,
            log_path=log_path,
            skill_registry=args.skill_registry,
            base_url=args.base_url,
            api_key=args.api_key,
            model=args.model,
            max_rounds=args.max_rounds,
        )
        procs.append((skill_name, proc, log_f))

    exit_code = 0
    for skill_name, proc, _ in procs:
        code = proc.wait()
        if code != 0:
            exit_code = code or 1
            print(f"[bucket-eval] skill={skill_name} exited with code={code}")
    for _, _, log_f in procs:
        try:
            log_f.close()
        except Exception:
            pass

    print(f"[bucket-eval] output_dir={out_dir}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(build_parser().parse_args())))
