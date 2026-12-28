"""Interface I2 (run_summary.json) on its producer train_bdt.py. A part that the installed train_bdt.py does not write yet is
named on stderr; test_interfaces.py checks it on the fixture."""
import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

LATER_FIELDS = ("fold_group_columns", "assignment", "rounds_per_fold", "training_sample_kind", "missing_rates",
                "domain_models")


@unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
class RunSummaryTests(unittest.TestCase):
    def test_run_summary_of_a_real_run(self):
        import numpy as np
        rng = np.random.default_rng(2)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with open(folder / "events.csv", "w", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["id", "run", "event", "label", "weight", "x0", "x1"])
                for i in range(1200):
                    writer.writerow([i, 7 + i % 3, 1000 + i, i % 2, 1.0, rng.normal(i % 2), rng.normal()])
            (folder / "config.json").write_text(json.dumps({
                "features": ["x0", "x1"], "label": "label", "signal_label": 1, "weight": "weight", "id": "id",
                "event_number": ["run", "event"], "folds": 3, "seed": 1, "n_threads": 1, "backend": "xgboost", "objective": "auc",
                "early_stopping_rounds": 5,
                "hyperparameters": {"max_depth": [2], "learning_rate": [0.3], "n_estimators": [20]}}))
            res = subprocess.run([sys.executable, "-B", str(checks.ML / "scripts" / "train_bdt.py"), "--data",
                                  str(folder / "events.csv"), "--config", str(folder / "config.json"), "--negative-weights",
                                  "abs-train-signed-eval", "--out-dir", str(folder / "run")],
                                 capture_output=True, text=True, timeout=600)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            summary = checks.strict_json(folder / "run" / "run_summary.json")
            missing = [f for f in LATER_FIELDS if f not in summary]
            if "key_columns" in summary["folds"]:
                self.assertEqual(checks.fold_record_problems(summary), [])
                self.assertEqual(summary["folds"]["key_forms"], {"run": "integer", "event": "integer"})
            else:
                missing.insert(0, "folds.key_columns")
            self.assertEqual(checks.applied_run_problems(summary, folder / "run"), [])
        if missing:
            print(f"I2: train_bdt.py does not write {', '.join(missing)} yet; checked on the fixture only", file=sys.stderr)


if __name__ == "__main__":
    unittest.main()
