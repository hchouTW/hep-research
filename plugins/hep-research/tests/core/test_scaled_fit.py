"""The interval fitter in any unit (core/stats/scaled_fit.py and its callers): sci-fix INTERVALS-WIDE-PARAMETER (a parameter much wider
than its unit was held at its start or on its bound), and the certificate that every accepted fit needs.

The expected numbers do not use the plugin's fitter: SciPy densities minimized by scipy.optimize in natural units, and
the same model written in other units."""
import json
import math
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PLUGIN))

from core.stats import extension_points as xp  # noqa: E402
from core.stats import fit_diagnostics as fd  # noqa: E402
from core.stats import intervals as iv  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from tests.core.test_saturated_likelihood import BACKGROUND, OBSERVED, WIDTH, card  # noqa: E402

try:
    from core.stats import scaled_fit as sf
except ImportError:              # the parent commit of the sci-fix entry does not have it
    sf = None
try:
    from scipy import optimize, stats
except ImportError:
    optimize = stats = None
try:
    import sympy
    from sympy import stats as symbolic_stats
except ImportError:
    sympy = symbolic_stats = None

UNITS = (3.7e-9, 4.1e-7, 2.3e-5, 6.0e-3)       # signal events per bin and unit of the POI


def count_nll(events, pull):
    """-ln L of the card in signal events per bin, from scipy.stats densities."""
    p = ms.code4_poly(1 + WIDTH, 1 - WIDTH)
    factor = ((1 + WIDTH) ** pull if pull >= 1 else (1 - WIDTH) ** -pull if pull <= -1
              else 1 + sum(c * pull ** (k + 1) for k, c in enumerate(p)))
    return -sum(stats.poisson.logpmf(n, events + BACKGROUND * factor) for n in OBSERVED) - stats.norm.logpdf(pull)


def count_profile(events):
    return optimize.minimize_scalar(lambda t: count_nll(events, t), bounds=(-12, 12), method="bounded", options={"xatol": 1e-11}).fun


def interval(prob, cl=0.95):
    best = prob.fit(None, None)
    w = iv.wald_interval(prob, best, cl, "unified") if best.ok and not best.at_bound else {}
    return best, iv.profile_interval(prob, best, cl, "unified", w.get("sigma") or 0.1)


class WideParameter(unittest.TestCase):
    @unittest.skipIf(optimize is None, "needs scipy")
    def test_test_statistic_and_interval_against_scipy_densities(self):
        """Oracle (third party): scipy.stats densities, scipy.optimize over the background's pull, in signal events."""
        best = optimize.minimize_scalar(count_profile, bounds=(5, 40), method="bounded", options={"xatol": 1e-10})
        q = 2.0 * (count_profile(0.0) - best.fun)
        level = 0.5 * stats.chi2.ppf(0.95, 1)
        ends = [optimize.brentq(lambda v: count_profile(v) - best.fun - level, *bracket, xtol=1e-9) for bracket in ((3, best.x), (best.x, 60))]
        for unit in UNITS:
            for start in (0.0, 1.0):
                with self.subTest(unit=unit, start=start):
                    prob = iv.Problem(ms.from_document(card(unit, start)))
                    glob, out = interval(prob)
                    self.assertTrue(glob.ok, glob.reasons)
                    self.assertAlmostEqual(glob.x[0] * unit / best.x, 1.0, delta=1e-5)
                    self.assertAlmostEqual(iv.likelihood_ratio_test(prob, glob, 0.0, "unified")["q"] / q, 1.0, delta=1e-6)
                    self.assertIsNotNone(out["lower"])
                    self.assertIsNotNone(out["upper"])
                    self.assertAlmostEqual(out["lower"] * unit / ends[0], 1.0, delta=1e-5)
                    self.assertAlmostEqual(out["upper"] * unit / ends[1], 1.0, delta=1e-5)

    def test_a_stop_beside_the_minimum(self):
        """n = 238, 47 signal events per 3.7e-4 of mu with a log-normal factor, background 144 with a factor known to 25 %: at the
        minimum both nuisances have no pull and mu is (n - B) / S. The first search stops 4 % of sigma beside it."""
        unit, n = 3.71651645e-4, 238.0
        for pull in (5.68752552, 0.0):
            def nll(x, _pull=pull):
                nu = 46.99124334 * x[0] / unit * math.exp(0.24454481693981206 * (x[2] - _pull)) + 144.03971079 * x[1]
                r = (nu - n) / n
                return n * (r - math.log1p(r)) + 0.5 * ((x[1] - 1.0) / 0.2522677462) ** 2 + 0.5 * (x[2] - _pull) ** 2 if r > -1 else math.inf
            rows = [{"name": "mu", "role": "poi", "init": unit, "lower": 0.0}, {"name": "f", "role": "nuisance", "init": 1.0, "lower": 0.0},
                    {"name": "t", "role": "nuisance", "init": 0.0}]
            best = iv.Problem(ms.from_callable(nll, rows)).fit(None, None)
            with self.subTest(pull=pull):
                self.assertTrue(best.ok, best.reasons)
                self.assertAlmostEqual(best.x[0] / unit, (n - 144.03971079) / 46.99124334, delta=1e-3)

    @unittest.skipIf(optimize is None, "needs scipy")
    def test_a_stop_on_a_bound_is_probed(self):
        """67,000 events in four bins, start at zero signal, 1.3e-6 of mu per 1e4 events: -ln L falls from the bound within a tiny step.
        Oracle (third party): scipy.optimize over the same function in signal units."""
        signal = (10380.72399895, 11030.37822271, 9849.32101466, 48622.81916541)
        one = (4501.26916636, 11239.48017594, 15365.28793934, 10671.30498974)
        two = (8594.72888831, 10318.29446703, 18637.71097198, 4226.60794408)
        seen, unit = (11588.0, 16782.0, 27859.0, 10909.0), 1.33884808e-6

        def nll(x):
            total = 0.5 * ((x[1] - 1.0) / 0.3446084134) ** 2 + 0.5 * ((x[2] - 1.0) / 0.1066228748) ** 2
            for s, a, b, n in zip(signal, one, two, seen):
                nu = s * x[0] / unit + a * x[1] + b * x[2]
                if nu <= 0:
                    return math.inf
                total += nu - n * math.log(nu)
            return total
        rows = [{"name": "mu", "role": "poi", "init": 0.0, "lower": 0.0}] + [
            {"name": name, "role": "nuisance", "init": 1.0, "lower": 0.0} for name in "ab"]
        best = iv.Problem(ms.from_callable(nll, rows)).fit(None, None)
        low = optimize.minimize(lambda z: nll([1e-2 * z[0] * unit, z[1], z[2]]) - nll([0.0, 1.0, 1.0]), [1.0, 1.0, 1.0], method="Nelder-Mead",
                                options={"xatol": 1e-9, "fatol": 1e-9, "maxiter": 4000})
        self.assertTrue(best.ok, best.reasons)
        self.assertAlmostEqual(best.nll - nll([0.0, 1.0, 1.0]), low.fun, delta=1e-5)
        self.assertGreater(best.x[0], 0.0)

    @unittest.skipIf(sympy is None, "needs sympy")
    def test_the_test_statistic_against_sympy_stats(self):
        """Oracle (third party): a signal and a control count with a free background factor f; without signal the best f is the root
        SymPy solves from the derivative of the sympy.stats Poisson log densities, and q is twice the drop of the log density."""
        rate, f, b = sympy.symbols("rate f b", positive=True)
        k, n, m = sympy.symbols("k n m", positive=True, integer=True)
        one = sympy.expand_log(sympy.log(symbolic_stats.density(symbolic_stats.Poisson("N", rate))(k)), force=True)
        total = one.subs({rate: f * b, k: n}) + one.subs({rate: 3 * f * b, k: m})
        root, = sympy.solve(sympy.diff(total, f), f)
        for observed, control in ((31, 30), (52, 81)):
            put = {n: observed, m: control, b: 10}
            free = one.subs({rate: n, k: n}) + one.subs({rate: m, k: m})       # both counts equal their expectations
            q = float((2 * (free - total.subs(f, root))).subs(put).evalf(20))
            for unit in UNITS[:3]:
                with self.subTest(observed=observed, unit=unit):
                    doc = {"channels": [{"name": "SR", "role": "signal-region", "observed": [observed]},
                                        {"name": "CR", "role": "control-region", "observed": [control]}],
                           "samples": [{"name": "s", "channel": "SR", "yields": [unit], "modifiers": [{"type": "poi", "parameter": "mu"}]}]
                           + [{"name": name, "channel": name, "yields": [y], "modifiers": [{"type": "free-normalization", "parameter": "f"}]}
                              for name, y in (("SR", 10.0), ("CR", 30.0))],
                           "parameters": [{"name": "mu", "role": "poi", "init": 0.0, "lower": 0.0},
                                          {"name": "f", "role": "nuisance", "init": 1.0, "lower": 0.0}], "constraints": []}
                    prob = iv.Problem(ms.from_document(doc))
                    glob = prob.fit(None, None)
                    self.assertTrue(glob.ok, glob.reasons)
                    self.assertAlmostEqual(iv.likelihood_ratio_test(prob, glob, 0.0, "unified")["q"] / q, 1.0, delta=1e-6)

    def test_the_unit_of_the_signal_does_not_matter(self):
        """Invariant: the same card with the signal written in events; best fit, q, limit and sigma scale with the unit."""
        def numbers(unit, top):
            prob = iv.Problem(ms.from_document(card(unit)))
            glob = prob.fit(None, None)
            self.assertTrue(glob.ok, glob.reasons)
            sigma = iv.wald_interval(prob, glob, 0.95, "unified").get("sigma")
            self.assertIsNotNone(sigma)
            sel = xp.select(xp.registry(), "test-statistic", "q-mu", params={}, options=None, error=iv.IntervalsError)
            limit = iv.cls_asymptotic(prob, sel, 0.95, top)["observed_upper_limit"]
            return glob.x[0] * unit, sigma * unit, iv.likelihood_ratio_test(prob, glob, 0.0, "unified")["q"], limit * unit
        want = numbers(1.0, 40.0)
        self.assertAlmostEqual(want[0], 0.5 * sum(OBSERVED) - BACKGROUND, places=5)
        for unit in UNITS:
            with self.subTest(unit):
                for got, ref in zip(numbers(unit, 40.0 / unit), want):
                    self.assertAlmostEqual(got / ref, 1.0, delta=1e-4)

    def test_a_parameter_that_belongs_on_its_bound_stays_there(self):
        """Negative control: with fewer events than background the best fit is 0 in every unit."""
        for unit in (*UNITS, 1.0):
            with self.subTest(unit):
                best = iv.Problem(ms.from_document(card(unit, observed=(5, 6)))).fit(None, None)
                self.assertTrue(best.ok, best.reasons)
                self.assertEqual((best.x[0], best.at_bound), (0.0, {0: "lower"}))

    @unittest.skipIf(sf is None, "needs scaled_fit")
    def test_pre_fix_emulation_holds_the_signal_at_zero(self):
        """Negative control: without the certificate the fit in the parameter's own unit finds no signal at all. Whether it then
        accepts the zero or refuses its boundary is decided by the rounding of -ln L, which differs between processors."""
        with mock.patch.object(iv, "_certified", return_value=True):
            prob = iv.Problem(ms.from_document(card(UNITS[2])))
            with mock.patch.object(sf, "minimum", side_effect=lambda f, x, *_: sf.Minimum(list(x), math.inf, False, ["emulated"])), \
                    mock.patch.object(iv.minima, "search", return_value=[]):
                best = prob.fit(None, None)
        self.assertLess(best.x[0] * UNITS[2], 1e-3)
        self.assertGreater(iv.Problem(ms.from_document(card(UNITS[2]))).fit(None, None).x[0] * UNITS[2], 1.0)


@unittest.skipIf(sf is None, "needs scaled_fit")
class Certificate(unittest.TestCase):
    HESSIAN = [[2.0, 0.6], [0.6, 5.0e8]]

    def f(self, x):
        a, b = x[0] - 1.0, x[1] - 2.0e-4
        return 0.5 * (2.0 * a * a + 1.2 * a * b + 5.0e8 * b * b)

    def test_accepts_the_minimum_and_nothing_beside_it(self):
        self.assertTrue(sf.certificate(self.f, [1.0, 2.0e-4], self.HESSIAN, 0.0).ok)
        for beside in ([1.02, 2.0e-4], [1.0, 2.01e-4]):
            self.assertFalse(sf.certificate(self.f, beside, self.HESSIAN, self.f(beside)).ok)

    def test_refuses_a_wrong_or_noisy_hessian(self):
        self.assertFalse(sf.certificate(self.f, [1.0, 2.0e-4], [[2.0, 0.6], [0.6, 5.0e5]], 0.0).ok)
        self.assertFalse(sf.certificate(self.f, [1.0, 2.0e-4], [[-2.0, 0.6], [0.6, 5.0e8]], 0.0).ok)
        rng = random.Random(1)
        self.assertFalse(sf.certificate(lambda x: self.f(x) + rng.uniform(-1e-2, 1e-2), [1.0, 2.0e-4], self.HESSIAN, 0.0).ok)

    def test_a_start_on_a_maximum_fails_at_once(self):
        """f = (x^2 - 1)^2 + y^2 from x = 0, a maximum along x: refused after a few calls, as before; beside it the minimum is found."""
        calls = [0]

        def f(x):
            calls[0] += 1
            return (x[0] ** 2 - 1.0) ** 2 + x[1] ** 2
        m = sf.minimum(f, [0.0, 0.0])
        self.assertFalse(m.ok)
        self.assertEqual(m.reasons, ["hessian_not_positive_definite"])
        self.assertLess(calls[0], 60)
        m = sf.minimum(f, [0.01, 0.0])
        self.assertTrue(m.ok, m.reasons)
        self.assertAlmostEqual(m.x[0], 1.0, delta=1e-4)

    def test_a_huge_curvature_is_a_failure_and_no_overflow(self):
        """The square of an entry of the Hessian overflows: both searches refuse the fit."""
        def steep(x):
            return x[0] ** 2 + math.exp(min(max(0.0, x[1] + 0.1 * x[0]) * 6.5e6, 690.0)) + 0.5 * (x[1] / 1e-9) ** 2
        self.assertEqual(fd.newton_fit(steep, [0.0, 0.0]).status, "failed")
        self.assertEqual(fd.resolved_fit(steep, [0.0, 0.0]).status, "failed")
        self.assertIsNone(sf.differences(lambda x: 0.5 * (x[0] / 1e-78) ** 2, [0.0], [[1.0]], 1e-3, [None], [None], 0.0))

    def test_search_in_any_unit_and_from_a_bound(self):
        """(x - 3)^2 / 2 with a factor known to 10 %, in units from 1e-9 to 1e9, started on the bounds; -ln L is infinite on one."""
        for a in (1e-9, 1.0, 1e9):
            for b in (1e-7, 1.0, 1e7):
                def f(z, _a=a, _b=b):
                    x, e = z[0] / _a, z[1] / _b
                    return 0.5 * (x * e - 3.0) ** 2 + 0.5 * (math.log(e) / 0.1) ** 2 if e > 0 else math.inf
                m = sf.minimum(f, [0.0, 0.0], [0.0, 0.0])
                with self.subTest(a=a, b=b):
                    self.assertTrue(m.ok, m.reasons)
                    self.assertAlmostEqual(m.x[0] / a, 3.0, places=4)
                    self.assertAlmostEqual(m.x[1] / b, 1.0, places=5)

    def test_a_bound_is_left_only_for_a_lower_value(self):
        inside = sf.minimum(lambda z: 0.5 * ((z[0] - 4.0e6) / 1.0e6) ** 2, [0.0], [0.0])
        self.assertEqual(inside.pinned, {})
        self.assertAlmostEqual(inside.x[0] / 4.0e6, 1.0, places=6)
        on = sf.minimum(lambda z: 0.5 * ((z[0] + 4.0e6) / 1.0e6) ** 2, [0.0], [0.0])
        self.assertEqual((on.ok, on.x, on.pinned), (True, [0.0], {0: "lower"}))
        self.assertEqual(sf.minimum(lambda z: -z[0], [0.0], None, [2.0]).pinned, {0: "upper"})

    def test_a_flat_direction_has_no_certificate(self):
        self.assertFalse(sf.minimum(lambda z: 0.5 * z[0] ** 2, [1.0, 1.0]).ok)


@unittest.skipIf(sf is None, "needs scaled_fit")
class OneVerdict(unittest.TestCase):
    def test_every_command_refuses_a_fit_without_a_certificate(self):
        model = ms.from_document(card(1.0, 1.0))
        with mock.patch.object(iv, "_certified", return_value=False), mock.patch.object(
                sf, "minimum", side_effect=lambda f, x, *_: sf.Minimum(list(x), math.inf, False, ["no_certificate"])):
            path = Path(self.enterContext(__import__("tempfile").TemporaryDirectory())) / "card.json"
            path.write_text(json.dumps(card(1.0, 1.0)), encoding="utf-8")
            for command in (["wald"], ["profile"], ["lrt", "--mu0", "0"], ["cls", "--poi-range", "0", "40"],
                            ["cls", "--poi-range", "0", "40", "--points", "3", "--toys", "20", "--seed", "1", "--ensemble", "unconditional-prior"]):
                with self.subTest(command), mock.patch("builtins.print") as printed:
                    code = iv.main([command[0], "--model", str(path), *command[1:]])
                self.assertNotEqual(code, 0)
                self.assertNotIn("upper_limit", json.loads(printed.call_args[0][0]))
        self.assertTrue(iv.Problem(model).fit(None, None).ok)


if __name__ == "__main__":
    unittest.main()
