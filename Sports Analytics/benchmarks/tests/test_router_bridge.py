from contextlib import closing, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from benchmarks.research.benchmark import digest
from benchmarks.research.router_bridge import DEFAULT_ROUTER, ROOT, VERSION, score_receipts, select, selection_subset

from test_research_release import example, ref, release


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class RouterBridgeTests(unittest.TestCase):
    def test_actual_router_and_scoring_boundary(self):
        question = example(evidence="Team | hits\nExample A | 7")
        public, private = release([question], [ref("a", "numeric", 7)])
        with TemporaryDirectory() as directory:
            output = Path(directory)
            original = select(public, DEFAULT_ROUTER, output)
            replay = select(public, DEFAULT_ROUTER, output)
        decision = original["decisions"][0]
        self.assertTrue(decision["selected_model"])
        self.assertEqual(decision["selected_model"], replay["decisions"][0]["selected_model"])
        self.assertEqual(decision["prompt_sha256"], replay["decisions"][0]["prompt_sha256"])
        self.assertGreaterEqual(decision["selection_latency_ms"], 0)
        self.assertEqual(original["kind"], "selection_only")
        self.assertIn("hugging-face.json", original["router_file_sha256"])
        self.assertNotIn("answer", decision)
        receipts = {"version": VERSION, "kind": "fixture", "selection_sha256": digest(original),
                    "predictions": [{"id": "a", "model": decision["selected_model"], "answer": "7"}]}
        result, rows = score_receipts(public, private, original, receipts)
        self.assertEqual(result["overall"]["accuracy"], 1)
        self.assertEqual(result["metadata"]["run_kind"], "router_receipts_fixture")
        self.assertEqual(rows[0]["selected_model"], decision["selected_model"])
        self.assertIsNone(rows[0]["latency_ms"])
        receipts["predictions"][0]["model"] = "ollama/qwen2.5"
        with self.assertRaisesRegex(ValueError, "model must match"):
            score_receipts(public, private, original, receipts)
        receipts["predictions"] = []
        result, _ = score_receipts(public, private, original, receipts)
        self.assertEqual(result["overall"]["missing"], 1)
        receipts["selection_sha256"] = "mismatch"
        with self.assertRaisesRegex(ValueError, "this exact selection"):
            score_receipts(public, private, original, receipts)

    def test_unsupported_inputs_stop_before_routing(self):
        for row in (example(sport="hockey"), example(category="generation")):
            public, _ = release([row], [])
            with self.assertRaisesRegex(ValueError, "Unsupported sport or task"):
                selection_subset(public)

    def test_real_router_reports_missing_or_invalid_inputs(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            code = root / "router"
            scores = root / "benchmark-fetcher"
            code.mkdir()
            scores.mkdir()
            for name in ("route.py", "routing_config.py"):
                shutil.copy(DEFAULT_ROUTER.with_name(name), code / name)
            route = [sys.executable, str(code / "route.py"), "--text", "Fixture"]
            known = route + ["--category", "Data manipulation", "--type", "Simple"]

            def call(args):
                result = subprocess.run(args, capture_output=True, text=True, check=False, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                return result.stderr

            self.assertIn("invalid choice", call(route + ["--category", "Sports"]))
            self.assertIn("distilbert-multitask", call(route))
            self.assertIn("models.json", call(known))
            (scores / "models.json").write_text(json.dumps({"data": []}))
            stderr = call(known)
            self.assertIn("skipped", stderr)
            self.assertIn("No candidate model", stderr)

    def test_actual_catalog_sqlite_round_trip_and_bad_file(self):
        store = load(ROOT / "Router-Tool/catalog/store.py")
        with TemporaryDirectory() as directory:
            db = Path(directory) / "catalog.db"
            with closing(store.init_db(db)) as conn:
                key = "fixture/model-a"
                self.assertIsNone(store.get_model(conn, key))
                store.upsert_model(conn, {"model": key, "context": {"max_tokens": 128}})
                store.upsert_model(conn, {"model": key, "context": {"max_tokens": 256}})
                self.assertEqual(store.get_model(conn, key)["context"]["max_tokens"], 256)
                self.assertEqual([row["model"] for row in store.list_models(conn)], [key])
            bad = db.with_name("malformed.db")
            bad.write_text("This is not SQLite" * 20)
            with self.assertRaises(sqlite3.DatabaseError):
                store.init_db(bad)

    def test_actual_send_contract_with_mock_transport(self):
        router_dir = str(DEFAULT_ROUTER.parent)
        with patch.object(sys, "path", [router_dir, *sys.path]):
            route = load(DEFAULT_ROUTER)
        fetch = SimpleNamespace(load_api_key=lambda: "fixture-only")
        sent = []

        def success(url, **kwargs):
            sent.append(kwargs["json"])
            return SimpleNamespace(ok=True, json=lambda: {
                "model": "fixture/model", "choices": [{"message": {"content": "6"}}],
                "usage": {"cost": 0.001, "completion_tokens": 1},
            })

        with patch.dict(sys.modules, {"requests": SimpleNamespace(post=success), "fetch": fetch}):
            with patch.object(sys, "path", list(sys.path)), redirect_stdout(io.StringIO()) as output:
                route.send("fixture prompt", "fixture/model", 32)
        self.assertEqual(sent[0]["model"], "fixture/model")
        self.assertIn("answered by fixture/model", output.getvalue())
        self.assertIn("cost 0.001\n6", output.getvalue())
        failing = SimpleNamespace(post=lambda *a, **kw: SimpleNamespace(
            ok=False, status_code=429, json=lambda: {"error": "fixture rate limit"}))
        with patch.dict(sys.modules, {"requests": failing, "fetch": fetch}), patch.object(sys, "path", list(sys.path)):
            with self.assertRaisesRegex(SystemExit, "HTTP 429"):
                route.send("fixture", "fixture/model", 32)
