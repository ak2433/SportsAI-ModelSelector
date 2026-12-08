# Original SportsAI acquisition work audit

Audited December 1, 2026. The original Desktop checkout was on `main` at
`22c124b85e31f53c526ebf99a0fc2be1e2484fba`, matching upstream. Git showed
14 untracked files and no staged or tracked changes. The repository reorganization moved the tracked analytics tree under
`Sports Analytics/`. The original local archives and untracked runners
remain under the legacy root `datasets/`. The scoped directory used about
49 GiB allocated. No acquisition, live smoke test or data modification
was performed during this audit.

The two recorded acquisition PIDs returned “no such process” and both
historical logs contain finish markers. Whole-system process enumeration
was denied by the sandbox, so this establishes that those recorded PIDs
were inactive.

## File-level decisions

Paths below are relative to the original checkout. All sizes are exact
bytes and all 14 were untracked. An offline scan found no common
private-key, provider-token or credential-bearing query patterns. It
did find workstation paths in the indicated diagnostics, and automated
screening cannot prove the absence of secrets. Only reviewed source,
tests and sanitized aggregates were published.

| Original path | Bytes | Type and purpose | Completion and verification | Duplicate or overlap | Decision |
| --- | ---: | --- | --- | --- | --- |
| `datasets/acquire_long_run.py` | 21,811 | Source for the first SportsDataverse, OpenF1, Squiggle and OpenDota batch | Compiles. Historical run finished with failures or partial coverage. Live rerun skipped. | The newer runner covers all four jobs. Older logic retains historical value. | **D** Archive locally as the historical implementation. |
| `datasets/acquire_remaining_verified.py` | 58,379 | Expanded source and diagnostics runner | Original compiles. Fixed copy passed six offline tests and the real local archive inventory. Live rerun skipped. | Overlaps the older runner; complements the tracked registry and core downloaders. | **B** Finish and commit the repaired copy. |
| `datasets/acquisition_diagnostics/events.jsonl` | 24,548 | Generated append-order acquisition diagnostics | 81 records parsed; contents match the JSON summary results. | Repeated in summary JSON. Retains a convenient event stream. Contains a workstation path. | **C** Keep locally. |
| `datasets/acquisition_diagnostics/manifest_adapter_coverage.json` | 6,841 | Generated classification of manifest providers | 50 classifications parsed; zero unknown. Coverage describes adapter handling. | Reproducible from the manifest and classifier mapping in the newer runner. | **D** Preserve the historical mapping locally. |
| `datasets/acquisition_diagnostics/summary.csv` | 14,251 | Generated flattened summary | 81 CSV rows parsed. | Derived from JSON, with less detail and a workstation path. | **E** Candidate for later removal after confirming the JSON archive. |
| `datasets/acquisition_diagnostics/summary.json` | 32,477 | Generated structured results, counts and metadata | 81 results parsed and reconciled to events. Documents partial and failed work. | Includes the event stream plus structured context. Contains workstation paths. | **C** Keep the authoritative machine-readable diagnostic locally. |
| `datasets/acquisition_diagnostics/summary.md` | 9,670 | Generated human-readable digest | Spot-checked against JSON totals and failure rows. | Derived from JSON; includes a workstation path. | **E** Candidate for later removal after confirming the JSON archive. |
| `datasets/acquisition_state/long_run_summary.json` | 406 | Generated results of first batch | Parsed. Reports 139 SportsDataverse failures. Conflicting trailing stdout totals remain unresolved. | Prior-run snapshot with a different scope from the newer summary. | **D** Archive locally. |
| `datasets/acquisition_state/sportsdataverse_manifest.json` | 2,529,735 | Generated earlier selection list | Parsed 9,111 distinct keys. The old job did not fetch all selected entries successfully. | Shares 9,101 keys with the newer list, with ten earlier-only keys. | **D** Preserve as the earlier selection snapshot. |
| `datasets/acquisition_state/sportsdataverse_selected_assets.json` | 2,701,852 | Generated newer release-asset list and byte lengths | 9,768 distinct destinations exist and match their listed lengths. Format and license checks remain separate. | Has 667 newer-only keys. It is an input to archive verification. | **C** Keep locally for exact recovery. Share sanitized counts. |
| `datasets/download_logs/acquire_remaining_verified.pid` | 6 | Generated PID marker for newer runner | Recorded process has exited. | Stale marker. | **E** Candidate for later removal if a future run is inactive. |
| `datasets/download_logs/long_run.out` | 75,400 | Generated first-run stdout with potentially interleaved or stale accumulated output | Contains two finish blocks with different counters: 4,335 vs 4,225 OpenF1 downloads and 7,485 vs 7,963 SportsDataverse downloads. | Some results are duplicated in the first JSON summary. Keeps evidence of conflicting counts. | **D** Preserve locally. |
| `datasets/download_logs/long_run.pid` | 6 | Generated PID marker for older runner | Recorded process has exited. | Stale marker. | **E** Candidate for later removal if a future run is inactive. |
| `datasets/esports_dota2/metadata/opendota_cursor.json` | 113 | Generated pagination checkpoint | Valid JSON. Archive has 161 pages and 16,100 distinct match IDs; recorded cursor matches the lowest ID. | Operational state. Retains progress for a future continuation after rate limits. | **C** Keep locally with its pages. |

**A** keep and commit · **B** finish and commit · **C** keep locally ·
**D** preserve as archive · **E** potential later removal. No E file was
deleted. The older script remains untouched.

## What actually completed

The newer recorded run finished November 17. “Closed” below refers to
the recorded scope. Current checks use existing local files only.

| Source | Verified outcome |
| --- | --- |
| SportsDataverse | The latest sweep recorded 1,972 downloaded and 7,796 present with zero failures. Independently verified all 9,768 selected assets, 15,397,658,708 logical bytes, and all listed byte lengths. This is presence and size verification rather than content or licensing validation. |
| OpenF1 | Latest run recorded 495 sessions, 2,300 downloads and 4,630 existing endpoint files in the selected sweep. All 6,934 local gzip/JSON files, including session indexes, parsed. Heavy telemetry was deliberately excluded. |
| World Archery | The recorded competition and medallist scope finished. All 754 gzip/JSON files parsed. |
| Squiggle | The old run saved AFL data, but the newer resume claimed success while skipping a corrupt archive. Current verification found one corrupt file among 132. The preserved path is `australian_rules/raw/squiggle/games/1909.json.gz`. |
| OpenDota | Crawl stopped at HTTP 429 after adding 119 pages in the later run. All 167 gzip/JSON files parsed. The 161 match pages contain 16,100 unique match IDs, with no repeats in this archive and a matching cursor. Coverage remains partial. |
| IJF | Partial by design. Competition index plus up to 500 category snapshots. All 501 local gzip/JSON files parsed. |
| TheSportsDB | Partial due to endpoint result limits. The old verifier counted 31 rugby-union files. The new audit parsed all 81 gzip/JSON files across seven sports. |
| MotoGP | Partial. Logs reported 537 request or schema failures. All 16,223 local gzip/JSON files parsed; this does not resolve missing records. |
| NASCAR | Historical HTTP 401. Acquisition was skipped and no files exist at the checked adapter path. |
| IFSC | Two discovery outputs. No collected competition dataset or gzip/JSON payload was verified. |
| Existing CSV archives | Current counts agree with the older check for MMA (6), badminton (6), powerlifting (1), Jolpica F1 (18) and fencing (12). The named tennis archive path still contains zero CSVs. |
| Deferred | No work launched for the large CS2 archive or the unimplemented Taekwondo, WEC and modern-pentathlon adapters. The FIS XML registry entry requires semantic review. |

The scoped audit parsed 24,792 gzip/JSON files and found one invalid
file. The selected SportsDataverse files were checked by byte length
without reading their contents. The two manifest versions overlap
substantially. No whole-archive content deduplication was attempted and
no data is proposed for deletion. [Sanitized inventory](acquisition_archive_inventory.json).

## What changed and how to reproduce the check

The repaired copy follows the reorganized analytics tree and requires an
explicit mode. `--audit-local` is read-only, writes JSON to stdout, and
works with Python 3.12's standard library. It checks all scoped
TheSportsDB folders, records actual SportsDataverse presence and byte
length across sports, and separates gzip/JSON validity from missing
or corrupt data. The archive and runtime paths are Git-ignored.

```bash
python3.12 -S 'Sports Analytics/datasets/acquire_remaining_verified.py' \
  --audit-local --data-root "$HOME/Desktop/SportsAI-ModelSelector-team/datasets"
python3.12 -S -m unittest discover -s 'Sports Analytics/datasets' \
  -p 'test_acquire_remaining_verified.py' -v
```

The original archive is expected to produce exit 1 with the known Squiggle
integrity flag. Exit 0 means no scoped discrepancy was detected. Review
coverage counts for empty or missing inputs. Exit 2 means invocation or
audit error. The live modes use `requests` and are outside this verification.
Their output paths are inside the dedicated clone's analytics data tree.
The alternate data root is for read-only audit. Pointing a live
run at a fresh checkout may acquire data again.

The fixed Squiggle and OpenF1 session paths now preserve corrupt files and
stop their source rather than ignoring or removing them. The
SportsDataverse worker tally reconciles all submitted assets when the disk
floor is reached. Legacy PID preflight checks both known files and blocks
when a recorded live process cannot be identified. This does not serialize
all possible calls. Future live runs should use one writer per archive.

SportsDataverse can skip matching-length files on resume. OpenF1 and most
incremental feeds use existing files and atomic saves. OpenDota's current
pages and checkpoint agree, but page output and cursor updates are separate
writes and its rate limit is unresolved. The next bounded recovery work
is to preserve and explicitly repair the single Squiggle season, then
review OpenDota rate limits and restart behavior before an authorized
continuation. No raw archives or diagnostics are needed on GitHub.

## Relationship to the evaluation release

The evaluation release at `67e03f1cfbf84ec41437145808d94700b2d661ca` has
no runtime imports of either acquisition script. Its locked 120 questions
use Retrosheet, nflverse, Cricsheet and StatsBomb Open Data Parquet. The
tracked core acquisition scripts and source registry already support that
work. The supplemental archives provide future research inputs and
acquisition history; they do not supply the locked benchmark evidence.
The dedicated acquisition branch is based on upstream main and contains
no evaluation or router modifications. Any future integration can reuse
the offline inventory and adopt supplemental sources with explicit
coverage, schema and license checks.

## Updated cleanup decision after the continuation

The original Desktop checkout still contains the same fourteen files with
identical byte digests. The dedicated branch now includes the repaired runner
at `Sports Analytics/datasets/acquire_remaining_verified.py`, tests, the
dataset inventory and selection, and an audit of the successful Squiggle
recovery. The original six-digit PID marker files still describe past jobs.
The raw Squiggle season is outside the fourteen-file group. Its corrupt
bytes were separately retained and its replacement verified.

| Decision | Exact originals to retain or eventually review |
| --- | --- |
| Committed replacement | `datasets/acquire_remaining_verified.py` is represented by the maintained branch copy. Keep the original during the handoff because the archived source is still useful for comparing prior execution. |
| Preserve local recovery records | `datasets/acquisition_diagnostics/events.jsonl`, `datasets/acquisition_diagnostics/summary.json`, `datasets/acquisition_state/sportsdataverse_selected_assets.json`, `datasets/esports_dota2/metadata/opendota_cursor.json`. Preserve the cursor together with its raw pages. |
| Preserve historical archive | `datasets/acquire_long_run.py`, `datasets/acquisition_diagnostics/manifest_adapter_coverage.json`, `datasets/acquisition_state/long_run_summary.json`, `datasets/acquisition_state/sportsdataverse_manifest.json`, `datasets/download_logs/long_run.out`. The manifest overlap and conflicting stdout totals retain research provenance. |
| Four candidates for later removal | `datasets/acquisition_diagnostics/summary.csv` and `datasets/acquisition_diagnostics/summary.md` only after confirming the retained JSON and event log; `datasets/download_logs/acquire_remaining_verified.pid` and `datasets/download_logs/long_run.pid` only after checking that neither currently identifies an active job. The diagnostic views are reproducible, and stale PIDs are operational markers. No deletion is authorized or executed here. |

[Current acquisition handoff and selection](ACQUISITION_AND_DATASET_HANDOFF.md).

## Integration preservation

The [historical runner snapshot](archive/README.md) is an exact, inert
archive of `datasets/acquire_long_run.py`. The maintained script represents
the only other original source file. The fourteen original paths remain
untouched. Generated logs, data and recovery state are left locally.
