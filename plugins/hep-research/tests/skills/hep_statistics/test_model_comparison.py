"""hep-statistics INF-4: skills/hep-statistics/scripts/model_comparison.py (spec Part B section 6.2 INF-4).

Four-part test set (section 7.1), fast tier (the acceptance is judged by the preregistered studies boundary_mixture,
davies_negative and nonnested_size; docs/dev/hep-statistics-plan/studies/INF-4, development record):
- oracle: the chi-bar-square weights equal the closed forms (b = 1: 1/2, 1/2; b = 2: 1/4 -+ asin(rho)/(2 pi), 1/2;
  b = 3 independent: binomial(3, j)/8) and a Monte Carlo projection onto the cone (b = 3, correlated); the mixture
  tail equals 1/2 chi2_1.sf; q of a linear Gaussian model equals the closed form of weighted least squares (a_hat^2 /
  var a_hat, zero for a_hat <= 0); AIC, AICc, BIC equal their definitions at the least-squares chi2; the K-fold score
  equals a direct refit per fold; tolerances 1e-6 relative unless stated.
- coverage (smoke only): the half-mixture p-value against lrt-toys on the same model (199 toys, four Monte Carlo
  errors); the Davies scan p-value from toys exceeds the local fixed-position p-value.
- negative benchmarks: a two-model lrt never reports a Wilks p-value (route non-nested; incomplete without toys); a
  non-nested run has no chi-square reference; a parameter not identified under the null routes the global p-value
  (local p only); the reference is never Wilks for a tested parameter on its bound; rejected inputs (exit 2); refused
  comparisons on different data or correlated units (exit 1); a nuisance on its bound routes to lrt-toys.
- label and ledger propagation: the route reaches result_artifact.py and the publication gate summary; the contract
  equals the generated table and passes tool_contract.check; each non-nested hypothesis has its own ledger source.
Metamorphic tests: a joint permutation of the data points leaves q, the criteria and the reference unchanged; the
same seed gives the same toy p-value. All inputs SYNTHETIC.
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
ENTRY = "skills/hep-statistics/scripts/model_comparison.py"
OPERATIONS = ("lrt", "lrt-toys", "non-nested", "information-criteria", "cross-validation")

BUMP_PLUGIN = '''import math
X = [0.5 + i for i in range(20)]

def pred(th):
    a, b, m = th
    return [b + a * math.exp(-0.5 * ((x - m) / 1.5) ** 2) for x in X]

def nll(th, blocks):
    return 0.5 * math.fsum((y - p) ** 2 for y, p in zip(blocks["y"], pred(th)))

def gen(th, rng):
    return {"y": [p + rng.gauss(0.0, 1.0) for p in pred(th)]}
'''


QUAD_PLUGIN = '''import math
X = [0.25 * i for i in range(16)]

def nll(th, blocks):
    a, c, b = th
    return 0.5 * math.fsum((y - (b + a * x + c * x * x)) ** 2 for y, x in zip(blocks["y"], X))

def gen(th, rng):
    a, c, b = th
    return {"y": [b + a * x + c * x * x + rng.gauss(0.0, 1.0) for x in X]}
'''

FLAKY_PLUGIN = '''import math
X = [0.5 * i for i in range(12)]

def nll(th, blocks):
    a, b = th
    return 0.5 * math.fsum(((y - (b + a * x)) / 0.4) ** 2 for y, x in zip(blocks["y"], X))

def gen(th, rng):
    a, b = th
    bad = rng.random() < 0.1
    return {"y": [float("nan") if bad else b + a * x + rng.gauss(0.0, 0.4) for x in X]}
'''

WIDTH_PLUGIN = '''import math
X = [0.5 + i for i in range(20)]

def nll(th, blocks):
    a, c, w = th
    return 0.5 * math.fsum((y - c - a * math.exp(-0.5 * ((x - 10.0) / w) ** 2)) ** 2 for y, x in zip(blocks["y"], X))
'''


RAISING_WIDTH_PLUGIN = '''import math
X = [0.5 + i for i in range(20)]

def nll(th, blocks):
    a, c, w = th
    if w <= 0:
        raise ValueError("width must be positive")
    return 0.5 * math.fsum((y - c - a * math.exp(-0.5 * ((x - 10.0) / w) ** 2)) ** 2 for y, x in zip(blocks["y"], X))
'''


def plugin_model(params, ref):
    return {"schema": "model-spec/1", "parameters": params,
            "nll": {"family": "user-supplied", "implementation": {"kind": "plugin", "ref": ref},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln 2 pi"]}}


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"inf4_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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


def _strict(name):
    raise AssertionError(f"{name} in the JSON output (strict JSON has no NaN or Infinity)")


def item(out, name, source=None):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name
            and (source is None or i["source"].endswith(source))]
    return hits[0] if hits else None


def chi2_model(family, params):
    return {"schema": "model-spec/1", "parameters": params,
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": f"gaussian-chi2/{family}"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det 2 pi C"]}}


LINE = chi2_model("line", [{"name": "a", "role": "poi", "init": 0.5, "lower": 0.0},
                           {"name": "b", "role": "nuisance", "init": 0.4}])
LINE_FREE = chi2_model("line", [{"name": "a", "role": "poi", "init": 0.5},
                                {"name": "b", "role": "nuisance", "init": 0.4}])
CONST = chi2_model("constant", [{"name": "c", "role": "poi", "init": 1.0}])


def line_data(seed=3, n=12, intercept=0.3, slope=0.5, sigma=0.4, corr=0.0):
    rng = np.random.default_rng(seed)
    x = 0.5 * np.arange(n)
    y = intercept + slope * x + rng.normal(0.0, sigma, n)
    cov = sigma ** 2 * (np.eye(n) + corr * (np.ones((n, n)) - np.eye(n)))
    return {"x": x.tolist(), "y": y.tolist(), "cov": cov.tolist()}


def weighted_least_squares(x, y, cov, design):
    """Weighted least squares: estimate, its covariance and the minimum chi2."""
    A = np.column_stack([f(np.asarray(x)) for f in design])
    W = np.linalg.inv(np.asarray(cov))
    V = np.linalg.inv(A.T @ W @ A)
    est = V @ A.T @ W @ np.asarray(y)
    r = np.asarray(y) - A @ est
    return est, V, float(r @ W @ r)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Oracle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mc = load_script("model_comparison")

    def test_chibar_weights_closed_forms(self):
        self.assertEqual([round(w, 12) for w in self.mc.chibar_weights([[2.0]])], [0.5, 0.5])
        for rho in (-0.7, 0.0, 0.4, 0.9):
            w = self.mc.chibar_weights([[1.0, rho], [rho, 1.0]])
            t = math.asin(rho) / (2 * math.pi)
            for got, want in zip(w, (0.25 - t, 0.5, 0.25 + t)):
                self.assertAlmostEqual(got, want, places=12)
        w = self.mc.chibar_weights(np.diag([1.0, 4.0, 0.5]))
        for got, want in zip(w, (1 / 8, 3 / 8, 3 / 8, 1 / 8)):
            self.assertAlmostEqual(got, want, places=12)

    def test_chibar_weights_monte_carlo_projection(self):
        """b = 3 correlated: w_j is the probability that the projection of N(0, V) onto the positive orthant in the
        V^-1 metric has j positive coordinates (Silvapulle and Sen 2005, 3.6); 4e4 draws, five binomial errors."""
        from scipy.optimize import nnls
        V = np.array([[1.0, 0.5, -0.3], [0.5, 1.0, 0.2], [-0.3, 0.2, 1.0]])
        L = np.linalg.cholesky(np.linalg.inv(V))  # V^-1 = L L^T: min (z - t)' V^-1 (z - t) = |L^T (z - t)|^2
        rng = np.random.default_rng(20261209)
        z = rng.multivariate_normal(np.zeros(3), V, size=40000)
        counts = np.zeros(4)
        for zi in z:
            t, _ = nnls(L.T, L.T @ zi)
            counts[int(np.sum(t > 1e-10))] += 1
        w = self.mc.chibar_weights(V)
        self.assertAlmostEqual(sum(w), 1.0, places=9)
        for j in range(4):
            p = counts[j] / len(z)
            self.assertLess(abs(w[j] - p), 5 * math.sqrt(max(w[j] * (1 - w[j]), 1e-6) / len(z)), (j, w, p))

    def test_orthant_above_three_dimensions(self):
        self.assertAlmostEqual(self.mc.orthant_probability(np.eye(4)), 1 / 16, places=5)

    def test_mixture_tail(self):
        for q in (0.1, 1.0, 2.71, 9.0):
            self.assertAlmostEqual(self.mc.mixture_sf(q, [0.5, 0.5], 0), 0.5 * scipy_stats.chi2.sf(q, 1), places=14)
        self.assertEqual(self.mc.mixture_sf(0.0, [0.5, 0.5], 0), 1.0)

    def test_likelihood_ratio_equals_weighted_least_squares(self):
        for intercept, kind in ((0.3, "half-mixture"), (-0.4, "half-mixture")):
            points = line_data(n=12, intercept=intercept, slope=0.5)
            # a is the intercept with a >= 0 (tested at the bound 0)
            code, out = cli(self.mc, "lrt", {"model": LINE, "data": points, "null": {"fixed": {"a": 0.0}}})
            self.assertEqual(code, 0, out)
            est, V, chi2_1 = weighted_least_squares(points["x"], points["y"], points["cov"], (np.ones_like, lambda x: x))
            _, _, chi2_0 = weighted_least_squares(points["x"], points["y"], points["cov"], (lambda x: x,))
            want = chi2_0 - chi2_1 if est[0] > 0 else 0.0
            self.assertAlmostEqual(out["q_observed"], want, delta=1e-6 * max(1.0, want))
            self.assertEqual(out["reference"]["kind"], kind)
            # half of the null distribution of q is at 0, so p is 0.5 for every estimate on the bound (Chernoff)
            self.assertAlmostEqual(out["p_value"], 0.5 * scipy_stats.chi2.sf(out["q_observed"], 1), places=12)
        points = line_data()
        code, out = cli(self.mc, "lrt", {"model": LINE_FREE, "data": points, "null": {"fixed": {"a": 0.0}}})
        self.assertEqual(out["reference"]["kind"], "wilks")
        self.assertAlmostEqual(out["p_value"], scipy_stats.chi2.sf(out["q_observed"], 1), places=12)

    def test_information_criteria_definitions(self):
        points = line_data()
        code, out = cli(self.mc, "information-criteria",
                        {"models": {"const": {"model": CONST, "data": points}, "line": {"model": LINE_FREE, "data": points}},
                         "n_obs": 12})
        self.assertEqual(code, 0, out)
        for lab, design in (("const", (np.ones_like,)), ("line", (np.ones_like, lambda x: x))):
            _, _, chi2 = weighted_least_squares(points["x"], points["y"], points["cov"], design)
            k = len(design)
            m = out["models"][lab]
            self.assertAlmostEqual(m["nll"], chi2 / 2, delta=1e-6)
            self.assertAlmostEqual(m["aic"], 2 * k + chi2, delta=1e-6)
            self.assertAlmostEqual(m["bic"], k * math.log(12) + chi2, delta=1e-6)
            self.assertAlmostEqual(m["aicc"], 2 * k + chi2 + 2 * k * (k + 1) / (12 - k - 1), delta=1e-6)
        self.assertAlmostEqual(sum(m["akaike_weight"] for m in out["models"].values()), 1.0, places=12)
        self.assertEqual(min(m["delta_aic"] for m in out["models"].values()), 0.0)

    def test_cross_validation_equals_direct_refits(self):
        points = line_data(n=15)
        code, out = cli(self.mc, "cross-validation",
                        {"models": {"const": {"model": CONST, "data": points}, "line": {"model": LINE_FREE, "data": points}},
                         "folds": 5, "seed": 4})
        self.assertEqual(code, 0, out)
        folds = out["fold_units"]
        self.assertEqual(sorted(i for f in folds for i in f), list(range(15)))
        x, y, s2 = np.array(points["x"]), np.array(points["y"]), points["cov"][0][0]
        total = 0.0
        for held in folds:
            train = [i for i in range(15) if i not in held]
            est, _, _ = weighted_least_squares(x[train], y[train], np.eye(len(train)) * s2, (np.ones_like, lambda t: t))
            r = y[held] - (est[0] + est[1] * x[held])
            total += 0.5 * float(np.sum(r ** 2) / s2)
        self.assertAlmostEqual(out["models"]["line"]["cv_nll"], total, delta=1e-6 * max(1.0, total))
        self.assertEqual(out["best"], "line")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Negative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mc = load_script("model_comparison")
        cls.points = line_data()

    def test_two_model_ratio_never_uses_wilks(self):
        doc = {"models": {"null": {"model": CONST, "data": self.points}, "alternative": {"model": LINE, "data": self.points}}}
        code, out = cli(self.mc, "lrt", doc)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIsNone(out["p_value"])
        self.assertNotIn("p_value_asymptotic", out)
        self.assertEqual(item(out, "nested-null")["method_switched_to"], "non-nested")
        doc["toys"] = {"n": 99, "seed": 1, "ensemble": "plug-in"}
        code, out = cli(self.mc, "lrt", doc)
        self.assertEqual(code, 0, out)
        self.assertEqual((out["operation"], out["method_switched_from"]), ("non-nested", "lrt"))
        self.assertNotIn("reference", out)
        self.assertNotIn("chi2", json.dumps({k: v for k, v in out.items() if k != "assumption_ledger"}).replace(
            "neither is a chi-square p-value", ""))

    def test_non_nested_has_two_sources_and_no_chi_square(self):
        doc = {"models": {"const": {"model": CONST, "data": self.points}, "line": {"model": LINE_FREE, "data": self.points}},
               "toys": {"n": 99, "seed": 7, "ensemble": "plug-in"}}
        code, out = cli(self.mc, "non-nested", doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(set(out["p_values"]), {"const", "line"})
        self.assertLessEqual(out["p_values"]["const"], 0.02)       # the line is far from a constant
        for lab in ("const", "line"):
            self.assertIsNotNone(item(out, "toy-failures-max", f"non-nested-toys_under-{lab}"))
        self.assertNotIn("p_value_asymptotic", out)

    def test_boundary_never_wilks(self):
        code, out = cli(self.mc, "lrt", {"model": LINE, "data": self.points, "null": {"fixed": {"a": 0.0}}})
        self.assertNotEqual(out["reference"]["kind"], "wilks")
        self.assertEqual(out["reference"]["weights"], [0.5, 0.5])

    def test_nuisance_on_bound_routes(self):
        model = chi2_model("line", [{"name": "a", "role": "poi", "init": 0.5},
                                    {"name": "b", "role": "nuisance", "init": 1.0, "lower": 1.0}])
        code, out = cli(self.mc, "lrt", {"model": model, "data": self.points, "null": {"fixed": {"a": 0.0}}})
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertEqual(item(out, "nuisance-interior")["method_switched_to"], "lrt-toys")
        self.assertIsNone(out["p_value"])

    def test_davies_routes_the_global_p(self):
        X = 0.5 + np.arange(20)
        y = (5.0 + np.random.default_rng(11).normal(0.0, 1.0, 20)).tolist()
        m = {"schema": "model-spec/1",
             "parameters": [{"name": "amp", "role": "poi", "init": 1.0, "lower": 0.0},
                            {"name": "bkg", "role": "nuisance", "init": 5.0},
                            {"name": "pos", "role": "nuisance", "init": 10.0, "lower": 0.0, "upper": 20.0}],
             "nll": {"family": "user-supplied", "implementation": {"kind": "plugin", "ref": "bump.py:nll"},
                     "constants": "theta-free-dropped", "dropped_terms": ["ln 2 pi"]}}
        doc = {"model": m, "data": {"y": y}, "generator": "bump.py:gen", "null": {"fixed": {"amp": 0.0}},
               "scan": {"pos": [float(v) for v in X[2:18:3]]}}
        code, out = cli(self.mc, "lrt", doc, "--allow-plugin", files={"bump.py": BUMP_PLUGIN})
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertEqual(out["unidentified_under_null"]["detected"], ["pos"])
        self.assertIsNone(out["p_value"])
        self.assertIn("p_value_local", out)
        self.assertEqual(item(out, "davies")["method_switched_to"], "lrt-toys")
        doc["toys"] = {"n": 99, "seed": 3, "ensemble": "plug-in"}
        code, out2 = cli(self.mc, "lrt", doc, "--allow-plugin", files={"bump.py": BUMP_PLUGIN})
        self.assertEqual(code, 0, out2)
        self.assertEqual(out2["operation"], "lrt-toys")
        self.assertGreater(out2["p_value"], out["p_value_local"])   # the look-elsewhere effect
        code, out3 = cli(self.mc, "lrt", doc, files={"bump.py": BUMP_PLUGIN})
        self.assertEqual(code, 2)                                  # plugins need --allow-plugin

    def test_scan_without_davies_parameter_rejected(self):
        code, out = cli(self.mc, "lrt", {"model": LINE, "data": self.points, "null": {"fixed": {"a": 0.0}},
                                         "scan": {"b": [0.1, 0.2]}})
        self.assertEqual(code, 2)

    def test_rejected_inputs(self):
        good = {"model": LINE, "data": self.points, "null": {"fixed": {"a": 0.0}}}
        bad = [dict(good, null={"fixed": {}}), dict(good, null={"fixed": {"zz": 0.0}}),
               dict(good, null={"fixed": {"a": -1.0}}), dict(good, null={"fixed": {"a": 0.0, "b": 0.0}}),
               dict(good, extra=1), dict(good, toys={"n": 10, "seed": 1, "ensemble": "plug-in"}),
               dict(good, toys={"n": 99, "seed": 1, "ensemble": "nonsense"}),
               dict(good, toys={"n": 99, "seed": 1.5, "ensemble": "plug-in"})]
        for doc in bad:
            code, out = cli(self.mc, "lrt", doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), doc)
        code, out = cli(self.mc, "lrt", '{"model": {}, "model": {}}')
        self.assertEqual(code, 2)
        code, out = cli(self.mc, "lrt-toys", dict(good, toys={"n": 2_000_000, "seed": 1, "ensemble": "plug-in"}))
        self.assertEqual(code, 2)
        code, out = cli(self.mc, "information-criteria", {"models": {"one": {"model": CONST, "data": self.points}}})
        self.assertEqual(code, 2)

    def test_different_data_refused(self):
        other = line_data(seed=9)
        for op, extra in (("information-criteria", {}), ("cross-validation", {"folds": 3, "seed": 1}),
                          ("non-nested", {"toys": {"n": 99, "seed": 1, "ensemble": "plug-in"}})):
            doc = {"models": {"a": {"model": CONST, "data": self.points}, "b": {"model": LINE, "data": other}}, **extra}
            code, out = cli(self.mc, op, doc)
            self.assertEqual((code, out["status"]), (1, "refused"), (op, out))
            self.assertEqual(item(out, "same-data")["result"], "fail")

    def test_cross_validation_refuses_correlated_units(self):
        points = line_data(corr=0.3)
        code, out = cli(self.mc, "cross-validation",
                        {"models": {"a": {"model": CONST, "data": points}, "b": {"model": LINE, "data": points}},
                         "folds": 3, "seed": 1})
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        code, out = cli(self.mc, "cross-validation",
                        {"models": {"a": {"model": CONST, "data": self.points}, "b": {"model": LINE, "data": self.points}},
                         "folds": 1, "seed": 1})
        self.assertEqual((code, out["status"]), (2, "rejected"), out)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class StepEightFixes(unittest.TestCase):
    """Step-8 r1 (2026-12-09): B1 mixed bound sides, B3 rejected weights, N1 lower tail, N4 strict JSON, N5 probe at
    a bound edge, N7 failed toys, override and bayes-factor delegation, N8 n_obs against the data."""

    @classmethod
    def setUpClass(cls):
        cls.mc = load_script("model_comparison")

    def quad_doc(self, upper_c):
        x = 0.25 * np.arange(16)
        y = (1.0 + 0.9 * x - 0.22 * x * x + np.random.default_rng(3).normal(0.0, 1.0, 16)).tolist()
        c = {"name": "c", "role": "poi", "init": -0.1, "upper": 0.0} if upper_c else \
            {"name": "c", "role": "poi", "init": 0.1, "lower": 0.0}
        m = plugin_model([{"name": "a", "role": "poi", "init": 0.5, "lower": 0.0}, c,
                          {"name": "b", "role": "nuisance", "init": 1.0}], "quad.py:nll")
        return {"model": m, "data": {"y": y}, "generator": "quad.py:gen", "null": {"fixed": {"a": 0.0, "c": 0.0}}}

    def test_mixed_bound_sides_weights(self):
        """a >= 0, c <= 0 on y = b + a x + c x^2: the weights of the cone {a >= 0, c <= 0} are those of F V F; with the
        correlation rho of (a_hat, c_hat), w_0 = 1/4 + asin(rho)/(2 pi), w_2 = 1/4 - asin(rho)/(2 pi)."""
        x = 0.25 * np.arange(16)
        A = np.column_stack([x, x * x, np.ones(16)])
        V = np.linalg.inv(A.T @ A)
        rho = V[0, 1] / math.sqrt(V[0, 0] * V[1, 1])
        self.assertLess(rho, -0.9)
        for upper_c, sign in ((True, 1.0), (False, -1.0)):
            code, out = cli(self.mc, "lrt", self.quad_doc(upper_c), "--allow-plugin", files={"quad.py": QUAD_PLUGIN})
            self.assertEqual(code, 0, out)
            ref = out["reference"]
            self.assertEqual(ref["kind"], "chi-bar-square")
            self.assertEqual(ref["boundary_sides"], {"a": "lower", "c": "upper" if upper_c else "lower"})
            t = math.asin(rho) / (2 * math.pi)
            for got, want in zip(ref["weights"], (0.25 + sign * t, 0.5, 0.25 - sign * t)):
                self.assertAlmostEqual(got, want, delta=2e-4)

    def test_mixed_bound_sides_against_toys(self):
        """End to end: the asymptotic p of the mixed-side cone agrees with lrt-toys (999 toys, four binomial errors);
        the weights of the all-lower cone (the old error) give 0.13 against about 0.32 here."""
        doc = dict(self.quad_doc(True), toys={"n": 999, "seed": 20261209, "ensemble": "plug-in"})
        code, asym = cli(self.mc, "lrt", doc, "--allow-plugin", files={"quad.py": QUAD_PLUGIN})
        code2, toys = cli(self.mc, "lrt-toys", doc, "--allow-plugin", files={"quad.py": QUAD_PLUGIN})
        self.assertEqual((code, code2), (0, 0), (asym, toys))
        p = asym["p_value"]
        self.assertLess(abs(toys["p_value"] - p), 4 * math.sqrt(p * (1 - p) / 999) + 1 / 1000, (p, toys["p_value"]))

    def test_rejected_weights_route(self):
        real = self.mc.orthant_probability
        doc = {"model": LINE, "data": line_data(), "null": {"fixed": {"a": 0.0}}}
        with mock.patch.object(self.mc, "orthant_probability", lambda c: real(c) + 1e-3):
            code, out = cli(self.mc, "lrt", doc)
            self.assertEqual((code, out["status"]), (3, "incomplete"), out)
            self.assertIsNone(out["p_value"])
            self.assertEqual(out["route_not_run"], "lrt-toys")
            self.assertEqual(item(out, "chibar-weights")["method_switched_to"], "lrt-toys")
            self.assertIn("weights_rejected", out["reference"])
            code, out = cli(self.mc, "lrt", dict(doc, toys={"n": 99, "seed": 1, "ensemble": "plug-in"}))
            self.assertEqual((code, out["operation"]), (0, "lrt-toys"), out)
        code, out = cli(self.mc, "lrt", doc)
        self.assertEqual(item(out, "chibar-weights")["result"], "pass")

    def test_lower_tail_of_the_second_model(self):
        """Data from a line, labels in the order {line, const}: T = 2 (NLL_line - NLL_const) is very negative; p under
        const is the lower tail P(T <= T_obs | const) and must be small, p under line must not be."""
        points = line_data(slope=0.5)
        doc = {"models": {"line": {"model": LINE_FREE, "data": points}, "const": {"model": CONST, "data": points}},
               "toys": {"n": 99, "seed": 11, "ensemble": "plug-in"}}
        code, out = cli(self.mc, "non-nested", doc)
        self.assertEqual(code, 0, out)
        self.assertLess(out["T_observed"], 0)
        self.assertEqual(out["calibration"]["const"]["tail"], "lower")
        self.assertEqual(out["calibration"]["line"]["tail"], "upper")
        self.assertLessEqual(out["p_values"]["const"], 0.02)
        self.assertGreater(out["p_values"]["line"], 0.05)
        self.assertLess(out["p_values"]["line"], 1.0)

    def test_no_nan_in_json(self):
        m = plugin_model([{"name": "a", "role": "poi", "init": 0.5}, {"name": "b", "role": "nuisance", "init": 0.4}],
                         "inf.py:nll")
        plugin = "import math\n\ndef nll(th, blocks):\n    return math.inf if th[0] == 0.0 else (th[0] - 1) ** 2 + th[1] ** 2\n"
        code, out = cli(self.mc, "lrt", {"model": m, "data": {"y": [0.0]}, "null": {"fixed": {"a": 0.0}}},
                        "--allow-plugin", files={"inf.py": plugin})
        self.assertEqual(code, 1, out)
        self.assertIsNone(out["q_observed"])

    def test_probe_at_bound_edge(self):
        """A width in [0, 5] that the NLL divides by: the probe must not evaluate it at 0 and fail the run."""
        m = plugin_model([{"name": "a", "role": "poi", "init": 1.0, "lower": 0.0}, {"name": "c", "role": "nuisance", "init": 5.0},
                          {"name": "w", "role": "nuisance", "init": 1.0, "lower": 0.0, "upper": 5.0}], "width.py:nll")
        doc = {"model": m, "data": {"y": [5.0 + 0.1 * ((7 * i) % 5) for i in range(20)]}, "null": {"fixed": {"a": 0.0}}}
        code, out = cli(self.mc, "lrt", doc, "--allow-plugin", files={"width.py": WIDTH_PLUGIN})
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("not identified under the null", out["error"])
        code, out = cli(self.mc, "lrt", dict(doc, scan={"w": [0.5, 1.0, 2.0]}), "--allow-plugin",
                        files={"width.py": WIDTH_PLUGIN})
        self.assertEqual((code, out["route_not_run"]), (3, "lrt-toys"), out)

    def test_failed_probe_is_skipped(self):
        """Step-8 r2 N1 (reviewer's case): width w >= 0 without an upper bound, start 1, a plugin that raises at
        w <= 0; the probe at w = 0 fails and must be skipped, so w is still found not identified under the null."""
        m = plugin_model([{"name": "a", "role": "poi", "init": 1.0, "lower": 0.0}, {"name": "c", "role": "nuisance", "init": 5.0},
                          {"name": "w", "role": "nuisance", "init": 1.0, "lower": 0.0}], "rw.py:nll")
        doc = {"model": m, "data": {"y": [5.0 + 0.1 * ((7 * i) % 5) for i in range(20)]}, "null": {"fixed": {"a": 0.0}}}
        code, out = cli(self.mc, "lrt", doc, "--allow-plugin", files={"rw.py": RAISING_WIDTH_PLUGIN})
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("not identified under the null", out["error"])
        code, out = cli(self.mc, "lrt", dict(doc, scan={"w": [0.5, 1.0, 2.0]}), "--allow-plugin",
                        files={"rw.py": RAISING_WIDTH_PLUGIN})
        self.assertEqual((code, out["route_not_run"]), (3, "lrt-toys"), out)

    def flaky_doc(self):
        m = plugin_model([{"name": "a", "role": "poi", "init": 0.5, "lower": 0.0}, {"name": "b", "role": "nuisance", "init": 0.4}],
                         "flaky.py:nll")
        y = line_data()["y"]
        return {"model": m, "data": {"y": y}, "generator": "flaky.py:gen", "null": {"fixed": {"a": 0.0}},
                "toys": {"n": 199, "seed": 5, "ensemble": "plug-in"}}

    def test_failed_toys_fail_the_run_and_count_in_the_tail(self):
        code, out = cli(self.mc, "lrt-toys", self.flaky_doc(), "--allow-plugin", files={"flaky.py": FLAKY_PLUGIN})
        self.assertEqual((code, out["status"]), (1, "failed"), out.get("toys"))
        f = out["n_failed"]
        self.assertGreater(f / 199, 0.02)
        self.assertEqual(item(out, "toy-failures-max")["result"], "fail")
        self.assertAlmostEqual(out["p_value"], (1 + out["exceedances"] + f) / 200, places=12)
        self.assertEqual(out["bracket"][1], out["p_value"])
        appl = {"overrides": [{"condition": "toy-failures-max", "value": 0.2, "justification": "INF-4 test"}]}
        code, out = cli(self.mc, "lrt-toys", self.flaky_doc(), "--allow-plugin", files={"flaky.py": FLAKY_PLUGIN},
                        appl=appl)
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("assumption_ledger"))

    def test_bayes_factor_delegation(self):
        spec = importlib.util.spec_from_file_location("inf4_tbi", Path(__file__).with_name("test_bayes_inference.py"))
        tbi = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tbi)
        code, out = cli(self.mc, "bayes-factor", tbi.BayesFactor.doc(None))
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["ln_bayes_factor"] - tbi.BayesFactor.exact()), 0.2 + 4 * out["ln_bayes_factor_error"])

    def test_n_obs_against_data_points(self):
        points = line_data()
        doc = {"models": {"c": {"model": CONST, "data": points}, "l": {"model": LINE_FREE, "data": points}}}
        code, out = cli(self.mc, "information-criteria", dict(doc, n_obs=3))
        self.assertEqual(item(out, "ic-sample-size")["result"], "fail")
        code, out = cli(self.mc, "information-criteria", dict(doc, n_obs=12))
        self.assertEqual(item(out, "ic-sample-size")["result"], "pass")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Coverage(unittest.TestCase):
    def test_half_mixture_agrees_with_toys(self):
        """Smoke only (the study boundary_mixture judges the acceptance): the asymptotic p and the toy p of the same
        model agree within four binomial errors of 199 toys plus the toy granularity."""
        mc = load_script("model_comparison")
        points = line_data(n=20, intercept=0.15, sigma=0.4, seed=5)
        doc = {"model": LINE, "data": points, "null": {"fixed": {"a": 0.0}},
               "toys": {"n": 199, "seed": 20261209, "ensemble": "plug-in"}}
        code, asym = cli(mc, "lrt", doc)
        code2, toys = cli(mc, "lrt-toys", doc)
        self.assertEqual((code, code2), (0, 0))
        p = asym["p_value"]
        self.assertLess(abs(toys["p_value"] - p), 4 * math.sqrt(p * (1 - p) / 199) + 1 / 200, (p, toys["p_value"]))
        code3, again = cli(mc, "lrt-toys", doc)
        self.assertEqual(again["p_value"], toys["p_value"])          # same seed, same p


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Metamorphic(unittest.TestCase):
    def test_permuting_points_changes_nothing(self):
        mc = load_script("model_comparison")
        points = line_data(n=12)
        perm = np.random.default_rng(2).permutation(12)
        pd = {"x": [points["x"][i] for i in perm], "y": [points["y"][i] for i in perm],
              "cov": [[points["cov"][i][j] for j in perm] for i in perm]}
        outs = [cli(mc, "lrt", {"model": LINE, "data": d, "null": {"fixed": {"a": 0.0}}})[1] for d in (points, pd)]
        self.assertAlmostEqual(outs[0]["q_observed"], outs[1]["q_observed"], delta=1e-7)
        self.assertEqual(outs[0]["reference"]["kind"], outs[1]["reference"]["kind"])
        ics = [cli(mc, "information-criteria", {"models": {"c": {"model": CONST, "data": d},
                                                            "l": {"model": LINE_FREE, "data": d}}})[1] for d in (points, pd)]
        self.assertAlmostEqual(ics[0]["models"]["l"]["aic"], ics[1]["models"]["l"]["aic"], delta=1e-7)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def artifact(self, out):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="q",
                            coverage_check="not-checked", coverage_method="not studied (INF-4 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["a"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="inf4-ledger",
                            objective="INF-4", created="2026-12-09")
        return ra.build(out, a, None)

    def test_route_reaches_the_artifact_and_the_gate_summary(self):
        mc = load_script("model_comparison")
        points = line_data()
        doc = {"models": {"null": {"model": CONST, "data": points}, "alternative": {"model": LINE_FREE, "data": points}},
               "toys": {"n": 99, "seed": 1, "ensemble": "plug-in"}}
        code, out = cli(mc, "lrt", doc)
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["nested-null"]["action"], "method-switched")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "model_comparison.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
