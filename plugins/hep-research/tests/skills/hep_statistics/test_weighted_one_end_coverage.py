"""efficiency.py weighted --max-weight at the level 0.95 (sci-fix MAX-WEIGHT-ONE-END-COVERAGE): each end alone misses in at most 0.025 of the
cases. The gamma limits used there before miss in up to 0.030 with 10,000 events, and more with larger samples.

Oracles: exact sums over the binomial numbers of events (SciPy), the definition of the wider limit by adaptive quadrature (SciPy), and the exact
binomial interval for equal weights. All inputs SYNTHETIC."""
import importlib.util
import math
import sys
import unittest
from pathlib import Path

import numpy as np
from scipy import integrate, optimize, stats

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("weighted_one_end_coverage", ROOT / "skills" / "hep-statistics" / "scripts" / "efficiency.py")
efficiency = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(efficiency)
LEVEL, TAIL = 0.95, 0.025


def interval(numbers, heavy, level=LEVEL, **options):
    """The tool's interval for (light passing, heavy passing, light failing, heavy failing) events of weight 1 and heavy."""
    passed, weights = np.repeat([True, True, False, False], numbers), np.repeat([1.0, heavy, 1.0, heavy], numbers)
    if options:
        return efficiency.gamma_max_weight(passed, weights, level, heavy, **options)
    return efficiency.weighted(passed, weights, level, max_weight=heavy)["interval"]


def one_end_misses(events, heavy, mean, light_efficiency, limits):
    """(P(upper end below the truth), P(lower end above it)). Light events pass with light_efficiency; rare ones of weight heavy, on average
    mean of them, fail. All outcomes are summed: both ends rise with the number of light events that pass (checked on a grid), so each miss is a
    binomial tail; the numbers of rare events left out (probability 1e-9) count as misses of both ends."""
    share = mean / events
    truth = (1 - share) * light_efficiency / (1 - share + share * heavy)
    last = int(stats.binom.isf(1e-9, events, share))
    below = above = float(stats.binom.sf(last, events, share))
    for rare in range(last + 1):
        light, chance = events - rare, float(stats.binom.pmf(rare, events, share))
        ends = [limits((k, 0, light - k, rare)) for k in np.linspace(0, light, 12).astype(int).tolist()]
        if not all(a[0] <= b[0] and a[1] <= b[1] for a, b in zip(ends, ends[1:])):
            raise AssertionError(f"an end falls with the number of passing events, {rare} rare events")

        def first(condition, light=light):
            """The smallest number of passing light events for which condition holds (light + 1 without one)."""
            low, high = -1, light + 1
            while high - low > 1:
                middle = (low + high) // 2
                low, high = (low, middle) if condition(middle) else (middle, high)
            return high
        below += chance * float(stats.binom.cdf(first(lambda k: limits((k, 0, light - k, rare))[1] >= truth) - 1, light, light_efficiency))
        above += chance * float(stats.binom.sf(first(lambda k: limits((k, 0, light - k, rare))[0] > truth) - 1, light, light_efficiency))
    return below, above


def limit_by_quadrature(own, other):
    """Lower limit of the share of `own` (weights in units of the largest one): the smaller of the two quantiles that the method defines."""
    mean, shape = own.sum(), own.sum() ** 2 / (own ** 2).sum()
    y, v = other.sum(), (other ** 2).sum()
    first = stats.gamma(shape, scale=mean / shape)

    def quantile(second, shift):
        nodes = [float(second.ppf(q)) for q in (1e-14, 0.01, 0.5, 0.99, 0.9999)] + [float(second.isf(1e-14))]

        def excess(x):
            return sum(integrate.quad(lambda g: first.cdf(x / (1 - x) * (shift + g)) * second.pdf(g), a, b, epsabs=1e-12)[0]
                       for a, b in zip(nodes, nodes[1:])) - TAIL
        return optimize.brentq(excess, 1e-9, 1 - 1e-9, xtol=1e-12)
    return min(quantile(stats.gamma((y + 1) ** 2 / (v + 1), scale=(v + 1) / (y + 1)), 0.0), quantile(stats.gamma(v + 1), y - v))


class OneEndAt95(unittest.TestCase):
    CASES = ((10 ** 4, 10 ** 2.8, 5.3, 0.5), (10 ** 4, 10 ** 2.4, 5.3, 0.9))    # the worst of the registered study with 10,000 events

    def test_each_end_alone_against_exact_binomial_sums(self):
        for events, heavy, mean, light_efficiency in self.CASES:
            with self.subTest(heavy=round(heavy), light_efficiency=light_efficiency):
                got = one_end_misses(events, heavy, mean, light_efficiency, lambda numbers, w=heavy: interval(numbers, w))
                self.assertLessEqual(max(got), TAIL)
                self.assertLessEqual(sum(got), 1 - LEVEL)

    def test_negative_control_the_plain_gamma_limits(self):
        for events, heavy, mean, light_efficiency in self.CASES:
            with self.subTest(heavy=round(heavy), light_efficiency=light_efficiency):
                got = one_end_misses(events, heavy, mean, light_efficiency, lambda numbers, w=heavy: interval(numbers, w, shifted=False))
                self.assertGreater(max(got), 1.1 * TAIL)

    def test_both_ends_against_scipy_quadrature(self):
        for numbers, heavy in (((400, 3, 200, 1), 20.0), ((950, 0, 40, 2), 30.0), ((30, 5, 20, 5), 8.0)):
            with self.subTest(numbers=numbers):
                passed, failed = (np.repeat([1.0 / heavy, 1.0], pair) for pair in (numbers[:2], numbers[2:]))
                low, high = interval(numbers, heavy)
                self.assertAlmostEqual(low, limit_by_quadrature(passed, failed), delta=1e-7)
                self.assertAlmostEqual(high, 1 - limit_by_quadrature(failed, passed), delta=1e-7)

    def test_equal_weights_keep_the_exact_binomial_interval(self):
        for passing, events in ((0, 20), (7, 40), (9000, 20000)):
            want = stats.binomtest(passing, events).proportion_ci(LEVEL, "exact")
            got = interval((0, passing, 0, events - passing), 2.5)
            self.assertTrue(math.isclose(got[0], want.low, abs_tol=1e-9) and math.isclose(got[1], want.high, abs_tol=1e-9))

    def test_the_interval_never_shrinks_and_grows_with_the_level(self):
        numbers, ends = (400, 3, 200, 1), []
        plain = interval(numbers, 20.0, shifted=False)
        for level in (0.90, 0.94999, 0.95, 0.95001, 0.97):
            ends.append(interval(numbers, 20.0, level))
        self.assertTrue(all(b[0] < a[0] and b[1] > a[1] for a, b in zip(ends, ends[1:])))
        self.assertTrue(ends[2][0] < plain[0] and ends[2][1] > plain[1])


if __name__ == "__main__":
    unittest.main()
