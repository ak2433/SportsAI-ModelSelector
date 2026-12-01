"""SportsAI Data and Evaluation Framework research release."""

import argparse
import csv
from pathlib import Path
from urllib.error import URLError

from benchmarks.common import iter_jsonl, read_json, write_json

from .arithmetic import arithmetic_analysis
from .benchmark import SEED, build, write_benchmark
from .comparison import compare_files
from .datasets import SOURCES
from .report import report
from .runner import run
from .scoring import evaluate, validate_references
from .validation import audit
from .verification import verify


def positive(value):
    integer = int(value)
    if integer < 1:
        raise argparse.ArgumentTypeError("Must be positive")
    return integer


def save_evaluation(out, summary, detail):
    write_json(out / "evaluation.json", summary)
    write_json(out / "per_question.json", detail)
    with (out / "per_question.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(detail[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(detail)


def fixture(out):
    questions = [
        {"id": "fixture-1", "sport": "synthetic", "category": "calculation", "difficulty": "easy",
         "question": "What is the combined point count?", "evidence": "Example A: 2. Example B: 3."},
        {"id": "fixture-2", "sport": "synthetic", "category": "retrieval", "difficulty": "easy",
         "question": "Which side recorded two points?", "evidence": "Example A: 2. Example B: 3.",
         "options": {"A": "Example A", "B": "Example B"}},
    ]
    refs = [
        {"id": "fixture-1", "answer": 5, "rule": {"type": "numeric"}, "scoreable": True},
        {"id": "fixture-2", "answer": "A", "rule": {"type": "choice"}, "scoreable": True},
    ]
    public, private = write_benchmark(out, questions, refs,
                                     {"version": "synthetic-fixture-v1", "kind": "software_fixture"})
    rows = [{"id": "fixture-1", "answer": "5"}, {"id": "fixture-2", "answer": "B"}]
    metadata = {"model": "synthetic-fixture", "run_kind": "software_fixture"}
    write_json(out / "predictions.json", {"metadata": metadata, "predictions": rows})
    summary, detail = evaluate(public, private, rows, metadata["model"], metadata)
    save_evaluation(out, summary, detail)
    report(summary, out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="command")
    validate_cmd = sub.add_parser("validate", help="Audit local Parquet schemas and coverage")
    validate_cmd.add_argument("--data-root", type=Path, default=Path("datasets"))
    validate_cmd.add_argument("--out", type=Path, required=True)
    validate_cmd.add_argument("--sport", choices=SOURCES, action="append")
    verify_cmd = sub.add_parser("verify", help="Independently verify the locked v1.0 benchmark")
    verify_cmd.add_argument("--benchmark", type=Path, required=True)
    verify_cmd.add_argument("--lock", type=Path, required=True)
    verify_cmd.add_argument("--data-root", type=Path, required=True)
    verify_cmd.add_argument("--out", type=Path, required=True)

    build_cmd = sub.add_parser("build", help="Generate deterministic public questions and references")
    build_cmd.add_argument("--data-root", type=Path, default=Path("datasets"))
    build_cmd.add_argument("--out", type=Path, required=True)
    build_cmd.add_argument("--sport", choices=SOURCES, action="append")
    build_cmd.add_argument("--per-sport", type=positive, default=30)
    build_cmd.add_argument("--seed", type=int, default=SEED)

    run_cmd = sub.add_parser("run", help="Run or resume an installed Ollama model")
    run_cmd.add_argument("--questions", type=Path, required=True)
    run_cmd.add_argument("--out", type=Path, required=True)
    run_cmd.add_argument("--model", default="qwen2.5:3b")
    run_cmd.add_argument("--max-requests", type=positive)
    run_cmd.add_argument("--timeout", type=positive, default=90)
    run_cmd.add_argument("--arithmetic-probe", action="store_true",
                         help="Exploratory multi-step prompt; use a separate output file")

    evaluate_cmd = sub.add_parser("evaluate", help="Score saved JSON or JSONL predictions")
    evaluate_cmd.add_argument("--benchmark", type=Path, required=True)
    evaluate_cmd.add_argument("--predictions", type=Path, required=True)
    evaluate_cmd.add_argument("--model")
    evaluate_cmd.add_argument("--scoring", choices=("strict", "normalized"), default="strict")
    evaluate_cmd.add_argument("--out", type=Path, required=True)

    compare_cmd = sub.add_parser("compare", help="Compare two matched full-model runs")
    compare_cmd.add_argument("--benchmark", type=Path, required=True)
    compare_cmd.add_argument("--predictions", type=Path, nargs=2, required=True, metavar=("LEFT", "RIGHT"))
    compare_cmd.add_argument("--out", type=Path, required=True)

    probe_cmd = sub.add_parser("analyze-arithmetic", help="Analyze the separate exploratory run")
    probe_cmd.add_argument("--benchmark", type=Path, required=True)
    probe_cmd.add_argument("--fixed", type=Path, required=True)
    probe_cmd.add_argument("--probe", type=Path, required=True)
    probe_cmd.add_argument("--out", type=Path, required=True)

    report_cmd = sub.add_parser("report", help="Generate a table and figures from evaluation JSON")
    report_cmd.add_argument("--evaluation", type=Path, required=True)
    report_cmd.add_argument("--out", type=Path, required=True)
    report_cmd.add_argument("--no-figures", action="store_true")

    demo_cmd = sub.add_parser("demo", help="Run a data-free synthetic software fixture")
    demo_cmd.add_argument("--out", type=Path, required=True)

    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            manifest = audit(args.data_root, args.out, dict.fromkeys(args.sport or SOURCES))
            statuses = [table["status"] for source in manifest["datasets"].values()
                        for table in source["tables"].values()]
            print(f"Audited {len(statuses)} table locations. See {args.out / 'DATA_VALIDATION.md'}.")
            if set(statuses) - {"audited", "audited_with_flags"}:
                return 1
        elif args.command == "verify":
            result = verify(args.benchmark, args.lock, args.data_root, args.out)
            print(f"Independently verified {result['checked']} questions.")
        elif args.command == "build":
            public, private = build(args.data_root, args.out, dict.fromkeys(args.sport or SOURCES),
                                    args.per_sport, args.seed)
            validate_references(public, private)
            print(public["counts"])
        elif args.command == "run":
            run(read_json(args.questions), args.out, args.model, args.max_requests, args.timeout,
                arithmetic_probe=args.arithmetic_probe)
        elif args.command == "evaluate":
            public = read_json(args.benchmark / "questions.json")
            private = read_json(args.benchmark / "references.json")
            value = (list(iter_jsonl(args.predictions)) if args.predictions.suffix == ".jsonl"
                     else read_json(args.predictions))
            metadata = value.get("metadata", {}) if isinstance(value, dict) else {}
            rows = value["predictions"] if isinstance(value, dict) else value
            if not isinstance(metadata, dict):
                raise ValueError("Prediction metadata must be an object")
            if (args.model and metadata.get("model") and args.model != metadata["model"]
                    or metadata.get("benchmark_version", public["version"]) != public["version"]
                    or metadata.get("benchmark_sha256", private["benchmark_sha256"]) != private["benchmark_sha256"]):
                raise ValueError("Prediction metadata conflicts with the model or benchmark")
            model = args.model or metadata.get("model")
            if not isinstance(model, str) or not model.strip():
                raise ValueError("Provide a model identifier in metadata or with --model")
            summary, detail = evaluate(public, private, rows, model, metadata,
                                       normalized=args.scoring == "normalized")
            save_evaluation(args.out, summary, detail)
            print(f"{summary['overall']['correct']}/{summary['overall']['scoreable']} correct")
        elif args.command == "compare":
            summary = compare_files(args.benchmark, args.predictions, args.out)
            for name, scores in summary["groups"][0]["models"].items():
                print(f"{name}: " + ", ".join(
                    f"{mode} {row['correct']}/{row['n']}" for mode, row in scores.items()))
        elif args.command == "analyze-arithmetic":
            summary = arithmetic_analysis(args.benchmark, args.fixed, args.probe, args.out)
            print(summary["outcomes"])
        elif args.command == "report":
            report(read_json(args.evaluation), args.out, figures=not args.no_figures)
        else:
            fixture(args.out)
    except (ValueError, KeyError, OSError, URLError) as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
