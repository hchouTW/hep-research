"""Lane D1: the tasks and inputs lane D1 adds to train_classifier.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class TrainClassifierTasksTests(unittest.TestCase):
    def test_checkpoint_metadata_fixture(self):
        """The checkpoint metadata this lane writes (I7)."""
        meta = checks.strict_json(checks.FIXTURES / "checkpoint_metadata.json")
        self.assertEqual(checks.metadata_problems(meta), [])

    @unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
    def test_torch_is_there(self):
        """Marks the module for the jobs that install torch. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("torch").__version__)


if __name__ == "__main__":
    unittest.main()
