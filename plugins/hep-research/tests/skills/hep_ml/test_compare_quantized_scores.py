"""Lane L: compare_quantized_scores.py against closed forms, exhaustive counts and hand-made tables."""
import contextlib
import csv
import importlib.util
import io
import json
import math
import shutil
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:
    np = None
SCRIPT = ROOT / "skills/hep-ml/scripts/compare_quantized_scores.py"


def load_script():
    spec = importlib.util.spec_from_file_location("compare_quantized_scores", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ComparisonCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def table(self, name, columns):
        path = self.folder / name
        with open(path, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(zip(*([repr(v) if isinstance(v, float) else v for v in np.asarray(c).tolist()] for c in columns.values())))
        return path

    def call(self, reference, quantized, document, *options):
        """Exit code and report of one call, in this process."""
        settings = self.folder / "tolerances.json"
        settings.write_text(document if isinstance(document, str) else json.dumps(document), encoding="utf-8")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = self.tool.main(["--reference", str(reference), "--quantized", str(quantized), "--tolerances", str(settings), *options])
            except SystemExit as exc:
                code = exc.code
        return code, json.loads(out.getvalue())

    def compare(self, reference, quantized, document, ids=None, more=None):
        """The same with score arrays; more: columns of the reference file."""
        ids = np.arange(len(reference)) if ids is None else ids
        return self.call(self.table("reference.csv", {"id": ids, "score": np.asarray(reference, dtype=float), **(more or {})}),
                         self.table("quantized.csv", {"id": ids, "score": np.asarray(quantized, dtype=float)}), document)

    def cell(self, report, name="t", label="all", number=None):
        listed = next(t for t in report["thresholds"] if t["name"] == name)["cells"]
        return [c for c in listed if c["class"] == label][0 if number is None else number + 1]


ANY = [{"quantity": "largest_difference", "limit": 100.0}]


class ClosedForms(ComparisonCase):
    def test_rounding_of_a_uniform_grid(self):
        """K1: largest difference q/2; migration q/2 at a cut on the format's grid, else the distance to the rounding edge."""
        n, q = 40_000, 1 / 32
        scores = (np.arange(n) + 0.5) / n
        rounded = np.floor(scores / q + 0.5) * q
        edge = 0.5 + q / 2                                                # from here on a score is rounded to 0.5 + q
        for cut, expected in ((0.5, q / 2), (0.51, edge - 0.51), (0.53, 0.53 - edge), (0.505, edge - 0.505)):
            code, report = self.compare(scores, rounded, {"thresholds": [{"name": "t", "cut": cut}],
                                                          "tolerances": [{"quantity": "largest_difference", "limit": q / 2}]})
            self.assertEqual(code, 0)
            self.assertAlmostEqual(self.cell(report)["migrated_fraction"]["value"], expected, delta=1.01 / n)
        self.assertLessEqual(report["judged"][0]["value"], q / 2 + 1e-12)
        self.assertGreater(report["judged"][0]["value"], q / 2 - 1 / n)
        code, _ = self.compare(scores, rounded, {"tolerances": [{"quantity": "largest_difference", "limit": 0.99 * q / 2}]})
        self.assertEqual(code, 1)

    def test_random_uniform_scores(self):
        """K2: 200,000 random scores, 5 binomial errors; the limits contain the closed form."""
        rng, n, q = np.random.default_rng(3), 200_000, 1 / 64
        scores = rng.random(n)
        _, report = self.compare(scores, np.floor(scores / q + 0.5) * q, {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY})
        found = self.cell(report)["migrated_fraction"]
        self.assertAlmostEqual(found["value"], q / 2, delta=5 * math.sqrt(q / 2 / n))
        self.assertLess(found["limits"][0], found["value"])
        self.assertAlmostEqual(found["limits"][1] - found["value"], 1.645 * math.sqrt(q / 2 / n), delta=0.1 * math.sqrt(q / 2 / n))

    def test_no_migrated_event_has_an_upper_limit(self):
        """0 of n: upper limit -ln(0.05)/n, so 100 events do not show 1% and 400 do."""
        for n, code in ((100, 3), (400, 0)):
            scores = (np.arange(n) + 0.5) / n
            found, report = self.compare(scores, scores, {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": [
                {"quantity": "migrated_fraction", "limit": 0.01, "class": "all"}]})
            self.assertEqual(found, code, report)
            self.assertAlmostEqual(report["judged"][0]["limits"][1], -math.log(0.05) / n, places=9)

    def test_limits_of_few_and_many_entries(self):
        """Equal entries give the Poisson limits of their number; one small entry says nothing about the size of the next one."""
        from scipy.stats import chi2
        layers = self.tool.Layers(np.full(1000, 0.5))
        for count in (0, 1, 12, 100):
            total, down, up = self.tool.scaled_limits(np.full(count, 0.5), None, layers, 0.95)
            self.assertEqual(total, count / 2)
            self.assertAlmostEqual(total - down, 0.25 * chi2.ppf(0.05, 2 * count) if count else 0.0, places=9)
            self.assertAlmostEqual(total + up, 0.25 * chi2.ppf(0.95, 2 * count + 2), places=9)
        total, _, up = self.tool.scaled_limits(np.array([0.1]), None, self.tool.Layers(np.full(100, 2.0)), 0.95)
        self.assertGreaterEqual(total + up, 2.0 * -math.log(0.05))
        self.assertLess(total + up, 2.0 * chi2.ppf(0.95, 4) / 2)

    def test_size_of_the_next_entry_in_a_layer(self):
        """One entry of 1.0 in a layer of units of 1.9: the next one may be 1.9, so 3.0 of these are the least upper limit."""
        layers = self.tool.Layers(np.append(np.full(999, 1.9), 1.0))
        total, _, up = self.tool.scaled_limits(np.array([1.0]), None, layers, 0.95)
        self.assertGreaterEqual(total + up, 1.9 * -math.log(0.05))

    def test_layers_that_differ_little_change_little(self):
        """Weights 1.0 and 0.49 lie in two layers, 1.0 and 0.51 in one: nearly the same limits, near the normal ones."""
        found = []
        for light in (0.49, 0.51):
            layers = self.tool.Layers(np.repeat([1.0, light], 5000))
            moved = np.repeat([1.0, light], 200)
            value, down, up = self.tool.scaled_limits(moved, moved[::2], layers, 0.95)
            normal = 1.645 * math.sqrt((moved ** 2).sum() + (moved[::2] ** 2).sum())
            found.append((down / normal, up / normal))
        np.testing.assert_allclose(found, 1.0, atol=0.06)

    def test_relative_change_against_a_bootstrap(self):
        """Interval of the relative change against 1,000 replicas of the events, for a small and for a large change."""
        rng, n = np.random.default_rng(37), 20_000
        for shift in (0.0, 0.2):
            scores = rng.random(n)
            moved = scores + rng.normal(shift, 0.02, n)
            _, report = self.compare(scores, moved, {"thresholds": [{"name": "t", "cut": 0.9}], "tolerances": ANY})
            low, high = self.cell(report)["relative_efficiency_change"]["limits"]
            before, after = (np.where(v >= 0.9, 1.0, 0.0) for v in (scores, moved))
            times = [rng.poisson(1.0, n) for _ in range(1000)]
            spread = np.std([(t @ after) / (t @ before) - 1 for t in times], ddof=1)
            self.assertAlmostEqual((high - low) / 2 / 1.645 / spread, 1.0, delta=0.15)

    def test_quantile_limit_needs_299_events(self):
        for n, code in ((298, 3), (299, 0)):
            scores = (np.arange(n) + 0.5) / n
            found, report = self.compare(scores, scores, {"tolerances": [{"quantity": "difference_quantile", "probability": 0.99, "limit": 0.1}]})
            self.assertEqual(found, code)
        self.assertEqual(report["judged"][0]["limits"], [0.0, 0.0])

    def test_quantiles_by_hand(self):
        differences = np.arange(1, 101) / 1000
        _, report = self.compare(np.zeros(100), differences, {"tolerances": ANY})
        found = report["differences"][0]
        self.assertEqual((found["median"], found["quantile_99"], found["largest"]), (0.05, 0.099, 0.1))


class HandMadeTables(ComparisonCase):
    # id, group, label, weight, accepted by the reference, accepted by the quantized model
    ROWS = [("a", "g1", 1, 3.0, 1, 1), ("b", "g1", 1, 2.0, 1, 0), ("c", "g2", 1, -1.0, 0, 1), ("d", "g2", 1, 4.0, 0, 1),
            ("e", "g3", 1, 2.0, 0, 0), ("f", "g3", 0, 5.0, 1, 0), ("g", "g4", 0, -1.0, 1, 1), ("h", "g4", 0, 6.0, 0, 0)]

    def report(self, **settings):
        ids, group, label, weight, before, after = zip(*self.ROWS)
        more = {"label": label, "weight": weight, "run": group}
        return self.compare(np.where(before, 0.9, 0.1), np.where(after, 0.8, 0.2), {
            "label_column": "label", "weight_column": "weight", "thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY, **settings},
            ids=ids, more=more)[1]

    def test_efficiencies_and_migration(self):
        report = self.report()
        signal, background = self.cell(report, label="signal"), self.cell(report, label="background")
        self.assertAlmostEqual(signal["efficiency"]["reference"], float(Fraction(5, 10)), places=14)
        self.assertAlmostEqual(signal["efficiency"]["quantized"], float(Fraction(6, 10)), places=14)
        self.assertAlmostEqual(signal["migrated_fraction"]["value"], float(Fraction(7, 12)), places=14)
        self.assertAlmostEqual(signal["relative_efficiency_change"]["value"], 0.2, places=14)
        self.assertAlmostEqual(signal["relative_rejection_change"]["value"], 5 / 6 - 1, places=14)
        self.assertEqual(signal["migrated_events"], {"gained": 2, "lost": 1})
        self.assertAlmostEqual(background["efficiency"]["reference"], 0.4, places=14)
        self.assertAlmostEqual(background["efficiency"]["quantized"], -0.1, places=14)
        self.assertIsNone(background["relative_rejection_change"]["value"])

    def test_groups_are_one_entry(self):
        """Rows c and d of one group move together by +3; without groups they are two entries of 1 and 4."""
        def cell(events, rows, before, after):
            return self.tool.Cell(self.tool.Members(events, rows), before, after)
        events = {"weight": np.array([r[3] for r in self.ROWS[:5]]), "unit": None}
        before, after = (np.array([bool(r[k]) for r in self.ROWS[:5]]) for k in (4, 5))
        alone = cell(events, np.arange(5), before, after)
        grouped = cell({**events, "unit": np.array([0, 0, 1, 1, 2])}, np.arange(5), before, after)
        self.assertEqual(sorted(alone.moves), [-2.0, -1.0, 4.0])
        self.assertEqual(sorted(grouped.moves), [-2.0, 3.0])
        self.assertEqual(alone.values(), grouped.values())
        with_groups, without = (self.cell(self.report(**s), label="signal") for s in ({"group_column": "run"}, {}))
        self.assertAlmostEqual(with_groups["effective_entries"]["all"], 100 / (25 + 9 + 4), places=12)
        self.assertAlmostEqual(without["effective_entries"]["all"], 100 / (9 + 4 + 1 + 16 + 4), places=12)
        self.assertIsNone(with_groups["efficiency_change"]["limits"])     # five events have no limits

    def test_groups_widen_the_interval(self):
        """Ten copies of every event: with the group column the limits are those of the single events."""
        rng = np.random.default_rng(5)
        before = rng.random(4000)
        after = before + rng.normal(0, 0.05, 4000)
        single = self.compare(before, after, {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY})[1]
        settings = {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY, "group_column": "event"}
        copies = self.compare(np.repeat(before, 10), np.repeat(after, 10), settings, more={"event": np.repeat(np.arange(4000), 10)})[1]
        for quantity in ("migrated_fraction", "efficiency_change", "relative_efficiency_change"):
            np.testing.assert_allclose(self.cell(copies)[quantity]["limits"], self.cell(single)[quantity]["limits"], rtol=1e-9)
        self.assertEqual(copies["differences"][0]["quantile_99_upper_limit"], single["differences"][0]["quantile_99_upper_limit"])


class NumberFormat(ComparisonCase):
    def test_clipped_scores_per_bin(self):
        """S1: exact counts at the end and beyond it, per bin and in the whole sample."""
        rng, n = np.random.default_rng(7), 5000
        scores, place = rng.uniform(-3, 3, n), rng.integers(0, 3, n)
        step, top = 1 / 16, 2 - 1 / 16                                    # fixed<6,2>: -2 to 2 - 2^-4
        stored = np.clip(np.floor(scores / step + 0.5) * step, -2, top)
        code, report = self.compare(scores, stored, {
            "bins": {"column": "energy", "edges": [0, 1, 2, 3]}, "number_format": {"total_bits": 6, "integer_bits": 2, "signed": True},
            "tolerances": [{"quantity": "clipped_fraction", "limit": 0.05}]}, more={"energy": place + 0.5})
        self.assertEqual(code, 1)
        for entry, rows in zip(report["number_format"]["cells"], [np.ones(n, dtype=bool), *(place == b for b in range(3))]):
            self.assertEqual(entry["at_largest"]["events"], int((stored[rows] == top).sum()))
            self.assertEqual(entry["at_smallest"]["events"], int((stored[rows] == -2).sum()))
            beyond = int(((scores[rows] > top + step) | (scores[rows] < -2 - step)).sum())
            self.assertEqual(entry["clipped"], {"events": beyond, "fraction": beyond / rows.sum(), "weighted_fraction": beyond / rows.sum()})
            self.assertEqual(entry["wrapped"]["events"], 0)
        self.assertEqual(report["judged"][0]["value"], report["number_format"]["cells"][0]["clipped"]["fraction"])

    def test_sigmoid_that_reaches_one(self):
        """S2: the float score is 1.0 and the format ends at 1 - 2^-10: at the end, but not clipped."""
        scores = np.array([0.2, 0.5, 0.9, 1.0, 1.0, 1.0])
        largest = 1 - 2.0 ** -10
        stored = np.minimum(np.floor(scores * 1024) / 1024, largest)
        for shape in ({"total_bits": 10, "integer_bits": 0, "signed": False}, {"minimum": 0, "maximum": largest, "step": 2.0 ** -10}):
            _, report = self.compare(scores, stored, {"number_format": shape, "tolerances": [{"quantity": "clipped_fraction", "limit": 0.9}]})
            cell = report["number_format"]["cells"][0]
            self.assertEqual((cell["at_largest"]["events"], cell["clipped"]["events"]), (3, 0))

    def test_ends_from_the_data_are_a_hint_only(self):
        scores = np.linspace(0, 1, 1001)
        clipped = np.minimum(np.round(scores * 100) / 100, 0.8)
        _, report = self.compare(scores, clipped, {"tolerances": ANY})
        found = report["number_format"]
        self.assertNotIn("clipped", found["cells"][0])
        self.assertIn("smallest and largest", found["ends_from"])
        self.assertEqual(found["hint"]["events_at_an_end_that_differ_more_than_any_event_between_the_ends"], int((scores > 0.8051).sum()))
        _, report = self.compare(scores, scores, {"tolerances": ANY})
        self.assertEqual(report["number_format"]["hint"]["events_at_an_end_that_differ_more_than_any_event_between_the_ends"], 0)
        code, report = self.compare(scores, clipped, {"tolerances": [{"quantity": "clipped_fraction", "limit": 0.1}]})
        self.assertEqual(code, 2)
        self.assertIn("declare number_format", report["error"])

    def test_overflow_that_wraps(self):
        """S3: 2.5 in a format that ends below 2 becomes -1.5."""
        scores = np.array([0.0, 1.0, 2.5, -2.5])
        _, report = self.compare(scores, (scores + 2) % 4 - 2, {"number_format": {"total_bits": 8, "integer_bits": 2, "signed": True},
                                                                "tolerances": ANY})
        cell = report["number_format"]["cells"][0]
        self.assertEqual((cell["wrapped"]["events"], cell["clipped"]["events"]), (2, 0))

    def test_everything_beyond_the_range_is_judged(self):
        """S4: overflow that wraps, that gives zero, and a symmetric format that never stores its lowest value."""
        step, scores = 1 / 16, np.linspace(-4, 4, 4001)
        rounded = np.floor(scores / step + 0.5) * step
        over = (rounded > 2 - step) | (rounded < -2)
        beyond = (scores > 2 - step + step) | (scores < -2 - step)        # by more than one step
        stored = {"wrapped": (rounded + 2) % 4 - 2, "other_overflow": np.where(over, 0.0, rounded), "clipped": np.clip(rounded, -2, 2 - step),
                  "symmetric": np.clip(rounded, -2 + step, 2 - step)}
        for kind, values in stored.items():
            code, report = self.compare(scores, values, {"number_format": {"total_bits": 6, "integer_bits": 2, "signed": True},
                                                         "tolerances": [{"quantity": "clipped_fraction", "limit": 0.4}]})
            cell = {key: v["events"] for key, v in report["number_format"]["cells"][0].items() if isinstance(v, dict)}
            expected = dict.fromkeys(("wrapped", "clipped", "other_overflow"), 0)
            if kind == "symmetric":
                expected.update(clipped=int((scores > 2).sum()), other_overflow=int((scores < -2 - step).sum()))
            elif kind == "wrapped":                                       # some come out on their own half of the range
                past = np.where(scores > 0, values < -1.5 * step, values > 0.5 * step)
                at_end = np.where(scores > 0, values == 2 - step, values == -2)
                expected.update(wrapped=int((beyond & past).sum()), clipped=int((beyond & at_end).sum()),
                                other_overflow=int((beyond & ~past & ~at_end).sum()))
            else:
                expected[kind] = int(beyond.sum())
            self.assertEqual(cell["beyond_the_range"], int(beyond.sum()), kind)
            self.assertEqual({key: cell[key] for key in expected}, expected, kind)
            self.assertEqual((code, report["judged"][0]["value"]), (1, beyond.mean()), kind)
            self.assertEqual(any("beyond the range" in w for w in report["warnings"]), kind != "clipped", kind)

    def test_coarse_format_and_events_up_to_one_step_beyond(self):
        """S5: 0 to 2 in a range from 0 to 1 with the step 0.5: events between 1 and 1.5 are reported, those above are judged."""
        scores = np.linspace(0, 2, 2001)
        _, report = self.compare(scores, np.minimum(np.round(scores * 2) / 2, 1.0), {
            "number_format": {"minimum": 0, "maximum": 1, "step": 0.5}, "tolerances": [{"quantity": "clipped_fraction", "limit": 0.9}]})
        cell = report["number_format"]["cells"][0]
        self.assertEqual((cell["up_to_one_step_beyond"]["events"], cell["beyond_the_range"]["events"]), (500, 500))

    def test_score_outside_the_declared_format(self):
        code, report = self.compare([0.5, 3.0], [0.5, 3.0], {"number_format": {"total_bits": 8, "integer_bits": 1, "signed": True},
                                                             "tolerances": ANY})
        self.assertEqual(code, 2)
        self.assertIn("outside the number_format", report["error"])

    def test_long_format_in_single_precision(self):
        """The largest value of fixed<32,1> is 1.0 in single precision: at the end, not outside the format, and on its grid."""
        path = self.folder / "long.npz"
        np.savez(path, id=np.arange(4), score=np.array([0.1, 0.7, 1 - 2.0 ** -31, -1.0], dtype=np.float32))
        reference = self.table("reference.csv", {"id": range(4), "score": [0.1, 0.7, 1.5, -1.0]})
        code, report = self.call(reference, path, {"number_format": {"total_bits": 32, "integer_bits": 1, "signed": True}, "tolerances": ANY})
        self.assertEqual((code, report["warnings"]), (0, []), report.get("error"))
        cell = report["number_format"]["cells"][0]
        self.assertEqual([cell[k]["events"] for k in ("at_smallest", "at_largest", "clipped")], [1, 1, 1])

    def test_integers_and_logits(self):
        """Counts of the smallest step, and logits compared as probabilities with the format on the logit."""
        logits = np.linspace(-6, 6, 241)
        counts = np.clip(np.round(logits * 64), -256, 255)
        shape = {"total_bits": 9, "integer_bits": 3, "signed": True}
        _, report = self.compare(1 / (1 + np.exp(-logits)), counts, {"quantized_unit": 1 / 64, "quantized_transform": "sigmoid", "number_format": shape,
                                                                     "thresholds": [{"name": "t", "cut": 0.9}], "tolerances": ANY})
        cell = report["number_format"]["cells"][0]
        beyond = int(((logits > 255 / 64 + 1 / 64 + 1e-9) | (logits < -4 - 1 / 64 - 1e-9)).sum())
        self.assertEqual(cell["clipped"]["events"], beyond)
        self.assertGreater(beyond, 50)
        self.assertEqual(self.cell(report)["efficiency"]["quantized"], float((counts / 64 >= math.log(9)).mean()))
        code, report = self.compare(np.linspace(0.01, 0.99, 50), np.arange(50), {"tolerances": ANY})
        self.assertIn("declare quantized_unit", report["warnings"][0])

    def test_probability_of_exactly_one_has_no_logit(self):
        """1.0 says only that the logit is at least about 16.6: beyond an end at 8, not beyond one at 32."""
        for integer_bits, clipped in ((4, 2), (6, 0)):
            top = 2.0 ** (integer_bits - 1) - 1 / 64
            _, report = self.compare([0.5, 1.0, 0.0], [0.0, top, -top - 1 / 64], {
                "quantized_transform": "sigmoid", "tolerances": ANY,
                "number_format": {"total_bits": integer_bits + 6, "integer_bits": integer_bits, "signed": True}})
            self.assertEqual(report["number_format"]["cells"][0]["clipped"]["events"], clipped)


class Thresholds(ComparisonCase):
    def test_targets_against_all_cuts(self):
        """T1: the chosen cut is the best of every possible one, for both models, both reaches, with weights of either sign."""
        rng, n = np.random.default_rng(11), 400
        label, weight = rng.integers(0, 2, n), rng.choice([1.0, 2.0, -0.5], n)
        scores = rng.normal(label, 1.0)
        few = np.round(scores * 2) / 2
        for reach, name in (("at-least", "signal"), ("at-most", "background"), ("at-most", "all")):
            _, report = self.compare(scores, few, {
                "label_column": "label", "weight_column": "weight", "tolerances": ANY,
                "thresholds": [{"name": "t", "class": name, "efficiency": 0.3, "reach": reach}]}, more={"label": label, "weight": weight})
            own = {"signal": label == 1, "background": label == 0, "all": label >= 0}[name]
            for side, values in (("reference", scores), ("quantized", few)):
                table = [(v, float(weight[own & (values >= v)].sum() / weight[own].sum())) for v in sorted(set(values.tolist()), reverse=True)]
                if reach == "at-least":
                    lowest, reached = next((v, e) for v, e in table if e >= 0.3)
                else:
                    ok = [pair for i, pair in enumerate(table) if all(e <= 0.3 for _, e in table[:i + 1])]
                    lowest, reached = ok[-1]
                cut = report["thresholds"][0]["cuts"][0][side]
                self.assertAlmostEqual(cut["efficiency"][name], reached, places=12)
                following = max(v for v in values.tolist() if v < lowest)
                self.assertAlmostEqual(cut["score_cut"], (lowest + following) / 2, places=12)
                self.assertEqual(cut["events_at_the_cut"], 0)
                self.assertAlmostEqual(cut["looser_cut"][name], dict(table)[following], places=12)

    def test_reachable_efficiencies(self):
        scores = np.array([0.0, 0.0, 0.0, 0.5, 0.5, 1.0])
        _, report = self.compare(scores, scores, {"tolerances": ANY})
        found = report["reachable_efficiencies"]
        self.assertEqual([(c["score_cut"], round(c["all"], 12)) for c in found["cuts"]], [(0.75, round(1 / 6, 12)), (0.25, 0.5), (0.0, 1.0)])
        self.assertEqual((found["distinct_scores"], found["largest_share_of_events_at_one_score"]), (3, 0.5))
        _, report = self.compare(scores, scores, {"tolerances": ANY, "list_efficiencies": 2})
        self.assertEqual((report["reachable_efficiencies"]["cuts"], report["reachable_efficiencies"]["listed"]), ([], False))

    def test_target_that_no_cut_reaches(self):
        """T2: half of the events share the highest score, so at most 10% means that nothing passes: no usable cut, no verdict on it."""
        scores = np.arange(1000) / 1000
        code, report = self.compare(scores, np.minimum(scores, 0.5), {
            "thresholds": [{"name": "t", "class": "all", "efficiency": 0.1, "reach": "at-most"}],
            "tolerances": [{"quantity": "efficiency_change", "class": "all", "limit": 0.2}]})
        self.assertEqual(code, 3)
        self.assertIn("no usable cut: nothing passes in the quantized model", report["judged"][0]["reason"])
        cut = report["thresholds"][0]["cuts"][0]["quantized"]
        self.assertEqual((cut["score_cut"], cut["passes"]), (None, "nothing"))
        self.assertAlmostEqual(cut["looser_cut"]["all"], 0.5)
        self.assertAlmostEqual(report["judged"][0]["value"], -0.1)

    def test_an_event_on_the_cut_passes(self):
        _, report = self.compare([0.2, 0.5, 0.8], [0.2, 0.5, 0.8], {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY})
        cut = report["thresholds"][0]["cuts"][0]["quantized"]
        self.assertEqual((cut["efficiency"]["all"], cut["events_at_the_cut"]), (2 / 3, 1))

    def test_single_precision_scores_at_the_cut(self):
        """0.7 in single precision lies below 0.7; it is on the cut 0.7 all the same."""
        stored = np.array([0.1, 0.7, 0.9], dtype=np.float32)
        path = self.folder / "single.npz"
        np.savez(path, id=np.arange(3), score=stored)
        _, report = self.call(path, path, {"thresholds": [{"name": "t", "cut": 0.7}], "tolerances": ANY})
        self.assertAlmostEqual(self.cell(report)["efficiency"]["reference"], 2 / 3)

    def test_cuts_per_bin(self):
        """Another cut per bin, declared or chosen; an event outside the bins has none."""
        rng, n = np.random.default_rng(13), 3000
        energy = rng.uniform(0, 3, n)
        scores = rng.random(n) * (1 + (energy > 1))
        bins = {"column": "energy", "edges": [0, 1, 2]}
        _, report = self.compare(scores, scores + 0.01, {"bins": bins, "tolerances": ANY, "thresholds": [
            {"name": "t", "cut": [0.4, 0.9], "quantized_cut": [0.41, 0.91]},
            {"name": "own", "class": "all", "efficiency": 0.25, "reach": "at-most", "per_bin": True}]}, more={"energy": energy})
        for number, cut in enumerate((0.4, 0.9)):
            inside = (energy >= number) & (energy < number + 1)
            self.assertAlmostEqual(self.cell(report, number=number)["efficiency"]["reference"], float((scores[inside] >= cut).mean()), places=12)
            chosen = self.cell(report, "own", number=number)["efficiency"]["reference"]
            self.assertLessEqual(chosen, 0.25)
            self.assertGreater(chosen, 0.25 - 1 / inside.sum())
        outside = int((energy >= 2).sum())
        self.assertEqual(report["thresholds"][0]["events_without_a_cut"], outside)
        self.assertEqual(self.cell(report)["events"], n - outside)

    def test_error_of_a_chosen_cut_is_wider(self):
        """The interval covers every pair of cuts that may be right: more than the error at fixed cuts."""
        rng, n = np.random.default_rng(17), 4000
        scores = rng.random(n)
        moved = scores + rng.normal(0, 0.1, n)
        cuts = {"thresholds": [{"name": "t", "class": "background", "efficiency": 0.2, "reach": "at-most"}]}
        label = rng.integers(0, 2, n)
        _, target = self.compare(scores, moved, {**cuts, "label_column": "label", "tolerances": ANY}, more={"label": label})
        chosen = target["thresholds"][0]["cuts"][0]
        _, fixed = self.compare(scores, moved, {"label_column": "label", "tolerances": ANY, "thresholds": [
            {"name": "t", "cut": chosen["reference"]["score_cut"], "quantized_cut": chosen["quantized"]["score_cut"]}]}, more={"label": label})
        widths = [np.ptp(self.cell(r, label="signal")["efficiency_change"]["limits"]) for r in (target, fixed)]
        self.assertEqual(self.cell(target, label="signal")["efficiency"], self.cell(fixed, label="signal")["efficiency"])
        self.assertGreater(widths[0], 1.1 * widths[1])

    def threshold(self, reference, quantized, target=0.1, reach="at-most", weight=None, unit=None):
        n = len(reference)
        events = {"class": np.zeros(n, dtype=int), "weight": np.ones(n) if weight is None else weight, "bin": np.zeros(n, dtype=int),
                  "unit": unit, "reference": reference, "quantized": quantized}
        entry = {"name": "t", "per_bin": False, "target": {"class": "all", "efficiency": target, "reach": reach}}
        return self.tool.Threshold(entry, events, {"classes": {"signal": ["1"]}, "bins": None})

    def test_cuts_that_may_be_right(self):
        """1,000 events, target 10%: cuts within about z binomial errors of 100 events stay, not more; groups of 4 double the error."""
        rng, z = np.random.default_rng(43), 2.0
        level, error = 0.5 * (1 + math.erf(z / math.sqrt(2))), math.sqrt(1000 * 0.1 * 0.9)
        scores = rng.random(1000)
        for goal, centre in ((0.1, 100), (0.9, 900)):
            for reach in ("at-most", "at-least"):
                threshold = self.threshold(scores, scores, goal, reach)
                kept = threshold.ladders["reference"][0].compatible(np.ones(1000), None, goal, reach, centre, level)
                self.assertTrue(kept[0] <= centre - 1.6 * error and kept[-1] >= centre + 1.6 * error, (goal, reach, kept[0], kept[-1]))
                self.assertTrue(kept[0] >= centre - 2.8 * error and kept[-1] <= centre + 2.8 * error, (goal, reach, kept[0], kept[-1]))
        together = np.repeat(rng.random(250), 4) + np.tile(np.arange(4) * 1e-9, 250)
        alone, grouped = (self.tool.Ladder(together).compatible(np.ones(1000), unit, 0.1, "at-most", 100, level)
                          for unit in (None, np.repeat(np.arange(250), 4)))
        self.assertAlmostEqual(np.ptp(grouped) / np.ptp(alone), 2.0, delta=0.4)

    def test_interval_is_the_hull_over_all_pairs(self):
        """Few levels: every pair of cuts tried here one by one, with 0.4 of the error for the six tests and 0.6 for the limits."""
        rng, n, inner, choice = np.random.default_rng(47), 3000, 1 - 0.05 * 0.6, 1 - 0.05 * 0.4 / 6
        scores = rng.random(n)
        reference, quantized = np.round(scores * 60) / 60, np.round((scores + rng.normal(0, 0.03, n)) * 40) / 40
        for reach, a, b in (("at-most", 1, 0), ("at-least", 0, 1)):
            threshold = self.threshold(reference, quantized, 0.25, reach)
            first, second = (threshold.ladders[s][0] for s in ("reference", "quantized"))
            ranks, members = (first.ranks(), second.ranks()), self.tool.Members(threshold.events, np.arange(n))

            def change(i, j):
                return self.tool.Cell(members, ranks[0] <= i, ranks[1] <= j)
            hull, dropped = [], 0
            for i in first.compatible(np.ones(n), None, 0.25, reach, threshold.passing["reference"][0], choice):
                for j in second.compatible(np.ones(n), None, 0.25, reach, threshold.passing["quantized"][0], choice):
                    if change(i + a, j - b).limits("efficiency_change", choice)[0] > 0 or change(i - b, j + a).limits("efficiency_change", choice)[1] < 0:
                        dropped += 1
                    else:
                        hull.append(change(i, j).limits("efficiency_change", inner))
            _, before, after = threshold.decisions()
            found = threshold.limits(self.tool.Cell(members, before, after), None, 0.95)["efficiency_change"]
            self.assertGreater(dropped, 0)
            np.testing.assert_allclose(found, (min(h[0] for h in hull), max(h[1] for h in hull)), atol=1e-12)

    def test_identical_models_pass_at_a_target(self):
        """U9, short: the correlation of the two choices is used."""
        rng, n = np.random.default_rng(53), 20_000
        label = np.arange(n) % 2
        scores = rng.normal(2.0 * label, 1.0)
        code, report = self.compare(scores, scores, {"label_column": "label", "thresholds": [
            {"name": "t", "class": "background", "efficiency": 0.01, "reach": "at-most"}], "tolerances": [
                {"quantity": "efficiency_change", "class": "signal", "limit": 0.03}]}, more={"label": label})
        self.assertEqual(code, 0, report["judged"])

    def test_target_with_too_few_events_has_no_verdict(self):
        """T2: the rarer side of the target must hold 10 times the largest weight of an event or group."""
        rng = np.random.default_rng(59)
        weight = np.ones(2000)
        for efficiency, extra, code in ((0.004, {}, 3), (0.996, {}, 3), (0.02, {}, 0), (0.02, {"weight": np.append(weight[1:], 5.0)}, 3),
                                        (0.02, {"run": np.repeat(np.arange(400), 5)}, 3)):
            scores = rng.random(2000)
            settings = {"weight": {"weight_column": "weight"}, "run": {"group_column": "run"}}.get(next(iter(extra), None), {})
            found, report = self.compare(scores, scores, {**settings, "thresholds": [
                {"name": "t", "class": "all", "efficiency": efficiency, "reach": "at-most"}],
                "tolerances": [{"quantity": "efficiency_change", "class": "all", "limit": 0.2}]}, more=extra)
            self.assertEqual(found, code, (efficiency, list(extra), report["judged"]))
            if code:
                self.assertIn("largest weight of an event or group", report["judged"][0]["reason"])


class UnequalWeights(ComparisonCase):
    """L-1: heavy events, or whole groups, that did not migrate here may do so in another sample."""
    HEAVY = -math.log(0.05)                                               # upper limit of an expected number when none is seen

    def sample(self, heavy=40, n=2000, value=50.0):
        """40 light events with a score that migrates, none of the heavy ones."""
        scores, moved = np.linspace(0.6, 0.9, n), np.linspace(0.6, 0.9, n)
        moved[:40] = 0.4
        return scores, moved, np.append(np.ones(n - heavy), np.full(heavy, value))

    def test_heavy_events_that_did_not_migrate(self):
        scores, moved, weight = self.sample()
        quantities = ("migrated_fraction", "efficiency_change")
        code, report = self.compare(scores, moved, {"weight_column": "weight", "thresholds": [{"name": "t", "cut": 0.5}], "tolerances": [
            {"quantity": q, "class": "all", "limit": 0.03} for q in quantities]}, more={"weight": weight})
        self.assertEqual(code, 3)
        total, cell = weight.sum(), self.cell(report)
        self.assertGreaterEqual(cell["migrated_fraction"]["limits"][1], (40 + self.HEAVY * 50) / total)
        self.assertLessEqual(cell["efficiency_change"]["limits"][0], -(40 + self.HEAVY * 50) / total)
        self.assertGreaterEqual(cell["efficiency_change"]["limits"][1], (self.HEAVY * 50 - 40) / total)
        self.assertLess(cell["migrated_fraction"]["limits"][1], 2 * (40 + self.HEAVY * 50) / total)

    def test_heavy_events_that_are_not_beyond_the_range(self):
        scores, _, weight = self.sample()
        scores[:40] = 1.5
        code, report = self.compare(scores, np.minimum(np.round(scores * 64) / 64, 63 / 64), {
            "weight_column": "weight", "number_format": {"total_bits": 6, "integer_bits": 0, "signed": False},
            "tolerances": [{"quantity": "clipped_fraction", "class": "all", "limit": 0.03}]}, more={"weight": weight})
        self.assertEqual(code, 3)
        self.assertGreaterEqual(report["judged"][0]["limits"][1], (40 + self.HEAVY * 50) / weight.sum())

    def test_whole_groups_that_did_not_migrate(self):
        n = 2000
        scores, moved = np.full(n, 0.9), np.full(n, 0.9)
        moved[::50] = 0.1                                                 # single events of 40 of the 200 groups
        _, report = self.compare(scores, moved, {"group_column": "run", "thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY},
                                 more={"run": np.repeat(np.arange(n // 10), 10)})
        self.assertGreaterEqual(self.cell(report)["migrated_fraction"]["limits"][1], (40 + self.HEAVY * 10) / n)

    def test_a_few_heavy_events_carry_the_cell(self):
        scores, moved, weight = self.sample(heavy=5, value=1e5)
        code, report = self.compare(scores, moved, {"weight_column": "weight", "thresholds": [{"name": "t", "cut": 0.5}], "tolerances": [
            {"quantity": "migrated_fraction", "class": "all", "limit": 0.9}]}, more={"weight": weight})
        self.assertEqual((code, report["judged"][0]["limits"]), (3, None))
        self.assertIn("a few heavy ones carry it", report["judged"][0]["reason"])

    def test_unit_of_the_weights(self):
        """L2-1: only ratios of weights count, so another unit, even near the ends of double precision, gives the same report."""
        scores, moved, weight = self.sample(n=1000)
        moved[100:140], weight[::7] = np.nextafter(moved[100:140], 0), -weight[::7] / 4
        reports = []
        for power in (0, 515, 1010, -1000):                               # factors of about 1e155, 1e304 and 1e-301
            reports.append(self.compare(scores, moved, {
                "weight_column": "weight", "group_column": "run",
                "thresholds": [{"name": "t", "cut": 0.5}, {"name": "u", "class": "all", "efficiency": 0.5, "reach": "at-most"}],
                "tolerances": [{"quantity": "migrated_fraction", "class": "all", "limit": 0.2, "thresholds": ["t"]},
                               {"quantity": "efficiency_change", "class": "all", "limit": 0.6}]},
                more={"weight": np.ldexp(weight, power), "run": np.arange(len(weight)) // 2}))
            reports[-1][1].pop("inputs")                                  # holds the hash of the file
        self.assertEqual(reports[0][0], 0, reports[0][1])
        for found in reports[1:]:
            self.assertEqual(found, reports[0])

    def test_upper_limit_in_toys(self):
        """U5, short: 300 samples with 2% of weight 50 and 5% migration; the upper limit is below the truth in at most 7%."""
        rng, missed = np.random.default_rng(61), 0
        for _ in range(300):
            weight = np.where(rng.random(2000) < 0.02, 50.0, 1.0)
            cell = self.tool.Cell(self.tool.Members({"weight": weight, "unit": None}, np.arange(2000)), np.zeros(2000, dtype=bool), rng.random(2000) < 0.05)
            missed += cell.limits("migrated_fraction", 0.95)[1] < 0.05
        self.assertLessEqual(missed, 21)


class Input(ComparisonCase):
    RULES = {"label_column": "label", "weight_column": "weight", "bins": {"column": "energy", "edges": [0, 0.5, 1]},
             "thresholds": [{"name": "t", "cut": 0.5}, {"name": "u", "class": "signal", "efficiency": 0.6, "reach": "at-least"}],
             "tolerances": [{"quantity": "efficiency_change", "class": "signal", "limit": 0.1}]}

    def sample(self, n=300):
        rng = np.random.default_rng(19)
        scores = rng.random(n)
        return {"id": np.arange(n), "score": scores, "label": rng.integers(0, 2, n), "weight": rng.choice([1.0, 2.0, -0.5], n),
                "energy": rng.random(n)}, np.round(scores * 16) / 16

    def results(self, report):
        return json.dumps([report[k] for k in ("verdict", "judged", "differences", "thresholds", "reachable_efficiencies")])

    def test_order_formats_and_kinds_of_ids(self):
        """I2: same result for shuffled rows, text, integer and float ids, extra columns, .npz and Parquet."""
        table, stored = self.sample()
        n = len(stored)
        reference = self.table("reference.csv", table)
        _, first = self.call(reference, self.table("plain.csv", {"id": table["id"], "score": stored}), self.RULES)
        mixed = np.random.default_rng(23).permutation(n)
        files = [self.table("mixed.csv", {"note": ["x"] * n, "score": stored[mixed], "id": table["id"][mixed]}),
                 self.table("decimal.csv", {"id": table["id"][mixed].astype(float), "score": stored[mixed]})]
        for name, ids in (("integer", table["id"]), ("decimal", table["id"].astype(float)), ("text", table["id"].astype(str))):
            files.append(self.folder / f"{name}.npz")
            np.savez(files[-1], id=ids[mixed], score=stored[mixed].astype(np.float32), other=np.zeros((n, 2)))
        try:
            import pyarrow
            import pyarrow.parquet
        except ImportError:
            pass
        else:
            files.append(self.folder / "table.parquet")
            pyarrow.parquet.write_table(pyarrow.table({"id": table["id"][mixed], "score": stored[mixed]}), files[-1])
        for path in files:
            _, report = self.call(reference, path, self.RULES)
            self.assertEqual(self.results(report), self.results(first), path.name)

    def test_large_and_padded_ids(self):
        """Ids that agree as floats only are different; 007 and 7 as well."""
        for ids, others in ((["9007199254740993"], ["9007199254740992"]), (["007"], ["7"])):
            code, report = self.call(self.table("a.csv", {"id": ids, "score": [0.5]}), self.table("b.csv", {"id": others, "score": [0.5]}),
                                     {"tolerances": ANY})
            self.assertEqual(code, 2)
            self.assertIn("different events", report["error"])

    def test_different_or_repeated_events(self):
        """I1 (acceptance): another id, a lost event, a repeated id."""
        table, stored = self.sample()
        reference = self.table("reference.csv", table)
        other = table["id"].copy()
        other[5] = 5000
        for ids, scores, text in ((other, stored, "different events"), (table["id"][1:], stored[1:], "different events"),
                                  (np.append(table["id"][1:], 7), stored, "repeated")):
            code, report = self.call(reference, self.table("other.csv", {"id": ids, "score": scores}), self.RULES)
            self.assertEqual((code, report["status"]), (2, "rejected"))
            self.assertIn(text, report["error"])

    def test_columns_of_both_files_must_agree(self):
        table, stored = self.sample()
        reference = self.table("reference.csv", table)
        for column in ("label", "weight", "energy"):
            values = np.asarray(table[column], dtype=float).copy()
            code, _ = self.call(reference, self.table("same.csv", {"id": table["id"], "score": stored, column: values}), self.RULES)
            self.assertNotEqual(code, 2)
            values[3] = 1 - values[3]
            code, report = self.call(reference, self.table("other.csv", {"id": table["id"], "score": stored, column: values}), self.RULES)
            self.assertEqual(code, 2)
            self.assertIn(column, report["error"])

    def test_missing_and_infinite_scores(self):
        """Refused unless declared; left out they are counted, and nothing left gives no verdict."""
        ids, scores = np.arange(400), np.arange(400) / 400
        reference = self.table("reference.csv", {"id": ids, "score": scores})
        rules = {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": [{"quantity": "migrated_fraction", "class": "all", "limit": 0.05}]}
        partly, empty = scores.copy(), np.full(400, np.nan)
        partly[:7] = np.nan
        for values, expected in ((partly, 0), (empty, 3)):
            path = self.folder / "gaps.npz"
            np.savez(path, id=ids, score=values)
            self.assertEqual(self.call(reference, path, rules)[0], 2)
            code, report = self.call(reference, path, {**rules, "missing_score": "leave-out"})
            self.assertEqual(code, expected, report)
            self.assertEqual(report["inputs"]["missing_scores"]["in_one_file_only"], int(np.isnan(values).sum()))
            self.assertIn("one model only", report["warnings"][0])
        self.assertEqual(report["verdict"], "inconclusive")
        partly[0] = np.inf
        np.savez(path, id=ids, score=partly)
        self.assertIn("infinite", self.call(reference, path, {**rules, "missing_score": "leave-out"})[1]["error"])

    def test_labels(self):
        """1, "1", 1.0 and true are one label; an unnamed label is refused."""
        scores = np.linspace(0, 1, 8)
        rules = {"label_column": "label", "thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY}
        for label in ([1, 0] * 4, [1.0, 0.0] * 4, ["1", "0"] * 4):
            _, report = self.compare(scores, scores, rules, more={"label": label})
            self.assertEqual(self.cell(report, label="signal")["events"], 4)
        code, report = self.compare(scores, scores, rules, more={"label": [1, 0, 2, 0] * 2})
        self.assertEqual(code, 2)
        self.assertIn("['2']", report["error"])
        _, report = self.compare(scores, scores, {**rules, "classes": {"proton": [0], "light": ["1", 2]}}, more={"label": [1, 0, 2, 0] * 2})
        self.assertEqual(self.cell(report, label="light")["events"], 4)
        _, report = self.compare(scores, scores, {**rules, "other_labels": [2]}, more={"label": [1, 0, 2, 0] * 2})
        self.assertEqual((report["inputs"]["left_out_by_label"], report["inputs"]["compared"]), (2, 6))

    def test_scored_samples_with_sidecars(self):
        """I3: the fixture against itself, a changed model, another fold rule, a file that does not fit its sidecar."""
        source = checks.FIXTURES / "scored_sample.csv"
        self.assertEqual(checks.score_pair_problems(source, source), [])
        rules = {"tolerances": ANY, "missing_score": "leave-out", "label_column": "label"}
        for name in ("first.csv", "second.csv"):
            shutil.copy(source, self.folder / name)
            shutil.copy(f"{source}.json", self.folder / f"{name}.json")
        first, second = self.folder / "first.csv", self.folder / "second.csv"
        side = json.loads(Path(f"{second}.json").read_text(encoding="utf-8"))
        Path(f"{second}.json").write_text(json.dumps({**side, "model_hash": "sha256:" + "c" * 64}), encoding="utf-8")
        code, report = self.call(first, second, {**rules, "score_column": "calibrated_score"})
        self.assertEqual(code, 0, report)
        self.assertNotEqual(report["inputs"]["reference"]["model_hash"], report["inputs"]["quantized"]["model_hash"])
        self.assertEqual(report["input_status_labels"], ["synthetic"])
        for change in ({"fold_rule": {**side["fold_rule"], "k": 3}}, {"score_kind": "value"}, {"scores_sha256": "sha256:" + "0" * 64},
                       {"sample_kind": "data", "region": None}, {"rows": 11}):
            Path(f"{second}.json").write_text(json.dumps({**side, **change}), encoding="utf-8")
            self.assertEqual(self.call(first, second, rules)[0], 2, change)

    def test_file_of_another_tool(self):
        source, other = checks.FIXTURES / "scored_sample.csv", checks.FIXTURES / "scored_sample_other_tool.csv"
        self.assertEqual(checks.score_pair_problems(source, other), [])
        code, report = self.call(source, other, {"tolerances": ANY, "missing_score": "leave-out"})
        self.assertEqual(code, 0, report)
        self.assertEqual((report["inputs"]["quantized"]["model_hash"], report["inputs"]["quantized"]["sidecar"]), (None, "without a sidecar"))
        self.assertIn("fold_rule", report["inputs"]["not_checked"])


class Verdicts(ComparisonCase):
    def test_configurations_that_are_refused(self):
        """E1: exit 2, a message, no traceback; a missing tolerance is asked for."""
        cut = [{"name": "t", "cut": 0.5}]
        change = {"quantity": "efficiency_change", "class": "all"}
        cases = [({}, "declare the tolerances"), ({"tolerances": []}, "at least one"), ({"tolerances": [{"quantity": "auc", "limit": 1}]}, "unknown"),
                 ({"tolerances": [change], "thresholds": cut}, "declare a limit"), ({"tolerances": [{**change, "limit": 0.1}]}, "thresholds"),
                 ({"tolerances": [{**change, "limit": 0.1, "class": "signal"}], "thresholds": cut}, "unknown class"),
                 ({"tolerances": [{**change, "limit": 0.1, "thresholds": ["x"]}], "thresholds": cut}, "declared are"),
                 ({"tolerances": [{**change, "limit": 0}], "thresholds": cut}, "limit of 0"),
                 ({"tolerances": [{**change, "limit": -1}], "thresholds": cut}, "not below 0"), ({"tolerances": ANY, "treshold": 1}, "unknown keys"),
                 ({"tolerances": ANY, "thresholds": cut * 2}, "repeated name"), ({"tolerances": ANY, "quantized_unit": 0}, "quantized_unit"),
                 ({"tolerances": ANY, "thresholds": [{"name": "t", "class": "all", "efficiency": 0.1}]}, "reach"),
                 ({"tolerances": ANY, "number_format": {"minimum": 0, "maximum": 1}}, "step"), ('{"tolerances": NaN}', "JSON number"),
                 ('{"tolerances": [], "tolerances": []}', "repeated key"), ("[1]", "object"),
                 ({"tolerances": ANY, "label_column": "nowhere"}, "no file has")]
        for document, text in cases:
            code, report = self.compare([0.1, 0.9], [0.1, 0.9], document)
            self.assertEqual((code, report["status"]), (2, "rejected"), document)
            self.assertIn(text, report["error"])

    def test_configuration_of_the_page_runs(self):
        """The example of the reference page is accepted and judged as written."""
        page = (ROOT / "skills/hep-ml/references/ml-analysis-validation-and-deployment.md").read_text(encoding="utf-8")
        document = json.loads(page.split("```json\n")[1].split("```")[0])
        rng, n = np.random.default_rng(41), 6000
        label = np.arange(n) % 2
        scores = 1 / (1 + np.exp(-rng.normal(6 * label - 3, 1)))
        stored = np.minimum(np.round(scores * 2 ** 15) / 2 ** 15, 1 - 2.0 ** -15)
        more = {"label": label, "weight": np.ones(n), "energy": rng.uniform(0, 100, n)}
        code, report = self.compare(scores, stored, document, more=more)
        self.assertIn(code, (0, 3), report.get("error"))
        self.assertEqual({r["verdict"] for r in report["judged"] if r["quantity"] == "efficiency_change"}, {"pass"})

    def test_empty_cells_never_pass(self):
        """E2: an empty bin and a class without events; leave-out covers bins only."""
        scores = np.arange(1000) / 1000
        rules = {"bins": {"column": "energy", "edges": [0, 1, 2]}, "label_column": "label", "thresholds": [{"name": "t", "cut": 0.5}],
                 "tolerances": [{"quantity": "migrated_fraction", "class": "signal", "limit": 0.1}]}
        more = {"energy": np.full(1000, 0.5), "label": np.ones(1000, dtype=int)}
        code, report = self.compare(scores, scores, rules, more=more)
        self.assertEqual(code, 3)
        self.assertEqual([(r["verdict"], r["reason"]) for r in report["judged"]], [("pass", None), ("pass", None), ("inconclusive", "no event")])
        code, report = self.compare(scores, scores, {**rules, "empty_bins": "leave-out"}, more=more)
        self.assertEqual((code, len(report["judged"])), (0, 2))
        self.assertIn("not judged", report["warnings"][-1])
        background = {**rules, "empty_bins": "leave-out", "tolerances": [{"quantity": "migrated_fraction", "class": "background", "limit": 0.1}]}
        self.assertEqual(self.compare(scores, scores, background, more=more)[0], 3)
        self.assertEqual(self.call(self.table("a.csv", {"id": [], "score": []}), self.table("b.csv", {"id": [], "score": []}), {"tolerances": ANY})[0], 3)

    def test_a_cut_that_separates_nothing(self):
        """A cut beyond all scores migrates nothing; that shows nothing."""
        scores = np.arange(5000) / 5000
        for cut in (7.0, -7.0):
            code, report = self.compare(scores, scores, {"thresholds": [{"name": "t", "cut": cut}], "tolerances": [
                {"quantity": q, "class": "all", "limit": 0.1} for q in ("migrated_fraction", "efficiency_change")]})
            self.assertEqual(code, 3)
            self.assertIn("nothing was compared", report["judged"][0]["reason"])

    def test_few_accepted_events_have_no_ratio(self):
        scores = np.arange(1000) / 1000
        code, report = self.compare(scores, scores, {"thresholds": [{"name": "t", "cut": 0.995}], "tolerances": [
            {"quantity": "relative_rejection_change", "class": "all", "limit": 0.9}]})
        self.assertEqual(code, 3)
        self.assertIn("effective entries", report["judged"][0]["reason"])

    def test_one_sided_tolerance(self):
        """The rate may fall but not rise."""
        scores = np.arange(10_000) / 10_000
        for shift, code in ((-0.02, 0), (0.02, 1)):
            found, _ = self.compare(scores, scores + shift, {"thresholds": [{"name": "t", "cut": 0.9}], "tolerances": [
                {"quantity": "relative_efficiency_change", "class": "all", "maximum": 0.05}]})
            self.assertEqual(found, code)

    def test_noise_does_not_fail_identical_models(self):
        """V1, short: the same events with independent small noise, ten bins; never fail, and no pass from the central value."""
        rng = np.random.default_rng(29)
        for _ in range(10):
            scores = rng.random(2000)
            code, report = self.compare(scores, scores + rng.normal(0, 0.02, 2000), {
                "bins": {"column": "energy", "edges": list(range(11))}, "thresholds": [{"name": "t", "cut": 0.5}],
                "tolerances": [{"quantity": "efficiency_change", "class": "all", "limit": 0.02}]}, more={"energy": rng.uniform(0, 10, 2000)})
            self.assertEqual(code, 3)
            for entry in report["judged"]:
                self.assertEqual(entry["verdict"] == "pass", entry["limits"][0] >= -0.02 and entry["limits"][1] <= 0.02)

    def test_many_cells_use_a_stricter_level_for_fail(self):
        scores = np.linspace(0, 1, 100)
        rules = {"bins": {"column": "energy", "edges": [0, 1, 2]}, "thresholds": [{"name": "t", "cut": 0.5}],
                 "tolerances": [{"quantity": "efficiency_change", "class": "all", "limit": 0.1}]}
        _, report = self.compare(scores, scores, rules, more={"energy": np.arange(100) % 2})
        self.assertAlmostEqual(report["confidence_level_of_fail"], 1 - 0.05 / 3)

    def test_only_shared_noise_counts(self):
        """The interval of the change shrinks with the migrated share; two independent samples would give 0.0083 here."""
        rng, n = np.random.default_rng(31), 20_000
        scores = rng.random(n)
        moved = scores + rng.normal(0, 0.01, n)
        _, report = self.compare(scores, moved, {"thresholds": [{"name": "t", "cut": 0.5}], "tolerances": ANY})
        count = sum(self.cell(report)["migrated_events"].values())
        low, high = self.cell(report)["efficiency_change"]["limits"]
        self.assertAlmostEqual((high - low) / 2, 1.645 * math.sqrt(count) / n, delta=0.1 * math.sqrt(count) / n)
        self.assertLess((high - low) / 2, 0.0083 / 4)

    def test_command_line(self):
        """A missing file exits 2 with JSON and a valid call writes nothing."""
        import subprocess
        path = self.table("a.csv", {"id": [1, 2], "score": [0.25, 0.5]})
        settings = self.folder / "rules.json"
        settings.write_text(json.dumps({"tolerances": [{"quantity": "largest_difference", "limit": 0}]}), encoding="utf-8")
        before = sorted(self.folder.iterdir())
        for quantized, code in ((path, 0), (self.folder / "none.csv", 2)):
            res = subprocess.run([sys.executable, "-B", str(SCRIPT), "--reference", str(path), "--quantized", str(quantized), "--tolerances",
                                  str(settings), "--status", "synthetic"], capture_output=True, text=True, cwd=self.folder, timeout=300)
            self.assertEqual(res.returncode, code, res.stderr)
            self.assertEqual(json.loads(res.stdout)["status_label"], "synthetic")
            self.assertNotIn("Traceback", res.stderr)
        self.assertEqual(sorted(self.folder.iterdir()), before)


if __name__ == "__main__":
    unittest.main()
