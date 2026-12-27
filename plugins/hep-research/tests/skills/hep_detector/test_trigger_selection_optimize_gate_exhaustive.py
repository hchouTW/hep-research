"""Gate E1 (docs/dev/trigger-selection/registrations.md), slow tier (HEP_SLOW_TESTS=1): grid, knapsack and user-candidates through the command
line; the knapsack bound (clause 4); samples and labels (clause 5). All events are SYNTHETIC."""
import shutil
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs

GRID_LEVELS = {"continuous": (np.arange(1.0, 4.4376, 0.3125).tolist(), np.arange(1.0, 3.51, 0.5).tolist()),
               "categorical": (np.arange(1.0, 4.51, 0.5).tolist(), np.arange(1.0, 3.51, 0.5).tolist())}


@unittest.skipUnless(inputs.SLOW, "slow gate; run with HEP_SLOW_TESTS=1")
class ExhaustiveGate(unittest.TestCase):
    def test_registered_events_and_values(self):
        """All six hashes of the registration text, and the registered values of every candidate against the reference evaluation."""
        for name in ("continuous", "categorical", "knapsack"):
            with self.subTest(problem=name):
                text, found = inputs.judge_hashes(name)
                self.assertEqual(text, found)
                self.assertEqual(text, inputs.registered()[name]["sha256"])
                for candidate in inputs.registered()[name]["candidates"]:
                    for role in inputs.gate.ROLES:
                        fresh = inputs.gate.evaluate(inputs.problem_of(name), candidate["design"], role)
                        for key, value in candidate[role].items():
                            if value != []:
                                np.testing.assert_allclose(fresh[key], value, rtol=1e-12, err_msg=f"{candidate['label']}, {role}, {key}")

    def test_registered_volumes_with_the_reference_at_zero(self):
        for name in ("continuous", "categorical", "knapsack"):
            for registered, found in zip(inputs.volumes_at_zero()[name], inputs.scanned_volumes_at_zero(name), strict=True):
                with self.subTest(problem=name, registered=registered):
                    self.assertEqual(registered is None, found is None)
                    if found is not None:
                        self.assertAlmostEqual(registered / found, 1.0, delta=1e-11)              # 12 digits are registered

    def test_grid(self):
        tolerance = inputs.gate.VALUE_TOLERANCE
        for name, levels in GRID_LEVELS.items():
            with self.subTest(problem=name), tempfile.TemporaryDirectory() as folder:
                code, report = inputs.run_tool(inputs.gate_input(name, folder, {"method": "grid"}, levels=levels), folder)
                self.assertEqual(code, 0, report.get("error"))
                expected = inputs.registered()[name]["grid"]
                judged = inputs.judge_search(name, report, expected["optimum"], expected["hypervolume"], inputs.volumes_at_zero()[name][1])
                print("grid", name, report["search"]["evaluations"], judged)
                self.assertEqual(report["search"]["distinct_candidates"], expected["designs"])
                self.assertAlmostEqual(judged["design"]["share"], 1.0, delta=tolerance)
                self.assertTrue(judged["design"]["feasible"] and judged["front"]["feasible"])
                self.assertAlmostEqual(judged["front"]["share"], 1.0, delta=1e-6)
                self.assertAlmostEqual(judged["front"]["share_at_zero"], 1.0, delta=1e-6)
                self.assertLessEqual(judged["largest_difference"], tolerance)
                self.assertTrue(inputs.labels_are_right(report, evaluated=False))

    def test_knapsack(self):
        gate, expected = inputs.gate, inputs.registered()["knapsack"]
        with tempfile.TemporaryDirectory() as folder:
            code, report, record = inputs.run_recorded(inputs.gate_input("knapsack", folder, {"method": "knapsack"}, roles=gate.ROLES), folder)
        self.assertIn("chosen", report, report.get("error"))
        judged, bound = inputs.judge_search("knapsack", report), report["search"]["knapsack"]
        of_evaluated = inputs.shares_of_evaluated("knapsack", report, record)
        print("knapsack", judged, bound, "of all evaluated designs", of_evaluated)
        for share in of_evaluated:
            self.assertAlmostEqual(share, 1.0, delta=gate.VALUE_TOLERANCE)
        self.assertTrue(judged["design"]["passes"] and judged["front"]["feasible"])
        self.assertGreaterEqual(judged["front"]["share"], gate.REQUIRED)
        self.assertGreaterEqual(judged["front"]["share_at_zero"], gate.REQUIRED)
        self.assertLessEqual(judged["largest_difference"], gate.VALUE_TOLERANCE)
        value = report["chosen"]["optimization"]["figure_of_merit"]
        checks = gate.judge_bound(value, bound["upper_bound"], bound["gap"], expected["optimum"], expected["one_column_relaxation"])
        self.assertTrue(all(checks.values()), checks)
        self.assertEqual(bound["exact"], bound["upper_bound"] == value)
        evaluated = report["chosen"]["evaluation"]
        self.assertLessEqual(inputs.judge_values("knapsack", [(evaluated, "evaluation")]), gate.VALUE_TOLERANCE)
        self.assertEqual((code, report["feasible"]), (0, True) if evaluated["use"] <= 1.0 else (1, False))
        self.assertTrue(inputs.labels_are_right(report, evaluated=True))

    def test_user_candidates(self):
        for name in ("continuous", "categorical", "knapsack"):
            with self.subTest(problem=name), tempfile.TemporaryDirectory() as folder:
                candidates = [inputs.to_tool(name, c["design"]) for c in inputs.registered()[name]["candidates"]]
                code, report = inputs.run_tool(inputs.gate_input(name, folder, {"method": "user-candidates", "candidates": candidates}, roles=inputs.gate.ROLES), folder)
                self.assertIn("chosen", report, report.get("error"))
                self.assertEqual((code, report["feasible"]), (0, True) if report["chosen"]["evaluation"]["use"] <= 1.0 else (1, False))
                self.assertEqual(report["chosen"]["design"], report["candidates"][0]["optimization"]["design"])
                blocks = [(c[role], role) for c in [*report["candidates"], report["chosen"]] for role in inputs.gate.ROLES]
                difference = inputs.judge_values(name, blocks)
                print("candidates", name, len(candidates), difference)
                self.assertEqual(len(report["candidates"]), len(candidates))
                self.assertLessEqual(difference, inputs.gate.VALUE_TOLERANCE)
                self.assertTrue(inputs.labels_are_right(report, evaluated=True))
                self.assertTrue(all(b["within_constraints"] == (b["use"] <= 1.0) for b, _ in blocks))

    def test_same_events_in_both_roles(self):
        """The same events as optimization and evaluation sample: from one file, and copied to a second one with other bytes."""
        for name in ("continuous", "categorical", "knapsack"):
            candidates = [inputs.to_tool(name, inputs.registered()[name]["candidates"][0]["design"])]
            with self.subTest(problem=name), tempfile.TemporaryDirectory() as folder:
                document = inputs.gate_input(name, folder, {"method": "user-candidates", "candidates": candidates})
                chosen = document["samples"]
                document["samples"] = chosen + [{**s, "id": f"copy_{s['id']}", "role": "evaluation"} for s in chosen]
                code, report = inputs.run_tool(document, folder)
                self.assertEqual((code, report["status"]), (1, "refused"))
                self.assertIn("same events", report["error"])
                for entry in document["samples"][len(chosen):]:
                    table = dict(np.load(Path(folder) / entry["file"]))
                    order = np.random.default_rng(1).permutation(len(next(iter(table.values()))))
                    entry["file"] = f"copy_{entry['file']}"
                    np.savez_compressed(Path(folder) / entry["file"], **{k: v[order] for k, v in table.items()})
                code, report = inputs.run_tool(document, folder)
                self.assertEqual((code, report["status"]), (1, "refused"))
                self.assertIn("share events", report["error"])
                shutil.rmtree(folder, ignore_errors=True)
                Path(folder).mkdir(exist_ok=True)


if __name__ == "__main__":
    unittest.main()
