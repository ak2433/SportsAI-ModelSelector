"""Load the prompt table and build a stratified split for one label column."""

from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

DATA_PATH = Path(__file__).with_name("training-data") / "Prompt-Engineering.parquet"
TARGETS = ("Category", "Type")


def load_splits(target: str, seed: int = 42):
    """Return train, validation, and test frames plus the label maps.

    The validation and test sets are each 10% of the rows. Splits are
    stratified on ``target`` so rare categories stay in every partition.
    """
    if target not in TARGETS:
        raise ValueError(f"target must be one of {TARGETS}, got {target!r}")

    df = pd.read_parquet(DATA_PATH)
    df["Type"] = df["Type"].astype(str).str.strip().str.capitalize()
    df = df.dropna(subset=["Prompt", target]).reset_index(drop=True)

    labels = sorted(df[target].unique())
    label2id = {name: i for i, name in enumerate(labels)}
    id2label = {i: name for name, i in label2id.items()}
    df["label"] = df[target].map(label2id)

    train_df, temp_df = train_test_split(
        df, test_size=0.2, random_state=seed, stratify=df["label"]
    )
    val_df, test_df = train_test_split(
        temp_df, test_size=0.5, random_state=seed, stratify=temp_df["label"]
    )
    return train_df, val_df, test_df, label2id, id2label
