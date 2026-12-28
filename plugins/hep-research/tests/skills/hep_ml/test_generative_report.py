"""Lane I: generative_report.py. Expected values come from closed forms, exact enumeration or repeated toys, not from the script."""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills/hep-ml/scripts"))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
    import generative_report as report
    HAVE_NUMPY = True
except ImportError:  # pragma: no cover
    HAVE_NUMPY = False

SCRIPT = ROOT / "skills/hep-ml/scripts/generative_report.py"
EDGES = [1.0, 2.0, 4.0, 8.0]
SHIFT = {"kind": "shift", "feature": "depth", "strength": 0.5, "scan": []}


def shower_features(rng, energy):
    z = rng.normal(size=(len(energy), 3))
    return np.column_stack([energy * (0.8 + 0.1 * z[:, 0]), np.log(energy) + z[:, 1], 0.6 * z[:, 1] + 0.8 * z[:, 2]])


def shower_energies(rng, rows, edges=EDGES):
    return np.concatenate([rng.uniform(a, b, rows) for a, b in zip(edges, edges[1:])])


def sample(X, energy=None, groups=None):
    return {"X": np.asarray(X, dtype=float), "conditions": {} if energy is None else {"energy": energy}, "groups": groups, "labels": groups}


def shower_pair(rng, rows=400, rows_generated=None):
    energies = shower_energies(rng, rows), shower_energies(rng, rows_generated or rows)
    return [sample(shower_features(rng, e), e) for e in energies]


def configuration(**changes):
    return report.checked_config({"features": ["visible", "depth", "width"], "conditions": [{"column": "energy", "edges": EDGES}], "distortions": [SHIFT],
                                  "power_repeats": 20, **changes})


def quick(config, pair):
    return report.compare(config, *pair, with_power=False, descriptive=False)[1]


@unittest.skipUnless(HAVE_NUMPY, "numpy and scipy not installed")
class OneFeatureTests(unittest.TestCase):
    def test_fisher_against_enumeration(self):
        for a, marked, n, total in ((3, 5, 10, 24), (0, 4, 9, 30), (7, 18, 10, 21), (2, 2, 3, 3), (1, 1, 5, 11)):
            low = max(0, marked - (total - n))
            chance = {k: math.comb(marked, k) * math.comb(total - marked, n - k) / math.comb(total, n) for k in range(low, min(marked, n) + 1)}
            exact = sum(p for p in chance.values() if p <= chance[a] * (1 + 1e-9))
            self.assertAlmostEqual(report.fisher_p(a, marked, n, total), exact, places=10)

    def test_chi_square_by_hand(self):
        r = report.homogeneity(np.repeat([0, 1, 2], [30, 50, 20]), np.repeat([0, 1, 2], [20, 50, 30]), 3, None, None)
        self.assertAlmostEqual(r["chi2"], 4.0)  # (30-25)^2/25 twice, and the same for the third bin
        self.assertAlmostEqual(r["p"], math.exp(-2.0))
        self.assertAlmostEqual(r["separation_power"], 0.5 * (0.01 / 0.5 + 0.01 / 0.5))
        self.assertAlmostEqual(r["separation_power_floor"], 2 * (1 / 100 + 1 / 100) / 4)

    def test_groups_of_equal_rows_count_once(self):
        """25 equal rows per group carry the information of one row, so the p-value must be close to that of single rows."""
        rng = np.random.default_rng(4)
        for _ in range(5):
            first, second = rng.integers(0, 4, 300), rng.integers(0, 4, 300)
            one = report.homogeneity(first, second, 4, None, None)["p"]
            groups = np.repeat(np.arange(300), 25)
            many = report.homogeneity(np.repeat(first, 25), np.repeat(second, 25), 4, groups, groups)["p"]
            self.assertLess(abs(math.log(many / one)), 0.25)

    def test_groups_never_beat_independent_rows(self):
        """Every group holds the same number of marked rows: the spread between groups vanishes and must not decide."""
        first, second = np.tile([1] + [0] * 9, 40), np.tile([1] + [0] * 9, 40)
        second[1] = 1
        groups = np.repeat(np.arange(40), 10)
        self.assertGreaterEqual(report.homogeneity(first, second, 2, groups, groups)["p"], report.homogeneity(first, second, 2, None, None)["p"])

    def test_a_value_of_one_group_does_not_decide(self):
        """One generated particle with all its 25 rows in the tail, none in full simulation."""
        rng = np.random.default_rng(5)
        first, second = rng.normal(size=1000), rng.normal(size=1000)
        second[:25] = 9.0 + rng.random(25)
        tests, missing = report.feature_tests(first, second, None, np.repeat(np.arange(40), 25), None, 20, 0.01)
        self.assertGreater(min(t["p"] for t in tests.values()), 1e-3)
        self.assertIn("upper tail", missing)
        tests, _ = report.feature_tests(first, second, None, None, None, 20, 0.01)
        self.assertLess(tests["upper tail"]["p"], 1e-4)

    def test_cuts_do_not_depend_on_the_labels(self):
        rng = np.random.default_rng(6)
        first, second = np.round(rng.gamma(0.6, size=700), 1), np.round(rng.gamma(0.8, size=300), 1)
        one, two = (report.feature_tests(*pair, None, None, 0.2, 20, 0.01)[0] for pair in ((first, second), (second, first)))
        self.assertEqual(set(one), set(two))
        self.assertIn("below threshold", one)
        for name in one:
            self.assertAlmostEqual(one[name]["p"], two[name]["p"], places=9)

    def test_histogram_cuts(self):
        x = np.sort(np.concatenate([np.zeros(500), np.linspace(1, 2, 300), [3.0, 4.0]]))
        cuts = report.histogram_cuts(x, 20, 40)
        contents = np.bincount(np.searchsorted(cuts, x))
        self.assertEqual(contents[0], 500)
        self.assertGreaterEqual(contents.min(), 40)
        self.assertEqual(cuts[-1], 4.0)

    def test_rare_flag(self):
        flag = np.zeros(600)
        flag[:15] = 1
        tests, missing = report.feature_tests(flag, np.zeros(600), None, None, None, 20, 0.01)
        self.assertEqual(missing, [])
        self.assertAlmostEqual(tests["histogram"]["p"], report.fisher_p(15, 15, 600, 1200))


@unittest.skipUnless(HAVE_NUMPY, "numpy and scipy not installed")
class DistanceTests(unittest.TestCase):
    def test_closed_forms(self):
        """Diagonal Gaussians: |dm|^2 + sum (s1 - s2)^2; the average of 40 estimates is unbiased, that of the plain ones is not."""
        rng = np.random.default_rng(7)
        spread, exact = np.array([1.0, 1.1, 0.9]), 0.1 ** 2 * 3 + 0.1 ** 2 * 2
        found = [report.distances(rng.normal(size=(400, 3)), 0.1 + spread * rng.normal(size=(400, 3)), None, None, "none", rng)["frechet"] for _ in range(40)]
        estimates, plain = (np.array([f[k] for f in found]) for k in ("estimate", "plain"))
        limit = 3.5 * estimates.std() / math.sqrt(40)
        self.assertLess(abs(estimates.mean() - exact), limit)
        self.assertGreater(plain.mean() - exact, limit)
        self.assertLess(abs(np.mean([f["error"] for f in found]) / estimates.std() - 1), 0.4)

    def test_kernel_distance_of_equal_laws_is_zero_on_average(self):
        rng = np.random.default_rng(8)
        found = [report.distances(rng.normal(size=(200, 2)), rng.normal(size=(200, 2)), None, None, "none", rng)["kernel"]["estimate"] for _ in range(40)]
        self.assertLess(abs(np.mean(found)), 3.5 * np.std(found) / math.sqrt(40))

    def test_kernel_distance_closed_form(self):
        """x with variance 1 against 2 x: E(x y + 1)^4 = 1 + 6 v w + 9 v^2 w^2 for centred normal values of variance v and w."""
        def mean_kernel(v, w):
            return 1 + 6 * v * w + 9 * (v * w) ** 2
        exact = mean_kernel(1, 1) + mean_kernel(4, 4) - 2 * mean_kernel(1, 4)
        rng = np.random.default_rng(9)
        found = [report.distances(rng.normal(size=(500, 1)), 2 * rng.normal(size=(500, 1)), None, None, "none", rng)["kernel"]["estimate"] for _ in range(40)]
        self.assertLess(abs(np.mean(found) - exact), 3.5 * np.std(found) / math.sqrt(40))

    def test_floor_has_the_size_of_the_comparison(self):
        rng = np.random.default_rng(10)
        for n_r, n_g in ((600, 600), (2000, 400)):
            found = [report.distances(rng.normal(size=(n_r, 3)), rng.normal(size=(n_g, 3)), None, None, "none", rng)["frechet"] for _ in range(40)]
            ratio = np.mean([f["floor_of_plain"]["mean"] for f in found]) / np.mean([f["plain"] for f in found])
            self.assertLess(abs(math.log(ratio)), math.log(1.35))

    def test_blocks_keep_groups(self):
        groups = np.repeat(np.arange(130), 7)
        block = report.blocks_of(groups, len(groups), np.random.default_rng(11))
        for g in range(130):
            self.assertEqual(len(set(block[groups == g].tolist())), 1)

    def test_floor_of_the_split_test_keeps_groups(self):
        rng = np.random.default_rng(12)
        groups = np.repeat(np.arange(60), 10)
        X = np.repeat(rng.normal(size=(60, 2)), 10, axis=0) + 0.01 * rng.normal(size=(600, 2))
        seen = []
        original = report.Settings.split_test

        def spy(self, X_r, X_g, groups_r, groups_g, seed, same_kind=None):
            seen.append((groups_r, groups_g))
            return original(self, X_r, X_g, groups_r, groups_g, seed, same_kind)
        config = report.checked_config({"features": ["a", "b"], "conditions": [], "distortions": [{**SHIFT, "feature": "a"}], "group_column": "g"})
        with mock.patch.object(report.Settings, "split_test", spy):
            report.compare(config, sample(X, None, groups), sample(X + rng.normal(size=X.shape), None, groups), with_power=False)
        self.assertEqual(set(seen[1][0]) & set(seen[1][1]), set())


@unittest.skipUnless(HAVE_NUMPY, "numpy and scipy not installed")
class WholeReportTests(unittest.TestCase):
    def test_number_of_tests(self):
        """4 cells (3 bins and all together); 3 tests per feature, 5 with a threshold; the adjusted value is p times this number."""
        rng = np.random.default_rng(13)
        config = configuration(features=[{"name": "visible", "threshold": 0.5}, "depth", "width"])
        out = quick(config, shower_pair(rng))
        self.assertEqual((out["error_rate"]["feature_tests"], out["error_rate"]["split_tests"]), (4 * 11, 4))
        tests = [t for c in out["cells"] for f in c["features"].values() for t in f.values() if isinstance(t, dict)]
        least = min(tests, key=lambda t: t["p"])
        self.assertAlmostEqual(least["adjusted_p"], min(1.0, 44 * least["p"]))
        splits = [c["split_test"] for c in out["cells"]]
        least = min(splits, key=lambda t: t["p"])
        self.assertAlmostEqual(least["adjusted_p"], min(1.0, 4 * least["p"]))

    def test_local_fault(self):
        """The bin with the fault is named; the comparison of all bins together does not see it."""
        rng = np.random.default_rng(14)
        edges = list(range(1, 11))
        reference, generated = (sample(shower_features(rng, e), e) for e in (shower_energies(rng, 800, edges) for _ in range(2)))
        generated["X"][generated["conditions"]["energy"] < 2, 2] += 0.35
        out = quick(configuration(conditions=[{"column": "energy", "edges": edges}]), (reference, generated))
        self.assertEqual({f["cell"] for f in out["findings"]}, {"energy 1 to 2"})
        self.assertEqual(out["verdict"], "difference-found")

    def test_wrong_correlation_only(self):
        rng = np.random.default_rng(15)
        reference, generated = shower_pair(rng, 1000)
        for low, high in zip(EDGES, EDGES[1:]):
            inside = np.flatnonzero((generated["conditions"]["energy"] >= low) & (generated["conditions"]["energy"] <= high))
            generated["X"][inside, 2] = rng.permutation(generated["X"][inside, 2])
        out = quick(configuration(), (reference, generated))
        self.assertEqual({f["test"] for f in out["findings"]}, {"split test"})

    def test_other_spectrum_is_no_fault(self):
        """Energies as E^-1 against flat, features that follow the energy: 20 toys, at most 3 alarms (0.05 plus 2.5 deviations is 3.4)."""
        alarms, lost = 0, []
        for seed in range(20):
            rng = np.random.default_rng([16, seed])
            flat = shower_energies(rng, 1000)
            steep = np.concatenate([a * (b / a) ** rng.random(1000) for a, b in zip(EDGES, EDGES[1:])])
            out = quick(configuration(), [sample(shower_features(rng, e), e) for e in (flat, steep)])
            alarms += out["verdict"] == "difference-found"
            lost.append(1 - out["cells"][0]["compared_rows"]["reference"] / 1000)
        self.assertLessEqual(alarms, 3)
        self.assertLess(max(lost), 0.3)

    def test_matching_keeps_equal_conditions(self):
        e = np.random.default_rng(17).uniform(1, 2, 500)
        first, second, lonely = report.matched_rows(np.arange(500), np.arange(500), e[:, None], e[:, None], None, None, np.random.default_rng(1))
        self.assertEqual((len(first), len(second), lonely), (500, 500, 0.0))

    def test_condition_that_one_sample_lacks(self):
        rng = np.random.default_rng(18)
        e = rng.uniform(1, 2, 1000), rng.uniform(1.5, 2, 1000)
        config = configuration(conditions=[{"column": "energy", "edges": [1, 2]}])
        out = quick(config, [sample(shower_features(rng, x), x) for x in e])
        self.assertTrue(any("the other sample lacks" in r for r in out["reasons"]), out["reasons"])

    def test_power_uses_the_rows_of_the_bin(self):
        rng = np.random.default_rng(19)
        e = [np.concatenate([rng.uniform(1, 2, 100), rng.uniform(2, 4, 1500)]) for _ in range(2)]
        config = configuration(conditions=[{"column": "energy", "edges": [1, 2, 4]}], distortions=[{**SHIFT, "strength": 0.3}], power_repeats=40)
        _, out = report.compare(config, *[sample(shower_features(rng, x), x) for x in e])
        small, large = (c["power"] for c in out["power"]["distortions"][0]["cells"])
        self.assertLess(small, 0.5)
        self.assertGreater(large, 0.9)
        self.assertEqual(out["power"]["minimum"], small)
        self.assertEqual((out["verdict"], len(out["findings"])), ("inconclusive", 0))
        self.assertTrue(any(r.startswith("too little power: shift 0.3 of depth") for r in out["reasons"]))

    def test_power_samples_hold_every_row_once(self):
        """Rows drawn twice overstate the power; the two samples have the sizes of the cell, and both files are in both."""
        rng = np.random.default_rng(29)
        rows = np.arange(500.0)[:, None]
        first, _, second, _ = report.MixedSamples(rows[:300], rows[300:], None, None, 1000).draw(rng)
        self.assertEqual((len(first), len(second)), (300, 200))
        self.assertEqual(sorted(np.concatenate([first, second])[:, 0].tolist()), rows[:, 0].tolist())
        self.assertGreater((first >= 300).sum(), 80)
        groups = np.repeat(np.arange(50), 10)
        first, groups_1, second, groups_2 = report.MixedSamples(rows[:300], rows[300:], groups[:300], groups[300:], 1000).draw(rng)
        self.assertEqual(sorted(np.concatenate([first, second])[:, 0].tolist()), rows[:, 0].tolist())
        self.assertEqual(set(groups_1.tolist()) & set(groups_2.tolist()), set())
        self.assertEqual({len(set((first[groups_1 == g, 0] // 10).tolist())) for g in set(groups_1.tolist())}, {1})

    def test_power_uses_the_level_of_the_report(self):
        """A p-value counts as found in the power only if Holm's first step of the whole report would take it."""
        rng = np.random.default_rng(30)
        config = configuration()
        settings = report.Settings(config, 4)
        pair = [shower_features(rng, rng.uniform(1, 2, 400)) for _ in range(2)]
        level = 0.05 / 2 / (4 * 3 * 3)  # half the error rate; 4 cells, 3 features, histogram and two tails
        no_split = {"status": "ok", "p": 1.0}
        for p, wanted in ((0.9 * level, True), (1.1 * level, False)):
            with mock.patch.object(report, "feature_tests", return_value=({"histogram": {"p": p}}, [])), mock.patch.object(report.Settings, "split_test", return_value=no_split):
                self.assertIs(report.finds(settings, *pair, None, None, 1), wanted)
        for p, wanted in ((0.9 * 0.025 / 4, True), (1.1 * 0.025 / 4, False)):
            with mock.patch.object(report, "feature_tests", return_value=({}, [])), mock.patch.object(report.Settings, "split_test", return_value={"status": "ok", "p": p}):
                self.assertIs(report.finds(settings, *pair, None, None, 1), wanted)

    def test_power_agrees_with_direct_toys(self):
        """Shift 0.25 of the width in one bin of 500 rows: 60 toys of the whole report against the reported power."""
        config = configuration(conditions=[{"column": "energy", "edges": [1, 2]}], distortions=[{"kind": "shift", "feature": "width", "strength": 0.25, "scan": []}],
                               power_repeats=60)
        found, stated = 0, []
        for seed in range(60):
            rng = np.random.default_rng([20, seed])
            e = [rng.uniform(1, 2, 500) for _ in range(2)]
            pair = [sample(shower_features(rng, x), x) for x in e]
            if seed < 5:
                settings = report.Settings(config, 1)
                stated.append(report.cell_power(settings, pair[0]["X"], pair[1]["X"], None, None, config["distortions"][0], [seed])["power"])
            pair[1]["X"][:, 2] += 0.25
            found += quick(config, pair)["verdict"] == "difference-found"
        self.assertLess(abs(found / 60 - np.mean(stated)), 0.22)
        self.assertGreater(np.mean(stated), 0.2)

    def test_small_distortion_of_zeros_and_counts_is_not_seen_by_new_values(self):
        """A tiny change must not be found just because it makes values that full simulation never has."""
        rng = np.random.default_rng(21)
        energy = rng.gamma(0.5, size=2000)
        energy[energy < 0.3] = 0
        for x in (rng.poisson(3.0, 2000).astype(float), energy):
            law = report.law_of(x, x)
            for kind in ("shift", "width", "factor"):
                moved = report.distorted(x[:, None], kind, 0, 0.01, law, rng)[:, 0]
                self.assertLess(abs((moved == 0).mean() - (x == 0).mean()), 0.02, kind)
                self.assertNotEqual(moved.tolist(), x.tolist())
            law = report.law_of(x, x)
            self.assertAlmostEqual(report.distorted(x[:, None], "dropout", 0, 0.5, law, rng)[:, 0].astype(bool).mean(), (x != 0).mean() / 2, delta=0.05)

    def test_hundred_events_are_inconclusive(self):
        rng = np.random.default_rng(20261229)
        e = [rng.uniform(1, 8, 100) for _ in range(2)]
        config = configuration(conditions=[{"column": "energy", "edges": [1, 8]}], distortions=[{**SHIFT, "strength": 0.2}])
        status, out = report.compare(config, *[sample(shower_features(rng, x), x) for x in e])
        self.assertEqual((status, out["verdict"]), ("incomplete", "inconclusive"))
        self.assertTrue(any("too little power" in r for r in out["reasons"]))

    def test_never_clean_without_a_test(self):
        """An empty bin, a bin of 5 rows, no common conditions, constant features, no power: never no-difference-found."""
        rng = np.random.default_rng(22)
        one_bin = [{"column": "energy", "edges": [1, 2]}]
        full = shower_pair(rng)
        empty = {**full[1], "conditions": {"energy": np.where(full[1]["conditions"]["energy"] < 2, 2.5, full[1]["conditions"]["energy"])}}
        self.assertIn("nothing to compare, fewer than 2 rows in the generated sample: energy 1 to 2", quick(configuration(), (full[0], empty))["reasons"])
        e = rng.uniform(1, 2, 400)
        flat = np.ones((400, 3))
        cases = {"empty": (configuration(), full[0], empty),
                 "few": (configuration(conditions=one_bin), *(sample(shower_features(rng, x), x) for x in (e[:5], e[5:10]))),
                 "apart": (configuration(), sample(shower_features(rng, e), e), sample(shower_features(rng, e + 1.1), e + 1.1)),
                 "constant": (configuration(conditions=one_bin), sample(flat, e), sample(flat, e)),
                 "no rows inside": (configuration(conditions=[{"column": "energy", "edges": [50, 60]}]), *full)}
        for name, (config, *pair) in cases.items():
            with self.subTest(name):
                status, out = report.compare(config, *pair)
                self.assertEqual((status, out["verdict"]), ("incomplete", "inconclusive"))
                self.assertTrue(out["reasons"])
                self.assertLess(len(out["reasons"]), 12)

    def test_test_that_did_not_run_is_a_reason(self):
        """Twelve features need 910 training rows for the split test; the features alone run."""
        rng = np.random.default_rng(23)
        names = [f"x{k}" for k in range(12)]
        config = report.checked_config({"features": names, "conditions": [], "power_repeats": 20, "distortions": [{"kind": "shift", "feature": "x0", "strength": 2, "scan": []}]})
        status, out = report.compare(config, sample(rng.normal(size=(400, 12))), sample(rng.normal(size=(400, 12))))
        self.assertGreaterEqual(out["power"]["minimum"], 0.8)
        self.assertEqual((status, out["reasons"]), ("incomplete", ["split test not run, too-few-rows-per-column"]))

    def test_shared_events(self):
        rng = np.random.default_rng(24)
        reference, generated = shower_pair(rng)
        self.assertFalse(report.shared_rows(reference["X"], generated["X"])["shared"])
        generated["X"][:60] = reference["X"][:60].astype("float32")
        found = report.shared_rows(reference["X"], generated["X"])
        self.assertEqual((found["rows_in_both"], found["shared"]), (60, True))
        self.assertTrue(any("60 rows are in both files" in r for r in quick(configuration(), (reference, generated))["reasons"]))
        counts = [rng.poisson(rate, size=(n, 5)).astype(float) for rate, n in ((2.0, 3000), (1.5, 600))]
        self.assertFalse(report.shared_rows(*counts)["shared"])  # equal rows by chance

    def test_groups_in_the_whole_report(self):
        """Showers of one particle share an offset: without the groups most of these reports would be alarms."""
        alarms = {True: 0, False: 0}
        for seed in range(12):
            rng = np.random.default_rng([25, seed])
            pair = []
            for _ in range(2):
                e = rng.uniform(1, 2, 1200)
                pair.append(sample(shower_features(rng, e) + np.repeat(rng.normal(size=(60, 3)), 20, axis=0), e, np.repeat(np.arange(60), 20)))
            for use in alarms:
                config = configuration(conditions=[{"column": "energy", "edges": [1, 2]}], group_column="particle" if use else None, same_group_kind=False)
                alarms[use] += quick(config, pair if use else [{**p, "groups": None, "labels": None} for p in pair])["verdict"] == "difference-found"
        self.assertLessEqual(alarms[True], 2)
        self.assertGreaterEqual(alarms[False], 8)

    @unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
    def test_trees_see_a_dependence_that_products_do_not(self):
        rng = np.random.default_rng(26)
        x, y = rng.normal(size=(4000, 2)), rng.normal(size=(4000, 2))
        y[:, 1] = np.abs(y[:, 1]) * np.sign(y[:, 0]) * np.sign(np.abs(y[:, 0]) - 0.9) * np.where(rng.random(4000) < 0.5, 1, np.sign(rng.normal(size=4000)))
        found = {}
        for classifier in ("logistic", "bdt"):
            config = report.checked_config({"features": ["a", "b"], "conditions": [], "classifier": classifier, "distortions": [{**SHIFT, "feature": "a"}]})
            found[classifier] = {f["test"] for f in quick(config, (sample(x), sample(y)))["findings"]}
        self.assertIn("split test", found["bdt"])


@unittest.skipUnless(HAVE_NUMPY, "numpy and scipy not installed")
class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        rng = np.random.default_rng(27)
        for name, seed_rows in (("full", 500), ("fast", 450)):
            e = shower_energies(rng, seed_rows)
            X = shower_features(rng, e)
            np.savez(self.folder / f"{name}.npz", visible=X[:, 0], depth=X[:, 1], width=X[:, 2], energy=e, particle=np.where(rng.random(len(e)) < 0.5, "electron", "pion"))
        self.config = {"features": ["visible", "depth", "width"], "conditions": [{"column": "energy", "edges": EDGES}],
                       "distortions": [{"kind": "shift", "feature": "depth", "strength": 0.6}], "power_repeats": 20}

    def call(self, config=None, *more, reference="full.npz", generated="fast.npz"):
        path = self.folder / "config.json"
        path.write_text(config if isinstance(config, str) else json.dumps(self.config if config is None else config))
        done = subprocess.run([sys.executable, "-B", str(SCRIPT), "--reference", str(self.folder / reference), "--generated", str(self.folder / generated),
                               "--config", str(path), *more], capture_output=True, text=True, timeout=300)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, json.loads(done.stdout, parse_constant=lambda c: self.fail(f"{c} in the output"))

    def test_clean_report_and_its_block(self):
        out_file = self.folder / "out.json"
        code, out = self.call(None, "--out", str(out_file), "--status", "synthetic")
        self.assertEqual((code, out["status"], out["status_label"], out["verdict"], out["reasons"]), (0, "ok", "synthetic", "no-difference-found", []))
        self.assertEqual(json.loads(out_file.read_text()), out)
        self.assertNotIn("indistinguishable", json.dumps(out).lower())
        block = out["generative_validation"]
        self.assertLessEqual({"observables", "two_sample_test", "conditioning_range"}, set(block))
        self.assertLessEqual({"method", "power", "injected_distortion"}, set(block["two_sample_test"]))
        self.assertGreaterEqual(block["two_sample_test"]["power"], 0.8)
        self.assertEqual(block["conditioning_range"]["energy"]["to"], 8.0)
        smallest = out["power"]["distortions"][0]["smallest_found_in_every_bin"]
        self.assertLessEqual(smallest, 0.6)
        self.assertIn("seed: 1", out["defaults_used"])
        self.assertTrue(out["not_seen"])

    def test_difference_is_exit_1(self):
        with np.load(self.folder / "fast.npz") as stored:
            np.savez(self.folder / "wrong.npz", **{**stored, "depth": stored["depth"] + 0.7})
        code, out = self.call(generated="wrong.npz")
        self.assertEqual((code, out["status"], out["verdict"]), (1, "failed", "difference-found"))
        self.assertEqual({f["feature"] for f in out["findings"]} - {None}, {"depth"})

    def test_text_condition_and_csv(self):
        for name in ("full", "fast"):
            with np.load(self.folder / f"{name}.npz") as stored:
                rows = zip(*(stored[k].tolist() for k in stored.files))
                (self.folder / f"{name}.csv").write_text("\n".join([",".join(stored.files), *(",".join(map(str, r)) for r in rows)]) + "\n")
        config = {**self.config, "conditions": [{"column": "particle", "values": ["electron", "pion"]}, {"column": "energy", "edges": [1, 8]}]}
        code, out = self.call(config, reference="full.csv", generated="fast.csv")
        self.assertEqual([c["cell"] for c in out["cells"]], ["particle = electron, energy 1 to 8", "particle = pion, energy 1 to 8", "all bins"])
        self.assertEqual(sum(c["rows"]["reference"] for c in out["cells"][:2]), 1500)
        self.assertEqual(code, 0, out["reasons"] + out["findings"])

    def test_single_precision_in_one_file(self):
        """Values such as 0.7 stored in single precision lie below 0.7; they stay in their bin and are no difference."""
        rng = np.random.default_rng(28)
        energy, level = rng.choice([0.7, 1.4], 3000), rng.choice([0.1, 0.2, 0.3], 3000)
        for name, kind, part in (("a", "float64", slice(0, 1500)), ("b", "float32", slice(1500, 3000))):
            np.savez(self.folder / f"{name}.npz", energy=energy[part].astype(kind), level=level[part].astype(kind), other=rng.normal(size=1500).astype(kind))
        config = {"features": ["level", "other"], "conditions": [{"column": "energy", "edges": [0.7, 1.4, 2]}], "power_repeats": 20,
                  "distortions": [{"kind": "shift", "feature": "other", "strength": 1}]}
        for conditions in (config["conditions"], [{"column": "energy", "values": [0.7, 1.4]}]):
            code, out = self.call({**config, "conditions": conditions}, reference="a.npz", generated="b.npz")
            self.assertEqual((code, out["outside"]), (0, {"reference": 0, "generated": 0}), out["findings"] + out["reasons"])

    def test_bad_input(self):
        with np.load(self.folder / "fast.npz") as stored:
            arrays = dict(stored)
        np.savez(self.folder / "nan.npz", **{**arrays, "depth": np.where(np.arange(len(arrays["depth"])) == 3, np.nan, arrays["depth"])})
        np.savez(self.folder / "lack.npz", **{k: v for k, v in arrays.items() if k != "width"})
        np.savez(self.folder / "wide.npz", **{**arrays, "depth": np.ones((len(arrays["depth"]), 2))})
        np.savez(self.folder / "none.npz", **{k: v[:0] for k, v in arrays.items()})
        (self.folder / "cut.npz").write_bytes((self.folder / "fast.npz").read_bytes()[:900])
        for name in ("nan", "lack", "wide", "none", "cut"):
            with self.subTest(name):
                code, out = self.call(generated=f"{name}.npz")
                self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("1 of 1350", self.call(generated="nan.npz")[1]["error"])
        wrong = {"not JSON": "{", "a list": [], "unknown key": {**self.config, "bin": 3}, "no distortion": {**self.config, "distortions": []},
                 "text edges": {**self.config, "conditions": [{"column": "energy", "edges": ["1", "2"]}]},
                 "edges fall": {**self.config, "conditions": [{"column": "energy", "edges": [2, 1]}]},
                 "text where a number is needed": {**self.config, "features": ["particle", "depth"]},
                 "numbers for text": {**self.config, "conditions": [{"column": "particle", "values": [1, 2]}]},
                 "feature twice": {**self.config, "features": ["depth", "depth"]}, "true": {**self.config, "error_rate": True},
                 "strength 0": {**self.config, "distortions": [{"kind": "shift", "feature": "depth", "strength": 0}]},
                 "share 2": {**self.config, "distortions": [{"kind": "dropout", "feature": "depth", "strength": 2}]},
                 "width -1": {**self.config, "distortions": [{"kind": "width", "feature": "depth", "strength": -1}]},
                 "NaN": '{"features": ["depth"], "conditions": [], "distortions": [{"kind": "shift", "feature": "depth", "strength": NaN}]}'}
        for name, config in wrong.items():
            with self.subTest(name):
                code, out = self.call(config)
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertTrue(out["error"])
        code, out = self.call(None, "--out", str(self.folder / "full.npz"))
        self.assertEqual(code, 2)

    def test_weights_are_named(self):
        for name in ("full", "fast"):
            with np.load(self.folder / f"{name}.npz") as stored:
                np.savez(self.folder / f"{name}.npz", **{**stored, "event_weight": np.ones(len(stored["depth"]))})
        self.assertTrue(any("event_weight" in n for n in self.call()[1]["notes"]))

    def test_missing_packages(self):
        path = self.folder / "config.json"
        path.write_text(json.dumps({**self.config, "classifier": "bdt"}))
        arguments = ["--reference", str(self.folder / "full.npz"), "--generated", str(self.folder / "fast.npz"), "--config", str(path), "--out", str(self.folder / "o.json")]
        for target, value in (("np", None), ("importlib.util.find_spec", lambda name: None)):
            place = mock.patch.object(report, "np", None) if target == "np" else mock.patch(target, value)
            with place, mock.patch("builtins.print") as shown:
                self.assertEqual(report.main(arguments), 3)
            self.assertEqual(json.loads(shown.call_args[0][0])["status"], "missing-dependency")
        self.assertFalse((self.folder / "o.json").exists())


class InterfaceTests(unittest.TestCase):
    def test_split_test_fixture(self):
        """The split-test result this lane uses (I5)."""
        for result in checks.strict_json(checks.FIXTURES / "split_test.json").values():
            self.assertEqual(checks.split_test_problems(result), [])


if __name__ == "__main__":
    unittest.main()
