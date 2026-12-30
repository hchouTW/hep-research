"""Oracles for sci-fixes ML-SMALL-C25, ML-SMALL-C26 and ML-NEGWEIGHTS through the command line of train_classifier.py,
which is older than the fixes. All inputs are synthetic."""
import contextlib
import csv
import hashlib
import importlib.util
import io
import itertools
import json
import math
import pickle
import subprocess
import sys
import tempfile
import unittest
import zipfile
from fractions import Fraction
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


def load_trainer():
    """train_classifier.py as a module, so that many small trainings share one start of PyTorch."""
    spec = importlib.util.spec_from_file_location("train_classifier_under_test", TRAINER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_job(folder, events):
    """events: (split, first feature, second feature, label, weight) -> the options that name the two input files."""
    ids = [f"e{i}" for i in range(len(events))]
    with open(folder / "ev.csv", "w", newline="") as f:
        csv.writer(f).writerows([["id", "a", "b", "label", "w"], *([r, *event[1:]] for r, event in zip(ids, events))])
    manifest = {split: [r for r, event in zip(ids, events) if event[0] == split] for split in ("train", "val", "test")}
    (folder / "m.json").write_text(json.dumps({**manifest, "groups": {r: f"g{i}" for i, r in enumerate(ids)}}))
    return ["--device", "cpu", "--num-workers", "0", "--weight-col", "w", "--data", str(folder / "ev.csv"),
            "--split-manifest", str(folder / "m.json")]


def train_in_process(trainer, options, out):
    """Exit code, printed text and run summary of one training through the script's main."""
    text = io.StringIO()
    with contextlib.redirect_stdout(text), contextlib.redirect_stderr(text):
        code = trainer.main([*options, "--output-dir", str(out)])
    summary = json.loads((out / "run_summary.json").read_text()) if code == 0 else None
    return code, text.getvalue(), summary


@unittest.skipUnless(TORCH, "PyTorch not installed")
class WeightsHash(unittest.TestCase):
    def test_hash_changes_exactly_when_the_stored_weights_change(self):
        """ML-SMALL-C26, exhaustive over a stated domain: every single edit of the checkpoint of a network with 15
        parameters in 6 tensors. An edit is made after the training and before the summary is written. Expected from what
        was edited, without a hash recipe: a new hash for each parameter moved to the next float32, and for each tensor
        renamed, given another dtype with the same bytes, or another shape with the same bytes (33 edits, all hashes
        different); the same hash when any other entry of the checkpoint is replaced or removed, when the tensors are
        stored in another order, and when only the folder changes."""
        import torch

        trainer = load_trainer()
        original = trainer.write_scores

        def next_float(at):
            def edit(tensor):
                flat = tensor.clone().reshape(-1)
                flat[at] = torch.nextafter(flat[at], torch.tensor(math.inf))
                return flat.reshape(tensor.shape)
            return edit

        def change_tensor(name, edit):
            return lambda doc: doc["model_state_dict"].update({name: edit(doc["model_state_dict"][name])})

        def rename(name):
            return lambda doc: doc["model_state_dict"].update({f"{name}_other": doc["model_state_dict"].pop(name)})

        def reverse(doc):
            doc["model_state_dict"] = dict(reversed(list(doc["model_state_dict"].items())))

        def run(folder, options, label, edit):
            out, calls = folder / label, []

            def write_then_edit(*args, **kwargs):
                original(*args, **kwargs)
                calls.append(1)
                if len(calls) == 2 and edit:  # test and validation scores are written: only the summary is left
                    doc = torch.load(out / "best.pt", map_location="cpu", weights_only=True)
                    edit(doc)
                    torch.save(doc, out / "best.pt")

            trainer.write_scores = write_then_edit
            code, text, summary = train_in_process(trainer, options, out)
            self.assertEqual((code, len(calls)), (0, 2), text[-800:])
            return summary["model_hash"]

        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            options = [*write_job(folder, [("train" if i < 40 else "val" if i < 50 else "test", i * 0.1, i % 3, i % 2, 1)
                                           for i in range(60)]), "--epochs", "1", "--hidden-dim", "2"]
            base = run(folder, options, "base", None)
            doc = torch.load(folder / "base" / "best.pt", map_location="cpu", weights_only=True)
            state = doc["model_state_dict"]
            changed = {}
            for name, tensor in state.items():
                changed.update({f"{name}-value-{at}": change_tensor(name, next_float(at)) for at in range(tensor.numel())})
                changed[f"{name}-name"] = rename(name)
                changed[f"{name}-dtype"] = change_tensor(name, lambda t: t.view(torch.int32))
                changed[f"{name}-shape"] = change_tensor(name, lambda t: t.unsqueeze(0))
            others = [key for key in doc if key != "model_state_dict"]
            same = {"folder": None, "order": reverse}
            for key in others:
                same[f"{key}-replaced"] = lambda d, key=key: d.update({key: "replaced"})
                same[f"{key}-removed"] = lambda d, key=key: d.pop(key)
            self.assertEqual((len(state), len(changed)), (6, 15 + 3 * 6))
            self.assertIn("optimizer_state_dict", others)
            hashes = {base}
            for label, edit in changed.items():
                with self.subTest(changed=label):
                    got = run(folder, options, label, edit)
                    self.assertNotIn(got, hashes)
                    hashes.add(got)
            for label, edit in same.items():
                with self.subTest(same=label):
                    self.assertEqual(run(folder, options, label, edit), base)


@unittest.skipUnless(TORCH, "PyTorch not installed")
class NegativeWeights(unittest.TestCase):
    """ML-NEGWEIGHTS: every treatment that the command offers for --negative-weights keeps what the signed sample says,
    or the summary carries a warning about the bias."""

    def setUp(self):
        self.trainer = load_trainer()
        action = next(a for a in self.trainer.build_parser()._actions if "--negative-weights" in a.option_strings)
        self.treatments = tuple(action.choices)
        self.assertIn("signed", self.treatments)

    def test_every_offered_treatment_keeps_the_class_totals_or_warns(self):
        """Exhaustive over a stated domain: all 16 sign patterns of four signal weights of size 1, 2, 4, 8, for each
        offered treatment. The total training weight of each class equals the exact sum of the weights in the input, or
        a warning is recorded; without a negative weight the total must be equal."""
        kept = 0
        with tempfile.TemporaryDirectory() as td:
            for signs in itertools.product((1, -1), repeat=4):
                signal = [sign * size for sign, size in zip(signs, (1, 2, 4, 8))]
                events = [("train", i, i % 3, 1, w) for i, w in enumerate(signal)]
                events += [("train", i + 0.5, i % 2, 0, 3) for i in range(4)]
                events += [(split, i, i % 3, i % 2, 1) for split in ("val", "test") for i in range(8)]
                exact = [float(sum(Fraction(e[4]) for e in events if e[0] == "train" and e[3] == c)) for c in (0, 1)]
                folder = Path(td) / "".join("+" if s > 0 else "-" for s in signs)
                folder.mkdir()
                options = [*write_job(folder, events), "--epochs", "1", "--hidden-dim", "2"]
                for treatment in self.treatments:
                    with self.subTest(signs=signs, treatment=treatment):
                        code, text, summary = train_in_process(
                            self.trainer, [*options, "--negative-weights", treatment], folder / treatment)
                        self.assertEqual(code, 0, text[-800:])
                        record = summary["weights"]["training"]
                        if min(signs) < 0 and record.get("warning"):
                            continue
                        for got, want in zip(record["sum_w_per_class"], exact):
                            self.assertAlmostEqual(got, want, delta=1e-9)
                        kept += 1
        self.assertGreaterEqual(kept, 16)  # the signed treatment always keeps the totals

    def test_every_offered_treatment_learns_the_symbolic_optimum_or_warns(self):
        """Symbolic: SymPy minimizes the signed cross-entropy of a cell with total signal weight S and background weight B
        over the score. The sample has two cells (a = 0, 1) that each hold events of both signs, so a trained network can
        reach the optimum in each. Scores within 0.02, fixed before the first run. Dropping the negative events, the old
        treatment, moves both optima by more than 0.06 (negative control)."""
        import sympy

        score, s_total, b_total = sympy.symbols("score S B", positive=True)
        loss = -s_total * sympy.log(score) - b_total * sympy.log(1 - score)
        optimum, = sympy.solve(sympy.diff(loss, score), score)

        #        cell: (signal +1, signal -1, background +1, background -1)
        cells = {0: (20, 10, 30, 0), 1: (30, 0, 20, 5)}
        events = []
        for split in ("train", "val", "test"):
            for a, (s_plus, s_minus, b_plus, b_minus) in cells.items():
                for label, weight, count in ((1, 1, s_plus), (1, -1, s_minus), (0, 1, b_plus), (0, -1, b_minus)):
                    events += [(split, a, a, label, weight)] * count
        want, dropped = {}, {}
        for a, (s_plus, s_minus, b_plus, b_minus) in cells.items():
            want[a] = float(optimum.subs({s_total: s_plus - s_minus, b_total: b_plus - b_minus}))
            dropped[a] = float(optimum.subs({s_total: s_plus, b_total: b_plus}))
            self.assertGreater(abs(want[a] - dropped[a]), 0.06)
        compared = []
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            options = [*write_job(folder, events), "--epochs", "300", "--hidden-dim", "16", "--dropout", "0", "--lr", "0.01",
                       "--weight-decay", "0", "--batch-size", "1000"]
            for treatment in self.treatments:
                with self.subTest(treatment=treatment):
                    code, text, summary = train_in_process(
                        self.trainer, [*options, "--negative-weights", treatment], folder / treatment)
                    self.assertEqual(code, 0, text[-800:])
                    if summary["weights"]["training"].get("warning"):
                        continue
                    with open(folder / treatment / "test_scores.csv", newline="") as f:
                        rows = list(csv.DictReader(f))
                    names = {f"e{i}": event[1] for i, event in enumerate(events)}
                    for a in cells:
                        scores = [float(row["score"]) for row in rows if names[row["id"]] == a]
                        self.assertEqual(len(scores), sum(cells[a]))
                        self.assertLess(max(abs(value - want[a]) for value in scores), 0.02, (a, want[a], scores[0]))
                    compared.append(treatment)
        self.assertIn("signed", compared)


if __name__ == "__main__":
    unittest.main()
