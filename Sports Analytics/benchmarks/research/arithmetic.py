"""Keep a scratch-work prompt and its analysis separate from the fixed comparison."""

from collections import Counter
import json

from benchmarks.common import read_json, write_json

from .benchmark import digest
from .scoring import evaluate, number

PROBE_VERSION = "sportsai-arithmetic-steps-v1"
PROBE_SYSTEM = (
    "Use only the supplied sports table. Compute first the signed difference for the first "
    "team in the table, then the signed difference for the second team, then the absolute "
    "difference between those results. Preserve any negative signs in the first two results. "
    "Return exactly a JSON array of three integers in that order, for example [1, -2, 3]. "
    "Do not include prose or a Markdown code block."
)


def probe_steps(text):
    try:
        value = json.loads(text)
    except (ValueError, TypeError):
        return None
    if isinstance(value, list) and len(value) == 3 and all(type(item) is int for item in value):
        return value
    return None


def arithmetic_analysis(benchmark, primary_path, probe_path, out):
    public = read_json(benchmark / "questions.json")
    reference = read_json(benchmark / "references.json")
    primary, probe = read_json(primary_path), read_json(probe_path)
    meta, probe_meta = primary["metadata"], probe["metadata"]
    if (probe_meta.get("prompt_version") != PROBE_VERSION or probe_meta.get("run_kind") != "exploratory"
            or meta.get("run_kind") != "real_model"
            or any(row.get("benchmark_sha256") != digest(public) for row in (meta, probe_meta))
            or meta["model_digest"] != probe_meta["model_digest"]):
        raise ValueError("Expected a matched full model run and exploratory arithmetic run")
    _, detail = evaluate(public, reference, primary["predictions"], meta["model"])
    probe_rows = {r["id"]: r for r in probe["predictions"]}
    questions = [q for q in public["questions"] if q["category"] == "multi_step"]
    primary_scores = {r["id"]: r for r in detail}
    if len(probe_rows) != len(probe["predictions"]) or probe_rows.keys() != {q["id"] for q in questions}:
        raise ValueError("Expected exactly one exploratory prediction per multi-step question")
    outcomes, matches = Counter(), Counter()
    rows = []
    for q in questions:
        key = q["id"]
        (a, b), (c, d) = [tuple(int(cell) for cell in line.split(" | ")[1:])
                           for line in q["evidence"].splitlines()[2:]]
        target_steps = [a - b, c - d, abs(a - b - (c - d))]
        baseline, prediction = primary_scores[key], probe_rows[key]
        original_correct = baseline["status"] == "correct"
        available = prediction.get("intermediate_answers") is not None
        steps = prediction.get("intermediate_answers")
        exploratory_correct = available and prediction["answer"] == target_steps[2]
        original = number(baseline["answer"])
        alternatives = {
            "absolute_sum_of_signed_team_differences": abs(a - b + c - d),
            "absolute_gap_first_metric": abs(a - c),
            "absolute_gap_second_metric": abs(b - d),
            "absolute_gap_of_absolute_team_differences": abs(abs(a - b) - abs(c - d)),
            "absolute_difference_first_team_only": abs(a - b),
            "absolute_difference_second_team_only": abs(c - d),
        }
        if original is not None and not original_correct:
            matches.update(name for name, candidate in alternatives.items() if candidate == original)
        outcomes["original_correct"] += original_correct
        outcomes["exploratory_valid"] += available
        outcomes["exploratory_final_correct"] += exploratory_correct
        outcomes["exploratory_all_three_correct"] += steps == target_steps
        outcomes["gained"] += not original_correct and exploratory_correct
        outcomes["lost"] += original_correct and not exploratory_correct
        rows.append({"id": key, "expected_steps": target_steps, "fixed_answer": baseline["answer"],
                     "fixed_status": baseline["status"], "exploratory_output": prediction["raw_response"],
                     "exploratory_steps": steps})
    result = {
        "version": PROBE_VERSION, "n": len(questions), "model": meta["model"],
        "outcomes": dict(outcomes), "overlapping_wrong_answer_matches": dict(matches),
        "fixed_output_tokens_by_category": dict(Counter({
            category: sum(r["output_tokens"] or 0 for r in detail if r["category"] == category)
            for category in sorted({r["category"] for r in detail})
        })),
        "probe_output_tokens": sum(r["output_tokens"] or 0 for r in probe["predictions"]),
        "settings": probe_meta["settings"],
    }
    write_json(out / "arithmetic.json", result)
    write_json(out / "per_question.json", rows)
    return result
