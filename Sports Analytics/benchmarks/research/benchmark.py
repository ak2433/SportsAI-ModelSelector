"""Generate fixed, evidence-assisted questions and private references."""

from collections import defaultdict
from hashlib import sha256
import json

from benchmarks.common import write_json

from .datasets import SOURCES, connect, open_tables, snapshot

VERSION = "sportsai-structured-v1.0"
SEED = 4900
CATEGORIES = ("retrieval", "calculation", "filtering", "multi_step")
DIFFICULTY = ("easy", "medium", "medium", "hard")
PUBLIC_FIELDS = {"id", "sport", "category", "difficulty", "question", "evidence", "options"}


def digest(value):
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def create_questions(sport, rows, metrics, seed, limit):
    matches = defaultdict(list)
    for match_id, date, competition, team, first, second in rows:
        matches[(str(match_id), str(date), competition)].append((team, first, second))
    candidates = sorted(matches, key=lambda key: (digest([seed, sport, key]), key))
    questions, references = [], []
    for match in candidates:
        teams = sorted(matches[match])
        if len(teams) != 2 or teams[0][0] == teams[1][0]:
            continue
        if any(value is None or value < 0 for _, *values in teams for value in values):
            continue
        match_id, date, competition = match
        ordinal = len(questions)
        category = ordinal % len(CATEGORIES)
        metric = (ordinal // len(CATEGORIES)) % 2
        team_index = (ordinal // (2 * len(CATEGORIES))) % 2
        names = [team for team, _, _ in teams]
        values = [row[metric + 1] for row in teams]
        label = metrics[metric]
        options = None
        if category == 0:
            question = f"What is the recorded count of {label} for {names[team_index]}?"
            answer = int(values[team_index])
        elif category == 1:
            question = f"What is the combined count of {label} for both teams?"
            answer = int(sum(values))
        elif category == 2:
            question = f"Which team recorded more {label}? Choose C if the counts are equal."
            options = dict(zip("ABC", [*names, "Equal counts"]))
            answer = "C" if values[0] == values[1] else ("A" if values[0] > values[1] else "B")
        else:
            question = (
                f"For each team, subtract its number of {metrics[1]} from its number of "
                f"{metrics[0]}. What is the absolute difference between those two results?"
            )
            answer = abs(int((teams[0][1] - teams[0][2]) - (teams[1][1] - teams[1][2])))
        question_id = f"{sport}-{match_id}-{CATEGORIES[category]}"
        evidence = f"{competition}, {date} (source match ID {match_id})\n"
        evidence += "Team | " + " | ".join(metrics)
        for team, first, second in teams:
            evidence += f"\n{team} | {int(first)} | {int(second)}"
        public = {
            "id": question_id, "sport": sport, "category": CATEGORIES[category],
            "difficulty": DIFFICULTY[category], "question": question, "evidence": evidence,
        }
        if options:
            public["options"] = options
        questions.append(public)
        rule = {"type": "choice"} if options else {"type": "numeric", "absolute_tolerance": 0}
        references.append({
            "id": question_id, "answer": answer, "rule": rule, "scoreable": True,
            "provenance": {"source": SOURCES[sport].directory, "match_id": match_id,
                           "source_query": f"datasets.SOURCES[{sport!r}].query"},
        })
        if len(questions) == limit:
            break
    return questions, references


def write_benchmark(out, questions, references, metadata):
    public = {**metadata, "questions": questions}
    reference = {"version": metadata["version"], "benchmark_sha256": digest(public),
                 "references": references}
    write_json(out / "questions.json", public)
    write_json(out / "references.json", reference)
    return public, reference


def build(root, out, sports, limit=30, seed=SEED):
    public, private, snapshots, counts = [], [], {}, {}
    for sport in sports:
        source = SOURCES[sport]
        hashes = snapshot(root, source)
        with connect() as connection:
            open_tables(connection, root, source)
            questions, references = create_questions(
                sport, connection.execute(source.query).fetchall(), source.metrics, seed, limit
            )
        if not questions:
            raise ValueError(f"No eligible matches for {sport}")
        public.extend(questions)
        private.extend(references)
        snapshots[sport] = hashes
        counts[sport] = len(questions)
    metadata = {"version": VERSION, "kind": "research", "seed": seed, "per_sport_limit": limit,
                "counts": counts, "snapshots": snapshots}
    return write_benchmark(out, public, private, metadata)
