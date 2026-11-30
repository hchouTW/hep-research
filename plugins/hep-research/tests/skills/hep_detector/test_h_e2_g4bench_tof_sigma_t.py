"""CHK-AT-09-07 evidence: the tof-layer-consistency benchmark says which resolution sigma_t_ps is.

bench_tof_layer_consistency expects a two-layer time-difference width of sqrt(2) sigma_t_ps. That holds only when
sigma_t_ps is the uncorrelated single-hit resolution of one layer, the same for both layers (simreco smears each TOF
layer time by one independent Gaussian of tof.sigma_t_ps), and a common-mode term (global clock, reference time)
cancels in the difference (references/timing-detectors.md, "Time-resolution budget: single hit"). The key list and the
function docstring said none of this, so a per-track or system resolution entered there gives a false fail.

Oracle: the general result that the standard deviation of the difference of two independent Gaussians of equal sigma
is sqrt(2) sigma, and the timing page's four resolutions; checked here on the docstring text, and on the function
itself with a fixed residual in place of the summary reader (the expected width is computed in this file, not by the module), so the
doc-only fix leaves the computed expectation unchanged (141.421 ps for sigma_t_ps 100, the recorded ladder value).
"""
import math
import sys
import unittest
from unittest import mock
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-detector" / "scripts"))
import geant4_benchmarks as G  # noqa: E402

TIMING = PLUGIN / "skills" / "hep-detector" / "references" / "timing-detectors.md"


def _flat(text):
    return " ".join(text.split())


def _key_entry():
    lines = G.__doc__.splitlines()
    start = next(i for i, line in enumerate(lines) if line.strip().startswith("tof-layer-consistency "))
    out = [lines[start]]
    for line in lines[start + 1:]:
        if not line.startswith("                           "):
            break
        out.append(line)
    return _flat(" ".join(out))


class SigmaTIsDefined(unittest.TestCase):
    def _check(self, text):
        self.assertRegex(text, r"uncorrelated single-hit resolution of (one|each) (TOF )?layer")
        self.assertRegex(text, r"(same|equal) for (both|the two) layers")
        self.assertRegex(text, r"common-mode term \((global )?clock, reference time\) cancels")
        self.assertIn("tof.sigma_t_ps", text)

    def test_key_list_entry(self):
        entry = _key_entry()
        self._check(entry)
        self.assertIn("timing-detectors.md", entry)

    def test_function_docstring(self):
        self._check(_flat(G.bench_tof_layer_consistency.__doc__))

    def test_linked_section_exists(self):
        self.assertIn("## Time-resolution budget: single hit", TIMING.read_text(encoding="utf-8"))

    def test_expected_width_unchanged(self):
        # the summary reader is replaced by a fixed residual (sd 142.6 ps, the recorded ladder value) so only the width
        # rule is exercised; expected sqrt(2) x 100 ps is computed here
        fixed = {"statistic": "two-layer time-difference residual (ps)", "geant4": 0.0, "reference_value": 0.0,
                 "se": 1.0, "sd": 142.6, "entries": 8000, "tolerance": {"absolute": 10.0}, "verdict": "pass"}
        b = {"benchmark": "tof-layer-consistency", "summary": "summary.json", "observable": "dt",
             "tolerance_absolute": 10.0, "sigma_t_ps": 100.0, "width_tolerance_relative": 0.1}
        with mock.patch.object(G, "_summary_equivalence", return_value=dict(fixed)):
            r = G.bench_tof_layer_consistency(b, Path("."))
        self.assertAlmostEqual(r["width"]["expected"], math.sqrt(2.0) * 100.0, places=9)
        self.assertEqual(r["verdict"], "pass")
        # a system resolution entered as sigma_t_ps (sqrt(100^2 + 300^2)) gives the false fail the docstring prevents
        with mock.patch.object(G, "_summary_equivalence", return_value=dict(fixed)):
            r = G.bench_tof_layer_consistency(dict(b, sigma_t_ps=math.hypot(100.0, 300.0)), Path("."))
        self.assertEqual(r["verdict"], "fail")


if __name__ == "__main__":
    unittest.main()
