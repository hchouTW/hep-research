"""Lane O1: check_training_inputs.py. Skeleton from step S1, to be filled by the lane."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class CheckTrainingInputsTests(unittest.TestCase):
    def test_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("check_training_inputs.py", ["--label-column", "label"],
                                                  ["--events"], folder), [])

    def test_split_test_fixture(self):
        """The split-test result this lane uses (I5)."""
        for result in checks.strict_json(checks.FIXTURES / "split_test.json").values():
            self.assertEqual(checks.split_test_problems(result), [])


if __name__ == "__main__":
    unittest.main()
