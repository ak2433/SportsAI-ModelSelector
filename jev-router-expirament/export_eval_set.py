"""Sample tool-choice decisions from samatv256/jev-decisions-v1.

Uses the general-clean-50k subset (no Open-SWE) and keeps only each
option's id / name / description for the cosine bank.

    python export_eval_set.py
"""

from __future__ import annotations

import json
from pathlib import Path

from datasets import load_dataset

DIR = Path(__file__).resolve().parent
OUT_PATH = DIR / "eval_jev_candidates.jsonl"
N_SAMPLE = 100
SEED = 42
DATASET_ID = "samatv256/jev-decisions-v1"
DATASET_CONFIG = "general-clean-50k"


def _slim_options(options: list | None) -> list[dict]:
    """Map answer_options -> {id, name, description}."""
    out: list[dict] = []
    for opt in options or []:
        if not isinstance(opt, dict):
            continue
        name = opt.get("label") or opt.get("name")
        desc = opt.get("description")
        if not name or not desc:
            continue
        out.append(
            {
                "id": f"tool::{name}",
                "name": name,
                "description": desc,
            }
        )
    return out


def main() -> None:
    ds = load_dataset(DATASET_ID, DATASET_CONFIG, split="train")
    n = min(N_SAMPLE, len(ds))
    sample = ds.shuffle(seed=SEED).select(range(n))

    rows: list[dict] = []
    for ex in sample:
        candidates = _slim_options(ex.get("answer_options"))
        if len(candidates) < 2:
            continue

        state = ex.get("state") or {}
        target_index = ex.get("target_index")
        target: dict = {}
        if isinstance(target_index, int) and 0 <= target_index < len(candidates):
            chosen = candidates[target_index]
            target = {
                "candidate_id": chosen["id"],
                "action_name": chosen["name"],
                "target_index": target_index,
            }

        rows.append(
            {
                "id": ex.get("id"),
                "source": ex.get("source"),
                "decision_type": "tool_choice",
                "question": ex.get("question"),
                "state": {
                    "system": state.get("system") if isinstance(state, dict) else None,
                    "user_goal": state.get("user_goal") if isinstance(state, dict) else None,
                },
                "candidates": candidates,
                "target": target,
            }
        )

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for rec in rows:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    n_unique = len({c["id"] for r in rows for c in r["candidates"]})
    print(f"Wrote {len(rows)} rows ({n_unique} unique tool ids) -> {OUT_PATH}")
    if rows:
        print("Example candidates[0]:")
        print(json.dumps(rows[0]["candidates"][0], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
