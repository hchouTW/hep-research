"""Closure gates C5 and E3 of examples/trigger-streaming-reduction and the planted mistakes that they must notice. Values, seeds and limits are
registered (docs/dev/trigger-selection/registrations.md). The gates with 200 replicas run with HEP_SLOW_TESTS=1 and print their numbers; a small form with
other seeds always runs. SYNTHETIC."""
from __future__ import annotations

import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "contracts"), str(Path(__file__).resolve().parent)]
import test_trigger_streaming_reduction as example  # noqa: E402
from make_fixtures import measurement_v26  # noqa: E402
from trigger_closure import clopper_pearson, closure_gate  # noqa: E402

run = example.run
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"
THRESHOLD, PRESCALE = 1.65, 396
NOMINAL_SEED, WEAK_SEED, STRONG_SEED = 20261501, 20261502, 20261503
MOST_FLAGGED_NOMINAL, FEWEST_FLAGGED_STRONG = 6, 198        # of 200 replicas


def closure_results(seed: int, replicas: int, loss: float = 0.0, sigma_from_data: bool = False) -> dict:
    """C5 of both estimators, and the number of replicas that the bias check flags."""
    rows = example.reference_replicas(seed, replicas, THRESHOLD, PRESCALE, loss)
    truth, _ = run.true_efficiency(THRESHOLD)
    results = {"flagged": sum(check["flagged"] for check in rows["checks"])}
    for method in ("unreduced", "injected"):
        passed, total = rows[method]
        centre = passed / total if sigma_from_data else truth
        results[method] = closure_gate(passed / total, truth, np.sqrt(centre * (1.0 - centre) / total), *clopper_pearson(passed, total))
    return results


@unittest.skipUnless(SLOW, "slow gate; run with HEP_SLOW_TESTS=1")
class RegisteredGates(unittest.TestCase):
    def results(self, name: str, seed: int, loss: float) -> dict:
        results = closure_results(seed, example.REPLICAS, loss)
        print(f"\nC5 {name}, seed {seed}: {json.dumps(results)}", file=sys.stderr)
        return results

    def test_nominal(self):
        results = self.results("nominal", NOMINAL_SEED, 0.0)
        self.assertTrue(results["unreduced"]["passed"], results["unreduced"])
        self.assertTrue(results["injected"]["passed"], results["injected"])
        self.assertLessEqual(results["flagged"], MOST_FLAGGED_NOMINAL)

    def test_weak_loss_fails_closure(self):
        self.assertFalse(self.results("weak", WEAK_SEED, example.WEAK_LOSS)["unreduced"]["passed"])

    def test_strong_loss_fails_closure_and_is_flagged(self):
        results = self.results("strong", STRONG_SEED, example.STRONG_LOSS)
        self.assertFalse(results["unreduced"]["passed"])
        self.assertGreaterEqual(results["flagged"], FEWEST_FLAGGED_STRONG)


class SmallGates(unittest.TestCase):
    """60 replicas; the loss of 0.02 is seen here as the weak one is by 200."""

    def test_nominal_passes(self):
        results = closure_results(7_370_001, 60)
        self.assertTrue(results["unreduced"]["passed"] and results["injected"]["passed"], results)
        self.assertLessEqual(results["flagged"], 4)

    def test_small_and_strong_losses_fail(self):
        for seed, loss in ((7_370_002, 0.02), (7_370_003, example.STRONG_LOSS)):
            results = closure_results(seed, 60, loss)
            self.assertFalse(results["unreduced"]["passed"], loss)
            self.assertTrue(results["injected"]["passed"], loss)
        self.assertGreaterEqual(results["flagged"], 59)


class Budgets(unittest.TestCase):
    """E3 on the committed numbers, with the limits written out here and no verdict of the example read."""

    def test_every_budget_holds_with_its_headroom_in_every_column(self):
        design = json.loads((example.COMMITTED_OUTPUT / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
        self.assertEqual((design["paths"][0]["logic"]["value"], design["prescale_columns"][0]["prescales"]["unreduced_slices"]), (THRESHOLD, PRESCALE))
        variations = {row["id"]: row for row in design["robustness"]}
        self.assertEqual({name for name, row in variations.items() if row["must_hold"]}, {"online_scale_up", "online_scale_down", "background_up", "noise_up"})
        largest = 0.0
        for columns in (design["rate_estimate"]["columns"], *(row["columns"] for row in variations.values() if row["must_hold"])):
            self.assertEqual([column["column"] for column in columns], ["low", "mid", "high"])
            for column in columns:
                rates = {entry["stage"]: entry for entry in column["stages"]}
                largest = max(largest, rates["reduction"]["bandwidth_Bps"] / (0.8 * 34.0e6), rates["reduction"]["or_rate_hz"] / (0.8 * 5000.0),
                              rates["burst_monitor"]["or_rate_hz"] / (0.8 * 0.2))
        self.assertLessEqual(largest, 1.0)
        self.assertTrue(all(target["value"] >= target["minimum"] for row in variations.values() for target in row["targets"]))

    def test_optimism_and_flatness_are_those_of_the_evaluation_sample(self):
        search = json.loads((example.COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))["search"]
        self.assertAlmostEqual(search["optimism"]["value"], search["optimization_value"] - search["evaluation_value"], delta=1e-9)
        self.assertGreater(search["optimism"]["uncertainty"], 0.0)
        self.assertEqual(search["flatness"]["sample_role"], "evaluation")


class PlantedMistakes(unittest.TestCase):
    """Mutation checks of the task that concern this example. Each one is caught."""

    def test_independent_decisions_make_the_negative_closure_blind(self):
        """Without the tails the online energy does not know the occupancy: the strong loss then does nothing, and the requirement on the strong run fails."""
        with mock.patch.object(run, "TAIL_GEV", 0.0):
            results = closure_results(7_370_004, 60, example.STRONG_LOSS)
        self.assertLess(results["flagged"], 59)
        self.assertTrue(results["unreduced"]["passed"], results["unreduced"])

    def test_sigma_from_the_data_fails_closure(self):
        """The bias of such pulls is about 0.04. 200 replicas would show it in one run of nine only, so counts for 4000 replicas are drawn from their law."""
        truth, _ = run.true_efficiency(THRESHOLD)
        rng = np.random.default_rng(7_370_005)
        total = rng.poisson(example.expected_probes(PRESCALE), (4000, len(truth)))
        passed = rng.binomial(total, truth)
        efficiency, interval = passed / total, clopper_pearson(passed, total)
        self.assertTrue(closure_gate(efficiency, truth, np.sqrt(truth * (1.0 - truth) / total), *interval)["passed"])
        self.assertFalse(closure_gate(efficiency, truth, np.sqrt(efficiency * (1.0 - efficiency) / total), *interval)["passed"])

    def findings_of(self, edit, specification=None) -> tuple:
        """The project check of the example with one change in its design, and a measurement-spec that names the design."""
        summary = json.loads((example.COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        original = run.build_design

        def changed(*arguments):
            document = copy.deepcopy(original(*arguments))
            edit(document["extension"])
            return document
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(run, "build_design", changed):
            root = Path(folder)
            design = run.write_project(root, summary)
            if specification:
                (root / "artifacts" / "measurement_spec.json").write_text(json.dumps(specification(design)), encoding="utf-8")
            status, findings = example.project_report(root)
        return status, {finding["code"].removeprefix("trigger_design.") for finding in findings if finding["severity"] != "warning"}

    def test_same_sample_for_search_and_evaluation(self):
        def edit(extension: dict) -> None:
            extension["optimization"]["evaluation_samples"] = ["optimization-sample"]
        status, codes = self.findings_of(edit)
        self.assertEqual(status, "error")
        self.assertIn("td6_samples_not_disjoint", codes)

    def test_the_search_refuses_the_same_events_in_both_roles(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(run.SEEDS, evaluation=run.SEEDS["optimization"]):
            report = run.search(Path(folder), PRESCALE, slices=2000)
        self.assertFalse(report["ok"])
        self.assertNotIn("chosen", report)

    def test_a_reference_without_a_bias_check(self):
        status, codes = self.findings_of(lambda extension: extension["efficiency_plan"][0].pop("bias_check"))
        self.assertEqual(status, "error", codes)

    def test_reading_a_blinded_observable(self):
        """The samples as data of a real detector, and a measurement that blinds part of the offline energy."""
        def specification(design: dict) -> dict:
            def bind(document: dict, extension: dict) -> None:
                document["required_capabilities"] = ["measurement:trigger-design-v1"]
                document["inputs"] = [{**design, "artifact_type": "trigger-design", "status": ["synthetic", "unvalidated"]}]
                extension["trigger_design_ref"] = design["ref"]
                extension["corrections"][0]["trigger_plan_ref"] = "cluster_unreduced"
                extension["blinding"]["mask"]["intervals"] = [{"variable": "offline_energy", "low": 5.0, "high": 10.0}]
            return measurement_v26(bind)

        def as_data(highest_energy: float):
            def edit(extension: dict) -> None:
                for sample in extension["samples"]:
                    sample.update(origin="data", regions_read=[], observables_read=[{"variable": "offline_energy", "low": 1.5, "high": highest_energy}])
            return edit
        self.assertEqual(self.findings_of(as_data(4.0), specification), ("ok", set()))
        status, codes = self.findings_of(as_data(10.0), specification)
        self.assertEqual((status, codes), ("error", {"td13_blinded_data_read"}))


if __name__ == "__main__":
    unittest.main()
