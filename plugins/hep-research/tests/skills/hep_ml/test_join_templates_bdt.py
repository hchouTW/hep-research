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


if __name__ == "__main__":
    unittest.main()
