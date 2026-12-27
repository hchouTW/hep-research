"""Gate E1 (docs/dev/trigger-selection/registrations.md), continuous toy problem, slow tier (HEP_SLOW_TESTS=1): NSGA-II through the command
line with the five registered seeds. Clauses 1 to 3 and the labels of clause 5. All events are SYNTHETIC."""
import tempfile
import unittest

from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs


class SearchGate:
    """The registered NSGA-II runs of one problem; both roles are given, so the exit code may also be 1 (a budget fails on the evaluation sample)."""
    problem = ""

    def test_five_seeds(self):
        gate = inputs.gate
        self.assertEqual(gate.digest(inputs.problem_of(self.problem)["samples"]["optimization"]), inputs.registered()[self.problem]["sha256"]["optimization"])
        with tempfile.TemporaryDirectory() as folder:
            document = inputs.gate_input(self.problem, folder, None, roles=gate.ROLES)
            for seed in gate.GATE_SEEDS:
                document["search"] = {"method": "nsga2", "seed": seed, "max_evaluations": gate.EVALUATION_BUDGET[self.problem], "population": inputs.POPULATION}
                code, report = inputs.run_tool(document, folder)
                with self.subTest(seed=seed):
                    self.assertIn(code, (0, 1), report.get("error"))
                    judged = inputs.judge_search(self.problem, report)
                    print(self.problem, seed, judged)
                    self.assertLessEqual(report["search"]["evaluations"], gate.EVALUATION_BUDGET[self.problem])
                    self.assertTrue(judged["design"]["passes"])
                    self.assertTrue(judged["front"]["feasible"])
                    self.assertGreaterEqual(judged["front"]["share"], gate.REQUIRED)
                    self.assertLessEqual(judged["largest_difference"], gate.VALUE_TOLERANCE)
                    self.assertLessEqual(inputs.judge_values(self.problem, [(report["chosen"]["evaluation"], "evaluation")]), gate.VALUE_TOLERANCE)
                    self.assertTrue(inputs.labels_are_right(report, evaluated=True))
                    self.assertEqual(report["feasible"], report["chosen"]["evaluation"]["use"] <= 1.0)


@unittest.skipUnless(inputs.SLOW, "slow gate; run with HEP_SLOW_TESTS=1")
class ContinuousGate(SearchGate, unittest.TestCase):
    problem = "continuous"


if __name__ == "__main__":
    unittest.main()
