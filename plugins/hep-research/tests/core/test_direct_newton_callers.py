"""Callers of fit_diagnostics.newton_fit whose minimum is narrower than its fixed step 1e-4 max(1, |x|): the flat term of
the calorimeter line shape, the profiles of data-driven backgrounds at large counts, and the core-newton extension point;
and the mirror point of the ring reconstruction, a Newton-Raphson search without a fallback. SYNTHETIC, seeded. Expected
values: SciPy, SymPy, closed forms and scaling laws written here."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core.stats import extension_points as xp  # noqa: E402
from core.stats import fit_diagnostics as fd  # noqa: E402

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:  # pragma: no cover
    np = None


def load(path):
    name = "direct_newton_" + Path(path).stem
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def shape_fit(tool, **spec):
    out = tool.shape_fit(dict({"unit": "GeV", "model": "gauss_plus_const", "fit_range": [0.0, 2.0], "floor": {"source": "free"},
                               "bootstrap": {"replicas": 0}, "status": "synthetic"}, **spec))
    return out.get("nominal") or out.get("fit") or out


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SmallFlatTerm(unittest.TestCase):
    """Line shapes with a flat term of a few entries per core width."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load("skills/hep-detector/scripts/calorimeter_resolution.py")

    def fitted(self, fit):
        self.assertIsNotNone(fit["parameters"], fit["minimizer"]["reasons"])
        return {k: (v["value"], v["uncertainty"]) for k, v in fit["parameters"].items()}

    @staticmethod
    def sample(n_signal, n_floor, seed):
        g = np.random.default_rng(seed)
        return np.concatenate([g.normal(1, 0.02, n_signal), g.uniform(0, 2, n_floor)]).tolist()

    @staticmethod
    def scipy_fit(fit, start):
        """Poisson likelihood of a Gaussian plus a constant on the bins of the fit: parameters and errors by SciPy."""
        e, n = np.array(fit["bins"]["edges"]), np.array(fit["bins"]["sum_w"])
        size = np.sqrt([start[0], 1.0, 1.0, max(start[3], 1.0)]) * [1, 0.02 / math.sqrt(start[0]), 0.02 / math.sqrt(2 * start[0]), 1]

        def nll(u):
            s, mu, sig, c = np.array(start) + np.array(u) * size
            if s <= 0 or sig <= 0 or c < 0:
                return 1e30
            nu = s * np.diff(stats.norm.cdf((e - mu) / sig)) + c * np.diff(e) / 2
            if np.any(nu <= 0):
                return 1e30
            return float(np.sum(nu - n + np.where(n > 0, n * np.log(np.where(n > 0, n, 1) / nu), 0)))
        u = np.zeros(4)
        for _ in range(4):
            u = optimize.minimize(nll, u, method="Nelder-Mead", options={"xatol": 1e-6, "fatol": 1e-11, "maxiter": 8000}).x
        h = 0.02 * np.eye(4)
        hess = [[(nll(u + a + b) - nll(u + a - b) - nll(u - a + b) + nll(u - a - b)) / (4 * 0.02 ** 2) for b in h] for a in h]
        return np.array(start) + u * size, size * np.sqrt(np.diag(np.linalg.inv(hess)))

    def test_floor_against_scipy(self):
        for ns, nf, seed in ((20000, 2000, 5), (20000, 200, 5), (20000, 60, 6), (2000, 40, 5), (2000, 20, 5)):
            with self.subTest(signal=ns, floor=nf, seed=seed):
                fit = shape_fit(self.tool, sample={"values": self.sample(ns, nf, seed)})
                got = self.fitted(fit)
                want, err = self.scipy_fit(fit, [ns, 1.0, 0.02, nf])
                for k, name in enumerate(("N_s", "mu", "sigma", "c")):
                    scale = 2.0 if name == "c" else 1.0  # entries in the range of 2 GeV
                    self.assertAlmostEqual((got[name][0] * scale - want[k]) / err[k], 0.0, delta=5e-3, msg=name)
                    self.assertAlmostEqual(got[name][1] * scale / err[k], 1.0, delta=5e-3, msg=name)

    def test_expected_counts_return_the_true_parameters(self):
        # general result: with the counts at their expectation the maximum-likelihood estimates are the true values
        edges = np.linspace(0, 2, 201)
        for ns, nf in ((1e4, 3e3), (1e5, 1e3), (1e6, 1e3), (1e7, 1e4)):
            with self.subTest(signal=ns, floor=nf):
                counts = ns * np.diff(stats.norm.cdf((edges - 1.003) / 0.02)) + nf * np.diff(edges) / 2
                got = self.fitted(shape_fit(self.tool, histogram={"edges": edges.tolist(), "counts": counts.tolist()}))
                for name, want in (("N_s", ns), ("mu", 1.003), ("sigma", 0.02), ("c", nf / 2)):
                    self.assertAlmostEqual((got[name][0] - want) / got[name][1], 0.0, delta=5e-3, msg=name)

    def test_the_start_value_of_the_floor_does_not_matter(self):
        values = self.sample(2000, 40, 5)
        ref = None
        for start in (1.0, 5.0, 20.0, 80.0):
            got = self.fitted(shape_fit(self.tool, sample={"values": values}, start={"c": start}))
            ref = ref or got
            for name in ref:
                self.assertAlmostEqual((got[name][0] - ref[name][0]) / ref[name][1], 0.0, delta=5e-3, msg=f"{name}, start {start}")

    def test_floor_is_not_left_at_zero(self):
        # expected counts again: a floor of 10 to 100 entries in 200 bins under a large peak, free or with a control floor
        edges = np.linspace(0, 2, 201)
        for ns, nf in ((1e4, 10.0), (1e6, 20.0), (3e7, 100.0)):
            counts = (ns * np.diff(stats.norm.cdf((edges - 1.0) / 0.02)) + nf * np.diff(edges) / 2).tolist()
            control = {"source": "control", "control": {"edges": np.linspace(3, 5, 41).tolist(), "counts": [25.0] * 40}, "range": [3.0, 5.0],
                       "scale_factor": nf / 1000, "scale_factor_unc": 0.0, "outside_fitted_distribution": True,
                       "use": {"constraint_sigma": 0.2 * nf / 2}}
            for floor in ({"source": "free"}, control):
                for start in ({}, {"c": 0.0}):
                    with self.subTest(signal=ns, floor=nf, source=floor["source"], start=start):
                        got = self.fitted(shape_fit(self.tool, histogram={"edges": edges.tolist(), "counts": counts}, floor=floor, start=start))
                        self.assertIsNotNone(got["c"][1])
                        self.assertAlmostEqual((got["c"][0] - nf / 2) / got["c"][1], 0.0, delta=5e-3)

    def test_control_the_fixed_step_is_wider_than_the_floor(self):
        # negative control: 40 entries among 2040, 0.02 / 2 of the range per core width: the internal value and its error
        value = 40 / 2040 * 0.02 / 2.0
        self.assertLess(value, 2 * 1e-4)
        nll = lambda c: 40 * (c[0] / value - math.log(c[0] / value)) if c[0] > 0 else math.inf  # noqa: E731
        plain = fd.newton_fit(nll, [1.5 * value])
        self.assertTrue(not plain.ok or abs(plain.x[0] / value - 1) > 0.02 or plain.step_edm > fd.STEP_TARGET)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class LargeCounts(unittest.TestCase):
    """Profile intervals of data_driven_background.py: the error of ln b at 1e8 events is 1e-4."""
    ON_OFF = [(712998521, 371706450, 1.917976195053157), (5990636, 236595749, 0.025349286731477776), (30523181, 533119432, 0.0572),
              (444849245, 500891921, 0.888), (100000000, 100000000, 1.0), (10000000, 90000000, 0.111)]

    @classmethod
    def setUpClass(cls):
        cls.tool = load("skills/hep-statistics/scripts/data_driven_background.py")

    def run_tool(self, *args, key):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.tool.main(list(args))
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0, f"{args}: {out.get('error') or out.get('status')}")
        return next(v for v in out.values() if isinstance(v, dict) and "interval" in v and key in v)

    def test_on_off_interval_against_scipy(self):
        for on, off, alpha in self.ON_OFF:
            with self.subTest(on=on, off=off):
                got = self.run_tool("on-off", "--n-on", str(on), "--n-off", str(off), "--alpha", repr(alpha), "--alpha-rel-unc", "0.001",
                                    key="estimate")
                pull = lambda n, lam: lam - n - n * np.log1p((lam - n) / n)  # noqa: E731

                def profile(s):
                    def f(u):
                        b, th = off + u[0] * math.sqrt(off), u[1]
                        return pull(on, s + alpha * math.exp(1e-3 * th) * b) + pull(off, b) + 0.5 * th * th
                    return optimize.minimize(f, [0.0, 0.0], method="Nelder-Mead", options={"xatol": 1e-7, "fatol": 1e-12, "maxiter": 4000}).fun
                best, width = on - alpha * off, math.sqrt(on + alpha ** 2 * off + (1e-3 * alpha * off) ** 2)
                half = stats.norm.ppf(0.5 + 0.6827 / 2) ** 2 / 2
                self.assertAlmostEqual((got["estimate"] - best) / width, 0.0, delta=3e-4)
                for side, end in zip((-1, 1), got["interval"]):
                    want = optimize.brentq(lambda s: profile(s) - half, *sorted((best + 0.5 * side * width, best + 2 * side * width)), xtol=1e-5 * width)
                    self.assertAlmostEqual((end - want) / width, 0.0, delta=2e-3)

    def test_abcd_estimate_closed_form(self):
        # without contamination mu = (A - B C / D) / s, at kappa = 1
        r = random.Random(3)
        for _ in range(8):
            b, c, d = (int(10 ** r.uniform(6, 8)) for _ in range(3))
            a = int(b * c / d + r.uniform(-2, 2) * math.sqrt(b * c / d))
            with self.subTest(counts=(a, b, c, d)):
                got = self.run_tool("abcd", f"--counts={a},{b},{c},{d}", "--signal=1000,0,0,0", "--kappa", "1", "--kappa-rel-unc", "0.001",
                                    "--kappa-source", "mc", key="estimate")
                width = got["interval"][1] - got["interval"][0]
                self.assertAlmostEqual((got["estimate"] - (a - b * c / d) / 1000) / width, 0.0, delta=1e-3)

    def test_fake_factor_closed_form(self):
        # F (N - p) with N = 4e7, F = 0.1 (1e-4) and p = 1e6 (1e-3): error to first order
        for n in (4e5, 4e7, 4e8):
            with self.subTest(anti=n):
                got = self.run_tool("fake-factor", "--n-anti", str(int(n)), "--fake-factor", "0.1", "--fake-factor-rel-unc", "0.0001",
                                    "--prompt", repr(n / 40), "--prompt-rel-unc", "0.001", key="estimate")
                want, err = 0.1 * n * 39 / 40, math.sqrt(0.01 * n + (1e-4 * 0.1 * n * 39 / 40) ** 2 + (1e-4 * n / 40) ** 2)
                self.assertAlmostEqual((got["estimate"] - want) / err, 0.0, delta=5e-3)
                for sign, end in zip((-1, 1), got["interval"]):
                    self.assertAlmostEqual((end - want) / err, sign * stats.norm.ppf(0.5 + 0.6827 / 2), delta=5e-3)

    def test_matrix_method_end_within_rounding(self):
        # the end of the search is 2e-9 of its step from the rounding of the yield: refused for a time, accepted by 0.93.0
        real, fake, tight, loose = 0.8629997806953853, 0.3716240091733862, 27380162, 27453632
        got = self.run_tool("matrix-method", "--n-tight", str(tight), "--n-loose-not-tight", str(loose), "--real-eff",
                            f"{real!r},4.1704043644760785e-05", "--fake-eff", f"{fake!r},4.1704043644760785e-05", key="estimate")
        want = fake * ((real - 1) * tight + real * loose) / (real - fake)
        self.assertAlmostEqual((got["estimate"] - want) / (got["interval"][1] - got["interval"][0]), 0.0, delta=5e-3)

    def test_control_rounding_and_step(self):
        # negative control: -ln L = lam - n ln lam at 1e8 events has a rounding of 2e-7 and, in ln lam, the width 1e-4
        n = 1e8
        self.assertGreater(math.ulp(n * math.log(n)), 1e-7)
        self.assertGreater(1e-4 * math.log(n), 10 * 1 / math.sqrt(n))


class CoreNewton(unittest.TestCase):
    """The core-newton component of the sampler-optimizer extension point."""

    @staticmethod
    def minimize(f, x0):
        return xp.select(xp.registry(), "sampler-optimizer", "core-newton").minimize(f, x0)

    @staticmethod
    def well(u):
        return math.cosh(u - 2.0) if abs(u) < 300 else math.inf

    @unittest.skipIf(np is None, "NumPy and SciPy are needed")
    def test_signal_strength_against_scipy(self):
        # n ~ Pois(mu y + b), b = 3 +- 1: the minimum by scipy.optimize.root in event units
        for y in (10.0, 1e4, 1e5, 1e7):
            with self.subTest(nominal=y):
                n = 12.0

                def f(x, y=y):
                    lam = x[0] * y + x[1]
                    return lam - n * math.log(lam) + 0.5 * (x[1] - 3.0) ** 2 if lam > 0 else math.inf
                want = optimize.root(lambda v: [1 - n / (v[0] + v[1]), v[1] - 3.0 + 1 - n / (v[0] + v[1])], [8.0, 3.0]).x
                got = self.minimize(f, [15.0 / y, 0.0])["x"]
                self.assertAlmostEqual(got[0] * y, want[0], delta=0.02)
                self.assertAlmostEqual(got[1], want[1], delta=0.02)

    def test_the_unit_does_not_matter(self):
        # the same likelihood with the signal strength in units of y events
        ref = None
        for y in (10.0, 1e3, 1e5, 1e6, 1e8):
            with self.subTest(events=y):
                def f(x, y=y):
                    lam = x[0] * y + x[1]
                    return lam - 12 - 12 * math.log(lam / 12) + 0.5 * (x[1] - 3.0) ** 2 if lam > 0 else math.inf
                got = self.minimize(f, [15.0 / y, 0.0])["x"][0] * y
                ref = ref or got
                self.assertAlmostEqual(got, ref, delta=2e-3)

    def test_narrow_log_cosh_valley(self):
        # sum of ln cosh of k + 1 projections, 0 at the centre c, with widths of 1e-8 to 1e3
        g = np.random.default_rng(2)
        for _ in range(400):
            k = int(g.integers(1, 4))
            width, c = 10 ** g.uniform(-8, 3, k), g.normal(size=k) * 10 ** g.uniform(-3, 3, k)
            a = g.normal(size=(k + 1, k))
            a = a / np.sqrt((a ** 2).sum(0)) / width

            def f(z, a=a, c=c):
                u = a @ (np.array(z) - c)
                return float(np.sum(np.logaddexp(u, -u) - math.log(2)))
            start = (c + width * g.normal(size=k) * g.choice([1, 10])).tolist()
            try:
                got = self.minimize(f, start)["x"]
            except xp.ExtensionError:
                continue
            self.assertLess(f(got), 1e-4, (width.tolist(), c.tolist()))

    def test_a_failed_fit_gives_no_point(self):
        with self.assertRaises(xp.ExtensionError):
            self.minimize(lambda x: x[0], [0.0])

    def test_control_newton_fit_misses_a_narrow_minimum(self):
        r = fd.newton_fit(lambda x: self.well(x[0] / 1e-5), [0.0])
        self.assertTrue(not r.ok or abs(r.x[0] / 1e-5 - 2.0) > 0.01 or r.step_edm > fd.STEP_TARGET)


class MirrorPoint(unittest.TestCase):
    """The photon path e -> S -> d by one reflection on a sphere."""
    #   |CE| / R, |CD| / R, angle at the centre
    CASES = [(0.6617, 0.2780, 1.9678), (0.9591, 0.8823, 0.8327), (0.3167, 0.6811, 2.5633), (0.8366, 0.6306, 1.7224), (0.5, 0.45, 0.3)]

    @classmethod
    def setUpClass(cls):
        cls.tool = load("skills/hep-detector/scripts/cherenkov_ring_reconstruction.py")

    def point(self, e, d, radius=1.0):
        got = self.tool.inverse_mirror(e, d, [0.0, 0.0, 0.0], radius)
        self.assertIsNotNone(got, "no photon path")
        return [e[i] + got[1] * got[0][i] for i in range(3)]

    @staticmethod
    def plane(a, d, alpha):
        return [a, 0.0, 0.0], [d * math.cos(alpha), d * math.sin(alpha), 0.0]

    @unittest.skipIf(np is None, "NumPy and SciPy are needed")
    def test_stationary_path_against_scipy(self):
        # Fermat: the path length |ES| + |SD| is stationary at S; the root of its derivative by scipy.optimize.brentq
        for a, d, alpha in self.CASES:
            with self.subTest(a=a, d=d, alpha=alpha):
                def slope(b, a=a, d=d, alpha=alpha):
                    return a * math.sin(b) / math.sqrt(1 + a * a - 2 * a * math.cos(b)) \
                        - d * math.sin(alpha - b) / math.sqrt(1 + d * d - 2 * d * math.cos(alpha - b))
                grid = np.linspace(0, alpha, 2001)
                v = [slope(b) for b in grid]
                roots = [optimize.brentq(slope, p, q, xtol=1e-14) for p, q, u, w in zip(grid, grid[1:], v, v[1:]) if u * w < 0]
                self.assertEqual(len(roots), 1)
                s = self.point(*self.plane(a, d, alpha))
                self.assertAlmostEqual(math.atan2(s[1], s[0]), roots[0], delta=1e-10)

    def test_law_of_reflection_against_sympy(self):
        try:
            import sympy as sp
        except ImportError:
            self.skipTest("SymPy is needed")
        t = sp.symbols("t", real=True)
        sx, sy = (1 - t ** 2) / (1 + t ** 2), 2 * t / (1 + t ** 2)  # S on the unit circle, t = tan(beta / 2)
        for a, (dx, dy) in ((sp.Rational(2, 3), (sp.Rational(-1, 10), sp.Rational(1, 4))), (sp.Rational(5, 6), (sp.Rational(-1, 10), sp.Rational(3, 5))),
                            (sp.Rational(1, 2), (sp.Rational(2, 5), sp.Rational(1, 10)))):
            with self.subTest(a=str(a), d=(str(dx), str(dy))):
                # tangents of the two angles against the normal are opposite: cross / dot of (E - S) and (D - S) with S
                ce, de = a * sy, -(a * sx - 1)
                cd, dd = dx * sy - dy * sx, -(dx * sx + dy * sy - 1)
                roots = sp.Poly(sp.numer(sp.together(ce * dd + cd * de)), t).nroots(n=30, maxsteps=200)
                top = math.tan(0.5 * math.atan2(float(dy), float(dx)))
                want = [float(sp.re(r)) for r in roots if abs(float(sp.im(r))) < 1e-20 and 0 < float(sp.re(r)) < top]
                self.assertEqual(len(want), 1)
                s = self.point([float(a), 0.0, 0.0], [float(dx), float(dy), 0.0])
                self.assertAlmostEqual(math.tan(0.5 * math.atan2(s[1], s[0])), want[0], delta=1e-9)

    def test_the_path_can_be_reversed_and_scaled(self):
        for a, d, alpha in self.CASES:
            with self.subTest(a=a, d=d, alpha=alpha):
                e, x = self.plane(a, d, alpha)
                ref = self.point(e, x)
                for k in (1.0, 2500.0):
                    for p, q in ((e, x), (x, e)):
                        s = self.point([k * v for v in p], [k * v for v in q], k)
                        for i in range(3):
                            self.assertAlmostEqual(s[i] / k, ref[i], delta=1e-9)

    def test_control_newton_raphson_leaves_the_interval(self):
        a, d, alpha = self.CASES[0]
        b = 0.5 * alpha
        for _ in range(60):
            g = a * d * math.sin(alpha - 2 * b) + a * math.sin(b) - d * math.sin(alpha - b)
            b -= g / (-2 * a * d * math.cos(alpha - 2 * b) + a * math.cos(b) + d * math.cos(alpha - b))
        self.assertFalse(0 <= b <= alpha)


if __name__ == "__main__":
    unittest.main()
