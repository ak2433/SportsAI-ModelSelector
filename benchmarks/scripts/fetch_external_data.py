from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import (  # noqa: E402
    EXTERNAL_DATA_DIR,
    extract_sportreason_answers,
    read_json,
    safe_relative,
    sportreason_answer_location,
    write_json,
)

SOURCES = {
    "sportreason": "https://github.com/kaiyuef/SportReason.git",
    "sportu": "https://github.com/chili-lab/SPORTU.git",
}
SPORTU_DRIVE = "https://drive.google.com/drive/folders/1nvA8gqF32lrhqzhbJ2r39-TwwW5tEvsu?usp=sharing"


def run(cmd: list[str], cwd: Path | None = None) -> str:
    proc = subprocess.run(cmd, cwd=cwd, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stdout}")
    return proc.stdout.strip()


def _default_branch(target: Path) -> str:
    try:
        ref = run(["git", "symbolic-ref", "--short", "refs/remotes/origin/HEAD"], cwd=target)
        if ref.startswith("origin/"):
            return ref.split("/", 1)[1]
    except RuntimeError:
        pass
    branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=target)
    return branch if branch and branch != "HEAD" else "main"


def clone_or_refresh(name: str, refresh: bool) -> Path:
    target = EXTERNAL_DATA_DIR / name / "upstream"
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and (target / ".git").exists():
        if refresh:
            dirty = run(["git", "status", "--porcelain"], cwd=target)
            if dirty:
                raise RuntimeError(f"Refusing to refresh modified upstream checkout: {target}")
            branch = _default_branch(target)
            run(["git", "fetch", "--depth", "1", "origin", branch], cwd=target)
            run(["git", "checkout", "-q", branch], cwd=target)
            run(["git", "reset", "--hard", f"origin/{branch}"], cwd=target)
    elif target.exists():
        raise RuntimeError(f"{target} exists but is not a Git checkout; move it and retry")
    else:
        run(["git", "clone", "--depth", "1", SOURCES[name], str(target)])

    branch = _default_branch(target)
    sha = run(["git", "rev-parse", "HEAD"], cwd=target)
    source_pin = {
        "source": SOURCES[name],
        "commit": sha,
        "branch": branch,
    }
    write_json(target.parent / "SOURCE_PIN.json", source_pin)
    return target


def validate_sportreason(upstream: Path) -> dict:
    path = upstream / "dataset" / "merged_dataset_final.jsonl"
    if not path.exists():
        raise RuntimeError(f"Missing SPORTREASON dataset: {path}")

    count = with_answers = with_evidence = 0
    answer_locations: dict[str, int] = {}
    categories: dict[str, int] = {}
    seen_ids: set[str] = set()

    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise RuntimeError(f"SPORTREASON row {line_no} is not an object")
            sid = str(row.get("id") or "")
            if not sid:
                raise RuntimeError(f"SPORTREASON row {line_no} has no id")
            if sid in seen_ids:
                raise RuntimeError(f"SPORTREASON duplicate id: {sid}")
            seen_ids.add(sid)

            question = row.get("seed_question") or row.get("question") or row.get("extended_question")
            if not question:
                raise RuntimeError(f"SPORTREASON row {line_no} has no question")

            answers = extract_sportreason_answers(row)
            if answers:
                with_answers += 1
                loc = sportreason_answer_location(row) or "unknown"
                answer_locations[loc] = answer_locations.get(loc, 0) + 1
            if row.get("gold_evidences"):
                with_evidence += 1

            meta = row.get("meta") if isinstance(row.get("meta"), dict) else {}
            cat = row.get("question_category") or meta.get("question_category") or "unknown"
            categories[str(cat)] = categories.get(str(cat), 0) + 1
            count += 1

    if count != 3000:
        raise RuntimeError(f"SPORTREASON expected 3000 samples; found {count}")
    if with_answers != count:
        raise RuntimeError(
            f"SPORTREASON answer coverage incomplete after checking top-level and meta fields: {with_answers}/{count}"
        )
    if with_evidence != count:
        raise RuntimeError(f"SPORTREASON gold-evidence coverage incomplete: {with_evidence}/{count}")

    return {
        "samples": count,
        "samples_with_answers": with_answers,
        "samples_with_gold_evidence": with_evidence,
        "answer_locations": answer_locations,
        "question_categories": categories,
    }


def validate_sportu(upstream: Path) -> dict:
    data = upstream / "data"
    text_path = data / "SportU_text.json"
    mc_path = data / "SportU_Video_mc.json"
    oe_path = data / "SportU_video_oe.json"
    missing = [str(p) for p in [text_path, mc_path, oe_path] if not p.exists()]
    if missing:
        raise RuntimeError("Missing SPORTU files: " + ", ".join(missing))

    text_rows = read_json(text_path)
    mc_rows = read_json(mc_path)
    oe_rows = read_json(oe_path)
    if not all(isinstance(x, list) for x in (text_rows, mc_rows, oe_rows)):
        raise RuntimeError("SPORTU annotation files must be JSON arrays")

    expected = [("text", len(text_rows), 900), ("mc", len(mc_rows), 10973), ("oe", len(oe_rows), 1075)]
    errors = [f"{name}: expected {want}, found {got}" for name, got, want in expected if got != want]
    if errors:
        raise RuntimeError("SPORTU count validation failed: " + "; ".join(errors))

    # SPORTU intentionally reuses the same video ID for multiple MC questions.
    # There are 10,973 MC QA rows over 1,701 unique video clips.
    mc_video_ids = [str(row.get("id", "")) for row in mc_rows]
    if any(not x for x in mc_video_ids):
        raise RuntimeError("SPORTU MC data contain blank video IDs")
    unique_video_ids = set(mc_video_ids)
    if len(unique_video_ids) != 1701:
        raise RuntimeError(
            f"SPORTU expected 1,701 unique MC video IDs; found {len(unique_video_ids)}"
        )

    oe_ids = [str(row.get("id", "")) for row in oe_rows]
    if any(not x for x in oe_ids):
        raise RuntimeError("SPORTU open-ended data contain blank video IDs")
    if len(set(oe_ids)) != len(oe_ids):
        raise RuntimeError("SPORTU open-ended data unexpectedly contain duplicate video IDs")
    if not set(oe_ids).issubset(unique_video_ids):
        raise RuntimeError("SPORTU open-ended video IDs are not a subset of the released MC video IDs")

    hard_mc = sum(1 for row in mc_rows if str(row.get("difficulty level", "")).strip().casefold() == "hard")
    if hard_mc != 1867:
        raise RuntimeError(f"SPORTU expected 1,867 hard MC rows; found {hard_mc}")

    return {
        "text": len(text_rows),
        "mc": len(mc_rows),
        "oe": len(oe_rows),
        "total_video_qa": len(mc_rows) + len(oe_rows),
        "unique_video_clips": len(unique_video_ids),
        "hard_mc": hard_mc,
        "reused_mc_video_ids": len(mc_rows) - len(unique_video_ids),
    }


def _safe_extract_zip(archive: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            target = destination / info.filename
            safe_relative(destination, target)
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def fetch_sportu_videos() -> dict:
    try:
        import gdown  # type: ignore
    except ImportError as exc:
        raise RuntimeError(
            "SPORTU video download requires gdown. Install with: pip install -r benchmarks/requirements-benchmarks.txt"
        ) from exc

    download_root = EXTERNAL_DATA_DIR / "sportu" / "video_downloads"
    video_root = EXTERNAL_DATA_DIR / "sportu" / "videos"
    download_root.mkdir(parents=True, exist_ok=True)
    video_root.mkdir(parents=True, exist_ok=True)

    files = gdown.download_folder(url=SPORTU_DRIVE, output=str(download_root), quiet=False, resume=True)
    files = files or []

    for archive in download_root.rglob("*.zip"):
        _safe_extract_zip(archive, video_root / archive.stem)

    exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
    for src in download_root.rglob("*"):
        if src.is_file() and src.suffix.casefold() in exts:
            rel = src.relative_to(download_root)
            dst = video_root / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if not dst.exists() or dst.stat().st_size != src.stat().st_size:
                shutil.copy2(src, dst)

    media = [p for p in video_root.rglob("*") if p.is_file() and p.suffix.casefold() in exts]
    return {"downloaded_items": len(files), "video_files_found": len(media), "expected_video_clips": 1701}


def main() -> int:
    parser = argparse.ArgumentParser(description="Fetch exact upstream benchmark snapshots locally.")
    parser.add_argument("--case", choices=["sportreason", "sportu", "all"], default="all")
    parser.add_argument("--refresh", action="store_true", help="Refresh an existing checkout to the current upstream default branch")
    parser.add_argument("--include-videos", action="store_true", help="Download SPORTU video media from the authors' Drive folder")
    args = parser.parse_args()

    selected = ["sportreason", "sportu"] if args.case == "all" else [args.case]
    report = {}
    for name in selected:
        upstream = clone_or_refresh(name, args.refresh)
        if name == "sportreason":
            report[name] = validate_sportreason(upstream)
        else:
            report[name] = validate_sportu(upstream)
            if args.include_videos:
                report[name]["videos"] = fetch_sportu_videos()

    write_json(EXTERNAL_DATA_DIR / "FETCH_REPORT.json", report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    print("\nNext: python -m benchmarks.cli prepare")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
