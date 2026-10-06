# SPORTREASON source

Paper: **SPORTREASON: Evaluating Retrieval-Augmented Reasoning across Tables and Text for Sports Question Answering** (EMNLP 2025)

Official repository: https://github.com/kaiyuef/SportReason

Reference paper: https://aclanthology.org/2025.emnlp-main.34/

The paper reports **3,000 human-verified numerical sports QA pairs** backed by an approximately **200,000-item Wikipedia-derived retrieval corpus** spanning text passages, tables, and infoboxes. The five reported reasoning settings are single-table, single-table+text, multi-table, multi-table+text, and multi-text.

## Reproducibility status

The official repository directly exposes `dataset/merged_dataset_final.jsonl`, which contains all 3,000 questions and gold evidence. The current public snapshot uses two answer layouts: 600 rows use top-level `answers`, while the other 2,400 generated rows store their answer in `meta.answer`. The preparation step normalizes both layouts into a private evaluator-only reference, so all 3,000 questions are scoreable. During verification, the complete ~200K retrieval corpus described in the paper was **not found as a directly packaged corpus snapshot** in the official repository; the repository instead contains processing/baseline code and references to generated corpus files.

Therefore this integration distinguishes two modes instead of silently substituting data:

1. **Oracle-evidence reasoning (ready):** the model receives the question plus the exact supporting evidence content, with answer labels and evidence rationales removed. This isolates reader/reasoning quality.
2. **End-to-end retrieval (gated):** Recall@30/nDCG@30 are supported, but the model-side corpus search is only marked ready when an explicit local corpus snapshot is present. The harness never pretends the 3,000 QA file itself is the 200K retrieval corpus.

## Data policy

The upstream repository is public, but an explicit top-level repository license was not found during verification. The integration therefore **does not copy the upstream dataset into this repository**. `benchmarks/scripts/fetch_external_data.py` clones the authors' repository locally and records its exact Git commit SHA in `SOURCE_PIN.json`.

Raw upstream data contain answers and gold-evidence labels. They remain under `benchmarks/external_data/`, which is Git-ignored and is never exposed directly through the MCP server. Model-safe exports under `benchmarks/runtime_data/` remove answers and evaluator-only labels.
