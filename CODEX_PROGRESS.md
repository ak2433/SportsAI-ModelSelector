# SportsAI research release checkpoint

## Desktop cleanup and release handoff

- On December 1, 2026, verified all 14 Desktop originals against their
  prior SHA-256 digests and a new byte-identical backup outside the
  checkout. The local manifest records every path, size, digest and
  disposition. The backup and raw data stay local.
- Archived both superseded root-level source copies, two derived summary
  views, and two stale PID markers. The historical source matches the
  tracked snapshot exactly. The expanded runner remains maintained on
  the acquisition branch. The JSON summary and all 81 event records agree.
- Left eight operational and historical records in place using exact
  repository-local exclusions. The Desktop working tree is clean and
  fast-forward-only synchronization confirmed main at
  `22c124b85e31f53c526ebf99a0fc2be1e2484fba`.
- [Acquisition PR #2](https://github.com/ak2433/SportsAI-ModelSelector/pull/2)
  at `1817170` and [evaluation PR #1](https://github.com/ak2433/SportsAI-ModelSelector/pull/1)
  at `c480fd3` are open, mergeable and awaiting team approval and
  explicit merge authorization. The recommended order is acquisition
  then evaluation. No merge was performed during this handoff.
- The [prior reconciliation evidence](docs/research/RECONCILIATION_REPORT.md)
  remains applicable to the unchanged main and feature tips. No
  acquisition or model inference ran during the handoff.

## Integration checkpoint

- Isolated branch `oles-integration-review-2026` starts at fetched main
  `22c124b` and contains both prepared feature heads. Main and Tony's
  files are preserved. The original conflicts were restricted to shared
  ignore rules, README and progress notes.
- The exact historical acquisition script is preserved as inert text in
  `docs/research/archive/`. Source-specific checkpoint history is in
  `docs/research/ACQUISITION_PROGRESS.md`.
- Clean checkout passed 57 automated tests and seven strict legacy cases.
  The frozen 120-question benchmark, saved model scores, 16 selector
  decisions, acquisition inventory and archive integrity were reproduced.
- Both prepared feature tips were pushed. See the [reconciliation report](docs/research/RECONCILIATION_REPORT.md)
  for the test commands, Desktop audit and recommended merge order.

## Phase 4 checkpoint

- Started from clean Phase 3 head `acd6c54` and open draft PR #1. The
  existing selector and locked benchmark require no changes.
- OpenRouter's current public catalog showed positive rates for
  `z-ai/glm-5.3` and `anthropic/claude-fable-5.2`, and neither exact
  candidate has a listed free variant. No configured OpenRouter key was
  present. Local Ollama has Qwen2.5 3B and Phi-3.5 Mini.
- Hosted preflight recorded 16 configuration blocks and made zero hosted
  generation requests. The actual selector repeated all 16 IDs, prompt
  hashes and decisions.
- Qwen local control completed all 16 items across a four-item batch and
  resume. Strict 10/16, normalized 11/16; every raw answer matched its
  existing Phase 2 subset. Unchanged native benchmark files are preserved.
- Thirty-two benchmark tests passed, including six new adapter tests for
  provider/identity errors, unknown metadata and interrupted requests.
  Eight statistics tests, compilation and all seven legacy case checks
  passed. Both saved reports and per-question files replayed byte for byte.
  The data-free fixture and the updated meeting commands passed.
- Final release notes and hosted handoff are in
  `docs/research/PHASE_4_EXECUTION.md`. Share the updated
  `docs/research/DECEMBER_8_RESEARCH_MEETING.md` runbook.
  Live hosted results remain blocked by the exact selected model pricing
  and unavailable authorization. Use an approved zero-price candidate and
  a new checkpoint when the selector configuration changes.
- Local checkpoints and saved scores are under
  `Sports Analytics/benchmarks/results/research-v1.3/`. Use
  `python -m benchmarks.research.routed_execution --help` from
  `Sports Analytics/` to replay or resume.

## Phase 3 checkpoint

- Verified the configured GitHub branches and draft PR #1. The current router
  ships on upstream `main` at `22c124b`. No newer router branch or fork was
  listed by the configured repository. Phase 3 continues from `7eba2c7`.
- Actual router command works with explicit labels and the checked-in
  470-record catalog snapshot. Local classifier checkpoints are absent.
  Hosted inference has no completed sports evaluation in this checkout.
- The selection bridge exercised 16 locked benchmark items. It obtained
  12 GLM-5.3 and 4 Claude Fable decisions, without hosted inference.
  The evaluator receipt bridge was tested using labeled fixtures.
- Final checks: 26 benchmark and router tests, 8 statistics tests, and all
  seven historical case checks passed. The fresh export installed
  requirements, ran the data-free fixture, scored real Phi predictions as
  external JSONL without third-party imports (85/120), and replayed JSON
  and CSV byte for byte. The Dec 8 demo commands passed with chart file
  presence checked instead of launching the viewer.
- Hardware provenance: historical Ollama logs identify Apple M5/Metal and
  16 GiB for three runs. The current machine is a MacBook Pro Mac17,2.
  The current OS build was not captured in the original runs.
- Read-only archive inventory verified 9,768 SportsDataverse file sizes,
  documented the other named archives, and retained the core four-source
  benchmark. No experiments were repeated and v1.0/v1.1 artifacts remain
  intact.
- The meeting packet and exact no-inference demo are in
  `docs/research/DECEMBER_8_RESEARCH_MEETING.md`. Future live routed
  scoring needs a supported executor, stable served model IDs and
  approved execution. Automatic labeling needs trained checkpoints.
- From `Sports Analytics/`, run
  `python -m benchmarks.research.router_bridge --help`.
  The selection run is saved locally in
  `benchmarks/results/research-v1.2/router/selection.json`.

## Phase 2 checkpoint

- Baseline verified against open draft PR #1 at `dcc4f2e`; original
  benchmark, predictions and v1.0 reports are preserved.
- Comparator selected before inference: Phi-3.5 Mini `phi3.5:3.8b`,
  3.82B Q4_0, MIT, 2.2 GB. This is the only new model download. Ollama
  listed only `qwen2.5:3b`, no active model, and 51 GiB of disk was free.
  Host memory reported by `memory_pressure -Q` was 16 GiB. Use one model
  at a time, 2,048 context, and the locked v1.0 prompt and settings.
- Independent reconstruction verified all 120 question/reference pairs and
  seven source snapshots used by the benchmark. No objective item errors were
  detected. The benchmark stays at the locked v1.0 fingerprint.
- Original Qwen replay reproduced 71/120 strict, byte-identical to the
  published evaluation, and 81/120 normalized. Twenty benchmark tests passed
  after adding normalization, verification, and paired comparison checks.
- Both matched runs completed 120 requests sequentially on Ollama 0.40.16.
  Qwen's fresh raw responses match the original 120/120 and scored 71/81
  strict/normalized. Phi scored 85/85. Both scored 32/32 lookup and 3/28
  multi-step. The exploratory Qwen arithmetic run is complete (2/28 final
  correct with only 7/28 valid arrays).
- Verified 21 benchmark tests, 8 statistics tests, compilation, legacy
  strict validation for seven cases, byte-identical aggregate replay, and the
  commands in the supervisor demo. The original result and router paths have
  no Phase 2 changes.
- Saved raw files and per-question scores are in
  `Sports Analytics/benchmarks/results/research-v1.1/`. The comparison,
  verification, original replay and exploratory aggregate are published
  under `docs/research/results/v1.1/`.
- Resume from `Sports Analytics/` and regenerate without inference:
  `python -m benchmarks.research compare --benchmark benchmarks/results/research-v1/benchmark
  --predictions benchmarks/results/research-v1.1/qwen/predictions.json
  benchmarks/results/research-v1.1/phi/predictions.json
  --out benchmarks/results/research-v1.1/replay` (one shell line).
  See `docs/research/RESULTS_V1_1.md` and `docs/research/DEMO.md` from the
  clone root. Partial predictions resume at the original output path.
  The additional evidence-ablation experiment was deferred.

## Release checkpoint

- Branch: `oles-data-evaluation-final-2026`, based on upstream
  `main` at `22c124b85e31f53c526ebf99a0fc2be1e2484fba`.
- Last verified implementation and results commit: `087a581`. For the latest
  committed release and remote tracking state, run `git log -1 --oneline`
  and `git status --short --branch`.
- Review: the feature branch was pushed and [draft PR #1](https://github.com/ak2433/SportsAI-ModelSelector/pull/1) was verified open.
- Status: eight source tables audited, 120 questions built, and the fixed
  experiment completed (71/120 correct). All raw predictions and
  per-question outputs are under `Sports Analytics/benchmarks/results/research-v1/`
  in this clone. Aggregate results and figures are tracked under
  `docs/research/results/v1.0/`.
- Verification: 14 benchmark tests and 8 statistics tests passed, historical
  strict validation passed on all seven cases, and `compileall` completed.
  A fresh virtual environment installed both pinned dependencies. The
  synthetic demo, build, score and report ran there; re-generated benchmark,
  aggregate JSON and CSV matched the recorded artifacts byte for byte.
- Acquisition: the two recorded acquisition PIDs no longer exist and the
  associated logs recorded completion. System-wide process enumeration
  remained unavailable. No acquisition jobs or model downloads were started.
- Limitations: one model, a small fixed evidence-assisted benchmark, unverified
  upstream retrieval dates, partial source metadata coverage, no Docker,
  and no measured monetary cost.
- Resume: from the clone, open `docs/research/README.md`. From
  `Sports Analytics/`, run `python -m benchmarks.research demo --out
  benchmarks/results/research-fixture`. For existing evidence, open
  `docs/research/RESULTS.md` from the repo root. Use a new prediction output
  file for an independent inference rerun. Keep the historical benchmarks and
  router workflows separate.

## Starting checkpoint

- Objective — data validation, fixed sports benchmark, deterministic evaluation, local experiments and handoff. Router and catalog are outside scope.
- Source checkout — `/Users/oles_spodin/Desktop/SportsAI-ModelSelector-team`. Release work uses a separate clone under this Codex chat's `work/SportsAI`. Feature branch `oles-data-evaluation-final-2026`.
- Starting base — remote `main` at `22c124b85e31f53c526ebf99a0fc2be1e2484fba`. Run `git log -1 --oneline` for the current checkpoint commit.
- Verified — GitHub viewer has WRITE, feature branch name was free, four local core Parquet datasets exist, Anaconda Python 3.12 has DuckDB and Matplotlib, and Ollama lists Qwen2.5 3B.
- Data discovery — original checkout's `datasets` directory. Keep processing local. The release code will accept that path explicitly.
- Acquisition — original checkout has untracked acquisition code and outputs. Process listing was sandbox-blocked. Preserve all acquisition activity and files. No downloads were started.
- Tests and generated outputs — discovery SQL and runtime listing executed. Formal tests and model evaluation pending.
- Next action — from this clone, implement and verify the Retrosheet data-to-score slice with the installed model before expanding.

## Retrosheet vertical slice

The baseball-only pilot generated four questions from Retrosheet and used Ollama
Qwen2.5 3B to answer all four. The evaluator scored 3/4 and the report command
produced tables and PNGs in the clone's ignored
`Sports Analytics/benchmarks/results/research-pilot/`. This was a pipeline check.
Earlier tests passed: 7 historical benchmark unittest cases and 8 statistics
pytest cases. Next, add the other three source queries and run the fixed
30-per-sport benchmark.

## Four-sport benchmark and fixed run

The 30-per-sport build and the second build produced byte-identical public and
private files. The full Qwen2.5 3B run attempted 120 items and scored 71/120.
It checkpointed predictions after each response. Raw predictions, private
references, per-question outputs, coverage audit and figures are locally
available in the clone's `Sports Analytics/benchmarks/results/research-v1/`.
Run metadata and the benchmark hash are in the local `evaluation.json`.
The core source audit completed for eight tables. It detected source-wide
Retrosheet, nflverse and StatsBomb flags. The tests passed 14 historical and
new benchmark checks. The legacy strict external validation passed with the
prior prepared inputs and a copy of the existing index, including 1,701
SPORTU videos. No new downloads were needed.

Resume from `Sports Analytics/`: run `python -m unittest discover -s benchmarks/tests -v`
and `python -m benchmarks.research --help`. Next, publish the aggregate
result package, methodology, reproducibility instructions and review handoff.
