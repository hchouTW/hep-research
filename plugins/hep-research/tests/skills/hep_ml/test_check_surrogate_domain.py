"""Tests for skills/hep-ml/scripts/check_surrogate_domain.py.

The script was rewritten after an external review measured two failures of the old per-feature-box + range-scaled
nearest-neighbour method: a 20-D query at Mahalanobis distance ~8.9 from 800 standard-normal training points was
reported 'inside', and an in-distribution point was reported 'outside' because one coordinate left the box. The old
tests here (a 16-point ring with --factor) encoded that method: --factor and "spacing_threshold" are gone, the box is
a diagnostic unless --box-strict, and thresholds are calibrated quantiles, which need enough training points (a
16-point ring is now an input error). They are replaced by the cases below.
"""
import contextlib
import io
import json
import math
import re
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "check_surrogate_domain.py"
sys.path.insert(0, str(SCRIPT.parent))
import check_surrogate_domain as csd  # noqa: E402


def names(d):
    return [f"x{i}" for i in range(d)]


def run_main(payload, *extra):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "d.json"
        path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = csd.main([str(path), *extra])
        return code, json.loads(buf.getvalue())


class MeasuredFailureTests(unittest.TestCase):
    def setUp(self):
        self.rng = np.random.default_rng(20)
        self.train = self.rng.standard_normal((800, 20))

    def test_20d_far_query_is_outside(self):
        rep = csd.check({"features": names(20), "training": self.train.tolist(), "queries": [[2.0] * 20]})
        q = rep["queries"][0]
        self.assertGreater(q["mahalanobis"], 8.0)
        self.assertEqual(q["status"], "outside")
        self.assertEqual(q["outside_features"], [])  # inside every per-feature range: the old method said 'inside'
        self.assertFalse(rep["passed"])

    def test_in_distribution_false_positive_rate(self):
        draws = self.rng.standard_normal((200, 20))
        rep = csd.check({"features": names(20), "training": self.train.tolist(), "queries": draws.tolist()},
                        quantile=0.99)
        flagged = sum(q["status"] != "inside" for q in rep["queries"])
        self.assertLessEqual(flagged / 200, 0.03)
        self.assertLessEqual(rep["estimated_false_positive_rate"], 0.05)
        self.assertEqual(rep["n_held_out"], 160)

    def test_one_coordinate_outside_the_box_is_not_outside_unless_strict(self):
        query = [0.0] * 20
        query[3] = float(self.train[:, 3].max()) + 0.05  # just past the range in one feature, typical elsewhere
        rep = csd.check({"features": names(20), "training": self.train.tolist(), "queries": [query]})
        self.assertEqual(rep["queries"][0]["outside_features"], ["x3"])
        self.assertEqual(rep["queries"][0]["status"], "inside")
        self.assertTrue(any("diagnostic" in r for r in rep["queries"][0]["reasons"]))
        strict = csd.check({"features": names(20), "training": self.train.tolist(), "queries": [query]},
                           box_strict=True)
        self.assertEqual(strict["queries"][0]["status"], "outside")


class GeometryTests(unittest.TestCase):
    def test_off_the_correlation_ridge_is_outside(self):
        rng = np.random.default_rng(1)
        a = rng.standard_normal(1000)
        train = np.c_[a, a + 0.05 * rng.standard_normal(1000)]
        rep = csd.check({"features": ["a", "b"], "training": train.tolist(), "queries": [[1.0, -1.0], [1.0, 1.0]]})
        off, on = rep["queries"]
        self.assertEqual(off["outside_features"], [])  # inside the per-feature box
        self.assertEqual(off["status"], "outside")
        self.assertEqual(on["status"], "inside")

    def test_exact_linear_constraint_is_checked_through_the_dropped_direction(self):
        rng = np.random.default_rng(2)
        a, b = rng.standard_normal(500), rng.standard_normal(500)
        rep = csd.check({"features": ["a", "b", "sum"], "training": np.c_[a, b, a + b].tolist(),
                         "queries": [[0.5, 0.5, 1.0], [0.5, 0.5, 0.0]]})
        self.assertEqual(rep["dropped_directions"], 1)
        self.assertEqual([q["status"] for q in rep["queries"]], ["inside", "outside"])

    def test_constant_feature_does_not_crash_and_is_reported(self):
        rng = np.random.default_rng(3)
        train = np.c_[rng.standard_normal(200), np.full(200, 3.0), rng.standard_normal(200)]
        code, rep = run_main({"features": ["a", "c", "b"], "training": train.tolist(),
                              "queries": [[0.1, 3.0, -0.2], [0.1, 4.0, -0.2]]})
        self.assertEqual(code, 1)
        self.assertEqual(rep["constant_features"], ["c"])
        self.assertEqual([q["status"] for q in rep["queries"]], ["inside", "outside"])
        self.assertEqual(rep["queries"][1]["constant_feature_mismatch"], ["c"])

    def test_hole_in_the_training_data_is_sparse(self):
        rng = np.random.default_rng(4)
        grid = np.array([[i, j] for i in np.linspace(0, 1, 30) for j in np.linspace(0, 1, 30)
                         if not (0.3 < i < 0.7 and 0.3 < j < 0.7)])
        train = grid + rng.uniform(-0.005, 0.005, grid.shape)
        code, rep = run_main({"features": ["a", "b"], "training": train.tolist(),
                              "queries": [[0.1, 0.1], [0.5, 0.5], [3.0, 0.5]]})
        self.assertEqual(code, 1)
        self.assertEqual([q["status"] for q in rep["queries"]], ["inside", "sparse", "outside"])

    def test_3000_points_are_fast(self):
        rng = np.random.default_rng(5)
        payload = {"features": names(10), "training": rng.standard_normal((3000, 10)).tolist(),
                   "queries": rng.standard_normal((500, 10)).tolist()}
        start = time.perf_counter()
        rep = csd.check(payload)
        self.assertLess(time.perf_counter() - start, 5.0)
        self.assertEqual(rep["n_training"], 3000)

    def test_deterministic_for_a_seed(self):
        rng = np.random.default_rng(6)
        payload = {"features": names(3), "training": rng.standard_normal((300, 3)).tolist(), "queries": [[0, 0, 0]]}
        self.assertEqual(csd.check(payload, seed=4), csd.check(payload, seed=4))


class CliTests(unittest.TestCase):
    def test_box_only_domain(self):
        code, rep = run_main({"features": ["a"], "training_domain": {"a": [0, 1]}, "queries": [[0.5], [2.0]]})
        self.assertEqual(code, 1)
        self.assertEqual(rep["method"], "box-only")
        self.assertEqual([q["status"] for q in rep["queries"]], ["inside", "outside"])
        self.assertIn("box-only", rep["note"])

    def test_all_inside_is_exit_0(self):
        rng = np.random.default_rng(7)
        code, rep = run_main({"features": names(2), "training": rng.standard_normal((200, 2)).tolist(),
                              "queries": [[0.0, 0.1]]})
        self.assertEqual((code, rep["passed"]), (0, True))

    def test_bad_input_is_exit_2_with_a_json_error(self):
        rng = np.random.default_rng(8)
        train = rng.standard_normal((100, 2)).tolist()
        cases = {
            "not json": "{not json",
            "no training": {"features": ["a"], "queries": [[0.1]]},
            "features not a list": {"features": 3, "training": [[1]], "queries": [[1]]},
            "query dimension mismatch": {"features": ["a", "b"], "training": train, "queries": [[0.1]]},
            "query too long": {"features": ["a", "b"], "training": train, "queries": [[0.1, 0.2, 0.3]]},
            "training dimension mismatch": {"features": ["a", "b"], "training": train + [[1.0]], "queries": [[0, 0]]},
            "non-finite": {"features": ["a", "b"], "training": train, "queries": [[0.1, "x"]]},
            "too few points": {"features": ["a", "b"], "training": train[:16], "queries": [[0, 0]]},
        }
        for name, payload in cases.items():
            with self.subTest(name):
                code, rep = run_main(payload)
                self.assertEqual(code, 2)
                self.assertIn("error", rep)

    def test_numerical_failure_is_exit_3_not_1(self):
        rng = np.random.default_rng(9)
        train = (rng.standard_normal((100, 2)) * 1e300).tolist()  # covariance overflows
        code, rep = run_main({"features": ["a", "b"], "training": train, "queries": [[0.0, 0.0]]})
        self.assertEqual(code, 3)
        self.assertIn("numerical", rep["error"])

    def test_missing_file_through_the_command_line(self):
        res = subprocess.run([sys.executable, "-I", str(SCRIPT), "/nonexistent/domain.json"], capture_output=True,
                             text=True, timeout=600)
        self.assertEqual(res.returncode, 2)
        self.assertIn("error", json.loads(res.stdout))
        self.assertNotIn("Traceback", res.stderr)


RELEASED = Path(__file__).parent / "fixtures" / "domain_records_0_99_1.json"  # docs/dev/hep-ml/lanes/fix-9/studies/make_records.py


def statistics(model, queries):
    """Statuses and the three distances of every query."""
    rows = model.details(queries)
    return [row[0] for row in rows], {k: rows[0][2][k] for k in ("mahalanobis", "knn", "residual")}


class UnitsOfTheFeatures(unittest.TestCase):
    """sci-fix SURROGATE-DOMAIN-UNITS: a verdict does not depend on the units of the features. Before, directions with less than 1e-10
    of the largest variance were dropped in the units of the table, so an energy in MeV hid features of order one."""

    @staticmethod
    def sample(rng, n):
        """Two shapes in a relation of 10%, an exact sum, a heavy tail, a flag, a constant, a zero and an offset that is large beside its spread."""
        a = rng.normal(0.3, 0.1, n)
        b, tail, flag = a + rng.normal(0, 0.01, n), rng.standard_cauchy(n) ** 3, (rng.random(n) < 0.3).astype(float)
        return np.column_stack([a, b, a + b, tail, flag, np.full(n, 0.7), np.zeros(n), 1e4 + rng.normal(size=n)])

    def cases(self):
        rng = np.random.default_rng(91)
        train, queries = self.sample(rng, 700), self.sample(rng, 160)
        for block, (column, change) in enumerate(((1, 0.1), (2, 1e-3), (5, 1e-6), (6, 1e-12), (4, 30.0), (7, 60.0))):
            queries[40 + 20 * block:60 + 20 * block, column] += change
        return train, queries

    def test_powers_of_two_change_nothing(self):
        """Exact in floating point, so every status and distance is the same bit by bit."""
        rng, (train, queries) = np.random.default_rng(5), self.cases()
        wanted, distances = statistics(csd.DomainModel.fit(train), queries)
        self.assertGreater(wanted[:40].count("inside"), 34)
        self.assertEqual(set(wanted[40:]), {"outside"})  # each of the six changes is seen
        for number in range(42):
            units = 2.0 ** rng.integers(-300, 301, train.shape[1])
            if number >= 40:  # values whose squares are zero in double precision
                units = 2.0 ** rng.integers(-800, -599, train.shape[1])
            with self.subTest(number=number):
                found, other = statistics(csd.DomainModel.fit(train * units), queries * units)
                self.assertEqual(found, wanted)
                for name, values in distances.items():
                    self.assertEqual(other[name].tobytes(), values.tobytes(), name)

    def test_powers_of_ten_change_no_status(self):
        rng, (train, queries) = np.random.default_rng(6), self.cases()
        wanted, distances = statistics(csd.DomainModel.fit(train), queries)
        for number in range(40):
            units = 10.0 ** rng.integers(-60, 61, train.shape[1])
            found, other = statistics(csd.DomainModel.fit(train * units), queries * units)
            self.assertEqual(found, wanted, units)
            for name in ("mahalanobis", "knn"):
                np.testing.assert_allclose(other[name], distances[name], rtol=1e-9)

    def test_distance_against_scipy_with_one_feature_in_small_units(self):
        """Third-party definition: scipy.spatial.distance.mahalanobis, in units in which all spreads are of order one."""
        from scipy.spatial.distance import mahalanobis
        rng = np.random.default_rng(8)
        a = rng.normal(size=(900, 3)) @ np.array([[1, 0.5, 0], [0, 1, 0.3], [0, 0, 1]])
        units = np.array([2e6, 1.0, 1e-3])
        fitted = a[np.random.default_rng(0).permutation(900)[180:]]  # the documented split: 20% held out, seed 0
        inverse = np.linalg.inv(np.cov(fitted, rowvar=False))
        queries = rng.normal(size=(50, 3)) * 2
        rep = csd.check({"features": names(3), "training": (a * units).tolist(), "queries": (queries * units).tolist()})
        for row, q in zip(rep["queries"], queries):
            self.assertAlmostEqual(row["mahalanobis"], mahalanobis(q, fitted.mean(axis=0), inverse), delta=2e-6)  # printed with 6 decimals
        self.assertEqual(rep["dropped_directions"], 0)

    def test_the_broken_relation_is_seen_in_every_unit(self):
        """By construction: the second half of the queries breaks the relation of the two shapes by many of its spreads."""
        for name, case in json.loads(RELEASED.read_text())["cases"].items():
            with self.subTest(name):
                rep = csd.check({"features": case["features"], "training": case["training"], "queries": case["queries"]}, quantile=0.9, k=3, seed=1)
                self.assertEqual([q["status"] for q in rep["queries"][6:]], ["outside"] * 6)

    def test_features_of_similar_spread_keep_their_distances(self):
        case = json.loads(RELEASED.read_text())["cases"]["similar-spreads"]
        model = csd.DomainModel.fit(case["training"], **case["fit"])
        found, distances = statistics(model, case["queries"])
        self.assertEqual(found, case["statuses"])
        for name in ("mahalanobis", "knn"):
            np.testing.assert_allclose(distances[name], case[name], rtol=1e-9)
            self.assertAlmostEqual(model.thresholds[name] / case["record"]["thresholds"][name], 1, delta=1e-9)

    def test_a_constant_is_judged_by_its_own_size(self):
        rng = np.random.default_rng(3)
        train = np.column_stack([rng.normal(size=300), np.full(300, 1.6e-19), 1e-15 * rng.normal(1, 0.1, 300)])
        rep = csd.check({"features": ["x", "charge", "time"], "training": train.tolist(),
                         "queries": [[0, 1.6e-19, 1e-15], [0, 3.2e-19, 1e-15], [0, 1.6e-19, 9e-15]]})
        self.assertEqual(rep["constant_features"], ["charge"])
        self.assertEqual([q["status"] for q in rep["queries"]], ["inside", "outside", "outside"])

    def test_a_constant_in_the_other_precision(self):
        """Rounding a constant to single precision is no other value: training in double and queries in single precision, and the reverse."""
        rng = np.random.default_rng(31)
        x, queries = rng.normal(size=(300, 2)), rng.normal(size=(40, 2)) / 4
        for constant in (0.05, 0.3, 5.1, 1.1e4 + 0.1, 2e5 / 3, 1.6e-19, -0.7, 1e-37):
            single = float(np.float32(constant))
            self.assertNotEqual(single, constant)
            for stored, given in ((constant, single), (single, constant)):
                model = csd.DomainModel.fit(np.column_stack([x, np.full(300, stored)]))
                found, reasons = model.classify(np.column_stack([queries, np.full(40, given)]))
                self.assertNotIn("a feature constant in training has another value", sum(reasons, []), constant)
                self.assertGreater(found.count("inside"), 30)
                changed, _ = model.classify(np.column_stack([queries, np.full(40, given * (1 + 1e-6))]))
                self.assertEqual(set(changed), {"outside"}, constant)

    def test_a_feature_that_is_zero_in_training_has_no_size(self):
        """No unit can be assumed, so every value but 0 is another value."""
        x = np.random.default_rng(32).normal(size=(300, 2))
        model = csd.DomainModel.fit(np.column_stack([x, np.zeros(300)]))
        self.assertEqual(model.classify([[0, 0, 0.0], [0, 0, -0.0], [0, 0, 1e-300], [0, 0, 1.0]])[0], ["inside", "inside", "outside", "outside"])

    def test_one_extreme_training_value_is_named(self):
        """It hides a query at 50 usual spreads. By construction no other sample here has a point with 99% of a variance."""
        rng = np.random.default_rng(33)
        x = rng.normal(size=(2000, 3)) * [1.0, 1e6, 1e-9]
        query = [[0.0, 5e7, 0.0]]
        clean = csd.DomainModel.fit(x)
        self.assertEqual((clean.classify(query)[0], clean.warnings("abc")), (["outside"], []))
        fitted = np.random.default_rng(0).permutation(2000)[400]  # the documented split: 20% held out, seed 0
        for size in (1e3, 1e5, 1e12):
            spoiled = x.copy()
            spoiled[fitted, 1] = size * 1e6
            model = csd.DomainModel.fit(spoiled)
            again = csd.DomainModel.from_dict(json.loads(json.dumps(model.to_dict(), allow_nan=False)))
            (text,), (stored,) = model.warnings("abc"), again.warnings("abc")
            self.assertEqual(text, stored)
            self.assertIn("one training point makes more than 99% of the variance of 'b':", text)
        self.assertEqual(model.classify(query)[0], ["inside"])
        spoiled[fitted, 1] = 1e8  # 100 spreads: the feature is still looked at
        self.assertEqual(csd.DomainModel.fit(spoiled).warnings("abc"), [])
        usual = np.column_stack([rng.exponential(size=2000), rng.random(2000) < 0.01, rng.poisson(0.01, 2000), rng.lognormal(0, 1, 2000)])
        self.assertEqual(csd.DomainModel.fit(usual).warnings("abcd"), [])

    def test_dropped_directions_are_named(self):
        """Exact relations: a + b = c, and e = 2 d in another unit. f is free, g is constant."""
        rng = np.random.default_rng(12)
        a, b, d, f = rng.normal(size=(4, 400)) * np.array([[1], [1e-7], [1e8], [1]])
        train = np.column_stack([a, b * 1e7, a + b * 1e7, d, 2e-12 * d, f, np.full(400, 2.0)])
        features = ["a", "b", "c", "d", "e", "f", "g"]
        rep = csd.check({"features": features, "training": train.tolist(), "queries": [train[0].tolist()]})
        self.assertEqual(rep["dropped_directions"], 2)
        (text,) = rep["warnings"]
        self.assertIn("'a', 'b', 'c', 'd', 'e'", text)
        self.assertNotIn("'f'", text)
        self.assertNotIn("'g'", text)
        (text,) = csd.check({"features": features[:3], "training": train[:, :3].tolist(), "queries": [[0, 0, 0]]})["warnings"]
        self.assertIn("'a', 'b', 'c'", text)
        self.assertEqual(csd.check({"features": ["a", "b"], "training": train[:, :2].tolist(), "queries": [[0, 0]]})["warnings"], [])


class RecordsOfEarlierVersions(unittest.TestCase):
    """Domain models stored by release 0.99.1, whose axes are in the units of the table."""

    def test_they_keep_their_verdicts_and_say_what_they_do_not_see(self):
        blind = {"similar-spreads": [], "energy-in-small-units": [r"'a' \S+, 'b' \S+\."], "length-in-large-units": [r"'length' 1e-09\."]}
        for name, case in json.loads(RELEASED.read_text())["cases"].items():
            with self.subTest(name):
                model = csd.DomainModel.from_dict(case["record"])
                found, distances = statistics(model, case["queries"])
                self.assertEqual(found, case["statuses"])
                for key, values in distances.items():
                    np.testing.assert_allclose(values, case[key], rtol=1e-12, atol=1e-300)
                texts = model.warnings(case["features"])
                self.assertEqual(len(texts), len(blind[name]))
                for text, features in zip(texts, blind[name]):
                    self.assertRegex(text, f"units of the table: {features} Below it")
                    self.assertIn("earlier version", text)
                    self.assertNotIn("'energy'", text)
                self.assertEqual(model.to_dict(), case["record"])  # stored again, it is still a record of the earlier kind

    @staticmethod
    def earlier(x):
        """The record that release 0.99.1 made of these points: the same method with the axes in the units of the table."""
        model = csd.DomainModel.fit(x)
        white = model.white
        values, axes = np.linalg.eigh(np.cov(x[np.random.default_rng(0).permutation(len(x))[len(x) // 5:]], rowvar=False))
        keep = values > 1e-10 * values.max()
        white.basis, white.null, white.spread, white.alone = axes[:, keep] / np.sqrt(values[keep]), axes[:, ~keep], None, None
        white.dim, white.dropped, white.scale = int(keep.sum()), int((~keep).sum()), float(np.sqrt(values[keep].sum()))
        order = np.random.default_rng(0).permutation(len(x))
        held, fitted = order[:len(x) // 5], order[len(x) // 5:]
        model.z_fit, model._tree = white.transform(x[fitted])[0], None
        model.residual_floor = 1e-6 * white.scale
        model.thresholds, _ = model._thresholds(model._stats(x[held]))
        return model

    def test_the_warning_is_true(self):
        """Two shapes and their sum beside an energy, and events with the shapes or the sum of others. Without a warning the record finds as many as
        a new model. With one a change of a single feature is seen from the stated limit on, and not below it."""
        rng = np.random.default_rng(41)

        def sample(n, energy):
            a = rng.normal(size=n)
            b = 0.5 * a + rng.normal(size=n)
            return np.column_stack([energy * rng.normal(size=n), a, b, a + b])
        for energy, hidden in ((1.0, False), (1e3, False), (3e4, False), (1e5, True), (1.5e5, True), (1e7, True), (1e9, True)):
            with self.subTest(energy=energy):
                x, broken = sample(1500, energy), sample(400, energy)
                broken[:, 3] = rng.permutation(broken[:, 3])
                old, present = self.earlier(x), csd.DomainModel.fit(x)
                found, wanted = (model.classify(broken)[0].count("inside") for model in (old, present))
                self.assertLess(wanted, 20)
                texts = old.warnings(["energy", "a", "b", "sum"])
                self.assertEqual(len(texts), int(hidden))
                if not hidden:
                    self.assertLess(found, 40)
                    continue
                self.assertGreater(found, 250)
                changes = {name: float(value) for name, value in re.findall(r"'(\w+)' ([\d.e+-]+\d)", texts[0])}
                self.assertEqual(set(changes), {"a", "b", "sum"})
                for place, name in ((1, "a"), (2, "b"), (3, "sum")):
                    for factor, seen in ((0.9, False), (1.1, True)):  # printed with two digits
                        query = old.white.mean.copy()
                        query[place] += factor * changes[name]
                        flagged = old._flagged(old._stats(query[None]), old.thresholds)[0]
                        self.assertEqual(bool(flagged[0]), seen, (name, factor))

    def test_one_dropped_direction(self):
        """One feature of small spread has a limit of its own, which finds far values as a new model does. A gap in the middle of the training points
        is no distance from the mean, so it is missed, and the warning says so. A feature with a relation to a kept one is in the same place."""
        rng = np.random.default_rng(43)
        energy, side = 5e5 * rng.uniform(-1, 1, 1500), rng.choice([-1.0, 1.0], 1500)
        x = np.column_stack([energy, side + 0.05 * rng.normal(size=1500)])
        old, present = self.earlier(x), csd.DomainModel.fit(x)
        self.assertEqual(old.white.dropped, 1)
        self.assertGreater(old.thresholds["residual"], old.residual_floor)
        for value, found, wanted in ((1.0, "inside", "inside"), (6.0, "outside", "outside"), (0.0, "inside", "sparse")):
            query = [[1e5, value]]
            self.assertEqual((old.classify(query)[0][0], present.classify(query)[0][0]), (found, wanted), value)
        self.assertRegex(old.warnings(["energy", "side"])[0], r"units of the table: 'side' 1\.\d+\. Below it .* in a gap between the training points")
        a = rng.normal(size=1500)
        for energy, hidden in ((1e3, False), (3e4, True)):  # c is 1% of a, both small beside the energy
            old = self.earlier(np.column_stack([energy * rng.normal(size=1500), a, 0.01 * a]))
            self.assertEqual(old.white.dropped, 1)
            self.assertEqual(old.classify([[0.0, 1.0, -0.01]])[0][0], "inside" if hidden else "outside")
            self.assertEqual([("'c' " in w, "'a' " in w) for w in old.warnings(["energy", "a", "c"])], [(True, False)] * hidden)

    def test_a_new_record_survives_storage(self):
        train, queries = UnitsOfTheFeatures().cases()
        train, queries = train * 1e9, queries * 1e9
        model = csd.DomainModel.fit(train)
        again = csd.DomainModel.from_dict(json.loads(json.dumps(model.to_dict(), allow_nan=False)))
        self.assertEqual(statistics(model, queries)[0], statistics(again, queries)[0])
        self.assertEqual(model.warnings(names(8)), again.warnings(names(8)))
        self.assertIn("'x0', 'x1', 'x2'", again.warnings(names(8))[0])

    def test_a_record_of_train_bdt_is_no_older_record(self):
        """It has no spread either, but its axes are in units of the rounding of each feature, so it is not blind to a small one."""
        sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "assets"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills" / "hep-ml" / "assets"))
        import bdt_records
        from training_data import domain_warnings
        rng = np.random.default_rng(2)
        x = np.column_stack([rng.normal(size=(600, 2)), np.zeros(600)]) * [1e6, 1.0, 1.0]
        x[:, 2] = x[:, 0] + 1e6 * x[:, 1]
        model, _ = bdt_records.fit_domain_model(np, x, lambda j: (x[:, j].min(), x[:, j].max()), 0)
        self.assertEqual(model.white.dropped, 1)
        self.assertEqual(domain_warnings({"model": json.loads(json.dumps(model.to_dict()))}, ["a", "b", "c"]), [])

    def test_a_mahalanobis_record_of_an_earlier_trainer(self):
        """Checkpoints from before the shared domain model hold mean and covariance, which inference.py inverts with a limit of 1e-15."""
        sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "assets"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills" / "hep-ml" / "assets"))
        from training_data import domain_warnings
        features = ["energy", "a", "b", "fixed"]
        for energy, named in ((1.0, None), (1e6, None), (1e9, "'a', 'b'")):
            record = {"cov": np.diag([energy ** 2, 0.01, 0.02, 0.0]).tolist(), "mean": [0.0] * 4, "mahalanobis_threshold": 3.0}
            texts = domain_warnings(record, features)
            self.assertEqual(len(texts), 1 if named else 0, energy)
            if named:
                self.assertIn(f"nearly blind to {named}.", texts[0])
        a, b = np.random.default_rng(6).normal(size=(2, 500))
        x = np.column_stack([a, b, a + b, np.full(500, 0.05)])  # nothing hides here, but this record has no residual of the relation
        (text,) = domain_warnings({"cov": np.cov(x, rowvar=False).tolist(), "mean": x.mean(axis=0).tolist(), "mahalanobis_threshold": 3.0}, ["a", "b", "sum", "fixed"])
        self.assertIn("does not compare an event with the linear relation(s) that the training obeys among 'a', 'b', 'sum'.", text)

    def test_the_provider_that_reads_the_record_itself(self):
        """adapters/cr-propagation evaluates the stored numbers with its own code."""
        import types
        sys.path.insert(0, str(ROOT / "adapters" / "cr-propagation" / "assets"))
        self.addCleanup(sys.path.remove, str(ROOT / "adapters" / "cr-propagation" / "assets"))
        from emulator_provider import Emulator
        train, queries = UnitsOfTheFeatures().cases()
        units = np.array([1, 1, 1, 1e6, 1, 1e-15, 1, 1])
        model = csd.DomainModel.fit(train * units)
        reader = types.SimpleNamespace(domain=model.to_dict(), _tree=None)
        found = [Emulator.domain_status(reader, q)[0] for q in queries * units]
        self.assertEqual(found, model.classify(queries * units)[0])


class RoundingOfTheQueries(unittest.TestCase):
    """sci-fix SURROGATE-DOMAIN-ROUNDING: usual events were flagged when rounding moved them over a threshold. Exact relations: single precision broke them
    by more than 1e-6 of a spread. Features with few values: their distances lie on the threshold, and one row is summed in another order than many."""

    @staticmethod
    def related(rng, n, offset):
        a, b = offset + rng.normal(size=(2, n))
        return np.column_stack([a, b, a + b, a - b])

    @staticmethod
    def flagged(model, x):
        return np.array([status != "inside" for status in model.classify(x)[0]])

    def test_single_precision_changes_no_verdict_of_an_exact_relation(self):
        """The training is in double precision. As float32 or as its text the usual events keep the rate of the double ones, and none breaks the relation."""
        for offset in (1, 100, 1000, 10000):
            for seed in range(3):
                rng = np.random.default_rng([seed, offset])
                model, events = csd.DomainModel.fit(self.related(rng, 2000, offset), seed=seed), self.related(rng, 1000, offset)
                single = events.astype(np.float32)
                text = single.astype(str).astype(float)  # as a CSV file holds them
                self.assertFalse(np.array_equal(single, text))
                for name, stored in (("float32", single), ("text", text)):
                    with self.subTest(offset=offset, seed=seed, stored=name):
                        self.assertNotIn("near-zero-variance", str(model.classify(stored)[1]))
                        self.assertLess(self.flagged(model, stored).mean(), 0.03)

    def test_a_broken_sum_against_exact_arithmetic(self):
        """c = a + b with a break of known size. The exact sum of fractions decides: beyond 1e-6 of the overall spread the relation is broken, in single
        precision beyond that and the largest rounding of the three numbers, 2^-24 of their sizes."""
        from fractions import Fraction
        rng, seen = np.random.default_rng(3), {}
        for offset in (0, 30, 3000, 1e6):
            train = self.related(rng, 1500, offset)[:, :3]
            model = csd.DomainModel.fit(train)
            fitted = train[np.random.default_rng(0).permutation(1500)[300:]]  # the documented split: 20% held out, seed 0
            unit = float(np.sqrt(fitted.var(axis=0, ddof=1).sum()))  # length of (1, 1, -1) in standard deviations of the features
            events = self.related(rng, 400, offset)[:, :3]
            events[:, 2] += rng.choice([-1, 1], 400) * 10 ** rng.uniform(-8, -0.5, 400)
            for precision, stored in (("double", events), ("single", events.astype(np.float32).astype(float))):
                found = [any("near-zero-variance" in reason for reason in reasons) for reasons in model.classify(stored)[1]]
                for (a, b, c), broken in zip(stored.tolist(), found):
                    change = abs(Fraction(a) + Fraction(b) - Fraction(c))
                    limit = 1e-6 * math.sqrt(3) * unit + (2 ** -24 * (abs(a) + abs(b) + abs(c)) if precision == "single" else 0)
                    if abs(float(change) / limit - 1) > 0.02:  # not on the limit itself, where the rounding of the mean counts
                        self.assertEqual(broken, float(change) > limit, (offset, precision, float(change), limit))
                        seen[precision, broken] = seen.get((precision, broken), 0) + 1
        self.assertGreater(min(seen.values()), 300, seen)
        self.assertEqual(len(seen), 4)

    def test_double_precision_keeps_a_strict_relation(self):
        """Start, stop and length of a run in seconds since 1970: in single precision a start is known to 64 s only, in double precision a break of 1 s is seen."""
        rng = np.random.default_rng(4)

        def runs(n):
            start, length = 1.7e9 + 1e6 * rng.random(n), rng.normal(3000, 300, n)
            return np.column_stack([start, start + length, length])
        model, events = csd.DomainModel.fit(runs(2000)), runs(500)
        self.assertLess(self.flagged(model, events).mean(), 0.03)
        broken = events + [0, 0, 10]
        self.assertEqual(self.flagged(model, broken).mean(), 1.0)

    @staticmethod
    def runs(rng, n, step):
        """Start, stop and length of runs in seconds since 1970, starting on a multiple of step; lengths in whole seconds with a spread of 300 s."""
        start, length = np.round((1.7e9 + 3e7 * rng.random(n)) / step) * step, np.round(rng.normal(3000, 300, n))
        return np.column_stack([start, start + length, length])

    def test_round_numbers_in_double_precision_keep_a_strict_relation(self):
        """A start on a whole hour has few digits, so it looks like the text of a number in single precision, but stop does not. A length that is wrong by
        0.1 to 0.5 spreads is found, whatever the steps of the start."""
        for name, step in (("hours", 3600), ("10 minutes", 600), ("minutes", 60), ("seconds", 1)):
            rng = np.random.default_rng([11, step])
            model, events = csd.DomainModel.fit(self.runs(rng, 3000, step)), self.runs(rng, 1000, step)
            self.assertLess(self.flagged(model, events).mean(), 0.03, name)
            self.assertLess(self.flagged(model, events.astype(np.float32)).mean(), 0.03, name)
            for late in (30, 60, 150):
                with self.subTest(name, late=late):
                    self.assertGreater(self.flagged(model, events + [0, 0, late]).mean(), 0.95)

    def test_round_numbers_of_a_known_type(self):
        """Start and length on whole 10 minutes: here start, stop and length can all look like single precision. With the type of the columns none does."""
        rng = np.random.default_rng(12)

        def runs(n):
            start, length = 600 * np.round((1.7e9 + 3e7 * rng.random(n)) / 600), 600 * rng.integers(1, 12, n).astype(float)
            return np.column_stack([start, start + length, length])
        model, events = csd.DomainModel.fit(runs(3000)), runs(1000) + [0, 0, 100]
        found = {name: (np.array(model.classify(events, stored)[0]) != "inside").mean() for name, stored in (("double", ["float64"] * 3), ("whole", ["int64"] * 3), ("text", None))}
        self.assertGreater(min(found["double"], found["whole"]), 0.99, found)
        self.assertLess(found["text"], 0.9, found)  # the stated limit of the guess
        first, second = 8_000_000 + rng.integers(-3000, 3000, (2, 3000))  # counts that single precision holds, with a sum that is wrong by one
        counts = np.column_stack([first, second, first + second])
        model_of_counts = csd.DomainModel.fit(counts[:2000])
        self.assertLess(self.flagged(model_of_counts, counts[2000:]).mean(), 0.03)
        self.assertEqual(set(model_of_counts.classify(counts[2000:] + [0, 0, 1], ["int64"] * 3)[0]), {"outside"})
        with self.assertRaisesRegex(ValueError, "must have 3 types"):
            model.classify(events, ["float64"])

    def test_a_relation_of_columns_in_both_precisions(self):
        """a and b in single, their sum in double precision. From the numbers alone this is a broken relation, as before the repair (the stated price);
        with the types of the columns the usual events are inside and a break beyond the rounding is found."""
        rng = np.random.default_rng(13)
        model, events = csd.DomainModel.fit(self.related(rng, 2000, 1000)[:, :3]), self.related(rng, 1000, 1000)[:, :3]
        events[:, :2] = events[:, :2].astype(np.float32)
        types = [np.float32, np.dtype("float32"), "float64"]
        self.assertGreater(self.flagged(model, events).mean(), 0.5)
        self.assertLess((np.array(model.classify(events, types)[0]) != "inside").mean(), 0.03)
        self.assertEqual(set(model.classify(events + [0, 0, 0.01], types)[0]), {"outside"})
        copied = events.astype(np.float32).astype(float)  # single precision that was copied into double columns is still recognized
        self.assertLess((np.array(model.classify(copied, ["float64"] * 3)[0]) != "inside").mean(), 0.03)

    def test_each_relation_is_judged_by_its_own_numbers(self):
        """A sum in single and run times in double precision in one table: neither relation changes what is known of the other."""
        rng = np.random.default_rng(14)

        def sample(n):
            return np.column_stack([self.related(rng, n, 1000)[:, :3].astype(np.float32), self.runs(rng, n, 1)])
        x = np.column_stack([self.related(rng, 2000, 1000)[:, :3], self.runs(rng, 2000, 1)])
        model, events = csd.DomainModel.fit(x), sample(500)
        self.assertEqual(model.white.dropped, 2)
        self.assertLess(self.flagged(model, events).mean(), 0.03)
        self.assertGreater(self.flagged(model, events + [0, 0, 0, 0, 0, 60]).mean(), 0.95)
        self.assertGreater(self.flagged(model, (events + [0, 0, 0.01, 0, 0, 0]).astype(np.float32)).mean(), 0.95)

    def test_double_precision_does_not_hide_a_far_event(self):
        """Two times near 1.7e9 s that differ by 3e-5 s: along their difference even double precision is spreads long. A third feature 4 spreads off is outside."""
        rng = np.random.default_rng(15)

        def sample(n):
            time = 1.7e9 + rng.normal(size=n)
            return np.column_stack([time, time + 3e-5 * rng.normal(size=n), rng.normal(size=n)])
        model, events = csd.DomainModel.fit(sample(3000)), sample(500)
        self.assertLess(self.flagged(model, events).mean(), 0.03)
        events[:, 2] = 4
        self.assertEqual(self.flagged(model, events).mean(), 1.0)
        self.assertEqual([model.classify(row[None])[0][0] for row in events], model.classify(events)[0])

    def test_rounding_does_not_hide_a_far_event(self):
        """A sum that holds within 1e-4 spreads, at 10,000 spreads from zero, is a whitened direction in which rounding is six spreads long. An event 8 spreads
        away in another feature stays outside in single precision."""
        rng = np.random.default_rng(10)
        x = np.column_stack([self.related(rng, 2500, 10000)[:, :3], rng.normal(size=2500)])
        x[:, 2] += 1e-4 * rng.normal(size=2500)
        model, events = csd.DomainModel.fit(x[:2000]), x[2000:].copy()
        self.assertEqual(model.white.dropped, 0)
        self.assertLess(self.flagged(model, events).mean(), 0.03)
        events[:, 3] = 8
        self.assertEqual(self.flagged(model, events.astype(np.float32)).mean(), 1.0)

    def test_every_combination_of_few_values_alone_and_together(self):
        """Exhaustive over the combinations. Each makes more than 0.5% of the training events, so by the rank of the thresholds each is inside."""
        import itertools
        for name, values in (("two flags", [(0, 1)] * 2), ("three integers", [(0, 1, 2)] * 3), ("charge, flag, tenths", [(-1, 1), (0, 1), (0.1, 0.2, 0.3, 0.7)]),
                             ("large integers", [(100001, 100002, 100005)] * 2)):
            every = np.array(list(itertools.product(*values)), dtype=float)
            for seed in range(10):
                rng = np.random.default_rng([seed, len(every)])
                model = csd.DomainModel.fit(every[rng.integers(0, len(every), 4000)], seed=seed)
                with self.subTest(name, seed=seed):
                    self.assertEqual(set(model.classify(every)[0]), {"inside"})
                    self.assertEqual([model.classify(row[None])[0][0] for row in every], ["inside"] * len(every))
                    self.assertEqual([model.classify(row[None].astype(np.float32))[0][0] for row in every], ["inside"] * len(every))
                    for width in (2, 3, 7):
                        self.assertEqual(sum((model.classify(every[i:i + width])[0] for i in range(0, len(every), width)), []), ["inside"] * len(every))
                    between = every.copy()
                    between[:, 1] = (values[1][0] + values[1][1]) / 2
                    self.assertNotIn("inside", model.classify(between)[0])  # a value between two of them is still in a gap

    def test_a_verdict_does_not_depend_on_the_other_queries(self):
        """Mixed features, some rare values, and queries that are usual, off a relation or far away."""
        rng = np.random.default_rng(6)

        def sample(n):
            jets, x = rng.poisson(2, n), rng.normal(50, 1, n)
            return np.column_stack([jets, rng.choice([-1, 1], n), x, x + jets, rng.random(n) < 0.02]).astype(float)
        for seed in range(4):
            model, queries = csd.DomainModel.fit(sample(1500), seed=seed), sample(200)
            queries[150:170, 3] += 0.01
            queries[170:, 2:4] += 20
            wanted, reasons = model.classify(queries)
            alone = [model.classify(row[None]) for row in queries]
            self.assertEqual([a[0][0] for a in alone], wanted)
            self.assertEqual([a[1][0] for a in alone], reasons)
            order = rng.permutation(200)
            self.assertEqual(model.classify(queries[order])[0], [wanted[i] for i in order])
            self.assertEqual(set(wanted[150:]), {"outside"})

    def test_a_threshold_from_another_processor(self):
        """A stored model holds thresholds that another machine summed: the last digits differ, the verdicts of tied distances do not."""
        rng = np.random.default_rng(7)
        x = rng.integers(0, 3, (2000, 3)).astype(float)
        record = csd.DomainModel.fit(x).to_dict()
        record["thresholds"] = {name: None if value is None else value * (1 - 4e-16) - 4e-16 for name, value in record["thresholds"].items()}
        self.assertEqual(set(csd.DomainModel.from_dict(record).classify(np.unique(x, axis=0))[0]), {"inside"})

    def test_models_of_earlier_versions(self):
        """The rule is applied to a stored model as well, in its own units: single precision changes no verdict of the stored queries, and broken ones stay outside."""
        for name, case in json.loads(RELEASED.read_text())["cases"].items():
            model = csd.DomainModel.from_dict(case["record"])
            self.assertEqual(model.classify(np.float32(case["queries"]))[0], case["statuses"], name)
        rng = np.random.default_rng(8)
        old = RecordsOfEarlierVersions.earlier(self.related(rng, 2000, 1000))
        events = self.related(rng, 500, 1000)
        self.assertLess(self.flagged(old, events.astype(np.float32)).mean(), 0.03)
        self.assertEqual(self.flagged(old, np.float32(events + [0, 0, 0.01, 0])).mean(), 1.0)

    def test_a_record_of_train_bdt_keeps_its_limits(self):
        """Its thresholds are raised by the rounding already; raising them again would let a break of twice the rounding pass."""
        rng = np.random.default_rng(9)
        x = self.related(rng, 2000, 1000)
        sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "assets"))
        self.addCleanup(sys.path.remove, str(ROOT / "skills" / "hep-ml" / "assets"))
        import bdt_records
        model, _ = bdt_records.fit_domain_model(np, x, lambda j: (x[:, j].min(), x[:, j].max()), 0)
        events = self.related(rng, 500, 1000).astype(np.float32).astype(float)
        events[:, 2] += rng.uniform(0, 1e-3, 500)
        events = events.astype(np.float32).astype(float)
        rows = model.details(events)
        off = [any("near-zero-variance" in reason for reason in row[1]) for row in rows]
        self.assertEqual(off, (rows[0][2]["residual"] > model.thresholds["residual"]).tolist())
        self.assertGreater(sum(off), 50)


class FewGroups(unittest.TestCase):
    """2 or 5 equal groups ended with IndexError: index -1 is out of bounds."""

    def test_the_message_says_what_is_needed(self):
        x = np.random.default_rng(1).normal(size=(1000, 2))
        for number in (1, 2, 3, 5):
            groups = [i * number // 1000 for i in range(1000)]
            with self.subTest(number=number):
                code, rep = run_main({"features": ["a", "b"], "training": x.tolist(), "queries": [[0, 0]], "groups": groups})
                self.assertEqual((code, rep["status"]), (2, "rejected"))
                self.assertRegex(rep["error"], rf"^ValueError: too few groups to calibrate: .* took 1 of {number} group\(s\) .* at least 2 must be held out")
                self.assertIn("Give more groups: 6 are enough", rep["error"])
                self.assertNotIn("holdout_fraction", rep["error"])  # the trainers print this text, too, and have no such option
        for number, fraction in ((6, 0.2), (3, 0.4), (10, 0.2)):  # enough: more than 1 / fraction groups
            groups = [i * number // 1000 for i in range(1000)]
            for seed in range(5):
                self.assertGreater(csd.DomainModel.fit(x, seed=seed, groups=groups, holdout_fraction=fraction).fp_tested, 0)
        with self.assertRaisesRegex(ValueError, "too few groups to calibrate: .* took 2 of 2 group"):
            csd.DomainModel.fit(x, groups=[i // 500 for i in range(1000)], holdout_fraction=0.9)
        for fraction in (0.05, 0.1, 0.15, 0.2, 0.3, 0.5, 0.7, 0.9):  # the number in the message is enough, and is the smallest one
            with self.assertRaisesRegex(ValueError, "Give more groups") as caught:
                csd.DomainModel.fit(x, groups=["one"] * 1000, holdout_fraction=fraction)
            wanted = int(re.search(r"Give more groups: (\d+)", str(caught.exception))[1])
            rows = x[:wanted * (1000 // wanted)]
            csd.DomainModel.fit(rows, groups=[i % wanted for i in range(len(rows))], holdout_fraction=fraction)
            with self.assertRaisesRegex(ValueError, "Give more groups"):
                fewer = x[:(wanted - 1) * (1000 // (wanted - 1))]
                csd.DomainModel.fit(fewer, groups=[i % (wanted - 1) for i in range(len(fewer))], holdout_fraction=fraction)


if __name__ == "__main__":
    unittest.main()
