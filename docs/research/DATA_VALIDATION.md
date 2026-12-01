# Core source validation

See the machine-readable manifest for schema details, null rates, hashes and per-table coverage. Counts of duplicate keys are additional rows beyond the first per non-null key. Dashes indicate an unavailable or inapplicable measure.

| Source / table | Status | Rows | Date range | Null keys | Duplicate excess | Invalid | Orphans |
| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |
| retrosheet / gameinfo | audited_with_flags | 226,221 | 1897-04-19 to 2025-11-01 | 0 | 0 | 7 | — |
| retrosheet / plays | audited_with_flags | 16,756,076 | 1903-09-12 to 2025-11-01 | 0 | 193 | 0 | 0 |
| nflverse / plays | audited_with_flags | 1,298,366 | 1999-09-12 to 2026-10-26 | 0 | 0 | 104 | — |
| cricsheet / matches | audited | 23,193 | 2001-12-19 to 2026-10-25 | 0 | 0 | 0 | — |
| cricsheet / deliveries | audited | 11,715,797 | — | 0 | 0 | 0 | 0 |
| statsbomb / matches | audited | 3,961 | 1958-06-24 to 2025-07-27 | 0 | 0 | 0 | — |
| statsbomb / events | audited_with_flags | 14,874,171 | — | 0 | 0 | 0 | 962,185 |
| statsbomb / lineups | audited_with_flags | 161,958 | — | 0 | 0 | 0 | 9,825 |

## Coverage notes

- **retrosheet**. Historical records include deduced play-by-play; missing or repeated keys and date anomalies are reported.
- **nflverse**. Administrative rows can lack a possession team or play type. The latest season is partial.
- **cricsheet**. Coverage follows Cricsheet's released matches. Match date is the first listed date.
- **statsbomb**. Open Data covers selected competitions. Event and lineup coverage depend on matches present locally.

Validation checked eight analysis-relevant tables. Cricsheet deliveries,
StatsBomb events and StatsBomb lineups inherit date coverage through their match
tables where the join succeeds. The manifests record null rates separately
from key and value constraints. For example, nflverse reports 43,651 null
play types (3.36%) and 64,410 null possession teams (4.96%).

- Retrosheet has 193 repeated `(gid, pn)` keys in excess of the first row over
  the full snapshot. A targeted query found no repeated keys during the
  2018–2024 benchmark window. Seven game-info records flagged date, season,
  or team consistency checks.
- nflverse spans seasons 1999–2026. The 104 constraint flags are counts of
  rows meeting one or more audit conditions. The selected games had no
  possession team outside the listed home and away teams.
- StatsBomb contains 962,185 event rows and 9,825 lineup rows without matching
  metadata in this local snapshot. The soccer benchmark joins events to
  match metadata and uses only two-team, two-period candidates.
- Normalized Parquet SHA-256 digests pin the snapshots. Upstream versions
  and retrieval dates were unverified for these exact normalized files.

See the [data manifest](results/v1.0/data_manifest.json) and
[source attribution](README.md#data-attribution).

The information used here was obtained free of charge from and is copyrighted
by Retrosheet. Interested parties may contact Retrosheet at "www.retrosheet.org".

Soccer source is StatsBomb Open Data. [Terms](https://github.com/statsbomb/open-data#terms--conditions).

![StatsBomb](assets/statsbomb-logo.png)
