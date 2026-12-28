"""Lane D2: inference.py with the models and calibrations of lanes D1 and Q2. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class InferenceSetModelsTests(unittest.TestCase):
    def test_checkpoint_metadata_fixture(self):
        """The checkpoint metadata this lane reads (I7)."""
        meta = checks.strict_json(checks.FIXTURES / "checkpoint_metadata.json")
        self.assertEqual(checks.metadata_problems(meta), [])

    def test_class_calibration_fixture(self):
        """The calibration file this lane reads (I8)."""
        document = checks.strict_json(checks.FIXTURES / "class_calibration.json")
        self.assertEqual(checks.class_calibration_problems(document), [])

    def test_scored_sample_fixture(self):
        """The scored sample this lane writes (I3)."""
        self.assertEqual(checks.scored_sample_problems(checks.FIXTURES / "scored_sample.csv"), [])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
    def test_torch_is_there(self):
        """Marks the module for the jobs that install torch. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("torch").__version__)


if __name__ == "__main__":
    unittest.main()
