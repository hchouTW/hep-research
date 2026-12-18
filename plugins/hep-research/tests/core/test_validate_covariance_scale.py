"""Regression test of sci-fix VALIDATE-COVARIANCE-OVERFLOW (hep-statistics T3, step-8 review SF3): in
core/stats/validate_covariance.py the correlation C_ij / sqrt(C_ii C_jj) overflowed when C_ii C_jj exceeds the
largest float (variances about 1.4e154 and up): the denominator became inf, every rho 0, and a matrix with
|rho| > 1 passed the correlation bound (for example [[1e200, 2e200], [2e200, 1e200]], rho = 2, status pass).

- Oracle (independent implementation, Python's decimal arithmetic, which has no overflow at these exponents):
  max |rho| from the definition rho_ij = C_ij / sqrt(C_ii C_jj) computed in Decimal at 50 digits, compared with the
  validator's metric to relative 1e-12, on matrices scaled into the overflow range.
- Invariant (scale invariance, Part B 7.2): C and c^2 C give the same correlation-bound verdict and the same max |rho|
  (relative 1e-12) for variance scales c^2 = 10^k, k = -300 to 300 in steps of 20 (deterministic grid), and over
  random scales with hypothesis when it is installed.
Run from the plugin root with `python3 -m unittest tests.core.test_validate_covariance_scale`.
"""
import sys
import unittest
from decimal import Decimal, getcontext
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.stats.validate_covariance import validate_covariance  # noqa: E402
from tests.core.test_properties import HAVE, SKIP, fast, given, st  # noqa: E402

BASES = {
    "valid-3x3": [[4.0, 1.2, -0.6], [1.2, 9.0, 2.0], [-0.6, 2.0, 1.0]],
    "rho-2-pair": [[1.0, 2.0], [2.0, 1.0]],
    "full-pair": [[1.0, 1.0], [1.0, 1.0]],
}
REL = 1e-12


def report(matrix):
    return validate_covariance({"labels": [f"b{i}" for i in range(len(matrix))], "matrix": matrix,
                                "kind": "absolute", "units": "u"})


def bound_errors(rep):
    return sorted(e["code"] for e in rep["errors"] if e["code"].endswith("correlation_bound"))


def decimal_max_rho(matrix):
    getcontext().prec = 50
    m = [[Decimal(repr(x)) for x in row] for row in matrix]
    n = len(m)
    return float(max((abs(m[i][j]) / (m[i][i] * m[j][j]).sqrt() for i in range(n) for j in range(i)),
                     default=Decimal(0)))


def scaled(matrix, c2):
    return [[c2 * x for x in row] for row in matrix]


class Overflow(unittest.TestCase):
    def test_large_pair_with_rho_2_fails_the_bound(self):
        rep = report([[1e200, 2e200], [2e200, 1e200]])
        self.assertEqual(bound_errors(rep), ["correlation_bound"])
        self.assertEqual(rep["status"], "fail")

    def test_max_rho_equals_the_decimal_definition_in_the_overflow_range(self):
        for name, base in BASES.items():
            for c2 in (1e160, 1e200, 1e250, 1e300):
                m = scaled(base, c2)
                got = report(m)["metrics"]["total"]["max_abs_correlation"]
                want = decimal_max_rho(m)
                self.assertLessEqual(abs(got - want), REL * want, (name, c2, got, want))


class ScaleInvariance(unittest.TestCase):
    def assert_same_as_base(self, base, c2, what):
        ref, rep = report(base), report(scaled(base, c2))
        self.assertEqual(bound_errors(rep), bound_errors(ref), (what, c2))
        a, b = ref["metrics"]["total"]["max_abs_correlation"], rep["metrics"]["total"]["max_abs_correlation"]
        self.assertLessEqual(abs(a - b), REL * max(a, 1e-300), (what, c2, a, b))

    def test_grid_of_variance_scales_from_1e_300_to_1e300(self):
        for name, base in BASES.items():
            for k in range(-300, 301, 20):
                self.assert_same_as_base(base, 10.0 ** k, name)


@unittest.skipUnless(HAVE, SKIP)
class ScaleInvarianceProperty(unittest.TestCase):
    @fast(60)
    @given(st.sampled_from(sorted(BASES)), st.floats(-300.0, 300.0, allow_nan=False))
    def test_any_variance_scale(self, name, log10_c2):
        ScaleInvariance.assert_same_as_base(self, BASES[name], 10.0 ** log10_c2, name)


if __name__ == "__main__":
    unittest.main()
