"""Lane D2: inference.py with every model of the trainer, calibrations of more classes, and the scored sample (I3, I7, I8).

The expected scores come from forward passes written here in NumPy, from the network called event by event without padding,
and from the formulas of the interfaces; the expected flags from the ranges evaluated by hand.
"""
import contextlib
import csv
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

FEATURES = ["pt", "eta", "mass"]
CLASSES = ["light", "charm", "bottom", "tau"]


def sigmoid(z):
    return 1 / (1 + np.exp(-z))


def softmax(z):
    z = np.exp(z - z.max(axis=1, keepdims=True))
    return z / z.sum(axis=1, keepdims=True)


class FixtureTests(unittest.TestCase):
    def test_fixtures_this_lane_reads_and_writes(self):
        for name in ("checkpoint_metadata", "checkpoint_metadata_sets"):
            self.assertEqual(checks.metadata_problems(checks.strict_json(checks.FIXTURES / f"{name}.json")), [])
        self.assertEqual(checks.class_calibration_problems(checks.strict_json(checks.FIXTURES / "class_calibration.json")), [])
        self.assertEqual(checks.scored_sample_problems(checks.FIXTURES / "scored_sample.csv"), [])


    def test_optional_domain_counts(self):
        """The shared check accepts full_model and range_failures, and refuses wrong types and impossible numbers."""
        with tempfile.TemporaryDirectory() as folder:
            sample = Path(folder) / "s.csv"
            sample.write_bytes((checks.FIXTURES / "scored_sample.csv").read_bytes())
            side = checks.strict_json(checks.FIXTURES / "scored_sample.csv.json")
            rows, outside = side["rows"], side["domain"]["out_of_domain"]
            self.assertGreater(outside, 0)

            def problems(**counts):
                Path(f"{sample}.json").write_text(json.dumps({**side, "domain": {**side["domain"], **counts}}))
                return checks.scored_sample_problems(sample)
            for good in ({}, {"range_failures": outside}, {"full_model": {"checked": rows, "flagged": outside}, "range_failures": 0},
                         {"full_model": {"checked": 0, "flagged": 0}}):
                self.assertEqual(problems(**good), [], good)
            for bad in ({"range_failures": -1}, {"range_failures": outside + 1}, {"range_failures": 1.0}, {"range_failures": True},
                        {"range_failures": None}, {"full_model": None}, {"full_model": [1, 1]}, {"full_model": {"checked": 1}},
                        {"full_model": {"checked": 0, "flagged": 1}}, {"full_model": {"checked": rows + 1, "flagged": 0}},
                        {"full_model": {"checked": rows, "flagged": -1}}, {"full_model": {"checked": "1", "flagged": 0}},
                        {"full_model": {"checked": rows, "flagged": outside + 1}}, {"other": 1}, {"checked": rows + 1}):
                self.assertEqual(len(problems(**bad)), 1, bad)


RANGE_ONLY = ("the training domain is only the range of each feature: box-only. An event inside all ranges is not flagged, also when it breaks a relation "
              "of the features or lies in a gap of the training")


class InferenceCase(unittest.TestCase):
    def setUp(self):
        import torch
        torch.manual_seed(3)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.rng = np.random.default_rng(11)

    def infer(self, table, *options, checkpoint="model.pt", code=0):
        """The JSON summary of one call. A checkpoint that holds only ranges must say so once; this warning is taken out for the tests of the others."""
        import inference
        out, argv = io.StringIO(), ["inference.py", str(self.dir / checkpoint), "--input", str(table), "--device", "cpu"]
        if "--scored-sample" in options and not {"--status", "--sample-kind"} & set(options):
            argv += ["--sample-kind", "simulation"]
        with mock.patch.object(sys, "argv", [*argv, *map(str, options)]), contextlib.redirect_stdout(out):
            found = inference.main()
        self.assertEqual(found, code, out.getvalue())
        report = json.loads(out.getvalue())
        if report.get("domain_method") == "box-only":
            self.assertEqual(report["warnings"].count(RANGE_ONLY), 1)
            report["warnings"].remove(RANGE_ONLY)
        return report

    def rejected(self, table, *options, says, **where):
        """Exit 2, the reason, and no file written."""
        before = sorted(self.dir.iterdir())
        report = self.infer(table, *options, code=2, **where)
        self.assertEqual((report["status"], report["status_label"]), ("rejected", "unvalidated"))
        self.assertIn(says, report["error"])
        self.assertEqual(sorted(self.dir.iterdir()), before)

    def save(self, network, name="model.pt", **changes):
        """A checkpoint with the metadata of a table model, changed as asked."""
        import torch
        meta = {"task": "classification", "features": FEATURES, "units": {}, "labels": ["background", "signal"],
                "preprocessing": [{"step": "standardize", "features": FEATURES, "mean": [50.0, 0.1, 90.0],
                                   "std": [20.0, 1.2, 9.0]}],
                "training_domain": self.box([0.0, -2.5, 60.0], [100.0, 2.5, 120.0]), "weights": {}, "seeds": {},
                "precision": "fp32", "grouping_key": "run", "split_manifest": "s.json",
                "split_manifest_sha256": "sha256:" + "c" * 64, **changes}
        self.assertEqual(checks.metadata_problems(meta), [])
        torch.save({"epoch": 1, "model_state_dict": network.state_dict(), "metadata": meta, "config": {}}, self.dir / name)
        return meta

    @staticmethod
    def box(low, high):
        return {"min": low, "max": high, "fit_on": "train", "quantile": 0.999, "method": "box-only", "model": None}

    def csv(self, columns, name="in.csv"):
        with open(self.dir / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(zip(*columns.values(), strict=True))
        return self.dir / name

    def arrays(self, name="in.npz", **columns):
        np.savez(self.dir / name, **columns)
        return self.dir / name

    def read(self, path):
        with open(path, newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def scores(self, report, column="score"):
        return np.array([np.nan if r[column] is None else r[column] for r in report["rows"]])


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class TableModelTests(InferenceCase):
    def test_a_model_with_a_constant_feature_of_an_earlier_release_is_named(self):
        """The feature eta was 0.1 in every training event; its stored std is the rounding error of a million rows."""
        step = {"step": "standardize", "features": FEATURES, "mean": [50.0, 0.1, 90.0], "std": [20.0, 1.3e-12, 9.0]}
        table = self.arrays(id=np.arange(4), **{f: np.array([50.0, 60.0, 70.0, 80.0]) if k != 1 else np.array([0.1, 0.1, 0.11, 0.1]) for k, f in enumerate(FEATURES)})
        for low, high, named in ((0.1, 0.1, True), (-2.5, 2.5, False)):
            self.dense_model(preprocessing=[step], training_domain=self.box([0.0, low, 60.0], [100.0, high, 120.0]))
            found = [text for text in self.infer(table)["warnings"] if f"'{FEATURES[1]}': constant in the training" in text]
            self.assertEqual(len(found), int(named))

    def dense_model(self, outputs=1, inputs=3, shift=0.0, **changes):
        import torch
        import training_models
        config = {"type": "MLPClassifier", "input_dim": inputs, "hidden_dim": 5, "num_classes": outputs, "dropout": 0.3}
        network = training_models.build_model(config)
        with torch.no_grad():
            network.net[6].bias += shift
        meta = self.save(network, model=config, **changes)
        self.weights = {k: v.numpy().astype(float) for k, v in network.state_dict().items()}
        return meta

    def forward(self, z):
        """The MLP by hand: linear, ReLU, linear, ReLU, linear; no dropout at inference."""
        for layer in ("net.0", "net.3", "net.6"):
            z = z @ self.weights[f"{layer}.weight"].T + self.weights[f"{layer}.bias"]
            z = z if layer == "net.6" else np.maximum(z, 0)
        return z

    def events(self, n=40):
        x = np.column_stack([self.rng.uniform(5, 95, n), self.rng.uniform(-2, 2, n), self.rng.uniform(65, 115, n)])
        return x, (x - [50.0, 0.1, 90.0]) / [20.0, 1.2, 9.0]

    def table(self, x, name="in.csv", **more):
        return self.csv({"id": [f"e{i}" for i in range(len(x))], **{f: map(repr, x[:, j].tolist()) for j, f in enumerate(FEATURES)},
                         **more}, name)

    def test_two_class_score_and_present_checkpoint_layout(self):
        import torch
        self.dense_model()
        x, z = self.events()
        report = self.infer(self.table(x))
        np.testing.assert_allclose(self.scores(report), sigmoid(self.forward(z)[:, 0]), atol=1e-5)
        self.assertEqual(report["n_out_of_domain"], 0)
        self.assertEqual(list(report["rows"][0]), ["id", "score", "out_of_domain", "ood_reasons"])
        old = torch.load(self.dir / "model.pt", weights_only=True)      # the oldest layout names neither type nor task
        del old["metadata"]["model"]["type"], old["metadata"]["task"]
        torch.save(old, self.dir / "old.pt")
        self.assertEqual(self.infer(self.dir / "in.csv", checkpoint="old.pt")["rows"], report["rows"])

    def test_rows_with_a_non_finite_feature_get_no_score(self):
        self.dense_model()
        x, _ = self.events(6)
        clean = self.scores(self.infer(self.table(x)))
        broken = np.insert(x, [0, 3], x[:2], axis=0)
        broken[0, 0], broken[4, 2] = np.nan, np.inf
        report = self.infer(self.table(broken))
        keep = [1, 2, 3, 5, 6, 7]
        np.testing.assert_allclose(self.scores(report)[keep], clean, atol=1e-6)
        self.assertEqual([r["score"] for r in report["rows"]].count(None), 2)
        self.assertEqual([r["out_of_domain"] for r in report["rows"]], [1, 0, 0, 0, 1, 0, 0, 0])
        self.assertEqual(report["rows"][0]["ood_reasons"], "outside:non-finite")
        self.assertEqual((report["n_non_finite"], report["n_out_of_domain"], report["n_outside"]), (2, 2, 2))
        broken[:] = np.nan
        report = self.infer(self.table(broken), "--scored-sample", self.dir / "s.csv")   # no row left
        self.assertEqual({r["score"] for r in self.read(self.dir / "s.csv")}, {""})
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])

    def test_overflowing_output_is_an_empty_score(self):
        self.dense_model()
        x, _ = self.events(3)
        x[1, 0] = 1e300                                       # finite, but not in float32
        report = self.infer(self.table(x), "--scored-sample", self.dir / "s.csv")
        self.assertEqual([r["score"] == "" for r in self.read(self.dir / "s.csv")], [False, True, False])
        self.assertIn("no finite model output", report["warnings"][0])
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])

    def test_domain_check_uses_the_named_features_in_their_order(self):
        x, _ = self.events(5)
        x[1, 0], x[2, 1], x[3, 2] = 150.0, 3.0, 40.0          # one feature outside each
        table = self.table(x)
        self.dense_model()
        self.assertEqual([r["out_of_domain"] for r in self.infer(table)["rows"]], [0, 1, 1, 1, 0])
        self.dense_model(domain_features=["mass", "pt"], training_domain=self.box([60.0, 0.0], [120.0, 100.0]))
        report = self.infer(table)
        self.assertEqual([r["ood_reasons"] for r in report["rows"]], ["", "outside:range:pt", "", "outside:range:mass", ""])
        self.assertEqual(report["domain_features"], ["mass", "pt"])

    def test_declared_sentinels(self):
        """Filled and marked as in training; the domain check sees the filled value; the rates are reported."""
        step = {"step": "missing-values", "features": {"pt": [-1.0], "eta": [-999.0, -99.0]}, "fill": {"eta": 0.4, "pt": 30.0},
                "indicators": ["pt_missing", "eta_missing"]}
        standardize = {"step": "standardize", "features": FEATURES, "mean": [50.0, 0.1, 90.0], "std": [20.0, 1.2, 9.0]}
        x, _ = self.events(8)
        x[2, 1], x[4, 1], x[4, 0], x[5, 2] = -999.0, -99.0, -1.0, -999.0     # the last one is not declared for mass
        filled = x.copy()
        filled[2, 1], filled[4, 1], filled[4, 0] = 0.4, 0.4, 30.0
        marks = np.zeros((8, 2))
        marks[4, 0], marks[[2, 4], 1] = 1, 1
        table = self.table(x)
        for rates in (None, {"eta": 0.05, "pt": 0.0}):
            this = dict(step) if rates is None else {**step, "training_missing_rate": rates}
            self.dense_model(inputs=5, preprocessing=[this, standardize])
            report = self.infer(table)
            z = np.c_[(filled - [50.0, 0.1, 90.0]) / [20.0, 1.2, 9.0], marks]
            np.testing.assert_allclose(self.scores(report), sigmoid(self.forward(z)[:, 0]), atol=1e-5)
            self.assertEqual([r["out_of_domain"] for r in report["rows"]], [0, 0, 0, 0, 0, 1, 0, 0])
            wanted = rates or {"eta": None, "pt": None}
            self.assertEqual(report["missing_values"], {"eta": {"rate": 0.25, "training_rate": wanted["eta"]},
                                                        "pt": {"rate": 0.125, "training_rate": wanted["pt"]}})
            self.assertEqual(any("training rate" in w for w in report["warnings"]), rates is None)

    def test_regression_gives_the_raw_output(self):
        self.dense_model(task="regression", labels=["energy"], shift=-3.0)
        x, z = self.events(200)
        expected = self.forward(z)[:, 0]
        self.assertTrue((expected < 0).any())
        self.infer(self.table(x), "--scored-sample", self.dir / "s.csv")
        np.testing.assert_allclose([float(r["score"]) for r in self.read(self.dir / "s.csv")], expected, atol=1e-5)
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
        self.assertEqual(checks.strict_json(self.dir / "s.csv.json")["score_kind"], "value")
        cal = self.dir / "cal.json"
        cal.write_text(json.dumps({"calibration": {"method": "temperature", "params": {"temperature": 2.0}}}))
        self.rejected(self.dir / "in.csv", "--calibration", cal, says="regression")

    # ---- calibration

    def calibration(self, name="cal.json", **changes):
        """The fixture of I8 for the model in model.pt, with changes in the calibration block; None drops a key."""
        document = checks.strict_json(checks.FIXTURES / "class_calibration.json")
        document["model_hash"] = changes.pop("model_hash", self.model_hash)
        document["calibration"].update(changes)
        document["calibration"] = {k: v for k, v in document["calibration"].items() if v is not None}
        (self.dir / name).write_text(json.dumps(document))
        return document["calibration"]

    def test_calibration_of_four_classes(self):
        self.dense_model(outputs=4, labels=CLASSES)
        x, z = self.events()
        table, columns = self.table(x), [f"score_{c}" for c in CLASSES]
        raw = self.infer(table)
        self.model_hash = raw["model_hash"]
        p = np.array([[r[c] for c in columns] for r in raw["rows"]])
        np.testing.assert_allclose(p, softmax(self.forward(z)), atol=1e-5)
        for method, params in (("vector", None), ("temperature", {"temperature": 1.7, "input": "log-probability"})):
            block = self.calibration(method=method, **({"params": params} if params else {}))
            report = self.infer(table, "--calibration", self.dir / "cal.json", "--output", self.dir / "o.csv",
                                "--scored-sample", self.dir / "s.csv")
            expected = checks.apply_class_calibration(p, block)
            sample, plain = self.read(self.dir / "s.csv"), self.read(self.dir / "o.csv")
            np.testing.assert_allclose([[float(r[f"calibrated_{c}"]) for c in columns] for r in sample], expected, atol=1e-9)
            np.testing.assert_allclose([[float(r[c]) for c in columns] for r in plain], expected, atol=1e-9)
            np.testing.assert_allclose([[float(r[c]) for c in columns] for r in sample], p, atol=0)
            self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
            side = checks.strict_json(self.dir / "s.csv.json")
            self.assertEqual(side["calibration"], {"sha256": checks.sha256_of(self.dir / "cal.json"), "method": method})
            self.assertEqual(report["calibration"]["ratio_working_points"][0]["cut"], 0.62)

    def test_calibration_by_hand(self):
        """p = (1/2, 1/4, 1/4), T = 1/2 squares the odds: (4, 1, 1) / 6. Offset ln 2 on the second class: (2, 2, 1) / 5."""
        import inference
        p = np.array([[0.5, 0.25, 0.25]])
        for block, expected in (({"method": "temperature", "params": {"temperature": 0.5}}, [4 / 6, 1 / 6, 1 / 6]),
                                ({"method": "vector", "params": {"scale": [1, 1, 1], "offset": [0, np.log(2), 0]}}, [0.4, 0.4, 0.2])):
            np.testing.assert_allclose(inference.calibrated_scores(p, {"calibration": block})[0], expected, atol=1e-12)

    def test_calibration_that_does_not_fit_is_refused(self):
        self.dense_model(outputs=4, labels=CLASSES)
        x, _ = self.events(3)
        table = self.table(x)
        self.model_hash = self.infer(table)["model_hash"]
        vector = {"scale": [1.0] * 4, "offset": [0.0] * 4, "input": "log-probability"}
        for says, changes in (("classes", {"classes": CLASSES[::-1]}), ("classes", {"classes": None}),
                              ("another model", {"model_hash": "sha256:" + "0" * 64}),
                              ("scale", {"params": {**vector, "scale": [1.0] * 3}}),
                              ("offset", {"params": {**vector, "offset": [0.0, 0.0, 0.0, None]}}),
                              ("log-probability", {"params": {**vector, "input": "logit"}}),
                              ("positive", {"method": "temperature", "params": {"temperature": 0.0, "input": "log-probability"}}),
                              ("positive", {"method": "temperature", "params": {"temperature": -1.0, "input": "log-probability"}}),
                              ("platt", {"method": "platt", "params": {"a": 1.0, "b": 0.0}})):
            with self.subTest(says=says, changes=changes):
                self.calibration(**changes)
                self.rejected(table, "--calibration", self.dir / "cal.json", "--scored-sample", self.dir / "s.csv", says=says)
        self.calibration()
        self.dense_model()                                            # the file of four classes for a model of two
        self.model_hash = self.infer(table)["model_hash"]
        self.calibration()
        self.rejected(table, "--calibration", self.dir / "cal.json", says="two-class")

    # ---- scored sample

    def test_two_class_scored_sample(self):
        """score is the model output and calibrated_score the calibrated one; kept cells stay as in the file."""
        self.dense_model()
        x, _ = self.events(4)
        x[1, 0], x[2, 1] = 500.0, np.nan
        more = {"run": ["007", "7", " 7 ", "7.0"], "event": ["9007199254740993", "9007199254740995", "1e3", ""],
                "weight": ["-1.10", "0.30000000000000004", "1", "+2"], "note": ['a,"b"', "x\ny", "é", "-"]}
        table = self.table(x, **more)
        raw = self.scores(self.infer(table))
        (self.dir / "cal.json").write_text(json.dumps({"calibration": {"method": "platt", "params": {"a": 2.0, "b": 0.5}}}))
        report = self.infer(table, "--calibration", self.dir / "cal.json", "--scored-sample", self.dir / "s.csv",
                            "--keep-columns", "weight,run,event,note,pt", "--status", "synthetic")
        self.assertNotIn("rows", report)
        rows, given = self.read(self.dir / "s.csv"), self.read(table)
        self.assertEqual(list(rows[0]), ["id", "fold", "score", "calibrated_score", "out_of_domain", "ood_reasons", "weight",
                                         "run", "event", "note", "pt"])
        for name in ("id", "weight", "run", "event", "note", "pt"):
            self.assertEqual([r[name] for r in rows], [r[name] for r in given])
        good = [0, 1, 3]
        np.testing.assert_allclose([float(rows[i]["score"]) for i in good], raw[good], atol=0)
        odds = (raw[good] / (1 - raw[good])) ** 2 * np.exp(0.5)
        np.testing.assert_allclose([float(rows[i]["calibrated_score"]) for i in good], odds / (1 + odds), atol=1e-9)
        self.assertEqual((rows[2]["score"], rows[2]["calibrated_score"]), ("", ""))
        self.assertEqual([r["out_of_domain"] for r in rows], ["0", "1", "1", "0"])
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
        side = checks.strict_json(self.dir / "s.csv.json")
        self.assertEqual((side["status_label"], side["fold_rule"]["rule"], side["sample_kind"], side["region"]),
                         ("synthetic", "single-model", "simulation", None))
        self.assertEqual(side["model_hash"], report["model_hash"])

    def test_arrays_as_input(self):
        """An .npz table gives the scores of the CSV table; integers keep their last digit."""
        self.dense_model()
        x, _ = self.events(5)
        event = np.arange(5) + 9007199254740993
        table = self.arrays(id=event, **{f: x[:, j] for j, f in enumerate(FEATURES)}, weight=np.array([0.1, -1, 2, 3, 4]))
        self.infer(table, "--scored-sample", self.dir / "s.csv", "--keep-columns", "weight")
        rows = self.read(self.dir / "s.csv")
        self.assertEqual([r["id"] for r in rows], [str(v) for v in event.tolist()])
        self.assertEqual([r["weight"] for r in rows], ["0.1", "-1.0", "2.0", "3.0", "4.0"])
        np.testing.assert_allclose([float(r["score"]) for r in rows], self.scores(self.infer(self.table(x))), atol=0)

    def test_chunks_do_not_change_the_result(self):
        import inference
        self.dense_model()
        x, _ = self.events(23)
        x[4, 0], x[9, 1] = np.nan, 7.0
        table = self.table(x, tag=[f"t{i}" for i in range(23)])
        files = []
        for size in (inference.CHUNK_ROWS, 5):
            with mock.patch.object(inference, "CHUNK_ROWS", size):
                self.infer(table, "--scored-sample", self.dir / f"s{size}.csv", "--keep-columns", "tag")
            files.append(self.read(self.dir / f"s{size}.csv"))
        plain = self.csv({f: map(repr, x[:, j].tolist()) for j, f in enumerate(FEATURES)}, "plain.csv")
        with mock.patch.object(inference, "CHUNK_ROWS", 5):      # without an id column the row number names the row
            self.assertEqual([r["id"] for r in self.infer(plain)["rows"]], [str(i) for i in range(23)])
        for one, two in zip(*files, strict=True):
            self.assertEqual({**one, "score": ""}, {**two, "score": ""})
            self.assertEqual(one["score"] == "", two["score"] == "")
            self.assertAlmostEqual(float(one["score"] or 0), float(two["score"] or 0), delta=1e-6)

    def test_refused_requests_write_nothing(self):
        self.dense_model()
        x, _ = self.events(3)
        table = self.table(x, weight=[1, 1, 1], score_old=[0, 0, 0], fold=[1, 2, 3])
        sample = ("--scored-sample", self.dir / "s.csv")
        for name in ("fold", "score_old", "id"):
            self.rejected(table, *sample, "--keep-columns", name, says="scored sample itself")
        self.rejected(table, *sample, "--keep-columns", "weight,weight", says="repeated")
        self.rejected(table, *sample, "--keep-columns", "weight,absent", says="absent")
        self.rejected(table, "--keep-columns", "weight", says="--scored-sample")
        self.rejected(table, *sample, "--id-col", "event", says="id column")
        self.rejected(table, *sample, "--id-col", "weight", says="unique")
        text = table.read_text()
        self.rejected(table, "--scored-sample", table, says="must not replace")
        self.rejected(table, "--output", self.dir / "model.pt", says="must not replace")
        self.rejected(table, *sample, "--output", self.dir / "s.csv", says="must not replace")
        self.assertEqual(table.read_text(), text)
        x[1, 0] = 1e4
        report = self.infer(self.table(x), *sample, "--on-out-of-domain", "reject", code=1)
        self.assertEqual((report["status"], report["out_of_domain_ids"]), ("refused", ["e1"]))
        self.assertFalse((self.dir / "s.csv").exists())

    def test_unusable_checkpoints_and_formats(self):
        meta = self.dense_model()
        x, _ = self.events(2)
        table = self.table(x)
        (self.dir / "cut.pt").write_bytes((self.dir / "model.pt").read_bytes()[:900])
        self.rejected(table, checkpoint="cut.pt", says="cut.pt")
        import torch
        checkpoint = torch.load(self.dir / "model.pt", weights_only=True)
        for says, change in (("Unheard", {"model": {"type": "Unheard"}}), ("weights do not fit", {"model": {**meta["model"], "hidden_dim": 6}}),
                             ("training domain", {"domain_features": ["pt"]}), ("domain_features", {"domain_features": ["pt", "eta", "x"]})):
            torch.save({**checkpoint, "metadata": {**meta, **change}}, self.dir / "changed.pt")
            self.rejected(table, checkpoint="changed.pt", says=says)
        self.rejected(self.csv({"id": [], **{f: [] for f in FEATURES}}, "empty.csv"), says="no rows")
        self.rejected(self.csv({"id": ["a"], "pt": ["low"], "eta": [0], "mass": [1]}, "text.csv"), says="'low'")
        import inference
        import table_reader
        with mock.patch.dict(table_reader.INSTALL, {"pyarrow": "pip install pyarrow"}), \
                mock.patch.object(inference, "table_columns", side_effect=lambda *a, **k: self.missing_package(table_reader)):
            report = self.infer(table, code=3)
        self.assertEqual((report["status"], report["package"]), ("missing-dependency", "pyarrow"))

    # ---- review round 1

    def test_sentinel_in_single_precision(self):
        """-999.9 stored as float32 is not the float64 number; it is filled, and it counts in the missing rate."""
        step = {"step": "missing-values", "features": {"eta": [-999.9]}, "fill": {"eta": 0.4}, "indicators": ["eta_missing"],
                "training_missing_rate": {"eta": 0.05}}
        standardize = {"step": "standardize", "features": FEATURES, "mean": [50.0, 0.1, 90.0], "std": [20.0, 1.2, 9.0]}
        self.dense_model(inputs=4, preprocessing=[step, standardize])
        x, _ = self.events(8)
        x[[1, 6], 1] = -999.9
        for kind in (np.float32, np.float64):
            report = self.infer(self.arrays(id=np.arange(8), **{f: x[:, j].astype(kind) for j, f in enumerate(FEATURES)}))
            self.assertEqual(report["missing_values"], {"eta": {"rate": 0.25, "training_rate": 0.05}})
            self.assertEqual(report["n_out_of_domain"], 0)

    def test_sentinel_beyond_single_precision(self):
        """1e39 is infinite as float32; an infinite value is no declared sentinel and gets no score."""
        step = {"step": "missing-values", "features": {"eta": [1e39]}, "fill": {"eta": 0.4}, "indicators": ["eta_missing"],
                "training_missing_rate": {"eta": 0.05}}
        self.dense_model(inputs=4, preprocessing=[step, {"step": "standardize", "features": FEATURES, "mean": [50.0, 0.1, 90.0],
                                                         "std": [20.0, 1.2, 9.0]}])
        x, _ = self.events(4)
        x[1, 1], x[2, 1] = 1e39, np.inf
        report = self.infer(self.table(x))
        self.assertEqual([r["score"] is None for r in report["rows"]], [False, False, True, False])
        self.assertEqual(report["missing_values"]["eta"]["rate"], 0.25)

    def test_parameter_outside_its_training_range(self):
        """Scored, flagged with its own reason; in single precision, so that the end points of the range are inside."""
        import training_data
        columns = {"columns": ["mass"], "seed": 1, "range": {"mass": [70.1, 110.1]}}
        self.dense_model(parameterization=columns)
        x, z = self.events(5)
        x[:, 2] = [70.1, 110.1, 69.0, 111.0, 90.0]
        z[:, 2] = (x[:, 2] - 90) / 9
        table = self.arrays(id=np.arange(5), **{f: x[:, j].astype(np.float32) for j, f in enumerate(FEATURES)})
        report = self.infer(table, "--scored-sample", self.dir / "s.csv")
        rows = self.read(self.dir / "s.csv")
        np.testing.assert_allclose([float(r["score"]) for r in rows], sigmoid(self.forward(z)[:, 0]), atol=1e-5)
        self.assertEqual([r["ood_reasons"] for r in rows], ["", "", "outside:parameter:mass", "outside:parameter:mass", ""])
        self.assertEqual((report["n_out_of_domain"], report["n_outside"]), (2, 2))
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])       # no domain model: no second kind of check
        # with a domain model, the sidecar counts the two kinds of check apart
        sample = np.column_stack([self.rng.uniform(5, 95, 600), self.rng.uniform(-2, 2, 600), self.rng.uniform(70.1, 110.1, 600)])
        self.dense_model(parameterization=columns, training_domain=training_data.domain_record(sample, None, 0.99, 3))
        x[:, :2], x[:, 2] = [50.0, 0.0], [90.0, 90.0, 111.0, 90.0, 90.0]              # 111 is near the training rows
        x[3, 0], x[4, 1] = 5000.0, np.nan
        self.infer(self.table(x), "--scored-sample", self.dir / "s.csv")
        rows = self.read(self.dir / "s.csv")
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
        self.assertEqual([r["out_of_domain"] for r in rows], ["0", "0", "1", "1", "1"])
        self.assertEqual(rows[2]["ood_reasons"], "outside:parameter:mass")
        self.assertEqual(checks.strict_json(self.dir / "s.csv.json")["domain"], {
            "checked": 5, "out_of_domain": 3, "not_checked": 0, "full_model": {"checked": 4, "flagged": 1}, "range_failures": 1})

    def test_hostile_checkpoints(self):
        """Exit 2 with a reason and no traceback for metadata and weights that are not what the trainer writes."""
        import torch
        meta = self.dense_model()
        x, _ = self.events(3)
        table = self.table(x)
        good = torch.load(self.dir / "model.pt", weights_only=True)
        domain, step, missing = meta["training_domain"], meta["preprocessing"][0], {
            "step": "missing-values", "features": {"eta": [-9.0]}, "fill": {"eta": 0.0}, "indicators": ["eta_missing"]}
        whole = [{**good, key: value} for key, value in (
            ("metadata", [1]), ("metadata", None), ("model_state_dict", None), ("model_state_dict", {}),
            ("model_state_dict", {"a": "text"}), ("model_state_dict", [1]))]
        changed = [{**good, "metadata": {**meta, key: value}} for key, value in (
            ("training_domain", None), ("training_domain", {**domain, "model": "text"}), ("training_domain", {**domain, "model": {"d": 3}}),
            ("training_domain", {**domain, "min": None}), ("training_domain", {**domain, "max": [1.0, 2.0]}),
            ("training_domain", {"min": [0.0] * 3, "max": [1.0] * 3}), ("training_domain", {
                "min": [0.0] * 3, "max": [1.0] * 3, "mean": [0.0] * 3, "cov": "text", "mahalanobis_threshold": 3.0}),
            ("model", None), ("model", ["a"]), ("model", {**meta["model"], "hidden_dim": 10 ** 15}), ("model", {**meta["model"], "hidden_dim": "5"}),
            ("model", {**meta["model"], "layers": 3}), ("preprocessing", None), ("preprocessing", [None]), ("preprocessing", [{"mean": 1}]),
            ("preprocessing", [{**step, "mean": [0.0]}]), ("preprocessing", [{**step, "std": [0.0] * 3}]),
            ("preprocessing", [{**step, "std": [1.0, 1.0, "1"]}]), ("preprocessing", [{**missing, "features": ["eta"]}, step]),
            ("preprocessing", [{**missing, "features": {"other": [-9.0]}}, step]), ("preprocessing", [{**missing, "fill": {}}, step]),
            ("features", None), ("features", [1, 2, 3]), ("labels", None), ("labels", ["a", "b", "c"]), ("task", "ranking"), ("task", ["x"]),
            ("inputs", ["sets"]), ("inputs", {"kind": "graph"}), ("inputs", {"kind": "sets"}), ("domain_features", 3),
            ("parameterization", ["mass"]), ("parameterization", {"range": {"other": [0, 1]}}), ("parameterization", {"range": {"mass": [1]}}))]
        for case in (*whole, *changed):
            torch.save(case, self.dir / "changed.pt")
            with self.subTest(case={k: v for k, v in (case["metadata"] or {}).items() if v is not meta.get(k)} if isinstance(
                    case["metadata"], dict) else case["metadata"]):
                self.rejected(table, checkpoint="changed.pt", says="Error: ")
        torch.save({**good, "metadata": {**meta, "features": ["pt", "eta"], "preprocessing": [], "domain_features": ["pt", "eta"],
                                         "training_domain": self.box([0.0, 0.0], [1.0, 1.0])}}, self.dir / "changed.pt")
        self.rejected(table, checkpoint="changed.pt", says="does not take these inputs")
        self.rejected(table, "--device", "abacus", says="abacus")

    def test_hostile_calibrations(self):
        self.dense_model()
        x, _ = self.events(3)
        table, path = self.table(x), self.dir / "cal.json"
        platt = {"method": "platt", "params": {"a": 1.0, "b": 0.0}}
        for document, says in (
                ({"calibration": platt, "prior_shift": {"prior_ratio_change": [2]}}, "prior_ratio_change"),
                *(({"calibration": platt, "prior_shift": {"prior_ratio_change": v}}, "prior_ratio_change")
                  for v in (float("nan"), float("inf"), -2, 0, "2", True, 10 ** 400)),
                ({"calibration": platt, "prior_shift": [2]}, "prior_shift"),
                ({"calibration": {"method": "temperature", "params": {"temperature": 10 ** 400}}}, "temperature"),
                ({"calibration": {"method": ["platt"], "params": {}}}, "method"), ([platt], "calibration")):
            with self.subTest(document=str(document)[:90]):
                path.write_text(json.dumps(document))
                self.rejected(table, "--calibration", path, "--scored-sample", self.dir / "s.csv", says=says)
        path.write_text(json.dumps({"calibration": platt, "prior_shift": {"prior_ratio_change": 3.0}}))      # odds times 3
        raw, shifted = self.scores(self.infer(table)), self.scores(self.infer(table, "--calibration", path))
        np.testing.assert_allclose(shifted / (1 - shifted), 3 * raw / (1 - raw), rtol=1e-6)

    def test_legacy_domain_record_keeps_its_reasons(self):
        """Range [0, 100], [-2.5, 2.5], [60, 120], unit covariance, threshold 1000: reasons by hand."""
        self.dense_model(training_domain={"min": [0.0, -2.5, 60.0], "max": [100.0, 2.5, 120.0], "mean": [50.0, 0.0, 90.0],
                                          "cov": np.eye(3).tolist(), "mahalanobis_threshold": 1000.0})
        x = np.array([[50.0, 0.0, 90.0], [np.nan, 0.0, 90.0], [np.inf, 0.0, 10.0], [50.0, 3.0, 90.0], [np.nan, 3.0, 90.0],
                      [5000.0, 0.0, 90.0]])
        report = self.infer(self.table(x))
        self.assertEqual([r["ood_reasons"] for r in report["rows"]], [
            "", "non-finite", "non-finite;range:pt;range:mass", "range:eta", "non-finite;range:eta", "range:pt;mahalanobis:4.95e+03>1e+03"])
        self.assertEqual((report["n_out_of_domain"], report["n_outside"], report["n_non_finite"]), (5, 4, 3))

    def test_region_of_data(self):
        """Data need a declared region for the scored sample; a label that does not say simulation means data."""
        self.dense_model()
        x, _ = self.events(3)
        table, sample = self.table(x), ("--scored-sample", self.dir / "s.csv")
        for options in (("--status", "observed"), ("--status", "unvalidated"), ("--status", "preliminary"), ("--sample-kind", "data")):
            with self.subTest(options=options):
                report = self.infer(table, *sample, *options, code=2)
                self.assertIn("--region", report["error"])
                self.assertFalse((self.dir / "s.csv").exists())
                report = self.infer(table, *options)                                  # the calls from before keep working
                self.assertEqual((len(report["rows"]), report["sample_kind"], report["region"]), (3, "data", None))
                self.assertIn("--region", report["warnings"][0])
                report = self.infer(table, *sample, *options, "--region", "sideband")
                side = checks.strict_json(self.dir / "s.csv.json")
                self.assertEqual((side["sample_kind"], side["region"], report["warnings"]), ("data", "sideband", []))
                self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
                for name in ("s.csv", "s.csv.json"):
                    (self.dir / name).unlink()
        for label in ("synthetic", "asimov"):
            report = self.infer(table, "--status", label)
            self.assertEqual((report["sample_kind"], report["warnings"]), ("simulation", []))
        self.assertIn("contradicts", self.infer(table, "--status", "observed", "--sample-kind", "simulation", code=2)["error"])
        self.assertIn("data only", self.infer(table, "--status", "synthetic", "--region", "control", code=2)["error"])
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as stop:
            self.infer(table, *sample, "--region", "signal")                          # a blinded region is no choice
        self.assertEqual(stop.exception.code, 2)

    def test_outputs_that_cannot_be_written_leave_nothing(self):
        self.dense_model()
        x, _ = self.events(3)
        table = self.table(x)
        for wrong in (self.dir / "absent" / "s.csv", self.dir, table / "s.csv"):
            self.rejected(table, "--output", self.dir / "o.csv", "--scored-sample", wrong, says="cannot write")
            self.rejected(table, "--scored-sample", self.dir / "s.csv", "--output", wrong, says="cannot write")

    def test_external_scores_do_not_replace_their_inputs(self):
        import inference
        x, _ = self.events(200)
        training, events = self.table(x, "train.csv"), self.table(x[:20], "events.csv")
        scores = self.csv({"id": [f"e{i}" for i in range(20)], "score": [0.5] * 20}, "scores.csv")
        model, plan, cal = self.dir / "weights.xml", self.dir / "plan.json", self.dir / "cal.json"
        model.write_text("<weights/>")
        plan.write_text(json.dumps({"train": [], "test": [f"e{i}" for i in range(20)]}))
        cal.write_text(json.dumps({"calibration": {"method": "platt", "params": {"a": 1.0, "b": 0.0}}}))

        def external(*options, code):
            argv, out = ["inference.py", "--external-scores", scores, "--external-tool", "tmva", "--model-file", model, "--input", events,
                         "--training-features", training, "--split-manifest", plan, "--calibration", cal, *options], io.StringIO()
            with mock.patch.object(sys, "argv", list(map(str, argv))), contextlib.redirect_stdout(out):
                self.assertEqual(inference.main(), code, out.getvalue())
            return json.loads(out.getvalue())
        before = {p: p.read_bytes() for p in self.dir.iterdir()}
        summary = ("--labels", "b,s", "--grouping-key", "run")
        for given in before:
            self.assertIn("must not replace", external("--output", given, code=2)["error"])
            self.assertIn("must not replace", external(*summary, "--run-summary-out", given, code=2)["error"])
        one = self.dir / "one.csv"
        self.assertIn("must not replace", external(*summary, "--output", one, "--run-summary-out", one, code=2)["error"])
        self.assertIn("cannot write", external(*summary, "--output", one, "--run-summary-out", self.dir / "absent" / "r.json", code=2)["error"])
        self.assertIn("--labels", external("--output", one, "--run-summary-out", self.dir / "r.json", code=2)["error"])
        plan.write_text("[1]")
        self.assertIn("split manifest", external("--output", one, code=2)["error"])
        plan.write_bytes(before[plan])
        self.assertEqual({p: p.read_bytes() for p in self.dir.iterdir()}, before)
        report = external("--output", one, "--status", "observed", "--region", "control", code=0)
        self.assertEqual((report["region"], report["warnings"][-1][:len(str(cal))]), ("control", str(cal)))
        cal.write_text(json.dumps({"calibration": {"method": "platt", "params": {"a": 1.0, "b": 0.0}, "outcome": "biased", "warnings": ["keep them"]}}))
        report = external("--output", one, "--status", "observed", "--region", "control", code=0)
        self.assertEqual(sum("biased" in w for w in report["warnings"]), 1)
        self.assertEqual(sum(w.endswith("keep them") for w in report["warnings"]), 1)
        self.assertIn("--region", external(code=0)["warnings"][0])

    def test_text_tables_that_were_read_before(self):
        """An unnamed column nobody asks for, and CSV under another name, give the scores of the plain table."""
        self.dense_model()
        x, _ = self.events(4)
        plain = self.table(x)
        rows, lines = self.infer(plain)["rows"], plain.read_text().splitlines()
        cases = {"index.csv": [f"{'' if i == 0 else i - 1},{line}" for i, line in enumerate(lines)], "comma.csv": [f"{line}," for line in lines],
                 "plain.txt": lines, "plain.dat": lines, "plain.tsv": lines, "plain": lines}
        for name, text in cases.items():
            with self.subTest(name=name):
                (self.dir / name).write_text("\n".join(text) + "\n")
                self.assertEqual(self.infer(self.dir / name)["rows"], rows)
                self.infer(self.dir / name, "--scored-sample", self.dir / "s.csv", "--keep-columns", "pt")
                self.assertEqual([r["pt"] for r in self.read(self.dir / "s.csv")], [r["pt"] for r in self.read(plain)])
        self.rejected(plain, "--id-col", "", says="--id-col")

    # ---- events that the model was trained on

    def split_plan(self, name="plan.json", **parts):
        """A manifest in another spelling of the ids, and the metadata entries that name it."""
        path = self.dir / name
        path.write_text(json.dumps({**{p: [i.upper() for i in ids] for p, ids in parts.items()}, "groups": {}}))
        return {"split_manifest": str(path), "split_manifest_sha256": checks.sha256_of(path)}

    def counted(self, table, *options):
        """(status, rows in training, validation, test, in no part; is there a warning) of the summary; the sidecar says the same."""
        report = self.infer(table, *options, "--status", "synthetic", "--scored-sample", self.dir / "s.csv")
        self.assertIn("training_events", report)
        record = report["training_events"]
        self.assertEqual(checks.strict_json(self.dir / "s.csv.json")["training_events"], record)
        self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
        self.assertEqual(record["reason"] is None, record["status"] == "checked")
        warned = [w for w in report["warnings"] if "training part" in w]
        self.assertLessEqual(len(warned), 1)
        if warned:
            self.assertTrue(warned[0].startswith(f"{record['train']} of {report['n_rows']} rows"), warned)
        nameless = [w for w in report["warnings"] if "none of the" in w]
        self.assertEqual(len(nameless), int(record["status"] == "checked" and record.get("unlisted") == report["n_rows"]), report["warnings"])
        return record["status"], *(record.get(part, "absent") for part in ("train", "val", "test", "unlisted")), bool(warned)

    def test_training_events_are_counted(self):
        """e0 to e4 train, e5 and e6 validate, e7 to e9 test: exact counts; only training events give a warning."""
        names = [f"e{i}" for i in range(10)]
        parts = {"train": names[:5], "val": names[5:7], "test": names[7:]}
        self.dense_model(**self.split_plan(**parts))
        x, _ = self.events(13)
        whole = self.table(x)
        lines = whole.read_text().splitlines()
        some = {name: self.dir / f"{name}.csv" for name in ("test", "val")}
        some["test"].write_text("\n".join([lines[0], *lines[8:]]) + "\n")       # and e10 to e12, which the manifest does not list
        some["val"].write_text("\n".join([lines[0], *lines[6:8]]) + "\n")
        self.assertEqual(self.counted(whole), ("checked", 5, 2, 3, 3, True))
        self.assertEqual(self.counted(some["test"]), ("checked", 0, 0, 3, 3, False))
        self.assertEqual(self.counted(some["val"]), ("checked", 0, 2, 0, 0, False))
        self.assertEqual(self.infer(some["test"], "--status", "synthetic")["warnings"], [])
        plain = self.infer(whole, "--status", "synthetic", "--output", self.dir / "o.csv")      # also without a scored sample
        self.assertEqual((plain["training_events"]["train"], len(plain["warnings"])), (5, 1))
        # declared data often have the numbers of simulated events: only the count. Rows of an undeclared kind give the warning
        for options, warned in ((("--sample-kind", "data", "--region", "control"), 0), (("--status", "observed", "--region", "control"), 0),
                                (("--region", "control"), 1), (("--sample-kind", "simulation"), 1)):
            report = self.infer(whole, *options)
            self.assertEqual((report["training_events"]["train"], len(report["warnings"])), (5, warned), options)
        # another manifest is given: the recorded one still tells what trained
        other = self.dir / "other.json"
        other.write_text(json.dumps({"train": names[9:], "val": [], "test": names[:9]}))
        self.assertEqual(self.counted(whole, "--split-manifest", other), ("checked", 5, 2, 3, 3, True))
        # the recorded file has moved: a copy that is given has its hash; without one nothing was checked
        moved = self.dir / "moved.json"
        (self.dir / "plan.json").rename(moved)
        self.assertEqual(self.counted(whole, "--split-manifest", moved), ("checked", 5, 2, 3, 3, True))
        self.assertEqual(self.counted(whole), ("not-checked", None, None, None, None, False))
        self.assertEqual(self.counted(whole, "--split-manifest", other), ("not-checked", None, None, None, None, False))
        (self.dir / "plan.json").write_text(other.read_text())                 # another file under the recorded name
        self.assertEqual(self.counted(whole), ("not-checked", None, None, None, None, False))

    def test_training_events_of_other_inputs(self):
        """Whole numbers in every spelling; no recorded hash; tables and manifests that cannot tell; none of them is refused."""
        import torch
        x, _ = self.events(6)
        plan = self.dir / "numbers.json"
        plan.write_text(json.dumps({"train": [9007199254740993, "1"], "val": [2.0], "test": [3]}))
        recorded = {"split_manifest": str(plan), "split_manifest_sha256": checks.sha256_of(plan)}
        self.dense_model(**recorded)
        columns = {f: x[:, j] for j, f in enumerate(FEATURES)}
        self.assertEqual(self.counted(self.arrays(id=9007199254740990 + np.arange(6), **columns)), ("checked", 1, 0, 0, 5, True))
        self.assertEqual(self.counted(self.arrays(id=np.arange(6.0), **columns)), ("checked", 1, 1, 1, 3, True))
        # a rounded number is no id: 2^24 + 1 in float32, 2^53 + 1 in float64 are the numbers below
        for first, kind, status in ((2 ** 24, np.float32, "not-checked"), (2 ** 24 - 16, np.float32, "checked"),
                                    (2.0 ** 53, np.float64, "not-checked"), (2.0 ** 53 - 16, np.float64, "checked")):
            self.assertEqual(self.counted(self.arrays(id=(first + 2 * np.arange(6)).astype(kind), **columns))[0], status, first)
        report = self.infer(self.csv({f: map(repr, v.tolist()) for f, v in columns.items()}, "nameless.csv"), "--status", "synthetic")
        self.assertEqual((report.get("training_events", {}).get("status"), report["warnings"]), ("not-checked", []))
        table = self.csv({"id": range(6), **{f: map(repr, v.tolist()) for f, v in columns.items()}})
        self.dense_model(split_manifest=str(plan))
        old = torch.load(self.dir / "model.pt", weights_only=True)
        del old["metadata"]["split_manifest_sha256"]                                       # trained before the hash was kept
        torch.save(old, self.dir / "model.pt")
        self.assertEqual(self.counted(table), ("not-checked", None, None, None, None, False))
        self.assertEqual(self.counted(table, "--split-manifest", plan), ("checked", 1, 1, 1, 3, True))
        for text in ("[1]", "{", '{"train": 3, "val": [], "test": []}', '{"train": [[1]], "val": []}', '{"fold0": [1], "fold1": [2]}'):
            plan.write_text(text)
            with self.subTest(manifest=text):
                self.assertEqual(self.counted(table, "--split-manifest", plan), ("not-checked", None, None, None, None, False))

    def test_ids_that_the_split_does_not_list(self):
        """Training events under another spelling look like new ones: "checked" with no listed id says so, except for declared data."""
        self.dense_model(**self.split_plan(train=["e0", "e1"], val=["e2"], test=["e3"]))
        x, _ = self.events(4)
        table = self.table(x)
        renamed = self.dir / "renamed.csv"
        lines = table.read_text().splitlines()
        renamed.write_text("\n".join([lines[0], *(f"new-{line}" for line in lines[1:])]) + "\n")
        self.assertEqual(self.counted(renamed), ("checked", 0, 0, 0, 4, False))
        (text,) = self.infer(renamed, "--status", "synthetic")["warnings"]
        for part in ("none of the 4 ids", "new-e0", "independent sample"):
            self.assertIn(part, text)
        renamed.write_text("\n".join([*renamed.read_text().splitlines()[:4], lines[4]]) + "\n")          # one id of the test part is enough
        self.assertEqual(self.counted(renamed), ("checked", 0, 0, 1, 3, False))
        self.assertEqual(self.infer(renamed, "--status", "synthetic")["warnings"], [])
        renamed.write_text("\n".join([lines[0], *(f"new-{line}" for line in lines[1:])]) + "\n")
        for options in (("--sample-kind", "data"), ("--status", "observed")):
            report = self.infer(renamed, *options, "--region", "control")
            self.assertEqual((report["training_events"].get("unlisted"), report["warnings"]), (4, []))

    # ---- warnings of a calibration

    def test_warnings_of_a_calibration_are_passed_on(self):
        """Every text of the file once, with its name; outcome and verdict in the summary; two classes, more, external scores."""
        self.dense_model()
        x, _ = self.events(4)
        table, path = self.table(x), self.dir / "cal.json"
        block = {"method": "platt", "params": {"a": 1.0, "b": 0.0}}
        texts = ["the fit sample does not determine the map: 3 effective terms", "keep the scores with the known prior change applied"]

        def run(document, *options, **where):
            path.write_text(json.dumps(document))
            report = self.infer(table, "--calibration", path, "--status", "synthetic", *options, **where)
            named = [w for w in report["warnings"] if str(path) in w]
            return report["calibration"], [w for w in named if "no model_hash" not in w]
        model_hash = self.infer(table)["model_hash"]
        for outcome, verdict, said in (("biased", "biased", "biased"), ("worse", "worse", "worse"), ("inconclusive", "inconclusive", "does not decide"),
                                       ("improved", "inconclusive", "does not decide")):
            with self.subTest(outcome=outcome, verdict=verdict):
                record, named = run({"model_hash": model_hash, "verdict": verdict, "warnings": texts, "map_warnings": texts[1:],
                                     "calibration": {**block, "outcome": outcome, "warnings": texts[:1]}, "prior_shift": {"prior_ratio_change": 0.5}})
                self.assertEqual(len(named), 3)
                self.assertEqual((record["outcome"], record["verdict"], record["warnings"]), (outcome, verdict, texts))
                self.assertIn(said, named[0])
                for text in texts:
                    self.assertEqual(sum(text in w for w in named), 1)
        # texts that stand in one place only
        for place in ({"warnings": texts[:1]}, {"map_warnings": texts[:1]}, {"calibration": {**block, "outcome": "improved", "warnings": texts[:1]}}):
            self.assertEqual(len(run({"model_hash": model_hash, "calibration": {**block, "outcome": "improved"}, **place})[1]), 1)
        # judged on its own fit sample
        same = {**block, "outcome": "improved", "sample_check": {"disjoint": False, "same_sample_allowed": True}}
        self.assertIn("fit sample", run({"model_hash": model_hash, "calibration": same})[1][0])
        # nothing to say: a good map, and a file from before these keys
        good = {**block, "outcome": "improved", "warnings": [], "sample_check": {"disjoint": True}}
        for document in ({"calibration": good, "verdict": "improved", "warnings": [], "map_warnings": []}, {"calibration": block},
                         {"calibration": {**good, "outcome": "no-op-within-floor"}, "warnings": None}):
            record, named = run({"model_hash": model_hash, **document})
            self.assertEqual((named, record["warnings"]), ([], []))
            self.assertEqual(self.infer(table, "--calibration", path, "--status", "synthetic")["warnings"], [])
        for odd in ("one text", {"a": 1}, [3], 7):                              # read before, so not refused now
            _, named = run({"model_hash": model_hash, "calibration": {**block, "warnings": odd}, "warnings": odd})
            self.assertEqual(named, [f"{path}: one text"] * (odd == "one text"))
        self.dense_model(outputs=4, labels=CLASSES)
        self.model_hash = self.infer(table)["model_hash"]
        self.calibration(outcome="biased", warnings=texts)
        self.assertEqual(len(run(json.loads(path.read_text()))[1]), 3)

    def fitted_map(self, method, signal=1.0, classes=("background", "signal"), rows=20000, *options):
        """The file of calibration.py for scores that are overconfident by 1.5 in the logit: every map can correct them. signal: how many
        times more signal the evaluation sample has than the fit sample, which no map can know."""
        import calibration
        files, names = [], ["score"] if len(classes) == 2 else [f"score_{c}" for c in classes]
        for k, factor in enumerate((1.0, signal)):
            z = self.rng.normal(0, 1.2, (rows, len(classes)))
            truth = softmax(z / 1.5) * np.array([1.0] * (len(classes) - 1) + [factor])
            truth /= truth.sum(axis=1, keepdims=True)
            label = (self.rng.random((rows, 1)) > truth.cumsum(axis=1)[:, :-1]).sum(axis=1)
            scores = softmax(z)[:, 1:] if len(classes) == 2 else softmax(z)
            files.append(self.csv({"id": range(k * rows, (k + 1) * rows), "label": label.tolist(), **dict(zip(names, scores.T.tolist()))}, f"part{k}.csv"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            calibration.main(["--fit", str(files[0]), "--eval", str(files[1]), "--id-col", "id", "--method", method, "--model-hash", self.model_hash, *options])
        path = self.dir / "map.json"
        path.write_text(out.getvalue())
        return path, json.loads(out.getvalue())

    def test_bias_left_by_a_real_map(self):
        """Files of calibration.py whose outcome is not "biased" although the log-odds are: the text of the file is passed on once. For a file of
        an older version, without that text, the warning has class and size. None for good maps, except for one file: p = 0.0056, the error of its fit sample (isotonic, fixed seed)."""
        import inference
        x, _ = self.events(4)
        table = self.table(x)
        three = ("light", "charm", "tau")
        for classes, methods in ((("background", "signal"), ("platt", "temperature", "isotonic")), (three, ("temperature", "vector"))):
            self.dense_model(outputs=1 if len(classes) == 2 else 3, labels=list(classes))
            self.model_hash = self.infer(table)["model_hash"]
            for method in methods:
                with self.subTest(method=method, classes=len(classes)):
                    path, document = self.fitted_map(method, 3.0, classes)
                    self.assertNotEqual(document["calibration"]["outcome"], "biased")
                    texts = [t for t in document["warnings"] if "the calibrated log-odds are biased" in t]
                    self.assertTrue(texts)
                    named = self.infer(table, "--calibration", path, "--status", "synthetic")["warnings"]
                    self.assertEqual([w for w in named if "biased after" in w or "are biased" in w], [f"{path}: {t}" for t in texts])
                    for place in (document, document["calibration"]):
                        place["warnings"] = [t for t in place["warnings"] if t not in texts]
                    del document["bias_warnings"]
                    path.write_text(json.dumps(document))
                    report = self.infer(table, "--calibration", path, "--status", "synthetic")
                    texts = [w for w in report["warnings"] if "still biased after the map" in w]
                    self.assertEqual(len(texts), 1, report["warnings"])
                    self.assertTrue(texts[0].startswith(f"{path}: "))
                    tables = document["log_odds"]["after"]
                    last = tables if len(classes) == 2 else tables["tau"]
                    self.assertIn(f"offset {last['offset']:+.3g} +- {last['offset_uncertainty']:.2g}", texts[0])
                    self.assertIn(f"too low by a factor of {np.exp(-last['offset']):.3g}", texts[0])
                    self.assertEqual("class 'tau'" in texts[0], len(classes) > 2)
                    record = report["calibration"].get("bias_after")
                    self.assertEqual([(r["class"], r["verdict"], r["offset"]) for r in record or []], [
                        (None, "biased", last["offset"])] if len(classes) == 2 else [
                        (c, tables[c]["verdict"], tables[c]["offset"]) for c in classes])
                    path, document = self.fitted_map(method, 1.0, classes)
                    undecided = [f"{path}: {inference.JUDGED['inconclusive']}"] * bool(document["inconclusive_tests"])      # too few events
                    self.assertEqual(self.infer(table, "--calibration", path, "--status", "synthetic")["warnings"],
                                     [*undecided, *(f"{path}: {t}" for t in document["warnings"])])
                    fixed = [t for t in document["calibration"]["warnings"] if t.startswith("temperature scaling")]     # said for every such map
                    chance = document["bias_warnings"]
                    self.assertEqual(len(chance), int(method == "isotonic"), chance)
                    self.assertEqual((document["calibration"]["warnings"], len(fixed)), ([*fixed, *chance], int(method == "temperature")))
            path, document = self.fitted_map(methods[0], 3.0, classes, 20000, "--outcome-basis", "log-odds")    # the file has the sizes itself
            named = self.infer(table, "--calibration", path, "--status", "synthetic")["warnings"]
            self.assertEqual(sum("log-odds are biased" in w for w in named), sum("log-odds are biased" in w for w in document["warnings"]))
            self.assertFalse([w for w in named if "still biased" in w])

    def test_an_undecided_map_of_two_classes_is_named(self):
        """60 evaluation events with 3 times the signal: the ECE is within its floor, so outcome and verdict say nothing. Enough events: no text."""
        import inference
        table = self.table(self.events(4)[0])
        self.dense_model(outputs=1, labels=["background", "signal"])
        self.model_hash = self.infer(table)["model_hash"]
        for factor, rows, count in ((3.0, 60, 1), (1.0, 20000, 0)):
            path, document = self.fitted_map("platt", factor, ("background", "signal"), rows)
            self.assertEqual((document["verdict"], len(document["inconclusive_tests"])), ("no-op-within-floor" if count else document["verdict"], count))
            said = self.infer(table, "--calibration", path, "--status", "synthetic")["warnings"]
            self.assertEqual(sum(inference.JUDGED["inconclusive"] in w for w in said), count, said)

    def test_which_bias_matters(self):
        """Significant and large: a common factor above 1.25, a bin above 2, or an ECE above twice its floor. All else is only recorded."""
        import inference
        block = {"method": "platt", "params": {"a": 1.0, "b": 0.0}, "outcome": "improved"}

        def said(verdict="biased", offset=0.0, error=0.01, bins=(), ece=(0.01, 0.01)):
            after = {"verdict": verdict, "offset": offset, "offset_uncertainty": error, "p_value": 1e-3,
                     "bins": [{"lo": None, "hi": 0.5, "bias": b, "uncertainty": u} for b, u in bins]}
            two = {"calibration": block, "log_odds": {"after": after}, "metrics": {"ece_after": ece[0], "ece_floor_after": ece[1]}}
            more = {"calibration": {**block, "classes": ["a", "b", "c"]}, "log_odds": {"after": {"a": {"verdict": "compatible"}, "b": after}},
                    "metrics": {"ece_after": 0.0, "ece_floor_after": 1.0},
                    "per_class": [{"class": "a", "ece_after": 1.0, "ece_floor_after": 0.1}, {"class": "b", "ece_after": ece[0], "ece_floor_after": ece[1]}]}
            texts = [inference.calibration_warnings("f", d) for d in (two, more)]
            self.assertEqual(len(texts[0]), len(texts[1]))
            self.assertTrue(all("class 'b'" in t and "class 'a'" not in t for t in texts[1]), texts)
            return texts[0]
        for quiet in ({"verdict": "compatible", "offset": 1.0}, {"verdict": "inconclusive", "offset": 1.0}, {"offset": 0.2}, {"offset": -0.2},
                      {"offset": 0.5, "error": 0.3}, {"offset": None, "error": None}, {"bins": [(0.6, 0.01)]}, {"bins": [(0.9, 0.5), (None, None)]},
                      {"ece": (0.019, 0.01)}, {"ece": (None, 0.01)}, {"ece": ("x", 0.01)}, {"offset": True}, {"offset": "1"}):
            self.assertEqual(said(**quiet), [], quiet)
        for size, part in (({"offset": 0.25}, "too high by a factor of 1.28"), ({"offset": -0.25}, "too low by a factor of 1.28"),
                           ({"bins": [(0.1, 0.01), (0.7, 0.1), (-0.8, 0.1), (None, None)]}, "too low by a factor of 2.23 for log-odds up to 0.5"),
                           ({"offset": 0.1, "ece": (0.021, 0.01)}, "ECE 0.021"), ({"offset": None, "error": None, "ece": (0.021, 0.01)}, "ECE 0.021")):
            found = said(**size)
            self.assertEqual(len(found), 1, size)
            self.assertIn(part, found[0])
        for odd in (3, {}, {"after": 3}, {"after": {"a": 3}}, {"after": {"verdict": "biased"}}, {"after": {"verdict": "biased", "bins": 3}},
                    {"after": {"verdict": "biased", "bins": [3]}}):
            for classes in ({}, {"classes": ["a", "b", "c"]}):
                document = {"calibration": {**block, **classes}, "log_odds": odd, "metrics": 3, "per_class": [3]}
                self.assertEqual(inference.calibration_warnings("f", document), [], odd)

    @staticmethod
    def missing_package(table_reader):
        raise table_reader.MissingDependency("pyarrow")


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class SetModelTests(InferenceCase):
    MEAN, STD, CUT = np.array([12.0, 0.1]), np.array([9.0, 1.1]), 4

    def set_model(self, config, mask="real", event_features=(), **changes):
        import training_models
        self.network = training_models.build_model(config).eval()
        particle_step = {"step": "standardize-particles", "features": ["p_pt", "p_eta"], "mean": self.MEAN.tolist(),
                         "std": self.STD.tolist()}
        given = {"features": list(event_features), "preprocessing": [particle_step], "domain_features": ["multiplicity"],
                 "training_domain": self.box([0], [99]), "inputs": {
                     "kind": "sets", "particle_features": ["p_pt", "p_eta"], "mask": mask,
                     "event_features": list(event_features), "max_particles": self.CUT, "truncated_fraction": 0.25}, **changes}
        given["preprocessing"] = [*changes.get("event_steps", []), particle_step]
        given.pop("event_steps", None)
        return self.save(self.network, model=config, **given)

    PARTICLE_FLOW = {"type": "PFN", "n_feat": 2, "hidden": 8, "latent": 4, "pool": "sum", "n_out": 1}
    TRANSFORMER = {"type": "ParTLite", "n_feat": 2, "dim": 8, "heads": 2, "depth": 1, "ff": 8, "dropout": 0.0, "n_out": 1}

    def sets(self, lengths=(3, 0, 6, 1, 4, 5)):
        return [np.column_stack([self.rng.exponential(12, n), self.rng.normal(size=n)]) for n in lengths]

    def padded(self, sets, width=6, junk=0.0, shuffle=False, **more):
        """Arrays of the sets; with shuffle the real particles stand at random places, in their order."""
        particles, mask = np.full((len(sets), width, 2), junk), np.zeros((len(sets), width), bool)
        for i, one in enumerate(sets):
            places = np.sort(self.rng.permutation(width)[:len(one)]) if shuffle else np.arange(len(one))
            particles[i, places], mask[i, places] = one, True
        return {"id": np.array([f"e{i}" for i in range(len(sets))]), "p_pt": particles[:, :, 0], "p_eta": particles[:, :, 1],
                "real": mask, **more}

    def one_by_one(self, sets):
        """The network on the first particles of each event alone, without padding."""
        import torch
        out = []
        for one in sets:
            one = (one[:self.CUT] - self.MEAN) / self.STD
            one, real = (one, np.ones(len(one), bool)) if len(one) else (np.zeros((1, 2)), np.zeros(1, bool))
            with torch.no_grad():
                out.append(float(self.network(torch.tensor(one[None], dtype=torch.float32), torch.tensor(real[None]))[0, 0]))
        return sigmoid(np.array(out))

    def test_scores_padding_and_empty_sets(self):
        sets = self.sets()
        for config in (self.PARTICLE_FLOW, self.TRANSFORMER):
            with self.subTest(model=config["type"]):
                self.set_model(config)
                report = self.infer(self.arrays(**self.padded(sets)), "--scored-sample", self.dir / "s.csv")
                self.assertEqual(checks.scored_sample_problems(self.dir / "s.csv"), [])
                scores = np.array([float(r["score"]) for r in self.read(self.dir / "s.csv")])
                np.testing.assert_allclose(scores, self.one_by_one(sets), atol=1e-5)
                self.assertGreater(np.ptp(scores), 1e-3)
                self.assertEqual(report["truncation"], {"max_particles": 4, "rows": 2, "fraction": 2 / 6, "training_fraction": 0.25})
                self.assertIn("summary features", report["domain_note"])
                for change in ({"width": 9}, {"junk": 7.0}, {"junk": np.nan}, {"width": 11, "shuffle": True}):
                    again = self.infer(self.arrays(**self.padded(sets, **change)))
                    np.testing.assert_allclose(self.scores(again), scores, atol=1e-5, err_msg=str(change))
                    self.assertEqual(again["n_out_of_domain"], 0)
                turned = [one[::-1] if len(one) <= self.CUT else one for one in sets]
                np.testing.assert_allclose(self.scores(self.infer(self.arrays(**self.padded(turned)))), scores, atol=1e-5)

    def test_integer_mask_lists_and_no_mask(self):
        import inference
        sets = self.sets()
        self.set_model(self.PARTICLE_FLOW)
        table = self.padded(sets, shuffle=True)
        scores = self.scores(self.infer(self.arrays(**table)))
        whole = self.infer(self.arrays(**{**table, "real": table["real"].astype(np.int8)}))
        np.testing.assert_allclose(self.scores(whole), scores, atol=1e-6)
        for bad in (table["real"].astype(float), table["real"] * 2, table["real"][:, :3]):
            self.rejected(self.arrays(**{**table, "real": bad}), says="mask")
        self.rejected(self.arrays(**{**table, "p_eta": table["p_eta"][:, :3]}), says="shape")
        # list columns, as I1 describes them for Parquet and ROOT
        lists = {name: np.empty(len(sets), object) for name in ("p_pt", "p_eta")}
        for i, one in enumerate(sets):
            lists["p_pt"][i], lists["p_eta"][i] = one[:, 0], one[:, 1]
        self.set_model(self.PARTICLE_FLOW, mask=None)
        network = self.network
        ids = table["id"]

        def chunks(path, columns, as_stored=(), **_):
            return iter([{c: ids if c == "id" else lists[c] for c in columns}])
        with mock.patch.object(inference, "iter_table", chunks), \
                mock.patch.object(inference, "table_columns", lambda *a, **k: ["id", *lists]):
            np.testing.assert_allclose(self.scores(self.infer("t.parquet")), self.one_by_one(sets), atol=1e-5)
            lists["p_eta"][2] = lists["p_eta"][2][:-1]
            self.rejected("t.parquet", says="different length")
        # arrays without a mask: every entry is a real particle
        full = self.sets((3, 3))
        table = self.padded(full, width=3)
        del table["real"]
        self.assertIs(self.network, network)
        np.testing.assert_allclose(self.scores(self.infer(self.arrays(**table))), self.one_by_one(full), atol=1e-5)

    def test_a_mask_that_nobody_names(self):
        """Arrays with padding and no mask: refused after a training on lists; otherwise the unused mask column is named."""
        table, sets = self.padded(self.sets()), {"kind": "sets", "particle_features": ["p_pt", "p_eta"], "mask": None, "event_features": [],
                                                 "max_particles": self.CUT, "truncated_fraction": 0.25}
        full = {name: v for name, v in table.items() if name != "real"}
        self.set_model(self.PARTICLE_FLOW, inputs={**sets, "stored_as": "lists"})
        self.rejected(self.arrays(**full), says="trained on lists")
        self.set_model(self.PARTICLE_FLOW, inputs={**sets, "stored_as": "arrays"})

        def named(**more):
            return [w for w in self.infer(self.arrays(**full, **more))["warnings"] if "look like a particle mask" in w]
        self.assertEqual(named(), [])
        for mask in (table["real"], table["real"].astype(np.int8), table["real"].astype(float)):
            self.assertEqual(len(found := named(Mask=mask)), 1)
            self.assertIn("['Mask']", found[0])
        self.assertEqual(named(trigger_mask=np.arange(6), mask_word=np.arange(36).reshape(6, 6)), [])  # bits of a trigger, no particle mask
        self.set_model(self.PARTICLE_FLOW)
        self.rejected(self.arrays(**full), says="['real']")
        self.assertEqual([w for w in self.infer(self.arrays(**table, mask=table["real"]))["warnings"] if "mask" in w], [])

    def test_non_finite_particles(self):
        """A bad value takes only its own row out, also in a particle beyond the cut."""
        sets = self.sets()
        self.set_model(self.PARTICLE_FLOW, domain_features=["sum:p_pt", "multiplicity"], training_domain=self.box([0, 0], [1e4, 9]))
        good = self.scores(self.infer(self.arrays(**self.padded(sets))))
        sets[0][1, 1], sets[2][5, 0] = np.nan, -np.inf
        report = self.infer(self.arrays(**self.padded(sets)))
        found = self.scores(report)
        self.assertEqual(np.isnan(found).tolist(), [True, False, True, False, False, False])
        np.testing.assert_allclose(found[[1, 3, 4, 5]], good[[1, 3, 4, 5]], atol=1e-6)
        self.assertEqual([r["out_of_domain"] for r in report["rows"]], [1, 0, 1, 0, 0, 0])
        self.assertEqual(report["n_non_finite"], 2)

    def test_domain_of_summary_features(self):
        """Ranges by hand; the particles beyond the cut count, the values are the stored ones."""
        sets = [np.array([[10.0, -1.0], [20.0, -2.0]]), np.array([[10.0, 0.0]] * 6), np.zeros((0, 2)),
                np.array([[5.0, 3.0]]), np.array([[1.0, 0.0]] * 4 + [[70.0, 0.0]]), np.array([[30.0, 0.5]])]
        self.set_model(self.PARTICLE_FLOW, domain_features=["max:p_eta", "multiplicity", "sum:p_pt"],
                       training_domain=self.box([-0.5, 0.0, 0.0], [2.0, 5.0, 65.0]))
        report = self.infer(self.arrays(**self.padded(sets)))
        self.assertEqual([r["ood_reasons"] for r in report["rows"]], [
            "outside:range:max:p_eta", "outside:range:multiplicity", "", "outside:range:max:p_eta", "outside:range:sum:p_pt", ""])
        self.assertEqual(report["domain_features"], ["max:p_eta", "multiplicity", "sum:p_pt"])

    def test_event_features_are_the_third_input(self):
        """A small registered model: output = sum of the particles + 10 x first + 100 x second event feature."""
        import torch
        import training_models

        class WeightedSum(torch.nn.Module):
            def __init__(self):
                super().__init__()
                self.factors = torch.nn.Parameter(torch.tensor([10.0, 100.0]))

            def forward(self, particles, mask, event):
                return ((particles * mask.unsqueeze(-1)).sum((1, 2)) + event @ self.factors).unsqueeze(-1)
        with mock.patch.dict(training_models.MODEL_TYPES, {"WeightedSum": WeightedSum}):
            step = {"step": "standardize", "features": ["met", "angle"], "mean": [40.0, 0.5], "std": [10.0, 2.0]}
            self.set_model({"type": "WeightedSum"}, event_features=("met", "angle"), event_steps=[step], task="regression",
                           labels=["y"], domain_features=["angle", "multiplicity"], training_domain=self.box([-1, 0], [1, 6]))
            sets, met, angle = self.sets((2, 5, 0, 3)), np.array([41.0, 38.0, 45.0, np.nan]), np.array([0.4, 0.6, 1.5, 0.0])
            report = self.infer(self.arrays(**self.padded(sets, met=met, angle=angle)))
        expected = [((one[:self.CUT] - self.MEAN) / self.STD).sum() + 10 * (m - 40) / 10 + 100 * (a - 0.5) / 2
                    for one, m, a in zip(sets, met, angle)]
        np.testing.assert_allclose(self.scores(report)[:3], expected[:3], rtol=1e-6, atol=1e-5)
        self.assertIsNone(report["rows"][3]["score"])
        self.assertEqual([r["ood_reasons"] for r in report["rows"]], ["", "", "outside:range:angle", "outside:non-finite"])


if __name__ == "__main__":
    unittest.main()
