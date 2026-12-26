"""Gate C4 (slow tier, HEP_SLOW_TESTS=1), registered scale shift: toys 1000 to 1999 of the run described in
test_trigger_emulation_check_gate_shift.py, in a module of its own for the time limit."""
import os
import unittest

from tests.skills.hep_detector import test_trigger_emulation_check_gate_shift as gate


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C4)")
class PowerGateSecondHalf(unittest.TestCase):
    def test_registered_shift_second_half(self):
        self.assertLessEqual(gate.missed_in_half(gate.TOYS // 2), gate.MISSED_PER_HALF)


if __name__ == "__main__":
    unittest.main()
