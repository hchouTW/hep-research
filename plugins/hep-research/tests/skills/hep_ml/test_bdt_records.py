"""assets/bdt_records.py: what a training run records for scoring other samples (interface I2, part of lane C2).

Counts and thresholds are computed again in the tests, from the events or from the stored files. All data are SYNTHETIC."""
import csv
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

HAS_NUMPY = all(importlib.util.find_spec(m) for m in ("numpy", "scipy"))
HAS_XGBOOST = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
HAS_SKLEARN = HAS_NUMPY and importlib.util.find_spec("sklearn") is not None
if HAS_NUMPY:
    import numpy as np
    sys.path.insert(0, str(checks.ML / "assets"))
    import bdt_records
    from check_surrogate_domain import DomainModel
SENTINEL = -999.0


def training_table(n=3000, seed=3):
    """gap_a and gap_b hold the sentinel for some events, one of them also NaN."""
    rng = np.random.default_rng(seed)
    label = np.arange(n) // 2 % 2  # both classes in both folds
    table = {"row": np.arange(n) + 50_000, "event": np.arange(n), "label": label, "w": rng.uniform(0.5, 1.5, n),
             "x0": rng.normal(label, 1), "x1": rng.normal(size=n), "target": rng.normal(5, 1, n) + label}
    gap_a, gap_b = rng.random(n) < 0.25, rng.random(n) < 0.05
    table["gap_a"] = np.where(gap_a, SENTINEL, rng.normal(0.5 * label, 1))
    table["gap_b"] = np.where(gap_b, np.where(rng.random(n) < 0.5, SENTINEL, np.nan), rng.normal(size=n))
    return table, gap_a, gap_b


def train(folder, table, name="run", backend="xgboost", **config):
    folder = Path(folder)
    cfg = {"features": ["x0", "gap_a", "x1", "gap_b"], "missing_values": {"gap_a": SENTINEL, "gap_b": SENTINEL}, "label": "label",
           "weight": "w", "event_number": "event", "folds": 2, "backend": backend, "objective": "auc",
           "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [15]}, **config}
    np.savez(folder / "events.npz", **table)
    (folder / "config.json").write_text(json.dumps(cfg))
    done = subprocess.run([sys.executable, "-B", str(checks.ML / "scripts/train_bdt.py"), "--data", str(folder / "events.npz"), "--config",
                           str(folder / "config.json"), "--negative-weights", "reject", "--out-dir", str(folder / name)],
                          capture_output=True, text=True, timeout=600)
    summary = folder / name / "run_summary.json"
    return done, json.loads(done.stdout), checks.strict_json(summary) if summary.exists() else None


def run_state(x, folder, groups=None, **config):
    """The part of the trainer's state that the records read."""
    names = [f"f{j}" for j in range(x.shape[1])]
    return {"np": np, "cfg": {"features": names, "seed": 0, "missing_values": {}, **bdt_records.DEFAULTS, **config}, "x": x, "n": len(x),
            "split_groups": groups or [str(i) for i in range(len(x))], "out_dir": Path(folder), "models": [{"rounds": 1}], "warnings": [],
            "summary_additions": {}, "result_additions": {}}


def domain_models(x, groups=None, **config):
    """(summary fields, loaded models) of a feature matrix."""
    with tempfile.TemporaryDirectory() as folder:
        fields = bdt_records.write_domain_models(run_state(x, folder, groups, **config))
        return fields, [DomainModel.from_dict(checks.strict_json(Path(folder, e["file"]))) for e in fields.get("domain_models", [])]


def flags(model, x):
    return np.array([status != "inside" for status in model.classify(x)[0]])


class SummaryFixtureTests(unittest.TestCase):
    def test_run_summary_fixture(self):
        """The run summary this lane writes (I2)."""
        folder = checks.FIXTURES / "bdt_run"
        summary = checks.strict_json(folder / "run_summary.json")
        self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder), [])


@unittest.skipUnless(HAS_NUMPY, "numpy or scipy not installed")
class DomainModelTests(unittest.TestCase):
    def test_thresholds_come_from_events_outside_the_fit(self):
        """The split is repeated here from its seed; distances to the stored fit points give the stored thresholds."""
        for n, held_out in ((400, 200), (600, 300), (3000, 1000), (12_000, 2000)):
            with self.subTest(rows=n):
                x = np.random.default_rng(n).normal(size=(n, 3)) * [1, 1e-6, 1e4] + [0, 2e-5, -3]
                fields, (model,) = domain_models(x)
                entry = fields["domain_models"][0]
                events = min(n, 10_000)
                self.assertEqual((entry["rows"], entry["events"], entry["held_out_events"]), (n, events, held_out))
                chosen = np.arange(n) if n == events else np.sort(np.random.default_rng(0).choice(n, events, replace=False))
                split = np.random.default_rng(0).permutation(events)
                kept_out, fitted = x[chosen][split[:held_out]], x[chosen][split[held_out:]]
                points = (fitted - model.white.mean) @ model.white.basis
                np.testing.assert_allclose(points, model.z_fit, rtol=1e-7, atol=1e-9)
                np.testing.assert_allclose(np.cov(points, rowvar=False), np.eye(3), atol=1e-9)
                z = (kept_out - model.white.mean) @ model.white.basis
                neighbour = np.sort(np.linalg.norm(z[:, None] - points[None], axis=2), axis=1)[:, 4]
                rank = math.ceil((held_out + 1) * 0.995)
                moved = np.linalg.norm(2.0 ** -24 * np.abs(fitted).max(axis=0) @ np.abs(model.white.basis))  # by single precision
                for name, values in (("mahalanobis", np.linalg.norm(z, axis=1)), ("knn", neighbour)):
                    self.assertAlmostEqual((np.sort(values)[rank - 1] + moved) / model.thresholds[name], 1, delta=1e-9)

    def test_smallest_sample_and_what_has_no_model(self):
        rng = np.random.default_rng(1)
        x = rng.normal(size=(2000, 3))
        x[:400, 0] = np.nan
        x[400:799, 1] = np.nan
        x[799:1300] = np.nan
        x[1300:1303, 2] = np.inf
        x[1303, 2] = 1e39
        fields, models = domain_models(x)
        self.assertEqual([(e["missing_features"], e["features"], e["rows"]) for e in fields["domain_models"]],
                         [([], ["f0", "f1", "f2"], 696), (["f0"], ["f1", "f2"], 400)])
        self.assertEqual([m.d for m in models], [3, 2])
        left_out = {str(e["missing_features"]): (e["rows"], e["reason"]) for e in fields["domain_not_modelled"]["patterns"]}
        self.assertEqual({k: v[0] for k, v in left_out.items()}, {"None": 4, "['f0', 'f1', 'f2']": 501, "['f1']": 399})
        self.assertIn("infinite", left_out["None"][1])
        self.assertIn("no feature", left_out["['f0', 'f1', 'f2']"][1])
        self.assertIn("fewer than 400", left_out["['f1']"][1])
        self.assertEqual(fields["domain_not_modelled"]["rows"], 904)

    def test_number_of_patterns_and_of_events(self):
        rng = np.random.default_rng(2)
        x = rng.normal(size=(30_000, 70))  # more features than bits in one word
        gone = rng.random((len(x), 3)) < 0.3
        x[:, [0, 40, 69]] = np.where(gone, np.nan, x[:, [0, 40, 69]])
        fields, models = domain_models(x[:, :], domain_events=500, domain_max_patterns=2)
        expected = {}
        for row in gone.tolist():
            pattern = tuple(name for name, absent in zip(("f0", "f40", "f69"), row) if absent)
            expected[pattern] = expected.get(pattern, 0) + 1
        ordered = sorted(expected.values(), reverse=True)
        self.assertEqual([e["rows"] for e in fields["domain_models"]], ordered[:2])
        self.assertEqual([e["events"] for e in fields["domain_models"]], [500, 500])
        everything = fields["domain_models"] + fields["domain_not_modelled"]["patterns"]
        self.assertEqual({tuple(e["missing_features"]): e["rows"] for e in everything}, expected)
        self.assertEqual({e["reason"] for e in fields["domain_not_modelled"]["patterns"]},
                         {"not among the 2 most frequent patterns (domain_max_patterns)"})
        fields, models = domain_models(x, domain_events=0)
        self.assertNotIn("domain_models", fields)
        self.assertEqual((fields["domain_not_modelled"]["rows"], fields["domain_not_modelled"]["reason"]), (30_000, "domain_events is 0"))

    def test_flagged_fraction_of_new_events(self):
        """Mean over trainings within the recorded bound, and the recorded limit holds. The study in the lane folder has more settings."""
        rng, seen, fields = np.random.default_rng(7), [], None
        mixing = np.array([[1, 0.9, 0], [0, 0.3, 0], [0, 0, 1e-7]])
        for _ in range(60):
            fields, (model,) = domain_models(rng.normal(size=(600, 3)) @ mixing)
            seen.append(flags(model, rng.normal(size=(2000, 3)) @ mixing).mean())
        limits = fields["domain_models"][0]["flagged_fraction"]
        self.assertAlmostEqual(limits["expected_at_most"], 2 * (1 / 301), places=12)
        self.assertAlmostEqual(limits["limit_95"], 2 * (1 - 0.025 ** (1 / 300)), places=12)  # Beta(1, 300)
        self.assertLess(np.mean(seen), limits["expected_at_most"] + 3 * np.std(seen) / math.sqrt(60))
        self.assertGreater(np.mean(seen), 0.3 * limits["expected_at_most"])
        self.assertLessEqual(np.mean(np.array(seen) > limits["limit_95"]), 0.05 + 3 * math.sqrt(0.05 * 0.95 / 60))

    def test_units_do_not_matter(self):
        rng = np.random.default_rng(5)
        x, fresh = rng.normal(size=(3000, 4)), rng.normal(size=(2000, 4)) * 1.3
        factor, shift = np.array([1e-9, 1, 1e9, 1e-3]), np.array([0, 100, 0, 1e-2])
        _, (plain,) = domain_models(x)
        _, (other,) = domain_models(x * factor + shift)
        stats = plain.details(fresh)[0][2]
        clear = np.all([np.abs(stats[k] / plain.thresholds[k] - 1) > 1e-6 for k in ("mahalanobis", "knn")], axis=0)
        self.assertGreater(flags(plain, fresh).sum(), 50)
        np.testing.assert_array_equal(flags(plain, fresh)[clear], flags(other, fresh * factor + shift)[clear])
        displaced = shift + factor * np.array([[20.0, 0, 0, 0], [0, 0, 0, 0]])
        self.assertEqual(flags(other, displaced).tolist(), [True, False])

    def test_single_precision_gives_the_same_flags(self):
        """Also for a constant and for an exact relation between large features, where rounding is no violation."""
        rng = np.random.default_rng(6)

        def population(n):
            a, b = rng.normal(5000, 3, n), rng.normal(2000, 2, n)
            return np.column_stack([a, b, a + b, np.full(n, 0.1), rng.normal(size=n)])
        fields, (model,) = domain_models(population(3000))
        self.assertEqual((model.white.constant.tolist(), model.white.dropped), ([False] * 3 + [True, False], 1))
        self.assertAlmostEqual(fields["domain_models"][0]["flagged_fraction"]["expected_at_most"], 3 * (1001 - 996) / 1001 + 3 / 3001)
        fresh = population(4000)
        self.assertLessEqual(np.mean(flags(model, fresh) != flags(model, fresh.astype(np.float32))), 0.001)
        self.assertLess(flags(model, fresh.astype(np.float32)).mean(), 0.03)
        typical = np.array([[5000, 2000, 7000, 0.1, 0]])
        broken = typical + np.array([[0, 0, 0.5, 0, 0], [0, 0, 0, 1e-5, 0]])
        self.assertEqual(flags(model, np.concatenate([typical, broken])).tolist(), [False, True, True])

    def test_power_after_training_in_single_precision(self):
        """Two features and their sum: rounding noise is all that is left of the relation. The model must still see a change in the
        other features, as well as DomainModel itself does, and a broken relation."""
        rng, root = np.random.default_rng(13), np.linalg.cholesky([[1, 0.95], [0.95, 1]]).T

        def population(n, flip=1.0, broken=0.0):
            a, b = rng.normal(0, 1, n) + ratio, rng.normal(0, 1, n) + ratio
            return np.column_stack([a, b, a + b + broken, rng.normal(size=(n, 2)) @ root * [1, flip]])
        for ratio in (1, 100, 3000, 10_000):
            for kind in (np.float32, np.float64):
                with self.subTest(mean_over_spread=ratio, stored=kind.__name__):
                    x = population(6000).astype(kind).astype(float)
                    fields, (model,) = domain_models(x)
                    entry = fields["domain_models"][0]
                    self.assertEqual((entry["dropped_directions"], entry["constant_features"], model.white.dropped), (1, 0, 1))
                    self.assertLess(entry["rounding_allowance"], 0.01)
                    changed, usual = population(2000, flip=-1.0).astype(kind), population(4000).astype(kind)
                    self.assertGreater(flags(model, changed).mean(), flags(DomainModel.fit(x), changed).mean() - 0.06)
                    self.assertGreater(flags(model, changed).mean(), 0.45)
                    self.assertLess(flags(model, usual).mean(), entry["flagged_fraction"]["limit_95"])
                    self.assertGreater(flags(model, population(500, broken=20 * 2.0 ** -24 * 2 * (ratio + 4))).mean(), 0.99)

    def test_a_feature_near_its_rounding_does_not_weaken_the_others(self):
        """A time in seconds within one minute, beside features that have nothing to do with it, two of them with an exact sum."""
        rng = np.random.default_rng(14)
        x = np.column_stack([rng.normal(1.7e9, 60, 5000), rng.normal(size=(5000, 3))])
        fields, (model,) = domain_models(np.column_stack([x, x[:, 1] + x[:, 2]]))
        self.assertEqual((model.white.dim, model.white.dropped), (3, 2))
        displaced = np.array([[1.7e9, 0, 0, 7, 0], [1.7e9 + 1200, 0, 0, 0, 0], [1.7e9, 0, 0, 0, 0]])
        self.assertEqual(flags(model, displaced).tolist(), [True, True, False])

    def test_no_model_when_rounding_decides(self):
        """Half of the events in one narrow peak around 1: the neighbours are closer than the rounding, though the spread is resolved."""
        rng = np.random.default_rng(15)
        x = 5000 + 1.5 * np.sign(rng.normal(size=(3000, 1))) * (1 + 1e-6 * rng.random((3000, 1)))
        fields, models = domain_models(x)
        self.assertEqual(models, [])
        self.assertIn("rounding to single precision", fields["domain_not_modelled"]["patterns"][0]["reason"])

    def test_bound_includes_constant_features(self):
        """Rare flags: many are constant in 400 rows and not in new events."""
        rng, seen, bounds = np.random.default_rng(16), [], []

        def population(n):
            return np.column_stack([rng.normal(size=(n, 2)), rng.random((n, 20)) < 0.0025]).astype(float)
        for _ in range(40):
            fields, (model,) = domain_models(population(400))
            entry = fields["domain_models"][0]
            self.assertEqual(entry["constant_features"], int(model.white.constant.sum()))
            statistics = 2 + (entry["dropped_directions"] > 0)
            self.assertAlmostEqual(entry["flagged_fraction"]["expected_at_most"], (statistics / 201) + 3 * entry["constant_features"] / 401)
            seen.append(flags(model, population(2000)).mean())
            bounds.append(entry["flagged_fraction"]["expected_at_most"])
        self.assertGreater(np.mean(seen), 0.015)  # more than the two statistics alone allow
        self.assertLess(np.mean(seen), np.mean(bounds))

    def test_values_of_the_training_are_never_a_mismatch(self):
        """A feature that is constant in the subsample, but not in all rows."""
        x = np.random.default_rng(8).normal(size=(50_000, 2))
        x[:, 1] = 3.0
        x[[10, 40_000], 1] = [2.0, 7.0]
        _, (model,) = domain_models(x, domain_events=400)
        self.assertTrue(model.white.constant[1])
        self.assertEqual(flags(model, np.array([[0, 3.0], [0, 2.0], [0, 7.0], [0, 7.1]])).tolist(), [False, False, False, True])

    def test_a_constant_with_rounding_noise_hides_nothing(self):
        """The trees see one number. Taken for a feature, the noise would make every threshold useless."""
        rng = np.random.default_rng(12)
        x = np.column_stack([rng.normal(size=1000), 0.1 + 1e-13 * rng.normal(size=1000)])
        _, (model,) = domain_models(x)
        self.assertEqual(flags(model, np.array([[0, 0.1], [0, float(np.float32(0.1))], [20, 0.1], [0, 0.2]])).tolist(), [False, False, True, True])

    def test_difficult_features(self):
        rng, n = np.random.default_rng(9), 3000
        heavy = rng.standard_cauchy((2 * n, 2)) ** 3
        discrete = rng.integers(0, 3, (2 * n, 3)).astype(float)
        tiny = rng.normal(size=(2 * n, 2)) * [1e-44, 1e-300]
        large = rng.normal(size=(2 * n, 2)) * 1e37
        for name, x in (("heavy", heavy), ("discrete", discrete), ("tiny", tiny), ("large", large), ("constant", np.ones((2 * n, 2)))):
            with self.subTest(name):
                fields, (model,) = domain_models(x[:n])
                for fresh in (x[n:], x[n:] * (1 + 5e-8)):  # as after rounding to single precision
                    self.assertLess(flags(model, fresh).mean(), 0.03)
                self.assertEqual(fields["domain_not_modelled"]["patterns"], [])

    def test_groups_stay_on_one_side(self):
        rng = np.random.default_rng(10)
        x = np.repeat(rng.normal(size=(300, 2)), 5, axis=0)
        fields, (model,) = domain_models(x, groups=[f"run {i // 5}" for i in range(len(x))])
        entry = fields["domain_models"][0]
        self.assertTrue(model.holdout.startswith("grouped"))
        self.assertEqual((entry["held_out_events"] % 5, len(np.unique(model.z_fit.round(9), axis=0)) * 5), (0, model.n_fit))
        self.assertEqual((entry["flagged_fraction"]["expected_at_most"], entry["flagged_fraction"]["limit_95"]), (None, None))
        self.assertIn("group", entry["flagged_fraction"]["reason"])
        fields, models = domain_models(np.repeat(x, 2, axis=0)[:2000], groups=["a"] * 1000 + ["b"] * 1000)
        self.assertIn("belong to one group", fields["domain_not_modelled"]["patterns"][0]["reason"])
        for groups in (["one"] * 1500, ["large"] * 1400 + ["small"] * 100):
            fields, models = domain_models(x, groups=groups)
            self.assertEqual((models, len(fields["domain_not_modelled"]["patterns"])), ([], 1))
            self.assertIn("could not be fitted", fields["domain_not_modelled"]["patterns"][0]["reason"])

    def test_large_groups_that_leave_few_rows(self):
        x, reasons = np.random.default_rng(11).normal(size=(1500, 2)), []
        for seed in range(6):
            fields, models = domain_models(x, groups=["a"] * 700 + ["b"] * 700 + ["c"] * 100, seed=seed)
            reasons += [e["reason"] for e in fields["domain_not_modelled"]["patterns"]]
            self.assertTrue(all(m.n_fit >= 200 for m in models))
        self.assertTrue(any("leave 100 rows for the fit" in r for r in reasons), reasons)

    def test_a_missing_package_is_no_failure(self):
        x = np.random.default_rng(0).normal(size=(500, 2))
        with unittest.mock.patch.dict(sys.modules, {"scipy.spatial": None}):
            fields, _ = domain_models(x)
        self.assertNotIn("domain_models", fields)
        self.assertIn("package is missing", fields["domain_not_modelled"]["reason"])

    def test_negative_seed(self):
        fields, _ = domain_models(np.random.default_rng(0).normal(size=(500, 2)), seed=-1)
        self.assertEqual(fields["domain_models"][0]["seed"], 2 ** 32 - 1)


class RunRecords:
    """Real runs of train_bdt.py; the subclasses name the backend."""

    def test_fields_of_a_run(self):
        table, gap_a, gap_b = training_table()
        with tempfile.TemporaryDirectory() as folder:
            done, out, summary = train(folder, table, backend=self.backend, id="row", training_sample_kind="simulation")
            self.assertEqual((done.returncode, done.stderr), (0, ""), done.stdout)
            self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, Path(folder, "run")), [])
            self.assertEqual(summary["missing_rates"], {"x0": 0.0, "gap_a": gap_a.sum() / 3000, "x1": 0.0, "gap_b": gap_b.sum() / 3000})
            counts = {(): ~gap_a & ~gap_b, ("gap_a",): gap_a & ~gap_b, ("gap_b",): ~gap_a & gap_b, ("gap_a", "gap_b"): gap_a & gap_b}
            written = summary["domain_models"] + summary["domain_not_modelled"]["patterns"]
            self.assertEqual({tuple(e["missing_features"]): e["rows"] for e in written}, {k: int(v.sum()) for k, v in counts.items()})
            self.assertEqual([e["missing_features"] for e in summary["domain_models"]], [[], ["gap_a"]])
            self.assertEqual(summary["id_column"], {"name": "row", "kind": "column"})
            self.assertEqual(summary["training_sample_kind"], "simulation")
            self.assertEqual(summary["rounds_per_fold"], out["rounds_per_fold"])
            self.assertEqual([m["rows"] for m in out["domain_check"]["models"]], [m["rows"] for m in summary["domain_models"]])
            self.assertNotIn("rounded_sentinels", summary)
            self.assertLessEqual({"domain_events", "domain_max_patterns"}, set(out["defaults_used"]))
            written = subprocess.run([sys.executable, "-B", str(checks.ML / "scripts/write_ml_artifact.py"), "--run-summary",
                                      str(Path(folder, "run/run_summary.json")), "--output-semantics", "score", "--status", "synthetic",
                                      "--out", str(Path(folder, "artifact.json"))], capture_output=True, text=True, timeout=300)
            self.assertEqual(written.returncode, 0, written.stdout)
            kinds = [o["kind"] for o in checks.strict_json(Path(folder, "artifact.json"))["outputs"]]
            self.assertLessEqual({"domain-model:0", "domain-model:1"}, set(kinds))

    def test_what_is_not_declared(self):
        table, _, _ = training_table(600)
        with tempfile.TemporaryDirectory() as folder:
            done, _, summary = train(folder, table, backend=self.backend, task="regression", objective="rmse", label="target",
                                     features=["x0", "x1"], missing_values={})
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertEqual(checks.applied_run_problems(summary, Path(folder, "run")), [])
            self.assertEqual((summary["id_column"], summary["training_sample_kind"]), ({"name": None, "kind": "row-number"}, None))

    def test_few_events_are_no_failure(self):
        table, _, _ = training_table(300)
        with tempfile.TemporaryDirectory() as folder:
            done, out, summary = train(folder, table, backend=self.backend)
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertEqual((summary["domain_models"], summary["domain_not_modelled"]["rows"]), ([], 300))
            self.assertEqual(out["domain_check"], {"models": [], "not_modelled": summary["domain_not_modelled"]})

    def test_sentinel_in_single_precision(self):
        """It is a missing value as the declared number is; it is counted and named. The scores are those of a table with the declared number."""
        table, _, _ = training_table(1000)
        table["gap_a"][:7] = float(np.float32(-999.9))
        table["gap_a"][7:10] = -999.9
        with tempfile.TemporaryDirectory() as folder:
            done, out, summary = train(folder, table, backend=self.backend, missing_values={"gap_a": -999.9})
            self.assertEqual(done.returncode, 0, done.stdout)
            self.assertEqual(summary["rounded_sentinels"], {"gap_a": {"declared": -999.9, "stored": float(np.float32(-999.9)), "rows": 7}})
            self.assertEqual(summary["missing_rates"]["gap_a"], 10 / 1000)
            self.assertEqual(summary["preprocessing"], [{"step": "missing-value sentinels to NaN", "features": {"gap_a": -999.9}, "single_precision": True}])
            table["gap_a"][:7] = -999.9
            _, exact, plain = train(folder, table, "exact", backend=self.backend, missing_values={"gap_a": -999.9})
            self.assertNotIn("rounded_sentinels", plain)
            self.assertEqual(Path(folder, "run/scores.csv").read_bytes(), Path(folder, "exact/scores.csv").read_bytes())
            self.assertEqual(out["model_hash"], exact["model_hash"])
            for text in (done.stderr, " ".join(out["warnings"])):
                for part in ("'gap_a'", "7 rows", "-999.9 in another precision", "missing values"):
                    self.assertIn(part, text)

    def test_failed_run_names_the_domain_models_of_an_earlier_one(self):
        table, _, _ = training_table(1000)
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(train(folder, table, backend=self.backend)[0].returncode, 0)
            done, out, summary = train(folder, {**table, "x0": np.ones(1000)}, backend=self.backend, features=["x0"], missing_values={})
            self.assertEqual((done.returncode, summary), (1, None))
            self.assertIn("domain_model_0.json", out["files_of_an_earlier_run"])

    def test_bad_configuration(self):
        table, _, _ = training_table(400)
        with tempfile.TemporaryDirectory() as folder:
            for name, value in (("training_sample_kind", "mc"), ("training_sample_kind", ["data"]), ("training_sample_kind", {}),
                                ("domain_events", 399), ("domain_events", -1), ("domain_events", True), ("domain_events", False), ("domain_events", 1e4),
                                ("units", {"x0": float("nan")}), ("missing_values", {"gap_a": float("nan")}),
                                ("hyperparameters", {"max_depth": [2], "learning_rate": [float("inf")]}), ("domain_events", None), ("domain_max_patterns", 0), ("domain_max_patterns", "20")):
                with self.subTest(name, value=value):
                    done, out, _ = train(folder, table, backend=self.backend, **{name: value})
                    self.assertEqual((done.returncode, out["status"], done.stderr), (2, "rejected", ""))
                    self.assertIn(name, out["error"])
                    self.assertFalse(Path(folder, "run").exists())


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class XgboostRecords(RunRecords, unittest.TestCase):
    backend = "xgboost"

    def test_rounds_give_the_scores_of_the_run(self):
        import xgboost
        table, _, _ = training_table(1200)
        with tempfile.TemporaryDirectory() as folder:
            done, _, summary = train(folder, table, early_stopping_rounds=3, hyperparameters={
                "max_depth": [4], "learning_rate": [0.5], "n_estimators": [60]})
            self.assertEqual(done.returncode, 0, done.stdout)
            x = np.column_stack([np.where(table[f] == summary["preprocessing"][0]["features"].get(f), np.nan, table[f])
                                 for f in summary["features"]])
            with open(Path(folder, "run/scores.csv"), encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            grown = []
            for k, path in enumerate(summary["models"]):
                booster = xgboost.Booster(model_file=path)
                grown.append(booster.num_boosted_rounds())
                mine = [i for i, r in enumerate(rows) if int(r["fold"]) == k]
                got = booster.predict(xgboost.DMatrix(x[mine], feature_names=summary["features"]),
                                      iteration_range=(0, summary["rounds_per_fold"][k]))
                self.assertEqual([float(v) for v in got], [float(rows[i]["score"]) for i in mine])
            self.assertTrue(all(r < g for r, g in zip(summary["rounds_per_fold"], grown)))


@unittest.skipUnless(HAS_SKLEARN, "sklearn (scikit-learn) not installed")
class SklearnRecords(RunRecords, unittest.TestCase):
    backend = "sklearn"


if __name__ == "__main__":
    unittest.main()
