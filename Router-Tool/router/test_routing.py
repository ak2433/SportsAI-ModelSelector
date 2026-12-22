import importlib.util
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import route
import routing_config as cfg


class RoutingTests(unittest.TestCase):
    def test_only_approved_indexes_and_valid_prices_are_read(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "models.json"
            path.write_text(json.dumps({"data": [{
                "id": "test/model", "hugging_face_id": "test/Model",
                "pricing": {"prompt": "0.000002", "completion": "0.000006"},
                "benchmarks": {
                    "artificial_analysis": {
                        "intelligence_index": 40, "coding_agent_index": 20, "agentic_index": 0,
                        "coding_index": 90, "cyber_index": 100,
                    },
                    "design_arena": [{"arena": "models", "category": "codecategories", "elo": 1000}],
                },
            }, {
                "id": "test/invalid", "pricing": {"prompt": "nan", "completion": "0"},
                "benchmarks": {"artificial_analysis": {"intelligence_index": True, "coding_agent_index": float("inf")}},
            }]}), encoding="utf-8")
            scores, prices, ids = route.load_scores(path)

        self.assertEqual(scores["test/model"], {cfg.INTELLIGENCE: 40, cfg.CODING: 20, cfg.AGENTIC: 0})
        self.assertEqual(scores["test/invalid"], {})
        self.assertAlmostEqual(prices["test/model"] * 1e6, 3.0)
        self.assertNotIn("test/invalid", prices)
        self.assertEqual(ids, {"test/model": "test/Model"})
        self.assertEqual(route.blended_price({"prompt": "0", "completion": "0"}), 0)
        self.assertIsNone(route.blended_price({"prompt": "-1", "completion": "0"}))

    def test_normalization_uses_full_snapshot(self):
        scores = {"first": {cfg.CODING: 25}, "second": {cfg.CODING: 50, cfg.AGENTIC: 42},
                  "outside_candidates": {cfg.CODING: 0}}
        scaled = route.normalize(scores)
        self.assertEqual(scaled["first"][cfg.CODING], 0.5)
        self.assertEqual(scaled["second"][cfg.AGENTIC], 1)

    def test_ratios_and_category_specific_reasoning_bonus(self):
        rows = {"first": {cfg.CODING: 0.2, cfg.INTELLIGENCE: 0.8, cfg.AGENTIC: 1.0}}
        expected = {"Coding": 0.35, "Data manipulation": 0.5,
                    "Problem solving": 0.68, "Logical Reasoning": 0.7, "Other": 0.8}
        with patch.object(cfg, "CANDIDATES", ["first"]):
            for category, base in expected.items():
                with self.subTest(category=category):
                    ranked, _ = route.rank(category, rows, {"first": 1}, {"first"})
                    bonus = 0.02 if category in ("Problem solving", "Logical Reasoning") else 0
                    self.assertAlmostEqual(ranked[0]["score"], base + bonus)
                    self.assertEqual(ranked[0]["bonus"], bonus)

    def test_category_weights_need_enough_coverage_or_whole_pool_uses_intelligence(self):
        complete = {f"complete-{i}": {cfg.INTELLIGENCE: 0.4, cfg.CODING: 0.5} for i in range(4)}
        # A model without an intelligence score is unrankable either way, so it must not force a fallback.
        rows = {**complete, "partial": {cfg.INTELLIGENCE: 1}, "coding-only": {cfg.CODING: 1}}
        prices = {name: 1 for name in rows}
        with patch.object(cfg, "CANDIDATES", list(rows)), redirect_stderr(StringIO()) as warnings:
            ranked, weights = route.rank("Coding", rows, prices)  # 4 of 5: exactly at the minimum
            self.assertEqual({row["model"] for row in ranked}, set(complete))
            self.assertEqual(weights, {cfg.CODING: 3, cfg.INTELLIGENCE: 1})
            self.assertNotIn("using intelligence only", warnings.getvalue())

            del prices["complete-0"]  # 3 of 4: below it
            ranked, weights = route.rank("Coding", rows, prices)
            self.assertEqual(ranked[0]["model"], "partial")
            self.assertEqual(len(ranked), 4)
            self.assertEqual(weights, cfg.FALLBACK_SIGNALS)
            self.assertIn("only 3 of 4", warnings.getvalue())

    def test_bundled_snapshot_ranks_most_candidates_in_every_category(self):
        scores, prices, _ = route.load_scores()
        normalized = route.normalize(scores)
        for category, expected in cfg.CATEGORY_SIGNALS.items():
            with self.subTest(category=category), redirect_stderr(StringIO()):
                ranked, weights = route.rank(category, normalized, prices)
                self.assertEqual(weights, expected, "fell back to intelligence only")
                self.assertGreaterEqual(len(ranked), 0.8 * len(cfg.CANDIDATES))

    def test_complex_picks_best_and_simple_includes_the_80_percent_boundary(self):
        ranked = [{"score": 0.9, "price": 10, "model": "best"},
                  {"score": 0.73, "price": 4, "model": "mid"},
                  {"score": 0.72, "price": 2, "model": "boundary"},
                  {"score": 0.719, "price": 1, "model": "cheap"}]
        self.assertEqual(route.choose(ranked, "Complex")["model"], "best")
        self.assertEqual(route.choose(ranked, "Simple")["model"], "boundary")

    def test_reasoning_bonus_can_change_the_recommendation(self):
        rows = {"highest": {cfg.INTELLIGENCE: 0.9, cfg.CODING: 0.9},
                "reasoner": {cfg.INTELLIGENCE: 0.89, cfg.CODING: 0.89}}
        with patch.object(cfg, "CANDIDATES", list(rows)):
            for category, winner in (("Problem solving", "reasoner"), ("Coding", "highest")):
                ranked, _ = route.rank(category, rows, {"highest": 1, "reasoner": 1}, {"reasoner"})
                self.assertEqual(route.choose(ranked, "Complex")["model"], winner)

    def test_other_ranks_by_intelligence_only(self):
        rows = {"intelligent": {cfg.INTELLIGENCE: 0.9},
                "cheaper": {cfg.INTELLIGENCE: 0.8, cfg.CODING: 1.0, cfg.AGENTIC: 1.0}}
        with patch.object(cfg, "CANDIDATES", list(rows)):
            ranked, weights = route.rank("Other", rows, {"intelligent": 2, "cheaper": 1}, {"cheaper"})
        self.assertEqual(weights, {cfg.INTELLIGENCE: 1})
        self.assertEqual([entry["score"] for entry in ranked], [0.9, 0.8])
        self.assertEqual(route.choose(ranked, "Complex")["model"], "intelligent")
        self.assertEqual(route.choose(ranked, "Simple")["model"], "cheaper")

    def test_cached_card_identity_and_failed_refresh(self):
        spec = importlib.util.spec_from_file_location("benchmark_fetch", route.FETCH_DIR / "fetch.py")
        fetch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(fetch)
        models = [{"id": "test/a", "hugging_face_id": "test/A"},
                  {"id": "test/b", "hugging_face_id": "test/B"},
                  {"id": "test/c", "hugging_face_id": None}]
        fetch_card = Mock(return_value={"reasoning": {"reasoning_mode": True}})
        with TemporaryDirectory() as directory, redirect_stderr(StringIO()):
            path = Path(directory) / "hugging-face.json"
            fetch.refresh_metadata(models, {"test/a", "test/b", "test/c"}, fetch_card, path)
            self.assertEqual(fetch_card.call_count, 2)
            self.assertEqual(route.load_reasoning_models({"test/a": "test/A", "test/b": "test/old"}, path), {"test/a"})
            fetch_card.side_effect = TimeoutError
            models[1]["hugging_face_id"] = "test/new"
            self.assertEqual(set(fetch.refresh_metadata(models, {"test/a", "test/b"}, fetch_card, path)), {"test/a"})
            path.write_text("invalid json", encoding="utf-8")
            self.assertEqual(route.load_reasoning_models({"test/a": "test/A"}, path), set())

    def test_classifier_runs_once_and_overrides_are_independent(self):
        predict = SimpleNamespace(
            load_classifier=Mock(return_value=("tokenizer", "model")),
            classify=Mock(return_value=(("Coding", 0.8), ("Simple", 0.9))),
        )
        with TemporaryDirectory() as directory, patch.dict(sys.modules, {"predict": predict}):
            checkpoint = Path(directory)
            self.assertEqual(route.classify_prompt("text", "Writing", "Simple", checkpoint),
                             (("Other", 1.0), ("Simple", 1.0)))
            predict.load_classifier.assert_not_called()
            with self.assertRaisesRegex(SystemExit, "pass both --category and --type"):
                route.classify_prompt("text", "Coding", None, checkpoint)
            (checkpoint / "config.json").touch()
            self.assertEqual(route.classify_prompt("text", None, None, checkpoint), predict.classify.return_value)
            predict.load_classifier.assert_called_once_with(checkpoint)
            predict.classify.assert_called_once_with("text", "tokenizer", "model")
            self.assertEqual(route.classify_prompt("text", "Logic", None, checkpoint),
                             (("Logical Reasoning", 1.0), ("Simple", 0.9)))
            self.assertEqual(route.classify_prompt("text", None, "Complex", checkpoint),
                             (("Coding", 0.8), ("Complex", 1.0)))

    def test_low_category_confidence_uses_other_but_respects_predicted_complexity(self):
        rows = {"expensive": {cfg.INTELLIGENCE: 1.0, cfg.CODING: 0.0},
                "cheap": {cfg.INTELLIGENCE: 0.81}}
        with (
            patch.object(sys, "argv", ["route.py", "--text", "test"]),
            patch.object(route, "classify_prompt", return_value=(("Coding", 0.59), ("Simple", 0.9))),
            patch.object(route, "load_scores", return_value=(rows, {"expensive": 2, "cheap": 1}, {})),
            patch.object(route, "normalize", return_value=rows),
            patch.object(cfg, "CANDIDATES", list(rows)),
            redirect_stdout(StringIO()) as output,
        ):
            route.main()
        self.assertIn("low category confidence; using Other", output.getvalue())
        self.assertIn("route to cheap", output.getvalue())


if __name__ == "__main__":
    unittest.main()
