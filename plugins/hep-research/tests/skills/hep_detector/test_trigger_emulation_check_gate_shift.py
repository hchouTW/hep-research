"""Gate C4 (slow tier, HEP_SLOW_TESTS=1), online-input test with the registered scale shift of 2.0 %, 1e5 data against 1e6 emulated events per toy: at least 1980 of 2000 toys flagged
(docs/dev/trigger-selection/registrations.md, C4). Gate seed 7207, recorded here before the first run. A failing gate is
rerun only after a code fix, with a new seed. The first run, in one piece, took 614 s; for the time limit of a module it is now
shared with test_trigger_emulation_check_gate_shift_second_half.py: same toys, same random stream. Each half allows half of the 20
missed toys, so both together imply the registered clause."""
import os
import unittest

from tests.skills.hep_detector import test_trigger_emulation_check as base

SEED, TOYS = 7207, 2000
MISSED_PER_HALF = (TOYS - base.FLAGGED_AT_LEAST) // 2


def missed_in_half(first):
    flagged = base.flagged_toys(TOYS // 2, SEED, base.SHIFT, first=first)
    print(f"C4 shift {base.SHIFT}, toys from {first}: {flagged} of {TOYS // 2} flagged")
    return TOYS // 2 - flagged


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C4)")
class PowerGate(unittest.TestCase):
    def test_registered_shift_first_half(self):
        self.assertLessEqual(missed_in_half(0), MISSED_PER_HALF)


if __name__ == "__main__":
    unittest.main()
