"""propagation_fit.profile_interval far from the best fit (sci-fix PROPAGATION-PROFILE-BOUND-NOT-REACHED). The scan stopped
after 12 doublings of its step and then reported the domain bound as an end without a crossing, though it had not evaluated
it. One datum D +- 1 = s e with a factor e = E +- W: minimized over e, delta chi2(s) = (s E - D)^2 / (1 + s^2 W^2), so the
ends are the roots of s^2 (E^2 - W^2) - 2 s D E + D^2 - 1 = 0, far out when W is close to E."""
import importlib.util
import math
import sys
import types
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))

try:
    import numpy as np
    from scipy import optimize, stats
except ImportError:
    np = optimize = stats = None
try:
    import sympy
except ImportError:
    sympy = None

# D, E, W, sigma of s that starts the scan
CASES = ((100.0, 0.5, 0.4999, 199.96), (10000.0, 0.5, 0.4999, 19996.0), (300.0, 0.8, 0.79995, 374.98))
NEAR = (100.0, 0.5, 0.05, 20.0)
FAR_BOUND = 1e12
TOL = 1e-4


def load():
    path = PLUGIN / "skills" / "hep-statistics" / "scripts" / "propagation_fit.py"
    spec = importlib.util.spec_from_file_location("propagation_fit_profile_bound", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def closed_form(case):
    datum, e, w = case[:3]
    a, b, c = e * e - w * w, datum * e, datum * datum - 1.0
    return (b + math.sqrt(b * b - a * c)) / a


@unittest.skipIf(optimize is None, "needs scipy")
class ProfileBound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load()

    def ends(self, case, bound=FAR_BOUND, sign=1.0):
        """The interval of s; with sign -1 the datum is negative and the far end is the lower one."""
        datum, e, w, sigma = case
        seen = []

        def profiled(t):
            seen.append(sign * float(t[0]))
            return np.array([t[0] * t[1] - sign * datum]), np.zeros(0)
        model = types.SimpleNamespace(
            n_nu=0, ev=types.SimpleNamespace(components=lambda v: v), steps=lambda names: None,
            values=lambda names, scales, t, fixed: t, profiled=profiled,
            prior_residuals=lambda names, scales, t: np.array([(t[1] - e) / w]))
        limits = (0.0, bound) if sign > 0 else (-bound, 0.0)
        fit = {"chi2": 0.0, "parameters": [{"sigma_coordinate": sigma, "fit_coordinate": "s"}, {}],
               "_internal": {"names": ["s", "e"], "scales": ["linear", "linear"], "bounds": [limits, (1e-12, 1.0)],
                             "t_hat": [sign * datum / e, e], "fixed": {}}}
        out = self.tool.profile_interval(model, fit, "s", {"max_iterations": 200})
        return out["upper" if sign > 0 else "lower"], max(seen)

    def far_ends(self, expected):
        for sign in (1.0, -1.0):
            for case in CASES:
                with self.subTest(case=case, sign=sign):
                    end = self.ends(case, sign=sign)[0]
                    self.assertEqual(end["kind"], "crossing")
                    self.assertLess(abs(sign * end["value"] / expected(case) - 1.0), TOL)

    def test_far_ends_against_the_closed_form(self):
        self.far_ends(closed_form)

    def test_far_ends_against_scipy(self):
        """Oracle (third party): scipy.stats.chi2, scipy.optimize.minimize_scalar over e and brentq over ln s."""
        def expected(case):
            datum, e, w = case[:3]

            def excess(u):
                s = math.exp(u)
                low = optimize.minimize_scalar(lambda v: (s * v - datum) ** 2 + ((v - e) / w) ** 2,
                                               bounds=(max(1e-12, (datum - 5.0) / s), (datum + 5.0) / s),
                                               method="bounded", options={"xatol": 1e-15}).fun
                return low - stats.chi2.ppf(stats.chi2.cdf(1.0, 1), 1)
            return math.exp(optimize.brentq(excess, math.log(2.0 * datum / e), math.log(1e11), xtol=1e-10))
        self.far_ends(expected)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_far_ends_against_sympy(self):
        """Oracle (third party): SymPy minimizes chi2 over e and solves delta chi2 = 1 for s."""
        s, v, d, e, w = sympy.symbols("s v D E W", positive=True)
        chi2 = (s * v - d) ** 2 + ((v - e) / w) ** 2
        low = sympy.together(chi2.subs(v, sympy.solve(sympy.diff(chi2, v), v)[0]))

        def expected(case):
            put = {d: sympy.Rational(str(case[0])), e: sympy.Rational(str(case[1])), w: sympy.Rational(str(case[2]))}
            return float(max(sympy.solve(sympy.numer(sympy.together(low.subs(put) - 1)), s)))
        self.far_ends(expected)

    def test_the_end_does_not_depend_on_the_declared_domain(self):
        for sign in (1.0, -1.0):
            for case in CASES:
                values = [self.ends(case, bound=bound, sign=sign)[0]["value"] for bound in (1e9, 1e12, 1e15)]
                with self.subTest(case=case, sign=sign):
                    for value in values[1:]:
                        self.assertLess(abs(value / values[0] - 1.0), TOL)

    def test_a_bound_inside_the_interval_is_evaluated(self):
        for sign in (1.0, -1.0):
            with self.subTest(sign):
                bound = 0.9 * closed_form(CASES[1])          # more than 12 doublings from the best fit
                self.assertGreater(bound - 20000.0, 19996.0 * 2 ** 11)
                end, furthest = self.ends(CASES[1], bound=bound, sign=sign)
                self.assertEqual((end["kind"], end["value"]), ("bound-without-crossing", sign * bound))
                self.assertEqual(furthest, bound)

    def test_an_end_that_is_not_reached_has_no_value(self):
        self.tool.PROFILE_DOUBLINGS, saved = 3, self.tool.PROFILE_DOUBLINGS
        try:
            end = self.ends(CASES[0])[0]
        finally:
            self.tool.PROFILE_DOUBLINGS = saved
        self.assertEqual((end["kind"], end["value"], end["width_coordinate"]), ("not-reached", None, None))
        self.assertAlmostEqual(end["scanned_to"], 200.0 + 4.0 * 199.96)

    def test_a_near_end_keeps_its_value(self):
        end, furthest = self.ends(NEAR)
        self.assertEqual(end["kind"], "crossing")
        self.assertLess(abs(end["value"] / closed_form(NEAR) - 1.0), 1e-6)
        self.assertLess(furthest, 400.0)

    def test_negative_control_twelve_doublings(self):
        """The scan before the fix, 12 doublings from sigma, ends below every far end. The bound it then printed as the end
        is more than 1,000 times too far."""
        for case in CASES:
            with self.subTest(case):
                reached = case[0] / case[1] + case[3] * 2.0 ** 11
                self.assertLess(reached, closed_form(case))
                delta = (reached * case[1] - case[0]) ** 2 / (1.0 + (reached * case[2]) ** 2)
                self.assertLess(delta, 1.0)
                self.tool.PROFILE_DOUBLINGS, saved = 12, self.tool.PROFILE_DOUBLINGS
                try:
                    end, furthest = self.ends(case)
                    self.assertEqual(end["kind"], "not-reached")
                    self.assertLess(furthest, FAR_BOUND)
                    self.assertGreater(FAR_BOUND / closed_form(case), 1e3)
                finally:
                    self.tool.PROFILE_DOUBLINGS = saved


if __name__ == "__main__":
    unittest.main()
