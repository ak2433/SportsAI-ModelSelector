"""Fetch Artificial Analysis benchmark rows from the OpenRouter Data API.

Writes the full response to artificial-analysis.json. Pass a model permaslug
to also print that one row:

    python fetch.py
    python fetch.py openai/gpt-4o
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENDPOINT = "https://openrouter.ai/api/v1/benchmarks"
SOURCE = "artificial-analysis"


def load_api_key(env_path: Path) -> str:
    """Read OPENROUTER_API_KEY from the .env file next to this script."""
    if not env_path.is_file():
        sys.exit(f"Missing {env_path}. Set OPENROUTER_API_KEY there.")

    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        name, value = line.split("=", 1)
        if name.strip() not in {"OPENROUTER_API_KEY", "API_KEY"}:
            continue
        key = value.strip().strip('"').strip("'")
        if key:
            return key

    sys.exit(f"OPENROUTER_API_KEY is not set in {env_path}.")


def fetch_benchmarks(api_key: str) -> dict:
    """Download every Artificial Analysis row. The list has no per-model filter."""
    query = urllib.parse.urlencode({"source": SOURCE})
    request = urllib.request.Request(
        f"{ENDPOINT}?{query}",
        headers={"Authorization": f"Bearer {api_key}"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        sys.exit(f"OpenRouter returned {error.code}: {details}")
    except urllib.error.URLError as error:
        sys.exit(f"Request failed: {error.reason}")


def find_model(payload: dict, model_slug: str) -> dict | None:
    return next(
        (
            row
            for row in payload.get("data", [])
            if row.get("model_permaslug") == model_slug
        ),
        None,
    )


def main() -> None:
    root = Path(__file__).resolve().parent
    slug = sys.argv[1] if len(sys.argv) > 1 else None
    payload = fetch_benchmarks(load_api_key(root / ".env"))

    out_path = root / "artificial-analysis.json"
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    rows = payload.get("data", [])
    meta = payload.get("meta", {})
    print(f"Wrote {len(rows)} models to {out_path.name}")
    model_count = meta.get("model_count")
    if model_count is not None and model_count != len(rows):
        print(f"meta.model_count is {model_count}; response has {len(rows)} rows.")
    if meta.get("as_of"):
        print(f"as_of {meta['as_of']}")

    if slug is None:
        return

    match = find_model(payload, slug)
    if match is None:
        sys.exit(f"Model not found: {slug}")
    print(json.dumps(match, indent=2))


if __name__ == "__main__":
    main()
