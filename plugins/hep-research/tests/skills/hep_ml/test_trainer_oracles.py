"""Oracles for sci-fixes ML-SMALL-C25 and ML-SMALL-C26 through the command line of train_classifier.py, which is older
than the fixes. All inputs are synthetic."""
import csv
import hashlib
import importlib.util
import itertools
import json
import pickle
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ML = Path(__file__).resolve().parents[3] / "skills" / "hep-ml"
TRAINER = ML / "assets" / "train_classifier.py"
TORCH = importlib.util.find_spec("torch") is not None


class Weights(dict):
    """Stands in for collections.OrderedDict: pickle sets attributes on it."""


def read_state(path):
    """{name: (dtype, shape, raw bytes)} of model_state_dict, from the zip and pickle layers alone (torch not used)."""
    class Reader(pickle.Unpickler):
        def find_class(self, module, name):
            if name == "OrderedDict":
                return Weights
            if name == "_rebuild_tensor_v2":
                return lambda storage, offset, size, stride, *rest: (storage, offset, tuple(size), tuple(stride))
            if name.endswith("Storage"):
                return name
            return lambda *args, **kwargs: None  # paths and other classes of the checkpoint are not needed

        def persistent_load(self, pid):
            return pid[1], archive.read(f"{root}/data/{pid[2]}")

    with zipfile.ZipFile(path) as archive:
        entry = next(n for n in archive.namelist() if n.endswith("/data.pkl"))
        root = entry.rsplit("/", 1)[0]
        with archive.open(entry) as handle:
            state = Reader(handle).load()["model_state_dict"]
    out = {}
    for name, ((kind, raw), offset, size, stride) in state.items():
        width, dtype = {"FloatStorage": (4, "torch.float32"), "LongStorage": (8, "torch.int64")}[kind]
        body = b""
        for index in itertools.product(*map(range, size)):  # row-major order
            at = (offset + sum(i * s for i, s in zip(index, stride))) * width
            body += raw[at:at + width]
        out[name] = (dtype, size, body)
    return out


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainerOracles(unittest.TestCase):
    def train(self, folder, second, out="out"):
        """Run the trainer on 60 events whose second feature is given per event; 40 train, 10 val, 10 test."""
        ids = [f"e{i}" for i in range(60)]
        with open(folder / "ev.csv", "w", newline="") as f:
            csv.writer(f).writerows([["id", "a", "b", "label"], *([r, i * 0.1, second[i], i % 2] for i, r in enumerate(ids))])
        (folder / "m.json").write_text(json.dumps({"train": ids[:40], "val": ids[40:50], "test": ids[50:],
                                                   "groups": {r: f"g{i}" for i, r in enumerate(ids)}}))
        return subprocess.run([sys.executable, str(TRAINER), "--device", "cpu", "--data",
                               str(folder / "ev.csv"), "--split-manifest", str(folder / "m.json"), "--epochs", "1",
                               "--num-workers", "0", "--output-dir", str(folder / out)], capture_output=True, text=True,
                              timeout=600)

    def test_a_feature_is_refused_exactly_when_its_training_values_are_all_equal(self):
        """ML-SMALL-C25, exhaustive over a stated domain: the second feature constant or varying on the training split
        and on the held-out splits (4 cases). Refused (exit 2) exactly when the training values form a set of one."""
        for train_varies, rest_varies in itertools.product((False, True), repeat=2):
            second = [3.0 + 0.5 * (i % 3) * (train_varies if i < 40 else rest_varies) for i in range(60)]
            with self.subTest(train_varies=train_varies, rest_varies=rest_varies), tempfile.TemporaryDirectory() as td:
                run = self.train(Path(td), second)
                refused = len(set(second[:40])) == 1
                self.assertEqual(run.returncode, 2 if refused else 0, run.stderr[-800:])
                if refused:  # a missing script or a bad option exits 2 as well
                    self.assertRegex(run.stdout + run.stderr, r"constant.*\bb\b|\bb\b.*constant")

    def test_model_hash_is_the_hash_of_the_stored_weights(self):
        """ML-SMALL-C26, independent implementation: names, dtypes, shapes and raw bytes read from the checkpoint with
        zipfile and pickle; two output folders with one seed give one hash although the files differ."""
        with tempfile.TemporaryDirectory() as td:
            folder, hashes = Path(td), []
            for out in ("first", "second"):
                run = self.train(folder, [3.0 + 0.5 * (i % 3) for i in range(60)], out)
                self.assertEqual(run.returncode, 0, run.stderr[-800:])
                summary = json.loads((folder / out / "run_summary.json").read_text())
                digest = hashlib.sha256()
                for name, (dtype, size, body) in sorted(read_state(summary["checkpoint"]).items()):
                    digest.update(f"{name}|{dtype}|{size}|".encode() + body)
                self.assertEqual(summary["model_hash"], f"sha256:{digest.hexdigest()}")
                hashes.append(summary["model_hash"])
            self.assertEqual(hashes[0], hashes[1])


if __name__ == "__main__":
    unittest.main()
