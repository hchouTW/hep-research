"""Gate C3, falling-edge pull (slow tier): the mean of (fitted edge position - truth)/sigma_true over 2000 toys lies within
0.11, with sigma_true from a separate ensemble of 4000 toys of the same tool; an edge biased by 0.2 sigma_true fails.
New gate seeds (turn_on_gate.SEEDS). About 200 s."""
import os
import unittest

from tests.skills.hep_statistics import turn_on_gate as gate

try:
    HAVE = gate.evidence() is not None
except ImportError:  # pragma: no cover
    HAVE = False


@unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow: set HEP_SLOW_TESTS=1")
@unittest.skipUnless(HAVE, "NumPy, SciPy and docs/dev/trigger-selection/evidence needed")
class FallingEdge(unittest.TestCase):
    def positions(self, count, seed):
        _, study = gate.evidence()
        tool, found, failures = gate.tool(), [], 0
        x, passed = study.generate_falling(count, seed)
        for row in passed:
            out = tool.turn_on_extended(x, row, [500] * len(x), free=True, falling=True)
            failures += out["failures"]["fits"]
            if out["parameters"]:
                found.append(out["parameters"]["mu_high"]["value"])
        self.assertEqual(failures, 0)
        return found

    def test_mean_pull_of_the_edge_position(self):
        import numpy as np
        _, study = gate.evidence()
        sigma_true = float(np.std(self.positions(4000, gate.SEEDS["edge-width"]), ddof=1))
        pull = float(np.mean(self.positions(2000, gate.SEEDS["edge-pull"])) - study.FALLING["mu_high"]) / sigma_true
        gate.report(f"C3 falling edge: sigma_true {sigma_true:.4f}, mean pull {pull:+.4f}, seeds {gate.SEEDS['edge-width']}, "
                    f"{gate.SEEDS['edge-pull']}")
        self.assertLessEqual(abs(pull), gate.PULL_LIMIT)
        for biased in (pull + 0.2, pull - 0.2):  # the registered wrong implementation: a biased edge position
            self.assertGreater(abs(biased), gate.PULL_LIMIT)


if __name__ == "__main__":
    unittest.main()
