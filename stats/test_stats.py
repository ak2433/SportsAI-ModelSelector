import unittest
from stats.stats_functions import mean, median, standard_deviation, pearson_correlation, linear_regression, rmse, winning_percentage
from stats.stats_registry import available_functions, call_stat

class TestStats(unittest.TestCase):
    def test_mean(self): self.assertEqual(mean([1,2,3,4,5]),3.0)
    def test_median(self): self.assertEqual(median([1,9,3]),3.0)
    def test_std(self): self.assertAlmostEqual(standard_deviation([1,2,3]),1.0)
    def test_pearson(self): self.assertAlmostEqual(pearson_correlation([1,2,3],[2,4,6])["statistic"],1.0)
    def test_regression(self):
        r=linear_regression([1,2,3],[2,4,6]); self.assertAlmostEqual(r["slope"],2.0)
    def test_rmse(self): self.assertEqual(rmse([1,2,3],[1,2,3]),0.0)
    def test_sports(self): self.assertEqual(winning_percentage(8,2),.8)
    def test_registry(self):
        self.assertTrue(any(x["name"]=="pearson_correlation" for x in available_functions()))
        self.assertEqual(call_stat("mean",[2,4,6]),4.0)

if __name__=="__main__": unittest.main()
