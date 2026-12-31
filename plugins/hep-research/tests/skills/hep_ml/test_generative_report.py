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

    def test_a_constant_feature_of_a_large_table_is_left_out(self):
        """From about 100,000 rows on the rounding of a standard deviation is above 1e-12 of the value. A constant was then divided by it, and its copy in
        single precision was 3e6 away. The distances are those without this feature."""
        rng, rows = np.random.default_rng(12), 1_000_000
        full, fast = rng.normal(size=(rows, 1)), rng.normal(size=(5000, 1))
        alone = report.distances(full, fast, None, None, "reference-sd", np.random.default_rng(1))
        for value in (91.2, 1e5 + 0.1):
            for copy in (value, float(np.float32(value))):
                both = [np.column_stack([x, np.full(len(x), v)]) for x, v in ((full, value), (fast, copy))]
                found = report.distances(*both, None, None, "reference-sd", np.random.default_rng(1))
                self.assertEqual(found["features"], 1)
                for kind, delta in (("frechet", 1e-9), ("kernel", 1e-9)):
                    self.assertAlmostEqual(found[kind]["estimate"], alone[kind]["estimate"], delta=delta)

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

    def test_quantile_of_the_floor_for_skewed_features(self):
        """Log-normal features, 300 against 1,500 rows, 60 null pairs: 3 expected above the 95% quantile, 8 allowed (2.9 deviations);
        halves of full simulation gave 30%."""
        above = np.zeros(2)
        for seed in range(60):
            rng = np.random.default_rng([41, seed])
            f = report.distances(np.exp(0.5 * rng.normal(size=(300, 2))), np.exp(0.5 * rng.normal(size=(1500, 2))), None, None, "reference-sd", rng)
            above += f["frechet"]["plain"] > f["frechet"]["floor_of_plain"]["quantile_95"], f["kernel"]["estimate"] > f["kernel"]["floor"]["quantile_95"]
        self.assertLessEqual(above.max(), 8)

    def test_dealt_blocks(self):
        groups = np.repeat(np.arange(50), 4)
        block, sides = report.dealt_blocks(groups, groups, 200, 200, np.random.default_rng(42))
        codes = np.concatenate([groups, groups + 50])
        self.assertTrue(all(len(set(block[codes == g].tolist())) == 1 for g in range(100)))
        self.assertEqual(set(sides.sum(axis=1).tolist()), {len(sides[0]) / 2})
        self.assertIsNone(report.dealt_blocks(groups, None, 200, 200, np.random.default_rng(1)))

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
        match = report.matched_rows(np.arange(500), np.arange(500), e[:, None], np.random.default_rng(2).permutation(e)[:, None], None, None, np.random.default_rng(1))
        self.assertEqual((len(match["rows_r"]), len(match["rows_g"]), match["reason"]), (500, 500, None))

    def test_kept_rows_have_the_common_spectrum(self):
        """Flat against 2 x on 0 to 1: the common density min(1, 2 x) / 0.75 has the mean 13/18 - 1/18 = 11/18, and 75% are kept."""
        rng = np.random.default_rng(43)
        x = rng.random((20000, 1)), np.sqrt(rng.random((20000, 1)))
        match = report.matched_rows(np.arange(20000), np.arange(20000), *x, None, None, rng)
        for values, kept in zip(x, (match["rows_r"], match["rows_g"])):
            self.assertAlmostEqual(len(kept) / 20000, 0.75, delta=0.015)
            self.assertAlmostEqual(values[kept].mean(), 11 / 18, delta=0.01)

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
                e = np.full(1200, 1.5)
                pair.append(sample(shower_features(rng, e) + np.repeat(rng.normal(size=(60, 3)), 20, axis=0), e, np.repeat(np.arange(60), 20)))
            for use in alarms:
                config = configuration(conditions=[{"column": "energy", "edges": [1, 2]}], group_column="particle" if use else None, same_group_kind=False)
                alarms[use] += quick(config, pair if use else [{**p, "groups": None, "labels": None} for p in pair])["verdict"] == "difference-found"
        self.assertLessEqual(alarms[True], 2)
        self.assertGreaterEqual(alarms[False], 8)

    def tilted(self, rng, rows, tilt):
        """Three conditions in one bin each, a feature that follows their product closely."""
        a, b, c = (rng.random(rows) ** (1 / (1 + tilt)) for _ in range(3))
        X = np.column_stack([(1 + a) * (1 + b) * (1 + c) * (1 + 0.02 * rng.normal(size=rows)), a - b + 0.05 * rng.normal(size=rows), rng.normal(size=rows)])
        return {**sample(X), "conditions": {"a": a, "b": b, "c": c}}

    def test_three_conditions_with_other_spectra(self):
        """20 toys, at most 3 alarms (as above); strata along the axes gave alarms in most of them. The bin has to be compared."""
        config = configuration(conditions=[{"column": k, "edges": [0, 1]} for k in "abc"])
        found = [quick(config, [self.tilted(np.random.default_rng([31, k, seed]), 2000, 0.4 * k) for k in range(2)]) for seed in range(20)]
        self.assertLessEqual(sum(f["verdict"] == "difference-found" for f in found), 3)
        self.assertLessEqual(sum(f["cells"][0]["comparable"] is False for f in found), 4)

    def test_what_the_fit_of_the_spectra_misses(self):
        """A gap in one condition, and 80 rows for three conditions: not compared, although a feature differs grossly."""
        rng = np.random.default_rng(32)
        config = configuration(conditions=[{"column": k, "edges": [0, 1]} for k in "abc"])
        for rows in (4000, 80):
            first, second = self.tilted(rng, rows, 0), self.tilted(rng, rows, 0)
            if rows == 4000:
                keep = np.abs(second["conditions"]["a"] - 0.5) > 0.03
                second = {**second, "X": second["X"][keep], "conditions": {k: v[keep] for k, v in second["conditions"].items()}}
            second["X"][:, 2] += 3
            out = quick(config, (first, second))
            self.assertEqual((out["verdict"], out["findings"], out["cells"][0]["comparable"]), ("inconclusive", [], False))
            wanted = "not compared, the matching did not make" if rows == 4000 else "not compared, too few rows or groups to match the conditions, 210 are needed"
            self.assertTrue(any(r.startswith(wanted) for r in out["reasons"]), out["reasons"])

    def test_strong_tilt_in_few_rows_is_not_matched(self):
        rng = np.random.default_rng(33)
        e = rng.random((2, 60, 1)) ** np.array([1, 0.02])[:, None, None]
        self.assertIsNotNone(report.matched_rows(np.arange(60), np.arange(60), e[0], e[1], None, None, rng)["reason"])

    def test_conditions_that_vary_in_groups(self):
        rng = np.random.default_rng(34)
        config = configuration(conditions=[{"column": "energy", "edges": [1, 2]}], group_column="event", same_group_kind=False)
        groups, e = np.repeat(np.arange(60), 20), rng.uniform(1, 2, (2, 1200))
        for energies, compared in (((e[0], e[1]), False), ((e[0], e[0]), True), ((e[0], e[0][::-1]), True), ((e[0], np.roll(e[0], 1)), False)):
            pair = [sample(shower_features(rng, x), x, groups) for x in energies]
            pair[1]["X"][:, 2] += 2
            out = quick(config, pair)
            self.assertEqual((out["verdict"], out["cells"][0]["comparable"]), ("difference-found" if compared else "inconclusive", compared))

    def test_bins_that_cut_groups(self):
        """Groups with rows in several bins: the single bins are compared, all bins together only at equal lists of bins."""
        rng = np.random.default_rng(35)
        config = configuration(conditions=[{"column": "kind", "values": ["a", "b"]}], group_column="event", same_group_kind=False)
        kinds = [rng.choice(["a", "b"], 3000) for _ in range(2)]
        out = quick(config, [{**sample(rng.normal(size=(3000, 3)), None, np.repeat(np.arange(100), 30)), "conditions": {"kind": k}} for k in kinds])
        self.assertEqual([c["comparable"] for c in out["cells"]], [True, True, False])
        self.assertTrue(any("all bins together not compared" in n for n in out["notes"]))

    def test_groups_in_one_sample_only(self):
        """Compared, and a real difference is found; without one the report stays open, because the power is not known."""
        rng = np.random.default_rng(36)
        X, Y, groups = rng.normal(size=(2000, 3)), rng.normal(size=(2000, 3)), np.repeat(np.arange(100), 20)
        for move, wanted in ((1, "difference-found"), (0, "inconclusive")):
            for pair in ((sample(X), sample(Y + move, None, groups)), (sample(X, None, groups), sample(Y + move))):
                _, out = report.compare(configuration(conditions=[]), *pair, descriptive=False)
                self.assertEqual((out["verdict"], out["cells"][0]["tested"], out["cells"][0]["split_test"]["status"]), (wanted, True, "ok"))
                self.assertEqual({f["feature"] for f in out["findings"]}, {None, "visible", "depth", "width"} if move else set())
                self.assertTrue(any("power not computed: only one of the samples has groups" in r for r in out["reasons"]), out["reasons"])

    @staticmethod
    def shared_flag(few=(5, 40), many=(750, 2500), rows=20):
        """(flag, groups) of two samples: in each, whole groups hold the flag, many = (with the flag, all)."""
        return [(np.repeat(np.arange(n) < k, rows).astype(float), np.repeat(np.arange(n), rows)) for k, n in (few, many)]

    def test_missed_groups_can_explain_a_difference(self):
        """5 of 40 groups hold a flag that 30% have. P(at most 5 of 40) is 0.0086, so no test may give much less; the spread between groups does."""
        (few, codes), (many, other) = self.shared_flag()
        for name, second, same_kind in (("rows", None, True), ("more groups", other, True)):
            for reverse in (False, True):
                values, groups = [few, many], [codes, second]
                if reverse:
                    values, groups = values[::-1], groups[::-1]
                with self.subTest(name, reverse=reverse):
                    found = report.feature_tests(*values, *groups, None, 20, 0.01, same_kind)[0]["histogram"]
                    self.assertLess(found["p_without_missed_groups"], 0.004)
                    self.assertGreater(found["p"], 0.0086)

    def test_kind_of_groups_and_level_decide_whether_missed_groups_count(self):
        (few, codes), (many, other) = self.shared_flag(many=(18, 40))
        def tested(**options):
            return report.feature_tests(few, many, codes, other, None, 20, 0.01, **options)[0]["histogram"]
        plain, kinds = tested(), tested(same_kind=False)
        self.assertNotIn("p_without_missed_groups", plain)
        self.assertEqual(kinds["p_without_missed_groups"], plain["p"])
        self.assertGreater(kinds["p"], plain["p"])
        self.assertEqual(tested(same_kind=False, level=plain["p"] / 2), plain)  # above the level nothing can be found

    def test_difference_that_missed_groups_explain_is_a_reason(self):
        """Not a finding, not silence, and the power counts it as not found."""
        rng = np.random.default_rng(38)
        (few, codes), (many, _) = self.shared_flag(few=(5, 40), many=(15000, 50000), rows=1)
        few, codes = np.repeat(few, 25), np.repeat(codes, 25)
        columns = [np.column_stack([rng.normal(size=len(f)), f]) for f in (many[rng.permutation(len(many))[:5000]], few)]
        config = report.checked_config({"features": ["a", "flag"], "conditions": [], "distortions": [{**SHIFT, "feature": "a"}], "group_column": {"generated": "run"}})
        out = quick(config, (sample(columns[0]), sample(columns[1], None, codes)))
        self.assertEqual((out["verdict"], out["findings"]), ("inconclusive", []))
        self.assertTrue(any(r.startswith("difference of flag not decided: the sample with fewer groups may miss") for r in out["reasons"]), out["reasons"])
        settings = report.Settings(config, 1)
        self.assertFalse(report.finds(settings, *columns, None, codes, 1))
        original, report.hidden_groups_p = report.hidden_groups_p, lambda *_: None
        try:
            self.assertEqual({f["feature"] for f in quick(config, (sample(columns[0]), sample(columns[1], None, codes)))["findings"]}, {"flag"})
            self.assertTrue(report.finds(settings, *columns, None, codes, 1))
        finally:
            report.hidden_groups_p = original

    def test_names_of_the_groups_decide_their_kind(self):
        """One name: one kind; two names: two kinds, with a note; the word of the user goes first. The report states the value and the tests use it."""
        rng = np.random.default_rng(39)
        pair = [sample(rng.normal(size=(400, 3)), None, np.repeat(np.arange(40), 10)) for _ in range(2)]
        for group, option, value in ((("run", "file"), {}, False), (("run", "file"), {"same_group_kind": None}, False), (("run", "file"), {"same_group_kind": True}, True),
                                    (("run", "file"), {"same_group_kind": False}, False), (("run", "run"), {}, True), (("run", "run"), {"same_group_kind": False}, False),
                                    (("run", None), {}, None), ((None, None), {}, None)):
            config = configuration(conditions=[], group_column=dict(zip(("reference", "generated"), group)), **option)
            samples = [p if g else {**p, "groups": None, "labels": None} for p, g in zip(pair, group)]
            with self.subTest(group=group, option=option), mock.patch.object(report, "hidden_groups_p", wraps=report.hidden_groups_p) as seen, \
                    mock.patch.object(report.shift_report, "split_test", wraps=report.shift_report.split_test) as split:
                out = quick(config, samples)
                self.assertEqual(out["same_group_kind"], value)
                self.assertEqual(config["same_group_kind"], value is not False)  # groups in one file only: as before, one kind
                self.assertEqual(any("count as of different kinds" in n for n in out["notes"]), group == ("run", "file") and option.get("same_group_kind") is None)
                if value is not None:
                    self.assertEqual({call.args[4] for call in seen.call_args_list} | {call.kwargs["same_group_kind"] for call in split.call_args_list}, {value})
        with self.assertRaisesRegex(report.InputError, "same_group_kind: null, true or false"):
            configuration(same_group_kind=1)

    def test_tail_without_a_test_is_a_reason(self):
        """150 groups of 30 rows and 2% negative energies: 3 expected groups, so nothing is said, and this is a reason."""
        rng = np.random.default_rng(37)
        X = [np.column_stack([rng.gamma(4, 1, 4500), rng.normal(size=4500)]) for _ in range(2)]
        X[1][rng.random(4500) < 0.02, 0] = -0.01
        config = report.checked_config({"features": [{"name": "e", "threshold": 0.1}, "b"], "conditions": [], "group_column": "g", "same_group_kind": False,
                                        "power_repeats": 20, "distortions": [{"kind": "shift", "feature": "e", "strength": 1, "scan": []}]})
        _, out = report.compare(config, *(sample(x, None, np.repeat(np.arange(150), 30)) for x in X), descriptive=False)
        self.assertEqual(out["verdict"], "inconclusive")
        self.assertTrue(any(r.startswith("tails or shares below a threshold not tested for") for r in out["reasons"]))

    def test_feature_that_is_constant_in_one_bin(self):
        rng = np.random.default_rng(38)
        pair = shower_pair(rng, 600)
        for s in pair:
            s["X"][s["conditions"]["energy"] < 2, 1] = 0
        config = configuration(distortions=[{**SHIFT, "strength": 1}])
        _, out = report.compare(config, *pair, descriptive=False)
        self.assertEqual((out["verdict"], out["generative_validation"]["bins_without_power"]), ("no-difference-found", {"depth": ["energy 1 to 2"]}))
        self.assertTrue(any("without power" in n and "depth in energy 1 to 2" in n for n in out["notes"]))
        pair[1]["X"][np.flatnonzero(pair[1]["conditions"]["energy"] < 2)[:5], 1] = 1
        _, out = report.compare(config, *pair, descriptive=False)
        self.assertEqual(out["verdict"], "inconclusive")
        self.assertTrue(any("depth is constant in full simulation but not in" in r for r in out["reasons"]))

    def test_rows_that_the_other_sample_lacks_are_a_share_of_each(self):
        rng = np.random.default_rng(39)
        e = rng.uniform(1, 2, 800), rng.uniform(3, 4, 800)
        out = quick(configuration(conditions=[{"column": "energy", "edges": [1, 4]}]), [sample(shower_features(rng, x), x) for x in e])
        self.assertIn(out["verdict"], ("inconclusive",))
        match = report.matched_rows(np.arange(800), np.arange(800), *(np.concatenate([x[:400], rng.uniform(5, 6, 400)])[:, None] for x in e), None, None, rng)
        self.assertLessEqual(max(match["lacking"].values()), 1)

    def test_huge_values_are_refused(self):
        X = np.random.default_rng(40).normal(size=(500, 3))
        wrong = X.copy()
        wrong[:3, 1] = 1.79e308
        with self.assertRaisesRegex(report.InputError, "generated sample: depth has values above"):
            report.compare(configuration(conditions=[]), sample(X), sample(wrong))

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
