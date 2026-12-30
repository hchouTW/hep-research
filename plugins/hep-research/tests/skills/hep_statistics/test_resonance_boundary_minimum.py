"""hep-statistics FUP5-DOM8: minima on the expected-yield positivity bound in resonance_search.py interference-test and
interference-interval (skills/hep-statistics/scripts/resonance_search.py, _BoundSearch).

- oracles: a brute-force minimizer that shares no code with the tool (own likelihood, code-4 response solved from its
  definition, the edge of the allowed region by bisection), for fixed bounds and for a bound that moves with a
  nuisance; the bound in closed form; the exact symmetry g -> -g - r;
- negative: a likelihood without a verifiable minimum still fails; a point on the bound that is not a minimum is left;
- the default 41-point grid of the FUP4-DOM8 study's case I, incomplete before the fix, completes.
Coverage is not claimed here: it waits for the study studies/FUP5-DOM8."""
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


def call(args, doc):
    with tempfile.TemporaryDirectory() as work_dir:
        p = Path(work_dir) / "in.json"
        p.write_text(json.dumps(doc))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main([*args, "--input", str(p)])
    return code, json.loads(buf.getvalue())


def bound(doc):
    spec = rs.load_interference(doc, True)
    return spec, rs._bind(spec, spec["points"][0], None)


def item(out, name):
    return next(x for x in out["assumption_ledger"] if x["name"] == name)


def study_case(r=-5.0, slope=0.0, **kw):
    """The shapes of the FUP4-DOM8 study: 10 bins, b = 100, Gaussian S; case I (slope 0) and case J (slope 0.6)."""
    s = [20.0 * math.exp(-0.5 * ((k - 4.5) / 1.5) ** 2) for k in range(10)]
    i = [r * x * (1.0 + slope * (k - 4.5) / 4.5) for k, x in enumerate(s)]
    return {"background": [100.0] * 10, "observed": [100] * 10, "signal": s, "interference": i,
            "g_range": [-2.0, 5.0], **kw}


def code4(t, w):
    """HistFactory code 4 from its definition (matching conditions solved here, not taken from model_spec)."""
    hi, lo = 1.0 + w, 1.0 - w
    rows, rhs = [], []
    for x, v, d1, d2 in ((1.0, hi, hi * math.log(hi), hi * math.log(hi) ** 2),
                         (-1.0, lo, -lo * math.log(lo), lo * math.log(lo) ** 2)):
        rows += [[x ** k for k in range(1, 7)], [k * x ** (k - 1) for k in range(1, 7)],
                 [k * (k - 1) * x ** (k - 2) for k in range(1, 7)]]
        rhs += [v - 1.0, d1, d2]
    c = np.linalg.solve(np.array(rows), np.array(rhs))
    t = np.asarray(t, float)
    inner = 1.0 + sum(c[k] * t ** (k + 1) for k in range(6))
    return np.where(t >= 1, hi ** np.maximum(t, 1), np.where(t <= -1, lo ** np.maximum(-t, 1), inner))


def brute_nll(doc, n, aux, g, t):
    """-ln L on arrays g and t (one nuisance, or none: t = 0), +inf where an expected count is negative."""
    b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
    fb = fs = np.ones(np.shape(g))
    for x in doc.get("nuisances", []):
        if x["applies_to"] == "background":
            fb = code4(t, x["width"])
        else:
            fs = code4(t, x["width"])
    nu = b * fb[..., None] + (g[..., None] ** 2 * s + g[..., None] * i) * fs[..., None]
    bad = (nu < -1e-12 * b).any(-1)
    nu = np.maximum(nu, 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        logs = np.where(np.array(n) > 0, np.array(n) * np.log(nu), 0.0)
    return np.where(bad, np.inf, (nu - logs).sum(-1) + 0.5 * (t - aux) ** 2)


def brute_profile(doc, n, aux, g):
    """min over the nuisance at each g: the edge of the allowed values by bisection, then golden section."""
    side = 1.0 if not doc.get("nuisances") or doc["nuisances"][0]["applies_to"] == "background" else -1.0
    zero = [0] * len(n)
    good, bad = np.full(g.shape, aux + side * 20.0), np.full(g.shape, aux - side * 20.0)
    if not doc.get("nuisances"):
        return brute_nll(doc, n, 0.0, g, np.zeros(g.shape))
    free = np.isfinite(brute_nll(doc, zero, aux, g, bad))
    for _ in range(60):
        mid = 0.5 * (good + bad)
        ok = np.isfinite(brute_nll(doc, zero, aux, g, mid))
        good, bad = np.where(ok, mid, good), np.where(ok, bad, mid)
    lo, hi = np.where(free, aux - side * 20.0, good), np.full(g.shape, aux + side * 20.0)
    best = brute_nll(doc, n, aux, g, lo)
    q = (math.sqrt(5.0) - 1.0) / 2.0
    for _ in range(60):
        c, d = hi - q * (hi - lo), lo + q * (hi - lo)
        fc, fd = brute_nll(doc, n, aux, g, c), brute_nll(doc, n, aux, g, d)
        left = np.where(np.isfinite(fc) | np.isfinite(fd), fc < fd, False)
        lo, hi = np.where(left, lo, c), np.where(left, d, hi)
    return np.minimum(best, brute_nll(doc, n, aux, g, 0.5 * (lo + hi)))


def brute_minimum(doc, n, aux=0.0, points=701):
    """(min -ln L, g) over g_range: dense scan, every local minimum refined by repeated zooming."""
    lo, hi = doc["g_range"]
    grid = np.linspace(lo, hi, points)
    v = brute_profile(doc, n, aux, grid)
    best = (math.inf, None)
    for j in range(points):
        near = [v[k] for k in (j - 1, j + 1) if 0 <= k < points]
        if not np.isfinite(v[j]) or v[j] > v.min() + 20 or any(v[j] > x for x in near):
            continue
        x, f, h = grid[j], v[j], grid[1] - grid[0]
        for _ in range(20):
            z = np.clip(np.linspace(x - h, x + h, 21), lo, hi)
            w = brute_profile(doc, n, aux, z)
            k = int(np.argmin(w))
            if w[k] <= f:
                x, f = z[k], w[k]
            h *= 0.3
        if f < best[0]:
            best = (float(f), float(x))
    return best


class BoundaryMinimum(unittest.TestCase):
    """Minima on the expected-yield positivity bound (FUP5-DOM8), against a brute-force minimizer that shares no code
    with the tool (own likelihood and code-4 response; the edge of the allowed region by bisection)."""
    ENS = ["--ensemble", "conditional-fluctuated-aux"]

    def test_default_grid_case_i_completes(self):
        """The default 41-point grid of case I holds g = 1.5, 0.3 sigma_g below the bound: toys with no event in a
        peak bin have their minimum on it. Before, the run was incomplete whatever the data."""
        for cons in ("fc", "cls"):
            code, out = call(["interference-interval", "--construction", cons, "--toys", "40", "--seed", "12345",
                              *self.ENS], study_case())
            self.assertEqual((code, out["status"], out["failed_toys"]), (0, "ok", 0), out.get("incomplete_reasons"))
            self.assertTrue(any(abs(r["g"] - 1.5) < 1e-9 for r in out["rows"]))
            self.assertGreater(out["toy_fits_on_positivity_bound"], 0)
            self.assertNotIn("g_hat_on_positivity_bound", out)
            row = next(r for r in out["rows"] if abs(r["g"]) < 1e-12)
            self.assertTrue(row["accepted"])

    def check(self, doc, n, aux=None, on_bound=None):
        _spec, (_m, _reg, prob) = bound(doc)
        ds = {"observed": n, **({} if aux is None else {"aux": [aux]})}
        fit = prob.fit(ds)
        self.assertTrue(fit.ok, (n, aux, fit.reasons))
        f, g = brute_minimum(doc, n, aux or 0.0)
        self.assertAlmostEqual(fit.nll + fit.constant, f, delta=1e-6, msg=(n, aux, fit.x, g))
        if on_bound is not None:
            self.assertEqual(getattr(fit, "on_bound", False), on_bound, (n, aux, fit.x))
        return prob, ds, fit

    def test_minimum_on_the_bound_on_data(self):
        doc = {"background": [2.0, 100.0, 100.0], "observed": [0, 40, 100], "signal": [1.0, 0.5, 0.2],
               "interference": [-4.0, -10.0, 0.0], "g_range": [-5.0, 5.0]}
        _p, _d, fit = self.check(doc, doc["observed"], on_bound=False)     # interior: beyond the excluded interval
        self.assertGreater(fit.x[0], 2 + math.sqrt(2))
        doc["observed"] = [0, 100, 100]
        _p, _d, fit = self.check(doc, doc["observed"], on_bound=True)
        self.assertAlmostEqual(fit.x[0], 2 - math.sqrt(2), delta=1e-9)
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "20", "--seed", "3",
                          "--points", "11", *self.ENS], doc)
        self.assertEqual(code, 0, out)
        self.assertTrue(out["g_hat_on_positivity_bound"])
        led = item(out, "boundary-minimum")
        self.assertEqual((led["result"], led["evidence"]["minima"]), ("pass", {"strict": 1}))
        code, out = call(["interference-test", "--toys", "20", "--seed", "3", *self.ENS], doc)
        self.assertEqual(code, 0, out)
        self.assertTrue(out["points"][0]["g_hat_on_positivity_bound"])
        self.assertEqual(item(out, "boundary-minimum")["evidence"]["parameters"], ["g"])

    def test_several_bins_and_far_branch(self):
        """Case J: several bins reach zero, the two sides of the excluded interval are different hypotheses."""
        doc = study_case(slope=0.6)
        rng = np.random.default_rng(3)
        hit = 0
        for g in (1.30, 4.03):
            nu = np.array([100 + g * g * s + g * i for s, i in zip(doc["signal"], doc["interference"])])
            for _ in range(12):
                n = [int(v) for v in rng.poisson(nu)]
                if min(n) > 0:
                    continue
                _spec, (_m, _reg, prob) = bound(doc)
                ds = {"observed": n}
                fit = prob.fit(ds)
                self.assertTrue(fit.ok, fit.reasons)
                q, glob, cond = prob.t_stat(ds, g, fit)     # refits from g when the first search missed its side
                self.assertTrue(cond.ok and math.isfinite(q))
                f, at = brute_minimum(doc, n)
                self.assertAlmostEqual(glob.nll + glob.constant, f, delta=1e-6, msg=(n, glob.x, at))
                self.assertAlmostEqual(q, 2 * (float(brute_nll(doc, n, 0.0, np.array(g), 0.0)) - f), delta=1e-5)
                hit += getattr(glob, "on_bound", False)
        self.assertGreater(hit, 3)

    def test_exact_symmetry_on_the_bound(self):
        """Constant r = -5: g and 5 - g give the same likelihood, so t is the same at both and both bounds are
        minima of equal depth."""
        doc = study_case()
        n = [96, 104, 70, 35, 0, 0, 30, 68, 101, 99]
        prob, ds, fit = self.check(doc, n, on_bound=True)
        for g in (1.5, 1.2, 0.3):
            a, c = prob.t_stat(ds, g, fit)[0], prob.t_stat(ds, 5.0 - g, fit)[0]
            self.assertAlmostEqual(a, c, delta=1e-7)
        f = prob.nll_fn(ds)
        e0, e1 = prob.bound.pieces[0][1], prob.bound.pieces[1][0]
        self.assertAlmostEqual(f([e0 - 1e-12]), f([e1 + 1e-12]), delta=1e-7)

    def test_bound_at_the_end_of_g_range_and_on_the_grid(self):
        """b = 4, S = 1, I = -5: the bound is at g = 1 and 4 exactly."""
        doc = {"background": [4.0, 100.0], "observed": [0, 90], "signal": [1.0, 0.0], "interference": [-5.0, -10.0],
               "g_range": [-1.0, 1.0]}
        _p, _d, fit = self.check(doc, doc["observed"])      # the bound is the end of g_range
        self.assertEqual(fit.x[0], 1.0)
        doc["g_range"] = [-1.0, 4.0]                                       # allowed: [-1, 1] and the point 4
        doc["observed"] = [0, 60]
        _p, _d, fit = self.check(doc, doc["observed"])
        self.assertEqual(fit.x[0], 4.0)
        doc["g_range"] = [-1.0, 5.0]
        for obs in ([0, 90], [2, 95]):       # grid values on the bound, also with events in the bin (p = 0 there)
            doc["observed"] = obs
            code, out = call(["interference-interval", "--construction", "fc", "--toys", "30", "--seed", "5",
                              "--points", "7", *self.ENS], doc)
            self.assertEqual((code, out["failed_toys"]), (0, 0), out)
            on = next(r for r in out["rows"] if abs(r["g"] - 1.0) < 1e-9)
            self.assertEqual(on["accepted"], obs[0] == 0)

    def test_an_end_of_g_range_beyond_the_bound_is_not_a_grid_value(self):
        """b = 4, S = 1, I = -5 over [-1, 2]: the excluded interval (1, 4) is cut at g = 2, where the expectation is
        negative; without a nuisance the grid leaves g = 1.25 and g = 2 out, for both constructions. With the
        nuisance both are tested (FUP6-DOM8): they need pulls of 1.7 and 4.3 widths."""
        doc = {"background": [4.0, 100.0], "observed": [3, 97], "signal": [1.0, 0.0], "interference": [-5.0, -10.0],
               "g_range": [-1.0, 2.0]}
        for nuis in ([], [{"name": "k", "width": 0.1, "applies_to": "background"}]):
            for how in ("fc", "cls"):
                code, out = call(["interference-interval", "--construction", how, "--toys", "20", "--seed", "5",
                                  "--points", "5", *self.ENS], {**doc, "nuisances": nuis})
                self.assertIn(code, (0, 3), out)
                self.assertEqual(out["failed_toys"], 0)
                self.assertNotIn("toy-fits-failed", out.get("incomplete_reasons", []))
                self.assertEqual(max(r["g"] for r in out["rows"]), 2.0 if nuis else 0.5)
                self.assertEqual(out["grid"]["excluded_by_positivity"], 0 if nuis else 2)       # 1.25 and 2

    def test_warning_for_left_out_values_that_the_nuisances_reach(self):
        """Case J, default grid; with the nuisance unconditional-prior (the conditional ensembles test these values
        since FUP6-DOM8: test_resonance_pulled_grid.py). A 10% background nuisance: the values left out that a higher
        background allows (by brute force on the expected counts) are named; nothing else in the output changes. No
        nuisance: silent."""
        args = ["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "3", *self.ENS]
        prior = [*args[:-1], "unconditional-prior"]
        plain = study_case(slope=0.6)
        wide = study_case(slope=0.6, nuisances=[{"name": "k", "width": 0.1, "applies_to": "background"}])
        code, out = call(args, plain)
        self.assertFalse(any("excluded-g-reachable" in w for w in out["warnings"]))
        self.assertEqual(set(item(out, "expected-yield-positive")["evidence"]), {"excluded"})
        self.assertEqual(code, 0)
        s, i = np.array(plain["signal"]), np.array(plain["interference"])
        grid = [-2.0 + 0.175 * k for k in range(41)]
        want = [g for g in grid if (100.0 + g * g * s + g * i).min() < 0.0
                and any((100.0 * float(code4(t, 0.1)) + g * g * s + g * i).min() >= 0.0
                        for t in np.linspace(-8.0, 8.0, 201))]
        self.assertGreater(len(want), 2)
        code, out = call(prior, wide)
        text = [w for w in out["warnings"] if w.startswith("excluded-g-reachable")]
        self.assertEqual(len(text), 1)
        got = item(out, "expected-yield-positive")["evidence"]["left_out_but_reachable_g"]["prior-draws"]
        self.assertEqual(len(got), len(want))
        for g, w in zip(got, want):
            self.assertAlmostEqual(g, w, delta=1e-9)
        first = ", ".join(f"{g:.6g}" for g in want[:3])
        self.assertIn(f"g = {first}, ..., {want[-1]:.6g} ({len(want)} values", text[0])
        with mock.patch.object(rs, "_left_out", lambda *a: ([], [])):
            code0, silent = call(prior, wide)
        out["warnings"].remove(text[0])
        item(out, "expected-yield-positive")["evidence"].pop("left_out_but_reachable_g")
        self.assertEqual((code, out), (code0, silent))

    def test_moving_bound_with_a_nuisance(self):
        """The bound moves with the nuisance: global and conditional fits against brute force, with minima on the
        bound away from its nominal position."""
        rng = np.random.default_rng(17)
        for where, width in (("background", 0.1), ("signal", 0.2)):
            doc = study_case(slope=0.6, nuisances=[{"name": "k", "width": width, "applies_to": where}])
            nominal = rs._excluded(doc["background"], doc["signal"], doc["interference"], -2.0, 5.0)[0]
            nu = np.array([100 + 1.29 ** 2 * s + 1.29 * i for s, i in zip(doc["signal"], doc["interference"])])
            moved = 0
            for _ in range(4):
                n = [int(v) for v in rng.poisson(nu)]
                n[4 + (where == "signal")] = n[5] = 0
                prob, ds, fit = self.check(doc, n, float(rng.normal()))
                if fit.on_bound:
                    moved += min(abs(fit.x[0] - e) for e in nominal) > 5e-3
                g = 1.28
                cond = prob.fit(ds, g, [fit.x])
                self.assertTrue(cond.ok, cond.reasons)
                want = float(brute_profile(doc, n, ds["aux"][0], np.array([g]))[0])
                self.assertAlmostEqual(cond.nll + cond.constant, want, delta=1e-6)
            self.assertGreater(moved, 0, where)

    def test_moving_bound_against_scipy(self):
        """SciPy throughout: Poisson and normal densities (scipy.stats), the edge nu = 0 of the nuisance at each g
        (brentq), bounded minimizers in the nuisance and in g (minimize_scalar). Same depth below g = nuisance = 0."""
        from scipy import optimize, stats
        doc = study_case(slope=0.6, nuisances=[{"name": "k", "width": 0.1, "applies_to": "background"}])
        b, s, i = (np.array(doc[k]) for k in ("background", "signal", "interference"))
        on = 0
        for n, aux in (([111, 99, 78, 56, 0, 0, 28, 68, 80, 97], -0.9),
                       ([107, 97, 87, 66, 18, 0, 26, 68, 95, 100], -0.7),
                       ([105, 92, 104, 55, 17, 0, 21, 51, 99, 79], -0.2)):
            def low(t, g):
                return float((b * float(code4(t, 0.1)) + g * g * s + g * i).min())

            def f(t, g, n=n, aux=aux):
                nu = b * float(code4(t, 0.1)) + g * g * s + g * i
                return -stats.poisson.logpmf(n, np.maximum(nu, 0.0)).sum() - stats.norm.logpdf(t, aux)

            def profile(g):
                edge = optimize.brentq(low, -30.0, 30.0, args=(g,), xtol=1e-13) + 1e-12
                res = optimize.minimize_scalar(f, bounds=(edge, 8.0), args=(g,), method="bounded",
                                               options={"xatol": 1e-9})
                return min(res.fun, f(edge, g))
            ref = min(optimize.minimize_scalar(profile, bounds=(g, g + 0.1), method="bounded",
                                               options={"xatol": 1e-6}).fun
                      for g in (1.1, 1.2, 1.3, 4.0, 4.1)) - f(0.0, 0.0)
            _spec, (_m, _reg, prob) = bound(doc)
            ds = {"observed": n, "aux": [aux]}
            fit = prob.fit(ds)
            self.assertTrue(fit.ok, fit.reasons)
            depth = fit.nll - prob.nll_fn(ds)([0.0, 0.0])
            self.assertAlmostEqual(depth, ref, delta=1e-6, msg=(n, fit.x))
            on += fit.on_bound
        self.assertGreaterEqual(on, 2)

    def test_two_bins_at_zero_together(self):
        """A vertex: two bins reach 0 at the same g and nuisance value, and the minimum lies there."""
        doc = {"background": [10.0, 10.0, 100.0, 100.0], "observed": [0, 0, 100, 200], "signal": [8.0, 0.0, 0.0, 0.0],
               "interference": [-20.0, -10.0, 0.0, 50.0], "g_range": [-1.0, 3.0],
               "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}
        _p, _d, fit = self.check(doc, doc["observed"], 0.0, on_bound=True)
        self.assertAlmostEqual(fit.x[0], 1.25, delta=1e-9)
        self.assertAlmostEqual(float(code4(fit.x[1], 0.1)), 1.25, delta=1e-9)

    def test_minimum_close_to_a_kink_of_the_bound(self):
        """The review's model vfail: two empty bins take turns in setting the bound (kink at g = 0.87987), and the
        minimum on the bound lies at g = 0.88473, 0.04 sigma beyond the kink. A fit stalled across the bound was pinned
        at the kink as well and failed."""
        doc = {"background": [4.041549956815166, 5.97629979629035, 100.0, 100.0], "observed": [0, 0, 89, 131],
               "signal": [4.33857329847087, 1.1952599592580702, 0.0, 0.0], "g_range": [-1.0, 3.0],
               "interference": [-8.412328174882985, -7.846270642210799, 0.0, 34.71613964954474],
               "nuisances": [{"name": "k", "width": 0.1, "applies_to": "signal"}]}
        _p, _d, fit = self.check(doc, doc["observed"], -0.3772779934827208, on_bound=True)
        self.assertAlmostEqual(fit.x[0], 0.88473, delta=2e-4)
        prob = bound(doc)[1][2]
        self.assertTrue(any(abs(q[1] - 0.87987) < 1e-4 for q in prob.bound.pieces))
        rng = np.random.default_rng(44)
        nu = prob.bound.card.expected([0.86, 0.0])
        for _ in range(120):                    # 24 of 1500 such toys failed before
            ds = {"observed": [int(v) for v in rng.poisson(nu)], "aux": [float(rng.normal())]}
            self.assertTrue(prob.fit(ds).ok, ds)

    def test_plug_in_with_an_end_of_g_range_beyond_the_bound(self):
        """--theta-gen keeps the end as a grid value: a clean rejection that names it, not a failed fit (fc) or a
        traceback (cls). A generation point that allows the end still runs."""
        doc = {"background": [4.0, 100.0], "observed": [3, 97], "signal": [1.0, 0.0], "interference": [-5.0, -10.0],
               "g_range": [-1.0, 2.0]}
        for how in ("fc", "cls"):
            code, out = call(["interference-interval", "--construction", how, "--toys", "10", "--seed", "5",
                              "--points", "5", "--ensemble", "plug-in", "--theta-gen", "{}"], doc)
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("g_range end g = 2 ", out["error"])
        wide = {**doc, "g_range": [-1.0, 1.0625],
                "nuisances": [{"name": "k", "width": 0.1, "applies_to": "background"}]}
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "5", "--points",
                          "5", "--ensemble", "plug-in", "--theta-gen", '{"k": 2.0}'], wide)
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["rows"][-1]["g"], 1.0625)

    def test_last_grid_value_that_rounds_above_g_range(self):
        lo, hi = -3.3130845534648454, 1.9528049189577223
        self.assertGreater(lo + (hi - lo) * 8 / 8, hi)
        doc = {"background": [50.0, 80.0], "observed": [52, 77], "signal": [5.0, 1.0], "interference": [3.0, -2.0],
               "g_range": [lo, hi]}
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "5", "--points",
                          "9", *self.ENS], doc)
        self.assertEqual((code, out["failed_toys"], out["rows"][-1]["g"]), (0, 0, hi), out)
        beyond = {**doc, "background": [50.0, 8.0], "observed": [52, 7], "interference": [3.0, -8.0]}
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "10", "--seed", "5", "--points",
                          "9", "--ensemble", "plug-in", "--theta-gen", "{}"], beyond)
        self.assertEqual(code, 2, out)                      # the end is recognized as the end of g_range
        self.assertIn("g_range end g = 1.9528", out["error"])

    def test_genuine_failures_still_fail(self):
        doc = study_case(observed=[96, 104, 70, 35, 0, 0, 30, 68, 101, 99])
        # a likelihood that does not depend on g: a singular Hessian inside and on the bound
        with mock.patch.object(rs._intervals().Problem, "nll_fn", lambda prob, dataset=None: lambda x: 0.0):
            code, out = call(["interference-interval", "--construction", "fc", "--toys", "5", "--seed", "1",
                              *self.ENS], doc)
        self.assertEqual(code, 1, out)
        self.assertEqual(item(out, "fit-converged")["result"], "fail")
        # a point below every verified minimum that did not end in one: the search has not found the minimum
        _spec, (_m, _reg, prob) = bound(doc)
        f = prob.nll_fn(None)
        good = prob.bound.global_fit(f, None, [], [], True)
        self.assertTrue(good.ok)
        lower = rs._intervals().Fit(good.x, good.nll - 1.0, False, ["line_search_stalled"])
        self.assertEqual(prob.bound.global_fit(f, None, [lower], [], True).reasons, ["lower_point_without_minimum"])

    def test_bound_point_is_rejected_when_not_a_minimum(self):
        """The KKT conditions decide: the likelihood falls away from the bound, or along it."""
        doc = study_case(slope=0.6, nuisances=[{"name": "k", "width": 0.1, "applies_to": "background"}])
        _spec, (_m, _reg, prob) = bound(doc)
        iv, search = rs._intervals(), prob.bound
        n = [100] * 4 + [0, 0] + [100] * 4       # no event in the peak, no deficit beside it
        f = prob.nll_fn({"observed": n, "aux": [0.0]})
        piece = next(p for p in search.pieces if p[0] <= 1.2 <= p[1])
        x = [1.2, 0.0]
        self.assertTrue(search._put(x, search.rho(1.2, piece[2]) + 1e-12))
        to_x, u0, lower, upper, _a = search._chart(x, piece, True, n)

        def h(u):
            return math.inf if any(lb is not None and v < lb for v, lb in zip(u, lower)) else f(to_x(u))
        slope = (h([u0[0] + 1e-3, 0.0]) - h([u0[0] - 1e-3, 0.0])) / 2e-3
        self.assertGreater(abs(slope), 0.1)                             # the likelihood falls along the bound
        full = iv._bounded_fit(h, [u0[0], 0.0], [0, 1], lower, upper)
        self.assertTrue(full.ok)
        self.assertGreater(abs(full.x[0] - u0[0]), 1.0)                 # so the fit leaves that point
        self.assertLess(full.nll, h([u0[0], 0.0]) - 0.1)
        away = iv.boundary_minimum(lambda u: -u[0] + u[0] ** 2, [0.0], 0, 0.0)
        self.assertFalse(away.ok)                                       # falls away from the bound


if __name__ == "__main__":
    unittest.main()
