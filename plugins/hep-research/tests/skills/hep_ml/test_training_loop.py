"""Trainer modules (interface I7): a caller's own model class and loss go through build_model and fit."""
import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "assets"))
TORCH = importlib.util.find_spec("torch") is not None


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainingLoopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import torch
        import training_loop
        import training_models

        class Line(torch.nn.Module):
            """A linear function of one input; a second input, a mask, removes rows."""

            def __init__(self, n_inputs):
                super().__init__()
                self.layer = torch.nn.Linear(n_inputs, 1)

            def forward(self, x, mask):
                return self.layer(x) * mask.reshape(-1, 1)

        cls.torch, cls.loop, cls.models, cls.Line = torch, training_loop, training_models, Line
        training_models.register_model("LineForTests", Line)

    def setUp(self):
        """y = 2 x - 1; a quarter of the rows is corrupted and has weight 0."""
        rng = np.random.default_rng(4)
        self.x = rng.uniform(-1, 1, size=(400, 1)).astype("float32")
        self.y = 2 * self.x[:, 0] - 1
        self.w = np.ones(400, dtype="float32")
        self.y[:100] += 30
        self.w[:100] = 0

    def squared_error(self, outputs, targets, weights):
        return (weights * (outputs[:, 0] - targets) ** 2).sum() / weights.abs().sum()

    def train(self, loss, epochs=60, **settings):
        torch = self.torch
        torch.manual_seed(0)
        model = self.models.build_model({"type": "LineForTests", "n_inputs": 1})
        mask = np.ones(400, dtype=bool)
        batches = [tuple(torch.as_tensor(a[i::8]) for a in (self.x, mask, self.y, self.w)) for i in range(8)]

        def validation(trained):
            out = self.loop.predict(trained, (self.x, mask), output_kind="raw")[:, 0]
            return float(np.average((out - self.y) ** 2, weights=self.w))
        return self.loop.fit(model, batches, validation, loss,
                             self.loop.FitSettings(epochs=epochs, learning_rate=0.05, weight_decay=0.0, **settings))

    def coefficients(self, state):
        return [float(p.detach().reshape(-1)[0]) for p in state["model"].parameters()]

    def test_weighted_regression_with_a_registered_class(self):
        slope, offset = self.coefficients(self.train(self.squared_error))
        self.assertAlmostEqual(slope, 2.0, delta=0.02)
        self.assertAlmostEqual(offset, -1.0, delta=0.02)

    def test_a_loss_without_the_weights_misses(self):
        """The loss argument decides: without the weights the corrupted rows pull the offset."""
        state = self.train(lambda out, y, w: ((out[:, 0] - y) ** 2).mean())
        self.assertGreater(abs(self.coefficients(state)[1] + 1.0), 1.0)

    def test_best_epoch_is_kept(self):
        torch = self.torch
        values = iter([3.0, 1.0, 2.0])
        seen = []
        model = self.models.build_model({"type": "LineForTests", "n_inputs": 1})
        batches = [(torch.ones(4, 1), torch.ones(4), torch.zeros(4), torch.ones(4))]
        state = self.loop.fit(model, batches, lambda _: next(values), self.squared_error,
                              self.loop.FitSettings(epochs=3, learning_rate=0.1, validation_name="loss"),
                              lambda s, improved: seen.append((s["epoch"], improved, model.layer.weight.item())))
        self.assertEqual([s[:2] for s in seen], [(0, True), (1, True), (2, False)])
        self.assertEqual(state["best"], {"name": "loss", "value": 1.0, "epoch": 1})
        self.assertEqual(model.layer.weight.item(), seen[1][2])
        self.assertNotEqual(seen[1][2], seen[2][2])
        self.assertEqual([h["loss"] for h in state["history"]], [3.0, 1.0, 2.0])

    def test_nothing_to_select_and_used_up_batches(self):
        settings = self.loop.FitSettings(epochs=2)
        model = self.models.build_model({"type": "LineForTests", "n_inputs": 1})
        batch = tuple(self.torch.ones(*s) for s in ((4, 1), (4,), (4,), (4,)))
        with self.assertRaisesRegex(self.loop.FitError, "finite"):
            self.loop.fit(model, [batch], lambda _: float("nan"), self.squared_error, settings)
        with self.assertRaisesRegex(self.loop.FitError, "no batch"):
            self.loop.fit(model, iter([batch]), lambda _: 1.0, self.squared_error, settings)

    def test_registry(self):
        with self.assertRaisesRegex(ValueError, "unknown model type"):
            self.models.build_model({"type": "NoSuchModel"})
        with self.assertRaisesRegex(ValueError, "does not fit"):
            self.models.build_model({"type": "LineForTests", "width": 3})
        with self.assertRaisesRegex(ValueError, "already registered"):
            self.models.register_model("MLPClassifier", self.Line)

    def test_checkpoint_round_trip(self):
        state = self.train(self.squared_error, epochs=2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "line.pt"
            self.loop.save_checkpoint(path, state, {"model": {"type": "LineForTests", "n_inputs": 1}}, {"seed": 0})
            model, checkpoint = self.loop.load_model(path)
        self.assertEqual(checkpoint["best_epoch"], state["best"]["epoch"])
        mask = np.ones(400, dtype=bool)
        self.assertEqual(*(self.loop.predict(m, (self.x, mask), output_kind="raw").tobytes() for m in (model, state["model"])))


if __name__ == "__main__":
    unittest.main()
