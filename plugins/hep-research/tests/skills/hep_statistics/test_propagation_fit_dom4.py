"""hep-statistics DOM-4: propagation global fits connected to the simulator-inference engine (Part B section 6.8).

The emulator error enters the likelihood: core/simcal/engine.py prediction_error_covariance (the provider's own
numerical uncertainty components) and accuracy_bound_covariance (fraction x sigma_data), used by propagation_fit.py's
emulator_error. Four-part set (Part B section 7.1):
- oracle: the covariance helpers against hand-built sums; the fit's added sigma against the emulator provider's own
  components read independently at the start point;
- coverage: on a synthetic linear-Gaussian model with an emulator error, the chi2 at the truth covers its 68.27%
  quantile at the nominal rate only when the error is in the covariance (4000 toys, binomial error 0.0074, tolerance
  delta = 0.03 of section 7.1, the CMB-2 pattern), and undercovers when the emulator is treated as exact;
- negatives: malformed components, fractions outside (0, 1], unknown sources, "provider" with a provider that returns
  no numerical component (refused, emulator-error-missing, exit 1), bad configuration (exit 2);
- labels and ledger: the result's emulator_error record, the warning for an emulator fitted without it, the
  covariance record of each dataset, and a non-converged family labelled failed (status failed, exit 1, no interval).
The capability-map row stays outside v1 while D9 is NOT MET (QUAINT-Vc0 not converged, VALIDATION F1C-R18).
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "propagation_fit.py"
for p in (PLUGIN, SCRIPTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE = True
except ImportError:  # pragma: no cover
    np = None
    HAVE = False

from core.simcal import engine  # noqa: E402  (NumPy imported there in a try)

if HAVE:
    import propagation_fit as pf  # noqa: E402

E2_HOLDOUT = PLUGIN / "tests" / "adapters" / "fixtures" / "cr_propagation" / "e2" / "holdout.json"
CLOSED_FORM = "cr-secondary-ratio-closed-form"
RECORD_KEYS = ["emulator_model", "ml_artifact", "domain_status", "training_provider"]


def _record(pred: dict, rel_sigma: float) -> dict:
    from contracts import CONTRACTS_VERSION
    y = pred["values"]["values"]
    return {"contract_version": CONTRACTS_VERSION, "artifact_id": "dom4-test-asimov",
            "artifact_type": "dataset-record",
            "objective": "SYNTHETIC Asimov B/C points from a provider at an ILLUSTRATIVE truth point",
            "bindings": {"experiments": [], "theory": []},
            "versions": {"plugin": "", "contracts": CONTRACTS_VERSION, "profiles": {}},
            "provenance": {"producer_skill": "hep-statistics", "created": "2026-12-16", "evidence_ids": []},
            "inputs": [], "outputs": [], "status": ["synthetic", "asimov"], "unresolved_inputs": [],
            "extension": {"dataset_id": "synthetic:dom4-test", "source_evidence_ids": [],
                          "observable": copy.deepcopy(pred["observable"]),
                          "data": {"edges": pred["values"]["edges"], "values": y, "unit": "1",
                                   "uncertainties": [{"name": "statistical", "kind": "statistical",
                                                      "correlation": "uncorrelated",
                                                      "values": [rel_sigma * v for v in y]}]},
                          "covariance": {"status": "present"}, "status": "synthetic"}}


@unittest.skipIf(np is None, "the engine's covariance helpers need NumPy")
class EngineEmulatorError(unittest.TestCase):
    def test_oracle_sum_of_components(self):
        a, b, c = [1.0, 2.0, -1.0], [0.5, 0.5, 0.5], [3.0, 0.0, 1.0]
        comps = [{"name": "pc1", "kind": "numerical", "correlation": "fully-correlated", "values": a},
                 {"name": "rest", "kind": "numerical", "correlation": "uncorrelated", "values": b},
                 {"name": "stat", "kind": "statistical", "correlation": "uncorrelated", "values": c}]
        cov, names = engine.prediction_error_covariance(comps, 3)
        self.assertEqual(names, ["pc1", "rest"])     # a component of another kind is not the emulator's error
        expect = np.outer(a, a) + np.diag(np.square(b))
        self.assertTrue(np.array_equal(cov, expect))
        self.assertEqual(engine.prediction_error_covariance([], 2)[1], [])
        self.assertTrue(np.allclose(engine.accuracy_bound_covariance([2.0, 4.0], 0.1), np.diag([0.04, 0.16]),
                                    rtol=1e-15, atol=0))

    def test_negative_inputs(self):
        bad = [[{"name": "x", "kind": "numerical", "correlation": "uncorrelated", "values": [1.0]}],
               [{"name": "x", "kind": "numerical", "correlation": "uncorrelated", "values": [1.0, float("nan")]}],
               [{"name": "x", "kind": "numerical", "correlation": "partial", "values": [1.0, 1.0]}],
               [{"name": "x", "kind": "numerical", "correlation": "uncorrelated", "values": "1, 1"}]]
        for comps in bad:
            with self.subTest(comps=comps), self.assertRaises(engine.EngineError) as ctx:
                engine.prediction_error_covariance(comps, 2)
            self.assertEqual(ctx.exception.code, "emulator-error-input")
        for fraction in (0.0, -0.1, 1.5, float("nan"), float("inf")):
            with self.subTest(fraction=fraction), self.assertRaises(engine.EngineError):
                engine.accuracy_bound_covariance([1.0], fraction)

    @unittest.skipUnless(HAVE, "needs SciPy for the chi2 quantile")
    def test_coverage_only_with_the_error_in_the_covariance(self):
        """Linear-Gaussian toys: y = mu + data noise + emulator error (a correlated principal component and an
        uncorrelated rest). The chi2 at the truth covers its 68.27% quantile at the nominal rate with the error in
        the covariance (point estimate >= C - delta and <= C + delta) and undercovers (< C - delta) without it."""
        from scipy.stats import chi2
        n, toys, c_nom = 10, 4000, 0.6827
        delta = min(0.03, 0.3 * (1 - c_nom))
        rng = np.random.default_rng(20261216)       # a unit test, no study stream
        v_data = np.diag(np.full(n, 1.0))
        comps = [{"name": "pc1", "kind": "numerical", "correlation": "fully-correlated",
                  "values": list(np.linspace(0.6, 1.2, n))},
                 {"name": "rest", "kind": "numerical", "correlation": "uncorrelated", "values": [0.5] * n}]
        v_emu, _ = engine.prediction_error_covariance(comps, n)
        q = chi2.ppf(c_nom, n)
        l_data, l_total = np.linalg.cholesky(v_data), np.linalg.cholesky(v_data + v_emu)
        r = l_total @ rng.normal(size=(n, toys))           # data noise and emulator error together
        cover_total = np.mean(np.sum(np.linalg.solve(l_total, r) ** 2, axis=0) <= q)
        cover_exact = np.mean(np.sum(np.linalg.solve(l_data, r) ** 2, axis=0) <= q)
        self.assertLessEqual(np.sqrt(c_nom * (1 - c_nom) / toys), 0.01)
        self.assertGreaterEqual(cover_total, c_nom - delta)
        self.assertLessEqual(cover_total, c_nom + delta)
        self.assertLess(cover_exact, c_nom - delta)

    def test_catalogue_and_clients(self):
        self.assertEqual(set(engine.EMULATOR_ERROR_SOURCES), {"provider", "accuracy-bound", "datasets"})
        self.assertEqual(set(engine.EMULATOR_PROVIDERS), {"emulator", "emulator-pbar"})
        for spec in engine.EMULATOR_PROVIDERS.values():
            self.assertTrue(set(spec["sources"]) <= set(engine.EMULATOR_ERROR_SOURCES))
        self.assertEqual(engine.EMULATOR_PROVIDERS["emulator-pbar"]["fraction"], 0.1)
        src = SCRIPT.read_text(encoding="utf-8")
        for name in engine.CLIENTS["propagation_fit"]["uses"]:
            with self.subTest(name=name):
                self.assertTrue(hasattr(engine, name), name)
                self.assertIn(f"_engine.{name}", src)   # propagation_fit reaches it through the engine

    def test_emulator_pbar_fraction_is_its_accuracy_rule(self):
        sys.path.insert(0, str(PLUGIN / "adapters" / "cr-propagation" / "assets"))
        try:
            import emulator_pbar_model as epm
        finally:
            sys.path.remove(str(PLUGIN / "adapters" / "cr-propagation" / "assets"))
        self.assertEqual(engine.EMULATOR_PROVIDERS["emulator-pbar"]["fraction"], epm.ACCURACY_RULE["background"]["max"])


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class EmulatorErrorInTheFit(unittest.TestCase):
    """propagation_fit.py with the committed Gaussian-process emulator provider (no USINE) and the closed-form
    provider (a provider that is not an emulator)."""

    @classmethod
    def setUpClass(cls):
        from core.provider.runner import ProviderRunner
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.registry = cls.work / "registry.json"
        proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write",
                               str(cls.registry)], capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        holdout = json.loads(E2_HOLDOUT.read_text(encoding="utf-8"))
        cls.truth = dict(holdout["truth"]["point"])
        cls.start = dict(cls.truth, D0_cm2_s=2.8e28, delta=0.48)
        bins = holdout["observable"]["bins"][4:14]
        obs = [{"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": bins}]
        with ProviderRunner(str(cls.registry), cache_dir=cls.work / "probe") as runner:
            def one(point):
                req = {"protocol": "cr-provider/1", "provider": "emulator", "provider_version": "1.0.0",
                       "points": [point], "observables": obs, "want": ["lis"], "seed": None}
                return runner.evaluate(req)["results"][0]["predictions"][0]
            cls.pred_truth, cls.pred_start = one(cls.truth), one(cls.start)
        cls.record = _record(cls.pred_truth, 0.02)
        edges = [float(f"{v:.12g}") for v in np.logspace(0.5, 2.5, 9)]
        cf_point = {"D0_cm2_s": 3.0e28, "delta": 0.5, "L_kpc": 4.0, "R0_gv": 1.0, "disc_halfwidth_pc": 100.0}
        with ProviderRunner(str(cls.registry), cache_dir=cls.work / "probe-cf") as runner:
            req = {"protocol": "cr-provider/1", "provider": CLOSED_FORM, "provider_version": "0.2.0",
                   "points": [cf_point], "want": ["lis"], "seed": None,
                   "observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n",
                                    "bins": [[a, b] for a, b in zip(edges, edges[1:])]}]}
            cls.cf_record = _record(runner.evaluate(req)["results"][0]["predictions"][0], 0.05)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def emulator_config(self, **extra) -> dict:
        cfg = {"provider": {"id": "emulator", "version": "1.0.0"},
               "datasets": [{"name": "bc", "measurement": self.record, "observable": "B/C"}],
               "parameters": {"D0_cm2_s": {"start": self.start["D0_cm2_s"], "scale": "log"},
                              "delta": {"start": self.start["delta"]}},
               "fixed": {k: self.truth[k] for k in ("V_A_kms", "V_c_kms", "eta")},
               "gate_plan": {"measurement_conditions": {}}, "run_record_keys": RECORD_KEYS,
               "intervals": ["delta"]}
        cfg.update(extra)
        return cfg

    def closed_form_config(self, **extra) -> dict:
        cfg = {"provider": {"id": CLOSED_FORM, "version": "0.2.0"},
               "datasets": [{"name": "set-b", "measurement": self.cf_record, "observable": "B/C"}],
               "parameters": {"D0_cm2_s": {"start": 2.5e28, "scale": "log"}, "delta": {"start": 0.45}},
               "fixed": {"R0_gv": 1.0, "disc_halfwidth_pc": 100.0, "L_kpc": 4.0},
               "gate_plan": {"measurement_conditions": {"cross_section_set": "models/xs-illustrative-A.json"}}}
        cfg.update(extra)
        return cfg

    def run_fit(self, cfg, cache="cache"):
        return pf.run(cfg, self.work, str(self.registry), cache_dir=self.work / cache)

    def cli(self, cfg) -> tuple:
        path = self.work / "cli-config.json"
        path.write_text(json.dumps(cfg), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), "fit", "--input", str(path), "--provider-registry",
                               str(self.registry), "--cache-dir", str(self.work / "cli-cache")],
                              capture_output=True, text=True, timeout=600)
        return proc.returncode, json.loads(proc.stdout)

    @staticmethod
    def sigma(res, name="delta"):
        return next(p for p in res["fits"][0]["parameters"] if p["name"] == name)["sigma_coordinate"]

    def test_provider_error_enters_the_covariance(self):
        res = self.run_fit(self.emulator_config(emulator_error={"from": "provider"}))
        self.assertEqual(res["status"], "ok")
        rec = res["emulator_error"]
        self.assertEqual((rec["from"], rec["provider"], rec["entered"]), ("provider", "emulator", True))
        cov, names = engine.prediction_error_covariance(self.pred_start["uncertainties"], 10)   # independent read
        self.assertIn("emulator-dropped-components", names)
        entry = rec["datasets"]["bc"]
        self.assertEqual((entry["components"], entry["at"]), (names, "start point"))
        self.assertTrue(np.allclose(entry["added_sigma"], np.sqrt(np.diag(cov)), rtol=1e-12, atol=0))
        self.assertEqual(res["datasets"][0]["covariance"]["emulator_error"], entry)
        self.assertNotIn("emulator", " ".join(res["warnings"]))
        exact = self.run_fit(self.emulator_config())
        self.assertGreater(self.sigma(res), self.sigma(exact))   # the error widens the measurement
        self.assertAlmostEqual(res["fits"][0]["chi2"], 0.0, places=6)   # Asimov data at the truth

    def test_without_the_key_an_emulator_is_flagged(self):
        res = self.run_fit(self.emulator_config())
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["emulator_error"], {"from": "not-declared", "provider": "emulator", "entered": False,
                                                 "supported_sources": ["provider", "datasets"]})
        self.assertTrue(any("emulator_error is not declared" in w for w in res["warnings"]))
        self.assertNotIn("emulator_error", res["datasets"][0]["covariance"])

    def test_datasets_statement_is_recorded_and_changes_nothing(self):
        res = self.run_fit(self.emulator_config(emulator_error={"from": "datasets"}))
        exact = self.run_fit(self.emulator_config())
        self.assertTrue(res["emulator_error"]["entered"].startswith("stated by the caller"))
        self.assertEqual(self.sigma(res), self.sigma(exact))
        self.assertFalse(any("emulator_error is not declared" in w for w in res["warnings"]))

    def test_accuracy_bound_and_a_provider_that_is_not_an_emulator(self):
        plain = self.run_fit(self.closed_form_config(), cache="cache-cf")
        self.assertNotIn("emulator_error", plain)                       # unchanged output for other providers
        res = self.run_fit(self.closed_form_config(emulator_error={"from": "accuracy-bound", "fraction": 0.1}),
                           cache="cache-cf")
        sigma_data = [0.05 * v for v in self.cf_record["extension"]["data"]["values"]]
        entry = res["emulator_error"]["datasets"]["set-b"]
        self.assertTrue(np.allclose(entry["added_sigma"], [0.1 * s for s in sigma_data], rtol=1e-12, atol=0))
        self.assertEqual(entry["correlation"], "uncorrelated")
        ratio = self.sigma(res) / self.sigma(plain)                      # total sigma sqrt(1 + 0.1^2) per bin
        self.assertAlmostEqual(ratio, (1 + 0.1 ** 2) ** 0.5, places=4)

    def test_provider_without_components_is_refused(self):
        with self.assertRaises(pf.FitRefused) as ctx:
            self.run_fit(self.closed_form_config(emulator_error={"from": "provider"}), cache="cache-cf")
        self.assertEqual(ctx.exception.reason, "emulator-error-missing")
        code, out = self.cli(self.closed_form_config(emulator_error={"from": "provider"}))
        self.assertEqual((code, out["status"], out["reason"]), (1, "failed", "emulator-error-missing"))

    def test_bad_configuration_is_rejected(self):
        for ee in ({"from": "guess"}, {"from": "provider", "fraction": 0.1}, {"from": "accuracy-bound"},
                   {"from": "accuracy-bound", "fraction": 0.0}, {"from": "accuracy-bound", "fraction": 2.0},
                   {"from": "provider", "extra": 1}, "provider"):
            with self.subTest(ee=ee), self.assertRaises(pf.FitInputError):
                self.run_fit(self.closed_form_config(emulator_error=ee), cache="cache-cf")
        code, out = self.cli(self.closed_form_config(emulator_error={"from": "guess"}))
        self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_non_converged_family_is_failed_and_not_a_result(self):
        cfg = self.closed_form_config(optimizer={"max_iterations": 1, "max_restarts": 0}, intervals=["delta"])
        res = self.run_fit(cfg, cache="cache-cf")
        fit = res["fits"][0]
        self.assertEqual(fit["status"], "failed")
        self.assertEqual(res["status"], "failed")
        self.assertNotIn("profile_intervals", fit)
        code, out = self.cli(cfg)
        self.assertEqual((code, out["status"]), (1, "failed"))


class CapabilityStaysOutsideV1(unittest.TestCase):
    """DOM-4 acceptance: D9 is NOT MET for all three families while QUAINT-Vc0 does not converge (F1C-R18), so the
    capability-map row stays outside v1 and says so."""

    def test_row(self):
        doc = json.loads((PLUGIN / "docs" / "capability-map.json").read_text(encoding="utf-8"))
        row = next(r for r in doc["capabilities"] if r["id"] == "propagation-global-fits")
        self.assertIs(row["v1"], False)
        self.assertIn("D9", row.get("note", ""))
        self.assertIn("NOT MET", row["note"])


if __name__ == "__main__":
    unittest.main()
