"""Gate C2, accidental rates under first-hit-opens-window (slow tier, HEP_SLOW_TESTS=1): the 32 registered points
(docs/dev/trigger-selection/registrations.md, C2) against the independent reference simulator, about 2e4 coincidences or 5e7 hits
each. Gate seed 7202, child seeds 7202 * 1000 + point number; recorded here before the first run. A failing gate is rerun only after
a code fix, with a new seed."""
import os
import unittest

from tests.skills.hep_detector import test_coincidence_logic as base

SEED = 7202


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1 (gate C2)")
class AccidentalRateGate(unittest.TestCase):
    def test_relative_error_within_the_reported_bound(self):
        base.accidental_rate_gate(self, base.FIRST, SEED)


if __name__ == "__main__":
    unittest.main()
