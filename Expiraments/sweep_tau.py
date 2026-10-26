"""Sweep cosine thresholds τ (RouteLLM α analogue). Gate-only by default.

Gate-only (no model servers required):

    python sweep_tau.py

With live model calls (Docker open-jev + ollama must be healthy):

    python sweep_tau.py --call --limit 50

Writes runs/tau_sweep.csv with call rates and optional accuracy / PGR columns.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

from decision import embed_text, route, run_models_for_row, score_row
from helpers import load_bank_embeddings

DIR = Path(__file__).resolve().parent
EMBEDDINGS_PATH = DIR / "openjev_embeddings.npy"
HOLDOUT_PATH = DIR / "eval_holdout.jsonl"
OOD_PATH = DIR / "eval_ood_sports.jsonl"
OUT_PATH = DIR / "runs" / "tau_sweep.csv"
DEFAULT_TAUS = [round(x, 2) for x in np.linspace(0.15, 0.75, 13)]


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--call", action="store_true", help="Call Jev/Mistral (slow)")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--taus",
        type=float,
        nargs="*",
        default=DEFAULT_TAUS,
        help="Threshold grid",
    )
    args = parser.parse_args()

    if not EMBEDDINGS_PATH.exists():
        raise SystemExit(f"Missing {EMBEDDINGS_PATH}. Run build_embeddings.py first.")
    if not HOLDOUT_PATH.exists() or not OOD_PATH.exists():
        raise SystemExit("Missing eval JSONL. Run export_eval_set.py first.")

    load_bank_embeddings(EMBEDDINGS_PATH)
    model = SentenceTransformer(
        __import__("os").environ.get(
            "EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"
        )
    )

    holdout = load_jsonl(HOLDOUT_PATH)
    ood = load_jsonl(OOD_PATH)
    if args.limit:
        holdout = holdout[: args.limit]
        ood = ood[: args.limit]

    # Pre-embed once
    for row in holdout + ood:
        row["_emb"] = embed_text(model, row["embed_text"])

    records = []
    for tau in args.taus:
        id_gate = [route(r["_emb"], tau) for r in holdout]
        ood_gate = [route(r["_emb"], tau) for r in ood]
        id_jev_rate = float(np.mean([g["use_jev"] for g in id_gate]))
        ood_jev_rate = float(np.mean([g["use_jev"] for g in ood_gate]))

        row_out = {
            "tau": tau,
            "in_domain_n": len(holdout),
            "ood_n": len(ood),
            "in_domain_jev_rate": id_jev_rate,
            "ood_jev_rate": ood_jev_rate,
            "mean_max_cos_in_domain": float(np.mean([g["max_cos"] for g in id_gate])),
            "mean_max_cos_ood": float(np.mean([g["max_cos"] for g in ood_gate])),
        }

        if args.call:
            # Router policy accuracy on in-domain only
            correct = []
            always_jev = []
            always_mistral = []
            for r, g in zip(holdout, id_gate):
                routed = run_models_for_row(r, g)
                correct.append(score_row(r, routed))

                jev_force = run_models_for_row(
                    r, {**g, "use_jev": True, "tau": tau, "max_cos": g["max_cos"]}
                )
                mis_force = run_models_for_row(
                    r, {**g, "use_jev": False, "tau": tau, "max_cos": g["max_cos"]}
                )
                always_jev.append(score_row(r, jev_force))
                always_mistral.append(score_row(r, mis_force))

            def _acc(xs):
                xs = [x for x in xs if x is not None]
                return float(np.mean(xs)) if xs else float("nan")

            acc_r, acc_j, acc_m = _acc(correct), _acc(always_jev), _acc(always_mistral)
            row_out["acc_router"] = acc_r
            row_out["acc_always_jev"] = acc_j
            row_out["acc_always_mistral"] = acc_m
            denom = acc_j - acc_m
            row_out["pgr"] = (
                (acc_r - acc_m) / denom if denom and not np.isnan(denom) else float("nan")
            )

        records.append(row_out)
        print(row_out)

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(records).to_csv(OUT_PATH, index=False)
    print(f"Wrote {OUT_PATH}")


if __name__ == "__main__":
    main()
