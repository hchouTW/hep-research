"""Lane F1: cell_resample gives the weights of the earlier tree-only function, faster. All data SYNTHETIC.

`tree_only` is the loop of the function before the change; the results must be equal byte for byte, on both routes. Since FIX-11 a cell
starts with its seed: `seed_first=False` is the released function, which differs only when events lie at one point.
`exact_cells` is an independent reading of eq. (2.2) of arXiv:2109.07851 with distances in rational arithmetic."""
import itertools
import sys
import unittest
from fractions import Fraction
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))
import hep_metrics as hm  # noqa: E402


def tree_only(x, w, metric_scale=None, max_cell=None, seed_first=True):
    """The earlier function. Returns weights, report, and how many seeds were absorbed and turned negative again."""
    from scipy.spatial import cKDTree
    x = np.asarray(x, dtype=float)
    w = np.asarray(w, dtype=float).copy()
    if x.ndim != 2 or len(x) != len(w):
        raise ValueError("x must be (n, d) and w length n")
    z = x / (np.asarray(metric_scale, dtype=float) if metric_scale is not None else 1.0)
    tree = cKDTree(z)
    n = len(w)
    cap = n if max_cell is None else int(max_cell)
    sizes, unresolved, absorbed, revived = [], 0, w >= 0, 0
    for seed in np.flatnonzero(w < 0):
        if w[seed] >= 0:
            continue
        revived += int(absorbed[seed])
        k = 2
        while True:
            k = min(k, n)
            _, idx = tree.query(z[seed], k=k)
            idx = np.atleast_1d(idx)
            if seed_first:
                idx = np.array([seed, *(i for i in idx if i != seed)])
            csum = np.cumsum(w[idx])
            ok = np.flatnonzero(csum >= 0)
            if ok.size and ok[0] + 1 <= cap:
                cell = idx[: ok[0] + 1]
                break
            if k >= min(n, cap):
                cell = idx[:min(k, cap)]
                unresolved += 1
                break
            k *= 2
        total, absolute = w[cell].sum(), np.abs(w[cell]).sum()
        if absolute > 0:
            w[cell] = np.abs(w[cell]) * total / absolute
        absorbed |= w >= 0
        sizes.append(len(cell))
    return w, {"method": "cell resampling (Andersen & Maier, arXiv:2109.07851, eq. 2.2)",
               "cells": len(sizes), "median_cell_size": float(np.median(sizes)) if sizes else 0.0,
               "max_cell_size": int(max(sizes)) if sizes else 0, "cells_still_negative": unresolved,
               "n_negative_after": int(np.sum(w < 0))}, revived


def exact_cells(x, w):
    points = [[Fraction(float(v)) for v in row] for row in x]
    w = [float(v) for v in w]
    for seed in range(len(w)):
        if w[seed] >= 0:
            continue
        far = [sum((a - b) ** 2 for a, b in zip(points[seed], p)) for p in points]
        order = sorted(range(len(w)), key=far.__getitem__)
        size = 1
        while size < len(w) and sum(w[i] for i in order[:size]) < 0:
            size += 1
        cell = order[:size]
        factor = sum(w[i] for i in cell) / sum(abs(w[i]) for i in cell)
        for i in cell:
            w[i] = abs(w[i]) * factor
    return np.array(w)


def signed_weights(rng, n, negative, spread):
    return np.where(rng.uniform(size=n) < negative, -1.0, 1.0) * (rng.lognormal(0, spread, n) if spread else 1.0)


class HepMetricsCellResampleTests(unittest.TestCase):
    def assert_same_as_before(self, x, w, **options):
        """Equal bytes on both routes and with the function's own choice. Returns the earlier result."""
        want, want_report, revived = tree_only(x, w, **options)
        for route in (True, False, None):
            with self.subTest(blocks=route, **{k: str(v)[:40] for k, v in options.items()}):
                if route is None:
                    got, report = hm.cell_resample(x, w, **options)
                else:
                    with mock.patch.object(hm, "_blocks_are_faster", return_value=route):
                        got, report = hm.cell_resample(x, w, **options)
                self.assertEqual(got.tobytes(), want.tobytes())
                self.assertEqual(report, want_report)
        return want, want_report, revived

    def test_same_weights_as_the_tree_for_many_shapes(self):
        rng = np.random.default_rng(11)
        for d in (1, 2, 9, 12, 20):
            for negative, spread in ((0.05, 0.0), (0.15, 0.7), (0.4, 0.0), (0.6, 0.5)):
                x = rng.normal(size=(700, d))
                w = signed_weights(rng, 700, negative, spread)
                want, report, _ = self.assert_same_as_before(x, w)
                released, released_report, _ = tree_only(x, w, seed_first=False)
                self.assertEqual((want.tobytes(), report), (released.tobytes(), released_report))
                self.assert_same_as_before(x, w, metric_scale=rng.uniform(0.2, 5, d))
        for cap in (1, 2, 3, 5, 200):
            self.assert_same_as_before(x, w, max_cell=cap)

    def test_same_weights_with_equal_distances(self):
        rng = np.random.default_rng(12)
        duplicated = np.repeat(rng.normal(size=(300, 12)), 3, axis=0)
        whole = rng.integers(0, 3, size=(900, 12)).astype(float)
        for x in (duplicated, duplicated[rng.permutation(900)], whole, np.ones((900, 12)), rng.integers(0, 40, (900, 1))):
            for negative in (0.15, 0.4):
                w = signed_weights(rng, 900, negative, 0.5)
                self.assert_same_as_before(x, w)
                self.assert_same_as_before(x, w, max_cell=4)

    def test_same_weights_for_scales_offsets_and_float32(self):
        rng = np.random.default_rng(13)
        base = rng.normal(size=(900, 12))
        w = signed_weights(rng, 900, 0.3, 0.5)
        clusters = base.copy()
        clusters[:, 0] += np.where(rng.uniform(size=900) < 0.5, 1e8, -1e8)  # rounding of the products hides the distances
        for x in (base * np.geomspace(1e-3, 1e6, 12), base * 1e-160, base + 1e7, clusters):
            self.assert_same_as_before(x, w)
        self.assert_same_as_before(base.astype(np.float32), w.astype(np.float32))
        self.assert_same_as_before(base.astype(np.float32) + np.float32(3e5), w.astype(np.float32))

    def test_an_absorbed_seed_that_a_capped_cell_makes_negative_again(self):
        rng = np.random.default_rng(14)
        x = rng.normal(size=(2500, 12))
        _, report, revived = self.assert_same_as_before(x, signed_weights(rng, 2500, 0.45, 1.0), max_cell=3)
        self.assertGreater(revived, 0)
        self.assertGreater(report["cells_still_negative"], 0)

    def test_small_samples_with_every_cap(self):
        """Weights and the whole report. A list that holds every event must not call a cell resolved that stays negative."""
        rng = np.random.default_rng(21)
        for n in (1, 2, 3, 7, 25, 68, 69):
            for negative in (0.3, 0.6, 1.0):
                x, w = rng.normal(size=(n, 9 + n % 5)), signed_weights(rng, n, negative, 0.4)
                for cap in (*range(-1, n + 4), 200, None):
                    self.assert_same_as_before(x, w, max_cell=cap)
        for n in (1, 40, 68):
            x, w = rng.normal(size=(n, 12)), np.where(np.arange(n) % 5 < 3, -1.0, 1.0)  # negative sum
            _, report, _ = self.assert_same_as_before(x, w, max_cell=200)
            self.assertGreater(report["cells_still_negative"], 0)

    def test_coordinates_whose_squares_overflow(self):
        x = np.zeros((6, 9))
        x[:, 0] = np.array([1.3, 1.4, 0.2, 0.1, -1.5, -1.5]) * 1e154
        x[4, 1] = 1e153
        self.assert_same_as_before(x, [-1, 2.0, 2, 2, 2, 2])

    def test_blocks_leave_few_seeds_to_the_tree(self):
        """The reason for the speed: on continuous data the lists decide nearly every cell."""
        rng = np.random.default_rng(15)
        x, w = rng.normal(size=(6000, 20)), signed_weights(rng, 6000, 0.15, 0.0)
        with mock.patch.object(hm, "_blocks_are_faster", return_value=True), \
                mock.patch.object(hm, "_cell_from_tree", side_effect=hm._cell_from_tree) as tree_cell:
            _, report = hm.cell_resample(x, w)
        self.assertGreater(report["cells"], 500)
        self.assertLess(tree_cell.call_count, 0.02 * report["cells"])

    def test_against_exact_distances(self):
        rng = np.random.default_rng(16)
        for d, negative in ((1, 0.4), (3, 0.2), (12, 0.35)):
            x = rng.normal(size=(120, d))
            w = signed_weights(rng, 120, negative, 0.5)
            want = exact_cells(x, w)
            for route in (True, False):
                with mock.patch.object(hm, "_blocks_are_faster", return_value=route):
                    got, _ = hm.cell_resample(x, w)
                np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-12)

    def test_one_cell_by_hand(self):
        x = np.array([[0.0], [1.0], [-2.0], [3.0], [50.0]])
        for route in (True, False):
            with mock.patch.object(hm, "_blocks_are_faster", return_value=route):
                got, report = hm.cell_resample(x, [-1.5, 1, 1, 1, 1])
            np.testing.assert_allclose(got, [1.5 / 7, 1 / 7, 1 / 7, 1, 1], rtol=1e-15)
            self.assertEqual((report["cells"], report["max_cell_size"]), (1, 3))

    def both_routes(self, x, w, **options):
        """(weights, report) of the blocks and of the tree, which must agree."""
        results = []
        for route in (True, False):
            with mock.patch.object(hm, "_blocks_are_faster", return_value=route):
                results.append(hm.cell_resample(x, w, **options))
        self.assertTrue(results[0][0].tobytes() == results[1][0].tobytes(), "the weights differ between blocks and tree")
        self.assertEqual(results[0][1], results[1][1])
        return results

    def test_equal_events_by_hand(self):
        """The seed and its copy cancel, in whatever order the rows stand; before, the cell of the copy left the seed at -1."""
        for w, want in (([-1.0, 1, 1, 1], [0, 0, 1, 1]), ([1.0, -1, 1, 1], [0, 0, 1, 1]), ([-1.0, 3, 1, 1], [0.5, 1.5, 1, 1])):
            for wide in (1, 9):
                x = np.repeat([[0.0], [0.0], [1.0], [2.0]], wide, axis=1)
                for got, report in self.both_routes(x, w):
                    np.testing.assert_allclose(got, want, rtol=1e-15)
                    self.assertEqual((report["cells"], report["cells_still_negative"], report["n_negative_after"]), (1, 0, 0))

    def test_no_negative_weight_is_left_among_equal_events(self):
        """The sample of the report: 4 integer features, 15% weights of -1. Before, nearly all of them stayed."""
        rng = np.random.default_rng(0)
        for wide in (0, 6):
            x = np.column_stack([rng.poisson(1.2, (4000, 2)), rng.integers(0, 2, (4000, 2)), np.zeros((4000, wide))]).astype(float)
            w = np.where(rng.random(4000) < 0.15, -1.0, 1.0)
            for got, report in self.both_routes(x, w):
                self.assertGreater(got.min(), -1e-12)
                self.assertEqual((report["n_negative_after"], report["cells_still_negative"]), (int((got < 0).sum()), 0))
                self.assertAlmostEqual(got.sum(), w.sum(), delta=1e-9 * len(w))

    def test_every_small_sample_at_two_points(self):
        """All 4,096 samples of six events of weight 1 or -1 at two points. The total is kept; no negative weight is left when it is not
        negative; a point whose neighbours are not needed keeps its sum."""
        for wide in (1, 9):
            for case in itertools.product(((0.0, 1.0), (0.0, -1.0), (1.0, 1.0), (1.0, -1.0)), repeat=6):
                point, w = np.array(case).T
                got, report = hm.cell_resample(np.repeat(point[:, None], wide, axis=1), w)
                self.assertAlmostEqual(got.sum(), w.sum(), delta=1e-12, msg=str(case))
                if w.sum() >= 0:
                    self.assertGreater(got.min(), -1e-12, case)
                    self.assertEqual(report["cells_still_negative"], 0, case)
                sums = [w[point == p].sum() for p in (0, 1)]
                if min(sums) >= 0:
                    for p in (0, 1):
                        self.assertAlmostEqual(got[point == p].sum(), sums[p], delta=1e-12, msg=str(case))

    def test_points_with_a_positive_sum_keep_it(self):
        """Every point has a positive sum, so every cell closes among the events of its point: the sums are exact, whatever the order of ties."""
        rng = np.random.default_rng(1)
        for wide in (1, 10):
            point = np.repeat(np.arange(60), 40)[rng.permutation(2400)]
            x = np.repeat(point[:, None] * 1.0, wide, axis=1)
            w = np.where(rng.random(2400) < 0.25, -1.0, 1.0) * rng.uniform(0.9, 1.1, 2400)
            before = np.bincount(point, weights=w)
            self.assertGreater(before.min(), 0)
            for got, report in self.both_routes(x, w):
                self.assertGreater(got.min(), -1e-12)
                np.testing.assert_allclose(np.bincount(point, weights=got), before, rtol=0, atol=1e-11)
                self.assertEqual(report["cells_still_negative"], 0)

    def test_a_cell_that_cannot_close_is_counted(self):
        """At one point with a negative sum, and with max_cell, the report names the cells and the events that stay negative."""
        for wide in (1, 9):
            for w, cap in (([-3.0, 1, 1], None), ([1.0, 1, -3], None), ([-3.0, 1, 1, 1, 1], 2)):
                for got, report in self.both_routes(np.ones((len(w), wide)), w, max_cell=cap):
                    self.assertEqual(report["n_negative_after"], int((got < 0).sum()))
                    self.assertGreater(report["n_negative_after"], 0)
                    self.assertGreater(report["cells_still_negative"], 0)
                    self.assertAlmostEqual(got.sum(), sum(w), delta=1e-12)

    def test_sums_stay_in_every_cluster_and_in_total(self):
        rng = np.random.default_rng(17)
        cluster = np.repeat(np.arange(6), 400)
        x = rng.normal(size=(2400, 12))
        x[:, 3] += 1e3 * cluster
        w = signed_weights(rng, 2400, 0.25, 0.4)
        for route in (True, False):
            with mock.patch.object(hm, "_blocks_are_faster", return_value=route):
                changed, _ = hm.cell_resample(x, w)
            self.assertGreaterEqual(changed.min(), 0.0)
            for part in [cluster == c for c in range(6)] + [cluster >= 0]:
                self.assertGreater(w[part].sum(), 0)
                self.assertLess(abs(changed[part].sum() - w[part].sum()), 1e-12 * np.abs(w[part]).sum())

    def test_samples_without_work_and_small_samples(self):
        rng = np.random.default_rng(18)
        x, w = rng.normal(size=(200, 12)), rng.uniform(0.0, 2, 200)
        w[:3] = 0.0
        same, report = hm.cell_resample(x, w)
        np.testing.assert_array_equal(same, w)
        self.assertEqual((report["cells"], report["max_cell_size"], report["n_negative_after"]), (0, 0, 0))
        _, report, _ = self.assert_same_as_before(x, -1 - w)
        self.assertEqual(report["n_negative_after"], 200)
        for n in (0, 1, 2, 3):
            for sign in (1, -1):
                self.assert_same_as_before(x[:n], sign * (1 + w[:n]))
        self.assertEqual(len(hm.cell_resample(np.empty((0, 12)), [])[0]), 0)

    def test_inputs_stay_unchanged(self):
        rng = np.random.default_rng(19)
        x, w = rng.normal(size=(600, 12)), signed_weights(rng, 600, 0.3, 0.2)
        kept = x.copy(), w.copy()
        with mock.patch.object(hm, "_blocks_are_faster", return_value=True):
            hm.cell_resample(x, w)
        np.testing.assert_array_equal(x, kept[0])
        np.testing.assert_array_equal(w, kept[1])

    def test_refusals(self):
        x, w = np.random.default_rng(20).normal(size=(100, 12)), np.where(np.arange(100) % 4, 1.0, -1.0)
        for value in (np.nan, np.inf):
            damaged = x.copy()
            damaged[5, 5] = value
            with self.assertRaises(ValueError):
                hm.cell_resample(damaged, w)
        with np.errstate(divide="ignore"), self.assertRaises(ValueError):
            hm.cell_resample(x, w, metric_scale=np.zeros(12))
        with self.assertRaises(ValueError):
            hm.cell_resample(x[:, 0], w)
        with self.assertRaises(ValueError):
            hm.cell_resample(x, w[:-1])


if __name__ == "__main__":
    unittest.main()
