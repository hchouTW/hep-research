"""Gate C2, k-of-n efficiency with a common loss (slow tier, HEP_SLOW_TESTS=1): the two registered comparisons
(docs/dev/trigger-selection/registrations.md, C2) with the reference simulator, 1e6 trials at a common loss of 1 %, within 3 sigma_sim. Gate
seed 7204, child seeds 7204000 and 7204001; recorded here before the first run. The exact clause is in test_coincidence_logic.py."""
import os
import unittest

from tests.skills.hep_detector import test_coincidence_logic as base

SEED, TRIALS, LOSS = 7204, 1_000_000, 0.01


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C2)")
class CorrelatedEfficiencyGate(unittest.TestCase):
    def test_common_loss_against_reference(self):
        for number, efficiencies in enumerate(([0.95] * 4, list(base.UNEQUAL))):
            simulated, sigma = base.simulate_common_mode(efficiencies, 3, LOSS, TRIALS, SEED * 1000 + number)
            out = base.report("efficiency", {"efficiencies": efficiencies, "required_channels": 3, "correlation_model": "common-loss",
                                             "common_loss": LOSS, "efficiency_meaning": "without-common-loss"})[1]
            print(f"C2 efficiency {efficiencies}: tool {out['efficiency']:.6f}, reference {simulated:.6f} +- {sigma:.6f}")
            with self.subTest(efficiencies=efficiencies):
                self.assertLessEqual(abs(out["efficiency"] - simulated), 3 * sigma)
                self.assertGreater(abs(out["efficiency_if_independent"] - simulated), 3 * sigma)  # correlation ignored


if __name__ == "__main__":
    unittest.main()
