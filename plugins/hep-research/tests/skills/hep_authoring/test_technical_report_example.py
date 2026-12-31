"""The numbers of the worked technical report are those its script computes."""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parents[3] / "skills/hep-authoring/examples/technical-report"


class TechnicalReportExample(unittest.TestCase):
    def test_the_script_reproduces_the_numbers(self) -> None:
        result = subprocess.run([sys.executable, str(EXAMPLE / "report_numbers.py"), "--check"], cwd=EXAMPLE,
                                capture_output=True, text=True, timeout=120, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
