"""Error of a fitted signal yield near zero on a large smooth background (sci-fix BACKGROUND-YIELD-ERROR-ROUNDING): the
derivative of the bin means with respect to the yield was a difference quotient with a step relative to the yield, so at a
yield near 0 it was lost in the rounding of the background. All inputs SYNTHETIC.

The expected errors do not use the module: SciPy's Poisson density, with the exponential integrated in closed form, is
profiled over the background; SymPy differentiates the log density of its own Poisson distribution."""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover
    np = optimize = stats = None
try:
    import sympy
    import sympy.stats as symbolic_stats
except ImportError:  # pragma: no cover
    sympy = symbolic_stats = None

from core.stats import background_families as bf  # noqa: E402

EDGES = [100.0 + 2.0 * i for i in range(41)]
SLOPE = 2.0
# events, seed: the fitted yield is within 0.02 of its error from 0
CASES = ((3e6, 152), (3e6, 185), (3e6, 199), (1e7, 242))
TOL = 1e-3     # relative, on the error; the profile likelihood is a parabola to about 1 / sqrt(events per bin) of it


def shape():
    u = [(e - EDGES[0]) / (EDGES[-1] - EDGES[0]) for e in EDGES]
    f = [math.exp(-SLOPE * a) - math.exp(-SLOPE * b) for a, b in zip(u, u[1:])]
    return [v / sum(f) for v in f]


def counts(events, seed):
    rng = random.Random(seed)
    return [float(round(events * p + math.sqrt(events * p) * rng.gauss(0.0, 1.0))) for p in shape()]


def model(scale=1.0):
    m = bf.Model({"family": "expo-poly", "order": 1}, EDGES)
    m.signal = scale * np.diff(stats.norm.cdf(EDGES, 125.0, 2.0))
    return m


def yield_error(case, scale=1.0):
    r = bf.fit(model(scale), counts(*case), "free")
    return r["mu"], math.sqrt(float(r["cov"][-1, -1]))


def exponential(log_norm, slope):
    """Bin contents of exp(log_norm + slope u), u from 0 to 1 over the range, integrated in closed form."""
    u = (np.asarray(EDGES) - EDGES[0]) / (EDGES[-1] - EDGES[0])
    return np.exp(log_norm) * np.diff(np.exp(slope * u)) / slope


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class YieldError(unittest.TestCase):
    def test_error_against_a_scipy_profile(self):
        """Oracle (third party): -2 ln of scipy.stats.poisson, minimized over the exponential by scipy.optimize; half the
        distance between the two yields where it rises by 1."""
        s = np.diff(stats.norm.cdf(EDGES, 125.0, 2.0))
        for case in CASES:
            with self.subTest(case):
                n = np.array(counts(*case))
                mu, err = yield_error(case)
                start = np.array([math.log(case[0] * SLOPE / (1 - math.exp(-SLOPE))), -SLOPE])

                def profile(value):
                    # residuals of the deviance: their squares sum to -2 ln (L / L saturated)
                    def residuals(p):
                        nu = exponential(*(start + (p - 10.0) / math.sqrt(case[0]))) + value * s
                        dev = 2.0 * (stats.poisson.logpmf(n, n) - stats.poisson.logpmf(n, nu))
                        return np.sign(n - nu) * np.sqrt(np.maximum(dev, 0.0))
                    return 2.0 * optimize.least_squares(residuals, [10.0, 10.0], xtol=1e-12, ftol=1e-12, gtol=1e-12,
                                                        diff_step=1e-3).cost
                low = profile(mu)
                ends = [optimize.brentq(lambda v: profile(v) - low - 1.0, mu, mu + sign * 10.0 * math.sqrt(case[0]),
                                        xtol=1e-6) for sign in (-1.0, 1.0)]
                self.assertAlmostEqual(err / (0.5 * (ends[1] - ends[0])), 1.0, delta=TOL)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_error_against_a_sympy_hessian(self):
        """Oracle (third party): the second derivatives of the log of sympy.stats' Poisson density."""
        a, b, mu, lo, hi, s, rate = sympy.symbols("a b mu lo hi s rate", real=True)
        n = sympy.Symbol("n", positive=True, integer=True)
        rate = sympy.Symbol("rate", positive=True)
        nu = sympy.exp(a) * (sympy.exp(b * hi) - sympy.exp(b * lo)) / b + mu * s
        log_density = sympy.expand_log(sympy.log(symbolic_stats.density(symbolic_stats.Poisson("N", rate))(n)), force=True)
        term = -log_density.subs(rate, nu)
        pars = (a, b, mu)
        entries = [[sympy.lambdify((a, b, mu, lo, hi, s, n), sympy.diff(term, p, q), "mpmath") for q in pars] for p in pars]
        signal = np.diff(stats.norm.cdf(EDGES, 125.0, 2.0))
        u = [(e - EDGES[0]) / (EDGES[-1] - EDGES[0]) for e in EDGES]
        for case in CASES:
            with self.subTest(case):
                n_seen = counts(*case)
                r = bf.fit(model(), n_seen, "free")
                # the module's density is per unit x: exp(theta0) times the width of the range per unit u
                at = (r["theta"][0] + math.log(EDGES[-1] - EDGES[0]), r["theta"][1], r["mu"])
                h = sympy.Matrix(3, 3, lambda i, j: sum(entries[i][j](*at, u[k], u[k + 1], float(signal[k]), int(n_seen[k]))
                                                        for k in range(len(n_seen))))
                self.assertAlmostEqual(math.sqrt(float(r["cov"][-1, -1])) / math.sqrt(float(h.inv()[2, 2])), 1.0, delta=1e-4)

    def test_the_response_does_not_depend_on_the_unit_of_the_yield(self):
        """The same fit point with the yield in other units: the response of the yield to the bins scales with the unit."""
        for case in CASES:
            with self.subTest(case):
                n = np.array(counts(*case))
                x = bf.fit(model(), n, "free")["x"]
                rows = [scale * bf.response(model(scale), x[:-1] + [x[-1] / scale], n, True)[-1] for scale in (1.0, 1e-4, 1e2)]
                for row in rows[1:]:
                    self.assertLess(float(np.max(np.abs(row - rows[0]))), 1e-4 * float(np.max(np.abs(rows[0]))))

    def test_mc_error_of_a_spurious_yield(self):
        """For a template of variance c times its content the MC error of the yield is sqrt(c) times its Poisson error at an
        Asimov point; here the counts are the template, so the relation holds to the size of the residuals."""
        for case in CASES:
            with self.subTest(case):
                m, n = model(), np.array(counts(*case))
                r = bf.fit(m, n, "free")
                g = bf.response(m, r["x"], n, True)[-1]
                self.assertAlmostEqual(math.sqrt(float(np.sum(g * g * n)) / float(r["cov"][-1, -1])), 1.0, delta=0.02)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Controls(unittest.TestCase):
    def test_negative_control_difference_quotients_in_the_yield(self):
        """The previous Hessian (difference quotients with steps relative to max(1, |yield|)) gives a wrong error.

        Its value is rounding noise: it changes with the NumPy build, the processor and the last digits of the fit point, and
        at a single point it can be right by chance. So each case is judged by the median over points moved by 1e-7 of their
        coordinates, which changes the true error by far less than the bound."""
        def quotients(m, z, counts_, mu="free"):
            z, k = np.asarray(z, float), m.k

            def means(y):
                return m.means(m.T @ y[:k], y[k])

            def grad(y):
                return bf._jacobian(means, y) @ (1.0 - counts_ / means(y))
            steps = 1e-4 * np.maximum(1.0, np.abs(z))
            h = np.array([(grad(z + d) - grad(z - d)) / (2.0 * d.sum()) for d in np.diag(steps)])
            return 0.5 * (h + h.T)
        for case in CASES:
            with self.subTest(case):
                r = bf.fit(model(), counts(*case), "free")
                x = np.append(np.linalg.solve(model().T, r["theta"]), r["mu"])
                n, rng = np.array(counts(*case)), random.Random(case[1])
                points = [x * [1.0 + 1e-7 * rng.uniform(-1.0, 1.0) for _ in x] for _ in range(25)]
                wrong = [math.sqrt(max(float(np.linalg.inv(quotients(model(), y, n))[-1, -1]), 0.0)) for y in points]
                # the expected information, with the analytic derivatives: the error to about 1e-3
                jac = np.vstack([model().background_jacobian(r["theta"]).T, model().signal])
                error = math.sqrt(float(np.linalg.inv((jac / r["means"]) @ jac.T)[-1, -1]))
                self.assertGreater(float(np.median([abs(w / error - 1.0) for w in wrong])), 0.05)

    def test_jacobian_rows(self):
        """Analytic rows equal the difference quotient where that is accurate (background of about 100 events)."""
        for spec, sqrt_s in (({"family": "expo-poly", "order": 2}, None), ({"family": "dijet", "order": 2}, 1000.0),
                             ({"family": "bernstein", "order": 3}, None), ({"family": "exp-sum", "order": 1}, None)):
            with self.subTest(spec["family"]):
                m = bf.Model(spec, EDGES, sqrt_s)
                m.signal = np.diff(stats.norm.cdf(EDGES, 125.0, 2.0))
                th = np.asarray(m.start(counts(100.0, 1)), float)
                z = np.append(np.linalg.solve(m.T, th), 3.0)
                want = bf._jacobian(lambda y: m.means(m.T @ y[:m.k], y[m.k]), z)
                np.testing.assert_allclose(bf.means_jacobian(m, z, True), want, atol=1e-5, rtol=1e-5)


if __name__ == "__main__":
    unittest.main()
