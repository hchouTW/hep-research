"""Lane E: score_systematics.py. Skeleton from step S1, to be filled by the lane."""
import importlib
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class ScoreSystematicsTests(unittest.TestCase):
    def test_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("score_systematics.py", ["--out-dir", "run"],
                                                  ["--nominal", "--config"], folder), [])

    def test_scored_sample_fixture(self):
        """The scored sample this lane reads (I3)."""
        self.assertEqual(checks.scored_sample_problems(checks.FIXTURES / "scored_sample.csv"), [])

    @unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
    def test_pyhf_is_there(self):
        """Marks the module for the jobs that install pyhf. Replace with a test that uses it."""
        self.assertTrue(importlib.import_module("pyhf").__version__)


if __name__ == "__main__":
    unittest.main()
