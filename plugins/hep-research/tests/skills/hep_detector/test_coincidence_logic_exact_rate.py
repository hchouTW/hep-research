"""coincidence_logic.py, fast tier: the exact pulse-overlap rate against all gate states, and what the simulation says beside it: rare
channels with long gates, agreement and disagreement, and runs that are too large. Helpers and references: test_coincidence_logic.py. All
inputs are SYNTHETIC."""
import itertools
import math
import unittest
from unittest import mock

import numpy as np
from scipy import stats

from tests.skills.hep_detector.test_coincidence_logic import FIRST, PULSE, accidental_report, reference, tool


def overlap_rate_by_states(rates, widths, k):
    """Pulse-overlap rate from all 2^n states of the gates: rate of leaving a state with k - 1 raised gates by a hit in a lowered one."""
    total = 0.0
    up = [-math.expm1(-r * w) for r, w in zip(rates, widths)]
    for state in itertools.product((0, 1), repeat=len(rates)):
        if sum(state) == k - 1:
            total += math.prod(u if s else 1 - u for u, s in zip(up, state)) * sum(r for r, s in zip(rates, state) if not s)
    return total


class ExactOverlapRate(unittest.TestCase):
    RARE = ([1000.0, 1.0, 4e-6], [1e-5, 1e-5, 4.5], 2)  # a rare channel with a long gate carries half of the coincidences

    def test_against_all_gate_states(self):
        generator = np.random.default_rng(84)
        for _ in range(100):
            n = int(generator.integers(2, 9))
            k = int(generator.integers(2, n + 1))
            rates = 10 ** generator.uniform(-3, 6, n)
            widths = 10 ** generator.uniform(-3, 1, n) / rates
            self.assertAlmostEqual(tool.exact_overlap_rate(rates, widths, k) / overlap_rate_by_states(rates, widths, k), 1, delta=1e-11)
        self.assertAlmostEqual(tool.exact_overlap_rate(np.full(500, 1.0), np.full(500, 1e-6), 3) / (math.comb(500, 3) * 3e-12), 1, delta=1e-3)

    def test_rare_channel_with_a_long_gate(self):
        """found in review: the simulation gave 0.020 Hz with 3 % stated, or an upper limit 160 times below the rate"""
        for (rates, widths, k), rate in ((self.RARE, 0.0376886), (([1000.0, 1e-5], [1.1e-5, 1.0], 2), 0.00989066), (([1e3, 1e-3, 1e-3], [1e-5, 2.0, 2.0], 3), 0.00395233)):
            with self.subTest(rates=rates):
                code, out = accidental_report(rates, widths, k, PULSE, "--hits", "2e6")
                self.assertEqual((code, out["treatment"], out["simulation"]["agrees_with_exact"], out["simulation"]["upper_limit_95_hz"]), (0, "exact", None, None))
                self.assertAlmostEqual(out["rate_hz"] / rate, 1, delta=1e-5)
                self.assertAlmostEqual(out["rate_hz"] / overlap_rate_by_states(rates, widths, k), 1, delta=1e-12)
                self.assertTrue(set(out["simulation"]["undersampled_channels"]) & {1, 2})
                self.assertTrue(any("does not test the exact rate" in w for w in out["warnings"]))

    def test_first_hit_names_rare_channels(self):
        """each hit serves one coincidence at most: the rare channel adds at most its own 4e-6 Hz here, and is named where it could matter"""
        rates, widths, k = self.RARE
        out = accidental_report(rates, widths, k, FIRST, "--hits", "2e6")[1]
        self.assertEqual(out["simulation"]["undersampled_channels"], [])
        code, out = accidental_report([1000.0, 1e-5], [1.1e-5, 1.0], 2, FIRST, "--hits", "2e6")
        self.assertEqual((code, out["simulation"]["undersampled_channels"]), (3, [1]))
        self.assertGreater(out["simulation"]["upper_limit_95_hz"], 1e-5)  # the rate cannot exceed that of the rare channel
        self.assertTrue(any("channels [1]" in w for w in out["warnings"]))
        found = tool.simulate_accidentals(np.array([100.0, 0.01]), np.array([1e-4, 1.0]), 2, FIRST, seed=85, hits=4_000_000)
        self.assertLess(abs(found["rate_hz"] / 0.01 - 1), 4 * found["relative_uncertainty"])  # every rare hit, once

    def test_automatic_run_is_lengthened_for_a_rare_channel(self):
        rates, widths = np.array([100.0, 0.01]), np.array([1e-3, 1.0])
        out = tool.simulate_accidentals(rates, widths, 2, PULSE, seed=86, target_relative_error=0.2)
        self.assertGreaterEqual(out["mean_hits"] * 0.01 / 100.01, 5 * tool.MIN_CHANNEL_HITS * 0.999)
        self.assertEqual(out["undersampled_channels"], [])

    def test_mixtures_of_rates_and_widths(self):
        """rates over 8 and widths over 9 decades: the simulation confirms the exact rate or says that it cannot"""
        generator = np.random.default_rng(87)
        answers = {True: 0, None: 0, False: 0}
        for seed in range(40):
            n = int(generator.integers(2, 6))
            k = int(generator.integers(2, n + 1))
            rates = 10 ** generator.uniform(-3, 5, n)
            widths = np.minimum(10 ** generator.uniform(-8, 1, n), 3 / rates)
            exact = tool.exact_overlap_rate(rates, widths, k)
            try:
                found = tool.simulate_accidentals(rates, widths, k, PULSE, seed=seed, hits=500_000)
            except tool.Refusal:
                continue
            tool.compare_with_exact(found, exact)
            answers[found["agrees_with_exact"]] += 1
        self.assertEqual(answers[False], 0)
        self.assertGreater(answers[True], 8)

    def test_a_rare_long_gate_gives_no_answer_whether_it_came_up_or_not(self):
        """found in review: 0.12 gates expected in the run. If one came up, the scatter was large, the channel counted as sampled, and the
        right exact rate was declared wrong (or confirmed)"""
        rates, widths = np.array([1000.0, 1.0, 1.2e-4]), np.array([1.1e-5, 1e-6, 0.1])
        exact, found = tool.exact_overlap_rate(rates, widths, 2), []
        for seed in range(30):
            run = tool.simulate_accidentals(rates, widths, 2, PULSE, seed=seed, hits=1_000_000)
            tool.compare_with_exact(run, exact)
            self.assertEqual((run["agrees_with_exact"], run["undersampled_channels"]), (None, [2]))
            found.append(run["rate_hz"] / exact)
        self.assertGreater(np.count_nonzero(np.array(found) > 3), 0)  # runs in which the gate came up

    def test_the_answer_is_right_where_every_gate_is_sampled(self):
        """from 20 expected long gates on: the runs confirm the exact rate, and a rate twice as high is not confirmed at 200 gates"""
        for rare, factor, answer in ((0.021, 1.0, True), (0.2, 1.0, True), (0.2, 2.0, False)):
            rates, widths = np.array([1000.0, 1.0, rare]), np.array([1.1e-5, 1e-6, 0.03])
            exact, answers = tool.exact_overlap_rate(rates, widths, 2), []
            for seed in range(15 if factor == 1 else 5):
                run = tool.simulate_accidentals(rates, widths, 2, PULSE, seed=seed, hits=1_000_000)
                tool.compare_with_exact(run, factor * exact)
                answers.append(run["agrees_with_exact"])
            self.assertEqual(answers, [answer] * len(answers), (rare, factor))

    def test_disagreement_is_flagged(self):
        exact = tool.exact_overlap_rate
        rates, widths = reference.equal_channels(8, 0.1)
        with mock.patch.object(tool, "exact_overlap_rate", lambda *a: 1.2 * exact(*a)):
            code, out = accidental_report(rates, widths, 2, PULSE, "--hits", "2e6")
        self.assertEqual((code, out["ok"], out["simulation"]["agrees_with_exact"]), (3, False, False))
        self.assertTrue(any("disagrees with the exact rate" in w for w in out["warnings"]))

    def test_too_busy_for_the_simulation(self):
        """a valid input: the exact rate is given, and the reason why nothing was simulated is the cost"""
        code, out = accidental_report([1e6, 1.0], [2e-8, 1e-2], 2, PULSE)
        self.assertEqual((code, out["treatment"], out["simulation"], out["switched_to_simulation"]), (0, "exact", None, False))
        self.assertAlmostEqual(out["rate_hz"], 9753.159, places=2)
        self.assertIn("limits only the simulation", out["simulation_not_run"])
        code, out = accidental_report([1e3] * 3, [5e-3] * 3, 2, PULSE, "--hits", "1e5")
        self.assertAlmostEqual(out["exact"]["share_of_time_condition_met"], stats.binom.sf(1, 3, -math.expm1(-5.0)), places=12)
        self.assertTrue(any("gates are up for" in w for w in out["warnings"]))
        code, out = accidental_report([1e6, 1.0], [2e-8, 1e-2], 2, FIRST)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertIn("This tool has no exact rate for this convention", out["error"])  # for k = 2 there is one: a true reason


if __name__ == "__main__":
    unittest.main()
