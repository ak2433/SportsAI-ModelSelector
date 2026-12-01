# Project status audit

## Starting source and Git state

The original Desktop checkout was on local `main` at `ce40ae97`, with six untracked acquisition paths and no tracked edits in `git status --short --branch`. `git ls-remote` and a targeted fetch found upstream `main` three commits ahead at `22c124b8`, which places analytics in `Sports Analytics/` and routing in `Router-Tool/`. This release starts from that upstream commit in an isolated clone. Existing local files, branches and ignored data are read in place as needed. No AGENTS.md, project proposal, or earlier CODEX_PROGRESS.md was found in the targeted checks. No repository course identifier was verified.

## Verified present

DuckDB counted 16,756,076 Retrosheet plays, 1,298,366 nflverse records, 11,715,797 Cricsheet deliveries across 23,193 match rows, and 14,874,171 StatsBomb events across 3,961 match rows, with 161,958 lineup rows. Counts came from `SELECT count(*) FROM read_parquet(...)` against the original checkout's processed tables. Counts alone establish file presence and scale. Schema, coverage and consistency checks are a separate release step.

Git tracks the statistics toolkit, historical Cases 01–05, SPORTREASON, SPORTU, SQLite builder, MCP server, and historical evaluators. The original checkout also contains prepared external-case files. The SPORTREASON README specifies oracle evidence and a separate gate for a complete retrieval corpus. A targeted search found no saved historical Qwen artifact to cite. Earlier OpenRouter outputs are outside the fixed release experiment.

## Environment and constraints

`gh repo view --json viewerPermission` reported WRITE for the private repository. Git operations can use the authenticated CLI helper scoped to each command. `ollama list` showed only `qwen2.5:3b` (ID prefix `357c53fb659c`). Ollama server version was 0.40.16. The repository venv lacked core packages, while Anaconda Python 3.12.4 provided DuckDB 2.0.0 and Matplotlib 3.8.4. Docker executable was unavailable. Direct process listing was sandbox-blocked. Acquisition logs and summaries dated November 10–17 were present, with later acquisition completeness unverified. No acquisitions were restarted. Router, catalog and model rankings are outside this release scope.

## Additional checks

- Verified the source registry count directly from JSON. It has 84 entries
  across 65 sport identifiers. Registry membership describes sourcing
  coverage. Local validation is recorded separately.
- The locally saved SportsDataverse manifest has 9,111 rows. Its November 10
  long-run summary recorded 7,485 downloads, 1,487 existing entries and 139
  failures. The previously reported 9,768 checked and 1,972 new counts
  could not be reconciled to this artifact. The November 17 diagnostics
  report recorded successful OpenF1, TheSportsDB, MotoGP and IJF smoke tests,
  partial acquisition warnings, and HTTP 401 for NASCAR. Archery and other
  secondary-source output completeness was outside this release's four-source audit.
- Verified 3,000 local SPORTREASON reference rows and 1,867 scoreable SPORTU
  hard-MC rows from 10,973 upstream multiple-choice annotations. Legacy strict
  validation passed on all seven cases and counted 1,701 videos after using
  the prior prepared data and a sandbox-local copy of the existing index.
  An initial direct check of the old checkout hit SQLite write-access
  restrictions. The copied index allowed the same check to complete.
- Git tracks historical Docker Compose for a JEV routing experiment. No
  Docker run was possible on this machine. The research CLI ran directly
  against Ollama.
- The tracked OpenRouter history has one row. Previously described mock
  accuracy and Qwen pilot results lacked a verified artifact suitable for
  use here. The release evaluates a new real-model run with stored settings
  and outputs.
- Historical unit suites passed 7 benchmark and 8 statistics tests before
  development. The final research suite adds 7 checks. See the
  [release guide](README.md), [eight-table audit](DATA_VALIDATION.md) and
  [verified run](RESULTS.md).

The two saved acquisition PIDs returned “no such process” on a read-only
existence check. The November 17 log ends with its completion summary.
Whole-system process enumeration remained unavailable.

The historical `oles-sports-benchmarks` branch is already an ancestor of
the original local `main`, as verified by `git branch --contains`. The release
uses the newer GitHub base with that history included.
