"""Lane D1: training_data.py with Parquet and ROOT files. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import unittest


class TrainingDataColumnarTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow not installed")
    def test_pyarrow_is_there(self):
        """Marks the module for the jobs that install pyarrow. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("pyarrow").__version__)

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot not installed")
    def test_uproot_is_there(self):
        """Marks the module for the jobs that install uproot. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("uproot").__version__)


if __name__ == "__main__":
    unittest.main()
