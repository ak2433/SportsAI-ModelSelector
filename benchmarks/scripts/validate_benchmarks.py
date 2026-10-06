from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import (  # noqa: E402
    CASES_DIR,
    DB_PATH,
    EVALUATOR_PRIVATE_DIR,
    EXTERNAL_DATA_DIR,
    REFERENCE_DIR,
    RUNTIME_DATA_DIR,
    case_dirs,
    iter_jsonl,
    read_json,
)

FORBIDDEN_CASE_KEYS = {
    "reference_answer",
    "reference_details",
    "actual_order",
    "actual_win_probability",
}
RUNTIME_FORBIDDEN = {"answer", "answers", "reference_answer", "gold_evidence_ids", "gold_evidences", "explanation"}


def check(condition: bool, message: str, errors: list[str]) -> None:
    if not condition:
        errors.append(message)


def _case_leaks(case: dict) -> set[str]:
    leak = FORBIDDEN_CASE_KEYS.intersection(case.keys())
    leak.update(k for k in case if k.startswith("optimized_") or k.startswith("recommended_"))
    return leak


def _count_jsonl(path: Path) -> int:
    return sum(1 for _ in iter_jsonl(path)) if path.exists() else 0


def _jsonl_ids(path: Path) -> list[str]:
    return [str(row.get("id") or "") for row in iter_jsonl(path)] if path.exists() else []




def validate(strict_external: bool = False, require_sportu_videos: bool = False) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    ids: list[str] = []

    for folder in case_dirs():
        case = read_json(folder / "case.json")
        check(isinstance(case, dict), f"Case file is not a JSON object: {folder / 'case.json'}", errors)
        if not isinstance(case, dict):
            continue
        cid = str(case.get("id") or folder.name)
        ids.append(cid)
        leak = _case_leaks(case)
        check(not leak, f"Reference leakage in {folder / 'case.json'}: {sorted(leak)}", errors)
        check((REFERENCE_DIR / f"{cid}.json").exists(), f"Missing hidden reference config: {cid}", errors)

    check(len(ids) >= 7, f"Expected at least 7 benchmark cases; found {len(ids)}", errors)
    check(len(ids) == len(set(ids)), "Duplicate benchmark case IDs", errors)
    check("case_06_sportreason" in ids, "case_06_sportreason missing", errors)
    check("case_07_sportu" in ids, "case_07_sportu missing", errors)

    registry = CASES_DIR / "cases.json"
    check(registry.exists(), "benchmarks/cases/cases.json missing", errors)
    if registry.exists():
        reg = read_json(registry)
        if isinstance(reg, list):
            entries = reg
        elif isinstance(reg, dict) and isinstance(reg.get("cases"), list):
            entries = reg["cases"]
        elif isinstance(reg, dict) and any(str(k).startswith("case_") for k in reg):
            entries = list(reg.values())
        else:
            entries = []
        for i, entry in enumerate(entries):
            if isinstance(entry, dict):
                leak = _case_leaks(entry)
                check(not leak, f"Reference leakage in cases.json entry {i}: {sorted(leak)}", errors)

    # Existing case 03 should be usable as a real SQLite source after prepare.
    c3_db = RUNTIME_DATA_DIR / "case_03_starting_xi" / "database.sqlite"
    if c3_db.exists():
        try:
            uri = f"file:{c3_db.resolve()}?mode=ro&immutable=1"
            with sqlite3.connect(uri, uri=True) as conn:
                conn.execute("SELECT name FROM sqlite_master LIMIT 1").fetchall()
        except sqlite3.Error as exc:
            errors.append(f"Case 03 runtime SQLite is unreadable: {exc}")
    else:
        warnings.append("Case 03 runtime SQLite not prepared yet; run python -m benchmarks.cli prepare")

    sr_raw = EXTERNAL_DATA_DIR / "sportreason" / "upstream" / "dataset" / "merged_dataset_final.jsonl"
    sr_queries = RUNTIME_DATA_DIR / "case_06_sportreason" / "queries.jsonl"
    sr_oracle = RUNTIME_DATA_DIR / "case_06_sportreason" / "oracle_evidence.jsonl"
    if strict_external:
        check(sr_raw.exists(), "SPORTREASON upstream data not fetched", errors)
        check(sr_queries.exists(), "SPORTREASON model-safe query export not prepared", errors)
        check(sr_oracle.exists(), "SPORTREASON oracle-evidence export not prepared", errors)
        sr_private = EVALUATOR_PRIVATE_DIR / "case_06_sportreason_reference.jsonl"
        check(sr_private.exists(), "SPORTREASON normalized private reference not prepared", errors)
        if sr_raw.exists():
            check(_count_jsonl(sr_raw) == 3000, "SPORTREASON upstream row count is not 3000", errors)
        if sr_queries.exists():
            check(_count_jsonl(sr_queries) == 3000, "SPORTREASON query export row count is not 3000", errors)
            sr_ids = _jsonl_ids(sr_queries)
            check(len(sr_ids) == len(set(sr_ids)), "SPORTREASON query IDs are not unique", errors)
        if sr_oracle.exists():
            check(_count_jsonl(sr_oracle) == 3000, "SPORTREASON oracle export row count is not 3000", errors)
        if sr_private.exists():
            rows = list(iter_jsonl(sr_private))
            check(len(rows) == 3000, "SPORTREASON private reference row count is not 3000", errors)
            check(all(bool(row.get("answers")) for row in rows), "SPORTREASON private reference has missing answers", errors)
            check(all(bool(row.get("gold_evidence_ids")) for row in rows), "SPORTREASON private reference has missing gold evidence IDs", errors)
    elif not sr_raw.exists():
        warnings.append("SPORTREASON upstream data not fetched yet")

    # Validate every model-visible runtime query at the metadata level.
    for runtime_file in [sr_queries, sr_oracle, RUNTIME_DATA_DIR / "case_07_sportu" / "queries_hard_mc.jsonl"]:
        if not runtime_file.exists():
            continue
        for row in iter_jsonl(runtime_file):
            leak = RUNTIME_FORBIDDEN.intersection({str(k).casefold() for k in row})
            check(not leak, f"Runtime answer leakage in {runtime_file}: {sorted(leak)}", errors)
            if runtime_file == sr_oracle:
                for evidence in row.get("evidences", []) if isinstance(row.get("evidences"), list) else []:
                    if isinstance(evidence, dict):
                        blocked = {"answer", "answers", "seed_answer", "seed_answers", "reason", "is_gold", "gold", "label"}
                        e_leak = blocked.intersection({str(k).casefold() for k in evidence})
                        check(not e_leak, f"Oracle evidence metadata leak in {runtime_file}: {sorted(e_leak)}", errors)

    su_mc = EXTERNAL_DATA_DIR / "sportu" / "upstream" / "data" / "SportU_Video_mc.json"
    su_queries = RUNTIME_DATA_DIR / "case_07_sportu" / "queries_hard_mc.jsonl"
    if strict_external:
        check(su_mc.exists(), "SPORTU upstream annotations not fetched", errors)
        check(su_queries.exists(), "SPORTU hard-MC model-safe export not prepared", errors)
        su_private = EVALUATOR_PRIVATE_DIR / "case_07_sportu_reference.jsonl"
        check(su_private.exists(), "SPORTU normalized private reference not prepared", errors)
        if su_mc.exists() and su_queries.exists():
            rows = read_json(su_mc)
            hard_count = sum(1 for row in rows if str(row.get("difficulty level", "")).strip().casefold() == "hard")
            unique_video_count = len({str(row.get("id", "")) for row in rows})
            check(len(rows) == 10973, f"SPORTU upstream MC count is {len(rows)}, expected 10973", errors)
            check(unique_video_count == 1701, f"SPORTU unique video count is {unique_video_count}, expected 1701", errors)
            check(hard_count == 1867, f"SPORTU hard MC count is {hard_count}, expected 1867", errors)
            check(_count_jsonl(su_queries) == hard_count, f"SPORTU hard-MC export count does not match upstream hard count ({hard_count})", errors)
            su_ids = _jsonl_ids(su_queries)
            check(len(su_ids) == len(set(su_ids)), "SPORTU generated question IDs are not unique", errors)
            check(all(bool(row.get("media_id")) for row in iter_jsonl(su_queries)), "SPORTU query export has missing media_id", errors)
        if su_private.exists():
            refs = list(iter_jsonl(su_private))
            check(len(refs) == 1867, f"SPORTU private hard-MC reference count is {len(refs)}, expected 1867", errors)
            check(all(row.get("answer") not in (None, "") for row in refs), "SPORTU private reference has missing answers", errors)
    elif not su_mc.exists():
        warnings.append("SPORTU upstream annotations not fetched yet")

    # Exact upstream snapshots should be pinned whenever fetched.
    for name in ("sportreason", "sportu"):
        upstream = EXTERNAL_DATA_DIR / name / "upstream"
        pin = EXTERNAL_DATA_DIR / name / "SOURCE_PIN.json"
        if upstream.exists():
            check(pin.exists(), f"Fetched {name} data missing SOURCE_PIN.json", errors)
            if pin.exists():
                obj = read_json(pin)
                check(bool(obj.get("commit")), f"{name} SOURCE_PIN.json missing commit SHA", errors)

    video_root = EXTERNAL_DATA_DIR / "sportu" / "videos"
    exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
    video_count = len([p for p in video_root.rglob("*") if p.is_file() and p.suffix.casefold() in exts]) if video_root.exists() else 0
    if require_sportu_videos:
        check(video_count >= 1701, f"SPORTU video set incomplete: found {video_count}, expected at least 1701 clips", errors)
    elif video_count < 1701:
        warnings.append(f"SPORTU videos are optional/not complete locally ({video_count}/1701 found)")

    if DB_PATH.exists():
        with sqlite3.connect(DB_PATH) as conn:
            db_cases = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
            check(db_cases == len(ids), f"DB case count {db_cases} != filesystem case count {len(ids)}", errors)
            for cid, case_json in conn.execute("SELECT case_id, case_json FROM cases"):
                obj = json.loads(case_json)
                leak = _case_leaks(obj)
                check(not leak, f"DB reference leakage in {cid}: {sorted(leak)}", errors)
            for cid, sid, sample_json in conn.execute("SELECT case_id, sample_id, sample_json FROM benchmark_samples"):
                obj = json.loads(sample_json)
                leak = RUNTIME_FORBIDDEN.intersection({str(k).casefold() for k in obj})
                check(not leak, f"DB sample reference leakage in {cid}/{sid}: {sorted(leak)}", errors)
            if strict_external:
                sr_db = conn.execute("SELECT COUNT(*) FROM benchmark_samples WHERE case_id='case_06_sportreason'").fetchone()[0]
                su_db = conn.execute("SELECT COUNT(*) FROM benchmark_samples WHERE case_id='case_07_sportu'").fetchone()[0]
                oracle_db = conn.execute("SELECT COUNT(*) FROM oracle_evidence WHERE case_id='case_06_sportreason'").fetchone()[0]
                check(sr_db == 3000, f"DB SPORTREASON sample count is {sr_db}, expected 3000", errors)
                if su_queries.exists():
                    check(su_db == _count_jsonl(su_queries), f"DB SPORTU sample count is {su_db}, export has {_count_jsonl(su_queries)}", errors)
                check(oracle_db == 3000, f"DB SPORTREASON oracle count is {oracle_db}, expected 3000", errors)
    else:
        warnings.append("Benchmark DB is not built yet")

    return {
        "ok": not errors,
        "case_count": len(ids),
        "case_ids": sorted(ids),
        "sportu_video_files": video_count,
        "errors": errors,
        "warnings": warnings,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate benchmark integrity and answer isolation.")
    parser.add_argument("--strict-external", action="store_true")
    parser.add_argument("--require-sportu-videos", action="store_true")
    args = parser.parse_args()
    result = validate(args.strict_external, args.require_sportu_videos)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
