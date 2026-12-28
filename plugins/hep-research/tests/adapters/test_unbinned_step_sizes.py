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

    def test_two_bins_against_sympy(self):
        # the stationary point SymPy solves from the extended -log L of two bins of events
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        s, b = sp.symbols("s b", real=True)
        for n1, n2, a in ((900, 100, sp.Rational(99, 100)), (960, 40, sp.Rational(99, 100)), (560, 440, sp.Rational(95, 100))):
            with self.subTest(n1=n1, n2=n2):
                f = s + b - n1 * sp.log(2 * a * s + b) - n2 * sp.log(2 * (1 - a) * s + b)
                want = sp.solve([sp.diff(f, s), sp.diff(f, b)], [s, b], dict=True)
                self.assertEqual(len(want), 1)
                F, _ = self.two_bins(n1, n2, float(a))
                try:
                    N, _, _ = self.tool.sweights(F)
                except (self.tool.FitError, np.linalg.LinAlgError) as exc:
                    self.fail(f"the yield fit failed: {exc}")
                self.assertAlmostEqual(N[0], float(want[0][s]), delta=1e-3)
                self.assertAlmostEqual(N[1], float(want[0][b]), delta=1e-3)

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

    def test_two_bins_against_sympy(self):
        # two bins of events: SymPy solves the yield s(n1, n2) and propagates the Poisson variances n1 and n2 of the counts
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        s, b, m1, m2 = sp.symbols("s b m1 m2", positive=True)
        a = sp.Rational(7, 10)
        f = s + b - m1 * sp.log(2 * a * s + b) - m2 * sp.log(2 * (1 - a) * s + b)
        root = sp.solve([sp.diff(f, s), sp.diff(f, b)], [s, b], dict=True)[0][s]
        for n1, n2 in ((1300, 1000), (260000, 200000)):
            with self.subTest(n1=n1, n2=n2):
                var = (sp.diff(root, m1) ** 2 * m1 + sp.diff(root, m2) ** 2 * m2).subs({m1: n1, m2: n2})
                F = np.repeat([[1.4, 1.0], [0.6, 1.0]], [n1, n2], axis=0)
                _, _, _, theta, scores, hess = mean_estimator(F, np.zeros(len(F)) + np.arange(len(F)) % 2)
                cov = self.tool.sweights_covariance(F, 0, theta, scores, hess, np.zeros(2))
                self.assertAlmostEqual(math.sqrt(cov[0, 0] / float(var)), 1.0, delta=1e-6)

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


def peak_sample(seed, n_sig=300, n_bkg=300, mu=5.0, sigma=0.4, slope=-0.1):
    rng = np.random.default_rng(seed)
    b = rng.uniform(0, 10, 20 * n_bkg)
    b = b[rng.uniform(0, 1, b.size) < np.exp(slope * b)][:n_bkg]
    x = np.concatenate([rng.normal(mu, sigma, n_sig), b])
    return x[(x > 0) & (x < 10)], {"n_sig": float(n_sig), "n_bkg": float(n_bkg), "mu": mu, "sigma": sigma, "slope": slope}


def in_units(x, start, unit):
    """The same sample with x in another unit: mu and sigma scale with it, the slope with its inverse."""
    return x * unit, dict(start, mu=start["mu"] * unit, sigma=start["sigma"] * unit, slope=start["slope"] / unit)


def scipy_profile(x, start, k):
    """Profile interval of parameter k on x in [0, 10], from scipy.stats densities and Nelder-Mead plus brentq."""
    p0 = np.array([start[n] for n in ("n_sig", "n_bkg", "mu", "sigma", "slope")])
    size = np.array([10.0, 10.0, 0.02, 0.02, 0.02])

    def nll(p):
        if p[3] <= 0 or min(p[:2]) <= 0:
            return 1e30
        g = stats.norm.pdf(x, p[2], p[3]) / (stats.norm.cdf(10, p[2], p[3]) - stats.norm.cdf(0, p[2], p[3]))
        e = np.exp(p[4] * x) * p[4] / np.expm1(10 * p[4])
        return p[0] + p[1] - np.log(p[0] * g + p[1] * e).sum()

    def minimum(free, p):
        def f(z):
            q = p.copy()
            q[free] = p[free] + z * size[free]
            return nll(q)
        z = np.zeros(len(free))
        for _ in range(3):
            z = optimize.minimize(f, z, method="Nelder-Mead", options={"xatol": 1e-7, "fatol": 1e-10, "maxiter": 20000}).x
        q = p.copy()
        q[free] = p[free] + z * size[free]
        return q, f(z)
    best, low = minimum(list(range(5)), p0)
    rest = [i for i in range(5) if i != k]

    def rise(v):
        q = best.copy()
        q[k] = v
        return minimum(rest, q)[1] - low - 0.5
    d = 0.03 if k > 1 else 25.0
    return best, [optimize.brentq(rise, best[k] - 2 * d, best[k], xtol=1e-6 * d), optimize.brentq(rise, best[k], best[k] + 2 * d, xtol=1e-6 * d)]


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ProfileEnds(unittest.TestCase):
    """The ends of a profile interval are located to a fraction of the parameter's error, in every unit."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    def test_quadratic_profile_closed_form(self):
        # -log L = (t - m)^T C^-1 (t - m) / 2 has the profile interval m_k +- sqrt(C_kk)
        rho = np.array([[1, .3, 0, .2, 0], [.3, 1, 0, .1, 0], [0, 0, 1, .4, 0], [.2, .1, .4, 1, 0], [0, 0, 0, 0, 1]])
        for unit in (1.0, 1e-3, 1e-6, 1e-9):
            s = np.array([20.0, 20.0, 0.03 * unit, 0.03 * unit, 0.05 / unit])
            m = np.array([300.0, 300.0, 5 * unit, 0.4 * unit, -0.1 / unit])
            inv = np.linalg.inv(rho)
            bounds = list(zip(m - 50 * s, m + 50 * s))
            for k in (0, 2, 3):
                with self.subTest(unit=unit, parameter=k):
                    lo, hi = self.tool._profile(lambda t: float(0.5 * ((t - m) / s) @ inv @ ((t - m) / s)), m, bounds, s, k, 0.7 * s[k])
                    self.assertAlmostEqual((lo - m[k]) / s[k], -1.0, delta=1e-4)
                    self.assertAlmostEqual((hi - m[k]) / s[k], 1.0, delta=1e-4)

    def test_quadratic_profile_against_sympy(self):
        # SymPy minimizes a quadratic -log L over the other parameter and solves for the rise by 1/2
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        u, v = sp.symbols("u v", real=True)
        q = sp.Rational(1, 2) * (3 * u ** 2 + 2 * u * v + 2 * v ** 2)
        ends = sorted(float(z) for z in sp.solve(q.subs(v, sp.solve(sp.diff(q, v), v)[0]) - sp.Rational(1, 2), u))
        for unit in (1.0, 1e-3, 1e-6):
            with self.subTest(unit=unit):
                scale = np.array([1.0, 1.0, unit, 1.0, 1.0])
                got = self.tool._profile(lambda t: float(0.5 * (3 * (t[2] / unit) ** 2 + 2 * t[2] / unit * t[3] + 2 * t[3] ** 2)
                                                         + t[0] ** 2 + t[1] ** 2 + t[4] ** 2),
                                         np.zeros(5), [(-50 * v_, 50 * v_) for v_ in scale], scale, 2, 0.7 * ends[1] * unit)
                for g, w in zip(got, ends):
                    self.assertAlmostEqual(g / unit, w, delta=1e-4)

    def test_sigma_interval_in_small_units_against_scipy(self):
        x, start = peak_sample(3)
        _, want = scipy_profile(x, start, 3)
        for unit in (1.0, 1e-3, 2e-4):
            with self.subTest(unit=unit):
                xu, su = in_units(x, start, unit)
                out = self.tool.fit(xu, 0.0, 10.0 * unit, su, "sigma")
                self.assertEqual(out["problems"], [])
                width = want[1] - want[0]
                for got, ref in zip(out["profile_interval"]["sigma"], want):
                    self.assertAlmostEqual((got / unit - ref) / width, 0.0, delta=2e-3)

    def test_control_a_fixed_tolerance_loses_the_end(self):
        # negative control: brentq with the old xtol 1e-6 on a parabola whose error is 1e-7 stops far from the root
        root = optimize.brentq(lambda v: (v / 1e-7) ** 2 - 1, 0.5e-7, 3e-7, xtol=1e-6)
        self.assertGreater(abs(root / 1e-7 - 1), 0.1)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class UnitsOfTheObservable(unittest.TestCase):
    """A fit must not fail, or change, because the observable is given in another unit."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load()
        cls.x, cls.start = peak_sample(3)

    def scaled(self, out, unit):
        f = np.array([1, 1, unit, unit, 1 / unit])
        return np.array(list(out["parameters"].values())) / f, np.array(out["covariance"]) / np.outer(f, f)

    def check(self, run):
        self.assertEqual(run(1.0)["problems"], [])
        p1, c1 = self.scaled(run(1.0), 1.0)
        e1 = np.sqrt(np.diag(c1))
        for unit in (1e-9, 1e-6, 1e-3, 1e3, 1e6, 1e9):
            with self.subTest(unit=unit):
                out = run(unit)
                self.assertEqual(out["problems"], [])
                p, c = self.scaled(out, unit)
                np.testing.assert_allclose((p - p1) / e1, 0.0, atol=2e-3)
                np.testing.assert_allclose(c / np.outer(e1, e1), c1 / np.outer(e1, e1), atol=5e-3)

    def test_unweighted_fit(self):
        def run(unit):
            x, start = in_units(self.x, self.start, unit)
            return self.tool.fit(x, 0.0, 10.0 * unit, start)
        self.check(run)

    def test_weighted_fit(self):
        w = 1.0 / (0.2 + 0.06 * self.x)

        def run(unit):
            x, start = in_units(self.x, self.start, unit)
            return self.tool.weighted_fit(x, w, 0.0, 10.0 * unit, dict(start, n_sig=600.0, n_bkg=600.0))
        self.check(run)

    def test_covariance_against_scipy_information(self):
        # expected information of the extended mixture, sum over events of the score products (observed form), by SciPy
        x, start = in_units(self.x, self.start, 1e-6)
        out = self.tool.fit(x, 0.0, 1e-5, start)
        self.assertEqual(out["problems"], [])
        p = np.array(list(out["parameters"].values())) / np.array([1, 1, 1e-6, 1e-6, 1e6])

        def density(q):
            g = stats.norm.pdf(self.x, q[2], q[3]) / (stats.norm.cdf(10, q[2], q[3]) - stats.norm.cdf(0, q[2], q[3]))
            return np.log(q[0] * g + q[1] * np.exp(q[4] * self.x) * q[4] / np.expm1(10 * q[4]))
        h = np.array([0.1, 0.1, 1e-4, 1e-4, 1e-4])
        score = np.column_stack([(density(p + h * e) - density(p - h * e)) / (2 * h @ e) for e in np.eye(5)])
        want = np.sqrt(np.diag(np.linalg.inv(score.T @ score)))
        got = np.sqrt(np.diag(np.array(out["covariance"]))) / np.array([1, 1, 1e-6, 1e-6, 1e6])
        np.testing.assert_allclose(got, want, rtol=0.15)  # two estimators of one information, 600 events

    def test_a_parameter_on_its_bound_is_still_reported(self):
        # control: a peak far outside the range drives mu to the bound in every unit
        for unit in (1e-6, 1.0, 1e6):
            with self.subTest(unit=unit):
                rng = np.random.default_rng(1)
                x = 10 * (1 - np.abs(rng.normal(0, 0.05, 400)))
                x = np.concatenate([x, rng.uniform(0, 10, 400)])
                xu, su = in_units(x[(x > 0) & (x < 10)], dict(self.start, mu=9.5), unit)
                out = self.tool.fit(xu, 0.0, 10.0 * unit, su)
                self.assertTrue(any("on a bound" in p and "mu" in p for p in out["problems"]), out["problems"])

    def test_control_the_absolute_bound_tolerance_covers_a_whole_range(self):
        # negative control: with x in [0, 1e-6] the old tolerance 1e-6 max(1, width) puts every mu "on a bound"
        lo, hi = self.tool._bounds(0.0, 1e-6, 600)[2]
        self.assertTrue(all(min(mu - lo, hi - mu) < 1e-6 * max(1.0, hi - lo) for mu in np.linspace(lo, hi, 11)))
        self.assertFalse(any(min(mu - lo, hi - mu) < 1e-6 * (hi - lo) for mu in np.linspace(lo, hi, 11)[1:-1]))


if __name__ == "__main__":
    unittest.main()
