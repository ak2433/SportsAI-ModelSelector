"""Exercise acquisition recovery and the targeted interface entirely offline."""

from datetime import datetime, timezone
import gzip
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import acquire_remaining_verified as runner
from opendota_checkpoint import inspect_archive, retry_delay, single_writer
from restore_squiggle_season import restore


class OpenDotaTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.out, self.legacy, self.state = runner.opendota_paths(self.root)
        self.pages = self.out / "pro_matches"
        for static in ("heroes", "teams", "leagues", "proPlayers", "constants_heroes", "constants_game_mode"):
            runner.atomic_json_gz(self.out / "static" / f"{static}.json.gz", [{"id": 1}])
        runner.atomic_json_gz(self.pages / "page_000001_10.json.gz", [{"match_id": 11}, {"match_id": 10}])
        runner.atomic_json(self.legacy, {"pages_total": 1, "less_than_match_id": 10})

    def acquire(self, budget=1):
        with patch.object(runner, "DATASETS", self.root), patch.object(runner, "record"):
            return runner.acquire_opendota(0, page_budget=budget)

    def test_interruption_after_page_keeps_data_and_resume_uses_verified_cursor(self):
        original = self.legacy.read_bytes()
        write = runner.atomic_json

        def interrupted(path, state):
            if state["pages_total"] == 2:
                raise KeyboardInterrupt
            write(path, state)

        with patch.object(runner, "atomic_json", side_effect=interrupted), \
                patch.object(runner, "request_json", return_value=[{"match_id": 9}, {"match_id": 8}]):
            with self.assertRaises(KeyboardInterrupt):
                self.acquire()
        self.assertTrue((self.pages / "page_000002_8.json.gz").is_file())
        self.assertEqual(runner.opendota_status(self.root)["cursor"], 8)
        with patch.object(runner, "request_json", return_value=[{"match_id": 7}]) as request:
            self.assertEqual(self.acquire()["cursor"], 7)
        self.assertIn("less_than_match_id=8", request.call_args.args[1])
        self.assertEqual(self.legacy.read_bytes(), original)

    def test_duplicate_and_malformed_responses_do_not_change_page_files(self):
        for response in ([{"match_id": 10}], [{"match_id": 9}, {"match_id": 9}], {"error": "API"}, [{}]):
            with self.subTest(response=response), patch.object(runner, "request_json", return_value=response):
                with self.assertRaises(ValueError):
                    self.acquire()
                self.assertEqual(len(list(self.pages.glob("*.gz"))), 1)

    def test_archive_detects_repeated_match_missing_page_and_ahead_state(self):
        path = self.pages / "page_000002_9.json.gz"
        runner.atomic_json_gz(path, [{"match_id": 10}, {"match_id": 9}])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            inspect_archive(self.pages)
        path.rename(self.pages / "page_000003_9.json.gz")
        with self.assertRaisesRegex(ValueError, "Missing or duplicate"):
            inspect_archive(self.pages)
        (self.pages / "page_000003_9.json.gz").unlink()
        with self.assertRaisesRegex(ValueError, "ahead"):
            inspect_archive(self.pages, {"pages_total": 2, "less_than_match_id": 7})

    def test_rate_limit_persists_and_blocks_early_resume(self):
        response = SimpleNamespace(status_code=429, headers={"Retry-After": "123"})
        client = SimpleNamespace(get=lambda *a, **k: response)
        with patch.object(runner, "SESSION", client):
            self.assertEqual(self.acquire()["stopped"], "rate_limit")
        state = json.loads(self.state.read_text())
        self.assertGreater(datetime.fromisoformat(state["retry_not_before"]), datetime.now(timezone.utc))
        with patch.object(runner, "request_json") as request:
            self.assertEqual(self.acquire()["stopped"], "retry_after")
            request.assert_not_called()
        now = datetime(2026, 12, 1, tzinfo=timezone.utc)
        self.assertEqual(retry_delay("Tue, 01 Dec 2026 00:01:00 GMT", now), 60)
        self.assertEqual(retry_delay("0"), 0)
        self.assertEqual(retry_delay(None), 60)

    def test_smoke_obeys_existing_cooldown_without_network(self):
        due = datetime(2099, 1, 1, tzinfo=timezone.utc).isoformat()
        runner.atomic_json(self.state, {"pages_total": 1, "less_than_match_id": 10,
                                       "retry_not_before": due})
        with patch.object(runner, "DATASETS", self.root), patch.object(runner, "record"), \
                patch.object(runner, "request_json") as request:
            self.assertFalse(runner.smoke_opendota())
        request.assert_not_called()

    def test_writer_lock_excludes_second_writer(self):
        lock = self.state.with_suffix(".lock")
        with single_writer(lock), self.assertRaisesRegex(ValueError, "Another OpenDota"):
            self.acquire()


class TargetedTests(unittest.TestCase):
    def test_smoke_calls_only_requested_adapter(self):
        with patch.dict(runner.SMOKE_FUNCS, {"openf1": lambda: True,
                        "opendota": lambda: self.fail("called unrelated adapter")}, clear=True):
            self.assertEqual(runner.run_smoke_tests({"openf1"}), {"openf1": True})

    def test_single_openf1_session_uses_only_four_endpoints_and_skips_cached_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            out = root / "formula_1/raw/openf1"
            runner.atomic_json_gz(out / "sessions/2024.json.gz",
                                  [{"session_key": 9523, "date_start": "2024-05-26T13:00:00"}])
            with patch.object(runner, "DATASETS", root), patch.object(runner, "record"), \
                    patch.object(runner, "request_json", return_value=[{"session_key": 9523}]) as network:
                result = runner.acquire_openf1_session(0, 9523)
                self.assertEqual(network.call_count, 4)
                self.assertTrue(all(call.args[1].endswith("?session_key=9523") for call in network.call_args_list))
                self.assertEqual(len(result["saved"]), 5)
                runner.acquire_openf1_session(0, 9523)
                self.assertEqual(network.call_count, 4)

    def test_squiggle_backup_and_repeated_call_are_safe(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "australian_rules/raw/squiggle/games/1909.json.gz"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"old corrupt bytes")
            headers = {}
            game = {"id": 7, "date": "1909-05-01 15:00:00", "year": 1909, "complete": 100,
                    "hteam": "A", "ateam": "B", "hscore": 8, "hgoals": 1, "hbehinds": 2,
                    "ascore": 6, "agoals": 1, "abehinds": 0}

            def fetch(request, timeout, payload):
                headers.update(request.headers)
                reply = io.BytesIO(json.dumps(payload).encode())
                reply.geturl = request.get_full_url
                return reply

            with self.assertRaises(ValueError):
                restore(root, 1909, 1, root / "backup", lambda *a, **k: fetch(*a, **k, payload={"games": []}))
            self.assertEqual(target.read_bytes(), b"old corrupt bytes")
            result = restore(root, 1909, 1, root / "backup", lambda *a, **k: fetch(*a, **k, payload={"games": [game]}))
            self.assertEqual((root / "backup" / result["backup_file"]).read_bytes(), b"old corrupt bytes")
            self.assertEqual(json.loads(gzip.decompress(target.read_bytes()))["games"], [game])
            self.assertIn("SportsAI research", headers["User-agent"])
            self.assertEqual(restore(root, 1909, 1, root / "backup",
                                     lambda *a, **k: self.fail("downloaded existing valid file"))["status"], "already_valid")
