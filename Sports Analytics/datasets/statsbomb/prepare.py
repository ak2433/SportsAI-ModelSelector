from pathlib import Path
import json
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

HERE = Path(__file__).resolve().parent
ROOT = HERE / "raw" / "repo"
OUT = HERE / "processed"
OUT.mkdir(parents=True, exist_ok=True)
BATCH_SIZE = 50000

def safe_int(value):
    try:
        return None if value is None else int(value)
    except (TypeError, ValueError):
        return None

def safe_float(value):
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None

def obj_id(obj):
    return safe_int(obj.get("id")) if isinstance(obj, dict) else None

def obj_name(obj):
    return obj.get("name") if isinstance(obj, dict) else None

def xy(value):
    if isinstance(value, list) and len(value) >= 2:
        return safe_float(value[0]), safe_float(value[1])
    return None, None

def flatten_basic(d):
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            for sk, sv in v.items():
                if not isinstance(sv, (dict, list)):
                    out[f"{k}_{sk}"] = sv
        elif not isinstance(v, list):
            out[k] = v
    return out

competition_files = list(ROOT.rglob("competitions.json"))
if not competition_files:
    raise SystemExit("Could not find competitions.json. Run datasets/statsbomb/download.py first.")
DATA = competition_files[0].parent
print(f"Using StatsBomb data: {DATA}")

competitions = json.loads((DATA / "competitions.json").read_text(encoding="utf-8"))
pd.DataFrame([flatten_basic(x) for x in competitions]).to_parquet(OUT / "competitions.parquet", index=False)
print(f"competitions: {len(competitions):,}")

matches = []
for path in (DATA / "matches").rglob("*.json"):
    try:
        objects = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Skipping bad match file {path}: {e}")
        continue
    for obj in objects:
        row = flatten_basic(obj)
        row["source_file"] = str(path.relative_to(DATA))
        matches.append(row)
pd.DataFrame(matches).to_parquet(OUT / "matches.parquet", index=False)
print(f"matches: {len(matches):,}")

EVENT_SCHEMA = pa.schema([
    ("match_id", pa.int64()), ("event_id", pa.string()), ("index", pa.int64()),
    ("period", pa.int64()), ("timestamp", pa.string()), ("minute", pa.int64()),
    ("second", pa.int64()), ("possession", pa.int64()), ("duration", pa.float64()),
    ("type_id", pa.int64()), ("type_name", pa.string()),
    ("play_pattern_id", pa.int64()), ("play_pattern_name", pa.string()),
    ("team_id", pa.int64()), ("team_name", pa.string()),
    ("player_id", pa.int64()), ("player_name", pa.string()),
    ("position_id", pa.int64()), ("position_name", pa.string()),
    ("possession_team_id", pa.int64()), ("possession_team_name", pa.string()),
    ("location_x", pa.float64()), ("location_y", pa.float64()),
    ("under_pressure", pa.bool_()), ("off_camera", pa.bool_()), ("out", pa.bool_()),
    ("pass_length", pa.float64()), ("pass_angle", pa.float64()),
    ("pass_height_name", pa.string()), ("pass_recipient_id", pa.int64()),
    ("pass_recipient_name", pa.string()), ("pass_end_x", pa.float64()),
    ("pass_end_y", pa.float64()), ("pass_outcome_name", pa.string()),
    ("shot_statsbomb_xg", pa.float64()), ("shot_end_x", pa.float64()),
    ("shot_end_y", pa.float64()), ("shot_outcome_name", pa.string()),
    ("shot_type_name", pa.string()), ("shot_body_part_name", pa.string()),
    ("shot_technique_name", pa.string()), ("carry_end_x", pa.float64()),
    ("carry_end_y", pa.float64()), ("duel_type_name", pa.string()),
    ("duel_outcome_name", pa.string()), ("dribble_outcome_name", pa.string()),
    ("goalkeeper_type_name", pa.string()), ("goalkeeper_outcome_name", pa.string())
])

def event_row(match_id, event):
    loc_x, loc_y = xy(event.get("location"))
    p = event.get("pass") or {}
    px, py = xy(p.get("end_location"))
    s = event.get("shot") or {}
    sx, sy = xy(s.get("end_location"))
    c = event.get("carry") or {}
    cx, cy = xy(c.get("end_location"))
    d = event.get("duel") or {}
    dr = event.get("dribble") or {}
    gk = event.get("goalkeeper") or {}
    return {
        "match_id": safe_int(match_id),
        "event_id": str(event.get("id")) if event.get("id") is not None else None,
        "index": safe_int(event.get("index")),
        "period": safe_int(event.get("period")),
        "timestamp": event.get("timestamp"),
        "minute": safe_int(event.get("minute")),
        "second": safe_int(event.get("second")),
        "possession": safe_int(event.get("possession")),
        "duration": safe_float(event.get("duration")),
        "type_id": obj_id(event.get("type")), "type_name": obj_name(event.get("type")),
        "play_pattern_id": obj_id(event.get("play_pattern")), "play_pattern_name": obj_name(event.get("play_pattern")),
        "team_id": obj_id(event.get("team")), "team_name": obj_name(event.get("team")),
        "player_id": obj_id(event.get("player")), "player_name": obj_name(event.get("player")),
        "position_id": obj_id(event.get("position")), "position_name": obj_name(event.get("position")),
        "possession_team_id": obj_id(event.get("possession_team")), "possession_team_name": obj_name(event.get("possession_team")),
        "location_x": loc_x, "location_y": loc_y,
        "under_pressure": bool(event.get("under_pressure")) if event.get("under_pressure") is not None else None,
        "off_camera": bool(event.get("off_camera")) if event.get("off_camera") is not None else None,
        "out": bool(event.get("out")) if event.get("out") is not None else None,
        "pass_length": safe_float(p.get("length")), "pass_angle": safe_float(p.get("angle")),
        "pass_height_name": obj_name(p.get("height")),
        "pass_recipient_id": obj_id(p.get("recipient")), "pass_recipient_name": obj_name(p.get("recipient")),
        "pass_end_x": px, "pass_end_y": py, "pass_outcome_name": obj_name(p.get("outcome")),
        "shot_statsbomb_xg": safe_float(s.get("statsbomb_xg")), "shot_end_x": sx, "shot_end_y": sy,
        "shot_outcome_name": obj_name(s.get("outcome")), "shot_type_name": obj_name(s.get("type")),
        "shot_body_part_name": obj_name(s.get("body_part")), "shot_technique_name": obj_name(s.get("technique")),
        "carry_end_x": cx, "carry_end_y": cy,
        "duel_type_name": obj_name(d.get("type")), "duel_outcome_name": obj_name(d.get("outcome")),
        "dribble_outcome_name": obj_name(dr.get("outcome")),
        "goalkeeper_type_name": obj_name(gk.get("type")), "goalkeeper_outcome_name": obj_name(gk.get("outcome"))
    }

events_path = OUT / "events.parquet"
if events_path.exists():
    events_path.unlink()

writer = pq.ParquetWriter(events_path, EVENT_SCHEMA, compression="zstd")
batch = []
event_count = 0
event_files = sorted((DATA / "events").glob("*.json"))
print(f"event files: {len(event_files):,}")

try:
    for file_count, path in enumerate(event_files, start=1):
        try:
            objects = json.loads(path.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"Skipping bad event file {path}: {e}")
            continue
        for event in objects:
            batch.append(event_row(path.stem, event))
            event_count += 1
            if len(batch) >= BATCH_SIZE:
                writer.write_table(pa.Table.from_pylist(batch, schema=EVENT_SCHEMA))
                batch.clear()
        if file_count % 250 == 0:
            print(f"processed event files: {file_count:,}/{len(event_files):,} | events: {event_count:,}")
    if batch:
        writer.write_table(pa.Table.from_pylist(batch, schema=EVENT_SCHEMA))
finally:
    writer.close()

print(f"events: {event_count:,}")

lineups = []
for path in (DATA / "lineups").glob("*.json"):
    try:
        teams = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Skipping bad lineup file {path}: {e}")
        continue
    for team in teams:
        for player in team.get("lineup", []):
            lineups.append({
                "match_id": safe_int(path.stem),
                "team_id": safe_int(team.get("team_id")),
                "team_name": team.get("team_name"),
                "player_id": safe_int(player.get("player_id")),
                "player_name": player.get("player_name"),
                "player_nickname": player.get("player_nickname"),
                "jersey_number": safe_int(player.get("jersey_number"))
            })

pd.DataFrame(lineups).to_parquet(OUT / "lineups.parquet", index=False)
print(f"lineup rows: {len(lineups):,}")
print("StatsBomb preparation complete.")
print(f"Output: {OUT}")
