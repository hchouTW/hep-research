"""Gate C3, coverage band (slow tier): the profile-likelihood interval of the plateau threshold covers the truth in
0.629 to 0.714 of 2000 toys of design A, with no failed fit or root. New gate seed (turn_on_gate.SEEDS).
About 130 s on a cluster node, up to 310 s on a busy login node."""
import os
import unittest

from tests.skills.hep_statistics import turn_on_gate as gate

try:
    HAVE = gate.evidence() is not None
except ImportError:  # pragma: no cover
    HAVE = False


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1")
@unittest.skipUnless(HAVE, "NumPy, SciPy and docs/dev/trigger-selection/evidence needed")
class Coverage(unittest.TestCase):
    def test_coverage_of_the_profile_interval(self):
        _, study = gate.evidence()
        tool, toys = gate.tool(), 2000
        x, passed, truth = study.generate(study.REGISTERED, "erf", 500, toys, gate.SEEDS["coverage"])
        failures = covered = 0
        for row in passed:
            out = tool.turn_on_extended(x, row, [500] * len(x), free=True, declared_range=(0.0, 60.0))
            failures += out["failures"]["fits"] + out["failures"]["interval_roots"]
            low, high = (out.get("threshold") or {}).get("interval") or (float("inf"), float("-inf"))
            covered += low <= truth <= high
        gate.report(f"C3 coverage: {covered}/{toys} = {covered / toys:.4f}, failures {failures}, seed {gate.SEEDS['coverage']}")
        self.assertEqual(failures, 0)
        self.assertLessEqual(abs(covered / toys - gate.C_REF), gate.COVERAGE_HALF_WIDTH)


if __name__ == "__main__":
    unittest.main()
