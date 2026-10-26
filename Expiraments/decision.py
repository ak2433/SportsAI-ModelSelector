"""Cosine-gated router: Open-Jev-2B if in-distribution, else Ollama Mistral.

Requires:
  - openjev_embeddings.npy (from build_embeddings.py)
  - Docker services healthy (see README.md): open-jev + ollama with Mistral pulled

Does not start models. Example once services are up:

    python decision.py --query "..." --tau 0.35
    python decision.py --eval-file eval_holdout.jsonl --tau 0.35
"""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

from clients import (
    MISTRAL_MODEL,
    ask_jev,
    ask_mistral,
    mistral_decision_prompt,
    parse_jev_prediction,
    parse_mistral_letter,
)
from helpers import load_bank_embeddings, max_cosine, similarity_scores

DIR = Path(__file__).resolve().parent
EMBEDDINGS_PATH = DIR / "openjev_embeddings.npy"
BANK_CSV = DIR / "openjev_questions.csv"
LOG_PATH = DIR / "runs" / "router_log.jsonl"
DEFAULT_TAU = float(os.environ.get("TAU", "0.35"))
EMBEDDING_MODEL = os.environ.get(
    "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)


def _embedder() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL)


def embed_text(model: SentenceTransformer, text: str) -> np.ndarray:
    return model.encode([text], convert_to_numpy=True)[0].astype(np.float32)


def route(
    query_embedding: np.ndarray,
    tau: float,
    *,
    top_k: int = 5,
) -> dict[str, Any]:
    """Decide whether to call Jev based on max cosine to the bank."""
    cos = max_cosine(query_embedding)
    scores = similarity_scores(query_embedding)
    top_idx = np.argsort(scores)[::-1][:top_k]
    return {
        "max_cos": cos,
        "use_jev": cos >= tau,
        "tau": tau,
        "top_neighbor_indices": top_idx.tolist(),
        "top_neighbor_S": scores[top_idx].tolist(),
    }


def run_models_for_row(
    row: dict[str, Any],
    decision: dict[str, Any],
) -> dict[str, Any]:
    """Call Jev or Mistral according to the gate. Expects structured eval fields."""
    state = str(row.get("state") or row.get("state_json") or "")
    instructions = str(row.get("question") or row.get("instructions") or "")
    kind = str(row.get("kind") or "choice")
    options = row.get("options") or []
    if isinstance(options, str):
        options = json.loads(options)

    out: dict[str, Any] = {"decision": decision, "model": None, "prediction": None}

    if decision["use_jev"]:
        out["model"] = "open-jev-2b"
        raw = ask_jev(state, kind, instructions, list(options))
        out["raw"] = raw
        out["prediction"] = parse_jev_prediction(raw, kind)
    else:
        out["model"] = MISTRAL_MODEL
        prompt = mistral_decision_prompt(state, instructions, list(options), kind)
        text = ask_mistral(prompt)
        letter = parse_mistral_letter(text, len(options))
        out["raw"] = {"text": text}
        if kind.lower() == "noul":
            label = "yes" if "YES" in text.upper() else ("no" if "NO" in text.upper() else None)
            out["prediction"] = {"label": label, "raw_text": text}
        else:
            out["prediction"] = {
                "label": letter,
                "option_index": (ord(letter) - ord("A")) if letter else None,
                "raw_text": text,
            }
    return out


def append_log(record: dict[str, Any], path: Path = LOG_PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {**record, "ts": datetime.now(timezone.utc).isoformat()}
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")


def gold_argmax(target: Any) -> int | None:
    if target is None:
        return None
    if isinstance(target, str):
        target = json.loads(target)
    arr = np.asarray(target, dtype=np.float64)
    if arr.size == 0:
        return None
    return int(arr.argmax())


def score_row(row: dict[str, Any], result: dict[str, Any]) -> bool | None:
    """True/False if comparable to gold; None if no gold or unparseable."""
    gold_i = gold_argmax(row.get("target"))
    if gold_i is None:
        return None
    pred = result.get("prediction") or {}
    kind = str(row.get("kind") or "choice").lower()
    if result.get("model") == "open-jev-2b":
        label = pred.get("label")
        options = row.get("options") or []
        if isinstance(options, str):
            options = json.loads(options)
        if kind == "noul":
            # soft target: index 0 often "no"/false side — dataset-specific; compare via probs if present
            return None if label is None else None  # leave noul soft-eval to sweep script
        # Map choice key back to option index when possible
        if isinstance(label, str) and label.startswith("opt_"):
            try:
                return int(label.split("_", 1)[1]) == gold_i
            except ValueError:
                return None
        if label in options:
            return options.index(label) == gold_i
        # criteria keys from "name: desc"
        for i, opt in enumerate(options):
            key = opt.split(":", 1)[0].strip() if ":" in opt else f"opt_{i}"
            if label == key:
                return i == gold_i
        return None
    # Mistral letter
    idx = pred.get("option_index")
    if idx is None:
        return None
    return int(idx) == gold_i


def main() -> None:
    parser = argparse.ArgumentParser(description="Jev vs Mistral cosine router")
    parser.add_argument("--tau", type=float, default=DEFAULT_TAU)
    parser.add_argument("--query", type=str, help="Free-text query (gate only if no --call)")
    parser.add_argument("--call", action="store_true", help="Call models (needs Docker up)")
    parser.add_argument("--eval-file", type=Path, help="JSONL of structured eval rows")
    parser.add_argument("--limit", type=int, default=0, help="Max eval rows (0 = all)")
    parser.add_argument("--dry-run", action="store_true", help="Gate only; never call models")
    args = parser.parse_args()

    if not EMBEDDINGS_PATH.exists():
        raise SystemExit(
            f"Missing {EMBEDDINGS_PATH}. Run: python build_embeddings.py"
        )
    load_bank_embeddings(EMBEDDINGS_PATH)
    model = _embedder()

    if args.eval_file:
        rows = []
        with args.eval_file.open(encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rows.append(json.loads(line))
        if args.limit:
            rows = rows[: args.limit]

        for row in rows:
            text = row.get("embed_text") or (
                f"{row.get('question', '')}\n\n{row.get('state', row.get('state_json', ''))}"
            )
            emb = embed_text(model, text)
            decision = route(emb, args.tau)
            record: dict[str, Any] = {"id": row.get("id"), "gate": decision}
            if args.dry_run or not args.call:
                record["skipped_call"] = True
            else:
                result = run_models_for_row(row, decision)
                record["result"] = {
                    "model": result["model"],
                    "prediction": result["prediction"],
                }
                record["correct"] = score_row(row, result)
            append_log(record)
            print(json.dumps(record, ensure_ascii=False))
        return

    if not args.query:
        raise SystemExit("Provide --query or --eval-file")

    emb = embed_text(model, args.query)
    decision = route(emb, args.tau)
    print(json.dumps(decision, indent=2))
    if args.call and not args.dry_run:
        print(
            "Free-text --call needs a structured row (state/options/kind). "
            "Use --eval-file for model calls."
        )


if __name__ == "__main__":
    main()
