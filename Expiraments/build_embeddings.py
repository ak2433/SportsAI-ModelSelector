"""Embed openjev_questions.csv with MiniLM and save openjev_embeddings.npy.

Run once before routing (CPU is fine):

    python build_embeddings.py
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

from helpers import store_training_embeddings

DIR = Path(__file__).resolve().parent
CSV_PATH = DIR / "openjev_questions.csv"
OUT_PATH = DIR / "openjev_embeddings.npy"
MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
BATCH_SIZE = 64


def main() -> None:
    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"Missing {CSV_PATH}. Run export_openjev_questions.py first."
        )

    texts = pd.read_csv(CSV_PATH)["question"].astype(str).tolist()
    model = SentenceTransformer(MODEL_NAME)
    embeddings = model.encode(
        texts,
        batch_size=BATCH_SIZE,
        show_progress_bar=True,
        convert_to_numpy=True,
        normalize_embeddings=False,
    ).astype(np.float32)

    # Validates shape / m' computation; routing loads from disk later.
    store_training_embeddings(embeddings)
    np.save(OUT_PATH, embeddings)
    print(f"Wrote {embeddings.shape} -> {OUT_PATH}")


if __name__ == "__main__":
    main()
