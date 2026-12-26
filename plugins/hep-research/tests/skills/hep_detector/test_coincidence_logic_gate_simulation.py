"""Gate C2, the tool's own simulation (slow tier, HEP_SLOW_TESTS=1): three registered points per window convention
(docs/dev/trigger-selection/registrations.md, C2), tool against reference within 4 sigma at 2.5e7 or 5e7 hits. Gate seed 7203: reference
runs 7203000 + number, tool runs 7203500 + number; recorded here before the first run."""
import itertools
import math
import os
import unittest

from tests.skills.hep_detector import test_coincidence_logic as base

SEED = 7203


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C2)")
class SimulationGate(unittest.TestCase):
    def test_tool_against_reference(self):
        points = base.registered.simulation_points()
        for number, (point, convention) in enumerate(itertools.product(points, base.tool.CONVENTIONS)):
            rates, widths, k, hits = points[point]
            name = base.REFERENCE_NAME[convention]
            run = base.reference.simulate(rates, widths, k, name, seed=SEED * 1000 + number, target_coincidences=1e12, max_hits=hits)
            exact = base.reference.exact_rate(rates, widths, k, name)
            sigma = run["sigma_sim"] if exact else math.hypot(run["sigma_sim"], run["sigma_sim"])
            found = base.tool.simulate_accidentals(rates, widths, k, convention, seed=SEED * 1000 + 500 + number, hits=hits)
            expected = exact or run["rate_hz"]
            print(f"C2 simulation {point}, {convention}: tool/reference - 1 = {found['rate_hz'] / expected - 1:+.5f}, limit {4 * sigma:.5f}")
            with self.subTest(point=point, convention=convention):
                self.assertEqual(run["hits"], hits)
                self.assertEqual(found["mean_hits"], hits)
                self.assertIsNone(base.simulation_problem(found["rate_hz"], expected, sigma))


if __name__ == "__main__":
    unittest.main()
