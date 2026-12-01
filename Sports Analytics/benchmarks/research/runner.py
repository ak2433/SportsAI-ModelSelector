"""Run an already-installed Ollama model against public question payloads."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import tempfile
from time import perf_counter
from urllib.error import URLError
from urllib.request import OpenerDirector, ProxyHandler, Request, build_opener

from benchmarks.common import read_json

from .arithmetic import PROBE_SYSTEM, PROBE_VERSION, probe_steps
from .benchmark import digest
from .scoring import validate_predictions, validate_public

PROMPT_VERSION = "sportsai-evidence-prompt-v1"
SETTINGS = {"temperature": 0, "seed": 4900, "num_predict": 32, "num_ctx": 2048}
BASE_URL = "http://127.0.0.1:11434"
SYSTEM = (
    "Use only the supplied sports table. Output only the answer, without explanation. "
    "For a count or calculation output a single number without units. "
    "For a multiple-choice question output only the option letter."
)


def prompt(question):
    text = f"Evidence:\n{question['evidence']}\n\nQuestion: {question['question']}"
    if "options" in question:
        text += "\n" + "\n".join(f"{key}. {value}" for key, value in question["options"].items())
    return text


def api(client: OpenerDirector, route, payload=None, timeout=20):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(BASE_URL + route, data, {"Content-Type": "application/json"})
    with client.open(request, timeout=timeout) as response:
        return json.load(response)


def predict(client, question, model, timeout, *, system=SYSTEM, settings=SETTINGS):
    started = perf_counter()
    try:
        response = api(client, "/api/generate", {
            "model": model, "prompt": prompt(question), "system": system,
            "options": settings, "stream": False, "keep_alive": "2m",
        }, timeout)
    except (URLError, TimeoutError, ConnectionError, ValueError) as exc:
        return {"id": question["id"], "answer": None,
                "error": str(exc), "latency_ms": (perf_counter() - started) * 1000}

    latency = (perf_counter() - started) * 1000
    text = response.get("response")
    complete = response.get("done") is True and response.get("done_reason") != "length"
    row = {"id": question["id"], "answer": text.strip() if complete and isinstance(text, str) else None,
           "raw_response": text, "latency_ms": latency, "tool_calls": 0, "cost_usd": None,
           "input_tokens": response.get("prompt_eval_count"), "output_tokens": response.get("eval_count"),
           "runtime_total_ns": response.get("total_duration"), "load_ns": response.get("load_duration"),
           "done_reason": response.get("done_reason")}
    if row["answer"] is None:
        row["error"] = "Incomplete or truncated generation"
    return row


def checkpoint(path, value):
    # Replace the entire small checkpoint atomically after each response.
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     delete=False) as temp:
        temporary = Path(temp.name)
        try:
            json.dump(value, temp, indent=2, ensure_ascii=False, allow_nan=False)
            temp.write("\n")
            temp.flush()
            os.fsync(temp.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def run_lock(path):
    try:
        import fcntl
    except ImportError as exc:
        raise ValueError("The native inference runner requires POSIX file locking") from exc

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(path.suffix + ".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError(f"A run already owns {path}") from exc
        yield


def run(public, output, model, max_requests, timeout, *, arithmetic_probe=False):
    if public.get("kind") != "research":
        raise ValueError("Use a research benchmark for a real model run")
    questions = validate_public(public)
    system, settings = SYSTEM, SETTINGS
    if arithmetic_probe:
        questions = {key: row for key, row in questions.items() if row["category"] == "multi_step"}
        if not questions:
            raise ValueError("No multi-step items are present for the arithmetic probe")
        system = PROBE_SYSTEM
        settings = {**SETTINGS, "num_predict": 96}
    client = build_opener(ProxyHandler({}))
    tags = api(client, "/api/tags")["models"]
    installed = next((tag for tag in tags if tag["name"] == model), None)
    if installed is None:
        raise ValueError(f"{model} is not installed. Use an exact name from ollama list.")
    metadata = {"model": model, "model_digest": installed["digest"], "provider": "Ollama",
                "runtime_version": api(client, "/api/version")["version"],
                "run_kind": "exploratory" if arithmetic_probe else "real_model",
                "benchmark_version": public["version"], "benchmark_sha256": digest(public),
                "prompt_version": PROBE_VERSION if arithmetic_probe else PROMPT_VERSION,
                "settings": settings, "timeout_seconds": timeout}
    with run_lock(output):
        if output.exists():
            bundle = read_json(output)
            if bundle["metadata"] != metadata:
                raise ValueError("Resume parameters differ. Use a separate output file.")
        else:
            bundle = {"metadata": metadata, "predictions": []}
        previous = validate_predictions(bundle["predictions"], questions)
        pending = [row for key, row in questions.items() if key not in previous]
        for row in pending[:max_requests]:
            result = predict(client, row, model, timeout, system=system, settings=settings)
            if arithmetic_probe and result["answer"] is not None:
                steps = probe_steps(result["answer"])
                result["intermediate_answers"] = steps
                result["answer"] = steps[-1] if steps is not None else None
                if steps is None:
                    result["error"] = "Expected exactly three JSON integers"
            validate_predictions([result], questions)
            bundle["predictions"].append(result)
            checkpoint(output, bundle)
            print(f"{len(bundle['predictions'])}/{len(questions)} {row['id']} "
                  f"({result['latency_ms']:.0f} ms)", flush=True)
            if result.get("error") and "raw_response" not in result:
                raise ValueError(f"Ollama request failed and was checkpointed: {result['error']}")
