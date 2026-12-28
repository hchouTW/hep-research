"""Lane E: score_systematics.py. Oracles: plain loops over hand-made tables, the normal integral for a shifted Gaussian
feature, event bootstraps, pyhf for the workspace and syst_templates.py for the shape-limit input. All inputs are
SYNTHETIC."""
import contextlib
import csv
import hashlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
from core.stats import _caps  # noqa: E402,F401  (the plugin root is importable)
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402
import score_systematics as tool  # noqa: E402
try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None

SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "score_systematics.py"
SYST_TEMPLATES = ROOT / "skills" / "hep-statistics" / "scripts" / "syst_templates.py"
HASHES = {"model_hash": "sha256:" + "a1" * 32, "calibration": None,
          "fold_rule": {"rule": "own-fold", "k": 2, "method": "event number mod 2", "salt": None, "reason": None}}
REPLICAS = 500


def write_sample(path, columns, **changed):
    """A scored sample as I3 defines it. columns: id, score and kept columns; an empty score is a missing one."""
    rows = len(columns["id"])
    kept = [c for c in columns if c not in ("id", "score", "out_of_domain")]
    table = {"id": columns["id"], "fold": [0] * rows, "score": columns["score"],
             "out_of_domain": columns.get("out_of_domain", [0] * rows), **{c: columns[c] for c in kept}}
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(table)
        writer.writerows(zip(*(v.tolist() if hasattr(v, "tolist") else v for v in table.values())))
    flags = [str(v) for v in table["out_of_domain"]]
    side = {"format": "hep-ml-scored-sample/1",
            "scores_sha256": "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest(), "rows": rows,
            "score_columns": ["score"], "calibrated_score_columns": [], "kept_columns": kept, "score_kind": "probability",
            **HASHES, "sample_kind": "simulation", "region": None,
            "domain": {"checked": rows, "out_of_domain": flags.count("1"), "not_checked": 0},
            "status_label": "synthetic", **changed}
    Path(f"{path}.json").write_text(json.dumps(side))
    return path


def configuration(variations, **changed):
    return {"score_column": "score", "score_edges": [0.0, 0.5, 1.0], "label_column": "label", "weight_column": "weight",
            "samples": [{"name": "signal", "kind": "signal", "labels": ["1"]},
                        {"name": "background", "kind": "background", "labels": ["0"]}],
            "variations": variations, **changed}


def rescored(name, up, down=None, events="same-events", **more):
    return {"name": name, "kind": "rescored", "up": str(up), **({"down": str(down)} if down else {}), "events": events, **more}


class Workdir(unittest.TestCase):
    def setUp(self):
        if np is None:
            self.skipTest("numpy not installed")
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)
        self.runs = 0

    def run_tool(self, nominal, config, code=0, label="synthetic"):
        """main() in this process; returns the report and the output folder."""
        self.runs += 1
        given, out = self.folder / f"config{self.runs}.json", self.folder / f"templates{self.runs}"
        given.write_text(config if isinstance(config, str) else json.dumps(config))
        files = [nominal] if isinstance(nominal, (str, Path)) else nominal
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            found = tool.main(["--nominal", *map(str, files), "--config", str(given), "--out-dir", str(out), "--status", label])
        report = json.loads(printed.getvalue())
        self.assertEqual(found, code, report)
        self.assertEqual(report["status_label"], label)
        if code:
            self.assertFalse(out.exists(), "a refused run wrote something")
        return report, out

    def summary(self, out):
        return checks.strict_json(out / "template_summary.json")

    def templates(self, out, source, sample, side="up"):
        entry = next(v for v in self.summary(out)["variations"] if v["name"] == source)
        return {k: np.array(v) for k, v in entry["templates"][sample][side].items()}


def event_table(rng, signal=300, background=900, negative=0.1):
    """Two classes with signed, non-integer weights, scores in (0, 1), two weight variations and a second observable."""
    label = np.array([1] * signal + [0] * background)
    total = len(label)
    score = np.where(label == 1, rng.beta(4, 2, total), rng.beta(2, 4, total))
    weight = rng.uniform(0.3, 1.7, total) * np.where(rng.random(total) < negative, -1, 1)
    return {"id": np.array([f"{i % 7}-{9007199254740993 + i}" for i in range(total)]), "score": score, "label": label,
            "weight": weight, "weight_up": weight * (1 + 0.2 * score), "weight_down": weight * (1 - 0.15 * score),
            "mass": rng.uniform(80, 100, total)}


def moved(table, rng, width=0.05, offset=0.03, keep=1.0):
    """The same events with changed scores; a fraction 1 - keep is lost."""
    chosen = rng.random(len(table["id"])) < keep
    varied = {k: np.asarray(v)[chosen] for k, v in table.items()}
    varied["score"] = np.clip(varied["score"] + rng.normal(offset, width, chosen.sum()), 0.001, 0.999)
    return varied


def loop_sums(table, edges, label, weight="weight"):
    """Contents and sums of squares per bin, one row at a time."""
    content, squares = [0.0] * (len(edges) - 1), [0.0] * (len(edges) - 1)
    for s, y, w in zip(table["score"].tolist(), table["label"].tolist(), table[weight].tolist()):
        for b in range(len(edges) - 1):
            if y == label and (edges[b] <= s < edges[b + 1] or (b == len(edges) - 2 and s == edges[-1])):
                content[b] += w
                squares[b] += w * w
    return content, squares


class HandMadeTests(Workdir):
    """H1: five events, every number worked out by hand."""
    NOMINAL = {"id": ["a", "b", "c", "d", "e", "s"], "score": [0.2, 0.4, 0.7, 0.8, 0.9, 0.9], "label": [0] * 5 + [1],
               "weight": [2.0, 1.0, 3.0, -0.5, 1.5, 1.0]}
    # a stays with another weight; b moves up; c disappears; d moves down (negative weight); e stays; f appears
    VARIED = {"id": ["f", "e", "d", "b", "a", "s"], "score": [0.6, 0.9, 0.3, 0.5, 0.2, 1.0], "label": [0] * 5 + [1],
              "weight": [0.25, 1.5, -0.5, 1.0, 2.5, 1.0]}

    def run_pair(self, events="same-events", **changed):
        nominal = write_sample(self.folder / "nominal.csv", self.NOMINAL)
        varied = write_sample(self.folder / "scale_up.csv", self.VARIED)
        self.assertEqual(checks.template_set_problems([nominal, varied]), [])
        return self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv", events=events)], **changed))

    def test_shared_events(self):
        report, out = self.run_pair(working_point=0.75)
        found = self.templates(out, "scale", "background")
        self.assertEqual(found["content"].tolist(), [2.0, 2.75])
        self.assertEqual(found["shift"].tolist(), [-1.0, -1.25])
        # low bin: a +0.5, b -1, d -0.5; high bin: b +1, c -3, d +0.5, f +0.25
        np.testing.assert_allclose(found["error"] ** 2, [0.25 + 1 + 0.25, 1 + 9 + 0.25 + 0.0625], rtol=1e-14)
        shown = report["diagnostics"]["scale"]["background"]["up"]
        self.assertEqual(shown["events"], {"in_both": 4, "changed_bin": 2, "only_nominal": 1, "only_varied": 1})
        self.assertAlmostEqual(shown["yield_change"]["absolute"], -2.25, delta=1e-14)
        self.assertAlmostEqual(shown["yield_change"]["error"] ** 2, 0.25 + 9 + 0.0625, delta=1e-12)
        self.assertAlmostEqual(shown["yield_change"]["relative"], -2.25 / 7, delta=1e-14)
        efficiency = shown["working_point_efficiency"]
        self.assertAlmostEqual(efficiency["nominal"], 1.0 / 7.0, delta=1e-14)
        self.assertAlmostEqual(efficiency["varied"], 1.5 / 4.75, delta=1e-14)

    def test_independent_events(self):
        """The same two tables, declared as two productions: both sums of squares."""
        _, out = self.run_pair(events="independent")
        found = self.templates(out, "scale", "background")
        self.assertEqual(found["shift"].tolist(), [-1.0, -1.25])
        np.testing.assert_allclose(found["error"] ** 2, [4 + 1 + 6.25 + 0.25, 9 + 0.25 + 2.25 + 0.0625 + 2.25 + 1], rtol=1e-14)

    def test_signal_without_change(self):
        """The signal event stays in its bin: no modifier of the source in the signal, zero error, not smoothable."""
        _, out = self.run_pair()
        workspace = checks.strict_json(out / "workspace.json")
        signal, background = workspace["channels"][0]["samples"]
        self.assertEqual([m["name"] for m in signal["modifiers"]], ["mu", "staterror_classifier_score"])
        self.assertEqual([m["name"] for m in background["modifiers"]], ["scale", "staterror_classifier_score"])
        self.assertEqual(background["modifiers"][0]["data"], {"hi_data": [2.0, 2.75], "lo_data": background["data"]})
        self.assertTrue(self.summary(out)["variations"][0]["two_point"])

    def test_same_id_in_two_samples(self):
        """Signal and background files may use the same numbers: matching is by sample and id."""
        signal = write_sample(self.folder / "signal.csv", {"id": ["1", "2"], "score": [0.9, 0.3], "label": [1, 1], "weight": [1.0, 1.0]})
        background = write_sample(self.folder / "background.csv", {"id": ["1", "2"], "score": [0.2, 0.6], "label": [0, 0], "weight": [4.0, 5.0]})
        varied = write_sample(self.folder / "background_up.csv", {"id": ["2", "1"], "score": [0.6, 0.6], "label": [0, 0], "weight": [5.0, 4.0]})
        write_sample(self.folder / "signal_up.csv", {"id": ["1", "2"], "score": [0.9, 0.8], "label": [1, 1], "weight": [1.0, 1.0]})
        source = {**rescored("scale", ""), "up": ["signal_up.csv", varied.name]}
        _, out = self.run_tool([signal, background], configuration([source]))
        found = self.templates(out, "scale", "signal")
        self.assertEqual((found["shift"].tolist(), found["error"].tolist()), ([-1.0, 1.0], [1.0, 1.0]))
        found = self.templates(out, "scale", "background")
        self.assertEqual((found["shift"].tolist(), found["error"].tolist()), ([-4.0, 4.0], [4.0, 4.0]))

    def test_groups_by_hand(self):
        """Two rows of one collision change together: (1 + 1)^2 and not 1^2 + 1^2."""
        table = {"id": ["1", "2", "3", "4", "5"], "score": [0.2, 0.3, 0.2, 0.8, 0.8], "label": [0, 0, 0, 0, 1],
                 "weight": [1.0] * 5, "collision": ["x", "x", "y", "y", "z"], "weight_up": [2.0, 2.0, 2.0, 2.0, 1.0]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        source = {"name": "pileup", "kind": "weights", "up": "weight_up"}
        report, out = self.run_tool(nominal, configuration([source], group_column="collision"))
        np.testing.assert_allclose(self.templates(out, "pileup", "background")["error"] ** 2, [5.0, 1.0], rtol=1e-14)
        change = report["diagnostics"]["pileup"]["background"]["up"]["yield_change"]
        self.assertAlmostEqual(change["error"] ** 2, 8.0, delta=1e-12)
        self.assertFalse(any("more than one sample" in w for w in report["warnings"]))
        nominal_error = self.summary(out)["nominal"]["background"]["mc_error"]
        np.testing.assert_allclose(np.square(nominal_error), [5.0, 1.0], rtol=1e-14)

    def test_group_across_samples(self):
        """staterror adds signal and background in quadrature; a collision with rows in both is reported."""
        table = {"id": ["1", "2", "3"], "score": [0.2, 0.8, 0.8], "label": [0, 0, 1], "weight": [1.0] * 3, "collision": ["x", "y", "y"]}
        report, _ = self.run_tool(write_sample(self.folder / "nominal.csv", table), configuration([], group_column="collision"))
        self.assertTrue(any(w.startswith("1 group(s) have rows in more than one sample") for w in report["warnings"]))

    def test_second_observable(self):
        """Bins in score times mass, score first; the upper edges belong to the last bins."""
        table = {"id": list("abcde"), "score": [0.1, 0.1, 0.5, 1.0, 0.6], "label": [0, 0, 0, 0, 1],
                 "weight": [1.0, 2.0, 4.0, 8.0, 1.0], "mass": [80, 90, 89.9, 100, 85]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        _, out = self.run_tool(nominal, configuration([], second_observable={"column": "mass", "edges": [80, 90, 100]}))
        summary = self.summary(out)
        self.assertEqual(summary["nominal"]["background"]["content"], [1.0, 2.0, 4.0, 8.0])
        self.assertEqual(summary["bins"][1], {"score": [0.0, 0.5], "mass": [90.0, 100.0]})


class ClosedFormTests(Workdir):
    """C1 to C4: x ~ N(0, 1), score = 0.1 x + 0.5 clipped by nothing (edges reach 6 sigma), shift of x by 0.2."""
    CUTS = [-6.0, -1.5, -0.5, 0.0, 0.7, 1.4, 6.0]
    SHIFT = 0.2

    @staticmethod
    def integral(a, b):
        return 0.5 * (math.erf(b / math.sqrt(2)) - math.erf(a / math.sqrt(2)))

    def expected(self, events, cuts=CUTS):
        """(nominal, varied, movers) per bin. Varied x + shift is in [a, b) for x in [a - shift, b - shift); an event
        changes the content of the bin when it is in exactly one of the two intervals."""
        rows = []
        for a, b in zip(cuts, cuts[1:]):
            both = self.integral(a, b - self.SHIFT)
            before, after = self.integral(a, b), self.integral(a - self.SHIFT, b - self.SHIFT)
            rows.append((before, after, before + after - 2 * both))
        return events * np.array(rows).T

    @staticmethod
    def edges(cuts=CUTS):
        return [0.1 * c + 0.5 for c in cuts]

    def table(self, x, first=0):
        total = len(x)
        return {"id": np.arange(first, first + total), "score": 0.1 * x + 0.5, "label": np.zeros(total, dtype=int),
                "weight": np.ones(total)}

    def test_contents_and_errors(self):
        x = np.random.default_rng(20261228).normal(size=200_000)
        nominal = write_sample(self.folder / "background.csv", self.table(x))
        write_sample(self.folder / "scale_up.csv", self.table(x + self.SHIFT))
        signal = write_sample(self.folder / "signal.csv", {"id": ["1"], "score": [0.6], "label": [1], "weight": [1.0]})
        config = configuration([rescored("scale", "scale_up.csv", acts_on=["background"])], score_edges=self.edges())
        _, out = self.run_tool([signal, nominal], config)
        found = self.templates(out, "scale", "background")
        before = self.summary(out)["nominal"]["background"]
        first, second, movers = self.expected(len(x))
        self.assertLess(np.abs((np.array(before["content"]) - first) / before["mc_error"]).max(), 5)
        self.assertLess(np.abs((found["content"] - second) / np.sqrt(second)).max(), 5)
        many = movers > 2000
        self.assertGreaterEqual(many.sum(), 5)
        self.assertLess(np.abs(found["error"][many] / np.sqrt(movers[many]) - 1).max(), 0.05)

    def pulls(self, independent, declared, cuts=CUTS):
        """(shift - expected shift) / error over 400 toys and all bins, with the functions of the tool."""
        rng, bins, all_pulls = np.random.default_rng(7), len(cuts) - 1, []
        first, second, _ = self.expected(2000, cuts)
        config = {**tool.DEFAULTS, "score_edges": self.edges(cuts)}
        reader = tool.SampleReader(config, [])
        for _ in range(400):
            count = rng.poisson(2000)
            x = rng.normal(size=count)
            z = rng.normal(size=rng.poisson(2000)) if independent else x
            sides = []
            for values in (x, z + self.SHIFT):
                table = self.table(values)
                table.update(id=table["id"].astype(str), sample=np.zeros(len(values), dtype=int), all_ids=None)
                table["bin"] = reader.bins_of(table)
                sides.append(table)
            pairs = tool.pair_events(*sides, declared == "same-events", "toy")
            shift, error = tool.bin_shift(pairs, np.ones(len(pairs["sample"]), dtype=bool), bins)
            all_pulls.append((shift - (second - first)) / error)
        return float(np.sqrt(np.mean(np.square(all_pulls))))

    def test_pulls_shared(self):
        self.assertTrue(0.90 < self.pulls(False, "same-events") < 1.10)

    def test_pulls_independent(self):
        self.assertTrue(0.90 < self.pulls(True, "independent") < 1.10)
        # control: equal ids of two productions taken for shared events. Two wide bins, because the error is too small by
        # 1 / sqrt(1 - p) for a bin that holds a fraction p of the events
        halves = [-6.0, 0.0, 6.0]
        self.assertTrue(0.90 < self.pulls(True, "independent", halves) < 1.10)
        self.assertGreater(self.pulls(True, "same-events", halves), 1.10)


class BootstrapTests(Workdir):
    EDGES = [0.0, 0.25, 0.5, 0.75, 1.0]

    @staticmethod
    def one_hot(table, edges, label):
        """Weight of every row in every bin (rows x bins)."""
        place = np.digitize(table["score"], edges[1:-1])
        return np.where(table["label"] == label, table["weight"], 0.0)[:, None] * (place[:, None] == np.arange(len(edges) - 1))

    def test_shared_events(self):
        """B1: same events, signed weights. The formula for two independent samples fails the same comparison."""
        rng = np.random.default_rng(11)
        table = event_table(rng, 4000, 8000)
        varied = moved(table, rng)
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "scale_up.csv", varied)
        _, out = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")], score_edges=self.EDGES))
        times = np.random.default_rng(12).poisson(1.0, (REPLICAS, len(table["id"])))
        for name, label in (("signal", 1), ("background", 0)):
            before, after = self.one_hot(table, self.EDGES, label), self.one_hot(varied, self.EDGES, label)
            spread = (times @ (after - before)).std(axis=0, ddof=1)
            self.assertLess(np.abs(self.templates(out, "scale", name)["error"] / spread - 1).max(), 0.10)
            independent = np.sqrt((before ** 2).sum(axis=0) + (after ** 2).sum(axis=0))
            self.assertGreater(np.abs(independent / spread - 1).min(), 0.10)

    def test_groups(self):
        """B2: collisions with 1 to 4 rows whose scores and weights go together."""
        rng = np.random.default_rng(13)
        rows = rng.integers(1, 5, 3000)
        collision = np.repeat(np.arange(3000), rows)
        total = len(collision)
        table = {"id": np.arange(total), "score": np.clip(rng.beta(2, 2, 3000)[collision] + rng.normal(0, 0.03, total), 0.001, 0.999),
                 "label": (np.arange(total) % 50 == 0).astype(int), "weight": np.where(rng.random(3000) < 0.1, -1.0, 1.0)[collision],
                 "collision": collision}
        varied = {**table, "score": np.clip(table["score"] + 0.05, 0.001, 0.999)}
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "scale_up.csv", varied)
        source = [rescored("scale", "scale_up.csv", acts_on=["background"])]
        change = self.one_hot(varied, self.EDGES, 0) - self.one_hot(table, self.EDGES, 0)
        times = np.random.default_rng(14).poisson(1.0, (REPLICAS, 3000))[:, collision]
        spread = (times @ change).std(axis=0, ddof=1)
        ratios = []
        for column in ("collision", None):
            _, out = self.run_tool(nominal, configuration(source, score_edges=self.EDGES, group_column=column))
            ratios.append(np.abs(self.templates(out, "scale", "background")["error"] / spread - 1).max())
        self.assertLess(ratios[0], 0.10)
        self.assertGreater(ratios[1], 0.10)

    def test_working_point_efficiency(self):
        """E1: the efficiency is a ratio; its replicas are ratios as well."""
        rng = np.random.default_rng(15)
        table = event_table(rng, 6000, 6000)
        varied = moved(table, rng, keep=0.95)
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "scale_up.csv", varied)
        report, _ = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")], working_point=0.6))
        found = report["diagnostics"]["scale"]["signal"]["up"]["working_point_efficiency"]
        there = np.isin(table["id"], varied["id"])
        w0, w1 = np.where(table["label"] == 1, table["weight"], 0.0), np.zeros(len(there))
        w1[there] = np.where(varied["label"] == 1, varied["weight"], 0.0)
        p0, p1 = table["score"] >= 0.6, np.zeros(len(there), dtype=bool)
        p1[there] = varied["score"] >= 0.6

        def change(times):
            return times @ (w1 * p1) / (times @ w1) - times @ (w0 * p0) / (times @ w0)
        self.assertAlmostEqual(found["change"], float(change(np.ones(len(there)))), delta=1e-12)
        spread = change(np.random.default_rng(16).poisson(1.0, (REPLICAS, len(there)))).std(ddof=1)
        self.assertLess(abs(found["error"] / spread - 1), 0.10)

    def test_working_point_efficiency_independent(self):
        """E1 for two productions, where the fluctuation of the denominator matters."""
        rng = np.random.default_rng(17)
        tables = [event_table(rng, 4000, 500) for _ in range(2)]
        nominal, _ = (write_sample(self.folder / f"production{i}.csv", t) for i, t in enumerate(tables))
        source = rescored("tune", "production1.csv", events="independent")
        report, _ = self.run_tool(nominal, configuration([source], working_point=0.5))
        found = report["diagnostics"]["tune"]["signal"]["up"]["working_point_efficiency"]
        replicas = []
        for table in tables:
            weight = np.where(table["label"] == 1, table["weight"], 0.0)
            times = rng.poisson(1.0, (REPLICAS, len(weight)))
            replicas.append(times @ (weight * (table["score"] >= 0.5)) / (times @ weight))
        self.assertLess(abs(found["error"] / (replicas[1] - replicas[0]).std(ddof=1) - 1), 0.10)


class WorkspaceTests(Workdir):
    EDGES = [0.0, 0.3, 0.6, 1.0]

    def build(self):
        """scale: rescored, two-sided, both samples; pileup: weights, two-sided, background; tune: one-sided, signal."""
        rng = np.random.default_rng(21)
        self.tables = {"nominal": event_table(rng)}
        for name, offset in (("scale_up", 0.04), ("scale_down", -0.04), ("tune", 0.05)):
            self.tables[name] = moved(self.tables["nominal"], rng, offset=offset, keep=0.97)
        paths = {name: write_sample(self.folder / f"{name}.csv", table) for name, table in self.tables.items()}
        self.assertEqual(checks.template_set_problems(list(paths.values())), [])
        variations = [rescored("scale", "scale_up.csv", "scale_down.csv"),
                      {"name": "pileup", "kind": "weights", "up": "weight_up", "down": "weight_down", "acts_on": ["background"]},
                      rescored("tune", "tune.csv", acts_on=["signal"])]
        return self.run_tool(paths["nominal"], configuration(variations, score_edges=self.EDGES))

    def test_shape_input_is_refused_for_a_shared_source(self):
        report, out = self.build()
        self.assertFalse((out / "shape_limit_input.json").exists())
        self.assertFalse(report["shape_limit_input"]["written"])
        self.assertIn("scale moves signal and background", report["shape_limit_input"]["reasons"][0])

    @unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
    def test_pyhf_expectations(self):
        """W1, W2, W4: the model of pyhf gives the sums of a plain loop at every template point."""
        import pyhf
        _, out = self.build()
        document = checks.strict_json(out / "workspace.json")
        workspace = pyhf.Workspace(document)   # validates against the schema
        model = workspace.model()
        order = model.config.par_order
        self.assertEqual(sorted(order), ["mu", "pileup", "scale", "staterror_classifier_score", "tune"])
        self.assertEqual(model.config.npars, 1 + 3 + 3)
        self.assertEqual(model.config.poi_name, "mu")

        def expected(**values):
            point = model.config.suggested_init()
            for name, value in values.items():
                point[model.config.par_slice(name)] = [value]
            return np.asarray(model.expected_actualdata(point))

        def total(signal="nominal", background="nominal", weight="weight"):
            return np.add(loop_sums(self.tables[signal], self.EDGES, 1)[0],
                          loop_sums(self.tables[background], self.EDGES, 0, weight)[0])
        cases = [(expected(), total()), (expected(scale=1.0), total("scale_up", "scale_up")),
                 (expected(scale=-1.0), total("scale_down", "scale_down")), (expected(pileup=1.0), total(weight="weight_up")),
                 (expected(pileup=-1.0), total(weight="weight_down")), (expected(tune=1.0), total("tune")),
                 (expected(tune=-1.0), total()), (np.array(workspace.data(model, include_auxdata=False)), total())]
        for found, wanted in cases:
            np.testing.assert_allclose(found, wanted, rtol=1e-9)
        squares = np.add(loop_sums(self.tables["nominal"], self.EDGES, 1)[1], loop_sums(self.tables["nominal"], self.EDGES, 0)[1])
        widths = model.config.param_set("staterror_classifier_score").sigmas
        np.testing.assert_allclose(widths, np.sqrt(squares) / total(), rtol=1e-9)

    @unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
    def test_injected_strength(self):
        """W3: the fit returns the strength of the Asimov data."""
        import pyhf
        _, out = self.build()
        workspace = pyhf.Workspace(checks.strict_json(out / "workspace.json"))
        model = workspace.model()
        point = model.config.suggested_init()
        point[model.config.poi_index] = 1.7
        for wanted, observed in ((1.0, workspace.data(model)), (1.7, model.expected_data(point))):
            fitted = pyhf.infer.mle.fit(observed, model)
            self.assertAlmostEqual(float(fitted[model.config.poi_index]), wanted, delta=1e-3)


class ShapeInputTests(Workdir):
    EDGES = [0.0, 0.2, 0.35, 0.5, 0.65, 1.0]

    def syst_templates(self, *arguments):
        res = subprocess.run([sys.executable, "-B", str(SYST_TEMPLATES), *map(str, arguments)], capture_output=True,
                             text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout[-1500:] + res.stderr[-500:])
        return json.loads(res.stdout)

    def tables(self):
        rng = np.random.default_rng(31)
        table = event_table(rng, 2000, 6000)
        write_sample(self.folder / "scale_up.csv", moved(table, rng, 0.01, 0.01))
        write_sample(self.folder / "scale_down.csv", moved(table, rng, 0.01, -0.01))
        return write_sample(self.folder / "nominal.csv", table)

    def test_two_sided(self):
        """L1: non-integer yields, errors above zero."""
        source = rescored("scale", "scale_up.csv", "scale_down.csv", acts_on=["background"])
        report, out = self.run_tool(self.tables(), configuration([source], score_edges=self.EDGES))
        self.assertTrue(report["shape_limit_input"]["written"])
        given = out / "shape_limit_input.json"
        document, summary = checks.strict_json(given), self.summary(out)
        exact = summary["observations"]["exact_expectation"]
        self.assertTrue(all(abs(v - round(v)) > 1e-6 for v in exact))
        self.assertEqual([b["n"] for b in document["bins"]], [round(v) for v in exact])
        self.assertEqual(summary["observations"]["kind"], "asimov")
        self.assertEqual(summary["variations"][0]["smoothing"]["background"]["smoothable"], True)
        self.syst_templates("positivity", "--input", given)
        self.syst_templates("smooth", "--input", given, "--nuisance", "scale", "--method", "poly", "--degree", "2")
        self.syst_templates("prune", "--input", given, "--impact-threshold", "0.01")

    def test_two_point(self):
        """L2: mirror-up, then the down_err named in the summary, then smooth."""
        source = rescored("tune", "scale_up.csv", acts_on=["background"])
        _, out = self.run_tool(self.tables(), configuration([source], score_edges=self.EDGES))
        given = out / "shape_limit_input.json"
        entry = checks.strict_json(given)["nuisances"][0]
        self.assertEqual(entry["down"], [b["b"] for b in checks.strict_json(given)["bins"]])
        self.assertTrue(entry["two_point"])
        declared = self.folder / "applicability.json"
        declared.write_text(json.dumps({"declarations": [{"name": "symmetric-effect", "justification": "the toy shifts both ways alike"}]}))
        mirrored = self.syst_templates("symmetrize", "--input", given, "--nuisance", "tune", "--method", "mirror-up",
                                       "--applicability", declared)["shape_input"]
        note = self.summary(out)["variations"][0]["smoothing"]["background"]
        self.assertEqual(note["set_after_mirror_up"]["down_err"], entry["up_err"])
        mirrored["nuisances"][0].update(note["set_after_mirror_up"])
        given = self.folder / "mirrored.json"
        given.write_text(json.dumps(mirrored))
        self.syst_templates("smooth", "--input", given, "--nuisance", "tune", "--method", "poly", "--degree", "2")

    def limits(self, weights, scores=None, edges=(0.0, 0.5, 1.0), variations=()):
        """One signal event per bin and background with the given weights; returns the reasons."""
        edges = list(edges)
        centres = [(a + b) / 2 for a, b in zip(edges, edges[1:])]
        scores = scores or centres
        table = {"id": range(len(scores) + len(centres)), "score": [*scores, *centres],
                 "label": [0] * len(scores) + [1] * len(centres), "weight": [*weights, *([1.0] * len(centres))]}
        table.update({f"w{i}": [w * (1.1 if y == 0 else 1.0) for w, y in zip(table["weight"], table["label"])] for i in variations})
        nominal = write_sample(self.folder / f"nominal{self.runs}.csv", table)
        sources = [{"name": f"source{i}", "kind": "weights", "up": f"w{i}"} for i in variations]
        report, out = self.run_tool(nominal, configuration(sources, score_edges=edges))
        self.assertTrue((out / "workspace.json").exists())
        written = report["shape_limit_input"]
        self.assertEqual(written["written"], (out / "shape_limit_input.json").exists())
        self.assertEqual(written["written"], not written["reasons"])
        return " ".join(written["reasons"])

    def test_limits(self):
        """L3: each limit alone, and the largest case below it."""
        self.assertEqual(self.limits([5.0, 5.0], variations=range(8)), "")
        self.assertIn("nuisances: 9", self.limits([5.0, 5.0], variations=range(9)))
        fine = [i / 100 for i in range(101)]
        self.assertEqual(self.limits([5.0] * 100, edges=fine), "")
        self.assertIn("bins: 101", self.limits([5.0] * 101, edges=[i / 101 for i in range(102)]))
        many, places = [100.0] * 100 + [5.0], [0.25] * 100 + [0.75]
        self.assertIn("mc_stat per bin", self.limits(many, places))
        self.assertEqual(self.limits([50.0] * 200 + [5.0], [0.25] * 200 + [0.75], variations=()).count("background per bin"), 0)
        self.assertIn("background per bin", self.limits([50.0] * 201 + [5.0], [0.25] * 201 + [0.75]))

    def test_total_count(self):
        table = {"id": range(4), "score": [0.2, 0.8, 0.2, 0.8], "label": [0, 0, 1, 1], "weight": [50.0, 50.0, 6e5, 6e5]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        report, _ = self.run_tool(nominal, configuration([]))
        self.assertIn("total count", " ".join(report["shape_limit_input"]["reasons"]))

    def test_not_smoothable(self):
        """A bin that nothing enters or leaves has a zero error; no floor is invented."""
        table = {"id": range(4), "score": [0.2, 0.4, 0.8, 0.8], "label": [0, 0, 0, 1], "weight": [1.0] * 4,
                 "up": [1.2, 1.0, 1.0, 1.0]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        _, out = self.run_tool(nominal, configuration([{"name": "trigger", "kind": "weights", "up": "up"}]))
        note = self.summary(out)["variations"][0]["smoothing"]["background"]
        self.assertEqual((note["mark"], note["bins_without_difference_error"]), ("not-smoothable", [1]))
        self.assertEqual(checks.strict_json(out / "shape_limit_input.json")["nuisances"][0]["up_err"][1], 0.0)


class RefusalTests(Workdir):
    TABLE = {"id": ["1", "2", "3", "4"], "score": [0.2, 0.8, 0.3, 0.9], "label": [0, 0, 1, 1], "weight": [2.0, 3.0, 1.0, 1.5]}

    def pair(self, varied=None, **changed):
        nominal = write_sample(self.folder / "nominal.csv", self.TABLE)
        write_sample(self.folder / "scale_up.csv", varied or self.TABLE, **changed)
        return nominal

    def test_other_model_calibration_or_fold_rule(self):
        """R1. The configuration uses the raw score, and the calibration still has to agree."""
        calibration = {"calibration": {"sha256": "sha256:" + "c3" * 32, "method": "temperature"}}
        cases = {"model_hash": {"model_hash": "sha256:" + "b2" * 32}, "calibration": calibration,
                 "fold_rule": {"fold_rule": {**HASHES["fold_rule"], "rule": "average", "reason": "independent sample"}}}
        for key, changed in cases.items():
            with self.subTest(key):
                report, _ = self.run_tool(self.pair(**changed), configuration([rescored("scale", "scale_up.csv")]), code=2)
                self.assertIn(key, report["error"])

    def test_absent_and_null_fallback(self):
        """fold_rule.fallback may be null or absent; both say that there is none, for the shared check and for the tool."""
        nominal = self.pair(fold_rule={**HASHES["fold_rule"], "fallback": None})
        paths = [nominal, self.folder / "scale_up.csv"]
        self.assertEqual(checks.template_set_problems(paths), [])
        self.assertEqual(checks.template_set_problems(paths[::-1]), [])
        self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")]))
        self.pair(fold_rule={**HASHES["fold_rule"], "salt": "other"})
        self.assertIn("fold_rule", " ".join(checks.template_set_problems(paths)))

    def test_input_files(self):
        good = configuration([rescored("scale", "scale_up.csv")])
        nominal = self.pair()
        self.run_tool(nominal, good)
        (self.folder / "scale_up.csv").write_text((self.folder / "scale_up.csv").read_text().replace("0.8", "0.7"))
        self.assertIn("hash", self.run_tool(nominal, good, code=2)[0]["error"])
        report, _ = self.run_tool(self.pair(sample_kind="data", region="control"), good, code=2)
        self.assertIn("data", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "label": [0, 1, 1, 1]}), good, code=2)
        self.assertIn("another label", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "label": [0, 0, 1, 7]}), good, code=2)
        self.assertIn("'7'", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "id": ["5", "6", "7", "8"]}), good, code=2)
        self.assertIn("no id", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "id": ["1", "1", "3", "4"]}), good, code=2)
        self.assertIn("twice", report["error"])
        self.pair()
        (self.folder / "scale_up.csv.json").unlink()
        self.run_tool(nominal, good, code=2)

    def test_expectations_no_poisson_model_can_use(self):
        """R2: reported with bin and sample, never clipped, nothing written."""
        def problems(**changed):
            nominal = write_sample(self.folder / "nominal.csv", {**self.TABLE, **changed.pop("table", {})})
            return self.run_tool(nominal, configuration([], **changed), code=1)[0]["problems"]
        self.assertIn({"reason": "negative-content", "bins": [1], "sample": "background"}, problems(table={"weight": [2.0, -3.0, 1.0, 1.5]}))
        self.assertIn({"reason": "nothing-expected", "bins": [2]}, problems(score_edges=[0.0, 0.5, 0.95, 1.0], empty_background="allow"))
        self.assertEqual(problems(table={"score": [0.2, 0.3, 0.3, 0.9]}), [{"reason": "no-background-expected", "bins": [1]}])
        table = {**self.TABLE, "weight_up": [2.0, -0.1, 1.0, 1.5]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        report, _ = self.run_tool(nominal, configuration([{"name": "scale", "kind": "weights", "up": "weight_up"}]), code=1)
        self.assertEqual(report["problems"], [{"reason": "negative-content", "bins": [1], "sample": "background",
                                               "variation": "scale", "side": "up"}])

    def test_allowed_empty_background(self):
        nominal = write_sample(self.folder / "nominal.csv", {**self.TABLE, "score": [0.2, 0.3, 0.3, 0.9]})
        report, _ = self.run_tool(nominal, configuration([], empty_background="allow"))
        self.assertTrue(any("no background is expected" in w for w in report["warnings"]))

    def test_cancelling_weights(self):
        """+0.1 +0.2 -0.3 is an empty bin and not a tiny negative or positive one."""
        table = {"id": range(6), "score": [0.8, 0.8, 0.8, 0.2, 0.2, 0.8], "label": [0, 0, 0, 0, 1, 1],
                 "weight": [0.1, 0.2, -0.3, 1.0, 1.0, 1.0]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        report, _ = self.run_tool(nominal, configuration([]), code=1)
        self.assertEqual(report["problems"], [{"reason": "no-background-expected", "bins": [1]}])
        _, out = self.run_tool(nominal, configuration([], empty_background="allow"))
        found = self.summary(out)["nominal"]["background"]
        self.assertEqual(found["content"], [1.0, 0.0])
        self.assertAlmostEqual(found["mc_error"][1] ** 2, 0.14, delta=1e-15)

    def test_events_without_a_bin(self):
        for changed, option in (({"score": [0.2, "", 0.3, 0.9]}, "missing_score"), ({"score": [0.2, 1.2, 0.3, 0.9]}, "outside_edges")):
            with self.subTest(option):
                table = {"id": ["1", "2", "3", "4", "5"], **{k: [*changed.get(k, self.TABLE[k]), v] for k, v in
                                                            (("score", 0.7), ("label", 0), ("weight", 1.0))}}
                nominal = write_sample(self.folder / "nominal.csv", table)
                self.assertIn(option, self.run_tool(nominal, configuration([]), code=2)[0]["error"])
                _, out = self.run_tool(nominal, configuration([], **{option: "leave-out"}))
                summary = self.summary(out)
                self.assertEqual(summary["events_left_out"][0][option], 1)
                self.assertEqual(summary["nominal"]["background"]["content"], [2.0, 1.0])

    def test_configuration(self):
        """R3: every bad configuration exits 2 with a reason."""
        nominal = self.pair()
        good = configuration([rescored("scale", "scale_up.csv")])
        source = good["variations"][0]
        bad = [{**good, "bins": 3}, {k: v for k, v in good.items() if k != "weight_column"}, {**good, "score_edges": [0, 1, 1]},
               {**good, "score_edges": [0, True]}, {**good, "score_edges": 3}, {**good, "samples": good["samples"][:1]},
               {**good, "samples": [{**s, "labels": ["1"]} for s in good["samples"]]}, {**good, "samples": {}},
               {**good, "variations": [source, source]}, {**good, "variations": [{**source, "name": "mu"}]},
               {**good, "variations": [{k: v for k, v in source.items() if k != "events"}]}, {**good, "variations": [3]},
               {**good, "variations": [{**source, "events": "shared"}]}, {**good, "variations": [{**source, "acts_on": ["top"]}]},
               {**good, "variations": [{**source, "acts_on": []}]}, {**good, "variations": [{**source, "up": 4}]},
               {**good, "variations": [{"name": "w", "kind": "weights", "up": "absent"}]},
               {**good, "variations": [{**source, "up": "absent.csv"}]}, {**good, "score_column": "calibrated_score"},
               {**good, "empty_background": "clip"}, {**good, "working_point": "tight"}, {**good, "label_column": "absent"},
               {**good, "second_observable": {"column": "mass"}}, {**good, "label_column": "weight"}, [good]]
        for number, config in enumerate(bad):
            with self.subTest(number):
                self.assertTrue(self.run_tool(nominal, config, code=2)[0]["error"])
        text = json.dumps(good)
        for broken in (text[:-1], text[:-1] + ', "poi": "mu", "poi": "r"}', text.replace("0.5", "NaN"), "[" * 100000):
            self.assertTrue(self.run_tool(nominal, broken, code=2)[0]["error"])

    def test_command_line(self):
        """A missing file and an occupied folder exit 2 with JSON; NumPy missing exits 3; no traceback, nothing written."""
        nominal = self.pair()
        config = self.folder / "config.json"
        config.write_text(json.dumps(configuration([rescored("scale", "scale_up.csv")])))
        blocked = "import sys; sys.modules['numpy'] = None; sys.argv = sys.argv[1:]; import runpy; runpy.run_path(sys.argv[0], run_name='__main__')"

        def call(*start, nominal=nominal, out="templates"):
            res = subprocess.run([sys.executable, "-B", *start, str(SCRIPT), "--nominal", str(nominal), "--config", str(config),
                                  "--out-dir", str(self.folder / out)], capture_output=True, text=True, timeout=120)
            self.assertNotIn("Traceback", res.stderr)
            return res.returncode, json.loads(res.stdout)["status"]
        self.assertEqual(call(nominal=self.folder / "absent.csv"), (2, "rejected"))
        self.assertEqual(call("-c", blocked), (3, "missing-dependency"))
        self.assertFalse((self.folder / "templates").exists())
        self.assertEqual(call(), (0, "ok"))
        before = {p: p.read_bytes() for p in (self.folder / "templates").iterdir()}
        self.assertEqual(call(), (2, "rejected"))
        self.assertEqual({p: p.read_bytes() for p in (self.folder / "templates").iterdir()}, before)


class RecordTests(Workdir):
    def test_invariance(self):
        """I1: another row order and consistently renamed ids change nothing."""
        rng = np.random.default_rng(41)
        table = event_table(rng)
        varied = moved(table, rng, keep=0.9)
        found = []
        for number in range(2):
            order, other = np.arange(len(table["id"])), np.arange(len(varied["id"]))
            if number:
                rng.shuffle(order), rng.shuffle(other)
            rename = np.vectorize(lambda text, number=number: f"{text}-renamed" if number else str(text))
            nominal = write_sample(self.folder / f"nominal{number}.csv", {k: rename(v)[order] if k == "id" else v[order] for k, v in table.items()})
            write_sample(self.folder / f"scale{number}.csv", {k: rename(v)[other] if k == "id" else v[other] for k, v in varied.items()})
            _, out = self.run_tool(nominal, configuration([rescored("scale", f"scale{number}.csv")]))
            found.append([self.templates(out, "scale", name)[k] for name in ("signal", "background") for k in ("content", "shift", "error")])
        for first, second in zip(*found):
            np.testing.assert_allclose(first, second, rtol=1e-12, atol=1e-11)

    def test_factor_and_weight_agree(self):
        rng = np.random.default_rng(42)
        table = event_table(rng)
        table["ratio"] = table["weight_up"] / table["weight"]
        nominal = write_sample(self.folder / "nominal.csv", table)
        sources = [{"name": "full", "kind": "weights", "up": "weight_up"},
                   {"name": "factor", "kind": "weights", "up": "ratio", "meaning": "factor"}]
        _, out = self.run_tool(nominal, configuration(sources))
        for key in ("content", "error"):
            np.testing.assert_allclose(self.templates(out, "full", "signal")[key], self.templates(out, "factor", "signal")[key], rtol=1e-9)

    def test_weight_column_of_one_file(self):
        """A weight variation may exist only in the file of the sample it acts on; elsewhere it is refused."""
        signal = write_sample(self.folder / "signal.csv", {"id": ["1", "2"], "score": [0.2, 0.8], "label": [1, 1], "weight": [1.0, 1.0]})
        background = write_sample(self.folder / "background.csv", {"id": ["1", "2"], "score": [0.2, 0.8], "label": [0, 0],
                                                                    "weight": [5.0, 5.0], "scale_up": [6.0, 5.0]})
        source = {"name": "scale", "kind": "weights", "up": "scale_up"}
        self.assertIn("scale_up", self.run_tool([signal, background], configuration([source]), code=2)[0]["error"])
        _, out = self.run_tool([signal, background], configuration([{**source, "acts_on": ["background"]}]))
        self.assertEqual(self.templates(out, "scale", "background")["content"].tolist(), [6.0, 5.0])

    def test_warns_about_a_wrong_declaration(self):
        """Another production with the same numbers, declared as the same events, and the reverse."""
        rng = np.random.default_rng(43)
        table, other = event_table(rng), event_table(rng)
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "other_generator.csv", other)
        write_sample(self.folder / "scale_up.csv", moved(table, rng))
        for path, events, words in (("other_generator.csv", "same-events", "too small"), ("scale_up.csv", "independent", "too large"),
                                    ("other_generator.csv", "independent", None), ("scale_up.csv", "same-events", None)):
            report, _ = self.run_tool(nominal, configuration([rescored("tune", path, events=events)]))
            found = [w for w in report["warnings"] if "too small" in w or "too large" in w]
            self.assertEqual(bool(found), words is not None, (path, events, found))
            self.assertTrue(all(words in w for w in found))

    def test_record(self):
        """Labels, hashes, defaults and flags reach the outputs."""
        table = {**RefusalTests.TABLE, "out_of_domain": [1, 0, 0, 0]}
        nominal = write_sample(self.folder / "nominal.csv", table, status_label="preliminary")
        write_sample(self.folder / "scale_up.csv", table)
        report, out = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")]), label="unvalidated")
        summary = self.summary(out)
        self.assertEqual(report["input_status_labels"], ["preliminary", "synthetic"])
        self.assertEqual({k: summary[k] for k in HASHES}, HASHES)
        self.assertEqual([i["role"] for i in summary["inputs"]], ["nominal", "scale:up"])
        self.assertIn("missing_score", summary["defaults_used"])
        self.assertIn("variations.scale.acts_on", summary["defaults_used"])
        self.assertEqual(report["diagnostics"]["scale"]["background"]["up"]["out_of_domain_events"], 1)
        self.assertTrue(any("changes nothing" in w for w in report["warnings"]))

    def test_interface_fixture(self):
        """The scored sample of the frozen interface (I3), with its weight variation and its empty score."""
        path = checks.FIXTURES / "scored_sample.csv"
        self.assertEqual(checks.scored_sample_problems(path), [])
        config = configuration([{"name": "scale", "kind": "weights", "up": "weight_scale_up"}], score_column="calibrated_score",
                               missing_score="leave-out", score_edges=[0.0, 0.3, 0.7, 1.0], empty_background="allow")
        _, out = self.run_tool(path, config)
        background = self.summary(out)["nominal"]["background"]["content"]
        np.testing.assert_allclose(background, [1.0656 + 0.9815, 0.8339 - 1.1624 + 0.8713 + 1.0916, 0.0], rtol=1e-12)
        self.assertEqual(self.summary(out)["events_left_out"][0]["missing_score"], 1)


if __name__ == "__main__":
    unittest.main()
