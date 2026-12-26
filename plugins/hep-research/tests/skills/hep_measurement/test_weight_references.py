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
STUDY = ROOT / 'docs' / 'dev' / 'hep-measurement' / 'studies' / 'weighted-efficiency' / 'coverage_result.json'


def reference(name):
    return ' '.join((REFS / name).read_text(encoding='utf-8').split())


def printed_formula(page, pattern):
    """The one formula of the page that matches, as Python: `^` is a power, a space between factors a product."""
    found = re.findall(pattern, page)
    if len(found) != 1:
        raise AssertionError(f'{len(found)} matches of {pattern}')
    source = found[0].replace('^', '**').replace('E[', 'E(lambda w, p: ').replace(']', ')')
    return re.sub(r'(?<=[\w)]) (?=(?!lambda|w, p)[\w(])', ' * ', source)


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

    def test_printed_bias_formula(self):
        """The formula as printed, evaluated, is the exact bias for large n, and the words agree with the exact sums."""
        page = reference('histograms-efficiencies.md')
        source = printed_formula(page, r'To first order in 1/n it is `([^`]+)`')
        weights, successes, share, n_events = (2.0, 7.0), (0.2, 0.8), 0.6, 1000

        def expectation(function):
            return share * function(weights[0], successes[0]) + (1 - share) * function(weights[1], successes[1])
        printed = eval(source, {'__builtins__': {}, 'E': expectation, 'n': n_events})
        target = expectation(lambda w, p: w * p) / expectation(lambda w, p: w)
        exact = exact_mean_estimate(n_events, weights, successes, share) - target
        self.assertLess(abs(printed / exact - 1), 0.005)
        self.assertIn('independent of passing, the ratio is unbiased at any sample size', page)
        self.assertIn('the same x, the ratio is biased in finite samples and unbiased only for large n', page)

    def test_quoted_example_of_the_paper(self):
        # x uniform in [0, 1], w = x^3, p = x: moments E[x^k] = 1/(k + 1)
        target = (1 / 5) / (1 / 4)
        coefficient = -((1 / 8) - target * (1 / 7)) / (1 / 4) ** 2
        self.assertAlmostEqual(target, 0.8)
        page = reference('histograms-efficiencies.md')
        self.assertIn(f'the target is {target:.2f} and the bias {coefficient:.2f}/n', page)

    def test_quoted_study_numbers(self):
        """The table and the numbers of the text are those of the result file of the registered study."""
        result = json.loads(STUDY.read_text(encoding='utf-8'))
        self.assertTrue(result['registered_run'])
        self.assertEqual(set(result['criteria'].values()), {'passed'})
        points = result['points']
        by_case = {(p['name'], p['events']): p for p in points}
        page = reference('histograms-efficiencies.md')
        printed = re.findall(r'\| ([^|]+) \| (\d+) \| (0\.\d\d) \| (0\.\d\d) \| (\d+)% \|', page)
        self.assertEqual(len(printed), 11)
        for name, events, direct, boot, warned in printed:
            row = by_case[name, int(events)]
            self.assertEqual((direct, boot), tuple(f"{row[op][0]['coverage']:.2f}"
                                                   for op in ('weighted', 'weighted-bootstrap')), name)
            self.assertEqual(int(warned), round(100 * row['warned_share']), name)
        for i, floor in enumerate((0.653, 0.92)):
            plain = [p['weighted'][i]['coverage'] for p in points if p['group'] in ('wp-d', 'correlated')]
            quiet = [p['weighted-bootstrap'][i]['coverage'] for p in points if p['warned_share'] <= 0.1]
            self.assertEqual((len(plain), len(quiet)), (96, 67))
            self.assertGreater(min(plain + quiet), floor)
        large = [p for p in points if p['group'] == 'large']
        lowest = [min(p['weighted'][i]['coverage'] for p in large) for i in (0, 1)]
        self.assertIn(f'fell to {lowest[0]:.2f}, and at a nominal 0.95 to {lowest[1]:.2f}', ' '.join(page.split()))
        low = [p for p in large if any(p['weighted'][i]['coverage'] < f for i, f in enumerate((0.6527, 0.92)))]
        self.assertIn(f"up to {round(100 * max(1 - p['warned_share'] for p in low))}% of such toys", page)
        self.assertIn(f"down to {min(p['weighted-bootstrap'][0]['coverage'] for p in points):.2f}.", page)

    def test_tefficiency_conditions(self):
        """The conditions of the developer's reply; the wording is pinned, since they cannot be computed here."""
        page = reference('histograms-efficiencies.md')
        for words in ('Its weighted mode is an approximation.', 'large statistics, a spread of the weights that is not '
                      'too large, and weights uncorrelated with the binomial process',
                      'only the normal approximation and the Bayesian intervals exist',
                      "the Bayesian one uses Kish's count"):
            self.assertIn(words, page)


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

    def test_printed_density_ratio(self):
        """The printed weight turns a sample of the density g into the mean of the target density t."""
        source = printed_formula(self.page, r'represent a target density `t\(x\)` with the weight `w = ([^`]+)`')
        names = {'__builtins__': {}, 'g': lambda x: 1 / (x * math.log(10)), 't': lambda x: x ** -2 / 0.9}
        mean = midpoint(lambda x: names['g'](x) * eval(source, dict(names, x_true=x)) * x, 1, 10)
        self.assertAlmostEqual(mean, math.log(10) / 0.9, places=6)

    def test_printed_flux_normalization(self):
        """Isotropic flux through a plane, tracks within 30 degrees: the sum of the printed weights is the count
        pi sin^2(30 deg) S T times the integral of the flux."""
        source = printed_formula(self.page, r'flux `Phi\(x\)`, `w = ([^`]+)`')
        rng = random.Random(4)
        area, live_time, n_generated = 2.0, 500.0, 40000
        names = {'__builtins__': {}, 'Phi': lambda x: 3 * x ** -2.7, 'g': lambda x: 1 / (x * math.log(100)),
                 'G_gen': math.pi * area, 'T': live_time, 'N_gen': n_generated}
        selected = []
        for _ in range(n_generated):
            x_true, sine_squared = 100 ** rng.random(), rng.random()  # cosine law: sin^2(theta) is uniform
            if sine_squared < 0.25:
                selected.append(eval(source, dict(names, x_true=x_true)))
        expected = math.pi * 0.25 * area * live_time * 3 * (1 - 100 ** -1.7) / 1.7
        self.assertLess(abs(sum(selected) - expected), 4 * math.sqrt(sum(w * w for w in selected)))
        self.assertIn('The angular law of the generation must be that of the flux.', self.page)
        self.assertIn('multiply w by its interaction probability: the cross section times', self.page)

    def test_printed_beam_normalization(self):
        source = printed_formula(self.page, r'number of beam particles, `w = ([^`]+)`')
        names = {'__builtins__': {}, 'N_beam': 700.0, 'N_gen': 50.0, 't': lambda x: x ** -2 / 0.9,
                 'g': lambda x: 1 / (x * math.log(10))}
        total = 50.0 * midpoint(lambda x: names['g'](x) * eval(source, dict(names, x_true=x)), 1, 10)
        self.assertAlmostEqual(total, 700.0, places=4)
        self.assertIn('with `t` normalized to 1 like `g`. Count N_beam and N_gen at the same place', self.page)

    def test_prescale_enters_once(self):
        rate, prescales, exposures = 0.5, (10, 40), (3.0e4, 8.0e4)
        counts = [rate * exposure / prescale for exposure, prescale in zip(exposures, prescales)]
        by_weight = sum(n * d for n, d in zip(counts, prescales)) / sum(exposures)
        by_exposure = sum(counts) / sum(e / d for e, d in zip(exposures, prescales))
        self.assertAlmostEqual(by_weight, rate)
        self.assertAlmostEqual(by_exposure, rate)
        self.assertIn('Use one of two ways, never both: weight each event by the prescale of its trigger', self.page)
        self.assertIn('keep unit weights and divide the exposure of that trigger by the prescale', self.page)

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
        self.assertIn('0.72/0.92 = 0.783 instead of 0.72', self.page)
        self.assertIn('must not enter the denominator', self.page)
        # the pair of weights as printed: total kept, ratio equal to the corrected efficiency
        source = printed_formula(self.page, r'SF for passing and `([^`]+)` for failing')
        failing_weight = eval(source, {'__builtins__': {}, 'SF': factor, 'eps': true_efficiency})
        passed_sum, failed_sum = factor * true_efficiency, failing_weight * (1 - true_efficiency)
        self.assertAlmostEqual(passed_sum + failed_sum, 1.0)
        self.assertAlmostEqual(passed_sum / (passed_sum + failed_sum), 0.72)
        self.assertIn(f'the failing weight is {failing_weight:.1f} and the weighted ratio is 0.72', self.page)
        # inverse recording probability: failing events kept once in d and weighted by d give the true efficiency back
        prescale, n_events = 50, 1.0e6
        passing, failing = true_efficiency * n_events, (1 - true_efficiency) * n_events / prescale
        self.assertAlmostEqual(passing / (passing + prescale * failing), true_efficiency)


if __name__ == '__main__':
    unittest.main()
