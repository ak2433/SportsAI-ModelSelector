"""Sample tool-choice decisions from samatv256/jev-decisions-v1.

Streams a small Choice-eligible subset and keeps only candidate
id / name / description (drops parameters_json and metadata_json).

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


def _slim_candidates(candidates: list | None) -> list[dict]:
    """Keep id, name, description for each available tool/action."""
    out: list[dict] = []
    for c in candidates or []:
        if not isinstance(c, dict):
            continue
        out.append(
            {
                "id": c.get("id"),
                "name": c.get("name"),
                "description": c.get("description"),
            }
        )
    return out


def main() -> None:
    # Full corpus is ~12M rows; stream and stop once we have N_SAMPLE.
    stream = load_dataset(DATASET_ID, split="train", streaming=True)
    stream = stream.shuffle(seed=SEED, buffer_size=2_000)

    rows: list[dict] = []
    for ex in stream:
        training = ex.get("training") or {}
        if not training.get("choice_eligible"):
            continue
        candidates = _slim_candidates(ex.get("candidates"))
        if len(candidates) < 2:
            continue

        target = ex.get("target") or {}
        state = ex.get("state") or {}
        rows.append(
            {
                "id": ex.get("id"),
                "source": ex.get("source"),
                "decision_type": ex.get("decision_type"),
                "state": {
                    "system": state.get("system"),
                    "user_goal": state.get("user_goal"),
                },
                "candidates": candidates,
                "target": {
                    "candidate_id": target.get("candidate_id"),
                    "action_name": target.get("action_name"),
                },
            }
        )
        if len(rows) >= N_SAMPLE:
            break

    with OUT_PATH.open("w", encoding="utf-8") as f:
        for rec in rows:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {len(rows)} rows -> {OUT_PATH}")
    if rows:
        print("Example candidates[0]:")
        print(json.dumps(rows[0]["candidates"][0], indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
