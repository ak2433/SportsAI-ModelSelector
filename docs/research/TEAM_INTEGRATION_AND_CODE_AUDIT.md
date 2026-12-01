# SportsAI team prototype and integration audit

Verified December 1, 2026 against the configured private GitHub repository.
Upstream `main` was `22c124b85e31f53c526ebf99a0fc2be1e2484fba`.
The remote also listed the evaluation branch and `oles-sports-benchmarks`;
no newer router branch or repository fork was visible. This report covers
the published implementation and available local artifacts.

## What the team prototype implements

| Component | Verified behavior |
| --- | --- |
| `Router-Tool/router/route.py` | General-purpose prompt selector. Gets category and complexity from explicit labels or local DistilBERT checkpoints. Normalizes general benchmark signals from the snapshot, scores ten configured OpenRouter candidates, and chooses the strongest for Complex or cheapest above the configured margin for Simple. Missing models or prices are skipped. |
| `Router-Tool/benchmark-fetcher` | Fetch code and a checked-in snapshot with 470 distinct OpenRouter model IDs. The ranker reads prices, Artificial Analysis indexes and Design Arena Elo, plus an optional OpenRouter evaluations JSON. That optional file is absent here. Live freshness and availability of the stored chat IDs were outside the offline check. |
| `Router-Tool/router/predict.py` and `train_distilbert.py` | DistilBERT category and optional complexity training/inference code. The two training splits ran successfully from the committed Parquet, with 800 train, 100 validation and 101 test rows each. Saved classifier checkpoints and classifier metrics were unavailable, so automatic labeling and its measured accuracy remain unverified. |
| `Router-Tool/catalog` | A separate Hugging Face metadata fetcher and SQLite store. Local schema creation, upsert, lookup and a bad database were exercised in temporary paths. The ranking CLI reads the OpenRouter JSON files. It does not query this database. A populated catalog DB was unavailable at the configured location. |
| Optional hosted execution | `route.py --send` can post to OpenRouter if configured. The implementation prints an answer plus reported model, rounded client time and usage cost. It does not return a structured per-question record, print token counts, or bind the answer to a benchmark item. Transport success and HTTP 429 were checked with fixtures. The configured candidates have positive snapshot prices. No live request was made in this audit. |
| Sports evaluation | The prototype has no scorer import or reader for sports evaluation JSON. The four sports data sets, Qwen/Phi inference and deterministic scorer run in `Sports Analytics/`. Neither Ollama tag matches an OpenRouter candidate ID in the snapshot. The separate JEV experiment is outside this integration path. |

The router README documents earlier selection checks against the November 16
snapshot. Those checks show ranking decisions and price estimates. No
verified router sports correctness run or automated classifier evaluation
artifact was found in the available tree.

## Ownership and change boundaries

The team prototype is reported by Tony. History identifies the work by
component: `6a0f933` added the classifier training and prediction code,
`0d27e8b` introduced the working router/configuration and snapshot, and
`22c124b` reorganized the router and catalog into `Router-Tool/`. The catalog
history predates that move. This attribution describes contribution
boundaries from history, interfaces and the team's account. It does not
assign personal authorship line by line.

The Phase 1 and 2 branch diff against `22c124b` has zero changes to
`Router-Tool/`. The evaluation used existing shared benchmark file and
normalization utilities, published an integration contract, and ran its
own Ollama collector. Phase 3 calls the existing router through its CLI and
uses the same deterministic scorer at the receipt boundary. It does not
change the prototype files.

## What works together

```text
Locked sports question and evidence
  -> explicit task-to-router label mapping
  -> actual route.py selection on the stored model snapshot
  -> saved decision, model ID, prompt hash and selection timing
  -> structured response receipt supplied by an executor
  -> existing normalized scorer and per-question result
```

The first leg, through model selection, ran for **16 real benchmark inputs**:
the first item in each of the four sports × four task-category cells.
Twelve simple items selected `z-ai/glm-5.3`; four multi-step items selected
`anthropic/claude-fable-5.2`. All 16 decisions repeated with the same IDs and
prompt hashes. The median selection time was about 48 ms including Python
subprocess startup. This is selection time rather than response time.

The labels are explicit and constant within a task type, so these decisions
demonstrate transport and label-policy behavior. They do not measure
automatic task recognition or sports answer accuracy. The second leg was
tested with clearly labeled response fixtures. Live selected-model scoring
remains pending an approved executor, budget or local candidate mapping,
and structured capture that preserves request IDs, served model identity
and telemetry. The existing Qwen/Phi measurements are standalone
same-prompt baselines. [Selection receipt aggregate](results/v1.2/router_selection.json).

## Tests and how to use the bridge

Available tests cover the real CLI, unsupported labels, missing classifier
and model files, empty candidate snapshots, temporary SQLite writes and
errors, mocked `send` success and rate limits, selection replay, mismatched
response models, and missing predictions. The existing native runner tests
cover resuming interrupted inference. Hosted claims and automatic
classification remain untested because the requisite access and model
checkpoints were unavailable.

From `Sports Analytics/`:

```bash
B=benchmarks/results/research-v1
P=benchmarks/results/research-v1.2
python -m benchmarks.research.router_bridge select \
  --questions "$B/benchmark/questions.json" --out "$P/router"
python -m unittest discover -s benchmarks/tests -p 'test_router_bridge.py' -v
```

The scorer expects a response file with `version` equal to
`sportsai-router-bridge-v1`, `kind` equal to `external` or `fixture`,
and `selection_sha256` equal to the canonical benchmark-library digest of the
exact `selection.json` object. Compute it with:

```bash
python -c 'import sys; from pathlib import Path; from benchmarks.common import read_json; from benchmarks.research.benchmark import digest; print(digest(read_json(Path(sys.argv[1]))))' "$P/router/selection.json"
```

Each prediction contains the selected question `id`, the chosen chat ID in
`model`, and the `answer`. Include the optional returned `served_model` and
answer telemetry `latency_ms`, `input_tokens`, `output_tokens`,
`tool_calls` and `cost_usd` only when observed. Preserve errors with a null
answer and explicit `error`. Unsubmitted answers remain missing. The
scorer uses a separately fingerprinted subset and carries the full-benchmark
and selection fingerprints to its output. The selection latency is separate
from executor response latency. A new selection snapshot has fresh timing
and must be used with its own receipts.

```bash
python -m benchmarks.research.router_bridge score --benchmark "$B/benchmark" \
  --selection "$P/router/selection.json" --receipts /path/to/receipts.json \
  --out "$P/router-scored"
```

For the reverse direction, read the existing task-level values from
`comparison.json` using the [integration contract](TONY_INTEGRATION_HANDOFF.md).
The research file can be consumed directly as JSON. Joining its local
checkpoints to router candidates and changing the selector's inputs require
an explicit model identity mapping and a policy decision from the router
owner. Model size or family is insufficient as a join key.

## Portability and reuse

The fixture and external JSONL scoring run under Python 3.12 with standard
library imports only. The clean export reinstalled the published research
requirements and regenerated the reported comparison from the saved
prediction files. Benchmark generation and independent source verification
require the pinned Parquet snapshots and DuckDB. Plotting requires
Matplotlib. The model runner uses a POSIX file lock and defaults to
loopback Ollama. The recorded runtime validation used macOS. Windows and
Linux runtime behavior were outside this test. Personal paths are confined
to local provenance and can be supplied through CLI flags when needed.

## Phase 4 follow-up

The [execution adapter and verification report](PHASE_4_EXECUTION.md) extends this audit with durable execution, an actual fixture replay, a 16-question local Qwen control and recorded no-cost hosted blocks.
