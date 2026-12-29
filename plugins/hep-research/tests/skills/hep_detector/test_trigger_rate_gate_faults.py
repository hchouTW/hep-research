"""The wrong implementations listed for gate C1 in docs/dev/trigger-selection/registrations.md are caught by the registered checks,
slow tier (HEP_SLOW_TESTS=1). Checks, seeds and planted faults are those of test_trigger_rate_gate.py; a module of its own, so that
each stays under the time limit. All events are SYNTHETIC."""
import math
import sys
import unittest
from pathlib import Path

if str(Path(__file__).resolve().parents[3]) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests.skills.hep_detector import test_trigger_rate_gate as gate  # noqa: E402


@unittest.skipUnless(gate.SLOW, "slow (planted faults of gate C1): set HEP_SLOW_TESTS=1")
class PlantedFaults(unittest.TestCase):
    def test_planted_faults_are_caught(self):
        self.assertEqual(set(gate.CAUGHT_BY), set(gate.design.wrong_implementations()) - {"N/(N - 1) in the variance (harmless)"})
        module, checks, missed = gate.load_script(), gate.design.registered_checks(), []
        for name, numbers in gate.CAUGHT_BY.items():
            for number in numbers:
                check = checks[number]
                toys = gate.FAULT_TOYS_HEAVY if number in (4, 5) and "binomial" not in name else check["toys"]
                with gate.faults(module, name):
                    pull, ratio = gate.run_check(module, check, toys, [gate.FAULT_SEED, number])
                if gate.passes({**check, "toys": toys, "s": check["s"] * math.sqrt(check["toys"] / toys)}, pull, ratio):
                    missed.append((name, check["name"], pull, ratio))
        self.assertEqual(missed, [])


if __name__ == "__main__":
    unittest.main()
