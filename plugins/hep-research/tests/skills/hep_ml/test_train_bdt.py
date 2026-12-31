"""train_bdt.py (ML3): k-fold cross-trained BDT with xgboost (primary) or scikit-learn HistGradientBoosting (fallback).

Oracles: two equal-variance Gaussians separated by d standard deviations give an AUC near Phi(d / sqrt 2); folds are
disjoint and pass check_split_integrity.py; a fixed seed and thread count give byte-identical scores; integer
weights equal duplicated events (xgboost exact method); under abs-train-signed-eval the evaluated weighted sum equals
the signed yield; the run summary is accepted by write_ml_artifact.py. Contract: --negative-weights has no default,
reject exits 3 with an explanation, a missing backend exits 3 with an install hint, --help runs without NumPy, no
pickle is written. The backend tests skip when xgboost or scikit-learn is not installed (optional extra `bdt`).
All data are SYNTHETIC."""
import csv
import hashlib
import importlib.util
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-ml" / "scripts" / "train_bdt.py"
SPLIT_CHECK = PLUGIN / "skills" / "hep-ml" / "scripts" / "check_split_integrity.py"
WRITER = PLUGIN / "skills" / "hep-ml" / "scripts" / "write_ml_artifact.py"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_XGB = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
HAS_SKL = HAS_NUMPY and importlib.util.find_spec("sklearn") is not None


def run(*args, env=None):
    p = subprocess.run([sys.executable, "-B", str(SCRIPT), *map(str, args)], capture_output=True, text=True,
                       timeout=900, env=env)
    out = json.loads(p.stdout) if p.stdout.strip().startswith("{") else p.stdout
    return p.returncode, out, p.stderr


def gaussians(path, n=4000, d=2.0, seed=1, negative_fraction=0.0, weight=None, extra_feature=True):
    """SYNTHETIC: signal ~ N(d, 1), background ~ N(0, 1) in feature x0; x1 is noise. Columns id, event, run, label,
    weight, x0, x1."""
    import random
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        y = i % 2
        x0 = rng.gauss(d if y else 0.0, 1.0)
        x1 = rng.gauss(0.0, 1.0)
        w = 1.0 if weight is None else weight(i, rng)
        if negative_fraction and rng.random() < negative_fraction:
            w = -abs(w)
        rows.append({"id": i, "event": 1000 + i, "run": 7 + i % 3, "label": y, "weight": w, "x0": x0, "x1": x1})
    with open(path, "w", newline="", encoding="utf-8") as fh:
        cols = ["id", "event", "run", "label", "weight", "x0"] + (["x1"] if extra_feature else [])
        wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)
    return rows


def config(path, backend="xgboost", **over):
    cfg = {"features": ["x0", "x1"], "label": "label", "signal_label": 1, "weight": "weight", "id": "id",
           "event_number": "event", "folds": 3, "backend": backend, "seed": 11, "n_threads": 1,
           "hyperparameters": {"max_depth": [2, 3], "learning_rate": [0.2], "n_estimators": [60]},
           "objective": "auc", "early_stopping_rounds": 10, "validation_fraction": 0.25,
           "working_point_efficiencies": [0.5, 0.9]}
    cfg.update(over)
    Path(path).write_text(json.dumps(cfg), encoding="utf-8")
    return cfg


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


TOY_AUC = phi(math.sqrt(1.36 / 2))  # Bayes-optimal AUC of shifted_gaussians: Phi(|shift| / sqrt 2), |shift|^2 = 1.36


def shifted_gaussians(n=20000, seed=1, signal=1.0, background=1.0, spread=False):
    """SYNTHETIC: unit Gaussians in f0..f3, the signal shifted by (1, 0.6) in f0 and f1; columns of an .npz file. The
    weights are constant per class, or with spread uniform in (0.2, 1.8) times that constant."""
    import numpy as np
    rng = np.random.default_rng(seed)
    y = (rng.random(n) < 0.5).astype(int)
    x = rng.normal(size=(n, 4))
    x[:, 0] += y
    x[:, 1] += 0.6 * y
    w = np.where(y == 1, signal, background)
    if spread:
        w = w * rng.uniform(0.2, 1.8, n)
    return {"label": y, "w": w, "evt": np.arange(n) * 7919 % 1000003, **{f"f{i}": x[:, i] for i in range(4)}}


def train(folder, events, name="run", policy="reject", fmt="npz", **over):
    """One run of the tool on a dictionary of columns: exit code, JSON output, output folder."""
    import numpy as np
    folder = Path(folder)
    if fmt == "npz":
        np.savez(folder / f"{name}.npz", **events)
    else:
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as fh:
            wr = csv.writer(fh)
            wr.writerow(events)
            wr.writerows(zip(*(np.asarray(v).tolist() for v in events.values())))
    cfg = {"features": [f"f{i}" for i in range(4)], "label": "label", "weight": "w", "event_number": "evt",
           "folds": 2, "backend": "xgboost", "objective": "auc",
           "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]}}
    cfg.update(over)
    (folder / f"{name}.json").write_text(json.dumps(cfg), encoding="utf-8")
    code, out, err = run("--data", folder / f"{name}.{fmt}", "--config", folder / f"{name}.json", "--negative-weights",
                         policy, "--status", "synthetic", "--out-dir", folder / name)
    if not isinstance(out, dict):
        raise AssertionError(f"no JSON output (exit {code}): {err}")
    return code, out, folder / name


def read_scores(folder):
    with open(Path(folder, "scores.csv"), encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


class Contract(unittest.TestCase):
    def test_help_without_numpy(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "numpy.py").write_text("raise ImportError('numpy hidden for this test')\n", encoding="utf-8")
            env = dict(os.environ, PYTHONPATH=d, PYTHONDONTWRITEBYTECODE="1")
            p = subprocess.run([sys.executable, "-B", str(SCRIPT), "--help"], capture_output=True, text=True,
                               timeout=600, env=env)
        self.assertEqual(p.returncode, 0)
        self.assertIn("--negative-weights", p.stdout)

    def test_negative_weight_policy_has_no_default(self):
        with tempfile.TemporaryDirectory() as d:
            gaussians(Path(d, "x.csv"), n=40)
            config(Path(d, "c.json"))
            code, out, _ = run("--data", Path(d, "x.csv"), "--config", Path(d, "c.json"), "--out-dir", Path(d, "o"))
        self.assertEqual(code, 2)
        self.assertEqual(out["status"], "rejected")

    def test_missing_backend_exits_3_with_hint(self):
        with tempfile.TemporaryDirectory() as d:
            for mod in ("xgboost", "sklearn"):
                Path(d, f"{mod}.py").write_text(f"raise ImportError('{mod} hidden for this test')\n", encoding="utf-8")
            gaussians(Path(d, "x.csv"), n=40)
            config(Path(d, "c.json"))
            env = dict(os.environ, PYTHONPATH=d, PYTHONDONTWRITEBYTECODE="1")
            code, out, _ = run("--data", Path(d, "x.csv"), "--config", Path(d, "c.json"), "--out-dir", Path(d, "o"),
                               "--negative-weights", "drop", env=env)
        if not HAS_NUMPY:
            self.assertEqual(code, 3)
            return
        self.assertEqual(code, 3)
        self.assertEqual(out["status"], "missing-dependency")
        self.assertIn("pip install", out["install"])

    def test_negative_weight_warning_names_the_distorted_density(self):
        """REVIEW-CODE-WARN, without a BDT backend (only the bdt-backend CI job installs xgboost and scikit-learn): the
        warning text for each policy. drop learns the positive-weight density, abs-train-signed-eval the |w| density;
        reject and runs without negative weights get none."""
        sys.path.insert(0, str(SCRIPT.parent))
        try:
            spec = importlib.util.spec_from_file_location("train_bdt_under_test", SCRIPT)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        finally:
            sys.path.remove(str(SCRIPT.parent))
        for policy, density in (("drop", "positive-weight density"), ("abs-train-signed-eval", "|w| density")):
            with self.subTest(policy=policy):
                text = mod.negative_weight_warning(policy, 7)
                self.assertIn("training density is distorted", text)
                self.assertIn(density, text)
                self.assertIn("7 negative-weight", text)
                self.assertIn("signed-weight or resampled training", text)
                self.assertIn('ml-analysis-weights.md, "Negative weights", options 3 and 4', text)
                self.assertIsNone(mod.negative_weight_warning(policy, 0))
        self.assertIsNone(mod.negative_weight_warning("reject", 0))

    def test_no_pickle_in_the_script(self):
        text = SCRIPT.read_text(encoding="utf-8")
        for word in ("import pickle", "joblib", "pickle.load", "pickle.dump"):
            self.assertNotIn(word, text)


class Backend:
    """Mixed into one TestCase per backend."""
    backend = "xgboost"

    def fit(self, d, n=4000, neg=None, **over):
        gaussians(Path(d, "x.csv"), n=n, **over.pop("data", {}))
        config(Path(d, "c.json"), backend=self.backend, **over)
        return run("--data", Path(d, "x.csv"), "--config", Path(d, "c.json"), "--out-dir", Path(d, "out"),
                   "--negative-weights", neg or "drop")

    def test_empty_validation_part_is_rejected_before_training(self):
        """SYNTHETIC, 16 events in 3 runs keyed by run, as in an L3 eval run: validation_fraction 0.01 leaves the
        validation parts empty. Before, every grid point scored NaN and the run crashed writing its summary (exit 1,
        no JSON, fold models left behind); now it is refused with the counts and no model is trained."""
        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.fit(d, n=16, event_number="run", folds=2, validation_fraction=0.01)
            self.assertEqual(code, 2, err)
            self.assertEqual(out["status"], "rejected")
            self.assertIn("no fold has a validation part", out["error"])
            self.assertFalse(list(Path(d, "out").glob("model_fold*")))

    def test_one_empty_validation_part_still_trains(self):
        """SYNTHETIC, runs 7, 8, 9 keyed by run with 3 folds (run mod 3): validation_fraction 0.67 sends only run 8
        to validation (sha256 0.666; runs 7 and 9 hash to 0.944 and 0.679), so fold 2's validation part is empty and
        folds 0 and 1 choose the hyperparameters. This trains, as before #153 (which refused it). Fold 0 trains on 20
        events, so scikit-learn needs a leaf size below its default of 20 to split at all."""
        hp = {"max_depth": [2, 3], "learning_rate": [0.2], "n_estimators": [60]}
        if self.backend == "sklearn":
            hp["min_child_weight"] = [5]
        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.fit(d, n=60, event_number="run", folds=3, validation_fraction=0.67, hyperparameters=hp)
            self.assertEqual(code, 0, (out, err))
            self.assertEqual(len(list(Path(d, "out").glob("model_fold*"))), 3 if self.backend == "xgboost" else 0)

    def test_auc_of_two_gaussians(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.fit(d)
            self.assertEqual(code, 0, (out, err))
            self.assertEqual(out["status"], "ok")
            self.assertEqual(out["status_label"], "unvalidated")
            auc = out["metrics"]["test"]["auc_weighted"]
            self.assertAlmostEqual(auc, phi(2.0 / math.sqrt(2)), delta=0.015)
            self.assertIn(out["hyperparameters"]["selected"]["max_depth"], (2, 3))
            self.assertEqual(out["hyperparameters"]["selected_on"], "validation folds")
            ot = out["overtraining"]
            self.assertIn("train_test_distance", ot)
            self.assertNotIn("p_value", json.dumps(ot))
            for wp in out["working_points"]:
                self.assertIn(wp["target_signal_efficiency"], (0.5, 0.9))

    def test_folds_disjoint_and_pass_the_split_check(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = self.fit(d, n=600)
            self.assertEqual(code, 0)
            manifest = json.loads(Path(d, "out", "fold_manifest.json").read_text())
            folds = [set(manifest[f"fold{k}"]) for k in range(3)]
            self.assertEqual(sum(len(f) for f in folds), 600)
            self.assertEqual(len(set().union(*folds)), 600)
            p = subprocess.run([sys.executable, "-B", str(SPLIT_CHECK), str(Path(d, "out", "fold_manifest.json")),
                                "--json", "--strict"], capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout)
            # each event is scored by a model that did not see it
            for row in csv.DictReader(open(Path(d, "out", "scores.csv"), encoding="utf-8")):
                self.assertNotIn(row["id"], manifest_train_ids(manifest, int(row["fold"])))

    def test_fixed_seed_gives_byte_identical_scores(self):
        blobs = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as d:
                code, _, _ = self.fit(d, n=800)
                self.assertEqual(code, 0)
                blobs.append(Path(d, "out", "scores.csv").read_bytes())
        self.assertEqual(blobs[0], blobs[1])

    def test_abs_train_signed_eval_keeps_the_signed_yield(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.fit(d, n=1200, neg="abs-train-signed-eval", data={"negative_fraction": 0.2})
            self.assertEqual(code, 0, (out, err))
            rows = list(csv.DictReader(open(Path(d, "x.csv"), encoding="utf-8")))
            for cls, name in ((1, "signal"), (0, "background")):
                signed = sum(float(r["weight"]) for r in rows if int(r["label"]) == cls)
                self.assertAlmostEqual(out["weights"]["evaluated_weight_sum"][name], signed, delta=1e-9)
            self.assertGreater(out["weights"]["negative_fraction"], 0.1)
            self.assertLess(out["weights"]["negative_sum"], 0)
            self.assertEqual(out["weights"]["training_weights"], "absolute values of the physical weights")

    def test_drop_and_abs_warn_that_the_training_density_is_distorted(self):
        """REVIEW-CODE-WARN: drop trains on the positive-weight density and abs-train-signed-eval on the |w| density,
        not the signed one; with negative weights present the run output warns and points to ml-analysis-weights.md,
        "Negative weights", options 3 and 4. Without negative weights there is nothing to warn about."""
        for policy, density in (("drop", "positive-weight density"), ("abs-train-signed-eval", "|w| density")):
            with self.subTest(policy=policy), tempfile.TemporaryDirectory() as d:
                code, out, err = self.fit(d, n=600, neg=policy, data={"negative_fraction": 0.2})
                self.assertEqual(code, 0, (out, err))
                hits = [w for w in out["warnings"] if "training density is distorted" in w]
                self.assertEqual(len(hits), 1, out["warnings"])
                self.assertIn(density, hits[0])
                self.assertIn("options 3 and 4", hits[0])
            with self.subTest(policy=policy, negatives=False), tempfile.TemporaryDirectory() as d:
                code, out, err = self.fit(d, n=600, neg=policy)
                self.assertEqual(code, 0, (out, err))
                self.assertFalse([w for w in out["warnings"] if "training density" in w], out["warnings"])

    def test_reject_with_negative_weights_exits_3(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = self.fit(d, n=200, neg="reject", data={"negative_fraction": 0.2})
        self.assertEqual(code, 3)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("negative", out["reason"])

    def test_run_summary_is_accepted_by_the_ml_artifact_writer(self):
        with tempfile.TemporaryDirectory() as d:
            code, _, _ = self.fit(d, n=600)
            self.assertEqual(code, 0)
            o = Path(d, "out")
            rep = subprocess.run([sys.executable, "-B", str(SPLIT_CHECK), str(o / "fold_manifest.json"), "--json"],
                                 capture_output=True, text=True, timeout=600)
            (o / "split_report.json").write_text(rep.stdout, encoding="utf-8")
            p = subprocess.run([sys.executable, "-B", str(WRITER), "--run-summary", str(o / "run_summary.json"),
                                "--split-report", str(o / "split_report.json"), "--output-semantics", "score",
                                "--status", "synthetic", "--out", str(o / "ml_artifact.json")],
                               capture_output=True, text=True, timeout=600)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            summary = json.loads((o / "run_summary.json").read_text())
            self.assertTrue(summary["split_manifest_sha256"])
            self.assertTrue(summary["model_hash"].startswith("sha256:"))
            self.assertEqual(summary["features"], ["x0", "x1"])
            self.assertIn("seed", json.dumps(summary["environment"]))
            names = {p.suffix for p in o.iterdir()}
            self.assertFalse(names & {".pkl", ".pickle", ".joblib"})
            # the run folder kept in artifacts_dir passes the folder check: the artifact names every file in it
            doc = json.loads((o / "ml_artifact.json").read_text())
            self.assertEqual(sorted(x["ref"] for x in doc["outputs"] if x["kind"].startswith("checkpoint")),
                             sorted(summary.get("models") or []))
            d_check = subprocess.run([sys.executable, "-B", str(PLUGIN / "contracts" / "validate.py"), str(o)],
                                     capture_output=True, text=True, timeout=600)
            self.assertEqual(d_check.returncode, 0, d_check.stdout + d_check.stderr)


class TrainingWeightScale:
    """Defect A1: a constant factor on all weights must not change a classifier. Mixed into one TestCase per backend."""

    def test_a_constant_factor_on_the_weights_changes_nothing(self):
        for spread in (False, True):
            reference = None
            for factor in (1.0, 1e-8, 1e-4, 1e3):
                with self.subTest(spread=spread, factor=factor), tempfile.TemporaryDirectory() as d:
                    events = shifted_gaussians(n=3000, seed=4, spread=spread)
                    events["w"] = events["w"] * factor
                    code, out, folder = train(d, events, backend=self.backend, early_stopping_rounds=5, hyperparameters={
                        "max_depth": [2, 3], "learning_rate": [0.1], "n_estimators": [40]})
                    self.assertEqual(code, 0, out)
                    got = (out["hyperparameters"]["selected"], [float(r["score"]) for r in read_scores(folder)])
                    reference = reference or got
                    self.assertEqual(got[0], reference[0])
                    self.assertLess(max(abs(a - b) for a, b in zip(got[1], reference[1])), 1e-6)

    def test_small_weights_reach_the_analytic_auc(self):
        """AUC of two unit Gaussians at distance sqrt(1.36): Phi(sqrt(1.36) / sqrt 2) = 0.795."""
        for factor in (1e-4, 1e-8):
            with self.subTest(factor=factor), tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, shifted_gaussians(signal=factor, background=factor), backend=self.backend)
                self.assertEqual(code, 0, out)
                self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], TOY_AUC, delta=0.015)

    @unittest.skipUnless(HAS_SKL, "optional package scikit-learn (sklearn) not installed (extra `bdt`)")
    def test_small_weights_agree_with_scikit_learn_called_directly(self):
        """Independent implementation: HistGradientBoostingClassifier on the same folds with unit weights, and
        scikit-learn's own AUC, against the tool with all weights at 1e-4 and at 1e-8."""
        import numpy as np
        from sklearn.ensemble import HistGradientBoostingClassifier
        from sklearn.metrics import roc_auc_score
        events = shifted_gaussians()
        x = np.column_stack([events[f"f{i}"] for i in range(4)])
        y, fold = events["label"], events["evt"] % 2
        direct = np.empty(len(y))
        for k in (0, 1):
            est = HistGradientBoostingClassifier(max_depth=3, learning_rate=0.1, max_iter=60, early_stopping=False,
                                                 random_state=0).fit(x[fold != k], y[fold != k])
            direct[fold == k] = est.predict_proba(x[fold == k])[:, 1]
        for factor in (1e-4, 1e-8):
            with self.subTest(factor=factor), tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, {**events, "w": events["w"] * factor}, backend=self.backend)
                self.assertEqual(code, 0, out)
                self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], roc_auc_score(y, direct), delta=0.01)

    def test_failed_names_the_files_of_an_earlier_run(self):
        """All files of the patterns that the module declares; scores.csv and the models are always among the patterns."""
        load_tool()  # makes the parts of the script importable
        from bdt_records import RESULT_FILES
        self.assertLessEqual({"scores.csv", "model_fold*"}, set(RESULT_FILES))
        events = shifted_gaussians(n=600)
        with tempfile.TemporaryDirectory() as d:
            code, out, folder = train(d, events, backend=self.backend)
            self.assertEqual(code, 0, out)
            earlier = sorted(p.name for p in folder.iterdir() if any(p.match(pattern) for pattern in RESULT_FILES))
            self.assertIn("scores.csv", earlier)
            events.update({f"f{j}": 0 * events[f"f{j}"] for j in range(4)})
            for name, files in ((folder.name, earlier), ("fresh", [])):
                code, out, _ = train(d, events, name=name, backend=self.backend)
                self.assertEqual((code, out["files_of_an_earlier_run"]), (1, files))
                self.assertEqual("scores.csv" in out["reason"], bool(files))

    def test_constant_features_fail_and_leave_no_summary(self):
        """No split is possible: status failed, exit 1, and the summary of an earlier run in the folder is gone."""
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            events = shifted_gaussians(n=1000)
            code, out, folder = train(d, events, backend=self.backend)
            self.assertEqual(code, 0, out)
            self.assertTrue((folder / "run_summary.json").exists())
            events.update({f"f{i}": np.ones(1000) for i in range(4)})
            code, out, folder = train(d, events, backend=self.backend)
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assertEqual(out["folds_without_a_split"], [0, 1])
            self.assertIn("fold 0, 1", out["reason"])
            self.assertFalse((folder / "run_summary.json").exists())

    def test_one_fold_without_a_split_is_named(self):
        """Every training event of fold 0 has the same features; the other fold model learns."""
        with tempfile.TemporaryDirectory() as d:
            events = shifted_gaussians(n=2000)
            for i in range(4):
                events[f"f{i}"][events["evt"] % 2 == 1] = 1.0
            code, out, _ = train(d, events, backend=self.backend)
            self.assertEqual((code, out["status"]), (1, "failed"))
            self.assertEqual(out["folds_without_a_split"], [0])

    def test_the_factor_is_recorded_after_class_balancing(self):
        """The recorded factor is the mean |w| of the training rows, here recomputed from the input; with equal-sum it
        is taken after the class factors, which keep the total, so it is the same number."""
        import numpy as np
        events = shifted_gaussians(n=2000, signal=0.02, background=3.0, spread=True)
        for over in ({}, {"class_balancing": "equal-sum"}, {"training_weight_scale": "none"}):
            with self.subTest(**over), tempfile.TemporaryDirectory() as d:
                code, out, folder = train(d, events, backend=self.backend, **over)
                self.assertEqual(code, 0, out)
                weights = json.loads((folder / "run_summary.json").read_text())["weights"]
                scale = weights["training"]["scale"]
                self.assertEqual(scale, out["weights"]["training_weight_scale"])
                self.assertEqual(scale["option"], over.get("training_weight_scale", "mean-one"))
                held = np.array([int(hashlib.sha256(f"validation:{e}".encode()).hexdigest()[:16], 16) / 2.0 ** 64 < 0.2
                                 for e in events["evt"].tolist()])
                for k, factor in enumerate(scale["factor_per_fold"]):
                    mean = events["w"][(events["evt"] % 2 != k) & ~held].mean()
                    self.assertAlmostEqual(factor / (1.0 if scale["option"] == "none" else mean), 1.0, delta=1e-12)

    def test_the_factors_follow_the_policy_for_negative_weights(self):
        """The class factors and then the mean are those of the rows that train, recomputed here from the input: the
        positive weights with drop, |w| of every row with abs-train-signed-eval."""
        import numpy as np
        events = shifted_gaussians(n=2000, signal=0.02, background=3.0, spread=True)
        events["w"] = np.where(np.arange(2000) % 5 == 0, -4 * events["w"], events["w"])
        held = np.array([int(hashlib.sha256(f"validation:{e}".encode()).hexdigest()[:16], 16) / 2.0 ** 64 < 0.2
                         for e in events["evt"].tolist()])
        size, signal = np.abs(events["w"]), events["label"] == 1
        for policy, used in (("drop", events["w"] >= 0), ("abs-train-signed-eval", np.ones(2000, bool))):
            for balancing in ("none", "equal-sum"):
                with self.subTest(policy=policy, balancing=balancing), tempfile.TemporaryDirectory() as d:
                    code, out, _ = train(d, events, policy=policy, backend=self.backend, class_balancing=balancing)
                    self.assertEqual(code, 0, out)
                    for k in (0, 1):
                        rows = (events["evt"] % 2 != k) & ~held & used
                        weights = size.copy()
                        if balancing == "equal-sum":
                            half = size[rows].sum() / 2
                            want = {"signal": half / size[rows & signal].sum(), "background": half / size[rows & ~signal].sum()}
                            got = out["weights"]["class_factors_per_fold"][k]
                            for name in want:
                                self.assertAlmostEqual(got[name] / want[name], 1.0, delta=1e-12)
                            weights = np.where(signal, want["signal"], want["background"]) * size
                        factor = out["weights"]["training_weight_scale"]["factor_per_fold"][k]
                        self.assertAlmostEqual(factor / weights[rows].mean(), 1.0, delta=1e-12)

    def test_the_fold_weights_must_have_a_positive_mean(self):
        import numpy as np
        with tempfile.TemporaryDirectory() as d:
            events = shifted_gaussians(n=600)
            events["w"] = np.where(events["evt"] % 2 == 1, 0.0, 1.0)
            code, out, _ = train(d, events, backend=self.backend)
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("positive and finite", out["error"])
            code, out, _ = train(d, events, backend=self.backend, training_weight_scale="sum-one")
            self.assertEqual(code, 2)


class ClassBalancing:
    """class_balancing equal-sum, mixed into one TestCase per backend."""

    def test_equal_sum_trains_a_rare_class(self):
        """Signal weights 1e-4 of the background's: with equal sums the AUC is the analytic one, and the reported yields
        are still the physical ones."""
        with tempfile.TemporaryDirectory() as d:
            events = shifted_gaussians(signal=1e-4)
            code, out, folder = train(d, events, backend=self.backend, class_balancing="equal-sum")
            self.assertEqual(code, 0, out)
            self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], TOY_AUC, delta=0.015)
            self.assertAlmostEqual(out["weights"]["evaluated_weight_sum"]["signal"],
                                   1e-4 * int(events["label"].sum()), delta=1e-9)
            weights = json.loads((folder / "run_summary.json").read_text())["weights"]
            self.assertEqual(weights["class_balancing"], "equal-sum")
            factors = weights["training"]["class_factors_per_fold"]
            self.assertEqual(len(factors), 2)
            for f in factors:  # equal sums S/2 each: the ratio of the factors is the inverse ratio of the class sums
                self.assertAlmostEqual(f["signal"] / f["background"] / 1e4, 1.0, delta=0.1)

    def test_equal_sum_makes_the_ratio_of_the_class_weights_irrelevant(self):
        """The class factors undo a factor on one class, in the training and in the early-stopping weights, so the scores
        and the number of trees stay the same."""
        got = []
        for signal in (1.0, 1e-4):
            with tempfile.TemporaryDirectory() as d:
                code, out, folder = train(d, shifted_gaussians(n=3000, signal=signal), backend=self.backend,
                                          class_balancing="equal-sum", early_stopping_rounds=5, hyperparameters={
                                              "max_depth": [3], "learning_rate": [0.3], "n_estimators": [100]})
                self.assertEqual(code, 0, out)
                got.append((out["rounds_per_fold"], [float(r["score"]) for r in read_scores(folder)]))
        self.assertEqual(got[0][0], got[1][0])
        self.assertLess(max(got[0][0]), 100)  # early stopping did act
        self.assertLess(max(abs(a - b) for a, b in zip(got[0][1], got[1][1])), 1e-6)

    def test_the_default_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, folder = train(d, shifted_gaussians(n=600), backend=self.backend)
            self.assertEqual(code, 0, out)
            weights = json.loads((folder / "run_summary.json").read_text())["weights"]
            self.assertEqual(weights["class_balancing"], "none")
            self.assertIsNone(weights["training"]["class_factors_per_fold"])
            self.assertIn("class_balancing", out["defaults_used"])

    def test_equal_sum_refuses_a_class_without_weight_and_other_bad_input(self):
        with tempfile.TemporaryDirectory() as d:
            events = shifted_gaussians(n=600, signal=0.0)
            code, out, _ = train(d, events, backend=self.backend, class_balancing="equal-sum")
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("positive sum", out["error"])
            code, out, _ = train(d, events, backend=self.backend, class_balancing="balanced")
            self.assertEqual(code, 2)
            code, out, _ = train(d, events, backend=self.backend, class_balancing="equal-sum", task="regression",
                                 objective="rmse")
            self.assertEqual(code, 2)
            self.assertIn("classifier only", out["error"])


def manifest_train_ids(manifest, fold):
    return {i for k in range(len([x for x in manifest if x.startswith("fold")])) if k != fold
            for i in manifest[f"fold{k}"]} - set(manifest[f"fold{fold}"])


def load_tool():
    spec = importlib.util.spec_from_file_location("train_bdt_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def brute_force_z(scores, labels):
    """Largest Asimov significance over every distinct threshold, unit weights, counting each time from scratch."""
    best = 0.0
    for cut in set(scores):
        s = sum(1 for v, y in zip(scores, labels) if v >= cut and y == 1)
        b = sum(1 for v, y in zip(scores, labels) if v >= cut and y == 0)
        if s and b:
            best = max(best, math.sqrt(2 * ((s + b) * math.log((s + b) / b) - s)))
    return best


def weak_orderings(n):
    """Every assignment of n rows to score levels 0..m-1 with no level empty."""
    return (r for r in itertools.product(range(n), repeat=n) if set(r) == set(range(max(r) + 1)))


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class AsimovCut(unittest.TestCase):
    """Defect A2: a cut cannot separate events with equal scores, so the row order must not matter."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool()

    def z(self, scores, labels):
        import numpy as np
        return self.tool.best_asimov(np, np.array(scores, float), np.array(labels, float), np.ones(len(scores)), 1.0)

    def test_every_small_sample_equals_the_brute_force_maximum(self):
        """Finite domain, unit weights: every weak ordering and labelling of up to 5 rows in any row order, and for 6 and
        7 rows every tie pattern and label sequence in descending score order."""
        cases = 0
        for n in range(1, 8):
            if n <= 5:
                patterns = weak_orderings(n)
            else:  # a new score level starts, or not, at each row after the first
                patterns = ([-sum(steps[:i]) for i in range(n)] for steps in itertools.product((0, 1), repeat=n - 1))
            for scores in patterns:
                for labels in itertools.product((0, 1), repeat=n):
                    want = brute_force_z(scores, labels)
                    got = self.z(scores, labels)
                    if abs(got - want) > 1e-12 * max(want, 1.0):
                        self.fail(f"scores {scores}, labels {labels}: {got} instead of {want}")
                    cases += 1
        # ordered Bell numbers 1, 3, 13, 75, 541 times 2^n, then 2^(n-1) 2^n
        self.assertEqual(cases, 1 * 2 + 3 * 4 + 13 * 8 + 75 * 16 + 541 * 32 + 32 * 64 + 64 * 128)

    def test_all_scores_tied_gives_the_closed_form(self):
        """One cut only, s = b = 10,000: Z = sqrt(2 (20000 ln 2 - 10000)) = 87.90, whichever class comes first."""
        n = 10000
        for labels in ([1] * n + [0] * n, [0] * n + [1] * n, [0, 1] * n):
            self.assertAlmostEqual(self.z([0.5] * (2 * n), labels), 87.90, delta=0.005)

    def test_permuted_rows_give_the_same_significance(self):
        """Fixed scores with ties and weights spread over two orders of magnitude: 50 row orders, one exact answer."""
        import numpy as np
        rng = np.random.default_rng(3)
        n = 400
        y = (rng.random(n) < 0.5).astype(float)
        s, w = np.round(rng.normal(y, 1.0), 1), 10 ** rng.uniform(-2, 0, n)
        orders = [np.arange(n), np.argsort(-y, kind="stable")] + [rng.permutation(n) for _ in range(48)]
        self.assertEqual(len({self.tool.best_asimov(np, s[o], y[o], w[o], 1.0) for o in orders}), 1)

    def test_the_cut_is_reported_and_does_not_depend_on_the_row_order(self):
        """Scores 3, 2, 2, 1: the cut at 2 keeps s = 2 and b = 1 + 3, with background n_eff (1 + 3)^2 / (1 + 9) = 1.6."""
        import numpy as np
        s, y = np.array([3.0, 2, 2, 2, 1, 1]), np.array([1.0, 1, 0, 0, 0, 1])
        w = np.array([4.0, 4, 1, 3, 90, 1])
        for order in itertools.permutations(range(6)):
            o = list(order)
            cut = self.tool.best_asimov_cut(np, s[o], y[o], w[o], 0.5)
            self.assertEqual({k: cut[k] for k in ("score_cut", "signal", "background")},
                             {"score_cut": 2.0, "signal": 4.0, "background": 2.0})
            self.assertAlmostEqual(cut["background_n_eff"], 1.6, delta=1e-12)
            self.assertAlmostEqual(cut["z"], math.sqrt(2 * (6 * math.log(3) - 4)), delta=1e-12)

    def test_a_minimum_background_n_eff_leaves_cuts_out(self):
        """One signal event at the top: each lower cut adds background only, so the best allowed cut is the highest."""
        import numpy as np
        s, y = np.array([3.0, 3, 2, 2, 1, 1]), np.array([1.0, 0, 0, 0, 0, 0])
        for floor, cut_value, n_background in ((None, 3.0, 1.0), (2, 2.0, 3.0), (5, 1.0, 5.0), (6, None, None)):
            with self.subTest(floor=floor):
                cut = self.tool.best_asimov_cut(np, s, y, np.ones(6), 1.0, floor)
                self.assertEqual((cut["score_cut"], cut["background_n_eff"]), (cut_value, n_background))
                self.assertEqual(cut["z"] > 0, cut_value is not None)


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
class MeanOneWeights(unittest.TestCase):
    def test_equal_weights_become_exactly_one(self):
        """For 1,200 pairs of weight and number of rows. A plain mean misses 1 in the last bit for many of them, which the
        control counts."""
        import numpy as np
        tool, plain = load_tool(), 0
        rng = np.random.default_rng(0)
        for size, n in zip(10 ** rng.uniform(-12, 6, 1200), rng.integers(3, 5000, 1200)):
            w = np.full(n, size)
            weights, factor = tool.mean_one_weights(np, w, np.arange(n) % 3 > 0)
            self.assertTrue((weights == 1.0).all(), (size, n))
            self.assertAlmostEqual(factor / size, 1.0, delta=1e-15)
            plain += int((w / w.mean() != 1.0).any())
        self.assertGreater(plain, 100)

    def test_the_mean_is_that_of_the_training_rows(self):
        import numpy as np
        weights, factor = load_tool().mean_one_weights(np, np.array([1.0, 3.0, 8.0, 0.0]), np.array([1, 1, 0, 0], bool))
        self.assertEqual((weights.tolist(), factor), ([0.5, 1.5, 4.0, 0.0], 2.0))


class EventKeys(unittest.TestCase):
    """Folds and keys without a backend: event_keys(columns, configuration, rows) gives keys, a record and the folds."""

    @classmethod
    def setUpClass(cls):
        cls.tool = load_tool() if HAS_NUMPY else None

    def setUp(self):
        if self.tool is None:
            self.skipTest("numpy is not installed")

    def folds(self, values, k, column="e"):
        keys, _, folds = self.tool.event_keys({column: values}, {"event_number": column, "folds": k}, len(values))
        return keys, folds

    def test_folds_around_two_to_the_53_are_exact(self):
        """Finite domain: 4,096 consecutive event numbers around 2^53 and 2^63 as integers and as text, K = 2 to 7. The
        expected fold is counted up from the first one, so no large number is divided here."""
        for start, first in ((2 ** 53 - 2048, {k: pow(2, 53, k) - 2048 for k in range(2, 8)}),
                             (2 ** 63 - 2048, {k: pow(2, 63, k) - 2048 for k in range(2, 8)})):
            numbers = [start + i for i in range(4096)]
            for k in range(2, 8):
                want = [(first[k] + i) % k for i in range(4096)]
                for values in (numbers, [str(v) for v in numbers]):
                    with self.subTest(start=start, k=k, stored=type(values[0]).__name__):
                        wrong = sum(a != b for a, b in zip(self.folds(values, k)[1], want, strict=True))
                        self.assertEqual(wrong, 0, "events in a wrong fold")

    def test_small_integer_keys_keep_their_folds_and_keys(self):
        """Below 2^53 nothing changes: event number mod K, and the key is the number as written."""
        values = [0, 1, 7, 1000, 2 ** 53 - 1, -5]
        for stored in (values, [str(v) for v in values]):
            keys, folds = self.folds(stored, 3)
            self.assertEqual((keys, folds), ([str(v) for v in values], [v % 3 for v in values]))

    def test_composite_integer_keys_keep_their_hash(self):
        """The documented rule, sha256 of the JSON list of the columns' text, recomputed here."""
        run, event = [1, 1, 2, 300], [5, 6, 5, 2 ** 53 + 1]
        cfg = {"event_number": ["run", "event"], "folds": 5}
        keys, _, folds = self.tool.event_keys({"run": run, "event": event}, cfg, 4)
        want = [json.dumps([str(a), str(b)]) for a, b in zip(run, event)]
        self.assertEqual(keys, want)
        self.assertEqual(folds, [int(hashlib.sha256(k.encode()).hexdigest()[:16], 16) % 5 for k in want])

    def test_the_record_names_the_columns_in_hash_order_with_their_forms(self):
        cfg = {"event_number": ["run", "event"], "folds": 5}
        how = self.tool.event_keys({"event": [1, 2], "run": ["007", "8"]}, cfg, 2)[1]
        self.assertEqual(how, {"method": "sha256(event key) mod 5", "key_columns": ["run", "event"],
                               "key_forms": {"run": "text", "event": "integer"}})

    def test_the_form_of_a_column(self):
        for values, keys, form in (([1, 2], ["1", "2"], "integer"), ([1.0, 2.0], ["1", "2"], "integer"),
                                   (["1.0", " 2 "], ["1", "2"], "integer"), ([-0.0, 3.0], ["0", "3"], "integer"),
                                   (["-0.0", "-3"], ["0", "-3"], "integer"), (["007", "7"], ["007", "7"], "text"),
                                   (["007.0", "8"], ["007", "8"], "text"), (["Run1", "run1"], ["Run1", "run1"], "text"),
                                   ([1.5, 2.0], ["1.5", "2"], "text"), (["+5", "6"], ["+5", "6"], "text"),
                                   ([2.0 ** 53, 1.0], [str(2 ** 53), "1"], "text"), (["1e3"], ["1e3"], "text"),
                                   ([True, False], ["True", "False"], "text"), (["", "1"], ["", "1"], "text")):
            with self.subTest(values=values):
                self.assertEqual(self.tool.key_column(values), (keys, form))

    def test_the_choice_between_number_and_hash_stays(self):
        for values, method in (([3, 4], "event number mod 2"), (["007", "8"], "event number mod 2"),
                               (["1e3", "5"], "event number mod 2"), ([1.5, 2.0], "sha256(event key) mod 2"),
                               (["a", "1"], "sha256(event key) mod 2"), (["inf", "1"], "sha256(event key) mod 2")):
            with self.subTest(values=values):
                self.assertEqual(self.tool.event_keys({"e": values}, {"event_number": "e", "folds": 2}, 2)[1]["method"],
                                 method)


class KeyFiles:
    """The same events with keys stored in different ways, end to end; mixed into one TestCase per backend."""

    def test_the_stored_form_of_the_keys_does_not_matter(self):
        import numpy as np
        events = shifted_gaussians(n=1200)
        for keys in ("evt", ["run", "evt"]):
            reference = None
            for stored in ("int64", "float64", "text"):
                for fmt in ("npz", "csv"):
                    with self.subTest(keys=keys, stored=stored, fmt=fmt), tempfile.TemporaryDirectory() as d:
                        cast = (lambda v: v.astype(str)) if stored == "text" else (lambda v: v.astype(stored))
                        cols = {**events, "evt": cast(events["evt"]), "run": cast(1 + np.arange(1200) // 100)}
                        code, out, folder = train(d, cols, backend=self.backend, fmt=fmt, event_number=keys, folds=3,
                                                  early_stopping_rounds=5)
                        self.assertEqual(code, 0, out)
                        manifest = json.loads((folder / "fold_manifest.json").read_text())
                        got = (manifest, (folder / "scores.csv").read_text())
                        reference = reference or got
                        self.assertTrue(got == reference, "folds, keys or scores differ from those of integer keys")
                        self.assertEqual(set(out["folds"].get("key_forms", {}).values()), {"integer"})

    def test_a_key_column_of_another_length_is_refused(self):
        import numpy as np
        for rows in (590, 610):
            for keys in ("evt", ["run", "evt"]):
                with self.subTest(rows=rows, keys=keys), tempfile.TemporaryDirectory() as d:
                    events = {**shifted_gaussians(n=600), "run": np.ones(600, int), "evt": np.arange(rows)}
                    code, out, _ = train(d, events, backend=self.backend, event_number=keys)
                    self.assertEqual((code, out["status"]), (2, "rejected"))
                    self.assertIn(f"has {rows} rows", out["error"])

    def test_a_scalar_key_column_is_refused(self):
        """A .npz array without rows (one number stored for the whole file) names no event."""
        import numpy as np
        for column, keys in (("evt", "evt"), ("evt", ["run", "evt"]), ("run", ["run", "evt"])):
            with self.subTest(column=column, keys=keys), tempfile.TemporaryDirectory() as d:
                events = {**shifted_gaussians(n=600), "run": np.ones(600, int), "evt": np.arange(600)}
                events[column] = np.array(5)
                code, out, _ = train(d, events, backend=self.backend, event_number=keys)
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn(f"event-number column {column!r} is a single value", out["error"])

    def test_large_event_numbers_fill_every_fold(self):
        """Event numbers from 2^53 on: with K = 2 and 4 half of the folds were empty and the input was refused."""
        import numpy as np
        for k in (2, 3, 4):
            with self.subTest(folds=k), tempfile.TemporaryDirectory() as d:
                events = shifted_gaussians(n=1200)
                events["evt"] = 2 ** 53 + np.arange(1200)
                code, out, folder = train(d, events, backend=self.backend, folds=k)
                self.assertEqual(code, 0, out)
                self.assertEqual([int(r["fold"]) for r in read_scores(folder)], [(pow(2, 53, k) + i) % k for i in range(1200)])


@unittest.skipUnless(HAS_XGB, "optional package xgboost not installed (extra `bdt`)")
class AsimovSelection(unittest.TestCase):
    GRID = {"max_depth": [1, 3], "learning_rate": [0.1], "n_estimators": [3, 100]}

    def sample(self, n=40000, signal_first=False):
        """SYNTHETIC: a shift of (0.8, 0.48) and signal weights 0.01, in random order or with the signal rows first."""
        import numpy as np
        g = np.random.default_rng(5)
        y = (g.random(n) < 0.5).astype(int)
        x = g.normal(size=(n, 4))
        x[:, 0] += 0.8 * y
        x[:, 1] += 0.48 * y
        order = np.argsort(-y, kind="stable") if signal_first else np.arange(n)
        return {"label": y[order], "w": np.where(y == 1, 0.01, 1.0)[order], "evt": (np.arange(n) * 7919 % 1000003)[order],
                **{f"f{i}": x[order, i] for i in range(4)}}

    def test_the_row_order_does_not_change_the_selected_model(self):
        got = []
        for signal_first in (True, False):
            with tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, self.sample(signal_first=signal_first), objective="asimov", hyperparameters=self.GRID)
                self.assertEqual(code, 0, out)
                got.append((out["hyperparameters"]["selected"], out["metrics"]["test"]["asimov_z_best_cut"]))
        self.assertEqual(got[0][0], got[1][0])
        self.assertAlmostEqual(got[0][1] / got[1][1], 1.0, delta=0.05)

    def test_the_cut_and_a_thin_background_are_reported(self):
        """The recorded cut reproduces s, b and n_eff from scores.csv. With few background events above it the run warns;
        asimov_min_background_neff keeps the cut above that number."""
        for floor in (None, 50):
            with self.subTest(floor=floor), tempfile.TemporaryDirectory() as d:
                over = {} if floor is None else {"asimov_min_background_neff": floor}
                code, out, folder = train(d, self.sample(n=4000), objective="asimov", asimov_scale=2.0, hyperparameters={
                    "max_depth": [3], "learning_rate": [0.3], "n_estimators": [100]}, **over)
                self.assertEqual(code, 0, out)
                cut = out["metrics"]["test"]["asimov_best_cut"]
                above = [r for r in read_scores(folder) if float(r["score"]) >= cut["score_cut"]]
                w = {c: [float(r["weight"]) for r in above if r["label"] == c] for c in "01"}
                self.assertAlmostEqual(cut["signal"], 2 * math.fsum(w["1"]), delta=1e-9)
                self.assertAlmostEqual(cut["background"], 2 * math.fsum(w["0"]), delta=1e-9)
                self.assertAlmostEqual(cut["background_n_eff"], len(w["0"]), delta=1e-6)
                self.assertEqual(cut["min_background_n_eff"], floor)
                thin = [t for t in out["warnings"] if "effective entries" in t]
                self.assertEqual(len(thin), int(cut["background_n_eff"] < 10))
                if floor:
                    self.assertGreaterEqual(cut["background_n_eff"], floor)

    def test_the_minimum_background_n_eff_acts_in_the_selection(self):
        """One grid point, so the same models. A validation part holds about 200 background events: a floor of 150 leaves
        only loose cuts and a lower objective, and a floor above 200 leaves none, so the objective is 0 and the run says so."""
        objective = []
        for over in ({}, {"asimov_min_background_neff": 150}, {"asimov_min_background_neff": 1000}):
            with tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, self.sample(n=4000), objective="asimov", hyperparameters={
                    "max_depth": [3], "learning_rate": [0.3], "n_estimators": [100]}, **over)
                self.assertEqual(code, 0, out)
                objective.append(out["hyperparameters"]["mean_objective"])
        self.assertLess(objective[1], objective[0])
        self.assertGreater(objective[1], 0)
        self.assertEqual(objective[2], 0)
        self.assertEqual(len([t for t in out["warnings"] if "without a comparison" in t]), 1, out["warnings"])

    def test_warnings_of_the_cut(self):
        tool = load_tool()
        cut = {"score_cut": 0.9, "background_n_eff": 9.9}
        self.assertEqual(len(tool.asimov_warnings(cut, [1.0, 2.0], None)), 1)
        self.assertEqual(tool.asimov_warnings({**cut, "background_n_eff": 10.0}, [1.0, 0.0], None), [])
        self.assertEqual(len(tool.asimov_warnings({"score_cut": None, "background_n_eff": None}, [0.0, 0.0], 50)), 2)

    def test_bad_minimum_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            events = self.sample(n=200)
            for over in ({"asimov_min_background_neff": 0}, {"asimov_min_background_neff": "10"},
                         {"asimov_min_background_neff": 10, "objective": "auc"}):
                with self.subTest(**over):
                    code, out, _ = train(d, events, **{"objective": "asimov", **over})
                    self.assertEqual((code, out["status"]), (2, "rejected"))


def light_class(out):
    return [t for t in out["warnings"] if "lighter class" in t]


@unittest.skipUnless(HAS_XGB, "optional package xgboost not installed (extra `bdt`)")
class XgboostBackend(Backend, KeyFiles, TrainingWeightScale, ClassBalancing, unittest.TestCase):
    backend = "xgboost"

    def test_a_starved_class_warns_or_fails_and_equal_sum_cures_it(self):
        for ratio in (1e-4, 1e-5):
            with self.subTest(ratio=ratio), tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, shifted_gaussians(signal=ratio))
                if code:
                    self.assertEqual((code, out["status"]), (1, "failed"))
                else:
                    self.assertEqual(len(light_class(out)), 1, out["warnings"])
                    self.assertIn("class_balancing: equal-sum", light_class(out)[0])
                code, out, _ = train(d, shifted_gaussians(signal=ratio), class_balancing="equal-sum")
                self.assertEqual(code, 0, out)
                self.assertEqual(light_class(out), [])
                self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], TOY_AUC, delta=0.015)

    def test_the_warning_limit_follows_min_child_weight(self):
        """About 4,000 signal events per fold at weight 2 r: the sum is about 16 for r = 2e-3, above 10 x 1 and below
        10 x 5."""
        for floor, count in ((1, 0), (5, 1)):
            with self.subTest(min_child_weight=floor), tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, shifted_gaussians(signal=2e-3), hyperparameters={
                    "max_depth": [3], "learning_rate": [0.1], "n_estimators": [20], "min_child_weight": [floor]})
                self.assertEqual(code, 0, out)
                self.assertEqual(len(light_class(out)), count, out["warnings"])

    def test_the_warning_uses_the_selected_point(self):
        """The first grid point, min_child_weight 50, would need a class sum of 500; the selected one, 1, needs 10. Each
        class has about 240."""
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = train(d, shifted_gaussians(n=1200), hyperparameters={
                "max_depth": [3], "learning_rate": [0.1], "n_estimators": [20], "min_child_weight": [50, 1]})
            self.assertEqual(code, 0, out)
            self.assertEqual(out["hyperparameters"]["selected"]["min_child_weight"], 1)
            self.assertEqual(light_class(out), [])

    def test_negative_control_unscaled_weights_still_starve(self):
        """training_weight_scale none is the old behaviour: no split at 1e-4 (now failed instead of ok), and at 1e-3 a
        degraded AUC or no split."""
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = train(d, shifted_gaussians(signal=1e-4, background=1e-4), training_weight_scale="none")
            self.assertEqual((code, out["status"]), (1, "failed"))
            code, out, _ = train(d, shifted_gaussians(signal=1e-3, background=1e-3), training_weight_scale="none")
            if code:
                self.assertEqual((code, out["status"]), (1, "failed"))
            else:
                self.assertLess(out["metrics"]["test"]["auc_weighted"], TOY_AUC - 0.05)

    def test_integer_weights_equal_duplicated_events(self):
        """weight 2 on every other event equals that event written twice (same event number, same fold): for weights as
        they are, and for normalized ones when no parameter refers to their absolute size."""
        for scale, hp in (("none", {}), ("mean-one", {"reg_lambda": [0], "min_child_weight": [0]})):
            with self.subTest(training_weight_scale=scale), tempfile.TemporaryDirectory() as d:
                rows = gaussians(Path(d, "w.csv"), n=600, weight=lambda i, rng: 2.0 if i % 2 == 0 else 1.0)
                dup = []
                for r in rows:
                    dup.append(dict(r, weight=1.0))
                    if r["weight"] == 2.0:
                        dup.append(dict(r, weight=1.0, id=100000 + r["id"]))
                with open(Path(d, "d.csv"), "w", newline="", encoding="utf-8") as fh:
                    wr = csv.DictWriter(fh, fieldnames=["id", "event", "run", "label", "weight", "x0", "x1"])
                    wr.writeheader()
                    wr.writerows(dup)
                config(Path(d, "c.json"), backend="xgboost", tree_method="exact", early_stopping_rounds=0,
                       training_weight_scale=scale, hyperparameters={
                           "max_depth": [2], "learning_rate": [0.3], "n_estimators": [20], **hp})
                scores = []
                for data in ("w.csv", "d.csv"):
                    code, out, err = run("--data", Path(d, data), "--config", Path(d, "c.json"), "--out-dir",
                                         Path(d, data + ".out"), "--negative-weights", "reject")
                    self.assertEqual(code, 0, (out, err))
                    scores.append({r["id"]: float(r["score"]) for r in
                                   csv.DictReader(open(Path(d, data + ".out", "scores.csv"), encoding="utf-8"))})
                for key, value in scores[0].items():
                    self.assertAlmostEqual(scores[1][key], value, delta=1e-6)

    def test_importance_and_json_models(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = self.fit(d, n=600)
            self.assertEqual(code, 0)
            imp = out["importance"]
            for kind in ("gain", "cover", "tree_shap_mean_abs"):
                self.assertIn(kind, imp)
            self.assertGreater(imp["tree_shap_mean_abs"]["x0"], imp["tree_shap_mean_abs"]["x1"])
            models = sorted(p.name for p in Path(d, "out").glob("model_fold*"))
            self.assertEqual(models, ["model_fold0.json", "model_fold1.json", "model_fold2.json"])


@unittest.skipUnless(HAS_SKL, "optional package scikit-learn (sklearn) not installed (extra `bdt`)")
class SklearnBackend(Backend, KeyFiles, TrainingWeightScale, ClassBalancing, unittest.TestCase):
    backend = "sklearn"

    def test_a_light_class_needs_no_help(self):
        for ratio in (1e-4, 1e-5):
            with self.subTest(ratio=ratio), tempfile.TemporaryDirectory() as d:
                code, out, _ = train(d, shifted_gaussians(signal=ratio), backend="sklearn")
                self.assertEqual(code, 0, out)
                self.assertEqual(light_class(out), [])
                self.assertAlmostEqual(out["metrics"]["test"]["auc_weighted"], TOY_AUC, delta=0.015)

    def test_negative_control_unscaled_weights_starve_later(self):
        with tempfile.TemporaryDirectory() as d:
            code, out, _ = train(d, shifted_gaussians(signal=1e-4, background=1e-4), backend="sklearn",
                                 training_weight_scale="none")
            self.assertEqual(code, 0, out)
            code, out, _ = train(d, shifted_gaussians(signal=1e-8, background=1e-8), backend="sklearn",
                                 training_weight_scale="none")
            self.assertEqual((code, out["status"]), (1, "failed"))

    def test_a_fold_smaller_than_the_leaf_size_fails(self):
        """The set-up of test_one_empty_validation_part_still_trains with the default leaf size of 20 rows: the 20
        training events of fold 0 cannot be split. Before, the run ended with status ok."""
        with tempfile.TemporaryDirectory() as d:
            code, out, err = self.fit(d, n=60, event_number="run", folds=3, validation_fraction=0.67)
            self.assertEqual((code, out["status"]), (1, "failed"), err)
            self.assertIn(0, out["folds_without_a_split"])


if __name__ == "__main__":
    unittest.main()
