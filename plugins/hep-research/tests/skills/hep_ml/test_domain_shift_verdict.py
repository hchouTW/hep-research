"""Verdicts of domain_shift_report.py: a change of correlation between features is found, and the split test behind the
classifier verdict has a valid null; with a group column the p-values of the distances count groups, not rows. Oracles:
SciPy's log-likelihood ratio of correlated Gaussians, scipy.stats.brunnermunzel, mannwhitneyu and ttest_ind, and the
enumeration of all resamples of nine groups. The classes named ...Oracle run on the version before the fix too: they use
only its command line and output keys. All inputs are SYNTHETIC."""
import contextlib
import importlib.util
import io
import itertools
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import optimize, stats

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-ml" / "scripts"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
import domain_shift_report as dsr  # noqa: E402

HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
RETURNED_KEYS = {"status", "reason", "rejects", "auc", "auc_se", "t", "dof", "p", "perfect_separation", "n_test_groups",
                 "n_train_rows", "n_columns", "critical_auc", "classifier", "alpha", "seed", "n_eff_test_groups",
                 "n_train_rows_per_sample", "reason_detail", "n_eff_train_rows_per_sample"}


def report(reference: dict, target: dict, *extra) -> tuple[int, dict]:
    """Exit code and JSON output of the script for two samples given as column dictionaries."""
    with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
        paths = [Path(folder) / "reference.npz", Path(folder) / "target.npz"]
        for path, columns in zip(paths, (reference, target)):
            np.savez(path, **columns)
        names = [c for c in reference if c.startswith("x")]
        code = dsr.main(["--reference", str(paths[0]), "--target", str(paths[1]), "--features", ",".join(names),
                         "--control-sample", "SYNTHETIC control region", "--status", "synthetic", *map(str, extra)])
    return code, json.loads(out.getvalue(), parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))


def columns(x, **more) -> dict:
    return {**{f"x{i}": x[:, i] for i in range(x.shape[1])}, **more}


def flag_in_single_rows(rng):
    """Two samples of 2,000 rows: a flag in 1% and in 4% of the rows, and a Gaussian."""
    return [np.c_[(rng.random(2000) < p).astype(float), rng.normal(size=2000)] for p in (0.01, 0.04)]


def gaussian_pair(rng, n: int, correlation: float):
    """A reference with independent unit Gaussians and a target with the given correlation."""
    return rng.normal(size=(n, 2)), rng.multivariate_normal([0, 0], [[1, correlation], [correlation, 1]], n)


class CorrelationChangeOracle(unittest.TestCase):
    """A change of correlation at equal marginals."""

    def test_auc_agrees_with_the_likelihood_ratio(self):
        """Third-party oracle: by the Neyman-Pearson lemma no classifier beats the likelihood ratio, and a logistic fit
        with products of features can represent it for Gaussians. SciPy's densities and rank test give its AUC on
        400,000 other rows. Tolerance 0.01 for the mean of four draws, whose standard error is 0.002."""
        for correlation in (0.5, 0.8):
            with self.subTest(correlation=correlation):
                rng = np.random.default_rng(71)
                r, t = gaussian_pair(rng, 200000, correlation)
                null = stats.multivariate_normal([0, 0], np.eye(2))
                other = stats.multivariate_normal([0, 0], [[1, correlation], [correlation, 1]])
                ratio = [other.logpdf(x) - null.logpdf(x) for x in (r, t)]
                expected = stats.mannwhitneyu(ratio[1], ratio[0]).statistic / (len(r) * len(t))
                got = []
                for _ in range(4):
                    r, t = gaussian_pair(rng, 20000, correlation)
                    _, out = report(columns(r), columns(t))
                    got.append(out["domain_shift"]["result"]["classifier_auc"])
                self.assertAlmostEqual(np.mean(got), expected, delta=0.01)

    def test_change_of_correlation_is_a_shift(self):
        rng = np.random.default_rng(72)
        for correlation in (0.3, 0.8):
            with self.subTest(correlation=correlation):
                r, t = gaussian_pair(rng, 20000, correlation)
                code, out = report(columns(r), columns(t))
                self.assertIs(out["shift_detected"], True)
                self.assertEqual(code, 1)


class SplitTest(unittest.TestCase):
    """The function split_test: keys, null, invariances and the cases in which it does not run."""

    def setUp(self):
        self.rng = np.random.default_rng(73)

    def split(self, xr, xt, wr=None, wt=None, gr=None, gt=None, **options):
        wr = np.ones(len(xr)) if wr is None else wr
        wt = np.ones(len(xt)) if wt is None else wt
        out = dsr.split_test(xr, wr, gr, xt, wt, gt, **{"alpha": 0.05, "seed": 5, **options})
        self.assertEqual(set(out), RETURNED_KEYS)
        json.dumps(out, allow_nan=False)
        self.assertEqual(out["status"] == "not-run", out["reason"] is not None)
        self.assertEqual(out["status"] == "not-run", out["rejects"] is None)
        return out

    def test_statistic_equals_the_brunner_munzel_test(self):
        """Third-party oracle for single rows with unit weights: SciPy's rank test of P(x < y) = 1/2 uses the same
        statistic and degrees of freedom (seen through the p-value), through ranks instead of influence terms. Rounded
        scores give ties."""
        for digits in (1, 12):
            a, b = self.rng.normal(size=150).round(digits), self.rng.normal(0.2, 1.7, 90).round(digits)
            got = dsr.auc_test(a, np.ones(150), np.arange(150), b, np.ones(90), np.arange(90), 0.05)
            expected = stats.brunnermunzel(a, b, alternative="less")
            np.testing.assert_allclose(got["t"], expected.statistic, rtol=1e-9)
            np.testing.assert_allclose(got["p"], expected.pvalue, rtol=1e-9)

    def test_group_of_equal_rows_counts_like_one_weighted_row(self):
        a, b = self.rng.normal(size=40), self.rng.normal(0.3, 1, 30)
        na, nb = self.rng.integers(1, 6, 40), self.rng.integers(1, 6, 30)
        single = dsr.auc_test(a, na.astype(float), np.arange(40), b, nb.astype(float), np.arange(30), 0.05)
        rows = dsr.auc_test(np.repeat(a, na), np.ones(na.sum()), np.repeat(np.arange(40), na),
                            np.repeat(b, nb), np.ones(nb.sum()), np.repeat(np.arange(30), nb), 0.05)
        for key in ("auc", "auc_se", "t", "dof", "p", "critical_auc"):
            self.assertAlmostEqual(single[key], rows[key], places=10)

    def test_standard_error_leaves_out_one_group_at_a_time(self):
        """Third-party oracle: SciPy's rank statistic gives the AUC of all rows and of the rows without each group. The
        delete-one-group variance of each sample is (n - 1) / n sum (u - mean u)^2 of the changes u. One group of each
        sample holds half of the rows."""
        sizes = np.array([200, 60, 40, 35, 30, 25, 10])
        k = np.repeat(np.arange(7), sizes)
        a, b = (self.rng.normal(size=400) + self.rng.normal(0, 0.7, 7)[k] for _ in range(2))

        def auc(x, y):
            return stats.mannwhitneyu(y, x).statistic / (len(x) * len(y))

        variance = 0.0
        for changes in ([auc(a[k != g], b) for g in range(7)], [auc(a, b[k != g]) for g in range(7)]):
            variance += 6 * np.var(changes)
        got = dsr.auc_test(a, np.ones(400), k, b, np.ones(400), k, 0.05)
        np.testing.assert_allclose(got["auc"], auc(a, b), rtol=1e-12)
        np.testing.assert_allclose(got["auc_se"], np.sqrt(variance), rtol=1e-9)
        self.assertLess(got["dof"], 3)
        self.assertAlmostEqual(got["n_eff_test_groups"]["target"], 400 ** 2 / np.sum(sizes ** 2), places=10)

    def test_critical_auc_is_the_edge_of_the_rejection(self):
        x, y = gaussian_pair(self.rng, 2000, 0.3)
        out = self.split(x, y)
        self.assertEqual(out["rejects"], out["auc"] > out["critical_auc"])
        self.assertEqual(out["rejects"], out["p"] < 0.05)
        rows = np.arange(300)
        a, b = self.rng.normal(size=300), self.rng.normal(0.1, 2, 300)
        got = dsr.auc_test(a, np.ones(300), rows, b, np.ones(300), rows, 0.05)
        self.assertAlmostEqual(stats.t.sf((got["critical_auc"] - 0.5) / got["auc_se"], got["dof"]), 0.05, places=10)

    def test_rank_sum_test_equals_scipy(self):
        """Third-party oracle: SciPy's rank-sum test with the normal approximation, ties and unequal sizes included."""
        for digits in (0, 12):
            a, b = self.rng.normal(size=150).round(digits), self.rng.normal(0.2, 1.7, 40).round(digits)
            for scale in (1.0, 3.5):  # a common factor of the weights does not matter
                p, critical = dsr.rank_sum_test(a, np.full(150, scale), b, np.ones(40), 0.05)
                expected = stats.mannwhitneyu(b, a, alternative="greater", method="asymptotic", use_continuity=False)
                np.testing.assert_allclose(p, expected.pvalue, rtol=1e-9)
                auc = expected.statistic / 6000
                np.testing.assert_allclose(critical - 0.5, (auc - 0.5) * stats.norm.isf(0.05) / stats.norm.isf(p), rtol=1e-9)
        self.assertEqual(dsr.rank_sum_test(np.ones(9), np.ones(9), np.ones(9), np.ones(9), 0.05), (1.0, None))

    def test_rank_sum_test_with_weights_that_depend_on_the_score(self):
        """Analytic: with the same fractions in both samples the variance of the AUC is the sum over the samples of
        sum w^2 (u - 1/2)^2 / (sum w)^2, u = fraction below plus half of the ties. The rows with the score 1 weigh 5."""
        variance, samples = 0.0, []
        for rows in (400, 100):
            s = (np.arange(rows) < rows // 10).astype(float)
            w = np.where(s > 0, 5.0, 1.0)
            high = w[s > 0].sum() / w.sum()
            u = np.where(s > 0, 1 - high / 2, (1 - high) / 2)
            variance += np.sum(w ** 2 * (u - 0.5) ** 2) / w.sum() ** 2
            samples += [s, w]
        p, critical = dsr.rank_sum_test(*samples, 0.05)
        effective = sum(samples[i].sum() ** 2 / (samples[i] ** 2).sum() for i in (1, 3))
        self.assertAlmostEqual(critical - 0.5, stats.norm.isf(0.05) * math.sqrt(variance * effective / (effective - 1)), places=12)
        self.assertAlmostEqual(p, 0.5, places=9)

    def test_missing_rare_value_is_no_shift(self):
        """A value in 1% of the reference that is missing in 100 target rows: the target scores have no spread at all."""
        x, y = np.zeros((5000, 1)), np.zeros((100, 1))
        x[::100] = 1
        out = self.split(self.rng.permutation(x), y)
        self.assertEqual((out["status"], out["rejects"]), ("ok", False))
        self.assertGreater(out["critical_auc"], 0.5 + 0.01)

    def test_same_seed_same_result_and_group_order_does_not_matter(self):
        x, y = gaussian_pair(self.rng, 1000, 0.4)
        g, h = np.repeat(np.arange(20), 50), np.repeat([f"run{i}" for i in range(20)], 50)
        first = self.split(x, y, gr=g, gt=h)
        self.assertEqual(first, self.split(x, y, gr=g, gt=h))
        order = self.rng.permutation(1000)
        shuffled = self.split(x[order], y, gr=g[order], gt=h)
        self.assertAlmostEqual(first["auc"], shuffled["auc"], places=9)
        self.assertAlmostEqual(first["t"], shuffled["t"], places=7)
        self.assertNotEqual(first["auc"], self.split(x, y, gr=g, gt=h, seed=6)["auc"])

    def test_shared_group_stays_on_one_side(self):
        """A feature that names the run separates nothing when shared runs stay together: the test half holds the same
        runs in both samples. Integer and text spellings of a label are the same label."""
        g = np.repeat(np.arange(30), 20)
        held_r, held_t = dsr.held_out_rows(g, np.array([str(i) for i in g]), len(g), len(g), 3, True)
        self.assertEqual(set(g[held_r]), set(g[held_t]))
        self.assertEqual(len(set(g[held_r])), 15)
        self.assertFalse(set(g[held_r]) & set(g[~held_r]))
        held_r, held_t = dsr.held_out_rows(g, g, len(g), len(g), 3, False)
        self.assertNotEqual(set(g[held_r]), set(g[held_t]))

    def test_perfect_separation_and_constant_scores(self):
        x = self.rng.normal(size=(200, 1))
        out = self.split(x, x + 100)
        self.assertTrue(out["perfect_separation"])
        self.assertTrue(out["rejects"])
        self.assertEqual((out["auc"], out["t"], out["dof"]), (1.0, None, None))
        self.assertLess(out["p"], 1e-30)  # of the rank-sum test
        out = self.split(np.ones((200, 1)), np.ones((200, 1)))
        self.assertFalse(out["perfect_separation"])
        self.assertFalse(out["rejects"])
        self.assertEqual((out["auc"], out["p"], out["t"], out["dof"]), (0.5, 1.0, None, None))

    def test_reasons_for_not_running(self):
        x, y = gaussian_pair(self.rng, 400, 0.0)
        g = np.repeat(np.arange(8), 50)
        self.assertEqual(self.split(x, y, gr=g, gt=g)["status"], "ok")
        self.assertEqual(self.split(x, y, gt=np.minimum(g, 6))["reason"], "too-few-groups")
        one_large = np.maximum(np.arange(400) - 200, 0) // 10  # 20 labels, but one holds half of the rows
        refused = self.split(x, y, gr=g, gt=one_large)
        self.assertEqual(refused["reason"], "too-few-groups")
        self.assertIn("target: 20 groups count as 3.5 of equal size, 8 are needed. More groups", refused["reason_detail"])
        wide = self.rng.normal(size=(300, 10))
        self.assertEqual(self.split(wide, wide)["reason"], "too-few-rows-per-column")
        self.assertEqual(self.split(wide, wide, pairs=[(0, 1)])["status"], "ok")
        beside = self.split(self.rng.normal(size=(5000, 5)), self.rng.normal(size=(30, 5)))  # 15 rows, 21 columns
        self.assertEqual((beside["reason"], beside["n_train_rows_per_sample"]["target"]), ("too-few-rows-per-column", 15))
        w = np.r_[np.full(12, 200.0), np.ones(988)]  # 1,000 rows count as 24, so about 12 in each half, for 21 columns
        heavy = self.split(self.rng.normal(size=(1000, 5)), self.rng.normal(size=(1000, 5)), wr=w)
        self.assertEqual(heavy["reason"], "too-few-rows-per-column")
        counted = heavy["n_eff_train_rows_per_sample"]["reference"]
        self.assertTrue(4 < counted < 21, counted)
        self.assertIn(f"reference: 500 training rows count as {counted:.1f} of equal weight, 21 are needed", heavy["reason_detail"])
        self.assertNotIn("target", heavy["reason_detail"])
        many = self.rng.normal(size=(1500, 51))
        self.assertEqual(self.split(many, many)["reason"], "too-many-pairs")
        self.assertEqual(self.split(many, many, pairs=[(0, 50)])["n_columns"], 104)
        with mock.patch.object(dsr, "MAX_NEWTON_STEPS", 1):
            self.assertEqual(self.split(x, y + 1)["reason"], "not-converged")
        with mock.patch.dict(sys.modules, {"xgboost": None}):
            self.assertEqual(self.split(x, y, classifier="bdt")["reason"], "missing-dependency")

    def test_does_not_run_without_the_power_to_reject(self):
        """One run with 30% of the rows in both test halves gives fewer than 2 degrees of freedom. Eight runs whose rows all
        have one of two values give a critical AUC above 1 at an error rate of 1%. Both keep the critical value and give no verdict."""
        k = np.repeat(np.arange(20), np.r_[815, np.full(19, 100)])
        seen = set()
        for seed in range(12):
            out = self.split(self.rng.normal(size=(len(k), 2)), self.rng.normal(size=(len(k), 2)) + 1, gr=k, gt=k, seed=seed)
            seen.add(out["status"])
            self.assertEqual(out["status"] == "not-run", out["dof"] < 2)
            self.assertTrue(out["status"] == "ok" or "degrees of freedom, 2 are needed" in out["reason_detail"])
        self.assertEqual(seen, {"ok", "not-run"})
        g = np.repeat(np.arange(8), 50)
        two = (g % 4 < 2).astype(float)[:, None]
        out = [self.split(two, two, gr=g, gt=g, seed=seed, alpha=0.01, same_group_kind=False)
               for seed in range(12)]
        self.assertTrue(all((o["critical_auc"] or 0) < 1 for o in out if o["status"] == "ok"))
        unreachable = [o for o in out if (o["critical_auc"] or 0) >= 1]
        self.assertTrue(unreachable)
        self.assertTrue(all("even a complete separation" in o["reason_detail"] for o in unreachable))

    @staticmethod
    def unequal_groups(rng):
        """Scores with ties, weights and codes of 6 and 5 groups of different size; the weights of the second sample are larger."""
        out = []
        for sizes, move, factor in (([1, 2, 3, 4, 5, 6], 0, 1), ([6, 1, 4, 2, 3], 2, 3)):
            k = np.repeat(np.arange(len(sizes)), sizes)
            out += [rng.integers(0, 8, len(k)) + rng.integers(0, 3, len(sizes))[k] + float(move), factor * rng.uniform(0.2, 2, len(k)), k]
        return out

    def test_dealt_groups_against_all_deals(self):
        """All 462 ways to choose 5 of 11 groups, each with the AUC by its definition, give the exact p-value and critical AUC."""
        for seed in range(4):
            sr, wr, kr, st, wt, kt = self.unequal_groups(np.random.default_rng([90, seed]))
            s, w, k = np.r_[sr, st], np.r_[wr, wt], np.r_[kr, kt + 6]
            above = (s[:, None] > s) + 0.5 * (s[:, None] == s)
            every = []
            for chosen in itertools.combinations(range(11), 5):
                t = np.isin(k, chosen)
                every.append(w[t] @ above[np.ix_(t, ~t)] @ w[~t] / w[t].sum() / w[~t].sum())
            exact = np.mean(np.array(every) >= every[-1] - 1e-12)  # the last one is the choice of the data
            p, critical, draws = dsr.dealt_groups_test(sr, wr, kr, st, wt, kt, 0.005, np.random.default_rng(seed))
            self.assertEqual(draws, 10000)
            self.assertLess(abs(p - exact), 5 * math.sqrt(exact * (1 - exact) / draws) + 2 / draws)
            for level in (0.01, 0.1):
                critical = dsr.dealt_groups_test(sr, wr, kr, st, wt, kt, level, np.random.default_rng(seed))[1]
                low, high = np.quantile(every, [1 - 1.6 * level, 1 - 0.4 * level], method="inverted_cdf")
                self.assertTrue(low <= critical + 1e-9 and critical <= high + 1e-9, (level, low, critical, high))
            scaled = dsr.dealt_groups_test(sr, 1e-9 * wr, kr, st, 1e-9 * wt, kt, 0.005, np.random.default_rng(seed))
            self.assertAlmostEqual(scaled[0], p, places=12)  # a factor for all weights changes nothing
        p, critical, _ = dsr.dealt_groups_test(0 * sr, wr, kr, 0 * st, wt, kt, 0.05, np.random.default_rng(1))  # all deals are alike
        self.assertEqual(p, 1.0)
        self.assertAlmostEqual(critical, 0.5, places=12)
        self.assertIsNone(dsr.dealt_groups_test(sr, wr, kr, st, wt, kt, 1 / 462, np.random.default_rng(1)))
        self.assertIsNotNone(dsr.dealt_groups_test(sr, wr, kr, st, wt, kt, 1 / 461, np.random.default_rng(1)))

    def runs(self, few=10, many=50, move=0.0, flag=None, seed=1):
        rng = np.random.default_rng([91, seed])
        k = np.repeat(np.arange(few + many), 100)
        x = rng.normal(size=(len(k), 2)) + 0.1 * rng.normal(size=(few + many, 2))[k]
        if flag:
            x[:, 1] = (rng.random(few + many) < flag)[k]
        inside = k < few
        x[inside, 0] += move
        return dict(Xr=x[~inside], wr=np.ones((~inside).sum()), gr=k[~inside], Xt=x[inside], wt=np.ones(inside.sum()), gt=k[inside])

    def test_parts_of_one_population(self):
        """10 runs beside 50 moved by 1: not decided against all laws, found when all runs come from one population."""
        moved = self.runs(move=1.0)
        plain = dsr.split_test(**moved, alpha=0.01, seed=0)
        self.assertEqual((plain["status"], plain["reason"], set(plain)), ("not-run", "too-few-groups", RETURNED_KEYS))
        self.assertEqual(plain, dsr.split_test(**moved, alpha=0.01, seed=0, one_population=False))
        found = dsr.split_test(**moved, alpha=0.01, seed=0, one_population=True)
        self.assertEqual((found["status"], found["rejects"], found["condition_for_few_groups"]), ("ok", True, "permutation"))
        self.assertAlmostEqual(found["p"], 1 / 5001)  # none of 5,000 deals reaches it
        self.assertLess(found["critical_auc"], found["auc"])
        with self.assertRaisesRegex(ValueError, "one_population needs groups of one kind"):
            dsr.split_test(**moved, alpha=0.01, seed=0, one_population=True, same_group_kind=False)

    def test_which_condition_was_used(self):
        def used(sample, alpha=0.05, **limits):
            with mock.patch.dict(vars(dsr), limits):
                return dsr.split_test(**sample, alpha=alpha, seed=0, one_population=True)
        moved = self.runs(move=1.0)
        similar = self.runs(25, 25, flag=0.1)  # similar numbers of groups: nothing to add
        self.assertEqual(used(similar), {**dsr.split_test(**similar, alpha=0.05, seed=0), "condition_for_few_groups": None})
        self.assertEqual(used(moved, MAX_DEALT_GROUPS=30)["condition_for_few_groups"], "permutation")
        for out in (used(moved, 0.01, MAX_DEALT_GROUPS=29), used(moved, 0.01, MAX_DEALS=4999)):
            self.assertEqual((out["condition_for_few_groups"], out["status"]), ("missed-groups", "not-run"))
        self.assertIsNone(used({**moved, "gr": None, "gt": None})["condition_for_few_groups"])
        for few, many, alpha, status in ((8, 14, 0.01, "ok"), (8, 14, 0.002, "not-run")):  # 330 ways to deal 4 and 7 groups
            out = used(self.runs(few, many), alpha)
            self.assertEqual((out["status"], out["condition_for_few_groups"]), (status, "permutation"))
        self.assertIn("7 and 4 groups: at most 500 ways to deal them out", out["reason_detail"])

    def test_draws_when_nothing_is_rejected(self):
        """The verdict is that of all draws; fewer are taken only if the other two tests do not reject."""
        original, seen = dsr.dealt_groups_test, set()
        for seed, few, many, alpha, move, draws in ((0, 20, 40, 0.001, 1.0, 50000), (1, 20, 40, 0.001, 0.0, 2000), (2, 20, 40, 0.0003, 0.0, 2000), (3, 40, 100, 0.0003, 1.0, 166667),
                                                    (4, 40, 100, 0.05, 0.0, 2000), (5, 8, 14, 0.004, 0.0, 12500)):  # the last: 330 ways, so all draws
            sample = self.runs(few, many, move=move, seed=seed)
            found = dsr.split_test(**sample, alpha=alpha, seed=seed, one_population=True)
            with mock.patch.object(dsr, "dealt_groups_test", side_effect=lambda *a, coarse: original(*a)):
                full = dsr.split_test(**sample, alpha=alpha, seed=seed, one_population=True)
            self.assertEqual([found[k] for k in ("status", "rejects", "auc")], [full[k] for k in ("status", "rejects", "auc")])
            self.assertEqual((found["permutation_draws"], full["permutation_draws"]), (draws, max(2000, math.ceil(50 / alpha))))
            seen.add(found["rejects"])
        self.assertEqual(seen, {True, False})

    def test_perfect_deal_among_few_draws(self):
        """Two draws that are both the perfect deal would give a critical AUC of 1 and so no verdict: the other draws are then taken too."""
        rng, scores, w = np.random.default_rng(5), np.arange(26.0), np.ones(26)
        place = np.ones((2, 26))
        place[:, 20:] = 0
        draws = mock.Mock(random=mock.Mock(side_effect=lambda shape: place if shape[0] == 2 else rng.random(shape)))
        with mock.patch.object(dsr, "MIN_RESAMPLES", 2):
            p, critical, number = dsr.dealt_groups_test(scores[:20], w[:20], scores[:20], scores[20:], w[20:], scores[20:], 0.0049, draws, coarse=True)
        self.assertEqual(number, math.ceil(50 / 0.0049))
        self.assertLess(critical, 1)

    def test_groups_of_different_size_are_named(self):
        """Mean sizes that differ twice or more, by rows or by weight, are named with the larger side; the verdict does not depend on it."""
        rng = np.random.default_rng(92)
        for sizes, weight, ratio, larger in (((100, 100), 1.0, None, None), ((190, 100), 1.0, None, None), ((200, 100), 1.0, 2.0, "target"), ((30, 120), 1.0, 4.0, "reference"),
                                             ((100, 100), 3.0, 3.0, "target")):
            kt, kr = np.repeat(np.arange(12), sizes[0]), np.repeat(np.arange(12, 72), sizes[1])
            sample = dict(Xr=rng.normal(size=(len(kr), 2)), wr=np.ones(len(kr)), gr=kr, Xt=rng.normal(size=(len(kt), 2)), wt=np.full(len(kt), weight), gt=kt)
            out = dsr.split_test(**sample, alpha=0.05, seed=0, one_population=True)
            self.assertEqual(out["condition_for_few_groups"], "permutation")
            self.assertEqual("group_size_note" in out, ratio is not None)
            if ratio:
                self.assertAlmostEqual(out["group_size_ratio"], ratio)
                self.assertIn(f"the groups of the {larger} hold on average {ratio:.1f} times as many rows", out["group_size_note"])
            with mock.patch.object(dsr, "_group_sizes", return_value={}):
                plain = dsr.split_test(**sample, alpha=0.05, seed=0, one_population=True)
            self.assertEqual({k: v for k, v in out.items() if not k.startswith("group_size")}, plain)
            self.assertNotIn("group_size_note", dsr.split_test(**sample, alpha=0.05, seed=0))

    def test_flags_of_whole_runs_in_parts_of_one_population(self):
        """A flag shared by 10% of the runs: the spread between 5 held-out runs that all miss it is too small. 5% of 200 is 10, at most 22."""
        seen = {True: 0, False: 0}
        for seed in range(200):
            sample = self.runs(flag=0.1, seed=seed)
            found = dsr.split_test(**sample, alpha=0.05, seed=seed, one_population=True)
            self.assertEqual(found["rejects"], found["auc"] > found["critical_auc"])
            seen[True] += found["rejects"]
            with mock.patch.object(dsr, "side_with_few_groups", return_value=None):
                seen[False] += bool(dsr.split_test(**sample, alpha=0.05, seed=seed)["rejects"])
        self.assertLessEqual(seen[True], 22)
        self.assertGreater(seen[False], seen[True])

    def test_smallest_degrees_of_freedom(self):
        """Third-party oracle: SciPy's non-central t distribution. The two signals are derived in the lane record."""
        for level, signal, expected in ((0.00625, 10.36, 3), (0.025, 8.16, 2), (0.000625, 10.36, 5)):
            power = [stats.nct.sf(stats.t.isf(level, f), f, signal) for f in (expected - 1, expected)]
            self.assertTrue(power[0] < 0.95 <= power[1], power)
            self.assertEqual(dsr.smallest_dof(level, signal), expected)

    def test_bad_input_is_refused(self):
        x, one = np.zeros((20, 2)), np.ones(20)
        nan = x.copy()
        nan[3, 1] = np.nan
        good = {"Xr": x, "wr": one, "gr": None, "Xt": x, "wt": one, "gt": None, "alpha": 0.05, "seed": 0}
        for change in ({"Xr": nan}, {"Xt": x[:, :1]}, {"wr": -one}, {"wr": one[:5]}, {"wt": 0 * one}, {"alpha": 0},
                       {"classifier": "tree"}, {"pairs": "some"}, {"pairs": [(0, 0)]}, {"pairs": [(0, 2)]},
                       {"gr": np.zeros(3)}, {"gt": np.array([""] * 20)}, {"gt": np.array(["7", "NaN"] * 10)}, {"gt": np.full(20, np.nan)}, {"seed": 1.5}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                dsr.split_test(**{**good, **change})

    @unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
    def test_bdt_finds_a_change_that_pairs_cannot_show(self):
        """The sign of x0 x1 x2 is fixed in the target: every single feature and every pair keeps its distribution."""
        r, t = self.rng.normal(size=(2, 8000, 3))
        t[:, 2] = np.abs(t[:, 2]) * np.sign(t[:, 0] * t[:, 1])
        self.assertFalse(self.split(r, t)["rejects"])
        found = self.split(r, t, classifier="bdt")
        self.assertTrue(found["rejects"])
        self.assertGreater(found["auc"], 0.7)
        self.assertEqual(found, self.split(r, t, classifier="bdt"))


class Verdict(unittest.TestCase):
    """shift_detected joins the feature distances and the split test, each at half the error rate."""

    def test_large_shifts_are_found(self):
        rng = np.random.default_rng(74)
        for features, rows, shift in ((10, 600, 1.0), (2, 2000, 6.0)):
            with self.subTest(features=features, shift=shift):
                code, out = report(columns(rng.normal(size=(rows, features))),
                                   columns(rng.normal(shift, 1, (rows, features))))
                self.assertEqual((code, out["shift_detected"], out["domain_shift"]["status"]), (1, True, "checked"))
                self.assertEqual(out["verdict"], "shift")
        self.assertEqual(out["not_run"], [])

    def test_no_decision_when_a_test_cannot_run(self):
        rng = np.random.default_rng(75)
        with tempfile.TemporaryDirectory() as folder:
            block = Path(folder) / "block.json"
            code, out = report(columns(rng.normal(size=(300, 10))), columns(rng.normal(size=(300, 10))),
                               "--domain-shift-out", block)
            written = json.loads(block.read_text())["domain_shift"]
        self.assertEqual((code, out["status"], out["verdict"]), (3, "incomplete", "inconclusive"))
        self.assertIsNone(out["shift_detected"])
        self.assertEqual([(t["test"], t["reason"]) for t in out["not_run"]], [("classifier", "too-few-rows-per-column")])
        self.assertIn("300 training rows of both samples together, 660 are needed", out["not_run"][0]["detail"])
        self.assertNotIn("remark", written["result"])
        self.assertEqual(written["status"], "not-checked")
        self.assertIn("ks_d", written["result"]["per_feature"]["x0"])

    def test_declared_outcome_beside_no_decision_gets_a_remark(self):
        rng = np.random.default_rng(87)
        few, many = columns(rng.normal(size=(300, 10))), columns(rng.normal(size=(3000, 10)))
        for sample, decided in ((few, False), (many, True)):
            _, out = report(sample, sample, "--outcome", "no-shift")
            self.assertEqual("remark" in out, not decided)
            self.assertEqual(out["domain_shift"]["result"].get("remark"), out.get("remark"))
            self.assertEqual(out["domain_shift"]["outcome"], "no-shift")

    def test_critical_distance_of_rows(self):
        """SciPy's asymptotic distribution gives the critical distance. Three rows per sample cannot reach it."""
        x = np.random.default_rng(88).normal(size=(500, 1))
        _, out = report(columns(x), columns(x[:200]))
        root = math.sqrt(500 * 200 / 700)
        self.assertAlmostEqual(out["features"]["x0"]["ks"]["critical_d"],
                               stats.kstwobign.isf(0.025) / (root + 0.12 + 0.11 / root), places=9)
        _, out = report(columns(x[:3]), columns(x[:3] + 100))
        self.assertGreater(out["features"]["x0"]["ks"]["critical_d"], 1)
        self.assertEqual([t["reason"] for t in out["not_run"]], ["too-few-groups"] * 2)  # one word: a single row is a group
        self.assertIn("rows", out["not_run"][0]["detail"])

    def test_asymptotic_p_value_stays_beside_the_one_for_ties(self):
        """The asymptotic p-value of the distance stays what it was; a test that is right for ties decides."""
        rng = np.random.default_rng(94)
        for _ in range(4):
            _, out = report(*(columns(x) for x in flag_in_single_rows(rng)))
            root, ks = math.sqrt(1000), out["features"]["x0"]["ks"]
            self.assertAlmostEqual(ks["p"], stats.kstwobign.sf((root + 0.12 + 0.11 / root) * ks["d"]), places=9)
            self.assertEqual("x0" in out["drivers"], ks["d"] > ks["critical_d"])
        self.assertIsNone(out["features"]["x1"]["ks"]["p_ties"])
        self.assertEqual([out["features"][f]["ks"]["decided_by"] for f in ("x0", "x1")], ["ks.p_ties", "ks.p"])
        self.assertEqual(out["domain_shift"]["result"]["per_feature"]["x0"]["ks_decided_by"], "ks.p_ties")
        self.assertEqual((out["row_draws"], out["resamples"]), (2000, None))
        self.assertIn("2000 draws for features with ties", out["domain_shift"]["method"])

    def test_missing_heavy_value_is_marked(self):
        """2,000 unit rows with a value in 5% of them, beside 800 rows without it: one sample of unequal weights, whose row of
        that value would weigh 100, looks like a real loss. The verdict stays, the output says so. In 20 runs of 40 rows it
        is no shift either way: 20 runs can miss a value of 5%."""
        rng = np.random.default_rng(97)
        x = np.c_[np.repeat([1.0, 0.0], [100, 1900]), rng.normal(size=2000)]
        lost, spread = np.c_[np.zeros(800), rng.normal(size=800)], rng.lognormal(0, 0.1, 800)
        for extra, more, found in (((), {}, (1, ["x0"])), (("--target-group-column", "run"), {"run": np.arange(800) // 40}, (3, []))):
            for weights, marked in ((spread, True), (np.ones(800), False)):
                code, out = report(columns(x, w=np.ones(2000)), columns(lost, w=weights, **more), "--weight-column", "w", *extra)
                self.assertEqual((code, out["drivers"], "remark" in out), (*found, marked))
                self.assertEqual(out["domain_shift"]["result"].get("remark"), out.get("remark"))
        code, out = report(columns(lost, w=spread), columns(x, w=np.ones(2000)), "--weight-column", "w")
        self.assertIn("x0: the reference, which has unequal weights, has no row at 1, where the target holds 0.05 of its weight", out["remark"])

    def test_ordinary_shifts_are_not_marked(self):
        """Values that both samples have; a shift that stays without the absent value; a continuous feature, whose values all
        occur in one sample only. All with unequal weights."""
        rng = np.random.default_rng(98)
        w = rng.lognormal(0, 0.5, (2, 2000))
        a, b = flag_in_single_rows(rng)
        codes, others = rng.choice(3, 2000, p=(0.05, 0.6, 0.35)), rng.choice([1, 2], 2000, p=(0.3, 0.7))
        for x, y in ((a, b), (codes[:, None], others[:, None]), (rng.normal(size=(2000, 1)), rng.normal(0.3, 1, (2000, 1))),
                     (rng.normal(size=(2000, 1)), rng.normal(6, 1, (2000, 1)))):
            code, out = report(columns(x, w=w[0]), columns(y, w=w[1]), "--weight-column", "w")
            self.assertEqual((code, out["drivers"][0], "remark" in out), (1, "x0", False))

    def test_absent_tail_of_a_continuous_feature_is_marked(self):
        """The region above 1.6 is missing in the weighted sample; without it the two samples agree."""
        x, y = stats.norm.ppf((np.arange(4000) + 0.5) / 4000), stats.norm.ppf((np.arange(800) + 0.5) / 800 * stats.norm.cdf(1.6))
        text = dsr.absent_values(x, np.ones(4000), y, np.linspace(1, 1.01, 800), 0.05, 0.0125)
        self.assertRegex(text, "^the target, .* no row at 1.59[0-9]* to 3.6[0-9]*, where the reference holds 0.05[0-9]* of its weight$")
        self.assertIsNone(dsr.absent_values(x, np.ones(4000), y, np.ones(800), 0.05, 0.0125))

    def test_loss_of_a_value_in_the_middle(self):
        """The others keep their proportions: 45%, 10%, 45% become 50%, 0, 50%, a distance of 5%; the loss of the first
        makes 45%. Enumeration of the two distributions."""
        fractions = np.array([0.45, 0.1, 0.3, 0.15])
        for i, got in enumerate(dsr.distance_of_a_loss(fractions.tolist())):
            left = np.where(np.arange(4) == i, 0, fractions)
            self.assertAlmostEqual(got, np.abs(np.cumsum(left / left.sum()) - np.cumsum(fractions)).max(), places=12)
        self.assertEqual(dsr.distance_of_a_loss([1.0, 0.0]), [1.0, 0.0])
        rng = np.random.default_rng(99)
        _, out = report(*(columns(np.c_[np.repeat([0.0, 1.0, 2.0], [9 * n, 2 * n, 9 * n]), rng.normal(size=20 * n)]) for n in (100, 15)))
        few = out["features"]["x0"]["few_values"]
        self.assertTrue(0.05 < few["change_of_fraction_found"] < 0.1)  # below the 10% that the value holds
        self.assertEqual(few["loss_not_found"], [1.0])

    def test_few_values_without_a_test_say_nothing(self):
        rng = np.random.default_rng(100)
        _, out = report(columns(rng.integers(0, 2, (500, 1)).astype(float)), columns(rng.integers(0, 2, (5, 1)).astype(float)))
        few = out["features"]["x0"]["few_values"]
        self.assertEqual((few["values"], few["change_of_fraction_found"], few["loss_not_found"]), ([0.0, 1.0], None, None))
        self.assertIsNone(out["features"]["x0"]["ks"]["decided_by"])

    def test_few_values_say_what_could_be_found(self):
        """Three values with 1%, 59% and 40% of the reference. A constant feature has no critical distance."""
        rng = np.random.default_rng(95)
        x = np.repeat([-999.0, 0.0, 1.0], [10, 590, 400])
        _, out = report(columns(np.c_[x, np.ones(1000), rng.normal(size=1000)]), columns(np.c_[x, np.ones(1000), rng.normal(size=1000)]))
        few, ks = out["features"]["x0"]["few_values"], out["features"]["x0"]["ks"]
        self.assertEqual((few["values"], few["reference_fractions"]), ([-999.0, 0.0, 1.0], [0.01, 0.59, 0.4]))
        self.assertEqual((few["change_of_fraction_found"], ks["distinct_values"]), (ks["critical_d"], 3))
        self.assertTrue(0.03 < ks["critical_d"] < 0.08)
        self.assertEqual(few["loss_not_found"], [-999.0])
        self.assertIsNone(out["features"]["x1"]["ks"]["critical_d"])
        self.assertIsNone(out["features"]["x1"]["few_values"]["loss_not_found"])
        self.assertIsNone(out["features"]["x2"]["few_values"])
        self.assertEqual(out["domain_shift"]["result"]["per_feature"]["x0"]["few_values"], few)
        self.assertIs(out["shift_detected"], False)

    def test_period_of_weight_zero_has_no_distance(self):
        rng = np.random.default_rng(96)
        x, w = rng.normal(size=(400, 1)), np.r_[np.ones(300), np.zeros(100)]
        for extra in ((), ("--group-column", "run")):
            _, out = report(columns(x, w=np.ones(400), run=np.arange(400) // 10),
                            columns(x, w=w, run=np.arange(400) // 10, period=np.r_[np.zeros(300, int), np.ones(100, int)]),
                            "--period-column", "period", "--weight-column", "w", *extra)
            self.assertEqual(out["periods"]["1"]["x0"], {"ks_d": None, "ks_p": None})
            self.assertGreater(out["periods"]["0"]["x0"]["ks_p"], 0)

    def test_pairs_with_the_largest_change_of_correlation(self):
        rng = np.random.default_rng(76)
        r, t = rng.normal(size=(2, 20000, 4))
        t[:, 3] = 0.5 * t[:, 1] + np.sqrt(0.75) * t[:, 3]
        _, out = report(columns(r), columns(t), "--pairs", "x3:x1,x0:x2")
        first = out["pair_drivers"][0]
        self.assertEqual(sorted(first["features"]), ["x1", "x3"])
        expected = stats.pearsonr(t[:, 1], t[:, 3]).statistic - stats.pearsonr(r[:, 1], r[:, 3]).statistic
        self.assertAlmostEqual(first["difference"], expected, places=10)
        # variance of a Gaussian sample correlation: (1 - rho^2)^2 / n for each sample
        self.assertAlmostEqual(first["difference_se"], np.sqrt((1 + 0.75 ** 2) / 20000), delta=0.0003)
        self.assertEqual(len(out["pair_drivers"]), 2)
        self.assertEqual(out["classifier_test"]["n_columns"], 11)
        self.assertIn("three or more features", out["classifier_test"]["blind_to"])

    def test_options_are_checked(self):
        x = columns(np.random.default_rng(77).normal(size=(100, 2)))
        for extra in (("--pairs", "x0"), ("--pairs", "x0:x9"), ("--pairs", "x0:x0")):
            with self.subTest(extra=extra):
                code, out = report(x, x, *extra)
                self.assertEqual((code, out["status"]), (2, "rejected"))
        with mock.patch.dict(sys.modules, {"xgboost": None}):
            code, out = report(x, x, "--classifier", "bdt")
        self.assertEqual((code, out["status"]), (3, "missing-dependency"))

    def test_block_is_accepted_by_the_artifact_schema(self):
        from contracts import schema
        rng = np.random.default_rng(78)
        whole = json.loads((ROOT / "contracts" / "schemas" / "ext_ml_artifact.json").read_text())
        for rows in (100, 1000):
            _, out = report(columns(rng.normal(size=(rows, 5))), columns(rng.normal(size=(rows, 5))))
            self.assertTrue(schema.validate(out["domain_shift"], whole["properties"]["domain_shift"]).ok)


def runs(rng, prefix: str, offset: float, features: int = 2, groups: int = 20, rows=100, shift: float = 0.0):
    """One population in runs: unit Gaussians with a common Gaussian offset of every run in the first feature. rows: the
    number of rows of every run, or one number per run."""
    index = np.repeat(np.arange(groups), rows)
    x = rng.normal(size=(len(index), features))
    x[:, 0] += rng.normal(0, offset, groups)[index] + shift
    return columns(x, run=np.array([f"{prefix}{i}" for i in index]))


class ConstantFeatureOfALargeTable(unittest.TestCase):
    def test_it_changes_no_digit(self):
        """A constant feature carries no information: the classifier test gives the same numbers as with 0.5, whose standard deviation is exactly 0,
        and with weights the constant has no correlation. The rounding of a standard deviation passes 1e-12 of the value from about 100,000 rows on."""
        rng, rows = np.random.default_rng(3), 1_000_000
        first, second, weight = rng.normal(size=rows), 0.002 + rng.normal(size=rows), rng.uniform(0.5, 1.5, rows)

        def tested(value):
            both = (np.column_stack([x, np.full(rows, value)]) for x in (first, second))
            a, b = both
            return dsr.split_test(a, np.ones(rows), None, b, weight, None, alpha=0.01, seed=1)
        exact = tested(0.5)
        for value in (91.2, 1e5 + 0.1):
            self.assertEqual(tested(value), exact)
            for w in (np.ones(rows), weight):
                correlation = dsr._correlations(np.column_stack([first, np.full(rows, value)]), w)[0]
                self.assertEqual(np.isnan(correlation).tolist(), [[False, True], [True, True]])


class GroupedDataOracle(unittest.TestCase):
    """Rows of one run move together: the evidence is the number of runs."""

    @staticmethod
    def resampled_differences(ones, sizes):
        """Every value that a resample of whole groups can give, with its probability: all multisets of the groups with
        their multinomial probabilities. A group adds the change of the fraction of ones when it is left out, less the
        mean change, times sqrt((n - 1) / n). Also the degrees of freedom of the variance."""
        n, total = len(sizes), sizes.sum()
        change = ones.sum() / total - (ones.sum() - ones) / (total - sizes)
        change = math.sqrt((n - 1) / n) * (change - change.mean())
        chosen = np.array(list(itertools.combinations_with_replacement(range(n), n)))
        times = (chosen[:, :, None] == np.arange(n)).sum(axis=1)
        factorials = np.array([math.factorial(i) for i in range(n + 1)], dtype=float)
        chances = factorials[n] / factorials[times].prod(axis=1) / n ** n
        values, share = times @ change, sizes / total
        order = np.argsort(values)
        return values[order], chances[order], (share ** 2).sum() ** 2 / (share ** 4).sum() - 1

    def test_p_value_agrees_with_the_enumeration_of_all_resamples(self):
        """Exhaustive oracle: a two-valued feature has one cell boundary, so the distance is the difference of the
        fractions of ones. All 24310 x 24310 pairs of resamples of nine groups each, averaged over the factor
        sqrt(f / chi2(f)) of each sample (40 midpoint quantiles from SciPy), give the p-value. Tolerance: four standard
        deviations of the drawing of the resamples plus 1 / (B + 1)."""
        rng = np.random.default_rng(81)
        for shift in (0.0, 0.1, 0.2):
            with self.subTest(shift=shift):
                samples, exact = [], []
                for prefix, centre in (("a", 0.5 - shift / 2), ("b", 0.5 + shift / 2)):
                    sizes = rng.integers(80, 140, 9)
                    ones = rng.binomial(sizes, np.clip(centre + rng.normal(0, 0.12, 9), 0, 1))
                    samples.append({"x0": np.concatenate([np.arange(n) < k for n, k in zip(sizes, ones)]).astype(float),
                                    "run": np.repeat([f"{prefix}{i}" for i in range(9)], sizes)})
                    exact.append((*self.resampled_differences(ones, sizes), ones.sum() / sizes.sum()))
                (a, pa, fa, mean_a), (b, pb, fb, mean_b) = exact
                observed, below = abs(mean_a - mean_b) - 1e-12, np.concatenate([[0.0], np.cumsum(pb)])
                middle, expected = (np.arange(40) + 0.5) / 40, 0.0
                for scale_a in np.sqrt(fa / stats.chi2.ppf(middle, fa)):
                    for scale_b in np.sqrt(fb / stats.chi2.ppf(middle, fb)):
                        high = np.searchsorted(b, (scale_a * a + observed) / scale_b, "left")
                        low = np.searchsorted(b, (scale_a * a - observed) / scale_b, "right")
                        expected += (1 - float(pa @ (below[high] - below[low]))) / 1600
                _, out = report(*samples, "--group-column", "run")
                b_resamples = 2000
                delta = 4 * math.sqrt(expected * (1 - expected) / b_resamples) + 1 / (b_resamples + 1)
                self.assertAlmostEqual(out["features"]["x0"]["ks"]["p"], expected, delta=delta)

    def test_p_value_agrees_with_the_t_test_of_the_runs(self):
        """Third-party oracle: for a two-valued feature in runs of equal size the run fractions are the data, and SciPy's
        Welch test compares their means. Tolerance 0.02; 40,000 resamples give 0.0025."""
        rng = np.random.default_rng(84)
        for shift in (0.0, 0.08, 0.12):
            with self.subTest(shift=shift):
                samples, fractions = [], []
                for prefix, centre in (("a", 0.5 - shift / 2), ("b", 0.5 + shift / 2)):
                    ones = rng.binomial(100, centre + rng.normal(0, 0.1, 20))
                    samples.append({"x0": (np.arange(100) < ones[:, None]).astype(float).ravel(),
                                    "run": np.repeat([f"{prefix}{i}" for i in range(20)], 100)})
                    fractions.append(ones / 100)
                _, out = report(*samples, "--group-column", "run", "--seed", 5)
                extra = [] if "resamples" not in out else ["--resamples", 40000]
                _, out = report(*samples, "--group-column", "run", "--seed", 5, *extra)
                expected = stats.ttest_ind(*fractions, equal_var=False).pvalue
                self.assertAlmostEqual(out["features"]["x0"]["ks"]["p"], expected, delta=0.02)

    def test_false_alarms_with_one_large_run(self):
        """General result, as above: one run of 20 holds 80% of the rows. At most 10% true alarms: more than 17 of 100 have
        a probability of 1.0% (binomial). A refusal to decide is no alarm."""
        rng = np.random.default_rng(85)
        rows = np.r_[1900, np.full(19, 25)]
        alarms = sum(report(runs(rng, "a", 1.0, rows=rows), runs(rng, "b", 1.0, rows=rows),
                            "--group-column", "run")[1]["shift_detected"] is True for _ in range(100))
        self.assertLessEqual(alarms, 17)

    def test_false_alarms_with_few_dominating_rows(self):
        """General result, as above: one of 3,000 single rows holds 60% of the weight of its sample, the other sample is in
        runs, either way round. At most 10% true alarms: more than 8 of 40 have a probability of 1.5% (binomial)."""
        rng = np.random.default_rng(91)
        heavy = np.r_[2999 * 1.5, np.ones(2999)]
        for reference in (True, False):
            with self.subTest(heavy="reference" if reference else "target"):
                alarms = 0
                for _ in range(40):
                    single = columns(rng.normal(0, np.sqrt([1.09, 1.0]), (3000, 2)), w=heavy)
                    grouped = {**runs(rng, "a", 0.3), "w": np.ones(2000)}
                    pair, side = ((single, grouped), "target") if reference else ((grouped, single), "reference")
                    alarms += report(*pair, f"--{side}-group-column", "run", "--weight-column", "w")[1]["shift_detected"] is True
                self.assertLessEqual(alarms, 8)

    def test_false_alarms_with_a_rare_value(self):
        """General result, as above: the feature is 1 in 1% of the rows of both samples and 0 else. The target has 8 runs of
        10 rows, and most of these samples hold no 1 at all."""
        rng, alarms = np.random.default_rng(92), 0
        for _ in range(40):
            a, b = ((rng.random((n, 1)) < 0.01).astype(float) for n in (5000, 80))
            alarms += report(columns(a), columns(b, run=np.repeat(np.arange(8), 10)),
                             "--target-group-column", "run")[1]["shift_detected"] is True
        self.assertLessEqual(alarms, 8)

    def test_change_of_a_flag_in_single_rows_is_found(self):
        """General result: 1% against 4% in 2,000 rows each are 6 standard errors apart. No groups."""
        rng = np.random.default_rng(94)
        found = sum("x0" in report(*(columns(x) for x in flag_in_single_rows(rng)))[1]["drivers"] for _ in range(12))
        self.assertGreaterEqual(found, 11)

    def test_change_of_a_rare_value_in_runs_is_found(self):
        """General result: a flag in 1% against 4% of the rows, 20 runs of 100 rows without run-to-run offsets, is about 6
        standard errors. If it were found in 95%, fewer than 9 of 12 would have a probability below 0.1%."""
        rng, found = np.random.default_rng(93), 0
        for _ in range(12):
            a, b = (columns(np.c_[(rng.random(2000) < p).astype(float), rng.normal(size=2000)], run=np.repeat(np.arange(20), 100))
                    for p in (0.01, 0.04))
            found += report(a, b, "--group-column", "run")[1]["shift_detected"] is True
        self.assertGreaterEqual(found, 9)

    def test_no_shift_is_not_reported_without_the_power_to_see_one(self):
        """General result: a test that does not reject a complete separation cannot support "no shift". One run holds 25% or
        30% of the rows. At 10 sigma the distance test rejects or is listed as not run. At 1 sigma "no shift" is wrong; if
        its rate were 5%, more than 5 of 40 would have a probability of 1.4% (binomial)."""
        rng = np.random.default_rng(89)
        for share in (0.25, 0.3):
            with self.subTest(share=share):
                rows = np.r_[round(1900 * share / (1 - share)), np.full(19, 100)]
                _, out = report(runs(rng, "a", 0.3, rows=rows), runs(rng, "b", 0.3, rows=rows, shift=10.0),
                                "--group-column", "run")
                self.assertEqual(out["features"]["x0"]["ks"]["d"], 1.0)
                self.assertTrue("x0" in out["drivers"] or "feature-distances" in [t["test"] for t in out["not_run"]])
        missed = sum(report(runs(rng, "a", 0.3, rows=rows), runs(rng, "b", 0.3, rows=rows, shift=1.0),
                            "--group-column", "run")[1]["shift_detected"] is False for _ in range(40))
        self.assertLessEqual(missed, 5)

    def test_false_alarms_of_one_population_in_runs(self):
        """General result: a test at 5% nominal calls equal populations different in few cases. With at most 10% true
        alarms, more than 8 of 40 have a probability of 1.5% (binomial)."""
        rng = np.random.default_rng(82)
        alarms = sum(report(runs(rng, "a", 0.3), runs(rng, "b", 0.3), "--group-column", "run")[1]["shift_detected"]
                     for _ in range(40))
        self.assertLessEqual(alarms, 8)


def shared_flag(rng, p: float, groups: int, side: str = "target", rows: int = 50, single: int = 5000):
    """One population: a flag that whole groups share, with the probability p, and a Gaussian; the other sample has single
    rows. Returns reference, target and the option that names the group column."""
    index = np.repeat(np.arange(groups), rows)
    grouped = columns(np.c_[(rng.random(groups) < p)[index], rng.normal(size=len(index))], run=index)
    alone = columns(np.c_[rng.random(single) < p, rng.normal(size=single)])
    return *((alone, grouped) if side == "target" else (grouped, alone)), f"--{side}-group-column"


class GroupsInOneSampleOracle(unittest.TestCase):
    """A value that whole groups share, beside single rows, which cannot show that it comes in groups."""

    def test_false_alarms_with_a_value_that_groups_share(self):
        """General result: a test at 5% nominal calls equal populations different in few cases. With at most 10% true
        alarms, more than 8 of 40 have a probability of 1.5% (binomial)."""
        for seed, side, p, groups in ((201, "target", 0.02, 40), (202, "reference", 0.02, 40), (203, "target", 0.01, 100)):
            with self.subTest(side=side, p=p, groups=groups):
                rng, alarms = np.random.default_rng(seed), 0
                for _ in range(40):
                    a, b, option = shared_flag(rng, p, groups, side)
                    alarms += report(a, b, option, "run")[1]["shift_detected"] is True
                self.assertLessEqual(alarms, 8)

    def test_real_changes_beside_single_rows_are_found(self):
        """General result: each change is more than 6 standard errors of its groups, or 40 groups miss it with a probability
        below 1e-6."""
        rng, index = np.random.default_rng(204), np.repeat(np.arange(40), 50)
        flags = {(before, after): (rng.random(5000) < before, rng.random(2000) < after) for before, after in ((0.01, 0.045), (0.3, 0.0))}
        for pair in (*flags.values(), (rng.normal(size=5000), rng.normal(0.35, 1, 2000))):
            a, b = (columns(np.c_[x, rng.normal(size=len(x))]) for x in pair)
            b["run"] = index
            code, out = report(a, b, "--target-group-column", "run")
            self.assertEqual((code, out["drivers"]), (1, ["x0"]))
            code, out = report(b, a, "--reference-group-column", "run")
            self.assertEqual((code, out["drivers"]), (1, ["x0"]))

    def test_ratio_equals_the_direct_maximum(self):
        """The likelihood of the group fractions and the single rows, maximised over all laws on 0, 1 and the fractions seen,
        once with one mean for both samples and once free (SciPy, SLSQP)."""
        rows, seen = 200.0, 0.05
        for held in ([0.0, 0.1, 0.1, 0.2, 0.3, 0.5, 0.5, 0.9], [0.2, 0.25, 0.3, 0.3, 0.35, 0.4, 0.4, 0.45], [1.0] * 8, [0.0] * 6 + [1.0] * 2):
            with self.subTest(held=held):
                points = np.unique([0.0, 1.0, *held])
                count = np.array([held.count(v) for v in points], dtype=float)

                def loss(law):
                    p = law @ points
                    return -(count[count > 0] @ np.log(np.maximum(law[count > 0], 1e-300))
                             + rows * (seen * np.log(p) + (1 - seen) * np.log(1 - p)))

                start = (count + 1) / (count + 1).sum() * 0.5
                start[0] += 0.5
                best = optimize.minimize(loss, start, method="SLSQP", bounds=[(1e-12, 1)] * len(points), options={"ftol": 1e-13, "maxiter": 1000},
                                         constraints={"type": "eq", "fun": lambda law: law.sum() - 1})
                share = count[count > 0] / 8
                free = 8 * share @ np.log(share) + rows * (seen * np.log(seen) + (1 - seen) * np.log(1 - seen))
                ratio = dsr._log_likelihood_ratio(points[None], count[None], np.array([seen]), np.array([rows]))[0]
                self.assertAlmostEqual(ratio, free + best.fun, delta=1e-4 * (1 + ratio))


class GroupsInOneSample(unittest.TestCase):
    def missing(self, h=0.05, groups=40, rows=50, single=100000):
        """The value 1 in the fraction h of the single rows and in no group."""
        x = np.zeros(single)
        x[: round(h * single)] = 1
        return x, np.ones(single), np.zeros(groups * rows), np.ones(groups * rows), np.repeat(np.arange(groups), rows)

    def test_missing_value_has_the_probability_that_all_groups_miss_it(self):
        for rows in (2, 50):
            for h, groups in ((0.05, 40), (0.3, 20)):
                x, w, y, v, codes = self.missing(h, groups, rows)
                p, share = dsr.hidden_groups_test(y, v, codes, x, w)
                self.assertAlmostEqual(p / (2 * (1 - h) ** groups), 1, delta=0.02)  # two directions, one cut
                self.assertAlmostEqual(share, h, places=6)
        x, w, y, v, codes = self.missing()
        self.assertAlmostEqual(dsr.hidden_groups_test(y, v, codes, x, w, 1)[0], 0.95 ** 40, delta=0.002)
        self.assertEqual(dsr.hidden_groups_test(y, v, codes, x, w, -1)[0], 1.0)  # no more rows of the value

    def test_undecided_difference_is_neither_shift_nor_agreement(self):
        for side, other in (("target", "reference"), ("reference", "target")):
            with self.subTest(side=side):
                grouped = columns(np.zeros((2000, 1)), run=np.repeat(np.arange(40), 50))
                alone = columns((np.arange(5000) % 20 == 0).astype(float)[:, None])
                pair = (alone, grouped) if side == "target" else (grouped, alone)
                code, out = report(*pair, f"--{side}-group-column", "run")
                self.assertEqual((code, out["status"], out["verdict"], out["shift_detected"], out["drivers"]),
                                 (3, "incomplete", "inconclusive", None, []))
                self.assertEqual(out["domain_shift"]["status"], "not-checked")
                reason = {t["test"]: t for t in out["not_run"]}
                self.assertEqual({t["reason"] for t in out["not_run"]}, {"too-few-groups"})
                for text in (f"x0: only the {side} has groups, and its 40 groups may miss a value", "if 5.0% of all groups held other values",
                             f"More groups of the {side} settle it, or a group column for the {other}"):
                    self.assertIn(text, reason["feature-distances"]["detail"])
                self.assertIn("test half: only the", reason["classifier"]["detail"])
                ks = out["features"]["x0"]["ks"]
                self.assertEqual(ks["p"], ks["p_hidden_groups"])
                self.assertGreater(ks["d"], ks["critical_d"])

    def test_binned_chi2_is_not_below_the_same_limit(self):
        """5% of the single rows have a value that no group has, in a bin of its own."""
        rng = np.random.default_rng(205)
        x, y = rng.normal(size=(5000, 1)), rng.normal(size=(2000, 1))
        x[::20] = -9.0
        out = report(columns(x), columns(y, run=np.repeat(np.arange(40), 50)), "--target-group-column", "run", "--bins", "50")[1]
        self.assertGreater(out["features"]["x0"]["binned_chi2"]["p"], 0.0125)
        self.assertEqual(out["features"]["x0"]["binned_chi2"]["p"], out["features"]["x0"]["ks"]["p_hidden_groups"])

    def test_split_test_keeps_its_interface(self):
        """I5: the reason is one of its list; p is an upper limit at every level, also when nothing is rejected."""
        x, y = (np.arange(5000) % 50 == 0).astype(float)[:, None], np.zeros((2000, 1))
        g, one = np.repeat(np.arange(40), 50), np.ones
        for pair in (((x, one(5000), None), (y, one(2000), g)), ((y, one(2000), g), (x, one(5000), None))):
            out = dsr.split_test(*pair[0], *pair[1], alpha=0.025, seed=1)
            self.assertEqual((out["status"], out["reason"], out["rejects"], out["p"], out["t"], out["perfect_separation"]),
                             ("not-run", "too-few-groups", None, None, None, False))
            self.assertGreater(out["auc"], out["critical_auc"])
            small = dsr.split_test(*pair[0], *pair[1], alpha=1e-9, seed=1)
            self.assertEqual((small["status"], small["rejects"]), ("ok", False))
            self.assertGreater(small["p"], 0.3)  # 20 groups of the test half miss a value of 2% with a probability of 67%
            self.assertEqual(set(out), set(small))

    def test_scores_are_compared_in_the_direction_of_the_auc(self):
        """A difference that makes the target less target-like is none for the one-sided test of the AUC."""
        rng = np.random.default_rng(207)
        x, y, g = rng.normal(size=(5000, 1)), rng.normal(1.0, 1.0, (2000, 1)), np.repeat(np.arange(40), 50)
        for pair in ((x, None, y, g), (y, g, x, None)):
            out = dsr.split_test(pair[0], np.ones(len(pair[0])), pair[1], pair[2], np.ones(len(pair[2])), pair[3], alpha=0.025, seed=2)
            self.assertEqual((out["status"], out["rejects"]), ("ok", True))
            self.assertLess(out["p"], 1e-3)

    def test_grouped_side(self):
        runs_, single = np.array([0, 0, 1, 1]), np.arange(4)
        for pair, side in (((None, None), None), ((runs_, runs_), None), ((None, runs_), "target"), ((runs_, None), "reference"),
                           ((single, None), None), ((single, runs_), "target"), ((single, single), None)):
            self.assertEqual(dsr.grouped_side(*pair), side)

    def test_other_inputs_have_no_such_p_value(self):
        """Groups in both samples, and a column in which every row is its own group."""
        rng = np.random.default_rng(208)
        a, b = runs(rng, "a", 0.3), runs(rng, "b", 0.3)
        self.assertNotIn("p_hidden_groups", report(a, b, "--group-column", "run")[1]["features"]["x0"]["ks"])
        b["run"] = np.arange(2000)
        with mock.patch.object(dsr, "hidden_groups_test", side_effect=AssertionError("not for single rows")):
            report(columns(rng.normal(size=(2000, 2))), b, "--target-group-column", "run")

    def test_period_without_a_shared_value(self):
        rng = np.random.default_rng(209)
        x = np.c_[np.arange(5000) % 20 == 0, rng.normal(size=5000)]
        y = columns(np.c_[np.zeros(4000), rng.normal(size=4000)], run=np.repeat(np.arange(80), 50), era=np.repeat(["a", "b"], 2000))
        out = report(columns(x), y, "--target-group-column", "run", "--period-column", "era")[1]
        for era in "ab":
            self.assertGreater(out["periods"][era]["x0"]["ks_p"], 0.1)  # 2 x 0.95^40

    def test_more_groups_decide(self):
        """2 x 0.95^40 = 0.26 and 2 x 0.95^200 = 7e-5 on either side of the threshold 0.0125; few_values says the same."""
        rng = np.random.default_rng(210)
        x = columns(np.c_[np.arange(5000) % 20 == 0, rng.normal(size=5000)])
        for groups, drivers, lost in ((40, [], [1.0]), (200, ["x0"], [])):
            y = columns(np.c_[np.zeros(50 * groups), rng.normal(size=50 * groups)], run=np.repeat(np.arange(groups), 50))
            out = report(x, y, "--target-group-column", "run")[1]
            self.assertEqual((out["drivers"], out["features"]["x0"]["few_values"]["loss_not_found"]), (drivers, lost))

    def test_cuts(self):
        one = np.ones
        few = np.arange(20.0)
        self.assertEqual(dsr._comparison_cuts(few, one(20), few, one(20)).tolist(), few[:-1].tolist())
        rare = np.r_[np.zeros(1000), 1.0, 2.0]  # few values: all of them, however rare
        self.assertEqual(dsr._comparison_cuts(rare, one(1002), rare, one(1002)).tolist(), [0.0, 1.0])
        x = np.linspace(0, 1, 1001)
        cuts = dsr._comparison_cuts(x, one(1001), x, one(1001))
        np.testing.assert_allclose(cuts, np.arange(1, 10) / 10, atol=0.0011)
        spiked = np.r_[x, np.full(15, 0.5505)]  # 1.5% of one sample
        cuts = dsr._comparison_cuts(x, one(1001), spiked, one(1016))
        self.assertEqual(len(cuts), 11)
        self.assertEqual([c for c in cuts if 0.545 < c < 0.555], [0.55, 0.5505])

    def test_weights_reduce_the_single_rows(self):
        """Rows of the value that weigh 20 times the others count as fewer rows, so the evidence is smaller."""
        _, _, y, v, codes = self.missing()
        plain = dsr.hidden_groups_test(y, v, codes, np.repeat([1.0, 0.0], [120, 280]), np.ones(400))[0]
        heavy = dsr.hidden_groups_test(y, v, codes, np.repeat([1.0, 0.0], [6, 280]), np.repeat([20.0, 1.0], [6, 280]))[0]
        self.assertGreater(heavy, 30 * plain)

    def test_many_groups_are_binned_without_more_evidence(self):
        rng = np.random.default_rng(211)
        codes, weights = np.repeat(np.arange(3000), 10), rng.lognormal(0, 0.5, 30000)
        x, y = rng.normal(0.02, 1, 30000), rng.normal(size=20000)
        binned = dsr.hidden_groups_test(x, weights, codes, y, np.ones(20000))
        with mock.patch.object(dsr, "MAX_GROUP_FRACTIONS", 10 ** 6):
            full = dsr.hidden_groups_test(x, weights, codes, y, np.ones(20000))
        self.assertLess(full[0], 1)
        self.assertGreaterEqual(binned[0], full[0] * (1 - 1e-9))
        self.assertLess(math.log(binned[0] / full[0]), 0.1)


class UnequalNumbersOfGroupsOracle(unittest.TestCase):
    """A value that whole groups share, in few groups of one sample beside many small ones of the other."""

    def test_false_alarms_beside_many_small_groups(self):
        """General result: a test at 5% nominal calls equal populations different in few cases. With at most 10% true
        alarms, more than 8 of 40 have a probability of 1.5% (binomial)."""
        for seed, few_first in ((221, False), (222, True)):
            with self.subTest(few_first=few_first):
                rng, alarms = np.random.default_rng(seed), 0
                for _ in range(40):
                    pair = [columns(np.c_[(rng.random(groups) < 0.02)[index], rng.normal(size=len(index))], run=index)
                            for groups, index in ((600, np.repeat(np.arange(600), 5)), (40, np.repeat(np.arange(40), 50)))]
                    alarms += report(*(pair[::-1] if few_first else pair), "--group-column", "run")[1]["shift_detected"] is True
                self.assertLessEqual(alarms, 8)

    def test_real_changes_beside_many_small_groups_are_found(self):
        """General result: each change is more than 6 standard errors of the 40 groups, or they miss it with a probability
        below 1e-6."""
        rng, events, index = np.random.default_rng(223), np.repeat(np.arange(1500), 2), np.repeat(np.arange(40), 50)
        for x, y in ((rng.normal(size=3000), rng.normal(0.4, 1, 2000)), (rng.random(1500)[events] < 0.3, np.zeros(2000)),
                     (rng.random(3000) < 0.01, rng.random(2000) < 0.05)):
            a, b = columns(np.c_[x, rng.normal(size=3000)], run=events), columns(np.c_[y, rng.normal(size=2000)], run=index)
            for pair in ((a, b), (b, a)):
                code, out = report(*pair, "--group-column", "run")
                self.assertEqual((code, out["drivers"]), (1, ["x0"]))

    def test_ratio_of_two_free_laws_equals_the_direct_maximum(self):
        """The likelihood of the fractions of two samples of groups, maximised over all laws on 0, 1 and the fractions seen,
        once with one mean for both and once free (SciPy, SLSQP)."""
        for held, other in (([0.0, 0.1, 0.4, 0.5, 0.5, 0.9], [0.0, 0.0, 0.0, 0.05, 0.1, 0.1, 0.2, 0.3] * 2), ([1.0, 0.0, 0.0, 1.0], [0.0] * 9 + [1.0]),
                            ([0.3, 0.4, 0.35, 0.3], [0.1, 0.15, 0.2, 0.1, 0.12, 0.1]), ([0.2, 0.3], [0.0] * 5)):
            with self.subTest(held=held):
                points = [np.unique([0.0, 1.0, *y]) for y in (held, other)]
                count = [np.array([y.count(v) for v in q], dtype=float) for y, q in zip((held, other), points)]
                n = len(points[0])

                def loss(law):
                    return -sum(c[c > 0] @ np.log(np.maximum(part[c > 0], 1e-300)) for c, part in zip(count, (law[:n], law[n:])))

                start = np.concatenate([(c + 1) / (c + 1).sum() for c in count])
                best = optimize.minimize(loss, start, method="SLSQP", bounds=[(1e-12, 1)] * len(start), options={"ftol": 1e-13, "maxiter": 1000},
                                         constraints=[{"type": "eq", "fun": lambda law: law[:n].sum() - 1}, {"type": "eq", "fun": lambda law: law[n:].sum() - 1},
                                                      {"type": "eq", "fun": lambda law: law[:n] @ points[0] - law[n:] @ points[1]}])
                free = sum(c[c > 0] @ np.log(c[c > 0] / c.sum()) for c in count)
                ratio = dsr._log_likelihood_ratio(points[0][None], count[0][None], np.array([np.mean(other)]), None,
                                                  (points[1][None], count[1][None]))[0]
                self.assertAlmostEqual(ratio, free + best.fun, delta=1e-4 * (1 + ratio))


class UnequalNumbersOfGroups(unittest.TestCase):
    def pair(self, h=0.05, many=1000, few=40):
        """The value 1 in the fraction h of many groups of 2 rows and in none of the few groups of 50 rows."""
        return ((np.arange(many) < round(h * many)).astype(float).repeat(2), np.ones(2 * many), np.arange(many).repeat(2),
                np.zeros(50 * few), np.ones(50 * few), np.arange(few).repeat(50))

    def test_missing_value_has_the_likelihood_of_two_binomials(self):
        for many in (80, 1000):
            x, w, k, y, v, codes = self.pair(many=many)
            p, share = dsr.hidden_groups_test(y, v, codes, x, w, other_codes=k)
            common = 0.05 * many / (many + 40)
            log_ratio = many * (0.05 * math.log(0.05 / common) + 0.95 * math.log(0.95 / (1 - common))) - 40 * math.log(1 - common)
            self.assertAlmostEqual(p, min(1, 2 * math.exp(-log_ratio)), places=6)
            self.assertAlmostEqual(share, 0.05, places=6)
            for direction, expected in ((1, math.exp(-log_ratio)), (-1, 1.0)):
                self.assertAlmostEqual(dsr.hidden_groups_test(y, v, codes, x, w, direction, k)[0], expected, places=6)

    def test_groups_of_one_row_count_as_single_rows(self):
        """The free law of fractions 0 and 1 is the binomial one."""
        rng = np.random.default_rng(224)
        x, y, codes = rng.normal(size=400), rng.normal(0.2, 1, 800) + rng.normal(0, 0.2, 40).repeat(20), np.arange(40).repeat(20)
        alone, grouped = (dsr.hidden_groups_test(y, np.ones(800), codes, x, np.ones(400), other_codes=k) for k in (None, np.arange(400)))
        self.assertLess(alone[0], 0.9)
        np.testing.assert_allclose(grouped, alone, rtol=1e-6)

    def test_weights_that_depend_on_the_content(self):
        """Events of a normal law with the weights exp(x / 2) have the law of the runs, a normal one with the mean 0.5."""
        rng = np.random.default_rng(225)
        x, codes = rng.normal(size=4000), np.arange(2000).repeat(2)
        y, runs_ = rng.normal(0.5, 1, 2000), np.arange(40).repeat(50)
        self.assertGreater(dsr.hidden_groups_test(y, np.ones(2000), runs_, x, np.exp(x / 2), other_codes=codes)[0], 0.5)
        self.assertLess(dsr.hidden_groups_test(y, np.ones(2000), runs_, x, np.ones(4000), other_codes=codes)[0], 1e-6)
        # a rare heavy part has less evidence than its share of equal events
        flag, plain = (np.arange(2000) < 100).astype(float).repeat(2), (np.arange(2000) < 10).astype(float).repeat(2)
        p = [dsr.hidden_groups_test(np.zeros(2000), np.ones(2000), runs_, z, w, other_codes=codes)[0]
             for z, w in ((flag, np.ones(4000)), (plain, np.where(plain > 0, 1990 * 0.05 / 0.95 / 10, 1.0)))]
        self.assertGreater(p[1], p[0] * 1.1)

    def test_condition_starts_at_the_ratio_of_the_effective_numbers(self):
        def sample(groups, weight=1.0):
            w = np.ones(2 * groups)
            w[:2] = weight
            return w, np.arange(groups).repeat(2)

        few = dsr.side_with_few_groups
        self.assertEqual([few(*sample(40), *sample(n)) for n in (20, 26, 27, 40, 59, 60, 1000)],
                         ["target", "target", None, None, None, "reference", "reference"])
        self.assertIsNone(few(*sample(20), *sample(20)))
        self.assertEqual(few(*sample(20), *sample(20, 10.0)), "target")  # one group with a third of the weight: 6.8 groups
        single = (np.ones(5000), None)
        self.assertEqual((few(*single, *sample(40)), few(*sample(40), *single), few(*single, *single)), ("target", "reference", None))
        self.assertEqual(few(np.ones(50), np.arange(50), *sample(40)), "target")

    def test_undecided_difference_names_both_numbers_of_groups(self):
        x, _, k, y, _, codes = self.pair()
        many, one = columns(x[:, None], run=k), columns(y[:, None], run=codes)
        for pair, few, other in (((many, one), "target", "reference"), ((one, many), "reference", "target")):
            with self.subTest(few=few):
                code, out = report(*pair, "--group-column", "run")
                self.assertEqual((code, out["verdict"], out["shift_detected"], out["drivers"]), (3, "inconclusive", None, []))
                detail = {t["test"]: t["detail"] for t in out["not_run"]}
                for text in (f"the {other} has 1000 groups and the {few} 40 (effective numbers 1000 and 40), 25.0 times as many. From 1.5 times on",
                             "the 40 groups may miss a value", "if 5.0% of all groups held other values", f"More groups of the {few} settle it",
                             f"Merging groups of the {other} does not"):
                    self.assertIn(text, detail["feature-distances"])
                self.assertIn(f"test half: the {other} has 500 groups and the {few} 20", detail["classifier"])
                ks = out["features"]["x0"]["ks"]
                self.assertEqual(ks["p"], ks["p_hidden_groups"])
                self.assertGreater(ks["p"], 0.1)
                self.assertGreaterEqual(out["features"]["x0"]["binned_chi2"]["p"], ks["p"])

    def test_split_test_keeps_its_interface(self):
        """I5, as for groups in one sample."""
        x, w, k, y, v, codes = self.pair(0.02)
        for pair in (((x[:, None], w, k), (y[:, None], v, codes)), ((y[:, None], v, codes), (x[:, None], w, k))):
            out, small = (dsr.split_test(*pair[0], *pair[1], alpha=alpha, seed=1, same_group_kind=False) for alpha in (0.025, 1e-9))
            self.assertEqual((out["status"], out["reason"], out["rejects"], out["p"], out["t"]), ("not-run", "too-few-groups", None, None, None))
            self.assertEqual((small["status"], small["rejects"], set(small)), ("ok", False, set(out)))
            self.assertGreater(small["p"], 0.3)

    def test_similar_numbers_of_groups_are_not_changed(self):
        rng = np.random.default_rng(226)
        a, b = (columns(np.c_[z, rng.normal(size=len(z))], run=np.arange(n).repeat(50))
                for z, n in (((np.arange(59) < 12).astype(float).repeat(50), 59), (np.zeros(2000), 40)))
        with mock.patch.object(dsr, "hidden_groups_test", side_effect=AssertionError("not for similar numbers")):
            out = report(a, b, "--group-column", "run")[1]
        self.assertEqual(out["drivers"], ["x0"])
        self.assertNotIn("p_hidden_groups", out["features"]["x0"]["ks"])

    def test_period_with_few_groups(self):
        """80 groups in both samples, but 20 in one period: 5 groups of the reference with the value do not make a shift there."""
        rng = np.random.default_rng(227)
        flag = (np.arange(80) < 16).astype(float).repeat(50)
        a = columns(np.c_[flag, rng.normal(size=4000)], run=np.arange(80).repeat(50))
        b = columns(np.c_[flag * 0, rng.normal(size=4000)], run=np.arange(80).repeat(50), era=np.repeat(["a", "b", "b", "b"], 1000))
        b["x0"] = np.where(np.arange(4000) < 1000, 0.0, flag)
        out = report(a, b, "--group-column", "run", "--period-column", "era")[1]
        self.assertGreater(out["periods"]["a"]["x0"]["ks_p"], 0.0125)
        with mock.patch.object(dsr, "RATIO_OF_GROUPS", 100):
            self.assertLess(report(a, b, "--group-column", "run", "--period-column", "era")[1]["periods"]["a"]["x0"]["ks_p"], 0.0125)

    def test_more_groups_decide(self):
        """The loss of a value of 5% is found with 250 groups, not with 40; few_values says the same."""
        rng = np.random.default_rng(228)
        for few, drivers, lost in ((40, [], [1.0]), (250, ["x0"], [])):
            x, _, k, y, _, codes = self.pair(few=few)
            out = report(columns(np.c_[x, rng.normal(size=len(x))], run=k), columns(np.c_[y, rng.normal(size=len(y))], run=codes), "--group-column", "run")[1]
            self.assertEqual((out["drivers"], out["features"]["x0"]["few_values"]["loss_not_found"]), (drivers, lost))

    def test_error_of_the_larger_sample_counts(self):
        """12% of 150 groups against none of 40: beside an exact fraction 2 x 0.88^40 = 0.012 would be below the threshold 0.0125; with
        the 150 groups as binomial draws it is 0.022."""
        rng = np.random.default_rng(230)
        a = columns(np.c_[(np.arange(150) < 18).astype(float).repeat(10), rng.normal(size=1500)], run=np.arange(150).repeat(10))
        b = columns(np.c_[np.zeros(2000), rng.normal(size=2000)], run=np.arange(40).repeat(50))
        feature = report(a, b, "--group-column", "run")[1]["features"]["x0"]
        self.assertGreater(feature["ks"]["d"], feature["ks"]["critical_d"])
        self.assertAlmostEqual(feature["ks"]["p"], 0.0224, delta=0.0005)
        self.assertEqual(feature["few_values"]["loss_not_found"], [1.0])

    def test_weighted_groups_are_binned_without_more_evidence(self):
        rng = np.random.default_rng(229)
        codes, w = np.arange(3000).repeat(10), rng.lognormal(0, 0.5, 30000)
        x, y, runs_ = rng.normal(size=30000), rng.normal(0.08, 1, 10000), np.arange(100).repeat(100)
        binned = dsr.hidden_groups_test(y, np.ones(10000), runs_, x, w, other_codes=codes)[0]
        with mock.patch.object(dsr, "MAX_GROUP_FRACTIONS", 10 ** 6):
            full = dsr.hidden_groups_test(y, np.ones(10000), runs_, x, w, other_codes=codes)[0]
        self.assertLess(full, 1)
        self.assertGreaterEqual(binned, full * (1 - 1e-9))
        self.assertLess(math.log(binned / full), 0.1)


class GroupsOfDifferentKindsOracle(unittest.TestCase):
    def test_false_alarms_of_files_beside_runs(self):
        """One population: every file holds 2% of a flag in its independent rows, 2% of the runs hold only the flag. General result: a test at
        5% nominal calls equal populations different in few cases. With at most 10% true alarms, more than 8 of 40 have a
        probability of 1.5% (binomial)."""
        rng, alarms = np.random.default_rng(241), 0
        files, runs_ = np.arange(40).repeat(125), np.arange(40).repeat(50)
        for _ in range(40):
            a = columns(np.c_[rng.random(5000) < 0.02, rng.normal(size=5000)], job=files)
            b = columns(np.c_[(rng.random(40) < 0.02)[runs_], rng.normal(size=2000)], run=runs_)
            alarms += report(a, b, "--reference-group-column", "job", "--target-group-column", "run")[1]["shift_detected"] is True
        self.assertLessEqual(alarms, 8)


class GroupsOfDifferentKinds(unittest.TestCase):
    NAMES = "--reference-group-column", "job", "--target-group-column", "run"

    def pair(self, second="run"):
        """5% of the rows of each of 40 files have the value 1, no row of 40 runs."""
        rng = np.random.default_rng(242)
        a = columns(np.c_[np.arange(4000) % 20 == 0, rng.normal(size=4000)], job=np.arange(40).repeat(100))
        b = columns(np.c_[np.zeros(4000), rng.normal(size=4000)], **{second: np.arange(40).repeat(100)}, era=np.arange(4000) // 2000)
        return a, b

    def test_two_names_ask_for_the_condition_and_one_name_does_not(self):
        a, b = self.pair()
        code, out = report(a, b, *self.NAMES, "--period-column", "era")
        self.assertEqual((code, out["verdict"], out["drivers"]), (3, "inconclusive", []))
        feature, detail = out["features"]["x0"], {t["test"]: t["detail"] for t in out["not_run"]}["feature-distances"]
        for text in ("different names", "The target has 40 groups and the reference 40", "Each sample may miss a value", "take one column name in both",
                     "One name for groups of different kinds, such as files beside runs, gives false shifts"):
            self.assertIn(text, detail)
        self.assertEqual(feature["ks"]["p"], feature["ks"]["p_hidden_groups"])
        self.assertGreater(feature["ks"]["p"], 0.0125)
        self.assertGreater(feature["binned_chi2"]["p"], 0.0125)
        self.assertEqual(feature["few_values"]["loss_not_found"], [1.0])
        self.assertGreater(min(out["periods"][era]["x0"]["ks_p"] for era in out["periods"]), 0.0125)
        a, b = self.pair("job")
        code, one = report(a, b, "--group-column", "job")
        self.assertEqual((code, one["drivers"], one["features"]["x0"]["few_values"]["loss_not_found"]), (1, ["x0"], []))
        self.assertNotIn("p_hidden_groups", one["features"]["x0"]["ks"])

    def test_similar_numbers_in_every_order(self):
        """Also with the fewer groups in the sample that has the value."""
        x, y = (np.arange(4500) % 20 == 0).astype(float), np.zeros(4000)
        for k in (np.arange(45).repeat(100), np.arange(36).repeat(125)):
            a, b = columns(x[:, None], job=k), columns(y[:, None], run=np.arange(40).repeat(100))
            self.assertEqual(report(a, b, *self.NAMES)[1]["features"]["x0"]["few_values"]["loss_not_found"], [1.0])
            for pair, names in (((a, b), ("job", "run")), ((b, a), ("run", "job"))):
                out = report(*pair, "--reference-group-column", names[0], "--target-group-column", names[1])[1]
                self.assertEqual((out["verdict"], [t["reason"] for t in out["not_run"]]), ("inconclusive", ["too-few-groups"] * 2))

    def test_split_test_uses_the_kind(self):
        x, y, k = (np.arange(4000) % 20 == 0).astype(float)[:, None], np.zeros((4000, 1)), np.arange(40).repeat(100)
        two, one = (dsr.split_test(x, np.ones(4000), k, y, np.ones(4000), k + 100, alpha=0.025, seed=1, same_group_kind=same) for same in (False, True))
        self.assertEqual((two["status"], two["reason"], two["rejects"]), ("not-run", "too-few-groups", None))
        self.assertEqual((one["status"], one["rejects"], set(one)), ("ok", True, set(two)))

    def test_clear_changes_are_found(self):
        rng, k = np.random.default_rng(243), np.arange(40).repeat(50)
        for x, y in ((rng.normal(size=2000), rng.normal(0.7, 1, 2000)), (rng.random(2000) < 0.4, np.zeros(2000))):
            out = report(columns(x[:, None], job=k), columns(y[:, None], run=k), *self.NAMES)[1]
            self.assertEqual(out["drivers"], ["x0"])
            self.assertLess(out["features"]["x0"]["ks"]["p_hidden_groups"], 0.0125)

    def test_columns_of_single_rows_are_no_groups(self):
        w, k, runs_ = np.ones(100), np.arange(100), np.arange(50).repeat(2)
        self.assertIsNone(dsr.side_with_few_groups(w, k, w, k, False))
        self.assertEqual(dsr.side_with_few_groups(w, runs_, w, runs_, False), "target")
        self.assertIsNone(dsr.side_with_few_groups(w, runs_, w, runs_))


class GroupedData(unittest.TestCase):
    """Options and limits of the group bootstrap."""

    def setUp(self):
        self.rng = np.random.default_rng(83)

    def test_shift_beyond_the_run_offsets_is_found(self):
        code, out = report(runs(self.rng, "a", 0.3), runs(self.rng, "b", 0.3, shift=0.6), "--group-column", "run")
        self.assertEqual((code, out["drivers"], out["resamples"]), (1, ["x0"], 2000))

    def test_resamples_have_mean_zero_and_the_delete_one_group_variance(self):
        """Explicit deletion of each group gives the variance; the factor of a draw multiplies it by f / (f - 2), the
        variance of Student's t. One group holds 14% of the rows and 39% of the ones. 200,000 draws give the mean to 0.003
        and the variance to about 1%."""
        sizes, ones = np.array([60] + [20] * 19), np.array([48] + [4] * 19)
        cells = np.concatenate([np.arange(n) >= k for n, k in zip(sizes, ones)]).astype(int)
        total, share = sizes.sum(), sizes / sizes.sum()
        f = (share ** 2).sum() ** 2 / (share ** 4).sum() - 1
        self.assertGreater(f, 6)
        resampler = dsr._Resampler(cells, np.ones(total), np.repeat(np.arange(20), sizes), 2, np.random.default_rng(86))
        draws = np.concatenate([resampler.deviations(2000)[:, 0] for _ in range(100)])
        variance = 19 * np.var((ones.sum() - ones) / (total - sizes))
        self.assertLess(abs(draws.mean()), 0.02 * math.sqrt(variance))
        self.assertAlmostEqual(draws.var() / (variance * f / (f - 2)), 1, delta=0.05)

    def test_output_records_groups_blocks_and_cells(self):
        x = self.rng.normal(size=(6000, 1))
        reference, target = columns(x[:4000], run=np.arange(4000) // 2), columns(x[4000:].round(1), run=np.arange(2000) // 100)
        _, out = report(reference, target, "--group-column", "run")
        self.assertEqual((out["groups"]["reference"]["groups"], out["groups"]["reference"]["blocks"]), (2000, 1024))
        self.assertAlmostEqual(out["groups"]["reference"]["effective"], 2000, places=6)
        self.assertEqual((out["groups"]["target"]["groups"], out["groups"]["target"]["blocks"]), (20, 20))
        self.assertTrue(500 < out["features"]["x0"]["ks"]["cells"] <= 1024)
        self.assertEqual(out["limits"]["effective_groups_per_sample"], 8)
        self.assertEqual(out["domain_shift"]["result"]["groups"], out["groups"])

    def test_decides_with_moderately_unequal_runs(self):
        rows = np.tile([50, 100, 150], 8)
        a, b = (runs(self.rng, name, 0.3, groups=24, rows=rows) for name in "ab")
        code, out = report(a, b, "--group-column", "run")
        self.assertIn(code, (0, 1))
        self.assertAlmostEqual(out["groups"]["target"]["effective"], rows.sum() ** 2 / np.sum(rows ** 2), places=9)
        self.assertEqual(out["not_run"], [])

    def test_critical_distance_is_the_edge_of_the_rejection(self):
        found = set()
        for shift in (0.0, 0.2, 0.3, 0.4, 0.5, 0.8):
            _, out = report(runs(self.rng, "a", 0.3), runs(self.rng, "b", 0.3, shift=shift), "--group-column", "run")
            for ks in (f["ks"] for f in out["features"].values()):
                self.assertEqual(ks["p"] < out["feature_threshold"], ks["d"] > ks["critical_d"])
                found.add(ks["d"] > ks["critical_d"])
        self.assertEqual(found, {True, False})
        self.assertAlmostEqual(out["groups"]["target"]["dof"], 19, places=6)
        self.assertEqual((out["limits"]["dof_feature_distances"], out["limits"]["dof_classifier"]), (3, 2))

    def test_critical_distance_belongs_to_the_p_value(self):
        """With the same random numbers a level just above the p-value rejects and one just below does not."""
        k = np.repeat(np.arange(20), 50)
        x, y = (self.rng.normal(size=1000) + self.rng.normal(0, 0.4, 20)[k] for _ in range(2))

        def run(level):
            return dsr.bootstrap_p_values((x, np.ones(1000), k), (y, np.ones(1000), k), 20, 2000, np.random.default_rng(90),
                                          level=level)
        d, p = dsr.ks_test(x, np.ones(1000), y, np.ones(1000))["d"], run(0.05)["ks"]
        self.assertTrue(0.005 < p < 0.995, p)
        self.assertGreater(d, run(p * (1 + 1e-6))["critical_d"])
        self.assertLessEqual(d, run(p * (1 - 1e-6))["critical_d"] + 1e-12)

    def test_row_level_test_of_a_flag_agrees_with_the_binomials(self):
        """Exhaustive oracle with SciPy's binomial distribution: for a two-valued feature the distance is the difference of two
        fractions, with the pooled fraction in both samples. Tolerance four standard deviations of 40,000 draws. The critical
        distance is the edge of p < level. A common factor of the weights does not matter."""
        for n, m, ones, others in ((2000, 2000, 20, 38), (500, 80, 5, 3), (300, 80, 3, 0)):
            q = (ones + others) / (n + m)
            k, j = np.arange(n + 1), np.arange(m + 1)
            d = np.abs(k[:, None] / n - j / m)
            chance = np.outer(stats.binom.pmf(k, n, q), stats.binom.pmf(j, m, q))
            observed = abs(ones / n - others / m)
            expected = chance[d >= observed - 1e-12].sum()
            a, b = (np.arange(n) < ones).astype(int), (np.arange(m) < others).astype(int)
            for scale in (1.0, 0.3):
                p, critical = dsr.row_level_test(observed, (a, np.full(n, scale)), (b, np.ones(m)), 2, 40000, self.rng, 0.0125)
                self.assertAlmostEqual(p, expected, delta=4 * math.sqrt(expected * (1 - expected) / 40000) + 1 / 40001)
                self.assertLess(chance[d > critical].sum(), 0.0125 + 4 * math.sqrt(0.0125 / 40000))
                self.assertGreater(chance[d >= critical - 1e-9].sum(), 0.0125 - 4 * math.sqrt(0.0125 / 40000))

    def test_row_level_test_with_weights_that_depend_on_the_feature(self):
        """Analytic: a weighted fraction F has the variance sum w^2 (x - F)^2 / (sum w)^2. The rows with the value 1 weigh 20 in
        both samples, so the critical distance is z times the root of the sum. Tolerance 5%: Poisson counts of 200 and more."""
        variance, samples = 0.0, []
        for n in (40000, 20000):
            x = (np.arange(n) < n // 100).astype(int)
            w = np.where(x > 0, 20.0, 1.0)
            variance += np.sum(w ** 2 * (x - np.average(x, weights=w)) ** 2) / w.sum() ** 2
            samples.append((x, w))
        _, critical = dsr.row_level_test(0.0, *samples, 2, 40000, self.rng, 0.05)
        np.testing.assert_allclose(critical, stats.norm.isf(0.025) * math.sqrt(variance), rtol=0.05)

    def test_spread_of_a_value_that_a_sample_does_not_show(self):
        """By hand. The other sample has the weights 1, 1, 1, 9: n = 144 / 84, and its value 1 weighs 9 against 84 / 12 = 7 on
        average. Weights 1, 2, 1, 2 without the value 1: n = 3.6. Pooled fractions 0.8 and 0.2; the variances add up to 1 / n."""
        other, absent = (np.array([0, 0, 0, 1]), np.array([1.0, 1.0, 1.0, 9.0])), np.zeros(4, dtype=int)
        pooled = np.array([0.8, 0.2])
        content, variance = dsr.cell_spread(absent, np.array([1.0, 2.0, 1.0, 2.0]), *other, pooled)
        np.testing.assert_allclose(content, [1.0, 0.2])
        np.testing.assert_allclose(variance, np.array([1.0, 0.2 * 9 / 7]) / (1 + 0.2 * 9 / 7) / 3.6)
        content, variance = dsr.cell_spread(absent, np.full(4, 3.0), *other, pooled)  # equal weights are known everywhere
        np.testing.assert_allclose([content, variance], [pooled, pooled / 4])
        content, variance = dsr.cell_spread(*other, absent, np.ones(4), pooled)  # one row holds 3/4 of the weight
        # its own squares 3 / 144 and 81 / 144 against 0.8 / 7 / n and 0.2 x 9 / 7 / n: the larger ones are 0.8 / 12 and 81 / 144
        np.testing.assert_allclose(variance, np.array([0.8 / 12, 81 / 144]) / (0.8 / 12 + 81 / 144) * 84 / 144)

    def test_cells_are_merged_only_when_there_are_many(self):
        """Rare values keep their cells. 1,000 cells, the first with half of the content, become at most 256, and the first one
        shares its cell with no more than 1/256."""
        self.assertEqual(dsr._merged_cells(np.array([0.999, 0.0005, 0.0005])).tolist(), [0, 1, 2])
        content = np.r_[0.5, np.full(999, 0.5 / 999)]
        merged = dsr._merged_cells(content)
        self.assertTrue(100 < merged.max() + 1 <= 256)
        self.assertTrue((np.diff(merged) >= 0).all())
        self.assertLessEqual(np.bincount(merged, content)[0], 0.5 + 1 / 256)

    def test_false_alarms_with_a_heavy_row_in_a_tail(self):
        """General result: 5% zeros and an exponential tail, one of 3,000 single rows holds 20% of the weight, the other sample
        has 2,000 rows. At most 10% true alarms: more than 8 of 40 have a probability of 1.5% (binomial)."""
        rng, alarms = np.random.default_rng(97), 0
        for _ in range(40):
            a, b = (np.where(rng.random((n, 1)) < 0.95, rng.exponential(1.0, (n, 1)), 0.0) for n in (3000, 2000))
            alarms += "x0" in report(columns(a, w=np.r_[749.75, np.ones(2999)]), columns(b, w=np.ones(2000)),
                                     "--weight-column", "w")[1]["drivers"]
        self.assertLessEqual(alarms, 8)

    def test_row_level_test_of_a_continuous_feature(self):
        """Third-party: the critical distance of merged cells lies within 5% of SciPy's asymptotic one."""
        x = self.rng.permutation(4000)
        _, critical = dsr.row_level_test(0.0, (x[:2000], np.ones(2000)), (x[2000:], np.ones(2000)), 4000, 20000, self.rng, 0.0125)
        np.testing.assert_allclose(critical, stats.kstwobign.isf(0.0125) / math.sqrt(1000), rtol=0.05)

    def test_row_level_test_is_skipped_only_below_its_upper_limit(self):
        """With run-to-run offsets of 1 the group bootstrap decides, and the row-level draws would change nothing."""
        a, b = runs(self.rng, "a", 1.0, features=1), runs(self.rng, "b", 1.0, features=1)
        with mock.patch.object(dsr, "row_level_test", side_effect=AssertionError):
            _, skipped = report(a, b, "--group-column", "run")
        with mock.patch.object(dsr, "_asymptotic_p", return_value=1.0):
            _, drawn = report(a, b, "--group-column", "run")
        for key in ("p", "critical_d", "d"):
            self.assertEqual(skipped["features"]["x0"]["ks"][key], drawn["features"]["x0"]["ks"][key])

    def test_reported_p_value_is_the_larger_one(self):
        """The value 1 in 1% of 5,000 rows is missing in 8 runs of 10 rows: the runs show no spread, but independent rows
        miss it with a probability of 45%."""
        a = (np.arange(5000) < 50).astype(float)[:, None]
        target = columns(np.zeros((80, 1)), run=np.repeat(np.arange(8), 10), period=np.zeros(80, int))
        _, out = report(columns(a), target, "--target-group-column", "run", "--period-column", "period")
        ks = out["features"]["x0"]["ks"]
        self.assertGreater(ks["p"], 0.3)
        self.assertGreater(out["periods"]["0"]["x0"]["ks_p"], 0.3)
        self.assertLess(ks["d"], ks["critical_d"])
        self.assertIsNone(ks["p_ties"])

    def test_distances_need_three_degrees_of_freedom(self):
        """One run of 20 with 20% of the rows: 13.6 effective groups, but 2.3 degrees of freedom. With 15% there are 5.3."""
        for share, dof in ((0.2, 2.3), (0.15, 5.3)):
            rows = np.r_[round(1900 * share / (1 - share)), np.full(19, 100)]
            _, out = report(runs(self.rng, "a", 0.3, rows=rows), runs(self.rng, "b", 0.3, rows=rows), "--group-column", "run")
            self.assertAlmostEqual(out["groups"]["target"]["dof"], dof, delta=0.05)
            ran = "feature-distances" not in [t["test"] for t in out["not_run"]]
            self.assertEqual((ran, out["features"]["x0"]["ks"]["p"] is not None), (dof > 3, dof > 3))
            if not ran:
                self.assertIn("the largest with 20% of the weight, give 2.3 degrees of freedom, 3 are needed",
                              out["not_run"][0]["detail"])

    def test_unreachable_critical_distance_gives_no_verdict(self):
        """Every run has one value, so the run fractions are 0 or 1, and ten features share the error rate."""
        group = np.repeat(np.arange(8), 50)
        sample = columns(np.tile((group % 2.0)[:, None], (1, 10)), run=group)
        _, out = report(sample, sample, "--group-column", "run")
        self.assertGreater(out["features"]["x0"]["ks"]["critical_d"], 1)
        self.assertIsNone(out["shift_detected"])
        self.assertIn("critical distance is 1 or more for x0, x1, x2, x3, x4 and others", out["not_run"][0]["detail"])

    def test_reference_without_groups(self):
        """The grouped side sets the error: the row-level p-value of this sample is far too small."""
        simulation = columns(self.rng.normal(0, np.sqrt([1.36, 1.0]), (20000, 2)))
        target = runs(self.rng, "b", 0.6)
        _, rows = report(simulation, target)
        _, out = report(simulation, target, "--target-group-column", "run")
        self.assertGreater(out["features"]["x0"]["ks"]["p"], 10 * rows["features"]["x0"]["ks"]["p"])
        self.assertEqual(out["features"]["x0"]["ks"]["d"], rows["features"]["x0"]["ks"]["d"])
        self.assertEqual(out["classifier_test"]["n_test_groups"], {"reference": 10000, "target": 10})

    def test_resampled_spread_of_ungrouped_rows(self):
        """Analytic: the cumulative fraction F of n independent rows has variance F (1 - F) / n; with weights independent
        of the feature n becomes (sum w)^2 / sum w^2. 4,000 draws give 1.1% on a standard deviation; tolerance 5%."""
        x = np.sort(self.rng.random(50000))
        cells = np.minimum((x * 10).astype(int), 9)
        for w in (np.ones(50000), self.rng.lognormal(0, 0.5, 50000)):
            for codes in (None, np.arange(50000)):  # as one block of rows, and as 50,000 groups of one row
                spread = dsr._Resampler(cells, w, codes, 10, self.rng).deviations(4000).std(axis=0)[:-1]
                f = np.cumsum(np.bincount(cells, w))[:-1] / w.sum()
                expected = np.sqrt(f * (1 - f) * (w ** 2).sum()) / w.sum()
                # 1,024 blocks estimate the variance itself to sqrt(2 / 1023) = 4.4%, a standard deviation to 2.2%
                np.testing.assert_allclose(spread, expected, rtol=0.05 if codes is None else 0.11)

    def test_few_groups_give_no_p_value(self):
        code, out = report(runs(self.rng, "a", 0.3, groups=7), runs(self.rng, "b", 0.3), "--group-column", "run")
        self.assertEqual((code, out["shift_detected"], out["drivers"]), (3, None, []))
        self.assertEqual([(t["test"], t["reason"]) for t in out["not_run"]],
                         [("feature-distances", "too-few-groups"), ("classifier", "too-few-groups")])
        for entry in out["not_run"]:
            self.assertIn("reference: 7 groups count as 7.0 of equal size, 8 are needed. More groups", entry["detail"])
        self.assertIsNone(out["features"]["x0"]["ks"]["p"])
        self.assertIsNone(out["features"]["x0"]["binned_chi2"]["p"])
        self.assertGreater(out["features"]["x0"]["ks"]["d"], 0)

    def test_every_sample_needs_eight_effective_units(self):
        """Grouped or not, either way round, also with a period: a sample whose weight sits in few units gives no p-value,
        and the reason counts them. The same sample with equal weights does."""
        n, run = 2000, np.repeat(np.arange(20), 100)
        heavy_row, heavy_run = np.ones(n), np.ones(n)
        heavy_row[0], heavy_run[:100] = 3000.0, 30.0
        for a, b in itertools.product(("rows", "runs"), repeat=2):
            for side in ("reference", "target", "neither"):
                with self.subTest(reference=a, target=b, heavy=side):
                    samples, options = [], ["--weight-column", "w", "--period-column", "period"]
                    for name, kind in (("reference", a), ("target", b)):
                        w = np.ones(n) if side != name else heavy_row if kind == "rows" else heavy_run
                        samples.append(columns(self.rng.normal(size=(n, 1)), w=w, run=run, period=run // 10))
                        options += [f"--{name}-group-column", "run"] if kind == "runs" else []
                    _, out = report(*samples, *options)
                    ks = out["features"]["x0"]["ks"]
                    parts = [out["periods"][v]["x0"]["ks_p"] for v in ("0", "1")]
                    if side == "neither":
                        self.assertEqual(out["not_run"], [])
                        self.assertNotIn(None, [ks["p"], out["features"]["x0"]["binned_chi2"]["p"], *parts])
                        continue
                    unit = "2000 rows" if (a if side == "reference" else b) == "rows" else "20 groups"
                    self.assertEqual([t["test"] for t in out["not_run"]], ["feature-distances", "classifier"])
                    for entry in out["not_run"]:
                        self.assertIn(f"{side}: {unit} count as ", entry["detail"])
                    self.assertEqual([ks["p"], out["features"]["x0"]["binned_chi2"]["p"], *parts], [None] * 4)
                    self.assertIsNone(out["shift_detected"])

    def test_period_of_few_rows_reports_the_distance_only(self):
        x, y = self.rng.normal(size=(500, 1)), self.rng.normal(size=(507, 1))
        _, out = report(columns(x), columns(y, period=np.r_[np.zeros(500, int), np.ones(7, int)]), "--period-column", "period")
        self.assertIsNone(out["periods"]["1"]["x0"]["ks_p"])
        self.assertGreater(out["periods"]["1"]["x0"]["ks_d"], 0)
        self.assertTrue(0 < out["periods"]["0"]["x0"]["ks_p"] <= 1)

    def test_period_with_few_groups_reports_the_distance_only(self):
        a, b = runs(self.rng, "a", 0.3), runs(self.rng, "b", 0.3)
        b["period"] = np.repeat(["early", "late"], [1500, 500])  # 15 and 5 runs
        _, out = report(a, b, "--group-column", "run", "--period-column", "period")
        self.assertIsNone(out["periods"]["late"]["x0"]["ks_p"])
        self.assertGreater(out["periods"]["late"]["x0"]["ks_d"], 0)
        self.assertTrue(0 < out["periods"]["early"]["x0"]["ks_p"] <= 1)

    def test_seed_drives_the_resamples_and_their_number_is_checked(self):
        a, b = runs(self.rng, "a", 0.3), runs(self.rng, "b", 0.3)
        p = [report(a, b, "--group-column", "run", "--seed", s)[1]["features"]["x1"] for s in (1, 1, 2)]
        self.assertEqual(p[0], p[1])
        self.assertNotEqual(p[0], p[2])
        code, out = report(a, b, "--group-column", "run", "--resamples", 1599)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertEqual(report(a, b, "--group-column", "run", "--resamples", 1600)[1]["resamples"], 1600)

    def test_ungrouped_input_keeps_the_row_level_p_value(self):
        """SciPy's asymptotic distribution of the distance with Stephens' small-sample factor, as before the fix."""
        x, y = self.rng.normal(size=(2, 1000, 1))
        _, out = report(columns(x), columns(y))
        ks = out["features"]["x0"]["ks"]
        self.assertAlmostEqual(ks["d"], stats.ks_2samp(x[:, 0], y[:, 0]).statistic, places=12)
        root = math.sqrt(500)
        self.assertAlmostEqual(ks["p"], stats.kstwobign.sf((root + 0.12 + 0.11 / root) * ks["d"]), places=9)
        self.assertIsNone(out["resamples"])


if __name__ == "__main__":
    unittest.main()
