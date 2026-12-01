# Project status audit

## Starting source and Git state

The original Desktop checkout was on local `main` at `ce40ae97`, with six untracked acquisition paths and no tracked edits in `git status --short --branch`. `git ls-remote` and a targeted fetch found upstream `main` three commits ahead at `22c124b8`, which places analytics in `Sports Analytics/` and routing in `Router-Tool/`. This release starts from that upstream commit in an isolated clone. Existing local files, branches and ignored data are read in place as needed. No AGENTS.md, project proposal, or earlier CODEX_PROGRESS.md was found in the targeted checks. No repository course identifier was verified.

## Verified present

DuckDB counted 16,756,076 Retrosheet plays, 1,298,366 nflverse records, 11,715,797 Cricsheet deliveries across 23,193 match rows, and 14,874,171 StatsBomb events across 3,961 match rows, with 161,958 lineup rows. Counts came from `SELECT count(*) FROM read_parquet(...)` against the original checkout's processed tables. Counts alone establish file presence and scale. Schema, coverage and consistency checks are a separate release step.

Git tracks the statistics toolkit, historical Cases 01–05, SPORTREASON, SPORTU, SQLite builder, MCP server, and historical evaluators. The original checkout also contains prepared external-case files. The SPORTREASON README specifies oracle evidence and a separate gate for a complete retrieval corpus. A targeted search found no saved historical Qwen artifact to cite. Earlier OpenRouter outputs are outside the fixed release experiment.

## Environment and constraints

`gh repo view --json viewerPermission` reported WRITE for the private repository. Git operations can use the authenticated CLI helper scoped to each command. `ollama list` showed only `qwen2.5:3b` (ID prefix `357c53fb659c`). Ollama server version was 0.40.16. The repository venv lacked core packages, while Anaconda Python 3.12.4 provided DuckDB 2.0.0 and Matplotlib 3.8.4. Docker executable was unavailable. Direct process listing was sandbox-blocked. Acquisition logs and summaries dated November 10–17 were present, with later acquisition completeness unverified. No acquisitions were restarted. Router, catalog and model rankings are outside this release scope.
