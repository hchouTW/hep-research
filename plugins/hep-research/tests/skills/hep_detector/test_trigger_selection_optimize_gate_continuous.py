"""Gate E1 (docs/dev/trigger-selection/registrations.md), continuous toy problem, slow tier (HEP_SLOW_TESTS=1): NSGA-II through the command
line with the five registered seeds. Clauses 1 to 3 and the labels of clause 5. All events are SYNTHETIC."""
import json
import tempfile
import unittest

from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs


class SearchGate:
    """The registered NSGA-II runs of one problem; both roles are given, so the exit code may also be 1 (a budget fails on the evaluation sample)."""
    problem = ""

    def test_five_seeds(self):
        gate, histories, starts = inputs.gate, set(), set()
        budget = {**gate.EVALUATION_BUDGET, "knapsack": 12_000}[self.problem]
        self.assertEqual(*inputs.judge_hashes(self.problem))
        with tempfile.TemporaryDirectory() as folder:
            document = inputs.gate_input(self.problem, folder, None, roles=gate.ROLES)
            for seed in gate.GATE_SEEDS:
                document["search"] = {"method": "nsga2", "seed": seed, "max_evaluations": budget}          # population: the default of the tool
                code, report, record = inputs.run_recorded(document, folder)
                with self.subTest(seed=seed):
                    self.assertIn("chosen", report, report.get("error"))
                    judged = inputs.judge_search(self.problem, report)
                    print(self.problem, seed, judged)
                    histories.add(json.dumps(report["search"]["hypervolume"]["history"]))
                    self.assertEqual(len(record["first_designs"]), 100)
                    starts.add(json.dumps(record["first_designs"]))
                    self.assertLessEqual(record["designs"], budget)              # counted here, not by the tool
                    self.assertEqual(record["designs"], report["search"]["distinct_candidates"])
                    self.assertLessEqual(report["search"]["evaluations"], budget)
                    of_evaluated = inputs.shares_of_evaluated(self.problem, report, record)
                    print("of all evaluated designs", self.problem, seed, of_evaluated)
                    for share in of_evaluated:
                        self.assertAlmostEqual(share, 1.0, delta=gate.VALUE_TOLERANCE)
                    self.assertTrue(judged["design"]["passes"])
                    self.assertTrue(judged["front"]["feasible"])
                    self.assertGreaterEqual(judged["front"]["share"], gate.REQUIRED)
                    self.assertGreaterEqual(judged["front"]["share_at_zero"], gate.REQUIRED)
                    self.assertLessEqual(judged["largest_difference"], gate.VALUE_TOLERANCE)
                    self.assertLessEqual(inputs.judge_values(self.problem, [(report["chosen"]["evaluation"], "evaluation")]), gate.VALUE_TOLERANCE)
                    self.assertTrue(inputs.labels_are_right(report, evaluated=True))
                    self.assertEqual((code, report["feasible"]), (0, True) if report["chosen"]["evaluation"]["use"] <= 1.0 else (1, False))
        self.assertEqual(len(histories), len(gate.GATE_SEEDS), "different seeds must give different runs")
        self.assertEqual(len(starts), len(gate.GATE_SEEDS), "different seeds must start from different designs")


@unittest.skipUnless(inputs.SLOW, "slow gate; run with HEP_SLOW_TESTS=1")
class ContinuousGate(SearchGate, unittest.TestCase):
    problem = "continuous"


if __name__ == "__main__":
    unittest.main()
