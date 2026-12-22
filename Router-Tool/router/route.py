"""Pick an OpenRouter model for a prompt from its DistilBERT labels and benchmark scores.

Run benchmark-fetcher/fetch.py first so the score files exist.

    python route.py --text "Write a SQL query for each team's home record"
    python route.py --text "..." --category Coding --type Simple   # skip the classifier
    python route.py --text "..." --send
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

import routing_config as cfg

ROOT = Path(__file__).resolve().parent.parent
FETCH_DIR = ROOT / "benchmark-fetcher"
MODELS_PATH = FETCH_DIR / "models.json"
HF_METADATA_PATH = FETCH_DIR / "hugging-face.json"
CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


def blended_price(pricing: dict | None) -> float | None:
    try:
        prompt, completion = float(pricing["prompt"]), float(pricing["completion"])
    except (TypeError, KeyError, ValueError):
        return None
    if not all(math.isfinite(rate) and rate >= 0 for rate in (prompt, completion)):
        return None
    return cfg.PROMPT_PRICE_WEIGHT * prompt + cfg.COMPLETION_PRICE_WEIGHT * completion


def load_scores(path: Path = MODELS_PATH) -> tuple[dict, dict, dict]:
    """Return Artificial Analysis scores, per-token price, and Hub ID by OpenRouter ID."""
    if not path.is_file():
        sys.exit(f"Missing {path}. Run benchmark-fetcher/fetch.py first.")
    models = json.loads(path.read_text(encoding="utf-8"))["data"]

    scores, prices, hub_ids = {}, {}, {}
    for model in models:
        model_id = model["id"]
        aa = (model.get("benchmarks") or {}).get("artificial_analysis") or {}
        scores[model_id] = {
            f"aa.{index}": value
            for index in cfg.AA_INDEXES
            if type(value := aa.get(index)) in (int, float) and math.isfinite(value)
        }
        price = blended_price(model.get("pricing"))
        if price is not None:
            prices[model_id] = price
        if isinstance(hub_id := model.get("hugging_face_id"), str) and hub_id:
            hub_ids[model_id] = hub_id
    return scores, prices, hub_ids


def load_reasoning_models(hub_ids: dict, path: Path = HF_METADATA_PATH) -> set[str]:
    """Trust only a cached card matching the Hub ID in the selected OpenRouter snapshot."""
    if not path.is_file():
        return set()
    try:
        cards = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(cards, dict):
            raise ValueError("expected an object keyed by OpenRouter ID")
    except (OSError, ValueError) as error:
        print(f"warning: ignoring {path.name}: {error}", file=sys.stderr)
        return set()
    return {
        model_id for model_id, hub_id in hub_ids.items()
        if isinstance(card := cards.get(model_id), dict)
        and card.get("hugging_face_id") == hub_id
        and isinstance(reasoning := card.get("reasoning"), dict)
        and reasoning.get("reasoning_mode") is True
    }


def normalize(scores: dict) -> dict:
    """Min-max rescale every signal to 0-1 across all models that report it."""
    ranges = {}
    for row in scores.values():
        for signal, value in row.items():
            low, high = ranges.get(signal, (value, value))
            ranges[signal] = (min(low, value), max(high, value))
    return {
        model_id: {
            signal: (value - ranges[signal][0]) / (ranges[signal][1] - ranges[signal][0])
            if ranges[signal][1] > ranges[signal][0]
            else 1.0
            for signal, value in row.items()
        }
        for model_id, row in scores.items()
    }


def rank(category: str, normalized: dict, prices: dict, reasoning_models=()) -> tuple[list[dict], dict]:
    eligible = []
    for model_id in cfg.CANDIDATES:
        if model_id not in normalized or model_id not in prices:
            print(f"warning: {model_id} has no catalog entry or usable price; skipped", file=sys.stderr)
        else:
            eligible.append(model_id)

    weights = cfg.CATEGORY_SIGNALS.get(category, cfg.FALLBACK_SIGNALS)
    if weights != cfg.FALLBACK_SIGNALS:
        # One set of weights for the whole pool: scores from different signals are not comparable.
        complete = sum(weights.keys() <= normalized[m].keys() for m in eligible)
        rankable = sum(cfg.FALLBACK_SIGNALS.keys() <= normalized[m].keys() for m in eligible)
        if complete < cfg.MIN_SIGNAL_COVERAGE * rankable:
            print(f"warning: only {complete} of {rankable} candidates with an intelligence score have every "
                  f"{category} index; using intelligence only", file=sys.stderr)
            weights = cfg.FALLBACK_SIGNALS

    ranked = []
    for model_id in eligible:
        row = normalized[model_id]
        if not weights.keys() <= row.keys():
            print(f"warning: {model_id} is missing {', '.join(sorted(weights.keys() - row.keys()))}; skipped",
                  file=sys.stderr)
            continue
        base = sum(row[signal] * weight for signal, weight in weights.items()) / sum(weights.values())
        bonus = (
            cfg.REASONING_BONUS
            if category in cfg.REASONING_CATEGORIES and model_id in reasoning_models else 0.0
        )
        ranked.append({"model": model_id, "score": base + bonus, "price": prices[model_id], "bonus": bonus})
    return sorted(ranked, key=lambda entry: (-entry["score"], entry["price"], entry["model"])), weights


def choose(ranked: list[dict], complexity: str) -> dict:
    if not ranked:
        sys.exit("No candidate model has scores. Check CANDIDATES in routing_config.py.")
    if complexity == "Complex":
        return ranked[0]
    if complexity != "Simple":
        raise ValueError(f"Unknown prompt complexity: {complexity}")
    floor = cfg.SIMPLE_MARGIN * ranked[0]["score"]
    return min(
        (entry for entry in ranked
         if entry["score"] >= floor or math.isclose(entry["score"], floor, rel_tol=0, abs_tol=1e-12)),
        key=lambda entry: (entry["price"], -entry["score"], entry["model"]),
    )


def classify_prompt(
    text: str, category: str | None, complexity: str | None, checkpoint: Path = cfg.CHECKPOINT
) -> tuple[tuple[str, float], tuple[str, float]]:
    if category is not None:
        category = cfg.canonical_category(category)
    if category is not None and complexity is not None:
        return (category, 1.0), (complexity, 1.0)
    if not (checkpoint / "config.json").is_file():
        sys.exit(f"Missing {checkpoint}. Run train_distilbert.py or pass both --category and --type.")

    from predict import classify, load_classifier

    predicted_category, predicted_complexity = classify(text, *load_classifier(checkpoint))
    return (
        (category, 1.0) if category is not None else predicted_category,
        (complexity, 1.0) if complexity is not None else predicted_complexity,
    )


def send(text: str, model: str, max_tokens: int) -> None:
    import requests

    sys.path.insert(0, str(FETCH_DIR))
    from fetch import load_api_key

    api_key = load_api_key()
    if api_key is None:
        sys.exit(f"Missing OPENROUTER_API_KEY in {FETCH_DIR / '.env'} or the environment.")
    started = time.perf_counter()
    response = requests.post(
        CHAT_URL,
        headers={"Authorization": f"Bearer {api_key}"},
        json={"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": max_tokens},
        timeout=120,
    )
    data = response.json()
    if not response.ok:
        sys.exit(f"OpenRouter error (HTTP {response.status_code}): {json.dumps(data.get('error', data))}")
    usage = data.get("usage") or {}
    print(f"\nanswered by {data.get('model')} in {time.perf_counter() - started:.1f}s, cost {usage.get('cost')}")
    print(data["choices"][0]["message"].get("content") or "")


def main():
    parser = argparse.ArgumentParser(description="Route a prompt to an OpenRouter model.")
    parser.add_argument("--text", required=True)
    parser.add_argument("--category", type=cfg.canonical_category, choices=cfg.CATEGORIES,
                        help="override the category prediction")
    parser.add_argument("--type", dest="complexity", choices=cfg.COMPLEXITIES, help="override the complexity prediction")
    parser.add_argument("--checkpoint", type=Path, default=cfg.CHECKPOINT, help="local multi-head checkpoint")
    parser.add_argument("--models", type=Path, default=MODELS_PATH, help="OpenRouter models JSON snapshot")
    parser.add_argument("--send", action="store_true", help="send the prompt to the chosen model")
    parser.add_argument("--max-tokens", type=int, default=1000)
    args = parser.parse_args()

    try:
        (category, confidence), (complexity, type_confidence) = classify_prompt(
            args.text, args.category, args.complexity, args.checkpoint
        )
        scores, prices, hub_ids = load_scores(args.models)
    except (KeyError, OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    policy_category = category if confidence >= cfg.MIN_CONFIDENCE else "Other"
    reasoning = load_reasoning_models(hub_ids) if policy_category in cfg.REASONING_CATEGORIES else set()
    ranked, weights = rank(policy_category, normalize(scores), prices, reasoning)
    pick = choose(ranked, complexity)

    print(f"category {category} ({confidence:.2f})  type {complexity} ({type_confidence:.2f})")
    if policy_category != category:
        print("low category confidence; using Other")
    print("weights  " + ", ".join(f"{signal}={weight}" for signal, weight in weights.items()))
    for entry in ranked:
        marker = "->" if entry is pick else "  "
        per_million = entry["price"] * 1e6
        bonus = f"  (+{entry['bonus']:.2f} Hugging Face reasoning)" if entry["bonus"] else ""
        print(f"{marker} {entry['score']:.3f}  ${per_million:7.3f}/M  {entry['model']}{bonus}")
    print(f"route to {pick['model']}")

    if args.send:
        send(args.text, pick["model"], args.max_tokens)


if __name__ == "__main__":
    main()
