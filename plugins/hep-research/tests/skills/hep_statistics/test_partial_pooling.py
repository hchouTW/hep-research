"""hep-statistics INF-5: skills/hep-statistics/scripts/partial_pooling.py (spec Part B section 6.2 INF-5).

Four-part test set (section 7.1), fast tier (the coverage acceptance is judged by the preregistered study `coverage2`,
docs/dev/hep-statistics-plan/studies/INF-5, development record):
- oracle: with equal standard errors the REML tau^2 is max(0, S^2 - s^2) (S^2 the sample variance), the Q-profile ends
  solve (G - 1) S^2 / (s^2 + tau^2) = chi2 quantile, and the mHK interval is the Student t interval of the mean; the
  REML maximum equals a dense grid search and the existing REML of core/simcal/pooling.py on the same linear model;
  the REML gradient equals a finite difference; the limits tau = 0 and tau -> infinity give complete pooling (every
  group at the inverse-variance mean, standard deviation 1 / sqrt(sum w)) and no pooling (y_g, s_g); the bayes
  posterior mean and quantiles of mu and the posterior means of theta_g equal a two-dimensional quadrature (within
  five Monte Carlo standard errors); the conditional draws reproduce both limits.
- coverage (smoke only): the study script at small N (schema, determinism, two partial runs merging to the one-run
  counts).
- negative benchmarks: rejected inputs (exit 2); few groups warn and recommend bayes; tau not identified fails; a
  boundary maximum without the KKT conditions fails; a pooled parameter on a bound in a group fit is refused; an
  unconverged group fit fails; a non-parabolic group profile warns; unconverged chains fail; no prior-sensitivity
  report is incomplete; group intervals route to bayes.
- label and ledger propagation: boundary-minimum (summary) at tau_hat = 0, the route and the R8 items reach
  result_artifact.py and the publication gate summary; the contract equals the generated table and passes
  tool_contract.check.
Metamorphic test (P1 not required; added): permuting the groups and shifting every estimate by c shift mu and the
shrunken estimates by c and leave tau unchanged. All inputs SYNTHETIC.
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
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    from scipy import stats as scipy_stats
except ImportError:  # pragma: no cover
    np = scipy_stats = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/partial_pooling.py"
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "INF-5"
OPERATIONS = ("reml", "bayes")
EIGHT = [(28.0, 15.0), (8.0, 10.0), (-3.0, 16.0), (7.0, 11.0), (-1.0, 9.0), (1.0, 11.0), (18.0, 10.0), (12.0, 18.0)]


def load_script(name, path=None):
    spec = importlib.util.spec_from_file_location(f"inf5_{name}", path or SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _strict(name):
    raise AssertionError(f"{name} in the JSON output (strict JSON has no NaN or Infinity)")


def cli(module, op, doc, *extra, appl=None, files=None):
    with tempfile.TemporaryDirectory() as td:
        for name, text in (files or {}).items():
            (Path(td) / name).write_text(text)
        path = Path(td) / "in.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        argv = [op, "--input", str(path), *extra]
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
    return code, json.loads(buf.getvalue(), parse_constant=_strict)


def item(out, name, source=None):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name
            and (source is None or i["source"].endswith(source))]
    return hits[0] if hits else None


def groups(pairs):
    return [{"name": f"g{k}", "estimate": y, "se": s} for k, (y, s) in enumerate(pairs)]


def uniform(lo, hi):
    return {"component": "uniform", "params": {"lower": lo, "upper": hi}}


def bayes_doc(pairs, mu=(-50.0, 50.0), tau=(0.0, 50.0), **kw):
    doc = {"groups": groups(pairs), "priors": {"mu": uniform(*mu), "tau": uniform(*tau)},
           "sensitivity": {"mu": [uniform(*mu)], "tau": [uniform(*tau)]}, "seed": 5}
    doc.update(kw)
    return doc


def chi2_group(name, ys, sigma, lower=None):
    par = {"name": "c", "role": "poi", "init": 1.0}
    if lower is not None:
        par["lower"] = lower
    n = len(ys)
    return {"name": name, "model": {"schema": "model-spec/1", "parameters": [par],
                                    "nll": {"family": "gaussian-chi2",
                                            "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"},
                                            "constants": "theta-free-dropped", "dropped_terms": ["ln det 2 pi C"]}},
            "data": {"x": list(range(n)), "y": list(ys),
                     "cov": [[sigma ** 2 if i == j else 0.0 for j in range(n)] for i in range(n)]}}


EXP_PLUGIN = '''import math
X = [0.5, 1.0, 1.5]

def nll(th, blocks):
    k, = th
    return 0.5 * math.fsum(((y - math.exp(-k * x)) / 0.05) ** 2 for y, x in zip(blocks["y"], X))
'''


def plugin_group(name, ys):
    return {"name": name, "model": {"schema": "model-spec/1",
                                    "parameters": [{"name": "c", "role": "poi", "init": 1.0, "lower": 0.01}],
                                    "nll": {"family": "user-supplied",
                                            "implementation": {"kind": "plugin", "ref": "decay.py:nll"},
                                            "constants": "theta-free-dropped", "dropped_terms": ["ln 2 pi"]}},
            "data": {"y": list(ys)}}


def quadrature(pairs, mu=(-50.0, 50.0), tau=(0.0, 50.0), n=1601):
    """Posterior of (mu, tau) on a grid (uniform priors): mean and quantiles of mu, posterior means of theta_g."""
    y = np.array([p[0] for p in pairs])
    s2 = np.array([p[1] for p in pairs]) ** 2
    m = np.linspace(*mu, n)
    t = np.linspace(*tau, n)
    M, T = np.meshgrid(m, t, indexing="ij")
    v = s2[None, None, :] + (T ** 2)[..., None]
    lp = -0.5 * np.sum(np.log(v) + (y[None, None, :] - M[..., None]) ** 2 / v, axis=-1)
    w = np.exp(lp - lp.max())
    w /= w.sum()
    pm = w.sum(axis=1)
    cdf = np.cumsum(pm)
    b = s2[None, None, :] / v
    th = M[..., None] + (1 - b) * (y[None, None, :] - M[..., None])
    return {"mean": float(np.sum(pm * m)), "q": lambda p: float(np.interp(p, cdf, m)),
            "theta": np.sum(w[..., None] * th, axis=(0, 1))}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Oracle(unittest.TestCase):
    def setUp(self):
        self.pp = load_script("partial_pooling")

    def test_equal_errors_closed_forms(self):
        pp = self.pp
        for y, s in (([0.3, 2.1, -1.4, 0.9, 3.0, -0.2], 0.5), ([1.0, 1.1, 0.9, 1.05], 0.5)):
            g = len(y)
            var = float(np.var(y, ddof=1))
            want = max(0.0, var - s * s)
            est = pp.reml_tau(y, [s] * g)
            self.assertAlmostEqual(est["tau2"], want, delta=1e-7 * max(1.0, want))
            self.assertEqual(est["at_zero"], want == 0.0)
            for cl in (0.68, 0.95):
                qp = pp.q_profile(y, [s] * g, cl)
                hi_q, lo_q = scipy_stats.chi2.ppf((1 + cl) / 2, g - 1), scipy_stats.chi2.ppf((1 - cl) / 2, g - 1)
                lo = math.sqrt(max(0.0, (g - 1) * var / hi_q - s * s))
                hi = math.sqrt(max(0.0, (g - 1) * var / lo_q - s * s))
                self.assertAlmostEqual(qp["lower"], lo, delta=1e-6 * max(1.0, lo))
                self.assertAlmostEqual(qp["upper"], hi, delta=1e-6 * max(1.0, hi))
                self.assertEqual(qp["degenerate"], hi == 0.0)   # [0, 0] is flagged, not read as tau = 0
                self.assertEqual("note" in qp, hi == 0.0)
            if want > 0:   # q = 1 at the REML estimate: the mHK interval is the t interval of the mean
                iv = pp.hartung_knapp_interval(y, [s] * g, want, 0.95)
                half = scipy_stats.t.ppf(0.975, g - 1) * math.sqrt(var / g)
                self.assertAlmostEqual(iv["lower"], float(np.mean(y)) - half, delta=1e-9)
                self.assertAlmostEqual(iv["upper"], float(np.mean(y)) + half, delta=1e-9)

    def test_weakly_active_boundary(self):
        """S^2 = s^2 exactly: the REML derivative at 0 vanishes; the second-order condition accepts tau_hat = 0."""
        est = self.pp.reml_tau([-1.0, 0.0, 1.0], [1.0, 1.0, 1.0])
        self.assertTrue(est["at_zero"])
        self.assertEqual(est["boundary"]["regime"], "weakly-active")
        self.assertTrue(est["boundary"]["kkt"])

    def test_reml_equals_dense_grid_and_gradient(self):
        pp = self.pp
        y = np.array([0.4, 2.5, -1.0, 1.7, 3.3, 0.1, -0.6])
        s = np.array([0.3, 0.6, 0.9, 0.4, 1.2, 0.5, 0.8])
        est = pp.reml_tau(y, s)
        grid = np.linspace(0, 16, 160001)
        ll = [pp.reml_loglik(y, s ** 2, t) for t in grid]
        self.assertAlmostEqual(est["tau2"], float(grid[int(np.argmax(ll))]), delta=2e-4)
        for t2 in (0.0, 0.7, est["tau2"], 5.0):
            h = 1e-5
            f = lambda u: pp.reml_loglik(y, s ** 2, u)  # noqa: E731
            fd = ((f(t2 + h) - f(t2 - h)) / (2 * h) if t2 > h else (-3 * f(t2) + 4 * f(t2 + h) - f(t2 + 2 * h)) / (2 * h))
            self.assertAlmostEqual(pp.reml_gradient(y, s ** 2, t2), fd, delta=1e-5)

    def test_reml_equals_simcal_pooling(self):
        """The existing REML of core/simcal/pooling.py (Fisher scoring on the linear mixed model) on y = 1 mu + I u +
        e, Var e = diag(s^2): the same tau_hat."""
        from core.simcal import pooling as PL
        pp = self.pp
        for y, s in (([0.4, 2.5, -1.0, 1.7, 3.3, 0.1], [0.3, 0.6, 0.9, 0.4, 1.2, 0.5]), (
                [1.0, 1.2, 0.9, 1.1, 1.05], [0.5, 0.6, 0.4, 0.5, 0.7])):
            g = len(y)
            lin = PL.Lin(y_work=np.asarray(y), X=np.ones((g, 1)), Z=np.eye(g), cols=[np.eye(g)],
                         V0=np.diag(np.asarray(s) ** 2), N=g, tau_bound=np.array([100.0]))
            ref = float(PL.reml(lin, intervals=False).tau_pool_hat[0])
            got = math.sqrt(pp.reml_tau(y, s)["tau2"])
            self.assertAlmostEqual(got, ref, delta=1e-5 * max(1.0, ref))

    def test_pooling_limits(self):
        """tau = 0: complete pooling; tau -> infinity: no pooling (spec INF-5 acceptance)."""
        pp = self.pp
        pairs = [(1.0, 0.5), (2.0, 1.0), (0.2, 0.4), (1.4, 0.8), (0.7, 0.3)]
        y, s = np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs])
        w = 1 / s ** 2
        fe = float(np.sum(w * y) / np.sum(w))
        code, out = cli(pp, "reml", {"groups": groups(pairs), "fixed_tau": 0})
        self.assertEqual(code, 0, out)
        for g in out["groups"]:
            self.assertAlmostEqual(g["shrunk"], fe, delta=1e-12)
            self.assertAlmostEqual(g["sd_plugin"], 1 / math.sqrt(float(np.sum(w))), delta=1e-12)
        self.assertAlmostEqual(out["mu"]["estimate"], fe, delta=1e-12)
        for fixed, tol in (("inf", 0.0), (1e6, 1e-6)):
            code, out = cli(pp, "reml", {"groups": groups(pairs), "fixed_tau": fixed})
            self.assertEqual(code, 0, out)
            for g, (yy, ss) in zip(out["groups"], pairs):
                self.assertAlmostEqual(g["shrunk"], yy, delta=tol + 1e-12)
                self.assertAlmostEqual(g["sd_plugin"], ss, delta=tol + 1e-12)

    def test_conditional_draws_limits(self):
        pp = self.pp
        rngs = [np.random.default_rng(k) for k in range(3)]
        mu = np.linspace(-1, 1, 20000)
        y, s = [3.0, -2.0, 0.5], [0.5, 1.0, 2.0]
        z = pp.conditional_draws(y, s, mu, np.zeros_like(mu), rngs)
        self.assertTrue(np.all(z == mu[:, None]))
        z = pp.conditional_draws(y, s, mu, np.full_like(mu, 1e9), rngs)
        for g in range(3):
            self.assertAlmostEqual(float(z[:, g].mean()), y[g], delta=5 * s[g] / math.sqrt(len(mu)))
            self.assertAlmostEqual(float(z[:, g].std()), s[g], delta=0.03 * s[g])

    def test_bayes_against_quadrature(self):
        pp = self.pp
        pairs = [(2.0, 1.0), (0.5, 0.8), (-1.0, 1.2), (1.5, 0.6), (3.0, 1.5)]
        code, out = cli(pp, "bayes", bayes_doc(pairs, mu=(-10.0, 10.0), tau=(0.0, 10.0), draws=8000, seed=21))
        self.assertEqual(code, 0, out)
        quad = quadrature(pairs, mu=(-10.0, 10.0), tau=(0.0, 10.0))
        mu = out["mu"]
        se_mean = mu["sd"] / math.sqrt(mu["ess_bulk"])
        self.assertLess(abs(mu["mean"] - quad["mean"]), 5 * se_mean)
        for p in ("0.025", "0.16", "0.5", "0.84", "0.975"):
            q = mu["quantiles"][p]
            self.assertLess(abs(q["value"] - quad["q"](float(p))), 5 * q["mcse"] + 1e-3, p)
        for g, want in zip(out["groups"], quad["theta"]):
            self.assertLess(abs(g["posterior_mean"] - want), 5 * g["posterior_sd"] / math.sqrt(g["ess_bulk"]))

    def test_bayes_pooling_limits(self):
        """A tau prior confined near 0 pools every theta_g to mu; a tau prior far above the spread leaves y_g."""
        pp = self.pp
        pairs = [(2.0, 1.0), (0.5, 0.8), (-1.0, 1.2), (1.5, 0.6), (3.0, 1.5)]
        code, out = cli(pp, "bayes", bayes_doc(pairs, mu=(-10.0, 10.0), tau=(0.0, 1e-6), draws=3000))
        self.assertEqual(code, 0, out)
        for g in out["groups"]:
            self.assertAlmostEqual(g["posterior_mean"], out["mu"]["mean"], delta=1e-5)
            self.assertAlmostEqual(g["shrinkage_mean"], 1.0, delta=1e-9)
        code, out = cli(pp, "bayes", bayes_doc(pairs, mu=(-1e5, 1e5), tau=(1e3, 1.001e3), draws=3000))
        self.assertEqual(code, 0, out)
        for g, (yy, ss) in zip(out["groups"], pairs):
            self.assertLess(abs(g["posterior_mean"] - yy), 5 * ss / math.sqrt(g["ess_bulk"]) + 1e-3)
            self.assertLess(g["shrinkage_mean"], 1e-5)

    def test_eight_groups_summary(self):
        """The eight-group example: tau_hat = 0 (a strict boundary maximum), mu at the inverse-variance mean,
        Cochran Q against its definition."""
        code, out = cli(self.pp, "reml", {"groups": groups(EIGHT)})
        self.assertEqual(code, 0, out)
        y = np.array([p[0] for p in EIGHT])
        w = 1 / np.array([p[1] for p in EIGHT]) ** 2
        fe = float(np.sum(w * y) / np.sum(w))
        self.assertEqual(out["tau"]["estimate"], 0.0)
        self.assertEqual(out["tau"]["boundary"]["regime"], "strict")
        self.assertAlmostEqual(out["mu"]["estimate"], fe, delta=1e-12)
        self.assertAlmostEqual(out["heterogeneity"]["Q"], float(np.sum(w * (y - fe) ** 2)), delta=1e-10)

    def test_model_form_equals_summary_form(self):
        """Stage 1 of the model form: a constant fitted to n points with error sigma gives the mean and sigma /
        sqrt(n), so the REML result equals the summary form of those numbers."""
        pp = self.pp
        spec = [("P1", [1.0, 1.2, 0.9], 0.2), ("P2", [1.5, 1.4], 0.2), ("P3", [0.8, 0.7, 0.9, 1.0], 0.3),
                ("P4", [1.1], 0.1), ("P5", [1.3, 1.25], 0.15)]
        code, out = cli(pp, "reml", {"parameter": "c", "groups": [chi2_group(*g) for g in spec]})
        self.assertEqual(code, 0, out)
        pairs = [(float(np.mean(ys)), sg / math.sqrt(len(ys))) for _, ys, sg in spec]
        _, ref = cli(pp, "reml", {"groups": groups(pairs)})
        for a, b in zip(out["stage1"], pairs):
            self.assertAlmostEqual(a["estimate"], b[0], delta=1e-7)
            self.assertAlmostEqual(a["se"], b[1], delta=1e-6)
        self.assertAlmostEqual(out["tau"]["estimate"], ref["tau"]["estimate"], delta=1e-5)
        self.assertAlmostEqual(out["mu"]["estimate"], ref["mu"]["estimate"], delta=1e-6)
        self.assertEqual(item(out, "stage1-gaussian")["result"], "pass")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Negative(unittest.TestCase):
    def setUp(self):
        self.pp = load_script("partial_pooling")

    def test_rejected_inputs(self):
        pp = self.pp
        good = groups([(1.0, 0.5), (2.0, 0.5), (1.5, 0.5)])
        bad = [{"groups": good[:1]}, {"groups": [dict(good[0], se=0.0)] + good[1:]},
               {"groups": [dict(good[0], name="g1")] + good[1:]}, {"groups": good, "extra": 1},
               {"groups": good, "group_intervals": True}, {"groups": good, "fixed_tau": -1},
               {"groups": good, "cl": [1.2]}, {"groups": good + [chi2_group("m", [1.0], 0.1)], "parameter": "c"},
               {"groups": good, "parameter": "c"}, "[1, 2]", '{"groups": [], "groups": []}']
        for doc in bad:
            code, out = cli(pp, "reml", doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), doc)
        bdoc = bayes_doc([(1.0, 0.5), (2.0, 0.5), (1.5, 0.5)])
        for change in ({"priors": {"mu": uniform(-5, 5)}}, {"priors": {"mu": uniform(-5, 5), "tau": uniform(-1, 5)}},
                       {"seed": -1}, {"chains": 1}, {"draws": 10}, {"fixed_tau": 0}):
            code, out = cli(pp, "bayes", dict(bdoc, **change))
            self.assertEqual((code, out["status"]), (2, "rejected"), change)
        code, out = cli(pp, "reml", {"groups": good}, appl={"overrides": [{"condition": "rhat-max", "value": 1.1,
                                                                            "justification": "x"}]})
        self.assertEqual(code, 2, out)

    def test_few_groups_warn_and_recommend_bayes(self):
        code, out = cli(self.pp, "reml", {"groups": groups([(1.0, 0.5), (2.5, 0.5), (1.5, 0.5)])})
        self.assertEqual((code, out["status"]), (0, "ok"))
        it = item(out, "groups-min")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
        self.assertTrue(any("bayes" in w for w in out["warnings"]))
        code, out = cli(self.pp, "reml", {"groups": groups([(1.0, 0.5), (2.5, 0.5), (1.5, 0.5)])},
                        appl={"declarations": [{"name": "groups-independent", "justification": "separate runs"}]})
        self.assertEqual(item(out, "groups-independent")["action"], "declared")

    def test_tau_not_identified_fails(self):
        with mock.patch.object(self.pp, "TMAX_FACTOR", 1e-3):
            code, out = cli(self.pp, "reml", {"groups": groups([(0.0, 0.1), (5.0, 0.1), (10.0, 0.1), (-3.0, 0.1),
                                                                (7.0, 0.1), (2.0, 0.1)])})
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(item(out, "tau-identified")["result"], "fail")
        self.assertNotIn("mu", out)

    def test_boundary_without_kkt_fails(self):
        real = self.pp.reml_tau

        def fake(y, s):
            r = real(y, s)
            r["boundary"] = dict(r["boundary"], kkt=False)
            return r
        with mock.patch.object(self.pp, "reml_tau", fake):
            code, out = cli(self.pp, "reml", {"groups": groups(EIGHT)})
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertIsNone(item(out, "boundary-minimum"))
        self.assertNotIn("intervals", out["tau"])

    def test_stage1_refusals_and_warnings(self):
        pp = self.pp
        good = [chi2_group(f"P{k}", [1.0 + 0.1 * k, 1.1], 0.2) for k in range(4)]
        code, out = cli(pp, "reml", {"parameter": "c", "groups": good + [chi2_group("B", [-0.5, -0.4], 0.1, lower=0.0)]})
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(item(out, "stage1-interior")["evidence"]["groups_on_bound"], ["B"])
        line = {"name": "L", "model": {"schema": "model-spec/1", "parameters": [
            {"name": "c", "role": "poi", "init": 1.0}, {"name": "b", "role": "nuisance", "init": 0.0}],
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/line"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det 2 pi C"]}},
            "data": {"x": [1.0], "y": [1.0], "cov": [[0.01]]}}
        code, out = cli(pp, "reml", {"parameter": "c", "groups": good + [line]})
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(item(out, "stage1-converged")["evidence"]["groups_failed"], ["L"])
        decays = [plugin_group(f"D{k}", [math.exp(-k2 * x) for x in (0.5, 1.0, 1.5)])
                  for k, k2 in enumerate((0.3, 0.35, 0.4, 0.45, 0.5))]
        code, out = cli(pp, "reml", {"parameter": "c", "groups": decays}, "--allow-plugin",
                        files={"decay.py": EXP_PLUGIN})
        self.assertEqual(code, 0, out)
        it = item(out, "stage1-gaussian")
        self.assertEqual((it["result"], it["action"]), ("fail", "warned"), it)
        self.assertGreater(it["evidence"]["value"], 0.1)

    def test_bayes_unconverged_and_incomplete(self):
        pp = self.pp
        pairs = [(2.0, 1.0), (0.5, 0.8), (-1.0, 1.2), (1.5, 0.6), (3.0, 1.5)]
        code, out = cli(pp, "bayes", bayes_doc(pairs, draws=60, burn=0, chains=4, seed=3))
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(item(out, "rhat-max")["result"] if item(out, "ess-bulk-min")["result"] == "pass"
                         else item(out, "ess-bulk-min")["result"], "fail")
        doc = bayes_doc(pairs, mu=(-10.0, 10.0), tau=(0.0, 10.0), draws=5000)
        del doc["sensitivity"]
        code, out = cli(pp, "bayes", doc)
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_group_intervals_route_to_bayes(self):
        pp = self.pp
        pairs = [(2.0, 1.0), (0.5, 0.8), (-1.0, 1.2), (1.5, 0.6), (3.0, 1.5)]
        sub = {k: v for k, v in bayes_doc(pairs, mu=(-10.0, 10.0), tau=(0.0, 10.0), draws=3000).items()
               if k != "groups"}
        code, out = cli(pp, "reml", {"groups": groups(pairs), "group_intervals": True, "bayes": sub})
        self.assertEqual(code, 0, out)
        it = item(out, "group-intervals-plugin")
        self.assertEqual((it["action"], it["method_switched_to"]), ("method-switched", "bayes"))
        self.assertEqual(out["method_switched_to"], {"group_intervals": "bayes"})
        self.assertIn("0.95", out["bayes"]["groups"][0]["intervals"])
        self.assertTrue(item(out, "rhat-max", "partial-pooling-bayes_route"))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Metamorphic(unittest.TestCase):
    def test_shift_and_permutation(self):
        pp = load_script("partial_pooling")
        pairs = [(0.4, 0.3), (2.5, 0.6), (-1.0, 0.9), (1.7, 0.4), (3.3, 1.2), (0.1, 0.5)]
        c = 7.25
        perm = [3, 0, 5, 1, 4, 2]
        moved = [(pairs[k][0] + c, pairs[k][1]) for k in perm]
        _, a = cli(pp, "reml", {"groups": groups(pairs)})
        _, b = cli(pp, "reml", {"groups": groups(moved)})
        self.assertAlmostEqual(a["tau"]["estimate"], b["tau"]["estimate"], delta=1e-7)
        self.assertAlmostEqual(a["mu"]["estimate"] + c, b["mu"]["estimate"], delta=1e-7)
        for j, k in enumerate(perm):
            self.assertAlmostEqual(a["groups"][k]["shrunk"] + c, b["groups"][j]["shrunk"], delta=1e-7)
        for cl in ("0.68", "0.95"):
            self.assertAlmostEqual(a["tau"]["intervals"][cl]["upper"], b["tau"]["intervals"][cl]["upper"], delta=1e-7)
            self.assertAlmostEqual(a["mu"]["intervals"][cl]["lower"] + c, b["mu"]["intervals"][cl]["lower"],
                                   delta=1e-7)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Coverage(unittest.TestCase):
    def test_study_script_smoke(self):
        """The study script at small N: every key in every chunk, determinism, two partial runs merge to one run."""
        st = load_script("coverage", STUDY / "coverage.py")
        prereg = json.loads((STUDY / "coverage2.prereg.json").read_text())
        # seeds 7 and 8, not the study's: the smoke test evaluates no preregistered item
        small = dict(prereg, seed=7, tool_seed=8, bayes=dict(prereg["bayes"], draws=400))
        one = st.run(small, 0, 2)
        again = st.run(small, 0, 2)
        self.assertEqual(one, again)
        parts = [st.run(small, 0, 1), st.run(small, 1, 2)]
        self.assertEqual({k: parts[0][k] + parts[1][k] for k in one}, one)
        self.assertTrue(all(isinstance(v, int) for v in one.values()))
        self.assertFalse([k for k in one if any(w in k for w in ("seed", "mean", "median"))])
        res = st.verdict(small, one)
        self.assertEqual(res["verdict"], "inconclusive")   # 2 items, too few for a verdict
        self.assertEqual(res["m"], prereg["m"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def artifact(self, out, paradigm="frequentist"):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm=paradigm, construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (INF-5 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="inf5-ledger",
                            objective="INF-5", created="2026-12-10")
        return ra.build(out, a, None)

    def test_boundary_and_route_reach_the_gate_summary(self):
        pp = load_script("partial_pooling")
        pairs = [(1.0, 1.0), (1.2, 1.0), (0.9, 1.0), (1.1, 1.0), (1.05, 1.0)]
        sub = {k: v for k, v in bayes_doc(pairs, mu=(-10.0, 10.0), tau=(0.0, 10.0), draws=3000).items()
               if k != "groups"}
        code, out = cli(pp, "reml", {"groups": groups(pairs), "group_intervals": True, "bayes": sub})
        self.assertEqual(code, 0, out)
        bm = item(out, "boundary-minimum")
        self.assertEqual((bm["source"], bm["result"], bm.get("summary")), ("numerical-guard", "pass", True))
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {(i["name"], i.get("source")): i for i in publication_gate(art)["ledger_summary"]}
        names = {k[0] for k in summary}
        self.assertIn("boundary-minimum", names)
        self.assertIn("group-intervals-plugin", names)
        self.assertIn("groups-independent", names)

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "partial_pooling.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
