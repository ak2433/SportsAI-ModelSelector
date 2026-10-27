# Multi-sport research datasets

All four sources are normalized to Parquet for experiments.

| Dataset | Sport | Main processed tables |
|---|---|---|
| Retrosheet | Baseball | gameinfo, teamstats, batting, pitching, fielding, plays, allplayers |
| nflverse | American football | plays |
| Cricsheet | Cricket | matches, deliveries |
| StatsBomb Open Data | Soccer | competitions, matches, events, lineups |

Each dataset has its own `download.py`, `prepare.py`, and README.

Raw and processed data are intentionally git-ignored. The repository should store the reproducible scripts, not the multi-GB downloaded data.
