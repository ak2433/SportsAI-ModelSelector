import unittest

from benchmarks.research.normalization import normalized_answer
from benchmarks.research.scoring import NUMBER, evaluate, number
from benchmarks.research.verification import answer_from_question

from test_research_release import example, ref, release


class NormalizationTests(unittest.TestCase):
    def test_choice_accepts_single_label_and_conventional_decoration(self):
        question = {"options": {"A": "first", "B": "second"}}
        for value in (" B.  ", "b", "[ b ]", "(B)", "B)", '“B”!', "B!"):
            self.assertEqual(normalized_answer(value, question, {"type": "choice"}, number, NUMBER.pattern), "B")
        for value in ("A or B", "A/B", "B, A", "B..", "B. second", "Answer: B", "C", "ß", 2):
            self.assertIsNone(normalized_answer(value, question, {"type": "choice"}, number, NUMBER.pattern))

    def test_numeric_units_are_allowlisted_without_conversion(self):
        rule = {"type": "numeric", "units": ["runs"]}
        for value in ("(12)", "12.0", "12 RUNS.", "12\u00a0runs", "12!", "12 runs!"):
            self.assertEqual(number(normalized_answer(value, {}, rule, number, NUMBER.pattern)), 12)
        self.assertEqual(normalized_answer("−2 runs", {}, rule, number, NUMBER.pattern), "-2")
        for value in ("12 m", "12,000", "12 runs or 10", "12 10", "12%", "12...", "12\n13", True):
            self.assertIsNone(normalized_answer(value, {}, rule, number, NUMBER.pattern))
        self.assertIsNone(normalized_answer("12 runs", {}, {"type": "numeric"}, number, NUMBER.pattern))

    def test_dual_scoring_preserves_strict_and_does_not_repair_wrong_answers(self):
        options = {"A": "first", "B": "second"}
        records = [example("1", options=options), example("2", options=options), example("3"),
                   example("4")]
        public, private = release(records, [ref("1", "choice", "B"), ref("2", "choice", "A"),
                                               ref("3", "categorical", "New York", aliases=["NY"]),
                                               ref("4", "exact", "St.")])
        predictions = [{"id": "1", "answer": "b."}, {"id": "2", "answer": "B."},
                       {"id": "3", "answer": " [ ny ] "}, {"id": "4", "answer": "St."}]
        strict, _ = evaluate(public, private, predictions, "test")
        normalized, detail = evaluate(public, private, predictions, "test", normalized=True)
        self.assertEqual(strict["overall"]["correct"], 1)
        self.assertEqual(strict["overall"]["invalid"], 2)
        self.assertEqual(normalized["overall"]["correct"], 3)
        self.assertEqual(normalized["overall"]["invalid"], 0)
        self.assertEqual([row["status"] for row in detail], ["correct", "incorrect", "correct", "correct"])

    def test_independent_cross_sum_and_wording_validation(self):
        question = example(category="multi_step", difficulty="hard", question=(
            "For each team, subtract its number of walks from its number of hits. "
            "What is the absolute difference between those two results?"
        ))
        self.assertEqual(answer_from_question(question, ("hits", "walks"), {"X": [9, 6], "Y": [6, 2]}),
                         (1, {"type": "numeric", "absolute_tolerance": 0}))
        question["difficulty"] = "easy"
        with self.assertRaisesRegex(ValueError, "wording or difficulty"):
            answer_from_question(question, ("hits", "walks"), {"X": [9, 6], "Y": [6, 2]})


if __name__ == "__main__":
    unittest.main()
