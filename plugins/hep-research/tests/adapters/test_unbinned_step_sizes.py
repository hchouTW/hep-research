"""Finite-difference steps and tolerances of adapters/unbinned-fit/assets/unbinned_fit.py against the scale of the data
(large samples, small and large units). SYNTHETIC, seeded. Expected values come from closed forms, SciPy and scaling
laws written here, never from the tool's own output."""
from __future__ import annotations

import importlib.util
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


if __name__ == "__main__":
    unittest.main()
