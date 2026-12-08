"""SQLite catalog for model cards.

Stores the Hub fetch card as nested JSON rebuilt on read: architecture
(parameters_total, parameters_active, type), reasoning flags/keywords,
modalities, context.max_tokens, agentic flags, and optional benchmarks.

Does not store width ratings or depth/width capacity scores.
"""

import json
import sqlite3
from pathlib import Path

# Relative to the repo root (see _resolve_path). The .db file is gitignored.
DEFAULT_DB_PATH = "data/models.db"

# CREATE TABLE IF NOT EXISTS is safe to run every startup: it creates the table
# only when it is missing. SQLite types used here:
#   TEXT     strings (and human-readable sizes like "27B")
#   INTEGER  whole numbers, and 0/1 for booleans (SQLite has no BOOL type)
#   REAL     floating-point benchmark scores
# PRIMARY KEY on `model` means each Hugging Face id (e.g. Qwen/Qwen3.8) is unique.
SCHEMA = """
CREATE TABLE IF NOT EXISTS models (
  model TEXT PRIMARY KEY,
  -- architecture
  family TEXT,
  parameters_total TEXT,
  parameters_active TEXT,
  architecture_type TEXT,
  -- reasoning
  reasoning_mode INTEGER,
  reasoning_keywords TEXT,
  -- modalities (prefixed so `text` is not a confusing column name)
  modality_text INTEGER,
  modality_image INTEGER,
  modality_audio INTEGER,
  modality_video INTEGER,
  modality_code INTEGER,
  modality_tools INTEGER,
  -- context
  max_tokens INTEGER,
  -- agentic
  function_calling INTEGER,
  tool_use INTEGER,
  -- benchmarks (NULL means "we do not have this number yet")
  swe_bench REAL,
  gpqa REAL,
  mmlu REAL
);
"""

# Column order used when building INSERT/UPDATE. Must match SCHEMA.
_COLUMNS = (
    "model",
    "family",
    "parameters_total",
    "parameters_active",
    "architecture_type",
    "reasoning_mode",
    "reasoning_keywords",
    "modality_text",
    "modality_image",
    "modality_audio",
    "modality_video",
    "modality_code",
    "modality_tools",
    "max_tokens",
    "function_calling",
    "tool_use",
    "swe_bench",
    "gpqa",
    "mmlu",
)

# Older catalogs stored prior scores, or lacked reasoning_keywords; rebuild those.
_LEGACY_SCORE_COLUMNS = frozenset(
    {
        "depth_score",
        "modality_width_score",
        "context_score",
        "agent_score",
        "depth_capacity",
        "width_capacity",
        "overall_profile",
        "thinking_tokens",
    }
)


def _resolve_path(path: str | Path) -> Path:
    """Turn a relative path into an absolute path under the repo root.

    __file__ is this module (catalog/store.py). .parent is catalog/,
    .parent.parent is the repo root. That way `data/models.db` is always
    the same file even if you run the script from another working directory.
    """
    p = Path(path)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent.parent / p
    return p


def _bool_to_int(value: bool | None) -> int | None:
    """JSON true/false -> SQLite 1/0. None stays None (SQL NULL)."""
    if value is None:
        return None
    return 1 if value else 0


def _int_to_bool(value: int | None) -> bool | None:
    """SQLite 1/0 -> JSON true/false. None stays None (JSON null)."""
    if value is None:
        return None
    return bool(value)


def document_to_row(doc: dict) -> dict:
    """Flatten the nested JSON document into a one-level dict of SQL columns.

    Keeps Hub metadata (params, context, modalities, …). Score fields such as
    depth_score / modality_width_score / *_capacity are ignored if present.
    """
    architecture = doc.get("architecture") or {}
    reasoning = doc.get("reasoning") or {}
    modalities = doc.get("modalities") or {}
    context = doc.get("context") or {}
    agentic = doc.get("agentic") or {}
    benchmarks = doc.get("benchmarks") or {}
    keywords = reasoning.get("reasoning_keywords")
    return {
        "model": doc["model"],
        "family": architecture.get("family"),
        "parameters_total": architecture.get("parameters_total"),
        "parameters_active": architecture.get("parameters_active"),
        "architecture_type": architecture.get("architecture_type"),
        "reasoning_mode": _bool_to_int(reasoning.get("reasoning_mode")),
        "reasoning_keywords": (
            json.dumps(keywords) if keywords is not None else None
        ),
        "modality_text": _bool_to_int(modalities.get("text")),
        "modality_image": _bool_to_int(modalities.get("image")),
        "modality_audio": _bool_to_int(modalities.get("audio")),
        "modality_video": _bool_to_int(modalities.get("video")),
        "modality_code": _bool_to_int(modalities.get("code")),
        "modality_tools": _bool_to_int(modalities.get("tools")),
        "max_tokens": context.get("max_tokens"),
        "function_calling": _bool_to_int(agentic.get("function_calling")),
        "tool_use": _bool_to_int(agentic.get("tool_use")),
        "swe_bench": benchmarks.get("swe_bench"),
        "gpqa": benchmarks.get("gpqa"),
        "mmlu": benchmarks.get("mmlu"),
    }


def row_to_document(row: sqlite3.Row | dict) -> dict:
    """Rebuild the nested JSON document from a flat database row.

    Same shape as catalog/fetch.py cards: params, context, modalities, etc.
    No width rating or depth/width scores.
    """
    data = dict(row)
    keywords_raw = data.get("reasoning_keywords")
    if keywords_raw:
        try:
            keywords = json.loads(keywords_raw)
        except (TypeError, json.JSONDecodeError):
            keywords = []
    else:
        keywords = []
    return {
        "model": data["model"],
        "architecture": {
            "family": data["family"],
            "parameters_total": data["parameters_total"],
            "parameters_active": data["parameters_active"],
            "architecture_type": data["architecture_type"],
        },
        "reasoning": {
            "reasoning_mode": _int_to_bool(data["reasoning_mode"]),
            "reasoning_keywords": keywords,
        },
        "modalities": {
            "text": _int_to_bool(data["modality_text"]),
            "image": _int_to_bool(data["modality_image"]),
            "audio": _int_to_bool(data["modality_audio"]),
            "video": _int_to_bool(data["modality_video"]),
            "code": _int_to_bool(data["modality_code"]),
            "tools": _int_to_bool(data["modality_tools"]),
        },
        "context": {
            "max_tokens": data["max_tokens"],
        },
        "agentic": {
            "function_calling": _int_to_bool(data["function_calling"]),
            "tool_use": _int_to_bool(data["tool_use"]),
        },
        "benchmarks": {
            "swe_bench": data["swe_bench"],
            "gpqa": data["gpqa"],
            "mmlu": data["mmlu"],
        },
    }


def init_db(path: str | Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Create the database file and tables, then return an open connection.

    A connection is a session: every execute() / commit() goes through it.
    sqlite3.connect creates the file if it does not exist yet.
    """
    db_path = _resolve_path(path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    try:
        # Rows act like dicts (row["model"]) instead of tuples (row[0]).
        conn.row_factory = sqlite3.Row
        # SQLite ignores foreign keys unless this pragma is on (kept for later tables).
        conn.execute("PRAGMA foreign_keys = ON")
        # Rebuild if the catalog still has legacy columns or an older primary key.
        existing = {row[1] for row in conn.execute("PRAGMA table_info(models)")}
        needs_rebuild = existing and (
            "model" not in existing
            or existing & _LEGACY_SCORE_COLUMNS
            or "reasoning_keywords" not in existing
        )
        if needs_rebuild:
            conn.executescript("DROP TABLE IF EXISTS scores; DROP TABLE IF EXISTS models;")
        conn.executescript(SCHEMA)
        conn.commit()
    except sqlite3.Error:
        conn.close()
        raise
    return conn


def upsert_model(conn: sqlite3.Connection, doc: dict) -> None:
    """Insert the document, or update it if that model id already exists.

    `?` placeholders take values from the `values` list. Never put Python
    strings directly into SQL (quoting bugs and SQL injection).

    ON CONFLICT(model) DO UPDATE is the upsert: if `model` is already the
    primary key, overwrite the other columns. `excluded.family` means "the
    family value from this INSERT", not the old row.
    """
    row = document_to_row(doc)
    values = [row.get(col) for col in _COLUMNS]
    placeholders = ", ".join("?" for _ in _COLUMNS)
    col_names = ", ".join(_COLUMNS)
    updates = ", ".join(f"{col}=excluded.{col}" for col in _COLUMNS if col != "model")
    conn.execute(
        f"INSERT INTO models ({col_names}) VALUES ({placeholders}) "
        f"ON CONFLICT(model) DO UPDATE SET {updates}",
        values,
    )
    conn.commit()  # writes are not saved to disk until commit


def get_model(conn: sqlite3.Connection, model: str) -> dict | None:
    """Load one model by Hugging Face id, or None if it is not in the table.

    fetchone() returns a single row. The `?` is bound to `model` as a tuple
    (the trailing comma makes a one-element tuple).
    """
    cur = conn.execute("SELECT * FROM models WHERE model = ?", (model,))
    row = cur.fetchone()
    return row_to_document(row) if row else None


def list_models(conn: sqlite3.Connection) -> list[dict]:
    """Load every model in the catalog as nested documents."""
    cur = conn.execute("SELECT * FROM models ORDER BY model")
    return [row_to_document(row) for row in cur.fetchall()]
