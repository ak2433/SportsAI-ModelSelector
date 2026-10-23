"""Sample Open-Jev prompts and save a small CSV.

Question templates alone only yield ~544 unique strings after dropping
"Rule:" / "Proposed answer:" rows. Each template is reused across many
game/conversation states, so we build one example per (question, state)
pair and sample up to N_QUESTIONS of those.
"""

from pathlib import Path

from datasets import load_dataset
import pandas as pd

DATASET_ID = "ZefanCai/Open-Jev"
N_QUESTIONS = 3000  # middle of the 1k–5k range
SEED = 42
OUT_PATH = Path(__file__).resolve().parent / "openjev_questions.csv"


def main() -> None:
    ds = load_dataset(DATASET_ID, split="train")
    df = ds.select_columns(["question", "state_json", "source"]).to_pandas()

    # Drop workflow "Rule:" prompts and reasoning "Proposed answer:" checks.
    mask = df["question"].str.contains(r"Rule:|Proposed answer:", regex=True, na=False)
    df = df.loc[~mask].copy()

    # Full prompt text: template + the concrete state it applies to.
    df["question"] = (
        df["question"].str.strip()
        + "\n\n"
        + df["state_json"].fillna("").str.strip()
    )
    df = df.drop(columns=["state_json"])
    df = df.drop_duplicates(subset=["question"], keep="first").reset_index(drop=True)

    # Stratify by source so one family does not dominate.
    n_sources = df["source"].nunique()
    per_source = max(1, N_QUESTIONS // n_sources)
    parts = [
        group.sample(n=min(per_source, len(group)), random_state=SEED)
        for _, group in df.groupby("source", sort=False)
    ]
    sample = pd.concat(parts)

    if len(sample) < N_QUESTIONS:
        leftover = df.drop(index=sample.index)
        need = N_QUESTIONS - len(sample)
        if need > 0 and len(leftover) > 0:
            sample = pd.concat(
                [sample, leftover.sample(n=min(need, len(leftover)), random_state=SEED)]
            )
    if len(sample) > N_QUESTIONS:
        sample = sample.sample(n=N_QUESTIONS, random_state=SEED)

    out = sample[["question"]].reset_index(drop=True)
    out.to_csv(OUT_PATH, index=False)
    print(
        f"Wrote {len(out)} prompts "
        f"(unique after filter/dedup pool={len(df)}, sources={n_sources}) -> {OUT_PATH}"
    )


if __name__ == "__main__":
    main()
