from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from benchmarks.common import read_json
from benchmarks.research.__main__ import main
from benchmarks.research.benchmark import create_questions, digest
from benchmarks.research.datasets import SOURCES, connect
from benchmarks.research.runner import prompt, run
from benchmarks.research.scoring import evaluate, validate_predictions, validate_public
from benchmarks.research.validation import SPECS, audit_table


def example(key="a", **updates):
    row = {"id": key, "sport": "baseball", "category": "calculation", "difficulty": "medium",
           "question": f"Question {key}?", "evidence": "A | 3\nB | 4"}
    return {**row, **updates}


def release(questions, references):
    public = {"version": "test-v1", "kind": "research", "questions": questions}
    private = {"version": "test-v1", "benchmark_sha256": digest(public), "references": references}
    return public, private


def ref(key, kind, answer, **settings):
    return {"id": key, "scoreable": True, "answer": answer, "rule": {"type": kind, **settings}}


class ScoringTests(unittest.TestCase):
    def test_rules_and_metrics(self):
        questions = [example(str(i)) for i in range(9)]
        questions[4]["options"] = {"A": "first", "B": "second"}
        questions[5]["options"] = questions[4]["options"]
        questions[8]["difficulty"] = "easy"
        private = [
            ref("0", "numeric", 10, absolute_tolerance="0.1"),
            ref("1", "numeric", 10, absolute_tolerance="0.1"),
            ref("2", "categorical", "New York", aliases=["NY"]),
            ref("3", "exact", "NY"),
            ref("4", "choice", "A"),
            ref("5", "choice", "A"),
            ref("6", "numeric", 1),
            ref("7", "numeric", 1),
            {"id": "8", "scoreable": False, "reason": "Fixture exclusion"},
        ]
        predictions = [
            {"id": "0", "answer": "10.1", "latency_ms": 10},
            {"id": "1", "answer": "10.100000000000000000000000000001", "latency_ms": 30},
            {"id": "2", "answer": " ny "},
            {"id": "3", "answer": "ny"},
            {"id": "4", "answer": " a "},
            {"id": "5", "answer": "A."},
            {"id": "6", "answer": "NaN"},
            {"id": "8", "answer": 1},
        ]
        public, reference = release(questions, private)
        summary, rows = evaluate(public, reference, predictions, "fixture")
        self.assertEqual([row["status"] for row in rows],
                         ["correct", "incorrect", "correct", "incorrect", "correct",
                          "invalid", "invalid", "missing", "excluded"])
        self.assertEqual(summary["overall"]["accuracy"], 3 / 8)
        self.assertEqual(summary["overall"]["latency_ms"]["p95"], 30)
        self.assertEqual(summary["overall"]["missing"], 1)
        self.assertEqual(summary["overall"]["invalid"], 2)
        self.assertEqual(summary["overall"]["valid"], 5)
        self.assertEqual(summary["overall"]["cost_usd"]["n"], 0)
        self.assertIsNone(summary["overall"]["cost_usd"]["sum"])
        self.assertIsNone(summary["groups"]["difficulty"]["easy"]["accuracy"])

    def test_rejects_invalid_prediction_files(self):
        malformed = [
            None, [{"id": "a"}], [{"id": "other", "answer": "1"}],
            [{"id": "a", "answer": 1}] * 2, [{"id": "a", "answer": 1, "cost_usd": -1}],
            [{"id": "a", "answer": 1, "tool_calls": 1.2}],
            [{"id": "a", "answer": 1, "latency_ms": float("inf")}],
        ]
        for rows in malformed:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_predictions(rows, {"a"})

    def test_rejects_duplicates_invalid_options_and_leakage(self):
        row = example()
        for rows in ([row, row], [row, {**row, "id": "b"}],
                     [{**row, "answer": "secret"}],
                     [{**row, "options": {"A": "same", "B": "SAME"}}]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                validate_public(release(rows, [])[0])
        public, reference = release([row], [ref("a", "exact", "REFERENCE SECRET")])
        self.assertNotIn("REFERENCE SECRET", prompt(row))
        public["questions"][0]["evidence"] += " changed"
        with self.assertRaisesRegex(ValueError, "does not match"):
            evaluate(public, reference, [], "fixture")


class BenchmarkTests(unittest.TestCase):
    def test_question_generation_is_deterministic_with_shuffled_input(self):
        rows = [(str(i), "2024-01-01", "fixture", team, n, i)
                for i in range(10) for team, n in [("A", i), ("B", i + 1)]]
        metrics = SOURCES["baseball"].metrics
        forward = create_questions("baseball", rows, metrics, 4900, 8)
        reverse = create_questions("baseball", reversed(rows), metrics, 4900, 8)
        self.assertEqual(forward, reverse)
        public, private = release(*forward)
        summary, _ = evaluate(public, private, [], "fixture")
        self.assertEqual(summary["overall"]["missing"], 8)
        self.assertEqual({len(private["references"]), len(summary["groups"]["category"])}, {4, 8})

    def test_audit_reports_bad_schema_and_duplicate_keys(self):
        spec = SPECS["baseball"]["gameinfo"]
        with connect() as connection:
            connection.execute("CREATE TABLE sample(gid VARCHAR)")
            bad = audit_table(connection, "sample", spec, False)
            self.assertEqual(bad["status"], "schema_error")
            self.assertIn("date", bad["schema_missing"])
            connection.execute("""
                CREATE OR REPLACE TABLE sample AS SELECT * FROM (VALUES
                  ('G', 20240101, 2024, 'A', 'B', 'regular'),
                  ('G', 20240101, 2024, 'A', 'B', 'regular'),
                  ('X', 20240231, 2024, 'X', 'X', NULL)
                ) data(gid, date, season, hometeam, visteam, gametype)
            """)
            result = audit_table(connection, "sample", spec, False)
            self.assertEqual(result["status"], "audited_with_flags")
            self.assertEqual(result["duplicate_key_excess_rows"], 1)
            self.assertEqual(result["invalid_constraint_rows"], 1)
            self.assertEqual(result["missing_values"]["gametype"]["count"], 1)

    def test_cli_fixture_export_and_independent_rescore(self):
        with TemporaryDirectory() as directory:
            out = Path(directory)
            self.assertIsNone(main(["demo", "--out", directory]))
            self.assertIsNone(main(["evaluate", "--benchmark", directory, "--predictions",
                                    str(out / "predictions.json"), "--out", str(out / "replay")]))
            self.assertEqual(read_json(out / "evaluation.json"),
                             read_json(out / "replay/evaluation.json"))
            self.assertTrue((out / "metrics.csv").is_file())
            self.assertFalse(list(out.glob("*.png")))

    def test_runner_checkpoints_and_resumes_without_sending_references(self):
        public, _ = release([example("a"), example("b")], [])
        generated = []

        def mock_api(_client, route, payload=None, _timeout=None):
            if route == "/api/tags":
                return {"models": [{"name": "fixture", "digest": "fixture-digest"}]}
            if route == "/api/version":
                return {"version": "fixture-version"}
            generated.append(payload["prompt"])
            return {"done": True, "response": "3", "prompt_eval_count": 1, "eval_count": 1}

        with TemporaryDirectory() as directory, patch("benchmarks.research.runner.api", mock_api):
            out = Path(directory) / "predictions.json"
            run(public, out, "fixture", 1, 5)
            run(public, out, "fixture", None, 5)
            run(public, out, "fixture", None, 5)
            self.assertEqual([row["id"] for row in read_json(out)["predictions"]], ["a", "b"])
            self.assertEqual(generated, [prompt(row) for row in public["questions"]])
            with self.assertRaisesRegex(ValueError, "Resume parameters differ"):
                run(public, out, "fixture", 1, 6)


if __name__ == "__main__":
    unittest.main()
