import unittest

from benchmarks.research.arithmetic import probe_steps


class ArithmeticProbeTests(unittest.TestCase):
    def test_only_a_three_integer_json_array_is_extracted(self):
        self.assertEqual(probe_steps(" [3, -4, 7] "), [3, -4, 7])
        for response in ("[3, -4, 7.0]", "[3, -4, true]", "7", "[7]", "Answer [3, -4, 7]",
                         "[3, -4, 7] or [3, 4, 1]", None):
            self.assertIsNone(probe_steps(response))
