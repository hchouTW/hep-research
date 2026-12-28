"""Results do not depend on the unit of a parameter. SYNTHETIC data only. Each class belongs to one correction of an
absolute step or tolerance (docs/evidence/sci-fixes.json); expected values come from SciPy, SymPy or exact fractions, not
from the tools. Tolerances were fixed before the runs."""
import contextlib
import copy
import io
import json
import math
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import interpolate, optimize

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import covariance_fit as cf  # noqa: E402
import degeneracy as dg  # noqa: E402
import sweighted_fit as sw  # noqa: E402
from tests.skills.hep_statistics.test_grid_fit import EDGES, R, components, measurement, prediction  # noqa: E402


def run(module, argv, **docs):
    """The tool's main in this process: (exit code, printed JSON). docs: placeholder @name -> input document."""
    with tempfile.TemporaryDirectory() as d:
        args = []
        for a in argv:
            if a.startswith("@"):
                path = Path(d) / f"{a[1:]}.json"
                path.write_text(json.dumps(docs[a[1:]]))
                a = str(path)
            args.append(a)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = module.main(args)
            except SystemExit as exc:
                code = exc.code
    return code, json.loads(out.getvalue())


# ------------------------------------------------------------------------------------------- grid fit and its scan
D0_AXIS = np.linspace(1.0, 5.0, 9)
SLOPE_AXIS = np.linspace(0.2, 1.0, 9)
NOISE = np.array([0.4, -1.1, 0.7, 0.2, -0.6, 1.3, -0.5])


def curved(d0, slope):
    """A ratio that falls with D0 (in units of the axis) and with rigidity."""
    return (R / 10.0) ** -slope / d0


def linear(d0, slope):
    """Linear in both parameters, so that the multilinear interpolation is exact."""
    return 2.0 + 0.3 * d0 + slope * np.log(R / 10.0) / 3.0


def grid_doc(unit, model=curved, truth=(3.13, 0.57), scan=None, d0_axis=D0_AXIS):
    y = model(*truth) * (1.0 + 0.01 * NOISE)
    nodes = [prediction({"D0": float(a * unit), "delta": float(b)}, model(a, b)) for a in d0_axis for b in SLOPE_AXIS]
    doc = {"model": "tabulated-grid", "measurement": measurement(y, components(model(*truth), 0.01, 0.005)),
           "predictions": nodes, "grid": {"parameters": [{"name": "D0", "scale": "linear"},
                                                         {"name": "delta", "scale": "linear"}]}}
    if scan:
        doc["degeneracy_scan"] = scan
    return doc


def grid_data(model=curved, truth=(3.13, 0.57)):
    v = model(*truth)
    return v * (1.0 + 0.01 * NOISE), np.diag((0.01 * v) ** 2) + np.outer(0.005 * v, 0.005 * v)


def best(fit, unit):
    p = {q["name"]: q for q in fit["parameters"]}
    return p["D0"]["best_fit"] / unit, p["delta"]["best_fit"]


class GridFitUnits(unittest.TestCase):
    """GRID-FIT-AXIS-UNIT: D0 in cm^2/s on a linear axis (values near 3e28)."""
    UNITS = (1e28, 1e10, 1e-7, 1e-26)

    @staticmethod
    def scipy_fit(fixed_delta=None):
        """The same table, interpolated by scipy.interpolate and minimized by scipy.optimize with D0 of order 1."""
        table = np.array([[curved(a, b) for b in SLOPE_AXIS] for a in D0_AXIS])
        f = interpolate.RegularGridInterpolator((D0_AXIS, SLOPE_AXIS), table, method="linear")
        y, cov = grid_data()
        ci = np.linalg.inv(cov)

        def chi2(p):
            p = np.clip(p if fixed_delta is None else [p[0], fixed_delta], [1.0, 0.2], [5.0, 1.0])
            r = y - f(p)[0]
            return float(r @ ci @ r)
        runs = [optimize.minimize(chi2, s, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-11, "maxiter": 4000})
                for s in ([3.2, 0.56], [2.9, 0.6], [3.4, 0.5])]
        return min(runs, key=lambda r: r.fun)

    def test_best_fit_against_scipy(self):
        ref = self.scipy_fit()
        for u in self.UNITS:
            with self.subTest(unit=u):
                fit = cf.grid_fit(grid_doc(u))["fits"][0]
                d0, delta = best(fit, u)
                self.assertAlmostEqual(d0, ref.x[0], delta=2e-4)       # the errors are 0.02 and 0.0026
                self.assertAlmostEqual(delta, ref.x[1], delta=3e-5)
                self.assertAlmostEqual(fit["chi2"], ref.fun, delta=1e-4)

    def test_best_fit_of_a_linear_model_against_exact_fractions(self):
        # the generalized least-squares equations solved in exact arithmetic
        import sympy
        y, cov = grid_data(linear)
        a, b = sympy.symbols("a b")
        q = lambda v: sympy.Rational(Fraction(float(v)))  # noqa: E731
        res = sympy.Matrix([q(yi) - 2 - q(0.3) * a - b * q(x) for yi, x in zip(y, np.log(R / 10.0) / 3.0)])
        chi2 = (res.T * sympy.Matrix(len(y), len(y), [q(v) for v in cov.ravel()]).LUsolve(res))[0]
        sol = sympy.solve([sympy.diff(chi2, a), sympy.diff(chi2, b)], [a, b])
        for u in self.UNITS:
            with self.subTest(unit=u):
                d0, delta = best(cf.grid_fit(grid_doc(u, linear))["fits"][0], u)
                self.assertAlmostEqual(d0, float(sol[a]), delta=2e-4)
                self.assertAlmostEqual(delta, float(sol[b]), delta=1e-4)

    def test_every_unit_gives_the_same_minimum(self):
        base = cf.grid_fit(grid_doc(1.0))["fits"][0]
        for k in range(-30, 31, 6):
            with self.subTest(unit=f"1e{k}"):
                fit = cf.grid_fit(grid_doc(10.0 ** k))["fits"][0]
                self.assertAlmostEqual(best(fit, 10.0 ** k)[0], best(base, 1.0)[0], delta=2e-4)
                self.assertAlmostEqual(fit["chi2"], base["chi2"], delta=1e-5)

    def test_negative_control_the_raw_coordinate_does_not_move(self):
        with mock.patch.object(dg, "axis_units", lambda lo, hi: np.ones(len(lo)), create=True):
            d0, _ = best(cf.grid_fit(grid_doc(1e28))["fits"][0], 1e28)
        self.assertGreater(abs(d0 - self.scipy_fit().x[0]), 0.05)
        self.assertIn(round(d0, 9), [round(v, 9) for v in D0_AXIS])    # it stays on a node


class ProfileScanUnits(unittest.TestCase):
    """DEGENERACY-SCAN-AXIS-UNIT: the profiled parameters of a scan follow the data in every unit."""
    DELTAS = (0.55, 0.57, 0.6)

    def scan(self, unit, spec):
        fit = cf.grid_fit(grid_doc(unit, scan=spec))["fits"][0]
        return fit["profile_scans"][0]

    def test_profiled_parameter_against_scipy(self):
        values = [GridFitUnits.scipy_fit(d) for d in self.DELTAS]
        low = GridFitUnits.scipy_fit().fun
        for u in GridFitUnits.UNITS:
            points = self.scan(u, {"parameter": "delta", "values": list(self.DELTAS)})["points"]
            for ref, point in zip(values, points):
                with self.subTest(unit=u, delta=point["scan_value"]):
                    self.assertAlmostEqual(point["parameters"]["D0"] / u, ref.x[0], delta=2e-4)
                    self.assertAlmostEqual(point["delta_m2ll"], ref.fun - low, delta=2e-3)

    def test_profile_of_a_linear_model_is_the_exact_parabola(self):
        # the profile of a linear Gaussian model is a parabola whose curvature is the inverse variance (exact fractions)
        import sympy
        y, cov = grid_data(linear)
        q = lambda v: sympy.Rational(Fraction(float(v)))  # noqa: E731
        w = sympy.Matrix(7, 7, [q(v) for v in cov.ravel()]).inv()
        design = sympy.Matrix([[q(0.3), q(x)] for x in np.log(R / 10.0) / 3.0])
        f = design.T * w * design
        t = f.LUsolve(design.T * w * sympy.Matrix([q(v) - 2 for v in y]))
        curvature = f[1, 1] - f[0, 1] ** 2 / f[0, 0]
        for u in GridFitUnits.UNITS:
            fit = cf.grid_fit(grid_doc(u, linear, scan={"parameter": "delta", "values": [0.4, 0.5, 0.65]}))["fits"][0]
            for point in fit["profile_scans"][0]["points"]:
                with self.subTest(unit=u, delta=point["scan_value"]):
                    d = q(point["scan_value"]) - t[1]
                    self.assertAlmostEqual(point["delta_m2ll"], float(curvature * d * d), delta=2e-3)
                    self.assertAlmostEqual(point["parameters"]["D0"] / u, float(t[0] - f[0, 1] / f[0, 0] * d), delta=1e-3)

    @staticmethod
    def valley(unit, spec):
        """-2 ln L that depends on x / unit - y only (a flat direction), scanned."""
        def m2ll(p):
            return ((p[0] / unit - p[1]) / 0.05) ** 2
        return dg.profile_scan(m2ll, np.array([3.0 * unit, 3.0]), [(1.0 * unit, 5.0 * unit), (1.0, 5.0)], ["x", "y"],
                               ["linear", "linear"], dg.parse_scan(spec, ["x", "y"]), 0.0)

    def test_a_flat_direction_is_found_in_every_unit(self):
        for u in (1.0,) + GridFitUnits.UNITS:
            for spec in ({"parameter": "y", "points": 9}, {"direction": {"x": u, "y": 1.0}, "points": 9}):
                with self.subTest(unit=u, spec=spec):
                    entries, scans, warnings = self.valley(u, spec)
                    self.assertTrue(scans[0]["degenerate"])
                    self.assertEqual(len(entries), 1, warnings)
                    self.assertEqual(scans[0]["unconverged_points"], 0)
                    self.assertLess(max(p["delta_m2ll"] for p in scans[0]["points"]), 1e-6)
                    self.assertAlmostEqual(entries[0]["valid_range"]["x"]["max"] / u, 5.0, delta=0.05)

    def test_negative_control_the_raw_coordinate_does_not_move(self):
        with mock.patch.object(dg, "axis_units", lambda lo, hi: np.ones(len(lo)), create=True):
            points = self.scan(1e28, {"parameter": "delta", "values": list(self.DELTAS)})["points"]
        self.assertEqual(len({p["parameters"]["D0"] for p in points}), 1)   # the same D0 for every delta


class CoarseScan(unittest.TestCase):
    """DEGENERACY-SCAN-EMPTY-INTERVAL: a scan whose points all lie outside the interval around the best fit."""

    @staticmethod
    def quadratic(values, rho=0.6, best=(0.31, -0.2), sigma=(0.02, 0.05)):
        cov = np.array([[sigma[0] ** 2, rho * sigma[0] * sigma[1]], [rho * sigma[0] * sigma[1], sigma[1] ** 2]])
        ci = np.linalg.inv(cov)

        def m2ll(p):
            d = np.asarray(p) - best
            return float(d @ ci @ d)
        spec = dg.parse_scan({"parameter": "x", "values": values}, ["x", "y"])
        return dg.profile_scan(m2ll, np.array(best), [(-1.0, 1.0), (-1.0, 1.0)], ["x", "y"], ["linear", "linear"], spec, 0.0)

    def test_interval_of_a_gaussian_profile_is_one_standard_deviation(self):
        # Delta(-2 ln L) = 1 of a Gaussian profile lies one standard deviation from the best fit (Wilks)
        for values in ([-0.5, 0.0, 0.2, 0.4, 0.9], [0.25, 0.36], [-0.2, 0.8]):   # y stays inside its box
            with self.subTest(values):
                _, scans, warnings = self.quadratic(values)
                iv = scans[0]["flat_interval"]
                self.assertAlmostEqual(iv["min"], 0.29, delta=1e-5)
                self.assertAlmostEqual(iv["max"], 0.33, delta=1e-5)
                y = scans[0]["valid_range"]["y"]                    # y moves by rho sigma_y per sigma_x
                self.assertAlmostEqual(y["min"], -0.23, delta=1e-4)
                self.assertAlmostEqual(y["max"], -0.17, delta=1e-4)
                self.assertFalse(scans[0]["degenerate"])
                self.assertTrue(any("no point of the parameter scan" in w for w in warnings), warnings)

    def test_interval_against_a_scipy_root(self):
        fit = cf.grid_fit(grid_doc(1.0, scan={"parameter": "delta"}))["fits"][0]          # the default 41 points
        scan = fit["profile_scans"][0]
        low = GridFitUnits.scipy_fit()
        for key, away in (("min", -0.02), ("max", 0.02)):
            end = optimize.brentq(lambda d: GridFitUnits.scipy_fit(d).fun - low.fun - 1.0, low.x[1], low.x[1] + away, xtol=1e-6)
            self.assertAlmostEqual(scan["flat_interval"][key], end, delta=4e-4)       # sigma 0.0026; not quite a parabola

    def test_the_interval_is_ordered_and_holds_the_best_fit(self):
        rng = np.random.default_rng(11)
        for _ in range(60):
            values = sorted(set(rng.uniform(-1, 1, int(rng.integers(2, 8))).tolist()))
            _, scans, _ = self.quadratic(values, rho=float(rng.uniform(-0.9, 0.9)))
            iv, vr = scans[0]["flat_interval"], scans[0]["valid_range"]
            self.assertLessEqual(iv["min"], iv["max"])
            self.assertLessEqual(max(vr["x"]["min"] - 0.31, 0.31 - vr["x"]["max"]), 0.02 + 1e-6)

    def test_a_plane_without_a_near_point_gives_the_best_fit(self):
        _, scans, warnings = dg.profile_scan(lambda p: ((p[0] - 0.31) / 0.02) ** 2 + ((p[1] + 0.2) / 0.05) ** 2,
                                             np.array([0.31, -0.2]), [(-1.0, 1.0)] * 2, ["x", "y"], ["linear"] * 2,
                                             dg.parse_scan({"plane": ["x", "y"], "points": [3, 3]}, ["x", "y"]), 0.0)
        self.assertEqual(scans[0]["valid_range"], {"x": {"min": 0.31, "max": 0.31}, "y": {"min": -0.2, "max": -0.2}})
        self.assertFalse(scans[0]["degenerate"])
        self.assertTrue(any("no point of the plane scan" in w for w in warnings))

    def test_a_best_fit_outside_the_scanned_values_is_the_open_end(self):
        _, scans, _ = self.quadratic([0.5, 0.7])
        self.assertAlmostEqual(scans[0]["flat_interval"]["min"], 0.31, delta=1e-12)
        self.assertAlmostEqual(scans[0]["flat_interval"]["max"], 0.33, delta=1e-5)
        self.assertEqual(scans[0]["range_ends"], {"min": "scan-edge", "max": "threshold"})


def lifetimes(n, seed=3):
    """Events (m, t): a Gaussian signal of 40% with lifetime 1.5 and a flat background with lifetime 0.5."""
    rng = np.random.default_rng(seed)
    ns = int(0.4 * n)
    m = np.concatenate([rng.normal(0.5, 0.05, ns), rng.uniform(0, 1, n - ns)])
    t = np.concatenate([rng.exponential(1.5, ns), rng.exponential(0.5, n - ns)])
    keep = (m >= 0) & (m <= 1)
    return m[keep], t[keep]


class SweightedUnits(unittest.TestCase):
    """SWEIGHTED-ASYMPTOTIC-STEP: the asymptotic uncertainty of a lifetime in seconds, and with a million events."""

    @staticmethod
    def symbolic(m, t):
        """A^-1 B A^-T of the stacked estimating equations (Langenbruch 2022) with SymPy's derivatives."""
        import sympy
        from scipy.stats import norm
        a, b, ns, nb, p, q, r, tau, x = sympy.symbols("a b ns nb p q r tau x")
        den = ns * a + nb * b
        weight = (r * a - q * b) / (p * r - q ** 2) / den
        eq = sympy.Matrix([a / den, b / den, a ** 2 / den ** 2, a * b / den ** 2, b ** 2 / den ** 2,
                           weight * sympy.diff(-sympy.log(tau) - x / tau, tau)])
        theta = (ns, nb, p, q, r, tau)
        value = sympy.lambdify((a, b, x) + theta, list(eq), "numpy", cse=True)
        slope = sympy.lambdify((a, b, x) + theta, list(eq.jacobian(theta)), "numpy", cse=True)
        fa = norm.pdf(m, 0.5, 0.05) / (norm.cdf(1, 0.5, 0.05) - norm.cdf(0, 0.5, 0.05))
        fb = np.ones_like(m)
        frac = optimize.brentq(lambda z: float(np.sum((fa - fb) / (z * fa + (1 - z) * fb))), 0.05, 0.9, xtol=1e-14)
        y = np.array([frac, 1 - frac]) * len(m)
        d = y[0] * fa + y[1] * fb
        w = [float(np.sum(u * v / d ** 2)) for u, v in ((fa, fa), (fa, fb), (fb, fb))]
        sweight = (w[2] * fa - w[1] * fb) / d
        at = (fa, fb, t, *y, *w, float(np.sum(sweight * t) / np.sum(sweight)))
        u = np.column_stack([np.broadcast_to(v, m.shape) for v in value(*at)])
        jac = np.array([float(np.sum(np.broadcast_to(v, m.shape))) for v in slope(*at)]).reshape(6, 6)
        jac -= np.diag([0, 0, 1.0, 1.0, 1.0, 0])
        inv = np.linalg.inv(jac)
        return float(np.sqrt((inv @ (u.T @ u) @ inv.T)[5, 5]))

    def test_sigma_against_sympy_derivatives(self):
        m, t = lifetimes(2000)
        ref = self.symbolic(m, t)
        for u in (1.0, 1e-6, 1e-9, 1e-12, 1e6):
            with self.subTest(unit=u):
                self.assertAlmostEqual(sw.chain(m, t * u, 0.5, 0.05)["sigma"]["asymptotic"] / u / ref, 1.0, delta=1e-6)

    def test_sigma_with_a_million_events(self):
        m, t = lifetimes(1000000)
        self.assertAlmostEqual(sw.chain(m, t, 0.5, 0.05)["sigma"]["asymptotic"] / self.symbolic(m, t), 1.0, delta=1e-6)

    def test_sigma_against_the_jackknife(self):
        # delete-one jackknife of the whole chain, the yields by scipy.optimize: 300 events, agreement to O(1/n)
        from scipy.stats import norm
        m, t = lifetimes(300, 5)
        fa = norm.pdf(m, 0.5, 0.05)

        def tau(keep):
            f = fa[keep]
            z = optimize.brentq(lambda v: float(np.sum((f - 1) / (v * f + 1 - v))), 0.01, 0.95, xtol=1e-14)
            d = len(f) * (z * f + 1 - z)
            q, r = float(np.sum(f / d ** 2)), float(np.sum(1 / d ** 2))
            w = (r * f - q) / d
            return float(np.sum(w * t[keep]) / np.sum(w))
        n = len(m)
        drop = np.array([tau(np.arange(n) != i) for i in range(n)])
        ref = math.sqrt((n - 1) / n * float(np.sum((drop - drop.mean()) ** 2)))
        for u in (1.0, 1e-12):
            with self.subTest(unit=u):
                self.assertAlmostEqual(sw.chain(m, t * u, 0.5, 0.05)["sigma"]["asymptotic"] / u / ref, 1.0, delta=0.05)

    def test_command_line_in_seconds(self):
        m, t = lifetimes(2000)
        doc = {"m": m.tolist(), "t": (t * 1e-12).tolist(), "signal": {"mean": 0.5, "width": 0.05}}
        code, out = run(sw, ["fit", "--input", "@i", "--bootstrap", "60"], i=doc)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["sigma"]["asymptotic"] / out["sigma"]["bootstrap"], 1.0, delta=0.35)

    def test_negative_control_differences_with_a_fixed_step(self):
        def differences(theta, F, t):
            def total(x):
                u, k = sw._estimating(x, F, t)
                return u.sum(axis=0) - k
            steps = 1e-6 * np.maximum(1.0, np.abs(theta))
            return np.column_stack([(total(theta + e) - total(theta - e)) / (2 * h) for h, e in zip(steps, np.diag(steps))])
        m, t = lifetimes(2000)
        ref = self.symbolic(m, t)
        with mock.patch.object(sw, "_bread", differences, create=True):
            self.assertAlmostEqual(sw.chain(m, t, 0.5, 0.05)["sigma"]["asymptotic"] / ref, 1.0, delta=1e-5)
            self.assertGreater(sw.chain(m, t * 1e-12, 0.5, 0.05)["sigma"]["asymptotic"] / 1e-12 / ref, 1e3)


if __name__ == "__main__":
    unittest.main()
