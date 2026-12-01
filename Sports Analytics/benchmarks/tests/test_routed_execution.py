from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.error import URLError

from benchmarks.common import read_json, write_json
from benchmarks.research.router_bridge import DEFAULT_ROUTER, select
from benchmarks.research.routed_execution import dispatch, execute, summarize
from test_research_release import example, ref, release


class RoutedExecutionTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.out = Path(directory.name)
        q = example("a", category="filtering", options={"A": "first", "B": "second"})
        self.public, self.private = release([q], [ref("a", "choice", "B")])
        self.selection = select(self.public, DEFAULT_ROUTER, self.out)
        self.checkpoint = self.out / "execution.json"

    def test_real_selection_blocks_paid_dispatch_and_preserves_unrelated_checkpoint(self):
        with patch("benchmarks.research.routed_execution.hosted_call") as request:
            run = execute(self.public, self.selection, self.checkpoint, "openrouter-free")
        request.assert_not_called()
        summary = summarize(self.public, self.private, self.selection, run, self.out)
        self.assertEqual(summary["state_counts"], {"blocked": 1})
        self.assertIsNone(summary["normalized"]["overall"]["accuracy"])
        baseline = self.out / "original-predictions.json"
        write_json(baseline, {"metadata": {"model": "original"}, "predictions": [{"id": "a", "answer": "B"}]})
        before = baseline.read_bytes()
        with self.assertRaises((ValueError, KeyError)):
            execute(self.public, self.selection, baseline, "fixture", fixture={"a": "B"})
        self.assertEqual(baseline.read_bytes(), before)

    def test_mocked_exact_free_transport_scores_both_modes_without_inventing_usage(self):
        model = "fixture/model:free"
        self.selection["decisions"][0]["selected_model"] = model
        response = {"model": model, "id": "mock-generation",
                    "choices": [{"finish_reason": "stop", "message": {"content": "B."}}]}
        catalog = {"data": [{"id": model, "pricing": {"prompt": "0", "completion": "0"}}]}
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "fixture-key"}):
            with patch("benchmarks.research.routed_execution.hosted_call", side_effect=[catalog, response]) as call:
                run = execute(self.public, self.selection, self.checkpoint, "openrouter-free")
            self.assertEqual(call.call_args.kwargs["payload"]["model"], model)
            self.assertNotIn("models", call.call_args.kwargs["payload"])
            with patch("benchmarks.research.routed_execution.hosted_call", return_value=catalog) as repeat:
                self.assertEqual(execute(self.public, self.selection, self.checkpoint, "openrouter-free"), run)
                self.assertEqual([args.args[1] for args in repeat.call_args_list], ["/models"])
        summary = summarize(self.public, self.private, self.selection, run, self.out)
        detail = read_json(self.out / "per_question.json")[0]
        self.assertEqual(summary["strict"]["overall"]["correct"], 0)
        self.assertEqual(summary["normalized"]["overall"]["correct"], 1)
        self.assertEqual(detail["parsed_answer"], "B")
        self.assertEqual(detail["served_model"], model)
        self.assertIsNone(detail["input_tokens"])
        self.assertIsNone(detail["cost_usd"])

    def test_no_key_or_nonzero_catalog_entry_blocks_free_model(self):
        model = "fixture/model:free"
        self.selection["decisions"][0]["selected_model"] = model
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": ""}):
            run = execute(self.public, self.selection, self.checkpoint, "openrouter-free")
        self.assertIn("Missing authorized", run["records"]["a"]["error"])
        with patch.dict("os.environ", {"OPENROUTER_API_KEY": "fixture-key"}):
            with patch("benchmarks.research.routed_execution.hosted_call", return_value={"data": [
                {"id": model, "pricing": {"prompt": "0", "completion": "0.01"}}
            ]}) as call:
                run = execute(self.public, self.selection, self.out / "priced.json", "openrouter-free")
        self.assertEqual(call.call_count, 1)
        self.assertIn("zero pricing", run["records"]["a"]["error"])

    def test_missing_local_model_and_unavailable_endpoint_are_recorded(self):
        with patch("benchmarks.research.routed_execution.api", side_effect=[{"models": []}, {"version": "test"}]):
            run = execute(self.public, self.selection, self.checkpoint, "ollama-control", model="missing")
        self.assertIn("not installed", run["records"]["a"]["error"])
        with patch("benchmarks.research.routed_execution.api", side_effect=URLError("offline")):
            run = execute(self.public, self.selection, self.out / "offline.json", "ollama-control", model="missing")
        self.assertEqual(run["records"]["a"]["failure_stage"], "configuration")
        self.assertEqual(run["records"]["a"]["error"], "Local Ollama endpoint unavailable")

    def test_timeout_invalid_response_and_model_mismatch(self):
        question = self.public["questions"][0]
        meta = {"settings": {}, "timeout_seconds": 1, "keep_alive": "2m"}
        cases = [
            (TimeoutError(), "Endpoint timeout"),
            (URLError("offline"), "Endpoint unavailable"),
            (["bad payload"], "Invalid provider response"),
            ({"model": "another", "response": "B", "done": True}, "Served model ID differs from the requested ID"),
            ({"model": "fixture", "response": None, "done": True}, "Incomplete or invalid provider response"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                options = {"side_effect": value} if isinstance(value, Exception) else {"return_value": value}
                with patch("benchmarks.research.routed_execution.api", **options):
                    row = dispatch("ollama-control", None, "fixture", question, meta, None)
                self.assertEqual(row["state"], "failed")
                self.assertEqual(row["failure_stage"], "execution")
                self.assertEqual(row["error"], expected)
                self.assertIsNone(row["answer"])

    def test_restart_preserves_completed_and_unknown_and_executes_only_pending(self):
        questions = [example(key, category=task) for key, task in
                     (("a", "retrieval"), ("b", "calculation"), ("c", "multi_step"))]
        public, _ = release(questions, [])
        selection = select(public, DEFAULT_ROUTER, self.out)
        fixture = {q["id"]: "1" for q in questions}
        execute(public, selection, self.checkpoint, "fixture", fixture=fixture, limit=1)
        with patch("benchmarks.research.routed_execution.dispatch", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                execute(public, selection, self.checkpoint, "fixture", fixture=fixture)
        self.assertEqual(read_json(self.checkpoint)["records"]["b"]["state"], "started")
        with patch("benchmarks.research.routed_execution.dispatch", wraps=dispatch) as request:
            run = execute(public, selection, self.checkpoint, "fixture", fixture=fixture)
        self.assertEqual(request.call_count, 1)
        self.assertEqual(request.call_args.args[3]["id"], "c")
        self.assertEqual([run["records"][key]["state"] for key in "abc"],
                         ["completed", "interrupted_unknown", "completed"])
        with self.assertRaisesRegex(ValueError, "Resume metadata differs"):
            execute(public, selection, self.checkpoint, "fixture", fixture={"c": "2"})
