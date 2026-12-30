"""fit_diagnostics.bounded_minimum for parameters that are small in their own unit (sci-fix BOUNDED-MINIMUM-FIXED-STEP), and
the toy generation point of the built-in binned-poisson model that is taken from it. Its steps were 1e-4 max(1, |x|): for the
factors of large simulated yields it accepted a point several standard deviations beside the minimum, or failed.

The example has two free background factors: f0 on the yields Y0 (1, 3, a), f1 on Y1 (1, b, 2) in three channels."""
import math
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import fit_diagnostics as fd  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402

try:
    import numpy as np
    from scipy import optimize
except ImportError:
    np = None
try:
    import sympy
except ImportError:
    sympy = None

# simulated yields, counts, signal in the first channel, (a, b); at the starts f = 1 the prediction is 1e2 to 1e4 times too large
CASES = (((25335252.0, 264697.0), (11153, 26536, 5461), 843.6, (0.268, 0.249)),
         ((2088300.0, 128.5), (120, 135, 143), 10.0, (0.1, 0.15)),
         ((1096675.0, 85.17), (360, 896, 6), 60.0, (0.1, 0.15)))
ORDINARY = ((50.0, 40.0), (100, 160, 88), 10.0, (0.1, 0.15))


def fixed_step_minimum(f, x0, bounds) -> list:
    """bounded_minimum before the fix: steps of 1e-4 max(1, |x|) throughout."""
    k = len(bounds)
    lo = [-math.inf if b[0] is None else float(b[0]) for b in bounds]
    hi = [math.inf if b[1] is None else float(b[1]) for b in bounds]

    def clip(z, low, high):
        return [min(max(v, a), b) for v, a, b in zip(z, low, high)]

    def value(z):
        v = f(list(z))
        return v if math.isfinite(v) else math.inf

    x = clip([float(v) for v in x0], lo, hi)
    fx, edm = value(x), math.inf
    for _ in range(200):
        h = [min(1e-4 * max(1.0, abs(v)), (b - a) / 8) for v, a, b in zip(x, lo, hi)]
        c = clip(x, [a + 2 * d for a, d in zip(lo, h)], [b - 2 * d for b, d in zip(hi, h)])   # differences stay inside

        def at(*shifts, _c=c, _h=h):
            z = list(_c)
            for i, sign in shifts:
                z[i] += sign * _h[i]
            return value(z)
        fc, up, down = at(), [at((i, 1)) for i in range(k)], [at((i, -1)) for i in range(k)]
        if not all(math.isfinite(v) for v in [fc, *up, *down]):
            break
        hess = [[0.0] * k for _ in range(k)]
        for i in range(k):
            hess[i][i] = (up[i] - 2 * fc + down[i]) / h[i] ** 2
            for j in range(i):
                hess[i][j] = hess[j][i] = (at((i, 1), (j, 1)) - at((i, 1), (j, -1)) - at((i, -1), (j, 1))
                                           + at((i, -1), (j, -1))) / (4 * h[i] * h[j])
        if not all(math.isfinite(v) for row in hess for v in row):
            break
        g = [(up[i] - down[i]) / (2 * h[i]) + math.fsum(hess[i][j] * (x[j] - c[j]) for j in range(k)) for i in range(k)]
        move = [i for i in range(k) if not (up[i] == fc == down[i] or (x[i] <= lo[i] and g[i] >= 0)
                                            or (x[i] >= hi[i] and g[i] <= 0))]
        if not move:
            if math.isfinite(fx):
                return x
            break
        w, u = fd.jacobi_eigh([[hess[i][j] for j in move] for i in move])
        floor = 1e-10 * max(1.0, max(abs(v) for v in w))
        along = [math.fsum(u[a][m] * g[i] for a, i in enumerate(move)) / max(abs(w[m]), floor) for m in range(len(w))]
        step = [0.0] * k
        for a, i in enumerate(move):
            step[i] = -math.fsum(u[a][m] * along[m] for m in range(len(w)))
        edm, t, trial, f_trial = -0.5 * math.fsum(gv * sv for gv, sv in zip(g, step)), 1.0, x, math.inf
        while t > 1e-12:
            trial = clip([v + t * sv for v, sv in zip(x, step)], lo, hi)
            f_trial = value(trial)
            if f_trial < fx:
                break
            t /= 2
        if not f_trial < fx:
            if edm <= fd.EDM_TOL and math.isfinite(fx):
                return x
            break
        x, fx = trial, f_trial
        if edm <= 1e-10:
            return x
    raise fd.FitError(f"the fit within the bounds did not converge (expected decrease {edm:.2g})")


def channels(case):
    (y0, y1), _, _, (a, b) = case
    return ((y0, y1), (3.0 * y0, b * y1), (a * y0, 2.0 * y1))


def nll(case, factors):
    total = 0.0
    for n, row, s in zip(case[1], channels(case), (case[2], 0.0, 0.0)):
        mean = s + row[0] * factors[0] + row[1] * factors[1]
        if mean <= 0.0:
            return math.inf
        total += mean - n - n * math.log(mean / n)
    return total


def widths(case, factors):
    """The standard deviation of each factor with the other held."""
    info = [0.0, 0.0]
    for n, row, s in zip(case[1], channels(case), (case[2], 0.0, 0.0)):
        mean = s + row[0] * factors[0] + row[1] * factors[1]
        info = [v + n * (y / mean) ** 2 for v, y in zip(info, row)]
    return [1.0 / math.sqrt(v) for v in info]


def toy_point(case):
    names = ("SR", "C1", "C2")
    samples = [{"name": "s", "channel": "SR", "yields": [case[2]], "modifiers": [{"type": "poi", "parameter": "mu"}]}]
    samples += [{"name": f"{c}{j}", "channel": c, "yields": [row[j]],
                 "modifiers": [{"type": "free-normalization", "parameter": f"f{j}"}]}
                for c, row in zip(names, channels(case)) for j in (0, 1)]
    doc = {"channels": [{"name": c, "role": "signal-region" if c == "SR" else "control-region", "observed": [n]}
                        for c, n in zip(names, case[1])], "samples": samples,
           "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0}]
           + [{"name": f"f{j}", "role": "nuisance", "init": 1.0, "lower": 0.0} for j in (0, 1)], "constraints": []}
    toys = ms.from_document(doc).toy_generator("conditional-fixed-aux", [1.0, 1.0, 1.0], None)
    return toys(random.Random(1), 0).theta_gen[1:]


def direct(case):
    return fd.bounded_minimum(lambda x: nll(case, x), [1.0, 1.0], [(0.0, None), (0.0, None)])


class SmallParameters(unittest.TestCase):
    def check(self, expected, tol=1e-3):
        for case in CASES:
            want = expected(case)
            for source in (direct, toy_point):
                with self.subTest(case=case, source=source.__name__):
                    try:
                        got = source(case)
                    except Exception as exc:  # EnsembleError or FitError: no point at all
                        self.fail(str(exc))
                    self.assertLess(max(abs(g - v) / w for g, v, w in zip(got, want, widths(case, want))), tol)

    @unittest.skipIf(np is None, "needs numpy and scipy")
    def test_against_scipy_in_events(self):
        """Oracle (third party): scipy.optimize (L-BFGS-B with exact derivatives) in units of the errors of the event numbers."""
        def expected(case):
            size = np.array(widths(case, [n / y for n, y in zip((case[1][1] / 3.0, case[1][2] / 2.0), case[0])]))
            rows, n, s = np.array(channels(case)), np.array(case[1], float), np.array([case[2], 0.0, 0.0])

            def value(u):
                mean = rows @ (u * size) + s
                return float(np.sum(mean - n * np.log(mean / n) - n)), (rows.T @ (1.0 - n / mean)) * size
            start = np.array([case[1][1] / 3.0, case[1][2] / 2.0]) / case[0] / size
            best = optimize.minimize(value, start, jac=True, method="L-BFGS-B", bounds=[(0.0, None)] * 2,
                                     options={"ftol": 1e-15, "gtol": 1e-9})
            return best.x * size
        self.check(expected)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_against_sympy(self):
        """Oracle (symbolic): the stationary point from SymPy's own derivatives to 30 digits, or the bound f1 = 0 when it is outside."""
        def expected(case):
            f = sympy.symbols("f0 f1", positive=True)
            total = 0
            for n, row, s in zip(case[1], channels(case), (case[2], 0.0, 0.0)):
                mean = sympy.Float(s, 40) + sympy.Float(row[0] / case[0][0], 40) * f[0] + sympy.Float(row[1] / case[0][1], 40) * f[1]
                total += mean - n * sympy.log(mean)
            start = (case[1][1] / 3.0, case[1][2] / 2.0)
            top = sympy.nsolve([sympy.diff(total, v) for v in f], f, start, prec=30)
            if min(top) > 0:
                return [float(v) / y for v, y in zip(top, case[0])]
            edge = [v for v in sympy.Poly(sympy.numer(sympy.together(sympy.diff(total.subs(f[1], 0), f[0]))), f[0]).nroots(30)
                    if sympy.im(v) == 0 and v > 0]
            return [float(edge[0]) / case[0][0], 0.0]
        self.check(expected)

    def test_the_minimum_follows_the_unit(self):
        """Invariance: the minimum of f(k x) is the minimum of f divided by k."""
        for k in (1e-3, 1.0, 1e4, 1e7):
            with self.subTest(k):
                try:
                    got = fd.bounded_minimum(lambda x, _k=k: nll(ORDINARY, [v * _k for v in x]), [1.0 / k, 1.0 / k], [(0.0, None)] * 2)
                except fd.FitError as exc:
                    self.fail(str(exc))
                want = direct(ORDINARY)
                self.assertLess(max(abs(g * k - v) / w for g, v, w in zip(got, want, widths(ORDINARY, want))), 1e-4)

    def test_negative_control_fixed_step(self):
        """The previous function gives a wrong point, or none, for every example."""
        def fixed_step_fit(f, x0, lower, upper):
            return fd.FitResult(fixed_step_minimum(f, x0, list(zip(lower, upper))), 0.0, "converged")
        with mock.patch.object(fd, "resolved_fit", fixed_step_fit):
            for case in CASES:
                with self.subTest(case):
                    try:
                        point = toy_point(case)
                    except Exception:
                        continue
                    best = nll(case, [max(v, 0.0) for v in point])
                    self.assertGreater(best - nll(case, direct_reference(case)), 1e-3)


def direct_reference(case):
    """The minimum by alternating exact one-dimensional roots (coordinate descent), without the module."""
    point = [case[1][1] / 3.0 / case[0][0], case[1][2] / 2.0 / case[0][1]]
    for _ in range(400):
        for j in (0, 1):
            low, high = 0.0, 1e3 * max(point[j], 1.0 / case[0][j])
            for _ in range(80):
                mid = 0.5 * (low + high)
                point[j] = mid
                slope = sum(row[j] * (1.0 - n / (s + row[0] * point[0] + row[1] * point[1]))
                            for n, row, s in zip(case[1], channels(case), (case[2], 0.0, 0.0)))
                low, high = (low, mid) if slope > 0.0 else (mid, high)
    return point


if __name__ == "__main__":
    unittest.main()
