"""Lane B1: bdt_evaluation.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import unittest


class BdtEvaluationTests(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
    def test_xgboost_is_there(self):
        """Marks the module for the jobs that install xgboost. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("xgboost").__version__)


if __name__ == "__main__":
    unittest.main()
