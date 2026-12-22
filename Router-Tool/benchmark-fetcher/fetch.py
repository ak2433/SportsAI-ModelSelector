"""Refresh the public OpenRouter snapshot and cache Hugging Face model metadata.

    python fetch.py
    python fetch.py --metadata-only
    python fetch.py anthropic/claude-opus-5.5
"""

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from tempfile import NamedTemporaryFile

API_ROOT = "https://openrouter.ai/api/v1"
ROOT = Path(__file__).resolve().parent
MODELS_PATH = ROOT / "models.json"
HF_METADATA_PATH = ROOT / "hugging-face.json"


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
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
            temp = Path(handle.name)
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def refresh_metadata(models: list[dict], candidates, fetch_card, path: Path = HF_METADATA_PATH) -> dict:
    """Cache cards for exact Hub IDs. Retain the matching last known card on lookup failure."""
    try:
        previous = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        previous = {}
    if not isinstance(previous, dict):
        previous = {}
    cards = {}
    for model in models:
        model_id, hub_id = model["id"], model.get("hugging_face_id")
        if model_id not in candidates or not isinstance(hub_id, str) or not hub_id:
            continue
        try:
            cards[model_id] = {**fetch_card(hub_id), "hugging_face_id": hub_id}
        except Exception as error:
            print(f"warning: Hugging Face lookup failed for {hub_id} ({type(error).__name__})", file=sys.stderr)
            old = previous.get(model_id)
            if isinstance(old, dict) and old.get("hugging_face_id") == hub_id:
                cards[model_id] = old
    write_json(path, cards)
    return cards


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slug", nargs="?", help="print the snapshot entry for this model ID or canonical slug")
    parser.add_argument("--models", type=Path, default=MODELS_PATH, help="path to the OpenRouter models snapshot")
    metadata = parser.add_mutually_exclusive_group()
    metadata.add_argument("--metadata-only", action="store_true", help="use the saved model list; refresh only Hub cards")
    metadata.add_argument("--skip-hugging-face", action="store_true", help="refresh only the OpenRouter snapshot")
    args = parser.parse_args()

    if args.metadata_only:
        if not args.models.is_file():
            sys.exit(f"Missing OpenRouter snapshot: {args.models}")
        models = json.loads(args.models.read_text(encoding="utf-8"))
    else:
        models = get_json("/models")
        rows = models.get("data") or []
        index_rows = [(m.get("benchmarks") or {}).get("artificial_analysis") or {} for m in rows]
        scored = sum(row.get("intelligence_index") is not None for row in index_rows)
        if not scored:
            sys.exit("OpenRouter returned no intelligence indexes; the existing snapshot was not changed.")
        write_json(args.models, models)
        coding = sum(row.get("coding_agent_index") is not None for row in index_rows)
        print(f"Wrote {len(rows)} models ({scored} with intelligence, {coding} with coding) to {args.models}")

    cards = {}
    if not args.skip_hugging_face:
        sys.path.insert(0, str(ROOT.parent))
        from router.routing_config import CANDIDATES

        try:
            from catalog.fetch import fetch_model_document
        except ModuleNotFoundError as error:
            if error.name != "huggingface_hub":
                raise
            print("warning: install router/requirements.txt to refresh Hugging Face metadata", file=sys.stderr)
        else:
            cards = refresh_metadata(models["data"], CANDIDATES, fetch_model_document)
            print(f"Cached {len(cards)} Hugging Face cards in {HF_METADATA_PATH.name}")

    if args.slug is not None:
        model = next((m for m in models["data"] if args.slug in (m["id"], m.get("canonical_slug"))), None)
        if model is None:
            sys.exit(f"Model not found: {args.slug}")
        fields = ("id", "canonical_slug", "hugging_face_id", "pricing", "benchmarks")
        print(json.dumps({**{key: model.get(key) for key in fields}, "hugging_face": cards.get(model["id"])}, indent=2))


if __name__ == "__main__":
    main()
