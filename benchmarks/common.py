from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

BENCHMARKS_DIR = Path(__file__).resolve().parent
CASES_DIR = BENCHMARKS_DIR / "cases"
REFERENCE_DIR = BENCHMARKS_DIR / "reference_answers"
EXTERNAL_DATA_DIR = BENCHMARKS_DIR / "external_data"
RUNTIME_DATA_DIR = BENCHMARKS_DIR / "runtime_data"
EVALUATOR_PRIVATE_DIR = BENCHMARKS_DIR / "evaluator_private"
RESULTS_DIR = BENCHMARKS_DIR / "results"
DB_PATH = BENCHMARKS_DIR / "data" / "sports_benchmarks.db"

# Any path containing one of these names must never be exposed through a
# model-facing data interface.
PRIVATE_NAME_PARTS = {
    "reference_answers",
    "external_data",
    "evaluator_private",
    "results",
    "upgrade_backups",
}


def read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def iter_jsonl(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_no}: {exc}") from exc
            if not isinstance(value, dict):
                raise ValueError(f"Expected object at {path}:{line_no}")
            yield value


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            count += 1
    return count


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def case_dirs() -> list[Path]:
    if not CASES_DIR.exists():
        return []
    return sorted(p for p in CASES_DIR.iterdir() if p.is_dir() and (p / "case.json").exists())


def load_cases() -> list[dict[str, Any]]:
    cases = []
    for folder in case_dirs():
        case = read_json(folder / "case.json")
        case.setdefault("id", folder.name)
        cases.append(case)
    return cases



def _nonempty_answer_values(value: Any) -> list[Any]:
    """Normalize one answer field to a non-empty list without stringifying values."""
    if value is None or value == "" or value == [] or value == {}:
        return []
    if isinstance(value, (list, tuple, set)):
        return [v for v in value if v is not None and v != ""]
    return [value]


def extract_sportreason_answers(sample: dict[str, Any]) -> list[Any]:
    """Return the published answer(s) from a SPORTREASON row.

    The official public snapshot uses two layouts: the first 600 rows carry
    top-level ``answers`` while the remaining generated rows carry the answer
    under ``meta.answer``.  Supporting both layouts is required to recover all
    3,000 public labels without rewriting the upstream data.
    """
    candidates = [
        sample.get("answers"),
        sample.get("seed_answers"),
        sample.get("answer"),
        sample.get("seed_answer"),
        sample.get("golden_answers"),
    ]
    meta = sample.get("meta")
    if isinstance(meta, dict):
        candidates.extend([
            meta.get("answers"),
            meta.get("seed_answers"),
            meta.get("answer"),
            meta.get("seed_answer"),
            meta.get("golden_answers"),
        ])
    for value in candidates:
        out = _nonempty_answer_values(value)
        if out:
            return out
    return []


def sportreason_answer_location(sample: dict[str, Any]) -> str | None:
    """Describe where a SPORTREASON answer was found, for provenance checks."""
    direct = ["answers", "seed_answers", "answer", "seed_answer", "golden_answers"]
    for key in direct:
        if _nonempty_answer_values(sample.get(key)):
            return key
    meta = sample.get("meta")
    if isinstance(meta, dict):
        for key in direct:
            if _nonempty_answer_values(meta.get(key)):
                return f"meta.{key}"
    return None

def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    text = text.strip().casefold()
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"^[\s\"'`]+|[\s\"'`]+$", "", text)
    return text


def normalize_choice(value: Any) -> str:
    """Normalize multiple-choice output while accepting common model phrasing."""
    text = normalize_text(value).upper().strip()
    compact = re.sub(r"[^A-Z0-9]", "", text)
    if compact in {"A", "B", "C", "D", "E", "F"}:
        return compact
    match = re.fullmatch(r"(?:OPTION|ANSWER|CHOICE)?\s*[\(\[]?([A-F])[\)\]\.\:]?", text)
    if match:
        return match.group(1)
    match = re.search(r"\b(?:OPTION|ANSWER|CHOICE)\s*[:=-]?\s*([A-F])\b", text)
    if match:
        return match.group(1)
    return compact


def is_model_visible_path(path: Path) -> bool:
    parts = set(path.resolve().parts)
    return not bool(parts & PRIVATE_NAME_PARTS)


def safe_relative(base: Path, candidate: Path) -> Path:
    base = base.resolve()
    candidate = candidate.resolve()
    try:
        return candidate.relative_to(base)
    except ValueError as exc:
        raise ValueError(f"Path escapes allowed root: {candidate}") from exc
