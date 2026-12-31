"""hep-ml audit (PML-WP2.5: ML-C10, C23, C24, C25, C26): small corrections with a measurable effect.

Before the fix: compare_model_runs.py called noise an improvement 26%, 15% and 11% of the time with 3, 5 and 10 seeds
(nominal 5%, first-pass measurement); the mass-sculpting baseline was one random split; a constant training feature
was standardized with std 1e-12; the model hash covered the checkpoint file (paths, optimizer state, epoch). The
domain false-positive estimate now carries an interval (tested in test_audit_domain_method.py). All SYNTHETIC."""
import importlib.util
import itertools
import math
import random
import sys
import tempfile
import unittest
from decimal import Decimal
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

    @staticmethod
    def effect(n, level, scale=1.0):
        """The detectable effect of the report in standard errors: n pairs whose differences have the standard deviation scale."""
        values = np.linspace(-1, 1, n)
        differences = 0.3 * scale + scale * values / values.std(ddof=1)
        return cmr.compare([0.0] * n, differences.tolist(), level=level, resamples=2)["minimum_detectable_effect"] * math.sqrt(n) / scale

    def test_detectable_effect_against_the_noncentral_t_distribution(self):
        """sci-fix SEED-DETECTABLE-EFFECT-LEVEL, independent implementation: scipy.stats.nct and scipy.stats.norm give the chance that the interval
        excludes zero. Below 10 seeds it is 80% at the reported effect; from 10 on the bootstrap interval is narrower, and the ratio to the effect
        at 95% is compared. The table of 95% has three digits."""
        from scipy import optimize, stats

        def exact(n, level):
            tail = (1 - level) / 2
            if n < 10:
                law, critical = (lambda d: stats.nct(n - 1, d)), stats.t.isf(tail, n - 1)
            elif n <= 30:
                law, critical = (lambda d: stats.nct(n - 1, d)), stats.norm.isf(tail) * math.sqrt((n - 1) / n)
            else:
                law, critical = (lambda d: stats.norm(d)), stats.norm.isf(tail) * math.sqrt((n - 1) / n)

            def missing(d):
                other_side = law(d).cdf(-critical)  # below 1e-10 SciPy returns NaN
                return law(d).sf(critical) + (0.0 if math.isnan(other_side) else other_side) - 0.8
            beyond = next(d for d in range(1, 200) if missing(d) > 0)
            return optimize.brentq(missing, beyond - 1, beyond)
        for n in (3, 5, 9, 10, 20, 30, 31, 100):
            for level in (0.5, 0.8, 0.99, 0.999):
                with self.subTest(n=n, level=level):
                    if n < 10:
                        self.assertAlmostEqual(self.effect(n, level) / exact(n, level), 1.0, delta=2e-3)
                    self.assertAlmostEqual(self.effect(n, level) / self.effect(n, 0.95) / (exact(n, level) / exact(n, 0.95)), 1.0, delta=1e-4)

    def test_detectable_effect_far_out_against_the_closed_form(self):
        """Analytic: for a large critical value only the spread of the seeds matters, so the effect is the critical value times the 80% point of
        sqrt(chi^2 / df): 1.2815516 for one degree of freedom, sqrt(-ln 0.2) for two. The critical values are closed forms as well."""
        for tail in (1e-5, 1e-7):
            for n, critical, share in ((2, 1 / math.tan(math.pi * tail), 1.2815516), (3, (1 - 2 * tail) / math.sqrt(2 * tail * (1 - tail)), math.sqrt(-math.log(0.2)))):
                with self.subTest(n=n, tail=tail):
                    self.assertAlmostEqual(self.effect(n, 1 - 2 * tail) / (critical * share), 1.0, delta=2e-3)

    def test_detectable_effect_of_the_default_level_is_that_of_the_table(self):
        table = {2: 16.33, 3: 5.65, 5: 3.76, 9: 3.20, 10: 3.15, 20: 2.95, 30: 2.90, 31: 2.80, 200: 2.80}
        for n, factor in table.items():
            self.assertAlmostEqual(self.effect(n, 0.95), factor, delta=1e-12)

    def test_detectable_effect_grows_with_the_level_and_with_the_spread(self):
        """Invariants."""
        for n in (2, 4, 9, 10, 25, 40):
            effects = [self.effect(n, level) for level in (0.05, 0.3, 0.68, 0.9, 0.949, 0.95, 0.951, 0.99, 0.9999)]
            self.assertEqual(effects, sorted(effects))
            self.assertLess(effects[6] / effects[4], 1.05)  # no jump at 95%; two seeds: 0.051 / 0.049
            self.assertAlmostEqual(self.effect(n, 0.99, scale=1e-3) / effects[7], 1.0, delta=1e-9)
        self.assertEqual(cmr.compare([1.0] * 5, [2.0] * 5, level=0.99)["minimum_detectable_effect"], 0)

    def test_detectable_effect_is_seen_with_80_percent_at_every_level(self):
        """Toys through the whole comparison. 80 to 90% with the bootstrap of 10 to 30 seeds, which holds at the default level too."""
        rng = np.random.default_rng(12)
        for n, highest in ((4, 0.8), (20, 0.86)):
            for level in (0.8, 0.99, 0.999):
                true = self.effect(n, level) / math.sqrt(n)
                seen = np.mean([cmr.compare([0.0] * n, rng.normal(true, 1, n).tolist(), level=level, resamples=2000)["interval_excludes_zero"] for _ in range(400)])
                with self.subTest(n=n, level=level):
                    self.assertGreater(seen, 0.8 - 0.08)  # four standard deviations of 400 toys
                    self.assertLess(seen, highest + 0.08)

    def test_scores_equal_up_to_rounding_are_equal(self):
        """0.1 + 0.2 and 0.3 are one number, summed in another order. Without this the interval had no width and excluded zero."""
        for baseline, variant in (([0.3] * 5, [0.1 + 0.2] * 5), ([0.3] * 12, [0.1 + 0.2] * 12), ([0.3] * 3, [0.1 + 0.2] * 5)):
            r = cmr.compare(baseline, variant, resamples=100)
            self.assertEqual((r["interval_excludes_zero"], r["mean_difference"], r["interval"]), (False, 0, [0, 0]))
            self.assertEqual(r["best_of_n_difference"], 0)
            self.assertNotIn("best-of-N", " ".join(cmr.verdict(r)))
        self.assertTrue(cmr.compare([0.3] * 5, [0.3 + 1e-9] * 5)["interval_excludes_zero"])

    def test_sums_in_another_order_against_decimal_numbers(self):
        """sci-fix SEED-SCORES-EQUAL-UP-TO-ROUNDING, independent implementation: decimal.Decimal adds a, b and c exactly and says whether the scores of
        the arms differ. All 729 triples of 0.1 to 0.9; the third variant is another number by 1e-9. Negative control: floats differ in many."""
        tenths, misled = [f"0.{k}" for k in range(1, 10)], 0
        for a, b, c in itertools.product(tenths, repeat=3):
            baseline = (float(a) + float(b)) + float(c)
            for extra in ("0", "1e-9"):
                variant = float(a) + (float(b) + float(c)) + float(extra)
                differ = (Decimal(a) + Decimal(b)) + Decimal(c) != Decimal(a) + (Decimal(b) + Decimal(c)) + Decimal(extra)
                self.assertEqual(cmr.compare([baseline] * 5, [variant] * 5)["interval_excludes_zero"], differ, (a, b, c, extra))
                misled += (baseline != variant) != differ
        self.assertGreater(misled, 50)

    def test_detectable_effect_against_the_integral_of_sympy(self):
        """sci-fix SEED-DETECTABLE-EFFECT-LEVEL, symbolic: SymPy integrates the densities of its own StudentT, ChiSquared and Normal in closed form.
        Three seeds: the mean Z + effect is seen when its square exceeds critical^2 V / 2, V of ChiSquared(2). That happens in 80% of the cases.
        Negative control: with the effect of 95%, the rule before the fix, it happens in 99.7% (level 0.8) or 28% (0.99) of them."""
        import sympy as sp
        from sympy.stats import ChiSquared, Normal, StudentT, cdf, density
        z, u, v = sp.symbols("z u v", real=True)
        critical, effect = sp.symbols("critical effect", positive=True)
        tail_of_t = sp.integrate(sp.simplify(density(StudentT("T", 2))(u)), (u, critical, sp.oo))
        smaller = sp.simplify(cdf(ChiSquared("V", 2))(v).subs(v, sp.Symbol("w", positive=True)).subs(sp.Symbol("w", positive=True), 2 * (z + effect) ** 2 / critical ** 2))
        seen = sp.integrate(sp.expand(density(Normal("Z", 0, 1))(z) * smaller), (z, -sp.oo, sp.oo), conds="none")
        for level in ("0.5", "0.8", "0.99", "0.999"):
            with self.subTest(level=level):
                limit = sp.nsolve(tail_of_t - (1 - sp.Rational(level)) / 2, critical, float(cmr.student_t_quantile((1 + float(level)) / 2, 2)))
                chance, before = (float(sp.re(sp.N(seen.subs({critical: limit, effect: sp.Float(self.effect(3, at))})))) for at in (float(level), 0.95))
                self.assertAlmostEqual(chance, 0.8, delta=1e-3)  # the table at 95% has three digits
                self.assertGreater(abs(before - 0.8), 0.15)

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
