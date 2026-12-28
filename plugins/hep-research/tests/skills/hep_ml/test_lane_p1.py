"""Lane P1: the page detector-signal-ml.md. Skeleton from step S1, to be filled by the lane."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


class LaneP1Tests(unittest.TestCase):
    def test_sections_and_links(self):
        """The headings that other pages link to, and the two links that WP-I and WP-L need."""
        text = (checks.ML / "references" / "detector-signal-ml.md").read_text(encoding="utf-8")
        for heading in ("Waveforms", "Cluster and hit splitting", "Learned particle identification", "Learned digitization",
                        "Deployment"):
            self.assertIn(f"\n## {heading}\n", text)
        self.assertIn("(fast-simulation-validation.md#validation-report)", text)
        self.assertIn("(ml-analysis-validation-and-deployment.md#comparing-a-quantized-model)", text)


if __name__ == "__main__":
    unittest.main()
