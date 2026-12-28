"""The parameter-at-bound warning of the shape fit for a parameter in a small unit (sci-fix SHAPE-FIT-FALSE-BOUND): with one
bound only, a value below 1e-6 counted as "at the bound" 0 whatever its error, so every lifetime in seconds was. All inputs
SYNTHETIC."""
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

try:
    import numpy  # noqa: F401
    from scipy import stats
    from core.stats import shapes
except ImportError:  # pragma: no cover
    shapes = None

UNITS = (1e-15, 1e-12, 1e-6, 1.0, 1e6)
_rng = random.Random(4)
TIMES = [_rng.expovariate(1.0 / 1.5) for _ in range(400)]      # picoseconds, tau 1.5


def fired(out):
    return {c["name"]: c for c in out["assumption_ledger"]}["parameter-at-bound"]["result"] != "pass"


def lifetime(unit, start=1.2, **bounds):
    """The fit of an exponential with times in the given unit."""
    return shapes.op_fit({"model": {"range": [0, 2e2 * unit], "components": [
        {"family": "decay", "params": {"tau": "tau", "sigma_t": 0, "bias": 0}}]},
        "parameters": [{"name": "tau", "init": start * unit, **{k: v * unit for k, v in bounds.items()}}],
        "events": [t * unit for t in TIMES]})


@unittest.skipIf(shapes is None, "needs NumPy and SciPy")
class Bound(unittest.TestCase):
    def test_a_lifetime_far_from_its_bound(self):
        """Oracle (analytic): tau is the mean of the times and its error tau / sqrt(n), so the bound 0 is 20 errors away."""
        mean = math.fsum(TIMES) / len(TIMES)
        for unit in UNITS:
            with self.subTest(unit):
                out = lifetime(unit, lower=0.0)
                self.assertAlmostEqual(out["estimates"]["tau"] / unit / mean, 1.0, places=5)
                self.assertAlmostEqual(out["errors"]["tau"] / unit / (mean / math.sqrt(len(TIMES))), 1.0, places=3)
                self.assertFalse(fired(out))

    def test_against_scipy_densities(self):
        """Oracle (third party): tau of scipy.stats.expon.fit; by the scipy.stats densities a value within 1e-3 errors of the
        bound 0 is excluded (ln L lower by more than 1000), so the fit did not end there."""
        best = stats.expon.fit(TIMES, floc=0.0)[1]
        near_bound = 1e-3 * best / math.sqrt(len(TIMES))
        drop = float(stats.expon(scale=best).logpdf(TIMES).sum() - stats.expon(scale=near_bound).logpdf(TIMES).sum())
        self.assertGreater(drop, 1000.0)
        for unit in UNITS:
            with self.subTest(unit):
                out = lifetime(unit, lower=0.0)
                self.assertAlmostEqual(out["estimates"]["tau"] / unit / best, 1.0, places=5)
                self.assertFalse(fired(out))

    def test_an_upper_bound_only(self):
        for unit in UNITS:
            with self.subTest(unit):
                self.assertFalse(fired(lifetime(unit, upper=30.0)))

    def test_a_value_at_its_bound_is_reported_in_every_unit(self):
        """A lower bound of 3 above the best value 1.5: the fit ends at the bound, or does not converge."""
        for unit in UNITS:
            with self.subTest(unit):
                out = lifetime(unit, start=3.5, lower=3.0)
                self.assertTrue(fired(out) or out["status"] != "ok", out["estimates"])


if __name__ == "__main__":
    unittest.main()
