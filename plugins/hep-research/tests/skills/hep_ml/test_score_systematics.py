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
import unittest.mock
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
    kept = [c for c in columns if c not in ("id", "fold", "score", "out_of_domain")]
    table = {"id": columns["id"], "fold": columns.get("fold", [0] * rows), "score": columns["score"],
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
            "domain": {"checked": rows - flags.count(""), "out_of_domain": flags.count("1"), "not_checked": flags.count("")},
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
        def table(label, scores, weights, ids=("1", "2", "3")):
            return {"id": list(ids), "score": scores, "label": [label] * 3, "weight": weights}
        signal = write_sample(self.folder / "signal.csv", table(1, [0.9, 0.3, 0.1], [1.0, 1.0, 1.0]))
        background = write_sample(self.folder / "background.csv", table(0, [0.2, 0.6, 0.1], [4.0, 5.0, 2.0]))
        write_sample(self.folder / "signal_up.csv", table(1, [0.9, 0.8, 0.1], [1.0, 1.0, 1.0]))
        write_sample(self.folder / "background_up.csv", table(0, [0.1, 0.6, 0.6], [2.0, 5.0, 4.0], ids=("3", "2", "1")))
        source = {**rescored("scale", ""), "up": ["signal_up.csv", "background_up.csv"]}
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
        """A group value in two samples: other collisions by default, the same one with groups_span_samples. Both say so."""
        table = {"id": ["1", "2", "3"], "score": [0.2, 0.8, 0.8], "label": [0, 0, 1], "weight": [1.0] * 3, "collision": ["x", "y", "y"]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        for option, words in (({}, "1 group value(s) occur in more than one sample"),
                              ({"groups_span_samples": True}, "1 group(s) have rows in more than one sample")):
            report, _ = self.run_tool(nominal, configuration([], group_column="collision", **option))
            self.assertTrue(any(w.startswith(words) for w in report["warnings"]), report["warnings"])

    def test_second_observable(self):
        """Bins in score times mass, score first; the upper edges belong to the last bins."""
        table = {"id": list("abcde"), "score": [0.1, 0.1, 0.5, 1.0, 0.6], "label": [0, 0, 0, 0, 1],
                 "weight": [1.0, 2.0, 4.0, 8.0, 1.0], "mass": [80, 90, 89.9, 100, 85]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        _, out = self.run_tool(nominal, configuration([], second_observable={"column": "mass", "edges": [80, 90, 100]}))
        summary = self.summary(out)
        self.assertEqual(summary["nominal"]["background"]["content"], [1.0, 2.0, 4.0, 8.0])
        self.assertEqual(summary["bins"][1], {"score": [0.0, 0.5], "mass": [90.0, 100.0]})


class ConstantScores(unittest.TestCase):
    @unittest.skipUnless(importlib.util.find_spec("numpy"), "NumPy not installed")
    def test_equal_scores_have_no_correlation(self):
        """With 0.1 the correlation of two constants was 1.00 or that of a constant and a variable 0.00, a warning in both cases; with 0.5 it was undefined."""
        size = 1000
        rows, line = np.arange(size), np.linspace(0, 1, size)

        def warnings(first, second, declared):
            def sample(score):
                return {"sample": np.zeros(size, dtype=int), "score": score, "paths": []}
            found = []
            with unittest.mock.patch.object(tool, "kept_differences", return_value={"pt": 0.0}):
                tool.check_match(sample(first), sample(second), {"nominal": rows, "varied": rows}, 0, "background", {"events": declared}, "scale", {}, found)
            return found
        for value in (0.5, 0.1, 1 / 3):
            flat = np.full(size, value)
            self.assertEqual(warnings(flat, flat, "independent"), [], value)
            self.assertEqual(warnings(flat, line, "same-events"), [], value)
        self.assertEqual(len(warnings(line, line, "independent")), 1)
        self.assertEqual(len(warnings(line, np.random.default_rng(1).permutation(line), "same-events")), 1)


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
                table.update(id=table["id"].astype(str), sample=np.zeros(len(values), dtype=int), fold=np.zeros(len(values)))
                table["all_ids"] = table["id"], table["sample"]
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

    def two_backgrounds(self, spanning):
        """Two background samples with 1 to 3 rows per collision, both numbered from 0. spanning: the rows of one
        collision are in both samples and go together; otherwise the samples are separate productions."""
        rng = np.random.default_rng(18)
        centre, tables = rng.beta(2, 3, 1500), {}
        for name, label in (("first", 0), ("second", 2)):
            collision = np.repeat(np.arange(1500), rng.integers(1, 4, 1500))
            total = len(collision)
            score = np.clip(centre[collision] + rng.normal(0, 0.05, total), 0, 1)
            tables[name] = {"id": np.arange(total), "score": score, "label": np.full(total, label), "weight": np.full(total, 0.5),
                            "collision": collision, "weight_up": 0.5 + 0.15 * score}
            if not spanning:
                centre = rng.beta(2, 2, 1500)
        streams = [rng.poisson(1.0, (REPLICAS, 1500)) for _ in range(2)]
        if spanning:
            streams[1] = streams[0]
        return tables, streams

    def test_groups_of_two_samples(self):
        """The summed background against a bootstrap of the collisions: one stream per production, or one for both."""
        edges = [0.0, 0.3, 0.6, 1.0]
        samples = [{"name": "signal", "kind": "signal", "labels": ["1"]}, {"name": "first", "kind": "background", "labels": ["0"]},
                   {"name": "second", "kind": "background", "labels": ["2"]}]
        source = [{"name": "pileup", "kind": "weights", "up": "weight_up", "acts_on": ["first", "second"]}]
        signal = {"id": ["a", "b", "c"], "score": [0.1, 0.5, 0.9], "label": [1] * 3, "weight": [1.0] * 3,
                  "collision": ["a", "b", "c"], "weight_up": [1.0] * 3}
        for spanning in (False, True):
            tables, streams = self.two_backgrounds(spanning)
            files = [write_sample(self.folder / f"{name}.csv", t) for name, t in (*tables.items(), ("signal", signal))]
            spread = {}
            for key, weight in (("mc_stat", lambda t: t["weight"]), ("up_err", lambda t: t["weight_up"] - t["weight"])):
                sums = 0
                for table, times in zip(tables.values(), streams):
                    place = np.digitize(table["score"], edges[1:-1])
                    sums = sums + times[:, table["collision"]] @ (weight(table)[:, None] * (place[:, None] == np.arange(3)))
                spread[key] = sums.std(axis=0, ddof=1)
            for declared in (False, True):
                config = configuration(source, samples=samples, score_edges=edges, group_column="collision", groups_span_samples=declared)
                _, out = self.run_tool(files, config)
                document = checks.strict_json(out / "shape_limit_input.json")
                found = {"mc_stat": [b["mc_stat"] for b in document["bins"]], "up_err": document["nuisances"][0]["up_err"]}
                for key in spread:
                    distance = np.abs(np.array(found[key]) / spread[key] - 1).max()
                    if declared == spanning:
                        self.assertLess(distance, 0.10, (key, spanning))
                    else:
                        self.assertGreater(distance, 0.10, (key, spanning))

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


@unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
class ZeroContentTests(Workdir):
    """Contents that reach zero, against a scan of the pyhf model in steps of 0.01."""

    def run_factors(self, factors, low=30, high=400):
        """low background events in the first bin, whose weight changes by the factors {source: (up, down or None)}."""
        total = low + high + 2
        table = {"id": range(total), "score": [0.2] * low + [0.8] * high + [0.2, 0.8], "label": [0] * (low + high) + [1, 1],
                 "weight": [1.0] * total}
        variations = []
        for name, pair in factors.items():
            source = {"name": name, "kind": "weights", "acts_on": ["background"]}
            for side, factor in zip(("up", "down"), pair):
                if factor is not None:
                    table[f"{name}_{side}"] = [factor if i < low else 1.0 for i in range(total)]
                    source[side] = f"{name}_{side}"
            variations.append(source)
        report, out = self.run_tool(write_sample(self.folder / "nominal.csv", table), configuration(variations))
        return report, self.summary(out)["zero_contents"], out

    def background(self, out, **theta):
        """Background per bin of the pyhf model (strength 0)."""
        import pyhf
        model = pyhf.Workspace(checks.strict_json(out / "workspace.json")).model()
        point = np.array(model.config.suggested_init())
        point[model.config.poi_index] = 0.0
        for name, value in theta.items():
            point[model.config.par_slice(name)] = value
        return np.asarray(model.expected_actualdata(point))

    def first_in_pyhf(self, out, names):
        for step in range(1, 501):
            for sign in (1, -1):
                if self.background(out, **dict.fromkeys(names, sign * step / 100))[0] <= 0:
                    return sign * step / 100
        return None

    def test_polynomial_of_one_source(self):
        """A one-sided source of 18 times the content, and a two-sided one of 15 and 0.5: below zero inside |theta| < 1."""
        for pair, expected in (((18.0, None), -0.18), ((15.0, 0.5), -0.22)):
            with self.subTest(pair):
                report, zeros, out = self.run_factors({"scale": pair})
                self.assertEqual(self.first_in_pyhf(out, ["scale"]), expected)
                self.assertEqual(zeros["alone"], [{"variation": "scale", "sample": "background", "bin": 0, "theta": expected}])
                self.assertEqual(zeros["together"], [])
                self.assertTrue(any(f"theta = {expected}" in w for w in report["warnings"]))

    def test_sources_together(self):
        """Six sources of 18%: none reaches zero alone within 5, all together do at a common 0.93."""
        report, zeros, out = self.run_factors({f"source{i}": (1.18, 0.82) for i in range(6)})
        self.assertEqual(self.first_in_pyhf(out, [f"source{i}" for i in range(6)]), -0.93)
        self.assertEqual(zeros["alone"], [])
        self.assertEqual([(z["bin"], z["common_size"]) for z in zeros["together"]], [(0, 0.93)])
        self.assertTrue(any("all sources together" in w and "0.93" in w for w in report["warnings"]))

    def test_worst_signs(self):
        """Sources that pull in different directions: the reported signs give zero in pyhf, one step less does not."""
        _, zeros, out = self.run_factors({"scale": (1.4, 0.7), "tune": (0.6, None), "pileup": (0.8, 1.3)})
        found = zeros["together"][0]
        self.assertEqual(found["signs"], {"scale": -1, "tune": 1, "pileup": 1})
        for size, reached in ((found["common_size"], True), (found["common_size"] - 0.01, False)):
            self.assertEqual(self.background(out, **{k: v * size for k, v in found["signs"].items()})[0] <= 0, reached)

    def test_nothing_to_report(self):
        report, zeros, _ = self.run_factors({"scale": (1.05, 0.95), "tune": (1.05, None)})
        self.assertEqual((zeros["alone"], zeros["together"], report["warnings"]), ([], [], []))


class SharedSourceRouteTests(Workdir):
    """The route of the reference page for a source that moves signal and background: one run per sample, smooth, and
    the smoothed templates go into the workspace."""

    @unittest.skipUnless(importlib.util.find_spec("pyhf"), "pyhf not installed")
    def test_smooth_per_sample(self):
        import pyhf
        rng = np.random.default_rng(33)
        table = event_table(rng, 3000, 6000)
        names = {side: f"scale_{side}.csv" for side in ("up", "down")}
        for side, sign in (("up", 1), ("down", -1)):
            write_sample(self.folder / names[side], moved(table, rng, 0.01, 0.01 * sign))
        nominal = write_sample(self.folder / "nominal.csv", table)
        edges = [0.0, 0.3, 0.45, 0.6, 1.0]
        report, out = self.run_tool(nominal, configuration([rescored("scale", names["up"], names["down"])], score_edges=edges))
        self.assertFalse(report["shape_limit_input"]["written"])
        workspace = checks.strict_json(out / "workspace.json")
        wanted = {}
        for sample in workspace["channels"][0]["samples"]:
            source = rescored("scale", names["up"], names["down"], acts_on=[sample["name"]])
            _, single = self.run_tool(nominal, configuration([source], score_edges=edges))
            smoothed = ShapeInputTests.syst_templates(self, "smooth", "--input", single / "shape_limit_input.json", "--nuisance",
                                                      "scale", "--method", "poly", "--degree", "2")["shape_input"]["nuisances"][0]
            modifier = next(m for m in sample["modifiers"] if m["name"] == "scale")
            modifier["data"] = {"hi_data": smoothed["up"], "lo_data": smoothed["down"]}
            wanted[sample["name"]] = smoothed["up"]
        workspace["measurements"][0]["config"]["parameters"] = [{"name": "scale", "bounds": [[-2.0, 2.0]]}]
        model = pyhf.Workspace(workspace).model()
        self.assertEqual(model.config.par_order.count("scale"), 1)
        self.assertEqual(model.config.par_map["scale"]["paramset"].suggested_bounds, [[-2.0, 2.0]])
        point = np.array(model.config.suggested_init())
        point[model.config.par_slice("scale")] = 1.0
        np.testing.assert_allclose(model.expected_actualdata(point), np.add(*wanted.values()), rtol=1e-9)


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

    def test_scores_in_another_precision(self):
        """Scores in bf16 beside scores in fp32; a sidecar without the record means fp32."""
        good = configuration([rescored("scale", "scale_up.csv")])
        coarse, fine = ({"scoring_precision": {"used": used, "recorded": "fp32", "training": "bf16"}} for used in ("bf16", "fp32"))
        self.assertIn("scores in bf16", self.run_tool(self.pair(**coarse), good, code=2)[0]["error"])
        self.run_tool(self.pair(**fine), good)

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
        for changed in ({"sample_kind": "data", "region": "control"}, {"sample_kind": "mixed"}, {"sample_kind": "observed"},
                        {"sample_kind": "Simulation"}, {"sample_kind": None, "region": "unblinded"}, {"region": "control"},
                        {"sample_kind": None, "status_label": "observed"}):
            with self.subTest(changed):
                self.assertIn("taken as data", self.run_tool(self.pair(**changed), good, code=2)[0]["error"])
        report, _ = self.run_tool(self.pair(sample_kind=None), good)
        self.assertTrue(any("not declared" in w for w in report["warnings"]))
        report, _ = self.run_tool(self.pair({**self.TABLE, "label": [0, 1, 1, 1]}), good, code=2)
        self.assertIn("another label", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "label": [0, 0, 1, 7]}), good, code=2)
        self.assertIn("'7'", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "id": ["5", "6", "7", "8"]}), good, code=2)
        self.assertIn("no id", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "id": ["1", "1", "3", "4"]}), good, code=2)
        self.assertIn("prefix per file", report["error"])
        report, _ = self.run_tool(self.pair({**self.TABLE, "fold": [0, 1, 0, 0]}), good, code=2)
        self.assertIn("1 event(s) have another fold", report["error"])
        independent = configuration([rescored("scale", "scale_up.csv", events="independent")])
        self.run_tool(nominal, independent)
        self.pair()
        (self.folder / "scale_up.csv.json").unlink()
        self.run_tool(nominal, good, code=2)

    def test_changed_label_in_several_files(self):
        """A label change is found also when signal and background are separate files with ids of their own. Files that use
        the same ids: events that come and go give a warning with their number; a prefix per file, or a source that
        varies one file only, gives none."""
        def write(name, label, ids, scores):
            return write_sample(self.folder / f"{name}.csv", {"id": ids, "score": scores, "label": label, "weight": [1.0] * len(ids)})
        write("signal", [1, 1], ["3", "4"], [0.3, 0.9])
        nominal = [write("background", [0, 0], ["1", "2"], [0.2, 0.8]), self.folder / "signal.csv"]
        write("changed", [1, 0, 1, 1], ["1", "2", "3", "4"], [0.2, 0.8, 0.3, 0.9])
        report, _ = self.run_tool(nominal, configuration([rescored("scale", "changed.csv")]), code=2)
        self.assertIn("1 id(s) have another label", report["error"])
        self.assertIn("'1'", report["error"])
        for prefix, warned in (("", True), ("b", False)):
            nominal = [write("signal", [1] * 3, ["1", "2", "3"], [0.3, 0.9, 0.9]),
                       write("background", [0] * 3, [prefix + i for i in "124"], [0.2, 0.8, 0.8])]
            write("signal_up", [1] * 2, ["1", "2"], [0.3, 0.9])
            write("background_up", [0] * 4, [prefix + i for i in "1234"], [0.2, 0.8, 0.8, 0.8])
            source = {**rescored("scale", ""), "up": ["signal_up.csv", "background_up.csv"]}
            report, out = self.run_tool(nominal, configuration([source]))
            self.assertEqual(["1 id(s) are gone from one sample and new in another one, for example '3'" in w for w in report["warnings"]
                              if "gone from" in w], [True] * warned)
            # signal 3 left bin 1 and background 3 entered it: one event each, never a pair
            for sample, change in (("signal", -1.0), ("background", 1.0)):
                found = self.templates(out, "scale", sample)
                self.assertEqual((found["shift"].tolist(), found["error"].tolist()), ([0.0, change], [0.0, 1.0]))
        nominal[1] = write("background", [0] * 3, ["1", "2", "4"], [0.2, 0.8, 0.8])
        write("background_up", [0] * 4, ["1", "2", "3", "4"], [0.2, 0.8, 0.8, 0.8])
        report, _ = self.run_tool(nominal, configuration([rescored("scale", "background_up.csv", acts_on=["background"])]))
        self.assertFalse([w for w in report["warnings"] if "gone from" in w])  # the files of the source hold no signal at all

    def test_samples_that_do_not_act(self):
        """A label that changes counts when its old or its new sample acts: a refusal with ids of their own, a warning with
        the number with shared ids."""
        samples = [{"name": n, "kind": k, "labels": [n]} for n, k in (("sig", "signal"), ("top", "background"), ("jets", "background"))]

        def run(nominal, varied, acts_on, code=0):
            paths = [write_sample(self.folder / f"{name}.csv", {"id": [i for i, _ in rows], "label": [x for _, x in rows],
                                                                "score": [0.2, 0.8] * (len(rows) // 2) + [0.8] * (len(rows) % 2),
                                                                "weight": [1.0] * len(rows)})
                     for name, rows in (("nominal", nominal), ("varied", varied))]
            report, _ = self.run_tool(paths[0], configuration([rescored("scale", paths[1], acts_on=acts_on)], samples=samples,
                                                              score_edges=[0.0, 1.0]), code=code)
            return report.get("error", "") + " ".join(w for w in report.get("warnings", []) if "gone from" in w)
        own = [("s1", "sig"), ("s2", "sig"), ("t1", "top"), ("t2", "top"), ("j1", "jets"), ("j2", "jets")]
        changed = [*own[:3], ("t2", "jets"), *own[4:]]
        self.assertEqual(run(own, changed, ["sig"]), "")
        for acting in (["top"], ["jets"], ["sig", "top"]):
            self.assertIn("1 id(s) have another label", run(own, changed, acting, code=2))
        shared = [(i, name) for name in ("sig", "top", "jets") for i in "12345"]
        varied = [r for r in shared if r not in (("3", "top"), ("4", "top"), ("5", "sig"))] + [("6", "jets")]
        nominal = [r for r in shared if r not in (("3", "jets"), ("4", "jets"), ("5", "top"))] + [("6", "sig"), ("6", "top")]
        # gone: top 3, top 4, sig 5, sig 6, top 6; new: jets 3, jets 4, top 5, jets 6
        for acting, number in ((["sig"], 2), (["top"], 4), (["jets"], 3), (["top", "jets"], 4), (["sig", "top"], 4), (["sig", "jets"], 4),
                               (["sig", "top", "jets"], 4)):
            message = run(nominal, varied, acting)
            self.assertEqual(message.split(" id(s)")[0].split(": ")[-1], str(number), acting)

    def test_one_shared_id_keeps_the_label_check(self):
        """200 of 1,000 background events get the signal label, or a label of no sample. One id that both samples use turns the
        refusal into a warning with the number, and never into silence."""
        label = [1] * 1000 + [0] * 1000
        own = [f"s{i}" for i in range(1000)] + [f"b{i}" for i in range(1000)]
        shared = [*own[:1001], "s1", *own[1002:]]
        to_signal, to_other = ([other if y == 0 and i % 5 == 0 else y for i, y in enumerate(label)] for other in (1, 9))
        table = {"score": [0.2, 0.8] * 1000, "weight": [1.0] * 2000}
        for ids in (own, shared):
            nominal = write_sample(self.folder / "nominal.csv", {**table, "id": ids, "label": label})
            for changed, acting in ((to_signal, ["background"]), (to_signal, ["signal"]), (to_other, ["signal", "background"]),
                                    (to_other, ["background"]), (label, ["signal", "background"]), (to_other, ["signal"])):
                varied = write_sample(self.folder / "varied.csv", {**table, "id": ids, "label": changed})
                config = configuration([rescored("scale", varied, acts_on=acting)], other_labels=["9"])
                seen = changed is to_signal or (changed is to_other and "background" in acting)
                report, _ = self.run_tool(nominal, config, code=2 if seen and ids is own else 0)
                if seen and ids is own:
                    self.assertIn("200 id(s) have another label", report["error"])
                else:
                    self.assertEqual([w.split(": ")[1][:16] for w in report["warnings"] if "gone from" in w],
                                     ["200 id(s) are go"] * seen, (acting, changed[1000]))

    def test_files_that_no_domain_model_checked(self):
        """A sidecar with domain.full_model.checked = 0 gives one warning, when events of the file enter templates."""
        def write(name, checked, **columns):
            domain = {"checked": 4, "out_of_domain": 0, "not_checked": 0}
            return write_sample(self.folder / f"{name}.csv", {**self.TABLE, **columns},
                                domain=domain if checked is None else {**domain, "full_model": {"checked": checked, "flagged": 0}})
        for nominal, up, files in ((None, None, 0), (4, 1, 0), (0, 4, 1), (4, 0, 1), (0, 0, 2)):
            report, _ = self.run_tool(write("nominal", nominal), configuration([rescored("scale", write("up", up))]))
            self.assertEqual([w[:9] for w in report["warnings"] if "full_model" in w], [f"{files} file(s)"] * bool(files))
        # events of no acting sample, or outside the edges, are in no template
        write("up", 4)
        source = {**rescored("scale", "", acts_on=["background"], events="independent"), "up": ["up.csv", "rest.csv"]}
        for label, score, files in ((1, 0.5, 0), (0, 1.5, 0), (0, 0.5, 1)):
            write("rest", 0, label=[label] * 4, score=[score] * 4, id=list("5678"))
            report, _ = self.run_tool(write("nominal", 4), configuration([source], outside_edges="leave-out"))
            self.assertEqual(sum("full_model" in w for w in report["warnings"]), files)

    SINGLE = {"rule": "single-model", "k": None, "method": None, "salt": None, "reason": None, "fallback": None}

    def test_training_events_in_templates(self):
        """A file of one network with training or validation events gives one warning with the numbers, and so does a file that was not
        checked; clean files and cross-trained models give none."""
        def write(name, record, rule=self.SINGLE, **columns):
            table = {**self.TABLE, "fold": [""] * 4 if rule is self.SINGLE else [0] * 4, **columns}
            return write_sample(self.folder / f"{name}.csv", table, fold_rule=rule, **({} if record is None else {"training_events": record}))

        def seen(report):
            found = [w for w in report["warnings"] if "training events" in w or "training_events" in w]
            return [w for w in found if "not checked" not in w], [w for w in found if "not checked" in w]

        def checked(train, val):
            return {"status": "checked", "train": train, "val": val, "test": 4 - train - val, "unlisted": 0, "reason": None}
        unknown = {"status": "not-checked", **dict.fromkeys(("train", "val", "test", "unlisted")), "reason": "no id column"}
        for nominal, up, numbers, files in ((checked(0, 0), checked(0, 0), None, 0), (checked(3, 0), checked(0, 0), (1, 3, 0), 0),
                                            (checked(0, 0), checked(0, 2), (1, 0, 2), 0), (checked(3, 1), checked(2, 1), (2, 5, 2), 0),
                                            (checked(0, 0), unknown, None, 1), (None, None, None, 2), (checked(4, 0), unknown, (1, 4, 0), 1)):
            with self.subTest(nominal=nominal, up=up):
                paths = write("nominal", nominal), write("up", up)
                self.assertEqual([p for path in paths for p in checks.scored_sample_problems(path)], [])
                report, out = self.run_tool(paths[0], configuration([rescored("scale", paths[1])]))
                trained, not_checked = seen(report)
                self.assertEqual((len(trained), len(not_checked)), (int(numbers is not None), int(files > 0)))
                if numbers:
                    self.assertIn("{} file(s)".format(numbers[0]), trained[0])
                    self.assertIn("{} training and {} validation events".format(*numbers[1:]), trained[0])
                if files:
                    self.assertIn(f"{files} file(s)", not_checked[0])
                self.assertEqual([i.get("training_events", "absent") for i in self.summary(out)["inputs"]], [nominal, up])
        own = HASHES["fold_rule"]
        report, _ = self.run_tool(write("nominal", None, own), configuration([rescored("scale", write("up", None, own))]))
        self.assertEqual(seen(report), ([], []))
        # a file whose events are in no template: another sample than the acting one, or outside the edges
        write("up", checked(0, 0))
        source = {**rescored("scale", "", acts_on=["background"], events="independent"), "up": ["up.csv", "rest.csv"]}
        for label, score, warned in ((1, 0.5, 0), (0, 1.5, 0), (0, 0.5, 1)):
            write("rest", checked(4, 0), label=[label] * 4, score=[score] * 4, id=list("5678"))
            report, _ = self.run_tool(write("nominal", checked(0, 0)), configuration([source], outside_edges="leave-out"))
            self.assertEqual(len(seen(report)[0]), warned)
        for odd in (3, {"status": "checked"}, {"status": "checked", "train": "4", "val": 0}, {"status": "checked", "train": True, "val": 0}):
            report, _ = self.run_tool(write("nominal", odd), configuration([rescored("scale", write("up", checked(0, 0)))]))
            self.assertEqual([len(w) for w in seen(report)], [0, 1])             # no record that can be read: not checked

    def test_shared_ids_name_the_samples(self):
        """Of 5 background ids that leave and 4 signal ids that enter, 3 are the same; 1 jets id becomes signal, too."""
        samples = [{"name": n, "kind": k, "labels": [n]} for n, k in (("sig", "signal"), ("top", "background"), ("jets", "background"))]

        def write(name, rows):
            ids, label = [i for one in rows.values() for i in one], [s for s, one in rows.items() for _ in one]
            return write_sample(self.folder / f"{name}.csv", {"id": ids, "label": label, "score": [0.5] * len(ids), "weight": [1.0] * len(ids)})
        nominal = write("nominal", {"sig": "abc", "top": "adefghi", "jets": "ajk", "rest": "z"})
        varied = write("varied", {"sig": "abcdefk", "top": "ag", "jets": "aj", "rest": "zh"})
        report, _ = self.run_tool(nominal, configuration([rescored("scale", varied)], samples=samples, other_labels=["rest"], score_edges=[0.0, 1.0]))
        (text,) = [w for w in report["warnings"] if "gone from" in w]
        self.assertIn("5 id(s) are gone", text)
        # top lost d, e, f, h, i; jets lost k; sig gained d, e, f, k; the label of no sample gained h
        for part in ("3 from 'top' to 'sig' (5 left 'top', 4 entered 'sig')", "1 from 'jets' to 'sig' (1 left 'jets', 4 entered 'sig')",
                     "1 from 'top' to other_labels (5 left 'top', 1 entered other_labels)"):
            self.assertIn(part, text)

    def test_varied_bin_with_nothing_expected(self):
        """The varied total is zero in a bin: the likelihood at theta = 1 would not exist. The other samples count."""
        table = {"id": ["1", "2", "3"], "score": [0.2, 0.8, 0.2], "label": [0, 0, 1], "weight": [2.0, 3.0, 1.0]}
        for score, code in ((0.2, 1), (0.8, 0)):
            nominal = write_sample(self.folder / "nominal.csv", {**table, "score": [0.2, 0.8, score]})
            write_sample(self.folder / "scale_up.csv", {**table, "score": [0.2, 0.3, score]})
            report, _ = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")]), code=code)
            if code:
                self.assertEqual(report["problems"], [{"reason": "nothing-expected", "bins": [1], "variation": "scale", "side": "up"}])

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
               {**good, "empty_background": "clip"}, {**good, "groups_span_samples": "no"}, {**good, "working_point": "tight"}, {**good, "label_column": "absent"},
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

    def test_warning_names_the_evidence(self):
        """Other kept values of equal ids are named; with too few events for a correlation they alone give the warning."""
        rng = np.random.default_rng(44)
        for size in (300, 6):
            tables = []
            for _ in range(2):
                table = event_table(rng, size, size, negative=0)
                table.update(id=np.arange(2 * size), run=rng.integers(1, 10**6, 2 * size))
                table["score"] = np.tile([0.25, 0.75], size) if size == 6 else table["score"]
                tables.append(table)
            nominal = write_sample(self.folder / "nominal.csv", tables[0])
            write_sample(self.folder / "production.csv", tables[1])
            write_sample(self.folder / "scale_up.csv", {**tables[0], "mass": tables[0]["mass"] * 1.01})
            report, _ = self.run_tool(nominal, configuration([rescored("tune", "production.csv")]))
            found = [w for w in report["warnings"] if "too small" in w]
            self.assertEqual(len(found), 2, report["warnings"])
            self.assertTrue(all("run differs for 100%" in w for w in found), found)
            report, _ = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")]))
            self.assertFalse([w for w in report["warnings"] if "too small" in w])

    def test_warns_about_few_common_ids(self):
        table = {"id": range(12), "score": [0.2, 0.8] * 6, "label": [0] * 10 + [1, 1], "weight": [1.0] * 12}
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "scale_up.csv", {**table, "id": [*range(3), *range(100, 107), 10, 11]})
        report, _ = self.run_tool(nominal, configuration([rescored("scale", "scale_up.csv")]))
        self.assertEqual([w for w in report["warnings"] if "only 3 of 10 ids" in w][0][:9], "variation")

    def test_rounding_is_no_change(self):
        """A weight that differs in its last digit does not make the source move the signal."""
        table = {"id": ["1", "2", "3", "4"], "score": [0.2, 0.8, 0.3, 0.9], "label": [0, 0, 1, 1], "weight": [2.0, 3.0, 1.0, 1.5],
                 "weight_up": [2.4, 3.3, 1.0 + 4e-16, 1.5]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        report, _ = self.run_tool(nominal, configuration([{"name": "pileup", "kind": "weights", "up": "weight_up"}]))
        self.assertTrue(report["shape_limit_input"]["written"])
        table["weight_up"][2] = 1.0 + 1e-9
        nominal = write_sample(self.folder / "nominal.csv", table)
        report, _ = self.run_tool(nominal, configuration([{"name": "pileup", "kind": "weights", "up": "weight_up"}]))
        self.assertFalse(report["shape_limit_input"]["written"])

    def test_same_direction(self):
        """Up and down raise the first bin: reported with its share; a warning only when both are above their errors."""
        count = 100
        table = {"id": range(2 * count + 2), "score": [0.2] * count + [0.8] * count + [0.2, 0.8], "label": [0] * (2 * count) + [1, 1],
                 "weight": [1.0] * (2 * count + 2)}
        table["up"] = [1.2] * count + [1.1] * count + [1.0, 1.0]
        table["down"] = [1.1] * count + [0.9] * count + [1.0, 1.0]
        nominal = write_sample(self.folder / "nominal.csv", table)
        source = {"name": "scale", "kind": "weights", "up": "up", "down": "down", "acts_on": ["background"]}
        report, out = self.run_tool(nominal, configuration([source]))
        found = self.summary(out)["variations"][0]["same_direction"]["background"]
        self.assertEqual((found["bins"], found["significant_bins"]), ([0], [0]))
        self.assertAlmostEqual(found["share_of_shift"], 30 / 50, delta=1e-12)
        self.assertTrue(any("move bins [0] the same way" in w for w in report["warnings"]))

    def test_training_domain(self):
        """Flagged, not flagged and not checked are three numbers, of the events inside the edges; empty is not 0."""
        table = {"id": range(7), "score": [0.2, 0.2, 0.8, 0.8, 0.1, 0.2, 0.8], "label": [0] * 5 + [1, 1], "weight": [1.0] * 7,
                 "out_of_domain": ["1", "0", "", "", "1", "", ""]}
        nominal = write_sample(self.folder / "nominal.csv", table)
        write_sample(self.folder / "scale_up.csv", {**table, "out_of_domain": ["0", "0", "", "1", "1", "0", "0"]})
        self.assertEqual(checks.scored_sample_problems(nominal), [])
        config = configuration([rescored("scale", "scale_up.csv")], score_edges=[0.15, 0.5, 1.0], outside_edges="leave-out")
        report, out = self.run_tool(nominal, config)
        expected = {"background": {"flagged": 1, "not_flagged": 1, "not_checked": 2},
                    "signal": {"flagged": 0, "not_flagged": 0, "not_checked": 2}}
        self.assertEqual(report["nominal_training_domain"], expected)
        self.assertEqual({k: v["training_domain"] for k, v in self.summary(out)["nominal"].items()}, expected)
        self.assertEqual(report["diagnostics"]["scale"]["background"]["up"]["training_domain"],
                         {"flagged": 1, "not_flagged": 2, "not_checked": 1})
        self.assertTrue(any("signal: 2 of 2 selected events were not checked" in w for w in report["warnings"]))
        write_sample(self.folder / "scale_up.csv", {**table, "out_of_domain": ["no"] * 7})
        self.assertIn("out_of_domain", self.run_tool(nominal, config, code=2)[0]["error"])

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
        self.assertEqual(report["diagnostics"]["scale"]["background"]["up"]["training_domain"],
                         {"flagged": 1, "not_flagged": 1, "not_checked": 0})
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
