import unittest

from benchmarks.research.benchmark import digest
from benchmarks.research.comparison import compare, paired, wilson

from test_research_release import example, ref, release


class ComparisonTests(unittest.TestCase):
    def test_intervals_and_matching_pair_counts(self):
        self.assertIsNone(wilson(0, 0))
        low, high = wilson(32, 32)
        self.assertAlmostEqual(low, 0.8928, places=3)
        self.assertEqual(high, 1)
        rows = [("baseball", True, True), ("baseball", True, False),
                ("soccer", False, True), ("soccer", False, True), ("soccer", False, False)]
        result = paired(rows, replicates=1000)
        self.assertEqual([result[k] for k in ("both_correct", "left_only", "right_only", "neither")],
                         [1, 1, 2, 1])
        self.assertEqual(result["gap"], .2)
        self.assertEqual(result, paired(rows, replicates=1000))
        self.assertLessEqual(result["bootstrap_95"][0], result["gap"])
        self.assertGreaterEqual(result["bootstrap_95"][1], result["gap"])

    def test_compares_both_scoring_policies_and_rejects_protocol_mismatch(self):
        question = example(options={"A": "first", "B": "second"}, category="filtering")
        public, private = release([question], [ref("a", "choice", "B")])
        base = {"run_kind": "real_model", "benchmark_version": public["version"],
                "benchmark_sha256": digest(public), "prompt_version": "fixture",
                "settings": {"temperature": 0}, "timeout_seconds": 90,
                "provider": "test", "runtime_version": "fixture"}
        bundles = [
            {"metadata": dict(base, model="one", model_digest="1"), "predictions": [{"id": "a", "answer": "B."}]},
            {"metadata": dict(base, model="two", model_digest="2"), "predictions": [{"id": "a", "answer": "A"}]},
        ]
        summary, detail = compare(public, private, bundles)
        row = summary["groups"][0]
        self.assertEqual(row["paired"]["strict"]["gap"], 0)
        self.assertEqual(row["paired"]["normalized"]["gap"], -1)
        self.assertEqual(detail["one"]["normalized"][0]["parsed_answer"], "B")
        bundles[1]["metadata"]["settings"] = {"temperature": 1}
        with self.assertRaisesRegex(ValueError, "matching benchmark and protocol"):
            compare(public, private, bundles)


if __name__ == "__main__":
    unittest.main()
