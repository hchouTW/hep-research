"""Lane P2: waveform_regressor.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import unittest


class WaveformRegressorTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
    def test_torch_is_there(self):
        """Marks the module for the jobs that install torch. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("torch").__version__)


if __name__ == "__main__":
    unittest.main()
