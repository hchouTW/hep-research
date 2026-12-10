"""skills/hep-statistics/scripts/robust_fit.py (hep-statistics MOD-6): the command line, its applicability conditions
and the propagation of the ledger.

Four-part set (spec Part B section 7.1; the engine oracles are in tests/core/test_robust.py):
- oracle: the Pearson-York errors-in-variables benchmark through the command line (intercept 5.47991, slope
  -0.480533, chi2 11.8663 on 8 degrees of freedom); the gauss loss's interval equals value +- z se;
- coverage: the calibration study (docs/dev/hep-statistics-plan/studies/MOD-6/, development record; source repository
  only) runs as batch jobs; not claimed here;
- negative benchmarks: a huber or student-t interval without toys is incomplete (exit 3, calibration-not-done) and
  carries no interval; an errors-in-variables interval without toys likewise; toys without a declared contamination
  model are rejected (exit 2); a shared error scale in eiv is rejected (Neyman-Scott); the chi2 fit of data with an
  outlier warns (gaussian-residuals) and the clean fit does not; an outlier is flagged by outliers and never removed;
  a degenerate design fails (exit 1); a high-leverage point warns; malformed inputs are rejected; toys above the cap
  are refused (partitioning);
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check.
All inputs SYNTHETIC.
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

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/robust_fit.py"
OPERATIONS = ("fit", "eiv", "outliers")
LINE = {"family": "polynomial", "order": 1, "x0": 0.5}
MIXTURE = {"kind": "mixture", "fraction": 0.1, "width": 10.0}


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod6_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(module, op, doc, *extra, appl=None):
    with tempfile.TemporaryDirectory() as td:
        argv = [op, "--input", str(Path(td) / "in.json"), *extra]
        (Path(td) / "in.json").write_text(json.dumps(doc))
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
    return code, json.loads(buf.getvalue())


def points(seed=1, outlier=None, n=30):
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, n)
    y = 1 + 2 * (x - 0.5) + rng.standard_normal(n)
    if outlier is not None:
        y[outlier] += 12.0
    return {"x": x.tolist(), "y": y.tolist(), "sigma": [1.0] * n, "model": LINE}


def names(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


DECLARED = {"declarations": [{"name": "independent-points", "justification": "synthetic independent errors"}]}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rf = load_script("robust_fit")

    def test_gauss_interval_and_residual_warning(self):
        code, out = cli(self.rf, "fit", points(), "--loss", "gauss", appl=DECLARED)
        self.assertEqual((code, out["status"]), (0, "ok"))
        p = out["parameters"][0]
        from scipy.special import ndtri
        z = float(ndtri(0.5 + 0.6827 / 2))
        self.assertAlmostEqual(p["interval"][0], p["value"] - z * p["se_approx"], places=10)
        self.assertEqual(names(out)["gaussian-residuals"]["result"], "pass")
        self.assertEqual(names(out)["independent-points"]["action"], "declared")
        code, out = cli(self.rf, "fit", points(outlier=7), "--loss", "gauss")
        self.assertEqual(code, 0)
        self.assertEqual(names(out)["gaussian-residuals"]["action"], "warned")

    def test_robust_interval_needs_toys(self):
        for loss in ("huber", "student-t"):
            code, out = cli(self.rf, "fit", points(outlier=7), "--loss", loss)
            self.assertEqual((code, out["status"]), (3, "incomplete"), loss)
            self.assertIn("calibration-not-done", out["incomplete_reasons"])
            self.assertTrue(all(p["interval"] is None for p in out["parameters"]))
            self.assertEqual(out["interval_method"], "none: not calibrated")

    def test_calibrated_robust_interval(self):
        doc = dict(points(outlier=7), contamination=MIXTURE)
        for loss in ("huber", "student-t"):
            code, out = cli(self.rf, "fit", doc, "--loss", loss, "--toys", "200", "--seed", "4", appl=DECLARED)
            self.assertEqual((code, out["status"]), (0, "ok"), (loss, out.get("incomplete_reasons")))
            item = names(out)["interval-toy-calibrated"]
            self.assertIn(item["action"], ("calibrated", "method-switched"))
            self.assertEqual(item["calibration"]["n_toys"], 200)
            cal = out["calibration"]
            self.assertEqual((cal["contamination"], cal["seed"], cal["n_failed"]), (MIXTURE, 4, 0))
            for p, iv in zip(out["parameters"], cal["interval"]):
                self.assertEqual(p["interval"], iv)
                self.assertLess(iv[0], p["value"])
                self.assertGreater(iv[1], p["value"])
            # the outlier does not move the robust intercept the way it moves the chi2 one
            self.assertLess(abs(out["parameters"][0]["value"] - 1.0), 0.5, loss)
        self.assertIn("sandwich", out)       # student-t reports the sandwich next to the Fisher covariance

    def test_toys_need_a_declared_contamination_model(self):
        code, out = cli(self.rf, "fit", points(), "--loss", "huber", "--toys", "50", "--seed", "1")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("contamination-declared", out["error"])

    def test_degenerate_design_fails(self):
        doc = points()
        doc["x"] = [0.3] * 30
        code, out = cli(self.rf, "fit", doc, "--loss", "huber")
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(names(out)["fit-converged"]["result"], "fail")

    def test_high_leverage_point_warns(self):
        doc = points()
        doc["x"][-1] = 20.0
        code, out = cli(self.rf, "fit", dict(doc, contamination={"kind": "gaussian"}), "--loss", "huber",
                        "--toys", "50", "--seed", "2")
        self.assertEqual(names(out)["leverage-bounded"]["action"], "warned")

    def test_rejections(self):
        base = points()
        bad = [dict(base, y=base["y"][:-1]), dict(base, sigma=[0.0] * 30), dict(base, model={"family": "spline"}),
               dict(base, model={"family": "polynomial", "order": 9}), dict(base, extra=1),
               dict(base, model={"family": "power-law"}, x=[-1.0] + base["x"][1:]), dict(base, start=[1.0]),
               dict(base, contamination={"kind": "mixture", "fraction": 0.7, "width": 3.0}),
               dict(base, model={"family": "gaussian-peak"}, start=[1.0, 0.5, -0.1, 0.0])]
        for doc in bad:
            code, out = cli(self.rf, "fit", doc, "--loss", "huber")
            self.assertEqual((code, out["status"]), (2, "rejected"), doc)
        for extra in (("--cl", "1.5"), ("--huber-k", "0"), ("--nu", "-1"), ("--toys", "-3")):
            code, out = cli(self.rf, "fit", base, "--loss", "huber", *extra)
            self.assertEqual(code, 2, extra)
        code, out = cli(self.rf, "fit", dict(base, contamination=MIXTURE), "--loss", "huber", "--toys", "20000",
                        "--seed", "1")
        self.assertEqual(code, 2)
        self.assertIn("partitioning", out["error"])
        code, out = cli(self.rf, "fit", dict(base, contamination=MIXTURE), "--loss", "huber", "--toys", "20")
        self.assertEqual(code, 2)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ErrorsInVariables(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rf = load_script("robust_fit")
        x = [0.0, 0.9, 1.8, 2.6, 3.3, 4.4, 5.2, 6.1, 6.5, 7.4]
        y = [5.9, 5.4, 4.4, 4.6, 3.5, 3.7, 2.8, 2.8, 2.4, 1.5]
        wx = [1000.0, 1000.0, 500.0, 800.0, 200.0, 80.0, 60.0, 20.0, 1.8, 1.0]
        wy = [1.0, 1.8, 4.0, 8.0, 20.0, 20.0, 70.0, 70.0, 100.0, 500.0]
        cls.york = {"x": x, "y": y, "sigma_x": [1 / math.sqrt(w) for w in wx],
                    "sigma_y": [1 / math.sqrt(w) for w in wy], "model": {"family": "polynomial", "order": 1}}

    def test_pearson_york_needs_toys_for_the_interval(self):
        code, out = cli(self.rf, "eiv", self.york)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertAlmostEqual(out["parameters"][0]["value"], 5.47991, delta=1e-5)
        self.assertAlmostEqual(out["parameters"][1]["value"], -0.480533, delta=1e-6)
        self.assertAlmostEqual(out["chi2"], 11.8663, delta=1e-4)
        self.assertEqual(out["ndf"], 8)
        self.assertIsNone(out["parameters"][0]["interval"])

    def test_calibrated(self):
        code, out = cli(self.rf, "eiv", self.york, "--toys", "200", "--seed", "3", appl=DECLARED)
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("incomplete_reasons"))
        led = names(out)
        self.assertIn(led["interval-toy-calibrated"]["action"], ("calibrated", "method-switched"))
        self.assertEqual(led["eiv-bias-small"]["result"], "pass")
        self.assertEqual(led["goodness-of-fit"]["result"], "pass")
        self.assertEqual(len(out["xi"]), 10)

    def test_shared_scale_is_rejected(self):
        code, out = cli(self.rf, "eiv", dict(self.york, fit_scale=True))
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("Neyman-Scott", out["error"])

    def test_bad_goodness_of_fit_warns(self):
        doc = dict(self.york, sigma_y=[s / 10 for s in self.york["sigma_y"]], sigma_x=[s / 10 for s in
                                                                                      self.york["sigma_x"]])
        code, out = cli(self.rf, "eiv", doc)
        self.assertEqual(names(out)["goodness-of-fit"]["action"], "warned")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Outliers(unittest.TestCase):
    def test_flagged_not_removed(self):
        rf = load_script("robust_fit")
        code, out = cli(rf, "outliers", points(outlier=7))
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertIn(7, out["flagged"])
        self.assertEqual(len(out["points"]), 30)
        self.assertEqual(names(out)["no-flagged-outliers"]["action"], "warned")
        code, out = cli(rf, "outliers", points(seed=1), "--loss", "huber")
        self.assertEqual(out["flagged"], [])
        self.assertEqual(names(out)["no-flagged-outliers"]["result"], "pass")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        rf = load_script("robust_fit")
        code, out = cli(rf, "fit", points(outlier=7), "--loss", "gauss")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-6 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["c0"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod6-ledger",
                            objective="MOD-6", created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["gaussian-residuals"]["action"], "warned")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "robust_fit.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
            self.assertTrue(o["applicability"]["conditions"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
