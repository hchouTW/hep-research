"""hep-statistics TST-5: oracles and fast negative benchmarks of core/stats/euler_characteristic.py (the Vitells-Gross
Euler-characteristic expansion of the global p-value of a 2D scan).

Oracles: the Euler characteristic V - E + F of hand-built excursion sets (a point, a rectangle, a ring, two blobs, two
diagonal neighbours); chi2 tails against their closed forms and SciPy; the s = 1 densities equal the Vitells-Gross form
and the q0 densities halve its first term; N1 and N2 recovered exactly from mean Euler characteristics built from the
formula (two thresholds solved, three by generalized least squares); the error propagation of global_p; on a
stationary Gaussian field (an independent brute-force oracle with analytically known N1 and N2: Lipschitz-Killing
curvatures of the rectangle) the fitted coefficients agree with the analytic ones and the expansion with the toy
maxima at a moderate level. Negative benchmark: the s = 1 form fitted on a chi2_2 field underestimates the toy global
p at a high level. These fast tests never claim the TST-5 acceptance (the study ec_2d does). All inputs SYNTHETIC.
"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import euler_characteristic as ec  # noqa: E402

try:
    from scipy import stats as scipy_stats
except ImportError:  # pragma: no cover
    scipy_stats = None

CHI2 = {"kind": "chi2", "dof": 1}
CHI2_2 = {"kind": "chi2", "dof": 2}
Q0 = {"kind": "q0", "dof": 1}


def gaussian_fields(rng, n, size, width, pad=16):
    """n stationary Gaussian fields with unit variance on a size x size grid: white noise smoothed by a Gaussian kernel
    of width `width` (grid units) on a padded grid, cropped so the fields are not periodic. Correlation
    exp(-r^2 / (4 width^2))."""
    tot = size + 2 * pad
    k1 = np.fft.fftfreq(tot) * 2 * np.pi
    k2 = np.fft.rfftfreq(tot) * 2 * np.pi
    kern = np.exp(-0.5 * width * width * (k1[:, None] ** 2 + k2[None, :] ** 2))
    z =rng.standard_normal((n, tot, tot))
    f = np.fft.irfft2(np.fft.rfft2(z) * kern, s=(tot, tot))[:, pad:pad + size, pad:pad + size]
    # exact unit variance: the variance of the smoothed white noise is sum of the squared kernel in real space
    real = np.fft.irfft2(kern, s=(tot, tot))
    return f / math.sqrt(float(np.sum(real * real)))


def analytic_coefficients(size, width, null):
    """N1, N2 of a smoothed Gaussian field on a size x size grid (lattice spacing 1): Lipschitz-Killing curvatures
    L1 = (half perimeter) sqrt(lam), L2 = area lam with lam = 2 (1 - rho(1)) (the lattice second spectral moment),
    divided by the chi2_s (or q0) Euler-characteristic density constants."""
    rho1 = math.exp(-1.0 / (4 * width * width))
    lam = 2 * (1 - rho1)
    side = size - 1
    l1, l2 = 2 * side * math.sqrt(lam), side * side * lam
    if null["kind"] == "q0":
        return l1 / (2 * math.pi), l2 / (2 * math.pi) ** 1.5
    s = null["dof"]
    g = math.gamma(s / 2) * 2 ** ((s - 2) / 2)
    return l1 / (math.sqrt(2 * math.pi) * g), l2 / (2 * math.pi * g)


class EulerCharacteristicOracle(unittest.TestCase):
    def test_hand_built_sets(self):
        z = np.zeros((7, 7), bool)
        point = z.copy(); point[3, 3] = True
        rect = z.copy(); rect[1:5, 2:6] = True
        ring = z.copy(); ring[1:4, 1:4] = True; ring[2, 2] = False
        blobs = z.copy(); blobs[0:2, 0:2] = True; blobs[4:6, 4:7] = True
        diag = z.copy(); diag[2, 2] = diag[3, 3] = True
        cases = {"empty": (z, 0), "point": (point, 1), "rectangle": (rect, 1), "ring": (ring, 0), "two blobs": (blobs, 2),
                 "diagonal neighbours": (diag, 2), "full grid": (~z, 1)}
        for name, (mask, want) in cases.items():
            with self.subTest(name):
                self.assertEqual(int(ec.euler_characteristic(mask)), want)

    def test_vectorized_over_leading_axes(self):
        rng = np.random.default_rng(1)
        masks = rng.random((5, 3, 9, 8)) > 0.6
        got = ec.euler_characteristic(masks)
        self.assertEqual(got.shape, (5, 3))
        for i in range(5):
            for j in range(3):
                self.assertEqual(got[i, j], ec.euler_characteristic(masks[i, j]))

    def test_grid_too_small_is_rejected(self):
        with self.assertRaises(ec.EulerError):
            ec.euler_characteristic(np.ones((1, 5), bool))


class Densities(unittest.TestCase):
    def test_chi2_tail_closed_forms(self):
        for u in (0.3, 1.0, 4.0, 17.5):
            self.assertAlmostEqual(ec.chi2_sf(u, 1), math.erfc(math.sqrt(u / 2)), places=14)
            self.assertAlmostEqual(ec.chi2_sf(u, 2), math.exp(-u / 2), places=14)
            self.assertAlmostEqual(ec.chi2_sf(u, 4), math.exp(-u / 2) * (1 + u / 2), places=14)
        self.assertEqual(ec.chi2_sf(0.0, 3), 1.0)

    @unittest.skipIf(scipy_stats is None, "SciPy not installed")
    def test_chi2_tail_against_scipy(self):
        for s in range(1, 9):
            for u in (0.1, 2.0, 9.0, 30.0):
                want = float(scipy_stats.chi2.sf(u, s))
                self.assertLessEqual(abs(ec.chi2_sf(u, s) - want), 1e-12 * max(want, 1e-300) + 1e-15, (s, u))

    def test_s1_is_the_vitells_gross_form_and_q0_halves_it(self):
        for u in (0.5, 3.0, 12.0):
            r0, c1, c2 = ec.euler_terms(u, CHI2)
            self.assertAlmostEqual(r0, ec.chi2_sf(u, 1), places=15)
            self.assertAlmostEqual(c1, math.exp(-u / 2), places=15)
            self.assertAlmostEqual(c2, math.exp(-u / 2) * math.sqrt(u), places=15)
            q = ec.euler_terms(u, Q0)
            self.assertAlmostEqual(q[0], 0.5 * r0, places=15)
            self.assertAlmostEqual(q[1], c1, places=15)
            self.assertAlmostEqual(q[2], c2, places=15)
            r0, c1, c2 = ec.euler_terms(u, CHI2_2)  # s = 2: c1 = e^(-u/2) sqrt(u), c2 = e^(-u/2) (u - 1)
            self.assertAlmostEqual(c1, math.exp(-u / 2) * math.sqrt(u), places=15)
            self.assertAlmostEqual(c2, math.exp(-u / 2) * (u - 1), places=15)

    def test_local_null_declarations(self):
        self.assertEqual(ec.local_null({"kind": "one-sided-chi2", "dof": 1}), Q0)
        chibar = ec.local_null({"kind": "one-sided-chi2", "dof": 2})
        self.assertFalse(ec.covered(chibar))
        with self.assertRaises(ec.EulerError):
            ec.euler_terms(2.0, chibar)
        for bad in (None, {"kind": "chi2"}, {"kind": "chi2", "dof": 0}, {"kind": "chi2", "dof": True}, {"kind": "z"},
                    {"kind": "q0", "dof": 2}):
            with self.subTest(bad=bad), self.assertRaises(ec.EulerError):
                ec.local_null(bad)
        with self.assertRaises(ec.EulerError):
            ec.euler_terms(0.0, CHI2)

    def test_approximation_tolerance(self):
        self.assertEqual(ec.approximation_tolerance(1e-3), 0.20)
        self.assertEqual(ec.approximation_tolerance(1e-2), 0.20)
        self.assertAlmostEqual(ec.approximation_tolerance(10 ** -1.5), 0.175, places=12)
        self.assertEqual(ec.approximation_tolerance(0.1), 0.15)
        self.assertEqual(ec.approximation_tolerance(0.5), 0.15)


class CoefficientFit(unittest.TestCase):
    def synthetic(self, thresholds, null, n1, n2, n=400, seed=2):
        """Per-toy values whose means are exactly the formula's (centred noise added)."""
        rng = np.random.default_rng(seed)
        means = [ec.euler_terms(u, null)[0] + n1 * ec.euler_terms(u, null)[1] + n2 * ec.euler_terms(u, null)[2]
                 for u in thresholds]
        noise = rng.normal(size=(n, len(thresholds))) * 3.0
        noise -= noise.mean(axis=0)
        return np.array(means)[None, :] + noise

    def test_two_thresholds_solved_exactly(self):
        for null in (CHI2, CHI2_2, Q0):
            vals = self.synthetic([1.0, 2.0], null, 7.5, 17.0)
            c = ec.fit_coefficients(vals, [1.0, 2.0], null)
            self.assertAlmostEqual(c["n1"], 7.5, places=9)
            self.assertAlmostEqual(c["n2"], 17.0, places=9)
            cov = np.array(c["covariance"])
            self.assertTrue(np.all(np.linalg.eigvalsh(cov) > 0))

    def test_three_thresholds_generalized_least_squares(self):
        vals = self.synthetic([0.5, 1.0, 2.0], CHI2_2, 3.0, 40.0, n=800)
        c = ec.fit_coefficients(vals, [0.5, 1.0, 2.0], CHI2_2)
        self.assertAlmostEqual(c["n1"], 3.0, places=8)
        self.assertAlmostEqual(c["n2"], 40.0, places=8)

    def test_global_p_and_its_error(self):
        vals = self.synthetic([1.0, 2.0], CHI2, 5.0, 10.0)
        c = ec.fit_coefficients(vals, [1.0, 2.0], CHI2)
        u = 11.0
        r0, c1, c2 = ec.euler_terms(u, CHI2)
        p, s = ec.global_p(u, c)
        self.assertAlmostEqual(p, r0 + c["n1"] * c1 + c["n2"] * c2, places=14)
        a = np.array([c1, c2])
        self.assertAlmostEqual(s, math.sqrt(a @ np.array(c["covariance"]) @ a), places=14)
        lin = np.array(c["linear_map"])
        mean = vals.mean(axis=0) - np.array([ec.euler_terms(t, CHI2)[0] for t in (1.0, 2.0)])
        np.testing.assert_allclose(lin @ mean, [c["n1"], c["n2"]], rtol=1e-12)

    def test_bad_inputs(self):
        with self.assertRaises(ec.EulerError):
            ec.fit_coefficients(np.ones((10, 1)), [1.0], CHI2)
        with self.assertRaises(ec.EulerError):
            ec.fit_coefficients(np.ones((1, 2)), [1.0, 2.0], CHI2)
        with self.assertRaises(ec.EulerError):
            ec.fit_coefficients(np.ones((10, 2)), [1.0, 1.0], CHI2)

    def test_toy_check_needs_100_toys(self):
        vals = self.synthetic([1.0, 2.0], CHI2, 5.0, 10.0)
        c = ec.fit_coefficients(vals, [1.0, 2.0], CHI2)
        self.assertEqual(ec.toy_check([5.0] * 50, c)["outcome"], "undecided")


class GaussianFieldOracle(unittest.TestCase):
    """Stationary Gaussian fields with known N1, N2 (fast tier: 600 fields on a 40 x 40 grid)."""

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(20261210)
        cls.size, cls.width = 40, 3.0
        cls.x1 = gaussian_fields(rng, 600, cls.size, cls.width)
        cls.x2 = gaussian_fields(rng, 600, cls.size, cls.width)

    def test_unit_variance_and_resolution(self):
        self.assertAlmostEqual(float(self.x1.var()), 1.0, delta=0.05)
        nc = ec.neighbour_correlation(self.x1 ** 2)
        self.assertGreater(nc["min"], 0.9)

    def test_coefficients_match_the_analytic_values(self):
        for name, q, null in (("chi2_1", self.x1 ** 2, CHI2), ("chi2_2", self.x1 ** 2 + self.x2 ** 2, CHI2_2),
                              ("q0", np.maximum(self.x1, 0) ** 2, Q0)):
            with self.subTest(name):
                c = ec.fit_coefficients(ec.euler_samples(q, [1.0, 2.0]), [1.0, 2.0], null)
                a1, a2 = analytic_coefficients(self.size, self.width, null)
                self.assertLess(abs(c["n2"] / a2 - 1), 0.15, (c["n2"], a2))
                self.assertLess(abs(c["n1"] - a1), max(0.3 * a1, 4 * math.sqrt(c["covariance"][0][0])), (c["n1"], a1))
                marg = ec.marginal_tail_deviation(q, [1.0, 2.0], null)
                self.assertLess(marg["max_relative_deviation"], 0.05)

    def test_expansion_agrees_with_toys_at_a_moderate_level(self):
        q = self.x1 ** 2 + self.x2 ** 2
        c = ec.fit_coefficients(ec.euler_samples(q, [1.0, 2.0]), [1.0, 2.0], CHI2_2)
        chk = ec.toy_check(q.reshape(len(q), -1).max(axis=1), c)
        self.assertEqual(chk["outcome"], "holds", chk)
        self.assertEqual(chk["at"], "highest-resolved")

    def test_toy_check_at_the_observed_statistic_when_reached(self):
        """r1 N1 (spec 3.6): the check uses the observed maximum when 10 or more toys reach it, else the highest
        level with 10 exceedances."""
        q = self.x1 ** 2 + self.x2 ** 2
        c = ec.fit_coefficients(ec.euler_samples(q, [1.0, 2.0]), [1.0, 2.0], CHI2_2)
        maxima = np.sort(q.reshape(len(q), -1).max(axis=1))[::-1]
        u_obs = float(maxima[30])
        chk = ec.toy_check(maxima, c, observed=u_obs)
        self.assertEqual((chk["at"], chk["level"], chk["toy_exceedances"]), ("observed", u_obs, 31))
        far = ec.toy_check(maxima, c, observed=float(maxima[0]) + 1.0)
        self.assertEqual(far["at"], "highest-resolved")
        self.assertEqual(far["toy_exceedances"], 10)

    def test_s1_form_on_a_chi2_2_field_underestimates(self):
        """Negative benchmark: the s = 1 form fitted at (1, 2) on the chi2_2 field gives a smaller global p than the
        toys at the level where the toys have about 5% exceedances (the correct s = 2 form does not)."""
        q = self.x1 ** 2 + self.x2 ** 2
        maxima = np.sort(q.reshape(len(q), -1).max(axis=1))[::-1]
        level = float(maxima[29])
        p_toy = float(np.mean(maxima >= level))
        wrong = ec.fit_coefficients(ec.euler_samples(q, [1.0, 2.0]), [1.0, 2.0], CHI2)
        right = ec.fit_coefficients(ec.euler_samples(q, [1.0, 2.0]), [1.0, 2.0], CHI2_2)
        self.assertLess(ec.global_p(level, wrong)[0], 0.8 * p_toy)
        self.assertGreater(ec.global_p(level, right)[0], 0.8 * p_toy)


if __name__ == "__main__":
    unittest.main()
