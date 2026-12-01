"""Validate third-party predictions and score a fixed benchmark."""

from collections import Counter
from decimal import Decimal, InvalidOperation, localcontext
import math
import re
from statistics import mean

from benchmarks.common import normalize_text

from .benchmark import PUBLIC_FIELDS, digest
from .normalization import normalized_answer

SCORING_VERSION = "sportsai-scoring-v1"
NORMALIZED_VERSION = "sportsai-scoring-v1.1-normalized"
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", re.ASCII)
METRICS = ("latency_ms", "input_tokens", "output_tokens", "tool_calls", "cost_usd")


def index(rows):
    if not isinstance(rows, list):
        raise ValueError("Expected a list of records")
    result = {}
    for row in rows:
        key = row.get("id") if isinstance(row, dict) else None
        if not isinstance(key, str) or not key.strip() or key in result:
            raise ValueError(f"Missing, invalid or duplicate row ID: {key!r}")
        result[key] = row
    return result


def validate_public(public):
    questions = index(public["questions"])
    if not questions or any(not isinstance(public.get(key), str) or not public[key].strip()
                            for key in ("version", "kind")):
        raise ValueError("Benchmark needs questions, a version and a kind")
    seen = set()
    for row in questions.values():
        if set(row) - PUBLIC_FIELDS:
            raise ValueError(f"Unexpected model-facing field for {row['id']}")
        for key in PUBLIC_FIELDS - {"options"}:
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"Invalid question field {key} for {row['id']}")
        signature = (normalize_text(row["question"]), normalize_text(row["evidence"]))
        if signature in seen:
            raise ValueError(f"Duplicate question and evidence: {row['id']}")
        seen.add(signature)
        if "options" in row:
            choices = row["options"]
            if (not isinstance(choices, dict) or len(choices) < 2
                    or any(not re.fullmatch(r"[A-Z]", k) or not isinstance(v, str) or not v.strip()
                           for k, v in choices.items())
                    or len({normalize_text(v) for v in choices.values()}) != len(choices)):
                raise ValueError(f"Invalid choice options for {row['id']}")
    return questions


def number(value):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    value = str(value).strip()
    if len(value) > 128 or not NUMBER.fullmatch(value):
        return None
    try:
        parsed = Decimal(value)
        # Bound exponents to keep subtraction safe and prevent abusive inputs.
        return parsed if abs(parsed.adjusted()) <= 100 else None
    except (InvalidOperation, ValueError):
        return None


def score_answer(answer, row, reference):
    rule = reference["rule"]
    target = reference["answer"]
    kind = rule["type"]
    if kind == "numeric":
        value = number(answer)
        tolerance = number(rule.get("absolute_tolerance", 0))
        if value is None:
            return "invalid"
        with localcontext() as context:
            context.prec = 384
            correct = abs(value - number(target)) <= tolerance
    elif kind == "choice":
        if not isinstance(answer, str) or answer.strip().upper() not in row["options"]:
            return "invalid"
        correct = answer.strip().upper() == target
    else:
        if not isinstance(answer, str) or not answer.strip():
            return "invalid"
        normalize = normalize_text if kind == "categorical" else lambda text: text
        correct = normalize(answer) in {normalize(x) for x in [target, *rule.get("aliases", [])]}
    return "correct" if correct else "incorrect"


def validate_references(public, private):
    questions = validate_public(public)
    references = index(private["references"])
    if (private.get("benchmark_sha256") != digest(public)
            or private.get("version") != public["version"]
            or questions.keys() != references.keys()):
        raise ValueError("Reference set does not match the benchmark")
    for key, reference in references.items():
        scoreable = reference.get("scoreable")
        if scoreable is False:
            if not isinstance(reference.get("reason"), str) or not reference["reason"].strip():
                raise ValueError(f"Missing exclusion reason for {key}")
            continue
        rule = reference.get("rule")
        target = reference.get("answer")
        if scoreable is not True or not isinstance(rule, dict):
            raise ValueError(f"Invalid reference for {key}")
        kind = rule.get("type")
        if kind == "numeric":
            tolerance = number(rule.get("absolute_tolerance", 0))
            units = rule.get("units", [])
            valid = (number(target) is not None and tolerance is not None and tolerance >= 0
                     and isinstance(units, list)
                     and all(isinstance(unit, str) and unit.strip() and "\n" not in unit
                             and "\r" not in unit for unit in units))
        elif kind == "choice":
            valid = isinstance(target, str) and target in questions[key].get("options", {})
        else:
            aliases = rule.get("aliases", [])
            valid = (kind in {"categorical", "exact"} and isinstance(aliases, list)
                     and all(isinstance(v, str) and v.strip() for v in [target, *aliases]))
        if not valid or ("options" in questions[key]) != (kind == "choice"):
            raise ValueError(f"Invalid scoring rule or answer for {key}")
    return questions, references


def validate_predictions(rows, question_ids):
    predictions = index(rows)
    for key, row in predictions.items():
        if key not in question_ids:
            raise ValueError(f"Prediction has unknown question ID: {key}")
        if "answer" not in row:
            raise ValueError(f"Prediction {key} needs an answer field (null is allowed)")
        if row.get("error") is not None and (
            not isinstance(row["error"], str) or not row["error"].strip() or row["answer"] is not None
        ):
            raise ValueError(f"Prediction {key} has invalid error metadata")
        for field in METRICS:
            value = row.get(field)
            if value is not None and (
                type(value) not in {int, float} or not 0 <= value <= 1e30
                or (field in {"input_tokens", "output_tokens", "tool_calls"} and type(value) is not int)
            ):
                raise ValueError(f"Prediction {key} has an invalid {field}")
    return predictions


def summarize(rows):
    status = Counter(row["status"] for row in rows)
    scoreable = len(rows) - status["excluded"]
    result = {"questions": len(rows), "scoreable": scoreable, "excluded": status["excluded"],
              "attempted": sum(row["attempted"] for row in rows),
              "valid": status["correct"] + status["incorrect"], "correct": status["correct"],
              "missing": status["missing"], "invalid": status["invalid"],
              "accuracy": status["correct"] / scoreable if scoreable else None,
              "missing_rate": status["missing"] / scoreable if scoreable else None,
              "invalid_rate": status["invalid"] / scoreable if scoreable else None}
    for field in METRICS:
        values = sorted(row[field] for row in rows if row[field] is not None)
        result[field] = {"n": len(values), "mean": mean(values) if values else None,
                         "sum": sum(values) if values else None}
        if field == "latency_ms":
            for percentile in (50, 95):
                result[field][f"p{percentile}"] = (
                    values[math.ceil(len(values) * percentile / 100) - 1] if values else None
                )
    return result


def evaluate(public, private, rows, model, metadata=None, *, normalized=False):
    questions, references = validate_references(public, private)
    predictions = validate_predictions(rows, questions)
    detail = []
    for key, question in questions.items():
        reference = references[key]
        predicted = predictions.get(key, {})
        answer = predicted.get("answer")
        parsed = None
        if not reference["scoreable"]:
            status = "excluded"
        elif answer is None and not predicted.get("error"):
            status = "missing"
        elif predicted.get("error"):
            status = "invalid"
        else:
            status = score_answer(answer, question, reference)
            if normalized:
                parsed = normalized_answer(answer, question, reference["rule"], number, NUMBER.pattern)
                if status == "correct" and reference["rule"]["type"] in {"exact", "categorical"}:
                    parsed = answer
                status = score_answer(parsed, question, reference)
        detail.append({
            "id": key, **{field: question[field] for field in ("sport", "category", "difficulty")},
            "status": status, "attempted": key in predictions, "answer": answer,
            "expected": reference.get("answer"), "error": predicted.get("error"),
            "exclusion_reason": reference.get("reason"),
            **({"parsed_answer": parsed} if normalized else {}),
            **{field: predicted.get(field) for field in METRICS},
        })
    groups = {}
    for field in ("sport", "category", "difficulty"):
        groups[field] = {
            value: summarize([row for row in detail if row[field] == value])
            for value in sorted({row[field] for row in detail})
        }
    summary = {"version": NORMALIZED_VERSION if normalized else SCORING_VERSION, "benchmark_version": public["version"],
               "benchmark_sha256": digest(public), "benchmark_kind": public["kind"],
               "model": model, "metadata": metadata or {},
               "overall": summarize(detail), "groups": groups}
    return summary, detail
