"""Interface I7 on its producer: the checkpoint of train_classifier.py, loaded and rebuilt through the trainer modules."""
import importlib.util
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class CheckpointTests(unittest.TestCase):
    def test_checkpoint_of_a_real_run(self):
        import training_loop
        with tempfile.TemporaryDirectory() as folder:
            res = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "train_classifier.py"), "--epochs", "1",
                                  "--train-size", "300", "--val-size", "100", "--test-size", "100", "--output-dir", folder],
                                 cwd=folder, capture_output=True, text=True, timeout=600)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            paths = sorted(Path(folder).rglob("*.pt"))
            self.assertTrue(paths)
            for path in paths:
                model, checkpoint = training_loop.load_model(path)
                self.assertEqual(checks.checkpoint_problems(checkpoint), [], path.name)
        scores = training_loop.predict(model, [[0.0] * len(checkpoint["metadata"]["features"])])
        self.assertTrue(0 <= float(scores.ravel()[0]) <= 1)

    def test_checkpoint_of_a_set_model(self):
        """The metadata fixture of a set model: build_model accepts its configuration, and the file gives the same scores."""
        import numpy as np
        import training_loop
        import training_models
        meta = checks.strict_json(checks.FIXTURES / "checkpoint_metadata_sets.json")
        rng = np.random.default_rng(0)
        particles, mask = rng.normal(size=(20, 4, 2)), rng.uniform(size=(20, 4)) < 0.7
        batches = training_loop.batch_loader((particles, mask), np.arange(20) % 2, np.ones(20), batch_size=10, seed=0)
        state = training_loop.fit(training_models.build_model(meta["model"]), batches, lambda _: 1.0,
                                  training_loop.classification_loss, training_loop.FitSettings(epochs=1, n_classes=2))
        with tempfile.TemporaryDirectory() as folder:
            training_loop.save_checkpoint(Path(folder) / "sets.pt", state, meta, {})
            model, checkpoint = training_loop.load_model(Path(folder) / "sets.pt")
        self.assertEqual(checks.checkpoint_problems(checkpoint), [])
        self.assertEqual(*(training_loop.predict(m, (particles, mask)).tobytes() for m in (model, state["model"])))


if __name__ == "__main__":
    unittest.main()
