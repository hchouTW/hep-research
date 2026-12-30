"""Gate C2, the tool's own simulation (slow tier, HEP_SLOW_TESTS=1): three registered points per window convention
(docs/dev/trigger-selection/registrations.md, C2), tool against reference within 4 sigma at 2.5e7 or 5e7 hits. All numbers of the tool come from
the report of the command: `accidentals --simulate`, and the automatic switch where the formula is not valid; both the simulated rate
and the rate given as the result are judged.

Gate seed 7208: reference runs 7208000 + number, tool runs 7208500 + number; recorded here before the first run. Seed 7203 belongs to
the version before the review fixes, whose gate called an inner function."""
import itertools
import math
import os
import unittest

from tests.skills.hep_detector import test_coincidence_logic as base

SEED = 7208


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C2)")
class SimulationGate(unittest.TestCase):
    def test_command_against_reference(self):
        points = base.registered.simulation_points()
        for number, (point, convention) in enumerate(itertools.product(points, base.tool.CONVENTIONS)):
            rates, widths, k, hits = points[point]
            name = base.REFERENCE_NAME[convention]
            run = base.reference.simulate(rates, widths, k, name, seed=SEED * 1000 + number, target_coincidences=1e12, max_hits=hits)
            exact = base.reference.exact_rate(rates, widths, k, name)
            sigma = run["sigma_sim"] if exact else math.hypot(run["sigma_sim"], run["sigma_sim"])
            expected = exact or run["rate_hz"]
            options = ("--seed", str(SEED * 1000 + 500 + number), "--hits", str(hits))
            asked = base.accidental_report(rates, widths, k, convention, "--simulate", *options)[1]
            switched = base.accidental_report(rates, widths, k, convention, *options)[1]
            print(f"C2 simulation {point}, {convention}: simulated/reference - 1 = {asked['simulation']['rate_hz'] / expected - 1:+.5f}, "
                  f"reported/reference - 1 = {asked['rate_hz'] / expected - 1:+.5f}, limit {4 * sigma:.5f}")
            with self.subTest(point=point, convention=convention):
                self.assertEqual((run["hits"], asked["simulation"]["mean_hits"]), (hits, hits))
                self.assertEqual(base.command_problems(asked, convention, expected, exact, sigma), [])
                if point == base.BUSY and convention == base.PULSE:  # inside the validity range: no switch
                    self.assertEqual((switched["treatment"], switched["simulation"]), ("leading-order-formula", None))
                else:
                    self.assertTrue(switched["switched_to_simulation"])
                    self.assertEqual(base.command_problems(switched, convention, expected, exact, sigma), [])
                    self.assertEqual(switched["simulation"], asked["simulation"])


if __name__ == "__main__":
    unittest.main()
