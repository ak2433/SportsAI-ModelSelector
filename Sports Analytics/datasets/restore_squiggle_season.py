"""Restore one corrupt Squiggle season from the public API, preserving original bytes."""

import argparse
from datetime import date, datetime, timezone
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import URLError
from urllib.request import Request, urlopen

MAX_RESPONSE = 2 * 1024 * 1024


def validate(payload, year, expected_games):
    games = json.loads(payload).get("games")
    if not isinstance(games, list) or len(games) != expected_games:
        raise ValueError(f"Expected exactly {expected_games} games for {year}")
    ids, dates = set(), []
    finals = 0
    for game in games:
        if not isinstance(game, dict):
            raise ValueError("Expected a game object")
        played = date.fromisoformat(game["date"].split()[0])
        ident = game["id"]
        if (game["year"] != year or played.year != year or type(ident) is not int
                or ident in ids or game["complete"] != 100
                or not all(isinstance(game[key], str) and game[key] for key in ("hteam", "ateam"))
                or game["hteam"] == game["ateam"]):
            raise ValueError("Unexpected year, identity, participants or completeness")
        for side in ("h", "a"):
            score, goals, behinds = (game[side + field] for field in ("score", "goals", "behinds"))
            if any(type(value) is not int or value < 0 for value in (score, goals, behinds)) or score != 6 * goals + behinds:
                raise ValueError("Unexpected game score")
        ids.add(ident)
        dates.append(played)
        finals += bool(game.get("is_final"))
    return {"games": len(games), "finals": finals, "from": str(min(dates)), "through": str(max(dates))}


def restore(root, year, expected_games, backup_dir, fetch=urlopen):
    target = root / "australian_rules/raw/squiggle/games" / f"{year}.json.gz"
    original = target.read_bytes()
    try:
        facts = validate(gzip.decompress(original), year, expected_games)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, EOFError):
        pass
    else:
        return {"status": "already_valid", "archive_sha256": sha256(original).hexdigest(), **facts}

    source = f"https://api.squiggle.com.au/?q=games;year={year}"
    request = Request(source, headers={"User-Agent": "SportsAI research (github.com/ak2433/SportsAI-ModelSelector)",
                                       "Accept": "application/json"})
    with fetch(request, timeout=30) as response:
        if response.geturl() != source:
            raise ValueError("Unexpected source redirect")
        raw = response.read(MAX_RESPONSE + 1)
        if len(raw) > MAX_RESPONSE:
            raise ValueError("Season response exceeds size budget")
    facts = validate(raw, year, expected_games)
    compressed = gzip.compress(raw, mtime=0)
    validate(gzip.decompress(compressed), year, expected_games)
    backup_dir.mkdir(parents=True, exist_ok=True)
    original_hash = sha256(original).hexdigest()
    backup = backup_dir / f"{year}.corrupt-{original_hash}.json.gz"
    try:
        with backup.open("xb") as handle:
            handle.write(original)
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        pass
    if backup.read_bytes() != original:
        raise ValueError("Backup does not match the original")
    with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
        temporary = Path(handle.name)
        try:
            handle.write(compressed)
            handle.flush()
            os.fsync(handle.fileno())
            if target.read_bytes() != original:
                raise ValueError("Archive changed during recovery")
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
    return {"status": "recovered", "source": source, "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "original_sha256": original_hash, "backup_file": backup.name,
            "upstream_json_sha256": sha256(raw).hexdigest(),
            "archive_sha256": sha256(compressed).hexdigest(), **facts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--year", type=int, required=True)
    parser.add_argument("--expected-games", type=int, required=True)
    parser.add_argument("--backup-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.expected_games < 1:
        parser.error("--expected-games must be positive")
    try:
        print(json.dumps(restore(args.data_root, args.year, args.expected_games, args.backup_dir), indent=2))
    except (OSError, URLError, ValueError, TypeError, KeyError, AttributeError) as exc:
        parser.exit(1, f"Recovery stopped: {exc}\n")


if __name__ == "__main__":
    main()
