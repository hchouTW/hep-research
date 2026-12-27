"""Gate C3, out-of-family clause (slow tier): for a Gompertz truth fitted with the error function the combined interval
(statistical and shape spread in quadrature) covers the true threshold in at least 0.469 of 2000 toys, with no failed
fit or root; the statistical interval alone does not. New gate seed (turn_on_gate.SEEDS). About 250 s on a
cluster node, up to 560 s on a busy login node."""
import os
import unittest

from tests.skills.hep_statistics import turn_on_gate as gate

try:
    HAVE = gate.evidence() is not None
except ImportError:  # pragma: no cover
    HAVE = False


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1")
@unittest.skipUnless(HAVE, "NumPy, SciPy and docs/dev/trigger-selection/evidence needed")
class OutOfFamily(unittest.TestCase):
    def test_combined_interval(self):
        _, study = gate.evidence()
        tool, toys = gate.tool(), 2000
        x, passed, truth = study.generate(study.GOMPERTZ, "gompertz", 500, toys, gate.SEEDS["out-of-family"])
        failures = combined = statistical = 0
        nothing = (float("inf"), float("-inf"))
        for row in passed:
            out = gate.fit(tool, "C", x, row)
            failures += out["failures"]["fits"] + out["failures"]["interval_roots"]
            low, high = (out.get("shape_systematic") or {}).get("combined_interval") or nothing
            combined += low <= truth <= high
            low, high = (out.get("threshold") or {}).get("interval") or nothing
            statistical += low <= truth <= high
        gate.report(f"C3 out of family: combined {combined}/{toys} = {combined / toys:.4f}, statistical only {statistical}, "
                    f"failures {failures}, seed {gate.SEEDS['out-of-family']}")
        self.assertEqual(failures, 0)
        self.assertGreaterEqual(combined / toys, gate.C_OUT_LIMIT)
        self.assertLess(statistical / toys, gate.C_OUT_LIMIT)


if __name__ == "__main__":
    unittest.main()
