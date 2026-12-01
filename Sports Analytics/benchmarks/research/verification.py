"""Reconstruct locked v1.0 evidence and answers without the generator."""

from collections import Counter, defaultdict
from datetime import datetime
import re

from benchmarks.common import read_json, sha256_file, write_json

from .benchmark import digest
from .datasets import connect
from .runner import prompt

# These projections preserve source rows. Python performs the reductions below
# independently of the generator's SQL aggregations and template selection.
SOURCE = {
    "baseball": (
        "retrosheet", ("hits", "walks"),
        ("gameinfo", "gid", "date, gametype, hometeam, visteam"),
        ("plays", "gid", "pn, batteam, single, double, triple, hr, walk"),
    ),
    "american_football": (
        "nflverse", ("plays labeled pass", "plays labeled run"), None,
        ("plays", "game_id", "play_id, game_date, season, season_type, home_team, away_team, posteam, play_type"),
    ),
    "cricket": (
        "cricsheet", ("batter runs", "extra runs"),
        ("matches", "match_id", "date, match_type, teams"),
        ("deliveries", "match_id", 'inning, "over", ball, batting_team, runs_batter, runs_extras, runs_total'),
    ),
    "soccer": (
        "statsbomb", ("first-half shot events", "second-half shot events"),
        ("matches", "match_id", "match_date, competition_competition_name, home_team_home_team_id, away_team_away_team_id"),
        ("events", "match_id", "event_id, team_id, team_name, period, type_name"),
    ),
}
OPERATIONS = {
    "retrieval": ("easy", "numeric", r"What is the recorded count of (.+) for (.+)\?"),
    "calculation": ("medium", "numeric", r"What is the combined count of (.+) for both teams\?"),
    "filtering": ("medium", "choice", r"Which team recorded more (.+)\? Choose C if the counts are equal\."),
    "multi_step": ("hard", "numeric", r"For each team, subtract its number of (.+) from its number of (.+)\. What is the absolute difference between those two results\?"),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_rows(connection, root, origin, projection, match_ids):
    table, key, fields = projection
    path = root / origin / "processed" / f"{table}.parquet"
    cursor = connection.execute(
        f"SELECT {key}, {fields} FROM read_parquet(?) WHERE {key} IN (SELECT unnest(?))",
        [str(path), match_ids],
    )
    grouped = defaultdict(list)
    while batch := cursor.fetchmany(4096):
        for match_id, *values in batch:
            grouped[str(match_id)].append(values)
    return grouped


def reconstruct(sport, match_id, metadata, records):
    counts = defaultdict(lambda: [0, 0])
    keys = set()
    roster_by_period = set()
    if sport == "baseball":
        [[date, kind, home, away]] = metadata
        date = datetime.strptime(str(date), "%Y%m%d").date().isoformat()
        competition, roster = "MLB regular season", {home, away}
        require(kind == "regular", f"{match_id}: non-regular baseball game")
        for play, team, *flags in records:
            if team not in roster:
                continue
            require(play is not None and play not in keys and all(v in (0, 1) for v in flags)
                    and sum(flags[:4]) <= 1, f"{match_id}: invalid baseball event")
            keys.add(play)
            for flag in flags[:4]:
                counts[team][0] += flag
            counts[team][1] += flags[4]
    elif sport == "american_football":
        candidates = [row for row in records if row[-1] in ("pass", "run") and row[-2] in row[4:6]]
        dates_and_teams = {tuple(row[1:6]) for row in candidates}
        [(date, season, kind, home, away)] = dates_and_teams
        competition, roster = "NFL regular season", {home, away}
        require(2018 <= season <= 2024 and kind == "REG", f"{match_id}: out-of-scope NFL game")
        for play, _, _, _, _, _, team, kind in candidates:
            require(play is not None and play not in keys, f"{match_id}: repeated NFL play")
            keys.add(play)
            counts[team][kind == "run"] += 1
    elif sport == "cricket":
        [[date, kind, teams]] = metadata
        competition, roster = "T20, first two innings", set(teams.split(" | "))
        require(kind == "T20", f"{match_id}: non-T20 cricket match")
        for inning, over, ball, team, batter, extras, total in records:
            if inning not in (1, 2):
                continue
            key = (inning, over, ball)
            require(team in roster and key not in keys and 0 <= batter and 0 <= extras
                    and total - extras == batter, f"{match_id}: invalid cricket delivery")
            keys.add(key)
            roster_by_period.add((inning, team))
            counts[team][0] += total - extras
            counts[team][1] += extras
        require(len(roster_by_period) == 2 and {period for period, _ in roster_by_period} == {1, 2},
                f"{match_id}: expected two distinct innings")
    else:
        [[date, competition, home, away]] = metadata
        identities = defaultdict(set)
        for event, team_id, team, period, kind in records:
            if team_id not in (home, away) or period not in (1, 2):
                continue
            require(event and event not in keys and team, f"{match_id}: invalid soccer event")
            keys.add(event)
            identities[team_id].add(team)
            roster_by_period.add((period, team))
            values = counts[team]
            if kind == "Shot":
                values[period - 1] += 1
        require(set(identities) == {home, away} and all(len(x) == 1 for x in identities.values()),
                f"{match_id}: soccer event teams do not identify both clubs")
        roster = {next(iter(names)) for names in identities.values()}
        require(len(roster_by_period) == 4, f"{match_id}: incomplete regulation coverage")
    require(len(roster) == 2 and set(counts) == roster and None not in roster
            and "2018-01-01" <= date <= "2025-01-31"
            and (sport == "american_football" or date <= "2024-12-31"),
            f"{match_id}: unexpected participants or date")
    return date, competition, counts, len(keys)


def answer_from_question(question, metrics, counts):
    category = question["category"]
    difficulty, answer_type, pattern = OPERATIONS[category]
    match = re.fullmatch(pattern, question["question"])
    require(match and question["difficulty"] == difficulty, f"{question['id']}: wording or difficulty")
    if category == "multi_step":
        require(match.groups() == metrics[::-1], f"{question['id']}: conflicting metric order")
        first, second = zip(*counts.values())
        answer = abs((first[0] + second[1]) - (first[1] + second[0]))
    else:
        metric = metrics.index(match[1])
        ordered = sorted(counts)
        values = {team: counts[team][metric] for team in ordered}
        if category == "retrieval":
            answer = values[match[2]]
        elif category == "calculation":
            answer = sum(values.values())
        else:
            require(question.get("options") == dict(zip("ABC", [*ordered, "Equal counts"])),
                    f"{question['id']}: ambiguous options")
            winners = [i for i, value in enumerate(values.values()) if value == max(values.values())]
            answer = "C" if len(winners) == 2 else "AB"[winners[0]]
    require(("options" in question) == (answer_type == "choice"), f"{question['id']}: answer type mismatch")
    return answer, {"type": "choice"} if answer_type == "choice" else {"type": "numeric", "absolute_tolerance": 0}


def verify(benchmark, lock_file, data_root, out):
    public = read_json(benchmark / "questions.json")
    private = read_json(benchmark / "references.json")
    lock = read_json(lock_file)
    require(public["version"] == private["version"] == lock["version"] == "sportsai-structured-v1.0"
            and digest(public) == private["benchmark_sha256"] == lock["benchmark_sha256"]
            and sha256_file(benchmark / "questions.json") == lock["questions_file_sha256"]
            and sha256_file(benchmark / "references.json") == lock["references_file_sha256"]
            and public["snapshots"] == lock["snapshots"], "Benchmark artifacts differ from the v1.0 lock")
    for files in lock["snapshots"].values():
        for name, expected in files.items():
            require(sha256_file(data_root / name) == expected, f"Source snapshot differs: {name}")
    questions, labels = public["questions"], private["references"]
    references = {row["id"]: row for row in labels}
    require(len(questions) == len(labels) == len(references) == 120
            and len({row["id"] for row in questions}) == 120
            and len({(row["question"], row["evidence"]) for row in questions}) == 120
            and references.keys() == {row["id"] for row in questions}, "Incomplete or duplicate benchmark")
    require(Counter(q["sport"] for q in questions) == dict.fromkeys(SOURCE, 30), "Unexpected sport balance")
    summary = {"benchmark_sha256": digest(public), "checked": 0, "by_sport": {},
               "source_snapshots_verified": sum(len(x) for x in lock["snapshots"].values()),
               "objective_errors": 0, "prompt_reference_fields": 0}
    samples, sample_keys = [], set()
    with connect() as connection:
        for sport, (origin, metrics, meta_projection, projection) in SOURCE.items():
            selected = [q for q in questions if q["sport"] == sport]
            ids = [references[q["id"]]["provenance"]["match_id"] for q in selected]
            require(len(set(ids)) == 30, f"{sport}: duplicate match IDs")
            db_ids = list(map(int, ids)) if sport == "soccer" else ids
            metadata = read_rows(connection, data_root, origin, meta_projection, db_ids) if meta_projection else {}
            records = read_rows(connection, data_root, origin, projection, db_ids)
            for question, match_id in zip(selected, ids):
                ref = references[question["id"]]
                category = question["category"]
                require(question["id"] == f"{sport}-{match_id}-{category}" and ref["provenance"] == {
                    "source": origin, "match_id": match_id, "source_query": f"datasets.SOURCES[{sport!r}].query"
                }, f"{question['id']}: invalid provenance")
                date, competition, counts, events = reconstruct(sport, match_id, metadata.get(match_id), records[match_id])
                lines = [f"{competition}, {date} (source match ID {match_id})", "Team | " + " | ".join(metrics)]
                lines.extend(f"{team} | {a} | {b}" for team, (a, b) in sorted(counts.items()))
                require(question["evidence"].splitlines() == lines, f"{question['id']}: evidence differs from source")
                answer, rule = answer_from_question(question, metrics, counts)
                require(ref["answer"] == answer and type(ref["answer"]) is type(answer) and ref["rule"] == rule
                        and ref["scoreable"] is True, f"{question['id']}: incorrect reference")
                displayed = "Evidence:\n" + "\n".join(lines) + "\n\nQuestion: " + question["question"]
                if "options" in question:
                    displayed += "".join(f"\n{label}. {option}" for label, option in question["options"].items())
                require(prompt(question) == displayed and set(question) <= {
                    "id", "sport", "category", "difficulty", "question", "evidence", "options"
                }, f"{question['id']}: unexpected prompt content")
                summary["checked"] += 1
                if (sport, category) not in sample_keys:
                    sample_keys.add((sport, category))
                    samples.append({"id": question["id"], "question": question["question"],
                                    "evidence": question["evidence"], "expected": answer,
                                    "eligible_source_rows": events})
            summary["by_sport"][sport] = dict(Counter(q["category"] for q in selected))
    write_json(out / "verification.json", summary)
    write_json(out / "review_sample.json", samples)
    return summary
