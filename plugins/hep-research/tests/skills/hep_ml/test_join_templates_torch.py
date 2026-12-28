"""Templates from real scores of a network: train_classifier.py, inference.py --scored-sample, score_systematics.py.

A network has one model, so its templates take the events of the test part only. Expected contents come from loops over the
scored files. All events are SYNTHETIC."""
import csv
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
from tests.skills.hep_ml import test_score_systematics as base  # noqa: E402
try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

ASSETS = checks.ML / "assets"
KEPT = "label,weight,weight_up,weight_down"
CLASSES = {"two": ["background", "signal"], "three": ["continuum", "top", "signal"]}


def toy(seed, classes, rows=6000):
    """Classes along a line in two features, signed weights, 60 runs. The first 40 runs train, 10 validate, 10 test."""
    rng = np.random.default_rng(seed)
    label, run = rng.integers(0, classes, rows), np.arange(rows) % 60
    weight = rng.uniform(0.5, 1.5, rows) * np.where(rng.random(rows) < 0.05, -1, 1)
    first = rng.normal(1.2 * label, 1.0)
    return {"id": np.array([f"{r}-{i}" for i, r in enumerate(run)]), "run": run, "label": label, "weight": weight,
            "weight_up": weight * (1 + 0.1 * np.abs(first)), "weight_down": weight * (1 - 0.1 * np.abs(first)),
            "pt": first, "eta": rng.normal(-0.7 * label, 1.0)}


def write_table(path, columns, chosen=slice(None)):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(zip(*(v[chosen].tolist() for v in columns.values())))
    return path


def read_columns(path, *names):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {name: np.array([float(r[name]) for r in rows]) for name in names}


def call(script, *arguments):
    res = subprocess.run([sys.executable, "-B", str(script), *map(str, arguments)], capture_output=True, text=True, timeout=900)
    if res.returncode:
        raise AssertionError(f"{script}: exit {res.returncode}\n{res.stdout[-3000:]}{res.stderr[-3000:]}")
    return json.loads(res.stdout) if Path(script).name != "train_classifier.py" else None


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class NetworkTemplates(base.Workdir):
    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("numpy not installed")
        holder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(holder.cleanup)
        cls.shared = Path(holder.name)
        cls.calibrations = {}
        for name, labels in CLASSES.items():
            table = toy(3, len(labels))
            part = np.select([table["run"] < 40, table["run"] < 50], ["train", "val"], "test")
            manifest = {p: table["id"][part == p].tolist() for p in ("train", "val", "test")}
            manifest["groups"] = dict(zip(table["id"].tolist(), map(str, table["run"].tolist())))
            splits = cls.shared / f"{name}_splits.json"
            splits.write_text(json.dumps(manifest))
            events = write_table(cls.shared / f"{name}_all.csv", table)
            call(ASSETS / "train_classifier.py", "--data", events, "--split-manifest", splits, "--weight-col", "weight",
                 "--features", "pt,eta", "--label-names", ",".join(labels), "--epochs", 3, "--hidden-dim", 16,
                 "--grouping-key", "run", "--device", "cpu", "--status", "synthetic", "--output-dir", cls.shared / name)
            model_hash = json.loads((cls.shared / name / "run_summary.json").read_text())["model_hash"]
            block = {"method": "temperature", "params": {"temperature": 1.4}}
            if len(labels) > 2:
                block = {"method": "temperature", "classes": labels, "params": {"temperature": 1.4, "input": "log-probability"}}
            cls.calibrations[name] = cls.shared / f"{name}_calibration.json"
            cls.calibrations[name].write_text(json.dumps({"model_hash": model_hash, "calibration": block}))
            for shift, sample in ((0.0, "nominal"), (0.25, "scale_up"), (-0.25, "scale_down")):
                write_table(cls.shared / f"{name}_{sample}_events.csv", {**table, "pt": table["pt"] + shift}, part == "test")
                cls.score(name, f"{name}_{sample}", "--calibration", cls.calibrations[name])

    @classmethod
    def score(cls, model, name, *more, events=None, kind="simulation"):
        out = cls.shared / f"{name}.csv"
        table = cls.shared / f"{events or name}_events.csv"
        call(ASSETS / "inference.py", cls.shared / model / "best.pt", "--input", table, "--device", "cpu", "--scored-sample", out,
             "--keep-columns", KEPT, "--sample-kind", kind, "--status", "synthetic", *more)
        if checks.scored_sample_problems(out):
            raise AssertionError(checks.scored_sample_problems(out))
        return out

    def config(self, classes, up, down=None, **changed):
        samples = [{"name": name, "kind": "signal" if name == "signal" else "background", "labels": [str(i)]}
                   for i, name in enumerate(classes)]
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up", "down": "weight_down"}
        return base.configuration([base.rescored("scale", up, down), pileup], samples=samples, **changed)

    def test_contents(self):
        """W8: two and three classes, raw and calibrated scores."""
        for name, column in (("two", "score"), ("two", "calibrated_score"), ("three", "score_signal"),
                             ("three", "calibrated_score_signal")):
            with self.subTest(name=name, column=column):
                files = {s: self.shared / f"{name}_{s}.csv" for s in ("nominal", "scale_up", "scale_down")}
                self.assertEqual(checks.template_set_problems(list(files.values())), [])
                values = read_columns(files["nominal"], column)[column]
                edges = [0.0, *np.quantile(values, [0.6, 0.8, 0.92]).tolist(), 1.0]
                report, out = self.run_tool(files["nominal"], self.config(CLASSES[name], files["scale_up"], files["scale_down"],
                                                                          score_column=column, score_edges=edges, working_point=edges[2]))
                samples = {s["name"]: s for s in checks.strict_json(out / "workspace.json")["channels"][0]["samples"]}
                self.assertEqual(list(samples), CLASSES[name])
                moved = 0
                for label, sample in enumerate(CLASSES[name]):
                    def total(which, weight="weight"):
                        table = read_columns(files[which], column, "label", weight)
                        return base.loop_sums({**table, "score": table[column]}, edges, label, weight)[0]
                    np.testing.assert_allclose(samples[sample]["data"], total("nominal"), rtol=1e-9)
                    shapes = {m["name"]: m["data"] for m in samples[sample]["modifiers"] if m["type"] == "histosys"}
                    for key, scale, weight in (("hi_data", "scale_up", "weight_up"), ("lo_data", "scale_down", "weight_down")):
                        np.testing.assert_allclose(shapes["scale"][key], total(scale), rtol=1e-9)
                        np.testing.assert_allclose(shapes["pileup"][key], total("nominal", weight), rtol=1e-9)
                    moved += report["diagnostics"]["scale"][sample]["up"]["events"]["changed_bin"]
                self.assertGreater(moved, 50)

    def test_calibrated_scores(self):
        """The calibrated columns of the scored sample are the declared map of the raw ones."""
        raw, found = read_columns(self.shared / "two_nominal.csv", "score", "calibrated_score").values()
        np.testing.assert_allclose(found, 1 / (1 + ((1 - raw) / raw) ** (1 / 1.4)), atol=1e-9)
        names = [f"score_{c}" for c in CLASSES["three"]]
        table = read_columns(self.shared / "three_nominal.csv", *names, *(f"calibrated_{n}" for n in names))
        power = np.column_stack([table[n] for n in names]) ** (1 / 1.4)
        np.testing.assert_allclose(np.column_stack([table[f"calibrated_{n}"] for n in names]),
                                   power / power.sum(axis=1, keepdims=True), atol=1e-9)

    def test_refusals(self):
        """F2: another network, another calibration, data, and the scores of another tool."""
        nominal = self.shared / "two_nominal.csv"

        def refused(varied, reason):
            report, _ = self.run_tool(nominal, self.config(CLASSES["two"], varied), code=2)
            self.assertIn(reason, report["error"])
        refused(self.score("two", "two_plain", events="two_scale_up"), "differ in calibration")
        refused(self.score("two", "two_data", "--region", "control", "--calibration", self.calibrations["two"], events="two_scale_up",
                           kind="data"), "taken as data")
        refused(self.score("three", "three_plain", events="two_scale_up"), "differ in model_hash")
        # the scores of a cross-trained BDT: every field that must be equal differs
        table = read_columns(self.shared / "two_scale_up.csv", "score", "label", "weight")
        with open(self.shared / "two_scale_up.csv", newline="", encoding="utf-8") as handle:
            table["id"] = [r["id"] for r in csv.DictReader(handle)]
        refused(base.write_sample(self.shared / "trees.csv", table), "differ in model_hash, calibration, fold_rule")


if __name__ == "__main__":
    unittest.main()
