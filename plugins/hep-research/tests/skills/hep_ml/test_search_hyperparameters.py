"""Lane G: search_hyperparameters.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class SearchHyperparametersTests(unittest.TestCase):
    def test_plan_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("search_hyperparameters.py", ["plan", "--out-dir", "trials"],
                                                  ["--config"], folder), [])

    def test_collect_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("search_hyperparameters.py", ["collect"],
                                                  ["--manifest"], folder), [])

    def test_run_summary_fixture(self):
        """The run summary this lane reads (I2)."""
        folder = checks.FIXTURES / "bdt_run"
        summary = checks.strict_json(folder / "run_summary.json")
        self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder), [])

    def test_split_manifest_fixture(self):
        """The split manifest this lane reads (I4)."""
        manifest = checks.strict_json(checks.FIXTURES / "split_manifest_hash.json")
        self.assertEqual(checks.manifest_problems(manifest), [])

    def test_event_scores_fixture(self):
        """The per-event scores this lane writes (I6)."""
        pair = [checks.FIXTURES / f"event_scores_{name}.csv" for name in ("baseline", "variant")]
        self.assertEqual(checks.event_score_pair_problems(*pair), [])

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
