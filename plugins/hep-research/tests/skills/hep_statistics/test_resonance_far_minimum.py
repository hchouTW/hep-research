"""hep-statistics FUP5-DOM8: the global fit of resonance_search.py interference-test and interference-interval finds the
deepest of several separate minima in g (skills/hep-statistics/scripts/resonance_search.py, _BoundSearch.wells).

- oracle: an independent global scan (own Poisson likelihood; 20001 values of g, the lowest ones refined by golden
  section), on data generated on both sides of an excluded interval and in models with two minima in one interval;
- the case found in 0.84.0: data of g = 4.5 gave g_hat = 0.657 and an accepted branch at 0.625, exit 0;
- negative: when the fit of a deeper minimum does not converge, the result fails and is not the shallower minimum."""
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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import resonance_search as rs  # noqa: E402

FAR = [102, 111, 126, 127, 86, 29, 18, 51, 83, 97]      # the expected counts of case J at g = 4.5, rounded
ENS = ["--ensemble", "conditional-fluctuated-aux"]


def case_j(mirror=False, **kw):
    s = [20.0 * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
    i = [-5.0 * x * (1.0 + 0.6 * (k - 4.5) / 4.5) for k, x in enumerate(s)]
    return {"background": [100.0] * 10, "observed": FAR, "signal": s, "interference": [-x for x in i] if mirror else i,
            "g_range": [-5.0, 2.0] if mirror else [-2.0, 5.0], **kw}


def tilted(r, slope, b=100.0, **kw):
    """Models of the independent review: S as in case J, scaled with b; I = r S (1 + slope (k - 4.5) / 4.5)."""
    s = [0.2 * b * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
    return {"background": [b] * 10, "observed": [int(b)] * 10, "signal": s, "g_range": [-2.0, 5.0],
            "interference": [r * x * (1.0 + slope * (k - 4.5) / 4.5) for k, x in enumerate(s)], **kw}


TF0 = tilted(-5.104233194965454, 0.4103514221799767, observed=[111, 108, 95, 84, 31, 1, 13, 60, 87, 106])
TF1 = tilted(-5.7880094094829175, 0.11634710264194255, observed=[113, 93, 94, 55, 14, 0, 24, 62, 85, 87])


def call(args, doc):
    with tempfile.TemporaryDirectory() as work_dir:
        p = Path(work_dir) / "in.json"
        p.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main([*args, "--input", str(p)])
    return code, json.loads(buf.getvalue())


def problem(doc):
    spec = rs.load_interference(doc, False)
    return rs._bind(spec, spec["points"][0], None)[2]


def nll(doc, n, g):
    """-ln L without constants on an array of g; +inf where an expected count is negative."""
    b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
    g = np.atleast_1d(np.asarray(g, float))[:, None]
    nu = b + g * g * s + g * i
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.where(np.array(n) > 0, np.array(n) * np.log(np.maximum(nu, 0.0)), 0.0)
    return np.where((nu < 0.0).any(1), np.inf, (nu - logs).sum(1))


def scan(doc, n):
    """(g, -ln L) of the global minimum: golden section around the 12 lowest local minima of a dense grid."""
    grid = np.linspace(*doc["g_range"], 20001)
    v = np.pad(nll(doc, n, grid), 1, constant_values=np.inf)
    low = [k for k in np.argsort(v[1:-1]) if v[k + 1] <= v[k] and v[k + 1] <= v[k + 2] and v[k + 1] < np.inf][:12]
    out = []
    for k in low:
        a, c = grid[max(k - 1, 0)], grid[min(k + 1, len(grid) - 1)]
        for _ in range(60):
            x, y = c - 0.618034 * (c - a), a + 0.618034 * (c - a)
            fx, fy = nll(doc, n, [x, y])
            a, c = (a, y) if fx < fy or fy == np.inf else (x, c)
        out += [(float(nll(doc, n, q)[0]), float(q)) for q in (0.5 * (a + c), grid[k])]
    best = min(out)
    return best[1], best[0]


class FarMinimum(unittest.TestCase):
    def test_interval_of_data_beyond_the_excluded_interval(self):
        for toys in (20, 60):
            code, out = call(["interference-interval", "--construction", "fc", "--toys", str(toys), "--seed", "5",
                              *ENS], case_j())
            self.assertEqual((code, out["status"], out["failed_toys"]), (0, "ok", 0))
            self.assertAlmostEqual(out["g_hat"], scan(case_j(), FAR)[0], delta=1e-4)
            self.assertAlmostEqual(out["g_hat"], 4.499, delta=1e-3)
            self.assertTrue(out["allowed_branches"])
            self.assertTrue(all(a > 4.3 for a, _c in out["allowed_branches"]), out["allowed_branches"])

    def test_against_scipy_global_search(self):
        """scipy.stats.poisson, scipy.optimize.brute (4001 values of g) and minimize_scalar around its result, on toys
        of g = 4.2 and 4.5 in case J, and of g = 1 for the near side."""
        from scipy import optimize, stats
        doc = case_j()
        b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
        prob = problem(doc)
        rng = np.random.default_rng(31)
        for g0 in (1.0, 4.2, 4.5, 4.5):
            n = rng.poisson(b + g0 * g0 * s + g0 * i)

            def f(x, n=n):
                nu = b + x[0] ** 2 * s + x[0] * i
                return math.inf if nu.min() < 0.0 or not -2.0 <= x[0] <= 5.0 else -stats.poisson.logpmf(n, nu).sum()
            x0 = float(np.ravel(optimize.brute(f, [(-2.0, 5.0)], Ns=4001, finish=None))[0])
            res = optimize.minimize_scalar(lambda g, f=f: f([g]), bounds=(x0 - 0.002, x0 + 0.002), method="bounded",
                                           options={"xatol": 1e-10})
            fit = prob.fit({"observed": [int(v) for v in n]})
            self.assertTrue(fit.ok, fit.reasons)
            self.assertAlmostEqual(fit.x[0], float(res.x), delta=1e-4)
            self.assertAlmostEqual(f(fit.x), float(res.fun), delta=1e-6)

    def test_mirrored_case(self):
        """g -> -g with I -> -I: the far interval is at negative g; every number mirrors."""
        for how in ("fc", "cls"):
            args = ["interference-interval", "--construction", how, "--toys", "20", "--seed", "5", "--points", "15",
                    *ENS]
            _c, out = call(args, case_j(mirror=True))
            self.assertAlmostEqual(out["g_hat"], -4.499, delta=1e-3)
            self.assertEqual(out["failed_toys"], 0)
            self.assertFalse(any(r["accepted"] for r in out["rows"] if -1.3 < r["g"]), out["rows"])

    def test_moving_bound(self):
        """A 10% background nuisance: the far minimum is found at any auxiliary value; the reference is the likelihood
        at the generated point."""
        doc = case_j(nuisances=[{"name": "k", "width": 0.1, "applies_to": "background"}])
        prob = problem(doc)
        for aux in (0.0, 0.8, -0.8):
            ds = {"observed": FAR, "aux": [aux]}
            fit = prob.fit(ds)
            self.assertTrue(fit.ok, fit.reasons)
            self.assertLessEqual(fit.nll, prob.nll_fn(ds)([4.499, 0.0]) + 1e-9)
            self.assertGreater(fit.x[0], 4.0)
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "20", "--seed", "5", "--points",
                          "15", *ENS], doc)
        self.assertEqual((code, out["failed_toys"]), (0, 0))
        self.assertGreater(out["g_hat"], 4.4)
        self.assertFalse(any(r["accepted"] for r in out["rows"] if r["g"] < 1.3), out["rows"])

    def test_interference_test_uses_the_deepest_minimum(self):
        code, out = call(["interference-test", "--toys", "30", "--seed", "5", *ENS], case_j())
        self.assertEqual(code, 0)
        g, low = scan(case_j(), FAR)
        self.assertAlmostEqual(out["points"][0]["g_hat"], g, delta=1e-4)
        self.assertAlmostEqual(out["points"][0]["q"], 2.0 * (float(nll(case_j(), FAR, 0.0)[0]) - low), delta=1e-5)

    def test_independent_scan_on_both_sides(self):
        """No fit reported ok lies above the global minimum: case J and random models, data from every allowed
        interval; a third of the models have no excluded interval (several minima in one interval)."""
        rng = np.random.default_rng(20)
        models = [case_j(), case_j(mirror=True)]
        while len(models) < 60:
            nb = int(rng.integers(2, 7))
            b = 10.0 ** rng.uniform(0.5, 2.5, nb)
            models.append({"background": b.tolist(), "signal": (b * rng.uniform(0.0, 0.3, nb)).tolist(), "interference":
                           (b * rng.normal(0.0, 0.8 if len(models) % 3 else 0.25, nb)).tolist(),
                           "observed": [1] * nb, "g_range": [-5.0, 5.0]})
        far = fits = 0
        for doc in models:
            prob = problem(doc)
            cut = rs._excluded(doc["background"], doc["signal"], doc["interference"], *doc["g_range"])
            ends = [doc["g_range"][0], *[e for q in cut for e in q], doc["g_range"][1]]
            for a, c in zip(ends[::2], ends[1::2]):
                g = float(rng.uniform(a, c))
                nu = [y + g * g * s + g * i for y, s, i in zip(doc["background"], doc["signal"], doc["interference"])]
                n = [int(v) for v in rng.poisson(np.maximum(nu, 0.0))]
                fit = prob.fit({"observed": n})
                self.assertTrue(fit.ok, (fit.reasons, doc, n))
                g_low, low = scan(doc, n)
                here = float(nll(doc, n, fit.x[0])[0])
                self.assertLess(here - low, 1e-4, (fit.x, g_low, doc, n))
                fits += 1
                far += not a <= 0.0 <= c
        self.assertGreater(far, 20)
        self.assertGreater(fits, 80)

    def test_two_minima_in_one_interval(self):
        """No excluded interval; one bin has its minimum on each side of -i / (2 s), away from every other start."""
        doc = {"background": [100.0, 100.0], "signal": [20.0, 0.0], "interference": [-85.0, 2.0], "observed": [1, 1],
               "g_range": [-1.0, 5.5]}
        self.assertEqual(rs._excluded(doc["background"], doc["signal"], doc["interference"], -1.0, 5.5), [])
        for n in ([60, 101], [60, 125], [100, 80], [100, 130]):
            fit = problem(doc).fit({"observed": n})
            self.assertTrue(fit.ok, fit.reasons)
            g, low = scan(doc, n)
            self.assertLess(float(nll(doc, n, fit.x[0])[0]) - low, 1e-6, (n, fit.x, g))

    def test_toys_beside_the_bound_of_a_far_interval(self):
        """Review model tf1, allowed again above g = 4.7501: toys of three g next to that bound. Every fit and t_g is
        good and t_g agrees with the independent scan. Before, 1463, 720 and 6 of 1500 toys failed: the refit slid to
        the end of g_range, or no search was made because no bin was empty."""
        far = rs._excluded(TF1["background"], TF1["signal"], TF1["interference"], -2.0, 5.0)[-1][1]
        prob = problem(TF1)
        b, s, i = (np.array(TF1[k]) for k in ("background", "signal", "interference"))
        rng = np.random.default_rng(41)
        for g in (far + 1e-4, far + 0.01, 4.825):
            for _ in range(50):
                n = [int(v) for v in rng.poisson(b + g * g * s + g * i)]
                fit = prob.fit({"observed": n})
                self.assertTrue(fit.ok, (g, n, fit.reasons))
                t, _glob, cond = prob.t_stat({"observed": n}, g, fit)
                self.assertTrue(cond.ok and math.isfinite(t), (g, n))
                want = 2.0 * (float(nll(TF1, n, g)[0]) - scan(TF1, n)[1])
                self.assertAlmostEqual(t, want, delta=2.5e-4, msg=(g, n))

    def test_review_data_sets(self):
        """tf1: exit 1 before ("the fit on the data failed at mu = 4.825"); tf0: no empty bin, a fit stalled beside the
        bound; J43 (Asimov data of g = 4.3): q of interference-test was 174.1."""
        for doc in (TF0, TF1):
            code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "1", *ENS],
                             doc)
            self.assertEqual((code, out["failed_toys"]), (0, 0), out)
            self.assertAlmostEqual(out["g_hat"], scan(doc, doc["observed"])[0], delta=1e-4)
        doc = case_j()
        doc["observed"] = [round(b + 4.3 ** 2 * s + 4.3 * i) for b, s, i in zip(doc["background"], doc["signal"],
                                                                                doc["interference"])]
        _code, out = call(["interference-test", "--toys", "5", "--seed", "1", *ENS], doc)
        self.assertAlmostEqual(out["points"][0]["q"], 291.6, delta=0.1)

    def test_an_interval_shorter_than_the_stall_tolerance(self):
        """The allowed interval beyond the bound is [4.9952, 5] or [4.9988, 5]: a stalled fit lies within STALL_TOL of
        both ends and was pinned at the wrong one."""
        for doc, n in ((tilted(-5.754391052908817, -0.46458235259779346, 5.0), [6, 5, 1, 0, 0, 5, 7, 1, 8, 9]),
                       (tilted(-5.80039146117586, -0.3968597994176492, 20.0), [16, 20, 13, 1, 0, 8, 24, 15, 24, 17])):
            fit = problem(doc).fit({"observed": n})
            self.assertTrue(fit.ok, fit.reasons)
            self.assertGreater(fit.x[0], 4.99)
            self.assertAlmostEqual(fit.nll - problem(doc).nll_fn({"observed": n})([0.0]),
                                   scan(doc, n)[1] - float(nll(doc, n, 0.0)[0]), delta=1e-4)

    def test_no_well_is_skipped_wrongly(self):
        """The search descends only from wells that no converged fit explains. Descending from every well and from the
        local minima of the coarser scan too gives the same minima."""
        rng = np.random.default_rng(43)
        nuis = [{"name": "k", "width": 0.1, "applies_to": "background"}]
        for doc, count in ((case_j(), 12), (TF1, 12), (tilted(-4.6, 0.3, 5.0), 12), (case_j(nuisances=nuis), 5)):
            prob, full = problem(doc), problem(doc)
            full.bound.explained = lambda *a: False
            one = full.bound.global_fit
            full.bound.global_fit = lambda f, d, seen, extra, _full, _g=one: _g(f, d, seen, extra, True)
            cut = rs._excluded(doc["background"], doc["signal"], doc["interference"], *doc["g_range"])
            for j in range(count):
                g = [cut[0][0] - 0.02, cut[-1][1] + 0.02, float(rng.uniform(-1.0, 1.0))][j % 3]
                nu = [b + g * g * s + g * i for b, s, i in zip(doc["background"], doc["signal"], doc["interference"])]
                ds = {"observed": [int(v) for v in rng.poisson(nu)], "aux": [float(rng.normal())] if
                      doc.get("nuisances") else []}
                a, c = prob.fit(ds), full.fit(ds)
                self.assertTrue(a.ok and c.ok, (a.reasons, c.reasons, ds))
                self.assertAlmostEqual(a.nll, c.nll, delta=1e-4, msg=ds)

    def test_a_deeper_minimum_that_does_not_converge_fails_the_fit(self):
        from core.stats import intervals as iv
        plain = iv._bounded_fit

        def broken(f, x0, *args, **kw):
            r = plain(f, x0, *args, **kw)
            return iv.Fit(r.x, r.nll, False, ["stopped"]) if len(x0) == 1 and r.nll < cut else r
        prob = problem(case_j())
        f = prob.nll_fn({"observed": FAR})
        cut = f([4.499]) + 20.0                     # every fit that comes near the far minimum reports a failure
        with mock.patch.object(iv, "_bounded_fit", broken):
            fit = prob.fit({"observed": FAR})
        self.assertFalse(fit.ok)


if __name__ == "__main__":
    unittest.main()
