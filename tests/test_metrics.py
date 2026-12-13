"""Unit tests for the scoring and statistics helpers in benchmark/metrics.py.

Usage:
    python -m unittest discover tests
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "benchmark"))

import metrics  # noqa: E402


class TestMetrics(unittest.TestCase):

    def test_set_prf(self):
        self.assertEqual(metrics.set_prf(["a", "b"], ["a", "b"]), (1.0, 1.0, 1.0))
        p, r, f = metrics.set_prf(["a", "b", "c", "d"], ["a", "b"])
        self.assertAlmostEqual(p, 0.5)
        self.assertAlmostEqual(r, 1.0)
        self.assertAlmostEqual(f, 2 / 3)
        self.assertEqual(metrics.set_prf([], ["a"]), (0.0, 0.0, 0.0))

    def test_reciprocal_rank(self):
        self.assertEqual(metrics.reciprocal_rank(["x", "y", "z"], "y"), 0.5)
        self.assertEqual(metrics.reciprocal_rank(["x", "y", "z", "w"], "w"), 0.0)

    def test_wilson_ci(self):
        # Known value: 499/500 -> approx [0.9888, 0.9996]
        lo, hi = metrics.wilson_ci(499, 500)
        self.assertAlmostEqual(lo, 0.98877, places=4)
        self.assertAlmostEqual(hi, 0.99965, places=4)
        lo, hi = metrics.wilson_ci(500, 500)
        self.assertAlmostEqual(hi, 1.0)
        self.assertLess(lo, 1.0)

    def test_mcnemar_exact(self):
        # 10 discordant pairs all favouring A: p = 2 * 0.5**10
        a = [True] * 10 + [True] * 5
        b = [False] * 10 + [True] * 5
        bb, cc, p = metrics.mcnemar_exact(a, b)
        self.assertEqual((bb, cc), (10, 0))
        self.assertAlmostEqual(p, 2 * 0.5 ** 10)
        self.assertEqual(metrics.mcnemar_exact([True, False], [True, False])[2], 1.0)

    def test_bootstrap_ci_contains_mean(self):
        values = [0.0] * 20 + [1.0] * 80
        lo, hi = metrics.bootstrap_ci(values)
        self.assertLess(lo, 0.8)
        self.assertGreater(hi, 0.8)

    def test_percentile(self):
        self.assertEqual(metrics.percentile([1, 2, 3, 4, 5], 50), 3)
        self.assertAlmostEqual(metrics.percentile([0, 10], 95), 9.5)


if __name__ == "__main__":
    unittest.main()
