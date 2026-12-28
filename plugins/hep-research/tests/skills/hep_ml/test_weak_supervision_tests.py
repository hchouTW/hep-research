"""Lane K: weak_supervision_tests.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class WeakSupervisionTestsTests(unittest.TestCase):
    def test_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("weak_supervision_tests.py", ["--out-dir", "run"],
                                                  ["--background", "--signal", "--config"], folder), [])

    def test_run_summary_fixture(self):
        """The run summary this lane reads (I2)."""
        folder = checks.FIXTURES / "bdt_run"
        summary = checks.strict_json(folder / "run_summary.json")
        self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder), [])

    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
    def test_xgboost_is_there(self):
        """Marks the module for the jobs that install xgboost. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("xgboost").__version__)


if __name__ == "__main__":
    unittest.main()
