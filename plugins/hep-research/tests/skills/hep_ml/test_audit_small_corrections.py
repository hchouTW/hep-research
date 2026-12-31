"""hep-ml audit (PML-WP2.5: ML-C10, C23, C24, C25, C26): small corrections with a measurable effect.

Before the fix: compare_model_runs.py called noise an improvement 26%, 15% and 11% of the time with 3, 5 and 10 seeds
(nominal 5%, first-pass measurement); the mass-sculpting baseline was one random split; a constant training feature
was standardized with std 1e-12; the model hash covered the checkpoint file (paths, optimizer state, epoch). The
domain false-positive estimate now carries an interval (tested in test_audit_domain_method.py). All SYNTHETIC."""
import importlib.util
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
ML = ROOT / "skills" / "hep-ml"
sys.path.insert(0, str(ML / "scripts"))
sys.path.insert(0, str(ML / "assets"))
import compare_model_runs as cmr  # noqa: E402
import hep_metrics as hm  # noqa: E402

TORCH = importlib.util.find_spec("torch") is not None


class SmallSeedComparisonTests(unittest.TestCase):
    def test_false_improvement_rate_is_at_most_nominal_with_few_seeds(self):
        rng = random.Random(7)
        for n in (3, 5, 9):
            hits, trials = 0, 300
            for _ in range(trials):
                base = [rng.gauss(0, 1) for _ in range(n)]
                var = [b + rng.gauss(0, 0.5) for b in base]  # no true effect, paired seed noise
                hits += cmr.compare(base, var, resamples=500, seed=rng.randrange(10 ** 6))["interval_excludes_zero"]
            rate, sigma = hits / trials, (0.05 * 0.95 / trials) ** 0.5
            with self.subTest(n=n):
                self.assertLess(rate, 0.05 + 3 * sigma, rate)

    def test_method_is_reported_and_a_real_effect_is_found(self):
        base = [0.80, 0.81, 0.79, 0.80, 0.82, 0.80, 0.81]
        res = cmr.compare(base, [b + 0.05 for b in base])
        self.assertIn("Student-t", res["method"])
        self.assertLess(res["permutation_p_value"], 0.05)
        self.assertTrue(res["interval_excludes_zero"])
        big = cmr.compare([random.Random(1).gauss(0, 1) for _ in range(12)], [random.Random(2).gauss(0, 1) for _ in range(12)])
        self.assertEqual(big["method"], "bootstrap")

    def test_student_t_quantile(self):
        for df, expected in ((1, 12.7062), (4, 2.77645), (8, 2.30600)):
            self.assertAlmostEqual(cmr.student_t_quantile(0.975, df), expected, places=4)

    def test_student_t_quantile_against_scipy_and_the_published_table(self):
        """sci-fix ML-SMALL (C10), independent implementation: scipy.stats.t.ppf over df 1-60, large and fractional
        df (the Welch case) and seven levels, to 1e-9 relative (the bisection reaches about 2e-11). Published: the
        two-sided 95% column of the NIST/SEMATECH e-Handbook of Statistical Methods table of critical values of
        Student's t (three decimals), within half a unit of the last digit."""
        from scipy import stats

        for df in [*range(1, 61), 80, 120, 500, 1e4, 2.7, 5.5]:
            for p in (0.6, 0.9, 0.95, 0.975, 0.99, 0.995, 0.9995):
                with self.subTest(df=df, p=p):
                    self.assertAlmostEqual(cmr.student_t_quantile(p, df) / stats.t.ppf(p, df), 1.0, delta=1e-9)
        table = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 10: 2.228, 20: 2.086, 30: 2.042, 100: 1.984}
        for df, value in table.items():
            self.assertAlmostEqual(cmr.student_t_quantile(0.975, df), value, delta=5e-4, msg=df)

    def test_student_t_quantile_beyond_1000(self):
        """sci-fix STUDENT-T-QUANTILE-RANGE, analytic: the closed forms for 1 and 2 degrees of freedom, tan(pi (p - 1/2)) and
        (2p - 1) / sqrt(2 p (1 - p)), with the tail 1 - p that a float leaves. The search stopped at 1000 before."""
        for wanted in (4e-4, 5e-5, 1e-6, 2.0 ** -30, 2.0 ** -39):
            p = 1.0 - wanted
            q = 1.0 - p
            for df, expected in ((1, 1 / math.tan(math.pi * q)), (2, (1 - 2 * q) / math.sqrt(2 * q * (1 - q)))):
                with self.subTest(q=q, df=df):
                    self.assertAlmostEqual(cmr.student_t_quantile(p, df) / expected, 1.0, delta=1e-8)
                    self.assertAlmostEqual(cmr.student_t_quantile(q, df) / -expected, 1.0, delta=1e-8)

    def test_student_t_quantile_against_the_integral_of_the_density(self):
        """Symbolic: SymPy integrates its own Student density from t to infinity; at the quantile this is the tail probability."""
        try:
            import sympy
            from sympy.stats import StudentT, density
        except ImportError:
            self.skipTest("SymPy not installed")
        t, x = sympy.symbols("t x", positive=True)
        for df in range(1, 7):
            tail = sympy.integrate(sympy.simplify(density(StudentT("T", df))(x)), (x, t, sympy.oo))
            for q in (1e-2, 5e-5, 1e-8, 2.0 ** -39):
                p = 1.0 - q
                with self.subTest(df=df, q=q):
                    found = tail.subs(t, sympy.Rational(cmr.student_t_quantile(p, df))).evalf(40)
                    self.assertAlmostEqual(float(found / sympy.Rational(1.0 - p)), 1.0, delta=1e-7)

    def test_student_t_quantile_far_tails_against_scipy(self):
        """Independent implementation: scipy.stats.t.isf."""
        from scipy import stats

        for df in (1, 1.3, 2, 2.7, 3, 5, 9, 30, 60):
            for q in (0.4, 0.01, 1e-4, 1e-6, 1e-9, 1.1e-12):
                p = 1.0 - q
                with self.subTest(df=df, q=q):
                    self.assertAlmostEqual(cmr.student_t_quantile(p, df) / stats.t.isf(1.0 - p, df), 1.0, delta=1e-8)
        for df, q in ((1, 1e-4), (1.3, 1e-6), (3, 1e-9 / 1.5)):  # negative control: the end of the range before the fix would not pass here
            self.assertLess(1000.0 / stats.t.isf(q, df), 1 - 1e-3)

    def test_student_t_quantile_scales_like_its_tail(self):
        """Invariant of a power-law tail: with df degrees of freedom a tail 100 times smaller lies 100^(1/df) times further out."""
        for df, q in ((1, 1e-5), (1, 1e-7), (2, 1e-7), (2, 1e-9)):
            for sign in (1, -1):
                near, far = (cmr.student_t_quantile(1.0 - tail if sign > 0 else tail, df) for tail in (q, q / 100))
                with self.subTest(df=df, q=q, sign=sign):
                    self.assertAlmostEqual(far / near / 100 ** (1 / df), 1.0, delta=1e-3)

    def test_a_level_that_a_float_cannot_hold_is_refused(self):
        for p in (1.0 - 1e-13, 1.0, 0.0, 1e-13, 1.5, float("nan")):
            with self.subTest(p), self.assertRaisesRegex(ValueError, "too close to one"):
                cmr.student_t_quantile(p, 3)

    def test_interval_of_two_seeds_at_a_high_level(self):
        """Two pairs with the differences 0.9 and 1.1: the interval is 1 +- 0.1 t with one degree of freedom."""
        for level in (0.9999, 0.99999):
            t = 1 / math.tan(math.pi * (1 - level) / 2)
            low, high = cmr.compare([0.0, 0.0], [0.9, 1.1], level=level, resamples=2)["interval"]
            self.assertAlmostEqual((high - low) / 2 / (0.1 * t), 1.0, delta=1e-8)

    def test_false_improvement_rate_is_the_t_test_size_and_the_bootstrap_rate_is_not(self):
        """Analytic oracle, two-sided: with fewer than 10 seeds the decision is the one-sample t test on the paired
        differences, whose size for Gaussian differences is exactly 5%; 2000 null trials per seed count, rate within
        4 binomial standard errors (0.0195) of 0.05 (observed 0.0425, 0.050, 0.050). Negative control: the pre-fix
        rule, a percentile bootstrap interval of the paired differences, on the same trials (observed 26.7%, 17.4%,
        10.6%, the first pass's 26%, 15%, 11%)."""
        rng, trials = random.Random(11), 2000
        sigma = (0.05 * 0.95 / trials) ** 0.5
        for n in (3, 5, 9):
            hits = pre_fix = 0
            for _ in range(trials):
                base = [rng.gauss(0, 1) for _ in range(n)]
                var = [b + rng.gauss(0, 0.5) for b in base]
                hits += cmr.compare(base, var, resamples=200, seed=rng.randrange(10 ** 6))["interval_excludes_zero"]
                lo, hi = cmr.bootstrap_interval([v - b for b, v in zip(base, var)], 0.95, 200, rng.randrange(10 ** 6))
                pre_fix += lo > 0 or hi < 0
            with self.subTest(n=n):
                self.assertLess(abs(hits / trials - 0.05), 4 * sigma, hits / trials)
                self.assertGreater(pre_fix / trials, 0.05 + 4 * sigma, pre_fix / trials)


class SculptingBaselineTests(unittest.TestCase):
    def test_baseline_is_a_quantile_of_at_least_20_resamplings(self):
        rng = np.random.default_rng(3)
        mass, score = rng.uniform(50, 150, 4000), rng.uniform(size=4000)
        res = hm.mass_sculpting_jsd(mass, score, 0.9, baseline=True)
        self.assertEqual(res["n_baseline"], 20)
        self.assertLessEqual(res["jsd_baseline"], res["jsd_baseline_q95"])
        with self.assertRaises(ValueError):
            hm.mass_sculpting_jsd(mass, score, 0.9, baseline=True, n_baseline=1)


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainerTests(unittest.TestCase):
    def test_constant_training_feature_is_exit_2(self):
        import csv
        import json
        import subprocess
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            ids = [f"e{i}" for i in range(60)]
            with open(d / "ev.csv", "w", newline="") as f:
                w = csv.writer(f)
                w.writerow(["id", "a", "const", "label"])
                for i, rid in enumerate(ids):
                    w.writerow([rid, i * 0.1, 3.0, i % 2])
            (d / "m.json").write_text(json.dumps({"train": ids[:40], "val": ids[40:50], "test": ids[50:],
                                                  "groups": {r: f"g{i}" for i, r in enumerate(ids)}}))
            r = subprocess.run([sys.executable, str(ML / "assets" / "train_classifier.py"), "--device", "cpu",
                                "--data", str(d / "ev.csv"), "--split-manifest", str(d / "m.json"), "--epochs", "1",
                                "--num-workers", "0", "--output-dir", str(d / "out")],
                               capture_output=True, text=True, timeout=600)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("const", r.stderr)


if __name__ == "__main__":
    unittest.main()
