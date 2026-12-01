"""Offline regression tests. Every network-producing helper is mocked."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import acquire_remaining_verified as runner


class AcquisitionTests(unittest.TestCase):
    def test_offline_audit_checks_all_directories_and_leaves_bytes_intact(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            good = root / "rugby_union/raw/thesportsdb/good.json.gz"
            runner.atomic_json_gz(good, {"pass": True})
            another = root / "volleyball/raw/thesportsdb/another.json.gz"
            runner.atomic_json_gz(another, [])
            bad = root / "australian_rules/raw/squiggle/games/1909.json.gz"
            bad.parent.mkdir(parents=True)
            bad.write_bytes(b"invalid gzip")
            snapshot = {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}
            with patch.object(runner, "SESSION", None), redirect_stdout(StringIO()) as output:
                self.assertEqual(runner.main(["--audit-local", "--data-root", directory]), 1)
            report = json.loads(output.getvalue())
            self.assertEqual(report["sources"]["thesportsdb"]["json_gzip_checked"], 2)
            self.assertEqual(report["sources"]["squiggle"]["invalid_json_gzip"], 1)
            self.assertFalse(report["sportsdataverse_selected"]["manifest_present"])
            self.assertEqual({p: p.read_bytes() for p in root.rglob("*") if p.is_file()}, snapshot)

    def test_asset_inventory_does_not_confuse_manifest_rows_with_downloads(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            base = root / "basketball/raw/sportsdataverse/nba"
            base.mkdir(parents=True)
            (base / "good.parquet").write_bytes(b"ok")
            (base / "wrong.parquet").write_bytes(b"x")
            records = [{"sport": "basketball", "tag": "nba", "name": name, "size": 2}
                       for name in ("good.parquet", "GOOD.parquet", "wrong.parquet",
                                    "missing.parquet", "../outside")]
            runner.atomic_json(root / "acquisition_state/sportsdataverse_selected_assets.json", records)
            result = runner.audit_sdv_assets(root)
            self.assertEqual(result["selected"], 5)
            self.assertEqual(result["present"], 2)
            self.assertEqual(result["size_matches"], 1)
            self.assertEqual(result["size_mismatches"], 1)
            self.assertEqual(result["missing"], 1)
            self.assertEqual(result["invalid_or_duplicate_paths"], 2)

    def test_no_mode_and_invalid_archive_path_do_not_start_downloads(self):
        with patch.object(runner, "request_json") as network, redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit) as caught:
                runner.main([])
            self.assertEqual(caught.exception.code, 2)
            with tempfile.TemporaryDirectory() as directory:
                missing = Path(directory) / "missing"
                self.assertEqual(runner.main(["--audit-local", "--data-root", str(missing)]), 2)
                self.assertFalse(missing.exists())
        network.assert_not_called()

    def test_corrupt_existing_archives_are_preserved_before_network_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            paths = [root / "australian_rules/raw/squiggle/games/1909.json.gz",
                     root / "formula_1/raw/openf1/sessions/2023.json.gz"]
            for path in paths:
                path.parent.mkdir(parents=True)
                path.write_bytes(b"corrupt")
            with patch.object(runner, "DATASETS", root), patch.object(runner, "request_json") as request:
                for acquire in (runner.acquire_squiggle, runner.acquire_openf1):
                    with self.assertRaisesRegex(runner.AcquisitionError, "Preserved invalid"):
                        acquire(45)
            request.assert_not_called()
            self.assertTrue(all(path.read_bytes() == b"corrupt" for path in paths))

    def test_inventory_reconciles_every_asset_when_disk_floor_is_hit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_release = [{
                "tag_name": "nba-test",
                "assets": [{"name": f"data{i}.parquet", "browser_download_url": "https://example.invalid",
                            "size": i} for i in range(1, 4)],
            }]
            with patch.object(runner, "DATASETS", root), patch.object(runner, "ROOT", root), \
                    patch.object(runner, "STATE_DIR", root / "acquisition_state"), \
                    patch.object(runner, "request_json", return_value=fake_release), \
                    patch.object(runner, "download_file", side_effect=lambda *a, expected_size, **k:
                                 {1: "disk_guard", 2: "exists", 3: "downloaded"}[expected_size]), \
                    patch.object(runner, "as_completed", side_effect=lambda submitted: iter(submitted)), \
                    patch.object(runner, "record") as report, patch.object(runner, "say"):
                result = runner.acquire_sportsdataverse(45)
            self.assertEqual([result[k] for k in ("selected", "disk_guard", "exists", "downloaded")],
                             [3, 1, 1, 1])
            self.assertEqual(report.call_args.args[2], "PARTIAL")

    def test_live_pid_without_process_details_blocks_preflight(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "acquire_remaining_verified.pid").write_text("4321")
            with patch.object(runner, "LOG_DIR", root), patch.object(runner, "process_alive", return_value=True), \
                    patch.object(runner.os, "getpid", return_value=1234), \
                    patch.object(runner, "DIAG_DIR", root), patch.object(runner, "free_gb", return_value=90), \
                    patch.object(runner, "record") as report, patch.object(runner.socket, "gethostbyname", return_value="0.0.0.0"), \
                    patch.object(runner.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "")):
                self.assertFalse(runner.preflight(45))
                self.assertTrue(runner.preflight(45, allow_existing_job=True))
            stages = [call.args[:3] for call in report.call_args_list]
            self.assertIn(("preflight", "old_job", "FAIL"), stages)


if __name__ == "__main__":
    unittest.main()
