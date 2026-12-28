"""Random numbers of the response pipeline: known-answer vectors, endpoints, consumption rules, sampling moments and exact sums (Section 15.1, S4 rows)."""
from __future__ import annotations

import math
import platform
import random
import statistics
import sys
import unittest
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from core.simulation import rng  # noqa: E402

KNOWN_ANSWERS = (  # Random123, tests/kat_vectors: philox4x32 10
    ((0, 0, 0, 0), (0, 0), (0x6627E8D5, 0xE169C58D, 0xBC57AC4C, 0x9B00DBD8)),
    ((0xFFFFFFFF,) * 4, (0xFFFFFFFF,) * 2, (0x408F276D, 0x41C83B0E, 0xA20BC7C6, 0x6D5451FD)),
    ((0x243F6A88, 0x85A308D3, 0x13198A2E, 0x03707344), (0xA4093822, 0x299F31D0), (0xD16CFE09, 0x94FDCCEB, 0x5001E420, 0x24126EA1)),
)
KEY = rng.volume_key(12345, "quanta", 0)
PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494459")


def stream(identity=7, event=1, sub_index=0):
    return rng.SubStream(KEY, event, identity, sub_index)


class Philox(unittest.TestCase):
    def test_known_answers(self):
        for counter, key, wanted in KNOWN_ANSWERS:
            self.assertEqual(rng.philox4x32_10(counter, key), wanted)


class Uniforms(unittest.TestCase):
    def test_the_extremes_stay_inside_the_interval(self):
        self.assertEqual(rng.uniforms_of((0, 0, 0, 0)), (2.0 ** -53, 2.0 ** -53))
        high = rng.uniforms_of((0xFFFFFFFF,) * 4)
        self.assertEqual(high, (1.0 - 2.0 ** -53, 1.0 - 2.0 ** -53))
        self.assertLess(high[0], 1.0)

    def test_word_order_is_high_then_low(self):
        first, second = rng.uniforms_of((0x80000000, 0, 0, 0x80000000))
        self.assertAlmostEqual(first, 0.5, places=12)
        self.assertLess(second, 1e-9)


class Keys(unittest.TestCase):
    def test_two_readouts_get_different_channel_streams(self):
        left, right = (rng.channel_key(1, name, "noise", 0) for name in ("ecal", "hcal"))
        self.assertNotEqual(left, right)
        self.assertNotEqual(rng.SubStream(left, 0, 5).group(), rng.SubStream(right, 0, 5).group())

    def test_volume_streams_do_not_depend_on_a_readout(self):
        self.assertEqual(rng.SubStream(rng.volume_key(1, "s", 0), 0, 9).poisson(50.0), rng.SubStream(rng.volume_key(1, "s", 0), 0, 9).poisson(50.0))

    def test_repeated_keys_are_reported(self):
        self.assertEqual(rng.distinct_keys([(1, 2), (3, 4), (1, 2)]), [(1, 2)])

    def test_the_event_range_is_enforced(self):
        rng.check_event_range(2 ** 32 - 1, 1)
        with self.assertRaises(rng.RngError):
            rng.check_event_range(2 ** 32 - 1, 2)


class Consumption(unittest.TestCase):
    def test_each_draw_starts_a_new_output_group(self):
        s = stream()
        s.gaussian()
        s.exponential()
        self.assertEqual(s.groups_used, 2)

    def test_a_draw_depends_only_on_those_before_it_in_its_sub_stream(self):
        a, b = stream(), stream()
        a.poisson(4.0)
        b.gaussian()
        self.assertEqual(a.exponential(), b.exponential())
        self.assertEqual(stream(identity=3).gaussian(), stream(identity=3).gaussian())

    def test_sub_index_and_exhaustion_are_refused(self):
        with self.assertRaises(rng.RngError):
            stream(sub_index=2 ** 16)
        s = stream()
        s.groups_used = 2 ** 16
        with self.assertRaises(rng.RngError):
            s.group()


def draws(method, count, *arguments):
    return [getattr(rng.SubStream(KEY, at, 11), method)(*arguments) for at in range(count)]


class Moments(unittest.TestCase):
    def close(self, values, mean, variance):
        count = len(values)
        self.assertLess(abs(statistics.fmean(values) - mean), 5 * math.sqrt(variance / count))
        self.assertLess(abs(statistics.pvariance(values) / variance - 1), 0.05)

    def test_gaussian_and_exponential(self):
        self.close(draws("gaussian", 20000, 3.0, 2.0), 3.0, 4.0)
        self.close(draws("exponential", 20000), 1.0, 1.0)

    def test_poisson_on_both_sides_of_the_switch(self):
        for mean in (0.5, 7.0, 29.5, 30.0, 400.0):
            self.close(draws("poisson", 20000, mean), mean, mean)

    def test_binomial_on_both_sides_of_the_switch(self):
        for trials, p in ((20, 0.3), (100, 0.29), (200, 0.25), (1000, 0.5), (5000, 0.9), (100000, 0.001)):
            self.close(draws("binomial", 20000, trials, p), trials * p, trials * p * (1 - p))

    def test_gamma(self):
        self.close(draws("gamma", 20000, 4.0), 4.0, 4.0)

    def test_multinomial_conserves_its_trials(self):
        for at in range(200):
            self.assertEqual(sum(rng.SubStream(KEY, at, 2).multinomial(1000, [0.1, 0.25, 0.05])), 1000)


def fused_log_gamma(x: float) -> float:
    """log_gamma for x >= 5 with its last multiply-add rounded once, as clang compiles CPython's m_lgamma on macOS arm64."""
    numerator = denominator = 0.0
    for above, below in rng.LANCZOS_TERMS:
        numerator, denominator = numerator / x + above, denominator / x + below
    first = math.log(numerator / denominator) - rng.LANCZOS_G
    return float(Fraction(x - 0.5) * Fraction(math.log(x + rng.LANCZOS_G - 0.5) - 1.0) + Fraction(first))


class LogGamma(unittest.TestCase):
    # run seed, replica, event, identity of the sensor streams of g4sim_digi fuzz seed 3417218870; the count of g4sim_digi, and the count that
    # macOS arm64 Python gave through its fused math.lgamma (CI, 2026-12-24)
    DARK_COUNTS = ((1898696127, 3, 1, 3, 450360028509164, 450359973562532), (1378529153, 0, 2, 2, 450359968169994, 450359939453314),
                   (1378529153, 0, 2, 4, 450360019642439, 450359940737744), (1378529153, 0, 2, 5, 450359915876092, 450359946934708))

    # the same on three streams (event numbers) of run seed 7 at the largest mean that is drawn, 1e12
    AT_THE_LIMIT = ((3597, 1000000717515, 999998553913), (4358, 999999531299, 1000000617373), (9846, 1000000496096, 1000000101990))

    def dark_count(self, run_seed, replica, event, identity):
        """The sampler itself: poisson() refuses this mean since the limit POISSON_MEAN_LIMIT."""
        return rng._poisson_ptrs(rng.SubStream(rng.channel_key(run_seed, "bar", "sensor", replica), event, identity), 0.05 * 2 ** 53)

    def limit_count(self, event):
        return rng.SubStream(rng.channel_key(7, "bar", "sensor", 0), event, 0).poisson(1e12)

    def test_large_poisson_draws_do_not_depend_on_the_hosts_lgamma(self):
        for *stream, count, _ in self.DARK_COUNTS:
            with mock.patch.object(math, "lgamma", side_effect=AssertionError("the host's lgamma was used")):
                self.assertEqual(self.dark_count(*stream), count)
        for event, count, _ in self.AT_THE_LIMIT:
            with mock.patch.object(math, "lgamma", side_effect=AssertionError("the host's lgamma was used")):
                self.assertEqual(self.limit_count(event), count)

    def test_a_fused_lgamma_gives_the_recorded_macos_counts(self):
        """The mechanism: one fused multiply-add in log Gamma changes the acceptance at a mean of 4.5e14."""
        for *stream, _, fused in self.DARK_COUNTS:
            with mock.patch.object(rng, "log_gamma", fused_log_gamma):
                self.assertEqual(self.dark_count(*stream), fused)
        for event, _, fused in self.AT_THE_LIMIT:
            with mock.patch.object(rng, "log_gamma", fused_log_gamma):
                self.assertEqual(self.limit_count(event), fused)

    def test_values_and_domain(self):
        self.assertEqual((rng.log_gamma(1.0), rng.log_gamma(2.0)), (0.0, 0.0))
        for x in (1.5, 3.0, 4.999, 5.0, 31.0, 171.0):
            self.assertLess(abs(rng.log_gamma(x) - math.log(math.gamma(x))), 1e-14 * max(1.0, abs(math.log(math.gamma(x)))))
        for x in (0.5, 0.0, -1.5, math.inf, math.nan):
            with self.assertRaises(rng.RngError) as caught:
                rng.log_gamma(x)
            self.assertEqual(caught.exception.code, "lgamma-argument")
        with self.assertRaises(OverflowError):  # as math.lgamma
            rng.log_gamma(1e306)

    @unittest.skipUnless((platform.system(), platform.machine()) == ("Linux", "x86_64"), "other hosts may fuse CPython's m_lgamma")
    def test_equals_the_unfused_math_lgamma_bit_for_bit(self):
        chooser = random.Random(3417218870)
        values = [float(x) for x in range(1, 3000)] + [float(math.floor(10 ** chooser.uniform(0, 305))) for _ in range(20000)]
        self.assertEqual([x for x in values if rng.log_gamma(x) != math.lgamma(x)], [])


class LargePoissonMeans(unittest.TestCase):
    """Every mean that is drawn gives a Poisson distribution. The acceptance test of PTRS subtracts terms of size mean ln(mean); from 1e14 on
    rounding decides it, and the variance becomes too large (1.21 times the mean at 4.5e14, 1.57 at 1e18)."""
    MEANS = (1e6, 1e10, 1e12, 0.05 * 2 ** 53, 1e16, 1e18)
    DRAWS, BINS = 20000, 20

    def counts(self, mean: float, draw=None) -> list | None:
        """Seeded draws, or None when the mean is refused."""
        try:
            return [(draw or rng.SubStream.poisson)(rng.SubStream(KEY, at, 5), mean) for at in range(self.DRAWS)]
        except rng.RngError as err:
            if err.code != "poisson-mean-limit":
                raise
            return None

    def variance_error(self, counts: list, mean: float) -> float:
        """Sample variance over the variance SymPy derives for a Poisson variable, minus 1, in standard errors sqrt(2/n)."""
        try:
            from sympy import Rational, Symbol, stats
        except ImportError:
            self.skipTest("needs sympy")
        rate = Symbol("rate", positive=True)
        expected = float(stats.variance(stats.Poisson("K", rate)).subs(rate, Rational(mean)))
        centred = [float(count - Fraction(mean)) for count in counts]
        return (statistics.pvariance(centred) / expected - 1.0) / math.sqrt(2 / len(counts))

    def distribution_p_value(self, counts: list, mean: float) -> float:
        """Pearson's test of scipy's Poisson distribution function at the draws, in equal bins; scipy uses no log Gamma of this module."""
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("needs scipy")
        filled = [0] * self.BINS
        for value in stats.poisson.cdf([float(count) for count in counts], mean):
            filled[min(int(value * self.BINS), self.BINS - 1)] += 1
        return float(stats.chisquare(filled).pvalue)

    def test_the_variance_is_that_of_a_poisson_variable_wherever_a_draw_is_made(self):
        for mean in self.MEANS:
            with self.subTest(mean=mean):
                counts = self.counts(mean)
                if counts is not None:
                    self.assertLess(abs(self.variance_error(counts, mean)), 5.0)

    def test_draws_follow_the_distribution_function_of_scipy(self):
        for mean in self.MEANS:
            with self.subTest(mean=mean):
                counts = self.counts(mean)
                if counts is not None:
                    self.assertGreater(self.distribution_p_value(counts, mean), 1e-6)

    def test_both_checks_reject_the_sampler_above_the_limit(self):
        """Negative control: the draws made before the limit existed. At 4.5e14 only the variance is far enough off for 20,000 draws."""
        for mean in (0.05 * 2 ** 53, 1e16, 1e18):
            with self.subTest(mean=mean):
                counts = self.counts(mean, rng._poisson_ptrs)
                self.assertGreater(self.variance_error(counts, mean), 5.0)
                if mean >= 1e16:
                    self.assertLess(self.distribution_p_value(counts, mean), 1e-6)

    def test_the_limit(self):
        self.assertEqual(rng.POISSON_MEAN_LIMIT, 1e12)
        self.assertIsInstance(rng.SubStream(KEY, 1, 5).poisson(1e12), int)
        for mean in (math.nextafter(1e12, math.inf), 0.05 * 2 ** 53, 1e18, 1e300):
            stream = rng.SubStream(KEY, 1, 5)
            with self.assertRaises(rng.RngError) as caught:
                stream.poisson(mean)
            self.assertEqual((caught.exception.code, stream.groups_used), ("poisson-mean-limit", 0))
            self.assertIn("1e+12", str(caught.exception))
            printed = float(str(caught.exception).split("Poisson mean of ")[1].split()[0])     # not "1e+12 is above 1e+12"
            self.assertGreater(printed, 1e12)
        for mean in (math.inf, math.nan, -1.0):
            with self.assertRaises(rng.RngError) as caught:
                rng.SubStream(KEY, 1, 5).poisson(mean)
            self.assertEqual(caught.exception.code, "poisson-mean")

    def test_rounding_in_the_acceptance_test_stays_small_up_to_the_limit(self):
        """The log of the acceptance probability against exact arithmetic (Decimal), 6 sigma around the mean: below 0.025 at the limit."""
        def exact(count, mean):
            with localcontext() as context:
                context.prec = 60
                x = Decimal(count) + 1  # Stirling's series of log Gamma(x); the first term left out is below 1e-60 at x of 1e12
                series = (x - Decimal("0.5")) * x.ln() - x + (2 * PI).ln() / 2 + 1 / (12 * x) - 1 / (360 * x ** 3) + 1 / (1260 * x ** 5)
                return -Decimal(mean) + count * Decimal(mean).ln() - series
        worst = {}
        chooser = random.Random(8)
        for top in (1e12, 4.5e14):
            errors = []
            for _ in range(300):
                mean = top * chooser.uniform(0.5, 1.0)
                count = math.floor(mean + chooser.uniform(-6, 6) * math.sqrt(mean))
                computed = -mean + count * math.log(mean) - rng.log_gamma(count + 1.0)  # as in _poisson_ptrs
                errors.append(abs(float(Decimal(computed) - exact(count, mean))))
            worst[top] = max(errors)
        self.assertLess(worst[1e12], 8 * 1e12 * math.log(1e12) * 2.0 ** -53)
        self.assertGreater(worst[4.5e14], 1.0)  # why the limit exists


class Sums(unittest.TestCase):
    def test_the_vector_of_section_ten_two(self):
        self.assertEqual(rng.exact_sum([2.0 ** 53, 1.0, 2.0 ** -80]), 9007199254740994.0)

    def test_merging_partial_sums_keeps_one_rounding(self):
        chunks = [rng.partial_sums([2.0 ** 53, 1.0]), rng.partial_sums([2.0 ** -80])]
        self.assertEqual(rng.merge_partial_sums(chunks), 9007199254740994.0)

    def test_rounding_each_chunk_first_gives_the_wrong_answer(self):
        rounded = [math.fsum([2.0 ** 53, 1.0]), math.fsum([2.0 ** -80])]
        self.assertEqual(sum(rounded), 9007199254740992.0)

    def test_sums_agree_with_cpython(self):
        values = [(-1.0) ** at * 10.0 ** (at % 30 - 15) / (at + 1) for at in range(2000)]
        self.assertEqual(rng.exact_sum(values), math.fsum(values))
        self.assertEqual(rng.merge_partial_sums([rng.partial_sums(values[:700]), rng.partial_sums(values[700:])]), math.fsum(values))

    def test_summands_out_of_range_are_refused(self):
        for bad in (1e300, float("inf"), float("nan")):
            with self.assertRaises(rng.RngError):
                rng.exact_sum([1.0, bad])


if __name__ == "__main__":
    unittest.main()
