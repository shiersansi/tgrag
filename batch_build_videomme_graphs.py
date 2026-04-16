#!/usr/bin/env python3
"""Serial batch runner for building Video-MME graphs with resumable index ranges."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path


DEFAULT_GRANULARITIES = ("30sec", "10sec", "3min", "10min")


def parse_args() -> argparse.Namespace:
    repo_root = Path(__file__).resolve().parent
    default_caption_root = Path("/home2/gyt/projectAAA/WorldMM/data/Video-MME/caption")
    default_output_root = repo_root / "output_mme" 

    parser = argparse.ArgumentParser(
        description="Build Temporal-GraphRAG graphs for Video-MME captions serially.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--caption-root",
        type=Path,
        default=default_caption_root,
        help="Root directory containing <video_id>/<granularity>.json caption files.",
    )
    parser.add_argument(
        "--output-root",
        type=Path,
        default=default_output_root,
        help="Root directory where per-video graph folders will be created.",
    )
    parser.add_argument(
        "--build-graph-script",
        type=Path,
        default=repo_root / "build_graph.py",
        help="Path to build_graph.py.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Optional config path passed through to build_graph.py.",
    )
    parser.add_argument(
        "--python-executable",
        type=str,
        default=sys.executable,
        help="Python executable used to invoke build_graph.py.",
    )
    parser.add_argument(
        "--granularities",
        type=str,
        default=",".join(DEFAULT_GRANULARITIES),
        help="Comma-separated granularity list.",
    )
    parser.add_argument(
        "--start-index",
        type=int,
        default=1,
        help="1-based inclusive start video index after sorting video IDs.",
    )
    parser.add_argument(
        "--end-index",
        type=int,
        default=None,
        help="1-based inclusive end video index after sorting video IDs.",
    )
    parser.add_argument(
        "--chunk-size",
        type=int,
        default=None,
        help="Optional chunk size override forwarded to build_graph.py.",
    )
    parser.add_argument(
        "--chunk-overlap",
        type=int,
        default=None,
        help="Optional chunk overlap override forwarded to build_graph.py.",
    )
    parser.add_argument(
        "--fail-fast",
        action="store_true",
        help="Stop immediately when one build task fails.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Rebuild even if a completion marker already exists.",
    )
    parser.add_argument(
        "--list-only",
        action="store_true",
        help="Only print the selected video index mapping without running builds.",
    )
    return parser.parse_args()


def parse_granularities(raw: str) -> list[str]:
    values = [item.strip() for item in raw.split(",") if item.strip()]
    if not values:
        raise ValueError("At least one granularity is required.")
    return values


def get_video_ids(caption_root: Path) -> list[str]:
    if not caption_root.is_dir():
        raise FileNotFoundError(f"Caption root not found: {caption_root}")
    return sorted(path.name for path in caption_root.iterdir() if path.is_dir())


def clamp_range(total: int, start_index: int, end_index: int | None) -> tuple[int, int]:
    if total == 0:
        raise ValueError("No video folders found.")
    if start_index < 1:
        raise ValueError("--start-index must be >= 1")
    if end_index is None:
        end_index = total
    if end_index < start_index:
        raise ValueError("--end-index must be >= --start-index")
    if start_index > total:
        raise ValueError(f"--start-index {start_index} exceeds total video count {total}")
    end_index = min(end_index, total)
    return start_index, end_index


def write_index_map(output_root: Path, video_ids: list[str]) -> None:
    output_root.mkdir(parents=True, exist_ok=True)
    index_map = [
        {"index": idx, "video_id": video_id}
        for idx, video_id in enumerate(video_ids, start=1)
    ]
    (output_root / "video_index_map.json").write_text(
        json.dumps(index_map, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def build_command(
    args: argparse.Namespace,
    caption_file: Path,
    output_dir: Path,
) -> list[str]:
    cmd = [
        args.python_executable,
        str(args.build_graph_script),
        "--output_dir",
        str(output_dir),
        "--corpus_path",
        str(caption_file),
    ]
    if args.config is not None:
        cmd.extend(["--config", str(args.config)])
    if args.chunk_size is not None:
        cmd.extend(["--chunk_size", str(args.chunk_size)])
    if args.chunk_overlap is not None:
        cmd.extend(["--chunk_overlap", str(args.chunk_overlap)])
    return cmd


def write_status(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    args = parse_args()
    repo_root = Path(__file__).resolve().parent
    granularities = parse_granularities(args.granularities)
    video_ids = get_video_ids(args.caption_root)
    start_index, end_index = clamp_range(len(video_ids), args.start_index, args.end_index)
    write_index_map(args.output_root, video_ids)

    selected = list(enumerate(video_ids, start=1))[start_index - 1 : end_index]
    print(f"Total videos: {len(video_ids)}")
    print(f"Selected range: {start_index}-{end_index} ({len(selected)} videos)")
    print(f"Granularities: {', '.join(granularities)}")
    print(f"Output root: {args.output_root}")

    for idx, video_id in selected:
        print(f"[{idx:03d}] {video_id}")

    if args.list_only:
        return 0

    completed = 0
    skipped = 0
    failed = 0

    for idx, video_id in selected:
        video_dir = args.caption_root / video_id
        video_output_root = args.output_root / video_id
        video_output_root.mkdir(parents=True, exist_ok=True)

        for granularity in granularities:
            caption_file = video_dir / f"{granularity}.json"
            output_dir = video_output_root / granularity
            output_dir.mkdir(parents=True, exist_ok=True)

            done_marker = output_dir / ".build_done.json"
            failed_marker = output_dir / ".build_failed.json"
            log_path = output_dir / "build.log"

            if not caption_file.exists():
                print(f"[{idx:03d}] {video_id} {granularity}: missing caption file, skipped")
                skipped += 1
                continue

            if done_marker.exists() and not args.force:
                print(f"[{idx:03d}] {video_id} {granularity}: already done, skipped")
                skipped += 1
                continue

            cmd = build_command(args, caption_file, output_dir)
            started_at = time.time()
            print(f"[{idx:03d}] {video_id} {granularity}: running")

            with log_path.open("w", encoding="utf-8") as log_file:
                log_file.write("Command:\n")
                log_file.write(" ".join(cmd) + "\n\n")
                log_file.flush()
                result = subprocess.run(
                    cmd,
                    cwd=repo_root,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    text=True,
                    env=os.environ.copy(),
                )

            duration_sec = round(time.time() - started_at, 2)
            status_payload = {
                "video_index": idx,
                "video_id": video_id,
                "granularity": granularity,
                "caption_file": str(caption_file),
                "output_dir": str(output_dir),
                "command": cmd,
                "returncode": result.returncode,
                "duration_sec": duration_sec,
            }

            if result.returncode == 0:
                if failed_marker.exists():
                    failed_marker.unlink()
                write_status(done_marker, status_payload)
                print(f"[{idx:03d}] {video_id} {granularity}: done in {duration_sec}s")
                completed += 1
            else:
                write_status(failed_marker, status_payload)
                print(
                    f"[{idx:03d}] {video_id} {granularity}: failed "
                    f"(code {result.returncode}), see {log_path}"
                )
                failed += 1
                if args.fail_fast:
                    print("Stopping due to --fail-fast")
                    return 1

    print(
        f"Finished. completed={completed}, skipped={skipped}, failed={failed}, "
        f"selected_videos={len(selected)}"
    )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
