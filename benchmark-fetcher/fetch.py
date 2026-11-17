"""Fetch the scores the router ranks models by.

models.json comes from the public /models endpoint. Each entry carries the
chat id, pricing, and its Artificial Analysis and Design Arena scores.
openrouter-evals.json comes from /benchmarks?source=openrouter (GPQA,
tau-bench, web search) and needs OPENROUTER_API_KEY in .env or the
environment. Pass a model id or permaslug to also print what was found for it:

    python fetch.py
    python fetch.py anthropic/claude-opus-5.5
"""

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API_ROOT = "https://openrouter.ai/api/v1"
ROOT = Path(__file__).resolve().parent
MODELS_PATH = ROOT / "models.json"
EVALS_PATH = ROOT / "openrouter-evals.json"


def load_api_key(env_path: Path = ROOT / ".env") -> str | None:
    """Read OPENROUTER_API_KEY from the .env file next to this script, then the environment."""
    if env_path.is_file():
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            name, value = line.split("=", 1)
            if name.strip().removeprefix("export ") not in {"OPENROUTER_API_KEY", "API_KEY"}:
                continue
            key = value.strip().strip('"').strip("'")
            if key:
                return key
    return os.environ.get("OPENROUTER_API_KEY") or None


def get_json(path: str, params: dict | None = None, api_key: str | None = None) -> dict:
    url = f"{API_ROOT}{path}"
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        details = error.read().decode("utf-8", errors="replace")
        sys.exit(f"OpenRouter returned {error.code} for {path}: {details}")
    except urllib.error.URLError as error:
        sys.exit(f"Request to {path} failed: {error.reason}")


def write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    slug = sys.argv[1] if len(sys.argv) > 1 else None

    models = get_json("/models")
    write_json(MODELS_PATH, models)
    scored = sum(1 for m in models["data"] if m.get("benchmarks"))
    print(f"Wrote {len(models['data'])} models ({scored} with benchmark scores) to {MODELS_PATH.name}")

    evals = None
    api_key = load_api_key()
    if api_key is None:
        print(f"No OPENROUTER_API_KEY in {ROOT / '.env'} or the environment; skipped {EVALS_PATH.name}.")
    else:
        evals = get_json("/benchmarks", {"source": "openrouter"}, api_key)
        write_json(EVALS_PATH, evals)
        print(f"Wrote {len(evals.get('data', []))} OpenRouter eval rows to {EVALS_PATH.name}")
        if evals.get("meta", {}).get("as_of"):
            print(f"as_of {evals['meta']['as_of']}")

    if slug is None:
        return

    model = next((m for m in models["data"] if slug in (m["id"], m.get("canonical_slug"))), None)
    if model is None:
        sys.exit(f"Model not found: {slug}")
    print(json.dumps({key: model.get(key) for key in ("id", "canonical_slug", "pricing", "benchmarks")}, indent=2))
    permaslug = model.get("canonical_slug") or model["id"]
    for row in (evals or {}).get("data", []):
        if row.get("model_permaslug") == permaslug:
            print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
