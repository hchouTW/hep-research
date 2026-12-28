"""Join JN-4: a hyperparameter search with the real tools on all sides, for the BDT trainer. The outer folds come from a hash
manifest of make_grouped_splits.py, the scores from train_bdt.py (signed weights, resampled for the classifier), the verdict from
compare_model_runs.py. Oracles: the fold rule written here with hashlib, sums over pairs of events, and a second search whose
outer fold holds other events. SYNTHETIC events. test_join_search_torch.py runs the same checks with the PyTorch trainer."""
import hashlib
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from tests.skills.hep_ml.test_search_hyperparameters import ROOT, Workspace, checks, tool
try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

SPLITTER = ROOT / "skills" / "hep-ml" / "scripts" / "make_grouped_splits.py"
SALT, OUTER = "chain", 2


def metric_by_pairs(y, s, w):
    """The AUC as a sum over all pairs of a signal and a background event."""
    up, down = y == 1, y == 0
    above = (s[up][:, None] > s[down][None, :]) + 0.5 * (s[up][:, None] == s[down][None, :])
    return float((w[up][:, None] * w[down][None, :] * above).sum() / (w[up].sum() * w[down].sum()))


def metric_by_events(y, s, w):
    return math.sqrt(math.fsum(w * (s - y) ** 2) / math.fsum(w))


class SearchChain:
    """The checks, for a class that names a trainer in `config`. The searches of a class are made once."""
    task, config, product = "classification", {}, False  # product: the label follows a * b, which a tree of depth 1 cannot see

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # a batch job does not inherit these, and a network depends on the number of threads
        threads = mock.patch.dict(os.environ, dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "1"))
        threads.start()
        cls.addClassCleanup(threads.stop)
        cls.shared = Workspace("call")
        cls.shared.setUp()
        cls.addClassCleanup(cls.shared.doCleanups)
        cls.table = cls.shared.events(groups=240, product=cls.product)
        if cls.task == "regression":
            cls.table["kind"] = 2.0 * cls.table["a"] + cls.table["b"] + 0.3 * cls.table["c"] ** 2
        # the fold of every group from the written rule (first 16 hexadecimal digits of a SHA-256), without fold_rules.py
        cls.outer = np.array([cls.fold_by_the_rule(g) for g in cls.table["run"].tolist()])
        folder = cls.shared.folder
        np.savez(folder / "events.npz", **cls.table)
        done = subprocess.run([sys.executable, "-B", str(SPLITTER), str(folder / "events.npz"), "--id-column", "event", "--group-column", "run",
                               "--mode", "hash", "--salt", SALT, "--folds", str(OUTER), "--out", str(folder / "folds.json")],
                              capture_output=True, text=True, timeout=300)
        assert done.returncode == 0, done.stdout + done.stderr
        cls.manifest = cls.shared.planned(cls.search_config(), out="local")
        cls.shared.call("run", "--manifest", cls.manifest, "--jobs", 4)
        cls.found = cls.shared.call("collect", "--manifest", cls.manifest)

    @staticmethod
    def fold_by_the_rule(group):
        return int(hashlib.sha256(json.dumps(["group", SALT, str(group)]).encode()).hexdigest()[:16], 16) % OUTER

    @classmethod
    def search_config(cls):
        return {**cls.shared.bdt(split_manifest="folds.json", nested=True, seed=3, objective="rmse" if cls.task == "regression" else "auc",
                                 method="halving"), "fixed": {}, **cls.config}

    def test_every_trial_succeeded_in_both_rounds(self):
        self.assertEqual(self.found["counts"]["ok"], self.found["counts"]["planned"], self.found["failures"])
        self.assertNotIn("warnings", self.found)
        self.assertEqual({(t["search"], t["round"]) for t in self.found["trials"]}, {(s, r) for s in ("all", "outer0", "outer1") for r in (0, 1)})

    def test_folds_follow_the_record_of_the_manifest(self):
        """The hash rule with hashlib alone, against the manifest and against the events that each search was given."""
        manifest = checks.strict_json(self.shared.folder / "folds.json")
        self.assertEqual((manifest["assignment"]["mode"], manifest["assignment"]["salt"]), ("hash", SALT))
        ids = self.table["event"].astype(str)
        for k in range(OUTER):
            self.assertEqual(sorted(map(str, manifest[f"fold{k}"])), sorted(ids[self.outer == k].tolist()))
        for name in ("all", "outer0", "outer1"):
            path = next(p for p in (self.manifest.parent / "samples").glob(f"{name}.*") if p.suffix in (".npz", ".csv"))
            given = tool.table_reader.read_cells(path, ["hpsearch_id"])["hpsearch_id"]
            wanted = ids if name == "all" else ids[self.outer != int(name[5:])]
            self.assertEqual(sorted(map(str, given)), sorted(wanted.tolist()), name)

    def test_events_of_an_outer_fold_do_not_influence_its_search(self):
        """The whole search again, with other features, labels and weights for the events of outer fold 0. Every trial of the
        search that leaves out fold 0 keeps its numbers and its models; the searches that use these events change."""
        other = Workspace("call")
        other.setUp()
        self.addCleanup(other.doCleanups)
        rows, rng = self.outer == 0, np.random.default_rng(17)
        changed = {k: v.copy() for k, v in self.table.items()}
        for name in ("a", "b", "c"):
            changed[name][rows] = rng.normal(3.0, 2.0, rows.sum())
        changed["kind"][rows] = rng.permutation(changed["kind"][rows]) if self.task == "classification" else rng.normal(size=rows.sum())
        changed["weight"][rows] = rng.choice([-0.5, 1.0, 3.0], rows.sum())
        np.savez(other.folder / "events.npz", **changed)
        shutil.copy(self.shared.folder / "folds.json", other.folder)
        manifest = other.planned(self.search_config(), out="local")
        other.call("run", "--manifest", manifest, "--jobs", 4)
        found = other.call("collect", "--manifest", manifest)

        def of(report, search):
            return [t for t in report["trials"] if t["search"] == search]
        self.assertEqual(of(found, "outer0"), of(self.found, "outer0"))
        self.assertEqual(found["searches"]["outer0"], self.found["searches"]["outer0"])
        for search in ("all", "outer1"):
            for one, two in zip(of(found, search), of(self.found, search)):
                self.assertNotEqual(one["objective"], two["objective"], search)
                self.assertFalse(set(one["model_hashes"]) & set(two["model_hashes"]), search)

    def test_chunks_and_local_run_give_the_same_table(self):
        """Two rounds of halving as campaigns through the fake scheduler; the records come from the chunks alone."""
        from tests.adapters.batch_harness import Harness
        config, out = self.shared.configuration(self.search_config(), "batch.json"), self.shared.folder / "batch"
        self.addCleanup(shutil.rmtree, out, ignore_errors=True)
        harness = Harness("slurm")
        self.addCleanup(harness.cleanup)
        for number in (0, 1):
            plan = self.shared.call("plan", "--config", config, "--out-dir", out, "--round", number, "--chunk-size", 2)
            harness.cfg["campaign_dir"] = f"campaign{number}"
            harness.write_config()
            code, report = harness.cli("plan", "--manifest", plan["batch"]["campaign_manifest"], "--cmd", plan["batch"]["worker_command"])
            self.assertEqual((code, report.get("chunks")), (0, math.ceil(plan["trials_in_round"] / 2)), report)
            self.assertEqual(harness.cli("submit", "--submit")[0], 0)
            code, report = harness.cli("status")
            self.assertEqual(code, 0, report)
            for path in (out / "trials").glob(f"*-r{number}-*"):
                path.unlink()
            report = self.shared.call("collect", "--manifest", out / "search.json", "--campaign", harness.dir / f"campaign{number}",
                                      code=0 if number else 3)
            self.assertEqual(report["records_from_campaign"], plan["trials_in_round"])
        self.assertEqual(self.shared.call("collect", "--manifest", out / "search.json"), {**self.found, "confirmations": []})

    def test_confirmation_with_the_scores_of_each_event(self):
        report = self.shared.call("confirm", "--manifest", self.manifest, "--jobs", 4)
        self.assertEqual((report["verdict"], report["unused_events"]["source"]), ("better-than-reference", "outer folds"))
        self.assertEqual(report["winners_of_the_outer_folds"], {k: self.found["searches"][k]["winner"]["params"] for k in ("outer0", "outer1")})
        files = report["event_scores"]
        self.assertEqual(checks.event_score_pair_problems(files["reference"], files["winner"], report["performance"]["metric"]), [])
        order = np.argsort(self.table["event"].astype(str), kind="stable")
        metric = metric_by_events if self.task == "regression" else metric_by_pairs
        pooled = {}
        for arm, path in files.items():
            with np.load(path) as stored:
                scores = {k: stored[k] for k in stored.files}
            replicas = [k for k in scores if k.startswith("score_")]
            self.assertEqual(len(replicas), self.search_config()["confirm"]["replicas"])
            fold = np.array([int(i.split(":")[0][5:]) for i in scores["id"].tolist()])
            performance = report["performance"] if arm == "winner" else report["performance"]["reference"]
            for k in range(OUTER):  # each event once, in its own fold, with its own label, weight and group
                rows = order[self.outer[order] == k]
                for column, name in (("label", "kind"), ("weight", "weight")):
                    np.testing.assert_array_equal(scores[column][fold == k], self.table[name][rows])
                self.assertEqual(scores["group"][fold == k].tolist(), self.table["run"][rows].astype(str).tolist())
                if self.task == "classification":  # ranks inside the fold: their mean is (n + 1) / 2n, with ties too
                    self.assertAlmostEqual(float(scores[replicas[0]][fold == k].mean()), (len(rows) + 1) / (2 * len(rows)), delta=1e-12)
                values = [metric(scores["label"][fold == k], scores[r][fold == k], scores["weight"][fold == k]) for r in replicas]
                self.assertAlmostEqual(performance["per_sample"][f"outer{k}"], sum(values) / len(values), delta=1e-9)
            pooled[arm] = sum(metric(scores["label"], scores[r], scores["weight"]) for r in replicas) / len(replicas)
        gain = pooled["winner"] - pooled["reference"]
        self.assertAlmostEqual(report["comparison"]["difference"], -gain if self.task == "regression" else gain, delta=1e-9)
        done = subprocess.run([sys.executable, "-B", str(tool.COMPARE), "--baseline-events", files["reference"], "--variant-events", files["winner"],
                               "--metric", report["performance"]["metric"], "--seed", "3", "--json"], capture_output=True, text=True, timeout=300)
        by_hand = json.loads(done.stdout)
        middle, widening = by_hand["mean_difference"], math.sqrt(1 + OUTER / (OUTER - 1))
        np.testing.assert_allclose(report["comparison"]["interval"], [middle + widening * (v - middle) for v in by_hand["interval"]], rtol=1e-9)
        self.assertAlmostEqual(report["comparison"]["detectable_effect"], widening * by_hand["minimum_detectable_effect"], delta=1e-9)


BDT = {"halving": {"min_budget": 5, "max_budget": 20, "factor": 4, "candidates": "grid"}, "ranges": {"max_depth": [1, 3], "learning_rate": [0.1, 0.3]},
       "reference": {"max_depth": 1, "n_estimators": 2, "learning_rate": 0.1}}


@unittest.skipUnless(np is not None and importlib.util.find_spec("xgboost"), "xgboost not installed")
class ClassificationBdt(SearchChain, Workspace):
    product, config = True, {**BDT, "trainer_options": {"negative_weights": "resample", "resample_scale": "std"}}


@unittest.skipUnless(np is not None and importlib.util.find_spec("xgboost"), "xgboost not installed")
class RegressionBdt(SearchChain, Workspace):
    task, config = "regression", {**BDT, "trainer_options": {"negative_weights": "abs-train-signed-eval"}}


if __name__ == "__main__":
    unittest.main()
