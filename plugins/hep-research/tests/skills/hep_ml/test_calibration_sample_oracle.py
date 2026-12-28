"""Oracle for sci-fix ML-CALIBRATION through the command lines of calibration.py and write_ml_artifact.py.

Both command lines and every option used here are older than the fix. The score files are synthetic."""
import csv
import itertools
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ML = Path(__file__).resolve().parents[3] / "skills" / "hep-ml"
SUMMARY = {"task": "classification", "features": ["x"], "labels": ["bkg", "sig"], "grouping_key": "run",
           "training_domain": {"x": [0, 1]}, "preprocessing": [], "model_hash": "sha256:" + "ab" * 32,
           "split_check": {"tool": "check_split_integrity.py", "result": "pass"},
           "environment": {"device": "cpu", "precision": "fp32", "seeds": {"torch": 1}},
           "weights": {"source": "w", "negative_weight_treatment": "none-present", "used_in": ["loss"]}}


def run(*args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, timeout=120)


class CalibrationSamplePairs(unittest.TestCase):
    def test_artifact_is_refused_exactly_when_fit_and_evaluation_hold_the_same_events(self):
        """Exhaustive over a stated domain: all 16 ordered (fit, evaluation) pairs of four files, a sample, its byte
        copy, its rows in reverse order, and a second sample without a common event. The truth is known by
        construction: three files hold the same events. The writer must report ml.calibration_on_fit_sample for the
        10 pairs with the same events and write the artifact for the 6 others."""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rng = np.random.default_rng(5)
            rows = {}
            for name in ("first", "second"):
                y = np.arange(400) % 2
                p = np.where(y == 1, rng.beta(5, 3, 400), rng.beta(3, 5, 400))
                rows[name] = [[f"{name}{i}", int(y[i]), 1.0, float(p[i])] for i in range(400)]
            events = {"sample.csv": rows["first"], "copy.csv": rows["first"], "reversed.csv": rows["first"][::-1],
                      "other.csv": rows["second"]}
            for name, body in events.items():
                with open(d / name, "w", newline="") as f:
                    csv.writer(f).writerows([["id", "label", "weight", "score"], *body])
            (d / "summary.json").write_text(json.dumps(SUMMARY))
            same_events = 0
            for fit, evaluation in itertools.product(events, repeat=2):
                same = {r[0] for r in events[fit]} == {r[0] for r in events[evaluation]}
                same_events += same
                with self.subTest(fit=fit, evaluation=evaluation):
                    cal = run(ML / "assets" / "calibration.py", "--fit", d / fit, "--eval", d / evaluation,
                              "--method", "platt", "--id-col", "id", "--allow-same-sample")
                    self.assertEqual(cal.returncode, 0, cal.stderr)
                    (d / "cal.json").write_text(cal.stdout)
                    res = run(ML / "scripts" / "write_ml_artifact.py", "--run-summary", d / "summary.json",
                              "--calibration", d / "cal.json", "--status", "synthetic", "--output-semantics",
                              "probability", "--out", d / "ml.json")
                    refused = "ml.calibration_on_fit_sample" in res.stdout + res.stderr
                    self.assertEqual((refused, res.returncode), (same, int(same)), res.stdout[-800:] + res.stderr[-800:])
            self.assertEqual(same_events, 10)


if __name__ == "__main__":
    unittest.main()
