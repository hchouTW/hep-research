"""core/stats/intervals.py norm_cdf and norm_upper_limit (hep-statistics FUP4-DOM1, INF-1 extension): the Neyman upper
limit on the norm s = |a| of a Gaussian estimate of 1 to 3 components with a known covariance, the direction a nuisance
(supremum over directions), power-constrained at the expected limit.

Oracles: k = 1 is the folded normal and tends to the one-sided limit x + z_cl sigma far from the boundary; k = 2 against
hep-measurement's anisotropy.py (the Rice limit amplitude_upper_limit and AnisotropicNull, read only); k = 3 the
isotropic closed form against the quadrature path, the anisotropic probability against seeded Monte Carlo, and the
direction supremum of the limit against a dense direction grid. Negative cases: malformed covariances, k > 3, cl outside
[0.5, 1), non-finite input. Invariants: rotation, scale, monotonicity in |a-hat|, limit >= expected limit, isotropic
direction independence. Boundary: a-hat = 0, cl = 1/2, far from the noise (40 sigma).
"""
import importlib.util
import math
import random
import sys
import unittest
from pathlib import Path
from statistics import NormalDist

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import intervals as iv  # noqa: E402

_ND = NormalDist()
ANISO_SCRIPT = ROOT / "skills" / "hep-measurement" / "scripts" / "anisotropy.py"
MC_SEED = 90417321  # Monte Carlo oracle seed (outside every study seed stream)


def _anisotropy():
    spec = importlib.util.spec_from_file_location("anisotropy_m9_oracle", ANISO_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rotation(a, b, c):
    """Rotation matrix from z-y-z Euler angles."""
    def rz(t):
        return [[math.cos(t), -math.sin(t), 0.0], [math.sin(t), math.cos(t), 0.0], [0.0, 0.0, 1.0]]

    def ry(t):
        return [[math.cos(t), 0.0, math.sin(t)], [0.0, 1.0, 0.0], [-math.sin(t), 0.0, math.cos(t)]]
    return mat(mat(rz(a), ry(b)), rz(c))


def mat(x, y):
    return [[sum(x[i][k] * y[k][j] for k in range(len(y))) for j in range(len(y[0]))] for i in range(len(x))]


def transpose(x):
    return [list(r) for r in zip(*x)]


def iso3_cdf(radius, s, sigma):
    """P(|x| <= R) for x ~ N(s e, sigma^2 I) in three dimensions (closed form)."""
    r, t = radius / sigma, s / sigma
    if t == 0.0:
        return 2.0 * _ND.cdf(r) - 1.0 - 2.0 * r * _ND.pdf(r)
    return _ND.cdf(r - t) - _ND.cdf(-r - t) - (_ND.pdf(r - t) - _ND.pdf(r + t)) / t


C3 = [[1.0, 0.2, -0.1], [0.2, 0.4, 0.05], [-0.1, 0.05, 0.15]]
C2 = [[0.02, 0.006], [0.006, 0.005]]


class OracleTests(unittest.TestCase):
    def test_k1_is_the_folded_normal(self):
        for radius, s, sig in ((0.3, 0.0, 1.0), (1.2, 0.7, 0.5), (2.0, 3.0, 1.5)):
            want = _ND.cdf((radius - s) / sig) - _ND.cdf((-radius - s) / sig)
            self.assertAlmostEqual(iv.norm_cdf(radius, [s], [[sig * sig]]), want, delta=1e-14)
            self.assertAlmostEqual(iv.norm_cdf(radius, [-s], [[sig * sig]]), want, delta=1e-14)

    def test_k1_far_from_boundary_is_the_one_sided_limit(self):
        for cl in (0.9, 0.95):
            out = iv.norm_upper_limit([-10.0 * 0.3], [[0.09]], cl)
            self.assertAlmostEqual(out["upper_limit"], 3.0 + _ND.inv_cdf(cl) * 0.3, delta=1e-9 * 3.0)
            self.assertFalse(out["power_constrained"])

    def test_k2_isotropic_matches_the_rice_limit(self):
        an = _anisotropy()
        n = 400.0
        var = 2.0 / n
        for r_obs in (0.01, 0.07, 0.15, 0.3):
            for cl in (0.9, 0.95):
                ref = an.amplitude_upper_limit(r_obs, n, cl)
                got = iv.norm_upper_limit([r_obs * 0.6, -r_obs * 0.8], [[var, 0.0], [0.0, var]], cl)
                self.assertTrue(got["isotropic_covariance"])
                for key in ("expected_limit", "upper_limit"):
                    self.assertAlmostEqual(got[key], ref[key], delta=1e-8 * ref[key], msg=(r_obs, cl, key))
                self.assertEqual(got["power_constrained"], ref["power_constrained"])
                self.assertAlmostEqual(got["median_null_norm"], ref["median_isotropic_amplitude"], delta=1e-10)

    def test_k2_anisotropic_probability_matches_anisotropic_null(self):
        an = _anisotropy()
        cov = C2
        model = an.AnisotropicNull(cov)
        for x, s, ph in ((0.1, 0.0, 0.0), (0.2, 0.15, 30.0), (0.3, 0.25, 110.0), (0.15, 0.4, 250.0)):
            mean = [s * math.cos(math.radians(ph)), s * math.sin(math.radians(ph))]
            self.assertAlmostEqual(iv.norm_cdf(x, mean, cov), model.cdf(x, s, ph), delta=1e-10, msg=(x, s, ph))

    def test_k2_anisotropic_limit_matches_anisotropic_null(self):
        an = _anisotropy()
        cov = [[0.02, 0.006], [0.006, 0.005]]
        for r_obs in (0.05, 0.2, 0.4):
            ref = an.amplitude_upper_limit(r_obs, None, 0.95, covariance=cov)
            got = iv.norm_upper_limit([r_obs, 0.0], cov, 0.95)
            # the refined supremum is at least the 5-degree grid's: the limit is never below it, and close to it
            self.assertGreaterEqual(got["upper_limit"], ref["upper_limit"] * (1.0 - 1e-9))
            self.assertLess(got["upper_limit"], ref["upper_limit"] * (1.0 + 2e-3))
            self.assertAlmostEqual(got["expected_limit"], ref["expected_limit"], delta=2e-3 * ref["expected_limit"])

    def test_k3_isotropic_closed_form_and_quadrature_agree(self):
        for radius, s in ((0.5, 0.0), (1.5, 0.7), (3.0, 2.5), (1.0, 3.0)):
            want = iso3_cdf(radius, s, 1.0)
            self.assertAlmostEqual(iv.norm_cdf(radius, [0.0, 0.0, s], [[1, 0, 0], [0, 1, 0], [0, 0, 1]]), want,
                                   delta=1e-13)
            quad = iv._ball_cdf(radius, [s / math.sqrt(3.0)] * 3, [1.0, 1.0, 1.0])
            self.assertAlmostEqual(quad, want, delta=1e-7)  # the quadrature path's declared accuracy

    def test_k3_anisotropic_probability_matches_monte_carlo(self):
        rng = random.Random(MC_SEED)
        lam = (1.0, 0.3, 0.05)
        mean = (0.4, 0.3, 0.2)
        radius, n = 0.9, 200000
        hit = sum(1 for _ in range(n)
                  if sum((mean[j] + rng.gauss(0.0, math.sqrt(lam[j]))) ** 2 for j in range(3)) <= radius * radius)
        p = iv.norm_cdf(radius, list(mean), [[lam[0], 0, 0], [0, lam[1], 0], [0, 0, lam[2]]])
        self.assertLess(abs(hit / n - p), 4.0 * math.sqrt(p * (1.0 - p) / n))

    def test_k3_quadrature_converged(self):
        lam = [1.0, 0.3, 0.05]
        for mean in ([0.4, 0.3, 0.2], [0.0, 0.0, 1.2], [2.0, 0.1, 0.0]):
            for radius in (0.5, 1.0, 2.5):
                base = iv._ball_cdf(radius, mean, lam)
                fine = iv._ball_cdf(radius, mean, lam, refine=2.0)
                self.assertAlmostEqual(base, fine, delta=1e-7, msg=(mean, radius))

    def test_k3_direction_supremum_against_dense_grid(self):
        out = iv.norm_upper_limit([0.3, -0.2, 0.5], C3, 0.95, power_constrained=False)
        s_up, r_obs = out["neyman_limit"], math.sqrt(0.38)
        lam, vec = iv._sym_eigen(C3)
        alpha = 0.05
        step = 3.0
        dense = []
        for i in range(int(90 / step) + 1):
            th = math.radians(i * step)
            for j in range(int(90 / step) + 1):
                ph = math.radians(j * step)
                dense.append((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)))
        worst_above = max(iv._ball_cdf(r_obs, [s_up * 1.001 * u for u in d], lam) for d in dense)
        self.assertLess(worst_above, alpha)   # just above the limit every direction is excluded
        best_at = max(iv._ball_cdf(r_obs, [s_up * u for u in d], lam) for d in dense)
        self.assertLess(best_at, alpha + 1e-7)  # the search found a supremum at least the dense grid's
        self.assertGreater(best_at, alpha - 2e-3)


class NegativeTests(unittest.TestCase):
    def test_bad_covariances(self):
        for cov in ([[1.0, 0.2], [0.1, 1.0]], [[1.0, 1.0], [1.0, 1.0]], [[1.0, 0.0], [0.0, -1.0]],
                    [[1.0, 0.0], [0.0, math.inf]], [[1.0, 0.0]], [[math.nan, 0.0], [0.0, 1.0]]):
            with self.assertRaises(iv.IntervalsError, msg=cov):
                iv.norm_upper_limit([0.1, 0.1], cov, 0.95)
            with self.assertRaises(iv.IntervalsError, msg=cov):
                iv.norm_cdf(1.0, [0.1, 0.1], cov)

    def test_dimension(self):
        with self.assertRaises(iv.IntervalsError):
            iv.norm_upper_limit([0.1] * 4, [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)], 0.95)
        with self.assertRaises(iv.IntervalsError):
            iv.norm_upper_limit([], [], 0.95)
        with self.assertRaises(iv.IntervalsError):
            iv.norm_upper_limit([0.1, 0.2], [[1.0]], 0.95)

    def test_confidence_level_and_values(self):
        for cl in (0.4, 1.0, math.nan, True, "0.95"):
            with self.assertRaises(iv.IntervalsError, msg=cl):
                iv.norm_upper_limit([0.1], [[1.0]], cl)
        for est in ([math.nan], [math.inf], ["x"]):
            with self.assertRaises(iv.IntervalsError):
                iv.norm_upper_limit(est, [[1.0]], 0.95)
        for radius in (-1.0, math.nan):
            with self.assertRaises(iv.IntervalsError):
                iv.norm_cdf(radius, [0.0], [[1.0]])


class InvariantTests(unittest.TestCase):
    def test_rotation(self):
        est = [0.3, -0.2, 1.1]
        ref = iv.norm_upper_limit(est, C3, 0.95)
        q = rotation(0.7, 1.1, -0.4)
        est_r = [sum(q[i][j] * est[j] for j in range(3)) for i in range(3)]
        cov_r = mat(mat(q, C3), transpose(q))
        got = iv.norm_upper_limit(est_r, cov_r, 0.95)
        for key in ("upper_limit", "expected_limit", "neyman_limit"):
            self.assertAlmostEqual(got[key], ref[key], delta=1e-6 * ref[key], msg=key)

    def test_scale(self):
        c = 7.0
        for cov, est in ((C2, [0.2, -0.1]), ([[0.04]], [0.1])):
            ref = iv.norm_upper_limit(est, cov, 0.95)
            got = iv.norm_upper_limit([x * c for x in est], [[x * c * c for x in r] for r in cov], 0.95)
            for key in ("upper_limit", "expected_limit", "neyman_limit"):
                self.assertAlmostEqual(got[key], c * ref[key], delta=1e-6 * c * ref[key])

    def test_extreme_scales(self):
        # review F5: covariances scaled by 1e-150 / 1e150 (3 components) and 1e-200 (2) raised ZeroDivisionError or
        # returned inf; the exact power-of-two rescaling gives the unit-scale result times sqrt(scale)
        cases = ((C3, [0.3, -0.2, 0.25], 1e-150), (C3, [0.3, -0.2, 0.25], 1e150), (C2, [0.2, -0.1], 1e-200))
        for cov, est, sc in cases:
            with self.subTest(k=len(cov), scale=sc):
                r = math.sqrt(sc)
                ref = iv.norm_upper_limit(est, cov, 0.95)
                got = iv.norm_upper_limit([x * r for x in est], [[x * sc for x in row] for row in cov], 0.95)
                for key in ("upper_limit", "expected_limit", "neyman_limit", "norm"):
                    self.assertTrue(math.isfinite(got[key]))
                    self.assertAlmostEqual(got[key] / r, ref[key], delta=1e-9 * ref[key])
                p_ref = iv.norm_cdf(0.5, est, cov)
                p_got = iv.norm_cdf(0.5 * r, [x * r for x in est], [[x * sc for x in row] for row in cov])
                self.assertAlmostEqual(p_got, p_ref, delta=1e-12)
        with self.assertRaises(iv.IntervalsError):  # beyond the floating-point range after rescaling: refused
            iv.norm_upper_limit([1e200, 0.0], [[1e-200, 0.0], [0.0, 3e-201]], 0.95)

    def test_monotone_and_power_constraint(self):
        prev = 0.0
        for t in (0.0, 0.05, 0.1, 0.2, 0.35, 0.6):
            out = iv.norm_upper_limit([t * 0.6, t * 0.8], C2, 0.95)
            self.assertGreaterEqual(out["upper_limit"], prev * (1.0 - 1e-9))
            self.assertGreaterEqual(out["upper_limit"], out["expected_limit"])
            prev = out["upper_limit"]

    def test_isotropic_direction_independent(self):
        cov = [[0.04, 0.0, 0.0], [0.0, 0.04, 0.0], [0.0, 0.0, 0.04]]
        a = iv.norm_upper_limit([0.3, 0.0, 0.0], cov, 0.95)
        b = iv.norm_upper_limit([0.3 / math.sqrt(2), 0.0, -0.3 / math.sqrt(2)], cov, 0.95)
        self.assertTrue(a["isotropic_covariance"])
        self.assertAlmostEqual(a["upper_limit"], b["upper_limit"], delta=1e-12)
        self.assertIsNone(a["direction_search"])


class BoundaryTests(unittest.TestCase):
    def test_zero_estimate_gives_the_expected_limit(self):
        for cov in ([[1.0]], [[0.02, 0.006], [0.006, 0.005]], C3):
            out = iv.norm_upper_limit([0.0] * len(cov), cov, 0.95)
            self.assertIsNone(out["neyman_limit"])  # P(|a-hat| <= 0) = 0: even s = 0 is excluded
            self.assertTrue(out["power_constrained"])
            self.assertEqual(out["upper_limit"], out["expected_limit"])
            self.assertGreater(out["expected_limit"], 0.0)

    def test_without_power_constraint_an_empty_limit_is_none(self):
        out = iv.norm_upper_limit([0.0, 0.0, 0.0], C3, 0.95, power_constrained=False)
        self.assertIsNone(out["upper_limit"])

    def test_half_confidence_expected_limit_is_zero(self):
        for cov in ([[1.0]], [[0.02, 0.0], [0.0, 0.02]], C2):
            out = iv.norm_upper_limit([0.1] * len(cov), cov, 0.5)
            self.assertLess(out["expected_limit"], 1e-6)

    def test_far_from_noise(self):
        # 40 sigma from the origin: the panel about the mean direction stays converged and agrees with seeded Monte
        # Carlo (the second-order Gaussian law of |a-hat| is off by about 4e-3 here, so it is no oracle)
        lam = [1.0, 0.3, 0.05]
        mean = [40.0 * x for x in (0.6, 0.0, 0.8)]
        rng = random.Random(MC_SEED + 1)
        n = 100000
        norms = [math.sqrt(sum((mean[j] + rng.gauss(0.0, math.sqrt(lam[j]))) ** 2 for j in range(3))) for _ in range(n)]
        for shift in (-0.5, 0.0, 0.7):
            radius = 40.0 + shift
            base = iv._ball_cdf(radius, mean, lam)
            self.assertAlmostEqual(base, iv._ball_cdf(radius, mean, lam, refine=2.0), delta=1e-7)
            frac = sum(1 for x in norms if x <= radius) / n
            self.assertLess(abs(frac - base), 4.0 * math.sqrt(base * (1.0 - base) / n))


if __name__ == "__main__":
    unittest.main()
