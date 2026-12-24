"""hep-statistics FUP6-DOM8: resonance_search.py interference-interval tests grid values of g that are excluded at the
nominal nuisances and allowed by pulled ones, with toys generated at the conditional best fit on the data.

- oracles without the tool's code: a hand-written Poisson times Gaussian likelihood minimized with SciPy (the statistic
  and the generation point, inside the allowed region and on the moving bound); the exact p-value of a one-bin model,
  summed over the counts and integrated over the auxiliary measurement;
- the ensembles without a valid generation point keep the old grid and its warning;
- branches, outer ends, CLs half-scans, the pair g and -g - r, a refused physical region, a failed fit.
Coverage is not claimed here (docs/dev/hep-statistics-plan/FUP6-DOM8.md)."""
import contextlib
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402

FLUCTUATED = ("--ensemble", "conditional-fluctuated-aux")
S_K = [20.0 * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
CASE_J = {"background": [100.0] * 10, "signal": S_K, "observed": [107, 97, 87, 66, 18, 3, 26, 68, 95, 100],
          "interference": [-5.0 * s * (1.0 + 0.6 * (k - 4.5) / 4.5) for k, s in enumerate(S_K)], "g_range": [-2.0, 5.0],
          "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}
# nu_0 = 4 F + g^2 - 5 g < 0 at the nominal F = 1 for 1 < g < 4
EMPTY_BIN = {"background": [4.0, 100.0], "observed": [0, 100], "signal": [1.0, 0.0], "interference": [-5.0, -10.0],
             "g_range": [-1.0, 3.5], "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}
# one bin, nu = 10.1 F + g^2 - 7 g: negative at F = 1 for 2.034 < g < 4.966; symmetric under g -> 7 - g
ONE_BIN = {"background": [10.1], "observed": [3], "signal": [1.0], "interference": [-7.0], "g_range": [-0.5, 7.5],
           "nuisances": [{"name": "k", "width": 0.2, "applies_to": "background"}]}
NARROW = {**ONE_BIN, "nuisances": [{"name": "k", "width": 0.08, "applies_to": "background"}]}
NOMINAL = [3.5 - math.sqrt(12.25 - 10.1), 3.5 + math.sqrt(12.25 - 10.1)]


def call(doc, *args, how="fc", toys=10, seed=5, points=9):
    with tempfile.TemporaryDirectory() as work:
        p = Path(work) / "in.json"
        p.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main(["interference-interval", "--input", str(p), "--construction", how, "--toys", str(toys),
                            "--seed", str(seed), "--points", str(points), *(args or FLUCTUATED)])
    return code, json.loads(buf.getvalue())


def problem(doc):
    spec = rs.load_interference(doc, False)
    return rs._bind(spec, spec["points"][0], "conditional-fluctuated-aux")[2]


def item(out, name):
    return next(x for x in out["assumption_ledger"] if x["name"] == name)


def warned(out):
    return [w for w in out.get("warnings", []) if w.startswith("excluded-g-reachable")]


def pulled_rows(out):
    return {r["g"]: r for r in out["rows"] if r.get("excluded_at_nominal")}


def response(t, w):
    """HistFactory code 4 of a normalization 1 +- w, from its matching conditions at theta = +-1."""
    if abs(t) >= 1.0:
        return (1.0 + w) ** t if t > 0 else (1.0 - w) ** -t
    rows, rhs = [], []
    for x, v in ((1.0, 1.0 + w), (-1.0, 1.0 - w)):
        d = x * math.log(v)
        rows += [[x ** k for k in range(1, 7)], [k * x ** (k - 1) for k in range(1, 7)],
                 [k * (k - 1) * x ** (k - 2) for k in range(1, 7)]]
        rhs += [v - 1.0, v * d, v * d * d]
    return 1.0 + float(np.dot(np.linalg.solve(np.array(rows), np.array(rhs)), [t ** k for k in range(1, 7)]))


def counts(doc, g, t):
    b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
    f = response(t, doc["nuisances"][0]["width"])
    sig = g * g * s + g * i
    return b * f + sig if doc["nuisances"][0]["applies_to"] == "background" else b + f * sig


def scipy_profile(doc, g, n=None, aux=0.0):
    """(-ln L, theta) minimized over the nuisance at g with SciPy: Poisson times unit Gaussian densities."""
    n = np.array(doc["observed"] if n is None else n)

    def f(t):
        return -stats.poisson.logpmf(n, np.maximum(counts(doc, g, t), 0.0)).sum() - stats.norm.logpdf(t, aux)

    def low(t):
        return counts(doc, g, t).min()
    lo, hi = -15.0, 15.0
    if low(lo) < 0.0 and low(hi) < 0.0:
        return math.inf, math.nan
    if low(lo) < 0.0:
        lo = optimize.brentq(low, lo, hi, xtol=1e-14) + 1e-12
    elif low(hi) < 0.0:
        hi = optimize.brentq(low, lo, hi, xtol=1e-14) - 1e-12
    r = optimize.minimize_scalar(f, bounds=(lo, hi), method="bounded", options={"xatol": 1e-10})
    return min(((float(r.fun), float(r.x)), (f(lo), lo), (f(hi), hi)), key=lambda q: q[0])


def scipy_minimum(doc):
    """The smallest -ln L over g_range: a scan of g, then a bounded minimizer around its three lowest local minima."""
    g = np.linspace(*doc["g_range"], 281)
    v = np.array([scipy_profile(doc, x)[0] for x in g])
    ends = np.concatenate(([np.inf], v, [np.inf]))
    at = sorted(np.nonzero(np.isfinite(v) & (v <= ends[:-2]) & (v <= ends[2:]))[0], key=lambda k: v[k])[:3]
    return min(min(v[k], optimize.minimize_scalar(lambda x: scipy_profile(doc, x)[0], method="bounded",
                                                  bounds=(g[max(0, k - 1)], g[min(280, k + 1)]),
                                                  options={"xatol": 1e-9}).fun) for k in at)


class Toys:
    """Keeps every toy that core.stats.intervals hands to a statistic."""

    def __init__(self):
        self.rows, self.real = [], rs._intervals().toy_dataset

    def __call__(self, model, toy):
        self.rows.append((tuple(toy.theta_gen), list(toy.main), list(toy.aux)))
        return self.real(model, toy)

    def at(self, g):
        return [r for r in self.rows if r[0][0] == g]


class PulledGrid(unittest.TestCase):
    def test_statistic_and_generation_point_against_scipy(self):
        """Case J and a signal nuisance: every tested g inside the excluded interval has the SciPy conditional best fit
        as its generation point, and t of the data is SciPy's."""
        signal = {**CASE_J, "nuisances": [{"name": "k", "width": 0.2, "applies_to": "signal"}]}
        for doc in (CASE_J, signal):
            code, out = call(doc, toys=3, points=41)
            self.assertEqual(code, 0, out.get("error"))
            got = pulled_rows(out)
            self.assertGreaterEqual(len(got), 4)
            self.assertEqual(warned(out), [])
            prob, low = problem(doc), scipy_minimum(doc)
            glob = prob.fit(None)
            for g, row in got.items():
                self.assertLess(counts(doc, g, 0.0).min(), 0.0)
                nll, theta = scipy_profile(doc, g)
                self.assertAlmostEqual(row["theta_gen"]["k"], theta, delta=2e-5)
                self.assertGreaterEqual(counts(doc, g, row["theta_gen"]["k"]).min(), 0.0)
                self.assertAlmostEqual(prob.t_stat(None, g, glob)[0], 2.0 * (nll - low), delta=2e-5)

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

    def test_exact_p_value_of_one_bin(self):
        """One bin: p by summing over the counts n and integrating over the auxiliary value a, without toys. With
        d(nu) = nu - n + n ln(n / nu), t = 2 min_theta[d(nu(g)) + (theta - a)^2 / 2] - 2 min_theta[d(the allowed count
        nearest to n) + (theta - a)^2 / 2]; g reaches every count from 10.1 F - 12.25 on."""
        doc = {**ONE_BIN, "observed": [2], "g_range": [-1.5, 10.5]}
        code, out = call(doc, toys=600, points=4, seed=31)
        self.assertEqual(code, 0, out.get("error"))
        g = 2.5
        self.assertIn(g, pulled_rows(out))
        row = pulled_rows(out)[g]
        theta = scipy_profile(doc, g)[1]
        x = np.linspace(-6.0, 9.0, 6001)
        first = np.array([counts(doc, 3.5, t)[0] for t in x])
        nu = first + 12.25 + g * g - 7.0 * g

        def dev(v, n):
            with np.errstate(divide="ignore", invalid="ignore"):
                return np.where(v > 0.0, v - n + (n * np.log(n / v) if n else 0.0), np.inf)

        def t(n, a):
            pull = 0.5 * (x - a) ** 2
            best = np.where(first <= n, 0.0, dev(np.maximum(first, 1e-300), n))
            return 2.0 * float((dev(nu, n) + pull).min() - (best + pull).min())
        t_obs = t(2, 0.0)
        mean = counts(doc, g, theta)[0]
        a, w = np.polynomial.hermite_e.hermegauss(80)
        w = w / w.sum()
        p = sum(stats.poisson.pmf(n, mean) * sum(wk for ak, wk in zip(a, w) if t(n, theta + ak) >= t_obs)
                for n in range(40))
        self.assertTrue(0.02 < p < 0.98, p)
        self.assertAlmostEqual(row["p"], p, delta=4.0 * math.sqrt(p * (1.0 - p) / 600) + 0.01)

    def test_symmetric_pair(self):
        """g and 7 - g are the same hypothesis: the same generation point, toys and p, also inside the interval."""
        code, out = call(ONE_BIN, toys=40, points=17)
        self.assertEqual(code, 0, out.get("error"))
        rows, got = {r["g"]: r for r in out["rows"]}, pulled_rows(out)
        self.assertGreaterEqual(len(got), 4)
        for g, row in got.items():
            self.assertIn(7.0 - g, rows)
            self.assertAlmostEqual(row["theta_gen"]["k"], rows[7.0 - g]["theta_gen"]["k"], delta=1e-6)
            self.assertEqual(row["accepted"], rows[7.0 - g]["accepted"])
            self.assertAlmostEqual(row["p"], rows[7.0 - g]["p"], delta=0.0251)

    def test_branches_and_what_is_not_tested(self):
        """Tested inside the nominal interval: exactly the grid values that a pull of 2 widths allows or that have t below
        the chi2_2 quantile (own scan, SciPy). Branches run through the nominal bound over tested values and never across
        an untested one; outer ends stop at a rejected or an untested grid value, or at g_range."""
        doc = {**NARROW, "observed": [1]}
        code, out = call(doc, toys=40, points=33)
        self.assertEqual(code, 0, out.get("error"))
        self.assertIn("untested_g", out["grid"])
        low, grid = scipy_minimum(doc), np.linspace(-0.5, 7.5, 33)
        inner = [float(g) for g in grid if NOMINAL[0] < g < NOMINAL[1]]
        want = [g for g in inner if counts(doc, g, 2.0).min() >= 0.0
                or 2.0 * (scipy_profile(doc, g)[0] - low) <= stats.chi2.ppf(0.95, 2)]
        got = pulled_rows(out)
        self.assertEqual(sorted(got), want)
        not_tested = [g for g in inner if g not in want]
        self.assertEqual(out["grid"]["untested_g"], [[not_tested[0], not_tested[-1]]])
        self.assertEqual(out["grid"]["tested_at_pulled_nuisances"], len(got))
        self.assertEqual(want, item(out, "expected-yield-positive")["evidence"]["tested_at_pulled_nuisances_g"])
        self.assertEqual(out["grid"]["values"], len(out["rows"]))
        for x, y in zip(out["positivity"][0]["excluded_g"][0], NOMINAL):            # the nominal interval as before
            self.assertAlmostEqual(x, y, delta=1e-12)
        self.assertTrue(any(x < NOMINAL[0] < y for x, y in out["allowed_branches"]), out["allowed_branches"])
        ends = {r["g"] for r in out["rows"] if not r["accepted"]} | {not_tested[0], not_tested[-1], -0.5, 7.5}
        accepted = [r["g"] for r in out["rows"] if r["accepted"]]
        for (x, y), (x0, y0) in zip(out["allowed_branches"], out["allowed_branches_outer"]):
            self.assertFalse(x < not_tested[0] < y)
            self.assertTrue(x0 <= x <= y <= y0)
            self.assertTrue({x0, y0} <= ends, (x0, y0))
            self.assertFalse(any(x0 < g < y0 and not x <= g <= y for g in accepted))

    def test_untested_intervals(self):
        """Excluded intervals without a tested value stay whole; otherwise the runs of untested grid values remain. Values
        on an end of the interval are tested like any other, except a dropped end of g_range."""
        self.assertTrue(hasattr(rs, "_untested"), "no such rule before FUP6-DOM8")
        cut, grid = [[-9.0, -8.0], [2.0, 5.0]], [-10.0, 0.0, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0]
        self.assertEqual(rs._untested(cut, grid, {}, []), cut)
        got = rs._untested(cut, grid, {2.5: [], 4.5: []}, [])
        self.assertEqual(got, [[-9.0, -8.0], [3.0, 4.0]])
        got = rs._untested(cut, grid, {2.5: [], 3.5: []}, [5.0])
        self.assertEqual(got, [[-9.0, -8.0], [3.0, 3.0], [4.0, 5.0]])
        rows = [{"g": g, "accepted": True} for g in (0.0, 2.0, 2.5, 3.5)]
        br = rs._branches(rows, got)
        self.assertEqual(br, [[0.0, 2.5], [3.5, 3.5]])
        self.assertEqual(rs._outer(br, rows, got, -10.0, 5.0), [[-8.0, 3.0], [3.0, 4.0]])

    def test_failed_fit_stays_left_out_with_the_warning(self):
        real = rs._BoundSearch.conditional_fit

        def fails(search, f, dataset, g, seen):
            r = real(search, f, dataset, g, seen)
            return rs._intervals().Fit(r.x, r.nll, False, ["no_minimum_found"]) if g == 2.5 and dataset is None else r
        with mock.patch.object(rs._BoundSearch, "conditional_fit", fails):
            code, out = call(ONE_BIN, toys=10, points=17)
        self.assertEqual(code, 0, out.get("error"))
        self.assertNotIn(2.5, [r["g"] for r in out["rows"]])
        self.assertIn(4.5, pulled_rows(out))
        (text,) = warned(out)
        self.assertIn("leaves out g = 2.5 because", text)
        ev = item(out, "expected-yield-positive")["evidence"]
        self.assertEqual(ev["left_out_but_reachable_g"], [2.5])
        self.assertEqual(out["grid"]["untested_g"], [[2.5, 2.5]])

    def test_ensembles_without_a_generation_point_keep_the_old_grid(self):
        """unconditional-prior: its draws give negative counts. plug-in at a point that does not allow the g."""
        for args in (("--ensemble", "unconditional-prior"), ("--ensemble", "plug-in", "--theta-gen", "{}")):
            code, out = call(ONE_BIN, *args, points=17)
            self.assertEqual(code, 0, out)
            self.assertFalse(any(NOMINAL[0] < r["g"] < NOMINAL[1] for r in out["rows"]))
            self.assertEqual(len(warned(out)), 1)
            self.assertEqual(set(out["grid"]), {"values", "excluded_by_positivity"})
            self.assertEqual(set(item(out, "expected-yield-positive")["evidence"]),
                             {"excluded", "left_out_but_reachable_g", "prior_widths"})

    def test_plug_in_point_that_allows_the_value(self):
        """--theta-gen k = 1 gives F = 1.2 and nu >= 0 up to g = 3.139: tested and generated there; the values that only
        a larger pull reaches stay left out with the warning."""
        seen = Toys()
        with mock.patch.object(rs._intervals(), "toy_dataset", seen):
            code, out = call(ONE_BIN, "--ensemble", "plug-in", "--theta-gen", '{"k": 1.0}', points=33)
        self.assertEqual(code, 0, out)
        self.assertEqual(sorted(pulled_rows(out)), [2.25, 2.5, 2.75, 3.0, 4.0, 4.25, 4.5, 4.75])
        self.assertEqual({t[0][1] for t in seen.rows}, {1.0})
        self.assertEqual(len(warned(out)), 1)
        self.assertEqual(out["grid"]["untested_g"], [[3.25, 3.75]])

    def test_cls_half_scans_run_outward(self):
        code, out = call(ONE_BIN, how="cls", toys=40, points=17)
        self.assertIn(code, (0, 3), out.get("error"))
        self.assertGreaterEqual(len(pulled_rows(out)), 4)
        g = [r["g"] for r in out["rows"]]
        self.assertEqual(g, sorted(g))
        self.assertEqual(out["failed_toys"], 0)
        real, grids = rs._intervals().cls_scan, []

        def scan(prob, sel, cl, grid, *a, **k):
            grids.append(list(grid))
            return real(prob, sel, cl, grid, *a, **k)
        with mock.patch.object(rs._intervals(), "cls_scan", scan):
            call(ONE_BIN, how="cls", toys=2, points=17)
        for row in grids:
            self.assertEqual(row[0], 0.0)
            self.assertEqual([abs(x) for x in row], sorted(abs(x) for x in row))
        self.assertIn(2.5, grids[0])

    def test_end_of_g_range_beyond_the_nominal_bound(self):
        doc = {**EMPTY_BIN, "observed": [3, 97], "g_range": [-1.0, 1.25]}
        code, out = call(doc, points=9)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["rows"][-1]["g"], 1.25)
        self.assertTrue(out["rows"][-1]["excluded_at_nominal"])
        self.assertEqual(out["grid"]["untested_g"], [])

    def test_physical_region_is_still_refused(self):
        code, out = call({**ONE_BIN, "physical_region": [-0.4, 2.5]}, points=17)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertNotIn("rows", out)

    def test_larger_pull_that_the_data_prefer(self):
        """The nominal background is 30% too low for the data (its auxiliary value is 3 widths off): g needs a pull above
        2 widths, but the global fit is pulled as well and t is small. Such a g is tested. Data that agree with the
        nominal background: the same g has a large t and is left out without a warning."""
        w = 0.1 / 0.7
        doc = {**CASE_J, "background": [70.0] * 10, "nuisances": [{"name": "k", "width": w, "applies_to": "background"}]}
        g = 1.325
        nu = 100.0 + g * g * np.array(CASE_J["signal"]) + g * np.array(CASE_J["interference"]) + 1.0
        near = {**doc, "observed": [int(round(v)) for v in nu]}
        far = {**doc, "observed": [70] * 10}
        self.assertLess(counts(near, g, 2.0).min(), 0.0)
        for one, tested in ((near, True), (far, False)):
            t = 2.0 * (scipy_profile(one, g)[0] - scipy_minimum(one))
            self.assertEqual(t < stats.chi2.ppf(0.95, 2), tested, t)
            code, out = call(one, toys=20, points=41)
            self.assertEqual(code, 0, out.get("error"))
            hit = [r for x, r in pulled_rows(out).items() if abs(x - g) < 1e-9]
            self.assertEqual(len(hit), int(tested))
            self.assertFalse(any("1.325" in w for w in warned(out)))
            if tested:
                self.assertAlmostEqual(hit[0]["theta_gen"]["k"], scipy_profile(one, g)[1], delta=2e-5)
                self.assertGreater(hit[0]["theta_gen"]["k"], 2.0)
                self.assertTrue(hit[0]["accepted"])

    def test_runs_without_a_reachable_value_have_no_new_fields(self):
        narrow = {**ONE_BIN, "nuisances": [{"name": "k", "width": 0.001, "applies_to": "background"}]}
        for doc in ({**ONE_BIN, "nuisances": []}, narrow):
            code, out = call(doc, points=9)
            self.assertEqual(code, 0, out)
            self.assertEqual(set(out["grid"]), {"values", "excluded_by_positivity"})
            self.assertEqual(set(out["generation"]), {"ensemble", "note"})
            self.assertFalse(any("theta_gen" in r for r in out["rows"]))


if __name__ == "__main__":
    unittest.main()
