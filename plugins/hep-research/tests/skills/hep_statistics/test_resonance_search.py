"""hep-statistics DOM-8: resonance_search.py (BumpHunter, template scans in mass and width with the look-elsewhere
expansion, signal plus interference with both signs of the coupling). SYNTHETIC.

Four-part set (spec 7.1):
- oracles: the closed-form null of the constant-ratio interference test against direct quadrature of the bounded
  Gaussian model; d, sigma_g, sigma_h against hand formulas (with a profiled background nuisance); the excluded g
  intervals against a dense evaluation of b + g^2 S + g I; q at g = 0 against a fine grid scan of -ln L in g (a data
  set whose deeper minimum lies on the side opposite to the slope at 0); the exact symmetry nu(g) = nu(-g - r); the
  BumpHunter window statistic against a scalar loop over windows; the scan field against look_elsewhere.q0_scan and
  Gaussian templates against their closed-form bin integrals; moment morphing of Gaussians closes;
- coverage (small): the toy local p of the interference test against the closed form in an interference-dominated
  setting, and the mean of q over background-only toys; the preregistered studies carry the acceptance;
- negative benchmarks: a physical region with a negative expectation is refused (exit 1); an asymptotic request
  outside the closed-form regimes, or a global p over points without toys, is incomplete (exit 3); a morphing that does
  not close fails (exit 1); malformed inputs are rejected (exit 2);
- labels and ledger: [General method], every ledger item is a declared condition of the operation, the contract
  equals the generated table, a negative-expectation region is recorded with its excluded intervals, and the ledger
  reaches result_artifact.py and the publication gate unchanged.
"""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))

import look_elsewhere as le  # noqa: E402
import resonance_search as rs  # noqa: E402
from contracts.validate import publication_gate, validate_artifact  # noqa: E402
from core.stats import applicability  # noqa: E402

NORMAL = NormalDist()
B10 = [100.0] * 10
S10 = [1.0, 3.0, 8.0, 15.0, 20.0, 15.0, 8.0, 3.0, 1.0, 0.5]
I10 = [-2.0, -5.0, -10.0, -20.0, -5.0, 10.0, 20.0, 10.0, 5.0, 2.0]
OBS10 = [100, 98, 95, 90, 102, 110, 115, 103, 101, 100]


def call(args, doc=None):
    with tempfile.TemporaryDirectory() as work_dir:
        argv = list(args)
        if doc is not None:
            p = Path(work_dir) / "in.json"
            p.write_text(json.dumps(doc))
            argv += ["--input", str(p)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = rs.main(argv)
    return code, json.loads(buf.getvalue())


def interference_doc(**kw):
    doc = {"background": B10, "observed": OBS10, "signal": S10, "interference": I10, "g_range": [-4.0, 4.0]}
    doc.update(kw)
    return doc


def bound(doc, ensemble=None):
    spec = rs.load_interference(doc, True)
    return spec, rs._bind(spec, spec["points"][0], ensemble)


class ClosedForm(unittest.TestCase):
    def quadrature(self, u, d):
        """P(q > u) for z ~ N(0, 1) bounded below at -d: q = z^2 above, d (-2 z - d) below."""
        n, lo, hi = 400000, -12.0, 12.0
        h = (hi - lo) / n
        tot = 0.0
        for k in range(n):
            z = lo + (k + 0.5) * h
            q = z * z if z >= -d else d * (-2.0 * z - d)
            if q > u:
                tot += math.exp(-0.5 * z * z)
        return tot * h / math.sqrt(2 * math.pi)

    def test_against_quadrature_and_limits(self):
        for d in (0.3, 1.5):
            for u in (0.5, 4.0, 9.0):
                with self.subTest(d=d, u=u):
                    self.assertAlmostEqual(rs.closed_form_p(u, d), self.quadrature(u, d), delta=2e-5)
        for u in (1.0, 4.0):
            self.assertAlmostEqual(rs.closed_form_p(u, 0.0), 1 - NORMAL.cdf(math.sqrt(u)), places=14)
            self.assertAlmostEqual(rs.closed_form_p(u, None), 2 * (1 - NORMAL.cdf(math.sqrt(u))), places=14)
            self.assertAlmostEqual(rs.closed_form_p(u, 3.0), 2 * (1 - NORMAL.cdf(math.sqrt(u))), places=14)  # u <= d^2
        d = 1.2
        self.assertAlmostEqual(rs.closed_form_p(d * d - 1e-12, d), rs.closed_form_p(d * d + 1e-12, d), places=9)

    def test_regime_constant_ratio(self):
        r = -0.6
        spec, (model, reg, _prob) = bound(interference_doc(interference=[r * s for s in S10], g_range=[-3.0, 3.0]))
        sigma_h = math.fsum(s * s / b for s, b in zip(S10, B10)) ** -0.5
        self.assertTrue(reg["constant_ratio"] and reg["symmetric"])
        self.assertAlmostEqual(reg["sigma_h"], sigma_h, places=6)
        self.assertAlmostEqual(reg["r"], r, places=12)
        self.assertAlmostEqual(reg["d"], (r * r / 4) / sigma_h, places=6)
        self.assertAlmostEqual(reg["d"], abs(r) / (4 * reg["sigma_g"]), places=6)  # d = |r| / (4 sigma_g)
        self.assertEqual(reg["closed_form"], "constant-ratio")

    def test_regime_profiled_nuisance_and_dominance(self):
        w = 0.05
        doc = interference_doc(nuisances=[{"name": "kb", "width": w, "applies_to": "background"}])
        _spec, (_model, reg, _prob) = bound(doc)
        i, b = np.asarray(I10), np.asarray(B10)
        j = np.array([[np.sum(i * i / b), np.sum(i * w * b / b)], [np.sum(i * w * b / b), np.sum((w * b) ** 2 / b) + 1]])
        self.assertAlmostEqual(reg["sigma_g"], math.sqrt(1 / (j[0, 0] - j[0, 1] ** 2 / j[1, 1])), places=5)
        self.assertFalse(reg["constant_ratio"])
        self.assertIsNone(reg["closed_form"])
        _spec, (_m, reg2, _p) = bound(interference_doc(signal=[1e-4 * s for s in S10]))
        self.assertLessEqual(reg2["kappa"], rs.KAPPA_MAX)
        self.assertTrue(reg2["interference_dominated"])
        self.assertIsNone(reg2["closed_form"])  # the chi2_1 route of dominance is not studied: toys decide

    def test_kappa_crosses_proposal(self):
        """kappa = 3 sigma_g^2 / sigma_h against the hand formula on both sides of 0.05; the flag flips, the route
        does not (different shapes: asymptotic request incomplete without toys on both sides)."""
        sig_g2 = 1.0 / math.fsum(i * i / b for i, b in zip(I10, B10))
        seen = []
        for scale in (0.05, 0.08):   # kappa about 0.040 and 0.064
            sig = [scale * s for s in S10]
            sig_h = math.fsum(s * s / b for s, b in zip(sig, B10)) ** -0.5
            _spec, (_m, reg, _p) = bound(interference_doc(signal=sig))
            self.assertAlmostEqual(reg["kappa"], 3 * sig_g2 / sig_h, places=6)
            seen.append(reg["kappa"] <= rs.KAPPA_MAX)
            self.assertEqual(reg["interference_dominated"], reg["kappa"] <= rs.KAPPA_MAX)
            code, out = call(["interference-test", "--asymptotic"], interference_doc(signal=sig))
            self.assertEqual(code, 3, out)
            self.assertNotIn("asymptotic_p", out["points"][0])
        self.assertEqual(seen, [True, False])


class Positivity(unittest.TestCase):
    def test_excluded_intervals_match_dense_evaluation(self):
        b, s, i = [5.0, 5.0, 3.0], [1.0, 0.0, 2.0], [-6.0, 1.0, 0.0]
        exc = rs._excluded(b, s, i, -10.0, 10.0)
        for g in np.linspace(-10, 10, 4001):
            neg = any(bk + g * g * sk + g * ik < 0 for bk, sk, ik in zip(b, s, i))
            inside = any(a < g < c for a, c in exc)
            on_edge = any(min(abs(g - a), abs(g - c)) < 1e-9 for a, c in exc)
            if not on_edge:
                self.assertEqual(neg, inside, g)

    def test_negative_region_recorded_and_physical_region_refused(self):
        doc = interference_doc(interference=[-30.0] * 10, g_range=[-4.0, 8.0])
        code, out = call(["interference-test", "--asymptotic"], doc)
        item = next(x for x in out["assumption_ledger"] if x["name"] == "expected-yield-positive")
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertTrue(out["positivity"][0]["excluded_g"])
        code, out = call(["interference-test", "--asymptotic"], dict(doc, physical_region=[-1.0, 8.0]))
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "refused")


class Fits(unittest.TestCase):
    def test_q_matches_grid_scan_with_two_minima(self):
        # deeper minimum on the negative side while the slope at 0 points to g > 0
        s = [10.0] * 6
        i = [4.0, 4.0, 4.0, -1.0, -1.0, -1.0]
        g_true = -1.5
        nu = [100 + g_true * g_true * a + g_true * c for a, c in zip(s, i)]
        doc = {"background": [100.0] * 6, "observed": [int(round(v)) for v in nu], "signal": s, "interference": i,
               "g_range": [-4.0, 4.0]}
        spec, (model, _reg, prob) = bound(doc)
        q, glob = rs.q_at_zero(prob)
        grid = np.linspace(-4, 4, 80001)
        nll = [model.nll([g]) for g in grid]
        k = int(np.argmin(nll))
        self.assertAlmostEqual(glob.x[0], grid[k], delta=2e-4)
        self.assertAlmostEqual(q, 2 * (model.nll([0.0]) - nll[k]), delta=1e-6)

    def test_exact_symmetry(self):
        r = 0.8
        spec, (model, reg, _p) = bound(interference_doc(interference=[r * x for x in S10]))
        card = __import__("core.stats.model_spec", fromlist=["x"])._Card(model.doc, model.parameters)
        for g in (0.3, 1.1, -2.0):
            self.assertTrue(np.allclose(card.expected([g]), card.expected([-g - r]), rtol=1e-12))
        code, out = call(["interference-test", "--asymptotic"], interference_doc(interference=[r * x for x in S10]))
        self.assertEqual(out["points"][0]["also_tests"]["g"], -r)
        self.assertIn("two-branch-symmetry", " ".join(out["warnings"]))


class Windows(unittest.TestCase):
    def test_bumphunter_against_scalar_loop(self):
        from scipy import stats
        rng = np.random.default_rng(3)
        b = rng.uniform(5, 30, 25)
        n = rng.poisson(b * np.where(np.arange(25) // 4 == 3, 1.8, 1.0))
        for sides in rs.SIDES:
            t, w, s = (x[0] for x in rs.window_statistic([n], b, 1, 8, sides))
            best = (0.0, None)
            for width in range(1, 9):
                for a in range(0, 25 - width + 1):
                    nn, bb = n[a:a + width].sum(), b[a:a + width].sum()
                    vals = []
                    if sides in ("excess", "both") and nn > bb:
                        vals.append(-math.log(stats.poisson.sf(nn - 1, bb)))
                    if sides in ("deficit", "both") and nn < bb:
                        vals.append(-math.log(stats.poisson.cdf(nn, bb)))
                    for v in vals:
                        if v > best[0] + 1e-12:
                            best = (v, (width, a))
            with self.subTest(sides=sides):
                self.assertAlmostEqual(t, best[0], places=9)
                self.assertEqual((int(w), int(s)), best[1])

    def test_bumphunter_cli(self):
        b = [20.0] * 30
        n = [20] * 30
        n[12:15] = [45, 50, 44]
        code, out = call(["bumphunter", "--toys", "200", "--seed", "4", "--max-width", "6"],
                         {"background": b, "observed": n})
        self.assertEqual(code, 0, out)
        self.assertEqual(out["best_window"]["first_bin"], 12)
        self.assertEqual(out["best_window"]["width_bins"], 3)
        self.assertEqual(out["global"]["exceedances"], 0)
        self.assertIn("upper_bound_95", out["global"])
        code2, out2 = call(["bumphunter", "--toys", "200", "--seed", "4", "--max-width", "6"],
                           {"background": b, "observed": n})
        self.assertEqual(out, out2)  # seeded


def scan_doc(widths, masses, obs=None, nb=60):
    edges = [k / nb for k in range(nb + 1)]
    return {"background": [40.0] * nb, "observed": obs or [40] * nb, "bin_edges": edges,
            "signal": {"kind": "gaussian", "masses": masses, "widths": widths}}


class Scan(unittest.TestCase):
    def test_templates_and_field_oracle(self):
        doc = scan_doc([0.03, 0.05], [0.3, 0.5, 0.7])
        tp = rs.templates_for(doc, 60)
        e = doc["bin_edges"]
        for wi, w in enumerate([0.03, 0.05]):
            for mi, m in enumerate([0.3, 0.5, 0.7]):
                raw = [NORMAL.cdf((e[k + 1] - m) / w) - NORMAL.cdf((e[k] - m) / w) for k in range(60)]
                tot = sum(raw)
                self.assertTrue(np.allclose(tp["templates"][wi][mi], [x / tot for x in raw], atol=1e-12))
        rng = np.random.default_rng(5)
        n = rng.poisson(40.0, (7, 60))
        f = rs.scan_fields(n, [40.0] * 60, tp["templates"])
        ref = le.q0_scan(n.astype(float), np.full(60, 40.0), np.asarray(tp["templates"]).reshape(6, 60))
        self.assertTrue(np.allclose(f.reshape(7, 6), ref, rtol=0, atol=1e-12))

    def test_morph_closes_and_fails(self):
        nb = 60
        e = [k / nb for k in range(nb + 1)]

        def gauss(m, w):
            raw = [NORMAL.cdf((e[k + 1] - m) / w) - NORMAL.cdf((e[k] - m) / w) for k in range(nb)]
            return raw
        ref = [{"mass": m, "template": gauss(m, 0.04)} for m in (0.2, 0.4, 0.6, 0.8)]
        doc = {"background": [40.0] * nb, "observed": [40] * nb, "bin_edges": e,
               "signal": {"kind": "morph", "method": "moment", "reference": ref, "masses": [0.2, 0.3, 0.5, 0.8]}}
        code, out = call(["scan", "--toys", "50", "--seed", "2"], doc)
        self.assertEqual(code, 0, out)
        self.assertLess(max(c["l1_distance"] for c in out["signal"]["closure"]), 1e-4)
        bad = json.loads(json.dumps(doc))
        bad["signal"]["reference"][1]["template"] = gauss(0.25, 0.02)
        code, out = call(["scan", "--toys", "50", "--seed", "2"], bad)
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")

    def test_scan_two_d_lee(self):
        obs = [40] * 60
        obs[28:32] = [62, 70, 68, 60]
        code, out = call(["scan", "--toys", "400", "--seed", "8"],
                         scan_doc([0.03, 0.04, 0.05], [0.2 + 0.01 * k for k in range(61)], obs))
        self.assertEqual(code, 0, out)
        lee = out["global"]["look_elsewhere"]
        self.assertEqual(lee["method"], "euler-characteristic")
        self.assertGreater(lee["n1"], 0)
        self.assertGreaterEqual(out["global"]["p"], out["best"]["local_p"])
        names = {i["name"] for i in out["assumption_ledger"]}
        self.assertTrue({"grid-resolution", "lee-domain", "lee-toy-check", "asymptotic-counts"} <= names)


class Toys(unittest.TestCase):
    def test_null_toys_interference_dominated(self):
        doc = interference_doc(signal=[1e-4 * s for s in S10], observed=[100] * 10)
        spec, (model, reg, prob) = bound(doc)
        self.assertTrue(reg["interference_dominated"])
        rng = np.random.default_rng(11)
        qs = [rs.q_at_zero(prob, {"observed": [int(v) for v in rng.poisson(B10)]})[0] for _ in range(300)]
        self.assertTrue(all(math.isfinite(q) for q in qs))
        self.assertAlmostEqual(float(np.mean(qs)), 1.0, delta=0.25)  # chi2_1 mean
        code, out = call(["interference-test", "--toys", "300", "--seed", "6", "--ensemble", "plug-in",
                          "--theta-gen", "{}", "--asymptotic"], dict(doc, observed=OBS10))
        self.assertEqual(code, 0, out)
        row = out["points"][0]
        self.assertNotIn("asymptotic_p", row)  # different shapes: no asymptotic p, the toys decide
        p_toy = row["local_p_toys"]["p"]
        se = math.sqrt(max(p_toy * (1 - p_toy), 1e-3) / 300)
        self.assertLess(abs(2 * (1 - NORMAL.cdf(math.sqrt(row["q"]))) - p_toy), 4 * se + 0.02)
        self.assertEqual(out["toys"]["generation"]["nuisances"], {})

    def test_points_global_from_toys(self):
        pts = [{"label": f"m{k}", "signal": S10[k:] + S10[:k], "interference": I10[k:] + I10[:k]} for k in (0, 2, 4)]
        doc = {"background": B10, "observed": OBS10, "points": pts, "g_range": [-4.0, 4.0]}
        code, out = call(["interference-test", "--toys", "60", "--seed", "9", "--ensemble", "plug-in",
                          "--theta-gen", "{}"], doc)
        self.assertEqual(code, 0, out)
        qmax = max(r["q"] for r in out["points"])
        self.assertGreaterEqual(out["global"]["p"], min(r["local_p_toys"]["p"] for r in out["points"]))
        self.assertEqual(out["global"]["toys"], 60)
        self.assertGreater(qmax, 0)
        code, out = call(["interference-test", "--asymptotic"], doc)
        self.assertEqual(code, 3, out)
        self.assertIsNone(out["global"]["p"])

    def test_interval_fc_two_branches(self):
        r = -0.6
        doc = interference_doc(interference=[r * s for s in S10], g_range=[-3.0, 3.0])
        code, out = call(["interference-interval", "--construction", "fc", "--toys", "40", "--seed", "3",
                          "--ensemble", "plug-in", "--theta-gen", "{}", "--points", "7"], doc)
        self.assertIn(code, (0, 3), out)
        self.assertIn("allowed_branches", out)
        self.assertEqual(out["symmetry"]["r"], r)
        names = {i["name"] for i in out["assumption_ledger"]}
        self.assertIn("flip-flopping", names)


class Negative(unittest.TestCase):
    def test_asymptotic_outside_regime_is_incomplete(self):
        code, out = call(["interference-test", "--asymptotic"], interference_doc())
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "incomplete")
        self.assertNotIn("asymptotic_p", out["points"][0])
        item = next(x for x in out["assumption_ledger"] if x["name"] == "closed-form-regime")
        self.assertEqual(item["result"], "fail")

    def test_rejections(self):
        cases = [
            (["interference-test", "--asymptotic"], interference_doc(g_range=[0.0, 4.0])),
            (["interference-test", "--asymptotic"], interference_doc(observed=[1.5] + OBS10[1:])),
            (["interference-test", "--asymptotic"],
             interference_doc(nuisances=[{"name": "kb", "width": 1.5, "applies_to": "background"}])),
            (["interference-test", "--toys", "10", "--seed", "1"], interference_doc()),  # no ensemble
            (["interference-test", "--asymptotic"], interference_doc(physical_region=[0.5, 1.0])),
            (["interference-interval", "--construction", "wald", "--toys", "5", "--seed", "1", "--ensemble",
              "plug-in"], interference_doc()),
            (["scan", "--toys", "5", "--seed", "1"], scan_doc([0.03, 0.04], [0.5])),
            (["scan", "--toys", "5", "--seed", "1"], scan_doc([0.03], [0.5, 0.4])),
            (["bumphunter", "--toys", "5", "--seed", "1", "--max-width", "99"],
             {"background": [1.0] * 5, "observed": [1] * 5}),
            (["bumphunter", "--toys", "5", "--seed", "1"], {"background": [0.0] * 5, "observed": [1] * 5}),
            (["interference-test", "--toys", "5", "--seed", "1", "--ensemble", "plug-in"], interference_doc()),
            (["interference-test", "--toys", "5", "--seed", "1", "--ensemble", "conditional-fixed-aux",
              "--theta-gen", "{}"], interference_doc()),
            (["interference-test", "--toys", "5", "--seed", "1", "--ensemble", "plug-in", "--theta-gen",
              '{"kb": 1.0}'], interference_doc()),
        ]
        for argv, doc in cases:
            with self.subTest(argv=argv[0], doc=str(doc)[:80]):
                code, out = call(argv, doc)
                self.assertEqual(code, 2, out)
                self.assertEqual(out["status"], "rejected")


class Ledger(unittest.TestCase):
    def test_contract_table_and_ledger_names(self):
        ops = json.loads((ROOT / "contracts" / "tool_contracts" / "resonance_search.json").read_text())["operations"]
        for op in ops:
            self.assertEqual(applicability.load(rs.ENTRY, op["operation_id"]), op["applicability"])
        conds = {op["operation_id"]: {c["id"] for c in op["applicability"]["conditions"]} | {
            k for k, v in op["applicability"]["shared"].items() if v.get("applies")} for op in ops}
        code, out = call(["interference-test", "--toys", "20", "--seed", "1", "--ensemble", "plug-in",
                          "--theta-gen", "{}"], interference_doc())
        self.assertEqual(out["label"], "[General method]")
        self.assertLessEqual({i["name"] for i in out["assumption_ledger"]}, conds["interference-test"])

    def test_ledger_reaches_artifact_and_gate(self):
        spec = importlib.util.spec_from_file_location(
            "dom8_result_artifact", ROOT / "skills" / "hep-statistics" / "scripts" / "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        r = -0.6
        code, out = call(["interference-test", "--asymptotic"], interference_doc(interference=[r * s for s in S10]))
        self.assertEqual(code, 0, out)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="q", coverage_check="not-checked",
                            coverage_method="not studied (DOM-8 ledger probe)", coverage_value=None,
                            coverage_n_toys=None, label=["observed"], backend=None, poi=["g"], model=None, prior=None,
                            sampler=None, assume_status=None, artifact_id="dom8-ledger", objective="DOM-8",
                            created="2026-12-17")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        report = validate_artifact(art)
        self.assertTrue(report.ok, [f.code for f in report.findings])
        gate = publication_gate(art)
        names = {i["name"] for i in gate["ledger_summary"]}
        self.assertIn("two-branch-symmetry", names)


def item(out, name):
    return next(x for x in out["assumption_ledger"] if x["name"] == name)


LIN = {"background": [10000.0, 10000.0], "observed": [10000, 10000], "signal": [0.0, 0.0],
       "interference": [100.0, -100.0], "g_range": [-3.0, 3.0]}   # nu linear in g, sigma_g = 1 / sqrt(2)


def interval(construction, doc, toys="100", points="25", seed="31"):
    return call(["interference-interval", "--construction", construction, "--toys", toys, "--seed", seed,
                 "--ensemble", "conditional-fixed-aux", "--points", points], doc)


class Intervals(unittest.TestCase):
    """Interval oracles: with nu = b + g I at large counts the profile ratio is (g_hat - g)^2 / sigma_g^2, so the
    95% FC set is g_hat +- 1.96 sigma_g and the two-sided CLs limit solves 2 P(chi2_1 > g^2 / sigma_g^2) = 0.05
    (CLb about 1/2 far from 0): |g| = 2.24 sigma_g."""

    def test_fc_oracle_near_linear(self):
        code, out = interval("fc", LIN)
        self.assertEqual(code, 0, out)
        sg = out["regime"]["sigma_g"]
        self.assertAlmostEqual(sg, 2 ** -0.5, places=6)
        (a, c), = out["allowed_branches"]
        (a2, c2), = out["allowed_branches_outer"]
        for inner, outer in ((c, c2), (-a, -a2)):
            self.assertLessEqual(inner, 1.96 * sg + 0.3)        # inner end inside the true end (+ toy error)
            self.assertGreaterEqual(outer, 1.96 * sg - 0.3)     # outer end outside it
            self.assertAlmostEqual(outer - inner, 0.25, places=9)  # the next grid value

    def test_cls_oracle_and_unresolved(self):
        code, out = interval("cls", LIN)
        self.assertEqual(code, 0, out)
        sg = out["regime"]["sigma_g"]
        lim = 2.2414 * sg
        self.assertAlmostEqual(out["cls_limits"]["upper_g"], lim, delta=0.3)
        self.assertAlmostEqual(out["cls_limits"]["lower_g"], -lim, delta=0.3)
        self.assertEqual(len(out["allowed_branches"]), 1)
        g0 = next(r for r in out["rows"] if r["g"] == 0.0)
        self.assertIsNotNone(g0["cls"])  # both half-scans start at g = 0
        # an excess at g_hat = 2 sigma_g: on the negative side no background-only toy of 10 reaches t_obs
        shifted = dict(LIN, observed=[10141, 9859])
        code, out = interval("cls", shifted, toys="10", points="13")
        self.assertEqual(code, 3, out)
        self.assertIn("cls-unresolved", out["incomplete_reasons"])
        self.assertTrue(out["unresolved_g"])
        for r in out["rows"]:
            if r["g"] in out["unresolved_g"]:
                self.assertIsNone(r["accepted"])
        for a, c in out["allowed_branches"]:
            self.assertFalse(any(a <= g <= c for g in out["unresolved_g"]))

    def test_branches_split_at_excluded_interval(self):
        rows = [{"g": g, "accepted": True} for g in (-1.0, 0.0, 0.5, 4.0, 4.5)]
        self.assertEqual(rs._branches(rows, [[0.586, 3.414]]), [[-1.0, 0.5], [4.0, 4.5]])
        self.assertEqual(rs._branches(rows, []), [[-1.0, 4.5]])
        rows[1]["accepted"] = None   # unresolved ends a branch
        self.assertEqual(rs._branches(rows, []), [[-1.0, -1.0], [0.5, 4.5]])
        # the reviewer's probe: excluded (2 - sqrt 2, 2 + sqrt 2) between two accepted grid values
        doc = {"background": [2.0, 100.0, 100.0], "observed": [2, 100, 100], "signal": [1.0, 0.5, 0.2],
               "interference": [-4.0, 0.0, 0.0], "g_range": [-5.0, 5.0]}
        code, out = interval("fc", doc, toys="20", points="21", seed="7")
        self.assertIn(code, (0, 3), out)
        (e0, e1), = out["positivity"][0]["excluded_g"]
        self.assertAlmostEqual(e0, 2 - math.sqrt(2), places=12)
        for a, c in out["allowed_branches"] + out["allowed_branches_outer"]:
            self.assertFalse(a < e1 and c > e0, (a, c))

    def test_grid_edge_and_fit_on_bound(self):
        code, out = interval("fc", dict(LIN, g_range=[-0.5, 0.5]), toys="20", points="5")
        self.assertEqual(code, 0, out)
        self.assertEqual((item(out, "grid-edge")["result"], item(out, "grid-edge")["action"]), ("fail", "warned"))
        # a minimum on the positivity bound (a bin with no event where nu can reach 0) is a valid boundary minimum
        # (FUP5-DOM8; before, exit 1): test_resonance_boundary_minimum.py checks the numbers
        doc = {"background": [2.0, 100.0, 100.0], "observed": [0, 100, 100], "signal": [1.0, 0.5, 0.2],
               "interference": [-4.0, 0.0, 0.0], "g_range": [-5.0, 5.0]}
        code, out = interval("fc", doc, toys="5", points="5")
        self.assertEqual(code, 0, out)
        self.assertEqual(item(out, "fit-converged")["result"], "pass")
        code, out = call(["interference-test", "--toys", "20", "--seed", "4", "--ensemble",
                          "conditional-fixed-aux"], doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(item(out, "fit-converged")["result"], "pass")


class NonPass(unittest.TestCase):
    def test_interference_asymptotic_counts_and_toys_given(self):
        r = -0.6
        doc = interference_doc(interference=[r * s for s in S10])
        code, out = call(["interference-test", "--asymptotic"], doc)
        self.assertEqual(code, 0, out)
        tg = item(out, "toys-given")
        self.assertEqual(tg["result"], "not-checked")
        self.assertIn("constant I/S", tg["evidence"]["reason"])
        low = dict(doc, background=[5.0] * 10, observed=[5] * 10)
        code, out = call(["interference-test", "--asymptotic"], low)
        self.assertEqual(code, 3, out)
        self.assertEqual(item(out, "asymptotic-counts")["result"], "fail")
        self.assertNotIn("asymptotic_p", out["points"][0])

    def test_scan_warnings(self):
        nb = 60
        edges = [k / nb for k in range(nb + 1)]
        coarse = {"background": [0.5] * nb, "observed": [0] * nb, "bin_edges": edges,
                  "signal": {"kind": "gaussian", "masses": [0.2, 0.5, 0.8], "widths": [0.01]}}
        code, out = call(["scan", "--toys", "50", "--seed", "12"], coarse)
        self.assertEqual(code, 0, out)
        for name in ("asymptotic-counts", "grid-resolution", "lee-domain"):
            with self.subTest(name=name):
                self.assertEqual((item(out, name)["result"], item(out, name)["action"]), ("fail", "warned"))
        self.assertEqual(out["global"]["method"], "toys")

    def test_lee_toy_check_disagreement(self):
        from unittest import mock
        from core.stats import euler_characteristic as ec
        obs = [40] * 60
        obs[28:32] = [62, 70, 68, 60]
        doc = scan_doc([0.03, 0.04, 0.05], [0.2 + 0.01 * k for k in range(61)], obs)
        with mock.patch.object(ec, "toy_check", return_value={"outcome": "fails", "verdict": "disagrees"}):
            code, out = call(["scan", "--toys", "100", "--seed", "8"], doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(item(out, "lee-toy-check")["result"], "fail")
        self.assertEqual(out["global"]["method"], "toys")   # the expansion is not used

    def test_morph_without_closure_point(self):
        nb = 40
        e = [k / nb for k in range(nb + 1)]
        ref = [{"mass": m, "template": [NORMAL.cdf((e[k + 1] - m) / 0.03) - NORMAL.cdf((e[k] - m) / 0.03)
                                        for k in range(nb)]} for m in (0.2, 0.8)]
        doc = {"background": [50.0] * nb, "observed": [50] * nb, "bin_edges": e,
               "signal": {"kind": "morph", "method": "vertical", "reference": ref,
                          "masses": [0.2 + 0.05 * k for k in range(13)]}}
        code, out = call(["scan", "--toys", "20", "--seed", "2"], doc)
        self.assertEqual(code, 3, out)
        self.assertEqual(out["status"], "incomplete")
        self.assertEqual(item(out, "closure-point-available")["result"], "fail")

    def test_toys_reach_observed_ledger(self):
        b = [20.0] * 30
        n = [20] * 30
        n[12:15] = [45, 50, 44]
        code, out = call(["bumphunter", "--toys", "50", "--seed", "4", "--max-width", "6"],
                         {"background": b, "observed": n})
        self.assertEqual(code, 0, out)
        it = item(out, "toys-reach-observed")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertEqual(it["evidence"], {"exceedances": 0, "toys": 50})


if __name__ == "__main__":
    unittest.main()


ONE = {"background": [3.0], "observed": [5], "signal": [0.0], "interference": [1.0], "g_range": [-2.5, 10.0]}
# one bin: the counts are discrete, so toys whose count equals the observed one tie with the observed statistic


class ExactCounts(unittest.TestCase):
    """Seeded exact counts (step-8 review S6): every count is either recomputed independently from the same toys or
    pinned for the declared environment; ties with the observed statistic are present on purpose."""

    def test_bumphunter_counts_ties(self):
        b, n = [1.0, 1.0, 1.0], [3, 0, 0]
        code, out = call(["bumphunter", "--toys", "300", "--seed", "8", "--max-width", "2"],
                         {"background": b, "observed": n})
        self.assertEqual(code, 0, out)
        t = out["t_observed"]
        tt, _, _ = rs.window_statistic(rs._toy_counts(b, 0, 300, 8), b, 1, 2, "excess")
        ties = int(np.sum(np.abs(tt - t) <= 1e-12))
        self.assertGreater(ties, 0)
        self.assertEqual(out["global"]["exceedances"], int(np.sum(tt >= t - 1e-12)))
        self.assertEqual(out["global"]["exceedances"], 65)
        self.assertEqual(out["global"]["interval_95"], list(rs.clopper_pearson_95(65, 300)))

    def test_scan_counts_and_local_p(self):
        obs = [40] * 30
        obs[12:15] = [55, 60, 52]
        doc = scan_doc([0.05], [0.2 + 0.05 * k for k in range(13)], obs, nb=30)
        code, out = call(["scan", "--toys", "200", "--seed", "3"], doc)
        self.assertEqual(code, 0, out)
        q = out["best"]["q0"]
        self.assertEqual(out["best"]["local_p"], 0.5 * math.erfc(math.sqrt(q) / math.sqrt(2.0)))
        tmpl = rs.templates_for(doc, 30)["templates"]
        mx = rs.scan_fields(rs._toy_counts([40.0] * 30, 0, 200, 3), [40.0] * 30, tmpl).reshape(200, -1).max(axis=1)
        k = int(np.sum(mx >= q - 1e-9 * max(1.0, q)))
        self.assertEqual(out["global"]["toys"]["exceedances"], k)

    def test_interference_test_counts(self):
        args = ["interference-test", "--toys", "200", "--seed", "12", "--ensemble", "plug-in", "--theta-gen", "{}"]
        code, out = call(args, ONE)
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["points"][0]["q"], 2 * (3 - 5 + 5 * math.log(5 / 3)), places=6)
        self.assertEqual(out["points"][0]["local_p_toys"]["exceedances"], 70)   # toys with n = 5 tie
        pts = {"background": [3.0, 3.0], "observed": [5, 3], "g_range": [-2.5, 10.0],
               "points": [{"label": "a", "signal": [0.0, 0.0], "interference": [0.2, 1.0]},
                          {"label": "b", "signal": [0.0, 0.0], "interference": [1.0, 0.0]}]}
        code, out = call(args, pts)
        self.assertEqual(code, 0, out)
        self.assertEqual([r["local_p_toys"]["exceedances"] for r in out["points"]], [160, 70])
        self.assertEqual(out["global"]["exceedances"], 114)   # from the largest q (point b), not the first

    def test_cls_threshold(self):
        base = ["interference-interval", "--construction", "cls", "--toys", "100", "--seed", "5", "--ensemble",
                "plug-in", "--theta-gen", "{}", "--points", "9"]
        for cl, accepted in ((1 - (1 - 1e-6) / 46, True), (1 - (1 + 1e-6) / 46, False)):  # alpha brackets 1 / 46
            code, out = call(base + ["--cl", repr(cl)], ONE)
            self.assertIn(code, (0, 3), out)
            row = next(r for r in out["rows"] if r["g"] == 10.0)
            self.assertAlmostEqual(row["cls"], 1 / 46, places=12)
            with self.subTest(cl=cl):
                self.assertIs(row["accepted"], accepted)
            for r in out["rows"]:
                if r["cls"] is not None:
                    self.assertIs(r["accepted"], r["cls"] >= 1 - cl)

    def test_near_constant_ratio_and_starts(self):
        for eps, constant in ((1e-8, False), (1e-10, True)):
            inter = [-0.6 * s * (1 + eps * (k % 2)) for k, s in enumerate(S10)]
            _spec, (_m, reg, _p) = bound(interference_doc(interference=inter))
            with self.subTest(eps=eps):
                self.assertIs(reg["constant_ratio"], constant)
        _spec, (_m, reg, _p) = bound(interference_doc(interference=[-0.6 * s for s in S10]))
        self.assertIn(0.3, rs._g_starts(reg, [-4.0, 4.0]))   # -r / 2, the minimum of g^2 + r g


class ReviewFixes(unittest.TestCase):
    def test_cls_non_monotonic_and_mc_flag(self):
        doc = interference_doc(observed=[100] * 10, interference=[-2.0 * s for s in S10], g_range=[-1.0, 3.0])
        code, out = call(["interference-interval", "--construction", "cls", "--toys", "100", "--seed", "5",
                          "--ensemble", "conditional-fixed-aux", "--points", "9"], doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["allowed_branches"], [[0.0, 0.0], [2.0, 2.0]])
        self.assertIsNone(out["cls_limits"]["upper_g"])           # CLs accepted again at the partner g = 2
        self.assertEqual(out["cls_limits"]["not_reported"], ["upper_g"])
        self.assertIsNotNone(out["cls_limits"]["lower_g"])
        self.assertEqual((item(out, "cls-single-crossing")["result"], item(out, "cls-single-crossing")["action"]),
                         ("fail", "warned"))
        flagged = [r["g"] for r in out["rows"] if r["mc_straddles_alpha"]]
        self.assertEqual(item(out, "cls-mc-resolved")["evidence"]["g"], flagged)
        for r in out["rows"]:
            lo, hi = r["cls_mc_interval"]
            self.assertLessEqual(lo, r["cls"])
            self.assertIs(r["mc_straddles_alpha"], lo < 0.05 < hi)
        code, out = interval("cls", LIN)
        self.assertEqual(item(out, "cls-single-crossing")["result"], "pass")

    def test_overflow_rejected_and_tail_in_log_space(self):
        from scipy import stats
        code, out = call(["bumphunter", "--toys", "5", "--seed", "1"], {"background": [1e308, 1.0], "observed": [1, 1]})
        self.assertEqual(code, 2, out)
        code, out = call(["interference-test", "--asymptotic"], interference_doc(g_range=[-4.0, 1e7]))
        self.assertEqual(code, 2, out)
        for k, lam in ((30, 1.0), (200, 50.0), (3, 60.0), (0, 40.0)):
            ref = stats.poisson.logsf(k - 1, lam) if k > lam else stats.poisson.logcdf(k, lam)
            self.assertAlmostEqual(float(rs.log_poisson_tail([k], [lam], k > lam)[0]), ref, places=9)
        code, out = call(["bumphunter", "--toys", "5", "--seed", "1"], {"background": [1.0] * 3, "observed": [1, 500, 1]})
        self.assertEqual(code, 0, out)
        ln_p = 500 * math.log(1.0) - 1.0 - math.lgamma(501) + math.log(sum(math.prod(1 / (500 + i) for i in
                                                                                      range(1, j + 1))
                                                                            for j in range(40)))
        self.assertAlmostEqual(out["t_observed"], -ln_p, places=9)
        self.assertEqual(out["best_window"]["ln_local_p"], -out["t_observed"])
        self.assertEqual(out["best_window"]["local_p"], 0.0)
        self.assertIn("note", out["best_window"])
