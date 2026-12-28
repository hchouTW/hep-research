"""Finite-difference steps and tolerances of adapters/unbinned-fit/assets/unbinned_fit.py against the scale of the data
(large samples, small and large units). SYNTHETIC, seeded. Expected values come from closed forms, SciPy and scaling
laws written here, never from the tool's own output."""
from __future__ import annotations

import importlib.util
import math
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover
    np = None


def load():
    spec = importlib.util.spec_from_file_location("unbinned_fit_steps", ROOT / "adapters/unbinned-fit/assets/unbinned_fit.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def discriminant(n, fraction, seed):
    """Per-event densities of a Gaussian signal and a flat background on [0, 1], and the signal mask."""
    rng = np.random.default_rng(seed)
    ns = int(round(fraction * n))
    m = np.concatenate([rng.normal(0.5, 0.05, ns), rng.uniform(0, 1, n - ns)])
    m = m[(m >= 0) & (m <= 1)]
    return np.column_stack([stats.norm.pdf(m, 0.5, 0.05), np.ones_like(m)]), np.arange(m.size) < ns, rng


def mean_estimator(F, y):
    """Scores and Hessian of a weighted Gaussian (unit width) mean and of a Poisson total T: theta = (T, mu), weighted
    -log L = T - sum w log T + sum w (y - mu)^2 / 2. T_hat = sum w, mu_hat = sum w y / sum w."""
    a = optimize.brentq(lambda v: np.sum((F[:, 0] - F[:, 1]) / (v * F[:, 0] + (1 - v) * F[:, 1])), 1e-9, 1 - 1e-9, xtol=1e-15)
    N = len(F) * np.array([a, 1 - a])  # the yields sum to the number of events at the minimum
    D = F @ N
    W = (F / D[:, None]).T @ (F / D[:, None])
    w = (F @ np.linalg.inv(W))[:, 0] / D
    total, mu = w.sum(), (w @ y) / w.sum()
    return N, W, w, (total, mu), np.column_stack([np.full(len(y), 1 / total), y - mu]), np.diag([1 / total, total])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SweightsYields(unittest.TestCase):
    """The extended-likelihood yields of sweights(): its minimum is unique (convex -log L), also far from equal yields."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    @staticmethod
    def two_bins(n1, n2, a):
        """Two bins of width 1/2: signal density 2a and 2(1 - a), background density 1. Closed form: the fitted bin
        probabilities are n1/n and n2/n, so the signal fraction is (n1/n - 1/2) / (a - 1/2)."""
        F = np.repeat([[2 * a, 1.0], [2 * (1 - a), 1.0]], [n1, n2], axis=0)
        return F, (n1 + n2) * (n1 / (n1 + n2) - 0.5) / (a - 0.5)

    def test_two_bins_closed_form(self):
        for n1, n2, a in ((560, 440, 0.95), (900, 100, 0.99), (960, 40, 0.99), (505, 495, 0.999), (700, 300, 0.75)):
            with self.subTest(n1=n1, n2=n2, a=a):
                F, want = self.two_bins(n1, n2, a)
                try:
                    N, _, w = self.tool.sweights(F)
                except (self.tool.FitError, np.linalg.LinAlgError) as exc:
                    self.fail(f"the yield fit failed: {exc}")
                self.assertAlmostEqual(N[0], want, delta=1e-6 * 1000)
                self.assertAlmostEqual(w[:, 0].sum(), want, delta=1e-6 * 1000)

    def test_gaussian_signal_against_scipy(self):
        # at the minimum N_s + N_b = n, so the signal fraction is the root of a monotonic function of one variable
        for fraction, width, seed in ((0.02, 0.02, 1), (0.1, 0.05, 2), (0.1, 0.02, 3), (0.8, 0.05, 4), (0.8, 0.1, 5), (0.3, 0.05, 6)):
            with self.subTest(fraction=fraction, width=width):
                rng = np.random.default_rng(seed)
                ns = int(4000 * fraction)
                m = np.concatenate([rng.normal(0.5, width, ns), rng.uniform(0, 1, 4000 - ns)])
                m = m[(m >= 0) & (m <= 1)]
                F = np.column_stack([stats.norm.pdf(m, 0.5, width), np.ones_like(m)])
                want = m.size * optimize.brentq(lambda a: np.sum((F[:, 0] - 1) / (a * F[:, 0] + 1 - a)), 0, 1 - 1e-9, xtol=1e-14)
                try:
                    N, _, _ = self.tool.sweights(F)
                except (self.tool.FitError, np.linalg.LinAlgError) as exc:
                    self.fail(f"the yield fit failed: {exc}")
                self.assertAlmostEqual(N[0], want, delta=1e-6 * m.size)

    def test_density_is_positive_and_order_does_not_matter(self):
        F, _, _ = discriminant(20000, 0.1, 1)
        N, _, w = self.tool.sweights(F)
        self.assertTrue(np.all(F @ N > 0))
        N2, _, w2 = self.tool.sweights(F[:, ::-1])
        np.testing.assert_allclose(N2[::-1], N, rtol=1e-9)
        np.testing.assert_allclose(w2[:, ::-1], w, rtol=1e-7)

    def test_large_repeated_sample_converges(self):
        # every event k times gives k times the yields; rounding of the sums must not end in a refusal
        for seed in (9, 10):
            F, _, _ = discriminant(4000, 0.1, seed)
            N, _, _ = self.tool.sweights(F)
            for k in (25, 100):
                try:
                    Nk, _, _ = self.tool.sweights(np.tile(F, (k, 1)))
                except self.tool.FitError as exc:
                    self.fail(f"{k} times {len(F)} events: {exc}")
                np.testing.assert_allclose(Nk, k * N, rtol=1e-9)

    def test_control_undamped_newton_leaves_the_domain(self):
        # negative control: full Newton steps from equal yields reach a stationary point where the density is negative
        F, want = self.two_bins(900, 100, 0.99)
        y = np.full(2, 500.0)
        A = F / (F @ y)[:, None]
        y = y + np.linalg.solve(A.T @ A, A.sum(axis=0) - 1.0)
        F2, _, _ = discriminant(20000, 0.1, 1)
        z = np.full(2, len(F2) / 2)
        A = F2 / (F2 @ z)[:, None]
        z = z + np.linalg.solve(A.T @ A, A.sum(axis=0) - 1.0)
        self.assertLess(min(z.min(), (F2 @ z).min()), 0.0)

    def test_an_event_without_density_is_refused(self):
        F, _ = self.two_bins(900, 100, 0.75)
        F[0] = 0.0
        with self.assertRaises(self.tool.FitError):
            self.tool.sweights(F)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SweightsCovariance(unittest.TestCase):
    """The covariance of a fit with sWeights must not depend on the number of events other than by its scaling law."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    def covariance(self, n, fraction, seed):
        F, signal, rng = discriminant(n, fraction, seed)
        y = np.where(signal, rng.normal(0.3, 1.0, len(F)), rng.normal(-1.0, 2.0, len(F)))
        N, W, w, theta, scores, hess = mean_estimator(F, y)
        return self.tool.sweights_covariance(F, 0, theta, scores, hess, np.zeros(2)), F, W, y, theta

    def test_total_yield_error_is_the_splot_yield_error(self):
        # Pivk and Le Diberder 2005: the sWeights of a component sum to its yield, whose variance is V_cc = (W^-1)_cc
        for n, fraction, seed in ((20000, 0.1, 1), (200000, 0.1, 2), (500000, 0.1, 3), (500000, 0.5, 5)):
            with self.subTest(n=n, fraction=fraction):
                cov, _, W, _, _ = self.covariance(n, fraction, seed)
                self.assertAlmostEqual(math.sqrt(cov[0, 0] / np.linalg.inv(W)[0, 0]), 1.0, delta=1e-6)

    def test_m_estimator_with_scipy_jacobian(self):
        # an independent sandwich: all equations (yields, W, theta) in units of their own size, Jacobian by SciPy
        cov, F, W, y, theta = self.covariance(150000, 0.1, 7)
        N = np.linalg.solve(W, np.ones(2))  # W N = 1 at the solution (sum_i F_ik D_i / D_i^2 = 1)
        z = np.concatenate([N, W[np.triu_indices(2)], theta])

        def terms(s):
            q = s * z
            D = F @ q[:2]
            inv = np.linalg.inv(np.array([[q[2], q[3]], [q[3], q[4]]]))
            w = (F @ inv)[:, 0] / D
            return np.column_stack([F / D[:, None], F[:, 0] ** 2 / D ** 2, F[:, 0] * F[:, 1] / D ** 2, F[:, 1] ** 2 / D ** 2,
                                    w / q[5], w * (y - q[6])])

        def total(s):
            q = s * z
            return terms(s).sum(axis=0) - np.array([1.0, 1.0, q[2], q[3], q[4], 1.0, 0.0])
        u = terms(np.ones(7))
        J = optimize.approx_fprime(np.ones(7), total, 1e-6)
        Ji = np.linalg.inv(J)
        want = (Ji @ (u.T @ u) @ Ji.T * np.outer(z, z))[5:, 5:]
        for a in range(2):
            self.assertAlmostEqual(math.sqrt(cov[a, a] / want[a, a]), 1.0, delta=1e-4)

    def test_repeated_events_scale_the_covariance(self):
        # every event k times: N and T scale by k, their variances by k, the variance of mu by 1 / k
        F, signal, rng = discriminant(4000, 0.1, 9)
        y = np.where(signal, rng.normal(0.3, 1.0, len(F)), rng.normal(-1.0, 2.0, len(F)))
        ref = None
        for k in (1, 25, 100):
            Fk, yk = np.tile(F, (k, 1)), np.tile(y, k)
            _, _, _, theta, scores, hess = mean_estimator(Fk, yk)
            cov = self.tool.sweights_covariance(Fk, 0, theta, scores, hess, np.zeros(2))
            got = np.array([cov[0, 0] / k, cov[0, 1], cov[1, 1] * k])
            ref = got if ref is None else ref
            np.testing.assert_allclose(got, ref, rtol=1e-6)

    def test_control_the_fixed_step_is_wrong_for_a_large_sample(self):
        # negative control: the step 1e-6 max(1, |W|) of the old code, larger than W itself, spoils dw/dW
        F, _, _ = discriminant(500000, 0.1, 3)
        N, W, w, _, _, _ = mean_estimator(F, np.zeros(len(F)))
        self.assertLess(W.max(), 1e-4)
        up, dn = W.copy(), W.copy()
        h = 1e-6
        up[0, 0], dn[0, 0] = W[0, 0] + h, W[0, 0] - h
        D = F @ N
        fd = ((F @ np.linalg.inv(up))[:, 0] - (F @ np.linalg.inv(dn))[:, 0]) / D / (2 * h)
        V = np.linalg.inv(W)
        exact = -(F @ V)[:, 0] * V[0, 0] / D
        self.assertGreater(abs(fd.sum() / exact.sum() - 1), 0.01)


if __name__ == "__main__":
    unittest.main()
