# Sports benchmark suite

This directory contains the SportsAI model-selection benchmark cases and the infrastructure needed to expose benchmark data to models **without leaking evaluator answers**.

## Architecture

```text
benchmarks/cases/              committed model-visible case definitions + original public/source data
benchmarks/reference_answers/  committed evaluator configuration + hidden references for fixed single cases
benchmarks/external_data/      locally fetched upstream datasets; Git-ignored and never exposed raw to MCP
benchmarks/runtime_data/       generated answer-free inputs/oracle context; Git-ignored
benchmarks/evaluator_private/  generated evaluator-only labels; Git-ignored
benchmarks/data/               SQLite index builder; generated DB is Git-ignored
benchmarks/mcp/                model-safe MCP data server
benchmarks/evaluation/         deterministic evaluators + run comparison
benchmarks/results/            local result files; Git-ignored
```

The separation is intentional: model-facing interfaces never expose `reference_answer`, upstream answer labels, gold-evidence labels, or human rationales used as ground truth.

## Cases

Cases 1–5 are the original study-reconstruction benchmarks. Cases 6–7 add published LLM benchmark tasks:

- `case_06_sportreason`: 3,000 human-verified numerical sports QA pairs requiring evidence aggregation across text, tables, and infoboxes (EMNLP 2025).
- `case_07_sportu`: hard multiple-choice slow-motion video questions testing rule/foul/technical-error reasoning (ICLR 2025).

### SPORTREASON modes

The paper reports a roughly 200K-item retrieval corpus, but the official repository currently exposes the 3,000-QA dataset rather than a directly packaged complete corpus snapshot. The harness therefore does **not** fake end-to-end retrieval by substituting another dataset.

- **Oracle-evidence mode (ready after fetch/prepare):** the model gets the question plus the exact supporting evidence content, with answers and evidence rationales stripped. This isolates reader/reasoning quality.
- **End-to-end retrieval mode (gated):** retrieval metrics are implemented, and the manifest reports `retrieval_mode_ready=true` only if an explicit known corpus snapshot is present locally.

## One-time setup

From the repository root:

```bash
python -m pip install -r benchmarks/requirements-benchmarks.txt
python -m benchmarks.cli fetch --case all
python -m benchmarks.cli prepare
python -m benchmarks.cli build-db
python -m benchmarks.cli validate --strict-external
python -m unittest discover -s benchmarks/tests -v
```

`prepare` also extracts the committed European Soccer Database for Case 03 into `runtime_data` so it can be queried read-only through MCP. The original ZIP remains unchanged.

SPORTU videos are not downloaded or committed by default because they are large and distributed separately by the authors. To enable the actual multimodal case locally:

```bash
python -m benchmarks.cli fetch --case sportu --include-videos
python -m benchmarks.cli prepare
python -m benchmarks.cli build-db
python -m benchmarks.cli validate --strict-external --require-sportu-videos
```

## MCP server

The implementation targets the current MCP Python SDK v2 (`MCPServer`). Build the DB first, then run:

```bash
mcp dev benchmarks/mcp/server.py
```

or use stdio directly:

```bash
python benchmarks/mcp/server.py
```

Model-safe tools include:

- Case discovery: `list_cases`, `get_case`, `list_case_files`
- Text/CSV: `read_case_text_file`, `list_tabular_files`, `get_rows`, `search_rows`
- Excel: `list_excel_sheets`, `get_excel_rows`
- ZIP archives: `list_archive_entries`, `read_archive_text`, `search_archive_text`
- Case 03 SQLite: `query_case_sqlite` (read-only SELECT/WITH only)
- Dataset-backed samples: `list_benchmark_samples`, `get_benchmark_sample`
- SPORTREASON oracle mode: `get_sportreason_oracle_evidence`, `get_sportreason_status`
- SPORTU media: `get_sportu_media_path`

The MCP server has no tool that reads `reference_answers`, `evaluator_private`, or raw answer-bearing annotation files.

## Evaluating predictions

Prediction files can be JSON or JSONL. A record may include resource telemetry:

```json
{"id":"sample_id","answer":"B","latency_ms":1250,"input_tokens":1000,"output_tokens":25,"tool_calls":3,"cost_usd":0.002}
```

A JSON bundle may include run metadata:

```json
{
  "metadata": {"name":"Sol + MCP", "model":"example-model", "architecture":"multi-step RAG"},
  "predictions": [
    {"id":"sample_id","answer":"42","retrieved_evidence_ids":["table_1","text_7"]}
  ]
}
```

Evaluate:

```bash
python -m benchmarks.cli evaluate \
  --case case_07_sportu \
  --predictions predictions.jsonl \
  --output benchmarks/results/case_07_sportu.json
```

The dataset-backed evaluators report benchmark coverage and treat missing predictions as incorrect in the primary full-benchmark score, preventing a run from appearing strong by submitting only an easy subset. They also report scored-only diagnostics.

Supported metrics include:

- fixed single-case exact match / ordered-list exact match
- SPORTREASON normalized exact match
- SPORTREASON Recall@30 and nDCG@30 when retrieval IDs are supplied
- SPORTU hard-MC accuracy and accuracy by sport label
- latency, token, tool-call, and cost aggregation when supplied by the runner

Compare multiple evaluated runs and identify the quality/cost/latency Pareto frontier:

```bash
python -m benchmarks.cli compare benchmarks/results/*.json
```

## Reproducibility and upstream data policy

The SPORTREASON and SPORTU source repositories are public, but an explicit top-level project license was not found in either repository during verification. This project therefore fetches their data locally rather than redistributing it. Every fetch records the exact upstream Git commit SHA in:

```text
benchmarks/external_data/<source>/SOURCE_PIN.json
```

Generated/local data are excluded from Git. Only case definitions, provenance, evaluator configuration, and benchmark infrastructure are intended to be committed.
