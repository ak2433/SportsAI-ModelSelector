"""HTTP clients for Open-Jev-2B (jev.server) and Mistral via Ollama."""

from __future__ import annotations

import json
import os
import re
from typing import Any

import requests

DEFAULT_JEV_URL = os.environ.get("JEV_URL", "http://127.0.0.1:8791")
DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MISTRAL_MODEL = os.environ.get("MISTRAL_MODEL", "mistral:7b-instruct-q4_K_M")


def build_jev_questions(kind: str, instructions: str, options: list[str]) -> dict:
    """Map an Open-Jev dataset row into /v1/systemone question payload."""
    kind = (kind or "choice").lower()
    if kind == "noul":
        return {"decision": {"type": "noul", "instructions": instructions}}
    if kind == "score":
        return {
            "decision": {
                "type": "score",
                "instructions": instructions,
                "criteria": list(options),
            }
        }
    # choice: criteria keys must be stable ids; keep short labels when "label: desc"
    criteria: dict[str, str] = {}
    for i, opt in enumerate(options):
        if ":" in opt:
            key, _, desc = opt.partition(":")
            key = key.strip() or f"opt_{i}"
            criteria[key] = desc.strip() or opt
        else:
            criteria[f"opt_{i}"] = opt
    return {
        "decision": {
            "type": "choice",
            "instructions": instructions,
            "criteria": criteria,
        }
    }


def ask_jev(
    state: str,
    kind: str,
    instructions: str,
    options: list[str],
    *,
    base_url: str = DEFAULT_JEV_URL,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """POST to Open-Jev /v1/systemone. Requires jev.server running."""
    payload = {
        "state": state,
        "questions": build_jev_questions(kind, instructions, options),
    }
    r = requests.post(
        f"{base_url.rstrip('/')}/v1/systemone",
        headers={"Content-Type": "application/json"},
        data=json.dumps(payload),
        timeout=timeout,
    )
    r.raise_for_status()
    return r.json()


def parse_jev_prediction(response: dict[str, Any], kind: str) -> dict[str, Any]:
    """Normalize Jev answers into {label, probs, raw}."""
    answers = response.get("answers") or response
    # Prefer the single "decision" key we send; else first answer blob.
    if isinstance(answers, dict) and "decision" in answers:
        ans = answers["decision"]
    elif isinstance(answers, dict) and answers:
        ans = next(iter(answers.values()))
    else:
        ans = answers

    kind = (kind or "choice").lower()
    if kind == "noul":
        # Expect a probability for yes / true
        if isinstance(ans, dict):
            p = ans.get("probability", ans.get("p", ans.get("yes")))
            if p is None and "probs" in ans:
                p = ans["probs"]
            return {"label": "yes" if float(p or 0) >= 0.5 else "no", "prob": p, "raw": ans}
        return {"label": None, "raw": ans}

    if isinstance(ans, dict):
        selected = ans.get("selected") or ans.get("choice") or ans.get("argmax")
        probs = ans.get("probabilities") or ans.get("probs") or ans.get("distribution")
        if selected is None and isinstance(probs, dict) and probs:
            selected = max(probs, key=probs.get)
        return {"label": selected, "probs": probs, "raw": ans}
    return {"label": ans, "raw": ans}


def ask_mistral(
    prompt: str,
    *,
    base_url: str = DEFAULT_OLLAMA_URL,
    model: str = MISTRAL_MODEL,
    timeout: float = 180.0,
) -> str:
    """Chat completion via Ollama (mistral:7b-instruct-q4_K_M by default)."""
    r = requests.post(
        f"{base_url.rstrip('/')}/api/chat",
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {"temperature": 0},
        },
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()
    return (data.get("message") or {}).get("content", "")


def mistral_decision_prompt(
    state: str, instructions: str, options: list[str], kind: str
) -> str:
    kind = (kind or "choice").lower()
    if kind == "noul":
        return (
            f"State:\n{state}\n\n"
            f"Question: {instructions}\n\n"
            "Answer with only YES or NO."
        )
    letters = [chr(ord("A") + i) for i in range(len(options))]
    lines = "\n".join(f"[{L}] {opt}" for L, opt in zip(letters, options))
    return (
        f"State:\n{state}\n\n"
        f"Question: {instructions}\n\n"
        f"Options:\n{lines}\n\n"
        "Answer with the letter of the best option only."
    )


def parse_mistral_letter(text: str, n_options: int) -> str | None:
    """Return 'A'.. letter if found, else None."""
    if not text:
        return None
    m = re.search(r"\b([A-Za-z])\b", text.strip())
    if not m:
        return None
    letter = m.group(1).upper()
    idx = ord(letter) - ord("A")
    if 0 <= idx < n_options:
        return letter
    return None
