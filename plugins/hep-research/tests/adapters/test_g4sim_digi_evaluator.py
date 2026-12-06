"""Task g4sim-digi WP1a and WP1b: the g4sim evaluator (adapters/geant4/assets/g4sim_simcal_eval.py) with
`evaluator.digitizer: g4sim_digi` against `digitizer: python`, bit for bit: coupling `g4sim` through g4sim_digi, coupling
`quantile` through the hybrid of WP1b. The run order: check_job, eligibility, job_with_keys, the canonical job
(core/simulation/digitize.canonical_job), then the binary (--no-times, or the two hybrid modes); the error rule (the
Python reference's exception re-raised, evaluator.digitizer_divergence when it gives a value);
evaluator.digitizer_ineligible for an ineligible call, never a fallback. The evaluator is constructed directly (build()
refuses g4sim_digi until WP5). The binary is built from this checkout into a temporary folder; without a compiler the
tests skip (on the task's site they must run). Synthetic; the slow tier adds larger batches."""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "tests" / "core"))
sys.path.insert(0, str(ROOT / "adapters" / "geant4" / "assets"))

import g4sim_digi_support as GS  # noqa: E402
import test_simcal_g4sim_eval_base as TB  # noqa: E402
import g4sim_simcal_eval as E  # noqa: E402
from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import digitize  # noqa: E402

SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
THETAS = [{}, {"light_yield": 230.0}, {"gain": 1.3}, {"birks": 0.13}, {"beam_mean": "520"},
          {"light_yield": 180.0, "gain": 0.8, "birks": 0.09}]


def pair(events=48, light=None, coupling="g4sim", **kw):
    """The same plan with digitizer python and g4sim_digi (coupling g4sim by default; quantile runs the WP1b hybrid)."""
    plan = TB._plan(coupling, events=events, **kw)
    if light is not None:
        plan["evaluator"]["documents"]["maps"]["light"] = light
    cpp = copy.deepcopy(plan)
    cpp["evaluator"]["digitizer"] = "g4sim_digi"
    return E.G4simEvaluator(plan["evaluator"], plan), E.G4simEvaluator(cpp["evaluator"], cpp)


@unittest.skipIf(GS.COMPILER is None, "no C++ compiler: g4sim_digi is not built")
class Evaluator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.binary = GS.build(Path(cls.tmp.name), defines=GS.identity_defines())
        cls.env = mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: str(cls.binary)})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.tmp.cleanup()

    def same(self, a, b, what):
        self.assertEqual(TB.exact(a), TB.exact(b), what)

    def compare(self, py, cpp, thetas):
        for theta in thetas:
            for seeds in (None, {"batch": "other"}):
                self.same(py.evaluate(theta, seeds=seeds), cpp.evaluate(theta, seeds=seeds), (theta, seeds))
        for sign in (1, -1):
            self.same(py.birks_bound_shift({"birks": 0.12}, sign), cpp.birks_bound_shift({"birks": 0.12}, sign), sign)
        for theta in thetas[:3]:
            a = py.resample("response", theta, None, None, "nominal", None, {"batch": "other"})
            b = cpp.resample("response", theta, None, None, "nominal", None, {"batch": "other"})
            self.same(a, b, ("resample", theta))
            self.assertIs(type(b["channel_rows"]), list)
            self.assertTrue(all(type(r) is tuple for r in b["channel_rows"]))
            self.same(py.evaluate_from("response", a, theta, None, None, "nominal", {"batch": "other"}),
                      cpp.evaluate_from("response", b, theta, None, None, "nominal", {"batch": "other"}), theta)

    def test_identical_timing_off(self):
        self.compare(*pair(), THETAS)

    def test_identical_timing_on(self):
        self.compare(*pair(timing=True), THETAS[:4])

    def test_identical_pde_routes(self):
        self.compare(*pair(pde={"parameter": "pde", "route": "2_1", "component": 1, "nominal": 1.0}),
                     [{}, {"pde": 0.4}, {"pde": 0.7, "gain": 1.2}])
        ph, pr, light = TB._route3()
        self.compare(*pair(light=light, pde={"route": "3", "photons": ph, "primaries": pr, "centre_mm": TB.P.CENTRE,
                                             "table": TB.P.pde_table(), "parameter": "pde",
                                             "pointer": "/pde/table/value/3"}), [{}, {"pde": 0.9}])

    def test_the_binary_runs_with_no_times_on_the_canonical_job(self):
        py, cpp = pair(timing=True)
        seen = []
        real = E.run_g4sim_digi

        def spy(binary, doc, rows, channels, *table):
            seen.append(doc)
            return real(binary, doc, rows, channels, *table)
        with mock.patch.object(E, "run_g4sim_digi", spy), mock.patch.object(E.subprocess, "run",
                                                                         wraps=E.subprocess.run) as run:
            cpp.evaluate({})
        self.assertEqual(run.call_args[0][0][1], "--no-times")
        self.assertNotIn("run_seed", seen[0])
        self.assertNotIn("event_time_ns", seen[0])
        self.assertIn("keys", seen[0])
        self.assertIsInstance(seen[0]["stage"]["light_yield_per_MeV"], float)

    def test_route1_and_quantile_and_negative_threshold_are_ineligible(self):
        _, cpp = pair(pde={"parameter": "pde", "route": "1", "component": 1, "nominal": 1.0})
        with self.assertRaises(DG.CheckError) as cm:
            cpp.evaluate({"pde": 0.5})
        self.assertEqual(cm.exception.code, "evaluator.digitizer_ineligible")
        plan = TB._plan("g4sim")
        plan["evaluator"]["digitizer"] = "g4sim_digi"
        plan["evaluator"]["documents"]["pipeline"]["stages"][2]["parameters"]["threshold"]["value"] = -0.5
        with self.assertRaises(DG.CheckError) as cm:
            E.G4simEvaluator(plan["evaluator"], plan).evaluate({})
        self.assertEqual(cm.exception.code, "evaluator.digitizer_ineligible")
        for bad in ("2", None, True, [1.0], float("nan")):
            plan["evaluator"]["documents"]["pipeline"]["stages"][2]["parameters"]["threshold"]["value"] = bad
            with self.assertRaises(Exception) as cm:          # never an uncaught TypeError from the eligibility test
                E.G4simEvaluator(plan["evaluator"], plan).evaluate({})
            self.assertEqual(getattr(cm.exception, "code", None), "evaluator.digitizer_ineligible", bad)

    def test_error_rule(self):
        py, cpp = pair()
        with mock.patch.object(E, "run_g4sim_digi", return_value=None):       # C++ fails, Python gives a value
            with self.assertRaises(DG.CheckError) as cm:
                cpp.evaluate({"gain": 1.1})
        self.assertEqual(cm.exception.code, "evaluator.digitizer_divergence")
        boom = digitize.DigiError("bin-twice", "python's own error")
        with mock.patch.object(E, "run_g4sim_digi", return_value=None), \
                mock.patch.object(E.digitize, "digitize", side_effect=boom):
            with self.assertRaises(digitize.DigiError) as cm:
                cpp.evaluate({"gain": 1.2})
        self.assertIs(cm.exception, boom)

    def test_missing_binary_and_unknown_digitizer(self):
        _, cpp = pair()
        with mock.patch.dict(os.environ, {E.DIGI_BIN_ENV: "/nonexistent/g4sim_digi"}):
            with self.assertRaises(DG.CheckError) as cm:
                cpp.evaluate({"gain": 1.4})
        self.assertEqual(cm.exception.code, "evaluator.digitizer_binary")
        plan = TB._plan("g4sim")
        for bad in ("g4sim-digi", None, 3):
            plan["evaluator"]["digitizer"] = bad
            with self.assertRaises(DG.CheckError) as cm:
                E.G4simEvaluator(plan["evaluator"], plan)
            self.assertEqual(cm.exception.code, "evaluator.digitizer_unknown")
        plan["evaluator"]["digitizer"] = "g4sim_digi"
        with mock.patch.object(E, "G5_CONFIRMED_SOURCE_SHA256", ""), \
                mock.patch.object(E, "host_platform", return_value=("Linux", "x86_64")), self.assertRaises(DG.CheckError) as cm:
            E.build(plan["evaluator"], plan)
        self.assertEqual(cm.exception.code, "evaluator.digitizer_unconfirmed")

    def test_identical_quantile_hybrid(self):
        self.compare(*pair(coupling="quantile"), THETAS)
        self.compare(*pair(coupling="quantile", pde={"parameter": "pde", "route": "2_1", "component": 1, "nominal": 1.0}),
                     [{}, {"pde": 0.4}, {"pde": 0.7, "gain": 1.2}])
        ph, pr, light = TB._route3()
        self.compare(*pair(coupling="quantile", light=light,
                           pde={"route": "3", "photons": ph, "primaries": pr, "centre_mm": TB.P.CENTRE,
                                "table": TB.P.pde_table(), "parameter": "pde", "pointer": "/pde/table/value/3"}),
                     [{}, {"pde": 0.9}])

    def test_quantile_runs_the_hybrid_and_refuses_timing_as_python_does(self):
        _, cpp = pair(coupling="quantile")
        with mock.patch.object(E.subprocess, "run", wraps=E.subprocess.run) as run:
            cpp.evaluate({"gain": 1.1})
        self.assertEqual({c.args[0][1] for c in run.call_args_list}, {"--quantile-draws", "--quantile-channels"})
        py, cpp = pair(coupling="quantile", timing=True)
        for evaluator in (py, cpp):
            with self.assertRaises(DG.CheckError) as cm:
                evaluator.evaluate({})
            self.assertEqual(cm.exception.code, "evaluator.coupling_timing")

    def test_quantile_error_rule(self):
        _, cpp = pair(coupling="quantile")
        with mock.patch.object(E, "run_quantile_hybrid", return_value=None):
            with self.assertRaises(DG.CheckError) as cm:
                cpp.evaluate({"gain": 1.1})
        self.assertEqual(cm.exception.code, "evaluator.digitizer_divergence")
        boom = digitize.DigiError("bin-twice", "python's own error")
        with mock.patch.object(E, "run_quantile_hybrid", return_value=None), \
                mock.patch.object(E, "coupled_digitize", side_effect=boom):
            with self.assertRaises(digitize.DigiError) as cm:
                cpp.evaluate({"gain": 1.2})
        self.assertIs(cm.exception, boom)

    @unittest.skipUnless(SLOW, "slow tier (HEP_SLOW_TESTS=1): larger batches")
    def test_identical_larger_batches(self):
        self.compare(*pair(events=600), THETAS)
        self.compare(*pair(events=300, timing=True), THETAS[:3])
        self.compare(*pair(events=600, coupling="quantile"), THETAS)


if __name__ == "__main__":
    unittest.main()
