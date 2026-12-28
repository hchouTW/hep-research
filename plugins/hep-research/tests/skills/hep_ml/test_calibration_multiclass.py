"""Lane Q2: calibration.py for more than two classes. Skeleton from step S1, to be filled by the lane."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class CalibrationMulticlassTests(unittest.TestCase):
    def test_class_calibration_fixture(self):
        """The calibration file this lane writes (I8)."""
        document = checks.strict_json(checks.FIXTURES / "class_calibration.json")
        self.assertEqual(checks.class_calibration_problems(document), [])


if __name__ == "__main__":
    unittest.main()
