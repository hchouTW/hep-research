"""Gate C4 (slow tier, HEP_SLOW_TESTS=1), coverage of the per-path interval at an injected disagreement rate of 1e-3, 1e4 events per toy: at least 1871 of 2000 toys covered
(docs/dev/trigger-selection/registrations.md, C4). Gate seed 7205, recorded here before the first run. A failing gate is
rerun only after a code fix, with a new seed."""
import os
import unittest

from tests.skills.hep_detector import test_trigger_emulation_check as base

SEED, TOYS = 7205, 2000


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C4)")
class CoverageGate(unittest.TestCase):
    def test_coverage(self):
        covered = base.covered_toys(TOYS, SEED)
        print(f"C4 coverage: {covered} of {TOYS} toys")
        self.assertGreaterEqual(covered, base.COVERED_NEEDED)


if __name__ == "__main__":
    unittest.main()
