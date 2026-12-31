"""train_classifier.py beyond the default MLP classifier: set models, regression, decorrelation, parameter columns, missing
values, early stopping and resume. All events are synthetic."""
import contextlib
import csv
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

TORCH = importlib.util.find_spec("torch") is not None
if TORCH:
    import hep_metrics
    import torch
    import train_classifier
    import training_data
    import training_loop
    import training_models


def write_sample(folder, name="events", n_training=None, n_validation=None, **columns):
    """An .npz table and its split manifest (every event its own group): 1/2, 1/4 and 1/4, or as given."""
    size = len(next(iter(columns.values())))
    np.savez(folder / f"{name}.npz", id=np.arange(size), **columns)
    ids = [str(i) for i in range(size)]
    first = n_training or size // 2
    second = first + (n_validation or (size - first) // 2)
    (folder / f"{name}.json").write_text(json.dumps({"train": ids[:first], "val": ids[first:second], "test": ids[second:],
                                                     "groups": {i: f"g{i}" for i in ids}}))
    return ["--data", folder / f"{name}.npz", "--split-manifest", folder / f"{name}.json", "--device", "cpu"]


def set_sample(rng, size=600, places=5, pad=0.0):
    """Particles with a mask and one event feature. The label follows the sum of pt over the real particles plus met."""
    mask = np.arange(places) < rng.integers(0, places + 1, size)[:, None]
    pt, eta = rng.exponential(1.0, (size, places)), rng.normal(size=(size, places))
    met = rng.normal(size=size)
    label = (np.where(mask, pt, 0).sum(axis=1) + met > 2.5).astype(int)
    return {"pt": np.where(mask, pt, pad), "eta": np.where(mask, eta, pad), "real": mask.astype("int8"), "met": met, "label": label}


SETS = ["--particle-columns", "pt,eta", "--mask-column", "real", "--hidden-dim", "16", "--latent-dim", "8",
        "--attention-heads", "2", "--attention-blocks", "1"]


@unittest.skipUnless(TORCH, "PyTorch not installed")
class TrainerCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def call(self, *arguments):
        """(exit code, stdout, stderr) of the trainer, run in this process."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = train_classifier.main([str(a) for a in arguments])
        return code, out.getvalue(), err.getvalue()

    def train(self, *arguments, out="out"):
        code, shown, err = self.call(*arguments, "--output-dir", self.dir / out)
        self.assertEqual(code, 0, err)
        last = json.loads(shown.splitlines()[-1])
        self.assertEqual((last["status"], Path(last["run_summary"]).resolve()), ("ok", (self.dir / out / "run_summary.json").resolve()))
        self.assertIn("status_label", last)
        return checks.strict_json(self.dir / out / "run_summary.json")

    def refused(self, message, *arguments):
        code, out, err = self.call(*arguments, "--output-dir", self.dir / "refused")
        self.assertEqual(code, 2, err)
        self.assertRegex(json.loads(out)["error"], message)
        self.assertEqual(json.loads(out)["status"], "rejected")
        self.assertRegex(err, message)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def scores(self, out, split="test"):
        with open(self.dir / out / f"{split}_scores.csv", newline="") as handle:
            return list(csv.DictReader(handle))

    def check_files(self, out):
        """A17: the checkpoints fit interface I7."""
        for name in ("best.pt", "last.pt"):
            model, checkpoint = training_loop.load_model(self.dir / out / name)
            self.assertEqual(checks.checkpoint_problems(checkpoint), [])
        return training_loop.load_model(self.dir / out / "best.pt")

    def write_artifact(self, out, semantics):
        path = self.dir / f"{out}-artifact.json"
        done = subprocess.run([sys.executable, "-B", str(checks.ML / "scripts" / "write_ml_artifact.py"), "--run-summary",
                               str(self.dir / out / "run_summary.json"), "--status", "synthetic", "--output-semantics", semantics,
                               "--out", str(path)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        return json.loads(done.stdout)["findings"], json.loads(path.read_text())["extension"]


class DomainUnitsTests(TrainerCase):
    """sci-fix SURROGATE-DOMAIN-UNITS, from the table to the flags of inference.py."""

    def flags(self, out, table):
        done = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "inference.py"), str(self.dir / out / "best.pt"), "--input", str(table),
                               "--device", "cpu", "--output", str(self.dir / f"{out}.csv")], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        with open(self.dir / f"{out}.csv", newline="") as handle:
            return json.loads(done.stdout), [row["out_of_domain"] for row in csv.DictReader(handle)]

    def test_an_energy_in_small_units_hides_no_other_feature(self):
        """Two shapes in a relation, which the second half of the scored events breaks; the energy in MeV and in units of 2^20 MeV."""
        rng = np.random.default_rng(3)
        n, unit = 1200, 2.0 ** -20
        label, energy, first = rng.integers(0, 2, n), rng.exponential(2e5, n) + 1e4, rng.normal(0.3, 0.1, n)
        second = first + rng.normal(0, 0.01, n)
        broken = np.where(np.arange(n) < n // 2, second, 0.65 - second)
        found = {}
        for name, factor in (("mev", 1.0), ("large", unit)):
            arguments = write_sample(self.dir, name, energy=energy * factor, first=first, second=second, label=label)
            summary = self.train(*arguments, "--features", "energy,first,second", "--epochs", 1, "--ood-quantile", 0.99, out=name)
            self.assertNotIn("domain_warnings", summary)
            np.savez(self.dir / f"{name}-new.npz", id=np.arange(n) + 10 ** 6, energy=energy * factor, first=first, second=broken)
            report, found[name] = self.flags(name, self.dir / f"{name}-new.npz")
            self.assertFalse([w for w in report["warnings"] if "relation" in w or "earlier version" in w])
        self.assertEqual(found["mev"], found["large"])
        self.assertLess(found["mev"][:n // 2].count("1"), 0.05 * n / 2)
        self.assertGreater(found["mev"][n // 2:].count("1"), 0.8 * n / 2)

    def test_a_relation_between_features_is_named_by_every_tool(self):
        rng = np.random.default_rng(4)
        first, second, label = *rng.normal(size=(2, 600)), rng.integers(0, 2, 600)
        arguments = write_sample(self.dir, first=first, second=second, total=first + second, label=label)
        (text,) = self.train(*arguments, "--features", "first,second,total", "--epochs", 1)["domain_warnings"]
        self.assertIn("'first', 'second', 'total'", text)
        report, _ = self.flags("out", self.dir / "events.npz")
        self.assertIn(text, report["warnings"])

    def test_single_precision_events_of_a_model_trained_in_double(self):
        """a, b and a + b at 1,000 spreads from zero. The usual events are inside in both precisions; a break of a hundredth of a spread is seen in both."""
        rng = np.random.default_rng(6)

        def events(n):
            first, second = 1000 + rng.normal(size=(2, n))
            return {"first": first, "second": second, "total": first + second}
        arguments = write_sample(self.dir, **events(2000), label=rng.integers(0, 2, 2000))
        self.train(*arguments, "--features", "first,second,total", "--epochs", 1, "--ood-quantile", 0.99)
        scored = events(1000)
        scored["total"][500:] += 0.01
        for kind in ("float64", "float32"):
            np.savez(self.dir / f"{kind}.npz", id=np.arange(1000) + 10 ** 6, **{name: values.astype(kind) for name, values in scored.items()})
            with open(self.dir / f"{kind}.csv", "w", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(["id", *scored])
                writer.writerows(zip(range(1000), *(values.astype(kind).astype(str) for values in scored.values())))
            for table in (f"{kind}.npz", f"{kind}.csv"):
                with self.subTest(table):
                    _, flags = self.flags("out", self.dir / table)
                    self.assertLess(flags[:500].count("1"), 20)
                    self.assertEqual(flags[500:].count("1"), 500)

    def test_the_types_of_the_columns_in_the_file(self):
        """first and second in single, their sum in double precision, and run times on whole 10 minutes in double precision: the types of the file decide."""
        rng = np.random.default_rng(8)

        def events(n):
            first, second = 1000 + rng.normal(size=(2, n))
            start, length = 600 * np.round((1.7e9 + 3e7 * rng.random(n)) / 600), 600.0 * rng.integers(1, 12, n)
            return {"first": first, "second": second, "total": first + second, "start": start, "stop": start + length, "length": length}
        arguments = write_sample(self.dir, **events(2000), label=rng.integers(0, 2, 2000))
        self.train(*arguments, "--features", "first,second,total,start,stop,length", "--epochs", 1, "--ood-quantile", 0.99)
        scored = events(900)
        scored.update({name: scored[name].astype(np.float32) for name in ("first", "second")})
        scored["total"][300:600] += 0.01
        scored["length"][600:] += 100
        np.savez(self.dir / "types.npz", id=np.arange(900) + 10 ** 6, **scored)
        _, flags = self.flags("out", self.dir / "types.npz")
        self.assertLess(flags[:300].count("1"), 12)
        self.assertGreater(min(flags[300:600].count("1"), flags[600:].count("1")), 297)

    def test_too_few_groups_for_a_domain_model(self):
        """Two groups in the training split: the trainer went on to an IndexError; now it says that only the ranges are checked."""
        rng = np.random.default_rng(7)
        arguments = write_sample(self.dir, first=rng.normal(size=800), label=rng.integers(0, 2, 800))
        path = self.dir / "events.json"
        manifest = json.loads(path.read_text())
        manifest["groups"] = {i: f"{part}{k * 2 // len(manifest[part])}" for part in ("train", "val", "test") for k, i in enumerate(manifest[part])}
        path.write_text(json.dumps(manifest))
        summary = self.train(*arguments, "--features", "first", "--epochs", 1)
        domain = torch.load(self.dir / "out" / "best.pt", weights_only=True)["metadata"]["training_domain"]
        self.assertIsNone(domain["model"])
        self.assertIn("too few training rows or groups", domain["method"])
        (text,) = summary["domain_warnings"]
        self.assertIn("only the range of each feature: box-only (too few training rows or groups", text)
        report, _ = self.flags("out", self.dir / "events.npz")
        self.assertIn(text, report["warnings"])

    def test_a_checkpoint_of_an_earlier_version_says_what_it_does_not_see(self):
        """The record of release 0.99.1 in a checkpoint: same flags as there, and a warning."""
        rng = np.random.default_rng(5)
        case = json.loads((Path(__file__).parent / "fixtures" / "domain_records_0_99_1.json").read_text())["cases"]["energy-in-small-units"]
        columns = {name: rng.normal(size=600) for name in case["features"]}
        self.train(*write_sample(self.dir, **columns, label=rng.integers(0, 2, 600)), "--features", ",".join(columns), "--epochs", 1)
        checkpoint = torch.load(self.dir / "out" / "best.pt", weights_only=True)
        checkpoint["metadata"]["training_domain"]["model"] = case["record"]
        torch.save(checkpoint, self.dir / "out" / "best.pt")
        queries = np.array(case["queries"])
        np.savez(self.dir / "queries.npz", id=np.arange(len(queries)), **dict(zip(case["features"], queries.T)))
        report, flags = self.flags("out", self.dir / "queries.npz")
        self.assertEqual(flags, ["0" if status == "inside" else "1" for status in case["statuses"]])
        self.assertEqual(len([w for w in report["warnings"] if "earlier version" in w and "'a' " in w and "'b' " in w]), 1)


class SetModelTests(TrainerCase):
    def test_scores_do_not_depend_on_order_or_padding(self):
        """A3: other particle order, more padding, other padding values, for both networks, with and without event features."""
        rng = np.random.default_rng(5)
        particles, mask = rng.normal(size=(40, 6, 3)), rng.random((40, 6)) < 0.6
        mask[0] = False  # an empty set
        event = rng.normal(size=(40, 2)).astype("float32")
        order = rng.permutation(6)
        wide = np.full((40, 9, 3), 1e6)
        wide[:, 2:8] = particles
        wide_mask = np.zeros((40, 9), dtype=bool)
        wide_mask[:, 2:8] = mask
        for config in ({"type": "PFN", "n_feat": 3, "hidden": 16, "latent": 8}, {"type": "PFN", "n_feat": 3, "pool": "mean"},
                       {"type": "ParTLite", "n_feat": 3, "dim": 16, "heads": 2, "depth": 2, "ff": 32}):
            for n_event in (0, 2):
                torch.manual_seed(1)
                model = training_models.build_model({**config, "n_event": n_event})
                more = (event,) if n_event else ()
                with self.subTest(config=config, n_event=n_event):
                    expected = training_loop.predict(model, (particles, mask, *more))
                    self.assertTrue(np.isfinite(expected).all())
                    self.assertGreater(np.ptp(expected), 1e-3)
                    for changed in ((particles[:, order], mask[:, order], *more), (wide, wide_mask, *more)):
                        np.testing.assert_allclose(training_loop.predict(model, changed), expected, atol=1e-5)
                    if n_event:
                        moved = training_loop.predict(model, (particles, mask, event + 1))
                        self.assertGreater(np.abs(moved - expected).max(), 1e-3)
                        with self.assertRaisesRegex(ValueError, "n_event=2"):
                            training_loop.predict(model, (particles, mask))
                    else:
                        with self.assertRaisesRegex(ValueError, "n_event=0"):
                            training_loop.predict(model, (particles, mask, event))

    def test_runs_with_particles_and_event_features(self):
        columns = set_sample(np.random.default_rng(2), pad=-777.0)
        sample = write_sample(self.dir, **columns)
        for name in ("pfn", "part-lite"):
            with self.subTest(model=name):
                summary = self.train(*sample, "--model", name, *SETS, "--features", "met", "--max-particles", "3",
                                     "--epochs", "12", "--lr", "0.01", "--batch-size", "50", out=name)
                self.assertGreater(summary["metrics"]["test"]["auc_weighted"], 0.9)
                model, checkpoint = self.check_files(name)
                meta = checkpoint["metadata"]
                count = columns["real"][:300].sum(axis=1)
                self.assertEqual(meta["inputs"], {"kind": "sets", "particle_features": ["pt", "eta"], "mask": "real",
                                                  "stored_as": "arrays",
                                                  "event_features": ["met"], "max_particles": 3,
                                                  "truncated_fraction": float((count > 3).mean())})
                self.assertEqual(meta["domain_features"], ["multiplicity", "sum:pt", "max:pt", "sum:eta", "max:eta", "met"])
                self.assertEqual(meta["training_domain"]["max"][0], 5.0)  # the multiplicity before the cut
                # the scores of the run, computed again from the checkpoint through the functions of interface I7
                rows = slice(450, 600)
                stacked = np.stack([columns["pt"], columns["eta"]], axis=2)[rows]
                cut, kept = training_data.first_particles(stacked, columns["real"][rows], 3)
                again = training_loop.predict(model, (
                    training_data.apply_particle_preprocessing(cut, kept, meta["preprocessing"], ["pt", "eta"]), kept,
                    training_data.apply_preprocessing(columns["met"][rows, None], meta["preprocessing"], ["met"])))
                np.testing.assert_allclose([float(r["score"]) for r in self.scores(name)], again, atol=1e-6)
                findings, extension = self.write_artifact(name, "score")
                self.assertEqual([f for f in findings if "training_domain" in str(f)], [])
                self.assertEqual(extension["features"], ["pt", "eta", "met"])

    def test_default_cap_loses_no_training_particle(self):
        sample = write_sample(self.dir, **set_sample(np.random.default_rng(3), size=200))
        summary = self.train(*sample, "--model", "pfn", *SETS, "--epochs", "1")
        self.assertEqual((summary["inputs"]["max_particles"], summary["inputs"]["truncated_fraction"]), (5, 0.0))
        self.assertEqual(summary["features"], ["pt", "eta"])


class ResumeTests(TrainerCase):
    def compare(self, *options, first=3, spare=()):
        """6 epochs at once against `first` epochs and the rest in another folder."""
        whole = self.train(*options, "--epochs", "6", out="whole")
        code, out, err = self.call(*options, "--epochs", "6", "--stop-after-epoch", first, "--output-dir", self.dir / "part")
        self.assertEqual(code, 0, err)
        self.assertIn("test split not evaluated", out)
        last = json.loads(out.splitlines()[-1])
        self.assertEqual((last["status"], last["status_label"], last["stopped"], last["epoch"], last["epochs_planned"]),
                         ("ok", "unvalidated", "stop-after-epoch", first, 6))
        self.assertFalse((self.dir / "part" / "run_summary.json").exists())
        self.assertTrue(self.scores("part", "val"))
        torch.rand(7), np.random.random(5)  # another process would not have these states
        rest = self.train(*options, *spare, "--epochs", "6", "--resume", self.dir / "part" / "last.pt", out="rest")
        logs = [json.loads((self.dir / out / "training_log.json").read_text()) for out in ("whole", "rest")]
        self.assertEqual(len(logs[0]["epochs"]), 6)
        self.assertEqual(logs[0]["epochs"], logs[1]["epochs"])
        self.assertEqual(whole["model_hash"], rest["model_hash"])
        self.assertEqual(whole["metrics"], rest["metrics"])
        self.assertEqual(*((self.dir / out / "test_scores.csv").read_bytes() for out in ("whole", "rest")))
        last = [torch.load(self.dir / out / "last.pt", weights_only=True) for out in ("whole", "rest")]
        self.assertEqual(*({k: v.tolist() for k, v in c["model_state_dict"].items()} for c in last))

    def table(self, size=400):
        rng = np.random.default_rng(8)
        x = rng.normal(size=(size, 2))
        label = (x[:, 0] + rng.normal(size=size) > 0).astype(int)
        return write_sample(self.dir, a=x[:, 0], b=x[:, 1], label=label, w=np.where(rng.random(size) < 0.1, -1.0, 1.0))

    def test_table_model_with_dropout(self):
        self.compare(*self.table(), "--weight-col", "w", "--batch-size", "32", "--hidden-dim", "16")

    def test_row_by_row_batches(self):
        self.compare(*self.table(), "--batch-size", "32", "--hidden-dim", "16", "--loader", "dataloader")

    def test_the_loader_may_change(self):
        self.compare(*self.table(), "--batch-size", "32", "--hidden-dim", "16", spare=("--num-workers", "1"))

    def test_batches_from_workers(self):
        self.compare(*self.table(), "--batch-size", "32", "--hidden-dim", "16", "--num-workers", "1")

    def test_set_model_with_event_features(self):
        self.compare(*write_sample(self.dir, **set_sample(np.random.default_rng(4), size=300)), "--model", "part-lite", *SETS,
                     "--features", "met", "--batch-size", "32", first=2)

    def test_early_stopping_and_its_counter(self):
        """With a learning rate that spoils the model, no epoch after the best one helps; the counter survives a resume."""
        options = [*self.table(), "--batch-size", "32", "--hidden-dim", "16", "--lr", "0.3", "--epochs", "40", "--patience", "4"]
        self.train(*options, out="whole")
        log = json.loads((self.dir / "whole" / "training_log.json").read_text())
        best = log["best"]["epoch"]
        self.assertEqual((log["stopped"], len(log["epochs"])), ("patience", best + 5))
        self.assertLess(len(log["epochs"]), 40)
        code, _, err = self.call(*options, "--stop-after-epoch", best + 3, "--output-dir", self.dir / "part")
        self.assertEqual(code, 0, err)
        self.train(*options, "--resume", self.dir / "part" / "last.pt", out="part")
        self.assertEqual(json.loads((self.dir / "part" / "training_log.json").read_text())["epochs"], log["epochs"])
        # a finished run can be resumed too: nothing is trained, the evaluation is the same
        self.train(*options, "--resume", self.dir / "whole" / "last.pt", out="again")
        self.assertEqual(*((self.dir / out / "test_scores.csv").read_bytes() for out in ("whole", "again")))

    def test_what_does_not_fit_is_refused(self):
        options = [*self.table(), "--batch-size", "32", "--hidden-dim", "16"]
        self.assertEqual(self.call(*options, "--epochs", "6", "--stop-after-epoch", "2", "--output-dir", self.dir / "part")[0], 0)
        last = ("--resume", self.dir / "part" / "last.pt")
        self.refused(r"--epochs \(6 -> 8\)", *options, "--epochs", "8", *last)
        self.refused(r"--lr", *options, "--epochs", "6", "--lr", "0.01", *last)
        self.refused("no resume state", *options, "--epochs", "6", "--resume", self.dir / "part" / "best.pt")
        self.refused("not a checkpoint", *options, "--epochs", "6", "--resume", self.dir / "events.npz")
        table = dict(np.load(self.dir / "events.npz"))
        table["a"][3] += 1e-6
        np.savez(self.dir / "events.npz", **table)
        self.refused("differ from those of the first part", *options, "--epochs", "6", *last)

    def test_the_library_refuses_another_total(self):
        batches = training_loop.batch_loader(np.zeros((8, 1)), np.arange(8) % 2, np.ones(8), batch_size=4, seed=0)
        config = {"type": "MLPClassifier", "input_dim": 1, "hidden_dim": 4, "num_classes": 1}
        path = self.dir / "last.pt"
        training_loop.fit(training_models.build_model(config), batches, lambda _: 1.0, training_loop.classification_loss,
                          training_loop.FitSettings(epochs=3, stop_after_epoch=1),
                          lambda state, _: training_loop.save_checkpoint(path, state, {"model": config}, {}, resume=True))
        with self.assertRaisesRegex(ValueError, "cosine schedule"):
            training_loop.fit(training_models.build_model(config), batches, lambda _: 1.0, training_loop.classification_loss,
                              training_loop.FitSettings(epochs=4), resume=torch.load(path, weights_only=True))


@unittest.skipUnless(TORCH, "PyTorch not installed")
class BatchTests(unittest.TestCase):
    def test_memory_batches_equal_those_of_the_dataloader(self):
        rng = np.random.default_rng(1)
        x, y, w = rng.normal(size=(103, 3)), np.arange(103) % 2, rng.normal(size=103)
        rows = {"extra": (w + 1,), "batch_size": 10, "seed": 4}
        today = torch.utils.data.DataLoader(  # the DataLoader without workers, as batch_loader built it before
            torch.utils.data.TensorDataset(torch.as_tensor(x, dtype=torch.float32), torch.as_tensor(x > 0), torch.as_tensor(y),
                                           *(torch.as_tensor(a, dtype=torch.float32) for a in (w, w + 1))),
            batch_size=10, shuffle=True, generator=torch.Generator().manual_seed(4))
        loaders = [today, *(training_loop.batch_loader((x, x > 0), y, w, **rows, **kind)
                            for kind in ({}, {"loader": "dataloader"}, {"num_workers": 2}))]
        orders = []
        for _ in range(3):
            pairs = list(zip(*loaders, strict=True))
            for first, *others in pairs:
                for second in others:
                    self.assertEqual([t.dtype for t in first], [t.dtype for t in second])
                    self.assertTrue(all(torch.equal(a, b) for a, b in zip(first, second, strict=True)))
            orders.append(torch.cat([batch[3] for batch, *_ in pairs]).tolist())
        self.assertEqual(len(loaders[0]), 11)
        self.assertEqual(sorted(orders[0]), sorted(np.float32(w).tolist()))
        self.assertNotEqual(orders[0], orders[1])
        self.assertNotEqual(orders[0], np.float32(w).tolist())

    def test_loader_options(self):
        rows = (np.zeros((4, 1)), np.zeros(4), np.ones(4))
        self.assertIsInstance(training_loop.batch_loader(*rows, batch_size=2, seed=0, num_workers=1), torch.utils.data.DataLoader)
        with self.assertRaisesRegex(ValueError, "without workers"):
            training_loop.batch_loader(*rows, batch_size=2, seed=0, num_workers=1, loader="memory")
        with self.assertRaisesRegex(ValueError, "one value per row"):
            training_loop.batch_loader(*rows, extra=(np.zeros((4, 1)),), batch_size=2, seed=0)

    def test_extra_columns_with_every_kind_of_target(self):
        """A15: n_classes 2, 1 and None. Row i has the protected value 100 + i. The weights are -1 for class 0 and 3 for
        class 1, so a batch of all rows has a class with negative net weight, but a positive sum."""
        label = np.arange(12) % 2
        for n_classes, targets, bad in ((2, label, 1), (1, label.astype("float32"), 0), (None, label + 0.25, 0)):
            with self.subTest(n_classes=n_classes):
                seen = []

                def loss(outputs, target, weights, protected):
                    seen.extend(zip(target.tolist(), weights.tolist(), protected.tolist()))
                    return (weights * (outputs[:, 0] - target.float()) ** 2).sum() / weights.abs().sum()
                model = training_models.build_model({"type": "MLPClassifier", "input_dim": 1, "hidden_dim": 4, "num_classes": 1})
                weights = np.where(label == 1, 3.0, -1.0)
                batches = training_loop.batch_loader(np.zeros((12, 1)), targets, weights, extra=(100.0 + np.arange(12),),
                                                     batch_size=12, seed=1)
                state = training_loop.fit(model, batches, lambda _: 1.0, loss,
                                          training_loop.FitSettings(epochs=1, n_classes=n_classes, extra_columns=1))
                self.assertEqual(sorted(seen, key=lambda row: row[2]),
                                 [(float(targets[i]), float(weights[i]), 100.0 + i) for i in range(12)])
                self.assertEqual(state["history"][0]["train"]["nonpositive_net_weight_batches"], bad)
                with self.assertRaisesRegex(ValueError, "extra column"):
                    training_loop.fit(model, batches, lambda _: 1.0, loss, training_loop.FitSettings(epochs=1, n_classes=n_classes))

    def test_net_weight_without_classes(self):
        batches = [(torch.zeros(4, 1), torch.zeros(4), torch.tensor([1.0, 1.0, -1.0, -2.0]))]
        for n_classes in (1, None):
            state = training_loop.fit(training_models.build_model({"type": "MLPClassifier", "input_dim": 1, "hidden_dim": 4, "num_classes": 1}),
                                      batches, lambda _: 1.0, training_loop.regression_loss("mse"),
                                      training_loop.FitSettings(epochs=1, n_classes=n_classes))
            self.assertEqual(state["history"][0]["train"]["nonpositive_net_weight_batches"], 1)


class RegressionTests(TrainerCase):
    def test_losses_against_their_formulas(self):
        """A9: signed weights; Huber against scipy, the others written out."""
        from scipy.special import huber
        rng = np.random.default_rng(3)
        out, truth, w = rng.normal(0, 3, 200), rng.normal(0, 3, 200), rng.normal(0.3, 1, 200)
        r = truth - out
        expected = {"mse": r**2, "l1": np.abs(r), "huber": huber(1.7, r), "quantile": np.where(r > 0, 0.2 * r, -0.8 * r)}
        tensors = [torch.as_tensor(a) for a in (out[:, None], truth, w)]
        for kind, per_event in expected.items():
            want = float((w * per_event).sum() / np.abs(w).sum())
            loss = training_loop.regression_loss(kind, huber_delta=1.7, quantile=0.2)
            self.assertAlmostEqual(float(loss(*tensors)) / want, 1.0, delta=1e-6, msg=kind)
            scaled = training_loop.regression_loss(kind, scale=4.0, huber_delta=1.7, quantile=0.2)
            power = 1 if kind in ("l1", "quantile") else 2
            self.assertAlmostEqual(float(scaled(*tensors)) * 4.0**power / want, 1.0, delta=1e-6, msg=kind)
        for wrong in ({"kind": "mae"}, {"kind": "quantile", "quantile": 1.0}, {"kind": "mse", "scale": 0.0}):
            with self.assertRaises(ValueError):
                training_loop.regression_loss(**wrong)

    def test_mean_and_median_of_a_skewed_target(self):
        """A8: y = exp(0.8 x + 0.5 e) has the conditional median exp(0.8 x) and the mean exp(0.8 x + 0.125). The validation
        split is large, because the tail makes the squared error that selects the epoch noisy."""
        rng = np.random.default_rng(11)

        def draw(size, center):
            x = rng.normal(center, 1.0, size)
            return x, np.exp(0.8 * x + 0.5 * rng.normal(size=size))
        x, y = draw(160000, 0.0)
        sample = write_sample(self.dir, x=x, energy=y, n_training=80000, n_validation=60000)
        far = dict(zip(("x", "energy"), draw(5000, 0.7)))
        np.savez(self.dir / "far.npz", id=np.arange(5000) + 10**6, **far)
        options = [*sample, "--task", "regression", "--label-col", "energy", "--epochs", "15", "--batch-size", "1000", "--lr", "0.003",
                   "--hidden-dim", "32", "--dropout", "0", "--weight-decay", "0"]
        truths = {"mse": np.exp(0.8 * x + 0.125), "quantile": np.exp(0.8 * x)}
        for kind, other in (("mse", "quantile"), ("quantile", "mse")):
            with self.subTest(loss=kind):
                more = ["--closure-data", self.dir / "far.npz"] if kind == "mse" else []
                summary = self.train(*options, "--loss", kind, *more, out=kind)
                rows = self.scores(kind)
                events = np.array([int(r["id"]) for r in rows])
                np.testing.assert_allclose([float(r["label"]) for r in rows], y[events])
                got, central = np.array([float(r["score"]) for r in rows]), np.abs(x[events]) < 1.5
                error = {k: float(np.abs(got / t[events] - 1)[central].mean()) for k, t in truths.items()}
                self.assertLess(error[kind], 0.03, error)
                self.assertGreater(error[other], 0.08, error)
                rmse = math.sqrt(np.mean((got - y[events]) ** 2))
                self.assertAlmostEqual(summary["metrics"]["test"]["rmse_weighted"], rmse, places=9)
                if kind == "quantile":
                    self.assertAlmostEqual(summary["metrics"]["test"]["fraction_truth_below_prediction"], 0.5, delta=0.03)
                    self.assertEqual(summary["regression_validation"]["closure_alt_spectrum"]["status"], "not-run")
        self.check_files("mse")
        report = checks.strict_json(self.dir / "mse" / "run_summary.json")["regression_validation"]
        self.assertEqual((report["response_kind"], report["closure_alt_spectrum"]["status"]), ("ratio", "done"))
        self.assertAlmostEqual(report["closure_alt_spectrum"]["truth_mean"], far["energy"].mean())
        findings, extension = self.write_artifact("mse", "regression-value")  # A16
        self.assertEqual([f for f in findings if "regression_validation" in str(f)], [])
        self.assertLessEqual({"response_vs_truth", "response_vs_reco", "closure_alt_spectrum", "outlier_fraction"},
                             set(extension["regression_validation"]))

    def test_report_by_hand(self):
        truth = np.repeat([1.0, 2.0], 50)
        ratio = np.tile(np.linspace(0.75, 1.25, 50), 2) * np.repeat([1.0, 2.0], 50)
        report = training_loop.regression_report(truth * ratio, truth, np.ones(100), bins=2)
        self.assertEqual([(r["low"], r["high"], r["n"]) for r in report["response_vs_truth"]], [(1.0, 1.5, 50), (1.5, 2.0, 50)])
        self.assertAlmostEqual(report["response_vs_truth"][0]["response"], 1.0, delta=0.011)
        self.assertAlmostEqual(report["response_vs_truth"][1]["resolution"], 0.34, delta=0.021)
        shifted = training_loop.regression_report(np.array([0.5, -1.5, 100.5]), np.array([0.0, -2.0, 100.0]), np.ones(3))
        self.assertEqual((shifted["response_kind"], shifted["response_median"], shifted["n_left_out"]), ("difference", 0.5, 0))
        by_ratio = training_loop.regression_report(np.array([0.5, -1.0, 50.0]), np.array([0.0, -2.0, 100.0]), np.ones(3), kind="ratio")
        self.assertEqual((by_ratio["response_median"], by_ratio["n_left_out"]), (0.5, 1))


def signed_mixture(rng, size):
    """(values, weights +-1): positive events 0.8 N(0, 1) + 0.2 N(1.5, 0.5) and negative events N(1.5, 0.5), a fifth of the rows.
    The signed density is N(0, 1): median 0 and half the 16-84% width 0.9945. With |w| the median is 0.5 or more."""
    u = rng.random(size)
    return np.where(u < 0.6, rng.normal(size=size), rng.normal(1.5, 0.5, size)), np.where(u < 0.8, 1.0, -1.0)


class SignedReportTests(TrainerCase):
    def test_signed_weights_of_a_known_distribution(self):
        """The exact conditional mean closes, although a fifth of the weights is negative."""
        rng = np.random.default_rng(21)
        size = 200000
        noise, w = signed_mixture(rng, size)
        x = rng.normal(size=size)
        report = training_loop.regression_report(10 + x, 10 + x + noise, w, kind="difference", bins=5)
        # error of the median: sqrt(pi / 2 / n_eff) = 0.0047 with n_eff = 72,000, times 1.3 for the local negative weights
        self.assertAlmostEqual(report["response_median"], 0.0, delta=0.025)
        self.assertAlmostEqual(report["resolution"], 0.99446, delta=0.025)
        self.assertAlmostEqual(report["n_eff"], w.sum() ** 2 / size, places=3)
        self.assertLess(abs(report["outlier_fraction"]), 1e-3)
        for row in report["response_vs_reco"]:
            self.assertAlmostEqual(row["response"], 0.0, delta=0.06)
            self.assertAlmostEqual(row["resolution"], 0.99446, delta=0.06)
        self.assertIn("signed weights", report["definition"])
        # mirrored values give the mirrored median: the rule for several crossings prefers no side
        mirrored = training_loop.regression_report(10 + x + noise, 10 + x, w, kind="difference")
        self.assertAlmostEqual(mirrored["response_median"], -report["response_median"], delta=1e-3)

    def test_the_same_numbers_as_the_bdt_trainer(self):
        """One rule for one quantity: response, resolution, outliers and RMSE of train_bdt.py for the same predictions."""
        import bdt_evaluation
        rng = np.random.default_rng(6)
        truth = rng.uniform(1, 9, 4000)
        pred, w = truth * rng.normal(1, 0.2, 4000), np.where(rng.random(4000) < 0.2, -1.0, 1.0) * rng.uniform(0.5, 1.5, 4000)
        got, want = bdt_evaluation.regression_checks(np, pred, truth, w), training_loop.regression_report(pred, truth, w, kind="ratio")
        for block in ("response_vs_truth", "response_vs_reco"):
            self.assertEqual(len(got[block]), len(want[block]))
            for a, b in zip(got[block], want[block]):
                self.assertEqual(a["n"], b["n"])
                np.testing.assert_allclose([a["response"], a["resolution"]], [b["response"], b["resolution"]], rtol=1e-12)
        self.assertAlmostEqual(got["outlier_fraction"], want["outlier_fraction"], delta=1e-12)
        metrics = training_loop.evaluate_regression(pred, truth, w, lambda p, t, v: ((p[:, 0] - t) ** 2 * v).sum() / v.abs().sum())
        self.assertAlmostEqual(bdt_evaluation.weighted_rmse(np, pred, truth, w), metrics["rmse_weighted"], delta=1e-12)

    def test_quantiles_by_hand(self):
        quantiles = training_loop.signed_quantiles
        # C = 1/8, 2/8, ..., 8/8: the usual quantiles, also with ties and with integer weights instead of repeated values
        self.assertEqual(quantiles(np.arange(8.0), np.ones(8), (0.16, 0.5, 0.84)), [1.0, 3.0, 6.0])
        self.assertEqual(quantiles(np.array([2.0, 1.0, 1.0, 3.0]), np.ones(4), (0.5,)), [1.0])
        # C = 2/4, 1/4, 2/4, 3/4, 4/4: 0.5 is reached at 0 and, after the fall at 1, for good at 2
        self.assertEqual(quantiles(np.arange(5.0), np.array([2.0, -1.0, 1.0, 1.0, 1.0]), (0.5,)), [1.0])
        self.assertEqual(quantiles(np.arange(3.0), np.array([1.0, -1.0, -1.0]), (0.5,)), [None])  # net weight -1
        self.assertEqual(quantiles(np.arange(4.0), np.ones(4), (0.16, 0.5)), [None, 1.0])  # 4 x 0.16 < 1 event below
        self.assertEqual(quantiles(np.arange(9.0), np.array([1.0] * 5 + [-1.0] * 4), (0.5,)), [None])  # n_eff = 1/9

    def test_bin_without_net_weight_is_null(self):
        truth = np.repeat([1.0, 2.0], 20)
        w = np.where(np.arange(40) < 20, 1.0, np.where(np.arange(40) % 2 == 0, 1.0, -1.1))
        rows = training_loop.regression_report(truth * 1.1, truth, w, bins=2)["response_vs_truth"]
        self.assertAlmostEqual(rows[0]["response"], 1.1)
        self.assertEqual((rows[-1]["response"], rows[-1]["resolution"], rows[-1]["n"]), (None, None, 20))

    def test_a_run_and_its_closure_with_signed_weights(self):
        rng = np.random.default_rng(22)
        noise, w = signed_mixture(rng, 60000)
        x = rng.normal(size=60000)
        sample = write_sample(self.dir, n_training=20000, n_validation=20000, x=x, energy=10 + x + noise, w=w)
        noise, w = signed_mixture(rng, 20000)
        x = rng.normal(0.5, 1.0, 20000)
        np.savez(self.dir / "far.npz", id=np.arange(20000) + 10**6, x=x, energy=10 + x + noise, w=w)
        summary = self.train(*sample, "--task", "regression", "--label-col", "energy", "--weight-col", "w", "--epochs", "6",
                             "--batch-size", "1000", "--lr", "0.005", "--hidden-dim", "16", "--dropout", "0",
                             "--response-kind", "difference", "--closure-data", self.dir / "far.npz")
        validation = summary["regression_validation"]
        for report in (validation, validation["closure_alt_spectrum"]):
            self.assertAlmostEqual(report["response_median"], 0.0, delta=0.15)
            self.assertIn("signed weights", report["definition"])
        far = validation["closure_alt_spectrum"]
        self.assertAlmostEqual(far["truth_mean"], np.sum(w * (10 + x + noise)) / w.sum())
        self.assertAlmostEqual(far["truth_mean"], 10.5, delta=0.06)


class PhysicsOptionTests(TrainerCase):
    def test_decorrelation(self):
        """A5: the second feature follows the mass. The penalty lowers the sculpting; the summary names what it costs."""
        rng = np.random.default_rng(6)
        size = 12000
        label = rng.integers(0, 2, size)
        mass = np.where(label == 1, rng.normal(0.0, 0.3, size), rng.uniform(-2, 2, size))
        sample = write_sample(self.dir, a=rng.normal(1.0 * label, 1.0), b=-np.abs(mass) + rng.normal(0, 0.3, size), label=label,
                              mass=1e-6 * mass + 1e-3, w=np.where(rng.random(size) < 0.05, -1.0, 1.0))
        summary = self.train(*sample, "--weight-col", "w", "--protected-column", "mass", "--disco-lambda", "5", "--epochs", "8",
                             "--batch-size", "500", "--lr", "0.005", "--hidden-dim", "32", "--dropout", "0")
        self.assertEqual(summary["features"], ["a", "b"])
        report = summary["decorrelation"]
        expected = 500 * (label[:6000] == 0).mean()
        self.assertEqual(report["min_background_events"], math.ceil(expected / 2))
        self.assertLess(report["with_penalty"]["distance_correlation_sq"], 0.5 * report["reference"]["distance_correlation_sq"])
        jsd = [{p["target_eff_s"]: p["jsd"] for p in report[k]["working_points"]}[0.5] for k in ("with_penalty", "reference")]
        self.assertLess(jsd[0], 0.5 * jsd[1])
        for point, after, before in zip(report["rejection_loss"], report["with_penalty"]["working_points"],
                                        report["reference"]["working_points"], strict=True):
            self.assertAlmostEqual(point["relative_loss"], 1 - after["rejection"] / before["rejection"])
            self.assertGreater(point["relative_loss"], 0)
        log = json.loads((self.dir / "out" / "training_log.json").read_text())["epochs"]
        self.assertAlmostEqual(log[-1]["val_objective"], log[-1]["val_loss_weighted"] + 5 * log[-1]["val_distance_correlation_sq"])
        # the reference is the run without the option
        plain = self.train(*sample, "--weight-col", "w", "--features", "a,b", "--epochs", "8", "--batch-size", "500", "--lr", "0.005",
                           "--hidden-dim", "32", "--dropout", "0", out="plain")
        self.assertEqual(plain["metrics"]["test"]["auc_weighted"], report["reference"]["auc_weighted"])

    def test_batches_without_the_penalty_are_counted(self):
        """Batches of 16 with 5% background: most have fewer than two background events. The counts are those of the batches that the
        loss saw; a resumed run has the same ones."""
        rng = np.random.default_rng(12)
        size = 3000
        label, batches = (rng.random(size) > 0.05).astype(int), []
        sample = write_sample(self.dir, a=rng.normal(label, 1.0), label=label, mass=rng.normal(size=size))
        made = training_loop.decorrelated_loss

        class Spy:
            def __init__(self, *arguments):
                self.__dict__["inner"] = made(*arguments)

            def __call__(self, outputs, targets, weights, protected):
                batches.append(int((targets == 0).sum()))
                return self.inner(outputs, targets, weights, protected)

            def __getattr__(self, name):
                return getattr(self.inner, name)

            def __setattr__(self, name, value):
                setattr(self.inner, name, value)
        options = [*sample, "--protected-column", "mass", "--disco-lambda", "1", "--disco-reference", "none", "--epochs", "3", "--hidden-dim", "8"]
        with mock.patch.object(train_classifier, "decorrelated_loss", Spy):
            for size_of_batch, per_epoch, large in ((16, 94, True), (500, 3, False)):
                batches.clear()
                code, shown, err = self.call(*options, "--batch-size", size_of_batch, "--output-dir", self.dir / "out")
                self.assertEqual(code, 0, err)
                report = checks.strict_json(self.dir / "out" / "run_summary.json")["decorrelation"]
                self.assertEqual(len(batches), 3 * per_epoch)
                left_out = [n < report["min_background_events"] for n in batches]
                epochs = json.loads((self.dir / "out" / "training_log.json").read_text())["epochs"]
                self.assertEqual([e["train"].get("batches_without_penalty") for e in epochs],
                                 [sum(left_out[k * per_epoch:(k + 1) * per_epoch]) for k in range(3)])
                self.assertEqual((report["batches"], report["batches_without_penalty"]), (len(batches), sum(left_out)))
                self.assertAlmostEqual(report["share_without_penalty"], sum(left_out) / len(batches))
                self.assertEqual(sum(left_out) > 0.4 * len(batches), large)
                self.assertEqual(f"WARNING: {sum(left_out)} of {len(batches)} training batches" in err, large)
                self.assertEqual("get no penalty at all" in err, True)        # both sizes have fewer than 100 background events
                self.assertIn(f"batches_without_penalty={sum(left_out[-per_epoch:])}", shown)
                if large:
                    whole = epochs
                else:
                    self.assertEqual(sum(left_out), 0)
        part = [*options, "--batch-size", 16]
        self.assertEqual(self.call(*part, "--stop-after-epoch", "1", "--output-dir", self.dir / "part")[0], 0)
        self.train(*part, "--resume", self.dir / "part" / "last.pt", out="part")
        self.assertEqual(json.loads((self.dir / "part" / "training_log.json").read_text())["epochs"], whole)

    def test_enough_background_gives_no_warning(self):
        rng = np.random.default_rng(14)
        label = np.arange(4000) % 2
        sample = write_sample(self.dir, a=rng.normal(label, 1.0), label=label, mass=rng.normal(size=4000))
        code, _, err = self.call(*sample, "--protected-column", "mass", "--disco-lambda", "1", "--disco-reference", "none", "--epochs", "2",
                                 "--batch-size", "500", "--output-dir", self.dir / "out")
        self.assertEqual((code, err), (0, ""))
        report = checks.strict_json(self.dir / "out" / "run_summary.json")["decorrelation"]
        self.assertEqual([report.get(k) for k in ("batches", "batches_without_penalty", "share_without_penalty")], [8, 0, 0.0])

    def test_penalty_against_the_numpy_reference(self):
        """A6: background only, weights |w|, in float32 also for half-precision outputs."""
        rng = np.random.default_rng(9)
        logits, mass, w = rng.normal(size=300), rng.normal(size=300), rng.normal(0.5, 1, 300)
        y = rng.integers(0, 2, 300)
        mass[y == 0] += logits[y == 0]
        columns = [torch.as_tensor(a) for a in (logits[:, None], y, w, mass)]
        score = 1 / (1 + np.exp(-logits))
        want = hep_metrics.distance_correlation_sq(score[y == 0], mass[y == 0], np.abs(w[y == 0]))
        got = training_loop.background_dependence(*columns)
        self.assertEqual(got.dtype, torch.float32)
        self.assertAlmostEqual(float(got), want, delta=1e-5)
        plain = training_loop.classification_loss(*columns[:3])
        self.assertAlmostEqual(float(training_loop.decorrelated_loss(3.0)(*columns) - plain), 3 * want, delta=3e-5)
        n = int((y == 0).sum())  # a batch with too few background events has no penalty, but counts in the loss
        self.assertEqual(float(training_loop.decorrelated_loss(3.0, n + 1)(*columns)), float(plain))
        self.assertGreater(float(training_loop.decorrelated_loss(3.0, n)(*columns)), float(plain))
        half = training_loop.background_dependence(columns[0].to(torch.bfloat16), *columns[1:])
        self.assertEqual(half.dtype, torch.float32)
        none = training_loop.background_dependence(columns[0], torch.ones(300), *columns[2:])
        self.assertEqual(float(none), 0.0)

    def test_the_parameter_alone_says_nothing(self):
        """A7: signal at three unequal masses. Control: background left at one value."""
        rng = np.random.default_rng(10)
        size = 20000
        label = rng.integers(0, 2, size)
        mass = np.where(label == 1, rng.choice([500.0, 750.0, 1000.0], size, p=[0.6, 0.3, 0.1]), 500.0)
        sample = write_sample(self.dir, theta=mass, a=rng.normal(size=size), label=label)
        options = ["--features", "theta", "--epochs", "3", "--batch-size", "500", "--hidden-dim", "16"]
        n = [int((label[15000:] == c).sum()) for c in (0, 1)]
        width = math.sqrt((sum(n) + 1) / (12 * n[0] * n[1]))
        summary = self.train(*sample, *options, "--parameter-columns", "theta")
        self.assertLess(abs(summary["metrics"]["test"]["auc_weighted"] - 0.5), 3 * width)
        report = summary["parameterization"]
        self.assertLess(abs(report["auc_parameter_alone_test"]["theta"] - 0.5), 3 * width)
        self.assertEqual((report["points_train"], summary["training_domain"]["theta"]), ([[500], [750], [1000]], [500, 1000]))
        control = self.train(*sample, *options, out="control")
        self.assertGreater(control["metrics"]["test"]["auc_weighted"] - 0.5, 10 * width)

    def test_parameter_points_are_evaluated_one_by_one(self):
        """Signal at theta sits at a = theta. Every point is separated from background that is evaluated at the same point."""
        rng = np.random.default_rng(12)
        size = 12000
        label = rng.integers(0, 2, size)
        theta = np.where(label == 1, rng.choice([-2.0, 2.0], size), np.nan)
        a = np.where(label == 1, np.nan_to_num(theta) + rng.normal(0, 0.5, size), rng.uniform(-4, 4, size))
        summary = self.train(*write_sample(self.dir, a=a, theta=theta, label=label), "--features", "a", "--parameter-columns",
                             "theta", "--epochs", "10", "--batch-size", "200", "--lr", "0.005", "--dropout", "0")
        self.assertEqual((summary["features"], summary["parameters"]), (["a", "theta"], ["theta"]))
        self.assertEqual(self.check_files("out")[1]["metadata"]["parameterization"],
                         {"columns": ["theta"], "seed": summary["parameterization"]["seed"], "range": {"theta": [-2.0, 2.0]}})
        for point in summary["parameterization"]["auc_per_point_test"]:
            # the best cut is on |a - theta|; for signal N(theta, 0.5) and background uniform on [-4, 4] its AUC is
            # 1 - E|e| of the signal times 2 / 8 (all of |e| < 2 lies inside), with E|e| = 0.5 sqrt(2 / pi)
            self.assertAlmostEqual(point["auc_weighted"], 1 - 0.25 * 0.5 * math.sqrt(2 / math.pi), delta=0.02)

    def test_missing_values_recover_the_filled_sample(self):
        """A11 and A20: 5% of -999 in the best feature."""
        rng = np.random.default_rng(13)
        size = 16000
        label = rng.integers(0, 2, size)
        x = rng.normal(label[:, None] * [0.8, 0.3, 0.3, 0.3], 1.0, (size, 4))
        absent = rng.random(size) < 0.05
        stored = x.copy()
        stored[absent, 0] = -999.0
        filled = x.copy()
        filled[absent, 0] = x[:8000][~absent[:8000], 0].mean()
        options = ["--epochs", "10", "--batch-size", "200", "--hidden-dim", "32", "--features", "a,b,c,d"]
        auc, domain = {}, {}
        for name, values, more in (("filled", filled, []), ("declared", stored, ["--missing-values", "-999"]), ("silent", stored, [])):
            sample = write_sample(self.dir, name, label=label, **dict(zip("abcd", values.T)))
            auc[name] = self.train(*sample, *options, *more, out=name)["metrics"]["test"]["auc_weighted"]
            meta = self.check_files(name)[1]["metadata"]
            domain[name] = meta["training_domain"]
            if name == "declared":
                step = meta["preprocessing"][0]
                self.assertAlmostEqual(step["fill"]["a"], filled[absent][0, 0])
                self.assertEqual(step["training_missing_rate"], {"a": float(absent[:8000].mean())})
                self.assertEqual(meta["model"]["input_dim"], 5)
        self.assertLess(abs(auc["declared"] - auc["filled"]), 0.01, auc)
        self.assertGreater(auc["filled"] - auc["silent"], 0.03, auc)
        self.assertGreater(domain["declared"]["min"][0], -100)
        self.assertEqual(domain["silent"]["min"][0], -999)
        np.testing.assert_allclose(domain["declared"]["min"], domain["filled"]["min"], rtol=1e-12)
        limits = [domain[name]["model"]["thresholds"]["mahalanobis"] for name in ("declared", "filled")]
        self.assertAlmostEqual(*limits, places=9)

    def test_missing_event_feature_of_a_set_model(self):
        columns = set_sample(np.random.default_rng(14), size=300)
        columns["met"][::7] = -999.0
        summary = self.train(*write_sample(self.dir, **columns), "--model", "pfn", *SETS, "--features", "met",
                             "--missing-values", "met=-999", "--epochs", "1")
        meta = self.check_files("out")[1]["metadata"]
        self.assertEqual([s["step"] for s in meta["preprocessing"]], ["missing-values", "standardize", "standardize-particles"])
        self.assertEqual(meta["model"]["n_event"], 2)
        self.assertGreater(summary["domain_features"]["met"][0], -10)
        self.assertGreater(summary["training_domain"]["met"][0], -10)


class RefusalTests(TrainerCase):
    def test_a_constant_protected_column_is_refused_whatever_its_last_digit(self):
        rng = np.random.default_rng(16)
        x = rng.normal(size=1200)
        for number, value in enumerate((0.1, 1 / 3, 91.2, 0.5)):
            sample = write_sample(self.dir, f"events{number}", x=x, label=(x + rng.normal(size=1200) > 0).astype(int), mass=np.full(1200, value))
            self.refused("constant on the training split", *sample, "--features", "x", "--epochs", "1", "--disco-lambda", "1", "--protected-column", "mass")

    def test_combinations_without_a_meaning(self):
        rng = np.random.default_rng(15)
        columns = {**set_sample(rng, size=200), "energy": rng.normal(size=200), "flat": np.ones(200)}
        columns["met"][150:] = -5.0  # only outside the training split
        sample = write_sample(self.dir, **columns)
        table = [*sample, "--features", "met", "--epochs", "1"]
        sets = [*sample, "--model", "pfn", *SETS, "--epochs", "1"]
        target = [*table, "--task", "regression", "--label-col", "energy"]
        for message, arguments in (
                ("needs --particle-columns", [*table, "--model", "pfn"]), ("need --model pfn", [*table, "--particle-columns", "pt"]),
                ("plain MLP", ["--task", "regression"]), ("need --task regression", [*table, "--loss", "l1"]),
                ("need classes", [*target, "--class-balancing", "equal-sum"]), ("two-class", [*target, "--parameter-columns", "met"]),
                ("need each other", [*table, "--disco-lambda", "1"]), ("need each other", [*table, "--protected-column", "energy"]),
                (">= 0", [*table, "--disco-lambda", "nan", "--protected-column", "energy"]),
                ("constant", [*table, "--disco-lambda", "1", "--protected-column", "flat"]),
                ("constant on the training", [*table[:-4], "--features", "flat"]), ("varies by less", [*target, "--label-col", "flat"]),
                ("huber", [*target, "--huber-delta", "1"]), ("between 0 and 1", [*target, "--loss", "quantile", "--quantile", "1"]),
                ("at least 1", [*table, "--patience", "0"]), ("no workers", [*table, "--loader", "memory", "--num-workers", "1"]),
                ("NUMBER", [*table, "--missing-values", "nan"]), ("no event-level feature", [*table, "--missing-values", "pt=0"]),
                ("not in training", [*table, "--missing-values", "-5"]), ("never has", [*table, "--missing-values", "met=77"]),
                ("divisible", [*sets, "--model", "part-lite", "--attention-heads", "3"]),
                ("undefined summary", [*sets, "--domain-features", "mean:pt"]), ("twice", [*sets, "--domain-features", "sum:pt,sum:pt"]),
                ("several values per row", [*table[:-4], "--features", "pt"]),
                ("mask", [*sets, "--mask-column", "pt"]), ("not found", [*sets, "--mask-column", "absent"])):
            with self.subTest(message=message, arguments=arguments[8:]):
                self.refused(message, *arguments)

    def test_sizes_and_device(self):
        sample = write_sample(self.dir, **set_sample(np.random.default_rng(16), size=100))
        for option in ("--hidden-dim", "--latent-dim", "--attention-heads", "--attention-blocks", "--epochs", "--batch-size"):
            self.refused("must be at least 1", *sample, "--model", "part-lite", *SETS, option, "0")
        self.refused("between 0 and 1", *sample, "--features", "met", "--dropout", "2")
        self.refused("negative", *sample, "--features", "met", "--num-workers", "-1")
        self.refused("--device foo", *sample, "--features", "met", "--device", "foo")

    def test_a_mask_that_nobody_names(self):
        columns = set_sample(np.random.default_rng(18), size=120)
        columns["particle_mask"] = columns.pop("real")
        without = [word for word in SETS if word not in ("--mask-column", "real")]
        sample = [*write_sample(self.dir, **columns), "--model", "pfn", *without, "--epochs", "1", "--output-dir", self.dir / "out"]
        code, _, err = self.call(*sample)
        self.assertEqual(code, 0, err)
        self.assertIn("['particle_mask'] that look like a mask", err)
        self.assertNotIn("look like a mask", self.call(*sample, "--mask-column", "particle_mask")[2])

    @unittest.skipUnless(importlib.util.find_spec("pyarrow"), "pyarrow not installed")
    def test_closure_arrays_beside_training_lists(self):
        import pyarrow
        import pyarrow.parquet
        columns = set_sample(np.random.default_rng(19), size=120)
        real, target = columns.pop("real").astype(bool), columns.pop("label").astype(float)
        sample = write_sample(self.dir, **columns, target=target)
        lists = {name: [v[r].tolist() for v, r in zip(columns.pop(name), real)] for name in ("pt", "eta")}
        pyarrow.parquet.write_table(pyarrow.table({"id": np.arange(120), "target": target, **columns, **lists}), self.dir / "events.parquet")
        without = [word for word in SETS if word not in ("--mask-column", "real")]
        self.refused("padding would count", "--data", self.dir / "events.parquet", *sample[2:], "--model", "pfn", *without, "--task", "regression",
                     "--label-col", "target", "--closure-data", self.dir / "events.npz")

    def test_closure_sample_is_checked_before_the_training(self):
        rng = np.random.default_rng(17)
        a, b = rng.normal(size=(2, 400))
        energy = 10 + a + b
        sample = write_sample(self.dir, a=np.where(np.arange(400) % 10 == 0, -999.0, a), b=b, energy=energy)
        options = [*sample, "--task", "regression", "--label-col", "energy", "--missing-values", "-999", "--epochs", "1"]
        other = {"id": np.arange(400) + 1000, "a": a, "b": b, "energy": energy}
        self.train(*options, out="refused")
        folder = self.dir / "refused"
        before = {p.name: p.read_bytes() for p in folder.iterdir() if p.suffix in (".pt", ".csv") or p.name == "run_summary.json"}
        for message, change in (("'b' has the missing value -999.0 in --closure-data", {"b": np.where(a > 1, -999.0, b)}),
                                ("not found|missing", {"energy": None}), ("no event with a weight", {"energy": np.zeros(400)})):
            np.savez(self.dir / "far.npz", **{k: v for k, v in {**other, **change}.items() if v is not None})
            self.refused(message, *options, "--closure-data", self.dir / "far.npz")
        self.refused("absent", *options, "--closure-data", self.dir / "absent.npz")
        # refused before the training: the earlier run is whole
        self.assertEqual({name: (folder / name).read_bytes() for name in before}, before)
        np.savez(self.dir / "far.npz", **other)
        done = self.train(*options, "--closure-data", self.dir / "far.npz")
        self.assertEqual(done["regression_validation"]["closure_alt_spectrum"]["status"], "done")

    def test_a_broken_off_training_leaves_no_old_summary(self):
        sample = write_sample(self.dir, a=np.arange(40.0), label=np.arange(40) % 2)
        self.train(*sample, "--epochs", "1")
        with mock.patch.object(train_classifier, "predict", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.call(*sample, "--epochs", "1", "--seed", "3", "--output-dir", self.dir / "out")
        for name in ("run_summary.json", "test_scores.csv", "val_scores.csv", "training_log.json"):
            self.assertFalse((self.dir / "out" / name).exists(), name)

    def test_files_of_an_earlier_run(self):
        """A refused run changes neither the configuration nor the checkpoints; a run whose training starts replaces both."""
        sample = write_sample(self.dir, a=np.arange(40.0), same=np.ones(40), label=np.arange(40) % 2)
        self.train(*sample, "--features", "a", "--epochs", "2")
        folder = self.dir / "out"
        names = ("config.json", "best.pt", "last.pt", "run_summary.json")
        before = {name: (folder / name).read_bytes() for name in names}
        for bad in (["--features", "nothing"], ["--hidden-dim", "0"], ["--protected-column", "same", "--disco-lambda", "1"]):
            self.assertEqual(self.call(*sample, "--seed", "9", *bad, "--output-dir", folder)[0], 2, bad)
            self.assertEqual({name: (folder / name).read_bytes() for name in names}, before, bad)
        self.assertEqual(self.call(*sample, "--features", "a", "--seed", "9", "--lr", "1e30", "--epochs", "2", "--grad-clip", "0", "--output-dir", folder)[0], 2)
        self.assertEqual(json.loads((folder / "config.json").read_text())["seed"], 9)
        self.assertFalse((folder / "best.pt").exists() or (folder / "run_summary.json").exists())    # no epoch was a best one
        self.assertEqual(torch.load(folder / "last.pt", weights_only=True)["config"]["seed"], 9)

    def test_resume_in_the_same_folder(self):
        """The file that --resume reads stays until the next epoch replaces it, also when that epoch never ends."""
        options = [*write_sample(self.dir, a=np.arange(200.0) % 7, label=np.arange(200) % 2), "--epochs", "4", "--batch-size", "20"]
        whole = self.train(*options, out="whole")
        folder = self.dir / "part"
        self.assertEqual(self.call(*options, "--stop-after-epoch", "2", "--output-dir", folder)[0], 0)
        resumed = [*options, "--resume", folder / "last.pt", "--output-dir", folder]
        before = {name: (folder / name).read_bytes() for name in ("best.pt", "last.pt")}
        with mock.patch.object(training_loop, "_train_one_epoch", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.call(*resumed)
        self.assertEqual({name: (folder / name).read_bytes() for name in before}, before)
        self.assertEqual(self.call(*resumed)[0], 0)
        done = checks.strict_json(folder / "run_summary.json")
        self.assertEqual((done["model_hash"], done["metrics"]), (whole["model_hash"], whole["metrics"]))
        # nothing left to train: the checkpoints stay
        self.assertEqual(self.call(*resumed)[0], 0)
        self.check_files("part")
        # another folder that holds an older run: its checkpoints go
        self.train(*options, "--seed", "5", out="other")
        with mock.patch.object(training_loop, "_train_one_epoch", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.call(*options, "--seed", "6", "--output-dir", self.dir / "other")
        self.assertFalse((self.dir / "other" / "best.pt").exists() or (self.dir / "other" / "last.pt").exists())

    def test_earlier_abbreviations_still_work(self):
        """The long options of 33407bfa9; every prefix that named one of them must still do so."""
        earlier = ("--help --config --seed --device --data --split-manifest --allow-unchecked-split --id-col --label-col "
                   "--weight-col --features --label-names --units --grouping-key --status --train-size --val-size --test-size "
                   "--input-dim --num-classes --synthetic-group-size --synthetic-negative-fraction --hidden-dim --dropout "
                   "--batch-size --num-workers --epochs --lr --weight-decay --grad-clip --precision --negative-weights "
                   "--resample-max-cell --class-balancing --working-points --ood-quantile --output-dir").split()
        values = {"--precision": "bf16", "--negative-weights": "abs", "--class-balancing": "equal-sum", "--status": "observed",
                  "--help": None}

        def parsed(words):
            with contextlib.redirect_stderr(io.StringIO()) as err, contextlib.redirect_stdout(io.StringIO()):
                try:
                    return vars(train_classifier.build_parser().parse_args(train_classifier.full_option_names(words)))
                except SystemExit as exc:  # 0 is --help
                    return exc.code or "help", err.getvalue()
        checked = 0
        for option in earlier:
            words = [] if option in ("--allow-unchecked-split", "--help") else [values.get(option, "1")]
            expected = parsed([option, *words])
            for end in range(3, len(option)):
                prefix = option[:end]
                if prefix not in earlier and sum(other.startswith(prefix) for other in earlier) == 1:
                    self.assertEqual(parsed([prefix, *words]), expected, prefix)
                    self.assertNotEqual(expected[0] if isinstance(expected, tuple) else 0, 2, expected)
                    if words:
                        self.assertEqual(parsed([f"{prefix}={words[0]}"]), expected, prefix)
                    checked += 1
        self.assertGreater(checked, 200)
        self.assertEqual(train_classifier.parse_args(["--st", "observed", "--res=7"]).resample_max_cell, 7)

    def test_status_labels_that_no_artifact_can_carry(self):
        """observed beside synthetic or asimov is refused before anything is read or written; the built-in sample is synthetic."""
        missing = ["--data", self.dir / "none.npz", "--split-manifest", self.dir / "none.json"]
        for options, other in (([*missing, "--status", "synthetic", "--status", "observed"], "synthetic"),
                               ([*missing, "--status", "observed", "--status", "asimov"], "asimov"), (["--status", "observed"], "synthetic")):
            with self.subTest(options=options[-4:]):
                self.refused(f"--status: the status label 'observed' cannot stand beside '{other}'", *options)
                self.assertFalse((self.dir / "refused").exists())
        sample = write_sample(self.dir, a=np.arange(80.0), label=np.arange(80) % 2)
        self.train(*sample, "--epochs", "1", "--status", "preliminary", "--status", "observed")
        self.assertEqual(checks.strict_json(self.dir / "out" / "run_summary.json")["status"], ["preliminary", "observed"])

    def test_missing_package_or_table_leaves_no_output(self):
        sample = write_sample(self.dir, a=np.arange(8.0), label=np.arange(8) % 2)
        out = self.dir / "never"
        self.assertEqual(self.call("--data", self.dir / "absent.csv", *sample[2:], "--output-dir", out)[0], 2)
        with mock.patch.object(train_classifier, "read_events", side_effect=train_classifier.MissingDependency("numpy")):
            code, stdout, err = self.call(*sample, "--output-dir", out)
        report = json.loads(stdout)
        self.assertEqual((code, report["status"], report["status_label"]), (3, "missing-dependency", "unvalidated"), err)
        self.assertFalse(out.exists())

    def test_configuration_file(self):
        path = self.dir / "c.yaml"
        path.write_text("model:\n  type: pfn\n  pool: mean\ndata:\n  particle_columns: [pt, eta]\n  missing_values: -999\n")
        if importlib.util.find_spec("yaml") is None:
            self.skipTest("PyYAML not installed")
        args = train_classifier.parse_args(["--config", str(path)])
        self.assertEqual((args.model, args.pool, args.particle_columns, args.missing_values), ("pfn", "mean", "pt,eta", ["-999"]))
        path.write_text("model:\n  type: transformer\n")
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()) as err:
            train_classifier.parse_args(["--config", str(path)])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("not one of", err.getvalue())

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "PyYAML not installed")
    def test_a_configuration_file_that_holds_no_map_is_bad_input(self):
        path = self.dir / "c.yaml"
        for text, message in (("- epochs\n- 3\n", "not a list"), ("[]", "not a list"), ("epochs", "not a str"), ("3", "not a int"), ("0", "not a int"),
                              ("false", "not a bool"), ("epochs: [1", "is not a YAML file"), ("5: 1", "unknown config key 5")):
            path.write_text(text)
            with self.subTest(text=text), self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()) as err:
                train_classifier.parse_args(["--config", str(path)])
            self.assertEqual(caught.exception.code, 2)
            self.assertIn(message, err.getvalue())
        path.write_text("# nothing yet\n")
        self.assertEqual(train_classifier.parse_args(["--config", str(path)]).epochs, train_classifier.parse_args([]).epochs)

    @unittest.skipUnless(importlib.util.find_spec("yaml"), "PyYAML not installed")
    def test_options_with_several_values_in_the_configuration_file(self):
        """A single value is a list of one, as on the command line; a wrong one is refused with the name of its key."""
        path = self.dir / "c.yaml"
        for text, key, expected in (("status: observed", "status", ["observed"]), ("status: [preliminary, observed]", "status", ["preliminary", "observed"]),
                                    ("working_points: 0.4", "working_points", [0.4]), ("working_points: ['0.4', 0.6]", "working_points", [0.4, 0.6]),
                                    ("missing-values: [-999, a=5]", "missing_values", ["-999", "a=5"])):
            path.write_text(text)
            with self.subTest(text=text):
                self.assertEqual(getattr(train_classifier.parse_args(["--config", str(path)]), key), expected)
        for text, message in (("status: wrong", "'status' in .*: 'wrong' is not one of"), ("status: [observed, 5]", "'status' in .*: 5 is not one of"),
                              ("working_points: high", "'working_points' in .*: could not convert"), ("working_points: [[0.4]]", "'working_points' in ")):
            path.write_text(text)
            with self.subTest(text=text), self.assertRaises(SystemExit) as caught, contextlib.redirect_stderr(io.StringIO()) as err:
                train_classifier.parse_args(["--config", str(path)])
            self.assertEqual(caught.exception.code, 2)
            self.assertRegex(err.getvalue(), message)
        path.write_text("data:\n  status: observed\n")       # the built-in sample is synthetic
        self.refused("'observed' cannot stand beside 'synthetic'", "--config", path)


if __name__ == "__main__":
    unittest.main()
