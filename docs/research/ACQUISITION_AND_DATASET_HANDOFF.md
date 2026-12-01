# SportsAI acquisition, integrity, and dataset handoff

The acquisition workflow now has a read-only catalog and status interface,
source-specific checks, and a bounded one-session OpenF1 acquisition. OpenDota
resume is tested with an interrupted writer and a simulated rate limit. The
authorized real network checks were one Squiggle season and one OpenF1 metadata
record. The frozen 120-item benchmark was independently reverified against its
original source fingerprints. No model experiments were repeated.

## Integrity and coverage observed December 1, 2026

| Scope | Verification | Remaining boundary |
| --- | --- | --- |
| Squiggle | Recovered 1909 via the public season endpoint. Valid gzip and JSON, 94 unique completed games, 90 regular-season games and four finals, May 1 to October 2. Verified score arithmetic and compared the count with AFL Tables. The local Squiggle audit now parses all 132 files. | Only the 1909 season received game-level validation here. |
| Supplemental local gzip/JSON | Parsed all 24,792 compressed payloads in the existing scoped audit with zero flags after recovery. OpenF1 has 6,934; OpenDota 167; TheSportsDB 81; MotoGP 16,223; World Archery 754; IJF 501; Squiggle 132. | This check covers format validity. Archive coverage and domain semantics are separate. |
| OpenDota match pages | 161 sequential committed pages, 16,100 unique match IDs and exclusive resume cursor 8622024510. | Historical crawl stopped at HTTP 429. No live continuation was attempted. |
| SportsDataverse | All 9,768 selected paths from 290 release tags are present, exactly 15,397,658,708 bytes and all reported sizes match. Metadata census covers 27 populated local dataset directories (67,120 raw files and 16 processed files). | Schema/header checks sampled 621 assets. Aggregate bytes and presence do not establish usefulness of every row. |
| Four original core snapshots | All seven locked inputs reverified and all 120 questions independently reconstructed using the evaluation verifier. | Upstream updates require a separate snapshot and benchmark identity. |

The old corrupt Squiggle bytes are preserved outside the Desktop checkout in
the workspace's `work/SportsAI-research-scratch/squiggle-recovery/`. The
recovery receipt includes the backup name, upstream URL, timestamps and
SHA-256 digests. The backup digest was independently checked. All fourteen
original untracked files are unchanged. [Recovery receipt](squiggle_1909_recovery.json) ·
[Current integrity results](acquisition_integrity_after_recovery.json) ·
[Squiggle API documentation](https://api.squiggle.com.au/) ·
[AFL Tables season totals](https://afltables.com/afl/teams/allteams/seasons.html).

The older archive outcomes still apply. IJF, TheSportsDB and MotoGP are
partial. IFSC is a discovery snapshot. NASCAR recorded HTTP 401 and no mapped
files. The named tennis archive is absent. This continuation checked the
archives in place and retained them all.

## How to operate the system

From the acquisition branch root, use Python 3.12. The offline runner uses
the standard library. Network acquisition modes additionally use
`requests`. The inventory uses PyArrow for Parquet footers
(verified with 18.1.0). Live OpenDota locking requires POSIX.

```bash
D="$HOME/Desktop/SportsAI-ModelSelector-team/datasets"
RUNNER="Sports Analytics/datasets/acquire_remaining_verified.py"

python3.12 -S "$RUNNER" --list-sources
python3.12 -S "$RUNNER" --status --data-root "$D"
python3.12 -S "$RUNNER" --status --source opendota --data-root "$D"
python3.12 -S "$RUNNER" --audit-local --source squiggle --data-root "$D"
python3.12 -S "$RUNNER" --audit-local --data-root "$D"

python3.12 -m pip install requests pyarrow==18.1.0
python3.12 'Sports Analytics/datasets/dataset_inventory.py' --data-root "$D" \
  --assets-out /path/to/sportsdataverse-inventory.jsonl \
  --summary-out /path/to/dataset-inventory-summary.json
python3.12 -S -m unittest discover -s 'Sports Analytics/datasets' -p 'test_*.py'
```

`--audit-local` and `--status` leave the archive and diagnostics untouched.
Inventory output paths are chosen separately. `--verify` records a new
dated diagnostic run. It performs the local integrity checks. For scoped
validation or acquisition, repeat `--source` to select more than one adapter.
Verify exits 1 for detected integrity problems and 2 for setup or
invocation errors. Check counts when a directory is empty.

When acquisition is authorized, this command limits downloading to
one public historic OpenF1 session and its four lightweight endpoint tables.
Existing files pass a gzip/JSON check and are reused. A copied, pre-populated
Monaco fixture successfully exercised the full command while keeping the
original archive untouched. A separate public GET confirmed session 9523
is still returned by its documented endpoint.

```bash
python3.12 "$RUNNER" --run --source openf1 --openf1-session 9523 --data-root "$D"
```

For a future authorized OpenDota resume, read status first. Repeat the
same bounded command after a permitted interruption or expired cooldown.
This continuation exercised the command's behaviour using fixtures.

```bash
python3.12 -S "$RUNNER" --status --source opendota --data-root "$D"
python3.12 "$RUNNER" --run --source opendota --opendota-pages 1 --data-root "$D"
```

OpenDota verifies the sequence, payload IDs, cross-page ordering and
filename cursor of committed pages before contacting the API. A process
interruption after committing a page leaves that page intact and the next
attempt derives the cursor from disk. Duplicate, malformed, out-of-order
or missing pages block progress. The older checkpoint stays in place. New
state lives in `esports_dota2/metadata/opendota_resume_v2.json`, with a writer
lock and persisted `Retry-After` deadline. Diagnostic files from new runs
live in timestamped subdirectories. The newer SportsDataverse selection is
saved separately from the historical selected asset manifest.
Documented interruptions cover process failure. If a checkpoint is ahead
of the files after storage loss, the runner stops for manual reconciliation.

## Inventory method and limitations

[Dataset inventory summary](dataset_inventory_summary.json) records full
presence/size results and sampled metadata. The full local JSONL has one
record per selected path with sport, source, tag, type, file format, byte
length, filename-year hints, duplicate indicators, licensing note and
benchmark suitability. The deterministic sample is the first path per
sport/release/format group plus the three explicit NBA assets. It reads
Parquet footers, compressed CSV headers or bounded JSON metadata. Footer
statistics are observed where available. Filename years are hints.
Candidate data types and suitability are name-based triage.

There were 9,111 Parquet, 577 JSON and 80 CSV assets. The size/stem rule
flagged 536 possible overlap records. Hashing 591 sampled files with a
2 MiB per-file cap found five equal-content groups covering 13 assets.
Those results support a later human deduplication review. Preserve all
files because the sample does not establish which provider release or
version is the authoritative copy.

## Definitive dataset selection

| Category | Keep or use | Why and next prerequisite |
| --- | --- | --- |
| A · Core | Retrosheet, nflverse, Cricsheet, StatsBomb normalized Parquet | These are the locked benchmark inputs. Keep the snapshots and their provider notices. |
| B · NBA pilot | `espn_nba_schedules/nba_schedule_2024.parquet`, `espn_nba_team_boxscores/team_box_2024.parquet`, `espn_nba_pbp/play_by_play_2024.parquet` under the basketball SportsDataverse archive | 1,320 games share all three inputs, with 2,640 unique game/team rows and 614,447 unique game/event rows. Observed dates October 24, 2023 to June 17, 2024. Use the intersection for game totals or quarter-event counts, verify score reconciliation and season scope, then hold out games. Two schedule IDs are outside the join. |
| B · OpenF1 pilot | 2024 season index, Monaco race session 9523, `drivers`, `laps`, `pit`, `session_result` | Verified 20 driver rows, 1,237 unique driver/lap rows, 23 pit rows and 20 results. Twenty laps have missing durations. Start with positions, pit counts, or explicitly filtered lap-time questions. Pin units and out-lap handling. Hold out later sessions before evaluating generalization. |
| C · Supplemental | Squiggle, Jolpica, OpenDota, MotoGP, TheSportsDB and local MMA, badminton and powerlifting CSVs | Useful for targeted follow-up. Review coverage, stable identifiers and reuse terms before benchmark use. |
| D · Preserve | World Archery, IJF, fencing, and unselected SportsDataverse assets | Retain source snapshots for future focused research. Avoid re-downloading them for this release. |
| E · Restricted or deferred | NASCAR feed, missing tennis archive, credential-restricted endpoints and unverified bulk sources | Resolve access and terms only if a future task requires those sources. Retaining the registry entry does not imply local availability. |

[Dataset-selection manifest](dataset_selection.json) records exact pilot
files, checksums, expected schema scopes, acquisition paths, and categories
for all 84 registered sources and all 27 occupied local directories.
Neither pilot needs further acquisition today. A researcher with the
licensed snapshots can check exact hashes and reproduce the selection. A
fresh download can differ from the frozen bytes because provider assets
can change. Use the existing normalization and benchmark framework for a
future version with verified answers and stable held-out game/session IDs.
No new sports benchmark was added here.

## Licensing and research contribution

SportsDataverse's release repository declares CC BY 4.0. Keep attribution
and check the specific upstream provider and release before redistributing
ESPN-derived data, figures or excerpts. OpenF1's source code license and its
historical endpoint access are different from permissions on underlying
timing data. Keep timing payloads local until reuse terms are confirmed.
Public API access alone does not establish redistribution rights.
[SportsDataverse declaration](https://github.com/sportsdataverse/sportsdataverse-data/blob/main/DESCRIPTION) ·
[OpenF1 project and software license](https://github.com/br-g/openf1) ·
[OpenF1 historical access](https://openf1.org/auth.html).

For the core sources, retain [Retrosheet's required notice](https://www.retrosheet.org/notice.txt),
[nflverse licensing](https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md),
[Cricsheet licensing](https://cricsheet.org/licensing/) and
[StatsBomb's attribution requirements](https://github.com/statsbomb/open-data#terms--conditions).
Git carries code, aggregate inventories, schema metadata, audit hashes
and selection rules. Raw data, local diagnostics and credentials stayed local.

The contribution is reusable acquisition verification and dataset selection:
a targeted historical repair, validated restarts, a reproducible archive
census, and two specific next-study scopes grounded in observed data.
Codex assisted with implementation, fixtures, integrity checks and writing.
Tony's model-selector files and the evaluation branch were left unchanged.
[Updated fourteen-file cleanup review](ORIGINAL_ACQUISITION_AUDIT.md).
