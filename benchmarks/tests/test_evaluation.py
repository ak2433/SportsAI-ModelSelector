import unittest

from benchmarks.evaluation.evaluators import (
    answer_alias_match,
    choice_match,
    ndcg_at_k,
    ordered_list_match,
    recall_at_k,
)


class EvaluationTests(unittest.TestCase):
    def test_ordered_list(self):
        self.assertEqual(ordered_list_match(["A", "B"], ["A", "B"]), 1.0)
        self.assertEqual(ordered_list_match(["B", "A"], ["A", "B"]), 0.0)

    def test_choice_normalization(self):
        self.assertEqual(choice_match("(b)", "B"), 1.0)

    def test_aliases(self):
        self.assertEqual(answer_alias_match("42", ["42", 42]), 1.0)

    def test_retrieval_metrics(self):
        self.assertAlmostEqual(recall_at_k(["x", "a", "b"], ["a", "b"], 30), 1.0)
        self.assertIsNotNone(ndcg_at_k(["a", "x", "b"], ["a", "b"], 30))


if __name__ == "__main__":
    unittest.main()


class UpstreamLayoutTests(unittest.TestCase):
    def test_sportreason_meta_answer_layout(self):
        from benchmarks.common import extract_sportreason_answers
        self.assertEqual(extract_sportreason_answers({"answers": ["13"], "meta": {}}), ["13"])
        self.assertEqual(extract_sportreason_answers({"answers": [], "meta": {"answer": 22039}}), [22039])

    def test_sportu_question_ids_can_share_media(self):
        rows = [
            {"id": "soccer_1", "question": "q1", "answer": "A", "difficulty level": "hard"},
            {"id": "soccer_1", "question": "q2", "answer": "B", "difficulty level": "hard"},
        ]
        occurrences = {}
        out = []
        for row in rows:
            media_id = row["id"]
            occurrences[media_id] = occurrences.get(media_id, 0) + 1
            out.append(f"{media_id}__mc_{occurrences[media_id]:02d}")
        self.assertEqual(out, ["soccer_1__mc_01", "soccer_1__mc_02"])
        self.assertEqual(len(set(out)), 2)
