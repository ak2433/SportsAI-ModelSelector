"""Pick an OpenRouter model for a prompt from its DistilBERT labels and benchmark scores.

Run benchmark-fetcher/fetch.py first so the score files exist.

    python route.py --text "Write a SQL query for each team's home record"
    python route.py --text "..." --category Coding --type Simple   # skip the classifiers
    python route.py --text "..." --send
"""

import argparse
import json
import sys
import time
from pathlib import Path

import routing_config as cfg

ROOT = Path(__file__).resolve().parent.parent
FETCH_DIR = ROOT / "benchmark-fetcher"
MODELS_PATH = FETCH_DIR / "models.json"
EVALS_PATH = FETCH_DIR / "openrouter-evals.json"
OUTPUTS = Path(__file__).with_name("outputs")
CATEGORY_CHECKPOINT = OUTPUTS / "distilbert-category"
TYPE_CHECKPOINT = OUTPUTS / "distilbert-type"
CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


def blended_price(pricing: dict | None) -> float | None:
    try:
        prompt, completion = float(pricing["prompt"]), float(pricing["completion"])
    except (TypeError, KeyError, ValueError):
        return None
    if prompt < 0 or completion < 0:
        return None
    return cfg.PROMPT_PRICE_WEIGHT * prompt + cfg.COMPLETION_PRICE_WEIGHT * completion


def load_scores() -> tuple[dict, dict]:
    """Return {model_id: {signal: raw score}} and {model_id: blended USD per token}."""
    if not MODELS_PATH.is_file():
        sys.exit(f"Missing {MODELS_PATH}. Run benchmark-fetcher/fetch.py first.")
    models = json.loads(MODELS_PATH.read_text(encoding="utf-8"))["data"]

    scores, prices, ids_by_permaslug = {}, {}, {}
    for model in models:
        model_id = model["id"]
        ids_by_permaslug.setdefault(model.get("canonical_slug") or model_id, []).append(model_id)
        row = scores.setdefault(model_id, {})
        benchmarks = model.get("benchmarks") or {}
        for name, value in (benchmarks.get("artificial_analysis") or {}).items():
            if isinstance(value, (int, float)):
                row[f"aa.{name}"] = value
        for item in benchmarks.get("design_arena") or []:
            if item.get("elo") is not None:
                row[f"da.{item['arena']}.{item['category']}"] = item["elo"]
        price = blended_price(model.get("pricing"))
        if price is not None:
            prices[model_id] = price

    if EVALS_PATH.is_file():
        for item in json.loads(EVALS_PATH.read_text(encoding="utf-8")).get("data", []):
            value = item.get("primary_score", item.get("accuracy"))
            if value is None or not item.get("benchmark_type"):
                continue
            signal = f"or.{item['benchmark_type']}"
            for model_id in ids_by_permaslug.get(item.get("model_permaslug"), []):
                scores[model_id][signal] = max(value, scores[model_id].get(signal, value))
    return scores, prices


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


def weighted_score(row: dict, weights: dict) -> tuple[float, list[str]] | None:
    used = [(signal, weight) for signal, weight in weights.items() if signal in row]
    if not used:
        return None
    total = sum(weight for _, weight in used)
    return sum(row[signal] * weight for signal, weight in used) / total, [signal for signal, _ in used]


def rank(weights: dict, normalized: dict, prices: dict) -> list[dict]:
    ranked = []
    for model_id in cfg.CANDIDATES:
        if model_id not in normalized or model_id not in prices:
            print(f"warning: {model_id} has no score or price in {MODELS_PATH.name}; skipped", file=sys.stderr)
            continue
        result = weighted_score(normalized[model_id], weights) or weighted_score(
            normalized[model_id], cfg.FALLBACK_SIGNALS
        )
        if result is None:
            continue
        score, used = result
        ranked.append({"model": model_id, "score": score, "price": prices[model_id], "signals": used})
    return sorted(ranked, key=lambda entry: entry["score"], reverse=True)


def choose(ranked: list[dict], complexity: str) -> dict:
    if not ranked:
        sys.exit("No candidate model has scores. Check CANDIDATES in routing_config.py.")
    if complexity != "Simple":
        return ranked[0]
    floor = cfg.SIMPLE_MARGIN * ranked[0]["score"]
    return min((entry for entry in ranked if entry["score"] >= floor), key=lambda entry: entry["price"])


def classify_prompt(text: str, category: str | None, complexity: str | None) -> tuple[str, float, str]:
    """Return category, category confidence, and Simple/Complex, running only the classifiers needed."""
    confidence = 1.0
    if category is None and not CATEGORY_CHECKPOINT.is_dir():
        sys.exit(f"Missing {CATEGORY_CHECKPOINT}. Run train_distilbert.py or pass --category.")
    if category is None or (complexity is None and TYPE_CHECKPOINT.is_dir()):
        from predict import classify, load_classifier

        if category is None:
            category, confidence = classify(text, *load_classifier(CATEGORY_CHECKPOINT))
        if complexity is None and TYPE_CHECKPOINT.is_dir():
            complexity, _ = classify(text, *load_classifier(TYPE_CHECKPOINT))
    return category, confidence, complexity or cfg.DEFAULT_TYPE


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
    parser.add_argument("--category", choices=sorted(cfg.CATEGORY_SIGNALS), help="skip the Category classifier")
    parser.add_argument("--type", dest="complexity", choices=["Simple", "Complex"], help="skip the Type classifier")
    parser.add_argument("--send", action="store_true", help="send the prompt to the chosen model")
    parser.add_argument("--max-tokens", type=int, default=1000)
    args = parser.parse_args()

    category, confidence, complexity = classify_prompt(args.text, args.category, args.complexity)
    weights = cfg.CATEGORY_SIGNALS.get(category, cfg.FALLBACK_SIGNALS)
    if confidence < cfg.MIN_CONFIDENCE:
        weights = cfg.FALLBACK_SIGNALS

    scores, prices = load_scores()
    ranked = rank(weights, normalize(scores), prices)
    pick = choose(ranked, complexity)

    print(f"category {category} ({confidence:.2f})  type {complexity}")
    print("weights  " + ", ".join(f"{signal}={weight}" for signal, weight in weights.items()))
    for entry in ranked:
        marker = "->" if entry is pick else "  "
        per_million = entry["price"] * 1e6
        print(f"{marker} {entry['score']:.3f}  ${per_million:7.3f}/M  {entry['model']:32}  {', '.join(entry['signals'])}")
    print(f"route to {pick['model']}")

    if args.send:
        send(args.text, pick["model"], args.max_tokens)


if __name__ == "__main__":
    main()
