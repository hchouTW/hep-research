"""hep-statistics R3b: propagation_fit.py engine_closure, the closure test G8 of a non-simcal client through the
simulator-inference engine (Part B section 4 R3, phase-4 acceptance). Closed-form provider, the two parameters
D0 (log) and delta, a tensor response model per injection point.

Fast tier only (mechanics, never the acceptance): the record against the engine's own N_c, injection points and
seed streams; a negative control (pseudo-data drawn 1.5 sigma off the injected point: G8 fails on bias, the run is
failed with reason closure-failed); the configuration refusals. The acceptance is the preregistered study
docs/dev/hep-statistics-plan/studies/R3b/ (development record; source repository only). The seeds here (1, 2) are
outside the study's stream.
"""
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

from tests.skills.hep_statistics.test_propagation_fit_dom4 import CLOSED_FORM, _record  # noqa: E402

TRUTH = {"D0_cm2_s": 3.0e28, "delta": 0.5}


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
            cls.record = _record(runner.evaluate(req)["results"][0]["predictions"][0], 0.05)
        cls.base = cls.run_fit(cls.config(seed=1))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    @classmethod
    def config(cls, **closure) -> dict:
        ec = {"truth": dict(TRUTH), "boundary": "delta", "level": "standard"}
        ec.update(closure)
        return {"provider": {"id": CLOSED_FORM, "version": "0.2.0"},
                "datasets": [{"name": "set-b", "measurement": cls.record, "observable": "B/C"}],
                "parameters": {"D0_cm2_s": {"start": 2.5e28, "scale": "log"}, "delta": {"start": 0.45}},
                "fixed": {"R0_gv": 1.0, "disc_halfwidth_pc": 100.0, "L_kpc": 4.0},
                "gate_plan": {"measurement_conditions": {"cross_section_set": "models/xs-illustrative-A.json"}},
                "response_model": {"nodes": 5, "validation_points": 4},
                "engine_closure": ec}

    @classmethod
    def run_fit(cls, cfg):
        return pf.run(cfg, cls.work, str(cls.registry), cache_dir=cls.work / "cache")

    def test_record_follows_the_engine(self):
        from core.simcal import closure as C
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
        self.assertEqual(ec["status"] == "ok", ec["decision"]["status"] == "passed")
        self.assertEqual(self.base["status"] == "failed", ec["status"] != "ok")

    def test_negative_control_biased_pseudo_data_fail(self):
        """Pseudo-data drawn around a prediction 1.5 data sigma above the injected point's: the estimate is biased,
        G8 fails (bias), and the run is failed with reason closure-failed."""
        real = pf._toy_data

        def shifted(model, mu_true, aux_true, rng):
            ys, aux = real(model, mu_true, aux_true, rng)
            return {k: v + 1.5 * model.datasets[0].sigma for k, v in ys.items()}, aux
        with mock.patch.object(pf, "_toy_data", shifted):
            res = self.run_fit(self.config(seed=2))
        ec = res["engine_closure"]
        self.assertEqual((ec["status"], ec["reason"], ec["decision"]["status"]), ("failed", "closure-failed",
                                                                                  "failed"))
        self.assertIn("bias", {f["test"] for f in ec["decision"]["fails"]})
        self.assertEqual((res["status"], res["reason"]), ("failed", "closure-failed"))

    def test_configuration_refusals(self):
        bad = [({"level": "loose"}, pf.FitInputError), ({"truth": {"L_kpc": 4.0}}, pf.FitInputError),
               ({"boundary": "L_kpc"}, pf.FitInputError), ({"seed": -1}, pf.FitInputError),
               ({"shuffle": True}, pf.FitInputError), ({"truth": [1.0]}, pf.FitInputError),
               ({"truth": {"delta": 5.0}}, pf.FitRefused)]
        for closure, exc in bad:
            with self.subTest(closure=closure):
                with self.assertRaises(exc):
                    self.run_fit(self.config(**closure))

    def test_priors_are_refused(self):
        cfg = self.config()
        cfg["parameters"]["delta"]["prior"] = {"mean": 0.5, "sigma": 0.1}
        with self.assertRaises(pf.FitRefused) as cm:
            self.run_fit(cfg)
        self.assertEqual(cm.exception.reason, "parameter-priors-not-supported")

if __name__ == "__main__":
    unittest.main()
