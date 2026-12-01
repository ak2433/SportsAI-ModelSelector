# SportsAI semester wrap-up

**STSCI 4900 · Tuesday, December 8, 2026 (expected) · Professor Martin Wells**

## One-page project brief

**Research question.** Can empirical task performance, response reliability
and latency inform which model should answer a sports question?

**Team prototype.** Tony's tool ranks OpenRouter model candidates from task
labels, public benchmark signals and snapshot prices. Its classifier code,
metadata catalog and optional hosted execution are reusable components. The
current checkout demonstrably selects models with explicit labels.

**Data and evaluation.** Oles's contribution audits four normalized sources:
Retrosheet, nflverse, Cricsheet and StatsBomb Open Data. The 120-item benchmark
contains 30 evidence-assisted questions per sport. A separate reconstruction
checked every prompt's evidence and answer against pinned Parquet. The
runner records responses and telemetry. The scorer reports strict and
normalized correctness, including missing and malformed outputs.

| Model | Strict | Normalized | Client p50 / p95 |
| --- | ---: | ---: | ---: |
| Qwen2.5 3B | 71/120 (59.2%) | 81/120 (67.5%) | 171 / 217 ms |
| Phi-3.5 Mini | 85/120 (70.8%) | 85/120 (70.8%) | 245 / 577 ms |

**Finding.** Both models scored 32/32 on direct lookup and 3/28 on multi-step
arithmetic. Phi was stronger on two-cell addition (31/32 vs 25/32). Its
overall normalized lead was 3.3 percentage points, with a paired interval
of −2.5 to +9.2 points. Strict scoring measures the requested output form.
Normalization recovered ten correct Qwen choices ending in a period.
The supplied evidence, repeated templates, small sample and two checkpoints
limit inference about general sports expertise.

**Integration.** The benchmark drove the actual selector for 16 inputs.
It chose GLM-5.3 for 12 simple prompts and Claude Fable for four multi-step
prompts with explicit labels. The execution adapter records dispatch,
model IDs, telemetry and scores. All 16 hosted selections were blocked
before generation because neither selected ID had a verified free variant.
The separately labeled local Qwen control answered all 16 and scored 10/16
strict and 11/16 normalized. The hosted transport path was tested with
fixtures. Live routed sports inference, automatic labeling and a sports
metrics feed into the ranking policy remain open.

**Discussion.** Prioritize a stronger held-out arithmetic benchmark and a
small routing trial with a deterministic calculator. Decide whether a
reproducible local execution path or approved hosted access is preferable.
Defer additional sports until a task requires them.

## Method and evidence for review

- [Source audit and acquisition inventory](DATA_ACQUISITION_AND_SELECTION.md) explain what was downloaded, normalized and validated.
- [Methodology](METHODOLOGY.md) covers acquisition, generation, independent source verification, execution and scoring. [Results](RESULTS_V1_1.md) give subgroup counts, intervals and the separate arithmetic probe.
- [Hardware audit](EXPERIMENT_HARDWARE_AUDIT.md) traces the saved runs to local Ollama and Apple M5 Metal. Qwen's two timing distributions are separate runs.
- [Phase 4 execution and scoring](PHASE_4_EXECUTION.md) records the hosted blocks, local control, fixture scope and exact resume commands.
- [Team integration and ownership audit](TEAM_INTEGRATION_AND_CODE_AUDIT.md) documents the CLI-to-scorer boundary, unavailable classifier artifacts and fixture scope.
- [Reproducibility guide](README.md) covers setup, portable JSONL scoring and the benchmark lock.

The analysis, tooling, verification, and documentation were developed with
Codex assistance. The contribution summary and Git history record the
scope for reviewer inspection. [Contribution summary](SEMESTER_CONTRIBUTION.md).

## Five-to-ten-minute demonstration

Start in the release clone with the Python 3.12 research environment
active. The raw benchmark and prediction files below are local saved
artifacts. No command in this demo starts a model.

**Minutes 0–2 · Show the data, scope and portable scorer**

Open the [source table](DATA_ACQUISITION_AND_SELECTION.md#actively-used-datasets)
and point to the four sports, the underlying record counts, and the
validation scope. Show 30 items per sport and run the intentionally
synthetic scorer smoke test.

```bash
cd "Sports Analytics"
BASE=benchmarks/results/research-v1
MATCHED=benchmarks/results/research-v1.1
DEMO=benchmarks/results/dec8-demo
python -c 'import json,sys; b=json.load(open(sys.argv[1])); print(b["version"], b["counts"])' \
  "$BASE/benchmark/questions.json"
python -m benchmarks.research demo --out "$DEMO/fixture"
cat "$DEMO/fixture/summary.md"
```

**Minutes 2–5 · Replay the measured comparison**

```bash
python -m benchmarks.research compare --benchmark "$BASE/benchmark" \
  --predictions "$MATCHED/qwen/predictions.json" "$MATCHED/phi/predictions.json" \
  --out "$DEMO/comparison"
open "$DEMO/comparison/model_accuracy_by_category.png" "$DEMO/comparison/model_latency.png"
```

Report Qwen 71 strict / 81 normalized, Phi 85 / 85, and the shared lookup
versus arithmetic gap. The [saved-prediction demo](DEMO.md) includes a tested
script that prints both models' actual responses for a lookup, an
arithmetic item and a choice with harmless punctuation.

**Minutes 5–8 · Show the live offline selection boundary**

```bash
python -m benchmarks.research.router_bridge select \
  --questions "$BASE/benchmark/questions.json" --out "$DEMO/router"
python -c 'import json,sys; x=json.load(open(sys.argv[1])); print(x["kind"], x["counts"]); print(x["decisions"][0])' \
  "$DEMO/router/selection.json"
python -m benchmarks.research.routed_execution fixture-demo --out "$DEMO/execution-fixture"
PHASE=benchmarks/results/research-v1.3
python -m benchmarks.research.routed_execution summarize \
  --benchmark "$BASE/benchmark" \
  --selection benchmarks/results/research-v1.2/router/selection.json \
  --execution "$PHASE/local-qwen.json" --out "$DEMO/local-control"
```

The live offline selector prints 12 GLM and four Claude decisions. The
fixture checks that execution records reach the scorer. The saved local
control demonstrates real execution and scoring under Qwen's identity.
Explain that the selected hosted models could not be run under the
no-spend constraint. The demo uses no new model inference.

**Fallback.** If the release clone lacks local benchmark or prediction
files, use the [published task figure](results/v1.1/model_accuracy_by_category.png)
and [selection aggregate](results/v1.2/router_selection.json). From
`Sports Analytics/` the fixture scorer works with standard library
dependencies only. The following separate selector also works offline
from that directory:

```bash
python -m benchmarks.research.routed_execution fixture-demo --out benchmarks/results/dec8-fixture
```

## Next-semester priorities

| Rank | Work and owners | Research value, feasibility and dependencies |
| --- | --- | --- |
| 1 | Oles designs held-out quantitative tasks. Tony and Oles define a deterministic calculator baseline. | High value and feasible with existing data. Add varied operations and independent answer checks before drawing broader reasoning conclusions. |
| 2 | Tony exposes structured decisions and execution receipts. Oles evaluates candidate policies against standalone baselines. | High value with moderate integration effort. Needs explicit provider/checkpoint identity, approved execution and a held-out protocol. |
| 3 | Add several controlled models and run cold/warm repeats with host and usage capture. | High value, moderate compute. Needs a pinned host and runtime, and approved access for optional hosted models. |
| 4 | Evaluate retrieval and tool use on a versioned corpus. | High value, higher effort. Requires separately labeled evidence and robust tool trace capture. |
| 5 | Pilot basketball and OpenF1. | Useful expansion after the benchmark design improves. Requires coverage, licensing and quality checks before question generation. |

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".
Soccer findings use StatsBomb Open Data. [Accredited figures](RESULTS_V1_1.md).
