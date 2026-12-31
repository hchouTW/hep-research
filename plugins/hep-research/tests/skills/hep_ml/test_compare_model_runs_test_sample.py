"""compare_model_runs.py and the finite test sample: a spread over seeds alone cannot show that a model is better.

Before the fix, two models of equal true AUC, scored by 5 seeds on one test sample of 2,000 events, were called
"Supported ... better" or "worse" in 57 of 60 trials. The classes SeedScoresOracle and SeedScoresText use only calls and
output fields that exist before the fix. All data are synthetic."""
import csv
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "compare_model_runs.py"
sys.path.insert(0, str(SCRIPT.parent))
import compare_model_runs as cmr  # noqa: E402

JITTER = 1e-4 * np.array([-1.0, 0.5, 0.0, 1.0, -0.5])      # a small, fixed spread over five seeds


def claims_better_model(baseline, variant):
    lines = cmr.verdict(cmr.compare(baseline, variant, resamples=100))
    return any(line.startswith("Supported") for line in lines)


def scipy_auc(score, label):
    """P(score of 1 > score of 0), ties one half, from SciPy's Mann-Whitney statistic."""
    from scipy.stats import mannwhitneyu
    s, y = np.asarray(score), np.asarray(label)
    return mannwhitneyu(s[y == 1], s[y == 0]).statistic / ((y == 1).sum() * (y == 0).sum())


class SeedScoresOracle(unittest.TestCase):
    def test_equal_models_on_every_test_sample_of_a_finite_population(self):
        """Exhaustive: 6 signal and 6 background events, two models with equal AUC on this population. On each of the
        C(6,3)^2 = 400 test samples the seeds agree within 1e-4. A tool with a nominal error of 5% may claim a better
        model in at most 5% of them."""
        signal = np.array([[1, 6], [3, 5], [5, 4], [6, 1], [5, 3], [4, 5]], float)      # columns: baseline, variant
        background = np.array([[0, 2], [2, 0], [4, 1.5], [1.5, 4], [2.5, 3.5], [3.5, 2.5]], float)

        def auc(s, b):
            return np.mean(np.sign(s[:, None] - b[None, :]) + 1) / 2

        self.assertEqual(auc(signal[:, 0], background[:, 0]), auc(signal[:, 1], background[:, 1]))
        claims = samples = 0
        for i in itertools.combinations(range(6), 3):
            for j in itertools.combinations(range(6), 3):
                a, b = (auc(signal[list(i), k], background[list(j), k]) for k in (0, 1))
                claims += claims_better_model(list(a + JITTER), list(b + JITTER[::-1]))
                samples += 1
        self.assertEqual(samples, 400)
        self.assertLessEqual(claims / samples, 0.05, f"{claims} of {samples} samples")

    def test_no_claim_where_the_scipy_bootstrap_over_events_contains_zero(self):
        """Independent implementation: scipy.stats.bootstrap resamples the test events in pairs; the AUC comes from
        scipy.stats.mannwhitneyu. Where its 95% interval contains zero, no better model may be claimed."""
        from scipy.stats import bootstrap
        rng, wrong, tried = np.random.default_rng(3), [], 0
        for trial in range(8):
            y = np.repeat([0, 1], 60)
            a, b = rng.normal(size=(2, 120)) + y

            def difference(i):
                return scipy_auc(b[i], y[i]) - scipy_auc(a[i], y[i])

            ci = bootstrap((np.arange(120),), difference, vectorized=False, n_resamples=300, method="percentile",
                           rng=np.random.default_rng(trial)).confidence_interval
            if ci.low < 0 < ci.high:
                tried += 1
                if claims_better_model(list(scipy_auc(a, y) + JITTER), list(scipy_auc(b, y) + JITTER[::-1])):
                    wrong.append((trial, float(ci.low), float(ci.high)))
        self.assertGreaterEqual(tried, 5)
        self.assertEqual(wrong, [], "claims against the interval over events (trial, low, high)")


class SeedScoresText(unittest.TestCase):
    def test_the_text_names_the_seeds_and_this_test_sample(self):
        base = [0.80, 0.81, 0.79, 0.82, 0.80]
        for n in (1, 3):                                     # 5 seeds: Student-t; 15 seeds: bootstrap
            for shift, word in ((0.02, "better"), (-0.02, "worse")):
                var = [b + shift + e for b, e in zip(base * n, itertools.cycle((0.001, -0.001, 0.0)))]
                result = cmr.compare(base * n, var, resamples=200)
                self.assertTrue(result["interval_excludes_zero"])
                lines = cmr.verdict(result)
                self.assertTrue(lines[0].startswith("seed-difference-only"), lines[0])
                self.assertIn(f"{word} on this test sample", lines[0])
                self.assertNotIn("Supported", " ".join(lines))

    def test_not_supported_and_the_numbers_stay(self):
        from scipy.stats import ttest_rel
        base, var = [0.80, 0.81, 0.79, 0.82, 0.80], [0.81, 0.80, 0.80, 0.82, 0.79]
        result = cmr.compare(base, var)
        ci = ttest_rel(var, base).confidence_interval(0.95)
        for value, expected in zip(result["interval"], ci):
            self.assertAlmostEqual(value, expected, delta=1e-8 * (ci.high - ci.low))
        self.assertIn("Not supported: the 95% interval", " ".join(cmr.verdict(result)))


def table(rng, n=300, seeds=4, groups=None, signed=False, shift=0.0, spread=0.1):
    """One arm: id, label, optional weight and group, and scores of Gaussian models."""
    y = np.arange(n) % 2
    out = {"id": np.array([f"e{i:05d}" for i in range(n)]), "label": y}
    if groups:
        out["group"] = np.array([f"g{i % groups}" for i in range(n)])
    if signed:
        out["weight"] = np.where(np.arange(n) % 9 == 0, -0.5, 1.5)
    common = rng.normal(size=n)
    for s in range(seeds):
        out[f"score_{s}"] = common + y * (1 + shift + rng.normal(0, spread))
    return out


def pair(seed=1, **kw):
    rng = np.random.default_rng(seed)
    base, var = table(rng, **kw), table(rng, **kw)
    return base, var


def events(base, var, metric="auc", **kw):
    kw.setdefault("resamples", 400)
    return cmr.compare_events(cmr.check_events(base, "baseline", metric), cmr.check_events(var, "variant", metric),
                              metric, **kw)


class Metrics(unittest.TestCase):
    def test_auc_against_scipy_and_an_exhaustive_pair_sum(self):
        rng = np.random.default_rng(5)
        for ties in (False, True):
            for trial in range(10):
                n = 60
                y = rng.integers(0, 2, n)
                y[:2] = 0, 1
                s = rng.normal(size=n) + y
                s = np.round(s) if ties else s
                copies = rng.integers(1, 4, n)
                w = rng.normal(1, 1, n)
                w[y == 1] += 1
                got = cmr.weighted_metric("auc", y.astype(float), s, np.array([np.ones(n), copies, w]))
                r = np.repeat(np.arange(n), copies)
                pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
                total = sum(w[i] * w[j] * ((s[i] > s[j]) + 0.5 * (s[i] == s[j])) for i in pos for j in neg)
                expected = scipy_auc(s, y), scipy_auc(s[r], y[r]), total / (w[pos].sum() * w[neg].sum())
                if w[neg].sum() > 5:
                    np.testing.assert_allclose(got, expected, rtol=0, atol=1e-12)
                np.testing.assert_allclose(got[:2], expected[:2], rtol=0, atol=1e-12)

    def test_rmse_by_hand(self):
        got = cmr.weighted_metric("rmse", np.array([0.0, 1.0, 2.0]), np.array([1.0, 1.0, 4.0]),
                                  np.array([[1.0, 1.0, 1.0], [3.0, 5.0, 1.0]]))
        np.testing.assert_allclose(got, [math.sqrt(5 / 3), math.sqrt(7 / 9)], atol=1e-15)


class Uncertainty(unittest.TestCase):
    def test_test_sample_variance_against_all_resamples_of_five_groups(self):
        """Exhaustive: 5 groups have 5^5 = 3125 equally likely resamples. Each is built by repeating rows; the exact
        variance times G/(G-1) is what the tool estimates with random resamples."""
        rng = np.random.default_rng(11)
        base, var = table(rng, n=40, seeds=2, groups=4), table(rng, n=40, seeds=2, groups=4)
        for arm in (base, var):                                                  # five groups, both classes in each
            arm["group"] = np.array([f"g{i // 8}" for i in range(40)])
        for s in range(2):                                      # models that agree on most events: pairing matters
            var[f"score_{s}"] = base[f"score_{s}"] + 0.3 * rng.normal(size=40)
        y = base["label"].astype(float)

        def rmse(s, i):
            return math.sqrt(np.mean((s[i] - y[i]) ** 2))

        def auc(s, i):
            p, q = s[i][y[i] == 1], s[i][y[i] == 0]
            return np.mean((p[:, None] > q[None, :]) + 0.5 * (p[:, None] == q[None, :]))

        for name, metric, sign in (("auc", auc, 1), ("rmse", rmse, -1)):
            values = []
            for chosen in itertools.product(range(5), repeat=5):
                i = np.concatenate([np.arange(8 * g, 8 * g + 8) for g in chosen])
                values.append(sign * np.mean([metric(var[f"score_{s}"], i) - metric(base[f"score_{s}"], i)
                                              for s in range(2)]))
            values = np.array(values)
            exact, fourth = values.var(), np.mean((values - values.mean()) ** 4)
            b = 8000
            got = events(base, var, name, resamples=b)["uncertainty"]["test_sample_variance"] * 4 / 5
            self.assertLess(abs(got - exact), 5 * math.sqrt((fourth - exact ** 2) / b), name)

    def test_interval_is_welch_satterthwaite_student_t(self):
        from scipy.stats import t
        for same_seeds, level in ((True, 0.95), (False, 0.9)):
            base, var = pair(seed=7, groups=25)                # 12 rows and both classes in each group
            if not same_seeds:
                var = {("score_x" + k[6:] if k.startswith("score_") else k): v for k, v in var.items()}
                del var["score_x0"]
            r = events(base, var, level=level)
            y = base["label"]
            a = [scipy_auc(v, y) for k, v in base.items() if k.startswith("score_")]
            b = [scipy_auc(v, y) for k, v in var.items() if k.startswith("score_")]
            if same_seeds:
                parts = [(np.var(np.subtract(b, a), ddof=1) / 4, 3)]
            else:
                parts = [(np.var(a, ddof=1) / 4, 3), (np.var(b, ddof=1) / 3, 2)]
            self.assertEqual(r["paired"], same_seeds)
            self.assertAlmostEqual(r["uncertainty"]["seed_variance"], sum(v for v, _ in parts), delta=1e-14)
            parts.append((r["uncertainty"]["test_sample_variance"], 24))
            total = sum(v for v, _ in parts)
            dof = total ** 2 / sum(v ** 2 / d for v, d in parts)
            self.assertAlmostEqual(r["uncertainty"]["dof"] / dof, 1, delta=1e-9)
            half = t.ppf(0.5 + level / 2, dof) * math.sqrt(total)
            d = np.mean(b) - np.mean(a)
            self.assertAlmostEqual(r["mean_difference"], d, delta=1e-12)
            for value, expected in zip(r["interval"], (d - half, d + half)):
                self.assertAlmostEqual(value, expected, delta=2e-8 * half)

    def test_detectable_effect_is_seen_with_80_percent_at_every_level(self):
        """Oracle: the tail of Student's density, integrated here. A true difference of this size leaves the interval above zero
        unless the estimate is lower by more than the effect minus the half width."""
        base, var = pair(seed=7, groups=25)
        for level in (0.8, 0.9, 0.95, 0.99, 0.999):
            r = events(base, var, level=level)
            u = r["uncertainty"]
            half = (r["interval"][1] - r["interval"][0]) / 2
            start = (r["minimum_detectable_effect"] - half) / math.sqrt(u["test_sample_variance"] + u["seed_variance"])
            grid, k = np.linspace(start, start + 400, 2000001), u["dof"]
            density = np.exp(math.lgamma((k + 1) / 2) - math.lgamma(k / 2) - (k + 1) / 2 * np.log1p(grid ** 2 / k)) / math.sqrt(k * math.pi)
            self.assertAlmostEqual(float((density[1:] + density[:-1]).sum() / 2 * (grid[1] - grid[0])), 0.2, delta=1e-5, msg=str(level))

    def effect_in_standard_errors(self):
        """(level, degrees of freedom, detectable effect, half width) for scores per event, the last two in standard errors."""
        base, var = pair(seed=7, groups=25)
        for level in (0.5, 0.8, 0.95, 0.99, 0.999):
            r = events(base, var, level=level)
            error = math.sqrt(r["uncertainty"]["test_sample_variance"] + r["uncertainty"]["seed_variance"])
            yield level, r["uncertainty"]["dof"], r["minimum_detectable_effect"] / error, (r["interval"][1] - r["interval"][0]) / 2 / error

    def test_detectable_effect_against_scipy(self):
        """sci-fix EVENT-DETECTABLE-EFFECT-LEVEL, independent implementation: scipy.stats.t. The estimate, true effect plus noise, leaves zero outside in
        80% of the cases. Negative control: not so with the effect of 95%, the rule before the fix, at another level."""
        from scipy import stats
        for level, dof, effect, _ in self.effect_in_standard_errors():
            with self.subTest(level=level):
                chance, before = (float(stats.t(dof, loc=e).sf(stats.t.isf((1 - level) / 2, dof))) for e in (effect, stats.t.isf(0.025, dof) + stats.t.isf(0.2, dof)))
                self.assertAlmostEqual(chance, 0.8, delta=1e-6)
                self.assertEqual(abs(before - 0.8) > 0.1, level != 0.95)

    def test_detectable_effect_against_the_integral_of_sympy(self):
        """sci-fix EVENT-DETECTABLE-EFFECT-LEVEL, symbolic: SymPy integrates the density of its own StudentT, from the half width up it is the tail of
        the level, from half width minus effect up it is 80%."""
        import sympy as sp
        from sympy.stats import StudentT, density
        t = sp.Symbol("t", real=True)
        for level, dof, effect, half in self.effect_in_standard_errors():
            law = density(StudentT("T", sp.Float(dof)))(t)

            def above(start):
                return float(sp.Integral(law, (t, start, 0)).evalf() + sp.Rational(1, 2))
            with self.subTest(level=level):
                self.assertAlmostEqual(above(half), (1 - level) / 2, delta=1e-6)
                self.assertAlmostEqual(above(half - effect), 0.8, delta=1e-6)

    def test_detectable_effect_beyond_the_half_width_does_not_depend_on_the_level(self):
        """Invariant: the level moves the end of the interval, not the spread of the estimate."""
        beyond = [effect - half for _, _, effect, half in self.effect_in_standard_errors()]
        self.assertLess(max(beyond) - min(beyond), 1e-9)

    def test_a_rare_class_sets_the_degrees_of_freedom(self):
        base, var = pair(seed=2, n=2000, spread=0.0)
        for arm in (base, var):
            arm["label"] = (np.arange(2000) < 12).astype(int)
        self.assertLess(events(base, var)["uncertainty"]["dof"], 11.5)

    def test_invariances(self):
        base, var = pair(seed=4, groups=25, signed=True)
        r = events(base, var)

        def same(other, sign=1.0):
            self.assertAlmostEqual(other["mean_difference"], sign * r["mean_difference"], delta=1e-12)
            for key in ("test_sample_variance", "seed_variance"):
                self.assertAlmostEqual(other["uncertainty"][key], r["uncertainty"][key], delta=1e-12)

        order = np.random.default_rng(0).permutation(300)
        same(events({k: v[order] for k, v in base.items()}, var))                       # rows are matched by id
        same(events({k: v[order] for k, v in base.items()}, {k: v[order] for k, v in var.items()}))
        same(events(*({**x, "id": np.char.add("run7-", x["id"])} for x in (base, var))))
        same(events(*({**x, "weight": 8.0 * x["weight"]} for x in (base, var))))
        same(events(*({k: np.exp(v) if k.startswith("score_") else v for k, v in x.items()} for x in (base, var))))
        same(events(var, base), -1.0)

    def test_integer_weights_equal_copies_in_the_group_of_the_original(self):
        base, var = pair(seed=6)
        copies = np.arange(300) % 3 + 1
        r = np.repeat(np.arange(300), copies)
        for metric in ("auc", "rmse"):
            a = events(*({**x, "weight": copies, "group": x["id"]} for x in (base, var)), metric)
            b = events(*({**{k: v[r] for k, v in x.items()}, "group": x["id"][r],
                          "id": np.array([f"{i:05d}" for i in range(r.size)])} for x in (base, var)), metric)
            for key in ("test_sample_variance", "seed_variance"):
                self.assertAlmostEqual(a["uncertainty"][key] / b["uncertainty"][key], 1, delta=1e-9)

    def test_direction_follows_the_metric(self):
        base, var = pair(seed=8, shift=0.0)
        y = base["label"].astype(float)
        for s in range(4):
            noise = np.random.default_rng(s).normal(size=300)
            base[f"score_{s}"], var[f"score_{s}"] = y + 0.5 * noise, y + 0.1 * noise
        for metric, lower in (("auc", False), ("rmse", True)):
            r = events(base, var, metric)
            self.assertGreater(r["mean_difference"], 0, metric)
            self.assertEqual(r["lower_is_better"], lower)
            self.assertTrue(cmr.verdict(r)[0].startswith("Supported"), metric)
            self.assertIn("better", cmr.verdict(r)[0])

    def test_two_seeds_come_with_a_warning(self):
        for seeds, warned in ((2, True), (3, False)):
            base, var = pair(seed=8, seeds=seeds, shift=0.0)
            text = " ".join(cmr.verdict(events(base, var)))
            self.assertEqual("only 2 seeds" in text, warned, text)

    def test_size_with_equal_models_and_with_grouped_events(self):
        """Equal models on 400 events; in the second case 20 groups share an offset of the score. A 5% test claims a
        difference in more than 13 of 100 toys with probability 5e-4 (binomial). Without the group column the second
        case fails, so the toy can see a wrong variance."""
        def claims(offset, use_groups):
            hits = 0
            for toy in range(100):
                rng = np.random.default_rng([20261228, toy])
                base, var = (table(rng, n=400, seeds=3, groups=20, spread=0.02) for _ in range(2))
                for arm in (base, var):
                    group = np.arange(400) // 20
                    common = rng.normal(0, offset, 20)[group] * (2 * arm["label"] - 1)
                    arm["group"] = group
                    arm.update({k: v + common for k, v in arm.items() if k.startswith("score_")})
                    if not use_groups:
                        del arm["group"]
                hits += events(base, var, resamples=200)["interval_excludes_zero"]
            return hits
        self.assertLessEqual(claims(0.0, False), 13)
        self.assertLessEqual(claims(0.5, True), 13)
        self.assertGreater(claims(0.5, False), 13)


def write(folder, name, columns):
    path = Path(folder) / name
    if path.suffix == ".npz":
        np.savez(path, **columns)
    else:
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(zip(*columns.values()))
    return path


def cli(*args, env=None):
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                          timeout=600, env=env)


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = folder.name
        self.base, self.var = pair(seed=9, n=60, groups=20)

    def files(self, base, var, suffix=".npz"):
        return ("--baseline-events", write(self.folder, "b" + suffix, base),
                "--variant-events", write(self.folder, "v" + suffix, var))

    def refused(self, *args, says):
        r = cli(*args)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["status"], "rejected")
        self.assertIn("status_label", out)
        self.assertIn(says, out["error"])

    def test_both_file_formats_give_the_same_report_with_every_field_of_the_interface(self):
        reports = []
        for suffix in (".npz", ".csv"):
            r = cli(*self.files(self.base, self.var, suffix), "--status", "synthetic", "--json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            reports.append(json.loads(r.stdout))
        self.assertEqual(reports[0], reports[1])
        out = reports[0]
        self.assertEqual((out["status"], out["status_label"], out["comparison_kind"], out["metric"]),
                         ("ok", "synthetic", "per-event", "auc"))
        self.assertEqual(set(out["uncertainty"]),
                         {"test_sample_variance", "seed_variance", "dof", "n_groups", "n_seeds", "resamples"})
        self.assertEqual((out["uncertainty"]["n_groups"], out["uncertainty"]["n_seeds"]), (20, 4))
        self.assertEqual(out["defaults_used"],
                         {"metric": "auc", "level": 0.95, "resamples": 2000, "seed": 0, "weight": 1})
        seeds = json.loads(cli("--baseline", 1, 2, 3, "--variant", 2, 3, 5, "--json").stdout)
        self.assertEqual(seeds["comparison_kind"], "seed-scores")
        self.assertLessEqual(set(seeds), set(out))                  # the present fields are all there
        self.assertIn("test sample", cli(*self.files(self.base, self.var)).stdout)

    def test_the_text_names_the_level_of_the_interval_and_of_the_effect(self):
        for options, interval, effect in (((), "95% interval", "(5% two-sided, 80% power)"),
                                          (("--level", 0.999), "99.9% interval", "(0.1% two-sided, 80% power)")):
            text = cli(*self.files(self.base, self.var), *options).stdout
            self.assertIn(f"\n{interval}: ", text)
            self.assertIn(f"the {interval} on the difference", text)
            self.assertIn(effect, text)
        for options, interval, effect in (((), "95% interval", "(5% two-sided, 80% power)"),
                                          (("--level", 0.999), "99.9% interval", "(0.1% two-sided, 80% power)")):
            text = cli("--baseline", 1, 2, 3, "--variant", 0, 3, 5, *options).stdout
            self.assertIn(f"\n{interval}: ", text)
            self.assertIn(f"the {interval} on the difference", text)
            self.assertIn(f"the smallest effect that a {interval} reliably shows", text)
            self.assertIn(effect, text)

    def test_input_that_contradicts_the_interface_is_refused(self):
        b, v = self.base, self.var
        n = 60

        def put(arm, column, value, row=3):
            values = np.array(arm[column], dtype=object if isinstance(value, str) else float)
            values[row] = value
            return {**arm, column: values.astype(str) if isinstance(value, str) else values}

        def without(arm, *names):
            return {k: x for k, x in arm.items() if k not in names}

        cases = [
            (b, put(v, "id", "other"), "same ids"), (put(b, "id", "e00000"), v, "unique"),
            (b, put(v, "label", 0.0), "label"), (put(b, "label", 2.0), v, "0 or 1"),
            (b, {**v, "weight": np.full(n, 2.0)}, "weight"), (b, without(v, "group"), "group"),
            (b, put(v, "group", "g7"), "group"), (put(b, "group", ""), v, "empty"),
            (put(b, "group", "NaN"), v, "nan"), (put(b, "id", "nan"), v, "nan"),
            (put(b, "score_1", math.nan), v, "finite"), (without(b, "score_1", "score_2", "score_3"), v, "two"),
            (without(b, "id"), v, "id"), (without(b, "label"), v, "label"),
            ({**b, "label": np.ones(n), }, {**v, "label": np.ones(n)}, "both classes"),
            ({**b, "weight": np.full(n, -1.0)}, {**v, "weight": np.full(n, -1.0)}, "positive"),
        ]
        for i, (x, y, says) in enumerate(cases):
            for suffix in (".npz", ".csv"):
                with self.subTest(case=i, suffix=suffix):
                    self.refused(*self.files(x, y, suffix), says=says)
        self.refused(*self.files({**b, "score_1": np.ones(5)}, v), says="rows")
        self.refused(*self.files({**b, "score_1": np.array([{}] * n, dtype=object)}, v), says="score_1")
        good = self.files(b, v)
        for says, args in (("both", good[:2]), ("one kind", (*good, "--baseline", 1, 2)),
                           ("--metric", ("--baseline", 1, 2, "--variant", 1, 2, "--metric", "auc")),
                           ("rmse", (*good, "--metric", "rmse", "--no-lower-is-better")),
                           ("level", (*good, "--level", 1.5)), ("resamples", (*good, "--resamples", 5))):
            self.refused(*args, says=says)
        for name, content in (("x.npz", b"no zip"), ("y.npz", b""), ("z.csv", b""), ("w.csv", b"id,id\n1,2\n"),
                              ("u.csv", b"id,label\n1\n"), ("t.txt", b"id"), ("s.csv", b"\xff\xfe\x00")):
            Path(self.folder, name).write_bytes(content)
            self.refused("--baseline-events", Path(self.folder, name), *good[2:], says="")
        encrypted = bytearray(Path(good[1]).read_bytes())            # the flag bit of encryption, in both zip headers
        for mark, offset in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            start = encrypted.find(mark)
            while start >= 0:
                encrypted[start + offset] |= 1
                start = encrypted.find(mark, start + 4)
        Path(self.folder, "locked.npz").write_bytes(encrypted)
        self.refused("--baseline-events", Path(self.folder, "locked.npz"), *good[2:], says="readable")
        self.refused("--baseline-events", Path(self.folder, "absent.npz"), *good[2:], says="absent")

    def test_no_verdict_is_exit_3_and_inconclusive(self):
        n = 40
        y = np.arange(n) % 2
        ids = np.arange(n)
        rare = {"id": ids, "label": (ids < 2).astype(int)}
        one = {"id": ids, "label": y, "group": np.zeros(n)}
        flat = {"id": ids, "label": y}
        noise = np.random.default_rng(0).normal(size=(4, n))
        for name, common, base, var in (
                ("undefined resamples", rare, noise[:2], noise[2:]), ("one group", one, noise[:2], noise[2:]),
                ("no spread", flat, np.zeros((2, n)), np.array([y, y]))):
            files = self.files({**common, "score_0": base[0], "score_1": base[1]},
                               {**common, "score_0": var[0], "score_1": var[1]})
            for flags in ((), ("--json",)):
                with self.subTest(name, flags=flags):
                    r = cli(*files, *flags)
                    self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
                    out = json.loads(r.stdout)
                    self.assertEqual((out["status"], out["verdict"]), ("incomplete", "inconclusive"))
                    self.assertTrue(out["reason"])

    def test_seed_scores_need_no_numpy_and_events_say_that_it_is_missing(self):
        block = Path(self.folder, "blocked", "numpy")
        block.mkdir(parents=True)
        (block / "__init__.py").write_text("raise ImportError('blocked by the test')\n")
        env = {**os.environ, "PYTHONPATH": str(block.parent)}
        r = cli("--baseline", 1, 2, 3, "--variant", 2, 3, 5, "--json", env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = cli(*self.files(self.base, self.var), env=env)
        self.assertEqual(r.returncode, 3, r.stdout + r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "missing-dependency")


if __name__ == "__main__":
    unittest.main()
