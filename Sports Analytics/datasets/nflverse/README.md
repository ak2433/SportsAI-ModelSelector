# nflverse
Official release repository: https://github.com/nflverse/nflverse-data

Run:
```bash
python datasets/nflverse/download.py --start 1999 --end 2026
python datasets/nflverse/prepare.py
```
The source files are already Parquet. `prepare.py` combines seasons into one unioned Parquet table.
