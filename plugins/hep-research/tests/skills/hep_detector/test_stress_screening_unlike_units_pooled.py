"""stress_screening.py: the checks of test_stress_screening_unlike_units with the pooled spread. All inputs are SYNTHETIC."""
import unittest

from tests.skills.hep_detector import test_stress_screening_unlike_units as base


class UnlikeUnitsPooled(base.UnlikeUnits):
    spread = "pooled"


if __name__ == "__main__":
    unittest.main()
