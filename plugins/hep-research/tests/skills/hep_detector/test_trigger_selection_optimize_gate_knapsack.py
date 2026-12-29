"""Gate E1 (docs/dev/trigger-selection/registrations.md), knapsack toy problem, slow tier (HEP_SLOW_TESTS=1): NSGA-II through the command
line with the five registered seeds; one subset gene chooses the menu, and the
weighted sum of 24 signals is the figure. Clauses 1 to 3 and the labels of clause 5. All events are SYNTHETIC."""
import unittest

from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs
from tests.skills.hep_detector import test_trigger_selection_optimize_gate_continuous as continuous


@unittest.skipUnless(inputs.SLOW, "slow gate; run with HEP_SLOW_TESTS=1")
class KnapsackSearchGate(continuous.SearchGate, unittest.TestCase):
    problem = "knapsack"


if __name__ == "__main__":
    unittest.main()
