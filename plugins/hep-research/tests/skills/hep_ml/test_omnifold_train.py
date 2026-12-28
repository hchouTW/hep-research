"""Lane H: omnifold_train.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class OmnifoldTrainTests(unittest.TestCase):
    def test_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("omnifold_train.py", ["--out-dir", "run"],
                                                  ["--simulation", "--measured", "--config"], folder), [])

    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
    def test_xgboost_is_there(self):
        """Marks the module for the jobs that install xgboost. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("xgboost").__version__)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
    def test_torch_is_there(self):
        """Marks the module for the jobs that install torch. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("torch").__version__)


if __name__ == "__main__":
    unittest.main()
