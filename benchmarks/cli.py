from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import load_cases, read_json  # noqa: E402
from benchmarks.evaluation.runner import evaluate  # noqa: E402


def run_script(relative: str, *args: str) -> int:
    script = ROOT / relative
    return subprocess.call([sys.executable, str(script), *args], cwd=ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.cli", description="SportsAI benchmark utility")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list")
    show = sub.add_parser("show")
    show.add_argument("case_id")

    fetch = sub.add_parser("fetch")
    fetch.add_argument("--case", choices=["sportreason", "sportu", "all"], default="all")
    fetch.add_argument("--refresh", action="store_true")
    fetch.add_argument("--include-videos", action="store_true")

    sub.add_parser("prepare")
    sub.add_parser("build-db")
    validate = sub.add_parser("validate")
    validate.add_argument("--strict-external", action="store_true")
    validate.add_argument("--require-sportu-videos", action="store_true")

    ev = sub.add_parser("evaluate")
    ev.add_argument("--case", required=True)
    ev.add_argument("--predictions", required=True, type=Path)
    ev.add_argument("--output", type=Path)

    comp = sub.add_parser("compare")
    comp.add_argument("results", nargs="+", type=Path)

    args = parser.parse_args()
    if args.command == "list":
        for case in load_cases():
            print(f"{case.get('id')}\t{case.get('title')}")
        return 0
    if args.command == "show":
        case = next((c for c in load_cases() if c.get("id") == args.case_id), None)
        if case is None:
            raise SystemExit(f"Unknown case: {args.case_id}")
        print(json.dumps(case, ensure_ascii=False, indent=2))
        return 0
    if args.command == "fetch":
        values = ["--case", args.case]
        if args.refresh:
            values.append("--refresh")
        if args.include_videos:
            values.append("--include-videos")
        return run_script("benchmarks/scripts/fetch_external_data.py", *values)
    if args.command == "prepare":
        return run_script("benchmarks/scripts/prepare_benchmarks.py")
    if args.command == "build-db":
        return run_script("benchmarks/data/build_db.py")
    if args.command == "validate":
        values = []
        if args.strict_external:
            values.append("--strict-external")
        if args.require_sportu_videos:
            values.append("--require-sportu-videos")
        return run_script("benchmarks/scripts/validate_benchmarks.py", *values)
    if args.command == "evaluate":
        result = evaluate(args.case, args.predictions)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if args.output:
            from benchmarks.common import write_json
            write_json(args.output, result)
        return 0
    if args.command == "compare":
        from benchmarks.evaluation.compare_runs import compare
        print(json.dumps(compare(args.results), ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
