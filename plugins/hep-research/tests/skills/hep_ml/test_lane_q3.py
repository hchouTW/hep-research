"""Lane Q3: the page data-strategy.md and the section on labels from data. Skeleton from step S1, to be filled by the lane."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class LaneQ3Tests(unittest.TestCase):
    def test_section_heading(self):
        text = (checks.ML / "references" / "ml-analysis-decorrelation-and-systematics.md").read_text(encoding="utf-8")
        self.assertIn("\n## Training labels from data\n", text)


if __name__ == "__main__":
    unittest.main()
