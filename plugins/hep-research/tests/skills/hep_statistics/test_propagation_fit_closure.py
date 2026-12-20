"""hep-statistics R3b: propagation_fit.py engine_closure, the closure test G8 of a non-simcal client through the
simulator-inference engine (Part B section 4 R3, phase-4 acceptance). Closed-form provider, the two parameters
D0 (log) and delta, a tensor response model per injection point.

Fast tier only (mechanics, never the acceptance): the record against the engine's own N_c, injection points and
seed streams, with one pseudo-data set's fit forced to fail (replaced, its reason counted); a negative control through
the command line (pseudo-data drawn 1.5 sigma off the injected point: G8 fails on bias, exit 1, reason
closure-failed); the refusals with their reasons (closure-input, flat-direction-in-closure,
response-model-above-tolerance, out-of-domain); labels and ledger (statistical-result.json carries the closure's seed
and outcome); the emulator-error component of a coarse response model enters the fit's covariance and chi2. The
acceptance is the preregistered study docs/dev/hep-statistics-plan/studies/R3b/ (development record; source
repository only). The seeds here (1, 2, 5) are outside the study's stream.
"""
import contextlib
import copy
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPTS = PLUGIN / "skills" / "hep-statistics" / "scripts"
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

if HAVE:
    import propagation_fit as pf  # noqa: E402

from tests.skills.hep_statistics.test_propagation_fit_dom4 import CLOSED_FORM, _record, validate_ok  # noqa: E402

TRUTH = {"D0_cm2_s": 3.0e28, "delta": 0.5}


def _failing_first_fit(seed: int):
    """SurrogateFit.fit that fails (restart-cap) the unconstrained fit of the pseudo-data set on toy_seed(seed, 0)."""
    from core.stats.toy_ensemble import toy_seed
    real = pf.SurrogateFit.fit
    bad = int(toy_seed(seed, 0) % 2 ** 32)

    def fit(self, ys, aux, start, opt, constraint=None):
        if constraint is None and opt.get("seed") == bad:
            return float("nan"), np.asarray(start, dtype=float), False, "restart-cap"
        return real(self, ys, aux, start, opt, constraint)
    return fit


@unittest.skipUnless(HAVE, "needs numpy and scipy")
class EngineClosure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from core.provider.runner import ProviderRunner
        cls.tmp = tempfile.TemporaryDirectory()
        cls.work = Path(cls.tmp.name)
        cls.registry = cls.work / "registry.json"
        proc = subprocess.run([sys.executable, str(PLUGIN / "tools" / "provider_registry.py"), "--write",
                               str(cls.registry)], capture_output=True, text=True, timeout=300)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        edges = [float(f"{v:.12g}") for v in np.logspace(0.5, 2.5, 9)]
        point = dict(TRUTH, L_kpc=4.0, R0_gv=1.0, disc_halfwidth_pc=100.0)
        with ProviderRunner(str(cls.registry), cache_dir=cls.work / "probe") as runner:
            req = {"protocol": "cr-provider/1", "provider": CLOSED_FORM, "provider_version": "0.2.0",
                   "points": [point], "want": ["lis"], "seed": None,
                   "observables": [{"id": "B/C", "axis": "ekn", "unit": "GeV/n",
                                    "bins": [[a, b] for a, b in zip(edges, edges[1:])]}]}
            cls.prediction = runner.evaluate(req)["results"][0]["predictions"][0]
        cls.record = _record(cls.prediction, 0.05)
        with mock.patch.object(pf.SurrogateFit, "fit", _failing_first_fit(1)):
            cls.base = cls.run_fit(cls.config(seed=1))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def config(cls, record=None, **closure) -> dict:
        ec = {"truth": dict(TRUTH), "boundary": "delta", "level": "standard"}
        ec.update(closure)
        return {"provider": {"id": CLOSED_FORM, "version": "0.2.0"},
                "datasets": [{"name": "set-b", "measurement": record or cls.record, "observable": "B/C"}],
                "parameters": {"D0_cm2_s": {"start": 2.5e28, "scale": "log"}, "delta": {"start": 0.45}},
                "fixed": {"R0_gv": 1.0, "disc_halfwidth_pc": 100.0, "L_kpc": 4.0},
                "gate_plan": {"measurement_conditions": {"cross_section_set": "models/xs-illustrative-A.json"}},
                "response_model": {"nodes": 5, "validation_points": 4},
                "engine_closure": ec}

    @classmethod
    def run_fit(cls, cfg):
        return pf.run(cfg, cls.work, str(cls.registry), cache_dir=cls.work / "cache")

    def test_record_follows_the_engine(self):
        from core.simulator_inference import closure as C
        ec = self.base["engine_closure"]
        self.assertEqual(ec["engine"], "core/simulator_inference/engine.py closure_study (the closure component, G8)")
        self.assertEqual((ec["gate"], ec["level"], ec["family"]), ("G8", "standard", self.base["fits"][0]["family"]))
        self.assertEqual(ec["N_c"], C.n_c(2, "standard"))
        self.assertEqual(ec["names"], ["D0_cm2_s", "delta"])
        self.assertEqual(ec["coordinates"], ["ln(D0_cm2_s)", "delta"])
        sig = np.asarray(ec["sigma_design"])
        self.assertTrue(np.all(sig > 0))
        # the truth lies far inside the domain: the interior point is the truth; the boundary point 0.5 sigma
        # inside delta's lower domain bound, D0 at the truth
        interior, boundary = (np.asarray(ec["injection_points"][k]) for k in ("interior", "boundary"))
        self.assertAlmostEqual(interior[1], 0.5, places=12)
        self.assertAlmostEqual(interior[0], np.log(3.0e28), places=9)
        self.assertEqual(boundary[0], interior[0])
        lo_delta = boundary[1] - 0.5 * sig[1]
        self.assertLess(lo_delta, 0.5 - 2 * sig[1])
        self.assertAlmostEqual(ec["injection_points_natural"]["boundary"]["delta"], boundary[1], places=12)
        self.assertEqual(len(ec["response_models"]), 2)
        for k in ("interior", "boundary"):
            e = ec["ensembles"][k]
            self.assertEqual(e["converged"], 93)
            self.assertEqual(e["completed"], e["converged"] + e["not_converged"])
            self.assertEqual(e["seeds_used"], e["completed"])
            self.assertEqual(sum(e["not_converged_reasons"].values()), e["not_converged"])
        # the forced failure of the first interior set: replaced by the next seed, its reason counted
        self.assertGreaterEqual(ec["ensembles"]["interior"]["not_converged_reasons"].get("fit:restart-cap", 0), 1)
        self.assertEqual(ec["status"] == "ok", ec["decision"]["status"] == "passed")
        self.assertEqual(self.base["status"] == "failed", ec["status"] != "ok")

    def test_labels_and_ledger(self):
        """statistical-result.json carries the closure's seed and outcome."""
        ec = self.base["engine_closure"]
        sr = pf.statistical_result_artifact(self.base, self.base["status_label"])
        self.assertEqual(sr["extension"]["seeds"]["engine_closure"], 1)
        self.assertEqual(sr["extension"]["engine_closure"],
                         {"gate": "G8", "family": ec["family"], "level": "standard", "seed": 1,
                          "status": ec["status"], "decision": ec["decision"]["status"], "N_c": 93})
        self.assertTrue(validate_ok(sr))

    def test_negative_control_through_the_command_line(self):
        """Pseudo-data drawn around a prediction 1.5 data sigma above the injected point's: the estimate is biased,
        G8 fails (bias); the command line exits 1 with reason closure-failed, in result.json and
        statistical-result.json."""
        real = pf._toy_data

        def shifted(model, mu_true, aux_true, rng):
            ys, aux = real(model, mu_true, aux_true, rng)
            return {k: v + 1.5 * model.datasets[0].sigma for k, v in ys.items()}, aux
        cfg_path, out = self.work / "negative.json", self.work / "negative-out"
        cfg_path.write_text(json.dumps(self.config(seed=2)), encoding="utf-8")
        stdout = io.StringIO()
        with mock.patch.object(pf, "_toy_data", shifted), contextlib.redirect_stdout(stdout):
            code = pf.main(["fit", "--input", str(cfg_path), "--provider-registry", str(self.registry),
                            "--cache-dir", str(self.work / "cache"), "--out", str(out)])
        self.assertEqual(code, 1)
        res = json.loads(stdout.getvalue())
        ec = res["engine_closure"]
        self.assertEqual((ec["status"], ec["reason"], ec["decision"]["status"]), ("failed", "closure-failed",
                                                                                  "failed"))
        self.assertIn("bias", {f["test"] for f in ec["decision"]["fails"]})
        self.assertEqual((res["status"], res["reason"]), ("failed", "closure-failed"))
        self.assertEqual(json.loads((out / "result.json").read_text())["reason"], "closure-failed")
        sr = json.loads((out / "statistical-result.json").read_text())
        self.assertEqual((sr["extension"]["engine_closure"]["decision"], sr["extension"]["seeds"]["engine_closure"]),
                         ("failed", 2))
        self.assertIn("failed", sr["status"])

    def test_configuration_refusals(self):
        bad = [({"level": "loose"}, pf.FitInputError), ({"truth": {"L_kpc": 4.0}}, pf.FitInputError),
               ({"boundary": "L_kpc"}, pf.FitInputError), ({"seed": -1}, pf.FitInputError),
               ({"shuffle": True}, pf.FitInputError), ({"truth": [1.0]}, pf.FitInputError)]
        for closure, exc in bad:
            with self.subTest(closure=closure):
                with self.assertRaises(exc):
                    self.run_fit(self.config(**closure))

    def test_refusal_reasons(self):
        """Each refusal of the closure with its reason, before any pseudo-data set is fitted."""
        flat = self.config()                              # the closed-form B/C does not depend on the halo height
        flat["parameters"]["disc_halfwidth_pc"] = {"start": flat["fixed"].pop("disc_halfwidth_pc")}
        coarse = self.config()                            # 3 nodes over +-40 sigma: an error of 1.9 data sigma
        coarse["response_model"] = {"nodes": 3, "validation_points": 4, "half_width_sigma": 40.0}
        cases = [("out-of-domain", self.config(truth={"delta": 5.0})),
                 ("closure-input", self.config(record=_record(self.prediction, 20.0))),   # sigma_design > span / 4
                 ("flat-direction-in-closure", flat),
                 ("response-model-above-tolerance", coarse)]
        for reason, cfg in cases:
            with self.subTest(reason=reason):
                with self.assertRaises(pf.FitRefused) as cm:
                    self.run_fit(cfg)
                self.assertEqual(cm.exception.reason, reason)

    def test_emulator_error_enters_the_fit(self):
        """A coarse response model (3 nodes over +-40 sigma, tolerance relaxed): its error component widens the
        covariance and lowers the chi2 of a pseudo-data set against the exact-covariance value; the response model of
        the closure's design (5 nodes, +-5 sigma) has an error below 1e-4 data sigma, where it is negligible."""
        made = []

        class Recorded(pf.SurrogateFit):
            def __init__(self, *a, **k):
                super().__init__(*a, **k)
                made.append(self)

        def one_set(make_pseudo, fit_and_cover, names, sig, bounds, center, seed, level, which):
            made_pseudo.append(make_pseudo(center, 5))
            return {"gate": "G8", "status": "passed", "decision": {"status": "passed"},
                    "injection_points": {"interior": list(center)}}
        worst = {}
        for label, rm_cfg in (("coarse", {"nodes": 3, "validation_points": 4, "half_width_sigma": 40.0,
                                          "tolerance_sigma": 100.0}),
                              ("design", {"nodes": 5, "validation_points": 4})):
            made, made_pseudo = [], []
            cfg = self.config()
            cfg["response_model"] = rm_cfg
            with mock.patch.object(pf, "SurrogateFit", Recorded), \
                    mock.patch.object(pf._engine, "closure_study", one_set):
                self.run_fit(cfg)
            sf = next(m for m in made if m.rm.validation)
            rm = sf.rm
            worst[label] = rm.validation["max_error_over_sigma"]
            plain = copy.copy(sf)
            plain.chol = {ds.name: np.linalg.cholesky(ds.cov) for ds in rm.targets}
            ys, aux = made_pseudo[0]
            z = np.concatenate([(sf.lo[:2] + sf.hi[:2]) / 2, [float(n["aux"]) for n in sf.model.nuisances]])
            with_err, without = sf.chi2(z, ys, aux), plain.chi2(z, ys, aux)
            cov = rm.covariance_with_error()
            for ds in rm.targets:
                added = np.diag(cov[ds.name]) - np.diag(ds.cov)
                self.assertTrue(np.all(added >= 0))
                if label == "coarse":
                    self.assertGreater(float(added.max()), 0.0)
            if label == "coarse":
                self.assertLess(with_err, without * (1 - 1e-3))
            else:
                self.assertAlmostEqual(with_err / without, 1.0, delta=1e-6)
        self.assertGreater(worst["coarse"], 1.0)
        self.assertLess(worst["design"], 1e-4)

    def test_priors_are_refused(self):
        cfg = self.config()
        cfg["parameters"]["delta"]["prior"] = {"mean": 0.5, "sigma": 0.1}
        with self.assertRaises(pf.FitRefused) as cm:
            self.run_fit(cfg)
        self.assertEqual(cm.exception.reason, "parameter-priors-not-supported")

if __name__ == "__main__":
    unittest.main()
