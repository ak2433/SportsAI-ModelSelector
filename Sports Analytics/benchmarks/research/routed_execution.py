"""Checkpoint, execute and score the fixed router subset with explicit backend identity."""

import argparse
from collections import Counter
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import os
from statistics import median
from time import perf_counter
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener

from benchmarks.common import read_json, write_json

from .benchmark import digest, write_benchmark
from .router_bridge import DEFAULT_ROUTER, scoped_benchmark, select, selection_records
from .runner import BASE_URL, PROMPT_VERSION, SETTINGS, SYSTEM, api, checkpoint, prompt, run_lock
from .scoring import METRICS, evaluate, validate_references

VERSION = "sportsai-routed-execution-v1"
OPENROUTER = "https://openrouter.ai/api/v1"
BACKENDS = ("openrouter-free", "ollama-control", "fixture")


def hosted_call(client, route, key=None, payload=None, timeout=15):
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    data = json.dumps(payload).encode() if payload is not None else None
    with client.open(Request(OPENROUTER + route, data, headers), timeout=timeout) as response:
        return json.load(response)


def is_free(entry):
    prices = entry.get("pricing")
    if not isinstance(prices, dict) or not {"prompt", "completion"} <= prices.keys():
        return False
    try:
        return all(Decimal(str(price)) == 0 for price in prices.values())
    except InvalidOperation:
        return False


def prepare(backend, decisions, model, fixture, timeout):
    client = build_opener(ProxyHandler({}))
    metadata = {"backend": backend, "timeout_seconds": timeout, "prompt_version": PROMPT_VERSION}
    if backend == "fixture":
        return {**metadata, "fixture_sha256": digest(fixture)}, client, fixture

    if backend == "ollama-control":
        metadata.update(model=model, endpoint=BASE_URL, settings=SETTINGS, keep_alive="2m",
                        provider="Ollama")
        try:
            tags = api(client, "/api/tags")["models"]
            metadata["runtime_version"] = api(client, "/api/version")["version"]
            installed = next((item for item in tags if item["name"] == model and item.get("digest")), None)
        except (OSError, ValueError, KeyError, TypeError):
            return metadata, client, "Local Ollama endpoint unavailable"
        if installed is None:
            return metadata, client, "Explicit local control model is not installed"
        return {**metadata, "model_digest": installed["digest"]}, client, None

    key = os.environ.get("OPENROUTER_API_KEY")
    settings = {k: SETTINGS[k] for k in ("temperature", "seed")}
    settings["max_tokens"] = SETTINGS["num_predict"]
    metadata.update(endpoint=OPENROUTER, settings=settings, provider="OpenRouter",
                    runtime_version="chat/completions v1")
    free_names = {r["selected_model"] for r in decisions.values()
                  if (r["selected_model"] or "").endswith(":free")}
    eligible, catalog_error = set(), None
    if key and free_names:
        try:
            entries = hosted_call(client, "/models", timeout=min(15, timeout))["data"]
            eligible = {row["id"] for row in entries
                        if isinstance(row, dict) and row.get("id") in free_names and is_free(row)}
        except (OSError, ValueError, KeyError, TypeError):
            catalog_error = "Current no-cost catalog could not be verified"
    return metadata, client, (key, eligible, catalog_error)


def preflight(backend, decision, model, ready):
    selected = decision["selected_model"]
    if selected is None:
        return None, "selection", decision["error"] or "Selection failed"
    if backend == "ollama-control":
        return model, "configuration", ready
    if backend == "fixture":
        reason = None if decision["id"] in ready else "Missing fixture response"
        return selected, "configuration", reason
    key, eligible, catalog_error = ready
    if not selected.endswith(":free"):
        return selected, "configuration", "Selected model has no verified exact :free ID"
    if not key:
        return selected, "configuration", "Missing authorized OPENROUTER_API_KEY"
    if selected not in eligible:
        return selected, "configuration", catalog_error or "Exact :free model absent or missing zero pricing"
    return selected, None, None


def usage_value(value, integer=False):
    if type(value) is int or (type(value) is float and not integer):
        if 0 <= value <= 1e30:
            return value
    return None


def response_fields(backend, raw):
    if backend == "ollama-control":
        response = raw.get("response")
        return {
            "served_model": raw.get("model"), "raw_response": response,
            "input_tokens": usage_value(raw.get("prompt_eval_count"), integer=True),
            "output_tokens": usage_value(raw.get("eval_count"), integer=True), "cost_usd": None,
            "finish_reason": raw.get("done_reason"), "load_ns": raw.get("load_duration"),
            "provider_total_ns": raw.get("total_duration"), "tool_calls": 0,
        }, raw.get("done") is True and raw.get("done_reason") != "length"
    choices = raw.get("choices")
    first = choices[0] if isinstance(choices, list) and choices and isinstance(choices[0], dict) else {}
    message = first.get("message")
    response = message.get("content") if isinstance(message, dict) else None
    usage = raw.get("usage")
    usage = usage if isinstance(usage, dict) else {}
    return {
        "served_model": raw.get("model"), "raw_response": response, "generation_id": raw.get("id"),
        "input_tokens": usage_value(usage.get("prompt_tokens"), integer=True),
        "output_tokens": usage_value(usage.get("completion_tokens"), integer=True),
        "cost_usd": usage_value(usage.get("cost")), "finish_reason": first.get("finish_reason"),
    }, first.get("finish_reason") in {"stop", "eos"}


def dispatch(backend, client, requested, question, metadata, ready):
    started = perf_counter()
    settings = metadata.get("settings")
    timeout = metadata["timeout_seconds"]
    try:
        if backend == "fixture":
            result = {
                "served_model": requested, "raw_response": ready[question["id"]],
                "input_tokens": None, "output_tokens": None, "cost_usd": None,
            }
            complete = True
        else:
            if backend == "ollama-control":
                raw = api(client, "/api/generate", {
                    "model": requested, "prompt": prompt(question), "system": SYSTEM,
                    "options": settings, "stream": False, "keep_alive": metadata["keep_alive"],
                }, timeout)
            else:
                raw = hosted_call(client, "/chat/completions", key=ready[0], payload={
                    "model": requested, **settings, "stream": False,
                    "messages": [{"role": "system", "content": SYSTEM},
                                 {"role": "user", "content": prompt(question)}],
                }, timeout=timeout)
            if not isinstance(raw, dict):
                raise ValueError("Expected JSON object")
            result, complete = response_fields(backend, raw)
    except HTTPError as exc:
        result = {"error": f"Provider HTTP {exc.code}"}
    except (URLError, OSError) as exc:
        cause = getattr(exc, "reason", exc)
        result = {"error": "Endpoint timeout" if isinstance(cause, TimeoutError) else "Endpoint unavailable"}
    except ValueError:
        result = {"error": "Invalid provider response"}
    latency = (perf_counter() - started) * 1000
    if "error" not in result:
        if result["served_model"] != requested:
            result["error"] = "Served model ID differs from the requested ID"
        elif not complete or not isinstance(result["raw_response"], str):
            result["error"] = "Incomplete or invalid provider response"
    error = result.get("error")
    return {**result, "state": "failed" if error else "completed",
            "failure_stage": "execution" if error else None,
            "answer": None if error else result["raw_response"], "latency_ms": latency}


def execute(public, selection, output, backend, *, model=None, fixture=None, timeout=90, limit=None):
    decisions, scoped = selection_records(public, selection)
    if backend not in BACKENDS or (backend == "ollama-control") != bool(model):
        raise ValueError("Choose one backend and use --model only with ollama-control")
    if backend == "fixture" and not isinstance(fixture, dict):
        raise ValueError("Fixture execution requires a response object keyed by question ID")
    config, client, ready = prepare(backend, decisions, model, fixture, timeout)
    metadata = {**config, "benchmark_sha256": digest(public), "selection_sha256": digest(selection)}
    with run_lock(output):
        run = read_json(output) if output.exists() else {"version": VERSION, "metadata": metadata, "records": {}}
        if run["version"] != VERSION or run["metadata"] != metadata:
            raise ValueError("Resume metadata differs; use a new execution checkpoint")
        records = run["records"]
        for row in records.values():
            if row["state"] == "started":
                row.update(state="interrupted_unknown", failure_stage="execution",
                           error="Previous request outcome unknown; no automatic redispatch")
        checkpoint(output, run)
        remaining = [q for q in scoped if q["id"] not in records]
        for question in remaining[:limit]:
            key = question["id"]
            decision = decisions[key]
            selected = decision["selected_model"]
            requested, stage, reason = preflight(backend, decision, model, ready)
            row = {"id": key, "sport": question["sport"], "task": question["category"],
                   "selected_model": selected, "requested_model": requested,
                   "selection_latency_ms": decision["selection_latency_ms"],
                   "state": "blocked" if reason else "started",
                   "failure_stage": stage if reason else None, "error": reason}
            records[key] = row
            checkpoint(output, run)
            if not reason:
                row.update(dispatch(backend, client, requested, question, metadata, ready))
                checkpoint(output, run)
    return run


def summarize(public, private, selection, run, out):
    decisions, scoped = selection_records(public, selection)
    metadata = run["metadata"]
    if (run["version"] != VERSION or metadata["selection_sha256"] != digest(selection)
            or metadata["benchmark_sha256"] != digest(public)):
        raise ValueError("Execution checkpoint, selection and benchmark do not match")
    scoped_public, scoped_private = scoped_benchmark(public, private, scoped)
    records = run["records"]
    backend = metadata["backend"]
    predictions = []
    for key, row in records.items():
        decision = decisions.get(key)
        if (not decision or row["id"] != key or row["selected_model"] != decision["selected_model"]
                or (backend == "openrouter-free" and row["requested_model"] != decision["selected_model"])):
            raise ValueError(f"{key}: inconsistent execution identity")
        if row["state"] == "completed" and row.get("served_model") != row["requested_model"]:
            raise ValueError(f"{key}: completed receipt has mismatched served model")
        if row["state"] in {"completed", "failed"}:
            prediction = {"id": key, "answer": row["answer"], "error": row.get("error")}
            predictions.append({**prediction, **{field: row.get(field) for field in METRICS}})
    model = metadata.get("model", "prototype-route-policy")
    tags = {**metadata, "run_kind": backend}
    strict, strict_rows = evaluate(scoped_public, scoped_private, predictions, model, tags)
    normalized, norm_rows = evaluate(scoped_public, scoped_private, predictions, model, tags, normalized=True)
    detail = []
    for strict_row, norm in zip(strict_rows, norm_rows):
        key = norm["id"]
        decision = decisions[key]
        row = records.get(key, {"state": "pending"})
        selection_ms = decision["selection_latency_ms"]
        stages = None
        if backend == "openrouter-free" and row.get("latency_ms") is not None:
            stages = selection_ms + row["latency_ms"]
        scoring_failure = row["state"] == "completed" and norm["status"] == "invalid"
        detail.append({**decision, **row, **{field: row.get(field) for field in METRICS},
                       "served_model": row.get("served_model"), "raw_response": row.get("raw_response"),
                       "failure_stage": "scoring" if scoring_failure else row.get("failure_stage"),
                       "strict_score": strict_row["status"], "normalized_score": norm["status"],
                       "parsed_answer": norm["parsed_answer"], "measured_selected_pipeline_ms": stages})
    states = Counter(row["state"] for row in detail)
    counted = states["completed"] + states["failed"]
    if not counted:
        for scoring in (strict, normalized):
            scoring["overall"]["accuracy"] = None
            for groups in scoring["groups"].values():
                for group in groups.values():
                    group["accuracy"] = None
    totals = [r["measured_selected_pipeline_ms"] for r in detail if r["measured_selected_pipeline_ms"] is not None]
    summary = {
        "version": VERSION, "metadata": tags, "questions": len(detail), "state_counts": dict(states),
        "block_reasons": dict(Counter(row["error"] for row in detail if row["state"] == "blocked")),
        "execution_attempts_with_known_outcome": counted,
        "real_inference_attempts_with_known_outcome": counted if backend != "fixture" else 0,
        "selection_median_ms": median(r["selection_latency_ms"] for r in detail),
        "measured_selected_pipeline_median_ms": median(totals) if totals else None,
        "strict": strict, "normalized": normalized,
    }
    write_json(out / "summary.json", summary)
    write_json(out / "per_question.json", detail)
    return summary


def show(summary):
    backend = summary["metadata"]["backend"]
    if not summary["execution_attempts_with_known_outcome"]:
        print(f"{backend}: no measured answers; {summary['state_counts']}; {summary['block_reasons']}")
        return
    print(f"{backend}: {summary['state_counts']}")
    for mode in ("strict", "normalized"):
        result = summary[mode]["overall"]
        print(f"{mode}: {result['correct']}/{result['scoreable']} (fixed subset)")


def fixture_demo(out):
    question = {"id": "fixture-routed-lookup", "sport": "baseball", "category": "retrieval",
                "difficulty": "easy", "question": "How many hits did Example A record?",
                "evidence": "Synthetic table\nTeam | hits\nExample A | 4"}
    reference = {"id": question["id"], "answer": 4, "rule": {"type": "numeric"}, "scoreable": True}
    public, private = write_benchmark(out / "fixture", [question], [reference],
                                     {"version": "routed-fixture-v1", "kind": "research"})
    selection_file = out / "router/selection.json"
    selection = read_json(selection_file) if selection_file.exists() else select(public, DEFAULT_ROUTER, out / "router")
    run = execute(public, selection, out / "fixture-execution.json", "fixture",
                  fixture={question["id"]: "4"})
    show(summarize(public, private, selection, run, out / "fixture-report"))


def positive(value):
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("Must be positive")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("execute", "summarize"):
        command = actions.add_parser(action)
        for field in ("benchmark", "selection", "execution", "out"):
            command.add_argument(f"--{field}", type=Path, required=True)
        if action == "execute":
            command.add_argument("--backend", choices=BACKENDS, required=True)
            command.add_argument("--model")
            command.add_argument("--fixture", type=Path)
            command.add_argument("--timeout", type=positive, default=90)
            command.add_argument("--max-requests", type=positive)
    demo = actions.add_parser("fixture-demo")
    demo.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.action == "fixture-demo":
            fixture_demo(args.out)
            return
        public = read_json(args.benchmark / "questions.json")
        private = read_json(args.benchmark / "references.json")
        validate_references(public, private)
        selection = read_json(args.selection)
        if args.action == "execute":
            fixtures = read_json(args.fixture) if args.fixture else None
            run = execute(public, selection, args.execution, args.backend, model=args.model,
                          fixture=fixtures, timeout=args.timeout, limit=args.max_requests)
        else:
            run = read_json(args.execution)
        show(summarize(public, private, selection, run, args.out))
    except (ValueError, KeyError, OSError) as exc:
        parser.exit(2, f"Error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
