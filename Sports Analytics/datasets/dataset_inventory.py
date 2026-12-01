"""Inventory existing datasets and sample SportsDataverse metadata without reading full assets."""

import argparse
from collections import Counter
import csv
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from acquire_remaining_verified import selected_sdv_manifest

SOURCE = "https://github.com/sportsdataverse/sportsdataverse-data"
FORMATS = (".csv.gz", ".json.gz", ".parquet", ".feather", ".csv", ".json", ".xlsx", ".xls", ".zip")
COVERAGE_COLUMN = {"date", "game_date", "game_date_time", "start_date", "season", "season_year", "year", "game_year"}
PRIORITY = {
    ("espn_nba_schedules", "nba_schedule_2024.parquet"),
    ("espn_nba_team_boxscores", "team_box_2024.parquet"),
    ("espn_nba_pbp", "play_by_play_2024.parquet"),
}
LICENSE_NOTE = "Repo declares CC BY 4.0; confirm asset and upstream provider reuse terms before redistribution."
PURPOSES = {
    "schedules": ("event identity, dates and team joins", "candidate"),
    "box_scores": ("player/team aggregates and game totals", "candidate"),
    "play_by_play": ("within-game counts and sequential events", "candidate"),
    "identity": ("entity reconciliation", "join_only"),
    "metadata": ("lookup context", "supporting"),
    "models": ("comparison with upstream features or predictions", "avoid_as_factual_ground_truth"),
    "summary_statistics": ("season or player comparisons after definitions are reconciled", "needs_definition_checks"),
    "other": ("source-specific exploration", "unreviewed"),
}


def kind(tag):
    for result, pattern in (
        ("identity", r"crosswalk|lookup|mapping"),
        ("models", r"model|xg|expected|_wp(?:_|$)|_ep(?:_|$)"),
        ("box_scores", r"box|boxscore"),
        ("schedules", r"sched|scoreboard|fixtures"),
        ("play_by_play", r"pbp|play.by.play|pitches|game_state"),
        ("summary_statistics", r"stats|impact|leaders|rank|groups"),
        ("metadata", r"roster|team|player|venue|league"),
    ):
        if re.search(pattern, tag):
            return result
    return "other"


def format_of(name):
    return next((suffix[1:] for suffix in FORMATS if name.lower().endswith(suffix)), "unknown")


def read_metadata(path, fmt):
    if fmt == "parquet":
        import pyarrow.parquet as pq

        with pq.ParquetFile(path) as table:
            metadata = table.metadata
            columns = [[field.name, str(field.type)[:120]] for field in table.schema_arrow]
            coverage = {}
            for idx in range(metadata.num_columns):
                name = metadata.schema.column(idx).path
                if name.lower() not in COVERAGE_COLUMN:
                    continue
                lows, highs = [], []
                for group in range(metadata.num_row_groups):
                    stats = metadata.row_group(group).column(idx).statistics
                    if stats is not None and stats.has_min_max and stats.min is not None and stats.max is not None:
                        lows.append(stats.min)
                        highs.append(stats.max)
                if metadata.num_row_groups and len(lows) == metadata.num_row_groups:
                    coverage[name] = [str(min(lows))[:48], str(max(highs))[:48]]
            return {"rows_reported": metadata.num_rows, "columns": columns, "footer_min_max": coverage}
    if fmt in {"csv", "csv.gz"}:
        opener = gzip.open if fmt.endswith(".gz") else open
        with opener(path, "rb") as stream:
            payload = stream.readline(65537)
        if not payload or len(payload) > 65536:
            raise ValueError("empty or oversized CSV header")
        return {"columns": next(csv.reader([payload.decode("utf-8-sig")], strict=True))}
    if fmt in {"json", "json.gz"}:
        opener = gzip.open if fmt.endswith(".gz") else open
        with opener(path, "rb") as stream:
            payload = stream.read(65537)
        if len(payload) > 65536:
            return {"status": "schema_skipped_json_over_64k"}
        value = json.loads(payload)
        if isinstance(value, list):
            example = value[0] if value else None
            return {"rows_reported": len(value), "columns": sorted(example) if isinstance(example, dict) else []}
        return {"top_level_keys": sorted(value)} if isinstance(value, dict) else {"status": "json_scalar"}
    return {"status": "schema_unsupported_format"}


def selected_paths(root, manifest):
    for item in manifest:
        sport, tag, name = (item[field] for field in ("sport", "tag", "name"))
        parts = sport, tag, name
        if not all(isinstance(x, str) and x not in {"", ".", ".."} and "/" not in x and "\\" not in x for x in parts):
            raise ValueError("Invalid path component in selected-assets manifest")
        relative = Path(sport) / "raw/sportsdataverse" / tag / name
        file = root / relative
        if not file.resolve().is_relative_to(root):
            raise ValueError("Selected asset resolves outside archive")
        yield item, relative, file


def inventory(root, output):
    root = root.resolve(strict=True)
    manifest_path = selected_sdv_manifest(root)
    manifest = json.loads(manifest_path.read_bytes())
    entries = sorted(selected_paths(root, manifest), key=lambda record: record[1].as_posix())
    groups, hashes = Counter(), Counter()
    seen, sampled_groups = set(), set()
    totals, sport, formats, kinds, samples = (Counter() for _ in range(5))
    duplicates = Counter()
    for item, rel, path in entries:
        name = path.name
        fmt = format_of(name)
        stem = name[:-(len(fmt) + 1)] if fmt != "unknown" else name
        groups[(item["sport"], stem.casefold(), item["size"])] += 1
    priority = {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", encoding="utf-8") as stream:
        for item, rel, path in entries:
            key = rel.as_posix().casefold()
            if key in seen:
                raise ValueError(f"Duplicate selected destination: {rel}")
            seen.add(key)
            provider, tag, name = item["sport"], item["tag"], item["name"]
            fmt = format_of(name)
            family = kind(tag + " " + name)
            stem = name[:-(len(fmt) + 1)] if fmt != "unknown" else name
            group = provider, tag, fmt
            wanted = (tag, name) in PRIORITY
            size = path.stat().st_size if path.is_file() else None
            expected = item.get("size")
            status = ("missing" if size is None else "size_unknown" if expected is None else
                      "size_match" if expected == size else "size_mismatch")
            totals[status] += 1
            totals["logical_bytes"] += size or 0
            sport[provider] += 1
            formats[fmt] += 1
            kinds[family] += 1
            peer_count = groups[(provider, stem.casefold(), expected)]
            if peer_count > 1:
                duplicates["name_and_size_candidates"] += 1
            detail = None
            if size is not None and (wanted or group not in sampled_groups):
                sampled_groups.add(group)
                try:
                    detail = read_metadata(path, fmt)
                    detail.setdefault("status", "schema_sampled")
                    if size <= 2 * 1024 * 1024:
                        with path.open("rb") as fp:
                            detail["sha256"] = sha256(fp.read()).hexdigest()
                        hashes[detail["sha256"]] += 1
                except (OSError, ValueError, ImportError, UnicodeError, csv.Error) as exc:
                    detail = {"status": "schema_sample_error", "error_type": type(exc).__name__}
                samples[detail["status"]] += 1
            record = {
                "sport": provider, "source": SOURCE, "tag": tag, "path": rel.as_posix(),
                "dataset_type": family, "format": fmt, "size_bytes": size, "expected_bytes": expected,
                "verification": status, "filename_year_hints": sorted(set(re.findall(r"(?<!\d)(?:18|19|20)\d{2}(?!\d)", stem))),
                "same_sport_stem_and_size_peers": peer_count, "sample_metadata": detail,
                "license": LICENSE_NOTE, "potential_use": PURPOSES[family][0],
                "benchmark_suitability": PURPOSES[family][1],
            }
            if wanted:
                priority[rel.as_posix()] = record
            stream.write(json.dumps(record, separators=(",", ":"), ensure_ascii=False) + "\n")
    return {
        "version": "sportsai-archive-inventory-v1",
        "manifest_sha256": sha256(manifest_path.read_bytes()).hexdigest(),
        "selected_assets": len(entries), "release_tags": len({item["tag"] for item, _, _ in entries}),
        "verification": dict(totals), "by_sport": dict(sport), "by_format": dict(formats), "by_type": dict(kinds),
        "sample_method": "first path per sport, release tag and format, plus explicitly selected NBA tables",
        "samples": dict(samples), "sampled_hash_reads": sum(hashes.values()),
        "sampled_duplicate_hash_groups": sum(n > 1 for n in hashes.values()),
        "sampled_duplicate_hash_assets": sum(n for n in hashes.values() if n > 1),
        **duplicates, "priority_assets": priority,
    }


def archive_tree(root):
    scopes = {}
    for folder in sorted(root.iterdir()):
        if not folder.is_dir() or folder.is_symlink():
            continue
        counts = Counter()
        providers = Counter()
        for area in ("raw", "processed"):
            for path in (folder / area).rglob("*"):
                if path.is_symlink() or path.name.startswith(".") or not path.is_file() or path.suffix == ".part":
                    continue
                counts[f"{area}_files"] += 1
                counts[f"{area}_bytes"] += path.stat().st_size
                local = path.relative_to(folder / area)
                if area == "raw":
                    providers[local.parts[0] if len(local.parts) > 1 else "(root files)"] += 1
        if counts:
            scopes[folder.name] = {**counts, "raw_provider_directories": dict(sorted(providers.items()))}
    return {"scope": "logical file sizes under each immediate raw or processed directory", "catalog": scopes}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", required=True, type=Path)
    parser.add_argument("--assets-out", required=True, type=Path)
    parser.add_argument("--summary-out", required=True, type=Path)
    args = parser.parse_args()
    result = inventory(args.data_root, args.assets_out)
    result["local_archive"] = archive_tree(args.data_root)
    args.summary_out.parent.mkdir(parents=True, exist_ok=True)
    args.summary_out.write_text(json.dumps(result, indent=2) + "\n")
    print(f"Cataloged {result['selected_assets']} selected assets and {len(result['local_archive']['catalog'])} local dataset directories")


if __name__ == "__main__":
    main()
