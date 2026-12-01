# SportsAI Data and Evaluation Framework — Research Release v1.0

This release builds a fixed, evidence-assisted sports benchmark from local
Parquet, runs an installed Ollama model, and scores saved predictions with
deterministic rules. Start with the [demo guide](DEMO.md), [methodology](METHODOLOGY.md),
[results report](RESULTS.md), or [integration contract](TONY_INTEGRATION_HANDOFF.md).

## Setup

Run commands from the root of the repository unless a step specifies otherwise.
The tested environment was Python 3.12.4 on macOS, DuckDB 2.0.0, Matplotlib
3.8.4, and Ollama 0.40.16. The runner uses a Unix file lock and the local
Ollama server at `127.0.0.1:11434`. The dataset-free demo and deterministic
evaluation use Python's standard library. Audit and build use DuckDB. Figure
rendering uses Matplotlib.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r "Sports Analytics/requirements-research.txt"
cd "Sports Analytics"
```

Point `DATA` at the root of the normalized datasets. See the local checkpoint for the original Desktop checkout used in this study. The validator and
builder locate each file at `$DATA/<source>/processed/<table>.parquet`. With no
`--data-root` argument they look in `datasets` from the current directory.

```bash
export DATA="/path/to/normalized/datasets"
OUT=benchmarks/results/research-v1
export MPLCONFIGDIR="${TMPDIR:-/tmp}/sportsai-matplotlib"
```

## Dataset-free smoke test

```bash
python -m benchmarks.research demo --out benchmarks/results/research-fixture
cat benchmarks/results/research-fixture/summary.md
```

The synthetic fixture deliberately produces 1/2 correct. All resulting
artifacts are labeled `software_fixture`.

## Audit and regenerate the full benchmark

```bash
python -m benchmarks.research validate --data-root "$DATA" --out "$OUT/audit"
python -m benchmarks.research build --data-root "$DATA" --out "$OUT/benchmark"
```

The validator writes `DATA_VALIDATION.md` and `data_manifest.json`. Its exit
status is 1 for missing, unreadable, or schema-incompatible files. Observed
row-level flags are recorded and permit the command to complete. Inspect
the flags before extending the benchmark queries. Build writes model-facing
`questions.json` and evaluator-only `references.json`. Each selected sport
must have usable files and at least one eligible match. A partial installation
can build a smaller set with `--sport baseball` or repeated `--sport` flags.
Check the reported item counts.

Confirm the published corpus by comparing output checksums with the
[release lock](results/v1.0/benchmark_lock.json). Working from the analytics
directory on macOS:

```bash
shasum -a 256 "$OUT/benchmark/questions.json" "$OUT/benchmark/references.json"
```

Use the released source snapshots for byte-for-byte reproduction. A newer
upstream release or a changed Parquet export will produce a different hash.

## Run, score and render

Start Ollama through the installed app and check that the tag is present.
The runner checks the installed model digest and uses plain local generation.

```bash
ollama list
python -m benchmarks.research run --questions "$OUT/benchmark/questions.json" \
  --model qwen2.5:3b --out "$OUT/predictions.json"
python -m benchmarks.research evaluate --benchmark "$OUT/benchmark" \
  --predictions "$OUT/predictions.json" --out "$OUT"
python -m benchmarks.research report --evaluation "$OUT/evaluation.json" --out "$OUT"
```

For bounded runs, add `--max-requests 20`. Repeat the command with the same
inputs and output to continue checkpointed requests. Run metadata, benchmark
hash, and model tag/digest must match. Transport failures are retained as
invalid attempts and stop the active batch. To conduct a fresh retry of all
requests, give the run a different output path. Timing can change with server
state and host load.

The evaluator also accepts JSONL or a JSON prediction array with `--model`.
It needs no model server. See the [prediction contract](TONY_INTEGRATION_HANDOFF.md).
Its outputs are `evaluation.json`, `per_question.json`, and `per_question.csv`.
Report generates `metrics.csv`, `summary.md`, and PNG figures for the real run.
The recorded aggregate is available in [release results](results/v1.0/evaluation.json).
Figures and tables can be reproduced directly from that aggregate with the
`report` command, without inference.

## Verification

```bash
python -m unittest discover -s benchmarks/tests -v
python -m pytest -q stats/test_stats.py
```

The statistics tests additionally need pytest, pandas, NumPy, SciPy and
scikit-learn. The broader analytics dependencies are listed in
`requirements_sports_data.txt`. Historical Cases 01–07 retain their own
[setup instructions](../../Sports%20Analytics/benchmarks/README.md).

## Data attribution

- Retrosheet provides the baseball play and game CSVs. [Source and required notice](https://www.retrosheet.org/notice.txt).
- nflverse provides the play-by-play release under CC BY 4.0. The benchmark aggregates published play classifications. [Release](https://github.com/nflverse/nflverse-data/releases/tag/pbp) · [License](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md).
- Cricsheet provides the JSON match data under the Open Data Commons Attribution License. [Source](https://cricsheet.org/downloads/) · [License](https://cricsheet.org/licensing/).
- StatsBomb Open Data provides the soccer records. Shared figures credit the source and use its supplied logo. [Terms](https://github.com/statsbomb/open-data#terms--conditions) · [Official logo asset](https://github.com/hudl/open-data/tree/master/img).

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Generated evidence tables, references, raw predictions and full per-question
outputs stay in ignored local directories. Git tracks the source digests,
audit statistics, original code, aggregate measurements, and figures.

## Phase 2 reproducibility

The [v1.1 results](RESULTS_V1_1.md) use the locked v1.0 benchmark and a new
optional normalized scoring policy. Run the following from
`Sports Analytics/` after the setup above. With the original predictions on
disk, strict and normalized replay requires no model start.

```bash
BASE=benchmarks/results/research-v1
NEXT=benchmarks/results/research-v1.1
python -m benchmarks.research verify --benchmark "$BASE/benchmark" \
  --lock ../docs/research/results/v1.0/benchmark_lock.json \
  --data-root "$DATA" --out "$NEXT/verification"
python -m benchmarks.research evaluate --benchmark "$BASE/benchmark" \
  --predictions "$BASE/predictions.json" --out "$NEXT/baseline-strict"
cmp "$BASE/evaluation.json" "$NEXT/baseline-strict/evaluation.json"
python -m benchmarks.research evaluate --benchmark "$BASE/benchmark" \
  --predictions "$BASE/predictions.json" --scoring normalized \
  --out "$NEXT/baseline-normalized"
```

For two fresh runs, check the installed tags and executable digests using
`ollama list`. Run one at a time. Let the first model expire before starting
the next and confirm `ollama ps` is idle. Reuse the existing output path to
resume a partial run, or use separate paths for an independent repeat.

```bash
python -m benchmarks.research run --questions "$BASE/benchmark/questions.json" \
  --model phi3.5:3.8b --out "$NEXT/phi/predictions.json"

# Wait for 'ollama ps' to show no active runner.
python -m benchmarks.research run --questions "$BASE/benchmark/questions.json" \
  --model qwen2.5:3b --out "$NEXT/qwen/predictions.json"
python -m benchmarks.research compare --benchmark "$BASE/benchmark" \
  --predictions "$NEXT/qwen/predictions.json" "$NEXT/phi/predictions.json" \
  --out "$NEXT/comparison"
```

The comparator requires two different checkpoint digests, matching
benchmark and protocol metadata, and an attempted prediction for every
question. It saves strict and normalized per-question results privately
and writes the aggregate JSON, CSV and PNGs. The committed aggregate and
figures are in `docs/research/results/v1.1/`. Build the benchmark first from
the pinned Parquet if the original generated question files are absent.

The optional probe uses a separate prediction path and command:

```bash
python -m benchmarks.research run --questions "$BASE/benchmark/questions.json" \
  --model qwen2.5:3b --arithmetic-probe --out "$NEXT/probe/predictions.json"
python -m benchmarks.research analyze-arithmetic --benchmark "$BASE/benchmark" \
  --fixed "$NEXT/qwen/predictions.json" --probe "$NEXT/probe/predictions.json" \
  --out "$NEXT/probe-analysis"
```

## Team prototype integration

The [December 8 meeting packet](DECEMBER_8_RESEARCH_MEETING.md) has the
full no-inference demo. The verified bridge calls the real selector with
explicit labels and captures decisions. The [integration audit](TEAM_INTEGRATION_AND_CODE_AUDIT.md)
gives the exact response-receipt interface, limitations and test commands.

## Phase 4 execution

See the [execution guide](PHASE_4_EXECUTION.md) for selection replay, the synthetic fixture, the no-cost hosted gate, checkpoint resume and saved-response scoring. The [meeting packet](DECEMBER_8_RESEARCH_MEETING.md) runs without a fresh model request.
