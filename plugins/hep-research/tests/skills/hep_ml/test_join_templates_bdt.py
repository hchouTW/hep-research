"""Templates from real scores of a cross-trained BDT: train_bdt.py, apply_bdt.py, score_systematics.py and a fit.

Expected scores come from the saved models through xgboost alone, expected contents from loops over events, and the fit from a
likelihood written here (and from pyhf where it is installed). All events are SYNTHETIC."""
import csv
import importlib.util
import json
import shutil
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

SCRIPTS = checks.ML / "scripts"
FEATURES = ("pt", "eta")
SETTINGS = {"features": list(FEATURES), "label": "label", "signal_label": 1, "weight": "weight", "id": "id",
            "event_number": ["run", "event"],
            "folds": 3, "seed": 1, "backend": "xgboost", "objective": "auc", "early_stopping_rounds": 10,
            "working_point_efficiencies": [0.5], "class_balancing": "equal-sum", "training_sample_kind": "simulation",
            "hyperparameters": {"max_depth": [4], "learning_rate": [0.2], "n_estimators": [80]}}
EDGES = [0.0, 0.2, 0.4, 0.6, 0.8, 1.0]
KEPT = "label,weight,weight_up,weight_down,mass"
REPLICAS = 2000


def toy(seed, first_event, signal=3000, background=6000):
    """Signal and background with signed weights that sum to about 800 and 9000 expected events. Runs 1 to 7."""
    rng = np.random.default_rng(seed)
    label = np.array([1] * signal + [0] * background)
    total, event = len(label), first_event + np.arange(signal + background)
    weight = rng.uniform(0.7, 1.3, total) * np.where(rng.random(total) < 0.08, -1, 1) / 0.84
    weight *= np.where(label == 1, 800 / signal, 9000 / background)
    run = 1 + event % 7
    pt = rng.normal(0.9 * label, 1.0)
    return {"id": np.array([f"{r}-{e}" for r, e in zip(run, event)]), "run": run, "event": event, "label": label, "weight": weight,
            "weight_up": weight * (1 + 0.1 * np.abs(pt)), "weight_down": weight * (1 - 0.08 * np.abs(pt)), "pt": pt,
            "eta": rng.normal(-0.6 * label, 1.0), "mass": rng.uniform(80, 100, total)}


def scaled(table, theta):
    """The same events with the energy scale moved by theta, in the opposite order: rows are matched by id."""
    return {name: values[::-1] for name, values in {**table, "pt": table["pt"] * (1 + 0.05 * theta) + 0.15 * theta}.items()}


def part_of(table, label):
    chosen = table["label"] == label
    return {name: values[chosen] for name, values in table.items()}


def write_table(path, columns):
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(columns)
        writer.writerows(zip(*(v.tolist() for v in columns.values())))
    return path


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def histosys(theta, up, down):
    """The shift of a histosys modifier at theta (code4p), from the shifts at +1 and -1."""
    if abs(theta) >= 1:
        return theta * up if theta > 0 else -theta * down
    return theta * (up - down) / 2 + (up + down) / 16 * (15 * theta ** 2 - 10 * theta ** 4 + 3 * theta ** 6)


def fit(document, counts, centre, sources=("scale",)):
    """Minimum of -2 ln L of the workspace for the counts, with its shape sources in `sources` and their constraint terms
    centred at `centre`: ((strength, error), {source: value}). The residuals are the roots of the Poisson deviances and
    of the Gaussian terms, so their sum of squares is -2 ln L."""
    from scipy.optimize import least_squares
    samples = document["channels"][0]["samples"]
    counts, bins = np.asarray(counts), len(counts)
    variance = sum(np.array(m["data"]) ** 2 for s in samples for m in s["modifiers"] if m["type"] == "staterror")
    width = np.sqrt(variance) / sum(np.array(s["data"]) for s in samples)

    def residuals(point):
        strength, thetas, gamma = point[0], dict(zip(sources, point[1:1 + len(sources)])), point[1 + len(sources):]
        expected = np.zeros(bins)
        for sample in samples:
            nominal, factor = np.array(sample["data"]), 1.0
            content = nominal.copy()
            for modifier in sample["modifiers"]:
                if modifier["type"] == "normfactor":
                    factor = strength
                elif modifier["type"] == "histosys" and modifier["name"] in thetas:
                    up, down = (np.array(modifier["data"][k]) - nominal for k in ("hi_data", "lo_data"))
                    content = content + histosys(thetas[modifier["name"]], up, down)
            expected += factor * content * gamma
        deviance = 2 * (expected - counts + counts * np.log(counts / expected))
        return np.concatenate([np.sign(expected - counts) * np.sqrt(np.maximum(deviance, 0)),
                               np.array(list(thetas.values())) - centre, (gamma - 1) / width])
    start = np.concatenate([[1.0], np.zeros(len(sources)), np.ones(bins)])
    found = least_squares(residuals, start, x_scale="jac", xtol=1e-13, ftol=1e-13, gtol=1e-13)
    covariance = np.linalg.inv(found.jac.T @ found.jac)
    return (found.x[0], covariance[0, 0] ** 0.5), dict(zip(sources, found.x[1:]))


@unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
class RealScores(base.Workdir):
    """One training for all tests, and its scored samples: the training events themselves (their own fold never saw them),
    the same events with a moved scale, and an independent sample."""
    working_points = {}

    shared = None

    @classmethod
    def setUpClass(cls):
        if np is None:
            raise unittest.SkipTest("numpy not installed")
        if RealScores.shared is None:
            RealScores.prepare()

    @classmethod
    def prepare(cls):
        holder = tempfile.TemporaryDirectory()
        cls.shared = Path(holder.name)

        def discard():
            cls.shared = None
            holder.cleanup()
        unittest.addModuleCleanup(discard)
        cls.tables = {"nominal": toy(5, 1000)}
        cls.run_file = cls.train("run", cls.tables["nominal"])
        for name, theta in (("scale_up", 1), ("scale_down", -1)):
            cls.tables[name] = scaled(cls.tables["nominal"], theta)
        cls.tables["other"] = scaled(toy(77, 500_000, 6000, 12000), 1)
        for name, table in cls.tables.items():
            for label, kind in ((1, "signal"), (0, "background")):
                cls.score(cls.run_file, part_of(table, label), f"{name}_{kind}")

    @classmethod
    def call(cls, script, *arguments, code=0):
        res = subprocess.run([sys.executable, "-B", str(SCRIPTS / script), *map(str, arguments)], capture_output=True, text=True,
                             timeout=900)
        if res.returncode != code:
            raise AssertionError(f"{script}: exit {res.returncode}\n{res.stdout[-3000:]}{res.stderr[-3000:]}")
        return json.loads(res.stdout)

    @classmethod
    def train(cls, name, table, **changed):
        events = write_table(cls.shared / f"{name}_events.csv", table)
        (cls.shared / f"{name}.json").write_text(json.dumps({**SETTINGS, **changed}))
        printed = cls.call("train_bdt.py", "--data", events, "--config", cls.shared / f"{name}.json", "--negative-weights",
                           "abs-train-signed-eval", "--out-dir", cls.shared / name, "--status", "synthetic")
        cls.working_points[name] = printed["working_points"]
        return cls.shared / name / "run_summary.json"

    @classmethod
    def score(cls, run, table, name, *more, kind="simulation"):
        """apply_bdt.py on a table; the scored sample fits the interface."""
        events, out = write_table(cls.shared / f"{name}_events.csv", table), cls.shared / f"{name}.csv"
        cls.call("apply_bdt.py", "--run-summary", run, "--events", events, "--sample-kind", kind, "--keep-columns", KEPT, "--out", out,
                 "--status", "synthetic", *more)
        if checks.scored_sample_problems(out):
            raise AssertionError(checks.scored_sample_problems(out))
        full = checks.strict_json(f"{out}.json")["domain"]["full_model"]
        if not full["checked"] > 0:                    # the runs have a domain model, and it saw events
            raise AssertionError(full)
        return out

    def files(self, name):
        return [str(self.shared / f"{name}_{kind}.csv") for kind in ("signal", "background")]

    def scale(self, **changed):
        return {"name": "scale", "kind": "rescored", "up": self.files("scale_up"), "down": self.files("scale_down"),
                "events": "same-events", **changed}

    def config(self, *variations, **changed):
        return base.configuration(list(variations), **{"score_edges": EDGES, **changed})

    def direct_scores(self, table):
        """The score of every event from the saved model of its fold, by xgboost alone. The fold is the one that
        train_bdt.py wrote for the event."""
        import xgboost
        summary = checks.strict_json(self.run_file)
        fold_of = {r["id"]: int(r["fold"]) for r in read_rows(self.shared / "run" / "scores.csv")}
        fold, x = np.array([fold_of[i] for i in table["id"]]), np.column_stack([table[f] for f in FEATURES])
        scores = np.empty(len(x))
        for k, path in enumerate(summary["models"]):
            booster = xgboost.Booster()
            booster.load_model(path)
            rounds = booster.best_iteration + 1
            scores[fold == k] = booster.predict(xgboost.DMatrix(x[fold == k], feature_names=list(FEATURES)), iteration_range=(0, rounds))
        return scores


class WorkspaceTests(RealScores):
    def build(self, **changed):
        """scale: both samples, scored again; pileup: weights of the background."""
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up", "down": "weight_down", "acts_on": ["background"]}
        return self.run_tool(self.files("nominal"), self.config(self.scale(), pileup, **changed))

    def expected(self, name, label, weight="weight"):
        table = self.tables[name]
        return base.loop_sums({**table, "score": self.direct_scores(table)}, EDGES, label, weight)[0]

    def test_training_sample_gives_the_out_of_fold_templates(self):
        """W1: the templates of the training events hold the out-of-fold scores of the training run."""
        rows = read_rows(self.shared / "run" / "scores.csv")
        table = {"score": np.array([float(r["score"]) for r in rows]), "label": np.array([int(float(r["label"])) for r in rows]),
                 "weight": np.array([float(r["weight"]) for r in rows])}
        _, out = self.build()
        for sample, label in (("signal", 1), ("background", 0)):
            np.testing.assert_allclose(self.summary(out)["nominal"][sample]["content"], base.loop_sums(table, EDGES, label)[0], rtol=1e-9)

    def test_contents_of_the_workspace(self):
        """W2: every array of the workspace, from predictions of the saved models."""
        report, out = self.build()
        samples = {s["name"]: s for s in checks.strict_json(out / "workspace.json")["channels"][0]["samples"]}
        moved = 0
        for sample, label in (("signal", 1), ("background", 0)):
            np.testing.assert_allclose(samples[sample]["data"], self.expected("nominal", label), rtol=1e-9)
            shapes = {m["name"]: m["data"] for m in samples[sample]["modifiers"] if m["type"] == "histosys"}
            self.assertEqual(sorted(shapes), ["scale"] if label else ["pileup", "scale"])
            for side, key in (("up", "hi_data"), ("down", "lo_data")):
                np.testing.assert_allclose(shapes["scale"][key], self.expected(f"scale_{side}", label), rtol=1e-9)
                if not label:
                    np.testing.assert_allclose(shapes["pileup"][key], self.expected("nominal", 0, f"weight_{side}"), rtol=1e-9)
                moved += report["diagnostics"]["scale"][sample][side]["events"]["changed_bin"]
        self.assertGreater(moved, 1000)

    def test_working_point(self):
        """W3: the cut of the training run, on the nominal and the moved events."""
        point = self.working_points["run"][0]
        report, _ = self.build(working_point=point["score_cut"])
        for sample, label, key in (("signal", 1, "signal_efficiency"), ("background", 0, "background_efficiency")):
            for side in ("up", "down"):
                found = report["diagnostics"]["scale"][sample][side]["working_point_efficiency"]
                self.assertAlmostEqual(found["nominal"], point[key], delta=1e-9)
                table = self.tables[f"scale_{side}"]
                chosen = table["label"] == label
                passed = chosen & (self.direct_scores(table) >= point["score_cut"])
                self.assertAlmostEqual(found["varied"], table["weight"][passed].sum() / table["weight"][chosen].sum(), delta=1e-9)
        self.assertGreater(abs(found["change"]), 3 * found["error"])

    def test_error_of_the_shift(self):
        """W6: the events are shared, and so is their noise."""
        _, out = self.build()
        found = self.templates(out, "scale", "background")["error"]
        nominal, varied = (part_of(self.tables[name], 0) for name in ("nominal", "scale_up"))
        self.assertEqual(nominal["id"].tolist(), varied["id"][::-1].tolist())
        cells = [np.digitize(s, EDGES) - 1 for s in (self.direct_scores(nominal), self.direct_scores(varied)[::-1])]
        weight, rng, shifts = nominal["weight"], np.random.default_rng(9), []
        for _ in range(REPLICAS):
            copies = weight * rng.poisson(1.0, len(weight))
            before, after = (np.bincount(c, weights=copies, minlength=len(EDGES) - 1) for c in cells)
            shifts.append(after - before)
        spread = np.std(shifts, axis=0)
        np.testing.assert_allclose(found, spread, rtol=0.10)
        independent = np.sqrt(sum(np.bincount(c, weights=weight ** 2, minlength=len(EDGES) - 1) for c in cells))
        self.assertTrue((np.abs(independent / spread - 1) > 0.10).all())

    def test_contents_without_a_poisson_model_are_refused(self):
        """W7: a bin of real scores whose signed weights cancel to less than zero, and one that no event reaches."""
        table = part_of(self.tables["nominal"], 0)
        scores = self.direct_scores(table)
        negative = {**table, "weight": np.where(scores >= 0.8, -np.abs(table["weight"]), table["weight"])}
        files = [self.files("nominal")[0], self.score(self.run_file, negative, "negative_background")]
        report, _ = self.run_tool(files, self.config(), code=1)
        self.assertIn({"reason": "negative-content", "bins": [4], "sample": "background"}, report["problems"])
        edges = [0.0, 0.5, float(np.nextafter(self.direct_scores(self.tables["nominal"]).max(), 1)), 1.0]
        report, _ = self.run_tool(self.files("nominal"), self.config(score_edges=edges), code=1)
        self.assertIn({"reason": "nothing-expected", "bins": [2]}, report["problems"])


class InjectionTests(RealScores):
    def build(self):
        _, out = self.run_tool(self.files("nominal"), self.config(self.scale()))
        return checks.strict_json(out / "workspace.json")

    def expected_counts(self):
        """Strength 1.5 with the scale at +1, from the events themselves."""
        table = {**self.tables["scale_up"], "score": self.direct_scores(self.tables["scale_up"])}
        return 1.5 * np.array(base.loop_sums(table, EDGES, 1)[0]) + base.loop_sums(table, EDGES, 0)[0]

    def test_expected_counts_return_the_strength(self):
        """W4, with the likelihood written above."""
        (strength, _), thetas = fit(self.build(), self.expected_counts(), centre=1.0)
        self.assertAlmostEqual(strength, 1.5, delta=1e-3)
        self.assertAlmostEqual(thetas["scale"], 1.0, delta=1e-2)

    @unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
    def test_expected_counts_return_the_strength_in_pyhf(self):
        """W4, with pyhf."""
        import pyhf
        document, counts = self.build(), self.expected_counts()
        model = pyhf.Workspace(document).model()
        self.assertEqual(sorted(model.config.par_order), ["mu", "scale", "staterror_classifier_score"])
        centres = np.array(model.config.auxdata)
        place = {}
        for name in model.config.auxdata_order:
            place[name] = sum(model.config.param_set(n).n_parameters for n in list(place))
        centres[place["scale"]] = 1.0
        found = np.asarray(pyhf.infer.mle.fit(np.concatenate([counts, centres]), model))
        self.assertAlmostEqual(found[model.config.poi_index], 1.5, delta=1e-3)
        self.assertAlmostEqual(found[model.config.par_slice("scale")][0], 1.0, delta=1e-2)

    def test_independent_sample_returns_the_strength(self):
        """W5: counts from other events, scored by the same models. Without the source the strength is wrong."""
        rows = [r for path in self.files("other") for r in read_rows(path)]
        table = {name: np.array([float(r[name]) for r in rows]) for name in ("score", "label", "weight")}
        counts = 1.5 * np.array(base.loop_sums(table, EDGES, 1)[0]) + base.loop_sums(table, EDGES, 0)[0]
        document = self.build()
        (strength, error), _ = fit(document, counts, centre=1.0)
        self.assertLess(abs(strength - 1.5), 3 * error)
        (strength, error), _ = fit(document, counts, centre=1.0, sources=())
        self.assertGreater(abs(strength - 1.5), 3 * error)


class RefusalTests(RealScores):
    def refused(self, nominal, varied, reason, code=2):
        source = {"name": "scale", "kind": "rescored", "up": [str(p) for p in varied], "events": "same-events"}
        report, _ = self.run_tool(nominal, self.config(source, score_edges=[0.0, 0.5, 1.0]), code=code)
        self.assertIn(reason, report["error"])

    def test_another_training(self):
        run = self.train("deeper", self.tables["nominal"], hyperparameters={"max_depth": [5], "learning_rate": [0.2], "n_estimators": [40]})
        moved = self.score(run, self.tables["scale_up"], "deeper_up")
        self.refused(self.files("nominal"), [moved], "differ in model_hash")
        self.refused([self.files("nominal")[0], moved], [moved], "differ in model_hash")

    def test_calibration(self):
        rows = read_rows(self.shared / "run" / "scores.csv")
        halves = []
        for number in (0, 1):
            halves.append(self.shared / f"half{number}.csv")
            part = [r for i, r in enumerate(rows) if i % 2 == number]
            write_table(halves[-1], {name: np.array([r[name] for r in part]) for name in ("id", "label", "weight", "score")})
        scored = {}
        for method in ("temperature", "platt"):
            res = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "calibration.py"), "--fit", str(halves[0]), "--eval",
                                  str(halves[1]), "--method", method, "--id-col", "id", "--run-summary", str(self.run_file)],
                                 capture_output=True, text=True, timeout=300)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            (self.shared / f"{method}.json").write_text(res.stdout)
            scored[method] = [self.score(self.run_file, self.tables[name], f"{method}_{name}", "--calibration", self.shared / f"{method}.json")
                              for name in ("nominal", "scale_up")]
        self.refused(self.files("nominal"), scored["platt"][1:], "differ in calibration")
        self.refused(scored["platt"][:1], self.files("scale_up"), "differ in calibration")
        self.refused(scored["temperature"][:1], scored["platt"][1:], "differ in calibration")
        source = {"name": "scale", "kind": "rescored", "up": str(scored["platt"][1]), "events": "same-events"}
        edges = [0.0, 0.05, 0.1, 0.2, 1.0]  # the calibrated score follows the class ratio of the weights, here 0.09
        _, out = self.run_tool(scored["platt"][0], self.config(source, score_column="calibrated_score", score_edges=edges))
        rows = read_rows(scored["platt"][1])
        table = {"score": np.array([float(r["calibrated_score"]) for r in rows]), "label": np.array([int(r["label"]) for r in rows]),
                 "weight": np.array([float(r["weight"]) for r in rows])}
        np.testing.assert_allclose(self.templates(out, "scale", "signal")["content"], base.loop_sums(table, edges, 1)[0], rtol=1e-9)

    def test_fold_rule(self):
        average = self.score(self.run_file, self.tables["other"], "average", "--fold-rule", "average", "--reason", "independent sample")
        self.refused(self.files("other"), [average], "differ in fold_rule")
        self.refused([average], self.files("other"), "differ in fold_rule")

    def test_measured_events_are_refused(self):
        table = self.tables["other"]
        for region in ("control", "unblinded"):
            path = self.score(self.run_file, table, f"data_{region}", "--region", region, kind="data")
            self.refused([path], self.files("other"), "taken as data")
            self.refused(self.files("other"), [path], "taken as data")

    def test_changed_file(self):
        for path in self.files("scale_up"):
            for suffix in ("", ".json"):
                shutil.copy(f"{path}{suffix}", self.folder)
        moved = [self.folder / Path(p).name for p in self.files("scale_up")]
        self.run_tool(self.files("nominal"), self.config({**self.scale(up=[str(p) for p in moved])}))
        text = moved[1].read_text().splitlines()
        moved[1].write_text("\n".join(text[:-1]) + "\n")
        self.refused(self.files("nominal"), moved, "hash")


class HandOvers(RealScores):
    """What one tool knows about a map, a label or a cut reaches the tools after it (repairs of the integration review)."""
    GOOD, BIASED, FEW, OWN = "good", "biased", "few", "own"

    def rows(self):
        return [dict(r) for r in read_rows(self.shared / "run" / "scores.csv")]

    def sample(self, name, rows):
        write_table(self.folder / f"{name}.csv", {c: np.array([r[c] for r in rows]) for c in ("id", "label", "weight", "score")})
        return str(self.folder / f"{name}.csv")

    def calibrate(self, name, fit_rows, eval_rows, *more, code=0):
        """A real file of calibration.py."""
        fit_file = self.sample(f"{name}_fit", fit_rows)
        eval_file = fit_file if eval_rows is None else self.sample(f"{name}_eval", eval_rows)
        res = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "calibration.py"), "--fit", fit_file, "--eval", eval_file,
                              "--method", "platt", "--id-col", "id", "--run-summary", str(self.run_file), *more],
                             capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        path = self.folder / f"{name}.json"
        path.write_text(res.stdout)
        return path, json.loads(res.stdout)

    def maps(self):
        """Files with every kind of warning, and what each must say: {name: (path, document, phrases)}."""
        if not hasattr(self, "_maps"):
            rows = self.rows()
            first, second = ([{**r, "weight": repr(abs(float(r["weight"])))} for r in rows[k::2]] for k in (0, 1))
            other = [{**r, "weight": repr(float(r["weight"]) * (3 if r["label"] == "1" else 1))} for r in second]
            few = [r for r in first if r["label"] == "1"][:60] + [r for r in first if r["label"] == "0"][:60]
            heavy = [{**r, "weight": repr(float(r["weight"]) * (40 if r["label"] == "0" and i % 20 == 0 else 1))} for i, r in enumerate(few)]
            self._maps = {self.GOOD: (*self.calibrate("good", first, second), []),
                          self.BIASED: (*self.calibrate("biased", first, other), ["the calibrated log-odds are biased"]),
                          self.FEW: (*self.calibrate("few", heavy, second), ["the fit sample does not determine the map"]),
                          self.OWN: (*self.calibrate("own", first, None, "--allow-same-sample"), ["judged on its own fit sample"])}
        return self._maps

    def external(self, calibration, *more):
        """The warnings that inference.py gives about the same file; the external model is the model files in a row, which has their hash."""
        summary, model = checks.strict_json(self.run_file), self.folder / "models.bin"
        model.write_bytes(b"".join(Path(p).read_bytes() for p in summary["models"]))
        table = write_table(self.folder / "features.csv", {n: self.tables["nominal"][n][:500] for n in ("id", *FEATURES)})
        scores = write_table(self.folder / "external.csv", {"id": self.tables["nominal"]["id"][:50], "score": np.full(50, 0.4)})
        res = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "inference.py"), "--external-scores", str(scores), "--external-tool", "other",
                              "--model-file", str(model), "--training-features", str(table), "--input", str(table), "--calibration",
                              str(calibration), *map(str, more)], capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout[-2000:] + res.stderr[-2000:])
        return [w for w in json.loads(res.stdout)["warnings"] if w.startswith(f"{calibration}: ")]

    def scored(self, name, *more, label="synthetic", run=None):
        """(report, file) of apply_bdt.py on the nominal events."""
        events, out = write_table(self.folder / "nominal.csv", self.tables["nominal"]), self.folder / f"scored_{name}.csv"
        report = self.call("apply_bdt.py", "--run-summary", run or self.run_file, "--events", events, "--sample-kind", "simulation",
                           "--keep-columns", KEPT, "--out", out, *(("--status", label) if label else ()), *more)
        self.assertEqual(checks.scored_sample_problems(out), [])
        return report, out

    def test_every_warning_about_a_calibration_reaches_the_templates(self):
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up", "acts_on": ["background"]}
        for name, (path, document, phrases) in self.maps().items():
            with self.subTest(name):
                self.assertNotEqual(document["calibration"]["outcome"], "worse")  # the only one that was reported before
                report, out = self.scored(name, "--calibration", path)
                said = [w.removeprefix(f"{path}: ") for w in report["warnings"] if w.startswith(f"{path}: ")]
                self.assertEqual(bool(said), name != self.GOOD, report["warnings"])
                for text in [*phrases, *document["warnings"], *document["map_warnings"]]:
                    self.assertTrue(any(text in w for w in said), (text, said))
                self.assertEqual(self.external(path), [f"{path}: {w}" for w in said])  # one implementation
                self.assertEqual(checks.strict_json(f"{out}.json")["calibration_warnings"], said)
                templates, _ = self.run_tool(out, self.config(pileup, score_column="calibrated_score", score_edges=[0.0, 0.1, 1.0], outside_edges="leave-out"))
                self.assertEqual([w.removeprefix("calibration of the scores: ") for w in templates["warnings"] if w.startswith("calibration of")], said)
                raw, _ = self.run_tool(out, self.config(pileup))
                self.assertFalse([w for w in raw["warnings"] if "calibration" in w])

    def test_a_sidecar_without_a_judgement_is_named(self):
        _, out = self.scored("old", "--calibration", self.maps()[self.GOOD][0])
        side = checks.strict_json(f"{out}.json")
        del side["calibration_warnings"]
        Path(f"{out}.json").write_text(json.dumps(side))
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up", "acts_on": ["background"]}
        report, _ = self.run_tool(out, self.config(pileup, score_column="calibrated_score", score_edges=[0.0, 0.1, 1.0]))
        self.assertTrue(any("does not say how the calibration map was judged" in w for w in report["warnings"]))

    def test_the_cut_of_the_training_run_on_calibrated_templates(self):
        """score_cut is a cut on the raw score; the efficiencies are those that the training run printed."""
        _, out = self.scored("cut", "--calibration", self.maps()[self.GOOD][0])
        point = self.working_points["run"][0]
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up", "down": "weight_down"}

        def efficiencies(**changed):
            report, _ = self.run_tool(out, self.config(pileup, **changed))
            return [report["diagnostics"]["pileup"][s]["up"]["working_point_efficiency"]["nominal"] for s in ("signal", "background")], report
        expected = [point["signal_efficiency"], point["background_efficiency"]]
        found, report = efficiencies(score_column="calibrated_score", score_edges=[0.0, 0.1, 1.0], working_point=point["score_cut"])
        np.testing.assert_allclose(found, expected, atol=1e-9, rtol=0)
        self.assertTrue(any("applied to the raw column 'score'" in w for w in report["warnings"]))
        found, report = efficiencies(working_point=point["score_cut"])
        np.testing.assert_allclose(found, expected, atol=1e-9, rtol=0)
        self.assertFalse([w for w in report["warnings"] if "raw column" in w])
        # a cut that was chosen on the calibrated score, from the rows of the file
        rows = read_rows(out)
        found, report = efficiencies(score_column="calibrated_score", score_edges=[0.0, 0.1, 1.0], working_point=0.2, working_point_column="calibrated_score")
        for value, label in zip(found, ("1", "0"), strict=True):
            chosen = [r for r in rows if r["label"] == label]
            passed = sum(float(r["weight"]) for r in chosen if float(r["calibrated_score"]) >= 0.2)
            self.assertAlmostEqual(value, passed / sum(float(r["weight"]) for r in chosen), delta=1e-9)
        self.assertFalse([w for w in report["warnings"] if "raw column" in w])
        for wrong in ({"working_point": 0.2, "working_point_column": "score_top"}, {"working_point": 0.2, "working_point_column": "label"},
                      {"working_point_column": "score"},
                      {"working_point": 0.2, "working_point_column": 3}):
            self.run_tool(out, self.config(pileup, **wrong), code=2)

    # ------------------------------------------------ status labels

    def trained(self, name, *arguments):
        """A small run with these labels: (output, run summary)."""
        events = write_table(self.folder / "small.csv", {n: v[2500:3700] for n, v in self.tables["nominal"].items()})
        (self.folder / "small.json").write_text(json.dumps({**SETTINGS, "domain_events": 0, "hyperparameters": {
            "max_depth": [2], "learning_rate": [0.3], "n_estimators": [5]}}))
        out = self.call("train_bdt.py", "--data", events, "--config", self.folder / "small.json", "--negative-weights", "abs-train-signed-eval",
                        "--out-dir", self.folder / name, *arguments)
        return out, self.folder / name / "run_summary.json"

    def artifact(self, run, *more, code=0):
        res = subprocess.run([sys.executable, "-B", str(SCRIPTS / "write_ml_artifact.py"), "--run-summary", str(run), "--output-semantics", "score",
                              "--out", str(self.folder / "artifact.json"), *map(str, more)], capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, code, res.stdout + res.stderr)
        return checks.strict_json(self.folder / "artifact.json") if not code else json.loads(res.stdout)

    def test_a_label_of_the_training_reaches_every_later_output(self):
        out, run = self.trained("labelled", "--status", "synthetic")
        self.assertEqual((checks.strict_json(run)["status"], out["warnings"]), (["synthetic"], [w for w in out["warnings"] if "--status" not in w]))
        self.assertEqual(self.artifact(run)["status"], ["synthetic"])
        report, scored = self.scored("labelled", label=None, run=run)
        side = checks.strict_json(f"{scored}.json")
        self.assertEqual((side["status_label"], side["input_status_labels"], report["input_status_labels"]), ("unvalidated", ["synthetic"], ["synthetic"]))
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up"}
        templates, folder = self.run_tool(scored, self.config(pileup, score_edges=[0.0, 0.3, 1.0]))
        for found in (templates, checks.strict_json(folder / "template_summary.json")):
            self.assertEqual(found["input_status_labels"], ["synthetic", "unvalidated"])
        exported = self.call("export_bdt.py", self.folder / "labelled" / "model_fold0.json", "--to", "ubj", "--out", self.folder / "m.ubj")
        self.assertEqual((exported["input_status_labels"], exported["warnings"]), (["synthetic"], []))
        shutil.copy(self.folder / "labelled" / "model_fold0.json", self.folder / "alone.json")
        self.assertIsNone(self.call("export_bdt.py", self.folder / "alone.json", "--to", "ubj", "--out", self.folder / "n.ubj")["input_status_labels"])

    def test_a_label_that_disagrees_gives_a_warning_and_replaces_nothing(self):
        out, run = self.trained("two", "--label", "failed", "--status", "validated-in-scope")
        self.assertTrue(any("--status validated-in-scope, but --label carries failed" in w for w in out["warnings"]), out["warnings"])
        self.assertEqual(checks.strict_json(run)["status"], ["failed", "validated-in-scope"])
        report, scored = self.scored("two", label="synthetic", run=run)
        self.assertEqual(report["input_status_labels"], ["failed", "validated-in-scope"])
        for text in ("carries the label 'failed'", "--status synthetic, but the training run carries failed, validated-in-scope"):
            self.assertTrue(any(text in w for w in report["warnings"]), report["warnings"])
        pileup = {"name": "pileup", "kind": "weights", "up": "weight_up"}
        given = self.folder / "labels.json"
        given.write_text(json.dumps(self.config(pileup, score_edges=[0.0, 0.3, 1.0])))
        res = subprocess.run([sys.executable, "-B", str(SCRIPTS / "score_systematics.py"), "--nominal", str(scored), "--config", str(given),
                              "--out-dir", str(self.folder / "labels"),
                              "--status", "preliminary"], capture_output=True, text=True, timeout=300)
        found = json.loads(res.stdout)
        self.assertEqual((res.returncode, found["status_label"], found["input_status_labels"]),
                         (0, "preliminary", ["failed", "synthetic", "validated-in-scope"]), res.stdout + res.stderr)
        self.assertTrue(any("--status preliminary, but the set of scored samples carries" in w for w in found["warnings"]))

    def test_labels_that_no_artifact_can_carry_are_refused_before_the_training(self):
        for number, given in enumerate((("--label", "synthetic", "--status", "observed"), ("--label", "observed", "--status", "asimov"),
                                        ("--label", "observed", "--label", "synthetic"))):
            folder = self.folder / f"refused{number}"
            res = subprocess.run([sys.executable, "-B", str(SCRIPTS / "train_bdt.py"), "--data", str(self.folder / "absent.csv"), "--config",
                                  str(self.folder / "absent.json"), "--negative-weights", "reject", "--out-dir", str(folder), *given],
                                 capture_output=True, text=True, timeout=300)
            found = json.loads(res.stdout)     # the files do not exist: nothing was read before the refusal
            self.assertEqual((res.returncode, found["status"]), (2, "rejected"), res.stdout + res.stderr)
            self.assertIn("'observed' cannot stand beside", found["error"])
            self.assertFalse(folder.exists())
        _, run = self.trained("data", "--label", "preliminary", "--status", "observed")     # a pair that is allowed
        self.assertEqual(checks.strict_json(run)["status"], ["preliminary", "observed"])
        found = self.artifact(run)         # the contract wants an input artifact for observed; the notes keep the fact
        self.assertEqual(found["status"], ["preliminary"])
        self.assertIn("The training run carries the status label 'observed'", found["extension"]["notes"])
        self.artifact(run, "--status", "observed", code=1)      # claimed by the user: refused by the contract, as before
        _, run = self.trained("only", "--status", "observed")
        self.assertIn("'observed' only", self.artifact(run, code=2)["error"])
        self.assertEqual(self.artifact(run, "--status", "unvalidated")["status"], ["unvalidated"])

    def test_labels_and_warnings_of_the_calibration(self):
        _, run = self.trained("quiet")
        self.assertNotIn("status", checks.strict_json(run))
        self.assertIn("no status label", self.artifact(run, code=2)["error"])
        path, document = self.calibrate("labelled_map", *[self.rows()[k::2] for k in (0, 1)], "--status", "preliminary")
        self.assertEqual((document["status_label"], document["input_status_labels"]), ("preliminary", ["synthetic"]))
        self.assertTrue(any("--status preliminary, but the training run carries synthetic" in w for w in document["warnings"]))
        report, _ = self.scored("both", "--calibration", path, label=None)
        self.assertEqual(report["input_status_labels"], ["synthetic", "preliminary"])
        few, document, phrases = self.maps()[self.FEW]
        found = self.artifact(self.run_file, "--calibration", few)
        self.assertTrue(any(phrases[0] in w for w in found["extension"]["calibration"]["warnings"]))
        self.assertEqual(found["status"], ["synthetic"])  # the default label of calibration.py says nothing
        self.assertEqual(self.artifact(self.run_file, "--calibration", path)["status"], ["synthetic", "preliminary"])
        self.external(few, "--status", "asimov", "--run-summary-out", self.folder / "external.json", "--labels", "0,1", "--grouping-key", "id")
        self.assertEqual(checks.strict_json(self.folder / "external.json")["status"], ["asimov"])
        path, _ = self.calibrate("validated", *[self.rows()[k::2] for k in (0, 1)], "--status", "validated-in-scope")
        self.assertEqual(self.artifact(self.run_file, "--calibration", path)["status"], ["synthetic"])     # it is no validation of the model
        path, _ = self.calibrate("control", *[self.rows()[k::2] for k in (0, 1)], "--status", "observed")
        found = self.artifact(self.run_file, "--calibration", path)  # simulation in the training, data in the calibration
        self.assertEqual(found["status"], ["synthetic"])
        self.assertIn("The calibration carries the status label 'observed'", found["extension"]["notes"])


if __name__ == "__main__":
    unittest.main()
