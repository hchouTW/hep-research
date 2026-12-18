"""Regression test of robust-fix VALIDATE-COVARIANCE-UNDERFLOW (hep-statistics T3): core/stats/validate_covariance.py
divided by sqrt(C_ii C_jj) when the product of two positive variances underflowed to 0 (variances near 1e-160 or
below), raising ZeroDivisionError instead of judging the matrix. Found by the build_covariance.py dataset property test
(tests/core/test_build_covariance_robust.py). Expected behaviour (behavioral assertions): a report with a status and
the correlation of a diagonal matrix 0, a fully correlated pair of tiny variances still within the correlation bound;
matrices whose products do not underflow are judged as before (unit diagonal).
Run from the plugin root with `python3 -m unittest tests.core.test_validate_covariance_underflow`.
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.stats.validate_covariance import validate_covariance  # noqa: E402


def report(matrix):
    return validate_covariance({"labels": [f"b{i}" for i in range(len(matrix))], "matrix": matrix,
                                "kind": "absolute", "units": "u"})


class Underflow(unittest.TestCase):
    def test_tiny_variances_are_judged_not_raised(self):
        for v in (1e-170, 2.5e-200, 1e-300):
            rep = report([[v, 0.0], [0.0, v]])
            self.assertIn(rep["status"], ("pass", "warn", "fail"))
            self.assertEqual(rep["metrics"]["total"]["max_abs_correlation"], 0.0)

    def test_fully_correlated_tiny_pair_stays_within_the_bound(self):
        v = 1e-170
        rep = report([[v, v], [v, v]])
        self.assertNotIn("correlation_bound", [e["code"] for e in rep["errors"]])
        self.assertAlmostEqual(rep["metrics"]["total"]["max_abs_correlation"], 1.0, places=12)

    def test_subnormal_products_are_judged_exactly(self):
        """Follow-up (step-8 review SF1): a product that is subnormal, not 0 (variances 1e-160, 3e-161), lost digits in
        sqrt and gave rho > 1 for a fully correlated pair (a false correlation_bound error)."""
        for v in (1e-160, 3e-161):
            rep = report([[v, v], [v, v]])
            self.assertNotIn("correlation_bound", [e["code"] for e in rep["errors"]], v)
            self.assertAlmostEqual(rep["metrics"]["total"]["max_abs_correlation"], 1.0, places=12)

    def test_clip_demo_correlation_of_tiny_variances(self):
        """Follow-up (step-8 review SF2): clip_demo (--demo-psd-clip) divided by sqrt(0) at variances 1e-170."""
        from core.stats.validate_covariance import clip_demo
        v = 1e-170
        out = clip_demo([[v, 0.5 * v], [0.5 * v, v]], None)
        self.assertIn("eigenvalues_after", out)

    def test_ordinary_matrix_is_unchanged(self):
        rep = report([[4.0, 1.0], [1.0, 9.0]])
        self.assertEqual(rep["status"], "pass")
        self.assertEqual(rep["metrics"]["total"]["max_abs_correlation"], 1.0 / 6.0)


if __name__ == "__main__":
    unittest.main()
