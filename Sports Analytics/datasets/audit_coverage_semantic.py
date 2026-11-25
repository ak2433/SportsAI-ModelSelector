#!/usr/bin/env python3

import csv
import json
import urllib.request
import urllib.error
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "datasets" / "sports_source_registry.json"
OUT_DIR = ROOT / "datasets" / "coverage"

OUT_DIR.mkdir(parents=True, exist_ok=True)


MACHINE_READY = {
    "existing_local",
    "public_api",
    "public_api_and_delayed_bulk",
    "public_api_limited",
    "public_bulk",
    "public_bulk_archive",
    "public_downloads",
    "public_package",
    "public_results_downloads",
    "public_results_plus_archive",
    "public_results_xml",
    "public_structured_results",
    "public_undocumented_api",
}

CREDENTIAL_REQUIRED = {
    "api_key_required",
    "api_token_required",
    "approval_required",
    "production_approval_required",
}

PUBLIC_RESULTS_ONLY = {
    "public_results_no_verified_bulk",
}

RESTRICTED = {
    "restricted_bulk",
}


KNOWN_EXISTING_LOCAL_DIRS = {
    "baseball": "retrosheet",
    "american_football": "nflverse",
    "cricket": "cricsheet",
    "soccer": "statsbomb",
}


def access_group(status):
    if status == "existing_local":
        return "already_local"

    if status in MACHINE_READY:
        return "machine_ready"

    if status in CREDENTIAL_REQUIRED:
        return "credential_or_approval_required"

    if status in PUBLIC_RESULTS_ONLY:
        return "public_results_only"

    if status in RESTRICTED:
        return "restricted"

    return "unknown"


def probe_url(url, timeout=12):
    if not url:
        return {
            "reachable": None,
            "http_status": None,
            "error": "",
        }

    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 Chrome/155 Safari/537.36"
            ),
            "Accept": "*/*",
        },
        method="GET",
    )

    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            response.read(1)

            return {
                "reachable": True,
                "http_status": getattr(response, "status", None),
                "error": "",
            }

    except urllib.error.HTTPError as exc:
        return {
            "reachable": False,
            "http_status": exc.code,
            "error": f"HTTP {exc.code}",
        }

    except Exception as exc:
        return {
            "reachable": False,
            "http_status": None,
            "error": str(exc),
        }


def dir_info(path):
    if not path.exists():
        return 0, 0

    files = [p for p in path.rglob("*") if p.is_file()]

    total_size = 0
    for p in files:
        try:
            total_size += p.stat().st_size
        except OSError:
            pass

    return len(files), total_size


def human_size(n):
    n = float(n)

    for unit in ["B", "KB", "MB", "GB", "TB", "PB"]:
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024

    return f"{n:.1f} EB"


data = json.loads(REGISTRY.read_text(encoding="utf-8"))
sports = data["sports"]

rows = []

print(f"Registry source entries parsed: {len(sports)}")
print()


for index, entry in enumerate(sports, start=1):

    sport = entry.get("sport", "")
    semantic_status = entry.get("access_status", "MISSING")
    group = access_group(semantic_status)

    source_url = entry.get("source_url", "")
    download_url = entry.get("download_url", "")

    source_probe = probe_url(source_url)

    if download_url and download_url != source_url:
        download_probe = probe_url(download_url)
    else:
        download_probe = {
            "reachable": None,
            "http_status": None,
            "error": "",
        }

    if semantic_status == "existing_local":
        dirname = KNOWN_EXISTING_LOCAL_DIRS.get(sport, sport)
    else:
        dirname = sport

    local_dir = ROOT / "datasets" / dirname

    raw_files, raw_size = dir_info(local_dir / "raw")
    processed_files, processed_size = dir_info(local_dir / "processed")

    rows.append({
        "index": index,
        "sport": sport,
        "competition": entry.get("competition", ""),
        "provider": entry.get("provider", ""),
        "access_status": semantic_status,
        "access_group": group,
        "authentication": entry.get("authentication", ""),
        "bulk_download": entry.get("bulk_download", ""),
        "source_url": source_url,
        "source_reachable": source_probe["reachable"],
        "source_http_status": source_probe["http_status"],
        "source_probe_error": source_probe["error"],
        "download_url": download_url,
        "download_reachable": download_probe["reachable"],
        "download_http_status": download_probe["http_status"],
        "download_probe_error": download_probe["error"],
        "local_dir": str(local_dir.relative_to(ROOT)),
        "raw_files": raw_files,
        "raw_size": human_size(raw_size),
        "processed_files": processed_files,
        "processed_size": human_size(processed_size),
        "verified_on": entry.get("verified_on", ""),
        "license": entry.get("license", ""),
        "access_notes": entry.get("access_notes", ""),
    })


semantic_counts = Counter(
    row["access_status"]
    for row in rows
)

group_counts = Counter(
    row["access_group"]
    for row in rows
)

already_local = group_counts["already_local"]
ready_new = group_counts["machine_ready"]
credentials = group_counts["credential_or_approval_required"]
results_only = group_counts["public_results_only"]
restricted = group_counts["restricted"]
unknown = group_counts["unknown"]


print("SEMANTIC COVERAGE SUMMARY")
print("=" * 72)
print(f"Already downloaded/local:                         {already_local:3d}")
print(f"Machine-readable, no new credential required:    {ready_new:3d}")
print(f"Machine-readable, key/token/approval required:   {credentials:3d}")
print(f"Public results only, no verified bulk/API:       {results_only:3d}")
print(f"Restricted bulk access:                          {restricted:3d}")
print(f"Unknown/unclassified:                            {unknown:3d}")
print("=" * 72)
print(f"Total:                                           {len(rows):3d}")
print()


print("REGISTRY ACCESS STATUS")
print("=" * 72)

for status, count in sorted(semantic_counts.items()):
    print(f"{count:3d}  {status}")

print()


csv_path = OUT_DIR / "coverage_semantic.csv"

fieldnames = list(rows[0].keys())

with csv_path.open(
    "w",
    newline="",
    encoding="utf-8",
) as f:

    writer = csv.DictWriter(
        f,
        fieldnames=fieldnames,
    )

    writer.writeheader()
    writer.writerows(rows)


json_path = OUT_DIR / "coverage_semantic.json"

json_path.write_text(
    json.dumps(
        {
            "summary": {
                "total": len(rows),
                "already_local": already_local,
                "machine_ready_without_new_credentials": ready_new,
                "credential_or_approval_required": credentials,
                "public_results_only": results_only,
                "restricted": restricted,
                "unknown": unknown,
            },
            "access_status_counts": dict(
                sorted(semantic_counts.items())
            ),
            "sources": rows,
        },
        indent=2,
        ensure_ascii=False,
    )
    + "\n",
    encoding="utf-8",
)


md_path = OUT_DIR / "coverage_semantic.md"

lines = []

lines.append("# Sports Data Coverage Audit")
lines.append("")
lines.append(
    "This report separates verified data-access type from HTTP reachability."
)
lines.append("")
lines.append(
    "A failed HTTP probe does not override the registry's verified "
    "`access_status`."
)
lines.append("")

lines.append("## Summary")
lines.append("")
lines.append("| Category | Count |")
lines.append("|---|---:|")
lines.append(f"| Already downloaded/local | {already_local} |")
lines.append(
    f"| Machine-readable, no new credential required | {ready_new} |"
)
lines.append(
    f"| Machine-readable, key/token/approval required | {credentials} |"
)
lines.append(
    f"| Public results only, no verified bulk/API | {results_only} |"
)
lines.append(f"| Restricted bulk access | {restricted} |")
lines.append(f"| Unknown/unclassified | {unknown} |")
lines.append(f"| **Total** | **{len(rows)}** |")
lines.append("")

for group in [
    "already_local",
    "machine_ready",
    "credential_or_approval_required",
    "public_results_only",
    "restricted",
    "unknown",
]:

    group_rows = [
        row for row in rows
        if row["access_group"] == group
    ]

    if not group_rows:
        continue

    lines.append(f"## {group}")
    lines.append("")
    lines.append(
        "| Sport | Provider | Access status | HTTP | Source |"
    )
    lines.append(
        "|---|---|---|---:|---|"
    )

    for row in group_rows:

        http = row["source_http_status"]

        if http is None:
            http = ""

        lines.append(
            f"| {row['sport']} "
            f"| {row['provider']} "
            f"| {row['access_status']} "
            f"| {http} "
            f"| {row['source_url']} |"
        )

    lines.append("")


md_path.write_text(
    "\n".join(lines) + "\n",
    encoding="utf-8",
)


print("Reports written:")
print(f"  {json_path.relative_to(ROOT)}")
print(f"  {csv_path.relative_to(ROOT)}")
print(f"  {md_path.relative_to(ROOT)}")
