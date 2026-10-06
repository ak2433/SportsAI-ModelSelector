from __future__ import annotations

import csv
import gzip
import json
import re
import sqlite3
import sys
import zipfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from benchmarks.common import BENCHMARKS_DIR, DB_PATH, EXTERNAL_DATA_DIR, RUNTIME_DATA_DIR, safe_relative  # noqa: E402

try:
    from mcp.server import MCPServer
except ImportError as exc:  # pragma: no cover
    raise SystemExit(
        "Missing MCP dependency. Install with: pip install -r benchmarks/requirements-benchmarks.txt"
    ) from exc

mcp = MCPServer("SportsAI Benchmark Data")


def connect() -> sqlite3.Connection:
    if not DB_PATH.exists():
        raise RuntimeError(f"Benchmark DB not found. Run: python -m benchmarks.cli build-db")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _rows(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def _registered_file(case_id: str, relative_path: str) -> tuple[Path, dict[str, Any]]:
    rows = _rows(
        "SELECT relative_path, size_bytes, sha256, kind FROM files WHERE case_id=? AND relative_path=?",
        (case_id, relative_path),
    )
    if not rows:
        raise ValueError(f"File is not registered for {case_id}: {relative_path}")
    path = BENCHMARKS_DIR / relative_path
    safe_relative(BENCHMARKS_DIR, path)
    if not path.is_file():
        raise FileNotFoundError(path)
    return path, rows[0]


def _open_csv(path: Path):
    if path.name.casefold().endswith(".gz"):
        return gzip.open(path, "rt", encoding="utf-8-sig", newline="")
    return path.open("r", encoding="utf-8-sig", newline="")


def _sportu_media_keys(sample_id: str) -> list[str]:
    raw = sample_id.strip()
    keys = [raw]
    # IDs such as soccer_84_0 / Basketball_85_1 often point to a base clip.
    base = re.sub(r"_[0-9]+$", "", raw)
    if base != raw:
        keys.append(base)
    return [re.sub(r"[^a-z0-9]", "", x.casefold()) for x in keys]


@mcp.tool()
def list_cases() -> list[dict[str, Any]]:
    """List all benchmark cases without evaluator-only answers."""
    return _rows("SELECT case_id, title, task_type, problem FROM cases ORDER BY case_id")


@mcp.tool()
def get_case(case_id: str) -> dict[str, Any]:
    """Return the model-visible definition for one benchmark case."""
    rows = _rows("SELECT case_json FROM cases WHERE case_id=?", (case_id,))
    if not rows:
        raise ValueError(f"Unknown case_id: {case_id}")
    case = json.loads(rows[0]["case_json"])
    forbidden = {
        k for k in case
        if k in {"reference_answer", "reference_details", "actual_order", "actual_win_probability"}
        or k.casefold().startswith(("optimized_", "recommended_"))
    }
    if forbidden:
        raise RuntimeError(f"Reference leakage detected in {case_id}: {sorted(forbidden)}")
    return case


@mcp.tool()
def list_case_files(case_id: str) -> list[dict[str, Any]]:
    """List model-visible committed data/source files registered for a case."""
    return _rows(
        "SELECT relative_path, size_bytes, sha256, kind FROM files WHERE case_id=? ORDER BY relative_path",
        (case_id,),
    )


@mcp.tool()
def read_case_text_file(case_id: str, relative_path: str, start_line: int = 1, max_lines: int = 200) -> dict[str, Any]:
    """Read a bounded range from a registered text/JSON/JSONL file."""
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] not in {"text", "json", "jsonl"}:
        raise ValueError(f"Not a text-readable registered file: {relative_path}")
    start_line = max(1, int(start_line))
    max_lines = max(1, min(int(max_lines), 500))
    out: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as f:
        for n, line in enumerate(f, 1):
            if n < start_line:
                continue
            if len(out) >= max_lines:
                break
            out.append(line.rstrip("\n"))
    return {"relative_path": relative_path, "start_line": start_line, "lines": out}


@mcp.tool()
def list_tabular_files(case_id: str) -> list[dict[str, Any]]:
    """List registered CSV/CSV.GZ files. indexed_rows may be zero for large files."""
    return _rows(
        """
        SELECT f.relative_path, f.size_bytes, f.kind, COUNT(t.row_number) AS indexed_rows
        FROM files f LEFT JOIN tabular_rows t
          ON f.case_id=t.case_id AND f.relative_path=t.relative_path
        WHERE f.case_id=? AND f.kind='csv'
        GROUP BY f.relative_path, f.size_bytes, f.kind
        ORDER BY f.relative_path
        """,
        (case_id,),
    )


@mcp.tool()
def get_rows(case_id: str, relative_path: str, offset: int = 0, limit: int = 50) -> list[dict[str, Any]]:
    """Read rows from a registered CSV/CSV.GZ. Uses DB index when present, streaming fallback otherwise."""
    if offset < 0:
        raise ValueError("offset must be >= 0")
    limit = max(1, min(int(limit), 200))
    indexed = _rows(
        """
        SELECT row_number, row_json FROM tabular_rows
        WHERE case_id=? AND relative_path=?
        ORDER BY row_number LIMIT ? OFFSET ?
        """,
        (case_id, relative_path, limit, offset),
    )
    if indexed:
        return [{"row_number": r["row_number"], **json.loads(r["row_json"])} for r in indexed]

    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "csv":
        raise ValueError(f"Not a CSV/CSV.GZ: {relative_path}")
    out = []
    with _open_csv(path) as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            if i <= offset:
                continue
            out.append({"row_number": i, **dict(row)})
            if len(out) >= limit:
                break
    return out


@mcp.tool()
def search_rows(case_id: str, relative_path: str, contains: str, limit: int = 50) -> list[dict[str, Any]]:
    """Case-insensitive substring search over a registered CSV/CSV.GZ file."""
    if not contains:
        raise ValueError("contains must not be empty")
    limit = max(1, min(int(limit), 200))
    needle = contains.casefold()

    indexed_count = _rows(
        "SELECT COUNT(*) AS n FROM tabular_rows WHERE case_id=? AND relative_path=?",
        (case_id, relative_path),
    )[0]["n"]
    if indexed_count:
        pattern = f"%{needle}%"
        rows = _rows(
            """
            SELECT row_number, row_json FROM tabular_rows
            WHERE case_id=? AND relative_path=? AND lower(row_json) LIKE ?
            ORDER BY row_number LIMIT ?
            """,
            (case_id, relative_path, pattern, limit),
        )
        return [{"row_number": r["row_number"], **json.loads(r["row_json"])} for r in rows]

    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "csv":
        raise ValueError(f"Not a CSV/CSV.GZ: {relative_path}")
    out = []
    with _open_csv(path) as f:
        for i, row in enumerate(csv.DictReader(f), 1):
            obj = dict(row)
            if needle in json.dumps(obj, ensure_ascii=False).casefold():
                out.append({"row_number": i, **obj})
                if len(out) >= limit:
                    break
    return out


@mcp.tool()
def list_excel_sheets(case_id: str, relative_path: str) -> list[str]:
    """List worksheets in a registered .xlsx file."""
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "xlsx":
        raise ValueError(f"Not an XLSX file: {relative_path}")
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("XLSX support requires openpyxl") from exc
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


@mcp.tool()
def get_excel_rows(case_id: str, relative_path: str, sheet: str, offset: int = 0, limit: int = 50) -> list[dict[str, Any]]:
    """Read rows from a registered XLSX worksheet using the first row as headers."""
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "xlsx":
        raise ValueError(f"Not an XLSX file: {relative_path}")
    if offset < 0:
        raise ValueError("offset must be >= 0")
    limit = max(1, min(int(limit), 200))
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError("XLSX support requires openpyxl") from exc
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet not in wb.sheetnames:
            raise ValueError(f"Unknown worksheet {sheet!r}; choices: {wb.sheetnames}")
        ws = wb[sheet]
        rows = ws.iter_rows(values_only=True)
        try:
            header_values = next(rows)
        except StopIteration:
            return []
        headers = [str(v) if v not in (None, "") else f"column_{i+1}" for i, v in enumerate(header_values)]
        out = []
        for i, values in enumerate(rows, 1):
            if i <= offset:
                continue
            out.append({"row_number": i, **{headers[j]: values[j] if j < len(values) else None for j in range(len(headers))}})
            if len(out) >= limit:
                break
        return out
    finally:
        wb.close()


@mcp.tool()
def list_archive_entries(case_id: str, relative_path: str, contains: str = "", limit: int = 200) -> list[dict[str, Any]]:
    """List entries in a registered ZIP archive, optionally filtering by substring."""
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "zip":
        raise ValueError(f"Not a ZIP archive: {relative_path}")
    limit = max(1, min(int(limit), 1000))
    needle = contains.casefold()
    out = []
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            if needle and needle not in info.filename.casefold():
                continue
            out.append({"name": info.filename, "size_bytes": info.file_size, "compressed_bytes": info.compress_size})
            if len(out) >= limit:
                break
    return out


@mcp.tool()
def read_archive_text(case_id: str, relative_path: str, entry: str, max_chars: int = 100_000) -> dict[str, Any]:
    """Read one UTF-8-ish text/JSON entry from a registered ZIP archive, bounded by max_chars."""
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "zip":
        raise ValueError(f"Not a ZIP archive: {relative_path}")
    max_chars = max(1, min(int(max_chars), 500_000))
    with zipfile.ZipFile(path) as zf:
        names = {i.filename: i for i in zf.infolist() if not i.is_dir()}
        if entry not in names:
            raise ValueError(f"Archive entry not found: {entry}")
        info = names[entry]
        if info.file_size > 25 * 1024 * 1024:
            raise ValueError("Archive entry is too large for direct text reading")
        raw = zf.read(info)
    if b"\x00" in raw[:4096]:
        raise ValueError("Archive entry appears binary; use the appropriate structured-data tool instead")
    text = raw.decode("utf-8", errors="replace")
    return {"entry": entry, "truncated": len(text) > max_chars, "text": text[:max_chars]}


@mcp.tool()
def search_archive_text(case_id: str, relative_path: str, contains: str, limit: int = 50) -> list[dict[str, Any]]:
    """Search text-like entries in a registered ZIP archive for a substring."""
    if not contains:
        raise ValueError("contains must not be empty")
    path, meta = _registered_file(case_id, relative_path)
    if meta["kind"] != "zip":
        raise ValueError(f"Not a ZIP archive: {relative_path}")
    limit = max(1, min(int(limit), 200))
    needle = contains.casefold()
    out = []
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            if info.is_dir() or info.file_size > 10 * 1024 * 1024:
                continue
            raw = zf.read(info)
            if b"\x00" in raw[:4096]:
                continue
            text = raw.decode("utf-8", errors="replace")
            pos = text.casefold().find(needle)
            if pos >= 0:
                start = max(0, pos - 300)
                end = min(len(text), pos + len(contains) + 700)
                out.append({"entry": info.filename, "snippet": text[start:end]})
                if len(out) >= limit:
                    break
    return out


@mcp.tool()
def query_case_sqlite(case_id: str, sql: str, params: list[Any] | None = None, limit: int = 200) -> dict[str, Any]:
    """Run a read-only SELECT/WITH query against a prepared case SQLite database (currently case 03)."""
    if case_id != "case_03_starting_xi":
        raise ValueError("Read-only SQLite querying is currently prepared for case_03_starting_xi")
    query = sql.strip()
    if not query:
        raise ValueError("sql must not be empty")
    if ";" in query.rstrip(";"):
        raise ValueError("Only one SQL statement is allowed")
    if not re.match(r"^(select|with)\b", query, re.IGNORECASE):
        raise ValueError("Only SELECT/WITH queries are allowed")
    banned = re.compile(r"\b(attach|detach|pragma|insert|update|delete|replace|drop|alter|create|vacuum|reindex)\b", re.I)
    if banned.search(query):
        raise ValueError("Query contains a forbidden SQLite operation")

    db = RUNTIME_DATA_DIR / "case_03_starting_xi" / "database.sqlite"
    if not db.exists():
        raise RuntimeError("Case 03 runtime database not prepared. Run: python -m benchmarks.cli prepare")
    limit = max(1, min(int(limit), 1000))
    uri = f"file:{db.resolve()}?mode=ro&immutable=1"
    conn = sqlite3.connect(uri, uri=True)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.execute(query.rstrip(";"), tuple(params or []))
        columns = [d[0] for d in cur.description] if cur.description else []
        rows = [dict(row) for row in cur.fetchmany(limit)]
        return {"columns": columns, "rows": rows, "row_limit": limit}
    finally:
        conn.close()


@mcp.tool()
def get_benchmark_sample(case_id: str, sample_id: str) -> dict[str, Any]:
    """Return one model-safe query sample for dataset-backed cases 6 or 7."""
    rows = _rows(
        "SELECT sample_json FROM benchmark_samples WHERE case_id=? AND sample_id=?",
        (case_id, sample_id),
    )
    if not rows:
        raise ValueError(f"Unknown sample: {case_id}/{sample_id}")
    sample = json.loads(rows[0]["sample_json"])
    forbidden = {"answer", "answers", "reference_answer", "gold_evidence_ids", "gold_evidences", "explanation"}
    leak = forbidden.intersection({str(k).casefold() for k in sample})
    if leak:
        raise RuntimeError(f"Reference leakage detected: {sorted(leak)}")
    return sample


@mcp.tool()
def list_benchmark_samples(case_id: str, offset: int = 0, limit: int = 50) -> list[dict[str, Any]]:
    """Page through model-safe query samples for dataset-backed cases."""
    if offset < 0:
        raise ValueError("offset must be >= 0")
    limit = max(1, min(int(limit), 200))
    rows = _rows(
        "SELECT sample_json FROM benchmark_samples WHERE case_id=? ORDER BY sample_id LIMIT ? OFFSET ?",
        (case_id, limit, offset),
    )
    return [json.loads(r["sample_json"]) for r in rows]


@mcp.tool()
def get_sportreason_oracle_evidence(sample_id: str) -> dict[str, Any]:
    """Return model-safe gold evidence content for SPORTREASON reasoning-only/oracle mode; never returns answers."""
    rows = _rows(
        "SELECT evidence_json FROM oracle_evidence WHERE case_id='case_06_sportreason' AND sample_id=?",
        (sample_id,),
    )
    if not rows:
        raise ValueError(f"Unknown SPORTREASON sample: {sample_id}")
    return json.loads(rows[0]["evidence_json"])


@mcp.tool()
def get_sportreason_status() -> dict[str, Any]:
    """Report which SPORTREASON modes are locally ready without exposing labels."""
    path = RUNTIME_DATA_DIR / "case_06_sportreason" / "manifest.json"
    if not path.exists():
        return {"ready": False, "reason": "Run python -m benchmarks.cli prepare"}
    return json.loads(path.read_text(encoding="utf-8"))


@mcp.tool()
def get_sportu_media_path(sample_id: str) -> dict[str, Any]:
    """Resolve a SPORTU question ID (or raw media ID) to a local video path without exposing answers."""
    root = EXTERNAL_DATA_DIR / "sportu" / "videos"
    if not root.exists():
        return {"found": False, "reason": "SPORTU videos are not downloaded locally"}

    media_id = sample_id
    rows = _rows(
        "SELECT sample_json FROM benchmark_samples WHERE case_id='case_07_sportu' AND sample_id=?",
        (sample_id,),
    )
    if rows:
        sample = json.loads(rows[0]["sample_json"])
        media_id = str(sample.get("media_id") or sample_id)

    keys = _sportu_media_keys(media_id)
    exts = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
    exact: list[Path] = []
    prefix: list[Path] = []
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.casefold() not in exts:
            continue
        stem = re.sub(r"[^a-z0-9]", "", path.stem.casefold())
        if stem in keys:
            exact.append(path)
        elif any(stem.startswith(k) or k.startswith(stem) for k in keys):
            prefix.append(path)
    candidates = exact or prefix
    if not candidates:
        return {"found": False, "sample_id": sample_id, "media_id": media_id}
    candidates.sort(key=lambda p: (len(p.name), str(p)))
    return {
        "found": True,
        "sample_id": sample_id,
        "media_id": media_id,
        "path": str(candidates[0].resolve()),
        "match_quality": "exact" if exact else "prefix",
        "candidate_count": len(candidates),
    }


if __name__ == "__main__":
    mcp.run()
