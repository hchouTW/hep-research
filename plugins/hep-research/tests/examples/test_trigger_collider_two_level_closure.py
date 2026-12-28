"""Gates C5 (nominal, weak and strong fault, specificity), E2 and E3 of examples/trigger-collider-two-level, on SYNTHETIC events.

The registered runs are in the slow tier (HEP_SLOW_TESTS=1); seeds, strengths and limits: docs/dev/trigger-selection/registrations.md. The fast tests run
the same judges on other seeds, and show that each planted mistake is caught."""
import copy
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN = Path(__file__).resolve().parents[2]
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
GATE_SEEDS = {"nominal": 62001, "weak": 62002, "strong": 62003, "design": 62004}      # registered, for the slow tier only
FAST_SEEDS = {"nominal": 640011, "weak": 640012, "strong": 640013}
SIGMA_SEED = 640032                                 # of the test on pulls with a sigma from the data
COUPLINGS = {"nominal": 0.0, "weak": 0.006153, "strong": 0.067816}                    # registered, rounded
REPLICAS, MOST_FALSE_FLAGS, FEWEST_FLAGS = 200, 6, 198
E2_SIGMA = 2.6
BUDGETS = {"l1 rate_hz": (66.0e3, 0.25), "hlt rate_hz": (2.5e3, 0.10), "hlt bandwidth_Bps": (2.3e9, 0.10)}      # limit, headroom
MINIMUM_RELATIVE_FIGURE = 0.90
MUST_HOLD = {"background_rate_up": True, "met_scale_up": True, "lepton_scale_up": True, "met_noise_up": False}

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:
    HAVE_DEPS = False
if HAVE_DEPS:
    from tests.examples.test_trigger_collider_two_level import load
    from tests.examples.trigger_closure import closure_gate


def closure_run(run, kind, seed, replicas=REPLICAS):
    """The gate on independent replicas, and how many of them the bias check flags. Pulls use the sigma of the model."""
    model = run.closure_model()
    coupling = run.injection_strengths(model)[kind]["coupling"] if kind != "nominal" else 0.0
    found = run.estimate(run.closure_counts(np.random.default_rng(seed), model, replicas, coupling))
    gate = closure_gate(found["value"], model["truth"], model["sigma"], found["low"], found["high"])
    return {"kind": kind, "coupling": coupling, "gate": gate, "flagged": int(run.bias_check(model, found)["flagged"].sum())}


def closure_failures(result):
    """What the registration asks of a run and the run does not give."""
    kind, flagged, passed = result["kind"], result["flagged"], result["gate"]["passed"]
    asked = {"nominal": {"C5 passes": passed, "few false flags": flagged <= MOST_FALSE_FLAGS}, "weak": {"C5 fails": not passed},
             "strong": {"C5 fails": not passed, "the bias check flags": flagged >= FEWEST_FLAGS * result["gate"]["replicas"] / REPLICAS}}[kind]
    return [name for name, holds in asked.items() if not holds]


def held(budgets):
    """True when every registered budget is there in every pileup column and holds, computed here from the use and the limit."""
    def holds(column):
        return set(column) == set(BUDGETS) and all((b["limit"], b["headroom"]) == BUDGETS[q] and b["used"] <= b["limit"] * (1.0 - b["headroom"])
                                                   for q, b in column.items())
    return len(budgets) == 3 and all(holds(column) for column in budgets.values())


def design_failures(results):
    """E2, E3, M2 and M3 on the content of results.json."""
    gain, variations, optimism, added = (results[k] for k in ("comparison", "variations", "optimism", "incremental"))
    asked = {
        "E2, joint not worse than sequential by more than 2.6 paired sigma": gain["gain"] >= -E2_SIGMA * gain["paired_uncertainty"] - 1e-9,
        "E2, gain on the evaluation sample": gain["sample_role"] == "evaluation",
        "E3, nominal budgets": held(results["budgets"]),
        "E3, a path is added and the menu with it holds the budgets": added["added"] is True and held(added["budgets"]),
        "M2, optimism with an uncertainty": optimism["uncertainty"] > 0.0, "M2, flatness": results["flatness"] >= 0.0,
        "M3, every variation reported": {v["id"]: v["must_hold"] for v in variations} == MUST_HOLD,
        "E3 and M3, variations that must hold": all(held(v["budgets"]) for v in variations if v["must_hold"]),
        "M3, target of the variations that must hold": all(v["relative_figure"] >= MINIMUM_RELATIVE_FIGURE for v in variations if v["must_hold"]),
        "every check of the example": bool(results["checks"]) and all(value is True for value in results["checks"].values())}
    return [name for name, holds in asked.items() if not holds]


def report(name, result):
    print(f"\n{name}: {json.dumps(result)}", file=sys.stderr)


@unittest.skipUnless(HAVE_DEPS, "NumPy and SciPy are required")
@unittest.skipUnless(SLOW, "slow: set HEP_SLOW_TESTS=1 (gates C5, E2, E3 of the collider example)")
class RegisteredGates(unittest.TestCase):
    def closure(self, kind):
        result = closure_run(load(), kind, GATE_SEEDS[kind])
        report(f"C5 {kind}, seed {GATE_SEEDS[kind]}", result)
        self.assertAlmostEqual(result["coupling"], COUPLINGS[kind], delta=5e-7)
        self.assertEqual(closure_failures(result), [], result)

    def test_nominal_closure_and_specificity(self):
        self.closure("nominal")

    def test_weak_fault_fails_the_closure(self):
        self.closure("weak")

    def test_strong_fault_is_flagged_and_fails_the_closure(self):
        self.closure("strong")

    def test_joint_against_sequential_and_budgets(self):
        example = load()
        with example.repro.on():
            results, _ = example.results(GATE_SEEDS["design"])
        report(f"E2 and E3, seed {GATE_SEEDS['design']}", {k: results[k] for k in ("joint_design", "sequential_design", "comparison", "optimism", "flatness",
                                                                                 "budgets", "variations", "incremental", "checks")})
        self.assertEqual(design_failures(results), [])


@unittest.skipUnless(HAVE_DEPS, "NumPy and SciPy are required")
class FastForm(unittest.TestCase):
    """The judges on other seeds, and on the committed output."""
    @classmethod
    def setUpClass(cls):
        cls.example = load()
        cls.committed = json.loads((PLUGIN / "examples/trigger-collider-two-level/output/results.json").read_text(encoding="utf-8"))

    def test_nominal(self):
        self.assertEqual(closure_failures(closure_run(self.example, "nominal", FAST_SEEDS["nominal"], 60)), [])

    def test_weak_fault(self):
        self.assertEqual(closure_failures(closure_run(self.example, "weak", FAST_SEEDS["weak"])), [])

    def test_strong_fault(self):
        self.assertEqual(closure_failures(closure_run(self.example, "strong", FAST_SEEDS["strong"], 60)), [])

    def test_committed_design_meets_e2_and_e3(self):
        self.assertEqual(design_failures(self.committed), [])

    def test_the_design_judge_sees_each_defect(self):
        def edited(edit):
            results = copy.deepcopy(self.committed)
            edit(results)
            return design_failures(results)
        self.assertEqual(len(edited(lambda r: r["comparison"].update(gain=-0.2))), 1)
        self.assertEqual(len(edited(lambda r: r["budgets"]["high"]["hlt bandwidth_Bps"].update(used=2.08e9))), 1)
        self.assertEqual(len(edited(lambda r: r["variations"][0]["budgets"]["high"]["l1 rate_hz"].update(used=5.0e4))), 1)
        self.assertEqual(len(edited(lambda r: r["variations"].pop())), 1)
        self.assertEqual(len(edited(lambda r: r["budgets"].pop("low"))), 1)
        self.assertEqual(len(edited(lambda r: r.update(incremental={"path": "lepton_met", "added": False, "reason": "no result"}))), 1)
        self.assertEqual(len(edited(lambda r: r["incremental"]["budgets"]["high"]["hlt bandwidth_Bps"].update(used=2.08e9))), 1)
        self.assertEqual(len(edited(lambda r: r["variations"][0].update(relative_figure=0.5, target_met=False))), 1)
        self.assertEqual(len(edited(lambda r: r["checks"].update(reference_sizing_met=False))), 1)


@unittest.skipUnless(HAVE_DEPS, "NumPy and SciPy are required")
class PlantedMistakes(unittest.TestCase):
    """Each mistake makes a judge or the contract object. None of them uses a gate seed."""
    COMMITTED_PROJECT = PLUGIN / "examples/trigger-collider-two-level/output"

    @classmethod
    def setUpClass(cls):
        cls.example = load()

    def test_independent_decisions_are_noticed(self):
        """Reference and path decided independently: the fault has no effect, so the negative closure passes and must be reported."""
        with mock.patch.object(self.example, "coupling_for", return_value=0.0):
            result = closure_run(self.example, "strong", FAST_SEEDS["strong"], 60)
        self.assertEqual(closure_failures(result), ["C5 fails", "the bias check flags"])

    def test_a_fault_in_both_methods_is_not_flagged(self):
        """The bias check only compares. With the same shift in tag-and-probe it is silent, and the negative closure notices."""
        example, make_estimate = self.example, self.example.estimate

        def both_shifted(counts):
            found = make_estimate(counts)
            values = found["value"].copy()
            values[:, :10] *= 1.0 + example.injection_strengths(example.closure_model())["strong"]["relative_shift"]
            return {**found, "value": values}
        with mock.patch.object(example, "estimate", both_shifted):
            result = closure_run(example, "strong", FAST_SEEDS["strong"], 60)
        self.assertEqual(closure_failures(result), ["the bias check flags"])

    def test_sigma_of_the_pull_is_that_of_the_model(self):
        """The judge receives one sigma for each bin, equal to the sizing formula, and not a sigma estimated from a replica."""
        with mock.patch(f"{__name__}.closure_gate", side_effect=closure_gate) as judge:
            closure_run(self.example, "nominal", FAST_SEEDS["nominal"], 5)
        np.testing.assert_array_equal(judge.call_args.args[2], self.example.closure_model()["sigma"])

    def test_sigma_from_the_data_fails_the_closure(self):
        """Such pulls have a bias of about 0.006, because sigma falls when the efficiency fluctuates up. The registered 200 replicas are too few to show it, so
        counts for 20,000 replicas are drawn from their law. The pulls with the sigma of the model pass on the same counts."""
        run, model, generator = self.example, self.example.closure_model(), np.random.default_rng(SIGMA_SEED)
        _, background_pass = run.bin_average(run.CLOSURE_THRESHOLD, run.BACKGROUND_SCALE, run.BACKGROUND_IDENTIFIED)
        signal, reference = model["probes"].reshape(2, -1)

        def counts(expected, efficiency):
            passed, failed = (generator.poisson(expected * e, (20_000, len(expected))) for e in (efficiency, 1.0 - efficiency))
            return np.array([passed, passed + failed], dtype=float)
        truth, background = model["truth"][:10], model["background"]
        found = run.estimate({"tag_and_probe": {"window": counts(signal, truth) + counts(background, background_pass),
                                                "sideband": counts(run.SIDEBAND_RATIO * background, background_pass)},
                              "orthogonal_reference": {"window": counts(reference, truth)}})
        of_the_model, of_the_data = (closure_gate(found["value"], model["truth"], sigma, found["low"], found["high"])
                                     for sigma in (model["sigma"], np.sqrt(found["variance"])))
        self.assertTrue(of_the_model["passed"], of_the_model)
        self.assertFalse(of_the_data["clauses"]["bias"], of_the_data)

    def test_sideband_that_is_not_subtracted_fails_the_closure(self):
        make_counts = self.example.closure_counts

        def without_sideband(*arguments):
            counts = make_counts(*arguments)
            counts["tag_and_probe"]["sideband"] = 0 * counts["tag_and_probe"]["sideband"]
            return counts
        with mock.patch.object(self.example, "closure_counts", without_sideband):
            result = closure_run(self.example, "nominal", FAST_SEEDS["nominal"], 60)
        self.assertIn("C5 passes", closure_failures(result))

    def findings(self, edit, extra=None):
        """Findings of the project check after an edit of the committed design; extra(root, hash of the design) adds files."""
        from contracts import trigger_design
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for path in self.COMMITTED_PROJECT.rglob("*.json"):
                (root / path.relative_to(self.COMMITTED_PROJECT)).parent.mkdir(parents=True, exist_ok=True)
                (root / path.relative_to(self.COMMITTED_PROJECT)).write_bytes(path.read_bytes())
            design = root / "artifacts" / "trigger_design.json"
            document = json.loads(design.read_text(encoding="utf-8"))
            edit(document["extension"])
            design.write_text(json.dumps(document), encoding="utf-8")
            if extra:
                extra(root, hashlib.sha256(design.read_bytes()).hexdigest())
            result = trigger_design.check_project(root, root / "artifacts")
        return {f["code"].removeprefix("trigger_design.") for f in result["findings"] + [f for d in result["designs"] for f in d["findings"]]
                if f["severity"] != "warning"}

    def test_same_sample_for_search_and_evaluation_is_refused(self):
        def reuse(extension):
            extension["optimization"]["evaluation_samples"] = extension["optimization"]["optimization_samples"]
        self.assertEqual(self.findings(lambda extension: None), set())
        self.assertIn("td6_samples_not_disjoint", self.findings(reuse))

    def test_missing_bias_check_is_refused(self):
        def no_check(extension):
            del extension["efficiency_plan"][1]["bias_check"]
        self.assertTrue(any(code.startswith("td1_") for code in self.findings(no_check)))

    def test_blinded_observable_read_during_the_design_is_refused(self):
        """The evaluation sample as recorded data, a specification that blinds met above 150 GeV, and a design that read met there."""
        sys.path.insert(0, str(PLUGIN / "tests" / "contracts"))
        self.addCleanup(sys.path.remove, str(PLUGIN / "tests" / "contracts"))
        from make_fixtures import measurement_v26

        def specification(root, digest):
            def bind(document, extension):
                document["required_capabilities"] = ["measurement:trigger-design-v1"]
                document["inputs"] = [{"ref": "artifacts/trigger_design.json", "artifact_type": "trigger-design", "sha256": digest,
                                       "status": ["synthetic", "unvalidated"]}]
                extension["trigger_design_ref"] = "artifacts/trigger_design.json"
                extension["corrections"][0]["trigger_plan_ref"] = "met_reference"
                extension["blinding"]["mask"]["intervals"] = [{"variable": "offline_met", "low": 150.0, "high": 1500.0}]
            (root / "artifacts" / "measurement_spec.json").write_text(json.dumps(measurement_v26(bind)), encoding="utf-8")

        def reads_up_to(highest):
            def edit(extension):
                for sample in extension["samples"]:
                    if "evaluation" in sample["roles"]:
                        sample.update(origin="data", regions_read=[], observables_read=[{"variable": "offline_met", "low": 0.0, "high": highest}])
            return self.findings(edit, specification)
        self.assertEqual(reads_up_to(150.0), set())
        self.assertEqual(reads_up_to(1500.0), {"td13_blinded_data_read"})


if __name__ == "__main__":
    unittest.main()
