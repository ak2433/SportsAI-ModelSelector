#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, os, time, uuid
from datetime import datetime, timezone
from pathlib import Path
import requests

API_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "openrouter/free"
DEFAULT_RESULTS = Path("experiments/results/openrouter_runs.jsonl")

def now_iso():
    return datetime.now(timezone.utc).isoformat()

def get_api_key():
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        raise SystemExit(
            'Missing OPENROUTER_API_KEY.\n'
            'Run: export OPENROUTER_API_KEY="sk-or-v1-..."\n'
            'Do not put the key in this file or commit it.'
        )
    return key

def extract_text(data):
    choices = data.get("choices") or []
    if not choices:
        return ""
    content = (choices[0].get("message") or {}).get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(x.get("text")) for x in content if isinstance(x, dict) and x.get("text"))
    return "" if content is None else str(content)

def run_openrouter(prompt, model, temperature, max_tokens, timeout):
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are being evaluated in a sports analytics model-routing benchmark. Answer directly and do not invent unavailable data."},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Authorization": f"Bearer {get_api_key()}",
        "Content-Type": "application/json",
    }

    started = time.perf_counter()
    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise SystemExit(f"OpenRouter request failed: {exc}") from exc
    latency = time.perf_counter() - started

    try:
        data = response.json()
    except ValueError:
        raise SystemExit(f"Non-JSON response (HTTP {response.status_code}):\n{response.text[:1000]}")

    if not response.ok:
        raise SystemExit(f"OpenRouter error (HTTP {response.status_code}):\n{json.dumps(data.get('error', data), indent=2)}")

    usage = data.get("usage") or {}
    return {
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": now_iso(),
        "requested_model": model,
        "selected_model": data.get("model"),
        "prompt": prompt,
        "answer": extract_text(data),
        "latency_seconds": round(latency, 4),
        "usage": {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
            "total_tokens": usage.get("total_tokens"),
            "cost": usage.get("cost"),
        },
        "openrouter_request_id": data.get("id"),
    }

def save_result(result, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", default="A basketball player scored 18, 22, 25, 15, and 20 points in five games. What is the mean points per game?")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--max-tokens", type=int, default=500)
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--output", type=Path, default=DEFAULT_RESULTS)
    args = parser.parse_args()

    result = run_openrouter(args.prompt, args.model, args.temperature, args.max_tokens, args.timeout)
    save_result(result, args.output)

    print("\nOPENROUTER TEST RESULT")
    print("=" * 60)
    print("Requested route :", result["requested_model"])
    print("Selected model  :", result["selected_model"])
    print("Latency         :", result["latency_seconds"], "seconds")
    print("Prompt tokens   :", result["usage"]["prompt_tokens"])
    print("Output tokens   :", result["usage"]["completion_tokens"])
    print("Total tokens    :", result["usage"]["total_tokens"])
    if result["usage"]["cost"] is not None:
        print("Reported cost   :", result["usage"]["cost"])
    print("\nAnswer:\n", result["answer"])
    print("\nSaved run to:", args.output)

if __name__ == "__main__":
    main()
