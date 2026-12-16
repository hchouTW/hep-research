"""skills/hep-statistics/scripts/matrix_element_likelihood.py (hep-statistics MOD-8): the command line, its
applicability conditions and the propagation of the ledger.

Four-part set (spec Part B section 7.1; the engine oracles are in tests/core/test_matrix_element.py):
- oracle: the fit recovers the mass of a generated sample and its profile interval brackets the estimate; the
  integration-seed repetition reproduces the estimate;
- coverage: the closure study (docs/dev/hep-statistics-plan/studies/MOD-8/, development record; source repository
  only) runs as batch jobs; not claimed here;
- negative benchmarks: a fit without closure toys is incomplete (exit 3, calibration-not-done); too few closure toys
  are undecided (exit 3, calibration-undecided); an event outside the window, a transfer-function parameter fixed
  although its uncertainty is declared, and malformed inputs are rejected (exit 2); an integration precision above
  the threshold fails (exit 1); an exact transfer function without a declaration warns; closure toys above the cap
  are refused (partitioning) and samples above the validated range need the override;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check.
All inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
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
ENTRY = "skills/hep-statistics/scripts/matrix_element_likelihood.py"
OPERATIONS = ("fit", "closure")
MODEL = {"parton_range": [150.0, 200.0], "reco_window": [160.0, 190.0],
         "processes": [{"name": "signal", "family": "breit-wigner"}, {"name": "background", "family": "exponential"}],
         "transfer_function": {"sigma_abs": 3.0, "sigma_rel": 0.0, "scale_uncertainty": 0.05,
                               "shift_uncertainty": 0.5},
         "parameters": [{"name": "signal.mass", "init": 172.5, "lower": 165.0, "upper": 180.0, "role": "poi"},
                        {"name": "signal.width", "init": 1.4, "role": "fixed"},
                        {"name": "background.slope", "init": 0.03, "role": "fixed"},
                        {"name": "fraction.signal", "init": 0.7, "lower": 0.0, "upper": 1.0, "role": "nuisance"}]}
FAST = ["--points", "8", "--replicas", "4"]


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod8_{name}", SCRIPTS / f"{name}.py")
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


def events(n=150, seed=3, model=MODEL):
    from core.stats import matrix_element as me
    spec = me.Spec(model)
    return me.generate(spec, spec.init(), n, np.random.default_rng(seed)).tolist()


def names(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def model_with(**changes):
    out = json.loads(json.dumps(MODEL))
    out.update(changes)
    return out


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Fit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("matrix_element_likelihood")
        cls.ev = events()

    def test_fit_without_closure_is_incomplete(self):
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])
        led = names(out)
        self.assertEqual((led["acceptance-closure"]["result"], led["acceptance-closure"]["action"]), ("fail", "none"))
        for cond in ("events-in-window", "tf-nuisances-profiled", "fit-converged", "normalization-precision",
                     "integration-precision", "integration-seed-stability", "poi-interior"):
            self.assertEqual(led[cond]["result"], "pass", cond)
        poi = out["poi"]
        self.assertLess(abs(poi["estimate"] - 172.5), 4 * poi["sigma"])
        lo, hi = poi["profile_interval"]
        self.assertLess(lo, poi["estimate"])
        self.assertGreater(hi, poi["estimate"])
        self.assertLess(out["seed_stability"]["shift_over_sigma"], 0.1)
        self.assertEqual(led["asymptotic-events"]["result"], "pass")

    def test_closure_calibrates_or_is_undecided(self):
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, "--closure-toys", "4",
                        "--seed", "17")
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(out["incomplete_reasons"], ["calibration-undecided"])
        self.assertEqual(names(out)["acceptance-closure"]["result"], "inconclusive")
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, "--closure-toys", "4",
                        "--seed", "17", "--closure-tolerance", "5")
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("closure"))
        self.assertEqual(names(out)["acceptance-closure"]["action"], "calibrated")
        self.assertEqual(out["closure"]["n_toys"], 4)
        self.assertEqual(out["closure"]["generated_at"], "fitted point (plug-in)")

    def test_rejections(self):
        bad_ev = self.ev[:-1] + [195.0]
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": bad_ev}, *FAST)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("events-in-window", out["error"])
        pars = [dict(r) for r in MODEL["parameters"]] + [{"name": "tf.shift", "init": 0.0, "role": "fixed"}]
        code, out = cli(self.mod, "fit", {"model": model_with(parameters=pars), "events": self.ev}, *FAST)
        self.assertEqual(code, 2)
        self.assertIn("tf-nuisances-profiled", out["error"])
        tf = dict(MODEL["transfer_function"])
        del tf["scale_uncertainty"]
        code, out = cli(self.mod, "fit", {"model": model_with(transfer_function=tf), "events": self.ev}, *FAST)
        self.assertEqual(code, 2)
        for doc, extra in (({"model": MODEL}, []), ({"model": MODEL, "events": [], "x": 1}, []),
                           ({"model": MODEL, "events": self.ev}, ["--closure-toys", "3"]),
                           ({"model": MODEL, "events": self.ev}, ["--closure-toys", "3000", "--seed", "1"]),
                           ({"model": MODEL, "events": self.ev}, ["--points", "1"]),
                           ({"model": MODEL, "events": self.ev}, ["--cl", "1.5"])):
            code, out = cli(self.mod, "fit", doc, *FAST, *extra)
            self.assertEqual((code, out["status"]), (2, "rejected"), (extra, out))
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, "--points", "512", "--replicas", "4")
        self.assertEqual(code, 2)
        self.assertIn("allow-outside-validated-range", out["error"])

    def test_integration_precision_failure(self):
        appl = {"overrides": [{"condition": "integration-precision", "value": 1e-9,
                               "justification": "probe of the failure path"}]}
        code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, appl=appl)
        self.assertEqual((code, out["status"]), (1, "failed"))
        item = names(out)["integration-precision"]
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        self.assertEqual(item["override"]["value"], 1e-9)

    def test_exact_transfer_function_warns_unless_declared(self):
        tf = dict(MODEL["transfer_function"], scale_uncertainty=0.0, shift_uncertainty=0.0)
        doc = {"model": model_with(transfer_function=tf), "events": self.ev}
        code, out = cli(self.mod, "fit", doc, *FAST)
        self.assertEqual(names(out)["tf-exact"]["action"], "warned")
        self.assertTrue(any(w.startswith("tf-exact") for w in out["warnings"]))
        appl = {"declarations": [{"name": "tf-exact", "justification": "synthetic: the smearing is known"}]}
        code, out = cli(self.mod, "fit", doc, *FAST, appl=appl)
        self.assertEqual((names(out)["tf-exact"]["result"], names(out)["tf-exact"]["action"]),
                         ("not-checked", "declared"))
        roles = {r["name"]: r["role"] for r in out["model"]["parameters"]}
        self.assertEqual((roles["tf.scale"], roles["tf.shift"]), ("fixed", "fixed"))

    def test_closure_operation(self):
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120, "truth": {"signal.mass": 171.0}},
                        *FAST, "--toys", "3", "--seed", "5")
        self.assertEqual((code, out["status"]), (0, "ok"))
        self.assertEqual(out["truth"]["signal.mass"], 171.0)
        self.assertEqual(out["closure"]["n_toys"], 3)
        self.assertEqual(names(out)["enough-toys"]["action"], "warned")
        self.assertEqual(names(out)["closure-unbiased"]["result"], "pass")
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120}, *FAST, "--toys", "3")
        self.assertEqual(code, 2)
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120, "truth": {"nope": 1.0}}, *FAST,
                        "--toys", "3", "--seed", "5")
        self.assertEqual(code, 2)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        mod = load_script("matrix_element_likelihood")
        tf = dict(MODEL["transfer_function"], scale_uncertainty=0.0, shift_uncertainty=0.0)
        code, out = cli(mod, "fit", {"model": model_with(transfer_function=tf), "events": events(100)}, *FAST)
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-8 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None,
                            poi=["signal.mass"], model=None, prior=None, sampler=None, assume_status=None,
                            artifact_id="mod8-ledger", objective="MOD-8", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["tf-exact"]["action"], "warned")
        self.assertEqual(summary["acceptance-closure"]["action"], "none")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "matrix_element_likelihood.json").read_text())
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
