"""CHK-AT-09-05 evidence: geant4_benchmarks.py --help lists the detector benchmarks' config keys.

geant4-study-protocol.md says "The detector benchmarks' config keys are listed in `geant4_benchmarks.py --help`". Before
the fix the parser's description was only the first docstring line, cut mid-sentence ('...thin-layer MPV and width,'),
so --help named none of the keys, which live in the module docstring.

Oracle: the protocol's sentence and the module docstring itself (no expected value is computed by the code under test).
The help printed by the script, run as a subprocess, must contain every line of the docstring's detector-benchmark key
list and the keys the verifier probed (field-propagation, element_spec, reco_record, negative_controls, summary_a,
active_observable). Negative control: the first docstring line alone (the pre-fix description) contains none of them.
"""
import subprocess
import sys
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "geant4_benchmarks.py"
PROTOCOL = PLUGIN / "skills" / "hep-detector" / "references" / "geant4-study-protocol.md"
PROBE_KEYS = ("field-propagation", "element_spec", "reco_record", "negative_controls", "summary_a", "active_observable")


def _docstring():
    import ast
    return ast.get_docstring(ast.parse(SCRIPT.read_text(encoding="utf-8")), clean=False)


def _key_list(doc):
    lines = doc.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Detector benchmarks (CV-B2"))
    end = next(i for i in range(start + 1, len(lines)) if lines[i] and not lines[i].startswith(" ")
               and not lines[i].startswith("(worked configs"))
    return [line.strip() for line in lines[start:end] if line.strip()]


class HelpListsTheConfigKeys(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = subprocess.run([sys.executable, "-B", str(SCRIPT), "--help"], capture_output=True, text=True,
                             timeout=120, cwd=str(PLUGIN))
        cls.rc, cls.help = run.returncode, run.stdout
        cls.flat_help = " ".join(cls.help.split())

    def test_the_protocol_points_at_help(self):
        self.assertIn("config keys are listed in `geant4_benchmarks.py --help`",
                      " ".join(PROTOCOL.read_text(encoding="utf-8").split()))

    def test_help_exits_zero(self):
        self.assertEqual(self.rc, 0)

    def test_help_names_the_probed_keys(self):
        for key in PROBE_KEYS:
            with self.subTest(key=key):
                self.assertIn(key, self.help)

    def test_help_carries_every_line_of_the_key_list(self):
        for line in _key_list(_docstring()):
            with self.subTest(line=line[:60]):
                self.assertIn(" ".join(line.split()), self.flat_help)

    def test_negative_control_first_line_has_no_key(self):
        first = _docstring().splitlines()[0]
        self.assertFalse([key for key in PROBE_KEYS if key in first])


if __name__ == "__main__":
    unittest.main()
