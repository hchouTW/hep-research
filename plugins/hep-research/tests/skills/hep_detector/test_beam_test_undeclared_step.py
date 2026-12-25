"""CHARGE-SCALE-DIGITIZED-SIGNALS-UNFLAGGED (beam_test_checks.py charge-scale), fifth part of its tests: digitized signals
that share no values, because every event has its own correction (common mode) or the channels have slightly different
gains. Their medians are pulled towards the readout values, the bootstrap does not know it, and the quoted intervals are
too short. The tool cannot recognize such signals; it must say so whenever a median is taken without signal_step.
All inputs are SYNTHETIC: S = 7.77 Z^2 in ADC steps, Z = 1, 3, 5, 7, 9, 11, Gaussian signals of a given width.

Thresholds and seeds, written before the first run (an answer is flagged if a warning asks for signal_step):
- coverage (seeds [20261501, case, run]; width, events, common mode: 3, 1001, 0.15; 5, 3001, 0.2; 10, 5001, 0.15; 60 runs
  each): a valid 95 % interval misses in 5 % of the runs, so at most 19 of 180 runs (binomial, probability 0.001) may miss
  the slope unflagged. With signal_step the same bound holds for all misses; without it at least 38 of 180, twice the
  bound, must miss, or the case tests nothing. Oracle: the definition of coverage (PDG 2025, Statistics, sec. 40.4.2, p. 27).
- analytic coverage of each peak (seeds [20261512, case, run], 40 runs, 240 peaks per case): the density of the corrected
  signals follows from the rounding, p(x) = sum_k g_s(k - x) [G((x + 1/2 - mu)/w) - G((x - 1/2 - mu)/w)], and the bootstrap
  interval of a median ends at the values of rank n/2 -+ 1.96 sqrt(n)/2, so it holds mu with the binomial probability that
  the number of signals below mu lies between these ranks. Without signal_step this must be at most 0.85 on average (or the
  case tests nothing), the tool must agree within 0.12 (4 binomial errors), and every answer must be flagged. With it, for
  the density spread over one step, it must be at least 0.94, the tool must reach 0.894 (0.95 - 4 errors), unflagged.
- scipy.stats.quantile_test (seeds [20261513, case, run]): p < 0.05 for the true peak as the median, in the three common-mode
  cases (15 runs, 270 peaks) and for Z = 1 with 4096 channels of 2 % gain spread, width 3, 3001 events (100 runs). A valid
  treatment as continuous signals gives 5 %, so at most 26 and 13 rejected peaks (binomial, 0.001) may be unflagged; at least
  twice as many must be rejected. For undigitized signals (270 peaks) at most 26 are.
  These two criteria replace a first version, whose conditions on the inputs failed in the first run: it compared the rms
  error with the rms quoted error (ratio 1.03 to 1.12; the quoted errors vary, the pulls do not show there) and asked for
  p < 1e-4 (1 of 90 peaks); its 1024 channels gave shared values, which are refused. The tool did not change for it.
- too small a step (seeds [20261504, case, run], 20 runs): all runs refused; a correct step: at most 2 of 50 runs refused at
  50 events, none at 100.
- one value at an end (seeds [20261505, case, run], 20 runs): none refused, all with the warning about that value, and for
  the overflow bin, which leaves the median alone, at least 15 cover. Width 3, for the zeros 1.5: they must be the smallest
  value (with width 3 some signals of Z = 1 are negative, and the group is still refused).
"""
import itertools
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import special, stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "beam_test_checks.py"
sys.path[:0] = [str(PLUGIN), str(SCRIPT.parent)]
import beam_test_checks as checks  # noqa: E402

CHARGES, SLOPE = (1, 3, 5, 7, 9, 11), 7.77
COMMON_MODE = ((3, 1001, 0.15), (5, 3001, 0.2), (10, 5001, 0.15))


def order_statistic_peak(x, name, resamples, rng):
    """the bootstrap of the tool, exact and fast: the median of n = 2k + 1 draws is the value of rank n B, B ~ Beta(k+1, k+1)"""
    x, n, draw = np.sort(np.asarray(x)), len(x), np.random.default_rng(rng.getrandbits(60))
    assert n % 2 and name == "median"
    ranks = (n * draw.beta(n // 2 + 1, n // 2 + 1, resamples)).astype(int)
    return float(x[n // 2]), x[np.minimum(ranks, n - 1)].tolist()


def document(groups, step=None, **more):
    doc = {"model": "linear", "resamples": 200,
           "groups": [{"Z": z, "signals": np.asarray(x).tolist()} for z, x in zip(CHARGES, groups)], **more}
    return doc if step is None else {**doc, "signal_step": step}


def common_mode(width, events, spread, seed):
    """ADC counts of a signal on top of a shift known for each event, with the shift subtracted"""
    rng, groups = np.random.default_rng(seed), []
    for z in CHARGES:
        shift = rng.normal(0, spread, events)
        groups.append(np.rint(rng.normal(SLOPE * z * z, width, events) + shift) - shift)
    return groups


def many_gains(width, events, seed):
    rng, groups = np.random.default_rng(seed), []
    gain = rng.normal(1, 0.02, 4096)
    for z in CHARGES:
        g = gain[rng.integers(0, 4096, events)]
        groups.append(np.rint(rng.normal(SLOPE * z * z, width, events) * g) / g)
    return groups


def integers(width, events, seed):
    rng = np.random.default_rng(seed)
    return [np.rint(rng.normal(SLOPE * z * z, width, events)) for z in CHARGES]


def flagged(warnings):
    return any("declare signal_step" in w for w in warnings)


def misses(out):
    low, high = out["parameters"]["a"]["interval"]
    return not low <= SLOPE <= high


def lumped_density(x, mu, width, spread):
    k = np.rint(x)[:, None] + np.arange(-3, 4)
    comb = (np.exp(-0.5 * ((k - x[:, None]) / spread) ** 2) / (spread * math.sqrt(2 * math.pi))).sum(1)
    return comb * (special.ndtr((x + 0.5 - mu) / width) - special.ndtr((x - 0.5 - mu) / width))


def expected_coverage(mu, width, events, spread, step):
    """probability that the ranks n/2 -+ 1.96 sqrt(n)/2 enclose mu, for signals as they are or spread over one step"""
    h = 0.002
    x = mu + h * (np.arange(-round((6 * width + 2) / h), round((6 * width + 2) / h)) + 0.5)
    p = lumped_density(x, mu, width, spread)
    # after spreading by u in (-1/2, 1/2) a signal at x lies below mu with probability clip(mu - x + 1/2, 0, 1)
    below = float((p * (np.clip(mu - x + 0.5, 0, 1) if step else x < mu)).sum() / p.sum())
    low, high = (round(events / 2 + sign * 1.96 * math.sqrt(events) / 2) for sign in (-1, 1))
    return float(stats.binom.cdf(high - 1, events, below) - stats.binom.cdf(low - 1, events, below))


class UndeclaredStep(unittest.TestCase):
    """no answer with a too short interval may come without the warning"""

    def setUp(self):
        patch = mock.patch.object(checks, "peak", order_statistic_peak)
        patch.start()
        self.addCleanup(patch.stop)

    def coverage(self, step, silent=flagged):
        """(answers, misses, unflagged misses) of the registered runs"""
        runs = missed = unflagged = 0
        for case, (width, events, spread) in enumerate(COMMON_MODE):
            for i in range(60):
                doc = document(common_mode(width, events, spread, [20261501, case, i]), step)
                try:
                    out, warnings = checks.charge_scale(doc, i)
                except checks.Refused:
                    continue
                runs, missed = runs + 1, missed + misses(out)
                unflagged += misses(out) and not silent(warnings)
        return runs, missed, unflagged

    def test_no_interval_misses_too_often_without_the_warning(self):
        runs, missed, unflagged = self.coverage(None)
        self.assertGreaterEqual(runs, 170)
        self.assertGreaterEqual(missed, 38)
        self.assertLessEqual(unflagged, 19)
        runs, missed, _ = self.coverage(1.0)
        self.assertEqual(runs, 180)
        self.assertLessEqual(missed, 19)

    def test_negative_control_the_criterion_finds_the_earlier_output(self):
        def earlier(warnings):  # the output before the fix: the same numbers without the new warning
            return flagged([w for w in warnings if not w.startswith("no signal_step")])
        self.assertGreater(self.coverage(None, earlier)[2], 19)

    def test_peak_intervals_against_the_analytic_coverage(self):
        for case, (width, events, spread) in enumerate(COMMON_MODE):
            for step in (None, 1.0):
                expected = np.mean([expected_coverage(SLOPE * z * z, width, events, spread, step) for z in CHARGES])
                hits, warned = [], []
                for i in range(40):
                    out, warnings = checks.charge_scale(document(common_mode(width, events, spread, [20261512, case, i]), step), i)
                    hits += [g["interval"][0] <= SLOPE * g["Z"] ** 2 <= g["interval"][1] for g in out["groups"]]
                    warned.append(flagged(warnings))
                with self.subTest(width=width, events=events, step=step, expected=round(float(expected), 3), found=np.mean(hits)):
                    if step is None:
                        self.assertLessEqual(expected, 0.85)
                        self.assertLessEqual(abs(np.mean(hits) - expected), 0.12)
                        self.assertTrue(all(warned), "intervals of this coverage, and no warning")
                    else:
                        self.assertGreaterEqual(expected, 0.94)
                        self.assertGreaterEqual(np.mean(hits), 0.894)
                        self.assertFalse(any(warned))

    def test_scipy_quantile_test_rejects_few_unflagged_peaks(self):
        def low(x, z):
            return stats.quantile_test(x, q=SLOPE * z * z, p=0.5).pvalue < 0.05
        mode = [(lambda s, c=c: common_mode(*c, s), CHARGES, [20261513, k, i]) for k, c in enumerate(COMMON_MODE) for i in range(15)]
        gains = [(lambda s: many_gains(3, 3001, s), (1,), [20261513, 3, i]) for i in range(100)]
        for name, runs, most in (("common mode", mode, 26), ("gains", gains, 13)):
            rejected = unflagged = 0
            for make, charges, seed in runs:
                groups = make(seed)
                wrong = sum(low(x, z) for z, x in zip(CHARGES, groups) if z in charges)
                rejected += wrong
                unflagged += 0 if flagged(checks.charge_scale(document(groups), seed[-1])[1]) else wrong
            with self.subTest(case=name, rejected=rejected):
                self.assertGreaterEqual(rejected, 2 * most)
                self.assertLessEqual(unflagged, most)
        rng = np.random.default_rng([20261513, 4])
        self.assertLessEqual(sum(low(rng.normal(SLOPE * z * z, 3, 1001), z) for z in CHARGES for _ in range(45)), 26)

    def test_the_warning_depends_on_the_declaration_only(self):
        """property: any unit, any order of the charges, digitized or not"""
        rng = np.random.default_rng(20261506)
        smooth = [rng.normal(SLOPE * z * z, 3, 1001) for z in CHARGES]
        for groups in (smooth, common_mode(3, 1001, 0.15, 20261507)):
            slopes = []
            for unit in (1.0, 0.25, 1024.0):  # powers of two: no new rounding
                doc = document([x * unit for x in groups])
                out, warnings = checks.charge_scale(doc, 1)
                self.assertTrue(flagged(warnings))
                slopes.append(np.array(out["parameters"]["a"]["interval"]) / unit)
                self.assertFalse(flagged(checks.charge_scale({**doc, "signal_step": unit}, 1)[1]))
                self.assertTrue(flagged(checks.charge_scale({**doc, "groups": doc["groups"][::-1]}, 1)[1]))
            np.testing.assert_allclose(slopes[1:], [slopes[0]] * 2, rtol=1e-9)


class DeclaredStep(unittest.TestCase):
    def test_a_step_far_too_small_is_refused_in_small_samples(self):
        for case, (width, events, step) in enumerate(((3, 200, 0.1), (3, 200, 0.001), (3, 300, 0.001), (5, 300, 0.001))):
            for i in range(20):
                doc = document(integers(width, events, [20261504, case, i]), step, resamples=50)
                with self.subTest(width=width, events=events, step=step, run=i), \
                        self.assertRaisesRegex(checks.Refused, "check signal_step"):
                    checks.charge_scale(doc, i)

    def test_a_correct_step_is_not(self):
        for case, (width, events, most) in enumerate(((3, 50, 2), (3, 100, 0), (5, 50, 2), (5, 100, 0))):
            refused = 0
            for i in range(50):
                try:
                    checks.charge_scale(document(integers(width, events, [20261504, 10 + case, i]), 1.0, resamples=50), i)
                except checks.Refused:
                    refused += 1
            with self.subTest(width=width, events=events):
                self.assertLessEqual(refused, most)

    def test_malformed_steps(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "in.json"
            for step in (0, -1, "1", None, True):
                path.write_text(json.dumps({**document(integers(3, 20, 1)), "signal_step": step}))
                res = subprocess.run([sys.executable, str(SCRIPT), "charge-scale", "--input", str(path)], capture_output=True, timeout=120, text=True)
                out = json.loads(res.stdout)
                with self.subTest(step=step):
                    self.assertEqual((res.returncode, out["status"]), (2, "rejected"))
                    self.assertIn("signal_step", out["error"])

    def test_the_output_states_the_step(self):
        groups = integers(3, 101, 2)
        self.assertEqual(checks.charge_scale(document(groups, 1.0, resamples=50), 1)[0]["signal_step"], 1.0)
        smooth = [np.random.default_rng(z).normal(SLOPE * z * z, 3, 101) for z in CHARGES]
        self.assertIsNone(checks.charge_scale(document(smooth, resamples=50), 1)[0]["signal_step"])

    def test_the_mean_ignores_the_step_and_says_so(self):
        doc = document(integers(3, 101, 3), peak="mean", resamples=50)
        plain, before = checks.charge_scale(doc, 1)
        given, after = checks.charge_scale({**doc, "signal_step": 1.0}, 1)
        self.assertEqual({**plain, "signal_step": 1.0}, given)
        self.assertFalse(any("signal_step" in w for w in before))
        self.assertTrue(any("not used" in w for w in after))

    def test_skewed_peaks_of_both_signs_do_not_add_up(self):
        def warned(signs):
            rng = np.random.default_rng(5)
            groups = [np.rint(SLOPE * z * z + s * rng.gumbel(size=4001)) for z, s in zip(CHARGES, signs)]
            with mock.patch.object(checks, "peak", order_statistic_peak):
                return any("skewed peaks" in w for w in checks.charge_scale(document(groups, 1.0), 1)[1])
        self.assertTrue(warned((1,) * 6))
        self.assertTrue(warned((-1,) * 6))
        self.assertFalse(warned((1, -1) * 3))

    def test_identical_signals(self):
        for step in (None, 1e-30):
            with self.subTest(step=step), self.assertRaisesRegex(checks.InputError, "without spread"):
                checks.charge_scale(document([[5.0 * z] * 20 for z in CHARGES], step, resamples=50), 1)


class OneValueAtAnEnd(unittest.TestCase):
    def test_overflow_and_zeros_do_not_make_continuous_signals_digitized(self):
        for case, (share, word) in enumerate(((0.02, "largest"), (0.05, "largest"), (0.1, "largest"), (0.02, "smallest"))):
            covered = 0
            for i in range(20):
                rng, groups = np.random.default_rng([20261505, case, i]), []
                for z in CHARGES:
                    x = np.sort(rng.normal(SLOPE * z * z, 3 if word == "largest" else 1.5, 1001))
                    if word == "largest":
                        x = np.minimum(x, x[round((1 - share) * 1001)])
                    else:
                        x[rng.choice(1001, round(share * 1001), replace=False)] = 0.0
                    groups.append(x)
                with mock.patch.object(checks, "peak", order_statistic_peak):
                    try:
                        out, warnings = checks.charge_scale(document(groups), i)
                    except checks.Refused as exc:
                        self.fail(f"share {share} at the {word} value: {exc}")
                self.assertEqual(sum(f"equal the {word} one" in w for w in warnings), 6)
                covered += not misses(out)
            if word == "largest":
                self.assertGreaterEqual(covered, 15, share)

    def test_peaks_on_two_to_four_values_are_still_refused(self):
        for events in (10, 12, 20):  # every way to share the events among 2, 3 and 4 neighbouring values
            for values in (2, 3, 4):
                for cuts in itertools.combinations(range(1, events), values - 1):
                    counts = np.diff((0,) + cuts + (events,))
                    self.assertTrue(checks.coarse(np.repeat(np.arange(float(values)), counts)), counts)
        for width in (0.2, 0.3, 0.5, 0.7):
            with self.subTest(width=width), self.assertRaisesRegex(checks.Refused, "declare signal_step"):
                checks.charge_scale(document(integers(width, 1000, 4)), 1)


if __name__ == "__main__":
    unittest.main()
