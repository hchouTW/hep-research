"""Lane L: compare_quantized_scores.py. Skeleton from step S1, to be filled by the lane."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class CompareQuantizedScoresTests(unittest.TestCase):
    def test_not_built_yet(self):
        """A missing file exits 2; a valid call says incomplete, exits 3 and writes nothing. Replace with the real tests."""
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(checks.stub_problems("compare_quantized_scores.py", [],
                                                  ["--reference", "--quantized", "--tolerances"], folder), [])

    def test_scored_sample_fixture(self):
        """The scored sample this lane reads (I3)."""
        self.assertEqual(checks.scored_sample_problems(checks.FIXTURES / "scored_sample.csv"), [])


if __name__ == "__main__":
    unittest.main()
