import json
import unittest
from pathlib import Path

from benchmarks.common import CASES_DIR


class VisibilityTests(unittest.TestCase):
    def test_case_files_do_not_contain_hidden_answers(self):
        forbidden_exact = {"reference_answer", "reference_details", "actual_order", "actual_win_probability"}
        for path in sorted(CASES_DIR.glob("case_*/case.json")):
            obj = json.loads(path.read_text(encoding="utf-8"))
            leaked = forbidden_exact.intersection(obj.keys())
            leaked.update(k for k in obj if k.startswith("optimized_") or k.startswith("recommended_"))
            self.assertFalse(leaked, f"{path} leaked evaluator fields: {sorted(leaked)}")


if __name__ == "__main__":
    unittest.main()
