"""INF-3: evidence engine (core/stats/evidence.py): nested sampling, bridge sampling, analytic Gaussian evidence.
SYNTHETIC Gaussian likelihoods under uniform priors. Fast tier: oracles at small size, one metamorphic test and
negative benchmarks; the accuracy acceptance is the pre-registered study evidence_gaussian (development record;
source repository only)."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.stats import evidence as ev, mcmc  # noqa: E402


def gaussian(mean, cov):
    mean, cov = np.asarray(mean, float), np.asarray(cov, float)
    prec, (_, logdet) = np.linalg.inv(cov), np.linalg.slogdet(cov)
    d = mean.size

    def ll(t):
        r = np.asarray(t) - mean
        return float(-0.5 * r @ prec @ r - 0.5 * logdet - 0.5 * d * math.log(2 * math.pi))
    return ll


def uniform_box(lo, hi):
    return ev.prior_transform([("uniform", None, (a, b)) for a, b in zip(lo, hi)])[0]


class Analytic(unittest.TestCase):
    def test_diagonal_is_exact(self):
        r = ev.gaussian_box_log_evidence([0.3], [[0.25]], [-1.0], [2.0])
        p = 0.5 * (math.erf((2.0 - 0.3) / (0.5 * math.sqrt(2))) - math.erf((-1.0 - 0.3) / (0.5 * math.sqrt(2))))
        self.assertAlmostEqual(r["ln_z"], math.log(p) - math.log(3.0), places=14)

    def test_correlated_needs_far_edges(self):
        cov = [[1.0, 0.9], [0.9, 1.0]]
        r = ev.gaussian_box_log_evidence([0.0, 0.0], cov, [-10, -10], [10, 10])
        self.assertAlmostEqual(r["ln_z"], -2 * math.log(20.0), places=14)
        self.assertLess(r["error_bound"], 1e-13)
        with self.assertRaises(mcmc.BayesError):
            ev.gaussian_box_log_evidence([0.0, 0.0], cov, [-3, -3], [3, 3])


class Nested(unittest.TestCase):
    def test_one_and_two_dimensions(self):
        for mean, cov in (([0.5], [[1.0]]), ([0.0, 1.0], [[1.0, 0.6], [0.6, 2.0]])):
            d = len(mean)
            lo, hi = [-15.0] * d, [15.0] * d
            r = ev.nested_sampling(gaussian(mean, cov), uniform_box(lo, hi), d, n_live=200, seed=3)
            exact = ev.gaussian_box_log_evidence(mean, cov, lo, hi)["ln_z"]
            self.assertLess(abs(r["ln_z"] - exact), 0.1 + 4 * r["ln_z_error"], (r, exact))
            self.assertGreater(r["information"], 0)

    def test_deterministic(self):
        a = ev.nested_sampling(gaussian([0.0], [[1.0]]), uniform_box([-5], [5]), 1, n_live=50, seed=1)
        b = ev.nested_sampling(gaussian([0.0], [[1.0]]), uniform_box([-5], [5]), 1, n_live=50, seed=1)
        self.assertEqual(a, b)

    def test_metamorphic_constant_factor(self):
        """L -> c L changes ln Z by exactly ln c (the run sees the same ordering of points)."""
        ll = gaussian([0.2, -0.1], [[1.0, 0.3], [0.3, 0.5]])
        tr = uniform_box([-6, -6], [6, 6])
        a = ev.nested_sampling(ll, tr, 2, n_live=60, seed=4)
        b = ev.nested_sampling(lambda t: ll(t) + 2.5, tr, 2, n_live=60, seed=4)
        self.assertAlmostEqual(b["ln_z"] - a["ln_z"], 2.5, places=9)
        self.assertAlmostEqual(b["ln_z_error"], a["ln_z_error"], places=9)

    def test_tabulated_prior_transform(self):
        # triangular prior on [0, 2] peaked at 2: CDF x^2 / 4, inverse 2 sqrt(u)
        tr, recs = ev.prior_transform([("tabulated", lambda x: math.log(x / 2) if x > 0 else -math.inf, (0.0, 2.0))])
        self.assertEqual(recs[0]["method"], "tabulated")
        for u in (0.01, 0.25, 0.5, 0.9):
            self.assertAlmostEqual(tr([u])[0], 2 * math.sqrt(u), delta=2e-3)

    def test_negative(self):
        with self.assertRaises(mcmc.BayesError):
            ev.prior_transform([("uniform", None, (0.0, math.inf))])
        with self.assertRaises(mcmc.BayesError):
            ev.nested_sampling(gaussian([0.0], [[1.0]]), uniform_box([-1], [1]), 1, n_live=5, seed=1)
        with self.assertRaises(mcmc.SamplerError):   # a plateau: no point can beat the worst one
            ev.nested_sampling(lambda t: 0.0, uniform_box([-1], [1]), 1, n_live=20, seed=1)
        with self.assertRaises(mcmc.SamplerError):
            ev.nested_sampling(lambda t: math.nan, uniform_box([-1], [1]), 1, n_live=20, seed=1)


class Bridge(unittest.TestCase):
    def test_against_analytic_and_metamorphic(self):
        mean, cov = [0.5, -1.0], [[1.0, 0.5], [0.5, 1.5]]
        lo, hi = [-15.0, -15.0], [15.0, 15.0]
        ll = gaussian(mean, cov)

        def log_q(t, c=0.0):
            return ll(t) - 2 * math.log(30.0) + c if all(-15 <= v <= 15 for v in t) else -math.inf
        draws, _ = mcmc.sample_chains(log_q, mean, 3000, chains=4, seed=2)
        r = ev.bridge_sampling(log_q, draws, 2)
        exact = ev.gaussian_box_log_evidence(mean, cov, lo, hi)["ln_z"]
        self.assertLess(abs(r["ln_z"] - exact), max(5 * r["ln_z_error"], 0.01), (r, exact))
        s = ev.bridge_sampling(lambda t: log_q(t, 1.25), draws, 2)
        self.assertAlmostEqual(s["ln_z"] - r["ln_z"], 1.25, places=8)

    def test_negative(self):
        with self.assertRaises(mcmc.BayesError):
            ev.bridge_sampling(lambda t: 0.0, np.zeros((2, 10, 1)), 1)
        with self.assertRaises(mcmc.SamplerError):
            ev.bridge_sampling(lambda t: 0.0, np.ones((2, 200, 1)), 1)


class Agreement(unittest.TestCase):
    def test_rule(self):
        self.assertTrue(ev.agreement(1.0, 0.1, 1.2, 0.1)["agree"])
        a = ev.agreement(1.0, 0.1, 1.5, 0.1)
        self.assertFalse(a["agree"])
        self.assertAlmostEqual(a["combined_error"], math.hypot(0.1, 0.1))


if __name__ == "__main__":
    unittest.main()
