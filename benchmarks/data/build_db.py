from __future__ import annotations

import csv
import gzip
import json
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterable

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import (  # noqa: E402
    BENCHMARKS_DIR,
    DB_PATH,
    RUNTIME_DATA_DIR,
    case_dirs,
    read_json,
    sha256_file,
)

# The DB is an index, not a second copy of every large raw dataset. Large CSVs
# remain queryable through the MCP server's streaming file tools.
MAX_INDEX_FILE_BYTES = 8 * 1024 * 1024

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS cases (
    case_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    task_type TEXT,
    problem TEXT,
    case_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
    case_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    kind TEXT NOT NULL,
    PRIMARY KEY (case_id, relative_path),
    FOREIGN KEY (case_id) REFERENCES cases(case_id)
);

CREATE TABLE IF NOT EXISTS tabular_rows (
    case_id TEXT NOT NULL,
    relative_path TEXT NOT NULL,
    row_number INTEGER NOT NULL,
    row_json TEXT NOT NULL,
    PRIMARY KEY (case_id, relative_path, row_number),
    FOREIGN KEY (case_id, relative_path) REFERENCES files(case_id, relative_path)
);

CREATE INDEX IF NOT EXISTS idx_tabular_case_file
ON tabular_rows(case_id, relative_path, row_number);

CREATE TABLE IF NOT EXISTS benchmark_samples (
    case_id TEXT NOT NULL,
    sample_id TEXT NOT NULL,
    sample_json TEXT NOT NULL,
    PRIMARY KEY (case_id, sample_id),
    FOREIGN KEY (case_id) REFERENCES cases(case_id)
);

CREATE TABLE IF NOT EXISTS oracle_evidence (
    case_id TEXT NOT NULL,
    sample_id TEXT NOT NULL,
    evidence_json TEXT NOT NULL,
    PRIMARY KEY (case_id, sample_id),
    FOREIGN KEY (case_id) REFERENCES cases(case_id)
);
"""


def classify(path: Path) -> str:
    name = path.name.casefold()
    if name.endswith(".csv") or name.endswith(".csv.gz"):
        return "csv"
    if name.endswith(".jsonl"):
        return "jsonl"
    if name.endswith(".json"):
        return "json"
    if name.endswith(".xlsx"):
        return "xlsx"
    if name.endswith(".zip"):
        return "zip"
    if name.endswith(".sqlite") or name.endswith(".db"):
        return "sqlite"
    if name.endswith(".md") or name.endswith(".txt"):
        return "text"
    return "binary"


def csv_rows(path: Path) -> Iterable[dict[str, Any]]:
    opener = gzip.open if path.name.casefold().endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            yield dict(row)


def jsonl_rows(path: Path) -> Iterable[dict[str, Any]]:
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                value = json.loads(line)
                if isinstance(value, dict):
                    yield value


def add_file(conn: sqlite3.Connection, case_id: str, path: Path, rel: str) -> int:
    kind = classify(path)
    conn.execute(
        "INSERT OR REPLACE INTO files(case_id, relative_path, size_bytes, sha256, kind) VALUES(?,?,?,?,?)",
        (case_id, rel, path.stat().st_size, sha256_file(path), kind),
    )

    indexed = 0
    if kind == "csv" and path.stat().st_size <= MAX_INDEX_FILE_BYTES:
        conn.execute("DELETE FROM tabular_rows WHERE case_id=? AND relative_path=?", (case_id, rel))
        try:
            for i, row in enumerate(csv_rows(path), 1):
                conn.execute(
                    "INSERT OR REPLACE INTO tabular_rows(case_id, relative_path, row_number, row_json) VALUES(?,?,?,?)",
                    (case_id, rel, i, json.dumps(row, ensure_ascii=False, separators=(",", ":"))),
                )
                indexed += 1
        except (UnicodeDecodeError, csv.Error):
            conn.execute("DELETE FROM tabular_rows WHERE case_id=? AND relative_path=?", (case_id, rel))
            indexed = 0
    return indexed


def add_runtime_samples(conn: sqlite3.Connection, case_id: str, path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    for row in jsonl_rows(path):
        sample_id = str(row.get("id", ""))
        if not sample_id:
            continue
        forbidden = {"answer", "answers", "reference_answer", "gold_evidence_ids", "gold_evidences", "explanation"}
        leak = forbidden.intersection({str(k).casefold() for k in row})
        if leak:
            raise RuntimeError(f"Refusing to index answer-bearing runtime sample {case_id}/{sample_id}: {sorted(leak)}")
        conn.execute(
            "INSERT OR REPLACE INTO benchmark_samples(case_id, sample_id, sample_json) VALUES(?,?,?)",
            (case_id, sample_id, json.dumps(row, ensure_ascii=False, separators=(",", ":"))),
        )
        count += 1
    return count


def add_oracle_evidence(conn: sqlite3.Connection, case_id: str, path: Path) -> int:
    if not path.exists():
        return 0
    count = 0
    for row in jsonl_rows(path):
        sample_id = str(row.get("id", ""))
        if not sample_id:
            continue
        # This file is intentionally model-visible oracle context. It may contain
        # evidence values needed to derive the answer, but never explicit answer or
        # human rationale fields at the row/evidence-object metadata level.
        top_forbidden = {"answer", "answers", "reference_answer", "gold_evidence_ids", "gold_evidences", "explanation", "reason"}
        leak = top_forbidden.intersection({str(k).casefold() for k in row})
        if leak:
            raise RuntimeError(f"Refusing to index unsafe oracle row {case_id}/{sample_id}: {sorted(leak)}")
        evidences = row.get("evidences", [])
        if isinstance(evidences, list):
            for evidence in evidences:
                if isinstance(evidence, dict):
                    blocked = {"answer", "answers", "seed_answer", "seed_answers", "reason", "is_gold", "gold", "label"}
                    e_leak = blocked.intersection({str(k).casefold() for k in evidence})
                    if e_leak:
                        raise RuntimeError(f"Unsafe oracle evidence metadata {case_id}/{sample_id}: {sorted(e_leak)}")
        conn.execute(
            "INSERT OR REPLACE INTO oracle_evidence(case_id, sample_id, evidence_json) VALUES(?,?,?)",
            (case_id, sample_id, json.dumps(row, ensure_ascii=False, separators=(",", ":"))),
        )
        count += 1
    return count


def build(db_path: Path = DB_PATH) -> dict[str, int]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(SCHEMA)
        case_count = file_count = indexed_row_count = sample_count = oracle_count = 0
        for folder in case_dirs():
            case = read_json(folder / "case.json")
            case_id = str(case.get("id") or folder.name)
            conn.execute(
                "INSERT INTO cases(case_id,title,task_type,problem,case_json) VALUES(?,?,?,?,?)",
                (
                    case_id,
                    str(case.get("title", case_id)),
                    case.get("task_type"),
                    case.get("problem"),
                    json.dumps(case, ensure_ascii=False, separators=(",", ":")),
                ),
            )
            case_count += 1

            data_dir = folder / "data"
            if data_dir.exists():
                for path in sorted(p for p in data_dir.rglob("*") if p.is_file() and p.name != ".DS_Store"):
                    rel = str(path.relative_to(BENCHMARKS_DIR))
                    indexed_row_count += add_file(conn, case_id, path, rel)
                    file_count += 1

            source_md = folder / "SOURCE.md"
            if source_md.exists():
                rel = str(source_md.relative_to(BENCHMARKS_DIR))
                indexed_row_count += add_file(conn, case_id, source_md, rel)
                file_count += 1

        sample_count += add_runtime_samples(conn, "case_06_sportreason", RUNTIME_DATA_DIR / "case_06_sportreason" / "queries.jsonl")
        sample_count += add_runtime_samples(conn, "case_07_sportu", RUNTIME_DATA_DIR / "case_07_sportu" / "queries_hard_mc.jsonl")
        oracle_count += add_oracle_evidence(conn, "case_06_sportreason", RUNTIME_DATA_DIR / "case_06_sportreason" / "oracle_evidence.jsonl")

        conn.commit()
        return {
            "cases": case_count,
            "files": file_count,
            "indexed_tabular_rows": indexed_row_count,
            "benchmark_samples": sample_count,
            "oracle_evidence_samples": oracle_count,
        }
    finally:
        conn.close()


def main() -> int:
    stats = build()
    print(f"Built {DB_PATH}")
    print(json.dumps(stats, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
