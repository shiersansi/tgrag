import argparse
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parent
DEFAULT_EGOLIFE_QA_DIR = Path("/home2/gyt/project05/WorldMM/data/EgoLife/EgoLifeQA")
DEFAULT_EGOLIFE_QA_FILES = [
    DEFAULT_EGOLIFE_QA_DIR / "01.json",
    DEFAULT_EGOLIFE_QA_DIR / "02.json",
    DEFAULT_EGOLIFE_QA_DIR / "03.json",
    DEFAULT_EGOLIFE_QA_DIR / "04.json",
    DEFAULT_EGOLIFE_QA_DIR / "05.json",
]
DEFAULT_OUTPUT_DIR = REPO_ROOT.parent / f"output_skill_eval_v5_egolife_full_{time.strftime('%Y%m%d_%H%M%S')}"
DEFAULT_RUNNER = REPO_ROOT / "run_skill_agentic_eval_v2.py"
DEFAULT_SKILL_REGISTRY = REPO_ROOT / "skill_runtime_v2" / "skill_registry_v4_adaptive.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run full EgoLife evaluation in multiple shards and merge the results."
    )
    parser.add_argument(
        "--qa-json-paths",
        nargs="*",
        default=[str(path) for path in DEFAULT_EGOLIFE_QA_FILES],
        help="Input EgoLife QA json files. Defaults to 01.json-05.json.",
    )
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--num-shards", type=int, default=10)
    parser.add_argument("--runner-path", default=str(DEFAULT_RUNNER))
    parser.add_argument("--python-bin", default=sys.executable)
    parser.add_argument("--dataset-mode", choices=["egolife"], default="egolife")
    parser.add_argument("--skill-registry", default=str(DEFAULT_SKILL_REGISTRY))
    parser.add_argument("--base-url", default="http://10.82.1.145:9251/v1")
    parser.add_argument("--api-key", default="EMPTY")
    parser.add_argument("--model", default="Qwen3-VL-32B-Instruct")
    parser.add_argument("--max-rounds", type=int, default=5)
    parser.add_argument("--disable-visual-memory", action="store_true")
    parser.add_argument("--egolife-graph-root", default="")
    return parser


def load_full_dataset(paths: list[str]) -> list[dict]:
    merged: list[dict] = []
    global_index = 0
    for path_str in paths:
        path = Path(path_str)
        with open(path, "r", encoding="utf-8") as f:
            items = json.load(f)
        for local_index, item in enumerate(items):
            cloned = dict(item)
            cloned["_source_file"] = path.name
            cloned["_source_local_index"] = local_index
            cloned["_global_index"] = global_index
            merged.append(cloned)
            global_index += 1
    return merged


def split_into_shards(items: list[dict], num_shards: int) -> list[list[dict]]:
    if num_shards <= 0:
        raise ValueError("--num-shards must be > 0")
    shard_size = math.ceil(len(items) / num_shards) if items else 0
    return [items[idx * shard_size : (idx + 1) * shard_size] for idx in range(num_shards)]


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)


def spawn_shard(
    *,
    shard_index: int,
    shard_path: Path,
    result_path: Path,
    log_path: Path,
    args,
) -> tuple[subprocess.Popen, object]:
    env = os.environ.copy()
    extra_pythonpaths = [str(REPO_ROOT), str(REPO_ROOT.parent)]
    current_pythonpath = env.get("PYTHONPATH", "")
    if current_pythonpath:
        extra_pythonpaths.append(current_pythonpath)
    env["PYTHONPATH"] = ":".join(extra_pythonpaths)
    env["OPENAI_API_KEY"] = args.api_key
    env["OPENAI_BASE_URL"] = args.base_url

    cmd = [
        args.python_bin,
        args.runner_path,
        "--dataset-mode",
        args.dataset_mode,
        "--qa-json-path",
        str(shard_path),
        "--output-result-path",
        str(result_path),
        "--limit",
        "0",
        "--max-rounds",
        str(args.max_rounds),
        "--skill-registry",
        args.skill_registry,
        "--base-url",
        args.base_url,
        "--api-key",
        args.api_key,
        "--model",
        args.model,
    ]
    if args.disable_visual_memory:
        cmd.append("--disable-visual-memory")
    if args.egolife_graph_root:
        cmd.extend(["--egolife-graph-root", args.egolife_graph_root])

    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_file = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log_file,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print(f"[launch] shard={shard_index:02d} pid={proc.pid} items={count_items(shard_path)}")
    return proc, log_file


def count_items(path: Path) -> int:
    with open(path, "r", encoding="utf-8") as f:
        return len(json.load(f))


def wait_for_processes(running: list[tuple[int, subprocess.Popen, object, Path]]) -> list[dict]:
    statuses: list[dict] = []
    pending = {shard_index: (proc, log_file, result_path) for shard_index, proc, log_file, result_path in running}
    while pending:
        time.sleep(20)
        finished_now: list[int] = []
        for shard_index, (proc, _, result_path) in pending.items():
            code = proc.poll()
            if code is None:
                continue
            finished_now.append(shard_index)
            statuses.append(
                {
                    "shard_index": shard_index,
                    "return_code": code,
                    "result_path": str(result_path),
                    "result_exists": result_path.exists(),
                }
            )
            print(
                f"[finish] shard={shard_index:02d} return_code={code} "
                f"result_exists={result_path.exists()}"
            )
        for shard_index in finished_now:
            proc, log_file, _ = pending.pop(shard_index)
            log_file.close()

        still_running = sorted(pending.keys())
        if still_running:
            print(f"[wait] running_shards={still_running}")

    return sorted(statuses, key=lambda item: item["shard_index"])


def merge_results(
    *,
    shard_result_paths: list[Path],
    merged_result_path: Path,
    summary_path: Path,
    status_path: Path,
    shard_statuses: list[dict],
) -> dict:
    merged: list[dict] = []
    for path in shard_result_paths:
        if not path.exists():
            continue
        with open(path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if isinstance(payload, list):
            merged.extend(payload)

    merged.sort(key=lambda item: (item.get("_global_index", 10**9), str(item.get("ID", ""))))
    write_json(merged_result_path, merged)
    write_json(status_path, shard_statuses)

    total = len(merged)
    correct = sum(1 for item in merged if item.get("is_correct") is True)
    error_count = sum(1 for item in merged if item.get("prediction") == "ERROR")
    accuracy = (correct / total * 100.0) if total else 0.0
    summary = {
        "total": total,
        "correct": correct,
        "accuracy": accuracy,
        "error_count": error_count,
        "merged_result_path": str(merged_result_path),
        "shard_status_path": str(status_path),
    }
    write_json(summary_path, summary)
    return summary


def main() -> int:
    args = build_parser().parse_args()

    output_dir = Path(args.output_dir)
    shards_dir = output_dir / "shards"
    results_dir = output_dir / "results"
    logs_dir = output_dir / "logs"
    output_dir.mkdir(parents=True, exist_ok=True)
    shards_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)
    logs_dir.mkdir(parents=True, exist_ok=True)

    full_dataset = load_full_dataset(args.qa_json_paths)
    write_json(output_dir / "full_dataset_indexed.json", full_dataset)
    shards = split_into_shards(full_dataset, args.num_shards)

    shard_result_paths: list[Path] = []
    running: list[tuple[int, subprocess.Popen, object, Path]] = []
    shard_manifest: list[dict] = []
    for shard_index, shard_items in enumerate(shards):
        shard_path = shards_dir / f"egolife_shard_{shard_index:02d}.json"
        result_path = results_dir / f"egolife_shard_{shard_index:02d}_results.json"
        log_path = logs_dir / f"egolife_shard_{shard_index:02d}.log"
        write_json(shard_path, shard_items)
        shard_result_paths.append(result_path)
        shard_manifest.append(
            {
                "shard_index": shard_index,
                "item_count": len(shard_items),
                "shard_path": str(shard_path),
                "result_path": str(result_path),
                "log_path": str(log_path),
            }
        )
        if shard_items:
            proc, log_file = spawn_shard(
                shard_index=shard_index,
                shard_path=shard_path,
                result_path=result_path,
                log_path=log_path,
                args=args,
            )
            running.append((shard_index, proc, log_file, result_path))
        else:
            write_json(result_path, [])
    write_json(output_dir / "shard_manifest.json", shard_manifest)

    shard_statuses = wait_for_processes(running)
    summary = merge_results(
        shard_result_paths=shard_result_paths,
        merged_result_path=output_dir / "merged_results.json",
        summary_path=output_dir / "summary.json",
        status_path=output_dir / "shard_statuses.json",
        shard_statuses=shard_statuses,
    )

    print(
        f"[summary] total={summary['total']} correct={summary['correct']} "
        f"accuracy={summary['accuracy']:.2f}% errors={summary['error_count']}"
    )
    print(f"[summary] output_dir={output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
