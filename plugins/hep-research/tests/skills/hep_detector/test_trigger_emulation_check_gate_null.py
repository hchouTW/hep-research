"""Gate C4 (slow tier, HEP_SLOW_TESTS=1), online-input test without a shift, 1e5 data against 1e6 emulated events per toy: at most 33 of 2000 toys flagged at 1 %
(docs/dev/trigger-selection/registrations.md, C4). Gate seed 7206, recorded here before the first run. A failing gate is
rerun only after a code fix, with a new seed."""
import os
import unittest

from tests.skills.hep_detector import test_trigger_emulation_check as base

SEED, TOYS = 7206, 2000


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C4)")
class SpecificityGate(unittest.TestCase):
    def test_no_shift(self):
        flagged = base.flagged_toys(TOYS, SEED, 0.0)
        print(f"C4 no shift: {flagged} of {TOYS} toys flagged")
        self.assertLessEqual(flagged, base.FLAGGED_AT_MOST)


if __name__ == "__main__":
    unittest.main()
