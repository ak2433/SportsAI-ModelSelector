"""Audit input schemas, coverage and selected row integrity checks."""

from dataclasses import dataclass

from benchmarks.common import sha256_file, write_json

from .datasets import SOURCES, connect, open_tables

VERSION = "sportsai-parquet-audit-v1"
RETRO_DATE = "CAST(try_strptime(CAST(date AS VARCHAR), '%Y%m%d') AS DATE)"
INTEGER = ("BIGINT", "INTEGER")
NUMBER = (*INTEGER, "DOUBLE", "FLOAT")
TEXT = ("VARCHAR",)


@dataclass(frozen=True)
class Check:
    key: tuple[str, ...]
    fields: dict[str, tuple[str, ...]]
    date: str | None
    invalid: str
    parent: tuple[str, str] | None = None


SPECS = {
    "baseball": {
        "gameinfo": Check(
            ("gid",), {"gid": TEXT, "date": INTEGER, "season": INTEGER, "hometeam": TEXT,
                       "visteam": TEXT, "gametype": TEXT},
            RETRO_DATE, f"{RETRO_DATE} IS NULL OR season <> year({RETRO_DATE}) OR hometeam = visteam",
        ),
        "plays": Check(
            ("gid", "pn"), {"gid": TEXT, "pn": INTEGER, "date": INTEGER, "inning": INTEGER,
                            "batteam": TEXT, "single": INTEGER, "double": INTEGER,
                            "triple": INTEGER, "hr": INTEGER, "walk": INTEGER},
            RETRO_DATE,
            f"{RETRO_DATE} IS NULL OR inning < 1 OR pn < 1 OR "
            "single + double + triple + hr NOT BETWEEN 0 AND 1 OR "
            "least(single, double, triple, hr, walk) < 0 OR walk NOT BETWEEN 0 AND 1",
            ("gameinfo", "gid"),
        ),
    },
    "american_football": {
        "plays": Check(
            ("game_id", "play_id"), {"game_id": TEXT, "play_id": NUMBER, "game_date": TEXT,
                                    "season": INTEGER, "season_type": TEXT, "play_type": TEXT,
                                    "posteam": TEXT, "home_team": TEXT, "away_team": TEXT},
            "try_cast(game_date AS DATE)",
            "try_cast(game_date AS DATE) IS NULL OR season IS NULL OR play_id < 0 OR "
            "play_id <> trunc(play_id) OR home_team = away_team OR "
            "year(try_cast(game_date AS DATE)) - season NOT BETWEEN 0 AND 1 OR "
            "(posteam IS NOT NULL AND posteam NOT IN (home_team, away_team))",
        ),
    },
    "cricket": {
        "matches": Check(
            ("match_id",), {"match_id": TEXT, "date": TEXT, "match_type": TEXT, "teams": TEXT},
            "try_cast(date AS DATE)", "try_cast(date AS DATE) IS NULL OR "
            "length(string_split(teams, ' | ')) <> 2",
        ),
        "deliveries": Check(
            ("match_id", "inning", "over", "ball"),
            {"match_id": TEXT, "inning": INTEGER, "over": INTEGER, "ball": INTEGER, "batting_team": TEXT,
             "runs_batter": INTEGER, "runs_extras": INTEGER, "runs_total": INTEGER},
            None,
            'inning < 1 OR "over" < 0 OR ball < 1 OR least(runs_batter, runs_extras, runs_total) < 0 '
            "OR runs_total <> runs_batter + runs_extras",
            ("matches", "match_id"),
        ),
    },
    "soccer": {
        "matches": Check(
            ("match_id",), {"match_id": INTEGER, "match_date": TEXT,
                            "competition_competition_name": TEXT, "home_team_home_team_id": INTEGER,
                            "away_team_away_team_id": INTEGER, "home_score": INTEGER, "away_score": INTEGER},
            "try_cast(match_date AS DATE)",
            "try_cast(match_date AS DATE) IS NULL OR home_team_home_team_id = away_team_away_team_id "
            "OR least(home_score, away_score) < 0",
        ),
        "events": Check(
            ("match_id", "event_id"), {"match_id": INTEGER, "event_id": TEXT, "index": INTEGER,
                                      "period": INTEGER, "type_name": TEXT, "team_name": TEXT,
                                      "team_id": INTEGER},
            None, "period NOT BETWEEN 1 AND 5 OR index < 1 OR team_id < 1",
            ("matches", "match_id"),
        ),
        "lineups": Check(
            ("match_id", "team_id", "player_id"),
            {"match_id": INTEGER, "team_id": INTEGER, "player_id": INTEGER, "jersey_number": NUMBER},
            None, "least(team_id, player_id) < 1 OR jersey_number < 0",
            ("matches", "match_id"),
        ),
    },
}

LIMITATIONS = {
    "baseball": "Historical records include deduced play-by-play; missing or repeated keys and date anomalies are reported.",
    "american_football": "Administrative rows can lack a possession team or play type. The latest season is partial.",
    "cricket": "Coverage follows Cricsheet's released matches. Match date is the first listed date.",
    "soccer": "Open Data covers selected competitions. Event and lineup coverage depend on matches present locally.",
}


def identifier(name):
    return '"' + name.replace('"', '""') + '"'


def audit_table(connection, name, spec, has_parent):
    columns = {row[0]: row[1] for row in connection.execute(f"DESCRIBE {name}").fetchall()}
    missing = sorted(spec.fields.keys() - columns.keys())
    wrong = {field: columns[field] for field, allowed in spec.fields.items()
             if field in columns and columns[field] not in allowed}
    result = {"schema_columns": len(columns), "schema_missing": missing, "schema_wrong_types": wrong,
              "key": list(spec.key)}
    if missing or wrong:
        return {**result, "status": "schema_error"}
    null = " OR ".join(f"{identifier(key)} IS NULL" for key in spec.key)
    null_counts = [f"count(*) FILTER (WHERE {identifier(field)} IS NULL)" for field in spec.fields]
    fields = ["count(*)", f"count(*) FILTER (WHERE {null})",
              f"count(*) FILTER (WHERE {spec.invalid})", *null_counts]
    if spec.date:
        fields.extend([f"min({spec.date})", f"max({spec.date})"])
    if "season" in spec.fields:
        fields.extend(["min(season)", "max(season)"])
    total, null_keys, invalid, *extra = connection.execute(
        f"SELECT {', '.join(fields)} FROM {name}"
    ).fetchall()[0]
    key = ", ".join(identifier(key) for key in spec.key)
    unique, duplicates = connection.execute(f"""
        SELECT count(*), coalesce(sum(n - 1), 0)
        FROM (SELECT count(*) AS n FROM {name} WHERE NOT ({null}) GROUP BY {key})
        """).fetchall()[0]
    orphans = None
    if spec.parent and has_parent:
        parent, join_key = spec.parent
        join_key = identifier(join_key)
        orphans = connection.execute(
            f"SELECT count(*) FROM {name} c ANTI JOIN {parent} p USING ({join_key}) "
            f"WHERE c.{join_key} IS NOT NULL"
        ).fetchall()[0][0]
    null_stats = {field: {"count": count, "rate": count / total if total else None}
                  for field, count in zip(spec.fields, extra)}
    coverage = extra[len(spec.fields):]
    result.update(rows=total, missing_values=null_stats, null_key_rows=null_keys, unique_keys=unique,
                  duplicate_key_excess_rows=duplicates, invalid_constraint_rows=invalid,
                  orphan_rows=orphans, date_coverage=[v.isoformat() if v else None for v in coverage[:2]]
                  if spec.date else None, season_coverage=coverage[-2:] if "season" in spec.fields else None)
    result["status"] = "audited_with_flags" if not total or any(
        (null_keys, invalid, duplicates, orphans)
    ) else "audited"
    return result


def audit(root, out, sports):
    import duckdb

    datasets = {}
    for sport in sports:
        source = SOURCES[sport]
        specs = SPECS[sport]
        tables = {}
        with connect() as connection:
            for name, spec in specs.items():
                relative = f"{source.directory}/processed/{name}.parquet"
                path = root / relative
                if not path.is_file():
                    tables[name] = {"path": relative, "status": "missing"}
                    continue
                base = {"path": relative, "format": "parquet", "bytes": path.stat().st_size,
                        "sha256": sha256_file(path)}
                try:
                    open_tables(connection, root, source, [name])
                    has_parent = spec.parent and tables.get(spec.parent[0], {}).get("status") in {
                        "audited", "audited_with_flags"
                    }
                    tables[name] = {**base, **audit_table(connection, name, spec, has_parent)}
                except duckdb.Error as exc:
                    tables[name] = {**base, "status": "read_error", "error": str(exc)}
        datasets[sport] = {"source": source.directory, "source_url": source.url,
                           "terms_url": source.terms, "upstream_version": None,
                           "retrieved_on": None, "limitations": LIMITATIONS[sport], "tables": tables}
    manifest = {"schema_version": VERSION, "discovery": "--data-root/<source>/processed/<table>.parquet",
                "datasets": datasets}
    write_json(out / "data_manifest.json", manifest)
    lines = ["# Core source validation", "", "See the machine-readable manifest for schema details, "
             "null rates, hashes and per-table coverage. Counts of duplicate keys are additional rows "
             "beyond the first per non-null key. Dashes indicate an unavailable or inapplicable measure.", "",
             "| Source / table | Status | Rows | Date range | Null keys | Duplicate excess | Invalid | Orphans |",
             "| --- | --- | ---: | --- | ---: | ---: | ---: | ---: |"]
    for record in datasets.values():
        for name, table in record["tables"].items():
            period = table.get("date_coverage")
            dates = " to ".join(value or "—" for value in period) if period else "—"
            counts = ["—" if table.get(field) is None else f"{table[field]:,}"
                      for field in ("null_key_rows", "duplicate_key_excess_rows",
                                    "invalid_constraint_rows", "orphan_rows")]
            rows = "—" if table.get("rows") is None else f"{table['rows']:,}"
            lines.append(f"| {record['source']} / {name} | {table['status']} | {rows} | "
                         f"{dates} | {' | '.join(counts)} |")
    lines.extend(["", "## Coverage notes", ""])
    lines.extend(f"- **{record['source']}**. {record['limitations']}" for record in datasets.values())
    (out / "DATA_VALIDATION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return manifest
