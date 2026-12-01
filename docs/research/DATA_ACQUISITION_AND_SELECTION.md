# Sports data acquisition and selection

Read-only inventory of the available phase-one archive and manifests,
checked December 1, 2026. The registry lists **84 sources across 65 sport
families**. A registry row establishes discovery and registration. The
archive checks below establish separate acquisition and validation stages.

## Actively used datasets

| Source | Verified processed records | Processed Parquet files and logical bytes | Allocated raw + processed directory, GiB |
| --- | --- | ---: | ---: |
| Retrosheet | 16,756,076 plays and 226,221 game-info rows | 9 / 542,730,647 | 11.38 |
| nflverse | 1,298,366 play-by-play rows | 1 / 313,662,027 | 0.75 |
| Cricsheet | 11,715,797 deliveries and 23,193 matches | 2 / 37,896,498 | 3.97 |
| StatsBomb | 14,874,171 events, 3,961 matches, and 161,958 lineups | 4 / 719,000,279 | 17.27 |
| Total storage measured | Four source directories | 16 / 1,613,289,451 | 33.37 |

These sources were discovered, registered, acquired, normalized and audited.
Dataset-backed analytics use their normalized tables through DuckDB. The
120-item benchmark uses seven of the local Parquet files. Lineups were
validated separately. The general statistics toolkit supplies statistical
utilities, while the benchmark computes evidence directly through source
queries. Phase 2 independently tied every benchmark item to the pinned
snapshots. See table coverage and key/metadata anomalies in the
[source validation report](DATA_VALIDATION.md).

## Supplemental archives

| Source | Observed access and acquisition | Local files / logical bytes | Verification and current role |
| --- | --- | ---: | --- |
| SportsDataverse | November 17 run checked 9,768 selected assets, 1,972 new and 7,796 already present. No failed assets in that pass. | 9,768 / 15,397,658,708 | All selected destinations exist. All released size values matched. Basketball 6,379, American football 2,065, ice hockey 673, baseball 599 and softball 52. Schema and content validity are unverified. |
| World Archery | Public smoke test passed. The acquisition phase reported 745 competitions. | 754 / 880,403 | Post-run check parsed 754 compressed JSON files. Federation coverage and analytical schema are unverified. |
| International Judo Federation | Public smoke test found 1,100 competition IDs. Acquisition archived the list and categories for up to 500. The deeper contest crawl was intentionally left partial. | 501 / 144,476 | Post-run compressed JSON parsing passed. No bout-level normalization verified. |
| TheSportsDB | Public smoke test passed. Free endpoint result limits constrain the archive. | 81 / 85,606 across seven sport directories | November verification parsed the 31-file rugby-union subset. The other 50 files were checked for presence only in this audit. |
| OpenF1 | Public smoke test passed and the logged selected sweep covered 495 sessions. | 6,934 / 44,158,130 | All 6,934 compressed JSON files passed the earlier format check. Coverage, joins and analytical semantics still need validation. |
| MotoGP | Public smoke test passed, with 78 seasons seen. The partial run reported 537 request/schema failures, including excluded test sessions. | 16,223 / 47,953,544 | The prior format check parsed 16,223 compressed JSON files. Format parsing does not resolve request gaps. |
| NASCAR feed | This endpoint returned HTTP 401 in the archived smoke test. Acquisition was skipped. | 0 / 0 under the selected feed path | Restricted in the checked run. Access and terms would need to be established before planning around this feed. |

The named supplemental archives have no verified normalized source-specific
analytics or inclusion in the locked sports benchmark. Some are suitable
inputs for future projects after source terms and schema checks. No files
were moved, deleted, compressed or downloaded for this inventory.

The earlier 9,111-row SportsDataverse manifest covers a November 10 batch.
The November 17 acquisition evidence reconciles the previously reported
9,768 checked and 1,972 new. Its 6,521-file post-check only covered the
basketball path at that time. This audit stats every destination in the
later selected manifest across all five sports, so the scope differs.
TheSportsDB's post-check similarly sampled only the rugby-union directory.

## Selection for next semester

1. **Core active.** Keep the four audited sources as the reproducibility
   backbone. Their metadata, stable IDs and deterministic answer derivation
   already support the benchmark.
2. **High-priority expansion.** Pilot a narrow SportsDataverse basketball
   schema and a small OpenF1 session slice. Basketball adds a distinct major
   sport and OpenF1 provides a compact, already acquired time-series
   candidate. Start with terms, coverage, quality checks and a specific
   evaluation design.
3. **Optional.** Use MotoGP for motorsport-specific research after mapping
   failures. Use TheSportsDB as discovery metadata or a cross-reference
   after confirming coverage and terms.
4. **Preserve.** Retain World Archery, IJF, and remaining SportsDataverse
   archives for later specialist questions. Current coverage is sufficient
   to scope work and uneven for benchmark construction.
5. **Low priority or restricted.** Defer expansion through the sampled
   NASCAR feed until the access issue and acceptable terms are resolved.
   Additional registry rows are discovery leads rather than storage targets.

Counts use metadata-only checks against the original
`acquisition_state/sportsdataverse_selected_assets.json`, scoped
source directories, `du -sk` for the four core directories, and
`acquisition_diagnostics/summary.json` for historical format checks. Bytes
are logical file sizes except for the explicitly allocated core-directory
column. These scopes do not measure whole data-lake storage.

[Machine-readable inventory](results/v1.2/data_inventory.json).
