"""CLI input fuzz of the hep-statistics scripts other than the simulator-calibration ones, second half (`OTHER_B` of
`test_cli_input_fuzz.py`): that module's tests (malformed JSON inputs, out-of-range numbers, `--help` without NumPy and
SciPy) over these scripts only, split off so that each module stays within the 600 s module limit on CI runners (the
combined module passed it in the hostile-paths job of PR #481). All inputs SYNTHETIC."""
import unittest

from tests.skills.hep_statistics.test_cli_input_fuzz import OTHER_B, FuzzCases


class ScriptsCliInputFuzzB(FuzzCases, unittest.TestCase):
    TARGETS = OTHER_B


if __name__ == "__main__":
    unittest.main()
