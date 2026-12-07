"""hep-statistics UNC-1: covariance_fit.py fit --covariance-from-samples and fit-sellentin-heavens (fast tier).

Four-part set (spec Part B section 7.1) for the CLI: oracle (the GLS fit with the sample covariance, the Hartlap,
exact, Dodelson-Schneider, Percival and Sellentin-Heavens scalings and the Hotelling p-value recomputed by hand),
negative benchmarks (refuse, route, warn and reject for each declared condition), ledger propagation (to the statistical
result and the publication gate) and metamorphic tests (bin reordering, the amplitude scaling of section 7.3). The
toy acceptance comparisons are test_sample_covariance_acceptance.py (slow tier).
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

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    HAVE = False


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"unc1_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


DECLARE = {"declarations": [{"name": "data-independent-of-samples",
                             "justification": "replicas generated from the model at the reference point"}]}


@unittest.skipUnless(HAVE, "needs NumPy and SciPy")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cf = load_script("covariance_fit")
        from core.stats import sample_covariance as SC
        cls.SC = SC

    def setUp(self):
        self.scratch = tempfile.TemporaryDirectory()
        self.dir = Path(self.scratch.name)
        (self.dir / "app.json").write_text(json.dumps(DECLARE))

    def tearDown(self):
        self.scratch.cleanup()

    def problem(self, n_samples=60, p=8, seed=1, skew=False):
        rng = np.random.default_rng(seed)
        x = np.linspace(1.0, 2.0, p)
        a = rng.normal(size=(p, p))
        sig = a @ a.T / p * 0.01 + 0.01 * np.eye(p)
        L = np.linalg.cholesky(sig)
        z = rng.exponential(size=(n_samples, p)) - 1.0 if skew else rng.standard_normal((n_samples, p))
        samples = 1.0 + 2.0 * x + z @ L.T
        y = 1.0 + 2.0 * x + L @ rng.standard_normal(p)
        return {"y": y.tolist(), "x": x.tolist(), "model": "line", "cov_samples": samples.tolist()}

    def run_cli(self, doc, argv, declare=True):
        f = self.dir / "in.json"
        f.write_text(json.dumps(doc))
        args = [argv[0], "--input", str(f)] + argv[1:]
        if declare:
            args += ["--applicability", str(self.dir / "app.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = self.cf.main(args)
        return code, json.loads(buf.getvalue())

    def item(self, out, name):
        hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name]
        self.assertTrue(hits, (name, out.get("assumption_ledger")))
        return hits[0]

    def assert_item(self, out, name, result, action):
        it = self.item(out, name)
        self.assertEqual((it["result"], it["action"]), (result, action), it)
        return it


class Oracle(Base):
    def gls(self, doc, mean="estimated"):
        y, x = np.array(doc["y"]), np.array(doc["x"])
        s = np.array(doc["cov_samples"])
        S = np.cov(s, rowvar=False)
        X = np.column_stack([np.ones_like(x), x])
        Si = np.linalg.inv(S)
        G = np.linalg.inv(X.T @ Si @ X)
        th = G @ X.T @ Si @ y
        r = y - X @ th
        return th, float(r @ Si @ r), np.sqrt(np.diag(G))

    def test_hartlap_exact(self):
        doc = self.problem()
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "60"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        th, chi2, err = self.gls(doc)
        SC, N, p = self.SC, 60, 8
        h = (N - p - 2) / (N - 1)
        np.testing.assert_allclose(out["theta"], th, rtol=1e-6, atol=1e-8)
        self.assertAlmostEqual(out["chi2_uncorrected"], chi2, places=6)
        self.assertAlmostEqual(out["chi2"], h * chi2, places=6)
        ex = SC.exact_factor_vs_hartlap(N, p, 2, "estimated")
        np.testing.assert_allclose(out["theta_errors"], err / math.sqrt(h) * math.sqrt(ex), rtol=1e-3)
        from scipy.stats import f as fd
        d, nu = p - 2, N - 1
        self.assertAlmostEqual(out["p_value"], fd.sf(chi2 * (nu - d + 1) / (nu * d), d, nu - d + 1), places=6)
        rec = out["sample_covariance"]
        self.assertEqual((rec["correction"], rec["nu"], rec["dimension"], rec["n_theta"]), ("hartlap", 59, 8, 2))
        self.assertIn("Hartlap-corrected parameter covariance", rec["parameter_errors"]["multiplies"])
        for name in ("data-not-a-replica", "samples-exceed-dimension", "samples-gaussian",
                     "model-linear-in-parameters", "hartlap-defined", "hartlap-samples-sufficient"):
            self.assert_item(out, name, "pass", "none")
        self.assert_item(out, "data-independent-of-samples", "not-checked", "declared")

    def test_dodelson_schneider_and_percival_state_what_they_multiply(self):
        doc = self.problem(n_samples=200)
        th, chi2, err = self.gls(doc)
        SC, N, p = self.SC, 200, 8
        h = SC.hartlap_factor(N, p, "estimated")
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "200", "--parameter-errors",
                                       "dodelson-schneider"])
        self.assertEqual(code, 0, out)
        ds = SC.dodelson_schneider_factor(N, p, 2, "estimated")
        unb = SC.unbiased_fisher_inverse_factor(N, p, 2, "estimated")
        np.testing.assert_allclose(out["theta_errors"], err / math.sqrt(h) * math.sqrt(ds * unb), rtol=1e-3)
        self.assertIn("F^-1 with the true covariance", out["sample_covariance"]["parameter_errors"]["multiplies"])
        self.assert_item(out, "parameter-error-approximation", "pass", "none")
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "200", "--parameter-errors", "percival"])
        m1 = SC.percival_m1(N, p, 2, "estimated")
        np.testing.assert_allclose(out["theta_errors"], err / math.sqrt(h) * math.sqrt(m1), rtol=1e-3)

    def test_sellentin_heavens(self):
        doc = self.problem()
        code, out = self.run_cli(doc, ["fit-sellentin-heavens", "--covariance-from-samples", "60"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        th, chi2, err = self.gls(doc)
        nu = 59
        self.assertAlmostEqual(out["chi2"], chi2, places=6)
        self.assertAlmostEqual(out["sellentin_heavens_deviance"], (nu + 1) * math.log1p(chi2 / nu), places=6)
        np.testing.assert_allclose(out["theta_errors"], err * math.sqrt((nu + chi2) / (nu + 1)), rtol=1e-3)
        self.assertEqual(out["sample_covariance"]["correction"], "sellentin-heavens")
        pe = out["sample_covariance"]["parameter_errors"]
        self.assertFalse(pe["frequentist"])
        self.assertIn("Bayesian curvature", pe["note"])
        ex = (nu - 1) * nu / ((nu - 8 + 2 - 1) * (nu - 8 + 2))   # exact factor on the uncorrected covariance
        np.testing.assert_allclose(out["theta_errors_frequentist"], err * math.sqrt(ex), rtol=1e-3)
        self.assertNotIn("hartlap-defined", [i["name"] for i in out["assumption_ledger"]])

    def test_known_mean_and_cov_input(self):
        doc = self.problem()
        mu = np.mean(doc["cov_samples"], axis=0) + 0.01
        known = dict(doc, cov_samples_mean=mu.tolist())
        code, out = self.run_cli(known, ["fit", "--covariance-from-samples", "60", "--sample-mean", "known"])
        self.assertEqual(code, 0, out)
        self.assertEqual(out["sample_covariance"]["nu"], 60)
        self.assertAlmostEqual(out["sample_covariance"]["hartlap_factor"], (60 - 8 - 1) / 60)
        S = np.cov(doc["cov_samples"], rowvar=False)
        by_cov = {k: v for k, v in doc.items() if k != "cov_samples"}
        by_cov["cov"] = S.tolist()
        code, out2 = self.run_cli(by_cov, ["fit", "--covariance-from-samples", "60"])
        self.assertEqual(code, 0, out2)
        _, out1 = self.run_cli(doc, ["fit", "--covariance-from-samples", "60"])
        self.assertAlmostEqual(out2["chi2"], out1["chi2"], places=6)
        self.assert_item(out2, "samples-gaussian", "not-checked", "none")   # no replicas: not checked
        self.assert_item(out2, "data-not-a-replica", "not-checked", "none")

    def test_ledoit_wolf(self):
        doc = self.problem(n_samples=6)        # N < p: only shrinkage gives an invertible estimate
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "6", "--shrinkage", "ledoit-wolf"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        cov, lam = self.SC.ledoit_wolf(np.array(doc["cov_samples"]))
        self.assertAlmostEqual(out["sample_covariance"]["shrinkage_intensity"], lam)
        self.assert_item(out, "shrinkage-not-bias-corrected", "fail", "warned")
        self.assertNotIn("hartlap-defined", [i["name"] for i in out["assumption_ledger"]])

    def test_plain_fit_unchanged_without_the_flag(self):
        doc = {"y": [1.0, 1.2, 0.9], "cov": [[0.01, 0, 0], [0, 0.01, 0], [0, 0, 0.01]], "model": "constant"}
        code, out = self.run_cli(doc, ["fit"], declare=False)
        self.assertEqual(code, 0)
        self.assertNotIn("sample_covariance", out)
        self.assertEqual({i["name"] for i in out["assumption_ledger"]},
                         {"covariance-nonsingular", "fit-converged", "covariance-conditioning"})


class Negative(Base):
    def test_too_few_samples_refused(self):
        doc = self.problem(n_samples=8)        # nu = 7 < p = 8
        for op in ("fit", "fit-sellentin-heavens"):
            code, out = self.run_cli(doc, [op, "--covariance-from-samples", "8"])
            self.assertEqual((code, out["status"]), (1, "refused"), out)
            self.assert_item(out, "samples-exceed-dimension", "fail", "none")
        code, out = self.run_cli(dict(doc, cov_samples_mean=[3.0] * 8),
                                 ["fit-sellentin-heavens", "--covariance-from-samples", "8", "--sample-mean", "known"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)   # about a known mean nu = N = p is invertible

    def test_hartlap_undefined_routes(self):
        doc = self.problem(n_samples=10)       # nu = 9 = p + 1
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "10"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        it = self.assert_item(out, "hartlap-defined", "fail", "method-switched")
        self.assertEqual(it["method_switched_to"], "fit-sellentin-heavens")
        self.assertEqual(out["sample_covariance"]["correction"], "sellentin-heavens")
        self.assertFalse(out["sample_covariance"]["parameter_errors"]["frequentist"])
        nu, dof = 9, 6                         # nu - 1 > dof: the exact frequentist errors exist
        err = np.array(out["theta_errors_uncorrected"])
        np.testing.assert_allclose(out["theta_errors_frequentist"],
                                   err * math.sqrt((nu - 1) * nu / ((nu - dof - 1) * (nu - dof))), rtol=1e-9)

    def test_few_samples_per_dimension_routes_and_the_override_is_recorded(self):
        doc = self.problem(n_samples=20)       # N / p = 2.5 < 3
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "20"])
        self.assert_item(out, "hartlap-samples-sufficient", "fail", "method-switched")
        self.assertEqual(out["sample_covariance"]["correction"], "sellentin-heavens")   # chi2 report only
        pe = out["sample_covariance"]["parameter_errors"]
        self.assertTrue(pe["frequentist"])
        self.assertEqual(pe["method"], "exact")
        nu, dof = 19, 6                        # the errors keep the exact frequentist factor, not the SH curvature
        err = np.array(out["theta_errors_uncorrected"])
        np.testing.assert_allclose(out["theta_errors"],
                                   err * math.sqrt((nu - 1) * nu / ((nu - dof - 1) * (nu - dof))), rtol=1e-9)
        self.assertNotIn("theta_errors_frequentist", out)
        (self.dir / "app.json").write_text(json.dumps(dict(DECLARE, overrides=[
            {"condition": "hartlap-samples-sufficient", "value": 2, "justification": "only the mean chi2 is used"}])))
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "20"])
        it = self.assert_item(out, "hartlap-samples-sufficient", "pass", "none")
        self.assertEqual(it["override"]["value"], 2)
        self.assertEqual(out["sample_covariance"]["correction"], "hartlap")

    def test_approximation_outside_its_tolerance_uses_the_exact_factor(self):
        doc = self.problem(n_samples=28)       # p = 8: Dodelson-Schneider 1.355 against the exact 1.300, 4.2% off
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "28", "--parameter-errors",
                                       "dodelson-schneider"])
        self.assertEqual(code, 0, out)
        it = self.assert_item(out, "parameter-error-approximation", "pass", "none")
        self.assertAlmostEqual(it["evidence"]["value"], (1 + 6 * 18 / (19 * 16)) / 1.3 - 1, places=9)
        self.assertEqual(out["sample_covariance"]["parameter_errors"]["method"], "dodelson-schneider")
        doc = self.problem(n_samples=30, p=20)  # 3.667 against 2.80: 31% off
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "30", "--parameter-errors",
                                       "dodelson-schneider"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assert_item(out, "parameter-error-approximation", "fail", "warned")
        pe = out["sample_covariance"]["parameter_errors"]
        self.assertEqual((pe["method"], pe["requested"]), ("exact", "dodelson-schneider"))
        err = np.array(out["theta_errors_uncorrected"])
        ex = self.SC.exact_factor_vs_uncorrected(30, 20, 2, "estimated")
        np.testing.assert_allclose(out["theta_errors"], err * math.sqrt(ex), rtol=1e-9)
        doc = self.problem(n_samples=30, p=26)  # N = p + 4: Percival undefined
        (self.dir / "app.json").write_text(json.dumps(dict(DECLARE, overrides=[
            {"condition": "hartlap-samples-sufficient", "value": 1, "justification": "probe"}])))
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "30", "--parameter-errors", "percival"])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "parameter-error-approximation", "fail", "warned")
        self.assertEqual(out["sample_covariance"]["correction"], "hartlap")
        self.assertEqual(out["sample_covariance"]["parameter_errors"]["method"], "exact")

    def test_dependent_data_refused_and_undeclared_independence_warns(self):
        doc = self.problem()
        for y in (doc["cov_samples"][3], np.mean(doc["cov_samples"], axis=0).tolist()):
            code, out = self.run_cli(dict(doc, y=y), ["fit", "--covariance-from-samples", "60"])
            self.assertEqual((code, out["status"]), (1, "refused"), out)
            self.assert_item(out, "data-not-a-replica", "fail", "none")
        code, out = self.run_cli(doc, ["fit-sellentin-heavens", "--covariance-from-samples", "60"], declare=False)
        self.assertEqual((code, out["status"]), (0, "ok"), out)   # not certainly wrong: a warning, not a refusal
        self.assert_item(out, "data-independent-of-samples", "fail", "warned")

    def test_non_gaussian_replicas_warn(self):
        doc = self.problem(n_samples=300, skew=True)
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "300"])
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assert_item(out, "samples-gaussian", "fail", "warned")
        self.assertTrue(any(w.startswith("samples-gaussian") for w in out["warnings"]))

    def test_nonlinear_model_warns(self):
        doc = self.problem()
        doc.update(model="exponential-normalized", y=(np.array(doc["y"]) / np.sum(doc["y"])).tolist(),
                   cov_samples=(np.array(doc["cov_samples"]) / np.sum(doc["y"])).tolist())
        code, out = self.run_cli(doc, ["fit", "--covariance-from-samples", "60"])
        self.assertEqual(code, 0, out)
        self.assert_item(out, "model-linear-in-parameters", "fail", "warned")

    def test_rejections(self):
        doc = self.problem()
        cases = [
            (dict(doc, multiplicative={"relative_cov": [[0.01] * 8] * 8, "mode": "nuisance"}),
             ["fit", "--covariance-from-samples", "60"], "multiplicative"),
            (doc, ["fit", "--covariance-from-samples", "59"], "60 replicas"),
            (dict(doc, cov=[[1.0]]), ["fit", "--covariance-from-samples", "60"], "exactly one"),
            (doc, ["fit", "--covariance-from-samples", "60", "--sample-mean", "known"], "cov_samples_mean"),
            (doc, ["fit", "--covariance-from-samples", "1"], "N >= 2"),
            (doc, ["fit", "--covariance-from-samples", "60", "--shrinkage", "ledoit-wolf", "--parameter-errors",
                   "exact"], "shrinkage"),
            ({k: v for k, v in doc.items() if k != "cov_samples"} | {"cov": np.eye(8).tolist()},
             ["fit", "--covariance-from-samples", "60", "--shrinkage", "ledoit-wolf"], "replicas"),
            (doc, ["fit", "--parameter-errors", "percival"], "--covariance-from-samples"),
        ]
        for d, argv, text in cases:
            with self.subTest(argv=argv, text=text):
                code, out = self.run_cli(d, argv)
                self.assertEqual((code, out["status"]), (2, "rejected"), out)
                self.assertIn(text, out["error"])


class Propagation(Base):
    def test_ledger_reaches_the_artifact_and_the_gate(self):
        doc = self.problem(n_samples=20)        # routed: method-switched does not block the gate
        code, cli = self.run_cli(doc, ["fit", "--covariance-from-samples", "20"])
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="likelihood-only", construction=None, test_statistic=None,
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["observed"], backend=None, poi=["theta"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc1", objective="UNC-1",
                            created="2026-12-07")
        art = ra.build(cli, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(cli["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        g = publication_gate(art)
        names = [i["name"] for i in g["ledger_summary"]]
        self.assertIn("hartlap-samples-sufficient", names)
        self.assertIn("data-independent-of-samples", names)   # declared: held until a review approves it
        self.assertNotEqual(g["status"], "passed")


class Metamorphic(Base):
    def test_bin_reordering(self):
        doc = self.problem()
        perm = np.random.default_rng(3).permutation(8)
        pdoc = dict(doc, y=np.array(doc["y"])[perm].tolist(), x=np.array(doc["x"])[perm].tolist(),
                    cov_samples=np.array(doc["cov_samples"])[:, perm].tolist())
        for op in ("fit", "fit-sellentin-heavens"):
            _, a = self.run_cli(doc, [op, "--covariance-from-samples", "60"])
            _, b = self.run_cli(pdoc, [op, "--covariance-from-samples", "60"])
            np.testing.assert_allclose(b["theta"], a["theta"], rtol=1e-6)
            np.testing.assert_allclose(b["theta_errors"], a["theta_errors"], rtol=1e-5)
            self.assertAlmostEqual(b["chi2"], a["chi2"], places=6)
            self.assertAlmostEqual(b["p_value"], a["p_value"], places=8)

    def test_amplitude_scaling(self):
        """Data and replicas times c (covariance times c^2): the linear amplitudes scale by c, chi2 unchanged."""
        doc = self.problem()
        c = 7.5
        sdoc = dict(doc, y=(np.array(doc["y"]) * c).tolist(), cov_samples=(np.array(doc["cov_samples"]) * c).tolist())
        for op in ("fit", "fit-sellentin-heavens"):
            _, a = self.run_cli(doc, [op, "--covariance-from-samples", "60"])
            _, b = self.run_cli(sdoc, [op, "--covariance-from-samples", "60"])
            np.testing.assert_allclose(b["theta"], np.array(a["theta"]) * c, rtol=1e-5)
            np.testing.assert_allclose(b["theta_errors"], np.array(a["theta_errors"]) * c, rtol=1e-4)
            self.assertAlmostEqual(b["chi2"], a["chi2"], places=5)


if __name__ == "__main__":
    unittest.main()
