"""Read local normalized Parquet with bounded DuckDB queries."""

from dataclasses import dataclass
from pathlib import Path

from benchmarks.common import sha256_file


@dataclass(frozen=True)
class Source:
    directory: str
    url: str
    terms: str
    metrics: tuple[str, str]
    files: tuple[str, ...]
    query: str


# Queries return one row per team and match: ID, date, competition, team, metrics.
SOURCES = {
    "baseball": Source(
        "retrosheet", "https://www.retrosheet.org/downloads/csvdownloads.html",
        "https://www.retrosheet.org/notice.txt",
        ("hits", "walks"), ("plays", "gameinfo"),
        """
        WITH games AS (
          SELECT gid, CAST(try_strptime(CAST(date AS VARCHAR), '%Y%m%d') AS DATE) AS played, hometeam, visteam
          FROM gameinfo WHERE gametype = 'regular' AND CAST(try_strptime(CAST(date AS VARCHAR), '%Y%m%d') AS DATE)
          BETWEEN DATE '2018-01-01' AND DATE '2024-12-31'
          QUALIFY count(*) OVER (PARTITION BY gid) = 1
        )
        SELECT p.gid, g.played, 'MLB regular season', p.batteam,
               sum(single + double + triple + hr), sum(walk)
        FROM plays p JOIN games g USING (gid)
        WHERE p.batteam IN (g.hometeam, g.visteam)
        GROUP BY ALL
        HAVING count(*) = count(single + double + triple + hr)
           AND count(*) = count(walk)
        """,
    ),
}


def connect():
    import duckdb

    return duckdb.connect(config={"memory_limit": "768MB", "threads": 2})


def open_tables(connection, root: Path, source: Source, files=None):
    for name in source.files if files is None else files:
        path = root / source.directory / "processed" / f"{name}.parquet"
        if not path.is_file():
            raise ValueError(f"Missing normalized Parquet: {path}")
        connection.read_parquet(str(path)).create_view(name, replace=True)


def snapshot(root: Path, source: Source):
    return {
        f"{source.directory}/processed/{name}.parquet": sha256_file(
            root / source.directory / "processed" / f"{name}.parquet"
        )
        for name in source.files
    }
