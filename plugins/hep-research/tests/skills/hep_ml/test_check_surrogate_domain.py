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
        blind = {"similar-spreads": [], "energy-in-small-units": ["'a', 'b'"], "length-in-large-units": ["'length'"]}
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
                    self.assertIn(f"nearly blind to {features}", text)
                    self.assertIn("earlier version", text)
                    self.assertNotIn("'energy'", text)
                self.assertEqual(model.to_dict(), case["record"])  # stored again, it is still a record of the earlier kind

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


if __name__ == "__main__":
    unittest.main()
