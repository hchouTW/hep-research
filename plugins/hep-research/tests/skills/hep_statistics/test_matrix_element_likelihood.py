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
  are refused (partitioning) and samples above the validated range need the override; an undecided closure is
  incomplete (exit 3, closure-decided inconclusive), never a pass; a forced fit failure fails (fit-converged);
  threshold overrides make normalization-precision and integration-seed-stability fail and asymptotic-events warn;
  a POI on its bound warns (poi-interior); more than 1% failed closure toys fail the run; a forced closure bias
  inside the R1 tolerance holds and outside it fails (closure exit 1, fit exit 3);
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
from unittest import mock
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
        # 3 toys do not resolve 0.1 toy sd: undecided is incomplete (exit 3), never a pass
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120, "truth": {"signal.mass": 171.0}},
                        *FAST, "--toys", "3", "--seed", "5")
        self.assertEqual((code, out["status"]), (3, "incomplete"), out.get("closure"))
        self.assertEqual(out["incomplete_reasons"], ["calibration-undecided"])
        led = names(out)
        self.assertEqual(led["closure-decided"]["result"], "inconclusive")
        self.assertEqual(led["closure-unbiased"]["result"], "not-checked")
        self.assertEqual(out["truth"]["signal.mass"], 171.0)
        self.assertEqual(out["closure"]["n_toys"], 3)
        self.assertEqual(out["closure"]["outcome"], "undecided")
        self.assertEqual(led["enough-toys"]["action"], "warned")
        # a tolerance of 5 toy sd is resolved by 3 toys: decided and unbiased
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120, "truth": {"signal.mass": 171.0}},
                        *FAST, "--toys", "3", "--seed", "5", "--closure-tolerance", "5")
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("closure"))
        led = names(out)
        self.assertEqual((led["closure-decided"]["result"], led["closure-unbiased"]["result"]), ("pass", "pass"))
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120}, *FAST, "--toys", "3")
        self.assertEqual(code, 2)
        code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120, "truth": {"nope": 1.0}}, *FAST,
                        "--toys", "3", "--seed", "5")
        self.assertEqual(code, 2)


def fake_closure(bias, sd=0.5, failed=0):
    """A stand-in for matrix_element.closure: deterministic estimates truth + bias + sd z_i (z_i a fixed normal
    sample), the first `failed` toys failed."""
    def run(spec, truth, n_events, start, stop, seed, **kw):
        z = np.random.default_rng(seed).standard_normal(stop - start)
        z = (z - z.mean()) / z.std(ddof=1)
        p = spec.index[spec.poi]
        out = []
        for j, i in enumerate(range(start, stop)):
            if j < failed:
                out.append({"index": i, "ok": False})
                continue
            est = truth[p] + bias + sd * z[j]
            out.append({"index": i, "ok": True, "estimate": est, "sigma": sd, "pull": (est - truth[p]) / sd,
                        "covered": abs(est - truth[p]) <= sd})
        return out
    return run


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class NonPass(unittest.TestCase):
    """Every fail, warn and incomplete path of the conditions not covered above: threshold-override probes, a forced
    fit failure, forced failed closure toys and a forced closure bias (inside and outside the R1 tolerance)."""
    @classmethod
    def setUpClass(cls):
        cls.mod = load_script("matrix_element_likelihood")
        cls.ev = events()
        from core.stats import matrix_element as me
        cls.me = me

    def override(self, cond, value):
        return {"overrides": [{"condition": cond, "value": value, "justification": "probe of the failure path"}]}

    def test_fit_not_converged_fails(self):
        def failing(lik, cl=0.6827, **kw):
            return {"ok": False, "theta": [], "nll": None, "reasons": ["forced"], "at_bound": {},
                    "boundary_minimum": None}
        with mock.patch.object(self.me, "fit", failing):
            code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST)
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertEqual(names(out)["fit-converged"]["result"], "fail")
        self.assertIn("forced", out["message"])

    def test_threshold_overrides_fail_or_warn(self):
        for cond, value, expect in (("normalization-precision", 1e-15, (1, "failed")),
                                    ("integration-seed-stability", 1e-12, (1, "failed")),
                                    ("asymptotic-events", 10 ** 6, (3, "incomplete"))):
            code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, appl=self.override(cond, value))
            self.assertEqual((code, out["status"]), expect, (cond, out.get("assumption_ledger")))
            item = names(out)[cond]
            self.assertEqual(item["result"], "fail", cond)
            self.assertEqual(item["action"], "warned" if cond == "asymptotic-events" else "none", cond)

    def test_poi_on_its_bound_warns(self):
        pars = [dict(r) for r in MODEL["parameters"]]
        pars[0].update(upper=171.0, init=170.5)   # the data prefer about 172.5: the POI stops on its upper bound
        code, out = cli(self.mod, "fit", {"model": model_with(parameters=pars), "events": events()}, *FAST)
        led = names(out)
        self.assertEqual(led["fit-converged"]["result"], "pass", out.get("message"))
        self.assertEqual((led["poi-interior"]["result"], led["poi-interior"]["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("poi-interior") for w in out["warnings"]))

    def test_failed_closure_toys_fail_the_run(self):
        with mock.patch.object(self.me, "closure", fake_closure(0.0, failed=2)):
            code, out = cli(self.mod, "closure", {"model": MODEL, "n_events": 120}, *FAST, "--toys", "100",
                            "--seed", "5")
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assertEqual(names(out)["closure-toy-failures"]["result"], "fail")
            self.assertEqual(out["closure"]["n_failed"], 2)
            code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, "--closure-toys", "100",
                            "--seed", "5")
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assertEqual(names(out)["closure-toy-failures"]["result"], "fail")

    def test_forced_closure_bias(self):
        # 1000 toys of sd 0.5: sigma_comb 0.0158, tau 0.05, bound 0.081. A bias of 0.07 (4.4 standard errors) is
        # inside the tolerance and holds; 0.2 is outside and fails (closure: exit 1; fit: acceptance-closure
        # not applied, exit 3).
        doc = {"model": MODEL, "n_events": 120}
        with mock.patch.object(self.me, "closure", fake_closure(0.07)):
            code, out = cli(self.mod, "closure", doc, *FAST, "--toys", "1000", "--seed", "5")
        self.assertEqual((code, out["status"]), (0, "ok"), out["closure"])
        self.assertEqual(names(out)["closure-unbiased"]["result"], "pass")
        with mock.patch.object(self.me, "closure", fake_closure(0.2)):
            code, out = cli(self.mod, "closure", doc, *FAST, "--toys", "1000", "--seed", "5")
            self.assertEqual((code, out["status"]), (1, "failed"), out["closure"])
            self.assertEqual(names(out)["closure-unbiased"]["result"], "fail")
            self.assertEqual(out["closure"]["outcome"], "fails")
            code, out = cli(self.mod, "fit", {"model": MODEL, "events": self.ev}, *FAST, "--closure-toys", "1000",
                            "--seed", "5")
            self.assertEqual((code, out["status"]), (3, "incomplete"))
            self.assertEqual(out["incomplete_reasons"], ["calibration-not-applied"])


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
