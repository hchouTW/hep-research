"""INF-3: bayes_diagnostics.py posterior, evidence, bayes-factor, import and demo-sampler --sampler core-metropolis.
SYNTHETIC models (model-spec builtins gaussian-chi2/constant and /line) with analytic posteriors and evidences.
Four-part set of Part B section 7.1 at the fast tier: oracles, negative benchmarks, label and ledger propagation
(into result_artifact.py and the publication gate); the coverage-type acceptance criteria are the pre-registered
studies evidence_gaussian and sbc_general (development record; source repository only)."""
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "bayes_diagnostics.py"
BAYES_DIR = PLUGIN / "tests" / "core" / "data" / "bayes"
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-measurement" / "scripts"))

from contracts.validate import publication_gate, validate_artifact  # noqa: E402

CONST = {"schema": "model-spec/1", "parameters": [{"name": "c", "role": "poi", "init": 0.0}],
         "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/constant"},
                 "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}}
LINE = {"schema": "model-spec/1", "parameters": [{"name": "a", "role": "poi", "init": 0.0},
                                                 {"name": "b", "role": "nuisance", "init": 0.0}],
        "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/line"},
                "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}}
POINTS = {"x": [0.0, 1.0, 2.0, 3.0], "y": [1.1, 2.9, 5.2, 6.8], "cov": np.diag([0.25] * 4).tolist()}


def uni(lo, hi):
    return {"component": "uniform", "params": {"lower": lo, "upper": hi}}


def run(args, doc=None, scratch=None, name="in.json"):
    extra = []
    if doc is not None:
        p = Path(scratch) / name
        p.write_text(json.dumps(doc))
        extra = ["--input", str(p)]
    r = subprocess.run([sys.executable, str(SCRIPT), *args, *extra], capture_output=True, text=True, timeout=600)
    try:
        return r.returncode, json.loads(r.stdout)
    except json.JSONDecodeError:
        raise AssertionError(f"exit {r.returncode}: {r.stdout[-2000:]} {r.stderr[-2000:]}") from None


def ledger(out):
    return {i["name"]: (i["result"], i["action"]) for i in out.get("assumption_ledger", [])}


def const_doc(**kw):
    d = {"model": CONST, "data": POINTS, "priors": {"c": uni(-20, 20)}, "sensitivity": {"c": [uni(-10, 10)]},
         "seed": 3, "draws": 2000, "quantiles": [0.05, 0.5, 0.95]}
    d.update(kw)
    return d


def const_posterior():
    """Analytic posterior of c (flat prior, covariance 0.25 I): Normal(mean(y), 0.25 / 4)."""
    return float(np.mean(POINTS["y"])), math.sqrt(0.25 / 4)


class Posterior(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.scratch)

    def test_oracle_ledger_and_components(self):
        code, out = run(["posterior"], const_doc(), self.scratch)
        self.assertEqual(code, 0, out)
        mu, sd = const_posterior()
        z = {"0.05": -1.6448536269514722, "0.5": 0.0, "0.95": 1.6448536269514722}
        for p, q in out["parameters"]["c"]["quantiles"].items():
            self.assertLess(abs(q["value"] - (mu + sd * z[p])), 4 * q["mcse"], (p, q))
        led = ledger(out)
        for c in ("chains-min", "draws-min", "rhat-max", "ess-bulk-min", "ess-tail-min", "quantile-mcse",
                  "prior-normalized"):
            self.assertEqual(led[c], ("pass", "none"), c)
        self.assertEqual(led["prior-sensitivity"], ("fail", "calibrated"))
        self.assertEqual({(r["point"], r["id"], r["closure"]) for r in out["extension_components"]},
                         {("prior", "uniform", "builtin"), ("sampler-optimizer", "core-metropolis", "builtin")})
        self.assertNotIn("component_label", out)
        row = out["prior_sensitivity"]["alternatives"][0]
        self.assertTrue(row["representable"])

    def test_artifact_carries_the_ledger(self):
        code, out = run(["posterior"], const_doc(), self.scratch)
        self.assertEqual(code, 0)
        cli = Path(self.scratch) / "post.json"
        cli.write_text(json.dumps(out))
        smp = Path(self.scratch) / "sampler.json"
        smp.write_text(json.dumps({"name": "core-metropolis", "chains": 4, "draws": 2000}))
        art = Path(self.scratch) / "art.json"
        r = subprocess.run([sys.executable, str(SCRIPTS / "result_artifact.py"), "--paradigm", "bayesian",
                            "--cli-output", str(cli), "--poi", "c", "--prior", "c=uniform(-20, 20)", "--sampler",
                            str(smp), "--label", "synthetic", "--artifact-id", "inf3-posterior", "--out", str(art)],
                           capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        doc = json.loads(art.read_text())
        self.assertEqual({i["name"] for i in doc["extension"]["assumption_ledger"]}, set(ledger(out)))
        self.assertTrue(validate_artifact(doc).ok)
        # the ledger reaches the publication gate: the calibrated prior-sensitivity item (the only one that is not a
        # plain pass) is in ledger_summary and no ledger rule fires (the synthetic label and the missing model
        # provenance are the gate's other, expected reasons)
        g = publication_gate(doc)
        summary = {(i["source"], i["name"]): i for i in g["ledger_summary"]}
        self.assertEqual(set(summary), {("applicability:prior_uniform_c", "prior-sensitivity")})
        self.assertEqual(summary[("applicability:prior_uniform_c", "prior-sensitivity")]["action"], "calibrated")
        self.assertFalse([r for r in g["reasons"] if r["code"].startswith("gate.ledger")], g["reasons"])

    def test_two_parameters_give_a_valid_artifact(self):
        """Each prior Selection has its own ledger source (applicability:prior_uniform_<parameter>): with two uniform
        priors the items no longer repeat (source, name), which validate_artifact refuses (stats.ledger_duplicate)."""
        doc = {"model": LINE, "data": POINTS, "priors": {"a": uni(-10, 10), "b": uni(-10, 10)},
               "sensitivity": {"a": [uni(-5, 5)], "b": [uni(-5, 5)]}, "seed": 3, "draws": 3000}
        code, out = run(["posterior"], doc, self.scratch)
        self.assertEqual(code, 0, out)
        keys = [(i["source"], i["name"]) for i in out["assumption_ledger"]]
        self.assertEqual(len(keys), len(set(keys)), keys)
        self.assertIn(("applicability:prior_uniform_a", "prior-normalized"), keys)
        self.assertIn(("applicability:prior_uniform_b", "prior-normalized"), keys)
        cli = Path(self.scratch) / "post.json"
        cli.write_text(json.dumps(out))
        smp = Path(self.scratch) / "sampler.json"
        smp.write_text(json.dumps({"name": "core-metropolis", "chains": 4, "draws": 3000}))
        art = Path(self.scratch) / "art.json"
        r = subprocess.run([sys.executable, str(SCRIPTS / "result_artifact.py"), "--paradigm", "bayesian",
                            "--cli-output", str(cli), "--poi", "a", "--prior", "a=uniform(-10, 10)", "--prior",
                            "b=uniform(-10, 10)", "--sampler", str(smp), "--label", "synthetic", "--artifact-id",
                            "inf3-posterior-2", "--out", str(art)], capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(validate_artifact(json.loads(art.read_text())).ok)

    def test_missing_sensitivity_is_incomplete(self):
        code, out = run(["posterior"], const_doc(sensitivity={}), self.scratch)
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        self.assertEqual(ledger(out)["prior-sensitivity"], ("fail", "none"))

    def test_unrepresentable_alternative_is_incomplete(self):
        code, out = run(["posterior"], const_doc(sensitivity={"c": [uni(-40, 40)]}), self.scratch)
        self.assertEqual(code, 3, out)
        self.assertFalse(out["prior_sensitivity"]["representable"])
        self.assertEqual(ledger(out)["prior-sensitivity"][0], "inconclusive")

    def test_unconverged_chains_fail(self):
        doc = const_doc(draws=60, burn=0, scales={"c": 1e-4}, start={"c": -15.0})
        code, out = run(["posterior"], doc, self.scratch)
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertEqual(ledger(out)["rhat-max"], ("fail", "none"))

    def test_threshold_override_is_recorded(self):
        ap = Path(self.scratch) / "appl.json"
        ap.write_text(json.dumps({"overrides": [{"condition": "ess-bulk-min", "value": 1e9,
                                                 "justification": "negative test: an unreachable floor"}]}))
        code, out = run(["posterior", "--applicability", str(ap)], const_doc(), self.scratch)
        self.assertEqual(code, 1, out)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "ess-bulk-min")
        self.assertEqual(item["override"]["value"], 1e9)

    def test_rejections(self):
        for doc, why in ((const_doc(chains=1), "chains-min"), (const_doc(draws=10), "draws-min"),
                         (const_doc(priors={}), "priors"), (const_doc(seed=None), "seed"),
                         (const_doc(sampler="core-newton"), "optimizer")):
            code, out = run(["posterior"], doc, self.scratch)
            self.assertEqual((code, out["status"]), (2, "rejected"), (why, out))
            self.assertIn(why, out["error"])

    def test_user_sampler_and_prior_are_labeled(self):
        for f in BAYES_DIR.iterdir():
            shutil.copy(f, self.scratch)
        doc = const_doc(priors={"c": {"component": "triangle", "params": {"lower": -20, "upper": 20}}},
                        sensitivity={"c": [uni(-20, 20)]}, sampler="plain-metropolis", sampler_params={"step": 0.5})
        reg = str(Path(self.scratch) / "components.json")
        code, out = run(["posterior", "--extension-registry", reg], doc, self.scratch)
        self.assertEqual(code, 2, out)          # user code needs --allow-plugin
        code, out = run(["posterior", "--extension-registry", reg, "--allow-plugin"], doc, self.scratch)
        self.assertIn(code, (0, 1, 3), out)
        self.assertEqual(out["component_label"], "component-unclosed")
        self.assertEqual({r["closure"] for r in out["extension_components"]}, {"missing"})
        self.assertIn("oracle-comparison", ledger(out))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.scratch)

    @staticmethod
    def exact_const(lo=-20.0, hi=20.0):
        y = np.asarray(POINTS["y"])
        chi2 = float(np.sum((y - y.mean()) ** 2) / 0.25)
        return -0.5 * chi2 + 0.5 * math.log(2 * math.pi * 0.25 / 4) - math.log(hi - lo)

    def test_oracle_and_bridge_agreement(self):
        code, out = run(["evidence"], const_doc(n_live=200), self.scratch)
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["ln_z"] - self.exact_const()), 0.1 + 4 * out["ln_z_error"], out["ln_z"])
        self.assertLess(abs(out["bridge"]["ln_z"] - self.exact_const()), 0.01)
        self.assertEqual(ledger(out)["evidence-bridge-agreement"], ("pass", "none"))
        self.assertEqual(out["ln_z_convention"]["constants"], "theta-free-dropped")
        self.assertEqual(out["ln_z_convention"]["dropped_terms"], ["ln det C"])
        sens = out["sensitivity"][0]
        self.assertLess(abs(sens["shift"] - math.log(2.0)), 0.1 + 4 * math.hypot(sens["ln_z_error"], out["ln_z_error"]))

    def test_disagreement_fails(self):
        ap = Path(self.scratch) / "appl.json"
        ap.write_text(json.dumps({"overrides": [{"condition": "evidence-bridge-agreement", "value": 1e-12,
                                                 "justification": "negative test: no difference tolerated"}]}))
        code, out = run(["evidence", "--applicability", str(ap)], const_doc(n_live=100), self.scratch)
        self.assertEqual((code, out["status"]), (1, "failed"), out)

    def test_improper_prior_is_refused(self):
        doc = const_doc(priors={"c": {"component": "jeffreys-poisson", "params": {}}}, sensitivity={})
        code, out = run(["evidence"], doc, self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["evidence-proper-priors"], ("fail", "none"))


class BayesFactor(unittest.TestCase):
    def setUp(self):
        self.scratch = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.scratch)

    def doc(self, line_priors=None, line_sens=None):
        return {"models": {
            "line": {"model": LINE, "data": POINTS, "priors": line_priors or {"a": uni(-10, 10), "b": uni(-10, 10)},
                     "sensitivity": line_sens if line_sens is not None else {"a": [uni(-5, 5)], "b": [uni(-20, 20)]}},
            "const": {"model": CONST, "data": POINTS, "priors": {"c": uni(-20, 20)},
                      "sensitivity": {"c": [uni(-10, 10)]}}},
            "shared": [], "seed": 5, "n_live": 150, "draws": 2000}

    @staticmethod
    def exact():
        x, y = np.asarray(POINTS["x"]), np.asarray(POINTS["y"])
        X = np.column_stack([x * 0 + 1, x])
        A = X.T @ X / 0.25
        beta = np.linalg.solve(A, X.T @ y / 0.25)
        chi2 = float(np.sum((y - X @ beta) ** 2) / 0.25)
        ln_line = -0.5 * chi2 + 0.5 * math.log(np.linalg.det(2 * math.pi * np.linalg.inv(A))) - 2 * math.log(20)
        return ln_line - Evidence.exact_const()

    def test_oracle_and_scan(self):
        code, out = run(["bayes-factor"], self.doc(), self.scratch)
        self.assertEqual(code, 0, out)
        self.assertLess(abs(out["ln_bayes_factor"] - self.exact()), 0.2 + 4 * out["ln_bayes_factor_error"])
        self.assertEqual(ledger(out)["bayes-factor-prior-range"], ("fail", "calibrated"))
        self.assertEqual(len(out["prior_range_scan"]), 3)

    def test_without_scan_is_incomplete(self):
        code, out = run(["bayes-factor"], self.doc(line_sens={"a": [uni(-5, 5)]}), self.scratch)
        self.assertEqual(code, 3, out)
        self.assertEqual(ledger(out)["bayes-factor-prior-range"], ("fail", "none"))

    def test_improper_nonshared_prior_is_refused(self):
        doc = self.doc(line_priors={"a": uni(-10, 10), "b": {"component": "jeffreys-poisson", "params": {}}},
                       line_sens={})
        code, out = run(["bayes-factor"], doc, self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["bayes-factor-proper-nonshared"], ("fail", "none"))

    @staticmethod
    def const_model(blocks=None, nll=None, prior=(-20, 20)):
        model = dict(CONST, nll=dict(CONST["nll"], **(nll or {})))
        return {"model": model, "data": blocks or POINTS, "priors": {"c": uni(*prior)},
                "sensitivity": {"c": [uni(-10, 10)]}}

    def two(self, a, b, shared=()):
        return {"models": {"m1": a, "m2": b}, "shared": list(shared), "seed": 5, "n_live": 100, "draws": 1000}

    def test_different_data_is_refused(self):
        """Review r1 B1: same y, cov 0.25 I against cov 25 I gave ln B = -39.7 with status ok before the check."""
        wide = dict(POINTS, cov=np.diag([25.0] * 4).tolist())
        code, out = run(["bayes-factor"], self.two(self.const_model(), self.const_model(wide)), self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("fail", "none"))
        self.assertNotIn("ln_bayes_factor", out)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data")
        self.assertEqual(item["evidence"]["differ"], ["data_sha256"])

    def test_different_constant_convention_is_refused(self):
        full = self.const_model(nll={"constants": "full", "dropped_terms": []})
        code, out = run(["bayes-factor"], self.two(self.const_model(), full), self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("fail", "none"))
        self.assertNotIn("ln_bayes_factor", out)

    def test_shared_parameter_with_different_priors_is_refused(self):
        doc = self.two(self.const_model(), self.const_model(prior=(-10, 10)), shared=["c"])
        code, out = run(["bayes-factor"], doc, self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("pass", "none"))
        self.assertEqual(ledger(out)["bayes-factor-shared-priors"], ("fail", "none"))

    def test_ledger_keeps_the_items_of_each_model(self):
        """Review r1 B2: the first model unconverged, the second fine; both models' items stay in the ledger."""
        bad = dict(self.const_model(), draws=200, burn=0, scales={"c": 1e-3}, start={"c": -15.0})
        good = self.doc()["models"]["line"]
        code, out = run(["bayes-factor"], self.two(bad, good), self.scratch)
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        items = {(i["source"], i["name"]): i for i in out["assumption_ledger"]}
        src = {lab: out["models"][lab]["ledger_source"] for lab in ("m1", "m2")}
        self.assertEqual(src, {"m1": "applicability:bayes-factor_model-1", "m2": "applicability:bayes-factor_model-2"})
        self.assertEqual(items[(src["m1"], "rhat-max")]["result"], "fail")
        self.assertEqual(items[(src["m2"], "rhat-max")]["result"], "pass")
        self.assertEqual(items[(src["m2"], "evidence-bridge-agreement")]["result"], "pass")
        self.assertNotIn((src["m1"], "evidence-bridge-agreement"), items)   # unconverged draws: no bridge estimate
        self.assertEqual(len(items), len(out["assumption_ledger"]))       # (source, name) unique


PLUGIN_SOURCE = """
import math
Y = [1.1, 2.9, 5.2, 6.8]
X = [0.0, 1.0, 2.0, 3.0]


def _chi2(mu, var):
    return 0.5 * sum((y - m) ** 2 for y, m in zip(Y, mu)) / var


def nll_narrow(theta, blocks):          # data held inside the function, covariance 0.25 I
    return _chi2([theta[0]] * 4, 0.25)


def nll_wide(theta, blocks):            # the same y, covariance 25 I
    return _chi2([theta[0]] * 4, 25.0)


def nll_blocks(theta, blocks):          # data from the blocks
    y = [float(v) for v in blocks["y"]]
    return 0.5 * sum((v - theta[0]) ** 2 for v in y) / 0.25


def nll_line(theta, blocks):            # parameters c (intercept), b (slope), data held inside
    return _chi2([theta[0] + theta[1] * x for x in X], 0.25)


def nll_pair(theta, blocks):            # parameters p2 and P2
    return _chi2([theta[0] + theta[1]] * 4, 0.25) + 0.5 * (theta[0] - theta[1]) ** 2
"""


def plugin_model(ref, params=("c",), **nll):
    return {"schema": "model-spec/1", "parameters": [{"name": n, "role": "poi", "init": 0.0} for n in params],
            "nll": dict({"family": "user-supplied", "implementation": {"kind": "plugin", "ref": ref},
                         "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}, **nll)}


class PluginBayesFactor(unittest.TestCase):
    """Review r2: models whose NLL holds its data (B3), family (N10), unique sources (N11), shared scan (N12)."""

    def setUp(self):
        self.scratch = tempfile.mkdtemp()
        (Path(self.scratch) / "nlls.py").write_text(PLUGIN_SOURCE)

    def tearDown(self):
        shutil.rmtree(self.scratch)

    @staticmethod
    def entry(model, params=("c",), lo=-20, hi=20, **kw):
        return dict({"model": model, "priors": {n: uni(lo, hi) for n in params},
                     "sensitivity": {n: [uni(-10, 10)] for n in params}}, **kw)

    def bayes_factor(self, a, b, shared=()):
        return run(["bayes-factor", "--allow-plugin"], {"models": {"A": a, "B": b}, "shared": list(shared), "seed": 5,
                                                        "n_live": 100, "draws": 1000}, self.scratch)

    def test_data_held_by_the_nll_is_refused(self):
        """B3: no data blocks and no nll.data_sha256: the empty-block hash must not count as the same data."""
        code, out = self.bayes_factor(self.entry(plugin_model("nlls.py:nll_narrow")), self.entry(plugin_model("nlls.py:nll_wide")))
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("fail", "none"))
        item = next(i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data")
        self.assertEqual(item["evidence"]["data_not_identified"], ["A", "B"])
        self.assertNotIn("ln_bayes_factor", out)

    def test_declared_data_hash_is_used(self):
        sha = "ab" * 32
        code, out = self.bayes_factor(self.entry(plugin_model("nlls.py:nll_narrow", data_sha256=sha)),
                            self.entry(plugin_model("nlls.py:nll_line", params=("c", "b"), data_sha256=sha),
                                       params=("c", "b")), shared=["c"])
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("pass", "none"), out)
        self.assertEqual(out["models"]["A"]["ln_z_convention"]["data_from"], "declared nll.data_sha256")
        # N12: the scan of ln B has the non-shared parameter b only; the shift of shared c stays per model
        self.assertEqual({r["parameter"] for r in out["prior_range_scan"]}, {"b"})
        self.assertEqual(ledger(out)["bayes-factor-prior-range"], ("fail", "calibrated"))
        self.assertTrue(any(r["parameter"] == "c" for r in out["models"]["A"]["sensitivity"]))

    def test_malformed_declared_hash_is_not_identified(self):
        """Review r3 B4: only 64 lower-case hex digits identify the data."""
        for bad in ("", 1, "AB" * 32):
            with self.subTest(data_sha256=bad):
                code, out = self.bayes_factor(self.entry(plugin_model("nlls.py:nll_narrow", data_sha256=bad)),
                                              self.entry(plugin_model("nlls.py:nll_wide", data_sha256=bad)))
                self.assertEqual((code, out["status"]), (1, "refused"), out)
                item = next(i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data")
                self.assertEqual(item["result"], "fail")
                self.assertEqual(item["evidence"]["data_not_identified"], ["A", "B"])
                self.assertNotIn("ln_bayes_factor", out)

    def test_builtin_family_comes_from_its_ref(self):
        """Review r3 N13: a builtin without nll.family against the same builtin with it: the same family."""
        bare = dict(CONST, nll={k: v for k, v in CONST["nll"].items() if k != "family"})
        a = self.entry(dict(bare, nll=dict(bare["nll"], constants="saturated", dropped_terms=[])), data=POINTS)
        b = self.entry(dict(CONST, nll=dict(CONST["nll"], constants="saturated", dropped_terms=[])), data=POINTS)
        code, out = self.bayes_factor(a, b)
        self.assertEqual(ledger(out)["bayes-factor-same-data"], ("pass", "none"), out)
        self.assertEqual(out["models"]["A"]["ln_z_convention"]["family"], "gaussian-chi2")
        self.assertEqual(out["models"]["A"]["model"]["family"], "gaussian-chi2")
        # N14: each prior names its ledger source
        src = out["models"]["A"]["model"]["priors"][0]["ledger_source"]
        self.assertTrue(any(i["source"] == src for i in out["assumption_ledger"]), src)

    def test_undeclared_family_is_refused(self):
        """Review r3 N13: a plugin without nll.family is not assumed binned-poisson."""
        bare = dict(CONST, nll={k: v for k, v in CONST["nll"].items() if k != "family"})
        a = self.entry(dict(bare, nll=dict(bare["nll"], constants="saturated", dropped_terms=[])), data=POINTS)
        plug = plugin_model("nlls.py:nll_blocks", constants="saturated", dropped_terms=[])
        del plug["nll"]["family"]
        code, out = self.bayes_factor(a, self.entry(plug, data=POINTS))
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data")
        self.assertEqual(item["evidence"]["family_undeclared"], ["B"])

    def test_describe_agrees_with_the_convention(self):
        """Review r3 N15: without data blocks, model.data_sha256 is the convention's value (None), not the empty-block
        hash."""
        doc = dict(self.entry(plugin_model("nlls.py:nll_narrow"), lo=-10, hi=10), seed=5, n_live=100, draws=1000)
        code, out = run(["evidence", "--allow-plugin"], doc, self.scratch)
        self.assertIn("ln_z_convention", out, out)
        self.assertIsNone(out["ln_z_convention"]["data_sha256"])
        self.assertIsNone(out["model"]["data_sha256"])

    def test_family_must_agree_unless_constants_are_full(self):
        """N10: the same blocks and dropped terms, different families: the dropped terms need not cancel."""
        a = self.entry(plugin_model("nlls.py:nll_blocks", constants="saturated", dropped_terms=[]), data=POINTS)
        b = self.entry(plugin_model("nlls.py:nll_blocks", family="gaussian-chi2", constants="saturated",
                                    dropped_terms=[]), data=POINTS)
        code, out = self.bayes_factor(a, b)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data")
        self.assertEqual(item["evidence"]["differ"], ["family"])

    def test_sources_stay_unique(self):
        """N11: parameter names p2 and P2 map to the same tag; the final sources must still differ."""
        doc = dict(self.entry(plugin_model("nlls.py:nll_pair", params=("p2", "P2")), params=("p2", "P2"), lo=-10,
                              hi=10), seed=3, draws=2000)
        doc["sensitivity"] = {}
        code, out = run(["posterior", "--allow-plugin"], doc, self.scratch)
        keys = [(i["source"], i["name"]) for i in out["assumption_ledger"]]
        self.assertEqual(len(keys), len(set(keys)), keys)
        self.assertEqual(len({s for s, n in keys if n == "prior-normalized"}), 2)


def card(n=7, s=3.0, b=2.0):
    """A single-bin card (no nll block): model_spec binds it to the binned-poisson builtin, theta-free-dropped."""
    return {"poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": []}],
            "constraints": []}


class CardFormBayesFactor(unittest.TestCase):
    """r4 N16: a card-form model's convention is the nll block model_spec builds for it (theta-free-dropped,
    binned-poisson), so two cards on the same data are not refused as constants_undeclared."""

    def setUp(self):
        self.scratch = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.scratch)

    def doc(self, a, b):
        return {"models": {"A": {"model": a, "priors": {"mu": uni(0, 10)}},
                           "B": {"model": b, "priors": {"mu": uni(0, 10)}}},
                "shared": ["mu"], "seed": 5, "n_live": 100, "draws": 1000}

    def test_card_convention_is_what_model_spec_builds(self):
        from core.stats import model_spec as ms
        spec = dict(card(), schema="model-spec/1",
                    nll={"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                         "constants": "theta-free-dropped"})
        mc, mspec = ms.from_document(card()), ms.from_document(spec)
        for mu in (0.0, 0.7, 2.5):
            self.assertEqual(mc.nll([mu]), mspec.nll([mu]))
        code, out = run(["evidence"], {"model": card(), "priors": {"mu": uni(0, 10)}, "seed": 5, "n_live": 100,
                                       "draws": 1000}, self.scratch)
        conv = out["ln_z_convention"]
        self.assertEqual((conv["constants"], conv["dropped_terms"], conv["family"]),
                         ("theta-free-dropped", [], "binned-poisson"), out)
        self.assertEqual(conv["data_from"], "blocks")

    def test_two_cards_on_the_same_data_are_compared(self):
        code, out = run(["bayes-factor"], self.doc(card(), card()), self.scratch)
        self.assertEqual(ledger(out)["bayes-factor-same-data"][0], "pass", out)
        self.assertNotEqual(out["status"], "refused", out)
        self.assertLess(abs(out["ln_bayes_factor"]), 4 * out["ln_bayes_factor_error"] + 0.05, out)

    def test_cards_on_different_data_are_refused(self):
        code, out = run(["bayes-factor"], self.doc(card(), card(n=9)), self.scratch)
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        ev = [i for i in out["assumption_ledger"] if i["name"] == "bayes-factor-same-data"][0]["evidence"]
        self.assertEqual((ev["differ"], ev["constants_undeclared"]), (["data_sha256"], []), ev)


class ImportAndDemo(unittest.TestCase):
    def test_import_emcee_and_arviz(self):
        rng = np.random.default_rng(4)
        with tempfile.TemporaryDirectory() as scratch:
            np.save(Path(scratch) / "c.npy", rng.normal(size=(1000, 8, 2)))
            code, out = run(["import", "--format", "emcee", "--input", str(Path(scratch) / "c.npy"), "--names", "a,b"])
            self.assertEqual(code, 0, out)
            self.assertEqual(set(out["parameters"]), {"a", "b"})
            div = np.zeros((4, 500), bool)
            div[0, 3] = True
            np.savez(Path(scratch) / "p.npz", mu=rng.normal(size=(4, 500)), diverging=div)
            code, out = run(["import", "--format", "arviz-npz", "--input", str(Path(scratch) / "p.npz")])
            self.assertEqual((code, out["divergences"], out["fit_status"]), (0, 1, "converged-with-warnings"))
            (Path(scratch) / "bad.npy").write_text("not numpy")
            code, out = run(["import", "--format", "emcee", "--input", str(Path(scratch) / "bad.npy")])
            self.assertEqual(code, 2, out)

    def test_demo_check_with_the_general_sampler(self):
        from counting_reference import bayesian_upper  # skills/hep-measurement/scripts
        exact = bayesian_upper(0, 0.0, 0.95)
        code, out = run(["demo-sampler", "--n", "0", "--b", "0", "--chains", "4", "--draws", "20000", "--seed", "11",
                         "--sampler", "core-metropolis"])
        self.assertEqual(code, 0, out)
        ub = out["upper_bound"]
        self.assertLess(abs(ub["value"] - exact), 3 * ub["mcse"], (ub, exact))
        self.assertEqual(out["sampler"], "core-metropolis")


if __name__ == "__main__":
    unittest.main()
