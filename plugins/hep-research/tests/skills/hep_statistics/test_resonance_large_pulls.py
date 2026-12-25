"""hep-statistics FUP6-DOM8: resonance_search.py interference-interval leaves out no grid value of g silently because
its t on the data is large or its pull is above 2 prior widths. With fixed auxiliary values, in CLs and with plug-in
toys such a g can belong to the set.

Oracles without the tool's code: exact p-values and CLs values, summed over the counts and integrated over the auxiliary
measurement with a hand-written likelihood, and SciPy minimization with a background and a signal nuisance. Coverage is
not claimed here (docs/dev/hep-statistics-plan/FUP6-DOM8.md)."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402
from tests.skills.hep_statistics.test_resonance_conditional_toys import exact_p  # noqa: E402
from tests.skills.hep_statistics.test_resonance_pulled_grid import (  # noqa: E402
    NARROW, ONE_BIN, Toys, call, counts, item, one_value, pulled_rows, response, scipy_profile, warned)

FIXED = ("--ensemble", "conditional-fixed-aux")
FAR_DATA = {"background": [1000.0], "observed": [50], "signal": [100.0], "interference": [-700.0], 
            "g_range": [-0.5, 7.5], "nuisances": [{"name": "k", "width": 0.08, "applies_to": "background"}]}
# nu_0 = 0.5 F - 0.61 and nu_1 = 100 F at g = 1
TWO_BINS = {"background": [0.5, 100.0], "signal": [0.05, 40.0], "interference": [-0.66, -40.0], "g_range": [-3.0, 4.0],
            "observed": [0, 153], "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}


def two_counts(doc, g, theta):
    """Expected counts with one background and one signal nuisance, in this order."""
    b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
    x, y = (q["width"] for q in doc["nuisances"])
    return b * response(theta[0], x) + response(theta[1], y) * (g * g * s + g * i)


def two_profile(doc, g):
    """(-ln L without constants, theta) at g: SciPy SLSQP with the constraint nu >= 0, from several starts."""
    n = np.array(doc["observed"])

    def f(t):
        nu = np.maximum(two_counts(doc, g, t), 1e-12)
        return float((nu - n * np.log(nu)).sum() + 0.5 * (t @ t))
    best = None
    for start in ((0.0, 0.0), (2.0, -2.0), (4.0, -1.0), (1.0, -4.0)):
        r = optimize.minimize(f, start, method="SLSQP", options={"ftol": 1e-14, "maxiter": 400},
                              constraints=[{"type": "ineq", "fun": lambda t: two_counts(doc, g, t)}])
        r = optimize.minimize(f, r.x, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-13, "maxiter": 4000})
        if two_counts(doc, g, r.x).min() >= -1e-9 and (best is None or r.fun < best.fun):
            best = r
    return best.fun, best.x


class LargePulls(unittest.TestCase):
    def test_fixed_auxiliary_values(self):
        """The auxiliary value of every toy stays 0 while the toys are generated at theta = 2.9 to 3.1: t of each toy
        holds about theta^2, so t = 9.9 on the data is ordinary (exact p about 0.4)."""
        code, out = call(FAR_DATA, *FIXED, toys=2, points=17, seed=3)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual([r["g"] for r in out["rows"] if 2.2 < r["g"] < 4.8], [2.5, 3.0, 3.5, 4.0, 4.5])
        self.assertEqual(warned(out), [])
        self.assertEqual(out["grid"]["untested_g"], [])
        for g in (3.0, 3.5):
            p, theta = exact_p(FAR_DATA, g, 3.5, aux=False)
            self.assertTrue(0.3 < p < 0.6, p)
            row, _ = one_value(self, FAR_DATA, g, 200, *FIXED, points=17, seed=3)
            self.assertAlmostEqual(row["theta_gen"]["k"], theta, delta=2e-5)
            self.assertAlmostEqual(row["p"], p, delta=4.0 * math.sqrt(p * (1.0 - p) / 200) + 0.01)
            self.assertTrue(row["accepted"])

    def exact_exceedances(self, doc, g):
        """(t on the data, P(t >= t_obs) at g, the same without signal): sums over both counts, 24 steps of probability
        of the auxiliary value; -ln L on a grid of g and theta."""
        n_obs = np.array(doc["observed"])
        low = optimize.brentq(lambda x: counts(doc, g, x).min(), -5.0, 15.0) + 1e-12
        x = np.concatenate(([low], np.linspace(low + 1e-6, low + 5.0, 600)))
        at = np.array([counts(doc, g, v) for v in x]).clip(1e-300)
        gs, th = np.linspace(*doc["g_range"], 176), np.arange(-5.0, 8.0, 0.06)
        free = np.array([[counts(doc, q, v) for v in th] for q in gs]).reshape(-1, 2)
        pull = np.tile(th, len(gs))[free.min(axis=1) > 0.0]
        free = free[free.min(axis=1) > 0.0]

        def low_nll(nu, theta, counts_, a):
            return float((nu.sum(axis=1) - np.log(nu) @ counts_ + 0.5 * (theta - a) ** 2).min())

        def t(n, a):
            c = low_nll(at, x, n, a)
            return 2.0 * (c - min(c, low_nll(free, pull, n, a)))
        t_obs = t(n_obs, 0.0)
        out = []
        for q in (g, 0.0):
            theta = scipy_profile(doc, q)[1]
            nu = counts(doc, q, theta).clip(0.0)
            p = 0.0
            for a in theta + stats.norm.ppf((np.arange(24) + 0.5) / 24):
                for n0 in range(6 if nu[0] > 1e-6 else 1):
                    for n1 in range(80, 190, 2):                   # every second count, with the weight of two
                        w = stats.poisson.pmf(n0, nu[0]) * stats.poisson.pmf([n1, n1 + 1], nu[1]).sum() / 24
                        if w > 1e-7 and t(np.array([n0, n1 + 0.5]), a) >= t_obs:
                            p += w
            out.append(p)
        return (t_obs, *out)

    def test_cls_of_a_value_with_a_large_statistic(self):
        """g = 1: t = 9.28 on the data is above the chi2_2 quantile 9.21 of CL 0.99, and p_s+b is below 0.01, but CLb is
        about 0.1, so CLs is about 0.02 and g belongs to the set."""
        g = 1.0
        t_obs, sb, b = self.exact_exceedances(TWO_BINS, g)
        self.assertAlmostEqual(t_obs, 9.283, delta=0.02)
        self.assertLess(sb, 0.005)
        self.assertGreater(sb / b, 0.014)      # 80000 toys of an independent program: 0.0206 +- 0.0016
        code, out = call(TWO_BINS, "--cl", "0.99", "--ensemble", "conditional-fluctuated-aux", how="cls", toys=100,
                         points=8, seed=3)
        self.assertIn(code, (0, 3), out.get("error"))
        self.assertIn(g, pulled_rows(out))
        row = pulled_rows(out)[g]
        self.assertAlmostEqual(row["k_b"] / 100, b, delta=4.0 * math.sqrt(b * (1.0 - b) / 100))
        self.assertLess(row["cls"] * row["k_b"] / 100, 0.05)
        self.assertEqual(warned(out), [])

    def test_plug_in_point_with_a_large_pull(self):
        """--theta-gen k = 3 allows every g; g = 3 needs a pull of 2.2 widths. Plug-in toys keep the auxiliary value of
        the data; with 2 events observed the exact p of g = 3 is about 0.16."""
        doc, args = {**NARROW, "observed": [2]}, ("--ensemble", "plug-in", "--theta-gen", '{"k": 3.0}')
        self.assertLess(counts(doc, 3.0, 2.0).min(), 0.0)
        code, out = call(doc, *args, toys=2, points=17)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(sorted(pulled_rows(out)), [2.5, 3.0, 3.5, 4.0, 4.5])
        self.assertEqual(warned(out), [])
        p, _ = exact_p(doc, 3.0, 3.5, theta=3.0, aux=False)
        self.assertTrue(0.12 < p < 0.2, p)
        row, _ = one_value(self, doc, 3.0, 300, *args, points=17, seed=3)
        self.assertEqual(row["theta_gen"], {"k": 3.0})
        self.assertAlmostEqual(row["p"], p, delta=4.0 * math.sqrt(p * (1.0 - p) / 300) + 0.005)
        self.assertTrue(row["accepted"])

    def test_plug_in_end_of_g_range(self):
        doc = {**ONE_BIN, "g_range": [-0.5, 2.5]}
        self.assertLess(counts(doc, 2.5, 0.0).min(), 0.0)
        code, out = call(doc, "--ensemble", "plug-in", "--theta-gen", '{"k": 1.0}', toys=5, points=13)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(sorted(pulled_rows(out)), [2.25, 2.5])
        self.assertEqual(out["rows"][-1]["theta_gen"], {"k": 1.0})
        self.assertEqual(len(out["rows"]), 13)
        self.assertEqual(out["grid"]["tested_at_pulled_nuisances"], 2)

    def test_background_and_signal_nuisance(self):
        """Two bins, a 10% background and a 15% signal nuisance: at every g inside the excluded interval the toys come
        from SciPy's best fit of both nuisances, with its mean counts."""
        doc = {"background": [10.1, 40.0], "observed": [2, 37], "signal": [1.0, 2.0], "interference": [-7.0, -11.0],
               "g_range": [-0.5, 5.5], "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"},
                                                      {"name": "q", "width": 0.15, "applies_to": "signal"}]}
        seen = Toys()
        with mock.patch.object(rs._intervals(), "toy_dataset", seen):
            code, out = call(doc, toys=40, points=7, seed=11)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(out["failed_toys"], 0)
        self.assertEqual(sorted(pulled_rows(out)), [2.5, 3.5, 4.5])
        for g, row in pulled_rows(out).items():
            self.assertLess(two_counts(doc, g, (0.0, 0.0)).min(), 0.0)
            _, theta = two_profile(doc, g)
            self.assertAlmostEqual(row["theta_gen"]["k"], theta[0], delta=1e-4)
            self.assertAlmostEqual(row["theta_gen"]["q"], theta[1], delta=1e-4)
            nu, toys = two_counts(doc, g, theta), seen.at(g)
            self.assertEqual(len(toys), 40)
            for k in (0, 1):
                error = math.sqrt(nu[k] / 40) + 1e-6
                self.assertAlmostEqual(np.mean([x[1][k] for x in toys]), nu[k], delta=4.0 * error)
                self.assertAlmostEqual(np.mean([x[2][k] for x in toys]), theta[k], delta=4.0 / math.sqrt(40))

    def test_numerical_cap_of_the_pull(self):
        """A pull above 40 prior widths is not tried: such g are named. The largest F_b / F_s takes both nuisances at 40
        widths in opposite directions, 1.005^40 / 0.98^40 = 2.7395 here; nu >= 0 needs (7 g - g^2) / b."""
        widths = [{"name": "k", "width": 0.005, "applies_to": "background"},
                  {"name": "q", "width": 0.02, "applies_to": "signal"}]
        self.assertTrue(hasattr(rs, "_left_out"), "no such cap before the third round of FUP6-DOM8")
        reach = 1.005 ** 40 / 0.98 ** 40
        for b, inside in ((4.5, True), (4.4, False)):
            doc = {**ONE_BIN, "background": [b], "nuisances": widths}
            self.assertEqual(12.25 / b < reach, inside)
            near, far = rs._left_out(rs.load_interference(doc, False), [0.0, 1.0, 3.5])
            self.assertEqual((near, far), ([1.0, 3.5], []) if inside else ([1.0], [3.5]))
        code, out = call({**ONE_BIN, "nuisances": [{**widths[0], "width": 0.001}]}, points=17)
        self.assertEqual(code, 0, out.get("error"))
        want = [g for g in (2.5, 3.0, 3.5, 4.0, 4.5) if (7.0 * g - g * g) / 10.1 > 1.001 ** 40]
        self.assertGreater(len(want), 2)
        evidence = item(out, "expected-yield-positive")["evidence"]
        self.assertEqual(evidence["left_out_but_reachable_g"], {"pull-cap": want})
        self.assertIn("no pull within 40 prior widths", *warned(out))

    def test_limit_across_an_untested_interval(self):
        """No event, one bin with nu = 3.1 + g^2 - 4 g, no nuisance: g = 0 is accepted, g = -1 and g = 5 (nu = 8.1) are
        not, and g = 2 has nu < 0. The upper CLs limit is a number read between 0 and 5: the output says so."""
        doc = {**ONE_BIN, "background": [3.1], "interference": [-4.0], "observed": [0], "g_range": [-1.0, 5.0],
               "nuisances": []}
        code, out = call(doc, how="cls", toys=300, points=3)
        self.assertIn(code, (0, 3), out.get("error"))
        self.assertEqual({r["g"]: r["accepted"] for r in out["rows"]}, {-1.0: False, 0.0: True, 5.0: False})
        self.assertTrue(0.0 < out["cls_limits"]["upper_g"] < 5.0)
        self.assertIn("interpolated_across_untested_g", out["cls_limits"])
        across = out["cls_limits"]["interpolated_across_untested_g"]
        self.assertEqual(across["upper_g"], [0.0, 5.0])
        self.assertNotIn("lower_g", across)
        (text,) = [w for w in out["warnings"] if w.startswith("limit-across-untested-g")]
        self.assertIn("cls_limits upper_g between 0 and 5", text)

    def test_limit_next_to_an_unresolved_value(self):
        """nu = 30 + 10 g^2 - 40 g is negative for 1 < g < 3, so g = 2 is not tested. With 55 events no background-only
        toy reaches t(g = 0), so CLs is unresolved there and the limit is the next grid value itself, 5."""
        doc = {**ONE_BIN, "background": [30.0], "signal": [10.0], "interference": [-40.0], "observed": [55],
               "g_range": [-1.0, 5.0], "nuisances": []}
        code, out = call(doc, how="cls", toys=200, points=3)
        self.assertEqual((code, out["cls_limits"]["upper_g"]), (3, 5.0))
        self.assertEqual(out["cls_limits"]["interpolated_across_untested_g"]["upper_g"], [0.0, 5.0])

    def test_end_of_the_range_on_the_bound_to_rounding(self):
        """nu(g = 1) = -5e-10 at the nominal nuisance, and a pull of 5e-9 widths allows it: tested, not dropped."""
        doc = {**ONE_BIN, "background": [1.0], "signal": [1.0], "interference": [-2.0000000005], "observed": [1],
               "g_range": [-1.0, 1.0], "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}
        for ensemble in ("conditional-fixed-aux", "conditional-fluctuated-aux"):
            _code, out = call(doc, "--ensemble", ensemble, toys=5, points=5)
            self.assertIn(1.0, [r["g"] for r in out["rows"]])
            self.assertTrue(any(w.startswith("tested-beyond-nominal-bound") for w in out["warnings"]))

    def test_last_grid_value_rounds_below_the_end_of_the_range(self):
        """-1.44 + 2.28 * 8 / 8 is 0.8399999999999999: the end 0.84 is not added as a second value next to it."""
        doc = {**ONE_BIN, "background": [6.557], "signal": [9.171], "interference": [-21.081], "observed": [4],
               "g_range": [-1.44, 0.84], "nuisances": [{"name": "k", "width": 0.1, "applies_to": "signal"}]}
        _code, out = call(doc, toys=2, points=9)
        gs = [r["g"] for r in out["rows"]]
        self.assertEqual((len(gs), out["grid"]["excluded_by_positivity"]), (10, 0))     # nine values and g = 0
        self.assertTrue(all(b - a > 0.01 for a, b in zip(gs, gs[1:])))


if __name__ == "__main__":
    unittest.main()
