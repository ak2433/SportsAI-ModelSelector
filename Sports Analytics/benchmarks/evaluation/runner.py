from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import REFERENCE_DIR, RESULTS_DIR, iter_jsonl, read_json, write_json  # noqa: E402
from benchmarks.evaluation.evaluators import (  # noqa: E402
    aggregate,
    answer_alias_match,
    choice_match,
    exact_match,
    ndcg_at_k,
    ordered_list_match,
    recall_at_k,
)


def repo_path(value: str) -> Path:
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


def load_prediction_bundle(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if path.suffix.casefold() == ".jsonl":
        return list(iter_jsonl(path)), {}
    value = read_json(path)
    if isinstance(value, list):
        return value, {}
    if isinstance(value, dict):
        if isinstance(value.get("predictions"), list):
            metadata = value.get("metadata") if isinstance(value.get("metadata"), dict) else {}
            return value["predictions"], metadata
        return [value], {}
    raise ValueError("Predictions must be a JSON object/list or JSONL file")


def _dedupe_predictions(predictions: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    by_id: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for pred in predictions:
        sid = str(pred.get("id") or pred.get("sample_id") or "")
        if not sid:
            continue
        if sid in by_id:
            duplicates.append(sid)
        by_id[sid] = pred
    return by_id, sorted(set(duplicates))


def evaluate_single(case_id: str, predictions: list[dict[str, Any]], ref: dict[str, Any]) -> dict[str, Any]:
    pred = predictions[0] if predictions else {}
    answer = pred.get("answer")
    reference = ref.get("reference_answer")
    if isinstance(reference, list):
        score = ordered_list_match(answer, reference)
        metric = "ordered_list_exact_match"
    else:
        score = exact_match(answer, reference)
        metric = "exact_match"
    return {"case_id": case_id, "n_expected": 1, "n_scored": 1 if predictions else 0, "coverage": 1.0 if predictions else 0.0, metric: score if predictions else 0.0, "score": score if predictions else 0.0}


def _derive_gold_ids(row: dict[str, Any]) -> list[str]:
    ids = row.get("gold_evidence_ids")
    if isinstance(ids, list) and ids:
        return [str(x) for x in ids if x is not None]
    out = []
    evidences = row.get("gold_evidences") or []
    if isinstance(evidences, list):
        for evidence in evidences:
            if isinstance(evidence, dict):
                value = evidence.get("id") or evidence.get("evidence_id")
                if value is not None:
                    out.append(str(value))
    return out


def load_sportreason_refs(ref: dict[str, Any]) -> dict[str, dict[str, Any]]:
    source = repo_path(ref["source_path"])
    refs: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(iter_jsonl(source), 1):
        sid = str(row.get("id") or row.get("seed_id") or f"sportreason_{idx:04d}")
        if sid in refs:
            raise ValueError(f"Duplicate SPORTREASON reference id: {sid}")
        refs[sid] = {
            "answers": row.get("answers") or [],
            "gold_evidence_ids": _derive_gold_ids(row),
            "question_category": row.get("question_category"),
        }
    return refs


def evaluate_sportreason(case_id: str, predictions: list[dict[str, Any]], ref: dict[str, Any]) -> dict[str, Any]:
    refs = load_sportreason_refs(ref)
    preds, duplicates = _dedupe_predictions(predictions)
    details = []
    em_scored: list[float] = []
    recalls: list[float | None] = []
    ndcgs: list[float | None] = []
    unknown_ids = sorted(set(preds) - set(refs))

    answer_expected_ids = {sid for sid, rr in refs.items() if rr.get("answers")}
    retrieval_expected_ids = {sid for sid, rr in refs.items() if rr.get("gold_evidence_ids")}
    answer_predictions = 0
    retrieval_predictions = 0
    correct = 0.0
    by_category: dict[str, list[float]] = {}
    expected_by_category: dict[str, int] = {}
    correct_by_category: dict[str, float] = {}

    for sid, rr in refs.items():
        category = str(rr.get("question_category") or "unknown")
        if sid in answer_expected_ids:
            expected_by_category[category] = expected_by_category.get(category, 0) + 1

        pred = preds.get(sid)
        if pred is None:
            continue

        detail: dict[str, Any] = {"id": sid, "question_category": category}
        if sid in answer_expected_ids:
            score = answer_alias_match(pred.get("answer"), rr["answers"])
            answer_predictions += 1
            correct += score
            em_scored.append(score)
            by_category.setdefault(category, []).append(score)
            correct_by_category[category] = correct_by_category.get(category, 0.0) + score
            detail["exact_match"] = score

        if sid in retrieval_expected_ids:
            retrieved = pred.get("retrieved_evidence_ids") or []
            r = recall_at_k(retrieved, rr["gold_evidence_ids"], 30)
            n = ndcg_at_k(retrieved, rr["gold_evidence_ids"], 30)
            retrieval_predictions += 1
            recalls.append(r)
            ndcgs.append(n)
            detail["recall_at_30"] = r
            detail["ndcg_at_30"] = n

        details.append(detail)

    n_answer_expected = len(answer_expected_ids)
    n_retrieval_expected = len(retrieval_expected_ids)
    return {
        "case_id": case_id,
        "n_expected": n_answer_expected,
        "n_answer_expected": n_answer_expected,
        "n_retrieval_expected": n_retrieval_expected,
        "n_predictions": len(predictions),
        "n_scored": answer_predictions,
        "coverage": answer_predictions / n_answer_expected if n_answer_expected else 0.0,
        "answer_coverage": answer_predictions / n_answer_expected if n_answer_expected else 0.0,
        "retrieval_coverage": retrieval_predictions / n_retrieval_expected if n_retrieval_expected else 0.0,
        "duplicate_prediction_ids": duplicates,
        "unknown_prediction_ids": unknown_ids,
        "exact_match": correct / n_answer_expected if n_answer_expected else None,
        "exact_match_on_scored": aggregate(em_scored),
        "exact_match_by_category": {
            cat: correct_by_category.get(cat, 0.0) / n
            for cat, n in sorted(expected_by_category.items())
        },
        "exact_match_by_category_on_scored": {cat: aggregate(vals) for cat, vals in sorted(by_category.items())},
        "recall_at_30_on_scored": aggregate(recalls),
        "ndcg_at_30_on_scored": aggregate(ndcgs),
        "details": details,
    }


def _sport_from_id(sample_id: str) -> str:
    s = sample_id.casefold()
    for prefix in ["american_football", "ice_hockey", "basketball", "badminton", "baseball", "volleyball", "soccer", "tennis"]:
        if s.startswith(prefix):
            return prefix
    return s.split("_", 1)[0]


def load_sportu_refs(ref: dict[str, Any]) -> dict[str, dict[str, Any]]:
    source = repo_path(ref["source_path"])
    refs: dict[str, dict[str, Any]] = {}
    for row in iter_jsonl(source):
        sid = str(row.get("id") or "")
        if not sid:
            raise ValueError("SPORTU private reference contains a blank question id")
        if sid in refs:
            raise ValueError(f"Duplicate SPORTU hard-MC question id: {sid}")
        refs[sid] = row
    return refs


def evaluate_sportu(case_id: str, predictions: list[dict[str, Any]], ref: dict[str, Any]) -> dict[str, Any]:
    refs = load_sportu_refs(ref)
    preds, duplicates = _dedupe_predictions(predictions)
    unknown_ids = sorted(set(preds) - set(refs))
    details = []
    scored: list[float] = []
    by_sport: dict[str, list[float]] = {}
    expected_by_sport: dict[str, int] = {}
    correct_by_sport: dict[str, float] = {}

    for sid in refs:
        sport = _sport_from_id(str(refs[sid].get("media_id") or sid))
        expected_by_sport[sport] = expected_by_sport.get(sport, 0) + 1
        pred = preds.get(sid)
        if pred is None:
            continue
        score = choice_match(pred.get("answer"), refs[sid]["answer"])
        scored.append(score)
        by_sport.setdefault(sport, []).append(score)
        correct_by_sport[sport] = correct_by_sport.get(sport, 0.0) + score
        details.append({"id": sid, "sport": sport, "correct": bool(score)})

    n_expected = len(refs)
    n_scored = len(scored)
    accuracy_by_sport_full = {
        sport: correct_by_sport.get(sport, 0.0) / n
        for sport, n in sorted(expected_by_sport.items())
    }
    return {
        "case_id": case_id,
        "n_expected": n_expected,
        "n_predictions": len(predictions),
        "n_scored": n_scored,
        "coverage": n_scored / n_expected if n_expected else 0.0,
        "duplicate_prediction_ids": duplicates,
        "unknown_prediction_ids": unknown_ids,
        # Primary accuracy treats missing predictions as incorrect.
        "accuracy": sum(scored) / n_expected if n_expected else None,
        "accuracy_on_scored": aggregate(scored),
        "accuracy_by_sport": accuracy_by_sport_full,
        "accuracy_by_sport_on_scored": {sport: aggregate(vals) for sport, vals in sorted(by_sport.items())},
        "details": details,
    }


def add_cost_latency(result: dict[str, Any], predictions: list[dict[str, Any]]) -> None:
    def nums(key: str, cast=float):
        out = []
        for p in predictions:
            if p.get(key) is not None:
                try:
                    out.append(cast(p[key]))
                except (TypeError, ValueError):
                    pass
        return out

    latencies = nums("latency_ms", float)
    costs = nums("cost_usd", float)
    input_tokens = nums("input_tokens", int)
    output_tokens = nums("output_tokens", int)
    tool_calls = nums("tool_calls", int)
    if latencies:
        result["mean_latency_ms"] = sum(latencies) / len(latencies)
        result["p95_latency_ms"] = sorted(latencies)[max(0, math.ceil(0.95 * len(latencies)) - 1)] if latencies else None
    if costs:
        result["total_cost_usd"] = sum(costs)
        result["mean_cost_usd"] = sum(costs) / len(costs)
    if input_tokens:
        result["total_input_tokens"] = sum(input_tokens)
    if output_tokens:
        result["total_output_tokens"] = sum(output_tokens)
    if tool_calls:
        result["total_tool_calls"] = sum(tool_calls)
        result["mean_tool_calls"] = sum(tool_calls) / len(tool_calls)


def evaluate(case_id: str, predictions_path: Path) -> dict[str, Any]:
    ref_path = REFERENCE_DIR / f"{case_id}.json"
    if not ref_path.exists():
        raise FileNotFoundError(f"No hidden reference config for {case_id}: {ref_path}")
    ref = read_json(ref_path)
    predictions, metadata = load_prediction_bundle(predictions_path)
    evaluator = ref.get("evaluator", "auto")
    if evaluator == "sportreason":
        result = evaluate_sportreason(case_id, predictions, ref)
    elif evaluator == "sportu_hard_mc":
        result = evaluate_sportu(case_id, predictions, ref)
    else:
        result = evaluate_single(case_id, predictions, ref)
    add_cost_latency(result, predictions)
    if metadata:
        result["run_metadata"] = metadata
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate model predictions against hidden benchmark references.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--predictions", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    result = evaluate(args.case, args.predictions)
    output = args.output or (RESULTS_DIR / f"{args.case}_evaluation.json")
    write_json(output, result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\nSaved: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
