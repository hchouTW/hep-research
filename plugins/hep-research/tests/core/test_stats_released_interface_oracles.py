"""Oracles for four early core/stats corrections, run through the functions a user calls.

Each test reaches the corrected behavior through a function, an argument list and an output key that existed before the
correction, so it runs on the correction's parent commit as well and fails there because of the defect (maintenance
guide, D-scope rule). The expected values come from SciPy, NumPy, SymPy or a separately written construction, never from
the module under test; the unit-level oracles of the new helper functions stay in test_stats_poisson.py,
test_stats_p0_regressions.py, test_stats_linalg.py and test_stats_counting_asymptotic_oracles.py. SYNTHETIC inputs."""
import itertools
import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FC_TABLES = Path(__file__).with_name("fixtures") / "fc1998_tables.json"
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from scipy import stats as sps  # noqa: E402
from scipy.special import logsumexp  # noqa: E402

from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import poisson_diagnostics as pd  # noqa: E402
from core.stats import statistical_toys as st  # noqa: E402


class ExactPoissonTail(unittest.TestCase):
    """sci-fix POISSON-SF: P(N >= n | b) was formed as 1 - P(N <= n - 1 | b) and cancelled to 0 or to rounding noise.
    Read from `p_value_exact_poisson` of the two significance tools and from the lower end of the central interval.
    Tolerance 1e-10 relative, as in UpperTailTests: a double-precision series of positive terms."""
    CASES = ((60, 5.0), (1, 5.0), (5, 5.0), (6, 5.0), (20, 5.0), (40, 0.5), (30, 2.0))

    @staticmethod
    def reported(n, b):
        return {"boundary": st.boundary(n, b, 100, 1)["p_value_exact_poisson"],
                "profile_significance": ll.profile_significance(n, b, 0.0, 100, 1)["p_value_exact_poisson"]}

    def test_reported_p_values_match_scipy(self):
        """scipy.stats.poisson.sf: SciPy's own incomplete-gamma tail, not a series of Poisson terms."""
        for n, b in self.CASES:
            ref = float(sps.poisson.sf(n - 1, b))
            for tool, got in self.reported(n, b).items():
                with self.subTest(n=n, b=b, tool=tool):
                    self.assertAlmostEqual(got / ref, 1.0, delta=1e-10)

    def test_reported_p_values_match_sympy(self):
        """sympy.stats' Poisson probability of the finite complement in exact rational arithmetic times exp(-b), at 60
        digits: 60 events on 5 is 7.6e-43, 20 on 5 is 8e-8, 40 on 1/2 is 7e-61."""
        import sympy
        from sympy import stats as sst

        k = sympy.Symbol("k", integer=True, nonnegative=True)
        for n, b in ((60, sympy.Integer(5)), (20, sympy.Integer(5)), (40, sympy.Rational(1, 2))):
            density = sst.density(sst.Poisson("N", b))
            exact = float(sympy.N(1 - sum(density(k).subs(k, i) for i in range(n)), 60, maxn=400))
            for tool, got in self.reported(n, float(b)).items():
                with self.subTest(n=n, b=b, tool=tool):
                    self.assertAlmostEqual(got / exact, 1.0, delta=1e-10)


class ZeroToyExceedances(unittest.TestCase):
    """sci-fix F02: with no toy beyond the observation the tools reported p = 0 with binomial error 0. A toy result has
    to be compatible with the tail probability it estimates; with the background known that probability is the exact
    Poisson tail (q0 increases with n above b, so a toy exceeds exactly when N >= n)."""
    TOYS = 200

    @staticmethod
    def results(n, b, toys):
        return {"boundary": st.boundary(n, b, toys, 1), "profile_significance": ll.profile_significance(n, b, 0.0, toys, 1)}

    def check_statement(self, out, exact, zero_bound):
        """The statement the tool makes about p, against the exact p. Read p_value_toys and its error first: both keys
        existed before the fix."""
        p, err = out["p_value_toys"], out.get("binomial_error_on_p_toys")
        if p is not None:  # an estimate with its error: 5 sigma, no degenerate error for a probability inside (0, 1)
            self.assertLessEqual(abs(p - exact), 5.0 * err, f"stated {p} +- {err}, exact tail {exact:.3g}")
            return
        self.assertIsNone(err)
        bound = out["toy_tail"]["upper_bound"]
        self.assertEqual(bound["cl"], 0.95)
        self.assertAlmostEqual(bound["value"] / zero_bound, 1.0, delta=1e-10)
        self.assertGreater(bound["value"], exact)

    def test_stated_tail_is_compatible_with_the_scipy_tail(self):
        """scipy.stats: the Poisson tail (sf), the exact one-sided binomial bound at k = 0 and the central interval at
        k > 0 (binomtest, Clopper-Pearson), the last by its defining binomial tails; and the log tail 200 on 1, below
        the smallest double, as the log-sum of SciPy's log pmf."""
        toys = self.TOYS
        zero_bound = float(sps.binomtest(0, toys, alternative="less").proportion_ci(0.95, "exact").high)
        results = [(n, b, tool, out) for n, b in ((20, 1.0), (15, 2.0), (30, 5.0), (3, 1.0), (4, 2.0), (6, 5.0))
                   for tool, out in self.results(n, b, toys).items()]
        for n, b, _, out in results:  # what the tool states about p, before any key the fix added
            self.check_statement(out, float(sps.poisson.sf(n - 1, b)), zero_bound)
        zeros = 0
        for n, b, tool, out in results:
            with self.subTest(n=n, b=b, tool=tool):
                tail = out["toy_tail"]
                k = tail["k"]
                zeros += k == 0
                self.assertEqual(tail["n"], toys)
                ci = sps.binomtest(k, toys).proportion_ci(tail["interval_cl"], "exact")
                self.assertAlmostEqual(tail["interval"][0], ci.low, delta=1e-10)
                self.assertAlmostEqual(tail["interval"][1], ci.high, delta=1e-10)
                a = (1.0 - tail["interval_cl"]) / 2.0
                self.assertAlmostEqual(sps.binom.cdf(k, toys, tail["interval"][1]) / a, 1.0, delta=1e-8)
                if k:
                    self.assertEqual(out["p_value_toys"], k / toys)
                    self.assertAlmostEqual(sps.binom.sf(k - 1, toys, tail["interval"][0]) / a, 1.0, delta=1e-8)
        self.assertGreaterEqual(zeros, 6)  # the three deep tails, in both tools
        ref = float(logsumexp(sps.poisson.logpmf(np.arange(200, 2000), 1.0)))
        self.assertAlmostEqual(st.boundary(200, 1.0, 100, 1)["log_p_value_exact_poisson"] / ref, 1.0, delta=1e-9)

    def test_stated_tail_is_compatible_with_the_sympy_tail(self):
        """sympy.stats: the exact Poisson tail, and the bound as the root of sympy's own Binomial P(K = 0 | N, p) =
        1/20, solved at 30 digits."""
        import mpmath
        import sympy
        from sympy import stats as sst

        p = sympy.Symbol("p", positive=True)
        k = sympy.Symbol("k", integer=True, nonnegative=True)
        n, b = 20, 1
        density = sst.density(sst.Poisson("N", b))
        exact = float(sympy.N(1 - sum(density(k).subs(k, i) for i in range(n)), 40, maxn=400))
        for toys in (100, 250, 1000):
            zero = sympy.lambdify(p, sst.P(sympy.Eq(sst.Binomial("K", toys, p), 0)) - sympy.Rational(1, 20), "mpmath")
            with mpmath.workdps(30):
                bound = float(mpmath.findroot(zero, (mpmath.mpf("1e-15"), 1 - mpmath.mpf("1e-15")), solver="illinois",
                                              tol=1e-25, maxsteps=500))
            for tool, out in self.results(n, float(b), toys).items():
                with self.subTest(toys=toys, tool=tool):
                    self.check_statement(out, exact, bound)


def fc_upper(n_obs, b, cl, step):
    """Upper end of the plain Feldman-Cousins construction, written from the paper: at each s rank n by
    R = P(n | s + b) / P(n | max(0, n - b) + b) and accept in decreasing R until the probability reaches cl."""
    s_max = n_obs + 3.0 * math.sqrt(n_obs + 1) + 4.0
    ns = np.arange(0, int(s_max + b + 9 * math.sqrt(s_max + b + 1) + 20))
    grid = np.arange(0.0, s_max + step / 2, step)
    best = sps.poisson.pmf(ns, np.maximum(ns - b, 0.0) + b)
    p = sps.poisson.pmf(ns[None, :], grid[:, None] + b)
    order = np.argsort(-(p / best), axis=1, kind="stable")
    before = np.cumsum(np.take_along_axis(p, order, axis=1), axis=1) - np.take_along_axis(p, order, axis=1)
    position = np.argmax(order == n_obs, axis=1)  # accepted when the counts ranked before it hold less than cl
    accepted = before[np.arange(len(grid)), position] < cl - 1e-12
    return float(grid[accepted][-1])


class FeldmanCousinsEnvelope(unittest.TestCase):
    def test_default_upper_end_is_the_independent_envelope(self):
        """sci-fix FC-MONOTONE through fc_interval(n, b, cl) as every release accepts it: the upper end is the largest
        plain upper end over b' in [b, b + 2], scanned by brute force on a 0.01 grid. Construction: Feldman & Cousins,
        Phys. Rev. D 57 (1998) 3873, arXiv:physics/9711021v2, ordering ratio eq. (4.1) and the non-increasing
        adjustment, Sec. IV.A, p. 8. The envelope is checked against Table IV (transcribed fixture) first, and its own
        plain upper end must miss the tolerance (negative control). Tolerance 0.015: half a unit of the table's last
        digit plus one step in s, as in T09ExactCounting."""
        table = next(t for t in json.loads(FC_TABLES.read_text())["tables"] if t["table"] == "IV")
        step, window, tol, cl = 0.01, 2.0, 0.015, 0.90
        for n, b in ((0, 2.0), (0, 4.0), (1, 4.0)):  # cells where the plain construction dips below the table
            with self.subTest(n=n, b=b):
                published = table["rows"][str(n)][table["b"].index(b)][1]
                uppers = [fc_upper(n, b + k * step, cl, step) for k in range(int(round(window / step)) + 1)]
                self.assertAlmostEqual(max(uppers), published, delta=tol)
                self.assertGreater(max(uppers) - uppers[0], tol)
                self.assertAlmostEqual(pd.fc_interval(n, b, cl)["upper"], max(uppers), delta=tol)


def ratio_fit_accepts(cov, scale=1.0):
    """Whether ratio_measured fits two ratios with this 4x4 joint covariance (numerator block first), or refuses it."""
    try:
        st.ratio_measured({"numerator": [10.0 * scale, 20.0 * scale], "denominator": [10.0 * scale, 10.0 * scale],
                           "covariance": cov}, 100, 1)
        return True
    except st.ToyError:
        return False


class MeasuredCovarianceVerdict(unittest.TestCase):
    """sci-fix COV-NOREPAIR through ratio_measured: an indefinite covariance was repaired by a growing diagonal shift and
    fitted. The fit needs C positive semi-definite and the linearized covariance of the two ratios, J C J^T, positive
    definite."""

    def test_verdict_over_every_rational_covariance_with_one_free_block(self):
        """Exhaustive: unit variances, one uncorrelated variable, and the correlations of the other three in {-3/2, -1,
        -1/2, 0, 1/2, 1, 3/2} (343 matrices), decided by sympy in exact rationals. J = [[1/10, 0, -1/10, 0], [0, 1/10,
        0, -1/5]] for numerators 10, 20 and denominators 10, 10."""
        import sympy

        half = [sympy.Rational(k, 2) for k in range(-3, 4)]
        tenth = sympy.Rational(1, 10)
        jac = sympy.Matrix([[tenth, 0, -tenth, 0], [0, tenth, 0, -2 * tenth]])
        wrong, accepted, indefinite = [], 0, 0
        for a, b, c in itertools.product(half, repeat=3):
            m = sympy.Matrix([[1, a, b, 0], [a, 1, c, 0], [b, c, 1, 0], [0, 0, 0, 1]])
            psd = bool(m.is_positive_semidefinite)
            want = psd and bool((jac * m * jac.T).is_positive_definite)
            accepted += want
            indefinite += not psd
            if ratio_fit_accepts([[float(x) for x in row] for row in m.tolist()]) != want:
                wrong.append((str(a), str(b), str(c), "psd" if psd else "indefinite"))
        self.assertEqual((indefinite, len(wrong)), (294, 0), wrong[:5])
        self.assertGreaterEqual(accepted, 23)

    def test_verdict_matches_numpy_eigenvalues_at_any_scale(self):
        """numpy.linalg.eigvalsh (LAPACK, not Cholesky) of the unit-diagonal matrix decides, for 300 random symmetric
        matrices with units 1e-6 to 1e6; those with a smallest eigenvalue within 1e-6 of zero are left out (the
        module's relative tolerance is 1e-10)."""
        rng = np.random.default_rng(20261227)
        wrong, seen = [], {True: 0, False: 0}
        for trial in range(300):
            a = rng.uniform(-1.0, 1.0, size=(4, 4)) * rng.uniform(0.2, 2.0)
            corr = (a + a.T) / 2.0
            np.fill_diagonal(corr, 1.0)
            low = float(np.linalg.eigvalsh(corr)[0])
            if abs(low) < 1e-6:
                continue
            scale = 10.0 ** rng.integers(-6, 7)
            want = low > 0.0
            seen[want] += 1
            if ratio_fit_accepts((corr * scale ** 2).tolist(), scale) != want:
                wrong.append((trial, float(scale), low))
        self.assertGreater(min(seen.values()), 50, seen)
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
