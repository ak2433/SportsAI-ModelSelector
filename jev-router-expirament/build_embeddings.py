"""Embed tool candidate descriptions for the cosine gate.

Reads eval_jev_candidates.jsonl, dedupes tools by id, embeds
\"name: description\", and writes:

  - jev_candidate_embeddings.npy
  - jev_candidate_bank.jsonl  (aligned row-per-embedding metadata)

    python export_eval_set.py
    python build_embeddings.py
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from sentence_transformers import SentenceTransformer

from helpers import store_training_embeddings

DIR = Path(__file__).resolve().parent
JSONL_PATH = DIR / "eval_jev_candidates.jsonl"
OUT_NPY = DIR / "jev_candidate_embeddings.npy"
OUT_BANK = DIR / "jev_candidate_bank.jsonl"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 64


def _embed_text(name: str | None, description: str | None) -> str:
    name = (name or "").strip()
    description = (description or "").strip()
    if name and description:
        return f"{name}: {description}"
    return description or name


def load_unique_candidates(path: Path) -> list[dict]:
    """One bank row per tool id (first description wins)."""
    by_id: dict[str, dict] = {}
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            for c in row.get("candidates") or []:
                cid = c.get("id")
                if not cid or cid in by_id:
                    continue
                text = _embed_text(c.get("name"), c.get("description"))
                if not text:
                    continue
                by_id[cid] = {
                    "id": cid,
                    "name": c.get("name"),
                    "description": c.get("description"),
                    "embed_text": text,
                }
    return list(by_id.values())


def main() -> None:
    if not JSONL_PATH.exists():
        raise FileNotFoundError(
            f"Missing {JSONL_PATH}. Run export_eval_set.py first."
        )

    bank = load_unique_candidates(JSONL_PATH)
    if not bank:
        raise SystemExit(f"No candidates with descriptions in {JSONL_PATH}")

    texts = [b["embed_text"] for b in bank]
    model = SentenceTransformer(MODEL_NAME)
    embeddings = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=False,
    ).astype(np.float32)

    store_training_embeddings(embeddings)
    np.save(OUT_NPY, embeddings)
    with OUT_BANK.open("w", encoding="utf-8") as f:
        for rec in bank:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {embeddings.shape} -> {OUT_NPY}")
    print(f"Wrote {len(bank)} bank rows -> {OUT_BANK}")


if __name__ == "__main__":
    main()
