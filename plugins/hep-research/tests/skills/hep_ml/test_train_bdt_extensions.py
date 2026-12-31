"""ML3 extensions: a regression objective (train_bdt.py task regression with the ml-artifact regression checks), a
mass-sculpting report (Jensen-Shannon distance between the background mass shapes that pass and fail a cut), export
(export_bdt.py: xgboost save_model JSON <-> UBJSON; ONNX and TMVA SaveXGBoost only when their packages are installed,
else exit 3 with a hint), and external scores (TMVA or LightGBM score files) through the leakage, domain and
calibration checks of assets/inference.py and the writer. Backend tests skip without xgboost or scikit-learn; the
external-score tests need numpy only. All data are SYNTHETIC."""
import base64
import contextlib
import csv
import hashlib
import importlib.util
import io
import itertools
import json
import random
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SC = PLUGIN / "skills" / "hep-ml" / "scripts"
TRAIN, EXPORT, WRITER = SC / "train_bdt.py", SC / "export_bdt.py", SC / "write_ml_artifact.py"
INFER = PLUGIN / "skills" / "hep-ml" / "assets" / "inference.py"
HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_XGB = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
HAS_SKL = HAS_NUMPY and importlib.util.find_spec("sklearn") is not None
HAS_ONNX = importlib.util.find_spec("onnxmltools") is not None
HAS_ROOT = importlib.util.find_spec("ROOT") is not None


def run(script, *args):
    p = subprocess.run([sys.executable, "-B", str(script), *map(str, args)], capture_output=True, text=True,
                       timeout=900)
    out = json.loads(p.stdout) if p.stdout.strip().startswith("{") else p.stdout
    return p.returncode, out, p.stderr


def write_rows(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        wr = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)


def regression_data(path, n=3000, seed=2):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        x0, x1 = rng.uniform(1, 5), rng.gauss(0, 1)
        rows.append({"id": i, "event": 500 + i, "weight": 1.0, "x0": x0, "x1": x1,
                     "energy": 2.0 * x0 + 1.0 + rng.gauss(0, 0.1)})
    write_rows(path, rows, ["id", "event", "weight", "x0", "x1", "energy"])


def sculpting_data(path, correlated, n=4000, seed=3):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        y = i % 2
        x0 = rng.gauss(2.0 if y else 0.0, 1.0)
        mass = 100 + (8.0 * x0 if correlated else 0.0) + rng.gauss(0, 5)
        rows.append({"id": i, "event": 900 + i, "label": y, "weight": 1.0, "x0": x0, "x1": rng.gauss(0, 1),
                     "mass": mass})
    write_rows(path, rows, ["id", "event", "label", "weight", "x0", "x1", "mass"])


def cfg_file(path, backend, **over):
    cfg = {"features": ["x0", "x1"], "label": "label", "weight": "weight", "id": "id", "event_number": "event",
           "folds": 3, "backend": backend, "seed": 5, "n_threads": 1,
           "hyperparameters": {"max_depth": [3], "learning_rate": [0.2], "n_estimators": [80]}, "objective": "auc"}
    cfg.update(over)
    Path(path).write_text(json.dumps(cfg), encoding="utf-8")


class Regression(unittest.TestCase):
    def check(self, backend):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            regression_data(d / "ev.csv")
            cfg_file(d / "c.json", backend, task="regression", label="energy", objective="rmse")
            code, out, err = run(TRAIN, "--data", d / "ev.csv", "--config", d / "c.json", "--negative-weights",
                                 "reject", "--out-dir", d / "run")
            self.assertEqual(code, 0, (out, err))
            t = out["metrics"]["test"]
            self.assertLess(t["rmse"], 0.3)
            self.assertLess(abs(t["mean_bias"]), 0.05)
            summary = json.loads((d / "run" / "run_summary.json").read_text())
            self.assertEqual(summary["task"], "regression")
            rv = summary["regression_validation"]
            for key in ("response_vs_truth", "response_vs_reco", "closure_alt_spectrum", "outlier_fraction"):
                self.assertIn(key, rv)
            self.assertEqual(rv["closure_alt_spectrum"]["status"], "not-run")
            for row in rv["response_vs_truth"]:
                self.assertAlmostEqual(row["response"], 1.0, delta=0.05)
            self.assertNotIn("working_points", {k for k in out if out.get(k)})
            code, art, err = run(WRITER, "--run-summary", d / "run" / "run_summary.json", "--out", d / "a.json",
                                 "--output-semantics", "regression-value", "--status", "synthetic")
            self.assertEqual(code, 0, (art, err))
            self.assertIn("regression_validation", json.loads((d / "a.json").read_text())["extension"])

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
    def test_xgboost_regression(self):
        self.check("xgboost")

    @unittest.skipUnless(HAS_SKL, "scikit-learn (sklearn) is not installed (optional extra bdt)")
    def test_sklearn_regression(self):
        self.check("sklearn")

    def test_regression_needs_the_rmse_objective(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            regression_data(d / "ev.csv", n=50)
            cfg_file(d / "c.json", "xgboost", task="regression", label="energy", objective="auc")
            code, out, _ = run(TRAIN, "--data", d / "ev.csv", "--config", d / "c.json", "--negative-weights",
                               "reject", "--out-dir", d / "run")
            self.assertEqual(code, 2)
            self.assertIn("rmse", out["error"])


@unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
class MassSculpting(unittest.TestCase):
    def js(self, correlated):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            sculpting_data(d / "ev.csv", correlated, n=8000)
            cfg_file(d / "c.json", "xgboost", mass_column="mass", working_point_efficiencies=[0.9], mass_bins=10)
            code, out, err = run(TRAIN, "--data", d / "ev.csv", "--config", d / "c.json", "--negative-weights",
                                 "reject", "--out-dir", d / "run")
            self.assertEqual(code, 0, (out, err))
            ms = out["mass_sculpting"]
            self.assertEqual(ms["mass_column"], "mass")
            return ms["working_points"][0]["js_distance"]

    def test_correlated_mass_is_sculpted_and_uncorrelated_is_not(self):
        # Without sculpting the distance is finite-sample noise: JS^2 ~ (bins - 1) / (8 ln 2) (1/N_pass + 1/N_fail),
        # about 0.05 here (10 bins, about 900 passing and 3100 failing background events); 0.1 is twice that.
        self.assertGreater(self.js(True), 0.4)
        self.assertLess(self.js(False), 0.1)


class Export(unittest.TestCase):
    @unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
    def test_json_to_ubj_round_trip_predicts_the_same(self):
        import numpy as np
        import xgboost as xgb
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            x = np.random.default_rng(1).normal(size=(200, 2))
            y = (x[:, 0] > 0).astype(float)
            b = xgb.train({"objective": "binary:logistic", "max_depth": 2, "seed": 1}, xgb.DMatrix(x, label=y), 10)
            b.save_model(str(d / "m.json"))
            code, out, err = run(EXPORT, d / "m.json", "--to", "ubj", "--out", d / "m.ubj")
            self.assertEqual(code, 0, (out, err))
            b2 = xgb.Booster()
            b2.load_model(str(d / "m.ubj"))
            self.assertTrue(np.array_equal(b.predict(xgb.DMatrix(x)), b2.predict(xgb.DMatrix(x))))
            self.assertEqual(out["sha256"], hashlib.sha256((d / "m.ubj").read_bytes()).hexdigest())

    @unittest.skipIf(HAS_ONNX, "onnxmltools is installed: the missing-dependency path is not reachable")
    def test_onnx_without_onnxmltools_exits_3_with_a_hint(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "m.json").write_text("{}", encoding="utf-8")
            code, out, _ = run(EXPORT, Path(d, "m.json"), "--to", "onnx", "--n-features", "2", "--out",
                               Path(d, "m.onnx"))
            self.assertEqual(code, 3)
            self.assertEqual(out["status"], "missing-dependency")
            self.assertIn("pip install", out["install"])

    @unittest.skipIf(HAS_ROOT, "ROOT is importable here: the missing-dependency path is not reachable")
    def test_tmva_without_root_exits_3_with_a_hint(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "m.json").write_text("{}", encoding="utf-8")
            code, out, _ = run(EXPORT, Path(d, "m.json"), "--to", "tmva", "--n-features", "2", "--out",
                               Path(d, "m.root"))
            self.assertEqual(code, 3)
            self.assertIn("ROOT", out["install"])

    def test_bad_input(self):
        code, out, _ = run(EXPORT, "/nonexistent/m.json", "--to", "ubj", "--out", "/tmp/never.ubj")
        self.assertEqual(code, 2)
        self.assertEqual(out["status"], "rejected")


def noisy_events(path, n=900, seed=11):
    """Classes that overlap strongly: a boosted model is best after a few rounds and then learns the noise."""
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        label = i % 2
        rows.append({"id": f"e{i}", "event": i, "label": label, "weight": rng.uniform(0.5, 1.5), "x0": rng.gauss(0.7 * label, 1),
                     "x1": rng.gauss(0, 1)})
    write_rows(path, rows, ["id", "event", "label", "weight", "x0", "x1"])


STAND_INS = {
    "onnxmltools/__init__.py": """import os
class _Written:
    def __init__(self, booster): self.booster = booster
    def SerializeToString(self): return bytes(self.booster.save_raw("json"))
def convert_xgboost(booster, initial_types): return _Written(booster)
""",
    "onnxmltools/convert/__init__.py": "", "onnxmltools/convert/common/__init__.py": "",
    "onnxmltools/convert/common/data_types.py": "class FloatTensorType:\n    def __init__(self, shape): pass\n",
    "onnx.py": "",
    "ROOT.py": """class TMVA:
    class Experimental:
        @staticmethod
        def SaveXGBoost(model, key, path, num_inputs): model.get_booster().save_model(path + ".json"); open(path, "w").close()
"""}


@unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
class ExportedRounds(unittest.TestCase):
    """Early stopping leaves rounds after the best one in the model file; no score of the run uses them."""
    TOLERANCE = 1e-6  # probabilities in single precision

    @classmethod
    def setUpClass(cls):
        holder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(holder.cleanup)
        cls.folder = Path(holder.name)
        spec = importlib.util.spec_from_file_location("export_bdt", EXPORT)
        cls.program = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.program)
        noisy_events(cls.folder / "events.csv")
        for name, patience in (("stopped", 10), ("whole", 0)):
            cfg_file(cls.folder / f"{name}.json", "xgboost", early_stopping_rounds=patience)
            code, out, err = run(TRAIN, "--data", cls.folder / "events.csv", "--config", cls.folder / f"{name}.json", "--negative-weights",
                                 "reject", "--out-dir", cls.folder / name)
            if code:
                raise AssertionError((out, err))

    def export(self, model, to="json", *more, code=0, env=None):
        """(output, exported file) of one call."""
        target = Path(tempfile.mkdtemp(dir=self.folder)) / f"export.{to}"
        arguments = [str(model), "--to", to, "--out", str(target), *more]
        if env is None:  # in this process: many calls
            with contextlib.redirect_stdout(io.StringIO()) as stdout, contextlib.redirect_stderr(io.StringIO()) as stderr:
                found = self.program.main(arguments)
            stdout, stderr = stdout.getvalue(), stderr.getvalue()
        else:
            p = subprocess.run([sys.executable, "-B", str(EXPORT), *arguments], capture_output=True, text=True, timeout=300, env=env)
            found, stdout, stderr = p.returncode, p.stdout, p.stderr
        self.assertEqual(found, code, stdout + stderr)
        self.assertEqual(target.exists(), code == 0)
        return json.loads(stdout), target

    def fold(self, name, k):
        """Features and scores of the events of one test fold, from the table and scores.csv."""
        import numpy as np
        with open(self.folder / "events.csv", newline="") as events, open(self.folder / name / "scores.csv", newline="") as scores:
            pairs = [(a, b) for a, b in zip(csv.DictReader(events), csv.DictReader(scores), strict=True) if b["fold"] == str(k)]
        self.assertTrue(all(a["id"] == b["id"] for a, b in pairs))
        return np.array([[float(a["x0"]), float(a["x1"])] for a, _ in pairs]), np.array([float(b["score"]) for _, b in pairs])

    @staticmethod
    def default_prediction(path, x, names=("x0", "x1")):
        """What a program gets that knows nothing about best_iteration."""
        import xgboost as xgb
        return xgb.Booster(model_file=str(path)).predict(xgb.DMatrix(x, feature_names=list(names) if names else None))

    def test_a_stopped_run_is_exported_with_the_trees_of_its_scores(self):
        import xgboost as xgb
        used = json.loads((self.folder / "stopped" / "run_summary.json").read_text())["rounds_per_fold"]
        for k, rounds in enumerate(used):
            source = self.folder / "stopped" / f"model_fold{k}.json"
            x, scores = self.fold("stopped", k)
            for to in ("json", "ubj"):
                _, path = self.export(source, to)
                self.assertLess(abs(self.default_prediction(path, x) - scores).max(), self.TOLERANCE, (k, to))
                self.assertEqual(xgb.Booster(model_file=str(path)).num_boosted_rounds(), rounds)
            # negative control: the model file with all its rounds, as it was exported before
            self.assertGreater(abs(self.default_prediction(source, x) - scores).max(), 1e-3)

    def test_the_output_gives_the_number_of_rounds(self):
        import xgboost as xgb
        for name in ("stopped", "whole"):
            used = json.loads((self.folder / name / "run_summary.json").read_text())["rounds_per_fold"]
            for k, rounds in enumerate(used):
                source = self.folder / name / f"model_fold{k}.json"
                out, _ = self.export(source)
                self.assertEqual((out["rounds"]["exported"], out["rounds"]["in_file"]),
                                 (rounds, xgb.Booster(model_file=str(source)).num_boosted_rounds()))
                self.assertIn("early stopping" if name == "stopped" else "all rounds", out["rounds"]["basis"])

    def test_a_run_without_early_stopping_is_exported_whole(self):
        import xgboost as xgb
        for k in range(3):
            source = self.folder / "whole" / f"model_fold{k}.json"
            x, scores = self.fold("whole", k)
            for to in ("json", "ubj"):
                _, path = self.export(source, to)
                self.assertLess(abs(self.default_prediction(path, x) - scores).max(), self.TOLERANCE)
                xgb.Booster(model_file=str(source)).save_model(str(self.folder / f"direct.{to}"))
                self.assertEqual(path.read_bytes(), (self.folder / f"direct.{to}").read_bytes())

    def test_every_best_round_against_a_model_trained_for_that_long(self):
        """All 12 possible best rounds and all 30 possible inputs. Boosting adds one tree after the other, so the model of the first n
        rounds is the model that a training of n rounds gives."""
        import numpy as np
        import xgboost as xgb
        grid = np.array([[a, b] for a in range(6) for b in range(5)], dtype=float)
        rng = np.random.default_rng(3)
        x = grid[rng.integers(0, 30, 400)]
        table = xgb.DMatrix(x, label=(x[:, 0] + rng.normal(0, 3, 400) > 2.5).astype(float))
        settings = {"objective": "binary:logistic", "max_depth": 3, "eta": 0.4, "seed": 1, "nthread": 1}
        booster = xgb.train(settings, table, 12)
        answers = []
        for best in range(12):
            booster.set_attr(best_iteration=str(best))
            booster.save_model(str(self.folder / "marked.json"))
            expected = xgb.train(settings, table, best + 1).predict(xgb.DMatrix(grid))
            _, path = self.export(self.folder / "marked.json")
            self.assertLess(abs(self.default_prediction(path, grid, None) - expected).max(), self.TOLERANCE, best)
            answers.append(expected)
        self.assertGreater(min(abs(a - b).max() for a, b in zip(answers, answers[1:])), 1e-3)  # each round changes the answer

    def test_against_the_scikit_learn_interface_of_xgboost(self):
        """XGBClassifier and XGBRegressor read best_iteration themselves."""
        import numpy as np
        import xgboost as xgb
        if not HAS_SKL:
            self.skipTest("sklearn is not installed")
        rng = np.random.default_rng(8)
        x = rng.normal(size=(900, 3))
        noise = rng.normal(0, 2, 900)
        cases = [(xgb.XGBClassifier, (x[:, 0] + noise > 0).astype(int), {}), (xgb.XGBClassifier, (x[:, 0] + noise > 0).astype(int), {"num_parallel_tree": 3, "subsample": 0.7}),
                 (xgb.XGBClassifier, np.digitize(x[:, 0] + noise, [-1, 1]), {}), (xgb.XGBRegressor, x[:, 0] + noise, {})]
        for number, (kind, y, more) in enumerate(cases):
            model = kind(n_estimators=80, learning_rate=0.4, max_depth=4, early_stopping_rounds=5, n_jobs=1, random_state=2, **more)
            model.fit(x[:500], y[:500], eval_set=[(x[500:700], y[500:700])], verbose=False)
            source = self.folder / f"interface{number}.json"
            model.save_model(str(source))
            expected = model.predict_proba(x[700:]) if hasattr(model, "predict_proba") else model.predict(x[700:])
            expected = expected[:, 1] if expected.ndim == 2 and expected.shape[1] == 2 else expected
            _, path = self.export(source)
            self.assertLess(abs(self.default_prediction(path, x[700:], None) - expected).max(), self.TOLERANCE, number)
            self.assertGreater(abs(self.default_prediction(source, x[700:], None) - expected).max(), 1e-3)

    def test_an_export_exported_again_is_unchanged(self):
        _, once = self.export(self.folder / "stopped" / "model_fold0.json")
        out, twice = self.export(once)
        self.assertEqual(once.read_bytes(), twice.read_bytes())
        self.assertEqual(out["rounds"]["exported"], out["rounds"]["in_file"])

    def test_the_converters_get_the_shortened_model(self):
        """Stand-ins for onnxmltools and ROOT write down the model that they are given. They do not test the packages."""
        import os

        import xgboost as xgb
        for name, text in STAND_INS.items():
            (self.folder / "stand_ins" / name).parent.mkdir(parents=True, exist_ok=True)
            (self.folder / "stand_ins" / name).write_text(text)
        env = {**os.environ, "PYTHONPATH": str(self.folder / "stand_ins")}
        for run_name in ("stopped", "whole"):
            used = json.loads((self.folder / run_name / "run_summary.json").read_text())["rounds_per_fold"]
            x, scores = self.fold(run_name, 1)
            for to in ("onnx", "tmva"):
                _, path = self.export(self.folder / run_name / "model_fold1.json", to, "--n-features", "2", env=env)
                given = path if to == "onnx" else Path(f"{path}.json")
                booster = xgb.Booster()
                booster.load_model(bytearray(given.read_bytes()))
                self.assertEqual(booster.num_boosted_rounds(), used[1], (run_name, to))
                self.assertLess(abs(booster.predict(xgb.DMatrix(x, feature_names=["x0", "x1"])) - scores).max(), self.TOLERANCE)

    @unittest.skipUnless(HAS_ONNX and importlib.util.find_spec("onnxruntime"), "onnxmltools or onnxruntime is not installed")
    def test_onnx_file_gives_the_scores_of_the_run(self):
        import numpy as np
        import onnxruntime
        import xgboost as xgb
        booster = xgb.Booster(model_file=str(self.folder / "stopped" / "model_fold0.json"))
        booster.feature_names = None  # onnxmltools wants names f0, f1
        booster.save_model(str(self.folder / "unnamed.json"))
        _, path = self.export(self.folder / "unnamed.json", "onnx", "--n-features", "2")
        x, scores = self.fold("stopped", 0)
        session = onnxruntime.InferenceSession(str(path))
        found = np.asarray(session.run(None, {session.get_inputs()[0].name: x.astype(np.float32)})[1])
        self.assertLess(abs(found[:, 1] - scores).max(), 1e-5)

    @unittest.skipUnless(HAS_ROOT, "ROOT with TMVA is not installed")
    def test_tmva_file_gives_the_scores_of_the_run(self):
        import numpy as np
        import ROOT
        _, path = self.export(self.folder / "stopped" / "model_fold0.json", "tmva", "--n-features", "2")
        x, scores = self.fold("stopped", 0)
        found = np.array([ROOT.TMVA.Experimental.RBDT("bdt", str(path)).Compute(ROOT.std.vector("float")(row))[0] for row in x[:50].tolist()])
        self.assertLess(abs(found - scores[:50]).max(), 1e-5)

    def test_a_linear_model_is_exported_whole(self):
        import numpy as np
        import xgboost as xgb
        x = np.random.default_rng(5).normal(size=(300, 2))
        table = xgb.DMatrix(x, label=(x[:, 0] > 0).astype(float))
        booster = xgb.train({"booster": "gblinear", "objective": "binary:logistic", "nthread": 1, "verbosity": 0}, table, 4)
        booster.set_attr(best_iteration="1")
        booster.save_model(str(self.folder / "linear.json"))
        out, path = self.export(self.folder / "linear.json")
        self.assertIn("linear", out["rounds"]["basis"])
        np.testing.assert_array_equal(self.default_prediction(path, x, None), booster.predict(table))

    def test_a_best_round_that_does_not_fit_is_refused(self):
        import xgboost as xgb
        booster = xgb.Booster(model_file=str(self.folder / "whole" / "model_fold0.json"))
        for best in ("80", "-1", "4.0", "none", ""):
            booster.set_attr(best_iteration=best)
            booster.save_model(str(self.folder / "odd.json"))
            out, _ = self.export(self.folder / "odd.json", code=2)
            self.assertIn("best_iteration", out["error"])


@unittest.skipUnless(HAS_NUMPY, "numpy is not installed")
@unittest.skipUnless(HAS_XGB, "xgboost is not installed (optional extra bdt)")
class FaultsOfReleasedTrainers(unittest.TestCase):
    """Faults of train_bdt.py up to release 0.99.2 that gave status ok and other scores without a message. Every test goes through
    the command line and holds: a run is refused, or its scores are those of the values that the files and the configuration name."""

    def setUp(self):
        import numpy as np
        self.np, top = np, tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.folder, self.runs = Path(top.name), 0

    def events(self, features, seed=0):
        """A label, and features that show it, as doubles."""
        rng = self.np.random.default_rng(seed)
        label = rng.integers(0, 2, 600)
        return label, 0.5 * label[:, None] + rng.normal(size=(600, features))

    def train(self, sample, names, **config):
        """(exit code, stdout, test scores, fold of each event, folder)"""
        self.runs += 1
        out = self.folder / f"run{self.runs}"
        (self.folder / "c.json").write_text(json.dumps({
            "features": names, "label": "label", "weight": "w", "event_number": "event", "folds": 2, "backend": "xgboost", "objective": "auc",
            "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [12]}, **config}))
        code, said, err = run(TRAIN, "--data", sample, "--config", self.folder / "c.json", "--negative-weights", "reject", "--status", "synthetic", "--out-dir", out)
        if code:
            return code, said, None, None, out
        with open(out / "scores.csv", newline="") as handle:
            rows = list(csv.DictReader(handle))
        return code, said, self.np.array([float(r.get("score") or r["prediction"]) for r in rows]), self.np.array([int(r["fold"]) for r in rows]), out

    def by_xgboost(self, out, fold, matrix, missing=float("nan")):
        """The scores that XGBoost itself gives with the saved model of each test fold."""
        import xgboost
        score = self.np.zeros(len(fold))
        for k in sorted(set(fold.tolist())):
            booster = xgboost.Booster(model_file=str(out / f"model_fold{k}.json"))
            score[fold == k] = booster.predict(xgboost.DMatrix(matrix[fold == k], missing=missing, feature_names=booster.feature_names))
        return score

    def table(self, name, label, columns):
        np = self.np
        np.savez(self.folder / name, label=label, w=np.ones(len(label)), event=np.arange(len(label)), **columns)
        return self.folder / name

    # a marker that single precision cannot hold

    def test_every_marker_with_one_decimal(self):
        """Exhaustive: 0.1 to 9.9, of both signs, each the marker of its own feature, in a single and in a double column. The scores are those that
        XGBoost gives with the saved models for NaN in the same places, and those of a run on a table with NaN there."""
        np = self.np
        markers = [sign * k / 10 for k in range(1, 100) for sign in (1, -1)]
        names = [f"f{j}" for j in range(len(markers))]
        label, x = self.events(len(markers))
        x += 20.0 * np.where(np.arange(600) % 2, 1, -1)[:, None]  # no other value is near a marker
        gone = np.random.default_rng(1).random(x.shape) < 0.3 * (1 + label[:, None]) / 2
        empty = np.where(gone, np.nan, x).astype("f4")
        code, said, expected, *_ = self.train(self.table("nan.npz", label, dict(zip(names, empty.T))), names)
        self.assertEqual(code, 0, said)
        for kind in ("f4", "f8"):
            columns = {f: np.where(gone[:, j], markers[j], x[:, j].astype("f4").astype("f8")).astype(kind) for j, f in enumerate(names)}
            code, said, score, fold, out = self.train(self.table(f"{kind}.npz", label, columns), names, missing_values=dict(zip(names, markers)))
            self.assertEqual(code, 0, said)
            np.testing.assert_allclose(score, self.by_xgboost(out, fold, empty), rtol=0, atol=1e-6, err_msg=kind)
            self.assertEqual(score.tolist(), expected.tolist(), kind)
            if kind == "f4":  # negative control: the markers as numbers, as before the fix, are seen
                _, _, numbers, *_ = self.train(self.folder / "f4.npz", names)
                self.assertGreater(np.abs(numbers - expected).max(), 0.01)

    def test_markers_against_the_missing_argument_of_xgboost(self):
        """Third party: DMatrix(missing=...) with the marker as the column holds it. A value next to the marker is a value."""
        np = self.np
        for marker in (-999.1, 999.1, -99.9, 0.1):
            label, x = self.events(3, seed=2)
            x = x.astype("f4")
            x[np.random.default_rng(3).random(x.shape) < 0.3] = marker
            x[::50, 0] = np.nextafter(np.float32(marker), np.float32(0))
            code, said, score, fold, out = self.train(self.table("m.npz", label, {f"f{j}": x[:, j] for j in range(3)}), ["f0", "f1", "f2"],
                                                      missing_values={f"f{j}": marker for j in range(3)})
            self.assertEqual(code, 0, said)
            np.testing.assert_allclose(score, self.by_xgboost(out, fold, x, float(np.float32(marker))), rtol=0, atol=1e-6, err_msg=str(marker))
            self.assertTrue(any(repr(marker) in w and "precision" in w for w in said["warnings"]), said["warnings"])

    def test_the_precision_of_the_column_does_not_matter(self):
        """Invariant: the same single-precision values and marker, stored in single or in double precision."""
        np = self.np
        label, x = self.events(2, seed=4)
        gone = np.random.default_rng(5).random(600) < 0.3
        for marker in (-999.1, 999.1):
            found = {}
            for kind in ("f4", "f8"):
                column = np.where(gone, marker, x[:, 0].astype("f4").astype("f8")).astype(kind)
                code, said, score, *_ = self.train(self.table("p.npz", label, {"f0": column, "f1": x[:, 1]}), ["f0", "f1"], missing_values={"f0": marker})
                self.assertEqual(code, 0, said)
                found[kind] = score.tolist()
            self.assertEqual(found["f4"], found["f8"], marker)

    # columns of a .npz file that hold the last events only

    def test_columns_that_lack_events_are_refused(self):
        """Label, weight and event number of the last 300 of 600 events: before, they stood beside the features of the first 300."""
        np = self.np
        label, x = self.events(1, seed=6)
        rest = {"label": label[300:], "w": np.ones(300), "event": np.arange(300, 600)}
        np.savez(self.folder / "short.npz", f0=x[:, 0], **rest)
        np.savez(self.folder / "even.npz", f0=x[300:, 0], **rest)
        code, said, *_, out = self.train(self.folder / "short.npz", ["f0"])
        self.assertEqual(code, 2, said)
        self.assertIn("column 'f0' has 600 rows, the label column 300", said["error"])
        self.assertFalse((out / "scores.csv").exists())
        self.assertEqual(self.train(self.folder / "even.npz", ["f0"])[0], 0)

    # missing_values that is no map

    def test_missing_values_of_every_other_kind_is_refused(self):
        """Exhaustive over the kinds of JSON values: only a map names the feature of a marker. An empty list or text declares none."""
        label, x = self.events(2)
        x[::3, 0] = -999
        sample = self.table("m.npz", label, {"f0": x[:, 0], "f1": x[:, 1]})
        for value in ([-999], [["f0", -999]], [{"f0": -999}], ["f0"], "f0", "-999", -999, 0, 1.5, True, False):
            with self.subTest(missing_values=value):
                code, said, *_ , out = self.train(sample, ["f0", "f1"], missing_values=value)
                self.assertEqual(code, 2, said)
                self.assertIn("missing_values", said["error"])
                self.assertFalse((out / "scores.csv").exists())
        self.assertEqual(self.train(sample, ["f0", "f1"], missing_values={"f0": -999})[0], 0)

    def test_no_run_scores_a_listed_marker_as_a_number(self):
        """Third party: a run with status ok has the scores that XGBoost gives with missing=marker."""
        np = self.np
        for marker in (-999.0, 999.0):
            label, x = self.events(2, seed=5)
            x = x.astype("f4")
            x[np.random.default_rng(6).random(x.shape) < 0.3] = marker
            sample = self.table("m.npz", label, {"f0": x[:, 0], "f1": x[:, 1]})
            for value in ({"f0": marker, "f1": marker}, [marker], [["f0", marker], ["f1", marker]], str(marker)):
                with self.subTest(missing_values=value):
                    code, said, score, fold, out = self.train(sample, ["f0", "f1"], missing_values=value)
                    self.assertEqual(code, 0 if isinstance(value, dict) else code, said)
                    if code == 0:
                        np.testing.assert_allclose(score, self.by_xgboost(out, fold, x, marker), rtol=0, atol=1e-6)
                        right = score
            _, _, score, *_ = self.train(sample, ["f0", "f1"])  # negative control: the marker as a number, as before the fix, is seen
            self.assertGreater(np.abs(score - right).max(), 0.01)

    def test_the_number_that_marks_a_missing_value_does_not_matter(self):
        """Invariant: another marker in the table and in the configuration changes no score, in every form that a run accepts."""
        np = self.np
        label, x = self.events(2, seed=9)
        gone = np.random.default_rng(10).random(600) < 0.3
        for form in (lambda m: {"f0": m}, lambda m: [m], lambda m: [["f0", m]]):
            found = []
            for marker in (-999.0, 999.0):
                sample = self.table("m.npz", label, {"f0": np.where(gone, marker, x[:, 0]), "f1": x[:, 1]})
                code, _, score, *_ = self.train(sample, ["f0", "f1"], missing_values=form(marker))
                found.append(score.tolist() if code == 0 else code)
            with self.subTest(form=form(0)):
                self.assertEqual(found[0], found[1])

    # events without a class, and a signal class that is written in several ways

    def labelled(self, name, labels, x):
        """A CSV table with these label texts."""
        with open(self.folder / name, "w", newline="") as handle:
            rows = csv.writer(handle)
            rows.writerow(["f0", "label", "w", "event"])
            rows.writerows((repr(value), text, 1.0, i) for i, (value, text) in enumerate(zip(x.tolist(), labels)))
        return self.folder / name

    def classes(self, out):
        """The class of each event, as the run stored it."""
        with open(out / "scores.csv", newline="") as handle:
            return self.np.array([float(row["label"]) for row in csv.DictReader(handle)])

    def sample(self, seed):
        """(truth, feature, events of which a fault takes the signal)"""
        rng = self.np.random.default_rng(seed)
        truth = rng.integers(0, 2, 600)
        return truth, 1.5 * truth + rng.normal(size=600), (truth == 1) & (rng.random(600) < 0.3)

    def test_an_empty_label_of_every_form_is_refused(self):
        """Exhaustive over the forms that an event without a class has in a table, for both classes as signal: such an event belongs to neither."""
        np = self.np
        truth, x, lost = self.sample(20)
        tables = [self.labelled(f"form{k}.csv", np.where(lost, text, truth.astype("U4")).tolist(), x) for k, text in enumerate(("", "  ", "nan", "NaN", "NAN", "+nan", "-nan"))]
        tables.append(self.table("form.npz", np.where(lost, np.nan, truth), {"f0": x}))
        for sample, wanted in itertools.product(tables, (0, 1)):
            with self.subTest(sample=sample.name, signal_label=wanted):
                code, said, *_, out = self.train(sample, ["f0"], signal_label=wanted)
                self.assertEqual(code, 2, said)
                self.assertRegex(said["error"], f"^{lost.sum()} event.s. have an empty label, first in row {np.flatnonzero(lost)[0] + 1} ")
                self.assertFalse((out / "scores.csv").exists())

    @unittest.skipUnless(HAS_SKL, "optional package scikit-learn (sklearn) not installed (extra `bdt`)")
    def test_every_scored_event_has_the_class_that_numpy_reads(self):
        """Third party: numpy.genfromtxt reads the labels (nothing where there is none), and scikit-learn computes the AUC of the scores for them."""
        from sklearn.metrics import roc_auc_score
        np = self.np
        truth, x, lost = self.sample(21)
        texts, scores = truth.astype("U4"), {}
        for name, rows, gone in (("holes", slice(None), ""), ("clean", ~lost, ""), ("background", slice(None), "0")):
            sample = self.labelled(f"{name}.csv", np.where(lost, gone, texts)[rows].tolist(), x[rows])
            code, said, score, _, out = self.train(sample, ["f0"])
            if code == 0:
                read = np.genfromtxt(sample, delimiter=",", names=True)["label"]
                np.testing.assert_array_equal(self.classes(out), read, err_msg=name)
                self.assertAlmostEqual(said["metrics"]["test"]["auc_weighted"], roc_auc_score(read, score), delta=1e-9)
            scores[name] = score
        # negative control: the empty labels written as background, as before the fix, are seen
        self.assertGreater(np.abs(scores["background"][~lost] - scores["clean"]).max(), 0.01)

    def test_the_two_classes_share_the_events(self):
        """Invariant: an event is signal for signal_label 1 or for signal_label 0, never for none of them, unless the table is refused."""
        np = self.np
        truth, x, lost = self.sample(22)
        for name, gone in (("holes", ""), ("full", "1")):
            sample = self.labelled(f"{name}.csv", np.where(lost, gone, truth.astype("U4")).tolist(), x)
            runs = [self.train(sample, ["f0"], signal_label=wanted) for wanted in (0, 1)]
            self.assertEqual(runs[0][0], runs[1][0])
            if name == "full" or runs[0][0] == 0:
                self.assertEqual(runs[0][0], 0, runs[0][1])
                np.testing.assert_array_equal(self.classes(runs[0][4]) + self.classes(runs[1][4]), np.ones(600), err_msg=name)

    def test_every_spelling_of_a_number_is_one_class(self):
        """Exhaustive over seven ways to write 0 and 1, each beside all others in the table and each as signal_label: the class of an event is that of
        its value, which Python's Decimal reads."""
        np = self.np
        ways = {0: ["0", "0.0", "00", "-0", "-0.0", "+0", "0e0"], 1: ["1", "1.0", "01", "+1", "1.", "1e0", "10e-1"]}
        x = self.sample(23)[1]
        labels = [(ways[0] + ways[1] + ["2"])[i % 15] for i in range(600)]
        sample = self.labelled("ways.csv", labels, x)
        for wanted in (0, 0.0, -0.0, *ways[0], 1, 1.0, *ways[1]):
            with self.subTest(signal_label=wanted):
                code, said, *_, out = self.train(sample, ["f0"], signal_label=wanted)
                self.assertEqual(code, 0, said)
                self.assertEqual(self.classes(out).tolist(), [float(Decimal(text) == Decimal(str(wanted))) for text in labels])

    @unittest.skipUnless(HAS_SKL, "optional package scikit-learn (sklearn) not installed (extra `bdt`)")
    def test_the_auc_is_that_of_the_values(self):
        """Third party: NumPy turns the texts into numbers, and scikit-learn computes the AUC of the scores for the class with the value of signal_label."""
        from sklearn.metrics import roc_auc_score
        np = self.np
        truth, x, other = self.sample(24)
        for signal, second, background, wanted in (("1", "01", "0", 1), ("0", "-0.0", "1", 0), ("1.0", "1", "0", 1.0), ("1", "1.0", "0", 1)):
            with self.subTest(signal=signal, second=second, signal_label=wanted):
                texts = np.where(other, second, np.where(truth == 1, signal, background))
                code, said, score, _, out = self.train(self.labelled("two.csv", texts.tolist(), x), ["f0"], signal_label=wanted)
                self.assertEqual(code, 0, said)
                right = texts.astype(float) == float(wanted)
                self.assertAlmostEqual(said["metrics"]["test"]["auc_weighted"], roc_auc_score(right, score), delta=1e-9)
                self.assertEqual(self.classes(out).tolist(), right.tolist())
                # negative control: the class by two texts, as before the fix, is seen unless both texts are known
                before = np.isin(texts, [str(wanted), str(float(wanted))])
                (self.assertLess if second == "1.0" else self.assertGreater)(abs(roc_auc_score(before, score) - roc_auc_score(right, score)), 0.01)

    def test_the_way_to_write_the_signal_changes_no_score(self):
        """Invariant: the same events with a part of the signal written in another way get the same scores and metrics."""
        np = self.np
        truth, x, other = self.sample(25)
        for signal, background in (("1", "0"), ("0", "1")):
            found = []
            for second in (signal, f"0{signal}", f"+{signal}", *(["-0.0"] if signal == "0" else [])):
                texts = np.where(other, second, np.where(truth == 1, signal, background)).tolist()
                code, said, score, *_ = self.train(self.labelled("same.csv", texts, x), ["f0"], signal_label=int(signal))
                self.assertEqual(code, 0, said)
                found.append((second, score.tolist(), said["metrics"]))
            for second, score, metrics in found[1:]:
                self.assertEqual((score, metrics), found[0][1:], second)

    # a Parquet folder whose parts store a column in different types

    def parts(self, name, label, column, *types):
        """A folder with one part per type; each part holds its share of the column in that type."""
        import pyarrow as pa
        import pyarrow.parquet as parquet
        np, folder = self.np, self.folder / f"{name}.parquet"
        folder.mkdir()
        for k, rows in enumerate(np.array_split(np.arange(len(label)), len(types))):
            values = column[rows].astype(np.dtype(types[k]))
            parquet.write_table(pa.table({"f0": pa.array(values), "label": label[rows], "w": np.ones(len(rows)), "event": rows}), folder / f"part{k}.parquet")
        return folder

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow is not installed")
    def test_every_pair_of_number_types(self):
        """Exhaustive: the first part in one type, the second in another, near 1000, where half precision has steps of 0.5. The scores
        are those that XGBoost gives with the saved models for the stored values, and those of a run on a folder with the same values in double
        precision; else the run is refused."""
        np = self.np
        rng, label = np.random.default_rng(7), np.arange(600) // 2 % 2
        column = 1000.3 + label + rng.normal(0, 0.6, 600)
        names, taken = ("f2", "f4", "f8", "i2", "i8"), []
        for first in names:
            for second in names:
                with self.subTest(first=first, second=second):
                    code, said, score, fold, out = self.train(self.parts(first + second, label, column, first, second), ["f0"])
                    if code == 0:
                        taken.append((first, second))
                        same = np.concatenate([column[:300].astype(first).astype("f8"), column[300:].astype(second).astype("f8")])
                        np.testing.assert_allclose(score, self.by_xgboost(out, fold, same[:, None]), rtol=0, atol=1e-6)
                        _, _, expected, *_ = self.train(self.parts(first + second + "same", label, same, "f8", "f8"), ["f0"])
                        self.assertEqual(score.tolist(), expected.tolist())
                    else:
                        self.assertEqual(code, 2, said)
                        self.assertRegex(said["error"], "part1.parquet stores column 'f0' as|cannot read .* was truncated")
        self.assertLessEqual({(a, a) for a in names} | {("f8", "f2"), ("f8", "f4"), ("f8", "i2"), ("f4", "f2"), ("i8", "i2")}, set(taken))

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow is not installed")
    def test_the_order_of_the_parts_does_not_matter(self):
        """Invariant: the same two files in the other order give every event the same score, unless the run is refused."""
        np = self.np
        rng, label = np.random.default_rng(11), np.arange(600) // 2 % 2
        column = 1000.0 + 0.2 * label + rng.normal(0, 0.05, 600)
        for types in (("f2", "f8"), ("f4", "f2"), ("f8", "f8")):
            folder, found = self.parts("_".join(("o", *types)), label, column, *types), []
            for turned in (False, True):
                if turned:
                    (folder / "part0.parquet").rename(folder / "part2.parquet")
                code, said, score, *_ = self.train(folder, ["f0"])
                self.assertIn(code, (0, 2), said)
                if code == 0:
                    found.append(np.concatenate([score[300:], score[:300]]) if turned else score)
            self.assertTrue(found, types)
            np.testing.assert_allclose(found[0], found[-1], rtol=0, atol=1e-5, err_msg=str(types))

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow is not installed")
    def test_scores_belong_to_the_stored_values(self):
        """Third party: the values as pyarrow reads each part on its own, scored by XGBoost with the saved models."""
        import pyarrow.parquet as parquet
        np = self.np
        rng, label = np.random.default_rng(8), np.arange(600) // 2 % 2
        column = 1000.0 + 0.2 * label + rng.normal(0, 0.05, 600)
        for types in (("f2", "f8"), ("f8", "f2"), ("f2", "f4", "f8"), ("f4", "f2")):
            with self.subTest(types=types):
                folder = self.parts("_".join(("s", *types)), label, column, *types)
                code, said, score, fold, out = self.train(folder, ["f0"])
                self.assertEqual(code, 2 if types[0] == "f2" else 0, said)
                if code == 0:
                    stored = np.concatenate([parquet.read_table(p)["f0"].to_numpy().astype("f8") for p in sorted(folder.iterdir())])
                    np.testing.assert_allclose(score, self.by_xgboost(out, fold, stored[:, None]), rtol=0, atol=1e-6)
                    # negative control: every value in half precision, as before the fix with such a first part, is seen
                    self.assertGreater(np.abs(score - self.by_xgboost(out, fold, stored.astype("f2").astype("f8")[:, None])).max(), 0.01)

    # a ROOT branch that was made after the first events

    def late(self, features, **config):
        """A run on a file of ROOT 6: 60 events with the number 'event' from 0 on; the branch 'late' was made at event 40 and holds the numbers 40 to 59."""
        sample = self.folder / "late.root"
        if not sample.exists():
            sample.write_bytes(base64.b64decode((Path(__file__).parent / "fixtures/late_branch.root.b64").read_text()))
        return sample, self.train(sample, features, tree="twenty", **{**self.EVENTS, **config})

    EVENTS = {"task": "regression", "objective": "rmse", "label": "event", "weight": "w", "event_number": "event",
              "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [12], "min_child_weight": [0]}}

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot is not installed")
    def test_every_use_of_a_late_branch(self):
        """Exhaustive: the late branch as every combination of feature, target, weight and event number beside a feature that all events have. Its 20
        values stand at the front of 60 events and belong to the last, so no run may take them. Without it the run is taken."""
        uses = ("feature", "label", "weight", "event_number")
        for used in itertools.product((False, True), repeat=len(uses)):
            late = [name for name, at in zip(uses, used) if at]
            with self.subTest(late=late):
                _, (code, said, *_) = self.late(["f0", "late"] if "feature" in late else ["f0"], **{name: "late" for name in late if name != "feature"})
                (self.assertNotEqual if late else self.assertEqual)(code, 0, said)

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot is not installed")
    def test_scores_belong_to_the_events_of_the_target(self):
        """Third party: uproot reads the feature and the event numbers, and XGBoost scores the events that the targets name with the saved models."""
        import uproot
        np = self.np
        for column in ("event", "late"):
            sample, (code, said, score, fold, out) = self.late(["f0"], label=column, weight="w" if column == "event" else column, event_number=column)
            if column == "event":
                self.assertEqual(code, 0, said)
            if code == 0:
                with uproot.open(sample) as file:
                    f0, event, target = (file["twenty"][name].array(library="np") for name in ("f0", "event", column))
                right = f0[np.searchsorted(event, target)]
                np.testing.assert_allclose(score, self.by_xgboost(out, fold, right[:, None]), rtol=0, atol=1e-4, err_msg=column)
                # negative control: other events, as before the fix, are seen
                self.assertGreater(np.abs(score - self.by_xgboost(out, fold, np.roll(right, 20)[:, None])).max(), 0.01)

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot is not installed")
    def test_the_format_of_the_file_does_not_matter(self):
        """Invariant: the events that have a value, as arrays of NumPy with the same names, give the scores of the ROOT file, unless that is refused."""
        import uproot
        np = self.np
        for column in ("event", "late"):
            config = dict(label=column, weight="w" if column == "event" else column, event_number=column)
            sample, (code, said, score, *_) = self.late(["f0"], **config)
            with uproot.open(sample) as file:
                table = {name: file["twenty"][name].array(library="np") for name in {"f0", "w", column}}
            table = {name: values[-len(table[column]):] for name, values in table.items()}
            np.savez(self.folder / "same.npz", **table)
            other, said_too, expected, *_ = self.train(self.folder / "same.npz", ["f0"], **{**self.EVENTS, **config})
            self.assertEqual(other, 0, said_too)
            if code == 0 or column == "event":
                self.assertEqual(code, 0, said)
                np.testing.assert_allclose(score, expected, rtol=0, atol=1e-4, err_msg=column)

    @unittest.skipUnless(importlib.util.find_spec("uproot"), "uproot is not installed")
    def test_a_late_branch_is_named(self):
        _, (code, said, *_, out) = self.late(["f0"], label="late", weight="late", event_number="late")
        self.assertEqual(code, 2, said)
        self.assertRegex(said["error"], "differ in their number of rows.*'late': 20")
        self.assertFalse((out / "scores.csv").exists())


class ExternalScores(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.d = Path(self.tmp.name)
        rng = random.Random(4)
        train = [{"id": f"t{i}", "x0": rng.gauss(0, 1), "x1": rng.gauss(0, 1)} for i in range(400)]
        test = [{"id": f"e{i}", "x0": rng.gauss(0, 1), "x1": rng.gauss(0, 1)} for i in range(100)]
        test.append({"id": "far", "x0": 40.0, "x1": -40.0})
        write_rows(d / "train.csv", train, ["id", "x0", "x1"])
        write_rows(d / "test.csv", test, ["id", "x0", "x1"])
        (d / "model.xml").write_text("<SYNTHETIC TMVA weights/>", encoding="utf-8")
        self.model_hash = "sha256:" + hashlib.sha256((d / "model.xml").read_bytes()).hexdigest()
        (d / "manifest.json").write_text(json.dumps({"train": [r["id"] for r in train], "test": [r["id"] for r in test],
                                                     "groups": {}}), encoding="utf-8")
        self.scores = [{"id": r["id"], "score": 0.5} for r in test]

    def tearDown(self):
        self.tmp.cleanup()

    def infer(self, scores, *extra):
        write_rows(self.d / "scores.csv", scores, ["id", "score"])
        return run(INFER, "--external-scores", self.d / "scores.csv", "--external-tool", "tmva", "--model-file",
                   self.d / "model.xml", "--input", self.d / "test.csv", "--training-features", self.d / "train.csv",
                   "--split-manifest", self.d / "manifest.json", *extra)

    def test_test_scores_pass_with_domain_flags(self):
        code, out, err = self.infer(self.scores, "--run-summary-out", self.d / "rs.json", "--labels",
                                    "background,signal", "--grouping-key", "event")
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(out["model_hash"], self.model_hash)
        self.assertEqual(out["leakage_check"]["scored_training_ids"], 0)
        self.assertGreaterEqual(out["n_out_of_domain"], 1)
        self.assertEqual(out["external"]["tool"], "tmva")
        code, art, err = run(WRITER, "--run-summary", self.d / "rs.json", "--out", self.d / "a.json", "--status",
                             "synthetic")
        self.assertEqual(code, 0, (art, err))

    def test_a_score_on_a_training_event_is_refused(self):
        code, out, _ = self.infer(self.scores + [{"id": "t3", "score": 0.9}])
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["leakage_check"]["scored_training_ids"], 1)

    def test_scored_ids_outside_the_manifest_are_reported_not_refused(self):
        # REVIEW-CODE-WARN: scored ids absent from the split manifest were counted (ids_not_in_manifest) but the
        # warning did not say what that means. Scoring events outside the manifest (real data, other samples) is
        # legitimate, so the run is not refused; the warning says the check cannot exclude that the model was trained
        # on them and that, for simulated events of the training sample, the manifest is incomplete.
        rng = random.Random(9)
        extra = [{"id": f"data{i}", "x0": rng.gauss(0, 1), "x1": rng.gauss(0, 1)} for i in range(3)]
        with open(self.d / "test.csv", encoding="utf-8") as fh:
            rows = list(csv.DictReader(fh))
        write_rows(self.d / "test.csv", rows + extra, ["id", "x0", "x1"])
        outside = [{"id": r["id"], "score": 0.4} for r in extra]

        def hits(out):
            return [w for w in out.get("warnings", []) if "not in the split manifest" in w]

        code, out, err = self.infer(self.scores + outside)
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["leakage_check"]["ids_not_in_manifest"], 3)
        self.assertEqual(len(hits(out)), 1, out["warnings"])
        self.assertIn("3 scored event(s)", hits(out)[0])
        self.assertIn("cannot exclude that the model was trained on them", hits(out)[0])
        self.assertIn("manifest is incomplete", hits(out)[0])
        # The refusal for a scored training event carries the same warning.
        code, out, _ = self.infer(self.scores + outside + [{"id": "t3", "score": 0.9}])
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(len(hits(out)), 1, out)
        # Negative control: every scored id in the manifest, no such warning.
        code, out, err = self.infer(self.scores)
        self.assertEqual(code, 0, (out, err))
        self.assertEqual(out["leakage_check"]["ids_not_in_manifest"], 0)
        self.assertEqual(hits(out), [])

    # one number or name -> its spellings in files of other programs (pandas writes integers with a gap as 7.0)
    SPELLINGS = {"1000006": ("1000006", "1000006.0", "1000006.00", " 1000006", "1000006. "), "7": ("7", "7.0", "7 "),
                 "Run7-E12": ("Run7-E12", "RUN7-E12", "run7-e12", " Run7-E12 ")}

    def spelled(self, manifest, ids, folds=None):
        """The result for these scored ids; every one has its row in the table of features."""
        (self.d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        write_rows(self.d / "test.csv", [{"id": i, "x0": 0.1, "x1": 0.2} for i in ids], ["id", "x0", "x1"])
        rows = [{"id": i, "score": 0.5, "fold": f} for i, f in zip(ids, folds or [""] * len(ids))]
        write_rows(self.d / "scores.csv", rows, ["id", "score", *(["fold"] if folds else [])])
        return run(INFER, "--external-scores", self.d / "scores.csv", "--external-tool", "tmva", "--model-file", self.d / "model.xml",
                   "--input", self.d / "test.csv", "--training-features", self.d / "train.csv", "--split-manifest", self.d / "manifest.json")

    def test_every_spelling_of_every_part(self):
        """All listed spellings of three ids, stored as text or as numbers, in every part: refused exactly for the training side."""
        scored = [text for texts in self.SPELLINGS.values() for text in texts]
        as_numbers = [int(i) if i.isdigit() else i for i in self.SPELLINGS]
        for listed in (list(self.SPELLINGS), as_numbers, [float(i) if isinstance(i, int) else i for i in as_numbers]):
            for part in ("train", "val", "validation", "test", None):
                with self.subTest(listed=listed, part=part):
                    manifest = {"train": ["other"], "test": ["another"], "groups": {}}
                    manifest.update({part: listed} if part else {})
                    code, out, err = self.spelled(manifest, scored)
                    trained = part in ("train", "val", "validation")
                    self.assertEqual((code, out["status"]), (1, "refused") if trained else (0, "ok"), err)
                    check = out["leakage_check"]
                    self.assertEqual(check["examples"], scored if trained else [])
                    self.assertEqual((check["scored_training_ids"], check["ids_not_in_manifest"]),
                                     (len(scored) if trained else 0, len(scored) if part is None else 0))

    def test_folds_in_another_spelling_and_ids_with_case(self):
        manifest = {"fold0": [11, 12], "fold1": [13], "groups": {}}
        code, out, err = self.spelled(manifest, ["11.0", "12", "13.0"], ["0.0", "0", "1.0"])
        self.assertEqual((code, out["leakage_check"]["ids_not_in_manifest"]), (0, 0), (out, err))
        code, out, _ = self.spelled(manifest, ["11.0", "12", "13.0"], ["1.0", "0", "0"])
        self.assertEqual((code, out["leakage_check"]["examples"]), (1, ["11.0", "13.0"]))
        cased = {"train": ["evA"], "test": ["eva"], "assignment": {"case_sensitive": True}}
        self.assertEqual(self.spelled(cased, ["eva"])[0], 0)
        self.assertEqual(self.spelled(cased, ["evA"])[0], 1)

    def test_ids_that_differ_in_case_only(self):
        """Pairs evNA/evNa in groups of their own, split in every mode with --case-sensitive: honest scores pass and every wrong
        one is found, also with a manifest of an earlier version, which has no record of the case rule."""
        rows = [{"id": f"ev{n}{letter}", "run": f"r{n}{letter}", "time": n + 60 * (letter == "a")} for n in range(60) for letter in "Aa"]
        write_rows(self.d / "rows.csv", rows, ["id", "run", "time"])
        table = [self.d / "rows.csv", "--id-column", "id", "--group-column", "run", "--case-sensitive", "--out", self.d / "made.json"]
        modes = {"seed": [], "folds": ["--folds", "3"], "temporal": ["--mode", "temporal", "--time-column", "time"],
                 "hash": ["--mode", "hash"], "hash folds": ["--mode", "hash", "--folds", "3"]}
        for mode, options in modes.items():
            code, _, err = run(INFER.parents[1] / "scripts" / "make_grouped_splits.py", *table, *options)
            self.assertEqual(code, 0, err)
            made = json.loads((self.d / "made.json").read_text())
            earlier = {k: v for k, v in made.items() if k != "assignment"}
            parts = [k for k in made if k.startswith("fold")]
            for manifest in (made, earlier):
                with self.subTest(mode=mode, record="assignment" in manifest):
                    honest = [(i, k[4:]) for k in parts for i in made[k]] or [(i, None) for i in made["test"]]
                    wrong = [(i, str((int(k) + 1) % 3)) for i, k in honest] if parts else [(i, None) for k in ("train", "val") for i in made[k]]
                    for scored, bad in ((honest, 0), (wrong, len(wrong))):
                        ids, folds = zip(*scored)
                        code, out, err = self.spelled(manifest, ids, folds if parts else None)
                        self.assertEqual((code, out["leakage_check"]["scored_training_ids"], out["leakage_check"]["ids_not_in_manifest"]),
                                         (int(bad > 0), bad, 0), err)
                        self.assertTrue(out["leakage_check"]["case_sensitive"])

    def test_calibration_for_another_model_is_refused_and_the_right_one_applied(self):
        cal = {"calibration": {"method": "platt", "params": {"a": 1.0, "b": 0.5}}, "model_hash": "sha256:" + "0" * 64}
        (self.d / "cal.json").write_text(json.dumps(cal), encoding="utf-8")
        code, out, _ = self.infer(self.scores, "--calibration", self.d / "cal.json")
        self.assertEqual(code, 2)
        cal["model_hash"] = self.model_hash
        (self.d / "cal.json").write_text(json.dumps(cal), encoding="utf-8")
        code, out, err = self.infer(self.scores, "--calibration", self.d / "cal.json", "--output", self.d / "o.csv")
        self.assertEqual(code, 0, (out, err))
        with open(self.d / "o.csv", encoding="utf-8") as fh:
            first = next(csv.DictReader(fh))
        self.assertAlmostEqual(float(first["score"]), 1 / (1 + 2.718281828459045 ** -0.5), delta=1e-9)


if __name__ == "__main__":
    unittest.main()
