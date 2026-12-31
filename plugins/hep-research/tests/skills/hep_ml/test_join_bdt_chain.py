"""Join JN-1: make_grouped_splits.py, train_bdt.py, apply_bdt.py and check_split_integrity.py, run one after the other as a user runs them.

Which event may be scored by which model is counted from the manifest of the split tool, with hashlib, and with xgboost alone, never from
the fields of the scoring tool. All data are SYNTHETIC."""
import hashlib
import importlib.util
import json
import shutil
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
from tests.skills.hep_ml.test_apply_bdt import Workspace, call, hashed, read_csv, write_csv  # noqa: E402

sys.path.insert(0, str(checks.ML / "scripts"))
import apply_bdt  # noqa: E402

HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
SALT = "study-a"
OF_DATA = ("--region", "control")


def group_fold(group: str, folds: int) -> int:
    """The rule of interface I9 for the fold of a group, written out again."""
    return hashed(json.dumps(["group", SALT, group]), folds)


def toy(rows, runs, seed, first=1000, label=None):
    """Columns as lists: two shifted classes, one feature with a sentinel, three luminosity blocks per run, signed weights."""
    import numpy as np
    rng = np.random.default_rng(seed)
    label = np.arange(rows) // 3 % 2 if label is None else np.full(rows, label)
    x0 = rng.normal(size=rows) + 0.8 * label
    x1 = np.where(rng.random(rows) < 0.1, -999.0, 0.5 * x0 + rng.normal(size=rows))
    return {"id": [f"E{first + i}" for i in range(rows)], "run": rng.choice(runs, rows).tolist(), "lumi": rng.integers(1, 4, rows).tolist(),
            "event": list(range(first, first + rows)), "label": label.tolist(), "weight": np.where(np.arange(rows) % 11, 1.0, -0.5).tolist(),
            "x0": x0.tolist(), "x1": x1.tolist()}


def part(table, rows):
    return {name: [values[i] for i in rows] for name, values in table.items()}


class Chain(Workspace):
    folds = 3

    def table(self, name, columns):
        """Writes the columns in the format of the suffix."""
        import numpy as np
        path = self.folder / name
        if path.suffix == ".csv":
            return write_csv(path, columns)
        np.savez(path, **columns)
        return path

    def split(self, table, *options, name="folds.json", id_column="id", groups=("run",), hashes=True):
        """The manifest of the split tool, which the check accepts."""
        rule = ("--mode", "hash", "--salt", SALT) if hashes else ("--seed", "4")
        res = call("make_grouped_splits.py", table, "--id-column", id_column, "--group-column", *groups, *rule, "--folds", self.folds,
                   "--out", self.folder / name, *options)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.accepted(self.folder / name)
        return self.folder / name, checks.strict_json(self.folder / name)

    def accepted(self, manifest):
        res = call("check_split_integrity.py", manifest, "--strict", "--json")
        self.assertEqual((res.returncode, json.loads(res.stdout)["status"]), (0, "passed"), res.stdout[-2000:])

    def train(self, table, manifest=None, name="run", code=0, **settings):
        config = {"features": ["x0", "x1"], "label": "label", "signal_label": 1, "weight": "weight", "id": "id", "event_number": "event",
                  "folds": self.folds, "seed": 1, "n_threads": 2, "backend": "xgboost", "objective": "auc", "early_stopping_rounds": 5,
                  "missing_values": {"x1": -999}, "training_sample_kind": "simulation",
                  "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [60]},
                  **({"fold_manifest": str(manifest)} if manifest else {}), **settings}
        (self.folder / f"{name}_config.json").write_text(json.dumps(config))
        res = call("train_bdt.py", "--data", table, "--config", self.folder / f"{name}_config.json", "--negative-weights",
                   "abs-train-signed-eval", "--out-dir", self.folder / name, "--status", "synthetic")
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        if code:
            return json.loads(res.stdout)["error"]
        self.accepted(self.folder / name / "fold_manifest.json")
        return self.folder / name / "run_summary.json"

    def model_scores(self, run, columns, folds):
        """The score of every row from the saved model of its fold, with xgboost alone."""
        import numpy as np
        import xgboost
        summary = checks.strict_json(run)
        x = np.column_stack([columns["x0"], columns["x1"]]).astype(float)
        x[x == -999] = np.nan
        out = np.empty(len(x))
        for k, path in enumerate(summary["models"]):
            booster = xgboost.Booster()
            booster.load_model(path)
            rows = np.array(folds) == k
            if rows.any():
                out[rows] = booster.predict(xgboost.DMatrix(x[rows], missing=np.nan, feature_names=summary["features"]),
                                            iteration_range=(0, summary["rounds_per_fold"][k]))
        return out.tolist()

    def out_of_fold(self, run):
        return [(r["id"], r["fold"], r["score"]) for r in read_csv(run.parent / "scores.csv")]

    def scored(self, name="scores.csv"):
        return [(r["id"], r["fold"], r["score"]) for r in read_csv(self.folder / name)]

    def assert_own_fold(self, run, columns, expected, name="scores.csv"):
        """Fold and score of every row, against folds computed by the test."""
        rows = read_csv(self.folder / name)
        self.assert_same([int(r["fold"]) for r in rows], expected)
        self.assert_same([float(r["score"]) for r in rows], self.model_scores(run, columns, expected))


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class HashManifestTests(Chain):
    def test_no_training_event_is_scored_by_a_model_that_saw_it(self):
        """The fold of every event is that of the split tool's manifest, and the model of a fold is the same file when all events of this
        fold have other values: it can not have seen them."""
        import numpy as np
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        for groups, id_column in ((("run",), "id"), (("run", "lumi"), "event")):
            name = "_".join(groups)
            path, manifest = self.split(table, name=f"{name}.json", id_column=id_column, groups=groups)
            fold_of = {i: k for k in range(self.folds) for i in manifest[f"fold{k}"]}
            expected = [fold_of[str(i).casefold()] for i in columns[id_column]]
            self.assertEqual(len(set(expected)), self.folds)
            run = self.train(table, path, name, id=id_column)
            self.assertNotEqual(checks.strict_json(run)["rounds_per_fold"], [60] * 3)  # early stopping is at work
            report = self.apply(run, table, f"{name}.csv", more=["--id-column", id_column])
            self.assert_same(self.scored(f"{name}.csv"), self.out_of_fold(run))
            self.assert_own_fold(run, columns, expected, f"{name}.csv")
            self.assertEqual((report["training_manifest_matches"], report["events_in_another_fold"], report["unknown_groups"]["events"]), (1500, 0, 0))
            own = np.array(expected) == 1
            rng = np.random.default_rng(9)
            other = {**columns, "x0": np.where(own, rng.normal(5, 3, 1500), columns["x0"]).tolist(),
                     "x1": np.where(own, rng.normal(-5, 3, 1500), columns["x1"]).tolist()}
            changed = self.train(self.table("other.csv", other), path, f"{name}_other", id=id_column)
            same = [(run.parent / f"model_fold{k}.json").read_bytes() == (changed.parent / f"model_fold{k}.json").read_bytes() for k in range(3)]
            self.assertEqual(same, [False, True, False])

    def test_new_runs_get_the_fold_of_their_hash(self):
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        fresh = toy(900, range(500, 540), 3, first=90000)
        for groups in (("run",), ("run", "lumi")):
            name = "_".join(groups)
            run = self.train(table, self.split(table, name=f"{name}.json", groups=groups)[0], name)
            texts = [str(r) if len(groups) == 1 else json.dumps([str(r), str(b)]) for r, b in zip(fresh["run"], fresh["lumi"])]
            expected = [group_fold(t, 3) for t in texts]
            for kind, more in (("data", OF_DATA), ("simulation", ())):
                report = self.apply(run, self.table("fresh.csv", fresh), f"{name}_{kind}.csv", kind=kind, more=more)
                self.assert_own_fold(run, fresh, expected, f"{name}_{kind}.csv")
                self.assertEqual((report["unknown_groups"]["events"], report["unknown_groups"]["groups"]), (900, len(set(texts))))
                self.assertEqual(report["training_manifest_matches"], 0)

    def test_a_changed_run_number_is_noticed_by_the_event(self):
        """The ids of the manifest are the event numbers, as with --id-column event."""
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        path, manifest = self.split(table, id_column="event")
        run = self.train(table, path, id="event")
        other = part(columns, range(200))
        del other["id"]
        other["run"] = [r + 7000 for r in other["run"]]
        trained = {i: k for k in range(3) for i in manifest[f"fold{k}"]}
        moved = sum(trained[str(e)] != group_fold(str(r), 3) for e, r in zip(other["event"], other["run"]))
        self.assertGreater(moved, 50)
        report = self.apply(run, self.table("other.csv", other), code=1)
        self.assertEqual((report["moved_events"], report["moved_by"]["event key"]), (moved, moved))
        self.assertIn("average", str(self.apply(run, table, code=1, more=["--fold-rule", "average", "--reason", "try"])))
        other["run"] = columns["run"][:200]
        self.apply(run, self.table("unchanged.csv", other), "same.csv")
        self.assert_same([row[1:] for row in self.scored("same.csv")], [row[1:] for row in self.out_of_fold(run)[:200]])

    def test_training_events_and_the_average(self):
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        run = self.train(table, self.split(table)[0])
        average = ["--fold-rule", "average", "--reason", "one score for all samples"]
        self.assertEqual(self.apply(run, table, code=1, more=average)["training_events"], 1500)
        self.apply(run, table, "as_data.csv", kind="data", more=[*average, *OF_DATA])  # the same numbers, but other events
        fresh = self.table("fresh.csv", toy(300, range(500, 540), 3, first=90000))
        self.apply(run, fresh, "fresh_scores.csv", more=average)

    def test_stored_types_of_the_run(self):
        """The training sample with float run numbers, as text and as arrays, gives the same folds and scores; mixed event keys are rejected."""
        import numpy as np
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        run = self.train(table, self.split(table)[0])
        for name, values in (("float.csv", [float(r) for r in columns["run"]]), ("float.npz", np.array(columns["run"], dtype=float)),
                             ("single.npz", np.array(columns["run"], dtype=np.float32)), ("text.npz", np.array(columns["run"]).astype(str)),
                             ("integer.npz", np.array(columns["run"]))):
            self.apply(run, self.table(name, {**columns, "run": values}), f"{name}.csv")
            self.assert_same(self.scored(f"{name}.csv"), self.out_of_fold(run))
        path = self.split(table, id_column="event", name="keys.json")[0]
        run = self.train(table, path, "keys", id="event")
        mixed = {**columns, "event": [f"x{e}" if i == 700 else e for i, e in enumerate(columns["event"])]}
        del mixed["id"]
        self.assertIn("integer key column", self.apply(run, self.table("mixed.csv", mixed), code=2)["error"])

    def test_changed_models_and_a_moved_folder(self):
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        run = self.train(table, self.split(table)[0])
        expected = self.out_of_fold(run)
        shutil.move(run.parent, self.folder / "elsewhere")
        run = self.folder / "elsewhere" / "run_summary.json"
        self.apply(run, table)
        self.assert_same(self.scored(), expected)
        model = run.with_name("model_fold2.json")
        content = bytearray(model.read_bytes())
        place = content.index(b"base_weights") + 20
        content[place] = ord("1") if content[place] != ord("1") else ord("2")
        model.write_bytes(content)
        self.assertIn("hash", self.apply(run, table, "x.csv", code=1)["reason"])

    def test_own_fold_keeps_the_efficiency_and_the_average_does_not(self):
        import numpy as np
        self.folds = 2
        columns = toy(8000, range(100, 140), 12)
        table = self.table("train.npz", columns)
        run = self.train(table, self.split(table)[0], early_stopping_rounds=0,
                         hyperparameters={"max_depth": [6], "learning_rate": [0.3], "n_estimators": [300]})
        fresh = self.table("fresh.npz", toy(200_000, range(1000, 1400), 13, first=10 ** 6, label=1))
        scores = {}
        for rule, more in (("own", ()), ("average", ("--fold-rule", "average", "--reason", "study"))):
            self.apply(run, fresh, f"{rule}.csv", more=more)
            scores[rule] = np.array([float(r["score"]) for r in read_csv(self.folder / f"{rule}.csv")])
        cut = np.quantile(scores["own"][:100_000], 0.9)
        sigma = (0.1 * 0.9 * 2 / 100_000) ** 0.5
        efficiency = {rule: float((s[100_000:] > cut).mean()) for rule, s in scores.items()}
        self.assertLess(abs(efficiency["own"] - 0.1), 3 * sigma, efficiency)
        self.assertLess(efficiency["average"], 0.1 - 10 * sigma, efficiency)


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class OtherManifestTests(Chain):
    def test_runs_that_the_manifest_does_not_know(self):
        """Balanced folds without a hash: known runs keep their fold, a new run gets the hash of the event key."""
        import numpy as np
        from scipy.stats import ks_2samp
        columns = toy(4000, range(100, 140), 5)
        table = self.table("train.csv", columns)
        path, manifest = self.split(table, hashes=False)
        self.assertEqual(manifest["assignment"]["mode"], "random-groups")
        run = self.train(table, path, fold_group_columns=["run"])
        self.apply(run, table)
        self.assert_same(self.scored(), self.out_of_fold(run))
        fresh = toy(4000, range(500, 540), 6, first=90000)
        fresh["run"][:500] = columns["run"][:500]  # data of known runs
        fold_of_run = {g: k for k in range(3) for i in manifest[f"fold{k}"] for g in [manifest["groups"][i]]}
        expected = [fold_of_run.get(str(r), hashed(str(e), 3)) for r, e in zip(fresh["run"], fresh["event"])]
        report = self.apply(run, self.table("fresh.csv", fresh), "fresh_scores.csv", kind="data", more=OF_DATA)
        self.assert_own_fold(run, fresh, expected, "fresh_scores.csv")
        self.assertEqual(report["fallback_rows"], 3500)
        fresh_scores, trained = ([float(r["score"]) for r in read_csv(p)] for p in (self.folder / "fresh_scores.csv", run.parent / "scores.csv"))
        self.assertGreater(ks_2samp(fresh_scores, trained).pvalue, 0.001)
        self.assertLess(ks_2samp(np.array(fresh_scores) + 0.1, trained).pvalue, 0.001)  # the test has the power to see a shift

    def test_group_names_alone(self):
        """Without an id or an event key that can be compared the output says what cannot be noticed; with one it does not."""
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        run = self.train(table, self.split(table)[0])
        without = {n: v for n, v in columns.items() if n != "id"}
        summary = checks.strict_json(run)
        self.assertEqual(summary.pop("training_sample_kind"), "simulation")
        undeclared = run.with_name("undeclared.json")
        undeclared.write_text(json.dumps(summary))
        for name, sample, used, kind, alone in (
                ("with.csv", columns, run, "simulation", False), ("without.csv", without, run, "simulation", True),
                ("undeclared.csv", without, undeclared, "data", True), ("data.csv", without, run, "data", False)):  # data cannot be simulation
            res = call("apply_bdt.py", "--run-summary", used, "--events", self.table(name, sample), "--sample-kind", kind,
                       "--out", self.folder / f"out_{name}", *(OF_DATA if kind == "data" else ()))
            self.assertEqual(res.returncode, 0, res.stdout)
            report = json.loads(res.stdout)
            self.assertEqual(report["compared_by"] == ["group"], sample is without)
            for text in (res.stderr, " ".join(report["not_checked"])):
                self.assertEqual("its events may be training events scored by a model that saw them" in text, alone)

    def test_time_stamps_as_names_of_events(self):
        """New events in the period of the training are new, although all stamps agree within 1e-6; copies in single precision are not."""
        import numpy as np
        rng = np.random.default_rng(8)
        columns = toy(1000, range(100, 130), 2)
        stamps = np.round(1.7e9 + rng.uniform(0, 1e6, 1000), 6)
        columns["event"] = stamps
        table = self.table("train.npz", columns)
        runs = {"key": self.train(table, name="key"), "id": self.train(table, self.split(table, id_column="event")[0], "id", id="event")}
        fresh = {**toy(100_000, range(100, 130), 3, first=90000), "event": np.round(1.7e9 + rng.uniform(0, 1e6, 100_000), 6)}
        self.assertFalse(set(fresh["event"]) & set(stamps))
        fresh = self.table("fresh.npz", fresh)
        copies = self.table("copies.npz", {**part(columns, range(5)), "event": stamps[:5].astype(np.float32).astype(float)})
        for name, run in runs.items():
            more = ["--id-column", "event"] if name == "id" else []
            self.assertEqual(self.apply(run, fresh, f"{name}.csv", more=more)["events_in_another_fold"], 0)
            self.apply(run, table, f"{name}_same.csv", more=more)
            self.assert_same([r[1:] for r in self.scored(f"{name}_same.csv")], [r[1:] for r in self.out_of_fold(run)])
            self.assertIn("rounded to float32", self.apply(run, copies, "x.csv", code=2, more=more)["error"])

    def near_misses(self, training, sample):
        known = apply_bdt.KnownTexts([repr(v) for v in training.tolist()], events=True)
        for first in range(0, len(sample), 100_000):
            known.add_unknown((repr(v), 1) for v in sample[first:first + 100_000].tolist())
        return known.near_misses() or {"names": 0, "clear": False}

    def test_chance_does_not_make_new_time_stamps_training_events(self):
        """Many seeds and up to 1,000 new events for each training event; the same stamps with noise are refused."""
        import numpy as np

        def uniform(rng, count):
            return rng.uniform(0, 1e6, count)

        def spills(rng, count):
            return np.floor(uniform(rng, count) / 100) * 100 + rng.uniform(0, 5, count)

        def bursts(rng, count):  # three events within 0.3 ms on average
            size = rng.geometric(1 / 3, count)
            return rng.permutation(np.repeat(uniform(rng, count), size) + rng.exponential(1e-4, size.sum()) * (rng.random(size.sum()) > 0.3))[:count]
        found, whole = {}, 0
        for draw, count, size, seeds in ((uniform, 1000, 100_000, 12), (uniform, 1000, 400_000, 8), (spills, 1000, 100_000, 8), (bursts, 100, 100_000, 8)):
            for seed in range(seeds):
                rng = np.random.default_rng([count, size, seed])
                stamps = rng.permutation(np.unique(np.round(1.7e9 + draw(rng, count + size), 6)))
                training, fresh = stamps[:count], stamps[count:]
                near = self.near_misses(training, fresh)
                self.assertFalse(near["clear"], (draw.__name__, count, size, seed, near))
                seconds = self.near_misses(training, np.floor(fresh))  # another clock: 128 s are a step of single precision
                self.assertFalse(seconds["clear"], (draw.__name__, count, size, seed, seconds))
                whole += seconds["names"]
                if draw is not bursts:
                    self.assertLess(near["names"], 15)
                found.setdefault((draw.__name__, size), []).append(near["names"])
                step = np.diff(np.sort(training)).min()
                noisy = training + 0.0008 * step
                if draw is not bursts and (noisy != training).all():
                    self.assertTrue(self.near_misses(training, noisy)["clear"])
                    self.assertTrue(self.near_misses(training, np.repeat(noisy, 2))["clear"])  # two candidates in every event
                    self.assertTrue(self.near_misses(training, np.concatenate([noisy, fresh]))["clear"])
        self.assertGreater(sum(map(bool, found["uniform", 400_000])), 1)
        self.assertGreater(whole, 5)
        self.assertGreater(sorted(found["bursts", 100_000])[4], 20)  # far more than an even density gives

    def test_bursts_in_milliseconds(self):
        """New stamps coarser than the training's but finer than the tolerance: some names of one burst are near each other and others are one."""
        import numpy as np
        for count, size, digits, seeds in ((100, 100_000, 3, 6), (100, 100_000, 1, 6), (300, 1_000_000, 3, 1)):
            near = []
            for seed in range(seeds):
                rng = np.random.default_rng([count, digits, seed])
                sizes = rng.geometric(1 / 3, count + size)
                times = np.repeat(rng.uniform(0, 1e6, count + size), sizes) + rng.exponential(1e-4, sizes.sum()) * (rng.random(sizes.sum()) > 0.3)
                stamps = np.unique(np.round(1.7e9 + rng.permutation(times)[:count + size], 6))
                chosen = rng.permutation(len(stamps)) < count
                near.append(self.near_misses(stamps[chosen], np.round(stamps[~chosen], digits)))
            with self.subTest(count=count, size=size, digits=digits):
                self.assertEqual([n["clear"] for n in near], [False] * seeds, near)
                self.assertGreater(sum(n["names"] for n in near), 5)
        noisy = stamps[chosen] + 0.0008 * np.diff(stamps[chosen]).min()
        if (noisy != stamps[chosen]).all():
            self.assertTrue(self.near_misses(stamps[chosen], noisy)["clear"])

    def test_a_dense_run_in_a_long_sample_is_no_noise(self):
        """The training is one run of 100 s; the sample holds this run and a long period. New names are then nearer to the training
        than to each other on average, and only the numbers beside the training names tell what chance gives."""
        import numpy as np
        rng = np.random.default_rng(1)
        training = np.unique(np.round(1.7e9 + rng.uniform(0, 100, 30), 6))
        sample = np.setdiff1d(np.round(1.7e9 + np.concatenate([rng.uniform(0, 100, 200_000), rng.uniform(100, 1e6, 500_000)]), 6), training)
        near = self.near_misses(training, sample)
        self.assertGreater(near["names"], 5)
        self.assertFalse(near["clear"], near)

    def test_a_large_sample_of_time_stamps(self):
        """The whole tool with 400,000 new events, one of them beside a training stamp by chance."""
        import numpy as np
        columns = toy(1000, range(100, 130), 2)
        rng = np.random.default_rng(8)
        columns["event"] = np.round(1.7e9 + rng.uniform(0, 1e6, 1000), 6)
        stamps = np.round(1.7e9 + rng.uniform(0, 1e6, 400_000), 6)
        near, seed = self.near_misses(columns["event"], stamps), 0
        while not near["names"]:
            seed += 1
            stamps = np.round(1.7e9 + np.random.default_rng(seed).uniform(0, 1e6, 400_000), 6)
            near = self.near_misses(columns["event"], stamps)
        run = self.train(self.table("train.npz", columns))
        report = self.apply(run, self.table("fresh.npz", {**toy(400_000, range(100, 130), 3, first=90000), "event": stamps}))
        self.assertTrue(any(f"{near['names']} training value(s) have a number" in t for t in report["warnings"]), report["warnings"])

    def test_names_of_events_with_rounding_noise_are_still_refused(self):
        """Names on a grid: the limits for time stamps must not let through what is a training name in another spelling."""
        import numpy as np
        columns = toy(600, range(100, 130), 2)
        grid = np.round(1000 + 0.01 * np.arange(600), 2)
        columns["event"] = grid
        run = self.train(self.table("train.npz", columns))
        noisy = {"one bit up": np.nextafter(grid, np.inf), "7 digits": np.array([f"{v * 1.00000004:.7g}0" for v in grid]),
                 "single in 60 of 600 rows": np.where(np.arange(600) % 10 == 7, grid.astype(np.float32), np.round(grid + 6, 2)),
                 "single": grid.astype(np.float32).astype(float), "single as text": np.array([f"{v:.9g}" for v in grid.astype(np.float32)])}
        rounded = grid[7::10].astype(np.float32).astype(float)  # up to 3e-5 from the training value, more than the tolerance
        self.assertEqual(self.near_misses(grid, rounded)["names"], 60)
        for name, values in noisy.items():
            with self.subTest(name):
                error = self.apply(run, self.table("noisy.npz", {**columns, "event": values}), code=2)["error"]
                self.assertIn({"7 digits": "same number", "single": "rounded to float32"}.get(name, "by chance"), error)
        one = {**columns, "id": [f"n{i}" for i in range(600)], "event": np.where(np.arange(600) == 77, np.nextafter(grid, 2000), np.round(grid + 6, 2))}
        report = self.apply(run, self.table("one.npz", one), "one.csv")  # one near miss proves nothing: stated
        for place in ("warnings", "not_checked"):
            self.assertTrue(any("1 training value(s) have a number of the sample beside them" in t for t in report[place]), report[place])
        report = self.apply(run, self.table("data.npz", {**one, "event": np.nextafter(grid, 2000)}), "data.csv", kind="data", more=OF_DATA)
        self.assertTrue(any("600 training value(s)" in t and "not refused" in t for t in report["not_checked"]))
        self.assertFalse(any("training value(s)" in t for t in report["warnings"]))
        self.apply(run, self.table("next.npz", {**columns, "id": [f"n{i}" for i in range(600)], "event": np.round(grid + 6, 2)}))

    def test_expected_fraction_of_flags(self):
        columns = toy(9000, range(1000, 1600), 2)
        run = self.train(self.table("train.csv", columns))
        report = self.apply(run, self.table("fresh.csv", toy(4000, range(3000, 3800), 4, first=90000)), kind="data",
                            more=[*OF_DATA, "--domain-events", "all"])
        models = {tuple(m["missing_features"]): m for m in report["domain_check"]["models"]}
        self.assertEqual(set(models), {(), ("x1",)})
        self.assertEqual([sum(m[n] for m in models.values()) for n in ("checked", "flagged")],
                         [report["domain"]["full_model"][n] for n in ("checked", "flagged")])
        for record in checks.strict_json(run)["domain_models"]:
            found = models[tuple(record["missing_features"])]
            self.assertEqual([found[n] for n in ("expected_at_most", "limit_95")],
                             [record["flagged_fraction"][n] for n in ("expected_at_most", "limit_95")])
            self.assertLess(found["flagged"] / found["checked"], 3 * found["limit_95"])


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class FoldTests(Chain):
    """The row "Folds" of WP-B with manifests of the split tool."""

    def assert_validation_by_the_written_rule(self, columns, group_column, path, manifest, within):
        """For test fold k the other groups in the order of the salted hash; the first ones are the validation part (interface I2)."""
        import numpy as np
        import bdt_folds
        import bdt_inputs
        import train_bdt
        cfg = {**bdt_inputs.collect_defaults(train_bdt.MODULES), "folds": self.folds, "fold_manifest": str(path), "id": "id", "event_number": "event",
               "fold_group_columns": [group_column]}
        bdt_folds.check_config(cfg)
        y = np.array(columns["label"], dtype=float)
        state = {"np": np, "cfg": cfg, "n": len(y), "regression": False, "columns": columns, "y": y, "warnings": [], "summary_additions": {},
                 "used_in_training": np.ones(len(y), dtype=bool)}
        bdt_folds.assign_folds(types.SimpleNamespace(data="none.csv"), state)
        salt = (manifest.get("assignment") or {}).get("salt") or "validation"
        group_of_row = np.array([str(g) for g in columns[group_column]])
        fold_of = {manifest["groups"][i]: k for k in range(self.folds) for i in manifest[f"fold{k}"]}
        self.assertEqual(sum(len({manifest["groups"][i] for i in manifest[f"fold{k}"]}) for k in range(self.folds)), len(fold_of))
        for k in range(self.folds):
            rest = sorted((g for g in fold_of if fold_of[g] != k), key=lambda g: (
                int(hashlib.sha256(json.dumps(["group", salt, g]).encode()).hexdigest()[:16], 16), g))
            members = [[g for g in rest if y[group_of_row == g][0] == c] for c in (0, 1)] if within else [rest]
            validation = {g for m in members for g in m[:max(1 if within else 2, round(0.2 * len(m)))]}
            parts = {name: set(group_of_row[mask]) for name, mask in bdt_folds.fold_parts(state, k).items()}
            self.assertEqual(parts["validation"], validation)
            self.assertEqual(parts["test"], {g for g in fold_of if fold_of[g] == k})
            self.assertEqual(parts["train"], set(rest) - validation)

    def test_forty_runs_by_hash(self):
        self.folds = 5
        columns = toy(2000, range(100, 140), 2)
        table = self.table("train.csv", columns)
        path, manifest = self.split(table)
        self.assert_validation_by_the_written_rule(columns, "run", path, manifest, within=False)
        self.train(table, path)

    def test_ten_signal_and_ten_background_groups_in_five_stratified_folds(self):
        self.folds = 5
        columns = toy(2000, range(10), 2)
        columns["seed"] = [2 * r + c for r, c in zip(columns["run"], columns["label"])]
        table = self.table("train.csv", columns)
        path, manifest = self.split(table, "--stratify-column", "label", groups=("seed",), hashes=False)
        self.assert_validation_by_the_written_rule(columns, "seed", path, manifest, within=True)
        run = self.train(table, path, fold_group_columns=["seed"])
        self.apply(run, table)
        self.assert_same(self.scored(), self.out_of_fold(run))

    def test_leaky_and_altered_manifests_are_refused(self):
        columns = toy(1500, range(100, 130), 2)
        table = self.table("train.csv", columns)
        path, manifest = self.split(table)
        group = manifest["groups"][manifest["fold0"][0]]
        members = [i for i in manifest["fold0"] if manifest["groups"][i] == group]
        altered = {"leak": {**manifest, "fold0": manifest["fold0"][1:], "fold1": [*manifest["fold1"], manifest["fold0"][0]]},
                   "moved group": {**manifest, "fold0": [i for i in manifest["fold0"] if i not in members], "fold1": manifest["fold1"] + members},
                   "other salt": {**manifest, "assignment": {**manifest["assignment"], "salt": "other"}},
                   "two folds": {**manifest, "fold1": [*manifest["fold1"], manifest["fold0"][0]]}}
        for name, content in altered.items():
            with self.subTest(name):
                (self.folder / "altered.json").write_text(json.dumps(content))
                self.assertIn("check_split_integrity", self.train(table, self.folder / "altered.json", "refused", code=2))
                self.assertFalse((self.folder / "refused").exists())


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class NullGroupTests(Chain):
    """Events without a group under --null-group-policy own-group and drop."""

    def with_nulls(self, columns, marker, column="run", every=7):
        values = [marker if i % every == 0 else v for i, v in enumerate(columns[column])]
        return {**columns, column: values}, [i % every == 0 for i in range(len(values))]

    def expected(self, columns, empty, groups, id_column="id"):
        names = [f"<null>:{str(i).casefold()}" if gone else str(p[0]) if len(p) == 1 else json.dumps([str(v) for v in p])
                 for i, gone, p in zip(columns[id_column], empty, zip(*(columns[g] for g in groups)))]
        return [group_fold(name, self.folds) for name in names]

    def test_own_group_with_a_hash_manifest(self):
        import numpy as np
        plain, more_events = toy(1500, range(100, 130), 2), toy(700, range(110, 150), 3, first=90000)
        for groups, suffix, marker in ((("run",), ".csv", ""), (("run", "lumi"), ".csv", "NA"), (("run",), ".npz", np.nan)):
            with self.subTest(groups=groups, suffix=suffix):
                columns, empty = self.with_nulls(plain, marker, groups[-1])
                name = f"{len(groups)}{suffix[1:]}"
                table = self.table(f"train_{name}{suffix}", columns)
                path, manifest = self.split(table, "--null-group-policy", "own-group", name=f"{name}.json", groups=groups)
                run = self.train(table, path, name)
                expected = self.expected(plain, empty, groups)
                self.assertEqual(expected, [next(k for k in range(3) if i.casefold() in manifest[f"fold{k}"]) for i in plain["id"]])
                report = self.apply(run, table, f"same_{name}.csv")
                self.assert_same(self.scored(f"same_{name}.csv"), self.out_of_fold(run))
                self.assert_own_fold(run, columns, expected, f"same_{name}.csv")
                self.assertEqual(report["events_without_group"], {"events": sum(empty), "in_training": sum(empty), "named_by": "id"})
                known = {manifest["groups"][i.casefold()] for i, gone in zip(plain["id"], empty) if not gone}
                self.assertEqual([report["unknown_groups"][n] for n in ("events", "training_groups_found", "training_groups")], [0, len(known), len(known)])
                fresh, gone = self.with_nulls(more_events, marker, groups[-1], every=3)
                fresh_table = self.table(f"fresh_{name}{suffix}", fresh)
                for kind, more in (("data", OF_DATA), ("simulation", ())):
                    report = self.apply(run, fresh_table, f"{kind}_{name}.csv", kind=kind, more=more)
                    self.assert_own_fold(run, fresh, self.expected(more_events, gone, groups), f"{kind}_{name}.csv")
                    self.assertEqual(report["events_without_group"], {"events": sum(gone), "in_training": 0, "named_by": "id"})
                    names = [str(p[0]) if len(p) == 1 else json.dumps([str(v) for v in p]) for p in zip(*(more_events[g] for g in groups))]
                    self.assertEqual(report["unknown_groups"]["events"], sum(n not in known and not g for n, g in zip(names, gone)))

    def test_own_group_with_balanced_folds(self):
        """The manifest knows the training events; a new event without a group gets the hash of its event key, whatever the file writes."""
        import numpy as np
        plain, more_events = toy(1500, range(100, 130), 2), toy(700, range(110, 150), 3, first=90000)
        columns, _ = self.with_nulls(plain, "")
        table = self.table("train.csv", columns)
        path, manifest = self.split(table, "--null-group-policy", "own-group", hashes=False)
        run = self.train(table, path, fold_group_columns=["run"], event_number=["run", "event"])
        self.apply(run, table)
        self.assert_same(self.scored(), self.out_of_fold(run))
        fold_of = {i: k for k in range(3) for i in manifest[f"fold{k}"]}
        self.assert_own_fold(run, columns, [fold_of[i.casefold()] for i in plain["id"]])
        fold_of_run = {manifest["groups"][i]: k for i, k in fold_of.items()}
        fresh, gone = self.with_nulls(more_events, "", every=3)
        expected = [hashed(json.dumps(["", str(e)]), 3) if g else fold_of_run.get(str(r), hashed(json.dumps([str(r), str(e)]), 3))
                    for r, e, g in zip(fresh["run"], fresh["event"], gone)]
        for name, values in (("text.csv", fresh["run"]), ("float.npz", np.array([np.nan if g else r for r, g in zip(more_events["run"], gone)]))):
            self.apply(run, self.table(name, {**fresh, "run": values}), f"{name}.csv", kind="data", more=OF_DATA)
            self.assert_own_fold(run, fresh, expected, f"{name}.csv")

    def test_events_without_a_group_that_cannot_be_placed(self):
        plain = toy(1500, range(100, 130), 2)
        columns, empty = self.with_nulls(plain, "")
        table = self.table("train.csv", columns)
        run = self.train(table, self.split(table, "--null-group-policy", "own-group")[0])
        renamed = {("name" if n == "id" else n): v for n, v in columns.items()}
        error = self.apply(run, self.table("renamed.csv", renamed), code=2, more=["--id-column", "name"])["error"]
        self.assertIn("'id', which this table lacks", error)
        # training events that lost their group: found by their id
        more_lost, lost = self.with_nulls(plain, "", every=2)
        trained, now = self.expected(plain, empty, ["run"]), self.expected(plain, lost, ["run"])
        report = self.apply(run, self.table("lost.csv", more_lost), code=1)
        self.assertEqual(report["moved_events"], sum(a != b for a, b in zip(trained, now)))
        # the average is refused for the events without a group too
        average = ["--fold-rule", "average", "--reason", "try"]
        only = self.table("only.csv", part(columns, [i for i, gone in enumerate(empty) if gone]))
        self.assertEqual(self.apply(run, only, code=1, more=average)["training_events"], sum(empty))
        # a training that left these events out
        kept = self.table("kept.csv", part(columns, [i for i, gone in enumerate(empty) if not gone]))
        run = self.train(kept, self.split(table, "--null-group-policy", "drop", name="drop.json")[0], "drop")
        self.assertIn("--null-group-policy own-group", self.apply(run, table, code=2)["error"])
        pairs = self.split(kept, name="pairs.json", groups=("run", "lumi"))[0]
        two = self.train(kept, pairs, "two")
        self.assertIn("--null-group-policy own-group", self.apply(two, table, code=2)["error"])  # was: Expecting value: line 1 column 1
        self.apply(run, kept, "kept_scores.csv")
        self.assert_same(self.scored("kept_scores.csv"), self.out_of_fold(run))


if __name__ == "__main__":
    unittest.main()
