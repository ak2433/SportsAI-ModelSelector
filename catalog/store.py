"""SQLite catalog for model cards.

Python code uses a nested JSON document (architecture, reasoning, modalities, ...).
SQLite cannot store nested objects, so this module flattens that document into one
row per model on write, and rebuilds the nested shape on read.

mmlu, gpqa, and swe_bench are reserved for a later skill vector and stay null.

Run this file directly to insert a sample Qwen card and print it back:
    python -m catalog.store
"""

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
  thinking_tokens INTEGER,
  depth_score INTEGER,
  -- modalities (prefixed so `text` is not a confusing column name)
  modality_text INTEGER,
  modality_image INTEGER,
  modality_audio INTEGER,
  modality_video INTEGER,
  modality_code INTEGER,
  modality_tools INTEGER,
  modality_width_score INTEGER,
  -- context
  max_tokens INTEGER,
  context_score INTEGER,
  -- agentic
  function_calling INTEGER,
  tool_use INTEGER,
  agent_score INTEGER,
  -- benchmarks (NULL means "we do not have this number yet")
  swe_bench REAL,
  gpqa REAL,
  mmlu REAL,
  -- derived_scores
  depth_capacity INTEGER,
  width_capacity INTEGER,
  overall_profile TEXT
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
    "thinking_tokens",
    "depth_score",
    "modality_text",
    "modality_image",
    "modality_audio",
    "modality_video",
    "modality_code",
    "modality_tools",
    "modality_width_score",
    "max_tokens",
    "context_score",
    "function_calling",
    "tool_use",
    "agent_score",
    "swe_bench",
    "gpqa",
    "mmlu",
    "depth_capacity",
    "width_capacity",
    "overall_profile",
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

    .get(key) or {} means a missing section becomes an empty dict so we can
    still look up fields without crashing; those fields then store as NULL.
    """
    architecture = doc.get("architecture") or {}
    reasoning = doc.get("reasoning") or {}
    modalities = doc.get("modalities") or {}
    context = doc.get("context") or {}
    agentic = doc.get("agentic") or {}
    benchmarks = doc.get("benchmarks") or {}
    derived = doc.get("derived_scores") or {}
    return {
        "model": doc["model"],
        "family": architecture.get("family"),
        "parameters_total": architecture.get("parameters_total"),
        "parameters_active": architecture.get("parameters_active"),
        "architecture_type": architecture.get("architecture_type"),
        "reasoning_mode": _bool_to_int(reasoning.get("reasoning_mode")),
        "thinking_tokens": _bool_to_int(reasoning.get("thinking_tokens")),
        "depth_score": reasoning.get("depth_score"),
        "modality_text": _bool_to_int(modalities.get("text")),
        "modality_image": _bool_to_int(modalities.get("image")),
        "modality_audio": _bool_to_int(modalities.get("audio")),
        "modality_video": _bool_to_int(modalities.get("video")),
        "modality_code": _bool_to_int(modalities.get("code")),
        "modality_tools": _bool_to_int(modalities.get("tools")),
        "modality_width_score": modalities.get("modality_width_score"),
        "max_tokens": context.get("max_tokens"),
        "context_score": context.get("context_score"),
        "function_calling": _bool_to_int(agentic.get("function_calling")),
        "tool_use": _bool_to_int(agentic.get("tool_use")),
        "agent_score": agentic.get("agent_score"),
        "swe_bench": benchmarks.get("swe_bench"),
        "gpqa": benchmarks.get("gpqa"),
        "mmlu": benchmarks.get("mmlu"),
        "depth_capacity": derived.get("depth_capacity"),
        "width_capacity": derived.get("width_capacity"),
        "overall_profile": derived.get("overall_profile"),
    }


def row_to_document(row: sqlite3.Row | dict) -> dict:
    """Rebuild the nested JSON document from a flat database row.

    This is the inverse of document_to_row, so callers never have to think
    about column names like modality_text.
    """
    data = dict(row)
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
            "thinking_tokens": _int_to_bool(data["thinking_tokens"]),
            "depth_score": data["depth_score"],
        },
        "modalities": {
            "text": _int_to_bool(data["modality_text"]),
            "image": _int_to_bool(data["modality_image"]),
            "audio": _int_to_bool(data["modality_audio"]),
            "video": _int_to_bool(data["modality_video"]),
            "code": _int_to_bool(data["modality_code"]),
            "tools": _int_to_bool(data["modality_tools"]),
            "modality_width_score": data["modality_width_score"],
        },
        "context": {
            "max_tokens": data["max_tokens"],
            "context_score": data["context_score"],
        },
        "agentic": {
            "function_calling": _int_to_bool(data["function_calling"]),
            "tool_use": _int_to_bool(data["tool_use"]),
            "agent_score": data["agent_score"],
        },
        "benchmarks": {
            "swe_bench": data["swe_bench"],
            "gpqa": data["gpqa"],
            "mmlu": data["mmlu"],
        },
        "derived_scores": {
            "depth_capacity": data["depth_capacity"],
            "width_capacity": data["width_capacity"],
            "overall_profile": data["overall_profile"],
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
    # Rows act like dicts (row["model"]) instead of tuples (row[0]).
    conn.row_factory = sqlite3.Row
    # SQLite ignores foreign keys unless this pragma is on (kept for later tables).
    conn.execute("PRAGMA foreign_keys = ON")
    # PRAGMA table_info lists current columns. An old catalog used `id` + a
    # separate scores table; drop those so this schema can be created cleanly.
    existing = {row[1] for row in conn.execute("PRAGMA table_info(models)")}
    if existing and "model" not in existing:
        conn.executescript("DROP TABLE IF EXISTS scores; DROP TABLE IF EXISTS models;")
    conn.executescript(SCHEMA)
    conn.commit()  # without commit, CREATE TABLE may not stick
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


if __name__ == "__main__":
    # This block runs only when you execute `python -m catalog.store`.
    # It is a smoke test: write the sample card, read it back, print JSON.
    import json

    example = {
        "model": "Qwen/Qwen3.8",
        "architecture": {
            "family": "Qwen",
            "parameters_total": "27B",
            "parameters_active": None,
            "architecture_type": "dense",
        },
        "reasoning": {
            "reasoning_mode": True,
            "thinking_tokens": True,
            "depth_score": 5,
        },
        "modalities": {
            "text": True,
            "image": True,
            "audio": False,
            "video": False,
            "code": True,
            "tools": True,
            "modality_width_score": 4,
        },
        "context": {
            "max_tokens": 128000,
            "context_score": 4,
        },
        "agentic": {
            "function_calling": True,
            "tool_use": True,
            "agent_score": 4,
        },
        "benchmarks": {
            "swe_bench": 0.65,
            "gpqa": None,
            "mmlu": None,
        },
        "derived_scores": {
            "depth_capacity": 5,
            "width_capacity": 4,
            "overall_profile": "deep_generalist",
        },
    }
    conn = init_db()
    upsert_model(conn, example)
    print(json.dumps(get_model(conn, "Qwen/Qwen3.8"), indent=2))
    conn.close()
