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
    "american_football": Source(
        "nflverse", "https://github.com/nflverse/nflverse-data/releases/tag/pbp",
        "https://github.com/nflverse/nflverse-data/blob/main/LICENSE.md",
        ("plays labeled pass", "plays labeled run"), ("plays",),
        """
        SELECT game_id, try_cast(game_date AS DATE), 'NFL regular season', posteam,
               count(*) FILTER (WHERE play_type = 'pass'),
               count(*) FILTER (WHERE play_type = 'run')
        FROM plays
        WHERE season BETWEEN 2018 AND 2024 AND season_type = 'REG'
          AND try_cast(game_date AS DATE) IS NOT NULL AND game_id IS NOT NULL
          AND posteam IN (home_team, away_team) AND play_type IN ('pass', 'run')
        GROUP BY ALL
        HAVING count(*) = count(DISTINCT play_id)
        """,
    ),
    "cricket": Source(
        "cricsheet", "https://cricsheet.org/downloads/", "https://cricsheet.org/licensing/",
        ("batter runs", "extra runs"), ("deliveries", "matches"),
        """
        WITH games AS (
          SELECT match_id, try_cast(date AS DATE) AS played, teams
          FROM matches WHERE match_type = 'T20' AND try_cast(date AS DATE)
          BETWEEN DATE '2018-01-01' AND DATE '2024-12-31'
          QUALIFY count(*) OVER (PARTITION BY match_id) = 1
        )
        SELECT d.match_id, g.played, 'T20, first two innings', d.batting_team,
               sum(runs_batter), sum(runs_extras)
        FROM deliveries d JOIN games g USING (match_id)
        WHERE d.inning IN (1, 2) AND list_contains(string_split(g.teams, ' | '), d.batting_team)
        GROUP BY ALL
        HAVING count(*) = count(DISTINCT (inning, "over", ball))
           AND count(*) = count(*) FILTER (WHERE runs_total = runs_batter + runs_extras
                                           AND runs_batter >= 0 AND runs_extras >= 0)
           AND count(DISTINCT inning) = 1
        """,
    ),
    "soccer": Source(
        "statsbomb", "https://github.com/statsbomb/open-data",
        "https://github.com/statsbomb/open-data#terms--conditions",
        ("first-half shot events", "second-half shot events"), ("events", "matches"),
        """
        WITH games AS (
          SELECT match_id, try_cast(match_date AS DATE) AS played, competition_competition_name,
                 home_team_home_team_id, away_team_away_team_id
          FROM matches WHERE try_cast(match_date AS DATE)
          BETWEEN DATE '2018-01-01' AND DATE '2024-12-31'
          QUALIFY count(*) OVER (PARTITION BY match_id) = 1
        )
        SELECT e.match_id, g.played, g.competition_competition_name, e.team_name,
               count(*) FILTER (WHERE type_name = 'Shot' AND period = 1),
               count(*) FILTER (WHERE type_name = 'Shot' AND period = 2)
        FROM events e JOIN games g USING (match_id)
        WHERE e.team_id IN (g.home_team_home_team_id, g.away_team_away_team_id)
          AND e.period IN (1, 2) AND e.team_name IS NOT NULL
          AND g.competition_competition_name IS NOT NULL
        GROUP BY ALL
        HAVING count(DISTINCT period) = 2 AND count(*) = count(DISTINCT event_id)
           AND count(DISTINCT team_id) = 1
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
