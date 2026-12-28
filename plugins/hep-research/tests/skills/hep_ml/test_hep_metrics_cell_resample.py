"""Lane F1: cell resampling in hep_metrics.py. Skeleton from step S1, to be filled by the lane."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))


class HepMetricsCellResampleTests(unittest.TestCase):
    def test_total_yield_is_conserved(self):
        """cell_resample, the function this lane changes: the sum of the weights stays, no weight is negative."""
        import numpy as np
        from hep_metrics import cell_resample
        rng = np.random.default_rng(3)
        w = np.where(rng.uniform(size=300) < 0.15, -1.0, 1.0)
        changed, _ = cell_resample(rng.normal(size=(300, 2)), w)
        self.assertAlmostEqual(changed.sum(), w.sum(), places=9)
        self.assertGreaterEqual(changed.min(), 0.0)


if __name__ == "__main__":
    unittest.main()
