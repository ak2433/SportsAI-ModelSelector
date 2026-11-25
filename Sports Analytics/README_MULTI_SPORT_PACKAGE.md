# SportsAI multi-sport stats + data package

This is a drop-in contribution for the root of the SportsAI-ModelSelector repository.

## Included

- standardized statistics library + registry + tests
- Retrosheet baseball pipeline
- nflverse NFL pipeline
- Cricsheet cricket pipeline
- StatsBomb Open Data soccer pipeline
- common Parquet format
- cross-dataset catalog script
- starter deterministic experiment generator

## Install

```bash
python -m pip install -r requirements_sports_data.txt
python -m unittest stats/test_stats.py -v
```

## IMPORTANT BEFORE DOWNLOADING

Append `GITIGNORE_ADDITIONS.txt` to the repository's existing `.gitignore`.

## Download / prepare one or all datasets

Retrosheet:
```bash
python datasets/retrosheet/download.py
python datasets/retrosheet/prepare.py
```

nflverse:
```bash
python datasets/nflverse/download.py --start 1999 --end 2026
python datasets/nflverse/prepare.py
```

Cricsheet:
```bash
python datasets/cricsheet/download.py
python datasets/cricsheet/prepare.py
```

StatsBomb:
```bash
python datasets/statsbomb/download.py
python datasets/statsbomb/prepare.py
```

## Inspect all prepared datasets

```bash
python datasets/catalog.py
```

## Generate starter experiments

Example:
```bash
python experiments/generate_experiments.py \
  --table datasets/nflverse/processed/plays.parquet \
  --count 100
```

The downloaded data remains local. Commit the code and metadata only.
