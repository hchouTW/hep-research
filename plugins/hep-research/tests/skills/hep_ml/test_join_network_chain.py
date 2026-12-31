"""The network chain on real files: check_training_inputs.py, train_classifier.py, calibration.py, inference.py, score_systematics.py.

One toy is stored as CSV (without particles), .npz, Parquet and ROOT. Expected values are computed here from the raw events: the
preprocessing, the forward passes in NumPy from the stored weights, event by event and without padding, the calibration maps and
the template contents. The fields that the tools report about themselves are not used for that. All events are SYNTHETIC."""
import csv
import importlib.util
import json
import math
import os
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

ASSETS, SCRIPTS = checks.ML / "assets", checks.ML / "scripts"
ONE_THREAD = dict.fromkeys(("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"), "1")
FIRST_ID = 2 ** 53 + 1            # as float64 it would be the number below
DEFAULT = -999.9                  # not a single-precision number
CUT = 5                           # --max-particles
KEPT = "label,weight,weight_up,weight_down"
CLASSES = {2: ["background", "signal"], 3: ["continuum", "top", "signal"]}
EVENT, PARTICLES = ("met", "angle"), ("p_pt", "p_eta")
SETS = ["--features", ",".join(EVENT), "--particle-columns", ",".join(PARTICLES), "--max-particles", CUT]
COLUMNAR = {".parquet": ("pyarrow",), ".root": ("uproot", "awkward")}


def installed(suffix):
    return all(importlib.util.find_spec(name) for name in COLUMNAR.get(suffix, ()))


def call(script, *arguments, code=(0,)):
    """The JSON object that a tool prints; for the trainer it is the last line. One thread: the networks are small."""
    res = subprocess.run([sys.executable, "-B", str(script), *map(str, arguments)], capture_output=True, text=True, timeout=900,
                         env={**os.environ, **ONE_THREAD})
    if res.returncode not in code:
        raise AssertionError(f"{script}: exit {res.returncode}\n{res.stdout[-3000:]}{res.stderr[-3000:]}")
    return json.loads(res.stdout.splitlines()[-1] if Path(script).name == "train_classifier.py" else res.stdout)


def toy(seed, classes, rows=6000):
    """60 runs, signed weights, one event feature with 5% of a default value, 0 to 9 particles per event."""
    rng = np.random.default_rng(seed)
    label, run = rng.integers(0, classes, rows), np.arange(rows) % 60
    weight = rng.uniform(0.5, 1.5, rows) * np.where(rng.random(rows) < 0.05, -1, 1)
    met = rng.normal(50.0 + 12 * label, 15.0).astype(np.float32)
    met[rng.random(rows) < 0.05] = DEFAULT
    counts = np.minimum(rng.poisson(1.5 + 1.5 * label), 9)
    counts[:3] = (0, 9, 1)
    lists = {"p_pt": [rng.exponential(15.0 + 5 * y, n) for y, n in zip(label, counts)],
             "p_eta": [rng.normal(0.2 * y, 1.0, n) for y, n in zip(label, counts)]}
    return {"id": FIRST_ID + np.arange(rows), "run": run, "label": label, "weight": weight, "weight_up": weight * 1.2,
            "weight_down": weight * (1 - 0.1 * label), "met": met, "angle": rng.normal(0.4 * label, 1.0), **lists}


def chosen_rows(table, rows):
    return {name: [v[i] for i in np.flatnonzero(rows)] if isinstance(v, list) else v[rows] for name, v in table.items()}


def moved(table, factor):
    """Another energy scale: particles and the event feature; a default value stays one."""
    known = table["met"] != np.float32(DEFAULT)
    return {**table, "met": np.where(known, table["met"] * np.float32(factor), table["met"]), "p_pt": [v * factor for v in table["p_pt"]]}


def write(path, table):
    """The table in the format of the suffix. .npz: padded arrays with a mask, the particles at random places and numbers in the
    padding. Parquet and ROOT: lists. CSV: the event columns only."""
    flat = {name: v for name, v in table.items() if name not in PARTICLES}
    if path.suffix == ".csv":
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(flat)
            flat["met"] = [DEFAULT if v == np.float32(DEFAULT) else float(v) for v in flat["met"]]
            writer.writerows(zip(*(v if isinstance(v, list) else v.tolist() for v in flat.values())))
    elif path.suffix == ".npz":
        rng, width = np.random.default_rng(8), 11
        real, arrays = np.zeros((len(flat["id"]), width), dtype=np.int8), {f: np.full((len(flat["id"]), width), 777.0) for f in PARTICLES}
        for i, one in enumerate(table["p_pt"]):
            places = np.sort(rng.permutation(width)[:len(one)])
            real[i, places] = 1
            for f in PARTICLES:
                arrays[f][i, places] = table[f][i]
        np.savez(path, real=real, **flat, **arrays)
    elif path.suffix == ".parquet":
        import pyarrow
        import pyarrow.parquet
        pyarrow.parquet.write_table(pyarrow.table({n: [r.tolist() for r in v] if n in PARTICLES else v for n, v in table.items()}), path)
    else:
        import awkward
        import uproot
        with uproot.recreate(path) as folder:
            folder["events"] = {n: awkward.values_astype(awkward.Array([r.tolist() for r in v]), "float64") if n in PARTICLES else v
                                for n, v in table.items()}
    return path


def manifest_of(table):
    part = np.select([table["run"] < 40, table["run"] < 50], ["train", "val"], "test")
    return part, {**{p: table["id"][part == p].tolist() for p in ("train", "val", "test")},
                  "groups": dict(zip(map(str, table["id"].tolist()), map(str, table["run"].tolist())))}


# ---- the networks, from their weights

def softmax(z):
    z = np.exp(z - z.max(axis=-1, keepdims=True))
    return z / z.sum(axis=-1, keepdims=True)


class Network:
    """Scores of a checkpoint for raw events. Fill value, means and spreads come from the raw training events, not from the checkpoint."""

    def __init__(self, path, training):
        import torch
        checkpoint = torch.load(path, map_location="cpu", weights_only=True)
        self.kind = checkpoint["metadata"]["model"]["type"]
        self.weights = {k: v.numpy().astype(float) for k, v in checkpoint["model_state_dict"].items()}
        met = training["met"].astype(float)
        self.fill = met[training["met"] != np.float32(DEFAULT)].mean()
        x = self.event_values(training)[:, :2]
        self.mean, self.std = x.mean(axis=0), x.std(axis=0)
        particles = np.concatenate([np.column_stack([a[:CUT], b[:CUT]]) for a, b in zip(training["p_pt"], training["p_eta"])])
        self.p_mean, self.p_std = particles.mean(axis=0), particles.std(axis=0)

    def event_values(self, table):
        absent = table["met"] == np.float32(DEFAULT)
        return np.column_stack([np.where(absent, self.fill, table["met"].astype(float)), table["angle"], absent])

    def linear(self, name, z):
        return z @ self.weights[f"{name}.weight"].T + self.weights[f"{name}.bias"]

    def dense(self, name, places, z, last=False):
        """Linear layers with ReLU between them, and behind the last one if asked."""
        for i in places:
            z = self.linear(f"{name}.{i}", z)
            z = np.maximum(z, 0) if i != places[-1] or last else z
        return z

    def normalized(self, name, z):
        spread = np.sqrt(z.var(axis=-1, keepdims=True) + 1e-5)
        return (z - z.mean(axis=-1, keepdims=True)) / spread * self.weights[f"{name}.weight"] + self.weights[f"{name}.bias"]

    def flow(self, particles, event):
        pooled = self.dense("network.phi", (0, 2, 4), particles, last=True).sum(axis=0)
        return self.dense("network.rho", (0, 2, 4), np.concatenate([pooled, event]))

    def transformer(self, particles, event, heads=2, blocks=1):
        z = self.dense("network.embed", (0, 2), particles)
        for b in range(blocks if len(z) else 0):
            name = f"network.blocks.{b}"
            q, k, v = np.split(self.linear(f"{name}.att.qkv", self.normalized(f"{name}.n1", z)), 3, axis=1)
            width, parts = z.shape[1] // heads, []
            for h in range(heads):
                part = slice(h * width, (h + 1) * width)
                parts.append(softmax(q[:, part] @ k[:, part].T / math.sqrt(width)) @ v[:, part])
            z = z + self.linear(f"{name}.att.out", np.concatenate(parts, axis=1))
            inner = self.linear(f"{name}.ff.0", self.normalized(f"{name}.n2", z))
            z = z + self.linear(f"{name}.ff.2", inner * 0.5 * (1 + np.vectorize(math.erf, otypes=[float])(inner / math.sqrt(2))))
        pooled = self.normalized("network.norm", z).mean(axis=0) if len(z) else np.zeros(z.shape[1])
        return self.dense("network.head", (0, 2), np.concatenate([pooled, [math.log1p(len(z))], event]))

    def scores(self, table):
        """[N, C], or [N, 1] with P(signal)."""
        x = self.event_values(table)
        x[:, :2] = (x[:, :2] - self.mean) / self.std
        if self.kind == "MLPClassifier":
            z = self.dense("net", (0, 3, 6), x)
        else:
            one = self.flow if self.kind == "PFN" else self.transformer
            z = np.array([one((np.column_stack([a[:CUT], b[:CUT]]) - self.p_mean) / self.p_std, event)
                          for a, b, event in zip(table["p_pt"], table["p_eta"], x)])
        return 1 / (1 + np.exp(-z)) if z.shape[1] == 1 else softmax(z)


def mapped(p, document):
    """The map of a calibration file on scores [N, C]."""
    block = document["calibration"]
    par = block["params"]
    if p.shape[1] > 1:
        power = {"temperature": lambda: np.full(p.shape[1], 1 / par["temperature"]), "vector": lambda: np.array(par["scale"])}[block["method"]]()
        q = p ** power * np.exp(par.get("offset", np.zeros(p.shape[1])))
        return q / q.sum(axis=1, keepdims=True)
    odds = p / (1 - p) * ((document["prior_shift"] or {}).get("prior_ratio_change") or 1.0)
    odds = odds ** par["a"] * math.exp(par["b"]) if block["method"] == "platt" else odds ** (1 / par["temperature"])
    return odds / (1 + odds)


def separated_edges(values, shares):
    """Bin edges near the given quantiles, each in the middle of the widest gap there."""
    ordered, edges = np.sort(values), []
    for share in shares:
        near = ordered[int(share * len(ordered)):][:60]
        at = int(np.diff(near).argmax())
        edges.append(float((near[at] + near[at + 1]) / 2))
    return [0.0, *edges, 1.0]


def pair_auc(score, label, weight):
    """Weighted share of (signal, background) pairs in the right order, ties half."""
    up, down = score[label == 1], score[label == 0]
    right = (up[:, None] > down) + 0.5 * (up[:, None] == down)
    return float(weight[label == 1] @ right @ weight[label == 0] / (weight[label == 1].sum() * weight[label == 0].sum()))


def sample_columns(path, *wanted):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {name: [r[name] for r in rows] for name in wanted}


def score_matrix(path, names):
    return np.array(list(sample_columns(path, *names).values()), dtype=float).T


@unittest.skipUnless(importlib.util.find_spec("torch"), "PyTorch not installed")
class NetworkChain(base.Workdir):
    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("numpy not installed")
        holder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(holder.cleanup)
        cls.shared = Path(holder.name)
        cls.tables, cls.parts, cls.runs_done = {}, {}, {}
        for classes in CLASSES:
            cls.tables[classes] = toy(classes, classes)
            cls.parts[classes], plan = manifest_of(cls.tables[classes])
            (cls.shared / f"splits{classes}.json").write_text(json.dumps(plan))

    @classmethod
    def stored(cls, classes, suffix, name="all", table=None):
        path = cls.shared / f"{name}{classes}{suffix}"
        return path if path.exists() else write(path, cls.tables[classes] if table is None else table)

    @classmethod
    def trained(cls, model, classes, suffix):
        """The folder of a training on the file with this suffix; every one is made once."""
        folder = cls.shared / f"{model}{classes}_{suffix[1:]}"
        if not folder.exists():
            options = ["--features", ",".join(EVENT)] if model == "mlp" else ["--model", model, *SETS, "--latent-dim", 8, "--attention-heads", 2,
                                                                                "--attention-blocks", 1]
            options += ["--mask-column", "real"] if model != "mlp" and suffix == ".npz" else []
            call(ASSETS / "train_classifier.py", "--data", cls.stored(classes, suffix), "--split-manifest", cls.shared / f"splits{classes}.json",
                 "--weight-col", "weight", "--label-names", ",".join(CLASSES[classes]), "--missing-values", f"met={DEFAULT}", "--epochs", 4,
                 "--hidden-dim", 16, "--lr", 0.01, "--grouping-key", "run", "--device", "cpu", "--status", "synthetic", *options,
                 *(["--tree", "events"] if suffix == ".root" else []), "--output-dir", folder)
        return folder

    def score(self, folder, table, name, *more, checkpoint="best.pt"):
        out = self.folder / f"{name}.csv"
        report = call(ASSETS / "inference.py", folder / checkpoint, "--input", table, "--device", "cpu", "--scored-sample", out, "--keep-columns", KEPT,
                      "--status", "synthetic", *(["--tree", "events"] if table.suffix == ".root" else []), *more)
        self.assertEqual(checks.scored_sample_problems(out), [])
        return out, report

    def calibrated(self, folder, method, *more, name="map"):
        """The file that calibration.py writes; exit 3 still gives a map."""
        document = call(ASSETS / "calibration.py", "--fit", folder / "val_scores.csv", "--eval", folder / "test_scores.csv", "--id-col", "id",
                        "--run-summary", folder / "run_summary.json", "--method", method, *more, code=(0, 3))
        path = self.folder / f"{name}.json"
        path.write_text(json.dumps(document))
        return path, document

    def test_check_reads_every_format(self):
        """The default value is found with its fraction in every format; declared, the same table passes."""
        table = self.tables[2]
        share = float((table["met"] == np.float32(DEFAULT)).mean())
        for suffix in (".csv", ".npz", *filter(installed, COLUMNAR)):
            with self.subTest(suffix=suffix):
                options = ["--events", self.stored(2, suffix), "--label-column", "label", "--features", ",".join(EVENT), "--group-column", "run",
                           "--event-column", "id", "--weight-column", "weight", "--split-manifest", self.shared / "splits2.json",
                           "--permutations", 20, *(["--tree", "events"] if suffix == ".root" else [])]
                report = call(SCRIPTS / "check_training_inputs.py", *options, code=(1,))
                found = [(f["check"], f["feature"], f["rows"]) for f in report["findings"]]
                self.assertEqual(found, [("sentinels", "met", round(share * len(table["id"])))])
                self.assertAlmostEqual(report["findings"][0]["value"], DEFAULT, delta=1e-4)
                self.assertAlmostEqual(report["findings"][0]["fraction"], share, delta=1e-12)
                report = call(SCRIPTS / "check_training_inputs.py", *options, "--missing-values", f"met={DEFAULT}")
                self.assertEqual((report["verdict"], report["findings"], report["not_run"]), ("no-problem-found", [], []))
                self.assertEqual(report["checks"]["split"]["status"], "ok")

    def test_check_with_the_real_split_test(self):
        """The checks split and source with split_test of domain_shift_report.py: silent for runs that are alike, a finding for a
        validation part, or a source file, with another scale of one feature."""
        table = {name: v for name, v in self.tables[2].items() if name not in PARTICLES}
        table["met"] = np.random.default_rng(23).normal(50.0 + 12 * table["label"], 15.0)
        table.update(file=table["run"] // 2 % 2, process=table["label"])
        for name, moved_rows, checks_found in (("alike", np.zeros(len(table["id"]), dtype=bool), []),
                                               ("validation", self.parts[2] == "val", ["split"]), ("source", table["file"] == 1, ["source"])):
            with self.subTest(name=name):
                path = self.plain(f"{name}.csv", {**table, "met": np.where(moved_rows, table["met"] * 1.3, table["met"])})
                report = call(SCRIPTS / "check_training_inputs.py", "--events", path, "--label-column", "label", "--features", ",".join(EVENT),
                              "--group-column", "run", "--event-column", "id", "--split-manifest", self.shared / "splits2.json", "--source-column",
                              "file", "--process-column", "process", "--skip", "permuted", code=(int(bool(checks_found)),))
                self.assertEqual(sorted({f["check"] for f in report["findings"]}), checks_found)
                self.assertEqual({k: report["checks"][k]["status"] for k in ("split", "source")},
                                 {k: "found" if k in checks_found else "ok" for k in ("split", "source")})
                self.assertEqual(report["not_run"], [])

    def follow(self, model, suffix):
        """Train on one format, score the test part in the same format, compare ids, kept cells and scores. Returns scores and hash."""
        table, part, folder = self.tables[2], self.parts[2], self.trained(model, 2, suffix)
        rows = chosen_rows(table, part == "test")
        out, report = self.score(folder, self.stored(2, suffix, "test_part", rows), f"scored{suffix[1:]}")
        found = sample_columns(out, "id", "label", "weight", "score")
        self.assertEqual(found["id"], [str(v) for v in rows["id"].tolist()])
        self.assertEqual([int(v) for v in found["label"]], rows["label"].tolist())
        self.assertEqual([float(v) for v in found["weight"]], rows["weight"].tolist())
        expected = Network(folder / "best.pt", chosen_rows(table, part == "train")).scores(rows)
        self.assertGreater(np.ptp(expected), 0.2)
        np.testing.assert_allclose(np.array(found["score"], dtype=float), expected[:, 0], atol=1e-5)
        self.assertEqual(report["missing_values"]["met"]["rate"], float((rows["met"] == np.float32(DEFAULT)).mean()))
        if model != "mlp":
            self.assertEqual(report["truncation"]["rows"], sum(len(v) > CUT for v in rows["p_pt"]))
        return np.array(found["score"], dtype=float), report["model_hash"]

    def test_table_model_in_every_format(self):
        first = self.follow("mlp", ".csv")
        for suffix in (".npz", *filter(installed, COLUMNAR)):
            with self.subTest(suffix=suffix):
                scores, model_hash = self.follow("mlp", suffix)
                self.assertEqual(model_hash, first[1])
                np.testing.assert_allclose(scores, first[0], atol=1e-6)

    def test_set_models_on_arrays(self):
        for model in ("pfn", "part-lite"):
            with self.subTest(model=model):
                self.follow(model, ".npz")

    def set_models_on_lists(self, suffix):
        """List columns give the network of the padded arrays, bit by bit, and its scores."""
        for model in ("pfn", "part-lite"):
            with self.subTest(model=model):
                (scores, model_hash), (arrays, wanted) = self.follow(model, suffix), self.follow(model, ".npz")
                self.assertEqual(model_hash, wanted)
                np.testing.assert_allclose(scores, arrays, atol=1e-6)

    @unittest.skipUnless(installed(".parquet"), "pyarrow not installed")
    def test_set_models_on_parquet_lists(self):
        self.set_models_on_lists(".parquet")

    @unittest.skipUnless(installed(".root"), "uproot or awkward not installed")
    def test_set_models_on_root_lists(self):
        self.set_models_on_lists(".root")

    @unittest.skipUnless(installed(".parquet"), "pyarrow not installed")
    def test_padded_arrays_and_lists_exchanged_after_the_training(self):
        """Trained on arrays with a mask, lists give the same scores. Trained on lists, arrays are refused: nothing names their padding."""
        for model in ("pfn", "part-lite"):
            with self.subTest(model=model):
                on_arrays, on_lists = self.trained(model, 2, ".npz"), self.trained(model, 2, ".parquet")
                scores = [score_matrix(self.score(on_arrays, self.stored(2, suffix), f"{model}{suffix[1:]}")[0], ["score"]) for suffix in (".npz", ".parquet")]
                np.testing.assert_allclose(scores[1], scores[0], atol=1e-6)
                report = call(ASSETS / "inference.py", on_lists / "best.pt", "--input", self.stored(2, ".npz"), "--device", "cpu", code=(2,))
                self.assertIn("trained on lists", report["error"])

    def test_text_tables_hold_no_particles(self):
        """A CSV column has one number per row: refused as a particle column, with the reason and without a traceback."""
        res = subprocess.run([sys.executable, "-B", str(ASSETS / "train_classifier.py"), "--data", str(self.stored(2, ".csv")), "--split-manifest",
                              str(self.shared / "splits2.json"), "--model", "pfn", "--particle-columns", "met,angle", "--output-dir",
                              str(self.folder / "none")], capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 2, res.stderr)
        self.assertIn("[rows, particles]", json.loads(res.stdout.splitlines()[-1])["error"])

    def test_calibration_and_templates(self):
        """Raw events to templates: contents from own scores, own maps and loops over events, for two and three classes."""
        suffix = next(filter(installed, (".parquet", ".root")), ".npz")
        for classes, model, method, more in ((2, "pfn", "platt", ["--prior-ratio-change", 0.5]), (2, "mlp", "temperature", []),
                                             (3, "pfn", "vector", []), (3, "mlp", "temperature", ["--class-prior-change", "top=0.5"]),
                                             (3, "mlp", "temperature", [])):
            with self.subTest(classes=classes, model=model, method=method, more=more):
                table, part, folder = self.tables[classes], self.parts[classes], self.trained(model, classes, suffix)
                path, document = self.calibrated(folder, method, *more)
                network = Network(folder / "best.pt", chosen_rows(table, part == "train"))
                names = ["score"] if classes == 2 else [f"score_{c}" for c in CLASSES[classes]]
                files, own = {}, {}
                for name, factor in (("nominal", 1.0), ("up", 1.1), ("down", 0.9)):
                    rows = moved(chosen_rows(table, part == "test"), factor)
                    files[name], _ = self.score(folder, self.stored(classes, suffix, f"{name}_part", rows), name, "--calibration", path)
                    raw = network.scores(rows)
                    np.testing.assert_allclose(score_matrix(files[name], names), raw, atol=1e-5)
                    np.testing.assert_allclose(score_matrix(files[name], [f"calibrated_{n}" for n in names]),
                                               mapped(score_matrix(files[name], names), document), atol=1e-9)
                    own[name] = {"score": mapped(raw, document)[:, -1], **{k: rows[k] for k in KEPT.split(",")}}
                pooled = np.concatenate([v["score"] for v in own.values()])
                edges = separated_edges(pooled, (0.55, 0.75, 0.9))
                self.assertGreater(np.abs(pooled[:, None] - edges[1:-1]).min(), 1e-5)
                config = base.configuration(
                    [base.rescored("scale", files["up"], files["down"]), {"name": "pileup", "kind": "weights", "up": "weight_up", "down": "weight_down"}],
                    samples=[{"name": c, "kind": "signal" if c == "signal" else "background", "labels": [str(i)]} for i, c in enumerate(CLASSES[classes])],
                    score_column=f"calibrated_{names[-1]}", score_edges=edges)
                report, out = self.run_tool(files["nominal"], config)
                said = [w for w in report["warnings"] if not w.startswith("calibration of the scores: ")]
                self.assertFalse([w for w in said if "training" in w], said)
                found = {s["name"]: s for s in checks.strict_json(out / "workspace.json")["channels"][0]["samples"]}
                changed = 0
                for i, c in enumerate(CLASSES[classes]):
                    def content(name, weight="weight"):
                        return base.loop_sums(own[name], edges, i, weight)[0]
                    np.testing.assert_allclose(found[c]["data"], content("nominal"), rtol=1e-9)
                    shapes = {m["name"]: m["data"] for m in found[c]["modifiers"] if m["type"] == "histosys"}
                    np.testing.assert_allclose(shapes["scale"]["hi_data"], content("up"), rtol=1e-9)
                    np.testing.assert_allclose(shapes["scale"]["lo_data"], content("down"), rtol=1e-9)
                    np.testing.assert_allclose(shapes["pileup"]["hi_data"], content("nominal", "weight_up"), rtol=1e-9)
                    np.testing.assert_allclose(shapes["pileup"]["lo_data"], content("nominal", "weight_down"), rtol=1e-9)
                    changed += report["diagnostics"]["scale"][c]["up"]["events"]["changed_bin"]
                self.assertGreater(changed, 30)

    def test_recovery_of_a_default_value(self):
        """WP-O: what the check finds is declared to the trainer; the AUC comes from the scores of inference.py, by counting pairs."""
        rng, rows = np.random.default_rng(13), 16000
        label, run = rng.integers(0, 2, rows), np.arange(rows) % 160
        x = rng.normal(label[:, None] * [0.8, 0.3, 0.3, 0.3], 1.0, (rows, 4))
        absent, training = rng.random(rows) < 0.05, run < 80
        given = {"id": FIRST_ID + np.arange(rows), "run": run, "label": label, **dict(zip("abcd", x.T))}
        given["a"] = np.where(absent, -999.0, x[:, 0])
        filled = {**given, "a": np.where(absent, x[training & ~absent, 0].mean(), x[:, 0])}
        part = np.select([training, run < 120], ["train", "val"], "test")
        plan = self.folder / "splits.json"
        plan.write_text(json.dumps({**{p: given["id"][part == p].tolist() for p in ("train", "val", "test")},
                                    "groups": dict(zip(map(str, given["id"].tolist()), map(str, run.tolist())))}))
        suffix = next(filter(installed, (".parquet", ".root")), ".csv")
        tables = {name: self.plain(f"{name}{suffix}", columns) for name, columns in (("given", given), ("filled", filled))}
        tree = ["--tree", "events"] if suffix == ".root" else []
        report = call(SCRIPTS / "check_training_inputs.py", "--events", tables["given"], "--label-column", "label", "--group-column", "run",
                      "--event-column", "id", "--split-manifest", plan, "--permutations", 20, *tree, code=(1,))
        self.assertEqual([(f["check"], f["feature"], f["value"], f["rows"], f["fraction"]) for f in report["findings"]],
                         [("sentinels", "a", -999.0, int(absent.sum()), float(absent.mean()))])
        finding, auc = report["findings"][0], {}
        for name, source, more in (("filled", "filled", []), ("silent", "given", []),
                                   ("declared", "given", ["--missing-values", f"{finding['feature']}={finding['value']}"])):
            folder = self.folder / name
            call(ASSETS / "train_classifier.py", "--data", tables[source], "--split-manifest", plan, "--features", "a,b,c,d", "--epochs", 10,
                 "--batch-size", 200, "--hidden-dim", 32, "--device", "cpu", *tree, *more, "--output-dir", folder)
            call(ASSETS / "inference.py", folder / "best.pt", "--input", tables[source], "--device", "cpu", "--status", "synthetic", *tree,
                 "--output", self.folder / f"{name}_scores.csv")
            found = sample_columns(self.folder / f"{name}_scores.csv", "id", "score")
            self.assertEqual(found["id"], [str(v) for v in given["id"].tolist()])
            auc[name] = pair_auc(np.array(found["score"], dtype=float)[part == "test"], label[part == "test"], np.ones((part == "test").sum()))
        self.assertLessEqual(abs(auc["declared"] - auc["filled"]), 0.01, auc)
        self.assertGreater(auc["filled"] - auc["silent"], 0.03, auc)

    def plain(self, name, columns):
        """A table without lists."""
        path = self.folder / name
        if path.suffix == ".parquet":
            import pyarrow
            import pyarrow.parquet
            pyarrow.parquet.write_table(pyarrow.table(columns), path)
        elif path.suffix == ".root":
            import uproot
            with uproot.recreate(path) as folder:
                folder["events"] = columns
        else:
            with open(path, "w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(columns)
                writer.writerows(zip(*(v.tolist() for v in columns.values())))
        return path

    def test_training_events_in_templates(self):
        """An overtrained network: the background shape of its training events is not the one of the test events. inference.py and
        score_systematics.py warn for the first and are silent for the second and for an independent sample."""
        rng, names = np.random.default_rng(41), [f"x{j}" for j in range(8)]

        def events(first, rows):
            label = rng.integers(0, 2, rows)
            x = rng.normal(0.25 * label[:, None], 1.0, (rows, len(names)))
            return {"id": first + np.arange(rows), "label": label, "weight": np.ones(rows), **dict(zip(names, x.T))}
        table, part = events(0, 6000), np.repeat(["train", "val", "test"], (1000, 1000, 4000))
        plan = self.folder / "splits.json"
        plan.write_text(json.dumps({**{p: table["id"][part == p].tolist() for p in ("train", "val", "test")},
                                    "groups": {str(i): str(i) for i in range(6000)}}))
        call(ASSETS / "train_classifier.py", "--data", self.plain("all.csv", table), "--split-manifest", plan, "--features", ",".join(names),
             "--epochs", 40, "--batch-size", 100, "--hidden-dim", 64, "--lr", 0.01, "--dropout", 0, "--device", "cpu", "--output-dir",
             self.folder / "over")
        shapes = {}
        for name, rows, count in (("train", chosen_rows(table, part == "train"), 1000), ("test", chosen_rows(table, part == "test"), 0),
                                  ("new", events(10 ** 6, 4000), 0)):
            files = {}
            for side, change in (("nominal", 0.0), ("up", 0.1)):
                path = self.plain(f"{name}_{side}.csv", {**rows, "x0": rows["x0"] + change})
                files[side] = self.folder / f"{name}_{side}_scored.csv"
                report = call(ASSETS / "inference.py", self.folder / "over" / "last.pt", "--input", path, "--device", "cpu", "--status", "synthetic",
                              "--scored-sample", files[side], "--keep-columns", "label,weight")
                self.assertIn("training_events", report)
                self.assertEqual([report["training_events"].get(k, "absent") for k in ("status", "train", "val", "test", "unlisted")],
                                 ["checked", count, 0, 4000 * (name == "test"), 4000 * (name == "new")])
                self.assertEqual(sum("none of the 4000 ids" in w for w in report["warnings"]), int(name == "new"))
                self.assertEqual(sum("training part" in w for w in report["warnings"]), int(count > 0))
            report, out = self.run_tool(files["nominal"], base.configuration([base.rescored("shift", files["up"])],
                                                                             score_edges=[0.0, 0.25, 0.5, 0.75, 1.0]))
            self.assertEqual(sum(f"{2 * count} training" in w for w in report["warnings"]), int(count > 0), report["warnings"])
            content = np.array(self.summary(out)["nominal"]["background"]["content"])
            shapes[name] = content / content.sum()
        self.assertGreater(np.abs(shapes["train"] - shapes["test"]).max(), 0.1, shapes)
        self.assertLess(np.abs(shapes["new"] - shapes["test"]).max(), 0.06, shapes)

    def test_the_label_of_the_training_reaches_the_templates(self):
        """Training with synthetic; no later call names it. Also from an older checkpoint, which has the label in its configuration only."""
        import torch
        folder, table = self.trained("mlp", 2, ".csv"), self.stored(2, ".csv")
        path, document = self.calibrated(folder, "platt", "--status", "preliminary")
        self.assertEqual((document["status_label"], document["input_status_labels"]), ("preliminary", ["synthetic"]))
        self.assertTrue(any("--status preliminary, but the training run carries synthetic" in w for w in document["warnings"]))
        checkpoint = torch.load(folder / "best.pt", map_location="cpu", weights_only=True)
        self.assertEqual(checkpoint["metadata"].pop("status"), ["synthetic"])
        older = self.folder / "older.pt"
        torch.save(checkpoint, older)
        for model, more, labels, warned in ((folder / "best.pt", [], ["synthetic"], False), (older, [], ["synthetic"], False),
                                            (older, ["--calibration", path], ["synthetic", "preliminary"], False),
                                            (folder / "best.pt", ["--status", "validated-in-scope"], ["synthetic"], True)):
            with self.subTest(model=model.name, more=more):
                out = self.folder / "labels.csv"
                report = call(ASSETS / "inference.py", model, "--input", table, "--device", "cpu", "--scored-sample", out, "--keep-columns", KEPT,
                              "--sample-kind", "simulation", *more)
                self.assertEqual(checks.scored_sample_problems(out), [])
                sidecar = checks.strict_json(f"{out}.json")
                self.assertEqual((report["input_status_labels"], sidecar["input_status_labels"]), (labels, labels))
                self.assertEqual(("calibration_warnings" in sidecar, sidecar["scoring_precision"]["used"]), ("--calibration" in more, "fp32"))
                self.assertEqual(any("--status validated-in-scope, but the training run carries synthetic" in w for w in report["warnings"]), warned)
        templates, _ = self.run_tool(out, base.configuration([{"name": "pileup", "kind": "weights", "up": "weight_up"}],
                                                             score_edges=[0.0, 0.5, 1.0]), label="unvalidated")
        self.assertEqual(templates["input_status_labels"], ["synthetic", "validated-in-scope"])

    def test_known_temperature_of_a_trained_network(self):
        """WP-Q: four classes. The labels of two new samples are drawn from the output of the network with the logits divided by 1.7."""
        rng, names = np.random.default_rng(31), ["light", "charm", "bottom", "tau"]
        centres = np.array([[0.0, 0.0], [1.2, 0.0], [0.0, 1.2], [1.2, 1.2]])

        def events(first, rows):
            label = rng.integers(0, 4, rows)
            x = rng.normal(centres[label], 1.0)
            return {"id": first + np.arange(rows), "label": label, "a": x[:, 0], "b": x[:, 1]}
        training = events(0, 6000)
        ids = training["id"].tolist()
        plan = self.folder / "splits.json"
        plan.write_text(json.dumps({"train": ids[:4000], "val": ids[4000:5000], "test": ids[5000:], "groups": {str(i): str(i) for i in ids}}))
        folder = self.folder / "four"
        call(ASSETS / "train_classifier.py", "--data", self.plain("training.csv", training), "--split-manifest", plan, "--label-names", ",".join(names),
             "--epochs", 5, "--hidden-dim", 32, "--lr", 0.01, "--device", "cpu", "--output-dir", folder)
        columns, files, raw = [f"score_{n}" for n in names], [], []
        for k in range(2):
            path = self.plain(f"new{k}.csv", events(10 ** 6 * (k + 1), 20000))
            call(ASSETS / "inference.py", folder / "best.pt", "--input", path, "--device", "cpu", "--status", "synthetic", "--output",
                 self.folder / f"out{k}.csv")
            raw.append(score_matrix(self.folder / f"out{k}.csv", columns))
            truth = raw[k] ** (1 / 1.7)
            truth /= truth.sum(axis=1, keepdims=True)
            drawn = (rng.random((20000, 1)) > truth.cumsum(axis=1)[:, :3]).sum(axis=1)
            files.append(self.plain(f"sample{k}.csv", {"id": np.arange(20000) + 20000 * k, "label": drawn, **dict(zip(columns, raw[k].T))}))
        document = call(ASSETS / "calibration.py", "--fit", files[0], "--eval", files[1], "--id-col", "id", "--method", "temperature", "--run-summary",
                        folder / "run_summary.json", "--outcome-basis", "ece", code=(0, 3))
        self.assertAlmostEqual(document["calibration"]["params"]["temperature"], 1.7, delta=0.06)
        (self.folder / "map.json").write_text(json.dumps(document))
        call(ASSETS / "inference.py", folder / "best.pt", "--input", self.folder / "new1.csv", "--device", "cpu", "--status", "synthetic",
             "--scored-sample", self.folder / "s.csv", "--calibration", self.folder / "map.json")
        np.testing.assert_allclose(score_matrix(self.folder / "s.csv", columns), raw[1], atol=0)
        expected = raw[1] ** (1 / document["calibration"]["params"]["temperature"])
        np.testing.assert_allclose(score_matrix(self.folder / "s.csv", [f"calibrated_{c}" for c in columns]),
                                   expected / expected.sum(axis=1, keepdims=True), atol=1e-9)


if __name__ == "__main__":
    unittest.main()
