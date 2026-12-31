"""Tests for the hep-ml training pipeline assets: split gate, run summary, weights, inference domain checks.

Run from the plugin root with python3 -m unittest discover -s tests -t . -v.
Torch-dependent tests skip without PyTorch; the --help tests run under a Python where `import torch` is blocked.
All data are SYNTHETIC: small grouped CSVs written into a temporary directory.
"""
from __future__ import annotations

import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import math
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3] / "skills" / "hep-ml"
ASSETS = ROOT / "assets"
TORCH = importlib.util.find_spec("torch") is not None
TORCHVISION = TORCH and importlib.util.find_spec("torchvision") is not None
YAML = importlib.util.find_spec("yaml") is not None

SUMMARY_KEYS = {"task", "features", "units", "labels", "grouping_key", "split_manifest", "split_manifest_sha256", "split_check",
                "training_domain", "preprocessing", "weights", "model_hash", "checkpoint", "environment", "metrics",
                "scores", "scoring_precision"}
FEATURES = ["pt", "eta", "mass", "iso"]


def run(args, cwd, timeout=300):
    return subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=timeout)


def write_events(directory: Path, n_groups=72, group_size=5, negative_every=0, seed=3):
    """SYNTHETIC grouped events: features shift with the label and with a per-group offset."""
    import random

    rng = random.Random(seed)
    rows, groups = [], {}
    for g in range(n_groups):
        offset = rng.gauss(0, 0.3)
        for k in range(group_size):
            i = g * group_size + k
            label = rng.random() < 0.5
            weight = abs(rng.gauss(1.0, 0.2))
            if negative_every and i % negative_every == 0:
                weight = -weight
            rows.append({"id": f"e{i}", "pt": 40 + 15 * label + 8 * rng.gauss(0, 1) + 5 * offset,
                         "eta": rng.gauss(0, 1.2), "mass": 90 + 20 * label + 10 * rng.gauss(0, 1),
                         "iso": abs(rng.gauss(0.1 - 0.05 * label, 0.05)) + offset * 0.01,
                         "label": int(label), "weight": weight})
            groups[f"e{i}"] = f"run{g}"
    path = directory / "events.csv"
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path, rows, groups


def write_manifest(directory: Path, rows, groups, leak=False, name="splits.json"):
    """Whole groups per split (2/3 train, 1/6 val, 1/6 test); leak=True moves one train event into test."""
    group_ids = sorted({g for g in groups.values()}, key=lambda s: int(s[3:]))
    n = len(group_ids)
    split_of = {g: ("train" if i < 2 * n // 3 else "val" if i < 5 * n // 6 else "test") for i, g in enumerate(group_ids)}
    manifest = {"train": [], "val": [], "test": [], "groups": groups}
    for row in rows:
        manifest[split_of[groups[row["id"]]]].append(row["id"])
    if leak:
        moved = manifest["train"].pop(0)
        manifest["test"].append(moved)
    path = directory / name
    path.write_text(json.dumps(manifest))
    return path, manifest


def train_cmd(data, manifest, out, *extra):
    return [sys.executable, ASSETS / "train_classifier.py", "--device", "cpu", "--data", data,
            "--split-manifest", manifest, "--weight-col", "weight", "--epochs", "3", "--num-workers", "0",
            "--batch-size", "32", "--hidden-dim", "16", "--output-dir", out, *extra]


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainClassifierPipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.dir = Path(cls.tmp.name)
        cls.data, cls.rows, cls.groups = write_events(cls.dir)
        cls.manifest_path, cls.manifest = write_manifest(cls.dir, cls.rows, cls.groups)
        units = cls.dir / "units.json"
        units.write_text(json.dumps({"pt": "GeV", "eta": "", "mass": "GeV", "iso": ""}))
        cls.out = cls.dir / "clean"
        cls.result = run(train_cmd(cls.data, cls.manifest_path, cls.out, "--units", units,
                                   "--grouping-key", "run"), cls.dir)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def summary(self):
        self.assertEqual(self.result.returncode, 0, self.result.stderr)
        return json.loads((self.out / "run_summary.json").read_text())

    def test_split_manifest_hash_recorded_and_change_detected(self):
        """F-08: training records split_manifest_sha256; inference compares it with the manifest it is given."""
        summary = self.summary()
        digest = "sha256:" + hashlib.sha256(self.manifest_path.read_bytes()).hexdigest()
        self.assertEqual(summary["split_manifest_sha256"], digest)
        row = [["in", 50.0, 0.1, 100.0, 0.08]]
        same = json.loads(self.inference(row, "--split-manifest", self.manifest_path).stdout)
        self.assertTrue(same["split_manifest_check"]["match"])
        changed = self.dir / "changed-splits.json"
        doc = json.loads(self.manifest_path.read_text())
        doc["test"].append(doc["train"].pop(0))
        changed.write_text(json.dumps(doc))
        result = self.inference(row, "--split-manifest", changed)
        self.assertEqual(result.returncode, 0, result.stdout)
        out = json.loads(result.stdout)
        self.assertFalse(out["split_manifest_check"]["match"])
        self.assertEqual(out["split_manifest_check"]["recorded"], digest)
        self.assertTrue(any("split manifest" in w for w in out["warnings"]))

    def test_calibration_for_another_model_is_refused(self):
        """F-08: calibration.py records the model hash; inference refuses a calibration made for another model."""
        summary = self.summary()
        val, test = self.out / "val_scores.csv", self.out / "test_scores.csv"
        cal_ok, cal_other = self.dir / "cal-ok.json", self.dir / "cal-other.json"
        for path, model_hash in ((cal_ok, summary["model_hash"]), (cal_other, "sha256:" + "0" * 64)):
            res = run([sys.executable, ASSETS / "calibration.py", "--fit", val, "--eval", test, "--id-col", "id",
                       "--model-hash", model_hash], self.dir)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            doc = json.loads(res.stdout)
            self.assertEqual(doc["model_hash"], model_hash)
            path.write_text(res.stdout)
        row = [["in", 50.0, 0.1, 100.0, 0.08]]
        ok = self.inference(row, "--calibration", cal_ok)
        self.assertEqual(ok.returncode, 0, ok.stdout)
        self.assertEqual(json.loads(ok.stdout)["calibration"]["model_hash"], summary["model_hash"])
        other = self.inference(row, "--calibration", cal_other)
        self.assertEqual(other.returncode, 2, other.stdout)
        refused = json.loads(other.stdout)
        self.assertEqual(refused["status"], "rejected")
        self.assertIn("another model", refused["error"])

    def test_leaky_manifest_refused_before_training(self):
        leaky, _ = write_manifest(self.dir, self.rows, self.groups, leak=True, name="leaky.json")
        out = self.dir / "leaky-out"
        result = run(train_cmd(self.data, leaky, out), self.dir)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("refusing to train", result.stderr)
        self.assertFalse((out / "best.pt").exists())
        self.assertFalse((out / "run_summary.json").exists())
        report = json.loads((out / "split_check.json").read_text())
        self.assertEqual(report["status"], "failed")

    def test_leaky_manifest_with_override_records_fail(self):
        leaky, _ = write_manifest(self.dir, self.rows, self.groups, leak=True, name="leaky2.json")
        out = self.dir / "override-out"
        result = run(train_cmd(self.data, leaky, out, "--allow-unchecked-split", "--epochs", "1"), self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("unchecked split", result.stderr)
        summary = json.loads((out / "run_summary.json").read_text())
        self.assertEqual(summary["split_check"]["result"], "fail")

    def test_data_without_manifest_is_refused(self):
        result = run([sys.executable, ASSETS / "train_classifier.py", "--device", "cpu", "--data", self.data,
                      "--output-dir", self.dir / "nomanifest"], self.dir)
        self.assertEqual(result.returncode, 2)
        self.assertIn("--split-manifest", result.stderr)

    def test_clean_manifest_summary_shape_and_hash(self):
        summary = self.summary()
        self.assertEqual(set(summary), SUMMARY_KEYS)
        self.assertEqual(summary["task"], "classification")
        self.assertEqual(summary["features"], FEATURES)
        self.assertEqual(summary["units"]["pt"], "GeV")
        self.assertEqual(summary["labels"], ["background", "signal"])
        self.assertEqual(summary["grouping_key"], "run")
        self.assertEqual(summary["split_check"], {"tool": "check_split_integrity.py", "result": "pass",
                                                  "report": summary["split_check"]["report"]})
        self.assertTrue(Path(summary["split_check"]["report"]).exists())
        self.assertEqual(set(summary["training_domain"]), set(FEATURES))
        for lo, hi in summary["training_domain"].values():
            self.assertLessEqual(lo, hi)
        (step,) = summary["preprocessing"]
        self.assertEqual(step["step"], "standardize")
        self.assertEqual(len(step["mean"]), 4)
        self.assertEqual(set(summary["weights"]), {"source", "negative_weight_treatment", "class_balancing", "used_in",
                                                   "training", "evaluation"})
        self.assertEqual(summary["weights"]["negative_weight_treatment"], "none-present")
        self.assertEqual(summary["weights"]["source"], "column:weight")
        self.assertTrue(set(summary["weights"]["used_in"]) <= {"loss", "metrics", "calibration", "templates"})
        self.assertEqual(set(summary["environment"]), {"torch_version", "device", "precision", "seeds"})
        self.assertEqual(summary["environment"]["precision"], "fp32")
        self.assertEqual(set(summary["environment"]["seeds"]), {"torch", "numpy", "python"})
        self.assertEqual(set(summary["metrics"]), {"val", "test"})
        # the model hash covers the weights only (names, dtypes, shapes, bytes), not the checkpoint file (ML-C26)
        import torch
        state = torch.load(summary["checkpoint"], map_location="cpu", weights_only=True)["model_state_dict"]
        h = hashlib.sha256()
        for name in sorted(state):
            t = state[name].contiguous()
            h.update(f"{name}|{t.dtype}|{tuple(t.shape)}|".encode())
            h.update(t.numpy().tobytes())
        self.assertEqual(summary["model_hash"], f"sha256:{h.hexdigest()}")

    def test_test_metrics_use_only_the_test_split(self):
        summary = self.summary()
        with open(summary["scores"]["test"], newline="") as handle:
            scored = list(csv.DictReader(handle))
        ids = [row["id"] for row in scored]
        self.assertEqual(sorted(ids), sorted(self.manifest["test"]))
        self.assertFalse(set(ids) & set(self.manifest["val"]))
        self.assertFalse(set(ids) & set(self.manifest["train"]))
        self.assertEqual(summary["metrics"]["test"]["n_events"], len(self.manifest["test"]))
        self.assertEqual(summary["metrics"]["val"]["n_events"], len(self.manifest["val"]))
        # working-point thresholds are fixed on validation and reused on test
        for val_wp, test_wp in zip(summary["metrics"]["val"]["working_points"],
                                   summary["metrics"]["test"]["working_points"]):
            if "threshold" in val_wp:
                self.assertEqual(test_wp["threshold"], val_wp["threshold"])
                self.assertEqual(test_wp["threshold_from"], "val")

    def test_checkpoints_load_weights_only_and_last_records_best(self):
        import torch

        self.summary()
        log = json.loads((self.out / "training_log.json").read_text())
        val_losses = [e["val_loss_weighted"] for e in log["epochs"]]
        last = torch.load(self.out / "last.pt", map_location="cpu", weights_only=True)
        best = torch.load(self.out / "best.pt", map_location="cpu", weights_only=True)
        self.assertAlmostEqual(last["best_metric"], min(val_losses))
        self.assertEqual(last["best_epoch"], val_losses.index(min(val_losses)))
        self.assertAlmostEqual(best["best_metric"], min(val_losses))
        meta = best["metadata"]
        self.assertEqual(meta["features"], FEATURES)
        self.assertEqual(meta["units"]["mass"], "GeV")
        # the shared domain model (PML-WP0.7), fitted on train with thresholds from held-out training rows
        self.assertEqual(meta["training_domain"]["fit_on"], "train")
        self.assertGreater(meta["training_domain"]["model"]["thresholds"]["mahalanobis"], 0)
        self.assertEqual(set(meta["weights"]), {"training", "evaluation"})

    def test_negative_weights_signed_with_net_weight_batch_report(self):
        data_dir = self.dir / "neg"
        data_dir.mkdir()
        data, rows, groups = write_events(data_dir, negative_every=3)
        manifest, _ = write_manifest(data_dir, rows, groups)
        out = data_dir / "out"
        result = run(train_cmd(data, manifest, out, "--batch-size", "4", "--epochs", "1"), data_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads((out / "run_summary.json").read_text())
        self.assertEqual(summary["weights"]["negative_weight_treatment"], "signed")
        log = json.loads((out / "training_log.json").read_text())
        self.assertGreater(log["nonpositive_net_weight_batches"], 0)
        self.assertIn("non-positive net weight", result.stderr)
        self.assertTrue(math.isfinite(summary["metrics"]["test"]["loss_weighted"]))
        best = __import__("torch").load(out / "best.pt", map_location="cpu", weights_only=True)
        self.assertGreater(best["metadata"]["weights"]["training"]["n_negative"], 0)
        self.assertEqual(best["metadata"]["weights"]["evaluation"]["treatment"], "signed, unmodified")

        # dropping negative-weight events is no longer offered (PML-WP1.5, ML-R06; ml-analysis-weights.md, option 4,
        # allows it from training only with its effect shown, which resample and abs cover here)
        result = run(train_cmd(data, manifest, data_dir / "dropped", "--epochs", "1", "--negative-weights", "dropped"),
                     data_dir)
        self.assertEqual(result.returncode, 2)
        absw = data_dir / "abs"
        result = run(train_cmd(data, manifest, absw, "--epochs", "1", "--negative-weights", "abs"), data_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("|w|", result.stderr)
        summary = json.loads((absw / "run_summary.json").read_text())
        self.assertEqual(summary["weights"]["negative_weight_treatment"], "abs")
        self.assertEqual(summary["weights"]["training"]["n_negative"], 0)
        res = data_dir / "resample"
        result = run(train_cmd(data, manifest, res, "--epochs", "1", "--negative-weights", "resample"), data_dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads((res / "run_summary.json").read_text())
        self.assertEqual(summary["weights"]["negative_weight_treatment"], "resampled")
        self.assertIn("resampling", summary["weights"]["training"])

    def inference(self, csv_rows, *extra, header=None):
        path = self.dir / f"infer-{len(list(self.dir.iterdir()))}.csv"
        header = header or ["id", *FEATURES]
        with open(path, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(header)
            writer.writerows(csv_rows)
        return run([sys.executable, ASSETS / "inference.py", self.out / "best.pt", "--input", path, *extra], self.dir)

    def test_inference_flags_and_rejects_out_of_domain(self):
        self.summary()
        inside = ["in", 50.0, 0.1, 100.0, 0.08]
        outside = ["out", 5000.0, 0.1, 100.0, 0.08]
        flagged = self.inference([inside, outside])
        self.assertEqual(flagged.returncode, 0, flagged.stderr)
        report = json.loads(flagged.stdout)
        self.assertEqual(report["n_out_of_domain"], 1)
        by_id = {row["id"]: row for row in report["rows"]}
        self.assertEqual(by_id["in"]["out_of_domain"], 0)
        self.assertEqual(by_id["out"]["out_of_domain"], 1)
        self.assertIn("outside:", by_id["out"]["ood_reasons"])
        self.assertTrue(0.0 <= by_id["in"]["score"] <= 1.0)
        rejected = self.inference([inside, outside], "--on-out-of-domain", "reject")
        self.assertEqual(rejected.returncode, 1, rejected.stderr)     # F-04: a negative verdict, exit 1 (was 4)
        verdict = json.loads(rejected.stdout)                          # the JSON summary is kept
        self.assertEqual(verdict["status"], "refused")
        self.assertIn("outside the training domain", verdict["reason"])
        self.assertEqual(verdict["out_of_domain_ids"], ["out"])
        self.assertNotIn("rows", verdict)
        clean = self.inference([inside], "--on-out-of-domain", "reject")
        self.assertEqual(clean.returncode, 0, clean.stderr)

    def test_inference_mahalanobis_catches_in_range_combination(self):
        # each feature inside its training range, but pt high and mass low together (anti-correlated with the label)
        summary = self.summary()
        dom = summary["training_domain"]
        corner = ["corner", dom["pt"][1] * 0.999, dom["eta"][0] * 0.999, dom["mass"][0] * 1.001, dom["iso"][1] * 0.999]
        report = json.loads(self.inference([corner]).stdout)
        self.assertEqual(report["n_out_of_domain"], 1)
        self.assertEqual(report["n_mahalanobis"], 1)

    def test_inference_refuses_feature_name_mismatch(self):
        self.summary()
        result = self.inference([["a", 50.0, 0.1, 100.0, 0.08]], header=["id", "pt", "eta", "m", "iso"])
        self.assertEqual(result.returncode, 2)
        self.assertEqual(json.loads(result.stdout)["status"], "rejected")     # F-04: JSON status on stdout
        self.assertIn("mass", result.stdout)
        self.assertIn("missing", result.stdout)

    def test_inference_loads_weights_only_unless_opted_in(self):
        import torch

        self.summary()
        ckpt = torch.load(self.out / "best.pt", map_location="cpu", weights_only=True)
        ckpt["probe"] = _UnpickleProbe()
        probe = self.dir / "probe.pt"
        torch.save(ckpt, probe)
        rows = self.dir / "probe-in.csv"
        rows.write_text("id,pt,eta,mass,iso\na,50,0.1,100,0.08\n")
        cmd = [sys.executable, ASSETS / "inference.py", probe, "--input", rows]
        safe = run(cmd, self.dir)
        self.assertNotEqual(safe.returncode, 0)
        self.assertNotIn("UNPICKLE-EXECUTED", safe.stdout)
        self.assertIn("--unsafe-full-unpickle", safe.stdout)     # F-04: JSON status on stdout
        unsafe = run(cmd + ["--unsafe-full-unpickle"], self.dir)
        self.assertEqual(unsafe.returncode, 0, unsafe.stderr)
        self.assertIn("UNPICKLE-EXECUTED", unsafe.stdout)


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainClassifierSyntheticTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_synthetic_split_is_grouped_and_checked(self):
        out = self.dir / "out"
        result = run([sys.executable, ASSETS / "train_classifier.py", "--device", "cpu", "--train-size", "200",
                      "--val-size", "60", "--test-size", "60", "--epochs", "1", "--num-workers", "0",
                      "--output-dir", out], self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        manifest = json.loads((out / "split_manifest.json").read_text())
        placement = {}
        for split in ("train", "val", "test"):
            for value in manifest[split]:
                placement.setdefault(manifest["groups"][value], set()).add(split)
        self.assertTrue(all(len(s) == 1 for s in placement.values()))
        summary = json.loads((out / "run_summary.json").read_text())
        self.assertEqual(set(summary), SUMMARY_KEYS | {"status"})
        self.assertEqual(summary["status"], ["synthetic"])  # the writer keeps it without --status (PML-WP0.4)
        self.assertEqual(summary["split_check"]["result"], "pass")
        self.assertEqual(summary["grouping_key"], "synthetic_group")

    @unittest.skipUnless(YAML, "PyYAML not installed (--config needs it)")
    def test_config_file_with_cli_override(self):
        sys.path.insert(0, str(ASSETS))
        try:
            import train_classifier
        finally:
            sys.path.remove(str(ASSETS))
        args = train_classifier.parse_args(["--config", str(ASSETS / "config.yaml"), "--epochs", "2"])
        self.assertEqual(args.epochs, 2)              # CLI wins
        self.assertEqual(args.lr, 0.001)              # learning_rate from the file
        self.assertEqual(args.precision, "fp32")
        self.assertEqual(args.output_dir, "runs/example")
        bad = self.dir / "bad.yaml"
        bad.write_text("training:\n  use_amp: true\n")
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            train_classifier.parse_args(["--config", str(bad)])

    def test_fp16_on_cpu_is_refused(self):
        result = run([sys.executable, ASSETS / "train_classifier.py", "--device", "cpu", "--precision", "fp16",
                      "--output-dir", self.dir / "o"], self.dir)
        self.assertEqual(result.returncode, 2)
        self.assertIn("CUDA", result.stderr)

    def test_bf16_multiclass_runs_on_cpu(self):
        out = self.dir / "bf16"
        result = run([sys.executable, ASSETS / "train_classifier.py", "--device", "cpu", "--precision", "bf16",
                      "--num-classes", "3", "--train-size", "150", "--val-size", "60", "--test-size", "60",
                      "--epochs", "1", "--num-workers", "0", "--output-dir", out], self.dir)
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads((out / "run_summary.json").read_text())
        self.assertEqual(summary["environment"]["precision"], "bf16")
        self.assertEqual(len(summary["metrics"]["test"]["auc_weighted_one_vs_rest"]), 3)


@unittest.skipUnless(TORCH, "PyTorch not installed")
class ScoringPrecisionTests(unittest.TestCase):
    """A network trained with --precision bf16: what the trainer writes, and fixes its cuts on, is what inference.py gives."""

    @classmethod
    def setUpClass(cls):
        holder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(holder.cleanup)
        cls.dir = Path(holder.name)
        cls.data, rows, groups = write_events(cls.dir, n_groups=600)
        cls.manifest_path, manifest = write_manifest(cls.dir, rows, groups)
        held_out_ids = set(manifest["test"])
        cls.held_out = cls.dir / "held_out.csv"  # the test part in the order of the table, as the trainer scores it
        with open(cls.data, newline="") as source, open(cls.held_out, "w", newline="") as target:
            reader = csv.DictReader(source)
            writer = csv.DictWriter(target, fieldnames=reader.fieldnames)
            writer.writeheader()
            writer.writerows(row for row in reader if row["id"] in held_out_ids)
        cls.runs = {}
        for name, options in (("classes", ()), ("target", ("--task", "regression", "--label-col", "mass", "--features", "pt,eta,iso"))):
            cls.runs[name] = cls.dir / name
            done = run(train_cmd(cls.data, cls.manifest_path, cls.runs[name], "--precision", "bf16", *options), cls.dir)
            assert done.returncode == 0, done.stderr

    def infer(self, checkpoint, *options, code=0):
        done = run([sys.executable, ASSETS / "inference.py", checkpoint, "--input", self.held_out, "--device", "cpu",
                    "--sample-kind", "simulation", *options], self.dir)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout)

    def written(self, folder):
        with open(folder / "test_scores.csv", newline="") as handle:
            return list(csv.DictReader(handle))

    def largest_difference(self, folder, report):
        served = {r["id"]: r["score"] for r in report["rows"]}
        written = {r["id"]: float(r["score"]) for r in self.written(folder)}
        self.assertEqual(set(served), set(written))
        return max(abs(served[i] - written[i]) for i in served)

    def test_both_files_hold_the_double_precision_scores(self):
        """Oracle: the layers of the checkpoint in torch's float64 kernels, put together here. 2e-6 is about 16 roundings in fp32."""
        import torch
        folder = self.runs["classes"]
        stored = torch.load(folder / "best.pt", weights_only=True)
        weights, meta = stored["model_state_dict"], stored["metadata"]
        step = meta["preprocessing"][0]
        with open(self.held_out, newline="") as handle:
            events = list(csv.DictReader(handle))
        x = torch.tensor([[float(e[f]) for f in meta["features"]] for e in events], dtype=torch.float64)
        x = (x - torch.tensor(step["mean"], dtype=torch.float64)) / torch.tensor(step["std"], dtype=torch.float64)
        for layer in ("net.0", "net.3", "net.6"):
            x = torch.nn.functional.linear(x, weights[f"{layer}.weight"].double(), weights[f"{layer}.bias"].double())
            x = torch.relu(x) if layer != "net.6" else torch.sigmoid(x)
        exact = dict(zip((e["id"] for e in events), x[:, 0].tolist()))
        served = {r["id"]: r["score"] for r in self.infer(folder / "best.pt")["rows"]}
        written = {r["id"]: float(r["score"]) for r in self.written(folder)}
        for name, found in (("inference.py", served), ("test_scores.csv", written)):
            self.assertLess(max(abs(found[i] - exact[i]) for i in exact), 2e-6, name)

    def test_every_cut_passes_the_events_above_it(self):
        """Exhaustive, with an answer known by construction. The network is planted, relu(u) - relu(-u) = u for one standardized
        feature, and a learning rate of 0 keeps it. The 2,000 test events lie on a grid, so a cut in the middle between events
        k - 1 and k passes exactly the events from k on: checked for every k in each of the two files by itself."""
        import torch
        sys.path.insert(0, str(ASSETS))
        self.addCleanup(sys.path.remove, str(ASSETS))
        import numpy as np
        import train_classifier
        events, build, folder = 2000, train_classifier.build_model, self.dir / "planted"
        rng = np.random.default_rng(7)
        x = np.concatenate([rng.random(1500), np.arange(events) / events])
        ids = [f"e{i}" for i in range(len(x))]
        parts = {"train": ids[:1000], "val": ids[1000:1500], "test": ids[1500:]}
        (self.dir / "grid.json").write_text(json.dumps({**parts, "groups": {i: i for i in ids}}))
        with open(self.dir / "grid.csv", "w", newline="") as handle:
            csv.writer(handle).writerows([("id", "x", "label"), *zip(ids, x.tolist(), rng.integers(0, 2, len(x)).tolist())])

        def planted(config):
            model = build(config)
            weights = {name: torch.zeros_like(value) for name, value in model.state_dict().items()}
            weights["net.0.weight"][0, 0], weights["net.0.weight"][1, 0] = 1, -1
            weights["net.3.weight"][0, 0] = weights["net.3.weight"][1, 1] = 1
            weights["net.6.weight"][0, 0], weights["net.6.weight"][0, 1] = 1, -1
            model.load_state_dict(weights)
            return model
        command = ["--device", "cpu", "--data", self.dir / "grid.csv", "--split-manifest", self.dir / "grid.json", "--epochs", "1", "--num-workers", "0",
                   "--hidden-dim", "16", "--lr", "0", "--precision", "bf16", "--output-dir", folder]
        with mock.patch.object(train_classifier, "build_model", planted), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(train_classifier.main([str(a) for a in command]), 0)
        done = run([sys.executable, ASSETS / "inference.py", folder / "best.pt", "--input", self.dir / "grid.csv", "--device", "cpu",
                    "--sample-kind", "simulation"], self.dir)
        self.assertEqual(done.returncode, 0, done.stderr)
        served = {r["id"]: r["score"] for r in json.loads(done.stdout)["rows"]}
        written = {r["id"]: float(r["score"]) for r in self.written(folder)}
        mean, width = statistics.fmean(x[:1000].tolist()), statistics.pstdev(x[:1000].tolist())
        cuts = [1 / (1 + math.exp(-((k - 0.5) / events - mean) / width)) for k in range(1, events)]
        for name, found in (("inference.py", served), ("test_scores.csv", written)):
            scores = np.array([found[i] for i in parts["test"]])
            wrong = [k for k, cut in enumerate(cuts, 1) if not np.array_equal(scores >= cut, np.arange(events) >= k)]
            self.assertEqual(len(wrong), 0, f"{name}: {len(wrong)} of {len(cuts)} cuts pass other events")

    def test_every_cut_passes_the_same_events(self):
        """Every distinct score of the test part as a cut, and the recorded working points: the same events pass in both files."""
        folder = self.runs["classes"]
        served = {r["id"]: r["score"] for r in self.infer(folder / "best.pt")["rows"]}
        rows = self.written(folder)
        for cut in sorted({float(r["score"]) for r in rows}):
            self.assertEqual([r["id"] for r in rows if served[r["id"]] >= cut], [r["id"] for r in rows if float(r["score"]) >= cut])
        points = json.loads((folder / "run_summary.json").read_text())["metrics"]["test"]["working_points"]
        signal = [(served[r["id"]], float(r["weight"])) for r in rows if r["label"] == "1"]
        for point in points:
            share = sum(w for s, w in signal if s >= point["threshold"]) / sum(w for _, w in signal)
            self.assertAlmostEqual(share, point["eff_s"], delta=1e-9)

    def test_regression_and_its_unit(self):
        folder = self.runs["target"]
        self.assertLess(self.largest_difference(folder, self.infer(folder / "best.pt")), 1e-4)  # values near 100, bf16 steps of 0.1

    def test_records_and_warning_of_another_precision(self):
        """Negative control: scores in bf16 are other scores, and the report says so."""
        folder = self.runs["classes"]
        summary = json.loads((folder / "run_summary.json").read_text())
        self.assertEqual((summary["environment"]["precision"], summary["scoring_precision"]), ("bf16", "fp32"))
        report = self.infer(folder / "best.pt")
        self.assertEqual(report["scoring_precision"], {"used": "fp32", "recorded": "fp32", "training": "bf16"})
        self.assertFalse([w for w in report["warnings"] if "fp32" in w])
        sample = self.dir / "scored.csv"
        coarse = self.infer(folder / "best.pt", "--precision", "bf16", "--output", self.dir / "o.csv", "--scored-sample", sample)
        self.assertTrue([w for w in coarse["warnings"] if "are in bf16" in w and "in fp32" in w])
        self.assertEqual(json.loads(Path(f"{sample}.json").read_text())["scoring_precision"], coarse["scoring_precision"])
        coarse = self.infer(folder / "best.pt", "--precision", "bf16")
        self.assertGreater(self.largest_difference(folder, coarse), 1e-4)
        self.assertLess(len({r["score"] for r in coarse["rows"]}), 0.8 * len(coarse["rows"]))
        self.assertIn("CUDA", self.infer(folder / "best.pt", "--precision", "fp16", code=2)["error"])

    def test_checkpoints_of_the_earlier_trainer(self):
        """Made by the trainer with its earlier rule: its scores come back in bf16, with a warning; its run is not resumed."""
        import torch
        sys.path.insert(0, str(ASSETS))
        self.addCleanup(sys.path.remove, str(ASSETS))
        import train_classifier
        folder = self.dir / "earlier"
        command = [str(a) for a in train_cmd(self.data, self.manifest_path, folder, "--precision", "bf16")[2:]]
        with mock.patch.object(train_classifier, "SCORING_PRECISION", "bf16"), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(train_classifier.main(command), 0)
        for name in ("best.pt", "last.pt"):
            stored = torch.load(folder / name, weights_only=True)
            del stored["metadata"]["scoring_precision"]
            torch.save(stored, folder / name)
        report = self.infer(folder / "best.pt")
        self.assertEqual(report["scoring_precision"], {"used": "bf16", "recorded": "bf16", "training": "bf16"})
        self.assertLess(self.largest_difference(folder, report), 1e-9)
        self.assertTrue([w for w in report["warnings"] if "need --precision fp32" in w])
        fine = self.infer(folder / "best.pt", "--precision", "fp32")
        self.assertGreater(self.largest_difference(folder, fine), 1e-4)
        self.assertTrue([w for w in fine["warnings"] if "are in fp32" in w and "in bf16" in w])
        done = run([sys.executable, ASSETS / "train_classifier.py", *command, "--resume", folder / "last.pt"], self.dir)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("scores in bf16", json.loads(done.stdout.splitlines()[-1])["error"])
        self.assertTrue((folder / "run_summary.json").exists())
        for key, words in (("precision", "does not say"), ("scoring_precision", None)):
            stored["metadata"].update(precision="fp32", scoring_precision="fp32")
            del stored["metadata"][key]
            if key == "precision":
                del stored["metadata"]["scoring_precision"]
            torch.save(stored, folder / "changed.pt")
            report = self.infer(folder / "changed.pt")
            self.assertEqual(report["scoring_precision"]["used"], "fp32")
            self.assertEqual(any("does not say" in w for w in report["warnings"]), words is not None)


@unittest.skipUnless(TORCH, "PyTorch not installed")
class AssetFixTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ASSETS))
        self.addCleanup(sys.path.remove, str(ASSETS))

    def test_regression_metrics_refuse_shape_mismatch(self):
        import torch
        from metrics import regression_mae, regression_rmse

        for fn in (regression_mae, regression_rmse):
            with self.assertRaises(ValueError):
                fn(torch.zeros(4, 1), torch.zeros(4))
        self.assertAlmostEqual(regression_mae(torch.zeros(4, 1), torch.ones(4, 1)), 1.0)

    def test_transformer_fully_masked_row_is_finite(self):
        import torch
        from transformer_classifier import TransformerClassifier

        torch.manual_seed(0)
        model = TransformerClassifier(vocab_size=50, num_classes=3, embed_dim=16, num_heads=2, ff_dim=32, num_layers=2)
        ids = torch.randint(1, 50, (3, 6))
        mask = torch.ones(3, 6, dtype=torch.bool)
        mask[1] = False             # an empty sequence
        mask[2, 3:] = False
        logits = model(ids * mask, mask)
        self.assertTrue(torch.isfinite(logits).all())
        logits.sum().backward()
        self.assertTrue(all(torch.isfinite(p.grad).all() for p in model.parameters() if p.grad is not None))

    @unittest.skipUnless(TORCHVISION, "torchvision not installed")
    def test_vision_transfer_frozen_backbone_keeps_batchnorm_in_eval(self):
        import torch
        import vision_transfer

        original = vision_transfer.models.resnet18
        vision_transfer.models.resnet18 = lambda weights=None, **kw: original(weights=None, **kw)
        self.addCleanup(setattr, vision_transfer.models, "resnet18", original)
        model = vision_transfer.build_model(2, freeze_backbone=True)
        before = model.bn1.running_mean.clone()
        optimizer = torch.optim.SGD([p for p in model.parameters() if p.requires_grad], lr=0.1)
        loader = [(torch.randn(2, 3, 32, 32) * 5 + 3, torch.tensor([0, 1]))]
        vision_transfer.run_epoch(model, loader, torch.nn.CrossEntropyLoss(), torch.device("cpu"), optimizer)
        bns = [m for m in model.modules() if isinstance(m, torch.nn.BatchNorm2d)]
        self.assertTrue(bns)
        self.assertFalse(any(m.training for m in bns))
        self.assertTrue(model.fc.training)
        self.assertTrue(torch.equal(before, model.bn1.running_mean))

    def test_dataset_template_loads_weights_only(self):
        import torch
        from dataset_template import CustomTensorDataset

        with tempfile.TemporaryDirectory() as tmp:
            x, y = Path(tmp) / "x.pt", Path(tmp) / "y.pt"
            torch.save({"probe": _UnpickleProbe()}, x)
            torch.save(torch.zeros(1), y)
            with self.assertRaises(Exception):
                CustomTensorDataset(x, y)


# Blocks torch/torchvision imports, then runs an asset as __main__ with the given argv.
NO_TORCH_DRIVER = """
import importlib.abc, runpy, sys
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name.split('.')[0] in ('torch', 'torchvision'):
            raise ModuleNotFoundError(f"No module named {name!r}", name=name)
        return None
sys.meta_path.insert(0, Block())
script = sys.argv[1]
sys.argv = sys.argv[1:]
runpy.run_path(script, run_name='__main__')
"""

CLI_ASSETS = ["train_classifier.py", "inference.py", "vision_transfer.py", "transformer_classifier.py",
              "lora_finetune.py", "ddp_train_skeleton.py"]


class HelpWithoutTorchTests(unittest.TestCase):
    def test_help_works_without_torch(self):
        for name in CLI_ASSETS:
            with self.subTest(asset=name):
                result = run([sys.executable, "-c", NO_TORCH_DRIVER, ASSETS / name, "--help"], ASSETS)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)

    def test_run_without_torch_exits_3_with_message(self):
        argv = {"inference.py": ["ckpt.pt", "--input", "x.csv"], "vision_transfer.py": ["data"]}
        for name in CLI_ASSETS:
            with self.subTest(asset=name):
                result = run([sys.executable, "-c", NO_TORCH_DRIVER, ASSETS / name, *argv.get(name, [])], ASSETS)
                self.assertEqual(result.returncode, 3, result.stderr)
                self.assertIn("not available", result.stdout + result.stderr)   # inference.py: JSON on stdout (F-04)
                self.assertNotIn("Traceback", result.stderr)


class _UnpickleProbe:
    """Pickles to a call of print(); a full unpickle executes it, weights_only=True refuses it."""

    def __reduce__(self):
        return (print, ("UNPICKLE-EXECUTED",))


if __name__ == "__main__":
    unittest.main()
