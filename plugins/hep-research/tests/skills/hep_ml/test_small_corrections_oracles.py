"""Oracles for sci-fixes ML-SMALL-C24 and ML-SMALL-C10 through calls that exist before and after the fix.

Only the public functions `hep_metrics.mass_sculpting_jsd` and `compare_model_runs.compare` are called, with arguments
and result keys older than the fixes, so the same file runs on the parent commit. All data are synthetic."""
import itertools
import random
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ML = ROOT / "skills" / "hep-ml"
sys.path.insert(0, str(ML / "scripts"))
sys.path.insert(0, str(ML / "assets"))
import compare_model_runs as cmr  # noqa: E402
import hep_metrics as hm  # noqa: E402


class SculptingNoiseLevelOracle(unittest.TestCase):
    """ML-SMALL-C24: the noise baseline is a typical value of pure noise, not one random split."""

    def test_noise_baseline_lies_in_the_bulk_of_the_enumerated_split_distribution(self):
        """Exhaustive: 16 failing events in 5 mass bins, 4 passing events, so all C(16, 4) = 1820 splits of the failing
        events are enumerated; the divergence of each is scipy's jensenshannon (base 2, squared). For each of 60 seeds
        the reported level must lie between the exact 10% and 90% points. The median of at least 20 splits lies
        outside only when 10 of 20 fall in one tail: P(Bin(20, 0.1) >= 10) = 7e-6 per side, 9e-4 over 60 seeds.
        One split lies outside up to 20% of the time."""
        from scipy.spatial.distance import jensenshannon
        from scipy.stats import binom

        per_bin = (6, 4, 3, 2, 1)
        fail_bin = np.repeat(np.arange(5), per_bin)
        mass = np.concatenate([fail_bin + 0.5, [0.5, 1.5, 2.5, 3.5]])
        score = np.concatenate([np.zeros(16), np.ones(4)])
        noise = []
        for chosen in itertools.combinations(range(16), 4):
            a = np.bincount(fail_bin[list(chosen)], minlength=5)
            noise.append(jensenshannon(a, np.array(per_bin) - a, base=2) ** 2)
        noise = np.array(noise)
        self.assertEqual(noise.size, 1820)
        self.assertLess(2 * 60 * binom.sf(9, 20, 0.1), 1e-3)
        outside = []
        for seed in range(60):
            level = hm.mass_sculpting_jsd(mass, score, 0.5, bins=5, mass_range=(0.0, 5.0), baseline=True,
                                          seed=seed)["jsd_baseline"]
            below, above = np.mean(noise <= level + 1e-9), np.mean(noise >= level - 1e-9)
            if min(below, above) < 0.1:
                outside.append((seed, round(level, 4), round(float(below), 4)))
        self.assertEqual(outside, [], "noise levels in the tails of the exact distribution (seed, level, CDF)")


class SmallSeedIntervalOracle(unittest.TestCase):
    """ML-SMALL-C10: below 10 seeds the interval is Student's t on the seed means."""

    def test_small_seed_interval_and_verdict_match_scipy_t_tests(self):
        """Independent implementation: scipy.stats.ttest_rel (equal lengths) and ttest_ind with equal_var=False
        (Welch, unequal lengths) and their confidence intervals, 3 to 9 seeds, two levels, both score directions,
        within 1e-8 of the interval width. Verdict: three-seed to five-seed noise whose differences happen to share a
        sign (p > 0.05) does not exclude zero; a real effect with eight seeds does."""
        from scipy import stats

        rng = random.Random(24)
        cases = [(n, m) for n in range(3, 10) for m in (n, n + 1 if n < 9 else n - 1)]
        for (n, m), level, lower in itertools.product(cases, (0.95, 0.9), (False, True)):
            base = [rng.gauss(0.8, 0.02) for _ in range(n)]
            var = [rng.gauss(0.81, 0.03) for _ in range(m)]
            first, second = (base, var) if lower else (var, base)
            t_result = stats.ttest_rel(first, second) if n == m else stats.ttest_ind(first, second, equal_var=False)
            ci = t_result.confidence_interval(level)
            got = cmr.compare(base, var, level=level, lower_is_better=lower)["interval"]
            with self.subTest(n=n, m=m, level=level, lower_is_better=lower):
                for value, expected in zip(got, ci):
                    self.assertAlmostEqual(value, expected, delta=1e-8 * (ci.high - ci.low))
        for diffs, real in (((0.01, 0.02, 0.09), False), ((0.01, 0.01, 0.02, 0.12), False),
                            ((0.001, 0.001, 0.02, 0.03, 0.09), False),
                            ((0.05, 0.06, 0.04, 0.05, 0.07, 0.05, 0.06, 0.04), True)):
            base = [0.80 + 0.01 * i for i in range(len(diffs))]
            var = [b + d for b, d in zip(base, diffs)]
            self.assertEqual(stats.ttest_rel(var, base).pvalue < 0.05, real)
            with self.subTest(diffs=diffs):
                self.assertEqual(cmr.compare(base, var)["interval_excludes_zero"], real)


if __name__ == "__main__":
    unittest.main()
