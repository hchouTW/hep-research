"""Results do not depend on the unit of a parameter. SYNTHETIC data only. Each class belongs to one correction of an
absolute step or tolerance (docs/evidence/sci-fixes.json); expected values come from SciPy, SymPy or exact fractions, not
from the tools. Tolerances were fixed before the runs."""
import contextlib
import copy
import io
import itertools
import json
import math
import sys
import tempfile
import types
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import interpolate, optimize

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import amplitude_and_angular as aa  # noqa: E402
import build_covariance as bc  # noqa: E402
import combine_likelihoods as cl  # noqa: E402
import covariance_fit as cf  # noqa: E402
import degeneracy as dg  # noqa: E402
import efficiency as ef  # noqa: E402
import look_elsewhere as le  # noqa: E402
import model_comparison as mc  # noqa: E402
import oscillation_stats as osc  # noqa: E402
import partial_pooling as pp  # noqa: E402
import propagation_fit as pf  # noqa: E402
import resonance_search as rs  # noqa: E402
import split_consistency as sc  # noqa: E402
import state_space as sp  # noqa: E402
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


# the fit and the scans of a tabulated grid without the search from cell to cell (GRID-FIT-KINK), for negative controls
@contextlib.contextmanager
def without_cells():
    with mock.patch.object(dg, "settle_in_cells", lambda f, x, val, *a, **k: (val, x), create=True), \
            mock.patch.object(cf, "_points_below", lambda *a: [], create=True):
        yield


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
        with mock.patch.object(dg, "axis_units", lambda lo, hi: np.ones(len(lo)), create=True), without_cells():
            d0, _ = best(cf.grid_fit(grid_doc(1e28))["fits"][0], 1e28)
        self.assertGreater(abs(d0 - self.scipy_fit().x[0]), 0.05)
        self.assertIn(round(d0, 9), [round(v, 9) for v in D0_AXIS])    # it stays on a node


class GridKinks(unittest.TestCase):
    """GRID-FIT-KINK: a tabulated grid is interpolated linearly in every cell, so chi2 has kinks at the nodes; with
    correlated parameters the optimizer stopped at one, above the minimum."""
    SEEDS = (2, 15, 17, 28, 33, 47)          # curved tables
    EXACT = (56, 265, 357, 363, 411)         # tables in integers

    @staticmethod
    def interpolate(corners, w, skip=None):
        """Value at the point w of a cell, or its derivative in coordinate skip; corners: shape (2,) * k + (n,)."""
        for j, x in enumerate(w):
            corners = corners[1] - corners[0] if j == skip else corners[0] * (1 - x) + corners[1] * x
        return corners

    @staticmethod
    def tables(axes, values):
        """(lower nodes, widths, corner values) of every cell."""
        for cell in itertools.product(*[range(len(a) - 1) for a in axes]):
            yield (np.array([a[i] for a, i in zip(axes, cell)]), np.array([a[i + 1] - a[i] for a, i in zip(axes, cell)]),
                   values[tuple(slice(i, i + 2) for i in cell)])

    def lowest(self, axes, values, y, e, held=None):
        """Lowest chi2 over all cells, bounded least squares in each; held = (coordinate, value)."""
        k, best = len(axes), math.inf
        for low, width, corners in self.tables(axes, values):
            w, free = np.full(k, 0.5), list(range(k))
            if held:
                w[held[0]] = (held[1] - low[held[0]]) / width[held[0]]
                free.remove(held[0])
                if not -1e-9 <= w[held[0]] <= 1 + 1e-9:
                    continue

            def at(z, w=w, free=free):
                q = w.copy()
                q[free] = z
                return q
            r = optimize.least_squares(
                lambda z: (self.interpolate(corners, at(z)) - y) / e, np.full(len(free), 0.5), bounds=(0, 1), xtol=1e-14, ftol=1e-14,
                gtol=1e-12, jac=lambda z: np.array([self.interpolate(corners, at(z), j) / e for j in free]).T)
            best = min(best, 2 * r.cost)
        return best

    @staticmethod
    def sample(seed):
        """Two parameters with nearly the same effect on seven points, on uneven axes."""
        rng = np.random.default_rng([92, seed])
        axes = [np.sort(np.concatenate([[0, 1], rng.uniform(0.05, 0.95, 4)])) for _ in range(2)]
        slope = rng.normal(size=7)
        slope = np.array([slope, -slope + 10 ** rng.uniform(-2.5, -1) * rng.normal(size=7)])
        return rng, axes, slope, 10 ** rng.uniform(-2, -1)

    def curved(self, seed):
        rng, axes, slope, e = self.sample(seed)
        values = np.array([[5 * np.exp((a * slope[0] + b * slope[1]) / 2) for b in axes[1]] for a in axes[0]])
        return axes, values, 5 * np.exp(rng.uniform(0.3, 0.7, 2) @ slope / 2) + e * rng.normal(size=7), e

    def additive(self, seed):
        """Tables of the form f(p) + g(q), in integers: chi2 is a quadratic form in every cell."""
        rng, axes, slope, e = self.sample(seed)
        e /= 10
        table = [np.round(1e4 * np.sinh(1.5 * a)[:, None] * s) for a, s in zip(axes, slope)]
        axes = [np.round(a * 1e4) for a in axes]
        y = np.round(1e4 * (np.sinh(1.5 * rng.uniform(0.3, 0.7, 2)) @ slope + e * rng.normal(size=7)))
        return axes, table[0][:, None, :] + table[1][None, :, :], y, float(np.round(1e4 * e)) or 1.0

    def exact(self, axes, values, y, e):
        """Lowest chi2 over the inside, the edges and the corners of every cell, in fractions."""
        best = None
        for _, _, c in self.tables(axes, values):
            r0 = [Fraction(int(v)) for v in y - c[0, 0]]
            g = [[Fraction(int(v)) for v in c[1, 0] - c[0, 0]], [Fraction(int(v)) for v in c[0, 1] - c[0, 0]]]

            def dot(a, b):
                return sum(u * v for u, v in zip(a, b))
            aa, ab, bb, ra, rb, rr = dot(g[0], g[0]), dot(g[0], g[1]), dot(g[1], g[1]), dot(r0, g[0]), dot(r0, g[1]), dot(r0, r0)
            points = [(Fraction(i), Fraction(j)) for i in (0, 1) for j in (0, 1)]
            points += [((ra - j * ab) / aa, Fraction(j)) for j in (0, 1)] + [(Fraction(i), (rb - i * ab) / bb) for i in (0, 1)]
            det = aa * bb - ab * ab
            points.append(((ra * bb - rb * ab) / det, (rb * aa - ra * ab) / det))
            for s, t in points:
                if 0 <= s <= 1 and 0 <= t <= 1:
                    v = rr - 2 * s * ra - 2 * t * rb + s * s * aa + 2 * s * t * ab + t * t * bb
                    best = v if best is None else min(best, v)
        return float(best) / e ** 2

    def fit(self, axes, values, y, e, start=None, scan=None):
        grid = cf._Grid.__new__(cf._Grid)
        grid.axes, grid.V = axes, values
        grid.lo, grid.hi = np.array([a[0] for a in axes]), np.array([a[-1] for a in axes])
        names = [f"p{i}" for i in range(len(axes))]
        return cf._grid_one(grid, names, ["linear"] * len(axes), y, np.eye(len(y)) * e * e, None, start, {}, {},
                            dg.parse_scan(scan, names) if scan else None)

    def test_fit_against_scipy_in_every_cell(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                case = self.curved(seed)
                self.assertLess(abs(self.fit(*case)["chi2"] - self.lowest(*case)), 1e-6)

    def test_fit_against_exact_fractions_in_every_cell(self):
        for seed in self.EXACT:
            with self.subTest(seed=seed):
                case = self.additive(seed)
                want = self.exact(*case)
                self.assertLess(abs(self.fit(*case)["chi2"] - want), 1e-6 * (1 + want))

    def test_scan_against_scipy_in_every_cell(self):
        for seed in self.SEEDS:
            with self.subTest(seed=seed):
                axes, values, y, e = self.curved(seed)
                out = self.fit(axes, values, y, e, scan={"parameter": "p0", "points": 9})
                for p in out["profile_scans"][0]["points"]:
                    want = self.lowest(axes, values, y, e, held=(0, p["scan_value"]))
                    self.assertLess(abs(p["delta_m2ll"] + out["chi2"] - want), 1e-5 * (1 + want))

    def test_the_start_does_not_matter(self):
        axes, values, y, e = self.curved(self.SEEDS[0])
        for start in ([0.1, 0.1], [0.9, 0.9], [0.1, 0.9]):
            with self.subTest(start=start):
                self.assertAlmostEqual(self.fit(axes, values, y, e, start=np.array(start))["chi2"], self.lowest(axes, values, y, e), delta=1e-6)

    def test_a_valley_between_the_nodes(self):
        # stored table (synthetic, 15 x 17 nodes, in errors of the data, which are at 0): the valley is so narrow that the lowest nodes
        # are far from its lowest part
        doc = json.loads((Path(__file__).parent / "fixtures" / "grid_fit_narrow_valley.json").read_text())
        axes, values = [np.array(a) for a in doc["axes"]], np.array(doc["residuals"])
        case = (axes, values, np.zeros(values.shape[-1]), 1.0)
        out = self.fit(*case)
        self.assertTrue(out["converged"])
        self.assertLess(out["chi2"] - self.lowest(*case), 1e-5)

    def on_the_line(self, axes, values, y, e, d, c):
        """Lowest chi2 of two parameters with d . x = c: SciPy on the piece of the line in every cell."""
        best = math.inf
        for low, width, corners in self.tables(axes, values):
            a, b = d * width, c - d @ low
            ends = [np.array([w, (b - a[0] * w) / a[1]]) for w in (0.0, 1.0)] + [np.array([(b - a[1] * w) / a[0], w]) for w in (0.0, 1.0)]
            ends = [np.clip(q, 0.0, 1.0) for q in ends if np.all((q >= -1e-12) & (q <= 1 + 1e-12))]
            if not ends:
                continue
            p, q = min(ends, key=tuple), max(ends, key=tuple)

            def chi2(s, p=p, q=q, corners=corners):
                return float(np.sum(((self.interpolate(corners, p + s * (q - p)) - y) / e) ** 2))
            for lo, hi in ((0.0, 0.5), (0.5, 1.0)):         # a quartic: at most two minima
                best = min(best, optimize.minimize_scalar(chi2, bounds=(lo, hi), method="bounded", options={"xatol": 1e-12}).fun, chi2(lo), chi2(hi))
        return best

    def narrow_line(self):
        """(case, d, distance): a stored table (synthetic, 4 x 17 nodes, as in test_a_valley_between_the_nodes) and a point of a direction scan."""
        doc = json.loads((Path(__file__).parent / "fixtures" / "grid_scan_narrow_valley.json").read_text())
        values = np.array(doc["residuals"])
        return ([np.array(a) for a in doc["axes"]], values, np.zeros(values.shape[-1]), 1.0), np.array(doc["direction"]), doc["value"]

    def scanned(self, case, d, t):
        """(chi2 of the direction scan at the distance t, d . x there)."""
        out = self.fit(*case, scan={"direction": {"p0": d[0], "p1": d[1]}, "values": [t / 2, t]})
        point, best = out["profile_scans"][0]["points"][1], [p["best_fit"] for p in out["parameters"]]
        self.assertIsNotNone(point["converged_by"])
        self.assertAlmostEqual(d @ [point["parameters"][n] for n in ("p0", "p1")], d @ best + t, delta=1e-9)
        return point["delta_m2ll"] + out["chi2"], d @ best + t

    def test_a_direction_scan_in_a_narrow_valley(self):
        case, d, t = self.narrow_line()
        got, c = self.scanned(case, d, t)
        self.assertLess(abs(got - self.on_the_line(*case, d, c)), 1e-4)

    def test_every_point_of_a_direction_scan_is_found(self):
        # also where the first search leaves the box: the lowest point of the line is then on an edge of the grid
        for seed in self.SEEDS:
            axes, values, y, e = case = self.curved(seed)
            out = self.fit(*case, scan={"direction": {"p0": 0.6, "p1": -0.8}, "points": 9})
            best, d = [p["best_fit"] for p in out["parameters"]], np.array([0.6, -0.8])
            for p in out["profile_scans"][0]["points"]:
                with self.subTest(seed=seed, distance=p["scan_value"]):
                    self.assertIsNotNone(p["converged_by"])
                    want = self.on_the_line(*case, d, d @ best + p["scan_value"])
                    self.assertLess(abs(p["delta_m2ll"] + out["chi2"] - want), 1e-5 * (1 + want))

    def test_negative_control_a_scan_from_the_lowest_nodes_only(self):
        case, d, t = self.narrow_line()
        real = dg.lowest_in_cells
        with mock.patch.object(dg, "lowest_in_cells", lambda *a, **k: real(*a[:6], **{key: v for key, v in k.items() if key != "below"})):
            got, c = self.scanned(case, d, t)
        self.assertGreater(got - self.on_the_line(*case, d, c), 1.0)

    def test_the_cells_alone_give_the_scan_points(self):
        # without the starts at the lowest nodes: held coordinate, and a direction in the plane of both parameters
        d = np.array([0.6, -0.8])
        for seed in self.SEEDS:
            axes, values, y, e = case = self.curved(seed)
            tables = [values / e]
            with self.subTest(seed=seed):
                for x in (0.2, 0.55, 0.9):
                    i = int(np.searchsorted(axes[0], x)) - 1
                    w = (x - axes[0][i]) / (axes[0][i + 1] - axes[0][i])
                    cut = tables[0][i] * (1 - w) + tables[0][i + 1] * w
                    q = cf._points_below(axes[1:], y / e, [cut], 1e300, 0.0)[0]
                    got = float(np.sum((np.array([np.interp(q[0], axes[1], v) for v in cut.T]) - y / e) ** 2))
                    self.assertLess(abs(got - self.lowest(*case, held=(0, x))), 1e-6 * (1 + got))
                for c in (-0.5, 0.0, 0.3):
                    q = cf._points_below(axes, y / e, tables, 1e300, 0.0, plane=(d, c))[0]
                    self.assertAlmostEqual(d @ q, c, delta=1e-9)
                    i, j = [min(int(np.searchsorted(a, v, side="right")) - 1, len(a) - 2) for a, v in zip(axes, q)]
                    w = [(v - a[m]) / (a[m + 1] - a[m]) for a, v, m in zip(axes, q, (i, j))]
                    got = float(np.sum((self.interpolate(values[i:i + 2, j:j + 2], w) - y) ** 2)) / e ** 2
                    self.assertLess(abs(got - self.on_the_line(*case, d, c)), 1e-3 * (1 + got))

    def test_negative_control_without_the_cells_it_stops_early(self):
        case = self.curved(self.SEEDS[0])
        with without_cells():
            self.assertGreater(self.fit(*case)["chi2"] - self.lowest(*case), 1e-3)


class GridCellMinima(unittest.TestCase):
    """GRID-FIT-KINK: in a wide cell with a strongly curved prediction chi2 has several minima; the search starts from every corner."""
    SEEDS = (12, 40, 130)

    @staticmethod
    def value(corners, w):
        for x in w:
            corners = corners[0] * (1 - x) + corners[1] * x
        return corners

    def lowest(self, residuals, scale=None):
        """Lowest chi2 over all cells: SciPy least squares from the centre, the corners and ten more points of each. scale: the
        table times the relative uncertainty of the normalization, whose nuisance is the last coordinate."""
        k, best, more = residuals.ndim - 1, math.inf, np.random.default_rng(1).uniform(0, 1, (10, residuals.ndim - 1))
        nz = scale is not None
        for cell in itertools.product(*[range(m - 1) for m in residuals.shape[:-1]]):
            at = tuple(slice(i, i + 2) for i in cell)

            def f(z, at=at):
                r = self.value(residuals[at], z[:k])
                return np.append(r + z[k] * self.value(scale[at], z[:k]), z[k]) if nz else r
            for w in [np.full(k, 0.5), *(np.clip(b, 0.01, 0.99) for b in itertools.product((0.0, 1.0), repeat=k)), *more]:
                r = optimize.least_squares(f, np.append(w, [0.0] * nz), bounds=([0.0] * k + [-np.inf] * nz, [1.0] * k + [np.inf] * nz),
                                           x_scale="jac", xtol=1e-13, ftol=1e-13)
                best = min(best, 2 * r.cost)
        return best

    @staticmethod
    def curved(seed):
        """(axes, residuals) in errors of the data: three nodes per axis, three parameters with strong, similar effects."""
        rng = np.random.default_rng([93, seed])
        axes, x = [np.array([0.0, rng.uniform(0.3, 0.7), 1.0]) for _ in range(3)], np.linspace(0, 1, 6)
        shape = rng.normal(size=3) + 0.5 * rng.normal(size=(3, 3))
        shape = 3.0 * rng.choice([-1, 1], 3)[:, None] * (shape @ np.array([np.ones(6), x, np.sin(3 * x)]))
        table = np.array([np.exp(np.array(p) @ shape) for p in itertools.product(*axes)]).reshape(3, 3, 3, 6)
        measured = np.exp(rng.uniform(0.1, 0.9, 3) @ shape)
        return axes, (table - measured) / (0.05 * measured), table / measured

    def estimate(self, axes, residuals, limit=1e300, scale=None, **k):
        """chi2 at the lowest point of _points_below."""
        tables = [residuals] if scale is None else [residuals, scale]
        found = cf._points_below(axes, np.zeros(residuals.shape[-1]), tables, limit, 0.0, **k)
        if not found:
            return math.inf
        q, dim = found[0], len(axes)
        cell = [min(int(np.searchsorted(a, v, side="right")) - 1, len(a) - 2) for a, v in zip(axes, q)]
        w = [(v - a[i]) / (a[i + 1] - a[i]) for a, v, i in zip(axes, q, cell)]
        at = tuple(slice(i, i + 2) for i in cell)
        r = self.value(residuals[at], w)
        return float(np.sum(r ** 2)) if scale is None else float(np.sum((r + q[dim] * self.value(scale[at], w)) ** 2) + q[dim] ** 2)

    def stored(self):
        """A table of the eleventh review (synthetic, 3 x 3 x 5 x 3 nodes, in errors of the data, which are at 0)."""
        doc = json.loads((Path(__file__).parent / "fixtures" / "grid_fit_two_minima.json").read_text())
        return [np.array(a) for a in doc["axes"]], np.array(doc["residuals"])

    def test_the_lowest_of_two_minima_in_a_cell(self):
        # the lowest chi2 is on the grid edge; the fit was accepted at the other minimum, 17,333 above
        axes, residuals = self.stored()
        grid = cf._Grid(axes, residuals)
        with self.assertRaisesRegex(cf.CovFitError, "lower grid edge of p0"):
            cf._grid_one(grid, [f"p{i}" for i in range(4)], ["linear"] * 4, np.zeros(10), np.eye(10), None, None, {}, {})

    def test_every_cell_against_scipy(self):
        for seed in self.SEEDS:
            axes, residuals, table = self.curved(seed)
            for scale in (None, 0.1 * table / 0.05):
                with self.subTest(seed=seed, nuisance=scale is not None):
                    want = self.lowest(residuals, scale)
                    self.assertLess(abs(self.estimate(axes, residuals, scale=scale) - want), 1e-3 * (1 + want))
                    # a fit just above the minimum: the bound must not rule out the cell that holds it
                    self.assertLess(self.estimate(axes, residuals, limit=want + 0.1, scale=scale), want + 0.1)

    def test_negative_control_the_centre_only(self):
        with mock.patch.object(cf, "_cell_starts", lambda k: [(0.5,) * k]):
            missed = [self.estimate(axes, r) - self.lowest(r) for axes, r, _ in map(self.curved, self.SEEDS)]
        self.assertGreater(min(missed), 1e-2)

    def test_a_grid_with_too_many_cells_is_announced(self):
        axes, residuals, _ = self.curved(self.SEEDS[0])
        for limit, told in ((10 ** 6, False), (27, True)):
            with self.subTest(limit=limit), mock.patch.object(cf, "CELL_SYSTEMS", limit):
                skipped = []
                self.estimate(axes, residuals, skipped=skipped)
                self.assertEqual(bool(skipped), told)
                self.assertEqual(skipped, [(7, 8)] if told else [])
        case = GridKinks().curved(GridKinks.SEEDS[0])
        for limit, told in ((10 ** 6, False), (0, True)):
            with self.subTest(output=limit), mock.patch.object(cf, "CELL_SYSTEMS", limit):
                self.assertEqual(any("too many cells" in w for w in GridKinks().fit(*case)["warnings"]), told)


class GridNodeErrors(unittest.TestCase):
    """GRID-FIT-NODE-ERROR: a best fit on a node between cells of unequal width. The tool took the width of one of the two cells for
    both sides. Data equal to a tabulated prediction put the best fit exactly on its node, with chi2 = 0."""
    AXES = ([0.0, 0.2, 0.5, 0.6, 0.8, 1.0], [0.0, 0.1, 0.4, 0.5, 0.95, 1.0])
    X = np.linspace(0, 1, 8)
    fit = GridKinks.fit

    def errors(self, axes, model, at, e=0.03):
        """Errors of a fit to the prediction at the nodes with the indices at."""
        values = np.array([model(*p) for p in itertools.product(*axes)]).reshape([len(a) for a in axes] + [len(self.X)])
        out = self.fit([np.array(a) for a in axes], values, values[tuple(at)].copy(), e)
        for p, a, i in zip(out["parameters"], axes, at):
            self.assertAlmostEqual(p["best_fit"], a[i], delta=1e-7)
        return [p["error_coordinate"] for p in out["parameters"]]

    def test_parabolas_against_sympy(self):
        # a prediction quadratic in p: the slope at the node, so the error, is known exactly
        import sympy
        p = sympy.Symbol("p")
        c = [(sympy.Rational(2 + i, 3), sympy.Rational(3 - i, 2), sympy.Rational(5 + i * i, 4)) for i in range(len(self.X))]
        terms = [a + b * p + d * p ** 2 for a, b, d in c]
        table = sympy.lambdify(p, terms)
        for axis in self.AXES:
            for i in range(1, len(axis) - 1):
                with self.subTest(axis=axis, node=axis[i]):
                    info = sum(sympy.diff(t, p).subs(p, sympy.Rational(str(axis[i]))) ** 2 for t in terms) / sympy.Rational(3, 100) ** 2
                    got, = self.errors([axis], lambda v: np.array(table(v)), [i])
                    self.assertAlmostEqual(got * math.sqrt(float(info)), 1.0, delta=1e-6)

    def test_two_parameters_against_scipy(self):
        # slopes of the interpolating polynomial through the node and its neighbours (scipy.interpolate), any smooth prediction
        def model(a, b):
            return 10 * np.exp(1.2 * a ** 2 * (1 + self.X) + 0.8 * b * self.X * (1 + a))
        for at in itertools.product((1, 2, 3), (1, 3, 4)):
            with self.subTest(node=at):
                jac = []
                for j in range(2):
                    near = [self.AXES[j][at[j] + s] for s in (-1, 0, 1)]
                    v = [model(*[x if k == j else self.AXES[k][at[k]] for k in range(2)]) for x in near]
                    jac.append(interpolate.KroghInterpolator(near, np.array(v)).derivative(near[1]))
                want = np.sqrt(np.diag(np.linalg.inv(np.array(jac) @ np.array(jac).T))) * 0.03
                for got, w in zip(self.errors(self.AXES, model, at), want):
                    self.assertAlmostEqual(got / w, 1.0, delta=1e-5)

    def test_the_mirrored_problem_has_the_same_errors(self):
        def model(a, b):
            return 10 * np.exp(1.2 * a ** 2 * (1 + self.X) + 0.8 * b * self.X * (1 + a))
        mirrored = [[1 - v for v in reversed(a)] for a in self.AXES]
        for at in itertools.product((1, 2, 3), (1, 3, 4)):
            with self.subTest(node=at):
                one = self.errors(self.AXES, model, at)
                two = self.errors(mirrored, lambda a, b: model(1 - a, 1 - b), [5 - i for i in at])
                for a, b in zip(one, two):
                    self.assertAlmostEqual(a / b, 1.0, delta=1e-6)

    def test_negative_control_one_width_for_both_sides(self):
        # the plain mean of the two slopes, which the old steps gave where the right cell is the narrower one
        slope = lambda p: 2.0 + 2.5 * p  # noqa: E731
        for lo, x, hi, off in ((0.2, 0.5, 0.6, 0.03), (0.4, 0.5, 0.95, 0.03), (0.0, 0.5, 1.0, 0.0)):
            left, right = slope((lo + x) / 2), slope((x + hi) / 2)       # chords of a parabola
            wide, narrow = x - lo, hi - x
            exact = (narrow * left + wide * right) / (narrow + wide)
            self.assertAlmostEqual(exact, slope(x), delta=1e-12)
            (self.assertGreater if off else self.assertLess)(abs((left + right) / 2 / slope(x) - 1), off or 1e-12)


class GridVerdict(unittest.TestCase):
    """GRID-FIT-EDM-GRADIENT: the convergence of a grid fit is judged where the search in the cells ended, not where the optimizer stopped."""
    lowest, interpolate, tables, curved, sample, fit = (GridKinks.lowest, staticmethod(GridKinks.interpolate), staticmethod(GridKinks.tables),
                                                        GridKinks.curved, staticmethod(GridKinks.sample), GridKinks.fit)

    @staticmethod
    def early(calls):
        """scipy's minimize, stopped after one iteration in its first calls (the first search and its restart)."""
        real, count = optimize.minimize, itertools.count()

        def minimize(*args, **kwargs):
            if next(count) < calls:
                kwargs["options"] = dict(kwargs.get("options") or {}, maxiter=1)
            return real(*args, **kwargs)
        return mock.patch.object(cf.optimize, "minimize", minimize)

    def test_the_minimum_found_in_the_cells_is_converged(self):
        for seed in GridKinks.SEEDS:
            with self.subTest(seed=seed):
                case = self.curved(seed)
                with self.early(2):
                    out = self.fit(*case)
                self.assertLess(abs(out["chi2"] - self.lowest(*case)), 1e-6)
                self.assertEqual((out["converged"], out["convergence"]["converged_by"]), (True, "edm"))

    def test_a_point_beside_the_minimum_is_not_converged(self):
        for seed in GridKinks.SEEDS:
            with self.subTest(seed=seed):
                with self.early(10 ** 9), mock.patch.object(cf, "_points_below", lambda *a: [], create=True):
                    out = self.fit(*self.curved(seed))
                if out["chi2"] - self.lowest(*self.curved(seed)) > 1e-3:
                    self.assertFalse(out["converged"])

    def test_the_distance_is_the_rise_of_a_parabola(self):
        # a prediction linear in the parameters: -2 ln L above its minimum is d F d exactly, in every cell and on every node
        design = np.array([[1.0, 0.3, -0.5], [0.2, 1.0, 0.4]]) / 0.01
        truth, nodes = np.array([0.31, 0.62]), [np.array(a) for a in GridNodeErrors.AXES]
        for p in ([0.31, 0.62], [0.32, 0.6], [0.5, 0.5], [0.2, 0.95]):
            with self.subTest(point=p):
                rise = float(np.sum(((np.array(p) - truth) @ design) ** 2))
                got = cf._cell_edm(lambda v: (v - truth) @ design, np.array(p), nodes)
                self.assertAlmostEqual(got, rise, delta=1e-6 * (1 + rise))
        # the minimum lies beyond the upper edge of the first axis: the best point on the edge is the end of the search
        beyond = np.array([1.3, 0.62])
        f = design @ design.T
        on_edge = np.array([1.0, 0.62 + 0.3 * f[0, 1] / f[1, 1]])
        self.assertLess(cf._cell_edm(lambda v: (v - beyond) @ design, on_edge, nodes), 1e-9)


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
        with mock.patch.object(dg, "axis_units", lambda lo, hi: np.ones(len(lo)), create=True), without_cells():
            points = self.scan(1e28, {"parameter": "delta", "values": list(self.DELTAS)})["points"]
        self.assertEqual(len({p["parameters"]["D0"] for p in points}), 1)   # the same D0 for every delta


class AxisFarFromZero(unittest.TestCase):
    """GRID-FIT-AXIS-UNIT and DEGENERACY-SCAN-AXIS-UNIT, second part: an axis that starts at many times its width (a Julian
    date near 2460000 over 30 days). The optimizer's point is then beside the axis by a rounding of the large number."""
    WIDTHS = (0.7, 3.0, 30.0, 90.0, 1e-3, 7e27)

    @staticmethod
    def solution(rows, r, held=None):
        """Generalized least squares in exact fractions: minimum over (a, b) in units of the axes, b held if given."""
        f = [[sum(p[i] * p[j] for p in rows) for j in range(2)] for i in range(2)]
        g = [sum(p[i] * v for p, v in zip(rows, r)) for i in range(2)]
        if held is None:
            det = f[0][0] * f[1][1] - f[0][1] ** 2
            a, b = (f[1][1] * g[0] - f[0][1] * g[1]) / det, (f[0][0] * g[1] - f[0][1] * g[0]) / det
        else:
            a, b = (g[0] - f[0][1] * held) / f[0][0], held
        return a, b, sum((v - p[0] * a - p[1] * b) ** 2 for p, v in zip(rows, r))

    def test_fit_and_scan_against_exact_fractions(self):
        x = np.log(R / 10.0) / 3.0
        for case, width in enumerate(self.WIDTHS):
            for start in (0.0, 1.0, 137.0, 27333.33, 82000.0, 1234567.0):
                truth = (0.41, 0.57)
                v = 2.0 + 0.8 * truth[0] + truth[1] * x
                error = 0.01 * v
                y = v + error * NOISE
                axes = np.linspace(0, 1, 5), np.linspace(0, 1, 4)
                nodes = [prediction({"P": float((start + a) * width), "Q": float(b)}, 2.0 + 0.8 * a + b * x)
                         for a in axes[0] for b in axes[1]]
                values = [0.45, 0.6, 0.7]
                doc = {"model": "tabulated-grid", "measurement": measurement(y, components(v, 0.01, 1e-9)), "predictions": nodes,
                       "grid": {"parameters": [{"name": "P", "scale": "linear"}, {"name": "Q", "scale": "linear"}]},
                       "degeneracy_scan": {"parameter": "Q", "values": values}}
                q = lambda z: Fraction(float(z))  # noqa: E731
                rows = [(q(0.8) / q(e), q(z) / q(e)) for z, e in zip(x, error)]
                r = [(q(m) - 2) / q(e) for m, e in zip(y, error)]
                a, b, low = self.solution(rows, r)
                with self.subTest(width=width, start=start):
                    try:
                        fit = cf.grid_fit(doc)["fits"][0]
                    except ValueError as exc:
                        self.fail(f"refused: {exc}")
                    p = {z["name"]: z["best_fit"] for z in fit["parameters"]}
                    self.assertAlmostEqual(p["P"] / width - start, float(a), delta=1e-4 + 1e-9 * start)
                    self.assertAlmostEqual(p["Q"], float(b), delta=1e-4)
                    self.assertEqual(fit["dof"], 5)
                    for held, point in zip(values, fit["profile_scans"][0]["points"]):
                        rise = self.solution(rows, r, q(held))[2] - low
                        self.assertAlmostEqual(point["delta_m2ll"], float(rise), delta=1e-3 * (1 + float(rise)))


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

    def test_interval_against_exact_roots(self):
        # the profile of x is (x - best)^2 / sigma^2 for every correlation: the roots of Delta = 1 in exact fractions
        import sympy
        x = sympy.symbols("x")
        for values in ([-0.5, 0.0, 0.2, 0.4, 0.9], [0.25, 0.36]):
            for rho in (-0.8, 0.3):
                for best, sigma in ((0.31, 0.02), (0.3, 0.035)):
                    with self.subTest(values=values, rho=rho, best=best):
                        roots = sorted(sympy.solve(((x - sympy.Rational(str(best))) / sympy.Rational(str(sigma))) ** 2 - 1, x))
                        iv = self.quadratic(values, rho, (best, -0.2), (sigma, 0.05))[1][0]["flat_interval"]
                        self.assertAlmostEqual(iv["min"], float(roots[0]), delta=1e-5)
                        self.assertAlmostEqual(iv["max"], float(roots[1]), delta=1e-5)

    def test_the_interval_is_the_same_in_every_unit(self):
        for u in (1e-12, 1e-3, 1e28):
            values = [-0.5, 0.0, 0.2, 0.4, 0.9]
            m2ll = (lambda p, u=u: ((p[0] / u - 0.31) / 0.02) ** 2 + ((p[1] + 0.2) / 0.05) ** 2)
            spec = dg.parse_scan({"parameter": "x", "values": [v * u for v in values]}, ["x", "y"])
            iv = dg.profile_scan(m2ll, np.array([0.31 * u, -0.2]), [(-u, u), (-1.0, 1.0)], ["x", "y"], ["linear"] * 2, spec, 0.0)[1][0]
            self.assertAlmostEqual(iv["flat_interval"]["min"] / u, 0.29, delta=1e-5)
            self.assertAlmostEqual(iv["flat_interval"]["max"] / u, 0.33, delta=1e-5)

    def test_negative_control_the_points_below_the_threshold_give_no_interval(self):
        delta = [((v - 0.31) / 0.02) ** 2 for v in (-0.5, 0.0, 0.2, 0.4, 0.9)]
        self.assertGreater(min(delta), 1.0)      # the interval made of these points is empty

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

    def test_yields_of_large_samples_against_scipy(self):
        # SWEIGHTED-YIELD-STOP: signal yield of a fit with n_s + n_b = n, by scipy.optimize
        for seed in range(6):
            m, _ = lifetimes(300000, seed)
            F = np.column_stack([sw.f_sig(m, 0.5, 0.05), np.ones(len(m))])
            share = optimize.brentq(lambda p: float(np.sum((F[:, 0] - 1) / (1 + p * (F[:, 0] - 1)))), 0.3, 0.5, xtol=1e-14)
            with self.subTest(seed=seed):
                try:
                    signal = sw.fit_yields(F)[0]
                except sw.SWeightError as exc:
                    self.fail(str(exc))
                self.assertAlmostEqual(signal / len(m), share, delta=1e-9)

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


class SweightedYields(unittest.TestCase):
    """SWEIGHTED-YIELDS-UNDAMPED-NEWTON: the extended fit of the two yields, small, narrow or absent signals."""

    @staticmethod
    def sample(seed):
        """(events x 2 densities, n): a Gaussian signal on a flat background, positions, widths and sizes at random."""
        r = np.random.default_rng([41, seed])
        n, mean, width = int(10 ** r.uniform(1.8, 4)), r.uniform(0.1, 0.9), 10 ** r.uniform(-2.5, -0.5)
        s = r.normal(mean, width, 4 * n + 10)
        s = s[(s >= 0) & (s <= 1)][:r.binomial(n, r.choice([0.0, 0.01, 0.1, 0.4, 0.8]))]
        m = np.concatenate([s, r.uniform(0, 1, n - len(s))])
        return np.column_stack([sw.f_sig(m, mean, width), np.ones(n)]), n

    def yields(self, F):
        try:
            return sw.fit_yields(F)
        except (sw.SWeightError, np.linalg.LinAlgError) as exc:
            self.fail(str(exc))

    def test_yields_against_scipy(self):
        # n_s + n_b = n at the maximum; the signal share is the root of d ln L where the density is positive (brentq)
        for seed in range(60):
            F, n = self.sample(seed)
            f = F[:, 0] - 1
            low, high = -1 / f.max(), -1 / f.min()
            gap = 1e-12 * (high - low)
            share = optimize.brentq(lambda z: float(np.sum(f / (1 + z * f))), low + gap, high - gap, xtol=1e-14)
            with self.subTest(seed=seed):
                y = self.yields(F)
                self.assertAlmostEqual(y[0] / n, share, delta=1e-7)
                self.assertAlmostEqual(y.sum() / n, 1.0, delta=1e-9)

    def test_two_kinds_of_events_against_sympy(self):
        # a events with density ratio p, b events with ratio q: the likelihood equations solved by SymPy
        import sympy
        s, b = sympy.symbols("s b", real=True)
        for a, c, p, q in ((5, 95, 60, sympy.Rational(1, 10)), (1, 400, 100, sympy.Rational(1, 2)),
                           (30, 70, 20, sympy.Rational(1, 100)), (50, 50, 3, sympy.Rational(1, 3))):
            d, e = p * s + b, q * s + b
            sol = [v for v in sympy.solve([a * p / d + c * q / e - 1, a / d + c / e - 1], [s, b], dict=True)
                   if d.subs(v) > 0 and e.subs(v) > 0]
            self.assertEqual(len(sol), 1)
            F = np.array([[float(p), 1.0]] * a + [[float(q), 1.0]] * c)
            with self.subTest(events=(a, c)):
                y = self.yields(F)
                self.assertAlmostEqual(y[0], float(sol[0][s]), delta=1e-6)
                self.assertAlmostEqual(y[1], float(sol[0][b]), delta=1e-6)

    def test_density_is_positive_and_components_can_be_swapped(self):
        for seed in range(60, 120):
            F, n = self.sample(seed)
            with self.subTest(seed=seed):
                y = self.yields(F)
                self.assertGreater(float((F @ y).min()), 0.0)
                np.testing.assert_allclose(self.yields(F[:, ::-1])[::-1] / n, y / n, atol=1e-9)

    def test_negative_control_full_newton_steps_leave_the_domain(self):
        left = 0
        for seed in range(60):
            F, n = self.sample(seed)
            y = np.array([n / 3, 2 * n / 3])
            for _ in range(100):
                d = F @ y
                if d.min() <= 0:
                    left += 1
                    break
                y = y + np.linalg.solve((F.T / d ** 2) @ F, (F / d[:, None]).sum(axis=0) - 1.0)
        self.assertGreater(left, 5)


SIGNALS = ((10.0, 20.0, 10.0, 2.0), (2.0, 10.0, 20.0, 10.0))
BACKGROUND = (100.0, 80.0, 60.0, 40.0)


def parameter(name, init, role="poi", lower=None):
    return {"name": name, "init": init, "role": role, **({} if lower is None else {"lower": lower})}


def spec(family, ref, parameters, **extra):
    return {"schema": "model-spec/1", "mode": "spec", "parameters": parameters,
            "nll": {"family": family, "implementation": {"kind": "builtin", "ref": ref}, "constants": "theta-free-dropped"},
            "generator": {"provides": True}, "properties": {}, **extra}


def counting_card(unit, observed, signals=SIGNALS):
    """Background with a free normalization and signals whose strengths are in units of 1 / unit events."""
    samples = [{"name": "b", "channel": "SR", "process": "background", "yields": list(BACKGROUND),
                "modifiers": [{"type": "free-normalization", "parameter": "k"}]}]
    samples += [{"name": f"s{i}", "channel": "SR", "process": "signal", "yields": [v / unit for v in y],
                 "modifiers": [{"type": "poi", "parameter": f"mu{i}"}]} for i, y in enumerate(signals)]
    pars = [parameter("k", 1.0, "nuisance", 0.0)] + [parameter(f"mu{i}", 0.5 * unit, lower=0.0) for i in range(len(signals))]
    return spec("binned-poisson", "binned-poisson", pars, samples=samples,
                channels=[{"name": "SR", "role": "signal-region", "observed": list(observed)}])


class ModelComparisonUnits(unittest.TestCase):
    """MODEL-COMPARISON-PARAMETER-UNIT: slopes, strengths and cross-sections far from 1, with a bound at 0."""
    UNITS = (1.0, 1e-2, 1e-6, 1e-8, 1e-10, 1e-45, 1e2, 1e6)
    COUNTS = (130.0, 145.0, 98.0, 47.0)

    @staticmethod
    def line(unit):
        x = np.arange(1.0, 9.0)
        z = np.random.default_rng(2).standard_normal(8)
        y = 1 + 0.0062 * (x - 4.5) + 0.02 * z
        doc = {"model": spec("gaussian-chi2", "gaussian-chi2/line", [parameter("a", 0.95 * unit, "nuisance"),
                                                                     parameter("b", 0.001 * unit, lower=0.0)]),
               "data": {"x": x.tolist(), "y": (y * unit).tolist(), "cov": np.diag(np.full(8, (0.02 * unit) ** 2)).ravel().tolist()},
               "null": {"fixed": {"b": 0.0}}}
        return doc, x, y

    def test_slope_with_a_bound_against_scipy(self):
        from scipy import stats
        _, x, y = self.line(1.0)
        full = optimize.lsq_linear(np.column_stack([np.ones(8), x]) / 0.02, y / 0.02, bounds=([-np.inf, 0], np.inf))
        q = float(np.sum((y - y.mean()) ** 2)) / 0.02 ** 2 - 2 * full.cost
        for u in self.UNITS:
            with self.subTest(unit=u):
                code, out = run(mc, ["lrt", "--input", "@i"], i=self.line(u)[0])
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertAlmostEqual(out["q_observed"], q, delta=1e-5)
                self.assertAlmostEqual(out["p_value_asymptotic"] / (0.5 * stats.chi2.sf(q, 1)), 1.0, delta=1e-5)

    def test_information_criteria_against_scipy(self):
        from scipy import stats
        n = np.array(self.COUNTS)

        def nll(p):
            nu = p[0] * np.array(BACKGROUND) + p[1] * np.array(SIGNALS[0])
            return -float(np.sum(stats.poisson.logpmf(n, nu)))
        opts = {"xatol": 1e-10, "fatol": 1e-12, "maxiter": 4000}
        gain = 2 * (optimize.minimize_scalar(lambda k: nll([k, 0.0]), bounds=(0.5, 3), method="bounded").fun
                    - optimize.minimize(nll, [1.0, 0.5], method="Nelder-Mead", options=opts).fun)
        self.assertGreater(gain, 10.0)          # the signal is preferred: AIC lower by gain - 2
        for u in self.UNITS:
            with self.subTest(unit=u):
                doc = {"models": {"b": {"model": counting_card(u, n, ())}, "sb": {"model": counting_card(u, n, SIGNALS[:1])}},
                       "n_obs": 4}
                code, out = run(mc, ["information-criteria", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertAlmostEqual(out["models"]["b"]["aic"] - out["models"]["sb"]["aic"], gain - 2, delta=1e-5)

    def test_weights_of_two_bounded_strengths_against_an_exact_information(self):
        # observed information of the Poisson model at the null fit in exact fractions (SymPy), the weight of the
        # orthant from SciPy's bivariate normal distribution
        import sympy
        from scipy import stats
        n = [112, 102, 70, 41]
        k, m0, m1 = sympy.symbols("k m0 m1")
        nll = 0
        for i in range(4):
            nu = k * int(BACKGROUND[i]) + m0 * int(SIGNALS[0][i]) + m1 * int(SIGNALS[1][i])
            nll += nu - n[i] * sympy.log(nu)
        at = {k: sympy.Rational(sum(n), int(sum(BACKGROUND))), m0: 0, m1: 0}
        v = sympy.hessian(nll, (k, m0, m1)).subs(at).inv()[1:, 1:]
        rho = float(v[0, 1] / sympy.sqrt(v[0, 0] * v[1, 1]))
        both = float(stats.multivariate_normal([0, 0], [[1, rho], [rho, 1]]).cdf([0, 0]))
        for u in self.UNITS + (30.0, 1e4):
            with self.subTest(unit=u):
                doc = {"model": counting_card(u, n), "null": {"fixed": {"mu0": 0.0, "mu1": 0.0}}}
                code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"]), (0, "ok"))
                for got, want in zip(out["reference"]["weights"], (0.5 - both, 0.5, both)):
                    self.assertAlmostEqual(got, want, delta=5e-4 if u in (1.0, 1e-2) else 2e-5)

    def test_a_fit_on_the_bound_stays_on_it(self):
        # fewer events than background in the signal bins: the strength is 0 in every unit
        for u in self.UNITS:
            with self.subTest(unit=u):
                doc = {"model": counting_card(u, [100.0, 55.0, 60.0, 45.0], SIGNALS[:1]), "null": {"fixed": {"mu0": 0.0}}}
                code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertEqual(out["fits"]["alternative"]["on_bound"], ["mu0"])
                self.assertAlmostEqual(out["q_observed"], 0.0, delta=1e-8)

    def test_the_size_of_a_parameter_is_its_error_or_its_box(self):
        ms = mc._plugin_import("model_spec")
        model = ms.from_callable(lambda th: 0.5 * ((th[0] - 3) / 2e-7) ** 2 + 0.5 * (th[1] / 50.0) ** 2, [
            parameter("a", 3.0), dict(parameter("b", 0.5, lower=0.0), upper=1.0)])
        model.start = [3.0, 0.5]
        a, b = mc.parameter_units(model)
        self.assertTrue(2e-7 / 4 < a < 4 * 2e-7, a)
        self.assertEqual(b, 1.0)             # an error of 50 does not fit into the box

    def test_negative_control_without_units_the_slope_is_set_to_its_bound(self):
        with mock.patch.object(mc, "_sizes", lambda f, x, parameters, guesses=None: [1.0] * len(x), create=True), \
                mock.patch.object(mc, "parameter_units", lambda model: [1.0] * len(model.parameters), create=True):
            code, out = run(mc, ["lrt", "--input", "@i"], i=self.line(1e-6)[0])
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertGreater(out["p_value_asymptotic"], 0.49)


class NarrowMinimum(unittest.TestCase):
    """MODEL-COMPARISON-NARROW-MINIMUM: a power law through precise points, started a factor 20 below them: the errors
    at the start are ordinary, those at the minimum are 10 to 1000 times smaller."""
    X = np.geomspace(2.0, 200.0, 12)
    TRUTH = (3.0, 2.7, 2.4)

    def flux(self, p):
        u = np.log(self.X / 20.0)
        return np.exp(p[0] - np.where(u < 0, p[1], p[2]) * u)

    def case(self, rel, fixed):
        """(document, y, error): fixed maps g1, g2 to null values that are their lower bounds."""
        error = rel * self.flux(self.TRUTH)
        y = self.flux(self.TRUTH) + error * np.random.default_rng(8).standard_normal(12)
        rows = [parameter("la", 0.0, "nuisance")]
        rows += [parameter(n, max(2.5, fixed.get(n, 0.0)), "poi" if n in fixed else "nuisance", fixed.get(n)) for n in ("g1", "g2")]
        doc = {"model": spec("gaussian-chi2", "gaussian-chi2/broken-power-law", rows + [parameter("lx", math.log(20.0), "fixed")]),
               "data": {"x": self.X.tolist(), "y": y.tolist(), "cov": np.diag(error ** 2).ravel().tolist()},
               "null": {"fixed": fixed}}
        return doc, y, error

    def least_squares(self, y, error, held):
        """-ln L and parameters of SciPy's fit in units of the errors around the truth; held: index -> value."""
        free = [i for i in range(3) if i not in held]
        unit = error[0] / y[0]

        def full(z):
            p = np.array(self.TRUTH)
            p[free] += unit * z
            for i, v in held.items():
                p[i] = v
            return p
        r = optimize.least_squares(lambda z: (y - self.flux(full(z))) / error, np.zeros(len(free)), xtol=1e-15, ftol=1e-15, gtol=1e-15)
        return r.cost, full(r.x)

    def test_against_scipy(self):
        from scipy import stats
        for rel in (1e-2, 1e-4, 3e-5, 1e-5):
            with self.subTest(relative_error=rel):
                doc, y, error = self.case(rel, {"g2": 2.4 - 0.8 * rel})
                (null, _), (best, at) = self.least_squares(y, error, {2: 2.4 - 0.8 * rel}), self.least_squares(y, error, {})
                self.assertGreater(at[2], 2.4 - 0.8 * rel)      # the bound is not active
                code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertAlmostEqual(out["q_observed"], 2 * (null - best), delta=1e-5)
                self.assertAlmostEqual(out["p_value"] / (0.5 * stats.chi2.sf(2 * (null - best), 1)), 1.0, delta=1e-4)

    def test_weights_against_the_exact_information(self):
        # second derivatives of chi^2 / 2 of the power law with SymPy; the orthant weight from SciPy
        import sympy
        from scipy import stats
        for rel in (1e-2, 1e-4, 1e-5):
            with self.subTest(relative_error=rel):
                fixed = {"g1": 2.7 - 0.5 * rel, "g2": 2.4 - 0.5 * rel}
                doc, y, error = self.case(rel, fixed)
                la, g1, g2 = sympy.symbols("la g1 g2")
                half = 0
                for x, v, e in zip(self.X, y, error):
                    u = sympy.Float(math.log(x / 20.0), 40)
                    half += (sympy.Float(v, 40) - sympy.exp(la - (g1 if u < 0 else g2) * u)) ** 2 / (2 * sympy.Float(e, 40) ** 2)
                at = dict(zip((la, g1, g2), self.least_squares(y, error, {1: fixed["g1"], 2: fixed["g2"]})[1]))
                v = np.array(sympy.hessian(half, (la, g1, g2)).subs(at).evalf(30).inv().tolist(), dtype=float)[1:, 1:]
                rho = v[0, 1] / math.sqrt(v[0, 0] * v[1, 1])
                both = float(stats.multivariate_normal([0, 0], [[1, rho], [rho, 1]]).cdf([0, 0]))
                code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"]), (0, "ok"))
                for got, want in zip(out["reference"]["weights"], (0.5 - both, 0.5, both)):
                    self.assertAlmostEqual(got, want, delta=5e-5)


class ZeroStatistic(unittest.TestCase):
    """MODEL-COMPARISON-P-AT-ZERO: the asymptotic p at q = 0 does not depend on a rounding of q."""

    def counts(self, down):
        """Two signal strengths >= 0 whose best fit is the null when every signal bin is low."""
        return counting_card(1.0, [100.0, 80.0 - down, 60.0 - down, 45.0 - down], SIGNALS[:1])

    def test_a_strength_on_its_bound_gives_one_half(self):
        for down in (1.0, 3.0, 7.0, 12.0, 20.0, 25.0):
            for start in (1.0, 1.3, 0.8):
                with self.subTest(down=down, start=start):
                    card = self.counts(down)
                    card["parameters"][0]["init"] = start
                    code, out = run(mc, ["lrt", "--input", "@i"], i={"model": card, "null": {"fixed": {"mu0": 0.0}}})
                    self.assertEqual((code, out["fits"]["alternative"]["on_bound"]), (0, ["mu0"]))
                    self.assertEqual((out["q_observed"], out["p_value"]), (0.0, 0.5))
                    self.assertIn("w_0", out["p_value_rule"])

    def test_the_limit_of_the_exact_distribution(self):
        # P(T > 0): of the mixture w_0 delta(0) + sum w_j chi2_j the point mass is left out; without one it is 1
        for weights, offset, want in (([1.0], 1, 1.0), ([1.0], 3, 1.0), ([0.5, 0.5], 0, 0.5), ([0.2, 0.5, 0.3], 0, 0.8),
                                      ([0.5, 0.5], 1, 1.0)):
            with self.subTest(weights=weights, offset=offset):
                self.assertAlmostEqual(mc.asymptotic_p(0.0, weights, offset)[0], want, places=12)
                self.assertAlmostEqual(mc.asymptotic_p(1e-18, weights, offset)[0], want, delta=1e-8)

    def test_a_two_sided_test_gives_one(self):
        x = np.arange(1.0, 9.0)
        doc = {"model": spec("gaussian-chi2", "gaussian-chi2/line", [parameter("a", 1.0, "nuisance"), parameter("b", 0.1)]),
               "data": {"x": x.tolist(), "y": [1.0] * 8, "cov": (np.eye(8) * 4e-4).ravel().tolist()}, "null": {"fixed": {"b": 0.0}}}
        code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["p_value"], 1.0, delta=1e-6)


class DegreesOfFreedom(unittest.TestCase):
    """COVARIANCE-FIT-DOF-ABSOLUTE-STEP: the count of fitted parameters does not depend on their unit."""

    def test_a_mass_in_every_unit(self):
        # four masses with equal errors: chi2 = sum (y - mean)^2 / sigma^2 in exact fractions, n - 1 degrees of freedom
        from scipy import stats
        gev = [Fraction(91187, 1000), Fraction(91189, 1000), Fraction(91186, 1000), Fraction(91190, 1000)]
        mean = sum(gev) / 4
        chi2 = sum((v - mean) ** 2 for v in gev) / Fraction(2, 1000) ** 2
        self.assertEqual(chi2, Fraction(5, 2))
        for u in (1, 10 ** 3, 10 ** 6, 10 ** 9, 10 ** 12):
            with self.subTest(unit=u):
                doc = {"y": [float(v * u) for v in gev], "cov": np.diag([float(Fraction(2 * u, 1000) ** 2)] * 4).tolist(),
                       "model": "constant"}
                code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                self.assertEqual((code, out["dof"]), (0, 3))
                self.assertAlmostEqual(out["p_value"], float(stats.chi2.sf(float(chi2), 3)), delta=1e-6)

    def test_a_broken_power_law_of_every_size(self):
        # four parameters: rank of the symbolic Jacobian (SymPy) at a rational point, in every unit of the flux
        import sympy
        a, g1, g2, b, v, k = sympy.symbols("a g1 g2 b v k")
        s = sympy.Rational(1, 5)
        flux = k * sympy.exp(a - g1 * (sympy.log(v) - b) - (g2 - g1) * s * sympy.log(1 + sympy.exp((sympy.log(v) - b) / s)))
        x = [1, 2, 3, 5, 8, 12, 20, 40]
        at = {a: 0, g1: sympy.Rational(27, 10), g2: 2, b: sympy.Rational(9, 5), k: 1}
        jac = sympy.Matrix([[sympy.diff(flux, q).subs(at).subs(v, w).evalf(60) for q in (a, g1, g2, b)] for w in x])
        jac = jac * sympy.diag(*[1 / jac[:, i].norm() for i in range(4)])
        rank = sum(1 for e in np.linalg.svd(np.array(jac.tolist(), float), compute_uv=False) if e > 1e-8)
        self.assertEqual(rank, 4)
        y = np.array([float(flux.subs(at).subs(v, w)) for w in x])
        for u in (1.0, 1e-4, 1e-8, 1e-10, 1e-12, 1e6):
            with self.subTest(unit=u):
                doc = {"y": (y * u).tolist(), "cov": np.diag((0.01 * y * u) ** 2).tolist(), "x": x,
                       "model": "smoothly-broken-power-law", "model_options": {"smoothness": 0.2},
                       "start": [math.log(u), 2.7, 2.0, 1.8]}
                code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                self.assertEqual((code, out["dof"]), (0, len(x) - rank))

    def test_a_parameter_without_effect_is_not_counted(self):
        # three points, two parameters, the second has no effect: one parameter counted, at every size of the errors
        for u in (1.0, 1e-9, 1e9):
            with self.subTest(unit=u):
                n = cf._parameters_seen(lambda p: np.full(3, p[0]), np.array([5.0 * u, 1.0]), np.eye(3) * u * u,
                                        np.array([6.0 / u ** 2, 1e-3]))
                self.assertEqual(n, 1)

    def test_negative_control_the_fixed_step_sees_no_mass_in_ev(self):
        def fixed(pred, theta, cov, curvature, errors=None):
            jac = np.array([(pred(theta + e) - pred(theta - e)) / 2e-6 for e in np.eye(len(theta)) * 1e-6]).T
            return int(np.linalg.matrix_rank(jac, tol=1e-9 * max(1.0, float(np.abs(jac).max()))))
        doc = {"y": [91.187e9, 91.189e9, 91.186e9, 91.190e9], "cov": np.diag([4e12] * 4).tolist(), "model": "constant"}
        with mock.patch.object(cf, "_parameters_seen", fixed, create=True):
            code, out = run(cf, ["fit", "--input", "@i"], i=doc)
        self.assertEqual((code, out["dof"]), (0, 4))


class CovarianceFitUnits(unittest.TestCase):
    """COVARIANCE-FIT-PARAMETER-UNIT: fluxes of any size in the plain and the datasets form, with and without a bound."""
    UNITS = (1.0, 1e-2, 1e-4, 1e-6, 1e-8, 1e-10, 1e-45, 1e4, 1e8)

    @staticmethod
    def line():
        """A line through six points with 1% errors: least squares in exact fractions."""
        x = [Fraction(v) for v in (1, 2, 4, 5, 7, 11)]
        y = [Fraction(v, 1000) for v in (1203, 1389, 1822, 1996, 2415, 3180)]
        w = [1 / (v / 100) ** 2 for v in y]
        s0, s1, s2 = (sum(a * b ** k for a, b in zip(w, x)) for k in range(3))
        t0, t1 = sum(a * c for a, c in zip(w, y)), sum(a * b * c for a, b, c in zip(w, x, y))
        det = s0 * s2 - s1 ** 2
        theta = ((s2 * t0 - s1 * t1) / det, (s0 * t1 - s1 * t0) / det)
        chi2 = sum(a * (c - theta[0] - theta[1] * b) ** 2 for a, b, c in zip(w, x, y))
        errors = (math.sqrt(s2 / det), math.sqrt(s0 / det))
        return x, y, [float(v) for v in theta], errors, float(chi2)

    def test_a_line_against_exact_least_squares(self):
        x, y, theta, errors, chi2 = self.line()
        for u in self.UNITS:
            observed = {"y": [float(v) * u for v in y], "cov": np.diag([(float(v) * u / 100) ** 2 for v in y]).tolist(),
                    "x": [float(v) for v in x]}
            for form in ("plain", "datasets"):
                with self.subTest(unit=u, form=form):
                    doc = dict(observed, model="line") if form == "plain" else {"model": "line", "datasets": [dict(observed, name="a")]}
                    code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                    self.assertEqual((code, out["dof"]), (0, 4))
                    self.assertAlmostEqual(out["chi2"], chi2, delta=1e-5)
                    for got, err, want, sigma in zip(out["theta"], out["theta_errors"], theta, errors):
                        self.assertAlmostEqual(got / u, want, delta=2e-3 * sigma)
                        self.assertAlmostEqual(err / u / sigma, 1.0, delta=2e-3)

    def test_a_power_law_against_scipy(self):
        x = np.array([1.0, 2.0, 3.0, 5.0, 8.0, 12.0, 20.0, 40.0])
        y = (x / 10) ** -2.7 * (1 + 0.01 * np.random.default_rng(3).standard_normal(8))
        want, cov = optimize.curve_fit(lambda v, a, g: a * (v / 10) ** -g, x, y, [1, 2.7], sigma=0.01 * y, absolute_sigma=True,
                                       xtol=1e-14, ftol=1e-14)
        sigma = np.sqrt(np.diag(cov))
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "law.py")
            path.write_text("def f(t, x):\n    return t[0] * (x / 10.0) ** (-t[1])\n")
            for u in self.UNITS:
                with self.subTest(unit=u):
                    doc = {"model": "plugin", "model_options": {"plugin": {"path": str(path), "function": "f", "n_params": 2}},
                           "start": [1.1 * u, 2.5], "bounds": [[0, None], None],
                           "datasets": [{"name": "a", "y": (y * u).tolist(), "x": x.tolist(),
                                         "cov": np.diag((0.01 * y * u) ** 2).tolist()}]}
                    code, out = run(cf, ["fit", "--allow-plugin", "--input", "@i"], i=doc)
                    self.assertEqual((code, out.get("at_bound")), (0, []))
                    for k in range(2):
                        scale = (u, 1.0)[k]
                        self.assertAlmostEqual(out["theta"][k] / scale, want[k], delta=2e-3 * sigma[k])
                        self.assertAlmostEqual(out["theta_errors"][k] / scale / sigma[k], 1.0, delta=0.01)

    @staticmethod
    def bounded(y, u):
        return {"model": "constant", "start": [1.5 * u], "bounds": [[0, None]],
                "datasets": [{"name": "a", "y": [v * u for v in y], "cov": np.diag([u * u] * 4).tolist(), "x": [1, 2, 3, 4]}]}

    def test_a_flux_with_a_bound_at_zero(self):
        # mean of four values with error 1: 77/40 +- 1/2, 3.9 sigma above the bound
        for u in self.UNITS:
            with self.subTest(unit=u):
                code, out = run(cf, ["fit", "--input", "@i"], i=self.bounded([2.0, 2.5, 1.0, 2.2], u))
                self.assertEqual((code, out["at_bound"]), (0, []))
                self.assertAlmostEqual(out["theta"][0] / u, 77 / 40, delta=1e-3)
                self.assertAlmostEqual(out["theta_errors"][0] / u, 0.5, delta=1e-3)

    def test_a_flux_on_its_bound(self):
        # a negative mean: the best allowed value is 0, chi2 = 2^2 + 1 + 0.5^2 + 0.3^2
        for u in self.UNITS:
            with self.subTest(unit=u):
                code, out = run(cf, ["fit", "--input", "@i"], i=self.bounded([-2.0, 1.0, -0.5, -0.3], u))
                self.assertEqual((code, out["theta"], out["at_bound"]), (0, [0.0], [0]))
                self.assertAlmostEqual(out["chi2"], 5.34, delta=1e-9)

    def test_a_flat_direction_is_still_refused(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "flat.py")
            path.write_text("import numpy as np\n\ndef f(t, x):\n    return np.full(len(x), t[0] + t[1])\n")
            for u in (1.0, 1e-8, 1e6):
                with self.subTest(unit=u):
                    doc = {"model": "plugin", "model_options": {"plugin": {"path": str(path), "function": "f", "n_params": 2}},
                           "start": [u, u], "y": [2 * u, 3 * u, 2.5 * u], "cov": np.diag([0.01 * u * u] * 3).tolist()}
                    code, out = run(cf, ["fit", "--allow-plugin", "--input", "@i"], i=doc)
                    self.assertNotEqual(code, 0, out)

    def test_negative_control_without_units_the_flux_is_put_on_its_bound(self):
        with mock.patch.object(cf, "_parameter_units", lambda fun, x, bounds=None: np.ones(len(x)), create=True):
            code, out = run(cf, ["fit", "--input", "@i"], i=self.bounded([2.0, 2.5, 1.0, 2.2], 1e-8))
        self.assertEqual((code, out["theta"], out["at_bound"]), (0, [0.0], [0]))


class StartOnAHill(unittest.TestCase):
    """COVARIANCE-FIT-PARAMETER-UNIT: a start where chi2 curves downwards. The size of the parameter there is the distance
    over which chi2 changes, not the distance to a valley far away: sin(a x) on x = 0.5, 1, ..., 10 repeats every 4 pi in
    a, so a search with steps of 1e7 ends at a value with no meaning that fits as well as the true one, 1.3."""
    STARTS = (0.3, 0.9, 1.8, 2.4, 2.9, 3.5, 3.6, 4.2, 4.3, 4.9)

    def ends(self, change=0):
        x = 0.5 * np.arange(1, 21)
        noise = np.random.default_rng(2).normal(size=20)
        y = (np.sin(1.3 * x) + 0.1 * noise) * (1 + change * np.finfo(float).eps * np.sign(noise))
        out = []
        with tempfile.TemporaryDirectory() as d:
            Path(d, "wave.py").write_text("import numpy as np\n\ndef f(t, x):\n    return np.sin(t[0] * np.asarray(x))\n")
            for start in self.STARTS:
                doc = {"model": "plugin", "model_options": {"plugin": {"path": "wave.py", "function": "f", "n_params": 1}},
                       "start": [start], "x": x.tolist(), "y": y.tolist(), "cov": np.diag([0.01] * 20).tolist()}
                out.append(cf.fit_datasets(doc, allow_plugin=True, base_dir=Path(d))["theta"][0])
        return np.array(out)

    def test_the_fit_stays_where_the_parameter_is_unique(self):
        ends = self.ends()          # sin(a x) and -sin((4 pi - a) x) are the same on these x: unique from 0 to 2 pi
        self.assertTrue(np.all((ends > 0) & (ends < 2 * np.pi)), ends)
        for change in (1, 3):       # the last digit of the data does not choose the minimum
            np.testing.assert_allclose(self.ends(change), ends, atol=1e-5)

    def test_negative_control_with_the_distance_to_an_upward_curve(self):
        search = cf._conditional_error
        with mock.patch.object(cf, "_conditional_error", lambda *a, concave=False: search(*a)), \
                mock.patch.object(cf, "_verdict", lambda fun, x: (np.eye(1), 0.0, np.eye(1))):
            self.assertGreater(np.abs(self.ends() - self.STARTS).max(), 20.0)


class BoxNarrowerThanError(unittest.TestCase):
    """COVARIANCE-FIT-PARAMETER-UNIT, second part: a box that is narrower than the error of the parameter in it. The minimum of a weighted mean in a box is the mean, or the end nearest to it."""
    VALUES, ERROR = (1.1, 0.7, 1.3, 0.98), 3.0
    BOXES = ((0.0, 1.9), (0.0, 4.0), (0.9, 1.1), (1.05, 1.5), (0.1, 0.8))
    UNITS = (1.0, 1e-8, 1e-3, 1e-45, 1e6)

    def expected(self, lo, hi):
        mean = sum(Fraction(str(v)) for v in self.VALUES) / 4
        at = float(min(max(mean, Fraction(str(lo))), Fraction(str(hi))))
        return at, sum((v - at) ** 2 for v in self.VALUES) / self.ERROR ** 2

    def test_covariance_fit(self):
        for lo, hi in self.BOXES:
            want, chi2 = self.expected(lo, hi)
            for u in self.UNITS:
                for part in (0.05, 0.3, 0.75, 0.95):
                    with self.subTest(box=(lo, hi), unit=u, start=part):
                        doc = {"model": "constant", "start": [(lo + part * (hi - lo)) * u], "bounds": [[lo * u, hi * u]],
                               "datasets": [{"name": "a", "x": [1, 2, 3, 4], "y": [v * u for v in self.VALUES],
                                             "cov": (np.eye(4) * (self.ERROR * u) ** 2).tolist()}]}
                        code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                        self.assertEqual((code, out["at_bound"]), (0, [] if lo < want < hi else [0]))
                        self.assertAlmostEqual(out["theta"][0] / u, want, delta=1e-4 * self.ERROR)
                        self.assertAlmostEqual(out["chi2"], chi2, delta=1e-6)
                        if lo < want < hi:
                            self.assertAlmostEqual(out["theta_errors"][0] / u, self.ERROR / 2, delta=1e-3)

    def test_against_scipy(self):
        # a line with both parameters in boxes of 0.3 to 3 errors: bounded linear least squares (SciPy, BVLS)
        x, rng = np.arange(1.0, 9.0), np.random.default_rng(14)
        for case in range(12):
            y = 1.0 + 0.2 * x + 0.5 * rng.standard_normal(8)
            a = np.column_stack([np.ones(8), x]) / 0.5
            cov = np.linalg.inv(a.T @ a)
            free, e = cov @ a.T @ (y / 0.5), np.sqrt(np.diag(cov))
            lo = free - e * rng.uniform(0.1, 1.5, 2)
            hi = free + e * rng.uniform(0.1, 1.5, 2)
            if case % 3 == 0:
                lo[1], hi[1] = free[1] + 0.2 * e[1], free[1] + 0.6 * e[1]
            want = optimize.lsq_linear(a, y / 0.5, (lo, hi), method="bvls", tol=1e-15)
            for u in self.UNITS:
                with self.subTest(case=case, unit=u):
                    start = lo + rng.uniform(0.05, 0.95, 2) * (hi - lo)
                    doc = {"model": "line", "start": (start * u).tolist(), "bounds": (np.array([lo, hi]).T * u).tolist(),
                           "datasets": [{"name": "a", "x": x.tolist(), "y": (y * u).tolist(), "cov": (np.eye(8) * 0.25 * u * u).tolist()}]}
                    code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                    self.assertEqual(code, 0, str(out)[:300])
                    self.assertAlmostEqual(out["chi2"], 2 * want.cost, delta=1e-6)
                    for got, v, s in zip(out["theta"], want.x, e):
                        self.assertAlmostEqual(got / u, v, delta=2e-3 * s)

    def test_negative_control_with_unit_one(self):
        doc = {"model": "constant", "start": [1.4e-8], "bounds": [[0, 1.9e-8]], "datasets": [
            {"name": "a", "x": [1, 2, 3, 4], "y": [v * 1e-8 for v in self.VALUES], "cov": (np.eye(4) * 9e-16).tolist()}]}
        with mock.patch.object(cf, "_parameter_units", lambda fun, x, bounds=None: np.ones(len(x))):
            code, out = run(cf, ["fit", "--input", "@i"], i=doc)
        self.assertFalse(code == 0 and abs(out["theta"][0] - 1.02e-8) < 1e-10)


class ComparisonInNarrowBox(unittest.TestCase):
    """MODEL-COMPARISON-PARAMETER-UNIT, second part: a box that is narrower than the error of the parameter in it."""

    def test_statistic_in_closed_form(self):
        # a line at points around 0: the intercept is the mean, whatever the free slope
        box = BoxNarrowerThanError()
        for lo, hi in box.BOXES:
            _, best = box.expected(lo, hi)
            null = sum((v - lo) ** 2 for v in box.VALUES) / box.ERROR ** 2
            for u in box.UNITS:
                for part in (0.05, 0.75):
                    with self.subTest(box=(lo, hi), unit=u, start=part):
                        p = dict(parameter("a", (lo + part * (hi - lo)) * u, lower=lo * u), upper=hi * u)
                        doc = {"model": spec("gaussian-chi2", "gaussian-chi2/line", [p, parameter("b", 0.0, "nuisance")]),
                               "null": {"fixed": {"a": lo * u}},
                               "data": {"x": [-1.5, -0.5, 0.5, 1.5], "y": [v * u for v in box.VALUES],
                                        "cov": (np.eye(4) * (box.ERROR * u) ** 2).ravel().tolist()}}
                        code, out = run(mc, ["lrt", "--input", "@i"], i=doc)
                        self.assertEqual((code, out["status"]), (0, "ok"))
                        self.assertAlmostEqual(out["q_observed"], null - best, delta=1e-7)


class NarrowPeak(unittest.TestCase):
    """COVARIANCE-FIT-PARAMETER-UNIT, second part: a parameter that is 1e4 to 1e7 times its error (a gamma line at
    1332.492 keV). The Hessian's step was 1e-4 of the parameter. For an exact input the covariance is (J^T J)^-1."""
    MASS = 1332.492
    WIDTHS = (1e-3, 1e-4, 5e-5, 2e-5, 1e-6)

    def fit(self, y, x, width, unit, start):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d, "line.py")
            path.write_text("import numpy as np\ndef line(p, x):\n    return p[2] + p[1] * np.exp(-0.5 * ((x - p[0]) / "
                            f"{width * unit!r}) ** 2)\n")
            doc = {"model": "plugin", "model_options": {"plugin": {"path": str(path), "function": "line", "n_params": 3}},
                   "start": start, "x": (x * unit).tolist(), "y": y.tolist(), "cov": (np.eye(len(x)) * 9).tolist()}
            return run(cf, ["fit", "--allow-plugin", "--input", "@i"], i=doc)

    def points(self, relative):
        w = relative * self.MASS
        x = self.MASS + np.linspace(-5, 5, 41) * w
        f = np.exp(-0.5 * ((x - self.MASS) / w) ** 2)
        jac = np.column_stack([100 * f * (x - self.MASS) / w ** 2, f, np.ones(41)]) / 3
        return w, x, 20 + 100 * f, np.sqrt(np.diag(np.linalg.inv(jac.T @ jac)))

    def test_errors_in_closed_form(self):
        for relative in self.WIDTHS:
            w, x, y, want = self.points(relative)
            for unit in (1.0, 1e3, 1e-3):
                with self.subTest(width=relative, unit=unit):
                    code, out = self.fit(y, x, w, unit, [self.MASS * unit, 100.0, 20.0])
                    self.assertEqual(code, 0, str(out)[:300])
                    for got, e, size in zip(out["theta_errors"], want, (unit, 1.0, 1.0)):
                        self.assertAlmostEqual(got / size / e, 1.0, delta=2e-3)

    def test_noisy_points_against_scipy(self):
        for relative in self.WIDTHS:
            w, x, y, sigma = self.points(relative)
            y = y + 3 * np.random.default_rng(11).standard_normal(41)
            z = (x - self.MASS) / w                  # SciPy's fit in the distance from the line in widths

            def cost(p):
                return (y - p[2] - p[1] * np.exp(-0.5 * (z - p[0]) ** 2)) / 3
            want = optimize.least_squares(cost, [0.0, 100.0, 20.0], xtol=1e-15, ftol=1e-15, gtol=1e-15)
            h = 1e-3 * np.array([1.0, 100.0, 20.0])

            def chi2(p):
                return 0.5 * float(np.sum(cost(p) ** 2))
            hess = np.array([[(chi2(want.x + a + b) - chi2(want.x + a - b) - chi2(want.x - a + b) + chi2(want.x - a - b))
                              / (4 * a.sum() * b.sum()) for b in np.diag(h)] for a in np.diag(h)])
            errors = np.sqrt(np.diag(np.linalg.inv(hess)))
            for unit in (1.0, 1e3):
                with self.subTest(width=relative, unit=unit):
                    code, out = self.fit(y, x, w, unit, [(self.MASS + 0.3 * w) * unit, 90.0, 25.0])
                    self.assertEqual(code, 0, str(out)[:300])
                    self.assertAlmostEqual((out["theta"][0] / unit - self.MASS) / w, want.x[0], delta=0.01 * errors[0])
                    self.assertAlmostEqual(out["theta_errors"][0] / unit / w / errors[0], 1.0, delta=5e-3)

    def test_a_line_far_from_the_origin(self):
        # intercept and slope are correlated to 1 - 1e-7: exact fractions
        x = [Fraction(5000 + k) for k in range(8)]
        y = [Fraction(v, 10) for v in (12, 9, 14, 16, 13, 18, 17, 21)]
        s = [sum(v ** k for v in x) for k in range(3)]
        det = s[0] * s[2] - s[1] ** 2
        want = (math.sqrt(s[2] / det / 4), math.sqrt(s[0] / det / 4))
        for u in (1.0, 1e-8, 1e6):
            with self.subTest(unit=u):
                doc = {"model": "line", "x": [float(v) for v in x], "y": [float(v) * u for v in y], "start": [1.0 * u, 0.0],
                       "cov": (np.eye(8) * 0.25 * u * u).tolist()}
                code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                self.assertEqual((code, out["dof"]), (0, 6))
                for got, e in zip(out["theta_errors"], want):
                    self.assertAlmostEqual(got / u / e, 1.0, delta=5e-3)

    def test_very_precise_points_far_from_the_origin(self):
        # y / error near 1e9 and x near 2000 +- 3: right to 5% in exact fractions, or refused; never a wrong number
        for seed in range(12):
            rng = np.random.default_rng([15, seed])
            x = np.sort(rng.uniform(0, 10, 8)) + 10 ** rng.uniform(3.0, 3.5)
            size = 10 ** rng.uniform(-6, -5)
            y = -3.0 + 2.0 * x + size * rng.standard_normal(8)
            s = [sum(Fraction(float(v)) ** k for v in x) for k in range(3)]
            det = s[0] * s[2] - s[1] ** 2
            want = (size * math.sqrt(s[2] / det), size * math.sqrt(s[0] / det))
            with self.subTest(seed=seed):
                doc = {"model": "line", "x": x.tolist(), "y": y.tolist(), "cov": (np.eye(8) * size ** 2).tolist()}
                code, out = run(cf, ["fit", "--input", "@i"], i=doc)
                if code == 0:
                    self.assertEqual(out["dof"], 6)
                    for got, e in zip(out["theta_errors"], want):
                        self.assertAlmostEqual(got / e, 1.0, delta=0.05)
                else:
                    self.assertEqual((code, out["status"]), (1, "refused"))

    def test_negative_control_with_a_step_of_the_parameter(self):
        w, x, y, want = self.points(5e-5)

        def chi2(m):
            return float(np.sum(((y - 20 - 100 * np.exp(-0.5 * ((x - m) / w) ** 2)) / 3) ** 2))
        h = 1e-4 * self.MASS
        wrong = math.sqrt(2 / ((chi2(self.MASS + h) - 2 * chi2(self.MASS) + chi2(self.MASS - h)) / h ** 2))
        self.assertGreater(wrong / want[0], 1.2)


class LookElsewhereUnits(unittest.TestCase):
    """LOOK-ELSEWHERE-NEWTON-STOP: templates in events per cm^2, strengths of any size."""

    @staticmethod
    def doc(unit):
        x = np.arange(20) + 0.5
        t = np.array([np.exp(-0.5 * ((x - m) / 1.2) ** 2) for m in (4.0, 9.5, 15.0)])
        n = [12, 9, 11, 10, 8, 13, 9, 14, 25, 31, 24, 13, 10, 8, 9, 11, 12, 10, 7, 9]
        return {"background": [10.0] * 20, "observed": n, "scan": {"parameter": "m", "grid": [4.0, 9.5, 15.0],
                                                                 "templates": (t / unit).tolist()}}, t, np.array(n, float)

    def test_q0_and_p_against_scipy(self):
        from scipy import stats
        _, t, n = self.doc(1.0)

        def nll(m, row):
            return -float(np.sum(stats.poisson.logpmf(n, 10.0 + m * row)))
        want = []
        for row in t:
            top = optimize.minimize_scalar(nll, bounds=(0, 60), args=(row,), method="bounded", options={"xatol": 1e-11})
            want.append(max(0.0, 2 * (nll(0.0, row) - top.fun)))
        self.assertGreater(want[1], 30.0)
        for u in (1.0, 1e6, 1e45, 1e-6, 1e-10, 1e-12, 1e-15, 1e-45):
            with self.subTest(unit=u):
                code, out = run(le, ["local", "--input", "@i"], i=self.doc(u)[0])
                self.assertEqual(code, 0)
                for row, q in zip(out["scan"], want):
                    self.assertAlmostEqual(row["q0"], q, delta=1e-6)
                self.assertAlmostEqual(out["max"]["local_p"] / stats.norm.sf(math.sqrt(want[1])), 1.0, delta=1e-5)

    def test_one_bin_in_closed_form(self):
        # one bin: q0 = 2 (n ln(n / b) - n + b) for n > b, independent of the template's size (SymPy, 30 digits)
        import sympy
        q = float(sympy.N(2 * (30 * sympy.log(3) - 30 + 10), 30))
        for u in (1.0, 1e-12, 1e-45, 1e12):
            with self.subTest(unit=u):
                got = le.q0_scan(np.array([30.0]), np.array([10.0]), np.array([[1.0 / u]]))[0, 0]
                self.assertAlmostEqual(got, q, delta=1e-9)

    def test_negative_control_one_newton_step_is_not_enough(self):
        _, t, n = self.doc(1.0)
        b = np.full(20, 10.0)
        full, one = le.q0_scan(n, b, t * 1e12)[0, 1], le.q0_scan(n, b, t * 1e12, iters=1)[0, 1]
        self.assertGreater(full - one, 1.0)


class CovarianceCheckUnits(unittest.TestCase):
    """BUILD-COVARIANCE-PSD-SCALE: a covariance that is not one is refused for errors of any size."""

    @staticmethod
    def doc(r, sigma):
        return {"values": [1.0] * len(sigma), "sources": [{"name": "a", "sigma": list(sigma), "model": "matrix",
                                                           "correlation": [[float(v) for v in row] for row in r]}]}

    @staticmethod
    def positive(r):
        """Positive semidefinite, in exact fractions: every principal minor is >= 0 (3 x 3, unit diagonal)."""
        a, b, c = r[0][1], r[0][2], r[1][2]
        return all(1 - v * v >= 0 for v in (a, b, c)) and 1 + 2 * a * b * c - a * a - b * b - c * c >= 0

    def test_all_correlations_on_a_grid(self):
        grid = [Fraction(k, 10) for k in (-9, -5, 0, 5, 9)]
        seen = {True: 0, False: 0}
        for a in grid:
            for b in grid:
                for c in grid:
                    r = [[Fraction(1), a, b], [a, Fraction(1), c], [b, c, Fraction(1)]]
                    want = self.positive(r)
                    seen[want] += 1
                    for sigma in ((1.0, 1.0, 1.0), (1e-6,) * 3, (1e-45,) * 3, (1e3, 1.0, 1e-5), (1e6,) * 3):
                        res = bc.build(self.doc(r, sigma))
                        self.assertEqual((res["checks"]["a"]["psd"], res["total_check"]["psd"]), (want, want), (a, b, c, sigma))
        self.assertGreater(min(seen.values()), 20)

    def test_errors_whose_squares_vanish(self):
        # 1e-170 squared is 0 in double precision; the correlation is judged before the errors are multiplied in
        for sigma in ([1.0, 4.9e-276], [1.0, 1e-170], [1e-170, 1e-170]):
            for rho, want in ((0.9, True), (-1.0, True)):
                with self.subTest(sigma=sigma, rho=rho):
                    res = bc.build(self.doc([[1, rho], [rho, 1]], sigma))
                    self.assertEqual((res["checks"]["a"]["psd"], res["total_check"]["psd"]), (want, want))
            doc = self.doc([[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1]], [*sigma, sigma[-1]])   # never positive
            self.assertEqual(bc.build(doc)["checks"]["a"]["psd"], False)

    def test_a_combination_with_negative_variance(self):
        # v = (1, -1, 1) has variance 3 - 6 x 0.9 = -2.4 (in sigma^2): no random variables have this covariance
        r = [[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1]]
        self.assertEqual(sum(Fraction(str(r[i][j])) * (-1) ** (i + j) for i in range(3) for j in range(3)), Fraction(-24, 10))
        for u in (1.0, 1e-4, 1e-8, 1e-20, 1e4):
            with self.subTest(unit=u):
                code, out = run(bc, ["build", "--input", "@i"], i=self.doc(r, [0.1 * u] * 3))
                self.assertEqual((code, out["checks"]["a"]["psd"]), (1, False))

    def test_a_good_covariance_passes_in_every_unit(self):
        x = np.geomspace(1, 1000, 40)
        for u in (1.0, 1e-8, 1e-45, 1e8):
            with self.subTest(unit=u):
                doc = {"values": (u * x ** -2.7).tolist(), "x": x.tolist(),
                       "sources": [{"name": "full", "sigma": (0.01 * u * x ** -2.7).tolist(), "model": "full"},
                                   {"name": "length", "sigma": (0.02 * u * x ** -2.7).tolist(), "model": "length", "length": 1.0},
                                   {"name": "none", "sigma": [0.0] * 40, "model": "none"}]}
                code, out = run(bc, ["build", "--input", "@i"], i=doc)
                self.assertEqual((code, out["total_check"]["psd"]), (0, True))

    def test_a_point_without_variance_has_no_covariance(self):
        self.assertTrue(bc._check(np, np.diag([1.0, 0.0]))["psd"])
        self.assertFalse(bc._check(np, np.array([[1.0, 1e-9], [1e-9, 0.0]]))["psd"])

    def test_negative_control_a_tolerance_of_absolute_size_lets_it_pass(self):
        m = 1e-10 * np.array([[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1]])
        low = float(np.linalg.eigvalsh(m).min())
        self.assertLess(low, -5e-11)
        self.assertGreaterEqual(low, -1e-10 * max(1.0, float(np.abs(m).max())))
        self.assertFalse(bc._check(np, m)["psd"])


class TimeFitUnits(unittest.TestCase):
    """TIME-FIT-UNIT-OF-TIME: a tagged decay-time fit in seconds gives the result in ps."""
    UNITS = (1.0, 1e-2, 1e-3, 1e-6, 1e-12, 1e3, 1e12)
    FREE = ["tau", "dm", "S", "C"]

    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(5)
        n = 12000
        t, q = rng.exponential(1.5, n), rng.choice([-1, 1], n)
        keep = (t < 12) & (rng.uniform(0, 1.6, n) < 1 + q * 0.6 * 0.7 * np.sin(0.5 * t))
        cls.t, cls.q = t[keep][:1500], q[keep][:1500]

        # closed form without resolution: exp(-t/tau) (1 + q 0.6 (C cos dm t - S sin dm t)) / (2 tau (1 - exp(-12/tau)))
        def nll(p):
            tau, dm, s, c = p
            rate = 1 + cls.q * 0.6 * (c * np.cos(dm * cls.t) - s * np.sin(dm * cls.t))
            if tau <= 0 or np.any(rate <= 0):
                return math.inf
            return float(np.sum(cls.t / tau - np.log(rate)) + len(cls.t) * math.log(tau * -math.expm1(-12 / tau)))
        opts = {"xatol": 1e-9, "fatol": 1e-10, "maxiter": 20000, "maxfev": 20000}
        x = optimize.minimize(nll, [1.4, 0.45, -0.6, 0.1], method="Nelder-Mead", options=opts).x
        cls.want = optimize.minimize(nll, x, method="Nelder-Mead", options=opts).x
        grad = optimize.approx_fprime
        h = 1e-3 * np.array([1.0, 0.3, 1.0, 1.0])
        hess = np.array([(grad(cls.want + e, nll, 1e-6) - grad(cls.want - e, nll, 1e-6)) / (2 * e[i])
                         for i, e in enumerate(np.diag(h))])
        cls.sigma = np.sqrt(np.diag(np.linalg.inv(0.5 * (hess + hess.T))))

    def doc(self, u):
        return {"t": (self.t * u).tolist(), "tag": self.q.tolist(), "calibration": {"p0": 0.2, "covariance": [[1e-6]]},
                "range": [0, 12 * u], "physics": {"tau": 1.5 * u, "dm": 0.5 / u, "S": -0.7, "C": 0.0}, "free": self.FREE,
                "resolution": {"sigma_t": 0.0}}

    def test_every_unit_of_time_against_scipy(self):
        for u in self.UNITS:
            with self.subTest(unit=u):
                code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(u))
                self.assertEqual((code, out["status"]), (0, "ok"))
                for k, name in enumerate(self.FREE):
                    size = {"tau": u, "dm": 1 / u}.get(name, 1.0)
                    self.assertAlmostEqual(out["parameters"][name] / size, self.want[k], delta=0.01 * self.sigma[k])
                    self.assertAlmostEqual(out["uncertainty"]["statistical"][name] / size / self.sigma[k], 1.0, delta=0.01)

    def test_calibration_part_is_the_same_in_every_unit(self):
        ref = run(aa, ["time-fit", "--input", "@i"], i=self.doc(1.0))[1]["uncertainty"]
        for u in (1e-12, 1e-3, 1e3):
            with self.subTest(unit=u):
                code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(u))
                self.assertEqual((code, out["status"]), (0, "ok"))
                got = out["uncertainty"]
                for name in ("S", "C"):             # tau and dm do not depend on the mistag calibration here
                    self.assertAlmostEqual(got["calibration"][name] / ref["calibration"][name], 1.0, delta=0.01)
                for name in self.FREE:
                    size = {"tau": u, "dm": 1 / u}.get(name, 1.0)
                    self.assertAlmostEqual(got["total"][name] / size / ref["total"][name], 1.0, delta=0.01)

    def test_negative_control_in_seconds_without_units(self):
        refined = aa._refined
        with mock.patch.object(aa, "_refined", lambda f, x0, units=None: refined(f, x0)):
            code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(1e-12))
        self.assertNotEqual((code, out["status"]), (0, "ok"))


def decays(tau, dm, s, c, n, seed, wrong=0.2, end=8.0):
    """n tagged decays from exp(-t / tau) (1 + q (1 - 2 wrong) (C cos dm t - S sin dm t)) up to end tau."""
    rng = np.random.default_rng(seed)
    t, q = rng.exponential(tau, 8 * n), rng.choice([-1, 1], 8 * n)
    rate = 1 + q * (1 - 2 * wrong) * (c * np.cos(dm * t) - s * np.sin(dm * t))
    keep = (t < end * tau) & (rng.uniform(0, 2, 8 * n) < rate)
    return t[keep][:n], q[keep][:n]


class TimeFitMinima(unittest.TestCase):
    """TIME-FIT-LOCAL-MINIMUM: with hundreds of events -ln L has several minima in dm; the fit takes the lowest one."""
    FREE = ["tau", "dm", "S", "C"]
    SEEDS = (1, 2, 4, 9, 21)

    @staticmethod
    def lowest(t, q, end, centre, reach):
        """-ln L (without n ln 2) minimized over dm within centre +- reach, tau, S and C with SciPy: -ln L is convex in S and C."""
        def shape(z, dm):
            rate = 1 + q * 0.6 * (z[1] * np.cos(dm * t) - z[0] * np.sin(dm * t))
            return -float(np.sum(np.log(rate))) if np.all(rate > 0) else 1e10
        scan = []
        for dm in np.linspace(max(centre - reach, 0.0), centre + reach, 121):
            r = optimize.minimize(shape, [0.0, 0.0], args=(dm,), method="Nelder-Mead", options={"xatol": 1e-4, "fatol": 1e-5})
            scan.append((r.fun, dm, *r.x))
        best = optimize.minimize(lambda z: shape(z[1:], z[0]), min(scan)[1:], method="Nelder-Mead",
                                 options={"xatol": 1e-9, "fatol": 1e-10, "maxiter": 4000})
        life = optimize.minimize_scalar(lambda v: float(np.sum(t)) / v + len(t) * math.log(v * -math.expm1(-end / v)),
                                        bounds=(0.3 * t.mean(), 3 * t.mean()), method="bounded", options={"xatol": 1e-10})
        return best.fun + life.fun, abs(best.x[0])

    def doc(self, t, q, u, start, end, **more):
        return {"t": (t * u).tolist(), "tag": q.tolist(), "calibration": {"p0": 0.2, "covariance": [[1e-6]]}, "range": [0, end * u],
                "physics": {"tau": start[0] * u, "dm": start[1] / u, "S": start[2], "C": start[3]}, "free": self.FREE,
                "resolution": {"sigma_t": 0.0}, **more}

    def test_against_a_scan_with_scipy(self):
        moved = 0
        for seed in self.SEEDS:
            t, q = decays(1.5, 0.5, -0.3, 0.0, 500, 40 + seed)
            want, dm = self.lowest(t, q, 12.0, 0.5, 1.9)
            for u in (1.0, 1e-12):
                with self.subTest(seed=seed, unit=u):
                    code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, u, (1.5, 0.5, -0.3, 0.0), 12.0))
                    if dm < 0.01:            # lowest where dm goes to 0 and S to infinity: no best fit
                        self.assertEqual((code, out["status"]), (1, "failed"))
                        continue
                    self.assertEqual((code, out["status"]), (0, "ok"))
                    self.assertAlmostEqual(out["nll"] - len(t) * math.log(2 * u), want, delta=2e-3)
                    self.assertAlmostEqual(out["parameters"]["dm"] * u, dm, delta=0.02)
            moved += int(len(out.get("dm_search", {}).get("minima", [])) > 1)
        self.assertGreater(moved, 2)            # the samples do have several minima

    def test_expected_density_from_a_start_in_another_dip(self):
        # weights equal to the density on a dense grid: -ln L is lowest exactly at the true parameters (Gibbs)
        edge = np.linspace(0, 12.0, 1501)
        x = np.tile(0.5 * (edge[1:] + edge[:-1]), 2)
        q = np.repeat([-1, 1], 1500)
        truth = (1.5, 1.2, 0.2, 0.6)
        w = np.exp(-x / truth[0]) * (1 + q * 0.6 * (truth[3] * np.cos(truth[1] * x) - truth[2] * np.sin(truth[1] * x)))
        w *= 3000 / w.sum()
        for start in (1.2, 0.3, 3.0):
            for u in (1.0, 1e-12):
                with self.subTest(start=start, unit=u):
                    doc = self.doc(x, q, u, (1.5, start, 0.0, 0.0), 12.0, weights={"kind": "known", "values": w.tolist()})
                    code, out = run(aa, ["time-fit", "--input", "@i"], i=doc)
                    self.assertEqual((code, out["status"]), (0, "ok"), str(out)[:300])
                    for name, want, size in zip(self.FREE, truth, (u, 1 / u, 1.0, 1.0)):
                        self.assertAlmostEqual(out["parameters"][name] / size, want, delta=2e-3)

    def test_the_mirror_image_is_given_on_the_side_of_the_start(self):
        # dm -> -dm with S -> -S is the same likelihood
        t, q = decays(1.5, 0.6, 0.3, 0.1, 700, 3)
        for sign in (1.0, -1.0):
            code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, 1.0, (1.5, 0.05 * sign, 0.0, 0.0), 12.0))
            self.assertEqual(code, 0)
            self.assertGreater(out["parameters"]["dm"] * sign, 0.0)
            if sign > 0:
                first = out
        self.assertAlmostEqual(first["nll"], out["nll"], delta=1e-6)
        self.assertAlmostEqual(first["parameters"]["S"], -out["parameters"]["S"], delta=1e-3)

    def test_a_first_fit_on_the_ridge_does_not_hide_the_other_minima(self):
        # stored sample (synthetic, 400 events, slow oscillation): the first fit ends at dm near 0 with S = 6, a value with which the
        # density is negative at every other dm
        doc = json.loads((Path(__file__).parent / "fixtures" / "time_fit_slow_oscillation.json").read_text())
        t, q, dilution = np.array(doc["t"]), np.array(doc["tag"]), 1 - 2 * doc["calibration"]["p0"]
        tau, start, end = doc["physics"]["tau"], doc["physics"]["dm"], doc["range"][1]

        def nll(dm, s):
            rate = 1 - q * dilution * s * np.sin(dm * t)
            return -float(np.sum(np.log(rate))) if np.all(rate > 0) else 1e10
        scan = []
        for dm in np.linspace(0.02 / tau, start + 3 / tau, 150):
            r = optimize.minimize_scalar(lambda s, dm=dm: nll(dm, s), bounds=(-1.0, 1.0), method="bounded")
            scan.append((r.fun, dm, r.x))
        want = optimize.minimize(lambda z: nll(*z), min(scan)[1:], method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-10})
        self.assertGreater(want.x[0], 1.0)
        for u in (1.0, 1e-12):
            with self.subTest(unit=u):
                case = dict(doc, t=(t * u).tolist(), range=[0, end * u], physics=dict(doc["physics"], tau=tau * u, dm=start / u))
                code, out = run(aa, ["time-fit", "--input", "@i"], i=case)
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertLess(nll(out["parameters"]["dm"] * u, out["parameters"]["S"]) - want.fun, 1e-6)
                self.assertAlmostEqual(out["parameters"]["dm"] * u, want.x[0], delta=1e-4)

    def test_the_window_is_the_range_that_was_scanned(self):
        # a start far from 0: nothing between the point near 0 and start - 3 / tau is scanned
        t, q = decays(1.5, 6.0, -0.5, 0.0, 700, 5)
        for sign in (1.0, -1.0):
            with self.subTest(sign=sign):
                _, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, 1.0, (1.5, 6.0 * sign, -0.5 * sign, 0.0), 12.0))
                for got, want in zip(out["dm_search"]["window"], sorted((4.0 * sign, 8.0 * sign))):
                    self.assertAlmostEqual(got, want, delta=1e-9)
                self.assertAlmostEqual(out["dm_search"]["point_near_zero"], sign * 0.01 / 1.5, delta=1e-12)

    def test_negative_control_one_start_ends_elsewhere(self):
        found = 0
        with mock.patch.object(aa, "_dm_search", lambda nll, model, x0, first: (first, None)):
            for seed in self.SEEDS:
                t, q = decays(1.5, 0.5, -0.3, 0.0, 500, 40 + seed)
                code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, 1.0, (1.5, 0.5, -0.3, 0.0), 12.0))
                found += int(code == 0 and out["nll"] - len(t) * math.log(2) > self.lowest(t, q, 12.0, 0.5, 1.9)[0] + 0.05)
        self.assertGreater(found, 0)


class TimeFitDegenerate(unittest.TestCase):
    """TIME-FIT-ZERO-ERROR: where only the product dm S is measured, neither has an error; 0.0 is not one."""
    UNITS = (1.0, 1e-3, 1e-12, 1e12)
    RIDGE = (3, 67, 132)

    @staticmethod
    def doc(t, q, u, start, end):
        return {"t": (t * u).tolist(), "tag": q.tolist(), "calibration": {"p0": 0.2, "covariance": [[1e-6]]}, "range": [0, end * u],
                "physics": {"tau": start[0] * u, "dm": start[1] / u, "S": start[2], "C": start[3]}, "free": ["tau", "dm", "S", "C"],
                "resolution": {"sigma_t": 0.0}}

    @staticmethod
    def sample(seed):
        """A few hundred decays within 6 of a slow oscillation; the best fit of the seeds used below is at dm = 0."""
        rng = np.random.default_rng([31, seed])
        n, dm, s = int(rng.integers(100, 400)), float(rng.uniform(0.02, 0.25)), float(rng.uniform(-0.8, 0.8))
        t, q = rng.exponential(1.5, 9 * n), rng.choice([-1, 1], 9 * n)
        keep = (t < 6) & (rng.uniform(0, 2, 9 * n) < 1 - q * 0.6 * s * np.sin(dm * t))
        return t[keep][:n], q[keep][:n], (1.5, dm, s, 0.0)

    def test_a_parameter_on_a_ridge_has_no_error(self):
        # sin(dm t) = dm t to 1e-4: twice dm with half S has the same -ln L, so the error of dm is above dm itself
        for seed in self.RIDGE:
            t, q, start = self.sample(seed)
            self.assertLess(TimeFitMinima.lowest(t, q, 6.0, start[1], 2.0)[1], 0.02)      # SciPy: no lower minimum elsewhere
            for u in self.UNITS:
                with self.subTest(seed=seed, unit=u):
                    code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, u, start, 6.0))
                    if "parameters" not in out:
                        self.assertEqual((code, out["status"]), (1, "failed"))
                        continue
                    p, errors = out["parameters"], out["uncertainty"]["statistical"]

                    def nll(k):
                        dm, s = k * p["dm"] * u, p["S"] / k
                        return -float(np.sum(np.log(1 + q * 0.6 * (p["C"] * np.cos(dm * t) - s * np.sin(dm * t)))))
                    self.assertLess(abs(nll(2.0) - nll(1.0)), 0.01)
                    if code == 0:
                        self.assertGreater(errors["dm"] or 0.0, abs(p["dm"]))
                    else:
                        self.assertEqual((code, out["status"], set(errors.values())), (1, "failed", {None}))

    def test_no_error_is_below_the_conditional_error(self):
        # (H^-1)_ii >= 1 / H_ii for a positive definite H; H_ii is the closed-form second derivative of -ln L in S
        for seed in self.RIDGE + (22, 28, 48):
            t, q, start = self.sample(seed)
            for u in self.UNITS:
                with self.subTest(seed=seed, unit=u):
                    code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, u, start, 6.0))
                    if code == 0:
                        p = out["parameters"]
                        wave = p["dm"] * u * t
                        density = 1 + q * 0.6 * (p["C"] * np.cos(wave) - p["S"] * np.sin(wave))
                        least = 1 / math.sqrt(np.sum((0.6 * np.sin(wave) / density) ** 2))
                        self.assertGreater(out["uncertainty"]["statistical"]["S"] or 0.0, 0.99 * least)
                    else:
                        self.assertEqual((code, out["status"]), (1, "failed"))

    def test_negative_control_without_the_check_the_error_is_zero(self):
        t, q, start = self.sample(67)
        with mock.patch.object(aa, "_check_covariance", lambda ctx, cov: True, create=True):
            code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, 1.0, start, 6.0))
        self.assertIn(0.0, out["uncertainty"]["statistical"].values())
        self.assertEqual((code, out["status"]), (0, "ok"))

    def test_a_measured_oscillation_keeps_its_errors(self):
        t, q = decays(1.5, 0.9, -0.7, 0.0, 900, 5)
        code, out = run(aa, ["time-fit", "--input", "@i"], i=self.doc(t, q, 1.0, (1.5, 0.9, -0.7, 0.0), 12.0))
        self.assertEqual(code, 0)
        self.assertTrue(all(v > 0 for v in out["uncertainty"]["statistical"].values()))


class CombinedLikelihoodUnits(unittest.TestCase):
    """COMBINE-LIKELIHOODS-SEARCH-UNIT: a cross-section in cm^2 or a flux of 1e-10 as the combined parameter."""
    INPUTS = ((1.0, 0.3, 0.2, 0.1), (1.4, 0.25, 0.35, 0.12))      # value, plus, minus, shift per unit of the shared nuisance

    def doc(self, u):
        obs = {"quantity": "cross-section", "process": "p", "variables": [{"name": "m", "unit": "GeV", "edges": [0, 1]}],
               "level": "particle", "normalization": {"type": "none"}, "bin_semantics": "bin-integrated", "unit": "cm^2"}
        return {"poi": {"name": "s", "low": 0.0, "high": 3 * u},
                "datasets": [{"id": i, "observable": obs, "auxiliary": [],
                              "uncertainties": [{"name": "lumi", "kind": "systematic", "correlation": "fully-correlated"}]}
                             for i in "ab"],
                "correlations": [{"datasets": ["a", "b"], "source": "lumi", "evidence_ids": ["x:y"], "status": "declared",
                                  "between": ["a", "b"], "assumption": {"justification": "same luminosity", "scope": "all"}}],
                "likelihoods": {i: {"kind": "asymmetric", "value": v * u, "plus": p * u, "minus": m * u, "shifts": {"lumi": s * u}}
                                for i, (v, p, m, s) in zip("ab", self.INPUTS)}, "nuisances": {"lumi": {"rho": 1.0}}}

    @classmethod
    def reference(cls):
        """Barlow's linear-variance likelihood, -ln L = (x - v)^2 / (2 (s1 + s2 (x - v))^2 ...), profiled by SciPy."""
        def nll(mu, t):
            total = 0.5 * t * t
            for v, p, m, s in cls.INPUTS:
                d = mu + s * t - v
                total += 0.5 * d * d / (p * m + (p - m) * d)
            return total

        def profile(mu):
            return optimize.minimize_scalar(lambda t: nll(mu, t), bounds=(-1.5, 1.5), method="bounded",
                                            options={"xatol": 1e-11}).fun
        top = optimize.minimize_scalar(profile, bounds=(0.9, 1.5), method="bounded", options={"xatol": 1e-9})
        ends = [optimize.brentq(lambda mu: profile(mu) - top.fun - 0.5, *b, xtol=1e-11) for b in ((0.7, top.x), (top.x, 1.7))]
        return top.x, ends

    def test_value_and_interval_against_scipy(self):
        value, ends = self.reference()
        for u in (1.0, 1e-3, 1e-8, 1e-12, 1e-45, 1e3, 1e8):
            with self.subTest(unit=u):
                code, out = run(cl, ["combine", "--input", "@i"], i=self.doc(u))
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertAlmostEqual(out["value"] / u, value, delta=2e-5)
                for got, want in zip(out["interval"], ends):
                    self.assertAlmostEqual(got / u, want, delta=2e-5)

    def test_symmetric_errors_against_the_weighted_mean(self):
        # symmetric errors and one shared shift: generalized least squares, solved exactly with SymPy
        import sympy
        r = sympy.Rational
        x, err, shift = sympy.Matrix([r(1), r(7, 5)]), (r(3, 10), r(1, 5)), sympy.Matrix([r(1, 10), r(3, 25)])
        w = (sympy.diag(*[e ** 2 for e in err]) + shift * shift.T).inv()
        one = sympy.ones(2, 1)
        info = (one.T * w * one)[0]
        value, sigma = float((one.T * w * x)[0] / info), float(1 / sympy.sqrt(info))
        for u in (1.0, 1e-3, 1e-8, 1e-12, 1e-45, 1e3, 1e8):
            with self.subTest(unit=u), mock.patch.object(self, "INPUTS", tuple(
                    (float(v), float(e), float(e), float(s)) for v, e, s in zip(x, err, shift))):
                code, out = run(cl, ["combine", "--input", "@i"], i=self.doc(u))
                self.assertEqual((code, out["status"]), (0, "ok"))
                self.assertAlmostEqual(out["value"] / u, value, delta=2e-5)
                for got, want in zip(out["interval"], (value - sigma, value + sigma)):
                    self.assertAlmostEqual(got / u, want, delta=2e-5)

    def test_negative_control_without_a_unit_the_value_is_a_scan_point(self):
        value, _ = self.reference()
        with mock.patch.object(cl, "poi_unit", lambda low, high: 1.0, create=True):
            code, out = run(cl, ["combine", "--input", "@i"], i=self.doc(1e-12))
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertGreater(abs(out["value"] / 1e-12 - value), 1e-3)


class PoolingOfModels(unittest.TestCase):
    """MODEL-COMPARISON-PARAMETER-UNIT, partial_pooling.py with a model per group: its fits and errors are those of
    model_comparison.py."""
    GROUPS = ((3, 0.2), (2, 0.25), (4, 0.3), (5, 0.1))      # number of points, error of a point

    def fits(self, u, curved):
        """(documents, estimates, errors) of groups with a constant, or with a line whose slope is a nuisance."""
        docs, want = [], []
        rng = np.random.default_rng(12)
        for i, (n, error) in enumerate(self.GROUPS):
            n += 3
            x = np.arange(n, dtype=float)
            y = 1.0 + 0.1 * i + error * rng.standard_normal(n)
            design = np.stack([np.ones(n), x], axis=1) if curved else np.ones((n, 1))
            rows = [parameter("a" if curved else "c", 1.05 * u)] + ([parameter("b", 0.01 * u, "nuisance")] if curved else [])
            model = spec("gaussian-chi2", "gaussian-chi2/" + ("line" if curved else "constant"), rows)
            docs.append({"name": f"g{i}", "model": model, "data": {"x": x.tolist(), "y": (y * u).tolist(),
                                                                    "cov": (np.eye(n) * (error * u) ** 2).tolist()}})
            cov = np.linalg.inv(design.T @ design) * error ** 2
            want.append(((cov @ design.T @ y / error ** 2)[0], math.sqrt(cov[0, 0])))
        return docs, want

    def test_group_errors_against_the_normal_equations(self):
        for curved in (False, True):
            for u in (1.0, 1e-3, 1e-8, 1e-45, 1e5):
                with self.subTest(line=curved, unit=u):
                    docs, want = self.fits(u, curved)
                    code, out = run(pp, ["reml", "--input", "@i"], i={"parameter": "a" if curved else "c", "groups": docs})
                    self.assertEqual(code, 0, str(out)[:300])
                    for got, (y, s) in zip(out["stage1"], want):
                        self.assertAlmostEqual(got["estimate"] / u, y, delta=1e-4 * s)
                        self.assertAlmostEqual(got["se"] / u / s, 1.0, delta=1e-5)


class PoolingUnits(unittest.TestCase):
    """PARTIAL-POOLING-REML-TOLERANCE: the spread between groups for fluxes and efficiencies of any size."""
    GROUP_ERRORS = (0.1, 0.12, 0.1, 0.15, 0.2)

    def test_tau_against_scipy(self):
        for f in (0.5, 0.6, 0.8, 1.0):
            y, s = 1 + (np.array([1.0, 1.3, 0.8, 1.6, 1.1]) - 1) * f, np.array(self.GROUP_ERRORS)

            def score(t2):     # d ln L_REML / d tau^2, written with matrices (Harville 1977): y^T P P y - tr P
                w = np.diag(1 / (s ** 2 + t2))
                p = w - w @ np.ones((5, 5)) @ w / w.sum()
                return float(y @ p @ p @ y - np.trace(p))
            want = math.sqrt(optimize.brentq(score, 0.0, 1.0, xtol=1e-15))
            for u in (1.0, 1e-3, 1e-5, 1e-6, 1e-8, 1e-45, 1e6):
                with self.subTest(spread=f, unit=u):
                    doc = {"groups": [{"name": f"g{i}", "estimate": float(a * u), "se": float(b * u)}
                                      for i, (a, b) in enumerate(zip(y, s))]}
                    code, out = run(pp, ["reml", "--input", "@i"], i=doc)
                    self.assertEqual(code, 0)
                    self.assertAlmostEqual(out["tau"]["estimate"] / u / want, 1.0, delta=1e-5)

    def test_equal_errors_in_closed_form(self):
        # equal standard errors: tau^2 = sample variance - s^2 = 4 - 1 in exact numbers
        for u in (1.0, 1e-6, 1e-12, 1e6):
            with self.subTest(unit=u):
                doc = {"groups": [{"name": n, "estimate": v * u, "se": u} for n, v in zip("abc", (8.0, 10.0, 12.0))]}
                code, out = run(pp, ["reml", "--input", "@i"], i=doc)
                self.assertEqual(code, 0)
                self.assertAlmostEqual(out["tau"]["estimate"] / u, math.sqrt(3), delta=1e-6)

    def test_no_spread_in_every_unit(self):
        # estimates closer than their errors allow: the REML derivative at tau = 0 is negative (exact fractions), tau = 0
        y, s = [Fraction(v, 100) for v in (100, 102, 98, 101, 100)], [Fraction(v, 100) for v in (10, 20, 25, 15, 20)]
        w = [1 / v ** 2 for v in s]
        mean = sum(a * b for a, b in zip(w, y)) / sum(w)
        slope = (sum((a * (b - mean)) ** 2 for a, b in zip(w, y)) - sum(w) + sum(a * a for a in w) / sum(w)) / 2
        self.assertLess(slope, 0)
        for u in (1.0, 1e-3, 1e-8, 1e-45, 1e6):
            with self.subTest(unit=u):
                doc = {"groups": [{"name": f"g{i}", "estimate": float(a) * u, "se": float(b) * u}
                                  for i, (a, b) in enumerate(zip(y, s))]}
                code, out = run(pp, ["reml", "--input", "@i"], i=doc)
                self.assertEqual((code, out["status"], out["tau"]["estimate"]), (0, "ok", 0.0))
                self.assertAlmostEqual(out["tau"]["boundary"]["gradient_tau2"] * u * u / float(slope), 1.0, delta=1e-9)
                self.assertEqual(out["tau"]["boundary"]["regime"], "strict")

    def test_negative_control_a_tolerance_of_absolute_size(self):
        real = optimize.minimize_scalar

        def coarse(fun, bounds, method, options):
            return real(fun, bounds=bounds, method=method, options={"xatol": 1e-12 * max(1.0, bounds[1])})
        y, s = (1 + (np.array([1.0, 1.3, 0.8, 1.6, 1.1]) - 1) * 0.6) * 1e-6, np.array(self.GROUP_ERRORS) * 1e-6
        good = math.sqrt(pp.reml_tau(y, s)["tau2"])
        with mock.patch.object(optimize, "minimize_scalar", coarse):
            self.assertGreater(abs(math.sqrt(pp.reml_tau(y, s)["tau2"]) / good - 1), 5e-3)


class CovarianceInputs(unittest.TestCase):
    """COVARIANCE-INPUT-CHECK-SCALE: a matrix that is no covariance is refused for errors of any size."""
    UNITS = (1.0, 1e-3, 1e-6, 1e-12, 1e6)

    @staticmethod
    def matrix(kind, u, n=2):
        off = {"good": (0.5, 0.5), "asymmetric": (0.9, -0.9), "impossible": (1.5, 1.5)}[kind]
        m = np.eye(n)
        m[0, 1], m[1, 0] = off
        return (m * u * u).tolist()

    def check(self, module, argv, doc, kinds=("good", "asymmetric")):
        for kind in kinds:
            for u in self.UNITS:
                with self.subTest(kind=kind, unit=u):
                    code, out = run(module, argv, i=doc(self.matrix(kind, u), u))
                    self.assertEqual(code == 0, kind == "good", str(out)[:300])

    def test_split_consistency(self):
        self.check(sc, ["--input", "@i"], lambda c, u: {"splits": [
            {"id": "a", "values": [u, 2 * u], "covariance": c}, {"id": "b", "values": [2 * u, u], "covariance": c}]})

    def test_corrected_yield(self):
        # efficiencies near one half with errors of 1e-2 to 1e-9; also a correlation above one
        for kind in ("good", "asymmetric", "impossible"):
            for u in (1e-2, 1e-4, 1e-6, 1e-9):
                with self.subTest(kind=kind, error=u):
                    doc = {"bins": [{"n_obs": 100, "efficiency": 0.5}, {"n_obs": 80, "efficiency": 0.4}],
                           "efficiency_covariance": self.matrix(kind, u)}
                    code, out = run(ef, ["corrected-yield", "--input", "@i"], i=doc)
                    self.assertEqual(code == 0, kind == "good", str(out)[:300])

    def test_a_small_block_beside_large_errors(self):
        # COVARIANCE-INPUT-SMALL-BLOCK: a correlation of 1.5, or two values for one, whatever the other errors are
        for small in (1e-1, 1e-3, 1e-5, 1e-7, 1e-9):
            for kind in ("good", "asymmetric", "impossible"):
                m = np.eye(3)
                m[1:, 1:] = self.matrix(kind, 1.0)
                m = m * np.outer([0.1, 0.1 * small, 0.1 * small], [0.1, 0.1 * small, 0.1 * small])
                with self.subTest(kind=kind, small=small):
                    doc = {"bins": [{"n_obs": 100, "efficiency": 0.5}, {"n_obs": 80, "efficiency": 0.4}, {"n_obs": 70, "efficiency": 0.3}],
                           "efficiency_covariance": m.tolist()}
                    self.assertEqual(run(ef, ["corrected-yield", "--input", "@i"], i=doc)[0] == 0, kind == "good")
                    doc = {"splits": [{"id": "a", "values": [1.0, small, small], "covariance": m.tolist()},
                                      {"id": "b", "values": [1.1, small, 1.1 * small], "covariance": m.tolist()}]}
                    self.assertEqual(run(sc, ["--input", "@i"], i=doc)[0] == 0, kind == "good")

    def test_pull_covariance(self):
        self.check(osc, ["pull-covariance", "--input", "@i"], lambda c, u: {
            "observed": [u, 2 * u], "prediction": [1.5 * u, 1.5 * u], "stat_covariance": c,
            "shifts": [{"name": "s", "up": [0.1 * u, 0.1 * u]}]})

    def test_state_space(self):
        y = [1.0, 1.2, 0.8, 1.1, 0.9, 1.3, 1.0, 0.7]

        def doc(c, u):
            cov = np.eye(8) * u * u
            cov[:2, :2] = c
            return {"values": [v * u for v in y], "covariance": cov.tolist(), "model": {"level": {"variance": 0.1 * u * u}}}
        # correlated errors are refused in any case (exit 1); a matrix that is no covariance is bad input (exit 2)
        for kind, want in (("good", 1), ("asymmetric", 2)):
            for u in self.UNITS:
                with self.subTest(kind=kind, unit=u):
                    code, out = run(sp, ["smooth", "--input", "@i"], i=doc(self.matrix(kind, u), u))
                    self.assertEqual(code, want, str(out)[:300])

    def test_random_matrices_against_exact_minors(self):
        # a covariance: symmetric with no negative principal minor, decided in exact fractions
        rng, seen = np.random.default_rng(42), {True: 0, False: 0}
        for _ in range(60):
            a, b, c = (Fraction(int(v), 10) for v in rng.integers(-10, 11, 3))
            other = b if rng.uniform() < 0.7 else b + Fraction(int(rng.integers(1, 5)), 10)
            least = min(1 - a * a, 1 - b * b, 1 - c * c, 1 + 2 * a * b * c - a * a - b * b - c * c)
            if least == 0:
                continue                # singular: rounding decides
            want = other == b and least > 0
            seen[want] += 1
            r = np.array([[1, a, b], [a, 1, c], [other, c, 1]], dtype=float)
            size = 10.0 ** rng.uniform(-9, -1.5, 3)
            m = (r * np.outer(size, size)).tolist()
            code, out = run(ef, ["corrected-yield", "--input", "@i"], i={"efficiency_covariance": m, "bins": [
                {"n_obs": 100, "efficiency": 0.5}, {"n_obs": 80, "efficiency": 0.4}, {"n_obs": 70, "efficiency": 0.3}]})
            self.assertEqual(code == 0, want, (r.tolist(), size.tolist(), str(out)[:200]))
            splits = [{"id": k, "values": (np.array([1.0, 2.0, f]) * size).tolist(), "covariance": m} for k, f in (("a", 1.0), ("b", 1.1))]
            code, out = run(sc, ["--input", "@i"], i={"splits": splits})
            self.assertEqual(code == 0, want, (r.tolist(), size.tolist(), str(out)[:200]))
        self.assertGreater(min(seen.values()), 10)


class ConstantRatio(unittest.TestCase):
    """RESONANCE-CONSTANT-RATIO-SCALE: I / S is constant or not, whatever the unit of the coupling."""

    def test_constant_and_not_constant(self):
        b, s = [100.0, 80.0, 60.0, 45.0], np.array([1.0, 4.0, 12.0, 4.0])
        for name, i in (("constant", -0.5 * s), ("varying", np.array([-3.0, -6.0, 4.0, 6.0]))):
            for u in (1.0, 1e-6, 1e-9, 1e-12, 1e-20, 1e6):
                with self.subTest(ratio=name, unit=u), mock.patch.object(rs, "_profiled_inverse_info", lambda *a: 1.0):
                    out = rs.regime({"background": b}, {"signal": (s / u ** 2).tolist(), "interference": (i / u).tolist()}, None)
                    self.assertEqual(out["constant_ratio"], name == "constant")

    UNITS = (1.0, 1e-6, 1e6, 1e-10, 1e-12, 1e-20)

    @staticmethod
    def patterns():
        """200 pairs (signal, interference) of small integers, a third of them proportional."""
        rng = np.random.default_rng(41)
        for k in range(200):
            s = rng.integers(1, 9, 5)
            i = rng.integers(-9, 10, 5)
            if k % 3 == 0:
                s, i = 3 * s, int(rng.integers(-6, 7)) * s
            yield s, i

    def judged(self, s, i, u):
        with mock.patch.object(rs, "_profiled_inverse_info", lambda *a: 1.0):
            return rs.regime({"background": [500.0] * len(s)}, {"signal": (s / u ** 2).tolist(), "interference": (i / u).tolist()},
                             None)["constant_ratio"]

    def test_against_exact_fractions(self):
        # I = r S for every bin, decided with cross products in exact integers
        seen = {True: 0, False: 0}
        for s, i in self.patterns():
            want = all(Fraction(int(i[k]), int(s[k])) == Fraction(int(i[0]), int(s[0])) for k in range(5))
            seen[want] += 1
            for u in self.UNITS:
                self.assertEqual(self.judged(s, i, u), want, (s, i, u))
        self.assertGreater(min(seen.values()), 50)

    def test_against_the_rank_of_both_spectra(self):
        # I is a multiple of S exactly when the two unit vectors span one dimension (NumPy, singular values)
        for s, i in self.patterns():
            rows = [s / np.linalg.norm(s)] + ([i / np.linalg.norm(i)] if np.any(i) else [])
            want = np.linalg.matrix_rank(np.array(rows), tol=1e-7) == 1
            for u in self.UNITS:
                self.assertEqual(self.judged(s, i, u), bool(want), (s, i, u))

    def test_no_closed_form_p_for_a_varying_ratio(self):
        s, i = np.array([1.0, 3.0, 8.0, 15.0, 20.0, 15.0, 8.0, 3.0]), np.array([-2.0, -5.0, -10.0, -20.0, -5.0, 10.0, 20.0, 10.0])
        for u in (1.0, 1e-10, 1e-12):
            for kind, inter, want in (("varying", i, 3), ("constant", -2.0 * s, 0)):
                with self.subTest(unit=u, kind=kind):
                    doc = {"background": [100.0] * 8, "observed": [100, 98, 95, 90, 102, 110, 115, 103], "signal": (s / u ** 2).tolist(),
                           "interference": (inter / u).tolist(), "g_range": [-4.0 * u, 4.0 * u]}
                    code, out = run(rs, ["interference-test", "--asymptotic", "--input", "@i"], i=doc)
                    self.assertEqual((code, "asymptotic_p" in out["points"][0]), (want, want == 0))

    def test_a_rounding_of_zero_is_constant(self):
        s = np.array([1.0, 4.0, 12.0, 4.0])
        for u in self.UNITS:
            self.assertTrue(self.judged(s, 1e-17 * np.array([1.0, -2.0, 0.5, 3.0]), u))

    def test_negative_control_an_absolute_tolerance_calls_all_of_them_constant(self):
        wrong = sum(max(abs(i / s - i[0] / s[0])) / 1e12 <= 1e-9 and np.linalg.matrix_rank(np.array([s, i])) > 1
                    for s, i in self.patterns())
        self.assertGreater(wrong, 100)


class PropagationFitUnits(unittest.TestCase):
    """PROPAGATION-FIT-AXIS-UNIT: a diffusion coefficient near 3e28 cm^2/s on a linear axis (the default scale)."""
    X = np.geomspace(2, 200, 12)
    UNITS = (1.0, 1e2, 1e4, 1e6, 1e28, 1e-3, 1e-4)

    @staticmethod
    def flux(d0, slope, x):
        return (x / 10.0) ** -slope / (1 + d0)

    @staticmethod
    def plane(d0, slope, x):
        return d0 + slope * x

    def fitted(self, unit, function, y, error, truth):
        model = object.__new__(pf.Model)
        model.params = {"D0": {"start": 1.05 * truth[0] * unit, "scale": "linear", "step": None, "prior": None},
                        "slope": {"start": truth[1] + 0.05, "scale": "linear", "step": None, "prior": None}}
        model.domain = {"D0": {"min": 1.0 * unit, "max": 8.0 * unit}, "slope": {"min": 0.2, "max": 0.9}}
        model.nuisances, model.n_nu, model.channels, model.mult_of_channel = [], 0, ["a"], {}
        model.assign = np.zeros((1, 0))
        model.datasets = [types.SimpleNamespace(name="d", y=y, chol=np.diag(error))]
        model.ev = types.SimpleNamespace(components=lambda v: {"d": function(v["D0"] / unit, v["slope"], self.X)[None, :]},
                                         barrier=lambda *_: None)
        return pf.fit_family(model, {"name": "f", "free": ["D0", "slope"]},
                             {"max_iterations": 100, "max_restarts": 2, "seed": 0}, {})

    def compare(self, fit, unit, want, cov, chi2):
        sigma = np.sqrt(np.diag(cov))
        self.assertEqual((fit["status"], fit["dof"]), ("converged", 10))
        self.assertAlmostEqual(fit["chi2"], chi2, delta=1e-4)
        got = fit["_internal"]["cov_full"] / np.outer([unit, 1.0], [unit, 1.0])
        for k, scale in enumerate((unit, 1.0)):
            self.assertAlmostEqual(fit["parameters"][k]["best_fit"] / scale, want[k], delta=0.005 * sigma[k])
        np.testing.assert_allclose(got / np.outer(sigma, sigma), cov / np.outer(sigma, sigma), atol=5e-3)
        self.assertAlmostEqual(fit["parameters"][1]["sigma_coordinate"] / sigma[1], 1.0, delta=5e-3)

    def test_against_scipy(self):
        exact = self.flux(3.0, 0.5, self.X)
        y, error = exact * (1 + 0.01 * np.random.default_rng(4).standard_normal(12)), 0.01 * exact
        want, cov = optimize.curve_fit(lambda x, a, b: self.flux(a, b, x), self.X, y, [3, 0.5], sigma=error,
                                       absolute_sigma=True, xtol=1e-14, ftol=1e-14)
        chi2 = float(np.sum(((y - self.flux(*want, self.X)) / error) ** 2))
        for u in self.UNITS:
            with self.subTest(unit=u):
                self.compare(self.fitted(u, self.flux, y, error, (3.0, 0.5)), u, want, cov, chi2)

    def test_a_linear_model_against_exact_least_squares(self):
        # y = D0 + slope x with integer weights: normal equations in exact arithmetic (SymPy)
        import sympy
        x = [sympy.Rational(str(float(v))) for v in self.X]
        noise = [3, -2, 1, 0, -1, 2, -3, 1, 2, -1, 0, -2]
        y = [3 + v / 2 + sympy.Rational(k, 100) for v, k in zip(x, noise)]
        a = sympy.Matrix([[1, v] for v in x]) * 100
        b = sympy.Matrix(y) * 100
        cov = (a.T * a).inv()
        want = cov * a.T * b
        chi2 = float(((b - a * want).T * (b - a * want))[0])
        for u in self.UNITS:
            with self.subTest(unit=u):
                fit = self.fitted(u, self.plane, np.array([float(v) for v in y]), np.full(12, 0.01), (3.0, 0.5))
                self.compare(fit, u, [float(v) for v in want], np.array(cov.tolist(), float), chi2)

    def test_an_exact_degeneracy_is_still_held(self):
        # only D0 slope enters: one combination is measured, 12 - 1 degrees of freedom in every unit
        def product(d0, slope, x):
            return d0 * slope * x ** 0.5
        y = product(3.0, 0.5, self.X)
        for u in (1.0, 1e28, 1e4):
            with self.subTest(unit=u):
                fit = self.fitted(u, product, y, 0.01 * y, (3.0, 0.5))
                self.assertEqual((fit["dof"], len(fit["convergence"]["held"])), (11, 1))

    def test_negative_control_without_units_a_parameter_is_lost(self):
        exact = self.flux(3.0, 0.5, self.X)
        with mock.patch.object(pf, "_in_units", lambda F, widths: (F, np.ones(len(F)))):
            fit = self.fitted(1e28, self.flux, exact, 0.01 * exact, (3.0, 0.5))
        self.assertEqual((fit["status"], fit["dof"]), ("converged", 11))


class PropagationToysUnits(unittest.TestCase):
    """PROPAGATION-TOYS-AXIS-UNIT: the toy study with D0 on a linear axis. For a prediction linear in the parameters
    delta chi2 of a fixed parameter is ((estimate - truth) / sigma)^2 of the weighted least-squares estimate, exactly."""
    X = np.geomspace(2, 200, 12)
    ERROR = 0.01 * np.geomspace(2, 200, 12) ** 0.5

    def model(self, unit):
        fits = PropagationFitUnits("test_against_scipy")
        with mock.patch.object(pf, "fit_family", lambda model, *_: model):
            model = fits.fitted(unit, fits.plane, np.zeros(12), self.ERROR, (3.0, 0.5))
        model.datasets[0].cov, model.datasets[0].sigma = np.diag(self.ERROR ** 2), self.ERROR
        return model

    def toys(self, unit, kind="tensor", n=60):
        family = {"name": "f", "free": ["D0", "slope"]}
        study = {"n": n, "seed": 5, "test": ["D0", "slope", "flattest"]}
        response = {"kind": kind, "nodes": 3, "half_width_sigma": 6.0, "validation_points": 3, "tolerance_sigma": 0.01}
        return pf.run_toys(self.model(unit), family, {"D0": 3.0 * unit, "slope": 0.5}, study, response,
                           {"max_iterations": 100, "max_restarts": 2, "seed": 0}, {})

    def exact(self, n=60):
        """delta chi2 of D0 and of slope for the same toys, from the normal equations."""
        from core.stats.toy_ensemble import toy_seed
        a = np.array([np.ones(12), self.X]).T / self.ERROR[:, None]
        cov = np.linalg.inv(a.T @ a)
        rows = []
        for i in range(n):
            noise = np.random.default_rng(toy_seed(5, i)).normal(size=12)
            rows.append((cov @ a.T @ noise) ** 2 / np.diag(cov))
        return np.array(rows)

    def test_against_weighted_least_squares(self):
        want = self.exact()
        for kind in ("tensor", "provider"):
            for u in (1.0, 1e28, 1e4, 1e-4):
                with self.subTest(unit=u, kind=kind):
                    out = self.toys(u, kind)
                    self.assertEqual((out["status"], out["failed"]), ("ok", 0))
                    got = np.array([[r["delta_chi2"]["D0"], r["delta_chi2"]["slope"]] for r in out["rows"]])
                    np.testing.assert_allclose(got, want, atol=2e-4)

    def test_the_flattest_direction_is_a_chi_square_of_one_degree(self):
        # in the model linear in the parameters every fixed projection gives chi2 with one degree of freedom
        for u in (1e28, 1e4):
            with self.subTest(unit=u):
                out = self.toys(u, "provider", 200)
                self.assertEqual(out["status"], "ok")
                values = np.array([r["delta_chi2"]["flattest"] for r in out["rows"]])
                self.assertAlmostEqual(float(values.mean()), 1.0, delta=4 * np.sqrt(2 / 200))

    def test_negative_control_without_the_view_the_toys_stop(self):
        start = pf.SurrogateFit.__init__

        def without(self, *args, **kwargs):
            start(self, *args, **kwargs)
            self.view = None
        with mock.patch.object(pf.SurrogateFit, "__init__", without):
            try:
                status = self.toys(1e28, "provider")["status"]
            except pf.FitRefused:
                status = "refused"
        self.assertNotEqual(status, "ok")


class PropagationVerdictSteps(unittest.TestCase):
    """PROPAGATION-VERDICT-STEP: precise points, or a narrow axis: the step 1e-4 is longer than the error."""
    WIDTHS = (0.051, 0.06, 0.08, 0.1, 0.3, 7.0)

    def test_against_scipy(self):
        fits = PropagationFitUnits("test_against_scipy")
        for case in range(6):
            rng = np.random.default_rng([12, case])
            truth = (rng.uniform(2, 5), rng.uniform(0.35, 0.7))
            rel = (1e-2, 1e-3, 1e-4)[case % 3]
            exact = fits.flux(*truth, fits.X)
            y, error = exact * (1 + rel * rng.standard_normal(12)), rel * exact
            want, cov = optimize.curve_fit(lambda x, a, b: fits.flux(a, b, x), fits.X, y, truth, sigma=error,
                                           absolute_sigma=True, xtol=1e-14, ftol=1e-14)
            chi2 = float(np.sum(((y - fits.flux(*want, fits.X)) / error) ** 2))
            for width in self.WIDTHS:
                with self.subTest(case=case, width=width):
                    fits.compare(fits.fitted(width / 7, fits.flux, y, error, truth), width / 7, want, cov, chi2)

    def test_a_point_that_is_not_the_minimum_still_fails(self):
        # the verdict with the short step: 0.5 sigma beside the minimum is refused, the minimum is accepted
        curvature = 1e10
        jac = np.array([[np.sqrt(curvature)]])
        steps = pf._verdict_steps(None, jac, [0.3], [0.0], [1.0])
        self.assertAlmostEqual(steps[0], 0.02 / np.sqrt(curvature), delta=1e-12)
        for shift, status in ((0.0, "converged"), (0.5, "failed")):
            verdict = pf._verdict(lambda t: 0.5 * curvature * (t[0] - 0.3) ** 2, [0.3 + shift / np.sqrt(curvature)],
                                  [(0.0, 1.0)], set(), steps)
            self.assertEqual(verdict["status"], status)

    def test_stated_steps_stay_and_no_step_reaches_a_bound(self):
        jac = np.array([[1e5, 1e5, 1e-3, 1e5]])
        steps = pf._verdict_steps([1e-3, None, None, None], jac, [0.5, 0.5, 0.5, 1e-7], [0.0] * 4, [1.0] * 4)
        for got, want in zip(steps, (1e-3, 2e-7, 1e-2, 5e-8)):
            self.assertAlmostEqual(got / want, 1.0, delta=1e-9)


class PropagationOrdinaryAxis(unittest.TestCase):
    """PROPAGATION-FIT-AXIS-UNIT, second part: a potential in MV on an axis from 0 to 1000, which had kept its unit."""
    X = np.geomspace(20.0, 2000.0, 30)
    DOMAINS = ((1.0, 1.0), (1e3, 1.0), (1e3, 1.5), (1e3, 0.9), (1e2, 1.0), (1e4, 1.0), (1e-3, 1.0))

    def fitted(self, unit, width, function, y, error, truth):
        model = object.__new__(pf.Model)
        model.params = {"phi": {"start": 1.1 * truth[0] * unit, "scale": "linear", "step": None, "prior": None},
                        "slope": {"start": truth[1] + 0.05, "scale": "linear", "step": None, "prior": None}}
        model.domain = {"phi": {"min": 0.0, "max": width * unit}, "slope": {"min": 2.0, "max": 3.5}}
        model.nuisances, model.n_nu, model.channels, model.mult_of_channel = [], 0, ["a"], {}
        model.assign = np.zeros((1, 0))
        model.datasets = [types.SimpleNamespace(name="d", y=y, chol=np.diag(error))]
        model.ev = types.SimpleNamespace(components=lambda v: {"d": function(v["phi"] / unit, v["slope"], self.X)[None, :]},
                                         barrier=lambda *_: None)
        return pf.fit_family(model, {"name": "f", "free": ["phi", "slope"]}, {"max_iterations": 100, "max_restarts": 2, "seed": 0}, {})

    @staticmethod
    def flux(phi, slope, x):
        return np.exp(-phi / x) * (x / 10.0) ** -slope

    @staticmethod
    def plane(phi, slope, x):
        return 3.0 - phi / x + slope * x / 100.0

    def compare(self, function, y, error, want, cov, truth):
        sigma = np.sqrt(np.diag(cov))
        for unit, width in self.DOMAINS:
            with self.subTest(unit=unit, width=width):
                fit = self.fitted(unit, width, function, y, error, truth)
                self.assertEqual((fit["status"], fit["dof"]), ("converged", 28))
                for k, scale in enumerate((unit, 1.0)):
                    got = fit["parameters"][k]
                    self.assertIsNotNone(got["sigma_coordinate"])
                    self.assertAlmostEqual(got["best_fit"] / scale, want[k], delta=0.005 * sigma[k])
                    self.assertAlmostEqual(got["sigma_coordinate"] / scale / sigma[k], 1.0, delta=5e-3)

    def test_against_scipy(self):
        exact = self.flux(0.5, 2.7, self.X)
        y, error = exact * (1 + 0.002 * np.random.default_rng(6).standard_normal(30)), 0.002 * exact
        want, cov = optimize.curve_fit(lambda x, a, b: self.flux(a, b, x), self.X, y, [0.5, 2.7], sigma=error,
                                       absolute_sigma=True, xtol=1e-14, ftol=1e-14)
        self.compare(self.flux, y, error, want, cov, (0.5, 2.7))

    def test_a_linear_model_against_exact_fractions(self):
        # y = 3 - phi / x + slope x / 100 with equal errors: normal equations in exact fractions
        x = [Fraction(float(v)) for v in self.X]
        noise = np.random.default_rng(7).integers(-20, 21, 30)
        size = Fraction(1, 100)
        rows = [(-1 / v, v / 100) for v in x]
        y = [3 + Fraction(1, 2) * a + Fraction(27, 10) * b + int(k) * size / 20 for (a, b), k in zip(rows, noise)]
        s = [[sum(r[i] * r[j] for r in rows) for j in range(2)] for i in range(2)]
        t = [sum(r[i] * (v - 3) for r, v in zip(rows, y)) for i in range(2)]
        det = s[0][0] * s[1][1] - s[0][1] ** 2
        want = [float((s[1][1] * t[0] - s[0][1] * t[1]) / det), float((s[0][0] * t[1] - s[0][1] * t[0]) / det)]
        cov = np.diag([float(s[1][1] / det * size ** 2), float(s[0][0] / det * size ** 2)])
        self.compare(self.plane, np.array([float(v) for v in y]), np.full(30, 0.01), want, cov, (0.5, 2.7))

    def test_negative_control_in_the_units_of_the_user(self):
        y = self.flux(0.5, 2.7, self.X)
        with mock.patch.object(pf, "_in_units", lambda F, widths: (F, np.ones(len(F)))):
            fit = self.fitted(1e3, 1.0, self.flux, y, 0.002 * y, (0.5, 2.7))
        self.assertTrue(fit["dof"] != 28 or fit["parameters"][0]["sigma_coordinate"] is None)


if __name__ == "__main__":
    unittest.main()
