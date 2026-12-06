"""Task g4sim-digi WP5 item 1: the plan field evaluator.digitizer and its three findings in
core/simcal/design_g4sim.py digi_job_findings (design.digi_unknown_digitizer, design.digi_implementation_mismatch,
design.digi_ineligible), only when the field is present; design.digi_ineligible computed by digitize.canonical_job,
over the contract's ranges mapped through the binding and `_like` (v * theta for a scale binding); the pure projection
and recommendation of digi-assess; and simcal_design.py digi-jobs surfacing the findings. Synthetic."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import simcal_g4sim_eval_fixtures as G  # noqa: E402

from core.simcal import design_g4sim as DG  # noqa: E402
from core.simulation import digitize  # noqa: E402

THRESHOLD = "/stages/2/parameters/threshold/value"
GAIN = "/stages/1/parameters/gain/value"
SCRIPT = ROOT / "skills" / "hep-statistics" / "scripts" / "simcal_design.py"


def codes(findings) -> list:
    return sorted({f["code"] for f in findings})


def contract(*pars):
    """A contract declaring ranges (no bindings: the plan's own bindings are used)."""
    return {"parameters": [{"name": n, "role": role, "physical_bounds": list(r), "sampling_bounds": list(r)}
                           for n, role, r in pars]}


class Findings(unittest.TestCase):
    def setUp(self):
        self.d = G.documents()
        self.job = DG.job_from_documents(self.d["pipeline"], self.d["maps"]["light"], "zdc", [0, 1], 12345)
        self.keyed = digitize.job_with_keys(self.job)

    def plan(self, *entries, digitizer=..., bindings=None, pde=None):
        p = {"evaluations": [{"run_id": "fit", "use": "fit", "set": "fit", "logical_run_seed": 12345, "first_event": 0,
                              "events": 20, "run_seed": 12345, "replica": 0}],
             "digi_jobs": [{"evaluation": "fit", "readout": "zdc", "map": "light", **e} for e in entries],
             "node_binding": {"parameters": bindings if bindings is not None else copy.deepcopy(G.BINDINGS)},
             "evaluator": {"kind": "g4sim"}}
        if digitizer is not ...:
            p["evaluator"]["digitizer"] = digitizer
        if pde is not None:
            p["evaluator"]["pde"] = pde
        return p

    def find(self, plan, docs=None, contract_=None):
        return codes(DG.digi_job_findings(plan, docs or self.d, contract_))

    def test_no_field_no_new_finding(self):
        self.assertEqual(self.find(self.plan({"job": self.job}, {"job": self.keyed, "implementation": "g4sim_digi"})),
                         [])
        bad = copy.deepcopy(self.keyed)
        bad["electronics"]["threshold"] = -0.5           # ineligible, but no evaluator.digitizer: not looked at
        self.assertNotIn("design.digi_ineligible", self.find(self.plan({"job": bad, "implementation": "g4sim_digi"})))

    def test_unknown_digitizer(self):
        for bad in ("g4sim-digi", None, 3, True, ["python"]):
            self.assertIn("design.digi_unknown_digitizer", self.find(self.plan({"job": self.job}, digitizer=bad)), bad)
        for good in ("python", "g4sim_digi"):
            self.assertNotIn("design.digi_unknown_digitizer",
                             self.find(self.plan({"job": self.keyed, "implementation": good}, digitizer=good)))

    def test_implementation_mismatch(self):
        positive = self.plan({"job": self.keyed, "implementation": "g4sim_digi"}, digitizer="g4sim_digi")
        self.assertEqual(self.find(positive), [])
        self.assertEqual(self.find(self.plan({"job": self.job}, digitizer="python")), [])
        mixed = self.plan({"job": self.keyed, "implementation": "g4sim_digi"}, {"job": self.job,
                                                                                "implementation": "python"},
                          digitizer="g4sim_digi")
        self.assertEqual(self.find(mixed), ["design.digi_implementation_mismatch"])
        absent = self.plan({"job": self.keyed}, digitizer="g4sim_digi")      # absent reads python
        self.assertEqual(self.find(absent), ["design.digi_implementation_mismatch"])
        other = self.plan({"job": self.keyed, "implementation": "g4sim_digi"}, digitizer="python")
        self.assertEqual(self.find(other), ["design.digi_implementation_mismatch"])

    def ineligible(self, job, **kw):
        found = DG.digi_job_findings(self.plan({"job": job, "implementation": "g4sim_digi"}, digitizer="g4sim_digi",
                                               **{k: v for k, v in kw.items() if k in ("bindings", "pde")}),
                                     self.d, kw.get("contract_"))
        return [f for f in found if f["code"] == "design.digi_ineligible"]

    def test_ineligible_static(self):
        self.assertEqual(self.ineligible(self.keyed), [])
        for section, field, value in (("electronics", "threshold", -0.5), ("electronics", "threshold", float("nan")),
                                      ("electronics", "threshold", "1"), ("electronics", "threshold", None),
                                      ("electronics", "bits", True), ("sensor", "gain", True),
                                      ("stage", "resolution_scale", 2 ** 26 + 1),
                                      ("stage", "light_yield_per_MeV", 2 ** 53 + 1), ("sensor", "gain", 2 ** 53 + 1)):
            job = copy.deepcopy(self.keyed)
            job[section][field] = value
            self.assertTrue(self.ineligible(job), (section, field, value))
        job = copy.deepcopy(self.keyed)
        job["stage"]["resolution_scale"] = 2 ** 26           # the int bound itself is eligible
        self.assertEqual(self.ineligible(job), [])
        self.assertTrue(self.ineligible(self.keyed, pde={"route": "1", "parameter": "pde"}))
        self.assertEqual(self.ineligible(self.keyed, pde={"route": "3", "parameter": "pde"}), [])

    def test_ineligible_over_the_contract_ranges(self):
        bindings = {**copy.deepcopy(G.BINDINGS), "thr": {"document": "pipeline", "pointer": THRESHOLD}}
        d = copy.deepcopy(self.d)
        self.d = d
        for nominal, span, flagged in ((1.0, (-0.9, 5.0), True), (1.0, (0.0, 5.0), False),
                                       (1, (-0.9, 5.0), False),    # int(-0.9) is 0 (WP1a item 7)
                                       (1, (-1.5, 5.0), True), (1, (0.0, 2.0 ** 54), True)):
            d["pipeline"]["stages"][2]["parameters"]["threshold"]["value"] = nominal
            job = digitize.job_with_keys(DG.job_from_documents(d["pipeline"], d["maps"]["light"], "zdc", [0, 1],
                                                               12345))
            got = self.ineligible(job, bindings=bindings, contract_=contract(("thr", "theta", span)))
            self.assertEqual(bool(got), flagged, (nominal, span, got))
            self.assertEqual(self.ineligible(job, bindings=bindings), [], "without a contract: run time only")
        d["pipeline"]["stages"][1]["parameters"]["gain"]["value"] = 3       # an int gain bound as psi
        job = digitize.job_with_keys(DG.job_from_documents(d["pipeline"], d["maps"]["light"], "zdc", [0, 1], 12345))
        bindings = {**copy.deepcopy(G.BINDINGS), "gain": {"document": "pipeline", "pointer": GAIN}}
        self.assertEqual(self.ineligible(job, bindings=bindings, contract_=contract(("gain", "psi", (1, 1e8)))), [])
        self.assertTrue(self.ineligible(job, bindings=bindings, contract_=contract(("gain", "psi", (1, 1e16)))))

    def test_a_conditions_threshold_over_its_contract_range(self):
        snap = {"schema": "condition-snapshot/1", "readout": "zdc", "fields": ["volume", "channel"],
                "defaults": {"gain_factor": 1.0},
                "iovs": [{"start_ns": 0, "end_ns": 10 ** 12, "rows": [{"cell": {"volume": 1, "channel": 0},
                                                                         "threshold": 1}]}]}
        rule = {"kind": "linear", "t0_ns": 0, "ns_per_event": 1000}
        job = DG.job_from_documents(self.d["pipeline"], self.d["maps"]["light"], "zdc", [0, 1], 12345,
                                    conditions=snap, event_time=rule, interval=(0, 20))
        self.d = {**self.d, "conditions": snap}
        bindings = {**copy.deepcopy(G.BINDINGS),
                    "thr": {"document": "conditions", "pointer": "/iovs/0/rows/0/threshold"}}

        def found(span):
            plan = self.plan({"job": digitize.job_with_keys(job), "implementation": "g4sim_digi"},
                             digitizer="g4sim_digi", bindings=bindings)
            plan["event_time"] = rule
            out = DG.digi_job_findings(plan, self.d, contract(("thr", "theta", span)) if span else None)
            return [f for f in out if f["code"] == "design.digi_ineligible"]
        self.assertEqual(found(None), [])
        self.assertEqual(found((-0.9, 3.0)), [])                       # an int threshold: int(-0.9) is 0
        got = found((-1.5, 3.0))
        self.assertTrue(got and "conditions.iovs[0].rows[0].threshold" in got[0]["message"], got)
        snap["iovs"][0]["rows"][0]["threshold"] = -1.0                  # in the snapshot itself: static
        self.assertTrue(found(None))

    def test_a_scale_binding_is_checked_as_v_theta(self):
        docs = {"pipeline": {"stages": [{"parameters": {"t": {"value": [2, 3]}}}]}}

        def build(d):                     # a job whose threshold is the bound array's first element
            job = copy.deepcopy(self.keyed)
            job["electronics"]["threshold"] = d["pipeline"]["stages"][0]["parameters"]["t"]["value"][0]
            return job
        plan = {"node_binding": {"parameters": {"s": {"document": "pipeline", "form": "scale",
                                                      "pointer": "/stages/0/parameters/t/value"}}}}
        bounds, reasons = DG.theta_bounds(plan, docs, contract(("s", "theta", (0.5, 2 ** 52))), build)
        self.assertEqual((bounds, reasons), ({"electronics.threshold": (1, 2 ** 53)}, []))   # _like(2, 2 * theta)
        self.assertEqual(DG.digi_eligibility(build(docs), bounds=bounds), [])
        bounds, _ = DG.theta_bounds(plan, docs, contract(("s", "theta", (-0.75, 2 ** 53))), build)
        self.assertEqual(bounds["electronics.threshold"], (-1, 2 ** 54))
        reasons = DG.digi_eligibility(build(docs), bounds=bounds)
        self.assertTrue(any("below 0" in r for r in reasons) and any("beyond" in r for r in reasons), reasons)

    def test_an_integer_field_bound_as_theta(self):
        plan = {"node_binding": {"parameters": {"b": {"document": "pipeline",
                                                      "pointer": "/stages/2/parameters/bits/value"}}}}

        def build(d):
            return DG.job_from_documents(d["pipeline"], self.d["maps"]["light"], "zdc", [0, 1], 12345)
        ok, _ = DG.theta_bounds(plan, {"pipeline": self.d["pipeline"]}, contract(("b", "theta", (4, 16))), build)
        self.assertEqual(DG.digi_eligibility(self.keyed, bounds=ok), [])
        bad, _ = DG.theta_bounds(plan, {"pipeline": self.d["pipeline"]}, contract(("b", "theta", (4, 70))), build)
        self.assertTrue(DG.digi_eligibility(self.keyed, bounds=bad))

    def test_digi_jobs_script_surfaces_them(self):
        with tempfile.TemporaryDirectory() as folder:
            plan = self.plan({"job": self.keyed}, digitizer="g4sim_digi")
            (Path(folder) / "plan.json").write_text(json.dumps(plan))
            (Path(folder) / "docs.json").write_text(json.dumps(self.d))
            done = subprocess.run([sys.executable, str(SCRIPT), "digi-jobs", "--plan", str(Path(folder) / "plan.json"),
                                   "--documents", str(Path(folder) / "docs.json")], capture_output=True, text=True,
                                  timeout=300, check=False)
        out = json.loads(done.stdout)
        self.assertEqual((done.returncode, out["status"]), (1, "failed"))
        self.assertEqual(codes(out["findings"]), ["design.digi_implementation_mismatch"])


class Decision(unittest.TestCase):
    ALL = {"eligible": [], "binary": True, "self_check": {"passed": True}, "g5": True}

    def test_projection(self):
        p = DG.digi_projection({"python": 18.0, "g4sim_digi": 0.5}, 100000, 47)
        self.assertAlmostEqual(p["python_core_minutes"], 18.0 * 100000 * 47 / 60000)
        self.assertAlmostEqual(p["saving_core_minutes"], 17.5 * 100000 * 47 / 60000)
        self.assertIsNone(DG.digi_projection({"python": 1.0, "g4sim_digi": None}, 10, 1)["saving_core_minutes"])

    def test_recommendation_and_the_first_failed_condition(self):
        big = {"python_core_minutes": 50.0}
        self.assertEqual(DG.digi_recommendation(self.ALL, big, 10.0)["recommendation"], "g4sim_digi")
        for change, first in (({"eligible": ["route 1"]}, "eligible"), ({"binary": False}, "binary"),
                              ({"self_check": {"passed": False, "reason": "stale"}}, "self_check"),
                              ({"self_check": None}, "self_check"), ({"g5": False}, "g5")):
            r = DG.digi_recommendation({**self.ALL, **change}, big, 10.0)
            self.assertEqual((r["recommendation"], r["first_failed"]), ("python", first), change)
        r = DG.digi_recommendation(self.ALL, {"python_core_minutes": 5.0}, 10.0)
        self.assertEqual((r["recommendation"], r["first_failed"]), ("python", "projection"))
        r = DG.digi_recommendation({**self.ALL, "binary": False}, big, 10.0)
        self.assertIn("at most the projected Python", r["reasons"][0]["reason"])


if __name__ == "__main__":
    unittest.main()
