"""WP-D: the numbers and formulas of the weighted-efficiency paragraphs (histograms-efficiencies.md) and of the section
"Non-collider weights" (weights-normalization.md) are recomputed here by a route other than the one they came from."""
import importlib.util
import json
import math
import random
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
REFS = ROOT / 'skills' / 'hep-measurement' / 'references'
STUDY = ROOT / 'docs' / 'dev' / 'hep-measurement' / 'studies' / 'wp-d' / 'coverage_result.json'


def reference(name):
    return ' '.join((REFS / name).read_text(encoding='utf-8').split())


def midpoint(function, low, high, steps=20000):
    """Midpoint sum in log(x): an integral of function(x) dx."""
    width = math.log(high / low) / steps
    nodes = (low * math.exp((i + 0.5) * width) for i in range(steps))
    return sum(function(x) * x for x in nodes) * width


def exact_mean_estimate(n_events, weights, successes, share):
    """E[estimator] for an event property with two values: exact binomial sum over how many events have the first."""
    total = 0.0
    for first in range(n_events + 1):
        chance = math.comb(n_events, first) * share ** first * (1 - share) ** (n_events - first)
        sums = (first * weights[0], (n_events - first) * weights[1])
        total += chance * (sums[0] * successes[0] + sums[1] * successes[1]) / sum(sums)
    return total


def first_order_bias(n_events, weights, successes, share):
    """-E[w^2 (p - target)] / (n E[w]^2), as the reference states it."""
    def mean(values):
        return share * values[0] + (1 - share) * values[1]
    weight_mean = mean(weights)
    target = mean([w * p for w, p in zip(weights, successes)]) / weight_mean
    moment = mean([w * w * (p - target) for w, p in zip(weights, successes)])
    return target, -moment / (n_events * weight_mean ** 2)


class WeightedEfficiencyBias(unittest.TestCase):
    def test_no_bias_when_the_efficiency_is_the_same_for_all_weights(self):
        for n_events in (1, 5, 50):
            self.assertAlmostEqual(exact_mean_estimate(n_events, (2.0, 7.0), (0.3, 0.3), 0.4), 0.3, places=12)

    def test_first_order_bias_is_the_large_sample_limit_of_the_exact_bias(self):
        weights, successes, share = (2.0, 7.0), (0.2, 0.8), 0.6
        for n_events, tolerance in ((100, 0.05), (1000, 0.005)):
            target, expected = first_order_bias(n_events, weights, successes, share)
            exact = exact_mean_estimate(n_events, weights, successes, share) - target
            self.assertLess(abs(exact / expected - 1), tolerance)

    def test_quoted_example_of_the_paper(self):
        # x uniform in [0, 1], w = x^3, p = x: moments E[x^k] = 1/(k + 1)
        target = (1 / 5) / (1 / 4)
        coefficient = -((1 / 8) - target * (1 / 7)) / (1 / 4) ** 2
        self.assertAlmostEqual(target, 0.8)
        page = reference('histograms-efficiencies.md')
        self.assertIn(f'the target is {target:.2f} and the bias {coefficient:.2f}/n', page)

    def test_quoted_study_numbers(self):
        """Every coverage quoted as `s = S, ε = E, n = N: W and B` is the recorded one."""
        rows = json.loads(STUDY.read_text(encoding='utf-8'))['coverage']
        page = reference('histograms-efficiencies.md')
        quoted = re.findall(r's = ([\d.]+), ε = ([\d.]+), n = (\d+): (0\.\d\d) and (0\.\d\d)', page)
        self.assertEqual(len(quoted), 4)
        for spread, efficiency, events, direct, boot in quoted:
            row = [r for r in rows if r['part'] == 'A' and r['spread'] == float(spread)
                   and r['efficiency'] == float(efficiency) and r['events'] == int(events)][0]
            self.assertAlmostEqual(row['weighted']['coverage'], float(direct), delta=0.00501)
            self.assertAlmostEqual(row['weighted-bootstrap']['coverage'], float(boot), delta=0.00501)


@unittest.skipUnless(importlib.util.find_spec('numpy') and importlib.util.find_spec('scipy'), 'needs NumPy and SciPy')
class ToolVariance(unittest.TestCase):
    def test_tool_variance_follows_the_outcome_and_the_kish_count_does_not(self):
        import numpy as np
        source = ROOT / 'skills' / 'hep-statistics' / 'scripts' / 'efficiency.py'
        spec = importlib.util.spec_from_file_location('efficiency_for_weights', source)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        passed = np.array([True] * 6 + [False] * 4)
        weights = np.array([1.0] * 6 + [5.0] * 4)
        summary = tool.weighted_summary(passed, weights)
        estimate = 6 / 26
        event_sum = 6 * (1 - estimate) ** 2 + 4 * 25 * estimate ** 2
        self.assertAlmostEqual(summary['sigma_normal'] ** 2, event_sum / 26 ** 2, places=12)
        kish = estimate * (1 - estimate) / summary['n_eff_kish']
        self.assertGreater(kish / summary['sigma_normal'] ** 2, 2)


class NonColliderWeights(unittest.TestCase):
    page = reference('weights-normalization.md')

    def test_worked_example(self):
        def generated(x):
            return 1 / (x * math.log(100))

        def target(x):
            return x ** -2.7

        def effective(low, high):
            first = midpoint(target, low, high)
            return 1e6 * first ** 2 / midpoint(lambda x: target(x) ** 2 / generated(x), low, high)
        in_bin = 1e6 * midpoint(generated, 50, 100)
        self.assertAlmostEqual(in_bin, 1.505e5, delta=50)
        self.assertAlmostEqual(effective(50, 100), 1.352e5, delta=50)
        self.assertAlmostEqual(effective(50, 100) / in_bin, 0.90, delta=0.005)
        self.assertAlmostEqual(effective(1, 100), 2.55e5, delta=500)
        self.assertAlmostEqual(1e6 * midpoint(target, 50, 100) / midpoint(target, 1, 100), 896, delta=0.5)
        for number in ('1.505e5', '1.352e5 (90%)', 'hold 896', '2.55e5 (26%)', 'factor 2500', '3.2 inside'):
            self.assertIn(number, self.page)
        self.assertAlmostEqual(100 ** 1.7 / 2500, 1, delta=0.01)
        self.assertAlmostEqual(2 ** 1.7, 3.2, delta=0.05)

    def test_samples_with_overlapping_ranges_count_the_overlap_once(self):
        """Two generated samples, 1/x on [1, 10] and on [3, 100]: the summed density gives the target integral."""
        self.assertIn('use `sum_i N_i g_i(x_true)` in place of `N_gen g(x_true)`', self.page)
        rng = random.Random(20261224)
        ranges, n_each = ((1.0, 10.0), (3.0, 100.0)), 20000

        def density(x, low, high):
            return 1 / (x * math.log(high / low)) if low <= x <= high else 0.0
        combined, separate = [], []
        for low, high in ranges:
            for _ in range(n_each):
                x = low * (high / low) ** rng.random()
                if 2 <= x <= 20:
                    combined.append(x ** -2.7 / sum(n_each * density(x, *edges) for edges in ranges))
                    separate.append(x ** -2.7 / (n_each * density(x, low, high)))
        truth = midpoint(lambda x: x ** -2.7, 2, 20)
        error = math.sqrt(sum(w * w for w in combined))
        self.assertLess(abs(sum(combined) - truth), 4 * error)
        self.assertGreater(sum(separate) - truth, 20 * error)  # each sample normalized alone counts the overlap twice

    def test_weight_set_by_the_outcome(self):
        true_efficiency, factor = 0.80, 0.90
        both_sums = factor * true_efficiency / (factor * true_efficiency + 1 - true_efficiency)
        self.assertAlmostEqual(factor * true_efficiency, 0.72)
        self.assertAlmostEqual(both_sums, 0.783, delta=5e-4)
        self.assertIn('0.72/0.92 = 0.783', self.page)
        # inverse recording probability: failing events kept once in d and weighted by d give the true efficiency back
        prescale, n_events = 50, 1.0e6
        passing, failing = true_efficiency * n_events, (1 - true_efficiency) * n_events / prescale
        self.assertAlmostEqual(passing / (passing + prescale * failing), true_efficiency)


if __name__ == '__main__':
    unittest.main()
