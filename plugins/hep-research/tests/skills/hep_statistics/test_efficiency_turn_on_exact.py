"""Gate C3, deterministic clause (slow tier): on all 200 registered toys of designs A to D the fitted threshold, both
endpoints of the profile-likelihood interval, the shape spread and the combined interval (D: position and width of the
falling edge) agree with the independent reference within 1e-3 standard errors, with no failed fit or root.
docs/dev/trigger-selection/registrations.md; seeds 6101 to 6104 (registered). About 160 s on a cluster node, up to 320 s on a
busy login node."""
import os
import unittest

from tests.skills.hep_statistics import turn_on_gate as gate

try:
    HAVE = gate.evidence() is not None
except ImportError:  # pragma: no cover
    HAVE = False


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1")
@unittest.skipUnless(HAVE, "NumPy, SciPy and docs/dev/trigger-selection/evidence needed")
class Exact(unittest.TestCase):
    def check(self, name):
        worst, failures, reference_failures, bad = gate.distances(gate.tool(), name)
        gate.report(f"C3 design {name}: largest distances {worst}, failures {failures}")
        self.assertEqual((failures, reference_failures), (0, 0))
        self.assertEqual(bad, 0, worst)

    def test_design_a(self):
        self.check("A")

    def test_design_b(self):
        self.check("B")

    def test_design_c(self):
        self.check("C")

    def test_design_d(self):
        self.check("D")


if __name__ == "__main__":
    unittest.main()
