from __future__ import annotations

import argparse
import json
import shutil
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import (  # noqa: E402
    BENCHMARKS_DIR,
    CASES_DIR,
    EVALUATOR_PRIVATE_DIR,
    EXTERNAL_DATA_DIR,
    extract_sportreason_answers,
    REFERENCE_DIR,
    RUNTIME_DATA_DIR,
    case_dirs,
    iter_jsonl,
    read_json,
    write_json,
    write_jsonl,
)

# Fields that are evaluator/reference results rather than legitimate model inputs.
REFERENCE_KEYS = {
    "reference_answer",
    "reference_details",
    "actual_order",
    "actual_win_probability",
    "optimized_order",
    "optimized_lineup",
    "optimized_xi",
    "optimized_runs_per_game",
    "optimized_win_probability",
    "optimized_probability",
    "recommended_order",
    "recommended_lineup",
    "recommended_xi",
}
REFERENCE_PREFIXES = ("optimized_", "recommended_")


def _is_reference_key(key: str) -> bool:
    return key in REFERENCE_KEYS or key.startswith(REFERENCE_PREFIXES)


def migrate_reference_answers() -> list[str]:
    """Move evaluator-only outputs out of model-visible case.json files.

    The migration is conservative: it moves explicit reference/optimized/recommended
    result fields and known actual-result fields, while preserving task setup,
    baselines, source provenance, and model-visible historical context.
    """
    REFERENCE_DIR.mkdir(parents=True, exist_ok=True)
    changed: list[str] = []

    for folder in case_dirs():
        case_id = folder.name
        if case_id in {"case_06_sportreason", "case_07_sportu"}:
            continue
        case_path = folder / "case.json"
        case = read_json(case_path)
        if not isinstance(case, dict):
            raise ValueError(f"Expected JSON object in {case_path}")

        extracted: dict[str, Any] = {}
        for key in list(case.keys()):
            if _is_reference_key(key):
                extracted[key] = case.pop(key)

        if not extracted:
            continue

        ref_path = REFERENCE_DIR / f"{case_id}.json"
        if ref_path.exists():
            existing = read_json(ref_path)
            ref = existing if isinstance(existing, dict) else {}
        else:
            ref = {}
        ref.setdefault("case_id", case_id)
        ref.setdefault("kind", "single_case")
        ref.setdefault("evaluator", "auto")
        ref.update(extracted)
        write_json(ref_path, ref)
        write_json(case_path, case)
        changed.append(case_id)

    return changed


def rebuild_cases_registry() -> None:
    registry_path = CASES_DIR / "cases.json"
    case_objects = [read_json(folder / "case.json") for folder in case_dirs()]

    if not registry_path.exists():
        write_json(registry_path, case_objects)
        return

    try:
        current = read_json(registry_path)
    except Exception:
        backup = registry_path.with_suffix(".json.pre-upgrade.bak")
        shutil.copy2(registry_path, backup)
        write_json(registry_path, case_objects)
        return

    # Preserve the repository's established registry shape when possible.
    if isinstance(current, list):
        write_json(registry_path, case_objects)
    elif isinstance(current, dict) and isinstance(current.get("cases"), list):
        current["cases"] = case_objects
        write_json(registry_path, current)
    elif isinstance(current, dict) and all(isinstance(k, str) for k in current):
        if any(k.startswith("case_") for k in current):
            write_json(registry_path, {c["id"]: c for c in case_objects})
        else:
            backup = registry_path.with_suffix(".json.pre-upgrade.bak")
            shutil.copy2(registry_path, backup)
            write_json(registry_path, case_objects)
    else:
        backup = registry_path.with_suffix(".json.pre-upgrade.bak")
        shutil.copy2(registry_path, backup)
        write_json(registry_path, case_objects)


def _first_nonempty(sample: dict[str, Any], keys: list[str]) -> Any:
    for key in keys:
        value = sample.get(key)
        if value not in (None, "", [], {}):
            return value
    return None


def _gold_evidence_ids(sample: dict[str, Any]) -> list[str]:
    explicit = sample.get("gold_evidence_ids")
    if isinstance(explicit, list) and explicit:
        return [str(x) for x in explicit if x is not None]

    ids: list[str] = []
    evidences = sample.get("gold_evidences")
    if isinstance(evidences, list):
        for evidence in evidences:
            if isinstance(evidence, dict):
                value = evidence.get("id") or evidence.get("evidence_id")
                if value is not None:
                    ids.append(str(value))
    return ids


def _model_safe_evidence(evidence: Any) -> Any:
    """Strip evaluator/meta fields while preserving the evidence itself."""
    if not isinstance(evidence, dict):
        return evidence
    blocked = {
        "reason",                 # human rationale for why this item is gold
        "is_gold",
        "gold",
        "label",
        "answer",
        "answers",
        "seed_answer",
        "seed_answers",
    }
    return {k: v for k, v in evidence.items() if str(k).casefold() not in blocked}


def _detect_sportreason_corpus(upstream: Path) -> list[str]:
    """Return only explicit corpus-like JSONL files if an upstream snapshot exists.

    We intentionally do not treat arbitrary JSONL files as a retrieval corpus. The
    official repo currently publishes the 3,000-QA file but not a directly packaged
    complete ~200K corpus snapshot. This detection exists for a future/pinned snapshot
    without silently changing benchmark semantics.
    """
    allowed_names = {
        "chunked_data.jsonl",
        "expanded_chunked_data.jsonl",
        "expanded_infobox_content.jsonl",
        "expanded_tables_content.jsonl",
        "infobox_content_updated.jsonl",
        "tables_content_updated.jsonl",
    }
    found: list[str] = []
    for path in upstream.rglob("*.jsonl"):
        if path.name in allowed_names:
            found.append(str(path.relative_to(upstream)))
    return sorted(found)



def prepare_case03_sqlite() -> dict[str, Any]:
    """Extract the committed European Soccer Database into ignored runtime_data.

    The source ZIP stays untouched/committed; the extracted SQLite database is
    generated locally and queried read-only by the MCP server.
    """
    source = CASES_DIR / "case_03_starting_xi" / "data" / "database.sqlite.zip"
    if not source.exists():
        return {"ready": False, "reason": f"missing {source}"}

    runtime = RUNTIME_DATA_DIR / "case_03_starting_xi"
    runtime.mkdir(parents=True, exist_ok=True)
    target = runtime / "database.sqlite"

    with zipfile.ZipFile(source) as zf:
        candidates = [
            info for info in zf.infolist()
            if not info.is_dir() and Path(info.filename).suffix.casefold() in {".sqlite", ".db", ".sqlite3"}
        ]
        if not candidates:
            raise ValueError(f"No SQLite database found inside {source}")
        # Prefer the canonical database.sqlite when present, otherwise the largest
        # database-looking member. Never extract arbitrary paths from the archive.
        candidates.sort(key=lambda info: (Path(info.filename).name != "database.sqlite", -info.file_size, info.filename))
        chosen = candidates[0]
        with zf.open(chosen) as src, target.open("wb") as dst:
            shutil.copyfileobj(src, dst)

    manifest = {
        "case_id": "case_03_starting_xi",
        "source_zip": str(source.relative_to(BENCHMARKS_DIR)),
        "archive_member": chosen.filename,
        "runtime_database": str(target.relative_to(BENCHMARKS_DIR)),
        "size_bytes": target.stat().st_size,
    }
    write_json(runtime / "manifest.json", manifest)
    return {"ready": True, **manifest}

def prepare_sportreason() -> dict[str, Any]:
    upstream = EXTERNAL_DATA_DIR / "sportreason" / "upstream"
    source = upstream / "dataset" / "merged_dataset_final.jsonl"
    if not source.exists():
        return {"ready": False, "reason": f"missing {source}"}

    runtime = RUNTIME_DATA_DIR / "case_06_sportreason"
    query_path = runtime / "queries.jsonl"
    oracle_visible_path = runtime / "oracle_evidence.jsonl"
    private_path = EVALUATOR_PRIVATE_DIR / "case_06_sportreason_reference.jsonl"

    queries: list[dict[str, Any]] = []
    oracle_rows: list[dict[str, Any]] = []
    private_rows: list[dict[str, Any]] = []
    count = 0
    with_oracle = 0
    with_answers = 0
    categories: dict[str, int] = {}
    seen_ids: set[str] = set()

    for idx, sample in enumerate(iter_jsonl(source), 1):
        count += 1
        sample_id = str(sample.get("id") or sample.get("seed_id") or f"sportreason_{idx:04d}")
        if sample_id in seen_ids:
            raise ValueError(f"SPORTREASON duplicate sample id: {sample_id}")
        seen_ids.add(sample_id)

        question = _first_nonempty(sample, ["seed_question", "question", "extended_question"])
        if question is None:
            raise ValueError(f"SPORTREASON sample {sample_id} has no question field")

        meta = sample.get("meta") if isinstance(sample.get("meta"), dict) else {}
        category = sample.get("question_category") or meta.get("question_category")
        if category is not None:
            categories[str(category)] = categories.get(str(category), 0) + 1

        query = {
            "id": sample_id,
            "question": question,
            "question_category": category,
            "reasoning_type": sample.get("reasoning_type") or meta.get("reasoning_type"),
            "difficulty": sample.get("difficulty") or meta.get("difficulty"),
            "temporal_reasoning": sample.get("temporal_reasoning") or meta.get("temporal_reasoning"),
        }
        queries.append({k: v for k, v in query.items() if v is not None and v != ""})

        raw_evidences = sample.get("gold_evidences") or []
        safe_evidences = [_model_safe_evidence(e) for e in raw_evidences] if isinstance(raw_evidences, list) else []
        if safe_evidences:
            with_oracle += 1
        oracle_rows.append({"id": sample_id, "question": question, "evidences": safe_evidences})

        answers = extract_sportreason_answers(sample)
        if answers:
            with_answers += 1
        private_rows.append(
            {
                "id": sample_id,
                "answers": answers,
                "gold_evidence_ids": _gold_evidence_ids(sample),
                "question_category": category,
            }
        )

    if count != 3000:
        raise ValueError(f"SPORTREASON validation failed: expected 3000 samples, found {count}")
    if with_answers != count:
        raise ValueError(f"SPORTREASON validation failed: recovered answers for {with_answers}/{count} samples")
    if with_oracle != count:
        raise ValueError(f"SPORTREASON validation failed: recovered gold evidence for {with_oracle}/{count} samples")

    write_jsonl(query_path, queries)
    write_jsonl(oracle_visible_path, oracle_rows)
    write_jsonl(private_path, private_rows)

    corpus_files = _detect_sportreason_corpus(upstream)
    manifest = {
        "case_id": "case_06_sportreason",
        "query_count": count,
        "answer_label_count": with_answers,
        "oracle_evidence_query_count": with_oracle,
        "question_categories": categories,
        "queries": str(query_path.relative_to(BENCHMARKS_DIR)),
        "oracle_evidence": str(oracle_visible_path.relative_to(BENCHMARKS_DIR)),
        "private_reference": str(private_path.relative_to(BENCHMARKS_DIR)),
        "full_corpus_files_detected": corpus_files,
        "retrieval_mode_ready": bool(corpus_files),
        "oracle_evidence_mode_ready": with_oracle == count,
        "retrieval_note": (
            "Full corpus snapshot detected locally." if corpus_files else
            "Paper reports ~200K corpus items, but no directly packaged complete corpus snapshot was detected; use oracle-evidence mode or supply a pinned corpus snapshot."
        ),
    }
    write_json(runtime / "manifest.json", manifest)
    return {"ready": True, **manifest}


def prepare_sportu() -> dict[str, Any]:
    source = EXTERNAL_DATA_DIR / "sportu" / "upstream" / "data" / "SportU_Video_mc.json"
    if not source.exists():
        return {"ready": False, "reason": f"missing {source}"}

    raw = read_json(source)
    if not isinstance(raw, list):
        raise ValueError("SPORTU MC file must be a JSON list")
    if len(raw) != 10973:
        raise ValueError(f"SPORTU validation failed: expected 10,973 MC rows, found {len(raw)}")

    runtime = RUNTIME_DATA_DIR / "case_07_sportu"
    query_path = runtime / "queries_hard_mc.jsonl"
    private_path = EVALUATOR_PRIVATE_DIR / "case_07_sportu_reference.jsonl"
    hard_queries: list[dict[str, Any]] = []
    private_rows: list[dict[str, Any]] = []

    # In the official release, `id` is a VIDEO ID and is intentionally repeated
    # for multiple questions. Give each QA row a deterministic question ID while
    # retaining media_id for video lookup.
    occurrences: dict[str, int] = {}
    unique_video_ids: set[str] = set()
    hard_video_ids: set[str] = set()

    for row_index, row in enumerate(raw, 1):
        media_id = str(row.get("id") or "")
        if not media_id:
            raise ValueError(f"SPORTU MC row {row_index} has no video id")
        unique_video_ids.add(media_id)
        occurrences[media_id] = occurrences.get(media_id, 0) + 1
        question_id = f"{media_id}__mc_{occurrences[media_id]:02d}"

        difficulty = str(row.get("difficulty level", "")).strip().casefold()
        if difficulty != "hard":
            continue
        hard_video_ids.add(media_id)

        hard_queries.append(
            {
                "id": question_id,
                "media_id": media_id,
                "source_row": row_index,
                "question": row["question"],
                "options": row.get("options", {}),
                "difficulty": "hard",
            }
        )
        private_rows.append(
            {
                "id": question_id,
                "media_id": media_id,
                "source_row": row_index,
                "answer": row.get("answer"),
                "difficulty": "hard",
            }
        )

    if len(unique_video_ids) != 1701:
        raise ValueError(f"SPORTU expected 1,701 unique video IDs, found {len(unique_video_ids)}")
    if len(hard_queries) != 1867:
        raise ValueError(f"SPORTU expected 1,867 hard MC questions, found {len(hard_queries)}")
    if len({row["id"] for row in hard_queries}) != len(hard_queries):
        raise ValueError("Generated SPORTU question IDs are not unique")

    write_jsonl(query_path, hard_queries)
    write_jsonl(private_path, private_rows)

    media_root = EXTERNAL_DATA_DIR / "sportu" / "videos"
    media_files: list[Path] = []
    if media_root.exists():
        extensions = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
        media_files = [p for p in media_root.rglob("*") if p.is_file() and p.suffix.casefold() in extensions]

    manifest = {
        "case_id": "case_07_sportu",
        "upstream_mc_count": len(raw),
        "unique_video_clip_ids": len(unique_video_ids),
        "hard_mc_count": len(hard_queries),
        "hard_unique_video_ids": len(hard_video_ids),
        "queries": str(query_path.relative_to(BENCHMARKS_DIR)),
        "private_reference": str(private_path.relative_to(BENCHMARKS_DIR)),
        "local_video_file_count": len(media_files),
        "video_mode_ready": len(media_files) >= 1701,
    }
    write_json(runtime / "manifest.json", manifest)
    return {"ready": True, **manifest}


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare model-safe benchmark inputs and hidden references.")
    parser.add_argument("--migrate-only", action="store_true")
    parser.add_argument("--skip-registry", action="store_true")
    args = parser.parse_args()

    changed = migrate_reference_answers()
    if not args.skip_registry:
        rebuild_cases_registry()

    print(f"Migrated evaluator-only fields from {len(changed)} existing case(s).")
    if changed:
        print("  " + ", ".join(changed))

    if args.migrate_only:
        return 0

    c3 = prepare_case03_sqlite()
    sr = prepare_sportreason()
    su = prepare_sportu()
    print("CASE 03 runtime SQLite:", json.dumps(c3, ensure_ascii=False))
    print("SPORTREASON:", json.dumps(sr, ensure_ascii=False))
    print("SPORTU:", json.dumps(su, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
