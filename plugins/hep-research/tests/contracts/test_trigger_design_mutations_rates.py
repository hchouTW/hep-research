"""The mutations of test_trigger_design_mutations.py for the trigger-design fixtures about rates and prescale columns."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tests.contracts.test_trigger_design_mutations import RATES, mutate_all  # noqa: E402


class TriggerDesignRateMutations(unittest.TestCase):
    def test_every_single_mutation(self):
        mutate_all(self, RATES)


if __name__ == "__main__":
    unittest.main()
