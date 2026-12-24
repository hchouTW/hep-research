"""hep-statistics FUP6-DOM8: the conditional toys of resonance_search.py interference-interval at grid values where
core/stats has no generation point of its own: g excluded at the nominal nuisances, and allowed g whose conditional best
fit lies on the moving positivity bound or that lie next to the nominal bound (these runs were refused).

Oracles without the tool's code: a hand-written Poisson times Gaussian likelihood minimized with SciPy (the generation
point, the mean counts), and the exact p-value of a one-bin model, summed over the counts and integrated over the
auxiliary measurement. Coverage is not claimed here (docs/dev/hep-statistics-plan/FUP6-DOM8.md)."""
import math
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402
from tests.skills.hep_statistics.test_resonance_pulled_grid import (  # noqa: E402
    CASE_J, EMPTY_BIN, ONE_BIN, Toys, call, counts, pulled_rows, scipy_profile)


class ConditionalToys(unittest.TestCase):
    def test_toys_are_drawn_at_the_conditional_best_fit(self):
        """The toys themselves: generation point, mean counts and auxiliary values; the background-only toys of a CLs
        run stay at the conditional fit of g = 0."""
        for kind in ("conditional-fluctuated-aux", "conditional-fixed-aux"):
            seen = Toys()
            with mock.patch.object(rs._intervals(), "toy_dataset", seen):
                code, out = call(CASE_J, "--ensemble", kind, how="cls", toys=60, points=3, seed=8)
            self.assertIn(code, (0, 3))
            self.assertEqual(out["failed_toys"], 0)
            (g, row), = pulled_rows(out).items() or [(None, None)]
            self.assertEqual(g, 1.5)
            theta = scipy_profile(CASE_J, g)[1]
            toys = seen.at(g)
            self.assertEqual(len(toys), 60)
            self.assertEqual({t[0][1] for t in toys}, {row["theta_gen"]["k"]})
            self.assertAlmostEqual(toys[0][0][1], theta, delta=2e-5)
            nu = counts(CASE_J, g, theta)
            pull = (np.mean([t[1] for t in toys], axis=0) - nu) / np.sqrt(nu / 60)
            self.assertLess(float(np.abs(pull).max()), 4.0)
            aux = np.array([t[2][0] for t in toys])
            if kind == "conditional-fixed-aux":
                self.assertEqual(set(aux), {0.0})
            else:
                self.assertAlmostEqual(aux.mean(), theta, delta=4.0 / math.sqrt(60))
                self.assertAlmostEqual(aux.std(), 1.0, delta=0.4)
            self.assertAlmostEqual(seen.at(0.0)[0][0][1], scipy_profile(CASE_J, 0.0)[1], delta=2e-5)

    def test_fit_on_the_moving_bound(self):
        """No event in the bin that reaches 0: at g = 1.25 the best nuisance lies on the bound (SciPy: its end of the
        allowed range), where core/stats has no generation point of its own. The toys have no event in that bin."""
        g, seen = 1.25, Toys()
        with mock.patch.object(rs._intervals(), "toy_dataset", seen):
            code, out = call(EMPTY_BIN, toys=30, points=11)
        self.assertEqual(code, 0, out.get("error"))
        self.assertIn(g, pulled_rows(out))
        self.assertEqual(out["failed_toys"], 0)
        theta = scipy_profile(EMPTY_BIN, g)[1]
        self.assertAlmostEqual(counts(EMPTY_BIN, g, theta)[0], 0.0, delta=1e-9)
        self.assertAlmostEqual(pulled_rows(out)[g]["theta_gen"]["k"], theta, delta=1e-8)
        self.assertEqual({t[1][0] for t in seen.at(g)}, {0})
        self.assertGreater(len({t[1][1] for t in seen.at(g)}), 10)

    def exact_p(self, doc, g, deepest):
        """(p, theta) of a one-bin model at g, by summing over the counts n and integrating over the auxiliary value a,
        without toys. With d(nu) = nu - n + n ln(n / nu), t = 2 min_theta[d(nu(g)) + (theta - a)^2 / 2] - 2 min_theta[
        d(the allowed count nearest to n) + (theta - a)^2 / 2]; deepest is the g of the smallest count, and g_range
        reaches every larger count that matters."""
        s, i, theta = doc["signal"][0], doc["interference"][0], scipy_profile(doc, g)[1]
        x = np.linspace(-6.0, 9.0, 6001)
        first = np.array([counts(doc, deepest, t)[0] for t in x])
        nu = first + (g * g - deepest * deepest) * s + (g - deepest) * i

        def dev(v, n):
            with np.errstate(divide="ignore", invalid="ignore"):
                return np.where(v > 0.0, v - n + (n * np.log(n / v) if n else 0.0), np.inf)

        def t(n, a):
            pull = 0.5 * (x - a) ** 2
            best = np.where(first <= n, 0.0, dev(np.maximum(first, 1e-300), n))
            return 2.0 * float((dev(nu, n) + pull).min() - (best + pull).min())
        t_obs, mean = t(doc["observed"][0], 0.0), max(counts(doc, g, theta)[0], 0.0)
        a = (np.arange(400) + 0.5) / 400                       # equal steps of probability
        a = stats.norm.ppf(a)
        return sum(stats.poisson.pmf(n, mean) * np.mean([t(n, theta + ak) >= t_obs for ak in a])
                   for n in range(40 if mean > 1e-6 else 1)), theta

    def one_value(self, doc, g, toys, **kw):
        """The row of g of a run whose toys are generated at that grid value only."""
        real = rs._intervals().neyman_grid

        def only(prob, ordering, cl, grid, *a, **k):
            self.assertIn(g, grid)
            return real(prob, ordering, cl, [g], *a, **k)
        with mock.patch.object(rs._intervals(), "neyman_grid", only):
            code, out = call(doc, toys=toys, **kw)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(out["failed_toys"], 0)
        return out["rows"][0], out

    def test_exact_p_value_of_one_bin(self):
        doc, g = {**ONE_BIN, "observed": [2], "g_range": [-1.5, 10.5]}, 2.5
        row, out = self.one_value(doc, g, 600, points=4, seed=31)
        self.assertIn(g, pulled_rows(out))
        p, _ = self.exact_p(doc, g, 3.5)
        self.assertTrue(0.02 < p < 0.98, p)
        self.assertAlmostEqual(row["p"], p, delta=4.0 * math.sqrt(p * (1.0 - p) / 600) + 0.01)

    def test_exact_p_value_with_the_fit_on_the_bound(self):
        """No event, g = 1.5, allowed at the nominal nuisances: the best nuisance lies on the bound, nu = 0 (0.87.0
        refused the run). Every toy has n = 0 and an auxiliary value a around theta. For a up to 0.9, where g = 3 still
        reaches nu = 0, the global minimum is 0 and t = (a - theta)^2, so p = P(|a - theta| >= |theta|) = 2 Phi(theta):
        the general sum gives the same."""
        doc, g = {**ONE_BIN, "observed": [0], "g_range": [-3.0, 3.0]}, 1.5
        self.assertGreater(counts(doc, g, 0.0).min(), 0.0)
        row, out = self.one_value(doc, g, 300, points=5, seed=32)
        self.assertEqual(out["generation"]["tool_fit_g"], [g, 3.0])
        self.assertNotIn("excluded_at_nominal", row)
        p, theta = self.exact_p(doc, g, 3.0)
        self.assertAlmostEqual(counts(doc, g, theta)[0], 0.0, delta=1e-9)
        self.assertAlmostEqual(row["theta_gen"]["k"], theta, delta=1e-8)
        self.assertAlmostEqual(p, 2.0 * stats.norm.cdf(theta), delta=0.01)
        self.assertAlmostEqual(row["p"], p, delta=4.0 * math.sqrt(p * (1.0 - p) / 300) + 0.01)

    def test_allowed_value_with_the_fit_on_the_bound(self):
        """EMPTY_BIN with 60 events in the other bin pulls the background down: at allowed g below 1 the best nuisance
        lies on the moving bound. The run was refused; its toys now come from SciPy's best fit, for fc and for CLs."""
        doc = {**EMPTY_BIN, "observed": [0, 60], "g_range": [-1.0, 0.8]}
        for how in ("fc", "cls"):
            seen = Toys()
            with mock.patch.object(rs._intervals(), "toy_dataset", seen):
                code, out = call(doc, how=how, toys=30, points=10)
            self.assertIn(code, (0, 3), out.get("error"))
            self.assertEqual(out["failed_toys"], 0)
            on = [r["g"] for r in out["rows"] if "theta_gen" in r]
            self.assertEqual(on, out["generation"]["tool_fit_g"])
            self.assertIn("conditional_fit_of_the_tool", out["generation"])
            self.assertEqual(set(out["grid"]), {"values", "excluded_by_positivity"})
            self.assertTrue(on)
            for row in out["rows"]:
                g = row["g"]
                self.assertGreaterEqual(counts(doc, g, 0.0).min(), 0.0)
                theta, toys = scipy_profile(doc, g)[1], seen.at(g)
                self.assertAlmostEqual(toys[0][0][1], theta, delta=2e-5)    # the values left to core/stats as well
                self.assertEqual(g in on, counts(doc, g, theta)[0] < 1e-6)
                if g in on:
                    self.assertAlmostEqual(row["theta_gen"]["k"], theta, delta=1e-8)
                    self.assertEqual({t[1][0] for t in toys}, {0})
                    nu = counts(doc, g, theta)[1]
                    self.assertAlmostEqual(np.mean([t[1][1] for t in toys]), nu, delta=4.0 * math.sqrt(nu / len(toys)))

    def test_allowed_value_next_to_the_nominal_bound(self):
        """nu = 10 F + g^2 - 7 g vanishes at g = 2 for F = 1: 1e-6 below it the generator of core/stats did not
        converge, although the best fit is an ordinary minimum away from the bound."""
        doc = {**ONE_BIN, "background": [10.0], "observed": [6], "g_range": [-2.0, 2.0 - 1e-6]}
        code, out = call(doc, toys=20, points=3)
        self.assertEqual(code, 0, out.get("error"))
        g = doc["g_range"][1]
        (row,) = [r for r in out["rows"] if "theta_gen" in r]
        self.assertAlmostEqual(row["g"], g, delta=1e-15)                    # rounded to the allowed side
        theta = scipy_profile(doc, g)[1]
        self.assertGreater(counts(doc, g, theta)[0], 1.0)
        self.assertAlmostEqual(row["theta_gen"]["k"], theta, delta=2e-5)

    def test_failed_fit_at_an_allowed_value_is_named(self):
        real, doc = rs._BoundSearch.conditional_fit, {**ONE_BIN, "observed": [0], "g_range": [-3.0, 3.0]}

        def fails(search, f, dataset, g, seen):
            r = real(search, f, dataset, g, seen)
            return rs._intervals().Fit(r.x, r.nll, False, ["no_minimum_found"]) if g == 1.5 and dataset is None else r
        with mock.patch.object(rs._BoundSearch, "conditional_fit", fails):
            code, out = call(doc, toys=2, points=5)
        self.assertEqual(code, 1)
        fit = next(x for x in reversed(out["assumption_ledger"]) if x["name"] == "fit-converged")
        self.assertIn("no conditional toys can be generated at g = 1.5:", fit["evidence"]["error"])
        self.assertNotIn("rows", out)

    def test_ordinary_run_keeps_the_generator_and_the_output(self):
        doc = {**ONE_BIN, "observed": [12], "g_range": [-2.0, 1.5]}
        with mock.patch.object(rs, "_HeldModel", create=True,
                               side_effect=AssertionError("the model was replaced")):
            code, out = call(doc, toys=5, points=5)
        self.assertEqual(code, 0, out.get("error"))
        self.assertEqual(set(out["generation"]), {"ensemble", "note"})
        self.assertFalse(any("theta_gen" in r for r in out["rows"]))


if __name__ == "__main__":
    unittest.main()
