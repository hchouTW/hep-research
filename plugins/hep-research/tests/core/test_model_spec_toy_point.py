"""The nuisance point at which the built-in binned-poisson model generates conditional toys (sci-fix
MODEL-SPEC-TOY-POINT-STEP): a free background factor f of a large simulated yield, fixed by a control count. The factor is
a small number known to a few per mille of the fitter's fixed step 1e-4, which then stopped beside the minimum or failed.

The expected point is the positive root of a quadratic: Y (1 + c) = n Y / (mu S + Y f) + m / f."""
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
from tests.core.test_bounded_minimum_step import fixed_step_minimum  # noqa: E402

try:
    from scipy import optimize, stats
except ImportError:
    optimize = stats = None
try:
    import sympy
except ImportError:
    sympy = None

# n in the signal region, m in the control region, signal yield S, simulated yield Y (the control has 3 Y), mu, start of f
CASES = ((3700, 9492, 536.0, 4133759.0, 0.555, 0.00061), (7000, 18600, 800.0, 3700000.0, 0.678, 0.0021),
         (90000, 240000, 10000.0, 100000000.0, 1.2, 0.0011))
ORDINARY = (60, 150, 10.0, 50.0, 1.0, 1.1)


def card(case, lower=0.0):
    n, m, signal, simulated, _, start = case
    factor = [{"type": "free-normalization", "parameter": "f"}]
    return ms.from_document({
        "channels": [{"name": "SR", "role": "signal-region", "observed": [n]},
                     {"name": "CR", "role": "control-region", "observed": [m]}],
        "samples": [{"name": "s", "channel": "SR", "yields": [signal], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                    {"name": "b", "channel": "SR", "yields": [simulated], "modifiers": factor},
                    {"name": "c", "channel": "CR", "yields": [3.0 * simulated], "modifiers": factor}],
        "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": 0.0},
                       {"name": "f", "role": "nuisance", "init": max(start, lower), "lower": lower}], "constraints": []})


def point(case, lower=0.0):
    """The background factor at which the toys of the case are generated."""
    toys = card(case, lower).toy_generator("conditional-fixed-aux", [case[4], case[5]], None)
    return toys(random.Random(1), 0).theta_gen[1]


def width(case, f):
    n, m, signal, simulated, mu, _ = case
    return 1.0 / math.sqrt(n * simulated ** 2 / (mu * signal + simulated * f) ** 2 + m / f ** 2)


def closed_form(case):
    n, m, signal, simulated, mu, _ = case
    a, b, c = 4.0 * simulated ** 2, simulated * (4.0 * mu * signal - n - m), -m * mu * signal
    return 2.0 * -c / (b + math.sqrt(b * b - 4.0 * a * c)) if b > 0 else (math.sqrt(b * b - 4.0 * a * c) - b) / (2.0 * a)


def own_unit(f, x, free, unit=None):
    return [max(1.0, abs(x[i])) for i in free] if unit is None else list(unit)


class ToyPoint(unittest.TestCase):
    def check(self, expected, tol=0.01):
        """tol in conditional standard deviations of the factor."""
        for case in CASES:
            with self.subTest(case):
                try:
                    got = point(case)
                except Exception as exc:
                    self.fail(f"no toys: {exc}")
                self.assertLess(abs(got - expected(case)) / width(case, expected(case)), tol)

    def test_against_the_closed_form(self):
        self.check(closed_form, 1e-3)

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_against_scipy_densities(self):
        """Oracle (third party): scipy.stats' Poisson densities of the two counts, minimized over ln f by scipy.optimize."""
        def expected(case):
            n, m, signal, simulated, mu, start = case

            def nll(u):
                f = math.exp(u)
                return -stats.poisson.logpmf(n, mu * signal + simulated * f) - stats.poisson.logpmf(m, 3.0 * simulated * f)
            return math.exp(optimize.minimize_scalar(nll, bounds=(math.log(start) - 2.0, math.log(start) + 2.0),
                                                     method="bounded", options={"xatol": 1e-9}).x)
        self.check(expected)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_against_the_root_sympy_finds(self):
        """Oracle (third party): the root SymPy solves from its own derivative of the two Poisson log densities."""
        n, m, f, simulated, signal = sympy.symbols("n m f Y S", positive=True)
        mean = signal + simulated * f
        rise = mean - n * sympy.log(mean) + 3 * simulated * f - m * sympy.log(3 * simulated * f)
        roots = sympy.solve(sympy.numer(sympy.together(sympy.diff(rise, f))), f)

        def expected(case):
            put = {n: case[0], m: case[1], simulated: sympy.Rational(case[3]),
                   signal: sympy.Rational(str(case[2])) * sympy.Rational(str(case[4]))}
            positive = [v for v in (root.subs(put).evalf(30) for root in roots) if v > 0]
            self.assertEqual(len(positive), 1)
            return float(positive[0])
        self.check(expected)

    def test_the_point_does_not_depend_on_the_unit_of_the_factor(self):
        def in_natural_unit(case):         # the same model with the simulated yield 1e-4 times, the factor 1e4 times as large
            n, m, signal, simulated, mu, start = case
            return point((n, m, signal, 1e-4 * simulated, mu, 1e4 * start)) / 1e4
        self.check(in_natural_unit, 1e-3)

    def test_a_factor_on_its_bound(self):
        for case in CASES:
            for distance in (0.01, 0.3, 0.7, 3.0):         # the declared value itself, not one rounded twice
                with self.subTest(case=case, distance=distance):
                    bound = closed_form(case) + distance * width(case, closed_form(case))
                    self.assertEqual(point(case, bound), bound)

    def test_a_bound_beside_the_minimum_does_not_hold_the_point(self):
        """Also when the value given for the factor lies outside its bounds (the first case)."""
        for case in CASES:
            exact = closed_form(case)
            for distance in (0.5, 0.01, 0.002):
                with self.subTest(case=case, distance=distance):
                    self.assertLess(abs(point(case, exact - distance * width(case, exact)) - exact) / width(case, exact), 1e-3)

    def test_negative_control_step_in_the_own_unit(self):
        def in_own_unit(f, x0, lower=None, upper=None):
            r = fd.newton_fit(f, x0)
            if not r.ok:
                r.x, r.status = fd.bounded_minimum(f, x0, list(zip(lower, upper))), "converged"
            return r
        with mock.patch.object(fd, "resolved_fit", in_own_unit, create=True):
            for case in CASES:
                with self.subTest(case):
                    try:
                        off = abs(point(case) - closed_form(case)) / width(case, closed_form(case))
                    except Exception:
                        off = math.inf
                    self.assertGreater(off, 0.05)

    def test_an_ordinary_point_keeps_its_value(self):
        got = point(ORDINARY)
        self.assertLess(abs(got / closed_form(ORDINARY) - 1.0), 1e-7)
        with mock.patch.object(fd, "resolved_fit", lambda f, x0, *_: fd.newton_fit(f, x0)):
            self.assertEqual(point(ORDINARY), got)


if __name__ == "__main__":
    unittest.main()
