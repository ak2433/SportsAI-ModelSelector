"""Build held-out in-domain eval JSONL + small OOD sports set.

In-domain rows are sampled from Open-Jev train, excluding prompts already in
openjev_questions.csv, and keep structured fields for Jev / Mistral scoring.

    python export_eval_set.py
"""

from __future__ import annotations

import json
from pathlib import Path

from datasets import load_dataset
import pandas as pd

DIR = Path(__file__).resolve().parent
BANK_CSV = DIR / "openjev_questions.csv"
HOLDOUT_PATH = DIR / "eval_holdout.jsonl"
OOD_PATH = DIR / "eval_ood_sports.jsonl"
N_HOLDOUT = 150
SEED = 42
DATASET_ID = "ZefanCai/Open-Jev"

# Hand-written OOD prompts (sports / open-ended) — expect low max_cos vs Open-Jev bank.
OOD_QUERIES = [
    "Who should bat third in a T20 chase needing 12 an over with two wickets in hand?",
    "Pick a Premier League midfield three for a high-press away fixture at Anfield.",
    "Should the Phillies intentionally walk the tying run in the 9th with first base open?",
    "Draft a starting XI for a 4-3-3 against a low block; explain one substitution plan.",
    "Is a left-handed specialist worth burning for one batter in a World Series game?",
    "Rank these NBA shot types by expected value for a corner-spacing offense.",
    "Given rain delay rules, should the umpire restart play with 40 minutes of light left?",
    "Choose a penalty-taker order after the captain already missed once this match.",
    "How many timeouts should a coach save for a final possession down three?",
    "Pick a fantasy football flex between a WR2 in a shootout and a RB1 in a run-heavy script.",
    "Cricket: declare now on day four or bat another session for a 350 lead?",
    "Soccer: man-mark the playmaker or sit in a mid-block 4-4-2?",
    "NFL: go for two down 8 late, or kick PAT and play for overtime?",
    "Hockey: pull the goalie trailing by one with 1:40 left on the road?",
    "Tennis: serve-and-volley on break point on clay — yes or no?",
    "Summarize why expected possession value matters more than raw pass completion %.",
    "Design a load-management schedule for a star forward on a back-to-back.",
    "Which Advanced metrics best separate clutch hitters from noise in small samples?",
    "Pick an F1 undercut vs overcut strategy on a degrading soft compound.",
    "UFC: wrestle early or stand and kick against a reach disadvantage?",
    "March Madness: take the first good three or milk the clock in a one-possession game?",
    "Golf: lay up on a long par-5 into wind or go for the green in two?",
    "Esports: force-buy after two anti-ecos or save for a full buy next round?",
    "Explain a sportsbook vig and how it changes break-even win rate.",
    "Youth coaching: prioritize minutes for development or win probability tonight?",
    "Pick a bullpen usage plan when your closer threw 28 pitches yesterday.",
    "Rugby: kick for touch or tap-and-go from a penalty on the 22?",
    "Cycling: attack on the penultimate climb or wait for a sprint train?",
    "What lineup change maximizes plus-minus against a switch-everything defense?",
    "Should college programs schedule a cupcake or a ranked P5 non-con for seeding?",
    "Analyze a 2-3 zone vs motion offense; name one counter action.",
    "Create a progressive overload plan for a sprinter in competition week.",
    "Olympics: allocate one more training block to technique or to aerobic base?",
    "Derive a simple Elo update after an upset in a best-of-seven series.",
    "Is park factor adjustment enough when comparing home-run rates across stadiums?",
    "Choose a corner routine: near-post flick or short-corner reset?",
    "MLB shift bans: how should a pull-side hitter change approach?",
    "Fantasy: trade a consistent RB1 for an upside WR1 before the deadline?",
    "Weather: 20 mph crosswind — how does that change FG attempt range?",
    "Referee angle: when is a simulation yellow justified in the box?",
    "Build a scouting report template for an opposing point guard.",
    "What does 'pace and space' fail against elite rim protection?",
    "Pick a DH strategy in the National League for a pitcher who hits .220.",
    "Handball: 7v6 empty-net risk trailing by one with 90 seconds left?",
    "Rowing: raise stroke rate early or sit and kick the last 500m?",
    "Climbing: rest mid-route or push through a pump on a redpoint attempt?",
    "Swimming: even split or negative split in a 400 free final?",
    "Skateboarding: safe trick for contest consistency vs high-risk high-score?",
    "Write a one-paragraph match preview for a rivalry derby with title implications.",
    "If VAR overturns an offside, how should coaching staff communicate to players?",
]


def _embed_text(question: str, state: str) -> str:
    return f"{question.strip()}\n\n{state.strip()}"


def main() -> None:
    bank_texts: set[str] = set()
    if BANK_CSV.exists():
        bank = pd.read_csv(BANK_CSV)
        bank_texts = set(bank["question"].astype(str))

    ds = load_dataset(DATASET_ID, split="train")
    df = ds.select_columns(
        ["id", "question", "state_json", "options", "target", "kind", "source", "group_id"]
    ).to_pandas()

    mask = df["question"].str.contains(r"Rule:|Proposed answer:", regex=True, na=False)
    df = df.loc[~mask].copy()
    df["embed_text"] = [
        _embed_text(q, s) for q, s in zip(df["question"], df["state_json"].fillna(""))
    ]
    df = df.loc[~df["embed_text"].isin(bank_texts)].reset_index(drop=True)

    # One row per group, then sample.
    df = df.drop_duplicates(subset=["group_id"], keep="first")
    n = min(N_HOLDOUT, len(df))
    sample = df.sample(n=n, random_state=SEED)

    with HOLDOUT_PATH.open("w", encoding="utf-8") as f:
        for _, row in sample.iterrows():
            rec = {
                "id": row["id"],
                "kind": row["kind"],
                "source": row["source"],
                "question": row["question"],
                "state": row["state_json"],
                "options": list(row["options"]) if row["options"] is not None else [],
                "target": list(row["target"]) if row["target"] is not None else [],
                "embed_text": row["embed_text"],
                "domain": "in_domain",
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with OOD_PATH.open("w", encoding="utf-8") as f:
        for i, q in enumerate(OOD_QUERIES):
            rec = {
                "id": f"ood-sports-{i:03d}",
                "kind": "choice",
                "source": "handwritten-sports",
                "question": q,
                "state": "",
                "options": ["Option A (placeholder)", "Option B (placeholder)"],
                "target": [],
                "embed_text": q,
                "domain": "ood",
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    print(f"Wrote {n} holdout rows -> {HOLDOUT_PATH}")
    print(f"Wrote {len(OOD_QUERIES)} OOD rows -> {OOD_PATH}")


if __name__ == "__main__":
    main()
