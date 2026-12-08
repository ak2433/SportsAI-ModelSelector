"""Load paired prompt labels and split jointly by category and complexity."""

from pathlib import Path

import pandas as pd

from routing_config import CATEGORIES, COMPLEXITIES, canonical_category

DATA_PATH = Path(__file__).with_name("training-data") / "Prompt-Engineering.parquet"

LABEL_NAMES = {"category_labels": CATEGORIES, "complexity_labels": COMPLEXITIES}


def load_splits(path: Path = DATA_PATH, seed: int = 42):
    """Return one deterministic 80/10/10 split used by both heads."""
    df = pd.read_parquet(path, columns=["Prompt", "Category", "Type"]).dropna()
    df = df[df["Prompt"].str.strip().ne("")].copy()
    df["Category"] = df["Category"].map(canonical_category)
    df["Type"] = df["Type"].str.strip().str.capitalize()
    for column, (target, labels) in zip(("Category", "Type"), LABEL_NAMES.items()):
        unexpected = set(df[column]) - set(labels)
        if unexpected:
            raise ValueError(f"Unknown {column} labels in {path}: {sorted(unexpected)}")
        df[target] = df[column].map({name: i for i, name in enumerate(labels)})

    train, validation, test = [], [], []
    shuffled = df.sample(frac=1, random_state=seed)
    for pair, rows in shuffled.groupby(list(LABEL_NAMES)):
        if len(rows) < 3:
            raise ValueError(f"Label pair {pair} needs at least three prompts for a stratified split")
        # A rare pair (e.g. seven Simple data-manipulation prompts) still needs
        # a validation and a test example, which two rounded random splits can lose.
        holdout = max(1, round(len(rows) * 0.1))
        validation.append(rows.iloc[:holdout])
        test.append(rows.iloc[holdout:2 * holdout])
        train.append(rows.iloc[2 * holdout:])
    return tuple(pd.concat(parts).sample(frac=1, random_state=seed) for parts in (train, validation, test))
