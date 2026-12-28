"""Class calibrations written by calibration.py, applied by inference.py of lane D2 (card, row C5).
Usage, in a tree with both: with_inference.py OUT.json"""
import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, ".")
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
from tests.skills.hep_ml import test_inference_set_models as inference_tests  # noqa: E402

ANSWERS = []


class WrittenByTheTool(inference_tests.TableModelTests):
    def test_real_calibration_files(self):
        classes = inference_tests.CLASSES
        self.dense_model(outputs=4, labels=classes)
        files = []
        for part in range(2):
            x, _ = self.events(3000)
            rows = self.infer(self.table(x, f"part{part}.csv"))
            p = np.array([[r[f"score_{c}"] for c in classes] for r in rows["rows"]])
            q = np.exp(1.3 * np.log(p) + [0, 0.5, -0.5, 0.2])
            y = (self.rng.random((3000, 1)) > np.cumsum(q / q.sum(axis=1, keepdims=True), axis=1)).sum(axis=1).clip(max=3)
            files.append(self.csv({"id": [f"{part}-{i}" for i in range(3000)], "label": y, "weight": self.rng.choice([1, 1, 1, -0.5], 3000),
                                   **{f"score_{c}": map(repr, p[:, k].tolist()) for k, c in enumerate(classes)}}, f"scores{part}.csv"))
        for options in (["vector"], ["temperature"], ["temperature", "--class-prior-change", f"{classes[1]}=0.2"]):
            done = subprocess.run([sys.executable, "-B", "skills/hep-ml/assets/calibration.py", "--fit", str(files[0]), "--eval", str(files[1]),
                                   "--id-col", "id", "--model-hash", rows["model_hash"], "--working-point", f"{classes[2]}/{classes[1]}=0.7",
                                   "--method", *options], capture_output=True, text=True)
            self.assertIn(done.returncode, (0, 3), done.stdout)        # 3: map written, calibration undecided
            (self.dir / "cal.json").write_text(done.stdout)
            document = json.loads(done.stdout)
            self.assertEqual(checks.class_calibration_problems(document, classes), [])
            report = self.infer(self.dir / "part1.csv", "--calibration", self.dir / "cal.json", "--scored-sample", self.dir / "s.csv")
            found = np.array([[float(r[f"calibrated_score_{c}"]) for c in classes] for r in self.read(self.dir / "s.csv")])
            gap = float(np.abs(found - checks.apply_class_calibration(p, document["calibration"])).max())
            self.assertLess(gap, 1e-9)
            self.assertEqual(report["calibration"]["ratio_working_points"], document["ratio_working_points"])
            ANSWERS.append({"options": options, "largest_difference": gap})


if __name__ == "__main__":
    result = unittest.TextTestRunner().run(WrittenByTheTool("test_real_calibration_files"))
    Path(sys.argv[1]).write_text(json.dumps({"ok": result.wasSuccessful(), "cases": ANSWERS}, indent=1))
    sys.exit(not result.wasSuccessful())
