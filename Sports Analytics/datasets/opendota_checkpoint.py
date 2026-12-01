"""Verify OpenDota pages and reconstruct the exclusive cursor from committed data."""

from contextlib import contextmanager
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
import gzip
import json
import math
import re
from datetime import datetime, timezone

PAGE = re.compile(r"page_(\d+)_(\d+)\.json\.gz")


@dataclass(frozen=True)
class Archive:
    pages: int
    matches: int
    cursor: int | None


def match_ids(rows, cursor=None):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a nonempty list of OpenDota match objects")
    ids = [row.get("match_id") if isinstance(row, dict) else None for row in rows]
    if any(type(value) is not int or value < 1 for value in ids):
        raise ValueError("OpenDota response contains a missing or invalid match ID")
    if len(set(ids)) != len(ids) or (cursor is not None and max(ids) >= cursor):
        raise ValueError("Duplicate or out-of-order OpenDota match ID")
    return ids


def read_state(path):
    if not path.exists():
        return {}
    obj = json.loads(path.read_text())
    if not isinstance(obj, dict):
        raise ValueError("OpenDota cursor state must be an object")
    return obj


def inspect_archive(pages_dir, *states):
    pages = []
    for path in pages_dir.glob("page_*.json.gz"):
        found = PAGE.fullmatch(path.name)
        if not found:
            raise ValueError(f"Invalid page filename: {path.name}")
        pages.append((int(found[1]), int(found[2]), path))
    cursor, total = None, 0
    for expected, (number, claimed, path) in enumerate(sorted(pages), 1):
        if number != expected:
            raise ValueError(f"Missing or duplicate OpenDota page number {expected}")
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            ids = match_ids(json.load(handle), cursor)
        cursor = min(ids)
        if claimed != cursor:
            raise ValueError(f"Cursor does not match {path.name}")
        total += len(ids)
    for state in states:
        recorded = state.get("less_than_match_id")
        count = state.get("pages_total", 0)
        if (type(count) is not int or count < 0 or count > len(pages)
                or (recorded is not None and
                    (type(recorded) is not int or recorded < 1 or cursor is None or recorded < cursor))):
            raise ValueError("OpenDota saved checkpoint is ahead of verified pages")
    return Archive(len(pages), total, cursor)


def retry_delay(header, now=None, fallback=60):
    if header is None:
        return fallback
    try:
        seconds = float(header)
        if math.isfinite(seconds) and seconds >= 0:
            return math.ceil(seconds)
        return fallback
    except ValueError:
        try:
            when = parsedate_to_datetime(header)
            if when.tzinfo is None:
                return fallback
            return max(0, math.ceil((when - (now or datetime.now(timezone.utc))).total_seconds()))
        except (ValueError, TypeError, OverflowError):
            return fallback


@contextmanager
def single_writer(path):
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a+b") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Another OpenDota writer holds the archive lock") from exc
        yield
