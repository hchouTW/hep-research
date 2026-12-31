"""Lane B2: resampled training weights and user-supplied folds of train_bdt.py (assets bdt_weights.py and bdt_folds.py).

Oracles: the rule of interface I2 for the validation groups, computed here with hashlib only; fold_rules.py for the
faster keys; a direct call of cell_resample on the rows of one part; the known signed densities of a toy; the output of the
program check_split_integrity.py. All data are SYNTHETIC."""
import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
ML = PLUGIN / "skills" / "hep-ml"
sys.path[:0] = [str(PLUGIN), str(ML / "assets"), str(ML / "scripts")]
import bdt_folds  # noqa: E402
import bdt_inputs  # noqa: E402
import bdt_weights  # noqa: E402
import fold_rules  # noqa: E402
import train_bdt  # noqa: E402
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_SCIPY = HAS_NUMPY and importlib.util.find_spec("scipy") is not None
HAS_XGB = HAS_SCIPY and importlib.util.find_spec("xgboost") is not None
HAS_SKLEARN = HAS_SCIPY and importlib.util.find_spec("sklearn") is not None
HAS_PARQUET = HAS_NUMPY and importlib.util.find_spec("pyarrow") is not None
if HAS_NUMPY:
    import numpy as np

SPLITTER, CHECKER = ML / "scripts" / "make_grouped_splits.py", ML / "scripts" / "check_split_integrity.py"
WRITER, VALIDATOR = ML / "scripts" / "write_ml_artifact.py", PLUGIN / "contracts" / "validate.py"
CONFIG = {"features": ["f0", "f1"], "label": "label", "weight": "w", "id": "id", "event_number": "event", "folds": 3,
          "backend": "xgboost", "objective": "auc",
          "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [10]}}
SCALE = {"f0": 1.0, "f1": 1.0}


def sample(rows=900, groups=30, seed=3, negative=0.12):
    """Two shifted classes; every period holds both classes; about 12% negative weights."""
    rng = np.random.default_rng(seed)
    label = np.arange(rows) % 2
    number = rng.integers(0, groups, rows)
    return {"id": np.arange(rows) + 7000, "event": np.arange(rows) + 100, "run": number + 5,
            "period": np.array([f"P{i:02d}" for i in number]), "label": label, "f0": rng.normal(label, 1.0),
            "f1": rng.normal(0.5 * label, 1.0), "w": rng.uniform(0.5, 1.5, rows) * np.where(rng.random(rows) < negative, -0.3, 1.0)}


def manifest_of(table, columns=("period",), folds=3, salt="study", case_sensitive=False, record=True, names=None):
    """A hash manifest built with fold_rules.py; names: the group of every row, instead of the columns."""
    from check_split_integrity import canonical_key
    parts = [[canonical_key(v, case_sensitive) for v in np.asarray(table[c]).tolist()] for c in columns]
    names = names or (parts[0] if len(columns) == 1 else [json.dumps(list(p)) for p in zip(*parts)])
    ids = [canonical_key(v, case_sensitive) for v in np.asarray(table["id"]).tolist()]
    fold = [fold_rules.group_fold(g, salt, folds) for g in names]
    manifest = {f"fold{k}": [i for i, f in zip(ids, fold) if f == k] for k in range(folds)}
    manifest["groups"] = dict(zip(ids, names))
    if record:
        manifest["assignment"] = {"mode": "hash", "salt": salt, "seed": None, "folds": folds, "fractions": None,
                                  "group_columns": list(columns), "case_sensitive": case_sensitive, "tool_version": "0.0.0"}
    return manifest


def train(folder, table, name="run", policy="abs-train-signed-eval", manifest=None, fmt="npz", **config):
    """One run of the program in this process: exit code, output, output folder."""
    folder = Path(folder)
    table_path = folder / f"{name}.{fmt}"
    if fmt == "npz":
        np.savez(table_path, **table)
    elif fmt == "parquet":
        import pyarrow as pa
        import pyarrow.parquet as pq
        pq.write_table(pa.table(dict(table)), table_path)
    else:
        with open(table_path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(table)
            writer.writerows(zip(*(np.asarray(v).tolist() for v in table.values())))
    if manifest is not None:
        text = manifest if isinstance(manifest, str) else json.dumps(manifest)
        (folder / f"{name}_manifest.json").write_text(text, encoding="utf-8")
        config = {"fold_manifest": str(folder / f"{name}_manifest.json"), **config}
    (folder / f"{name}.json").write_text(json.dumps({**CONFIG, **config}), encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = train_bdt.main(["--data", str(table_path), "--config", str(folder / f"{name}.json"), "--negative-weights", policy,
                               "--status", "synthetic", "--out-dir", str(folder / name)])
    return code, json.loads(out.getvalue()), folder / name


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def direct_hash(group, salt):
    """H of the written rule, without fold_rules.py. Only for ASCII groups without quotes."""
    return int(hashlib.sha256(f'["group", "{salt}", "{group}"]'.encode()).hexdigest()[:16], 16)


class InFolder(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.folder = Path(top.name)

    def refused(self, *words, code=2, **call):
        found, out, _ = train(self.folder, call.pop("table"), **call)
        self.assertEqual(found, code, out)
        text = out.get("error") or out["reason"]
        for word in words:
            self.assertIn(word, text)
        return out


# ---------------------------------------------------------------- resampling

def weights_state(table, folds=3, policy="resample", **config):
    """The state of a run after the stage weigh_folds, without a backend."""
    args = types.SimpleNamespace(negative_weights=policy, data="none.csv")
    cfg = {**bdt_inputs.collect_defaults(train_bdt.MODULES), **CONFIG, "folds": folds, "resample_scale": SCALE, **config}
    bdt_weights.check_config(cfg)
    y, w = table["label"].astype(float), table["w"].astype(float)
    state = {"np": np, "cfg": cfg, "n": len(y), "regression": False, "columns": {c: v.tolist() for c, v in table.items()},
             "x": np.column_stack([table[f] for f in cfg["features"]]), "y": y, "w": w, "warnings": [], "summary_additions": {}}
    bdt_weights.apply_policy(args, state)
    bdt_folds.assign_folds(args, state)
    bdt_weights.weigh_folds(args, state)
    return state


@unittest.skipUnless(HAS_SCIPY, "scipy is not installed")
class Resampling(InFolder):
    def test_other_parts_never_change_the_training_weights(self):
        table = sample()
        state = weights_state(table)
        for k in range(3):
            parts = bdt_folds.fold_parts(state, k)
            for used, others in (("train", ("test", "early_stopping")), ("early_stopping", ("test",))):
                moved = {c: v.copy() for c, v in table.items()}
                for other in others:
                    rows = parts[other]
                    moved["w"][rows] = np.where(np.arange(rows.sum()) % 5 == 0, -0.4, 3.0)
                    moved["f0"][rows] = table["f0"][parts["train"]][0]  # right in the cells of the training part
                again = weights_state(moved)
                with self.subTest(fold=k, part=used):
                    self.assertEqual(state["fold_weights"][k][parts[used]].tolist(), again["fold_weights"][k][parts[used]].tolist())

    def test_training_and_validation_part_are_resampled_apart(self):
        table = sample()
        state = weights_state(table, training_weight_scale="none")
        for k in range(3):
            parts = bdt_folds.fold_parts(state, k)
            moved = {c: v.copy() for c, v in table.items()}
            moved["w"][parts["train"]] = 2.0
            again = weights_state(moved, training_weight_scale="none")
            self.assertEqual(state["fold_weights"][k][parts["early_stopping"]].tolist(),
                             again["fold_weights"][k][parts["early_stopping"]].tolist())

    def test_weights_equal_a_direct_call_and_keep_the_sum_of_each_class(self):
        from hep_metrics import cell_resample
        table = sample()
        scale = {"f0": 1.0, "f1": 3.0}
        state = weights_state(table, resample_scale=scale, training_weight_scale="none")
        points = np.column_stack([table["f0"], table["f1"] / 3.0])
        for k in range(3):
            parts = bdt_folds.fold_parts(state, k)
            for part in ("train", "early_stopping"):
                for label in (0, 1):
                    rows = parts[part] & (table["label"] == label)
                    expected, _ = cell_resample(points[rows], table["w"][rows])
                    found = state["fold_weights"][k][rows]
                    self.assertEqual(found.tolist(), expected.tolist())
                    self.assertGreaterEqual(found.min(), 0)
                    self.assertAlmostEqual(found.sum() / table["w"][rows].sum(), 1, delta=1e-9)

    def test_std_is_that_of_the_training_rows(self):
        table = sample()
        state = weights_state(table, resample_scale="std")
        train_rows = bdt_folds.fold_parts(state, 1)["train"]
        self.assertEqual(state["resampling"]["folds"][1]["scale"], {f: float(np.std(table[f][train_rows])) for f in ("f0", "f1")})

    def test_the_declared_distance_of_missing_values(self):
        table = sample()
        lacking = np.arange(900) % 4 == 0
        table["f1"][lacking] = np.nan
        declared = {"f1": {"fill": 0.25, "indicator_distance": 7.0}}
        with self.assertRaisesRegex(bdt_inputs.InputError, "resample_missing"):
            weights_state(table)
        state = weights_state(table, resample_missing=declared, resample_scale={"f0": 1.0, "f1": 2.0}, training_weight_scale="none")
        from hep_metrics import cell_resample
        points = np.column_stack([table["f0"], np.where(lacking, 0.25, table["f1"]) / 2, 7.0 * lacking])
        rows = bdt_folds.fold_parts(state, 0)["train"] & (table["label"] == 0)
        self.assertEqual(state["fold_weights"][0][rows].tolist(), cell_resample(points[rows], table["w"][rows])[0].tolist())

    def test_bad_options_and_features(self):
        table = sample()
        for bad in ({"resample_scale": None}, {"resample_scale": "mad"}, {"resample_scale": {"f0": 1.0}}, {"resample_scale": [1, 1]},
                    {"resample_scale": {"f0": 1, "f1": 0}}, {"resample_scale": {"f0": 1, "f1": True}}, {"resample_scale": {"f0": 1, "f1": math.nan}},
                    {"resample_scale": {**SCALE, "f2": 1}}, {"resample_missing": {"f1": 0}}, {"resample_missing": {"f2": {"fill": 0, "indicator_distance": 1}}},
                    {"resample_missing": {"f1": {"fill": 0, "indicator_distance": 0}}}, {"resample_scale": {"f0": 1e-300, "f1": 1}}):
            with self.subTest(bad), self.assertRaisesRegex(bdt_inputs.InputError, "resample"):
                weights_state(table, **bad)
        flat = {**table, "f1": np.full(900, 0.1)}
        with self.assertRaisesRegex(bdt_inputs.InputError, "f1.*standard deviation"):
            weights_state(flat, resample_scale="std")
        table["f1"][5] = np.inf
        with self.assertRaisesRegex(bdt_inputs.InputError, "infinity"):
            weights_state(table, resample_missing={"f1": {"fill": 0, "indicator_distance": 1}})

    def test_negative_weights_that_are_left_end_the_run(self):
        table = sample()
        table["w"] = np.where(table["label"] == 1, -np.abs(table["w"]), np.abs(table["w"]))
        with self.assertRaises(bdt_inputs.Stop) as caught:
            weights_state(table)
        self.assertEqual(caught.exception.status, "incomplete")
        self.assertIn("signal", str(caught.exception))
        self.assertTrue(caught.exception.fields["weights"]["resampling"]["folds"][0]["cells"][0]["n_negative_after"])

    def negative_validation_part(self):
        """All negative weights of the signal are in the validation part of fold 0, where its sum is negative."""
        table = sample(negative=0.0)
        state = weights_state(table)
        rows = np.flatnonzero(state["validation_rows"][0] & (table["label"] == 1))
        table["w"][rows] = -table["w"][rows]
        return table

    def test_an_unused_validation_part_does_not_end_the_run(self):
        table = self.negative_validation_part()
        train_rows = ~bdt_folds.fold_parts(weights_state(sample(negative=0.0)), 0)["train"]
        with self.assertRaises(bdt_inputs.Stop) as caught:
            weights_state(table, early_stopping_rounds=5, folds=3)
        self.assertIn("early_stopping_rounds 0 can help", str(caught.exception))
        parts = {c["part"] for c in caught.exception.fields["weights"]["resampling"]["folds"][0]["cells"] if c["n_negative_after"]}
        self.assertEqual(parts, {"validation"})
        # without early stopping: folds 1 and 2 hold these events in training or test, and there the sum can be positive
        try:
            state = weights_state(table)
        except bdt_inputs.Stop as stop:
            self.assertNotIn("of the validation part", str(stop))
        else:
            self.assertTrue((state["fold_weights"][0][~train_rows] >= 0).all())

    def test_a_small_negative_rest_is_not_taken_for_rounding(self):
        """0.95 - 1 = -0.05 is a real negative weight, 2.6% of |w| for both events. They lie in one test fold, so no training part
        holds the -1 alone."""
        table = sample(negative=0.0)
        signal = np.flatnonzero(table["label"] == 1)
        table["w"][signal] = 0.0
        state = weights_state(sample(negative=0.0))
        rows = signal[state["fold"][signal] == 1]
        rows = rows[bdt_folds.fold_parts(state, 0)["train"][rows] & bdt_folds.fold_parts(state, 2)["train"][rows]][:2]
        table["w"][rows] = -1.0, 0.95
        with self.assertRaises(bdt_inputs.Stop) as caught:
            weights_state(table)
        cells = caught.exception.fields["weights"]["resampling"]["folds"][0]["cells"]
        left = [c for c in cells if c["part"] == "training" and c["class"] == "signal"][0]
        self.assertEqual((left["n_negative_after"], left["rounded_to_zero"]), (2, 0))
        self.assertIn("test fold 0", str(caught.exception))

    def test_negative_copies_are_averaged_with_the_others(self):
        """100 events of weight -0.1 among 200 at one point: they ended the run, because a cell could close without its own event."""
        table = sample(negative=0.0)
        copies = np.flatnonzero((table["label"] == 1))[:200]
        for name in ("f0", "f1"):
            table[name][copies] = 0.5
        table["w"][copies[100:]] = -0.1
        state = weights_state(table)
        for k in range(state["n_folds"]):
            rows = bdt_folds.fold_parts(state, k)["train"]
            self.assertGreaterEqual(state["fold_weights"][k][rows].min(), 0)
        self.assertTrue(all(c["n_negative_after"] == c["cells_still_negative"] == 0 for f in state["resampling"]["folds"] for c in f["cells"]))

    def test_a_cell_that_sums_to_zero_leaves_no_rounding_error(self):
        """0.1 + 0.1 + 0.1 - 0.3 is 5.6e-17 or -2.8e-17, depending on the order of the sum."""
        rounded = 0
        for seed in range(20):
            table = sample(seed=seed, negative=0.0)
            rng = np.random.default_rng(seed)
            table["w"] = np.where(rng.random(900) < 0.5, 0.1, 0.3) * np.where(rng.random(900) < 0.2, -1, 1)
            state = weights_state(table)
            self.assertTrue(all((state["fold_weights"][k][~(state["fold"] == k)] >= 0).all() for k in range(3)))
            rounded += sum(c["rounded_to_zero"] for f in state["resampling"]["folds"] for c in f["cells"])
        self.assertGreater(rounded, 0)

    def test_other_policies_ignore_the_options(self):
        """One configuration serves the comparison of the policies."""
        state = weights_state(sample(), policy="drop", resample_missing={"f1": {"fill": 0, "indicator_distance": 1}})
        self.assertNotIn("resampling", state["weights"])


def cluster_toy(seed, rows=20000):
    """Classes with equal yields. Background: uniform on the unit square; in the strip f0 > 0.7 40% of its events have a
    negative weight, compensated so that the signed density stays uniform. Signal: density 2 f1. Truth: 2 f1 / (2 f1 + 1)."""
    rng = np.random.default_rng(seed)
    label = np.arange(rows) % 2
    f0, f1 = rng.random(rows), rng.random(rows)
    f1 = np.where(label == 1, np.sqrt(f1), f1)
    strip = (label == 0) & (f0 > 0.7)
    negative = strip & (rng.random(rows) < 0.4)
    w = np.where(negative, -1.0, 1.0) * np.where(strip, 5.0, 1.0)  # mean weight in the strip: 5 (0.6 - 0.4) = 1
    return {"id": np.arange(rows), "event": np.arange(rows), "label": label, "f0": f0, "f1": f1, "w": w}


@unittest.skipUnless(HAS_SKLEARN or HAS_XGB, "no BDT backend is installed")
class ResampledTraining(InFolder):
    backends = [name for name, there in (("xgboost", HAS_XGB), ("sklearn", HAS_SKLEARN)) if there]

    def test_the_signed_density_is_learned(self):
        table = cluster_toy(1)
        truth = 2 * table["f1"] / (2 * table["f1"] + 1)
        points = {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]}
        for backend in self.backends:
            error = {}
            for policy in ("resample", "abs-train-signed-eval"):
                code, out, run = train(self.folder, table, f"{backend}_{policy}", policy, backend=backend, hyperparameters=points,
                                       resample_scale={"f0": 0.3, "f1": 0.3})
                self.assertEqual(code, 0, out)
                with open(run / "scores.csv", encoding="utf-8") as handle:
                    score = np.array([float(row["score"]) for row in csv.DictReader(handle)])
                error[policy] = np.abs(score - truth).mean()
            with self.subTest(backend=backend):
                self.assertLess(error["resample"], 0.7 * error["abs-train-signed-eval"], error)

    def test_early_stopping_evaluation_and_records(self):
        table = sample()
        for backend in self.backends:
            code, out, run = train(self.folder, table, backend, "resample", backend=backend, resample_scale="std",
                                   early_stopping_rounds=3, class_balancing="equal-sum", id="id")
            self.assertEqual(code, 0, out)
            summary = checks.strict_json(run / "run_summary.json")
            self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, run), [])
            weights = summary["weights"]
            self.assertEqual((weights["negative_weight_treatment"], weights["training"]["negative_weight_treatment"]), ("resampled",) * 2)
            self.assertAlmostEqual(weights["evaluation"]["negative_sum"], table["w"][table["w"] < 0].sum())
            cells = [c for f in weights["training"]["resampling"]["folds"] for c in f["cells"]]
            self.assertEqual((len(cells), sum(c["n_negative_after"] for c in cells)), (12, 0))
            self.assertTrue(all(c["n_negative_before"] and c["cells"] for c in cells if c["part"] == "training"))
            self.assertEqual(out["weights"]["resampling"], weights["training"]["resampling"])
            self.assertFalse(any("distorted" in w for w in out["warnings"]))
            with open(run / "scores.csv", encoding="utf-8") as handle:
                self.assertEqual([float(row["weight"]) for row in csv.DictReader(handle)], table["w"].tolist())

    def test_the_metrics_use_the_signed_weights(self):
        from hep_metrics import weighted_auc
        table = sample()
        code, out, run = train(self.folder, table, policy="resample", backend=self.backends[0], resample_scale=SCALE)
        self.assertEqual(code, 0, out)
        with open(run / "scores.csv", encoding="utf-8") as handle:
            score = np.array([float(row["score"]) for row in csv.DictReader(handle)])
        self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], weighted_auc(score, table["label"], table["w"]), places=12)

    def test_without_negative_weights_nothing_changes(self):
        table = sample(negative=0.0)
        for backend in self.backends:
            runs = [train(self.folder, table, f"{backend}_{p}", p, backend=backend, resample_scale=SCALE, early_stopping_rounds=3)
                    for p in ("reject", "resample")]
            self.assertEqual([r[0] for r in runs], [0, 0])
            self.assertEqual(*((r[2] / "scores.csv").read_bytes() for r in runs))
            self.assertEqual(runs[1][1]["weights"]["negative_count"], 0)
            self.assertEqual(read_json(runs[1][2] / "run_summary.json")["weights"]["negative_weight_treatment"], "none-present")

    def test_refusals_come_before_the_output_folder(self):
        table = {**sample(), "target": np.arange(900.0)}
        common = {"backend": self.backends[0], "policy": "resample"}
        self.refused("resample_scale", table=table, name="no_scale", **common)
        self.refused("classifier", table=table, name="regression", task="regression", objective="rmse", label="target",
                     resample_scale=SCALE, **common)
        table["f0"][3] = np.nan
        self.refused("f0", "resample_missing", table=table, name="missing", resample_scale=SCALE, **common)
        self.assertFalse(any((self.folder / name).exists() for name in ("no_scale", "regression", "missing")))
        code, out, _ = train(self.folder, table, "declared", resample_scale=SCALE,
                             resample_missing={"f0": {"fill": 0, "indicator_distance": 2}}, **common)
        self.assertEqual(code, 0, out)


# ---------------------------------------------------------------- folds of a manifest

@unittest.skipUnless(HAS_XGB, "xgboost is not installed")
class FoldsOfAManifest(InFolder):
    def test_folds_validation_groups_and_records(self):
        """The validation groups are those of the written rule, computed with hashlib."""
        table = sample()
        for salt, record in (("study", True), ("validation", False)):
            manifest = manifest_of(table, record=record)
            code, out, run = train(self.folder, table, f"run_{record}", manifest=manifest, early_stopping_rounds=3,
                                   **({} if record else {"fold_group_columns": ["period"]}))
            self.assertEqual(code, 0, out)
            summary = checks.strict_json(run / "run_summary.json")
            self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, run), [])
            self.assertEqual((summary["folds"]["method"], summary["folds"]["salt"], summary["folds"]["validation_salt"]),
                             ("group hash mod 3", "study", "study") if record else ("manifest", None, "validation"))
            self.assertEqual(summary["fold_group_columns"], {"columns": ["period"], "case_sensitive": False})
            self.assertEqual(summary["assignment"], manifest.get("assignment"))
            self.assertEqual((summary["grouping_key"], summary["folds"]["key_columns"]), ("period", ["event"]))
            path = self.folder / f"run_{record}_manifest.json"
            self.assertEqual(summary["fold_manifest"], {
                "path": str(path.resolve()), "sha256": "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()})
            written = checks.strict_json(run / "fold_manifest.json")
            self.assertEqual(written, manifest)
            with open(run / "scores.csv", encoding="utf-8") as handle:
                self.assertTrue(all(row["id"] in manifest[f"fold{row['fold']}"] for row in csv.DictReader(handle)))
            state = self.state(table, manifest, **({} if record else {"fold_group_columns": ["period"]}))
            fold_of = {manifest["groups"][i]: k for k in range(3) for i in manifest[f"fold{k}"]}
            for k in range(3):
                rest = sorted((g for g in fold_of if fold_of[g] != k), key=lambda g: (direct_hash(g, salt), g))
                expected = set(rest[:max(2, round(0.2 * len(rest)))])
                rows = np.array([p.casefold() in expected for p in table["period"]])
                self.assertEqual(state["validation_rows"][k].tolist(), rows.tolist())
                self.assertEqual(out["folds"]["validation_groups_per_fold"][k], len(expected))

    def test_the_manifest_of_the_user_is_never_replaced(self):
        """The folds of an earlier run, taken from its own output folder, by path or through a link."""
        table = sample()
        code, out, run = train(self.folder, table, "first", manifest=manifest_of(table))
        self.assertEqual(code, 0, out)
        used = run / "fold_manifest.json"
        used.write_text(json.dumps({**read_json(used), "_comment": "mine"}))
        (self.folder / "link.json").symlink_to(used)
        os.link(used, self.folder / "hard.json")
        other = run / "model_fold_choice.json"  # in the folder, but no file of a run
        other.write_bytes(used.read_bytes())
        before = {p.name: p.read_bytes() for p in run.iterdir()}
        for path in (used, self.folder / "link.json", self.folder / "hard.json", run / ".." / "first" / "fold_manifest.json"):
            self.refused("it would be lost", "--out-dir", table=table, name="first", fold_manifest=str(path))
            self.assertEqual({p.name: p.read_bytes() for p in run.iterdir()}, before)
        for name in ("scores.csv", "model_fold0.json", "run_summary.json"):
            (run / name).write_bytes(before[used.name])
            self.refused("it would be lost", table=table, name="first", fold_manifest=str(run / name))
            self.assertEqual((run / name).read_bytes(), before[used.name])
            (run / name).write_bytes(before[name])
        for name, path in (("second", used), ("first", other)):  # elsewhere, or under a name that no run writes
            code, out, _ = train(self.folder, table, name, fold_manifest=str(path))
            self.assertEqual(code, 0, out)
            self.assertEqual(path.read_bytes(), before[used.name])

    def state(self, table, manifest, folds=3, regression=False, used=None, **config):
        """The state after assign_folds."""
        path = self.folder / "state_manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        cfg = {**bdt_inputs.collect_defaults(train_bdt.MODULES), **CONFIG, "folds": folds, "fold_manifest": str(path), **config}
        bdt_folds.check_config(cfg)
        n = len(table["label"])
        state = {"np": np, "cfg": cfg, "n": n, "regression": regression, "columns": {c: v.tolist() for c, v in table.items()},
                 "y": table["label"].astype(float), "warnings": [], "summary_additions": {},
                 "used_in_training": np.ones(n, bool) if used is None else used}
        bdt_folds.assign_folds(types.SimpleNamespace(data="none.csv"), state)
        return state

    def assert_parts_share_no_group(self, state):
        groups = np.array(state["split_groups"])
        for k in range(state["n_folds"]):
            parts = bdt_folds.fold_parts(state, k)
            members = [set(groups[parts[name]]) for name in ("train", "validation", "test")]
            self.assertFalse(members[0] & members[1] or members[0] & members[2] or members[1] & members[2])
            self.assertTrue(all(len(m) >= 2 for m in members[:2]))
            self.assertEqual(set.union(*members), set(groups))

    def test_no_group_is_in_two_parts(self):
        for seed in range(8):
            table = sample(seed=seed, groups=12 + seed)
            for used in (None, table["w"] > 0):
                self.assert_parts_share_no_group(self.state(table, manifest_of(table, salt=f"s{seed}"), used=used))

    def one_class_table(self):
        table = sample(rows=1000)
        table["seed"] = 2 * (np.arange(1000) // 2 % 10) + table["label"]  # 10 seeds of each process
        return table

    def test_one_process_per_seed_in_stratified_folds(self):
        table = self.one_class_table()
        rows = self.folder / "rows.csv"
        with open(rows, "w", newline="", encoding="utf-8") as handle:
            csv.writer(handle).writerows([("id", "seed", "label"), *zip(*(table[c].tolist() for c in ("id", "seed", "label")))])
        for seed in range(6):
            done = subprocess.run([sys.executable, "-B", str(SPLITTER), str(rows), "--id-column", "id", "--group-column", "seed", "--folds", "5",
                                   "--stratify-column", "label", "--seed", str(seed), "--out", str(self.folder / "folds.json")],
                                  capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            manifest = read_json(self.folder / "folds.json")
            state = self.state(table, manifest, folds=5, fold_group_columns=["seed"])
            self.assert_parts_share_no_group(state)
            self.assertEqual(state["fold_rule"]["validation_draw"], "within each class")
            self.assertEqual(state["fold_rule"]["validation_groups_per_fold"], [4] * 5)  # round(0.2 x 8) of each class
        code, out, run = train(self.folder, table, manifest=manifest, folds=5, fold_group_columns=["seed"], policy="drop", early_stopping_rounds=3)
        self.assertEqual(code, 0, out)

    def test_too_few_groups_or_a_missing_class_are_refused(self):
        table = self.one_class_table()
        few = {**table, "seed": table["label"] + 2 * (np.arange(1000) // 2 % 2)}  # two seeds of each process
        manifest = {"fold0": [], "fold1": [], "groups": {}}
        for i, g in zip(few["id"].tolist(), few["seed"].tolist()):
            manifest[f"fold{g // 2}"].append(str(i))
            manifest["groups"][str(i)] = str(g)
        self.refused("training part for test fold 0", "0 group(s)", table=few, manifest=manifest, folds=2, fold_group_columns=["seed"])
        three = {**sample(), "period": np.array(["a", "b", "c"] * 300)}
        manifest = {f"fold{k}": [str(i) for i in three["id"][k::3]] for k in range(3)}
        manifest["groups"] = {str(i): p for i, p in zip(three["id"].tolist(), three["period"].tolist())}
        self.refused("training part", "group(s)", table=three, manifest=manifest, fold_group_columns=["period"])
        six = {**sample(), "period": np.array(list("abcdef") * 150)}  # three groups beside the test fold: two validate, one trains
        manifest = {f"fold{k}": [str(i) for i, g in zip(six["id"], six["period"]) if g in names] for k, names in enumerate(("abc", "def"))}
        manifest["groups"] = {str(i): g for i, g in zip(six["id"].tolist(), six["period"].tolist())}
        six["label"] = (np.arange(900) // 6) % 2
        self.refused("training part for test fold 0 has 1 group(s) (3", table=six, manifest=manifest, folds=2, fold_group_columns=["period"])
        table = sample()  # only one group has events that the policy for negative weights leaves in training
        manifest, used = manifest_of(table), table["period"] == "P03"
        with self.assertRaisesRegex(bdt_inputs.InputError, r"training part for test fold \d has [01] group"):
            self.state(table, manifest, used=used)
        table = sample()  # one group with both classes, the others with background only: a common draw
        table["label"] = ((table["period"] == "P01") & (np.arange(900) % 2 == 0)).astype(int)
        self.refused("no signal event", table=table, manifest=manifest_of(table))

    def test_leaks_gaps_and_foreign_ids_are_refused(self):
        table = sample()
        good = manifest_of(table)

        def changed(change):
            manifest = json.loads(json.dumps(good))
            change(manifest)
            return manifest

        def move(m):
            m["fold1"].append(m["fold0"].pop())

        def repeat(m):
            m["fold1"].append(m["fold0"][0])

        def gap(m):
            del m["groups"][m["fold0"].pop()]

        def foreign(m):
            m["fold0"].append("1")
            m["groups"]["1"] = m["groups"][m["fold0"][0]]

        def other_group(m):
            for i in m["fold0"]:
                m["groups"][i] = "x" + m["groups"][i]
            m["assignment"]["mode"] = "temporal"
        cases = {"move": (move, "more than one fold"), "repeat": (repeat, "common id"), "gap": (gap, "have no entry"),
                 "foreign": (foreign, "not in the data"), "other_group": (other_group, "another group"),
                 "salt": (lambda m: m["assignment"].update(salt="other"), "not in the split that the rule gives"),
                 "no_group": (lambda m: m["groups"].pop(m["fold0"][0]), "without a group"),
                 "null_group": (lambda m: m["groups"].update({m["fold0"][0]: None}), "without a group"),
                 "mode": (lambda m: m["assignment"].update(mode="hashed"), "unknown mode"),
                 "folds": (lambda m: m["assignment"].update(folds=4), "folds 3"),
                 "salt_type": (lambda m: m["assignment"].update(salt=5), "salt"),
                 "no_case": (lambda m: m["assignment"].pop("case_sensitive"), "case_sensitive"),
                 "columns": (lambda m: m["assignment"].update(group_columns="period"), "group_columns"),
                 "record": (lambda m: m.update(assignment=[]), "group_columns"),
                 "splits": (lambda m: m.update(fold3=[]), "fold0 to fold2"),
                 "ids": (lambda m: m.update(fold0={"a": 1}), "fold0"), "nested": (lambda m: m["fold0"].append([1]), "not a valid ID"),
                 "groups": (lambda m: m.update(groups=[]), "groups"),
                 "empty": (lambda m: m.update(fold1=[]), "empty fold"),
                 "times": (lambda m: m.update(timestamps={m["fold0"][0]: "x"}), "timestamp")}
        for name, (change, word) in cases.items():
            with self.subTest(name):
                self.refused(word, table=table, manifest=changed(change), name=name)
                self.assertFalse((self.folder / name).exists())
        for text in ("", "[]", "{", '{"fold0": NaN}', "[" * 100000):
            with self.subTest(text[:12]):
                self.refused("fold_manifest", table=table, manifest=text)
        self.refused("fold_manifest", table=table, fold_manifest=str(self.folder / "absent.json"))
        self.refused("fold0 to fold3", table=table, manifest=good, folds=4)
        self.refused("folds is 1000000000000", table=table, manifest=good, folds=10 ** 12)

    def test_configuration(self):
        table = sample()
        good, bare = manifest_of(table), manifest_of(table, record=False)
        self.refused("needs id", table=table, manifest=good, id=None)
        self.refused("fold_group_columns", table=table, manifest=bare)
        self.refused("order counts", table=table, manifest=good, fold_group_columns=["run"])
        self.refused("another group", table=table, manifest=bare, fold_group_columns=["run"])
        self.refused("'nowhere'", table=table, manifest=bare, fold_group_columns=["nowhere"])
        for bad in ("period", [], [1], ["period", "period"]):
            self.refused("fold_group_columns", table=table, manifest=bare, fold_group_columns=bad)
        self.refused("fold_manifest only", table=table, fold_group_columns=["period"])
        for bad in (3, "", {}):
            self.refused("fold_manifest", table=table, fold_manifest=bad)

    def test_one_event_in_two_groups_is_refused(self):
        table = sample()
        table["event"][:] = np.arange(900) // 2  # pairs of rows with one event number, in two periods
        self.refused("is in the groups", "event_number", table=table, manifest=manifest_of(table))
        code, out, _ = train(self.folder, table, manifest=manifest_of(table), event_number=["period", "event"])
        self.assertEqual(code, 0, out)

    def test_row_order_and_stored_form_do_not_matter(self):
        table = sample()
        manifest = manifest_of(table, columns=("run", "period"))
        self.assertEqual(manifest["groups"]["7000"], json.dumps([str(table["run"][0]), table["period"][0].casefold()]))
        reference = self.state(table, manifest)
        order = np.random.default_rng(1).permutation(900)
        mixed = {c: v[order] for c, v in table.items()}
        mixed["id"], mixed["run"] = mixed["id"].astype(float), mixed["run"].astype(float)
        mixed["period"] = np.array([f" {p.lower()} " for p in mixed["period"]])
        again = self.state(mixed, manifest)
        self.assertEqual(reference["fold"][order].tolist(), again["fold"].tolist())
        for first, second in zip(reference["validation_rows"], again["validation_rows"]):
            self.assertEqual(first[order].tolist(), second.tolist())

    def test_case_of_the_groups(self):
        table = sample()
        table["period"] = np.array([p if i % 2 else p.lower() for i, p in enumerate(table["period"])])  # P01 and p01
        manifest = manifest_of(table, case_sensitive=True)
        code, out, run = train(self.folder, table, manifest=manifest)
        self.assertEqual(code, 0, out)
        self.assertEqual(read_json(run / "run_summary.json")["fold_group_columns"]["case_sensitive"], True)
        del manifest["assignment"]
        state = self.state(table, manifest, fold_group_columns=["period"])
        self.assertTrue(state["cfg"]["fold_manifest"].case_sensitive)
        folded = {**table, "id": np.array([("A" if i % 2 else "a") + str(i // 2) for i in range(900)])}
        self.refused("equal after the normalization", table=folded, manifest=manifest_of(sample()))

    def test_rows_without_a_group_value(self):
        """--null-group-policy own-group of make_grouped_splits.py names them <null>:<id>."""
        table = sample()
        table["period"][:3] = ""
        names = [f"<null>:{i}" if not p else p.casefold() for i, p in zip(table["id"], table["period"].tolist())]
        state = self.state(table, manifest_of(table, names=names))
        self.assertEqual(state["split_groups"][:3], ["<null>:7000", "<null>:7001", "<null>:7002"])
        self.refused("another group", "<null>:7000", table=table, manifest=manifest_of(sample()))

    def test_names_that_lose_digits_or_have_two_spellings_are_refused(self):
        table = sample()
        large = 2 ** 24 + 2 * np.arange(900)
        grid = (table["run"] * 0.05)
        self.refused("'event'", "float32", table={**table, "event": large.astype("float32")}, manifest=manifest_of(table))
        self.refused("'id'", "float32", table={**table, "id": large.astype("float32")}, manifest=manifest_of({**table, "id": large}))
        self.refused("'cell'", "fractions", table={**table, "cell": grid.astype("float32")},
                     manifest=manifest_of({**table, "cell": grid.astype("float32")}, ("cell",)))
        self.refused("'event'", "float64", table={**table, "event": 2.0 ** 53 + 2 * np.arange(900)}, manifest=manifest_of(table))
        for values in (np.where(np.arange(900) % 2, 0.15000000000000002, 0.15), np.where(np.arange(900) % 2, 0.15, float(np.float32(0.15))),
                       np.where(np.arange(900) % 2, "007", "7"), np.where(np.arange(900) % 2, "1e3", "1000")):
            cells = {**table, "cell": np.where(table["run"] < 20, values, table["run"].astype(values.dtype))}
            with self.subTest(values[:2]):
                self.refused("two texts of one number", table=cells, manifest=manifest_of(cells, ("cell",)))
        exact = {**table, "cell": table["run"].astype("float32") / 2}  # halves have one text in every type
        code, out, _ = train(self.folder, exact, manifest=manifest_of(exact, ("cell",)))
        self.assertEqual(code, 0, out)
        for bad in (np.arange(900) % 2 == 0, np.where(np.arange(900) == 4, np.inf, 1.0)):
            self.refused("'period'", table={**table, "period": bad}, manifest=manifest_of(table))

    @unittest.skipUnless(HAS_PARQUET, "pyarrow is not installed")
    def test_single_precision_in_parquet_also_beside_a_null(self):
        table = sample()
        cell = (table["run"] * 0.05).astype("float32")
        names = [f"<null>:{i}" if i == 7000 else repr(float(v)) for i, v in zip(table["id"], cell)]
        manifest = manifest_of({**table, "cell": cell}, ("cell",), names=names)
        import pyarrow as pa
        with_null = pa.array([None, *cell[1:].tolist()], type=pa.float32())
        self.refused("'cell'", "fractions", table={**table, "cell": with_null}, manifest=manifest, fmt="parquet")

    def test_the_summary_makes_a_valid_artifact(self):
        code, out, run = train(self.folder, sample(), manifest=manifest_of(sample()), policy="resample", resample_scale=SCALE)
        self.assertEqual(code, 0, out)
        for command in ([WRITER, "--run-summary", run / "run_summary.json", "--output-semantics", "score", "--status", "synthetic",
                         "--out", run / "ml.json"], [VALIDATOR, run]):
            done = subprocess.run([sys.executable, "-B", *map(str, command)], capture_output=True, text=True, timeout=300)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_manifest_of_the_split_tool(self):
        table = sample()
        code, _, _ = train(self.folder, table, "rows", fmt="csv")
        done = subprocess.run([sys.executable, "-B", str(SPLITTER), str(self.folder / "rows.csv"), "--id-column", "id", "--group-column", "run",
                               "period", "--folds", "3", "--out", str(self.folder / "folds.json"), "--mode", "hash", "--salt", "t"],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual((code, done.returncode), (0, 0), done.stdout + done.stderr)
        code, out, run = train(self.folder, table, manifest=(self.folder / "folds.json").read_text())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["folds"]["method"], "group hash mod 3")
        self.assertEqual(read_json(run / "run_summary.json")["fold_group_columns"]["columns"], ["run", "period"])


# ---------------------------------------------------------------- keys without a manifest

class Keys(unittest.TestCase):
    def columns(self):
        rng = random.Random(5)
        whole = [rng.randrange(-50, 10 ** rng.randrange(1, 19)) for _ in range(300)]
        return {"integers": whole, "floats": [float(v % 2 ** 40) for v in whole], "minus zero": [-0.0, 0.0, 3.0],
                "large floats": [2.0 ** 53, 5.0], "digits": [str(v) for v in whole], "leading zeros": ["007", "7", "12"],
                "zero fraction": ["7.0", "8", "-0"], "signs": ["+5", "-5", "5"], "spaces": [" 5", "6 "], "exponent": ["1e3", "5"],
                "words": ["ev-1", "Ev-1", "é", '"q"'], "fractions": [0.15, 0.5, 2.0], "nan": [math.nan, 1.0], "line": ["5\n", "6"],
                "other digits": ["٣", "4"], "none": [None, 1], "mixed": [1, "a", 2.0], "long": ["1" * 5000, "2"], "flags": [True, False]}

    def test_keys_folds_and_validation_equal_the_fold_rules(self):
        columns = self.columns()
        cases = {name: [values] for name, values in columns.items()}
        cases |= {f"{a}+{b}": [columns[a][:n], columns[b][:n]] for a in columns for b in ("integers", "words", "floats")
                  if (n := min(len(columns[a]), len(columns[b])))}
        for name, parts in cases.items():
            for folds in (2, 7):
                cfg = {"event_number": [f"c{i}" for i in range(len(parts))], "folds": folds}
                table = {f"c{i}": values for i, values in enumerate(parts)}
                text = [bdt_folds._key_values(v) for v in parts]
                method = fold_rules.hash_method(folds) if fold_rules.event_number(fold_rules.key_form(text[0][:1])[1][0]) is None else None
                expected = fold_rules.assign_event_folds(text, folds, method=method)
                with self.subTest(name, folds=folds):
                    keys, rule, fold = bdt_folds.event_keys(table, cfg, len(parts[0]))
                    self.assertEqual((keys, fold), (expected["keys"], expected["folds"]))
                    self.assertEqual((rule["method"], list(rule["key_forms"].values())), (expected["method"], expected["forms"]))

    def test_no_key_column_is_refused(self):
        with self.assertRaisesRegex(bdt_inputs.InputError, "event_number"):
            bdt_folds.event_keys({}, {"event_number": [], "folds": 2}, 4)

    def test_two_spellings(self):
        for texts, pair in ((["1", "2", "1"], None), (["7", "007"], ("7", "007")), (["0.1", "0.10000000149011612"], ("0.1", "0.10000000149011612")),
                            (["0.10000000149011612", "0.1"], ("0.10000000149011612", "0.1")), (["0.30000000000000004", "0.3"], ("0.30000000000000004", "0.3")),
                            (["1700000000.1", "1700000000.2", "1700000000"], None), (["0.5", "0.25", "a", "nan", "1e999"], None),
                            (["9007199254740993", "9007199254740992"], None)):
            with self.subTest(texts):
                self.assertCountEqual(bdt_folds.two_spellings(texts) or (), pair or ())


@unittest.skipUnless(HAS_XGB, "xgboost is not installed")
class RunsWithoutAManifest(InFolder):
    def test_report_is_that_of_the_program_and_validation_that_of_fold_rules(self):
        table = {**sample(), "event": np.array([f"ev-{i}" for i in range(900)])}
        code, out, run = train(self.folder, table)
        self.assertEqual(code, 0, out)
        done = subprocess.run([sys.executable, "-B", str(CHECKER), str(run / "fold_manifest.json"), "--json", "--strict"],
                              capture_output=True, text=True, timeout=300)
        self.assertEqual((done.returncode, done.stdout), (0, (run / "split_report.json").read_text()))
        summary = read_json(run / "run_summary.json")
        self.assertEqual((summary["fold_group_columns"], summary["assignment"], summary["folds"]["salt"], summary["folds"]["validation_salt"]),
                         (None,) * 4)
        self.assertEqual(summary["folds"]["key_types"], {"event": "text"})
        state = weights_state(table, policy="drop")
        expected = np.array([fold_rules.is_validation(k, 0.2) for k in table["event"].tolist()])
        for k in range(3):
            self.assertEqual(state["validation_rows"][k].tolist(), (expected & (state["fold"] != k)).tolist())

    def test_event_numbers_that_lost_digits_give_a_warning_and_keep_their_folds(self):
        table = sample()
        for values, kind, word in ((2 ** 24 + np.arange(900), "float32", "16777216"), (np.arange(900) + 0.15, "float32", "fractions"),
                                   (2.0 ** 53 + 2 * np.arange(900), "float64", "9007199254740992"),
                                   (np.array(["007", "7", *map(str, range(1000, 1898))]), None, "two texts")):
            values = values.astype(kind) if kind else values
            code, out, _ = train(self.folder, {**table, "event": values})
            with self.subTest(word):
                self.assertEqual(code, 0, out)
                self.assertEqual(out["folds"]["key_types"], {"event": kind or "text"})
                self.assertTrue(any(word in w for w in out["warnings"]), out["warnings"])
        for values in (2 ** 24 + np.arange(900), np.arange(900.0), np.arange(900.0).astype("float32"), np.arange(900) + 0.15):
            _, out, _ = train(self.folder, {**table, "event": values})
            self.assertFalse([w for w in out["warnings"] if "event-number" in w])


if __name__ == "__main__":
    unittest.main()
