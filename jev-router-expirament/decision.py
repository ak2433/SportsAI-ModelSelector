"""Cosine-gated router against tool candidate descriptions.

Requires:
  - jev_candidate_embeddings.npy + jev_candidate_bank.jsonl (build_embeddings.py)
  - Docker services healthy for --call (open-jev + ollama)

Does not start models. Example:

    python decision.py --query "Verify library card and PIN" --tau 0.35
    python decision.py --eval-file eval_jev_candidates.jsonl --tau 0.35 --dry-run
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
EMBEDDINGS_PATH = DIR / "jev_candidate_embeddings.npy"
BANK_PATH = DIR / "jev_candidate_bank.jsonl"
LOG_PATH = DIR / "runs" / "router_log.jsonl"
DEFAULT_TAU = float(os.environ.get("TAU", "0.35"))
EMBEDDING_MODEL = os.environ.get(
    "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
)

_BANK: list[dict[str, Any]] = []


def _embedder() -> SentenceTransformer:
    return SentenceTransformer(EMBEDDING_MODEL)


def embed_text(model: SentenceTransformer, text: str) -> np.ndarray:
    return model.encode([text], convert_to_numpy=True)[0].astype(np.float32)


def load_bank_meta(path: Path = BANK_PATH) -> list[dict[str, Any]]:
    global _BANK
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    _BANK = rows
    return _BANK


def query_text_from_row(row: dict[str, Any]) -> str:
    """Text to embed for a gate comparison against tool descriptions."""
    if row.get("embed_text"):
        return str(row["embed_text"])
    state = row.get("state") or {}
    if isinstance(state, dict):
        goal = (state.get("user_goal") or "").strip()
        if goal:
            return goal
        system = (state.get("system") or "").strip()
        if system:
            return system
    if row.get("question"):
        return str(row["question"])
    return json.dumps(row, ensure_ascii=False)


def route(
    query_embedding: np.ndarray,
    tau: float,
    *,
    top_k: int = 5,
) -> dict[str, Any]:
    """Decide whether to call Jev based on max cosine to tool descriptions."""
    cos = max_cosine(query_embedding)
    scores = similarity_scores(query_embedding)
    top_idx = np.argsort(scores)[::-1][:top_k]
    neighbors = []
    for i in top_idx.tolist():
        meta = _BANK[i] if i < len(_BANK) else {}
        neighbors.append(
            {
                "index": i,
                "S": float(scores[i]),
                "id": meta.get("id"),
                "name": meta.get("name"),
                "description": meta.get("description"),
            }
        )
    return {
        "max_cos": cos,
        "use_jev": cos >= tau,
        "tau": tau,
        "top_neighbors": neighbors,
    }


def run_models_for_row(
    row: dict[str, Any],
    decision: dict[str, Any],
) -> dict[str, Any]:
    """Call Jev or Mistral according to the gate. Expects structured eval fields."""
    state = row.get("state") or row.get("state_json") or ""
    if isinstance(state, dict):
        state = state.get("user_goal") or state.get("system") or json.dumps(state)

    instructions = str(row.get("question") or row.get("instructions") or "")
    kind = str(row.get("kind") or "choice")

    options = row.get("options")
    if options is None and row.get("candidates"):
        options = [
            f"{c.get('name')}: {c.get('description')}"
            for c in row["candidates"]
        ]
    options = options or []
    if isinstance(options, str):
        options = json.loads(options)

    out: dict[str, Any] = {"decision": decision, "model": None, "prediction": None}

    if decision["use_jev"]:
        out["model"] = "open-jev-2b"
        raw = ask_jev(str(state), kind, instructions, list(options))
        out["raw"] = raw
        out["prediction"] = parse_jev_prediction(raw, kind)
    else:
        out["model"] = MISTRAL_MODEL
        prompt = mistral_decision_prompt(str(state), instructions, list(options), kind)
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
    if isinstance(target, dict):
        # jev-decisions target: {candidate_id, action_name}
        return None
    arr = np.asarray(target, dtype=np.float64)
    if arr.size == 0:
        return None
    return int(arr.argmax())


def score_row(row: dict[str, Any], result: dict[str, Any]) -> bool | None:
    """True/False if comparable to gold; None if no gold or unparseable."""
    # New schema: match predicted tool name / id to target.action_name / candidate_id
    target = row.get("target")
    if isinstance(target, dict) and (
        target.get("candidate_id") or target.get("action_name")
    ):
        pred = result.get("prediction") or {}
        label = pred.get("label")
        if label is None and pred.get("option_index") is not None:
            cands = row.get("candidates") or []
            idx = int(pred["option_index"])
            if 0 <= idx < len(cands):
                label = cands[idx].get("id") or cands[idx].get("name")
        if label is None:
            return None
        label_s = str(label)
        gold_id = target.get("candidate_id")
        gold_name = target.get("action_name")
        if gold_id and label_s == gold_id:
            return True
        if gold_name and (
            label_s == gold_name
            or label_s.endswith(f"::{gold_name}")
            or gold_name in label_s
        ):
            return True
        cands = row.get("candidates") or []
        for i, c in enumerate(cands):
            if c.get("id") == gold_id or c.get("name") == gold_name:
                if pred.get("option_index") == i:
                    return True
        return False

    gold_i = gold_argmax(target)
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
            return None
        if isinstance(label, str) and label.startswith("opt_"):
            try:
                return int(label.split("_", 1)[1]) == gold_i
            except ValueError:
                return None
        if label in options:
            return options.index(label) == gold_i
        for i, opt in enumerate(options):
            key = opt.split(":", 1)[0].strip() if ":" in opt else f"opt_{i}"
            if label == key:
                return i == gold_i
        return None
    idx = pred.get("option_index")
    if idx is None:
        return None
    return int(idx) == gold_i


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Cosine router against tool candidate descriptions"
    )
    parser.add_argument("--tau", type=float, default=DEFAULT_TAU)
    parser.add_argument("--query", type=str, help="Free-text query (gate only if no --call)")
    parser.add_argument("--call", action="store_true", help="Call models (needs Docker up)")
    parser.add_argument("--eval-file", type=Path, help="JSONL of structured eval rows")
    parser.add_argument("--limit", type=int, default=0, help="Max eval rows (0 = all)")
    parser.add_argument("--dry-run", action="store_true", help="Gate only; never call models")
    args = parser.parse_args()

    if not EMBEDDINGS_PATH.exists() or not BANK_PATH.exists():
        raise SystemExit(
            f"Missing description bank. Run:\n"
            f"  python export_eval_set.py\n"
            f"  python build_embeddings.py"
        )
    load_bank_embeddings(EMBEDDINGS_PATH)
    load_bank_meta(BANK_PATH)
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
            text = query_text_from_row(row)
            emb = embed_text(model, text)
            decision = route(emb, args.tau)
            record: dict[str, Any] = {
                "id": row.get("id"),
                "query_preview": text[:200],
                "gate": decision,
            }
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
    print(json.dumps(decision, indent=2, ensure_ascii=False))
    if args.call and not args.dry_run:
        print(
            "Free-text --call needs a structured row (state/options/kind). "
            "Use --eval-file for model calls."
        )


if __name__ == "__main__":
    main()
