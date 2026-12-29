"""Lane C1: apply_bdt.py. Expected folds come from hashlib and expected scores from xgboost, not from the script."""
import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

SCRIPTS = checks.ML / "scripts"
HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None


def hashed(text: str, folds: int) -> int:
    """The rule of interface I9, written out again: the first 16 hexadecimal digits of the SHA-256, modulo K."""
    return int(hashlib.sha256(text.encode()).hexdigest()[:16], 16) % folds


def differing(first, second) -> str:
    """Empty for equal lists; else a short text. unittest needs minutes to print the difference of two long lists."""
    rows = [i for i, (a, b) in enumerate(zip(first, second)) if a != b]
    if not rows and len(first) == len(second):
        return ""
    return f"{len(rows)} of {len(first)} and {len(second)} rows differ" + (
        f", the first is row {rows[0]}: {first[rows[0]]!r} and {second[rows[0]]!r}" if rows else "")


def call(script, *arguments, env=None):
    res = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, arguments)], capture_output=True, text=True,
                         timeout=900, env=env)
    return res


def write_csv(path, columns: dict):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(zip(*columns.values()))
    return path


def read_csv(path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def folder_state(folder) -> dict:
    return {str(p.relative_to(folder)): p.read_bytes() if p.is_file() else None for p in sorted(Path(folder).rglob("*"))}


class Workspace(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def assert_same(self, first, second):
        self.assertEqual(differing(first, second), "")

    def apply(self, run, events, name="scores.csv", kind="simulation", code=0, more=(), env=None):
        """One call; a call that does not end with 0 must leave the folder as it was."""
        out = self.folder / name
        before = folder_state(self.folder) if code else None
        res = call("apply_bdt.py", "--run-summary", run, "--events", events, "--sample-kind", kind, "--out", out,
                   "--status", "synthetic", *more, env=env)
        self.assertEqual(res.returncode, code, res.stdout[-3000:] + res.stderr[-3000:])
        self.assertNotIn("Traceback", res.stderr)
        report = json.loads(res.stdout)
        if code:
            self.assertEqual(report["status"], {1: "refused", 2: "rejected", 3: report["status"]}[code])
            self.assertEqual(folder_state(self.folder), before, "a refused run wrote something")
        else:
            self.assertEqual(checks.scored_sample_problems(out), [])
            domain, flags = checks.strict_json(f"{out}.json")["domain"], [r["out_of_domain"] for r in read_csv(out)]
            self.assertEqual([domain[n] for n in ("checked", "out_of_domain", "not_checked")],
                             [len(flags) - flags.count(""), flags.count("1"), flags.count("")])
            self.assertEqual(domain["range_failures"], sum("outside:range:" in r["ood_reasons"] for r in read_csv(out)))
            self.assertLessEqual(domain["full_model"]["flagged"], domain["full_model"]["checked"])
            self.assertEqual([p.name for p in self.folder.rglob("*.part")], [])
        return report


class ArgumentTests(Workspace):
    """Rules that need no backend."""

    def setUp(self):
        super().setUp()
        self.events = write_csv(self.folder / "events.csv", {"id": [1], "event": [1], "x": [0.5]})
        self.summary = self.folder / "run_summary.json"
        self.summary.write_text("{}")

    def refused_arguments(self, *arguments, kind="data"):
        before = folder_state(self.folder)
        res = call("apply_bdt.py", "--run-summary", self.summary, "--events", self.events, "--sample-kind", kind, "--out",
                   self.folder / "scores.csv", *arguments)
        self.assertEqual((res.returncode, json.loads(res.stdout)["status"]), (2, "rejected"), res.stdout + res.stderr)
        self.assertEqual(folder_state(self.folder), before)
        return json.loads(res.stdout)["error"]

    def test_region_is_declared_for_data_and_never_blinded(self):
        self.assertIn("--region", self.refused_arguments())
        for region in ("signal", "blinded", "blinded-signal", ""):
            self.assertIn("--region", self.refused_arguments("--region", region))
        self.assertIn("data only", self.refused_arguments("--region", "control", kind="simulation"))
        self.assertIn("contradicts", self.refused_arguments("--status", "observed", kind="simulation"))

    def test_average_needs_a_reason(self):
        self.assertIn("--reason", self.refused_arguments("--region", "control", "--fold-rule", "average"))
        self.assertIn("--reason", self.refused_arguments("--region", "control", "--fold-rule", "average", "--reason", " "))
        self.assertIn("--reason", self.refused_arguments("--region", "control", "--reason", "better separation"))

    def test_existing_output_is_kept(self):
        for name in ("scores.csv", "scores.csv.json"):
            (self.folder / name).write_text("earlier")
            self.assertIn("never overwritten", self.refused_arguments("--region", "control"))
            (self.folder / name).unlink()

    def test_unusable_summary(self):
        for text in ("{}", "[]", "{", '{"models": NaN}', '{"models": 3, "features": 1}', '{"models": ["m"], "folds": {}, "features": []}'):
            self.summary.write_text(text)
            self.refused_arguments("--region", "control")

    def test_scikit_learn_run_is_refused(self):
        self.summary.write_text(json.dumps({"environment": {"framework": "sklearn 1.9.0 (numpy 2.4.0)"}, "models": []}))
        self.assertIn("scikit-learn", self.refused_arguments("--region", "control"))

    def test_scored_sample_fixture(self):
        self.assertEqual(checks.scored_sample_problems(checks.FIXTURES / "scored_sample.csv"), [])

    def test_run_summary_fixture(self):
        folder = checks.FIXTURES / "bdt_run"
        summary = checks.strict_json(folder / "run_summary.json")
        self.assertEqual(checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder), [])


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class RealRunTests(Workspace):
    """The output of the installed train_bdt.py, whichever fields it writes."""

    def train(self, columns, **settings):
        table = write_csv(self.folder / "train.csv", columns)
        config = {"features": ["x0", "x1"], "label": "label", "signal_label": 1, "weight": "weight", "id": "id",
                  "event_number": ["run", "event"], "folds": 3, "seed": 1, "n_threads": 1, "backend": "xgboost",
                  "objective": "auc", "early_stopping_rounds": 5,
                  "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [60]}, **settings}
        (self.folder / "config.json").write_text(json.dumps(config))
        res = call("train_bdt.py", "--data", table, "--config", self.folder / "config.json", "--negative-weights",
                   "abs-train-signed-eval", "--out-dir", self.folder / "run", "--status", "synthetic")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.trained = json.loads(res.stdout)
        return table, self.folder / "run" / "run_summary.json"

    def toy(self, rows=1500, seed=2, first=1000):
        import numpy as np
        rng = np.random.default_rng(seed)
        label = [i % 2 for i in range(rows)]
        x0 = (rng.normal(size=rows) + 0.8 * np.array(label)).tolist()
        x1 = [-999.0 if u < 0.1 else v for u, v in zip(rng.random(rows), rng.normal(size=rows).tolist())]
        return {"id": [f"e{first + i}" for i in range(rows)], "run": [7 + i % 3 for i in range(rows)],
                "event": [first + i for i in range(rows)], "label": label,
                "weight": [-0.5 if i % 11 == 0 else 1.0 for i in range(rows)], "x0": x0, "x1": x1}

    def test_training_sample_gets_its_out_of_fold_scores(self):
        import xgboost
        for name, settings in (("json", {}), ("ubj", {"model_format": "ubj", "event_number": "event"})):
            with self.subTest(name):
                shutil.rmtree(self.folder / "run", ignore_errors=True)
                table, run = self.train(self.toy(), missing_values={"x1": -999}, **settings)
                grown = []
                for path in sorted((self.folder / "run").glob("model_fold*")):
                    booster = xgboost.Booster()
                    booster.load_model(path)
                    grown.append(booster.num_boosted_rounds())
                self.assertNotEqual(self.trained["rounds_per_fold"], grown)  # else early stopping is not tested
                report = self.apply(run, table, f"{name}.csv")
                expected = [(r["id"], r["fold"], r["score"]) for r in read_csv(self.folder / "run" / "scores.csv")]
                self.assert_same([(r["id"], r["fold"], r["score"]) for r in read_csv(self.folder / f"{name}.csv")], expected)
                self.assertEqual(report["rounds_per_fold"], self.trained["rounds_per_fold"])
                self.assertEqual(report["training_manifest_matches"], len(expected))
                self.assertEqual(report["fold_fractions"]["sample"], report["fold_fractions"]["training"])

    def test_regression_run(self):
        columns = self.toy()
        columns["energy"] = [2 * a for a in columns["x0"]]
        table, run = self.train(columns, task="regression", label="energy", objective="rmse", missing_values={"x1": -999})
        self.apply(run, table)
        self.assert_same([r["score"] for r in read_csv(self.folder / "scores.csv")],
                         [r["prediction"] for r in read_csv(self.folder / "run" / "scores.csv")])
        self.assertEqual(checks.strict_json(self.folder / "scores.csv.json")["score_kind"], "value")

    def test_scikit_learn_backend(self):
        if importlib.util.find_spec("sklearn") is None:
            return
        table, run = self.train(self.toy(), backend="sklearn", missing_values={"x1": -999})
        self.assertIn("scikit-learn", self.apply(run, table, code=2)["error"])


def make_run(folder, x, label, keys, folds, *, method, key_columns, key_forms, ids=None, groups=None, salt=None,
             group_columns=None, kind="simulation", depth=3, trees=20, features=("pt", "eta"), domain=True, drop=(), **more):
    """A run folder with the files and fields of interface I2, written here, so that every fold rule can be tested before
    train_bdt.py writes it. keys: text of the event key; groups: text of the group, if the folds follow groups."""
    import numpy as np
    import xgboost
    sys.path.insert(0, str(SCRIPTS))
    from check_surrogate_domain import DomainModel
    folder.mkdir()
    k, features = max(folds) + 1, list(features)
    ids = ids or [f"t{i}" for i in range(len(x))]
    fold = np.array(folds)
    models, contents = [], []
    for j in range(k):
        rows = fold != j
        table = xgboost.DMatrix(x[rows], label=label[rows], missing=np.nan, feature_names=features)
        booster = xgboost.train({"objective": "binary:logistic", "max_depth": depth, "eta": 0.3, "seed": 1, "nthread": 2}, table, trees)
        path = folder / f"model_fold{j}.json"
        booster.save_model(path)
        models.append(str(path))
        contents.append(path.read_bytes())
    manifest = {f"fold{j}": [i for i, f in zip(ids, folds) if f == j] for j in range(k)}
    manifest["groups"] = dict(zip(ids, groups or keys))
    (folder / "fold_manifest.json").write_text(json.dumps(manifest))
    summary = {
        "status": ["synthetic"], "task": "classification", "features": features, "labels": ["background", "signal"],
        "grouping_key": "+".join(key_columns), "split_manifest": str(folder / "fold_manifest.json"),
        "split_manifest_sha256": hashlib.sha256((folder / "fold_manifest.json").read_bytes()).hexdigest(),
        "training_domain": {f: [float(np.nanmin(x[:, j])), float(np.nanmax(x[:, j]))] for j, f in enumerate(features)},
        "preprocessing": [], "model_hash": "sha256:" + hashlib.sha256(b"".join(contents)).hexdigest(), "models": models,
        "environment": {"framework": "xgboost"},
        "weights": {"class_balancing": "none", "training": {"scale": {"option": "none", "factor_per_fold": [1.0] * k},
                                                             "class_factors_per_fold": None}},
        "folds": {"k": k, "method": method, "salt": salt, "rows_per_fold": [folds.count(j) for j in range(k)],
                  "key_columns": list(key_columns), "key_forms": dict(zip(key_columns, key_forms)),
                  "validation_salt": (salt or "validation") if groups else None},
        "fold_group_columns": {"columns": list(group_columns), "case_sensitive": False} if group_columns else None,
        "rounds_per_fold": [trees] * k, "training_sample_kind": kind,
        "missing_rates": {f: float(np.isnan(x[:, j]).mean()) for j, f in enumerate(features)}, "domain_models": []}
    if domain:
        full = np.flatnonzero(~np.isnan(x).any(axis=1))[:2000]
        content = json.dumps(DomainModel.fit(x[full], seed=0).to_dict()).encode()
        (folder / "domain_model_0.json").write_bytes(content)
        summary["domain_models"] = [{"missing_features": [], "features": features, "file": "domain_model_0.json",
                                     "sha256": "sha256:" + hashlib.sha256(content).hexdigest(), "rows": len(full),
                                     "events": len(full), "seed": 0}]
    summary.update(more)
    problems = checks.fold_record_problems(summary) + checks.applied_run_problems(summary, folder)
    for name in drop:
        summary.pop(name, None)
        summary["folds"].pop(name, None)
    (folder / "run_summary.json").write_text(json.dumps(summary))
    return folder / "run_summary.json", problems


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class RuleTests(Workspace):
    def sample(self, rows, seed, shift=0.8):
        import numpy as np
        rng = np.random.default_rng(seed)
        label = np.arange(rows) // 2 % 2  # not the parity of the event number, which is the fold in some tests
        first = rng.normal(size=rows) + shift * label
        return np.column_stack([first, 0.6 * first + 0.8 * rng.normal(size=rows)]), label

    def number_run(self, rows=1200, folds=3, name="run", **more):
        """Folds from one integer key: event number mod K."""
        x, label = self.sample(rows, 1)
        numbers = list(range(100, 100 + rows))
        run, problems = make_run(self.folder / name, x, label, [str(n) for n in numbers], [n % folds for n in numbers],
                                 method=f"event number mod {folds}", key_columns=["event"], key_forms=["integer"], **more)
        self.assertEqual(problems, [])
        return run, x, numbers

    def events(self, file_name, x, **columns):
        return write_csv(self.folder / file_name, {**columns, "pt": x[:, 0].tolist(), "eta": x[:, 1].tolist()})

    def group_run(self, method, rows=4000, folds=3, name="run", **more):
        """40 runs in 3 folds: by the salted hash, or by a manifest that puts them in blocks."""
        x, label = self.sample(rows, 3)
        groups = [str(1 + i % 40) for i in range(rows)]
        if method == "manifest":
            fold = [(int(g) - 1) * folds // 40 for g in groups]
        else:
            fold = [hashed(json.dumps(["group", "s1", g]), folds) for g in groups]
        events = list(range(rows))
        keys = [json.dumps([g, str(e)]) for g, e in zip(groups, events)]
        run, problems = make_run(self.folder / name, x, label, keys, fold, groups=groups, group_columns=["run"],
                                 salt="s1" if method != "manifest" else None, key_columns=["run", "event"],
                                 key_forms=["integer", "integer"],
                                 method=method if method == "manifest" else f"group hash mod {folds}",
                                 assignment=None if method == "manifest" else {
                                     "mode": "hash", "salt": "s1", "seed": None, "folds": folds, "fractions": None,
                                     "group_columns": ["run"], "case_sensitive": False, "tool_version": "0"}, **more)
        self.assertEqual(problems, [])
        return run, x, groups, events, fold

    def direct_scores(self, run, x, fold):
        """The score of every row from its fold model, with xgboost alone."""
        import numpy as np
        import xgboost
        summary = checks.strict_json(run)
        out = np.empty(len(x))
        for j, path in enumerate(summary["models"]):
            booster = xgboost.Booster()
            booster.load_model(path)
            rows = np.array(fold) == j
            if rows.any():
                out[rows] = booster.predict(xgboost.DMatrix(x[rows], missing=np.nan, feature_names=summary["features"]),
                                            iteration_range=(0, summary["rounds_per_fold"][j]))
        return out

    # ------------------------------------------------ fold rules

    def test_group_hash_gives_new_runs_their_fold(self):
        run, *_ = self.group_run("hash")
        x, _ = self.sample(600, 9)
        runs = [1000 + i % 60 for i in range(600)]
        self.apply(run, self.events("more.csv", x, run=runs, event=list(range(600))), kind="data", more=["--region", "control"])
        rows = read_csv(self.folder / "scores.csv")
        expected = [hashed(json.dumps(["group", "s1", str(r)]), 3) for r in runs]
        self.assert_same([int(r["fold"]) for r in rows], expected)
        self.assert_same([float(r["score"]) for r in rows], self.direct_scores(run, x, expected).tolist())
        self.assertEqual(rows[0]["id"], '["1000", "0"]')  # no id column: the event key
        record = checks.strict_json(self.folder / "scores.csv.json")
        self.assertEqual((record["fold_rule"]["salt"], record["region"]), ("s1", "control"))
        self.assertNotIn("fallback_rows", record)

    def test_manifest_gives_known_groups_their_fold_and_hashes_the_event_of_others(self):
        run, _, groups, _, fold = self.group_run("manifest")
        x, _ = self.sample(3000, 5)
        runs = [(1 + i % 60) for i in range(3000)]  # runs 41 to 60 are new
        self.apply(run, self.events("more.csv", x, run=[f"{r}.0" for r in runs], event=list(range(90000, 93000))),
                   kind="data", more=["--region", "sideband"])
        known = dict(zip(groups, fold))
        expected = [known[str(r)] if r <= 40 else hashed(json.dumps([str(r), str(90000 + i)]), 3) for i, r in enumerate(runs)]
        self.assert_same([int(r["fold"]) for r in read_csv(self.folder / "scores.csv")], expected)
        record = checks.strict_json(self.folder / "scores.csv.json")
        self.assertEqual((record["fold_rule"]["fallback"], record["fallback_rows"]), ("sha256(event key) mod 3", 1000))
        # also without a new group the rule names its fallback, so that all samples of a template set agree
        self.apply(run, self.events("known.csv", x[:40], run=runs[:40], event=list(range(40))), "known_scores.csv")
        self.assertEqual(checks.strict_json(self.folder / "known_scores.csv.json")["fallback_rows"], 0)
        self.assertEqual(checks.template_set_problems([self.folder / "scores.csv", self.folder / "known_scores.csv"]), [])

    def test_single_integer_key_is_hashed_as_text_in_the_fallback(self):
        x, label = self.sample(300, 4)
        run, _ = make_run(self.folder / "run", x, label, [str(i) for i in range(300)], [i % 10 // 5 for i in range(300)],
                          groups=[f"r{i % 10}" for i in range(300)], group_columns=["period"], method="manifest",
                          key_columns=["event"], key_forms=["integer"])
        self.apply(run, self.events("more.csv", x[:50], event=list(range(500, 550)), period=["R99"] * 25 + ["R3"] * 25))
        self.assert_same([int(r["fold"]) for r in read_csv(self.folder / "scores.csv")],
                         [hashed(str(e), 2) for e in range(500, 525)] + [0] * 25)

    def test_unknown_groups_are_scored_like_the_training_sample(self):
        from scipy.stats import ks_2samp
        run, x, _, _, fold = self.group_run("manifest")
        fresh, _ = self.sample(4000, 77)
        self.apply(run, self.events("more.csv", fresh, run=[500 + i % 30 for i in range(4000)], event=list(range(4000))),
                   kind="data", more=["--region", "control"])
        scores = [float(r["score"]) for r in read_csv(self.folder / "scores.csv")]
        self.assertGreater(ks_2samp(scores, self.direct_scores(run, x, fold)).pvalue, 0.001)

    def test_a_group_without_a_name_is_rejected(self):
        run, x, *_ = self.group_run("manifest")
        self.assertIn("no group", self.apply(run, self.events("more.csv", x[:2], run=["", 3], event=[1, 2], id=["a", "b"]), code=2)["error"])

    def test_key_forms(self):
        """Integer, float and text keys of one event give one fold, also in another table format."""
        import numpy as np
        run, x, numbers = self.number_run()
        self.apply(run, self.events("a.csv", x, event=numbers), "a_scores.csv")
        self.apply(run, self.events("b.csv", x, event=[f"{n}.0" for n in numbers]), "b_scores.csv")
        for name, values in (("c", np.array(numbers)), ("d", np.array(numbers, dtype=float))):
            np.savez(self.folder / f"{name}.npz", event=values, pt=x[:, 0], eta=x[:, 1])
            self.apply(run, self.folder / f"{name}.npz", f"{name}_scores.csv")
        first = (self.folder / "a_scores.csv").read_bytes()
        self.assert_same([int(r["fold"]) for r in read_csv(self.folder / "a_scores.csv")], [n % 3 for n in numbers])
        for name in "bcd":
            self.assertEqual((self.folder / f"{name}_scores.csv").read_bytes(), first, name)
        # one key that is no integer does not turn the rule into a hash
        for odd in ("ev-1", "12.5", "007"):
            error = self.apply(run, self.events("odd.csv", x[:3], event=[1, odd, 3]), code=2)["error"]
            self.assertIn("integer key column", error)

    def test_text_keys_of_the_run_stay_text(self):
        x, label = self.sample(300, 4)
        keys = [f"{i:04d}" for i in range(300)]
        run, _ = make_run(self.folder / "run", x, label, [json.dumps(["A", k]) for k in keys],
                          [hashed(json.dumps(["A", k]), 2) for k in keys], method="sha256(event key) mod 2",
                          key_columns=["era", "event"], key_forms=["text", "text"])
        # integers in the new sample: the recorded text form gives their text, and the hash stays the method
        self.apply(run, self.events("more.csv", x[:20], era=["B"] * 20, event=list(range(5000, 5020))))
        self.assertEqual([int(r["fold"]) for r in read_csv(self.folder / "scores.csv")],
                         [hashed(json.dumps(["B", str(e)]), 2) for e in range(5000, 5020)])
        # 7 is the training text 0007 without its zeros: another hash for the same event
        lost = self.events("lost.csv", x[:20], era=["A"] * 20, event=list(range(20)))
        self.assertIn("'0000'", self.apply(run, lost, "x.csv", code=2)["error"])
        # one text column: a new sample of plain integers alone would suggest the rule "event number mod K"
        single, _ = make_run(self.folder / "single", x, label, [f"ev{k}" for k in keys], [hashed(f"ev{k}", 2) for k in keys],
                             method="sha256(event key) mod 2", key_columns=["event"], key_forms=["text"])
        self.apply(single, self.events("plain.csv", x[:20], event=list(range(20))), "plain_scores.csv")
        self.assertEqual([int(r["fold"]) for r in read_csv(self.folder / "plain_scores.csv")], [hashed(str(e), 2) for e in range(20)])

    # ------------------------------------------------ training events

    def test_training_events_and_the_average(self):
        average = ["--fold-rule", "average", "--reason", "all samples are independent of the training"]
        run, x, numbers = self.number_run()
        known = self.events("known.csv", x[:9], event=[5000, 5001, *numbers[:7]])
        fresh = self.events("fresh.csv", x[:9], event=list(range(9000, 9009)))
        self.assertEqual(self.apply(run, known, code=1, more=average)["training_events"], 7)
        self.apply(run, known, "data.csv", kind="data", more=["--region", "unblinded", *average])
        self.apply(run, fresh, "simulation.csv", more=average)
        import numpy as np
        expected = np.mean([self.direct_scores(run, x[:9], [j] * 9) for j in range(3)], axis=0)
        np.testing.assert_allclose([float(r["score"]) for r in read_csv(self.folder / "simulation.csv")], expected, rtol=0, atol=1e-12)
        record = checks.strict_json(self.folder / "simulation.csv.json")
        self.assertEqual((record["fold_rule"]["rule"], record["fold_rule"]["reason"]), ("average", average[-1]))
        self.assertEqual([r["fold"] for r in read_csv(self.folder / "simulation.csv")], [str(n % 3) for n in range(9000, 9009)])
        self.apply(run, fresh, "own.csv")
        self.assertIn("fold_rule: differs between the samples", checks.template_set_problems(
            [self.folder / "own.csv", self.folder / "simulation.csv"]))

    def test_average_of_data_needs_a_run_trained_on_simulation(self):
        average = ["--region", "control", "--fold-rule", "average", "--reason", "test"]
        for kind in (None, "data", "mixed"):
            run, x, _ = self.number_run(name=f"run_{kind}", kind=kind)
            events = self.folder / "fresh.csv"
            if not events.exists():
                self.events("fresh.csv", x[:9], event=list(range(9000, 9009)))
            self.assertIn("training_sample_kind", self.apply(run, events, kind="data", code=1, more=average)["reason"])

    def test_average_finds_training_groups_and_ids(self):
        average = ["--fold-rule", "average", "--reason", "test"]
        run, x, *_ = self.group_run("hash")
        by_group = self.events("group.csv", x[:3], run=[900, 901, 7], event=[70001, 70002, 70003])
        self.assertEqual(self.apply(run, by_group, code=1, more=average)["training_events"], 1)
        by_id = self.events("id.csv", x[:3], id=["a", "T5", "c"], run=[900, 901, 902], event=[1, 2, 3])
        self.assertEqual(self.apply(run, by_id, code=1, more=average)["training_events"], 1)

    def test_simulated_training_event_with_another_fold(self):
        run, x, groups, events, fold = self.group_run("hash")
        other = next(str(g) for g in range(100, 200) if hashed(json.dumps(["group", "s1", str(g)]), 3) != fold[5])
        moved = self.events("moved.csv", x[:2], id=["n1", "t5"], run=[1, other], event=[1, 2])
        self.assertEqual(self.apply(run, moved, code=1)["moved_events"], 1)
        self.apply(run, moved, kind="data", more=["--region", "control"])  # the run declares simulation: only the number is shared
        undeclared, *_ = self.group_run("hash", name="undeclared", kind=None)
        report = self.apply(undeclared, moved, "undeclared.csv", kind="data", more=["--region", "control"])
        self.assertTrue(any("another fold" in w for w in report["warnings"]))

    AVERAGE = ("--fold-rule", "average", "--reason", "test")

    def manifest_run(self, ids, key_columns=("event",), name="run", events=None, **more):
        """200 events in 20 runs of the detector, two blocks of runs as folds; the ids of the manifest are given."""
        x, label = self.sample(200, 8)
        groups = [str(1 + i % 20) for i in range(200)]
        fold = [(int(g) - 1) // 10 for g in groups]
        run, problems = make_run(self.folder / name, x, label, None, fold, ids=ids, groups=groups, group_columns=["run"],
                                 method="manifest", key_columns=key_columns, key_forms=["integer"] * len(key_columns), **more)
        self.assertEqual(problems, [])
        return run, x, groups

    def refused_in_both_rules(self, run, table, moved, more=()):
        """The training events of the table are seen with own-fold and with the average."""
        self.assertEqual(self.apply(run, table, "own.csv", code=1, more=more)["moved_events"], moved)
        self.assertIn("training", self.apply(run, table, "average.csv", code=1, more=[*more, *self.AVERAGE])["reason"])

    def test_changed_run_number_with_event_keys_as_manifest_ids(self):
        """make_grouped_splits.py --id-column event --group-column run: the id is the event key, and a new table has no column id."""
        numbers = [str(10_000 + i) for i in range(200)]
        run, x, groups = self.manifest_run(numbers)
        self.apply(run, self.events("same.csv", x, run=groups, event=numbers), "same_scores.csv")  # the training sample itself
        # a run outside the manifest gets the hash of the key, which is the wrong fold for about half of the events
        wrong = sum(hashed(n, 2) != i % 20 // 10 for i, n in enumerate(numbers[:50]))
        self.assertGreater(wrong, 10)
        self.refused_in_both_rules(run, self.events("moved.csv", x[:50], run=[900] * 50, event=numbers[:50]), wrong)
        with_id = self.events("with_id.csv", x[:50], id=[f"v{i}" for i in range(50)], run=[900] * 50, event=numbers[:50])
        self.refused_in_both_rules(run, with_id, wrong)
        report = self.apply(run, self.events("fresh.csv", x[:50], run=[900] * 50, event=list(range(50))), "fresh_scores.csv")
        self.assertEqual((report["compared_by"], report["training_manifest_matches"]), (["group", "event key"], 0))
        self.assertTrue(any("no id column" in n for n in report["not_checked"]))

    def test_changed_run_number_with_two_key_columns(self):
        run, x, groups = self.manifest_run([json.dumps([str(1 + i % 20), str(i)]) for i in range(200)], ("run", "event"))
        # the key contains the run: with another run it is another key, and only an id could tell
        report = self.apply(run, self.events("moved.csv", x[:50], run=[900] * 50, event=list(range(50))))
        self.assertTrue(any("no id column" in n for n in report["not_checked"]))
        named = self.events("named.csv", x[:50], id=[json.dumps([str(1 + i % 20), str(i)]) for i in range(50)], run=[900] * 50,
                            event=list(range(50)))
        self.assertEqual(self.apply(run, named, "x.csv", code=1)["reason"][:3], str(sum(
            hashed(json.dumps(["900", str(i)]), 2) != i % 20 // 10 for i in range(50))) + " ")

    def test_changed_run_number_with_ids_of_their_own(self):
        names = [f"t{i}" for i in range(200)]
        run, x, _ = self.manifest_run(names)
        wrong = sum(hashed(str(i), 2) != i % 20 // 10 for i in range(50))
        self.refused_in_both_rules(run, self.events("moved.csv", x[:50], id=names[:50], run=[900] * 50, event=list(range(50))), wrong)
        report = self.apply(run, self.events("unnamed.csv", x[:50], run=[900] * 50, event=list(range(50))))
        self.assertEqual(report["compared_by"], ["group"])
        for part in ("holds no event keys", "no id column"):
            self.assertTrue(any(part in n for n in report["not_checked"]), part)

    def test_changed_event_number_with_the_id_kept(self):
        run, x, _ = self.number_run()  # folds by event number mod 3, ids t0, t1, ...; event i has the number 100 + i
        numbers = [70001 + i for i in range(50)]
        table = self.events("moved.csv", x[:50], id=[f"t{i}" for i in range(50)], event=numbers)
        self.refused_in_both_rules(run, table, 50)
        # an event number that changed by a multiple of 3 keeps the fold: own-fold may score it, the average may not
        same = self.events("same.csv", x[:50], id=[f"t{i}" for i in range(50)], event=[100 + i + 3000 for i in range(50)])
        self.assertEqual(self.apply(run, same)["training_manifest_matches"], 50)
        self.assertEqual(self.apply(run, same, "x.csv", code=1, more=self.AVERAGE)["training_events"], 50)

    def test_row_numbers_as_manifest_ids_say_nothing(self):
        rows = [str(i) for i in range(1200)]
        run, x, _ = self.number_run(ids=rows)
        fresh = self.events("fresh.csv", x[:50], id=rows[:50], event=[70001 + i for i in range(50)])
        for name, more in (("own.csv", ()), ("average.csv", self.AVERAGE)):
            report = self.apply(run, fresh, name, more=more)
            self.assertEqual((report["compared_by"], report["training_manifest_matches"], report["warnings"]), (["event key"], 0, []))
            self.assertTrue(any("row numbers" in n for n in report["not_checked"]))
        known = self.events("known.csv", x[:50], id=rows[:50], event=[100 + i for i in range(50)])  # the key still tells
        self.assertEqual(self.apply(run, known, "x.csv", code=1, more=self.AVERAGE)["training_events"], 50)
        # folds of a manifest: the numbers could also be event numbers, so there is a warning in place of the refusal
        run, x, _ = self.manifest_run(rows[:200], name="blocks")
        table = self.events("moved.csv", x[:50], run=[900] * 50, event=rows[:50])
        for name, more in (("own2.csv", ()), ("average2.csv", self.AVERAGE)):
            report = self.apply(run, table, name, more=more)
            self.assertGreater(report["events_in_another_fold"], 10)
            self.assertTrue(any("row numbers" in w for w in report["warnings"]))
            self.assertTrue(any("row numbers" in n for n in report["not_checked"]))

    def test_event_numbers_as_ids_of_a_formula_run(self):
        """Ids 0 to n-1 that are the event numbers are no row numbers."""
        x, label = self.sample(300, 4)
        numbers = [str(i) for i in range(300)]
        run, _ = make_run(self.folder / "run", x, label, numbers, [i % 2 for i in range(300)], ids=numbers,
                          method="event number mod 2", key_columns=["event"], key_forms=["integer"])
        table = self.events("moved.csv", x[:9], original=numbers[:9], event=[7000 + i for i in range(1, 10)])
        self.refused_in_both_rules(run, table, 9, more=("--id-column", "original"))

    def test_missing_key_column_is_named(self):
        run, x, groups, _, _ = self.group_run("hash", ids=[json.dumps([str(1 + i % 40), str(i)]) for i in range(4000)])
        report = self.apply(run, self.events("events.csv", x[:9], id=list("abcdefghi"), run=groups[:9]))
        self.assertEqual(report["compared_by"], ["group", "id"])
        self.assertTrue(any("['event']" in n for n in report["not_checked"]))

    def test_the_message_names_what_matched_and_a_remedy_that_helps(self):
        numbers = [str(10_000 + i) for i in range(200)]
        run, x, _ = self.manifest_run(numbers)
        table = self.events("key.csv", x[:50], uid=[f"b{i}" for i in range(50)], run=[900] * 50, event=numbers[:50])
        report = self.apply(run, table, code=1, more=["--id-column", "uid"])
        self.assertEqual(list(report["moved_by"]), ["event key"])
        self.assertIn("by the event key, for example '100", report["reason"])
        self.assertNotIn("--id-column", report["reason"])
        named, x, _ = self.manifest_run([f"t{i}" for i in range(200)], name="named")
        table = self.events("id.csv", x[:50], id=[f"t{i}" for i in range(50)], run=[900] * 50, event=list(range(50)))
        report = self.apply(named, table, code=1)
        self.assertEqual(list(report["moved_by"]), ["id"])
        self.assertIn("by the id, for example 't", report["reason"])
        self.assertIn("--id-column", report["reason"])

    def test_average_warns_for_every_match_with_numbers_that_may_be_rows(self):
        run, x, _ = self.manifest_run([str(i) for i in range(200)])
        same = [i for i in range(200) if hashed(str(i), 2) == i % 20 // 10][:50]  # the fold of the hash is that of the training
        table = self.events("same.csv", x[same], run=[900] * 50, event=same)
        report = self.apply(run, table, more=self.AVERAGE)
        self.assertEqual((report["uncertain_matches"], report["events_in_another_fold"]), (50, 0))
        self.assertTrue(any("50 event(s)" in w and "average" in w for w in report["warnings"]))
        self.assertFalse(any("row numbers" in w for w in self.apply(run, table, "own.csv")["warnings"]))

    def test_names_shared_between_simulation_and_data(self):
        """A simulated event is no training event of a run on data, and the reverse: a statement, no refusal."""
        numbers = [str(10_000 + i) for i in range(200)]
        for trained, sample, more in (("data", "simulation", ()), ("simulation", "data", ("--region", "control"))):
            run, x, _ = self.manifest_run(numbers, name=f"on_{trained}", kind=trained)
            table = self.events(f"{trained}.csv", x[:50], run=[900] * 50, event=numbers[:50])
            for rule, extra in (("own", ()), ("average", self.AVERAGE)):
                report = self.apply(run, table, f"{trained}_{rule}.csv", kind=sample, more=[*more, *extra])
                self.assertEqual(report["training_manifest_matches"], 50)
                self.assertFalse([w for w in report["warnings"] if "got their fold from" not in w])
                self.assertTrue(any("50 event(s) share" in n for n in report["not_checked"]))
        for trained, sample, more in (("mixed", "simulation", ()), ("mixed", "data", ("--region", "control")),
                                      ("data", "data", ("--region", "control")), (None, "simulation", ())):
            run, x, _ = self.manifest_run(numbers, name=f"{trained}_{sample}", kind=trained)
            self.apply(run, self.folder / "data.csv", "x.csv", kind=sample, code=1, more=more)

    def test_recorded_meaning_of_the_ids(self):
        """The optional field id_column of the run replaces the judgement from the form of the ids."""
        rows = [str(i) for i in range(200)]
        run, x, _ = self.manifest_run(rows, name="number", id_column={"name": "number", "kind": "column"})
        moved = self.events("moved.csv", x[:50], id=[f"v{i}" for i in range(50)], number=rows[:50], run=[900] * 50,
                            event=list(range(5000, 5050)))  # the column number is found although the id is another column
        self.assertEqual(list(self.apply(run, moved, code=1)["moved_by"]), ["id"])
        table = self.events("without.csv", x[:50], run=[900] * 50, event=rows[:50])
        self.assertTrue(any("'number'" in n for n in self.apply(run, table)["not_checked"]))
        for name in (None, "event"):  # the name may be set for every kind
            run, x, _ = self.manifest_run(rows, name=f"keys_{name}", id_column={"name": name, "kind": "event-key"})
            self.assertIn("event key", self.apply(run, table, "x.csv", code=1)["moved_by"])
        for wrong in ("event", {"name": None, "kind": "column"}, {"name": 3, "kind": "event-key"}, {"name": "event", "kind": "key"}):
            summary = checks.strict_json(run)
            other = run.with_name("other.json")
            other.write_text(json.dumps({**summary, "id_column": wrong}))
            self.assertIn("id_column", self.apply(other, table, "x.csv", code=2)["error"])
        run, x, _ = self.manifest_run(rows, name="rows", id_column={"name": None, "kind": "row-number"})
        report = self.apply(run, table, "rows.csv")
        self.assertEqual(report["compared_by"], ["group"])
        self.assertFalse([w for w in report["warnings"] if "got their fold from" not in w])

    # ------------------------------------------------ the text of a name in every stored type

    def variants(self, numbers):
        """The same numbers as every type that the reader can return: name -> array."""
        import numpy as np
        found = {t: np.array(numbers).astype(t) for t in ("float64", "float32", "float16")}
        plain = [str(int(v)) if v == int(v) else repr(v) for v in numbers]
        found |= {"text": np.array(plain), "text with spaces": np.array([f" {p} " for p in plain]),
                  "text with a further zero": np.array([p + "0" if "." in p else "0" + p for p in plain])}
        if all(v == int(v) for v in numbers):
            found |= {t: np.array(numbers).astype(t) for t in ("int8", "uint8", "int64", "uint64")}
            found |= {"text with a zero fraction": np.array([p + ".0" for p in plain]), "text with a plus": np.array(["+" + p for p in plain])}
        else:
            found["text with an exponent"] = np.array([f"{round(v * 100)}e-2" for v in numbers])
            found["single precision with 9 digits"] = np.array([f"{v:.9g}" for v in np.array(numbers, dtype=np.float32)])
            found["one bit up"] = np.nextafter(np.array(numbers), np.inf)
        return found

    def test_every_stored_type_gives_the_training_fold_or_is_refused(self):
        """The training sample itself with its group, event number or id in each type: no event may be scored by a model that saw it.
        The table is recorded in docs/dev/hep-ml/lanes/c1/name-types.md."""
        import numpy as np
        rows = 120
        fractions = [round(0.15 + 0.1 * i, 2) for i in range(rows)]
        integers = [float(i) for i in range(rows)]
        exact = {"float64", "text", "text with spaces"}
        accepted = {"fractions": exact, "integers": exact | {"float32", "float16", "int8", "uint8", "int64", "uint64",
                                                             "text with a zero fraction"}}
        x, label = self.sample(rows, 31)
        for content, numbers in (("fractions", fractions), ("integers", integers)):
            texts = [str(int(v)) if content == "integers" else repr(v) for v in numbers]
            for role in ("group", "event", "id"):
                if role == "event":
                    fold = [int(q) % 2 if content == "integers" else hashed(q, 2) for q in texts]
                    how = {"method": "event number mod 2" if content == "integers" else "sha256(event key) mod 2",
                           "key_forms": ["integer" if content == "integers" else "text"]}
                    run, problems = make_run(self.folder / f"{content}_{role}", x, label, texts, fold, key_columns=["event"], **how)
                else:
                    groups = texts if role == "group" else [str(500 + i) for i in range(rows)]
                    fold = [hashed(json.dumps(["group", "s", g]), 2) for g in groups]
                    run, problems = make_run(
                        self.folder / f"{content}_{role}", x, label, None, fold, groups=groups, group_columns=["run"], salt="s",
                        method="group hash mod 2", key_columns=["event"], key_forms=["integer"], ids=texts if role == "id" else None,
                        id_column={"name": "id", "kind": "column"}, assignment={
                            "mode": "hash", "salt": "s", "seed": None, "folds": 2, "fractions": None, "group_columns": ["run"],
                            "case_sensitive": False, "tool_version": "0"})
                self.assertEqual(problems, [])
                for name, stored in self.variants(numbers).items():
                    with self.subTest(content=content, role=role, type=name):
                        columns = {"event": np.arange(rows), "run": np.full(rows, 900), {"group": "run"}.get(role, role): stored}
                        path = self.folder / "table.npz"
                        np.savez(path, pt=x[:, 0], eta=x[:, 1], **columns)
                        out = f"{content}_{role}_{name.replace(' ', '_')}.csv"
                        if name not in accepted[content]:
                            self.assertIn("column", self.apply(run, path, out, code=2)["error"])
                        elif role == "id":  # another run number: every event is known by its id only
                            self.assertEqual(self.apply(run, path, out, code=1, more=self.AVERAGE)["training_events"], rows)
                        else:
                            self.assertEqual(self.apply(run, path, out)["training_manifest_matches"], rows)
                            self.assert_same([int(r["fold"]) for r in read_csv(self.folder / out)], fold)

    def test_other_names_in_doubtful_types(self):
        import numpy as np
        run, x, *_ = self.group_run("hash")  # groups 1 to 40

        def table(name, **columns):
            rows = len(next(iter(columns.values())))
            np.savez(self.folder / f"{name}.npz", id=[f"n{i}" for i in range(rows)], event=np.arange(9000, 9000 + rows), pt=x[:rows, 0], eta=x[:rows, 1], **columns)
            return self.folder / f"{name}.npz"
        self.assertIn("float32", self.apply(run, table("unknown", run=np.array([0.5, 90.25], dtype=np.float32)), code=2)["error"])
        self.apply(run, table("double", run=np.array([0.5, 90.25])), "double.csv")
        self.assertIn("holds flags", self.apply(run, table("flags", run=np.array([True, False])), "x.csv", code=2)["error"])
        # an id that no manifest confirms, and negative zero
        self.assertIn("'uid'", self.apply(run, table("uid", run=np.array([1, 2]), uid=np.array([0.5, 1.5], dtype=np.float32)), "x.csv",
                                          code=2, more=["--id-column", "uid"])["error"])
        self.apply(run, table("zero", run=np.array([-0.0, 0.0])), "zero.csv")
        self.assertEqual([int(r["fold"]) for r in read_csv(self.folder / "zero.csv")], [hashed(json.dumps(["group", "s1", "0"]), 3)] * 2)

    def test_training_names_from_a_narrow_type(self):
        """The run was trained on float32 groups: its texts are the long ones, and 0.15 in double precision is another text."""
        import numpy as np
        rows = 120
        x, label = self.sample(rows, 31)
        single = np.array([0.15 + 0.1 * i for i in range(rows)], dtype=np.float32)
        groups = [repr(v) if v != int(v) else str(int(v)) for v in single.tolist()]
        fold = [hashed(json.dumps(["group", "s", g]), 2) for g in groups]
        run, _ = make_run(self.folder / "run", x, label, None, fold, groups=groups, group_columns=["run"], salt="s",
                          method="group hash mod 2", key_columns=["event"], key_forms=["integer"], assignment={
                              "mode": "hash", "salt": "s", "seed": None, "folds": 2, "fractions": None, "group_columns": ["run"],
                              "case_sensitive": False, "tool_version": "0"})
        for name, values, code in (("single", single, 0), ("double", np.array([round(float(v), 2) for v in single]), 2)):
            np.savez(self.folder / f"{name}.npz", event=np.arange(rows), run=values, pt=x[:, 0], eta=x[:, 1])
            self.apply(run, self.folder / f"{name}.npz", f"{name}.csv", code=code)
        self.assert_same([int(r["fold"]) for r in read_csv(self.folder / "single.csv")], fold)

    # ------------------------------------------------ names compared by value

    def hash_run(self, name, groups, **more):
        """A small run with folds by the hash of its groups; the rules on names do not depend on the models."""
        x, label = self.sample(len(groups), 5)
        fold = [hashed(json.dumps(["group", "s", g]), 2) for g in groups]
        run, _ = make_run(self.folder / name, x, label, None, fold, groups=groups, group_columns=["run"], salt="s", depth=1, trees=1,
                          method="group hash mod 2", key_columns=["event"], key_forms=["integer"], domain=False, assignment={
                              "mode": "hash", "salt": "s", "seed": None, "folds": 2, "fractions": None, "group_columns": ["run"],
                              "case_sensitive": False, "tool_version": "0"}, **more)
        return run, x, fold

    @staticmethod
    def training_values(rng):
        """(name, distinct training numbers) of many kinds, new ones for every round."""
        import numpy as np
        count, step = 30, float(rng.choice([0.1, 0.05, 0.01, 0.025, 1 / 3]))
        start = float(np.round(rng.uniform(-3, 3), 2))
        yield "grid", np.array([start + step * i for i in range(count)]).round(6)
        yield "grid through zero", np.array([step * (i - 15) for i in range(count)]).round(6)
        yield "steps of 0.01 at 1000", np.array([1000 + 0.01 * i for i in range(count)]).round(2)
        digits = int(rng.integers(2, 8))
        yield f"{digits} decimals", np.unique(rng.uniform(0, 10.0 ** int(rng.integers(-1, 4)), count).round(digits))
        yield "17 digits", np.unique(rng.normal(size=count) * 10.0 ** rng.integers(-4, 5, count))
        yield "single precision", np.unique(rng.uniform(0, 100, count).astype(np.float32).astype(float))
        yield "half precision", np.unique(rng.uniform(0, 100, count).astype(np.float16).astype(float))
        yield "whole numbers", np.arange(count, dtype=float) + int(rng.integers(0, 1000))

    @staticmethod
    def stored_forms(numbers, rng):
        """(name, column) with the same numbers in other types, texts and arithmetic."""
        import numpy as np
        single, half = numbers.astype(np.float32), numbers.astype(np.float16)
        yield from (("float64", numbers), ("float32", single), ("float16", half), ("float32 to float64", single.astype(float)),
                    ("float16 to float64", half.astype(float)), ("float32 text", np.array([str(v) for v in single])),
                    ("float16 text", np.array([str(v) for v in half])), ("float32 with 9 digits", np.array([f"{v:.9g}" for v in single])),
                    ("float16 with 9 digits", np.array([f"{v:.9g}" for v in half])), ("repr", np.array([repr(v) for v in numbers.tolist()])))
        for digits in range(1, 18):
            yield f"{digits} digits", np.array([f"{v:.{digits}g}" for v in numbers])
            yield f"exponent, {digits} digits", np.array([f"{v:.{digits - 1}{rng.choice(['e', 'E'])}}" for v in numbers])
            yield f"{digits} decimals", np.array([f"{v:.{digits}f}" for v in numbers])
        yield "plus sign", np.array([f"{v:+.17g}" for v in numbers])
        yield "zeros in front", np.array([f"{v:025.12f}" for v in numbers])
        yield "zeros behind", np.array([f"{v:.12f}000" for v in numbers])
        yield "spaces", np.array([f" {v!r}  " for v in numbers.tolist()])
        steps = np.concatenate([[numbers[0]], np.diff(numbers)])
        yield "sum of steps", np.cumsum(steps)
        yield "sum of steps in single precision", np.cumsum(steps.astype(np.float32)).astype(float)
        yield "scaled and back", numbers * 0.1 / 0.1
        yield "shifted and back", (numbers + 0.3) - 0.3
        yield "one bit up", np.nextafter(numbers, np.inf)

    def read_names(self, run, column, x, id_column=None):
        """The first pass of the script on one table: (Sample, None) or (None, reason of the rejection)."""
        import argparse
        import numpy as np
        sys.path.insert(0, str(SCRIPTS))
        import apply_bdt
        columns = {"event": np.arange(len(column)), "run": column}
        path = self.folder / "names.npz"
        np.savez(path, **columns)
        args = argparse.Namespace(events=path, id_column=id_column, chunk_rows=1000, tree=None, fold_rule="own-fold", sample_kind="simulation")
        try:
            return apply_bdt.Sample(run, args, list(columns)), None
        except apply_bdt.InputError as exc:
            return None, str(exc)

    def test_random_forms_of_training_groups_get_their_fold_or_are_refused(self):
        """Every row is an event of the training sample. A wrong fold is allowed only where the stored text has lost the value; then
        the event counts as one of an unknown group, unless the shortened text is another training text."""
        import numpy as np
        sys.path.insert(0, str(SCRIPTS))
        import apply_bdt
        rounds = int(os.environ.get("HEPML_NAME_ROUNDS", "6"))
        rng = np.random.default_rng(int(os.environ.get("HEPML_NAME_SEED", "11")))
        cases = {"right": 0, "refused": 0, "value lost, reported": 0, "value lost, another training text": 0}
        for turn in range(rounds):
            for kind, numbers in self.training_values(rng):
                texts = [str(int(v)) if v == int(v) else repr(v) for v in numbers.tolist()]
                if len({hashed(json.dumps(["group", "s", g]), 2) for g in texts}) < 2:
                    continue  # few distinct numbers, all in one fold: no run
                path, x, fold = self.hash_run(f"r{turn}_{kind}".replace(" ", "_"), texts)
                run = apply_bdt.TrainingRun(path)
                with np.errstate(over="ignore"):
                    images = [numbers, numbers.astype(np.float32).astype(float), numbers.astype(np.float16).astype(float)]
                for form, column in self.stored_forms(numbers, rng):
                    where = f"{turn} {kind}, {form}: {texts[:2]} as {column[:2].tolist()}"
                    sample, reason = self.read_names(run, column, x)
                    if sample is None:
                        self.assertIn("column 'run'", reason, where)
                        cases["refused"] += 1
                        continue
                    wrong = np.array(sample.folds) != np.array(fold)
                    if not wrong.any():
                        cases["right"] += 1
                        continue
                    stored = column.astype(float)
                    near = np.maximum(1e-6 * np.abs(images), 1e-3 * np.diff(np.sort(numbers)).min())  # the tolerances of the card
                    kept = (np.abs(stored - images) <= near).any(axis=0)
                    names = [apply_bdt.canonical_key(v) for v in column.tolist()]
                    unknown = np.array([n not in texts for n in names])
                    # printed with few digits, 1000.01 is the training text 1000; after a change of the type this is refused
                    kept &= unknown | (not form.endswith(("digits", "decimals")) or "float" in form)
                    self.assertFalse((wrong & kept).any(), f"{where}: {int((wrong & kept).sum())} events in a wrong fold")
                    report = sample.unknown_group_report()
                    self.assertEqual(report["events"], int(unknown.sum()), where)
                    self.assertLess(report["training_groups_found"], report["training_groups"], where)  # always a sign for the user
                    cases["value lost, reported" if unknown[wrong].all() else "value lost, another training text"] += 1
        if "HEPML_NAME_ROUNDS" in os.environ:
            print(json.dumps({"rounds": rounds, "cases": cases}), file=sys.stderr)
        self.assertGreater(min(cases["right"], cases["refused"]), 100, cases)

    def test_new_groups_on_the_training_grid(self):
        """Steps of 0.01 at 1000: a new neighbor is accepted, except the half-precision value of a training group."""
        import numpy as np
        sys.path.insert(0, str(SCRIPTS))
        import apply_bdt
        path, x, _ = self.hash_run("grid", [repr(round(1000.01 + 0.01 * i, 2)) for i in range(40)])
        run, refused = apply_bdt.TrainingRun(path), []
        for i in range(100):
            value = round(1000.41 + 0.01 * i, 2)
            sample, reason = self.read_names(run, np.array([value] * 2), x)
            if sample is None:
                self.assertIn("give it a name that is not a number near", reason)
                refused.append(value)
            else:
                self.assertEqual(sample.unknown_group_report()["events"], 2)
        self.assertEqual(refused, [1000.5])
        self.assertEqual(self.read_names(run, np.array(["g1000.50"]), x)[1], None)
        # a relative tolerance is empty at zero: 1e-3 of the training step (0.1) holds there
        path, x, _ = self.hash_run("zero", [f"{0.1 * i:.1g}" for i in range(-10, 11)])
        run = apply_bdt.TrainingRun(path)
        for noise in (5.55e-17, -5.55e-17, 9e-5):
            self.assertIn("give it a name that is not a number near", self.read_names(run, np.array([noise] * 2), x)[1] or "accepted")
        for value in (0.05, 2e-4):
            self.assertEqual(self.read_names(run, np.array([value] * 2), x)[1], None)
        # neighboring whole numbers, also large ones, are other names
        path, x, _ = self.hash_run("whole", [str(2 ** 53 + 2 * i) for i in range(40)])
        run = apply_bdt.TrainingRun(path)
        self.assertEqual(self.read_names(run, np.array([2 ** 53 + 2 * i + 1 for i in range(40)]), x)[1], None)
        self.assertIn("'9007199254740992'", self.read_names(run, np.array(["09007199254740992"]), x)[1])

    def test_rounding_that_gives_another_training_text(self):
        """Half precision makes 1000.01 the training text 1000: only an id can tell the events apart."""
        import numpy as np
        path, x, _ = self.hash_run("run", [repr(round(1000 + 0.01 * i, 2)) if i else "1000" for i in range(20)])
        half = np.array([1000 + 0.01 * i for i in range(20)]).astype(np.float16).astype(float)
        np.savez(self.folder / "half.npz", event=np.arange(20), run=half, uid=[f"n{i}" for i in range(20)], old=[f"t{i}" for i in range(20)],
                 pt=x[:, 0], eta=x[:, 1])
        self.assertIn("half precision", self.apply(path, self.folder / "half.npz", code=2)["error"])
        report = self.apply(path, self.folder / "half.npz", more=["--id-column", "uid"])
        self.assertTrue(any("half precision" in w for w in report["warnings"]))
        self.assertIn("moved_events", self.apply(path, self.folder / "half.npz", "x.csv", code=1, more=["--id-column", "old"]))

    def test_events_in_unknown_groups_are_always_stated(self):
        import numpy as np
        path, x, _ = self.hash_run("run", [repr(round(0.15 + 0.1 * (i % 20), 2)) for i in range(100)])

        def scored(name, column):
            np.savez(self.folder / f"{name}.npz", event=np.arange(len(column)), run=column, pt=x[:len(column), 0], eta=x[:len(column), 1])
            res = call("apply_bdt.py", "--run-summary", path, "--events", self.folder / f"{name}.npz", "--sample-kind", "simulation", "--out",
                       self.folder / f"{name}.csv", "--status", "synthetic")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            return json.loads(res.stdout)["unknown_groups"], res.stderr
        known, message = scored("same", np.array([round(0.15 + 0.1 * (i % 20), 2) for i in range(100)]))
        self.assertEqual(known, {"events": 0, "share": 0.0, "groups": 0, "training_groups_found": 20, "training_groups": 20,
                                 "examples": []})
        self.assertIn("0 of 100 events (0%)", message)
        unknown, message = scored("comma", np.array(["0,25", "0,25", "7.5", "0.15"]))
        self.assertEqual((unknown["events"], unknown["share"], unknown["groups"]), (3, 0.75, 2))
        self.assertEqual(unknown["examples"], [{"group": "0,25", "nearest_training_group": "0.25"},
                                               {"group": "7.5", "nearest_training_group": "2.05"}])
        self.assertIn("3 of 4 events (75%) are in 2 group(s) that the training did not have: '0,25' (nearest in the training: '0.25')", message)

    # ------------------------------------------------ bias of a mixed rule

    def test_own_fold_keeps_the_efficiency_and_the_average_does_not(self):
        """Study E3 of the task: the cut for 10% signal efficiency, set on independent events with own-fold scores."""
        import numpy as np
        rng = np.random.default_rng(12)
        rows, features = 8000, [f"f{j}" for j in range(8)]
        label = np.arange(rows) // 2 % 2  # both classes in both folds
        x = rng.normal(size=(rows, 8)) + 0.3 * label[:, None]
        run, problems = make_run(self.folder / "run", x, label, [str(i) for i in range(rows)], [i % 2 for i in range(rows)],
                                 method="event number mod 2", key_columns=["event"], key_forms=["integer"], depth=6, trees=300,
                                 features=features, domain=False)
        self.assertEqual(problems, [])
        n = 100_000
        scores = {}
        for part, start in (("cut", 10 ** 6), ("check", 2 * 10 ** 6)):
            signal = rng.normal(size=(n, 8)) + 0.3
            np.savez(self.folder / f"{part}.npz", event=np.arange(start, start + n), **dict(zip(features, signal.T)))
            self.apply(run, self.folder / f"{part}.npz", f"{part}.csv")
            scores[part] = np.array([float(r["score"]) for r in read_csv(self.folder / f"{part}.csv")])
        self.apply(run, self.folder / "check.npz", "average.csv", more=["--fold-rule", "average", "--reason", "study of the bias"])
        average = np.array([float(r["score"]) for r in read_csv(self.folder / "average.csv")])
        cut = np.quantile(scores["cut"], 0.9)
        sigma = math.sqrt(2 * 0.1 * 0.9 / n)
        self.assertLess(abs(np.mean(scores["check"] > cut) - 0.1), 3 * sigma)
        self.assertLess(np.mean(average > cut), 0.1 - 10 * sigma)

    # ------------------------------------------------ files of the run

    def test_moved_and_changed_files(self):
        run, x, numbers = self.number_run()
        events = self.events("events.csv", x, event=numbers)
        self.apply(run, events, "first.csv")
        shutil.move(self.folder / "run", self.folder / "archive")
        moved = self.folder / "archive" / "run_summary.json"
        self.apply(moved, events, "second.csv")
        self.assertEqual((self.folder / "first.csv").read_bytes(), (self.folder / "second.csv").read_bytes())
        for name in ("model_fold1.json", "fold_manifest.json", "domain_model_0.json"):
            path = self.folder / "archive" / name
            content = path.read_bytes()
            path.write_bytes(content[:-1] + b" " + content[-1:])  # still valid JSON with the same meaning
            self.assertIn("hash", self.apply(moved, events, code=1)["reason"], name)
            path.unlink()
            self.assertIn("not found", self.apply(moved, events, code=2)["error"], name)
            path.write_bytes(content)

    def test_recorded_rule_must_fit_the_manifest(self):
        run, x, numbers = self.number_run()
        summary = checks.strict_json(run)
        events = self.events("events.csv", x, event=numbers)
        summary["folds"]["method"] = "sha256(event key) mod 3"
        run.write_text(json.dumps(summary))
        self.assertIn("does not give the folds", self.apply(run, events, code=1)["reason"])

    def test_feature_names_and_rounds_must_fit_the_models(self):
        run, x, numbers = self.number_run()
        text = run.read_text()
        events = self.events("events.csv", x, event=numbers)
        for key, value, exit_code in (("features", ["eta", "pt"], 1), ("rounds_per_fold", [20, 20, 21], 1), ("rounds_per_fold", [20, 0, 20], 1)):
            run.write_text(json.dumps({**json.loads(text), key: value}))
            self.apply(run, events, code=exit_code)

    def test_older_run_without_the_new_fields(self):
        later_fields = ("key_columns", "key_forms", "rounds_per_fold", "training_sample_kind", "missing_rates", "domain_models",
               "fold_group_columns")
        run, x, numbers = self.number_run()
        old, *_ = self.number_run(name="old", drop=later_fields)
        events = self.events("events.csv", x, event=numbers)
        self.apply(run, events, "present.csv")
        report = self.apply(old, events, "older.csv")
        present, older = read_csv(self.folder / "present.csv"), read_csv(self.folder / "older.csv")
        self.assert_same([(r["id"], r["fold"], r["score"]) for r in older], [(r["id"], r["fold"], r["score"]) for r in present])
        text = " ".join(report["not_checked"])
        for part in ("key columns and forms", "rounds_per_fold", "training_sample_kind", "missing_rates", "domain models"):
            self.assertIn(part, text)
        self.assertEqual({r["out_of_domain"] for r in older}, {"0"})  # the ranges are the whole check

    def test_older_run_with_mixed_keys(self):
        x, label = self.sample(300, 4)
        keys = [str(i) if i % 2 else f"a{i}" for i in range(300)]
        run, _ = make_run(self.folder / "run", x, label, keys, [hashed(k, 2) for k in keys], method="sha256(event key) mod 2",
                          key_columns=["event"], key_forms=["text"], drop=("key_columns", "key_forms"))
        self.assertIn("mix integers", self.apply(run, self.events("e.csv", x[:3], event=[1, 2, 3]), code=1)["reason"])

    # ------------------------------------------------ table

    def test_ids_and_kept_columns(self):
        run, x, _ = self.number_run()
        big = [str(2 ** 53 + 1 + i) for i in range(4)]
        columns = {"name": [f"n,{i}" for i in range(4)], "period": ["001", "1.0", " 1", '"q"'], "count": big, "label": [0, 1, 0, 1]}
        events = self.events("events.csv", x[:4], event=big, **columns)
        self.apply(run, events, more=["--id-column", "name", "--keep-columns", "count,pt,period,label"])
        rows = read_csv(self.folder / "scores.csv")
        self.assertEqual(list(rows[0]), ["id", "fold", "score", "out_of_domain", "ood_reasons", "count", "pt", "period", "label"])
        self.assertEqual([(r["id"], r["count"], r["period"]) for r in rows], list(zip(columns["name"], big, columns["period"])))
        self.assertEqual([r["pt"] for r in rows], [repr(v) for v in x[:4, 0].tolist()])  # a feature that is also kept
        self.assertEqual([int(r["fold"]) for r in rows], [int(b) % 3 for b in big])
        for names in ("score", "score_up", "calibrated_score", "fold", "id", "count,count", "absent"):
            self.apply(run, events, "x.csv", code=2, more=["--id-column", "name", "--keep-columns", names])

    def test_stored_types_of_kept_columns(self):
        import numpy as np
        run, x, _ = self.number_run()
        np.savez(self.folder / "e.npz", event=np.arange(3), pt=x[:3, 0], eta=x[:3, 1], flag=np.array([True, False, True]),
                 number=np.array([2 ** 53 + 1, -1, 0]), weight=np.array([0.1, 1e-300, -2.0]), hits=np.zeros((3, 2)))
        self.apply(run, self.folder / "e.npz", more=["--keep-columns", "flag,number,weight"])
        self.assertEqual([[r[c] for r in read_csv(self.folder / "scores.csv")] for c in ("flag", "number", "weight")],
                         [["1", "0", "1"], ["9007199254740993", "-1", "0"], ["0.1", "1e-300", "-2.0"]])
        self.assertIn("more than one value", self.apply(run, self.folder / "e.npz", "x.csv", code=2, more=["--keep-columns", "hits"])["error"])

    def test_float_columns_that_no_longer_name_an_event(self):
        """2^24 in single, 2^11 in half and 2^53 in double precision: from there on neighboring integers become equal."""
        import numpy as np
        run, x, _ = self.number_run()
        for kind, limit in ((np.float16, 2 ** 11), (np.float32, 2 ** 24), (np.float64, 2 ** 53)):
            for name, last, code in (("below", limit - 1, 0), ("at", limit, 2)):
                with self.subTest(kind=kind.__name__, name=name):
                    path = self.folder / f"{kind.__name__}_{name}.npz"
                    np.savez(path, event=np.array([5, last], dtype=kind), row=["a", "b"], pt=x[:2, 0], eta=x[:2, 1])
                    report = self.apply(run, path, f"{path.stem}.csv", code=code, more=["--id-column", "row"])
                    if code:
                        self.assertIn("event", report["error"])
                    else:
                        self.assertEqual([int(r["fold"]) for r in read_csv(self.folder / f"{path.stem}.csv")], [2, last % 3])
        groups, x, *_ = self.group_run("hash", name="groups")
        np.savez(self.folder / "g.npz", run=np.array([2.0 ** 24, 1], dtype=np.float32), id=["a", "b"], pt=x[:2, 0], eta=x[:2, 1])
        self.assertIn("'run'", self.apply(groups, self.folder / "g.npz", "x.csv", code=2)["error"])

    def test_extended_precision_is_refused(self):
        import numpy as np
        if np.finfo(np.longdouble).nmant <= 52:
            return
        run, x, _ = self.number_run()
        np.savez(self.folder / "e.npz", event=np.arange(2), long=np.array([0.1, 1], dtype=np.longdouble), pt=x[:2, 0], eta=x[:2, 1])
        self.assertIn("double precision", self.apply(run, self.folder / "e.npz", code=2, more=["--keep-columns", "long"])["error"])

    # ------------------------------------------------ outputs of runs that meet or end early

    def started(self, run, table, name, *more):
        """A call in the background, once its first part file exists."""
        scoring_run = subprocess.Popen(
            [sys.executable, "-B", str(SCRIPTS / "apply_bdt.py"), "--run-summary", str(run), "--events", str(table), "--sample-kind",
             "simulation", "--out", str(self.folder / name), "--status", "synthetic", "--chunk-rows", "5000", *more],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        end = time.monotonic() + 300
        while scoring_run.poll() is None and not list(self.folder.glob(f".{name}.*.part")) and time.monotonic() < end:
            time.sleep(0.002)
        return scoring_run

    def long_table(self, rows=200_000):
        import numpy as np
        x, _ = self.sample(rows, 21)
        np.savez(self.folder / "long.npz", event=np.arange(10 ** 6, 10 ** 6 + rows), pt=x[:, 0], eta=x[:, 1])
        return self.folder / "long.npz"

    def test_outputs_that_appear_during_the_run_are_kept(self):
        run, *_ = self.number_run()
        table = self.long_table()
        for taken in ("scores.csv", "scores.csv.json"):
            scoring_run = self.started(run, table, "scores.csv")
            (self.folder / taken).write_text("another result")
            stdout_text, _ = scoring_run.communicate()
            self.assertEqual((scoring_run.returncode, json.loads(stdout_text)["status"]), (2, "rejected"), stdout_text)
            self.assertEqual((self.folder / taken).read_text(), "another result")
            self.assertEqual([p.name for p in self.folder.iterdir() if "scores.csv" in p.name], [taken])
            (self.folder / taken).unlink()

    def test_two_runs_with_one_output(self):
        run, *_ = self.number_run()
        table = self.long_table()
        scoring_runs = [self.started(run, table, "scores.csv", *more) for more in ((), self.AVERAGE)]
        outputs = [p.communicate()[0] for p in scoring_runs]
        self.assertEqual(sorted(p.returncode for p in scoring_runs), [0, 2], outputs)
        winner = json.loads(outputs[[p.returncode for p in scoring_runs].index(0)])
        self.assertEqual(checks.strict_json(self.folder / "scores.csv.json")["fold_rule"], winner["fold_rule"])
        self.assertEqual(checks.scored_sample_problems(self.folder / "scores.csv"), [])
        self.assertEqual(sorted(p.name for p in self.folder.iterdir() if "scores.csv" in p.name), ["scores.csv", "scores.csv.json"])

    def test_a_signal_leaves_nothing(self):
        run, *_ = self.number_run()
        table = self.long_table()
        for number in (signal.SIGTERM, signal.SIGINT):
            scoring_run = self.started(run, table, "scores.csv")
            scoring_run.send_signal(number)
            stdout_text, errors = scoring_run.communicate()
            self.assertEqual((scoring_run.returncode, json.loads(stdout_text)["status"]), (3, "incomplete"), stdout_text + errors)
            self.assertIn(number.name, json.loads(stdout_text)["reason"])
            self.assertEqual([p.name for p in self.folder.iterdir() if "scores.csv" in p.name], [])

    def test_a_signal_whose_exception_python_drops(self):
        """It arrives while a __del__ runs, once in the first pass and once after the last chunk: still no scores, exit 3."""
        sys.path.insert(0, str(SCRIPTS))
        import apply_bdt
        run, *_ = self.number_run()
        call = ["--run-summary", str(run), "--events", str(self.long_table(20_000)), "--sample-kind", "simulation", "--out", str(self.folder / "scores.csv"),
                "--status", "synthetic", "--chunk-rows", "5000"]

        class Closing:
            def __del__(self):
                os.kill(os.getpid(), signal.SIGTERM)
                sum(range(1000))
        for place in ("check_exact_numbers", "missing_rate_report"):
            original, dropped, passes = getattr(apply_bdt, place), [], []

            def closing(*arguments):
                if not dropped:
                    del [Closing()][0]
                passes.append(1)
                return original(*arguments)
            text = io.StringIO()
            with self.subTest(place), unittest.mock.patch.object(sys, "unraisablehook", dropped.append), contextlib.redirect_stdout(text), \
                    unittest.mock.patch.object(apply_bdt, place, closing):
                code = apply_bdt.main(call)
                self.assertEqual((code, json.loads(text.getvalue())["status"], len(dropped), len(passes)), (3, "incomplete", 1, 1))
                self.assertIn("SIGTERM", json.loads(text.getvalue())["reason"])
                self.assertEqual(apply_bdt.Interrupted.received, [])
                self.assertEqual([p.name for p in self.folder.iterdir() if "scores.csv" in p.name], [])
                apply_bdt.Interrupted.received.append("SIGINT")  # left by anything before
                again = io.StringIO()  # the next run of this process is another one
                with contextlib.redirect_stdout(again), unittest.mock.patch.object(apply_bdt, place, original):
                    code = apply_bdt.main(call)
                self.assertEqual((code, json.loads(again.getvalue())["rows"]), (0, 20_000))
                (self.folder / "scores.csv").unlink()
                (self.folder / "scores.csv.json").unlink()

    def test_repeated_and_empty_ids(self):
        run, x, _ = self.number_run()
        self.assertIn("twice", self.apply(run, self.events("a.csv", x[:4], event=[1, 2, 3, 1]), code=2,
                                          more=["--chunk-rows", "2"])["error"])
        self.assertIn("empty", self.apply(run, self.events("b.csv", x[:2], id=["a", " "], event=[1, 2]), code=2)["error"])

    def test_unusable_tables(self):
        run, x, _ = self.number_run()
        write_csv(self.folder / "no_feature.csv", {"event": [1], "pt": [1.0]})
        write_csv(self.folder / "no_key.csv", {"pt": [1.0], "eta": [1.0]})
        write_csv(self.folder / "text.csv", {"event": [1], "pt": ["high"], "eta": [1.0]})
        for name in ("no_feature.csv", "no_key.csv", "text.csv"):
            self.apply(run, self.folder / name, code=2)
        # a bad cell in the last chunk: the first chunks are scored already, and still nothing is left
        columns = {"event": list(range(10)), "pt": [0.1] * 9 + ["high"], "eta": [0.1] * 10}
        self.apply(run, write_csv(self.folder / "late.csv", columns), code=2, more=["--chunk-rows", "3"])

    def test_empty_sample(self):
        run, *_ = self.number_run()
        report = self.apply(run, write_csv(self.folder / "none.csv", {"event": [], "pt": [], "eta": []}))
        self.assertEqual((report["rows"], report["warnings"]), (0, ["the sample has no events"]))

    def test_chunks_do_not_change_the_output(self):
        run, x, numbers = self.number_run()
        events = self.events("events.csv", x, event=numbers)
        for rows in (7, 500, 100000):
            self.apply(run, events, f"by_{rows}.csv", more=["--chunk-rows", rows, "--domain-events", "300"])
        contents = {(self.folder / f"by_{rows}.csv").read_bytes() for rows in (7, 500, 100000)}
        self.assertEqual(len(contents), 1)

    # ------------------------------------------------ domain, missing values, fold fractions

    def test_domain_flags(self):
        import numpy as np
        run, x, _ = self.number_run()
        points = np.array([[0.4, 0.3], [50.0, 0.0], [2.5, -2.3], [np.nan, 0.2], [np.inf, 0.1], [1e300, 0.1]])
        events = self.events("events.csv", points, event=list(range(6)))
        report = self.apply(run, events)
        rows = read_csv(self.folder / "scores.csv")
        self.assertEqual([r["out_of_domain"] for r in rows], ["0", "1", "1", "", "1", "1"])
        self.assertIn("range:pt", rows[1]["ood_reasons"])
        self.assertNotIn("range", rows[2]["ood_reasons"])  # inside both ranges, against the correlation
        self.assertEqual([r["score"] == "" for r in rows], [False, False, False, False, True, True])
        self.assertEqual(report["domain"], {"checked": 5, "out_of_domain": 4, "not_checked": 1,
                                            "full_model": {"checked": 3, "flagged": 2}, "range_failures": 3})
        self.assertTrue(any("missing" in w and "'pt'" in w for w in report["warnings"]))
        refused = self.apply(run, events, "x.csv", code=1, more=["--on-out-of-domain", "reject"])
        self.assertEqual(refused["out_of_domain_ids"], ["1", "2", "4", "5"])
        # without the full model the range stays: the others are not checked
        self.apply(run, events, "ranges.csv", more=["--domain-events", "0"])
        self.assertEqual([r["out_of_domain"] for r in read_csv(self.folder / "ranges.csv")], ["", "1", "", "", "1", "1"])

    def test_domain_sample_has_the_declared_size(self):
        run, x, numbers = self.number_run()
        report = self.apply(run, self.events("events.csv", x, event=numbers), more=["--domain-events", "200"])
        self.assertEqual((report["domain"]["full_model"]["checked"], report["domain"]["not_checked"]), (200, 1000))

    def test_only_the_full_model_fraction_is_about_one_percent(self):
        run, *_ = self.number_run(rows=3000)
        x, _ = self.sample(20000, 6)
        domain = self.apply(run, self.events("events.csv", x, event=list(range(5000, 25000))), more=["--domain-events", "4000"])["domain"]
        flags = read_csv(self.folder / "scores.csv")
        full = sum(any(not why.startswith("outside:range:") for why in r["ood_reasons"].split(" | ") if why) for r in flags)
        self.assertEqual(domain["full_model"], {"checked": 4000, "flagged": full})
        self.assertLess(full / 4000, 0.03)
        self.assertGreater(domain["range_failures"], 0)
        self.assertGreater(domain["checked"], 4000)  # range failures among the other events

    def test_nothing_checked_is_no_passed_check(self):
        import numpy as np
        run, x, _ = self.number_run(domain=False, drop=("training_domain", "domain_models"))
        report = self.apply(run, self.events("events.csv", np.array([[1e6, -1e6], [0.1, 0.1]]), event=[1, 2]))
        self.assertEqual([r["out_of_domain"] for r in read_csv(self.folder / "scores.csv")], ["", ""])
        self.assertEqual((report["domain"]["checked"], report["domain"]["not_checked"]), (0, 2))

    def test_sentinel_in_single_precision(self):
        import numpy as np
        x, label = self.sample(600, 1)
        x[::5, 1] = np.nan
        run, problems = make_run(self.folder / "run", x, label, [str(i) for i in range(600)], [i % 2 for i in range(600)],
                                 method="event number mod 2", key_columns=["event"], key_forms=["integer"],
                                 preprocessing=[{"step": "missing-value sentinels to NaN", "features": {"eta": -999.9}}])
        self.assertEqual(problems, [])
        filled = np.where(np.isnan(x), -999.9, x)
        self.apply(run, self.events("events.csv", filled, event=list(range(600))))
        self.assert_same([float(r["score"]) for r in read_csv(self.folder / "scores.csv")],
                         self.direct_scores(run, x, [i % 2 for i in range(600)]).tolist())
        np.savez(self.folder / "single.npz", event=np.arange(600), pt=x[:, 0], eta=filled[:, 1].astype(np.float32))
        self.assertIn("single precision", self.apply(run, self.folder / "single.npz", "x.csv", code=2)["error"])

    def test_the_rule_of_the_training_for_sentinels(self):
        """A run that records single_precision: both forms are missing, whichever was declared. A run without the record: as it was trained."""
        import numpy as np
        x, label = self.sample(600, 1)
        x[::5, 1] = np.nan
        single = float(np.float32(-999.1))
        expected = None
        for number, (declared, stored, record) in enumerate(((-999.1, single, {}), (single, -999.1, {}), (-999.1, single, {
                "rounded_sentinels": {"eta": {"declared": -999.1, "stored": single, "rows": 3}}}), (-9.0, -9.0, {}))):
            run, problems = make_run(self.folder / f"run{number}", x, label, [str(i) for i in range(600)], [i % 2 for i in range(600)],
                                     method="event number mod 2", key_columns=["event"], key_forms=["integer"],
                                     preprocessing=[{"step": "missing-value sentinels to NaN", "features": {"eta": declared}, "single_precision": True}], **record)
            self.assertEqual(problems, [])
            expected = expected or self.direct_scores(run, x, [i % 2 for i in range(600)]).tolist()
            filled = np.where(np.isnan(x[:, 1]), np.where(np.arange(600) % 2, stored, declared), x[:, 1])
            np.savez(self.folder / "events.npz", event=np.arange(600), pt=x[:, 0], eta=filled)
            with self.subTest(declared=declared, record=record):
                report = self.apply(run, self.folder / "events.npz", f"{number}.csv")
                self.assert_same([float(r["score"]) for r in read_csv(self.folder / f"{number}.csv")], expected)
                self.assertEqual(report["missing_rates"]["sample"]["eta"], 0.2)
                said = [w for w in report["warnings"] if "single precision" in w]
                self.assertEqual(len(said), int(declared != stored and not record), report["warnings"])
                self.assertTrue(all(f"60 value(s) are {stored!r}, which equals the sentinel {declared!r}" in w for w in said))
        old = [{"step": "missing-value sentinels to NaN", "features": {"eta": single}}]
        run, _ = make_run(self.folder / "old", x, label, [str(i) for i in range(600)], [i % 2 for i in range(600)],
                          method="event number mod 2", key_columns=["event"], key_forms=["integer"], preprocessing=old)
        np.savez(self.folder / "events.npz", event=np.arange(600), pt=x[:, 0], eta=np.where(np.isnan(x[:, 1]), -999.1, x[:, 1]))
        self.assertEqual(self.apply(run, self.folder / "events.npz", "old.csv")["missing_rates"]["sample"]["eta"], 0)

    def test_fold_fractions(self):
        run, x, _ = self.number_run()
        even = self.events("even.csv", x[:900], event=list(range(5000, 5900)))
        self.assertEqual(self.apply(run, even, "even_scores.csv")["warnings"], [])
        uneven = self.events("uneven.csv", x[:900], event=[3 * i if i % 2 else 3 * i + 1 for i in range(900)])
        self.assertTrue(any("mixture" in w for w in self.apply(run, uneven, "uneven_scores.csv")["warnings"]))

    # ------------------------------------------------ calibration, dependency

    def test_calibration_maps(self):
        run, x, numbers = self.number_run()
        events = self.events("events.csv", x[:50], event=numbers[:50])
        model_hash = checks.strict_json(run)["model_hash"]

        def logit(p):
            return math.log(p / (1 - p))

        def sigmoid(z):
            return 1 / (1 + math.exp(-z))
        cases = {
            "temperature": ({"temperature": 1.7}, None, lambda p: sigmoid(logit(p) / 1.7)),
            "platt": ({"a": 0.8, "b": -0.3}, None, lambda p: sigmoid(0.8 * logit(p) - 0.3)),
            "isotonic": ({"x": [0.0, 1.0], "y": [0.1, 0.7]}, None, lambda p: 0.1 + 0.6 * p),
            "prior": ({"temperature": 2.0}, 3.0, lambda p: sigmoid((logit(p) + math.log(3.0)) / 2.0))}
        for name, (params, ratio, expected) in cases.items():
            document = {"model_hash": model_hash, "prior_shift": {"prior_ratio_change": ratio} if ratio else None,
                        "calibration": {"method": "temperature" if name == "prior" else name, "params": params}}
            path = self.folder / f"{name}.json"
            path.write_text(json.dumps(document))
            self.apply(run, events, f"{name}.csv", more=["--calibration", path])
            for row in read_csv(self.folder / f"{name}.csv"):
                self.assertAlmostEqual(float(row["calibrated_score"]), expected(float(row["score"])), delta=1e-12, msg=name)
        wrong = {"other.json": ({"model_hash": "sha256:" + "0" * 64}, 1), "zero.json": ({"calibration": {"method": "temperature", "params": {"temperature": 0}}}, 2),
                 "classes.json": ({"calibration": {"method": "temperature", "params": {"temperature": 1.0}, "classes": ["a", "b", "c"]}}, 2),
                 "empty.json": ({"calibration": None}, 2)}
        for name, (change, exit_code) in wrong.items():
            (self.folder / name).write_text(json.dumps({**document, **change}))
            self.apply(run, events, "x.csv", code=exit_code, more=["--calibration", self.folder / name])
        (self.folder / "unnamed.json").write_text(json.dumps({**document, "model_hash": None}))
        self.assertTrue(any("model_hash" in w for w in self.apply(
            run, events, "unnamed.csv", more=["--calibration", self.folder / "unnamed.json"])["warnings"]))

    def test_missing_backend(self):
        run, x, numbers = self.number_run()
        events = self.events("events.csv", x[:5], event=numbers[:5])
        blocked = self.folder / "blocked"
        blocked.mkdir()
        (blocked / "xgboost.py").write_text("raise ImportError('blocked for this test')\n")
        report = self.apply(run, events, code=3, env={**os.environ, "PYTHONPATH": str(blocked)})
        self.assertEqual(report["status"], "missing-dependency")
        self.assertIn("pip install", report["install"])

    def test_report_on_data_holds_no_score(self):
        run, x, _ = self.number_run()
        report = self.apply(run, self.events("events.csv", x[:5], event=list(range(5))), kind="data", more=["--region", "sideband"])
        values = [r["score"] for r in read_csv(self.folder / "scores.csv")]
        self.assertFalse([v for v in values if v in json.dumps(report)])
        self.assertEqual((report["status_label"], report["region"]), ("synthetic", "sideband"))


if __name__ == "__main__":
    unittest.main()
