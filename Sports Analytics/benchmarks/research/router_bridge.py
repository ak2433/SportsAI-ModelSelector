"""Offline bridge from locked benchmark questions to router decisions and evaluator receipts."""

import argparse
from collections import Counter
from pathlib import Path
import re
import subprocess
import sys
from time import perf_counter

from benchmarks.common import read_json, sha256_file, write_json

from .benchmark import digest
from .runner import SYSTEM, prompt
from .scoring import evaluate, index, validate_public, validate_references

VERSION = "sportsai-router-bridge-v1"
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ROUTER = ROOT / "Router-Tool/router/route.py"
LABELS = {
    "retrieval": ("Data manipulation", "Simple"),
    "calculation": ("Data manipulation", "Simple"),
    "filtering": ("Data manipulation", "Simple"),
    "multi_step": ("Logical Reasoning", "Complex"),
}
SPORTS = {"baseball", "american_football", "cricket", "soccer"}
ROUTE_LINE = re.compile(r"^route to ([^\s/]+/[^\s/]+)$", re.MULTILINE)


def selection_subset(public):
    questions = validate_public(public)
    if public["kind"] != "research":
        raise ValueError("Router selection requires a research benchmark")
    selected = {}
    for question in questions.values():
        sport, task = question["sport"], question["category"]
        if sport not in SPORTS or task not in LABELS:
            raise ValueError(f"Unsupported sport or task: {sport}/{task}")
        selected.setdefault((sport, task), question)
    return list(selected.values())


def select_question(router, question):
    category, complexity = LABELS[question["category"]]
    payload = SYSTEM + "\n\n" + prompt(question)
    record = {"id": question["id"], "sport": question["sport"], "task": question["category"],
              "category_label": category, "complexity_label": complexity,
              "prompt_sha256": digest(payload)}
    started = perf_counter()
    try:
        result = subprocess.run(
            [sys.executable, str(router), f"--text={payload}", "--category", category,
             "--type", complexity], capture_output=True, text=True, timeout=10, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {**record, "selected_model": None, "error": str(exc),
                "selection_latency_ms": (perf_counter() - started) * 1000}
    latency = (perf_counter() - started) * 1000
    matches = ROUTE_LINE.findall(result.stdout)
    selected = matches[0] if result.returncode == 0 and len(matches) == 1 else None
    error = None if selected else (result.stderr.strip() or "Expected one valid route decision")
    return {**record, "selected_model": selected, "error": error,
            "selection_latency_ms": latency, "warnings": result.stderr.splitlines() if selected else []}


def select(public, router, out):
    router = router.resolve(strict=True)
    scores = router.parent.parent / "benchmark-fetcher"
    inputs = {
        "route.py": router, "routing_config.py": router.with_name("routing_config.py"),
        "models.json": scores / "models.json", "openrouter-evals.json": scores / "openrouter-evals.json",
    }
    hashes = {name: sha256_file(path) if path.is_file() else None for name, path in inputs.items()}
    rows = [select_question(router, question) for question in selection_subset(public)]
    summary = {"version": VERSION, "kind": "selection_only", "benchmark_version": public["version"],
               "benchmark_sha256": digest(public), "router_file_sha256": hashes,
               "scope": "first question per sport and task, in benchmark order",
               "label_source": "explicit benchmark-to-router labels",
               "counts": dict(Counter(r["selected_model"] or "selection_error" for r in rows)),
               "decisions": rows}
    write_json(out / "selection.json", summary)
    return summary


def selection_records(public, selection):
    if (selection.get("version") != VERSION or selection.get("kind") != "selection_only"
            or selection.get("benchmark_version") != public["version"]
            or selection.get("benchmark_sha256") != digest(public)):
        raise ValueError("Selection and benchmark do not match")
    rows = index(selection["decisions"])
    scoped = selection_subset(public)
    if list(rows) != [q["id"] for q in scoped]:
        raise ValueError("Selection does not cover the fixed router subset")
    for q in scoped:
        decision = rows[q["id"]]
        labels = (decision.get("category_label"), decision.get("complexity_label"))
        if labels != LABELS[q["category"]] or decision.get("prompt_sha256") != digest(SYSTEM + "\n\n" + prompt(q)):
            raise ValueError(f"{q['id']}: selection used different labels or prompt")
    return rows, scoped


def scoped_benchmark(public, private, scoped):
    _, references = validate_references(public, private)
    scoped_public = {**public, "version": f"{public['version']}-router-subset",
                     "questions": scoped, "kind": "router_subset",
                     "counts": dict(Counter(q["sport"] for q in scoped))}
    scoped_private = {"version": scoped_public["version"], "benchmark_sha256": digest(scoped_public),
                      "references": [references[q["id"]] for q in scoped]}
    return scoped_public, scoped_private


def score_receipts(public, private, selection, receipts):
    rows, scoped = selection_records(public, selection)
    if (receipts.get("version") != VERSION or receipts.get("selection_sha256") != digest(selection)
            or receipts.get("kind") not in {"external", "fixture"}):
        raise ValueError("Use a versioned response receipt tied to this exact selection")
    answers = index(receipts["predictions"])
    for key, answer in answers.items():
        selected = rows.get(key, {}).get("selected_model")
        if not selected or selected != answer.get("model"):
            raise ValueError(f"{key}: response model must match a successful selection")
    scoped_public, scoped_private = scoped_benchmark(public, private, scoped)
    metadata = {"run_kind": f"router_receipts_{receipts['kind']}",
                "full_benchmark_sha256": digest(public), "selection_sha256": digest(selection),
                "router_file_sha256": selection["router_file_sha256"],
                "selection_errors": sum(not r["selected_model"] for r in rows.values())}
    result, details = evaluate(scoped_public, scoped_private, list(answers.values()),
                               "prototype-route-policy", metadata, normalized=True)
    for row in details:
        key = row["id"]
        row["selected_model"] = rows[key]["selected_model"]
        row["served_model"] = answers.get(key, {}).get("served_model")
        row["selection_latency_ms"] = rows[key]["selection_latency_ms"]
    return result, details


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    selection = actions.add_parser("select", help="Run the actual prototype without network inference")
    selection.add_argument("--questions", type=Path, required=True)
    selection.add_argument("--router", type=Path, default=DEFAULT_ROUTER)
    selection.add_argument("--out", type=Path, required=True)
    evaluation = actions.add_parser("score", help="Score structured responses from the selected backend")
    for field in ("benchmark", "selection", "receipts", "out"):
        evaluation.add_argument(f"--{field}", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "select":
            result = select(read_json(args.questions), args.router, args.out)
            print("Selection only:", result["counts"])
            return int("selection_error" in result["counts"])
        public = read_json(args.benchmark / "questions.json")
        private = read_json(args.benchmark / "references.json")
        summary, detail = score_receipts(public, private, read_json(args.selection), read_json(args.receipts))
        write_json(args.out / "evaluation.json", summary)
        write_json(args.out / "per_question.json", detail)
        print(summary["overall"])
        return 0
    except (KeyError, ValueError, OSError) as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
