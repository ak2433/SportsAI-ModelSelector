#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import gzip
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Iterable
from urllib.parse import urlencode

from opendota_checkpoint import inspect_archive, match_ids, read_state, retry_delay, single_writer

try:
    import requests
except ImportError:
    requests = None

DATASETS = Path(__file__).resolve().parent
ROOT = DATASETS.parents[1]
REGISTRY = DATASETS / "sports_source_registry.json"
MANIFEST = DATASETS / "acquisition_manifest.json"
LOG_DIR = DATASETS / "download_logs"
STATE_DIR = DATASETS / "acquisition_state"
DIAG_DIR = DATASETS / "acquisition_diagnostics"
EVENT_LOG = DIAG_DIR / "events.jsonl"
SUMMARY_JSON = DIAG_DIR / "summary.json"
SUMMARY_CSV = DIAG_DIR / "summary.csv"
SUMMARY_MD = DIAG_DIR / "summary.md"

UA = "SportsAI-ModelSelector/1.0 research dataset acquisition"
DEFAULT_MIN_FREE_GB = 45.0
CURRENT_YEAR = datetime.now(timezone.utc).year

STATUS_ORDER = {
    "PASS": 0,
    "SKIP": 1,
    "PARTIAL": 2,
    "WARN": 3,
    "DEFERRED": 4,
    "BLOCKED": 5,
    "FAIL": 6,
}

PRINT_LOCK = threading.Lock()
EVENT_LOCK = threading.Lock()
RESULT_LOCK = threading.Lock()


class AcquisitionError(RuntimeError):
    def __init__(self, source: str, stage: str, message: str, *, retryable: bool = False,
                 retry_after: int | None = None):
        super().__init__(message)
        self.source = source
        self.stage = stage
        self.message = message
        self.retryable = retryable
        self.retry_after = retry_after


@dataclass
class Result:
    source: str
    stage: str
    status: str
    message: str
    details: dict[str, Any]
    started_at: str
    finished_at: str


RESULTS: list[Result] = []


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def say(message: str) -> None:
    with PRINT_LOCK:
        print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def record(source: str, stage: str, status: str, message: str, details: dict[str, Any] | None = None,
           started_at: str | None = None) -> Result:
    r = Result(
        source=source,
        stage=stage,
        status=status,
        message=message,
        details=details or {},
        started_at=started_at or now_iso(),
        finished_at=now_iso(),
    )
    with RESULT_LOCK:
        RESULTS.append(r)
    with EVENT_LOCK:
        with EVENT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(r), ensure_ascii=False) + "\n")
    say(f"{status:8} {source:18} {stage:12} {message}")
    return r


def free_gb() -> float:
    return shutil.disk_usage(DATASETS).free / (1024 ** 3)


def disk_ok(min_free_gb: float) -> bool:
    return free_gb() >= min_free_gb


def atomic_json_gz(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".part")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def atomic_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(path) + ".part")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def validate_json_gz(path: Path) -> tuple[bool, str]:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as f:
            json.load(f)
        return True, "valid JSON gzip"
    except Exception as e:
        return False, f"invalid gzip/json: {type(e).__name__}: {e}"


def recursive_values(obj: Any, key: str) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                out.append(v)
            out.extend(recursive_values(v, key))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(recursive_values(v, key))
    return out


class RateLimiter:
    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            wait_for = self.min_interval - (time.monotonic() - self._last)
            if wait_for > 0:
                time.sleep(wait_for)
            self._last = time.monotonic()


SESSION = requests.Session() if requests is not None else None
if SESSION is not None:
    SESSION.headers.update({"User-Agent": UA, "Accept": "application/json, */*"})


def request_json(source: str, url: str, *, limiter: RateLimiter | None = None,
                 retries: int = 5, timeout: int = 90,
                 acceptable: set[int] | None = None) -> Any:
    acceptable = acceptable or {200}
    last_error = "unknown"
    for attempt in range(1, retries + 1):
        if limiter:
            limiter.wait()
        try:
            r = SESSION.get(url, timeout=timeout)
            if r.status_code == 429:
                wait_s = retry_delay(r.headers.get("Retry-After"),
                                     fallback=60 if source == "opendota" else min(120, 5 * attempt))
                if attempt == retries or wait_s > 120:
                    raise AcquisitionError(source, "rate_limit", "HTTP 429", retryable=True, retry_after=wait_s)
                say(f"WARN     {source:18} http         HTTP 429; waiting {wait_s}s")
                time.sleep(wait_s)
                continue
            if r.status_code not in acceptable:
                body = r.text[:300].replace("\n", " ")
                last_error = f"HTTP {r.status_code}: {body}"
                if 500 <= r.status_code < 600 and attempt < retries:
                    time.sleep(min(30, 2 ** attempt))
                    continue
                raise AcquisitionError(source, "http", last_error, retryable=500 <= r.status_code < 600)
            try:
                return r.json()
            except Exception as e:
                ct = r.headers.get("Content-Type", "")
                raise AcquisitionError(source, "schema", f"expected JSON, got {ct!r}: {e}")
        except AcquisitionError:
            raise
        except requests.RequestException as e:
            last_error = f"{type(e).__name__}: {e}"
            if attempt < retries:
                time.sleep(min(30, 2 ** attempt))
                continue
    raise AcquisitionError(source, "network", last_error, retryable=True)


def download_file(source: str, url: str, dest: Path, *, min_free_gb: float,
                  expected_size: int = 0, retries: int = 4) -> str:
    if dest.exists() and dest.stat().st_size > 0:
        if not expected_size or dest.stat().st_size == expected_size:
            return "exists"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(dest) + ".part")
    for attempt in range(1, retries + 1):
        if not disk_ok(min_free_gb):
            return "disk_guard"
        try:
            with SESSION.get(url, stream=True, timeout=180) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in r.iter_content(4 * 1024 * 1024):
                        if not chunk:
                            continue
                        f.write(chunk)
                        if not disk_ok(min_free_gb):
                            raise AcquisitionError(source, "disk", f"free disk fell below {min_free_gb:.1f} GB")
            if expected_size and tmp.stat().st_size != expected_size:
                raise AcquisitionError(source, "integrity", f"size mismatch {tmp.stat().st_size} != {expected_size}")
            os.replace(tmp, dest)
            return "downloaded"
        except AcquisitionError:
            tmp.unlink(missing_ok=True)
            raise
        except Exception as e:
            if attempt == retries:
                tmp.unlink(missing_ok=True)
                raise AcquisitionError(source, "download", f"{type(e).__name__}: {e}", retryable=True)
            time.sleep(min(30, 2 ** attempt))
    return "failed"


def count_files(path: Path, pattern: str = "*") -> int:
    if not path.exists():
        return 0
    return sum(1 for p in path.rglob(pattern) if p.is_file())


def dir_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return total


def human_bytes(n: int) -> str:
    x = float(n)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if x < 1024:
            return f"{x:.1f} {unit}"
        x /= 1024
    return f"{x:.1f} PB"


def process_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def load_manifest() -> list[dict[str, Any]]:
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def manifest_provider_coverage() -> dict[str, list[str]]:
    providers: dict[str, list[str]] = {}
    if not MANIFEST.exists():
        return providers
    for row in load_manifest():
        providers.setdefault(str(row.get("provider")), []).append(str(row.get("sport")))
    return providers


def preflight(min_free_gb: float, allow_existing_job: bool = False, sources=None) -> bool:
    source = "preflight"
    ok = True
    checks: list[tuple[str, Callable[[], tuple[bool, str, dict[str, Any]]]]] = []

    def repo_check():
        good = (ROOT / ".git").exists() and DATASETS.exists()
        return good, f"repo={ROOT}", {}

    def registry_check():
        if not REGISTRY.exists():
            return False, f"missing {REGISTRY}", {}
        obj = json.loads(REGISTRY.read_text(encoding="utf-8"))
        n = len(obj.get("sports", []))
        return n > 0, f"registry parsed: {n} entries", {"entries": n}

    def manifest_check():
        if not MANIFEST.exists():
            return False, f"missing {MANIFEST}", {}
        rows = load_manifest()
        missing = [i for i, r in enumerate(rows, 1) if not r.get("provider") or not r.get("sport")]
        return bool(rows) and not missing, f"manifest parsed: {len(rows)} entries; malformed={len(missing)}", {"entries": len(rows), "malformed_rows": missing}

    def write_check():
        with tempfile.NamedTemporaryFile(dir=DIAG_DIR, delete=True) as f:
            f.write(b"ok")
            f.flush()
        return True, "datasets/acquisition_diagnostics is writable", {}

    def disk_check():
        gb = free_gb()
        return gb >= min_free_gb, f"free disk {gb:.1f} GB; safety floor {min_free_gb:.1f} GB", {"free_gb": gb}

    def gitignore_check():
        try:
            cp = subprocess.run(
                ["git", "check-ignore", "-q", str((MANIFEST.parent / "tennis/raw/__probe__").relative_to(ROOT))],
                cwd=ROOT,
                capture_output=True,
                timeout=20,
            )
            return cp.returncode == 0, "raw dataset paths are ignored by Git" if cp.returncode == 0 else "raw dataset paths are NOT ignored by Git", {}
        except Exception as e:
            return False, f"git ignore check failed: {e}", {}

    def old_job_check():
        for name in ("long_run.pid", "acquire_remaining_verified.pid"):
            pidfile = LOG_DIR / name
            if not pidfile.exists():
                continue
            try:
                pid = int(pidfile.read_text().strip())
                if pid <= 0:
                    raise ValueError("PID must be positive")
            except (OSError, ValueError) as exc:
                return False, f"could not read {name}: {exc}", {}
            if not process_alive(pid) or pid == os.getpid():
                continue
            try:
                result = subprocess.run(
                    ["ps", "-p", str(pid), "-o", "command="],
                    capture_output=True, text=True, timeout=10, check=False,
                )
                command = result.stdout.strip()
            except (OSError, subprocess.TimeoutExpired):
                command = ""
            is_acquisition = any(filename in command for filename in (
                "acquire_long_run.py", "acquire_remaining_verified.py"))
            if not allow_existing_job and (not command or is_acquisition):
                return False, f"PID {pid} is an acquisition job or could not be identified", {"pid": pid}
        return True, "no blocking acquisition PID found", {}

    checks.extend([
        ("repo", repo_check),
        ("registry", registry_check),
        ("manifest", manifest_check),
        ("write", write_check),
        ("disk", disk_check),
        ("gitignore", gitignore_check),
        ("old_job", old_job_check),
    ])

    host_by_source = dict(zip(SMOKE_FUNCS, (
        "api.github.com", "api.openf1.org", "api.squiggle.com.au", "api.opendota.com",
        "www.thesportsdb.com", "api.motogp.pulselive.com", "api.worldarchery.org",
        "feed.nascar.com", "data.ijf.org", "dapi.ifsc-climbing.org",
    )))
    hosts = [host for name, host in host_by_source.items() if sources is None or name in sources]
    for host in hosts:
        def dns_check(h=host):
            try:
                ip = socket.gethostbyname(h)
                return True, f"DNS {h} -> {ip}", {"host": h, "ip": ip}
            except Exception as e:
                return False, f"DNS failed for {h}: {e}", {"host": h}
        checks.append((f"dns:{host}", dns_check))

    for name, fn in checks:
        started = now_iso()
        try:
            good, msg, details = fn()
            record(source, name, "PASS" if good else "FAIL", msg, details, started)
            ok = ok and good
        except Exception as e:
            record(source, name, "FAIL", f"{type(e).__name__}: {e}", {"traceback": traceback.format_exc()}, started)
            ok = False
    return ok


def verify_existing_downloads() -> None:
    checks = [
        ("tennis", DATASETS / "tennis/raw/tennis-sackmann-archive", "*.csv", 465),
        ("mma", DATASETS / "mma/raw/scrape_ufc_stats", "*.csv", 6),
        ("badminton", DATASETS / "badminton/raw/bwf-match-data", "*.csv", 6),
        ("powerlifting", DATASETS / "powerlifting/raw/openpowerlifting", "*.csv", 1),
        ("formula1_jolpica", DATASETS / "formula_1/raw/jolpica/extracted", "*.csv", 18),
        ("fencing", DATASETS / "fencing/raw/fie-fencing-dataset", "*.csv", 12),
    ]
    for name, path, pattern, minimum in checks:
        n = count_files(path, pattern)
        size = dir_bytes(path)
        if n >= minimum:
            record(name, "verify_local", "PASS", f"{n} matching files; {human_bytes(size)}", {"path": str(path.relative_to(DATASETS)), "files": n, "bytes": size})
        elif path.exists():
            record(name, "verify_local", "FAIL", f"only {n} matching files; expected at least {minimum}", {"path": str(path.relative_to(DATASETS)), "files": n})
        else:
            record(name, "verify_local", "WARN", "dataset directory not found", {"path": str(path.relative_to(DATASETS))})


# ---------- source smoke tests ----------

def smoke_sportsdataverse() -> bool:
    obj = request_json("sportsdataverse", "https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases?per_page=5&page=1")
    good = isinstance(obj, list) and bool(obj) and isinstance(obj[0], dict) and "assets" in obj[0]
    record("sportsdataverse", "smoke", "PASS" if good else "FAIL", f"GitHub releases response: {len(obj) if isinstance(obj, list) else 'not-list'} items")
    return good


def smoke_openf1() -> bool:
    obj = request_json("openf1", "https://api.openf1.org/v1/sessions?year=2025")
    good = isinstance(obj, list) and len(obj) > 0 and "session_key" in obj[0]
    record("openf1", "smoke", "PASS" if good else "FAIL", f"2025 sessions returned {len(obj) if isinstance(obj, list) else 0}")
    return good


def smoke_squiggle() -> bool:
    obj = request_json("squiggle", "https://api.squiggle.com.au/?q=teams")
    good = isinstance(obj, dict) and isinstance(obj.get("teams"), list) and bool(obj.get("teams"))
    record("squiggle", "smoke", "PASS" if good else "FAIL", f"teams={len(obj.get('teams', [])) if isinstance(obj, dict) else 0}")
    return good


def smoke_opendota() -> bool:
    _, _, state_path = opendota_paths(DATASETS)
    with single_writer(state_path.with_suffix(".lock")):
        status = opendota_status(DATASETS)
        due = status["retry_not_before"]
        if due and datetime.now(timezone.utc) < datetime.fromisoformat(due):
            record("opendota", "smoke", "BLOCKED", f"Retry-After active until {due}")
            return False
        try:
            obj = request_json("opendota", "https://api.opendota.com/api/heroes", retries=1)
        except AcquisitionError as exc:
            if exc.stage == "rate_limit":
                due = datetime.now(timezone.utc) + timedelta(seconds=exc.retry_after if exc.retry_after is not None else 60)
                atomic_json(state_path, {"less_than_match_id": status["cursor"], "pages_total": status["pages"],
                                         "retry_not_before": due.isoformat(), "updated_at": now_iso()})
            raise
    good = isinstance(obj, list) and len(obj) > 50 and "id" in obj[0]
    record("opendota", "smoke", "PASS" if good else "FAIL", f"heroes={len(obj) if isinstance(obj, list) else 0}")
    return good


def smoke_thesportsdb() -> bool:
    obj = request_json("thesportsdb", "https://www.thesportsdb.com/api/v1/json/123/all_sports.php")
    good = isinstance(obj, dict) and isinstance(obj.get("sports"), list) and len(obj["sports"]) > 0
    record("thesportsdb", "smoke", "PASS" if good else "FAIL", f"sports={len(obj.get('sports', [])) if isinstance(obj, dict) else 0}")
    return good


def smoke_motogp() -> bool:
    obj = request_json("motogp", "https://api.motogp.pulselive.com/motogp/v1/results/seasons")
    good = isinstance(obj, list) and len(obj) > 20 and all("id" in x and "year" in x for x in obj[:3])
    record("motogp", "smoke", "PASS" if good else "FAIL", f"seasons={len(obj) if isinstance(obj, list) else 0}")
    return good


def smoke_world_archery() -> bool:
    url = "https://api.worldarchery.org/v3/COMPETITIONS/?" + urlencode({
        "StartDate": "2025-01-01", "EndDate": "2026-12-31", "RBP": 1, "Page": 1
    })
    obj = request_json("world_archery", url)
    good = isinstance(obj, dict) and "pageInfo" in obj and isinstance(obj.get("items"), list)
    record("world_archery", "smoke", "PASS" if good else "FAIL", f"items={len(obj.get('items', [])) if isinstance(obj, dict) else 0}")
    return good


def smoke_nascar() -> bool:
    url = "https://feed.nascar.com/api/races?" + urlencode({"series_id": 1, "race_season": 2025, "v": 1})
    obj = request_json("nascar", url)
    good = isinstance(obj, (list, dict))
    n = len(obj) if isinstance(obj, list) else len(obj.keys()) if isinstance(obj, dict) else 0
    record("nascar", "smoke", "PASS" if good else "FAIL", f"races endpoint JSON shape={type(obj).__name__}; count={n}")
    return good


def smoke_ijf() -> bool:
    url = "https://data.ijf.org/api/get_json?params%5Baction%5D=competition.get_list"
    obj = request_json("ijf", url)
    ids = recursive_values(obj, "id_competition")
    good = isinstance(obj, (list, dict)) and len(ids) > 0
    record("ijf", "smoke", "PASS" if good else "FAIL", f"competition ids found={len(set(map(str, ids)))}")
    return good


def smoke_ifsc() -> bool:
    try:
        r = SESSION.get("https://dapi.ifsc-climbing.org/", timeout=60)
        text = r.text[:500]
        good = r.status_code == 200 and "Distribution API" in text
        record("ifsc", "smoke", "PASS" if good else "FAIL", f"HTTP {r.status_code}; root={text[:120]!r}")
        return good
    except Exception as e:
        record("ifsc", "smoke", "FAIL", f"{type(e).__name__}: {e}")
        return False


SMOKE_FUNCS: dict[str, Callable[[], bool]] = {
    "sportsdataverse": smoke_sportsdataverse,
    "openf1": smoke_openf1,
    "squiggle": smoke_squiggle,
    "opendota": smoke_opendota,
    "thesportsdb": smoke_thesportsdb,
    "motogp": smoke_motogp,
    "world_archery": smoke_world_archery,
    "nascar": smoke_nascar,
    "ijf": smoke_ijf,
    "ifsc": smoke_ifsc,
}


def run_smoke_tests(sources=None, skip=()) -> dict[str, bool]:
    results: dict[str, bool] = {}
    for name, fn in SMOKE_FUNCS.items():
        if sources is not None and name not in sources:
            continue
        if name in skip:
            # These bounded adapters handle their own preflight before network use.
            record(name, "smoke", "SKIP", "adapter performs its own bounded preflight")
            results[name] = True
            continue
        try:
            results[name] = bool(fn())
        except AcquisitionError as e:
            record(name, "smoke", "FAIL", f"{e.stage}: {e.message}", {"retryable": e.retryable})
            results[name] = False
        except Exception as e:
            record(name, "smoke", "FAIL", f"{type(e).__name__}: {e}", {"traceback": traceback.format_exc()})
            results[name] = False
    return results


# ---------- acquisition adapters ----------
SDV_PATTERNS = [
    ("basketball", re.compile(r"(^|[_-])(nba|wnba|mbb|wbb|fiba|nbl|euroleague|basketball)([_-]|$)", re.I)),
    ("american_football", re.compile(r"(^|[_-])(cfb|cfl|ufl|xfl)([_-]|$)", re.I)),
    ("ice_hockey", re.compile(r"(^|[_-])(nhl|pwhl|ahl|echl|ohl|whl|qmjhl|ushl|bchl|hockey|mhockey|whockey|mch|wch|icehl|eihl|metal|elh|liiga|shl|ha|nl|magnus|khl|vhl|del)([_-]|$)", re.I)),
    ("baseball", re.compile(r"(^|[_-])(baseball|ncaa_baseball|mlb)([_-]|$)", re.I)),
    ("softball", re.compile(r"(^|[_-])softball([_-]|$)", re.I)),
    ("soccer", re.compile(r"(^|[_-])(soccer|epl|laliga|bundesliga|seriea|serie_a|ligue1|ligue_1|mls|ligamx|liga_mx|ucl|uel|nwsl|wwc)([_-]|$)", re.I)),
]


def sdv_sport(tag: str) -> str | None:
    for sport, rx in SDV_PATTERNS:
        if rx.search(tag):
            return sport
    return None


def extension_rank(name: str) -> int:
    x = name.lower()
    order = [".parquet", ".csv.gz", ".csv", ".json.gz", ".json", ".feather", ".xlsx", ".xls", ".zip"]
    for i, ext in enumerate(order):
        if x.endswith(ext):
            return i
    return 999


def logical_stem(name: str) -> str:
    lower = name.lower()
    for ext in [".parquet", ".csv.gz", ".json.gz", ".csv", ".json", ".feather", ".xlsx", ".xls", ".zip"]:
        if lower.endswith(ext):
            return name[:-len(ext)]
    return name


def acquire_sportsdataverse(min_free_gb: float) -> dict[str, Any]:
    source = "sportsdataverse"
    started = now_iso()
    releases: list[dict[str, Any]] = []
    page = 1
    while True:
        url = f"https://api.github.com/repos/sportsdataverse/sportsdataverse-data/releases?per_page=100&page={page}"
        batch = request_json(source, url)
        if not isinstance(batch, list):
            raise AcquisitionError(source, "schema", f"releases page {page} was not a list")
        releases.extend(batch)
        if len(batch) < 100:
            break
        page += 1
        if page > 20:
            raise AcquisitionError(source, "pagination", "more than 2000 releases; refusing unbounded crawl")

    preferred: list[tuple[str, str, dict[str, Any]]] = []
    for rel in releases:
        tag = str(rel.get("tag_name", ""))
        sport = sdv_sport(tag)
        if not sport:
            continue
        groups: dict[str, list[dict[str, Any]]] = {}
        for asset in rel.get("assets", []) or []:
            name = str(asset.get("name", ""))
            if extension_rank(name) < 999 and asset.get("browser_download_url"):
                groups.setdefault(logical_stem(name), []).append(asset)
        for arr in groups.values():
            best = min(arr, key=lambda a: extension_rank(str(a.get("name", ""))))
            preferred.append((sport, tag, best))

    atomic_json(STATE_DIR / "sportsdataverse_selected_assets_v2.json", [
        {"sport": s, "tag": t, "name": a.get("name"), "url": a.get("browser_download_url"), "size": a.get("size")}
        for s, t, a in preferred
    ])

    counts = {"downloaded": 0, "exists": 0, "disk_guard": 0, "failed": 0}
    failures: list[dict[str, str]] = []

    def worker(item: tuple[str, str, dict[str, Any]]):
        sport, tag, asset = item
        dest = DATASETS / sport / "raw" / "sportsdataverse" / tag / str(asset["name"])
        try:
            result = download_file(source, str(asset["browser_download_url"]), dest,
                                   min_free_gb=min_free_gb, expected_size=int(asset.get("size") or 0))
            return result, str(dest.relative_to(DATASETS)), ""
        except Exception as e:
            return "failed", str(dest.relative_to(DATASETS)), f"{type(e).__name__}: {e}"

    with ThreadPoolExecutor(max_workers=4) as ex:
        futures = [ex.submit(worker, item) for item in preferred]
        for i, f in enumerate(as_completed(futures), 1):
            result, path, err = f.result()
            counts[result if result in counts else "failed"] += 1
            if err:
                failures.append({"path": path, "error": err})
            if i % 25 == 0 or err or result == "disk_guard":
                say(f"INFO     {source:18} progress     {i}/{len(preferred)}; {counts}; free={free_gb():.1f}GB")

    status = "PASS" if counts["failed"] == 0 and counts["disk_guard"] == 0 else "PARTIAL"
    record(source, "acquire", status, f"selected={len(preferred)}; {counts}", {"failures": failures[:50]}, started)
    return {"selected": len(preferred), **counts, "failures": failures}


def acquire_openf1(min_free_gb: float, include_heavy: bool = False) -> dict[str, Any]:
    source = "openf1"
    started = now_iso()
    limiter = RateLimiter(2.05)  # free tier <=30/min
    out = DATASETS / "formula_1/raw/openf1"
    endpoints = [
        "drivers", "laps", "intervals", "pit", "position", "race_control",
        "session_result", "starting_grid", "stints", "weather", "overtakes",
        "championship_drivers", "championship_teams", "team_radio",
    ]
    if include_heavy:
        endpoints += ["car_data", "location"]

    sessions: list[dict[str, Any]] = []
    for year in range(2023, CURRENT_YEAR + 1):
        p = out / "sessions" / f"{year}.json.gz"
        if p.exists():
            try:
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    rows = json.load(f)
            except (OSError, EOFError, ValueError) as exc:
                raise AcquisitionError(source, "local_integrity",
                                       f"Preserved invalid session file: {p.relative_to(DATASETS)}") from exc
        else:
            rows = request_json(source, f"https://api.openf1.org/v1/sessions?year={year}", limiter=limiter)
            atomic_json_gz(p, rows)
        if isinstance(rows, list):
            sessions.extend(rows)

    completed = 0
    skipped = 0
    endpoint_failures: dict[str, int] = {e: 0 for e in endpoints}
    total = max(1, len(sessions) * len(endpoints))

    for si, session in enumerate(sessions, 1):
        key = session.get("session_key")
        year = session.get("year") or str(session.get("date_start", ""))[:4] or "unknown"
        if key is None:
            continue
        for endpoint in endpoints:
            if not disk_ok(min_free_gb):
                record(source, "disk_guard", "BLOCKED", f"free disk {free_gb():.1f} GB below floor {min_free_gb:.1f} GB")
                return {"completed": completed, "skipped": skipped, "endpoint_failures": endpoint_failures, "disk_guard": True}
            p = out / str(year) / str(key) / f"{endpoint}.json.gz"
            if p.exists():
                skipped += 1
                continue
            url = f"https://api.openf1.org/v1/{endpoint}?session_key={key}"
            try:
                obj = request_json(source, url, limiter=limiter, retries=3, acceptable={200, 404, 422})
                atomic_json_gz(p, obj)
                completed += 1
            except AcquisitionError as e:
                endpoint_failures[endpoint] += 1
                if endpoint_failures[endpoint] <= 3:
                    record(source, f"endpoint:{endpoint}", "WARN", f"session={key}: {e.stage}: {e.message}")
            if (completed + skipped) % 100 == 0:
                say(f"INFO     {source:18} progress     {completed + skipped}/{total}; new={completed}; free={free_gb():.1f}GB")

    bad = {k: v for k, v in endpoint_failures.items() if v}
    status = "PASS" if not bad else "PARTIAL"
    record(source, "acquire", status, f"sessions={len(sessions)}; new={completed}; existing={skipped}; failing_endpoints={bad}", {}, started)
    return {"sessions": len(sessions), "completed": completed, "skipped": skipped, "endpoint_failures": bad}


def acquire_openf1_session(min_free_gb: float, session_key: int) -> dict[str, Any]:
    source = "openf1"
    out = DATASETS / "formula_1/raw/openf1"
    limiter = RateLimiter(2.05)
    session = None
    for path in sorted((out / "sessions").glob("*.json.gz")):
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            rows = json.load(handle)
        session = next((row for row in rows if row.get("session_key") == session_key), None)
        if session is not None:
            break

    if session is None:
        if not disk_ok(min_free_gb):
            return {"session_key": session_key, "disk_guard": True}
        rows = request_json(source, f"https://api.openf1.org/v1/sessions?session_key={session_key}",
                            limiter=limiter)
        if (not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict)
                or rows[0].get("session_key") != session_key):
            raise AcquisitionError(source, "schema", "Expected one matching OpenF1 session")
        session = rows[0]
    year = str(session.get("date_start", ""))[:4]
    if not re.fullmatch(r"20[0-9]{2}", year):
        raise AcquisitionError(source, "schema", "Missing or invalid session date")
    folder = out / year / str(session_key)
    sources = {folder / "session.json.gz": [session]}
    for endpoint in ("drivers", "laps", "pit", "session_result"):
        path = folder / f"{endpoint}.json.gz"
        if path.exists():
            if not validate_json_gz(path)[0]:
                raise AcquisitionError(source, "local_integrity", f"Preserved invalid {endpoint} file")
            continue
        if not disk_ok(min_free_gb):
            return {"session_key": session_key, "disk_guard": True}
        rows = request_json(source, f"https://api.openf1.org/v1/{endpoint}?session_key={session_key}",
                            limiter=limiter)
        if not isinstance(rows, list) or any(not isinstance(row, dict) or row.get("session_key") != session_key for row in rows):
            raise AcquisitionError(source, "schema", f"Invalid rows for OpenF1 {endpoint}")
        sources[path] = rows
    if not disk_ok(min_free_gb):
        return {"session_key": session_key, "disk_guard": True}
    saved = []
    for path, rows in sources.items():
        if not path.exists():
            atomic_json_gz(path, rows)
            saved.append(path.name)
    record(source, "acquire", "PASS", f"session={session_key}; new files={len(saved)}")
    return {"session_key": session_key, "saved": saved}


def acquire_squiggle(min_free_gb: float) -> dict[str, Any]:
    source = "squiggle"
    started = now_iso()
    limiter = RateLimiter(0.4)
    out = DATASETS / "australian_rules/raw/squiggle"
    for path in out.rglob("*.json.gz"):
        if path.is_file() and not validate_json_gz(path)[0]:
            raise AcquisitionError(source, "local_integrity",
                                   f"Preserved invalid archive file: {path.relative_to(DATASETS)}")
    new = 0
    blocked = False
    for query in ("teams", "sources"):
        p = out / f"{query}.json.gz"
        if not p.exists():
            obj = request_json(source, f"https://api.squiggle.com.au/?q={query}", limiter=limiter)
            atomic_json_gz(p, obj)
            new += 1
    for year in range(1897, CURRENT_YEAR + 1):
        if not disk_ok(min_free_gb):
            record(source, "disk_guard", "BLOCKED", "disk safety floor reached")
            blocked = True
            break
        p = out / "games" / f"{year}.json.gz"
        if p.exists():
            continue
        obj = request_json(source, f"https://api.squiggle.com.au/?q=games;year={year}", limiter=limiter)
        atomic_json_gz(p, obj)
        new += 1
    record(source, "acquire", "PARTIAL" if blocked else "PASS",
           f"new files={new}; year files={count_files(out / 'games', '*.json.gz')}", {}, started)
    return {"new": new, "disk_guard": blocked}


def opendota_paths(root: Path) -> tuple[Path, Path, Path]:
    directory = root / "esports_dota2"
    return (directory / "raw/opendota", directory / "metadata/opendota_cursor.json",
            directory / "metadata/opendota_resume_v2.json")


def opendota_status(root: Path) -> dict[str, Any]:
    out, legacy_path, state_path = opendota_paths(root)
    state = read_state(state_path)
    archive = inspect_archive(out / "pro_matches", read_state(legacy_path), state)
    return {**asdict(archive), "resume_cache_present": state_path.is_file(),
            "retry_not_before": state.get("retry_not_before")}


def acquire_opendota(min_free_gb: float, page_budget: int = 2800) -> dict[str, Any]:
    source = "opendota"
    out, legacy_path, state_path = opendota_paths(DATASETS)
    with single_writer(state_path.with_suffix(".lock")):
        return resume_opendota(out, legacy_path, state_path, min_free_gb, page_budget, source)


def resume_opendota(out, legacy_path, state_path, min_free_gb, page_budget, source):
    started = now_iso()
    pages_dir = out / "pro_matches"
    state = read_state(state_path)
    archive = inspect_archive(pages_dir, read_state(legacy_path), state)
    cursor, pages, new = archive.cursor, archive.pages, 0
    next_allowed = state.get("retry_not_before")
    limiter = RateLimiter(1.1)
    now = datetime.now(timezone.utc)

    def save_state(retry=None):
        atomic_json(state_path, {"less_than_match_id": cursor, "pages_total": pages,
                                 "retry_not_before": retry, "updated_at": now_iso()})

    def stop(reason):
        record(source, "acquire", "PASS" if reason == "no_more_rows" else "PARTIAL",
               f"pages this run={new}; cursor={cursor}; stopped={reason}", {}, started)
        return {"pages": new, "cursor": cursor, "stopped": reason}

    def fetch(endpoint):
        return request_json(source, "https://api.opendota.com/api" + endpoint, limiter=limiter, retries=1)

    if next_allowed and now < datetime.fromisoformat(next_allowed):
        return stop("retry_after")
    if not disk_ok(min_free_gb):
        return stop("disk_guard")
    # Pages are authoritative. A stale cursor is safe to reconcile only after
    # inspecting every committed page; keep the historical cursor untouched.
    save_state()
    static = {
        "heroes": "/heroes", "teams": "/teams", "leagues": "/leagues", "proPlayers": "/proPlayers",
        "constants_heroes": "/constants/heroes", "constants_game_mode": "/constants/game_mode",
    }
    try:
        for name, endpoint in static.items():
            path = out / "static" / f"{name}.json.gz"
            if path.exists():
                continue
            if not disk_ok(min_free_gb):
                return stop("disk_guard")
            obj = fetch(endpoint)
            if not isinstance(obj, (list, dict)) or not obj:
                raise AcquisitionError(source, "schema", f"Invalid {name} response")
            atomic_json_gz(path, obj)
        while new < page_budget:
            if not disk_ok(min_free_gb):
                return stop("disk_guard")
            query = "?" + urlencode({"less_than_match_id": cursor}) if cursor is not None else ""
            rows = fetch("/proMatches" + query)
            if rows == []:
                return stop("no_more_rows")
            ids = match_ids(rows, cursor)
            next_cursor = min(ids)
            path = pages_dir / f"page_{pages + 1:06d}_{next_cursor}.json.gz"
            # Publish the validated page before advancing its derived cursor.
            # If checkpointing then fails, inspection will recover this page.
            atomic_json_gz(path, rows)
            cursor, pages, new = next_cursor, pages + 1, new + 1
            save_state()
    except AcquisitionError as exc:
        if exc.stage == "rate_limit":
            due = datetime.now(timezone.utc) + timedelta(seconds=exc.retry_after if exc.retry_after is not None else 60)
            save_state(due.isoformat())
            return stop("rate_limit")
        raise
    return stop("budget")


def acquire_thesportsdb(min_free_gb: float) -> dict[str, Any]:
    source = "thesportsdb"
    started = now_iso()
    limiter = RateLimiter(2.05)
    base = "https://www.thesportsdb.com/api/v1/json/123"
    targets = {
        "rugby_union": "Rugby",
        "rugby_league": "Rugby League",
        "lacrosse": "Lacrosse",
        "volleyball": "Volleyball",
        "table_tennis": "Table Tennis",
        "golf": "Golf",
        "boxing": "Boxing",
    }
    calls = 0
    saved = 0
    for sport_dir, sport_name in targets.items():
        out = DATASETS / sport_dir / "raw/thesportsdb"
        leagues_url = base + "/search_all_leagues.php?" + urlencode({"s": sport_name})
        try:
            leagues = request_json(source, leagues_url, limiter=limiter)
            calls += 1
        except AcquisitionError as e:
            record(source, f"{sport_dir}:leagues", "WARN", f"{e.stage}: {e.message}")
            continue
        atomic_json_gz(out / "leagues.json.gz", leagues)
        saved += 1
        league_rows: list[dict[str, Any]] = []
        if isinstance(leagues, dict):
            for v in leagues.values():
                if isinstance(v, list):
                    league_rows.extend([x for x in v if isinstance(x, dict)])
        for league in league_rows[:10]:  # free tier is provider-limited
            lid = league.get("idLeague") or league.get("id")
            if not lid:
                continue
            try:
                seasons = request_json(source, base + "/search_all_seasons.php?" + urlencode({"id": lid}), limiter=limiter)
                calls += 1
                atomic_json_gz(out / "leagues" / str(lid) / "seasons.json.gz", seasons)
                saved += 1
            except AcquisitionError as e:
                record(source, f"{sport_dir}:seasons", "WARN", f"league={lid}: {e.stage}: {e.message}")
                continue
            season_rows: list[dict[str, Any]] = []
            if isinstance(seasons, dict):
                for v in seasons.values():
                    if isinstance(v, list):
                        season_rows.extend([x for x in v if isinstance(x, dict)])
            for season in season_rows[:5]:  # free endpoint itself limits seasons returned
                s = season.get("strSeason") or season.get("season")
                if not s:
                    continue
                try:
                    events = request_json(source, base + "/eventsseason.php?" + urlencode({"id": lid, "s": s}), limiter=limiter)
                    calls += 1
                    atomic_json_gz(out / "leagues" / str(lid) / "seasons" / f"{str(s).replace('/', '-')}.json.gz", events)
                    saved += 1
                except AcquisitionError as e:
                    record(source, f"{sport_dir}:events", "WARN", f"league={lid} season={s}: {e.stage}: {e.message}")
        if not disk_ok(min_free_gb):
            break
    record(source, "acquire", "PARTIAL", f"saved={saved}; calls={calls}; free v1 has endpoint-specific result limits", {"provider_limit": True}, started)
    return {"saved": saved, "calls": calls, "provider_limited": True}


def acquire_motogp(min_free_gb: float) -> dict[str, Any]:
    source = "motogp"
    started = now_iso()
    limiter = RateLimiter(0.8)
    base = "https://api.motogp.pulselive.com/motogp/v1/results"
    out = DATASETS / "motogp/raw/pulselive"
    seasons_path = out / "seasons.json.gz"
    if seasons_path.exists():
        with gzip.open(seasons_path, "rt", encoding="utf-8") as f:
            seasons = json.load(f)
    else:
        seasons = request_json(source, base + "/seasons", limiter=limiter)
        atomic_json_gz(seasons_path, seasons)
    if not isinstance(seasons, list):
        raise AcquisitionError(source, "schema", "seasons response is not a list")

    calls = 0
    saved = 0
    failures = 0
    for season in seasons:
        if not disk_ok(min_free_gb):
            record(source, "disk_guard", "BLOCKED", "disk safety floor reached")
            break
        sid = season.get("id")
        year = season.get("year", "unknown")
        if not sid:
            continue
        season_dir = out / "seasons" / str(year)
        ep = season_dir / "events.json.gz"
        cp = season_dir / "categories.json.gz"
        try:
            if ep.exists():
                with gzip.open(ep, "rt", encoding="utf-8") as f:
                    events = json.load(f)
            else:
                events = request_json(source, base + "/events?" + urlencode({"seasonUuid": sid}), limiter=limiter)
                calls += 1
                atomic_json_gz(ep, events); saved += 1
            if cp.exists():
                with gzip.open(cp, "rt", encoding="utf-8") as f:
                    categories = json.load(f)
            else:
                categories = request_json(source, base + "/categories?" + urlencode({"seasonUuid": sid}), limiter=limiter)
                calls += 1
                atomic_json_gz(cp, categories); saved += 1
        except AcquisitionError as e:
            failures += 1
            record(source, f"season:{year}", "WARN", f"{e.stage}: {e.message}")
            continue
        if not isinstance(events, list) or not isinstance(categories, list):
            failures += 1
            record(source, f"season:{year}", "WARN", "events/categories schema not list")
            continue

        for category in categories:
            cid = category.get("id")
            if not cid:
                continue
            sp = season_dir / "standings" / f"{cid}.json.gz"
            if not sp.exists():
                try:
                    standings = request_json(source, base + "/standings?" + urlencode({"seasonUuid": sid, "categoryUuid": cid}), limiter=limiter)
                    calls += 1
                    atomic_json_gz(sp, standings); saved += 1
                except AcquisitionError as e:
                    failures += 1
                    record(source, f"standings:{year}", "WARN", f"category={cid}: {e.stage}: {e.message}")

        for event in events:
            eid = event.get("id")
            if not eid:
                continue
            for category in categories:
                cid = category.get("id")
                if not cid:
                    continue
                sp = season_dir / "events" / str(eid) / str(cid) / "sessions.json.gz"
                try:
                    if sp.exists():
                        with gzip.open(sp, "rt", encoding="utf-8") as f:
                            sessions = json.load(f)
                    else:
                        sessions = request_json(source, base + "/sessions?" + urlencode({"eventUuid": eid, "categoryUuid": cid}), limiter=limiter)
                        calls += 1
                        atomic_json_gz(sp, sessions); saved += 1
                except AcquisitionError as e:
                    failures += 1
                    if failures <= 20:
                        record(source, f"sessions:{year}", "WARN", f"event={eid} category={cid}: {e.stage}: {e.message}")
                    continue
                if not isinstance(sessions, list):
                    continue
                for session in sessions:
                    sess_id = session.get("id")
                    if not sess_id:
                        continue
                    rp = season_dir / "events" / str(eid) / str(cid) / "classification" / f"{sess_id}.json.gz"
                    if rp.exists():
                        continue
                    try:
                        result = request_json(source, base + f"/session/{sess_id}/classification?test=false", limiter=limiter)
                        calls += 1
                        atomic_json_gz(rp, result); saved += 1
                    except AcquisitionError as e:
                        failures += 1
                        if failures <= 20:
                            record(source, f"classification:{year}", "WARN", f"session={sess_id}: {e.stage}: {e.message}")
        say(f"INFO     {source:18} progress     season={year}; saved={saved}; calls={calls}; failures={failures}")

    status = "PASS" if failures == 0 else "PARTIAL"
    record(source, "acquire", status, f"seasons={len(seasons)}; saved={saved}; calls={calls}; request/schema failures={failures}", {}, started)
    return {"seasons": len(seasons), "saved": saved, "calls": calls, "failures": failures}


def acquire_world_archery(min_free_gb: float) -> dict[str, Any]:
    source = "world_archery"
    started = now_iso()
    limiter = RateLimiter(0.8)
    out = DATASETS / "archery/raw/world_archery"
    page = 1
    saved_pages = 0
    competitions: list[dict[str, Any]] = []
    while True:
        if not disk_ok(min_free_gb):
            break
        p = out / "competitions" / f"page_{page:05d}.json.gz"
        if p.exists():
            with gzip.open(p, "rt", encoding="utf-8") as f:
                obj = json.load(f)
        else:
            url = "https://api.worldarchery.org/v3/COMPETITIONS/?" + urlencode({
                "StartDate": "1900-01-01", "EndDate": f"{CURRENT_YEAR}-12-31",
                "WithResults": "true", "Detailed": "true", "RBP": 100, "Page": page,
            })
            obj = request_json(source, url, limiter=limiter)
            atomic_json_gz(p, obj); saved_pages += 1
        if not isinstance(obj, dict) or not isinstance(obj.get("items"), list):
            raise AcquisitionError(source, "schema", f"competitions page {page} missing items")
        competitions.extend(obj["items"])
        pi = obj.get("pageInfo") or {}
        total = int(pi.get("totalResults") or len(competitions))
        per = int(pi.get("resultsPerPage") or 100)
        if not obj["items"] or page * per >= total:
            break
        page += 1
        if page > 1000:
            raise AcquisitionError(source, "pagination", "competition pagination exceeded 1000 pages")

    medallists_saved = 0
    medallist_failures = 0
    for comp in competitions:
        if not disk_ok(min_free_gb):
            break
        cid = comp.get("ID") or comp.get("Id") or comp.get("CompId")
        if not cid:
            continue
        p = out / "medallists" / f"{cid}.json.gz"
        if p.exists():
            continue
        url = "https://api.worldarchery.org/v3/COMPETITIONMEDALLISTS/?" + urlencode({"CompId": cid, "RBP": "All", "Page": 1})
        try:
            obj = request_json(source, url, limiter=limiter, retries=3)
            atomic_json_gz(p, obj); medallists_saved += 1
        except AcquisitionError as e:
            medallist_failures += 1
            if medallist_failures <= 20:
                record(source, "medallists", "WARN", f"competition={cid}: {e.stage}: {e.message}")

    status = "PASS" if medallist_failures == 0 else "PARTIAL"
    record(source, "acquire", status, f"competitions={len(competitions)}; pages_new={saved_pages}; medallists_new={medallists_saved}; failures={medallist_failures}", {}, started)
    return {"competitions": len(competitions), "pages_new": saved_pages, "medallists_new": medallists_saved, "failures": medallist_failures}


def acquire_nascar(min_free_gb: float) -> dict[str, Any]:
    source = "nascar"
    started = now_iso()
    limiter = RateLimiter(0.8)
    out = DATASETS / "nascar/raw/nascar_feed"
    saved = 0
    failures = 0
    for year in range(2000, CURRENT_YEAR + 1):
        for series_id in (1, 2, 3):
            if not disk_ok(min_free_gb):
                record(source, "disk_guard", "BLOCKED", "disk safety floor reached")
                return {"saved": saved, "failures": failures, "disk_guard": True}
            p = out / str(year) / f"series_{series_id}_races.json.gz"
            if p.exists():
                continue
            url = "https://feed.nascar.com/api/races?" + urlencode({"series_id": series_id, "race_season": year, "v": 1})
            try:
                obj = request_json(source, url, limiter=limiter)
                atomic_json_gz(p, obj); saved += 1
            except AcquisitionError as e:
                failures += 1
                if failures <= 20:
                    record(source, f"{year}:series{series_id}", "WARN", f"{e.stage}: {e.message}")
    status = "PASS" if failures == 0 else "PARTIAL"
    record(source, "acquire", status, f"new season-series files={saved}; failures={failures}", {}, started)
    return {"saved": saved, "failures": failures}


def acquire_ijf(min_free_gb: float) -> dict[str, Any]:
    source = "ijf"
    started = now_iso()
    limiter = RateLimiter(0.8)
    out = DATASETS / "judo/raw/ijf"
    list_url = "https://data.ijf.org/api/get_json?params%5Baction%5D=competition.get_list"
    obj = request_json(source, list_url, limiter=limiter)
    atomic_json_gz(out / "competitions.json.gz", obj)
    ids = sorted(set(str(x) for x in recursive_values(obj, "id_competition") if x is not None))
    if not ids:
        raise AcquisitionError(source, "schema", "no id_competition values found")
    # Deep crawl is intentionally capped because IJF documents no public bulk/rate-limit policy.
    # Most-recent ordering is not guaranteed, so this is explicitly a partial crawl.
    selected = ids[-500:]
    saved = 0
    failures = 0
    for cid in selected:
        if not disk_ok(min_free_gb):
            break
        p = out / "competitions" / cid / "categories_full.json.gz"
        if p.exists():
            continue
        url = "https://data.ijf.org/api/get_json?" + urlencode({
            "params[action]": "competition.categories_full",
            "params[id_competition]": cid,
        })
        try:
            cat = request_json(source, url, limiter=limiter)
            atomic_json_gz(p, cat); saved += 1
        except AcquisitionError as e:
            failures += 1
            if failures <= 20:
                record(source, "categories", "WARN", f"competition={cid}: {e.stage}: {e.message}")
    status = "PARTIAL" if failures == 0 else "PARTIAL"
    record(source, "acquire", status, f"competition list archived; categories for up to {len(selected)} competitions; new={saved}; failures={failures}; deep contest crawl intentionally not automated", {"partial_reason": "undocumented/rate policy"}, started)
    return {"competition_ids": len(ids), "selected": len(selected), "saved": saved, "failures": failures, "partial": True}


def acquire_ifsc_discovery() -> dict[str, Any]:
    source = "ifsc"
    started = now_iso()
    out = DATASETS / "sport_climbing/raw/ifsc"
    out.mkdir(parents=True, exist_ok=True)
    candidates = [
        "https://dapi.ifsc-climbing.org/openapi.json",
        "https://dapi.ifsc-climbing.org/swagger.json",
        "https://dapi.ifsc-climbing.org/docs",
        "https://dapi.ifsc-climbing.org/api/docs",
    ]
    found: list[dict[str, Any]] = []
    root = SESSION.get("https://dapi.ifsc-climbing.org/", timeout=60)
    (out / "root.html").write_text(root.text, encoding="utf-8")
    for url in candidates:
        try:
            r = SESSION.get(url, timeout=45)
            found.append({"url": url, "status": r.status_code, "content_type": r.headers.get("Content-Type"), "bytes": len(r.content)})
            if r.status_code == 200 and r.content:
                name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("/")[-1] or "index")
                (out / name).write_bytes(r.content)
        except Exception as e:
            found.append({"url": url, "error": f"{type(e).__name__}: {e}"})
    atomic_json(out / "discovery.json", found)
    record(source, "acquire", "PARTIAL", "distribution API root verified; common OpenAPI/doc locations archived when available; no guessed bulk crawl", {"discovery": found}, started)
    return {"discovery": found, "partial": True}


ACQUIRE_FUNCS: dict[str, Callable[..., dict[str, Any]]] = {}


def manifest_classification_report() -> None:
    if not MANIFEST.exists():
        return
    rows = load_manifest()
    mapping = {
        "SportsDataverse (sportsdataverse-py)": "IMPLEMENTED:sportsdataverse",
        "Jeff Sackmann tennis archive": "ALREADY_DOWNLOADED",
        "Jolpica F1": "ALREADY_DOWNLOADED",
        "OpenF1": "IMPLEMENTED:openf1",
        "Greco1899 UFCStats CSV archive": "ALREADY_DOWNLOADED",
        "OpenPowerlifting": "ALREADY_DOWNLOADED",
        "TheSportsDB API": "IMPLEMENTED_LIMITED:thesportsdb",
        "Squiggle AFL API": "IMPLEMENTED:squiggle",
        "BWF Match Data archive": "ALREADY_DOWNLOADED",
        "International Judo Federation public API": "IMPLEMENTED_PARTIAL:ijf",
        "World Taekwondo Results": "MANUAL_DISCOVERY_REQUIRED",
        "NASCAR Feed API": "IMPLEMENTED:nascar",
        "MotoGP Pulselive Results API": "IMPLEMENTED:motogp",
        "FIA World Endurance Championship Results": "MANUAL_DISCOVERY_REQUIRED",
        "FIS Calendar & Results / XML": "SEMANTIC_REVIEW_XML_IS_SUBMISSION_FORMAT_NOT_VERIFIED_PUBLIC_FEED",
        "World Archery Results API": "IMPLEMENTED_PARTIAL:world_archery",
        "FIE Results + public historical dataset": "ALREADY_DOWNLOADED",
        "UIPM Results / XML / Excel": "MANUAL_DISCOVERY_REQUIRED",
        "IFSC Distribution API": "DISCOVERY_ONLY:ifsc",
        "OpenDota API": "IMPLEMENTED:opendota",
        "CS2 Demo Archive + demoparser2": "DEFERRED_HUGE_~113GB",
    }
    covered = 0
    unknown: list[dict[str, Any]] = []
    classified: list[dict[str, Any]] = []
    for r in rows:
        provider = str(r.get("provider"))
        cls = mapping.get(provider, "UNKNOWN")
        rr = {"sport": r.get("sport"), "provider": provider, "classification": cls}
        classified.append(rr)
        if cls == "UNKNOWN":
            unknown.append(rr)
        else:
            covered += 1
    atomic_json(DIAG_DIR / "manifest_adapter_coverage.json", classified)
    status = "PASS" if not unknown else "FAIL"
    record("manifest", "adapter_coverage", status, f"classified {covered}/{len(rows)} manifest entries; unknown={len(unknown)}", {"unknown": unknown})


def selected_sdv_manifest(root: Path) -> Path:
    state = root / "acquisition_state"
    current = state / "sportsdataverse_selected_assets_v2.json"
    return current if current.is_file() else state / "sportsdataverse_selected_assets.json"


def audit_sdv_assets(root: Path) -> dict[str, Any]:
    root = root.resolve()
    manifest = selected_sdv_manifest(root)
    if not manifest.is_file():
        return {"manifest_present": False}
    counts = {"selected": 0, "present": 0, "size_matches": 0, "size_mismatches": 0,
              "size_unknown": 0, "missing": 0, "invalid_or_duplicate_paths": 0, "bytes": 0}
    entries = json.loads(manifest.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError("SportsDataverse selected asset manifest must be a JSON array")
    seen = set()
    for item in entries:
        counts["selected"] += 1
        parts = [item.get(field) if isinstance(item, dict) else None for field in ("sport", "tag", "name")]
        if not all(isinstance(value, str) and value not in {"", ".", ".."}
                   and "/" not in value and "\\" not in value for value in parts):
            counts["invalid_or_duplicate_paths"] += 1
            continue
        sport, tag, name = parts
        relative = Path(sport) / "raw/sportsdataverse" / tag / name
        key = relative.as_posix().casefold()
        path = root / relative
        if key in seen or not path.resolve().is_relative_to(root):
            counts["invalid_or_duplicate_paths"] += 1
            continue
        seen.add(key)
        if not path.is_file():
            counts["missing"] += 1
            continue
        size = path.stat().st_size
        counts["present"] += 1
        counts["bytes"] += size
        expected = item.get("size")
        if type(expected) is not int or expected < 0:
            counts["size_unknown"] += 1
        else:
            counts["size_matches" if size == expected else "size_mismatches"] += 1
    return {"manifest_present": True, **counts}


def audit_local(root: Path, sources=None) -> dict[str, Any]:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Dataset root must be a directory")
    targets = {
        "openf1": [root / "formula_1/raw/openf1"],
        "squiggle": [root / "australian_rules/raw/squiggle"],
        "opendota": [root / "esports_dota2/raw/opendota"],
        "thesportsdb": sorted(root.glob("*/raw/thesportsdb")),
        "motogp": [root / "motogp/raw/pulselive"],
        "world_archery": [root / "archery/raw/world_archery"],
        "nascar": [root / "nascar/raw/nascar_feed"],
        "ijf": [root / "judo/raw/ijf"],
        "ifsc": [root / "sport_climbing/raw/ifsc"],
    }
    inventory = {}
    for source, paths in targets.items():
        if sources is not None and source not in sources:
            continue
        files = size = checked = invalid = 0
        samples = []
        for directory in paths:
            if not directory.resolve().is_relative_to(root):
                continue
            for path in sorted(directory.rglob("*")):
                if path.name.startswith(".") or path.is_symlink() or not path.is_file():
                    continue
                files += 1
                size += path.stat().st_size
                if path.name.endswith(".json.gz"):
                    checked += 1
                    if not validate_json_gz(path)[0]:
                        invalid += 1
                        if len(samples) < 20:
                            samples.append(path.relative_to(root).as_posix())
        inventory[source] = {"files": files, "bytes": size, "json_gzip_checked": checked,
                             "invalid_json_gzip": invalid, "invalid_path_sample": samples}
    assets = (audit_sdv_assets(root) if sources is None or "sportsdataverse" in sources
              else {"manifest_present": False, "status": "not_selected"})
    return {"sources": inventory, "sportsdataverse_selected": assets}


def audit_failed(report: dict[str, Any]) -> bool:
    assets = report["sportsdataverse_selected"]
    return any(row["invalid_json_gzip"] for row in report["sources"].values()) or any(
        assets.get(field) for field in ("missing", "size_mismatches", "invalid_or_duplicate_paths")
    )


def verify_new_acquisitions(sources=None) -> bool:
    report = audit_local(DATASETS, sources)
    for source, row in report["sources"].items():
        status = "FAIL" if row["invalid_json_gzip"] else "PASS" if row["files"] else "WARN"
        record(source, "post_verify", status,
               f"files={row['files']}; size={human_bytes(row['bytes'])}; "
               f"checked={row['json_gzip_checked']}; invalid={row['invalid_json_gzip']}", row)
    assets = report["sportsdataverse_selected"]
    status = "WARN"
    if assets["manifest_present"]:
        status = "FAIL" if any(assets[k] for k in ("missing", "size_mismatches", "invalid_or_duplicate_paths")) else "PASS"
    if assets.get("status") != "not_selected":
        record("sportsdataverse", "post_verify", status, "Selected asset presence and byte lengths", assets)
    return not audit_failed(report)


def write_summary(extra: dict[str, Any] | None = None) -> None:
    with RESULT_LOCK:
        rows = [asdict(x) for x in RESULTS]
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[r["status"]] = status_counts.get(r["status"], 0) + 1
    summary = {
        "generated_at": now_iso(),
        "repo": str(ROOT),
        "free_gb": round(free_gb(), 2),
        "status_counts": status_counts,
        "results": rows,
        "extra": extra or {},
    }
    atomic_json(SUMMARY_JSON, summary)
    with SUMMARY_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["source", "stage", "status", "message", "started_at", "finished_at"])
        w.writeheader()
        for r in rows:
            w.writerow({k: r[k] for k in w.fieldnames})
    lines = [
        "# Acquisition diagnostics", "",
        f"Generated: {summary['generated_at']}", "",
        f"Free disk: {summary['free_gb']} GB", "",
        "## Status counts", "",
        "| Status | Count |", "|---|---:|",
    ]
    for status in sorted(status_counts, key=lambda s: STATUS_ORDER.get(s, 99)):
        lines.append(f"| {status} | {status_counts[status]} |")
    lines += ["", "## Results", "", "| Source | Stage | Status | Message |", "|---|---|---|---|"]
    for r in rows:
        msg = str(r["message"]).replace("|", "\\|").replace("\n", " ")
        lines.append(f"| {r['source']} | {r['stage']} | {r['status']} | {msg} |")
    SUMMARY_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def acquire_all(args: argparse.Namespace, smoke: dict[str, bool]) -> dict[str, Any]:
    jobs: dict[str, Callable[[], dict[str, Any]]] = {}
    if smoke.get("sportsdataverse"):
        jobs["sportsdataverse"] = lambda: acquire_sportsdataverse(args.min_free_gb)
    if smoke.get("openf1"):
        if args.openf1_session is None:
            jobs["openf1"] = lambda: acquire_openf1(args.min_free_gb, args.include_heavy_openf1)
        else:
            jobs["openf1"] = lambda: acquire_openf1_session(args.min_free_gb, args.openf1_session)
    if smoke.get("squiggle"):
        jobs["squiggle"] = lambda: acquire_squiggle(args.min_free_gb)
    if smoke.get("opendota"):
        jobs["opendota"] = lambda: acquire_opendota(args.min_free_gb, args.opendota_pages)
    if smoke.get("thesportsdb"):
        jobs["thesportsdb"] = lambda: acquire_thesportsdb(args.min_free_gb)
    if smoke.get("motogp"):
        jobs["motogp"] = lambda: acquire_motogp(args.min_free_gb)
    if smoke.get("world_archery"):
        jobs["world_archery"] = lambda: acquire_world_archery(args.min_free_gb)
    if smoke.get("nascar"):
        jobs["nascar"] = lambda: acquire_nascar(args.min_free_gb)
    if smoke.get("ijf"):
        jobs["ijf"] = lambda: acquire_ijf(args.min_free_gb)
    if smoke.get("ifsc"):
        jobs["ifsc"] = acquire_ifsc_discovery

    for name in smoke:
        if not smoke[name]:
            record(name, "acquire", "SKIP", "not started because smoke test failed")

    outputs: dict[str, Any] = {}
    with ThreadPoolExecutor(max_workers=args.source_workers) as ex:
        future_map = {ex.submit(fn): name for name, fn in jobs.items()}
        for future in as_completed(future_map):
            name = future_map[future]
            try:
                outputs[name] = future.result()
            except AcquisitionError as e:
                outputs[name] = {"error": f"{e.stage}: {e.message}"}
                record(name, "acquire", "FAIL", f"{e.stage}: {e.message}", {"retryable": e.retryable})
            except Exception as e:
                outputs[name] = {"error": f"{type(e).__name__}: {e}"}
                record(name, "acquire", "FAIL", f"{type(e).__name__}: {e}", {"traceback": traceback.format_exc()})
    return outputs


def parse_args(argv=None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Resumable, diagnostic sports-data acquisition runner")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--list-sources", action="store_true")
    mode.add_argument("--status", action="store_true", help="Read saved diagnostics and selected checkpoint status")
    mode.add_argument("--audit-local", action="store_true", help="Read existing files only; JSON on stdout")
    mode.add_argument("--preflight", action="store_true")
    mode.add_argument("--smoke", action="store_true")
    mode.add_argument("--verify", action="store_true")
    mode.add_argument("--run", action="store_true")
    mode.add_argument("--all", action="store_true")
    p.add_argument("--min-free-gb", type=float, default=DEFAULT_MIN_FREE_GB)
    p.add_argument("--source-workers", type=int, default=5)
    p.add_argument("--opendota-pages", type=int, default=2800)
    p.add_argument("--openf1-session", type=int, help="One OpenF1 session with drivers, laps, pit and results")
    p.add_argument("--include-heavy-openf1", action="store_true", help="also download OpenF1 car_data and location")
    p.add_argument("--allow-existing-job", action="store_true")
    p.add_argument("--data-root", type=Path, help="Existing dataset root")
    p.add_argument("--source", choices=sorted(SMOKE_FUNCS), action="append",
                   help="Limit adapters, network checks and local format checks; repeat to select more")
    args = p.parse_args(argv)
    if args.openf1_session is not None and (
            args.openf1_session < 1 or not args.run or set(args.source or []) != {"openf1"}
            or args.include_heavy_openf1):
        p.error("--openf1-session requires --run --source openf1 without heavy endpoints")
    if args.source_workers < 1 or args.opendota_pages < 1 or args.min_free_gb < 0:
        p.error("worker/page counts must be positive and the disk floor nonnegative")
    return args


def local_status(root: Path, sources=None) -> dict[str, Any]:
    diag = root / "acquisition_diagnostics"
    paths = list((diag / "runs").glob("*/summary.json"))
    if (diag / "summary.json").is_file():
        paths.append(diag / "summary.json")
    latest = {}
    for path in sorted(paths, key=lambda p: (p.stat().st_mtime_ns, p.as_posix())):
        summary = json.loads(path.read_text())
        for row in summary["results"]:
            name = row["source"]
            if name in SMOKE_FUNCS and (sources is None or name in sources):
                latest.setdefault(name, {})[row["stage"]] = {
                    "status": row["status"], "finished_at": row["finished_at"]
                }
    result = {"latest_by_source_and_stage": latest}
    if sources is None or "opendota" in sources:
        result["opendota_archive"] = opendota_status(root)
    return result


def configure_output(root: Path) -> None:
    global DATASETS, LOG_DIR, STATE_DIR, DIAG_DIR, EVENT_LOG, SUMMARY_JSON, SUMMARY_CSV, SUMMARY_MD
    DATASETS = root
    LOG_DIR = root / "download_logs"
    STATE_DIR = root / "acquisition_state"
    DIAG_DIR = root / "acquisition_diagnostics/runs" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S.%fZ")
    DIAG_DIR.mkdir(parents=True, exist_ok=False)
    EVENT_LOG = DIAG_DIR / "events.jsonl"
    SUMMARY_JSON = DIAG_DIR / "summary.json"
    SUMMARY_CSV = DIAG_DIR / "summary.csv"
    SUMMARY_MD = DIAG_DIR / "summary.md"
    RESULTS.clear()


def main(argv=None) -> int:
    args = parse_args(argv)
    sources = set(args.source) if args.source else None
    root = args.data_root or MANIFEST.parent
    try:
        if args.list_sources:
            registry = json.loads(REGISTRY.read_text())["sports"]
            print(json.dumps({"acquisition_adapters": sorted(SMOKE_FUNCS), "registry": registry}, indent=2))
            return 0
        root = root.resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Dataset root must be a directory")
        if args.status:
            print(json.dumps(local_status(root, sources), indent=2))
            return 0
        if args.audit_local:
            report = audit_local(root, sources)
            print(json.dumps(report, indent=2))
            return 1 if audit_failed(report) else 0
        if not args.verify and SESSION is None:
            raise ValueError("Install requests before using the network-enabled modes")
        configure_output(root)
    except (OSError, ValueError, TypeError, KeyError) as exc:
        print(f"Acquisition setup error: {exc}", file=sys.stderr)
        return 2
    say(f"START repo={ROOT}")
    say(f"free disk={free_gb():.1f} GB; safety floor={args.min_free_gb:.1f} GB")

    manifest_classification_report()

    if args.preflight or args.all or args.run:
        if not preflight(args.min_free_gb, args.allow_existing_job, sources):
            record("runner", "preflight", "BLOCKED", "critical preflight check failed; acquisition not started")
            write_summary()
            return 2

    if args.verify:
        if sources is None:
            verify_existing_downloads()
        good = verify_new_acquisitions(sources)
        write_summary()
        return 0 if good else 1

    smoke: dict[str, bool] = {}
    if args.smoke or args.all or args.run:
        if sources is None:
            verify_existing_downloads()
        skip = {"opendota"} if args.all or args.run else set()
        if args.openf1_session is not None:
            skip.add("openf1")
        smoke = run_smoke_tests(sources, skip=skip)
        passed = sum(1 for name, eligible in smoke.items() if name not in skip and eligible)
        failed = sum(1 for eligible in smoke.values() if not eligible)
        record("runner", "smoke_summary", "PASS" if failed == 0 else "WARN",
               f"source smoke tests: {passed} passed, {failed} failed, {len(smoke.keys() & skip)} delegated",
               {"smoke": smoke})
        if args.smoke and not (args.run or args.all):
            write_summary({"smoke": smoke})
            return 0 if passed else 3

    outputs: dict[str, Any] = {}
    good = True
    if args.run or args.all:
        if sources is None:
            record("cs2", "acquire", "DEFERRED", "~113 GB archive deliberately not downloaded; use separate storage/explicit workflow")
            record("fis_xml", "classification", "WARN", "FIS XML documentation verifies an interchange/submission format, not a verified public bulk result-download feed; registry status should be reviewed")
            record("taekwondo", "acquire", "DEFERRED", "official downloadable result books require event-page discovery; no verified bulk endpoint")
            record("wec", "acquire", "DEFERRED", "official structured results available, but no stable bulk/API adapter verified")
            record("modern_pentathlon", "acquire", "DEFERRED", "UIPM event pages expose XML/Excel, but event-link discovery adapter is not yet verified")
        outputs = acquire_all(args, smoke)
        good = verify_new_acquisitions(sources) and all(smoke.values()) and not any(
            "error" in x or x.get("disk_guard") or x.get("stopped") in {"rate_limit", "retry_after", "disk_guard"}
            for x in outputs.values()
        )

    write_summary({"outputs": outputs, "smoke": smoke})
    say(f"FINISHED. Summary: {SUMMARY_MD.relative_to(DATASETS)}")
    return 0 if good else 1


if __name__ == "__main__":
    raise SystemExit(main())
