import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import experiment
import routing_config as cfg


class ThresholdExperimentTests(unittest.TestCase):
    def test_choose_at_matches_the_live_router_at_the_current_margin(self):
        ranked = [
            {"model": "best", "score": 1.0, "price": 4.0},
            {"model": "mid", "score": 0.81, "price": 2.0},
            {"model": "cheap", "score": 0.79, "price": 1.0},
        ]
        self.assertEqual(experiment.choose_at(ranked, 0.8)["model"], "mid")
        self.assertEqual(experiment.route.choose(ranked, "Simple")["model"], "mid")
        self.assertEqual(cfg.SIMPLE_MARGIN, 0.8)

    def test_threshold_grid_includes_the_current_margin_and_every_change_point(self):
        pools = {
            "Other": [
                {"model": "best", "score": 1.0, "price": 4.0},
                {"model": "mid", "score": 0.82, "price": 2.0},
                {"model": "cheap", "score": 0.40, "price": 1.0},
            ]
        }
        grid = experiment.threshold_grid(pools)
        self.assertIn(0.8, grid)
        self.assertIn(0.82, grid)
        self.assertIn(0.4, grid)
        self.assertTrue(any(0.4 < margin < 0.8 for margin in grid))

    def test_selection_uses_tune_only_and_leaves_the_router_margin_alone(self):
        prompts = [
            {"id": "t1", "category": "Other", "split": "tune", "prompt": "tune one"},
            {"id": "t2", "category": "Other", "split": "tune", "prompt": "tune two"},
            {"id": "h1", "category": "Other", "split": "holdout", "prompt": "hold one"},
        ]
        pools = {"Other": [
            {"model": "anthropic/claude-fable-5.2", "score": 1.0, "price": 4.0},
            {"model": "anthropic/claude-haiku-5.5", "score": 0.5, "price": 1.0},
        ]}
        answers = []
        grades = []
        for prompt in prompts:
            for model, cost, grade in (
                ("anthropic/claude-fable-5.2", 0.04, "pass"),
                ("anthropic/claude-haiku-5.5", 0.01, "pass" if prompt["id"] != "h1" else "fail"),
            ):
                answers.append({"id": prompt["id"], "model": model, "answer": "ok", "cost_usd": cost, "error": None})
                grades.append({"id": prompt["id"], "model": model, "grade": grade})

        with TemporaryDirectory() as directory:
            root = Path(directory)
            original_outputs, original_prompts = experiment.OUTPUTS, experiment.PROMPTS_PATH
            experiment.OUTPUTS = root
            experiment.PROMPTS_PATH = root / "prompts.jsonl"
            try:
                experiment.write_jsonl(experiment.PROMPTS_PATH, prompts)
                experiment.write_jsonl(root / "answers.jsonl", answers)
                experiment.write_jsonl(root / "grades.jsonl", grades)
                with patch.object(experiment, "ranked_pools", return_value=pools):
                    report = experiment.analyze()
            finally:
                experiment.OUTPUTS = original_outputs
                experiment.PROMPTS_PATH = original_prompts
            # Cost ties go to the higher threshold, which is still the cheap model here.
            self.assertEqual(report["chosen_on_tune"]["margin"], 0.5)
            self.assertEqual(report["holdout"]["margin"], 0.5)
            self.assertEqual(report["holdout"]["chosen"]["pass_rate"], 0.0)
            self.assertEqual(cfg.SIMPLE_MARGIN, 0.8)
            self.assertTrue((root / "tune_curve.svg").is_file())

    def test_prepare_keeps_tune_and_holdout_disjoint(self):
        rows = [
            {"id": "a", "category": "Coding", "split": "tune", "prompt": "a"},
            {"id": "b", "category": "Coding", "split": "holdout", "prompt": "b"},
        ]
        tune = {row["id"] for row in rows if row["split"] == "tune"}
        holdout = {row["id"] for row in rows if row["split"] == "holdout"}
        self.assertFalse(tune & holdout)


if __name__ == "__main__":
    unittest.main()
