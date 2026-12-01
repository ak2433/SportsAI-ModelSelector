# SportsAI repository reconciliation and review record

Fetched from the configured GitHub repository and verified December 1, 2026.
Shared main is `22c124b85e31f53c526ebf99a0fc2be1e2484fba`.
The remote contained the two named contribution branches and the legacy
sports-benchmark branch. No newer router commit appeared on fetched main.
The `Router-Tool/` and `jev-router-expirament/` trees are byte-identical
to main in the combined branch. Neither collaborator tree was edited.

## What changed before review

The original contribution tips conflicted in three shared files. Neither
contribution had a conflicting module, test, or research result.

| Conflict | Resolution |
| --- | --- |
| `.gitignore` | Identical dataset-local ignore file on both feature branches. Evaluation result rules remain in the root file. Verified that raw/processed data, OpenDota state, and benchmark outputs are ignored. |
| `README.md` | Acquisition discovery moved to the tracked dataset README. The evaluation entry remains in the root README. |
| `CODEX_PROGRESS.md` | Acquisition progress moved to its own research document. The evaluation checkpoint retains its root path. The combined branch records review progress at that path. |

The tested feature tips are `1817170` for acquisition and `c480fd3` for
evaluation. They both descend from their originally published tips. A merge
preview with each feature as the first parent succeeded and produced the
same tree, `6c6581605c04c8089d1bedc31d25914058371e6d`. A separate integration
branch composed both on fetched main. No shared branch was merged or rewritten.

Acquisition operates on source archives, integrity and restart state. The
evaluation reads the pinned normalized data and scores saved predictions.
Neither feature imports the other. The shared ignore file is identical and
applied once in the combined tree. The superseded acquisition runner is
preserved as inert text for provenance. It adds no runtime entry point.

## Clean-checkout results

The combined source was cloned into a clean directory and tested with a
new Python 3.12 virtual environment. The install consumed
`requirements_sports_data.txt`, `requirements-research.txt`, and
`benchmarks/requirements-benchmarks.txt`, plus pytest. `pip check` reported
no broken requirements. The tested environment resolved DuckDB 2.0.0,
PyArrow 18.1.0, Matplotlib 3.8.4, requests 2.34.2, and MCP 2.3.0.

| Check | Result |
| --- | --- |
| `python -S -m unittest discover -s 'Sports Analytics/datasets' -p 'test_*.py' -v` | 17 passed. |
| From analytics, `python -m unittest discover -s benchmarks/tests -v` | 32 passed, including actual prototype selection, mocked transport, score normalization, and restart handling. |
| From analytics, `python -m pytest -q stats/test_stats.py` | 8 passed. |
| From analytics, `python -m benchmarks.cli validate --strict-external --require-sportu-videos` | All seven historical cases passed with 1,701 SPORTU videos and zero validation warnings. Used the previously acquired inputs and a copy of the SQLite index. |
| Standard-library fixture and routed fixture with `python -S` | Both ran before attaching the existing benchmark corpus. |
| Acquisition `--list-sources`, `--status --source opendota`, and `--audit-local` | 84 registry rows, 10 adapters, 161 OpenDota pages and 16,100 match IDs. Current integrity JSON matched the published audit byte for byte. |
| `dataset_inventory.py` | All 9,768 selected asset entries and 27 local dataset directories. The full local JSONL and the published summary reproduced byte for byte. |
| `benchmarks.research build` and `verify` | Regenerated public and private benchmark files byte for byte. Independent verification passed all 120 questions and matched the published audit. |
| `benchmarks.research evaluate`, `compare`, `report`, and `analyze-arithmetic` | Original strict Qwen evaluation, normalized replay, matched comparison JSON/CSV, and arithmetic probe matched the saved artifacts. No model inference reran. |
| `router_bridge select` and `routed_execution summarize` | All 16 original decisions, prompt hashes, and selected IDs matched. The local control and blocked hosted preflight summaries matched the published Phase 4 files. |
| `compileall`, `git diff --check`, and clean working-tree check | Passed. Dataset and benchmark runtime files stayed ignored. |

The real evaluation replay used the original local Parquet snapshots and
prediction bundles. These controlled inputs remain outside Git. Fresh
checkouts can run the synthetic examples without datasets, credentials, or
Ollama. Optional automatic router classification still requires local
trained checkpoints, and live hosted scoring still requires an authorized
eligible backend. Neither condition blocks the independent software PRs.

## Publication hygiene and the original checkout

Scanned the complete contribution history relative to fetched main, covering
30 acquisition blobs and 100 evaluation blobs. Common private-key,
provider-token and credential-URL patterns produced zero matches.
Prohibited runtime/data path patterns and blobs above 1 MiB produced zero
matches. The largest addition is 120,793 bytes. Reviewed research artifacts
contain aggregate results, benchmark locks, sanitized metadata and plots.
Raw files, logs, generated references and predictions stay ignored.
This is a scoped review rather than a guarantee about every possible secret
or use right. The documented source terms still govern data redistribution.

All fourteen original Desktop untracked files matched their saved SHA-256
digests. The two source files are represented by the maintained diagnostic
runner and the exact, inert historical source. The other twelve files
remain local as diagnostics, manifests, or recovery state. The original
checkout and archives were read in place. Nothing was deleted there.

## Review and merge recommendation

Review and merge the acquisition PR first to establish the shared dataset
hygiene and acquisition documentation, then the evaluation PR. Both
orders produce the same combined tree against the tested main. There is no
runtime dependency dictating this order. Keep the PRs separate so the
science and operational changes can be reviewed independently. If main
moves, check compatibility against the new tip before merging. The
integration branch exists for verification and is outside the recommended
merge path.
