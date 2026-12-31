"""Lane Q3: the page data-strategy.md and its section "Training labels from data", with the summary in the decorrelation page.

Commands, configuration and formulas are taken from the pages and run or evaluated as printed. Expected values come from closed
forms and from samples with known truth. The numbers from toys and the statements of publications are compared with their records by
docs/dev/hep-ml/lanes/q3/studies/check_records.py.
"""
import csv
import importlib.util
import json
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from scipy.stats import norm, rankdata

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

ROOT = checks.ML.parents[1]
DATA_PAGE = checks.ML / "references" / "data-strategy.md"
SUMMARY_PAGE = checks.ML / "references" / "ml-analysis-decorrelation-and-systematics.md"
HAS_XGB = importlib.util.find_spec("xgboost") is not None
MU = np.array([0.5, 0.4, 0.3, 0.0])
FEATURES = ["x0", "x1", "x2", "x3"]


def flat(text):
    return re.sub(r"\s+", " ", text)


def section(page, heading):
    """Text below a heading, down to the next heading of the same or a higher level."""
    level = len(heading.split(" ")[0])
    found = re.search(rf"^{re.escape(heading)}\n(.*?)(?=^#{{1,{level}}} |\Z)", page.read_text(encoding="utf-8"), re.S | re.M)
    if not found:
        raise AssertionError(f"{page.name} has no heading {heading!r}")
    return found.group(1)


def commands(text):
    """The commands of all code blocks, as lists of arguments that can be run."""
    found = []
    for block in re.findall(r"^```\n(.*?)^```", text, re.S | re.M):
        for line in re.sub(r" && +(?=python3 )", "\n", block.replace("\\\n", " ")).splitlines():
            if line.startswith("python3 "):
                found.append([sys.executable, *(a.replace("PLUGIN", str(ROOT)) for a in shlex.split(line.replace("<plugin root>", "PLUGIN"))[1:])])
    return found


def run(command, folder):
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, timeout=600)


def auc(one, two):
    ranks = rankdata(np.concatenate([one, two]))
    return (ranks[:len(one)].sum() - len(one) * (len(one) + 1) / 2) / (len(one) * len(two))


def write_table(path, x, first_id=1, weight=None):
    columns = np.column_stack([np.arange(first_id, first_id + len(x)), x, np.ones(len(x)) if weight is None else weight])
    np.savetxt(path, columns, delimiter=",", header=",".join(["id", *FEATURES, "weight"]), comments="", fmt="%.9g")


class ContaminationTests(unittest.TestCase):
    def setUp(self):
        self.text = section(DATA_PAGE, "### Contaminated control samples")

    def printed(self, name):
        """The formula of the page as a function."""
        source = re.search(rf"^{name} = (.+)$", self.text, re.M).group(1)
        return lambda e1, e2, c1, c2: eval(source, {"__builtins__": {}}, {"e1": e1, "e2": e2, "c1": c1, "c2": c2})  # noqa: S307

    def mixture(self, ratio, c1, c2):
        source = re.search(r"have the ratio `([^`]+)`", flat(self.text)).group(1).replace(") L", ") * L").replace("c2 L", "c2 * L")
        return eval(source, {"__builtins__": {}}, {"L": ratio, "c1": c1, "c2": c2})  # noqa: S307

    def test_the_order_of_the_events_is_that_of_the_pure_classes(self):
        pure = np.sort(np.exp(2 * np.random.default_rng(1).normal(size=(100_000, 4)) @ MU))
        for c1, c2 in ((0.1, 0.1), (0.3, 0.05), (0.0, 0.6)):
            mixed = self.mixture(pure, c1, c2)
            self.assertTrue((np.diff(mixed) >= 0).all())
            # density ratio of the two samples, written down independently
            np.testing.assert_allclose(mixed, ((1 - c1) * pure + c1) / (c2 * pure + (1 - c2)), rtol=1e-12)
            back = (mixed * (1 - c2) - c1) / ((1 - c1) - mixed * c2)
            np.testing.assert_allclose(back, pure, rtol=1e-9)
        self.assertTrue((np.diff(self.mixture(pure, 0.6, 0.6)) <= 0).all())         # c1 + c2 above 1 turns the order round

    def test_condition_of_the_theorem(self):
        low, relation, high = re.search(r"which rises with L as long as (c1 \+ c2) ([<>]) (1)\.", flat(self.text)).groups()
        pure = np.array([0.5, 2.0])
        for c1, c2 in ((0.1, 0.2), (0.7, 0.2), (0.7, 0.4), (0.9, 0.9)):
            stated = eval(f"{low} {relation} {high}", {"__builtins__": {}}, {"c1": c1, "c2": c2})  # noqa: S307
            self.assertEqual(stated, bool(np.diff(self.mixture(pure, c1, c2))[0] > 0), (c1, c2))
        self.assertIn("when both samples hold the same two classes with the same feature distributions, and the contaminations add up to less than one",
                      flat(section(SUMMARY_PAGE, "## Training labels from data")))

    def test_purity_or_size(self):
        text = flat(self.text)
        self.assertIn("N contaminated events are worth N (1 - c1 - c2)² pure ones", text)
        self.assertIn("20,000 events at 10% (12,800) are better than 2,000 pure ones", text)
        self.assertIn("The guide is too hopeful for the less pure sample", text)
        for n, c, worth in ((20_000, 0.1, 12_800), (5_000, 0.1, 3_200), (20_000, 0.3, 3_200)):
            self.assertAlmostEqual(n * (1 - 2 * c) ** 2, worth)
        # the guide is the precision of a direction learned from the difference of the two samples
        rng = np.random.default_rng(12)

        def spread(n, c):
            k = int(n * c)
            one, two = (np.where(np.arange(n) < k, -s, s) * 0.1 + rng.normal(size=(4000, n)) for s in (1, -1))
            difference = one.mean(axis=1) - two.mean(axis=1)
            return difference.std() / difference.mean()
        self.assertAlmostEqual(spread(500, 0.1) / spread(320, 0.0), 1, delta=0.1)

    def test_a_feature_that_follows_the_purity(self):
        self.assertIn("Train without that feature and without features that follow it", flat(self.text))

    def test_a_trained_ranking_survives_ten_percent(self):
        """Linear regression on the sample label, which has the optimal form for this toy."""
        rng = np.random.default_rng(20261228)
        n, k = 20_000, 2_000
        one, two = (rng.normal(size=(n, 4)) + sign * MU for sign in (1, -1))
        judged = [rng.normal(size=(10_000, 4)) + sign * MU for sign in (1, -1)]
        found = []
        for swap in (0, k):
            x = np.vstack([one[swap:], two[:swap], two[swap:], one[:swap]])
            beta = np.linalg.lstsq(np.column_stack([np.ones(2 * n), x]), np.repeat([1.0, -1.0], n), rcond=None)[0][1:]
            found.append(auc(judged[0] @ beta, judged[1] @ beta))
        self.assertLess(abs(found[0] - norm.cdf(np.sqrt(2 * MU @ MU))), 4 * 0.0028)
        self.assertLess(found[0] - found[1], 0.0028)            # one standard error of either AUC

    def test_efficiencies_are_biased_and_corrected(self):
        rng = np.random.default_rng(3)
        n, c1, c2, cut = 200_000, 0.1, 0.05, 0.2
        size = np.linalg.norm(MU)
        true = [norm.sf(cut - size), norm.sf(cut + size)]
        scores = [np.concatenate([rng.normal(size, 1, n - k), rng.normal(-size, 1, k)]) for k in (int(n * c1), n - int(n * c2))]
        e1, e2 = ((s > cut).mean() for s in scores)
        se = [np.sqrt(e * (1 - e) / n) for e in (e1, e2)]
        self.assertLess(abs(e1 - ((1 - c1) * true[0] + c1 * true[1])), 4 * se[0])
        self.assertGreater(true[0] - e1, 20 * se[0])            # the bias is not small
        d = 1 - c1 - c2
        self.assertLess(abs(self.printed("eff_one")(e1, e2, c1, c2) - true[0]), 4 * np.hypot((1 - c2) * se[0], c1 * se[1]) / d)
        self.assertLess(abs(self.printed("eff_two")(e1, e2, c1, c2) - true[1]), 4 * np.hypot((1 - c1) * se[1], c2 * se[0]) / d)

    def test_table_of_efficiencies(self):
        rows = re.findall(r"^\| ([\d.]+) and ([\d.]+) \| ([\d.]+) and ([\d.]+) \| ([\d.]+) and ([\d.]+) \|$", self.text, re.M)
        self.assertEqual(len(rows), 2)
        for one, two, e1, e2, rejection, read_off in rows:
            one, two = float(one), float(two)
            self.assertEqual(e1, f"{0.9 * one + 0.1 * two:.3f}")
            self.assertEqual(e2, f"{0.1 * one + 0.9 * two:.3f}")
            self.assertEqual(rejection, f"{1 / two:.0f}")
            self.assertLessEqual(abs(float(read_off) - 1 / (0.1 * one + 0.9 * two)), 0.0500001)

    def test_effect_of_a_wrong_purity(self):
        text = flat(self.text)
        terms = re.search(r"an error of c1 changes eff_one by (.+?) and eff_two by (.+?) per unit; an error of c2 changes eff_one by (.+?) "
                          r"and eff_two by (.+?)\. A small", text).groups()
        e1, e2, c1, c2, h = 0.6, 0.12, 0.13, 0.07, 1e-6
        one, two = self.printed("eff_one"), self.printed("eff_two")
        scope = {"c1": c1, "c2": c2, "d": one(e1, e2, c1, c2) - two(e1, e2, c1, c2), "D": 1 - c1 - c2}
        numeric = [(f(e1, e2, c1 + a, c2 + b) - f(e1, e2, c1 - a, c2 - b)) / (2 * h) for a, b in ((h, 0), (0, h)) for f in (one, two)]
        for term, expected in zip(terms, numeric):
            value = eval(term.replace(" d / D", " * d / D"), {"__builtins__": {}}, scope)  # noqa: S307
            self.assertAlmostEqual(value / expected, 1, delta=1e-6, msg=term)
        self.assertIn("an error of 0.01 on c2 is an error of about 0.008 on eff_two", text)
        self.assertAlmostEqual(0.01 * 0.9 * 0.69 / 0.8, 0.008, delta=0.0005)

    def test_interval_without_knowledge_of_the_contaminant(self):
        self.assertIn("lies between (e1 - c) / (1 - c) and e1 / (1 - c), cut to 0 and 1", flat(self.text))
        c = 0.1
        for true in np.linspace(0, 1, 11):
            for other in np.linspace(0, 1, 11):
                e1 = (1 - c) * true + c * other
                self.assertLessEqual(max(0, (e1 - c) / (1 - c)), true + 1e-12)
                self.assertGreaterEqual(min(1, e1 / (1 - c)), true - 1e-12)

    def test_range_of_the_output(self):
        terms = re.search(r"it stays between (.+?) and (.+?), here 0\.1 and 0\.9", flat(self.text)).groups()
        for c1, c2 in ((0.1, 0.1), (0.3, 0.05)):
            for term, pure in zip(terms, (1e-12, 1e12)):
                ratio = ((1 - c1) * pure + c1) / (c2 * pure + 1 - c2)
                self.assertAlmostEqual(eval(term, {"__builtins__": {}}, {"c1": c1, "c2": c2}), ratio / (1 + ratio), places=9)  # noqa: S307


class IndependenceCheckTests(unittest.TestCase):
    """The commands of the page, run as printed on tables with and without a dependence."""

    def codes(self, heading, tables, weights=None):
        """Exit codes of the calls of the report; the tables get ids of their own and weight 1."""
        with tempfile.TemporaryDirectory() as folder:
            for k, (name, x) in enumerate(tables.items()):
                write_table(Path(folder) / name, x, 1 + 100_000 * k, (weights or {}).get(name))
            results = [run(command, folder) for command in commands(section(DATA_PAGE, heading))]
        reports = [result for result in results if result.stdout]
        self.assertTrue(all(result.returncode == 0 for result in results if not result.stdout), results)     # the check for shared events
        for result in reports:
            self.assertIn(result.returncode, (0, 1, 3), result.stdout + result.stderr)
            self.assertEqual(json.loads(result.stdout)["shift_detected"], {0: False, 1: True, 3: None}[result.returncode])
        return [result.returncode for result in reports]

    def sidebands(self, seed, linear=0.0, symmetric=0.0):
        rng = np.random.default_rng(seed)
        m = np.concatenate([rng.uniform(0, 0.35, 1000), rng.uniform(0.65, 1, 1000)])
        distance = np.abs(m - 0.5)
        x = rng.normal(size=(2000, 4)) - MU
        for size, shape in ((linear, m), (symmetric, distance)):
            x[:, 0] = size * (shape - shape.mean()) / shape.std() + np.sqrt(1 - size ** 2) * x[:, 0]
        near = distance < np.median(distance)
        return {"sideband_low.csv": x[m < 0.5], "sideband_high.csv": x[m > 0.5], "sideband_near.csv": x[near], "sideband_far.csv": x[~near]}

    def test_sideband_calls(self):
        heading = "### sWeights as training weights"
        self.assertEqual(self.codes(heading, self.sidebands(1)), [0, 0])
        self.assertEqual(self.codes(heading, self.sidebands(2, linear=0.3)), [1, 0])
        self.assertEqual(self.codes(heading, self.sidebands(3, symmetric=0.3)), [0, 1])

    def test_meaning_of_the_exit_codes(self):
        """The words of the page beside the code of a call on tables with a dependence, too few rows and none."""
        heading = "### sWeights as training weights"
        text = flat(section(DATA_PAGE, heading))
        few = {name: x[:40] for name, x in self.sidebands(1).items()}
        for tables, words in ((self.sidebands(2, linear=0.3), "means that a dependence was found"), (few, "means no decision"), (self.sidebands(1), "is no proof")):
            self.assertIn(f"- **Exit code {self.codes(heading, tables)[0]} {words}", text)
        self.assertIn("do not use the sWeights with these features", text)

    def test_what_the_calls_see(self):
        heading = "### sWeights as training weights"
        self.assertIn("The calls see changes of each feature and of the correlation of pairs, not a dependence that is non-linear between features or needs three",
                      flat(section(DATA_PAGE, heading)))
        rng = np.random.default_rng(9)
        for kind, expected in (("pair", 1), ("three", 0)):
            low, high = rng.normal(size=(2, 1500, 4))
            if kind == "pair":
                high[:, 1] = 0.4 * high[:, 0] + np.sqrt(0.84) * high[:, 1]
            else:                              # the sign of the product of three features is fixed; every pair is independent
                high[:, 2] = np.abs(high[:, 2]) * np.sign(high[:, 0] * high[:, 1])
            tables = {"sideband_low.csv": low, "sideband_high.csv": high, "sideband_near.csv": low, "sideband_far.csv": high}
            self.assertEqual(self.codes(heading, tables), [expected, expected], kind)

    def probes(self, seed, link):
        rng = np.random.default_rng(seed)
        hidden = rng.normal(size=2000)
        x = rng.normal(size=(2000, 4))
        x[:, 0] = link * hidden + np.sqrt(1 - link ** 2) * x[:, 0]
        return x, 0.6 * hidden + 0.8 * rng.normal(size=2000) > 0, hidden

    def test_tag_and_probe_call(self):
        heading, found = "### Tag and probe", []
        for seed, link in ((4, 0.0), (5, 0.4)):
            x, tight, _ = self.probes(seed, link)
            found += self.codes(heading, {"probes_tight_tag.csv": x[tight] + MU, "probes_loose_tag.csv": x[~tight] + MU})
        self.assertEqual(found, [0, 1])

    def test_a_common_variable_explains_the_link(self):
        """The weights of the page, evaluated as printed: they take a link away, and not one that has another cause."""
        heading = "### Tag and probe"
        text = flat(section(DATA_PAGE, heading))
        printed = re.search(r"inside the class, in each bin of that variable with T tight and L loose probes, give the tight ones the weight (.+?) and the loose ones "
                            r"(.+?), and run the call again", text).groups()
        x, tight, common = self.probes(10, 0.4)
        place = np.searchsorted(np.quantile(common, np.arange(1, 10) / 10), common)
        scope = {"T": np.bincount(place[tight], minlength=10)[place], "L": np.bincount(place[~tight], minlength=10)[place]}
        w = np.where(tight, *(eval(term, {"__builtins__": {}}, scope) for term in printed))  # noqa: S307
        weights = {"probes_tight_tag.csv": w[tight], "probes_loose_tag.csv": w[~tight]}
        for second, expected in ((0.0, 0), (0.3, 1)):
            moved = x + np.outer(second * tight, [0, 1, 0, 0])
            tables = {"probes_tight_tag.csv": moved[tight], "probes_loose_tag.csv": moved[~tight]}
            self.assertEqual(self.codes(heading, tables), [1])
            self.assertEqual(self.codes(heading, tables, weights), [expected])
        # one spectrum for the two classes is no remedy: weights that depend on the common variable only, equal for tight and loose
        w = np.exp(-0.5 * common)
        self.assertEqual(self.codes(heading, {"probes_tight_tag.csv": x[tight], "probes_loose_tag.csv": x[~tight]},
                                    {"probes_tight_tag.csv": w[tight], "probes_loose_tag.csv": w[~tight]}), [1])
        self.assertIn("in the two classes are another step, for the training only", text)

    def test_loose_that_contains_tight(self):
        """The first command refuses shared events; without it a link would be lost."""
        heading = "### Tag and probe"
        text = flat(section(DATA_PAGE, heading))
        for words in ("those of loose but not tight ones", "No event may be in both tables"):
            self.assertIn(words, text)
        check, report = commands(section(DATA_PAGE, heading))
        x, tight, _ = self.probes(11, 0.3)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            everything = np.column_stack([np.arange(1, 2001), x, np.ones(2000)])
            codes = {}
            for name, loose in (("apart", ~tight), ("nested", np.ones(2000, dtype=bool))):
                for table, rows in (("probes_tight_tag.csv", tight), ("probes_loose_tag.csv", loose)):
                    np.savetxt(folder / table, everything[rows], delimiter=",", header=",".join(["id", *FEATURES, "weight"]), comments="", fmt="%.9g")
                first = run(check, folder)
                codes[name] = first.returncode, run(report, folder).returncode
                self.assertEqual(first.stderr.strip(), f"{tight.sum()} shared" if name == "nested" else "")
        self.assertEqual(codes, {"apart": (0, 1), "nested": (1, 0)})

    def test_the_block_stops_at_shared_events(self):
        """The block as a user pastes it: the comparison runs only when no event is shared."""
        text = section(DATA_PAGE, "### Tag and probe")
        self.assertIn("written the same way in both tables: `1` and `1.0` count as different", flat(text))
        block = re.search(r"^```\n(.*?)^```", text, re.S | re.M).group(1)
        block = block.replace("<plugin root>", shlex.quote(str(ROOT))).replace("python3 ", shlex.quote(sys.executable) + " ")
        x = np.random.default_rng(13).normal(size=(2000, 4))
        row = "{},{:.7g},{:.7g},{:.7g},{:.7g},1".format
        with tempfile.TemporaryDirectory() as folder:
            for first, form, code, words in ((1001, "{}", 0, ""), (1, "{}", 1, "1000 shared"), (1, " {}", 1, "1000 shared"), (1, "{}.0", 0, "")):
                for name, ids, part in (("tight", range(1, 1001), x[:1000]), ("loose", range(first, first + 1000), x[1000:])):
                    lines = [row((form if name == "loose" else "{}").format(i), *values) for i, values in zip(ids, part)]
                    (Path(folder) / f"probes_{name}_tag.csv").write_text("\n".join(["id,x0,x1,x2,x3,weight", *lines]) + "\n")
                result = subprocess.run(["bash", "-c", block], cwd=folder, capture_output=True, text=True, timeout=600)
                self.assertEqual((result.returncode, result.stderr.strip()), (code, words), form)
                self.assertEqual(bool(result.stdout), code == 0)

    def test_pooled_classes_differ_through_the_purity_alone(self):
        self.assertIn("- Never pool the classes:", section(DATA_PAGE, "### Tag and probe"))
        rng = np.random.default_rng(6)
        pooled = [np.vstack([rng.normal(size=(k, 4)) + MU, rng.normal(size=(1000 - k, 4)) - MU]) for k in (950, 700)]
        self.assertEqual(self.codes("### Tag and probe", {"probes_tight_tag.csv": pooled[0], "probes_loose_tag.csv": pooled[1]}), [1])


class SWeightTests(unittest.TestCase):
    def test_mean_weight_is_the_probability_of_the_signal(self):
        folder = ROOT / "adapters" / "unbinned-fit" / "assets"
        self.assertIn("`sweights` in `<plugin root>/adapters/unbinned-fit/assets/unbinned_fit.py`", flat(section(DATA_PAGE, "### sWeights as training weights")))
        sys.path.insert(0, str(folder))
        try:
            from unbinned_fit import sweights
        finally:
            sys.path.remove(str(folder))
        rng = np.random.default_rng(7)
        n = 100_000
        truth = rng.random(n) < 0.5
        m = np.where(truth, rng.normal(0.5, 0.05, n), rng.random(n))
        x = rng.normal(size=(n, 4)) + np.where(truth[:, None], MU, -MU)
        w = sweights(np.column_stack([norm.pdf(m, 0.5, 0.05), np.ones(n)]))[2][:, 0]
        self.assertGreater((w < 0).mean(), 0.2)
        odds = np.exp(2 * x @ MU)
        posterior = odds / (1 + odds)
        bins = np.minimum((posterior * 10).astype(int), 9)
        for k in range(10):
            difference = (w - posterior)[bins == k]
            self.assertLess(abs(difference.mean()), 4 * difference.std() / np.sqrt(len(difference)))

    def test_known_faults_stand_beside_the_advice(self):
        text = flat(section(DATA_PAGE, "### sWeights as training weights"))
        resample = re.search(r"- \*\*`--negative-weights resample`\*\*.*?(?= - \*\*)", text).group(0)
        for words in ("only for few features", "continuous features", "`cell_resample` can then leave negative weights in place"):
            self.assertIn(words, resample)
        averaged = re.search(r"- \*\*Default: averaged weights\..*?(?= - \*\*)", text).group(0)
        for words in ('"task": "regression"', '"objective": "rmse"', "never the fitted variable", "with signed weights they use |w|"):
            self.assertIn(words, averaged)
        evaluate = re.search(r"- \*\*Evaluate with .*", text).group(0)
        self.assertRegex(evaluate, r"^- \*\*Evaluate with the signed sWeights,\*\* never with \|w\|")
        self.assertIn("Exit code 0 is no proof", text)
        summary = flat(section(SUMMARY_PAGE, "## Training labels from data"))
        self.assertIn("Train with averaged weights, never with |w|, and evaluate with the signed ones", summary)
        for page in (summary, flat(section(DATA_PAGE, "## Training labels from data")), flat(section(DATA_PAGE, "## Leakage beyond splits"))):
            self.assertRegex(page, r"the fitted mass(, the tag)? and (everything|anything) computed from (the tag|them) are no features")
        self.assertIn("Take whole groups out of the training part only", flat(section(DATA_PAGE, "## How much simulation")))
        chain = flat(section(DATA_PAGE, "## From a table to a trained model"))
        for words in ("can leave negative weights where events repeat in feature space", "checkpoint of 0.99.1 or earlier can be nearly blind to features whose spread",
                      "One extreme training value", "but not one with several such values",
                      "only a part of a large sample with the full model", "never a pass"):
            self.assertIn(words, chain)

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed")
    def test_averaged_weights_by_regression(self):
        """The route of the page: a regression of the sWeight; its predictions follow the posterior and have no sign problem."""
        rng = np.random.default_rng(8)
        n = 8_000
        truth = rng.random(n) < 0.5
        x = rng.normal(size=(n, 4)) + np.where(truth[:, None], MU, -MU)
        weight = np.where(truth, rng.normal(1, 0.5, n), rng.normal(0, 0.5, n))       # signed, mean 1 and 0
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            np.savez(folder / "sample.npz", **dict(zip(FEATURES, x.T)), event=np.arange(n), sweight=weight, one=np.ones(n))
            (folder / "average.json").write_text(json.dumps({
                "features": FEATURES, "label": "sweight", "weight": "one", "event_number": "event", "folds": 2, "backend": "xgboost", "task": "regression",
                "objective": "rmse", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [60]}}))
            result = run([sys.executable, str(checks.ML / "scripts" / "train_bdt.py"), "--data", "sample.npz", "--config", "average.json",
                          "--negative-weights", "reject", "--out-dir", "average"], folder)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            with open(folder / "average" / "scores.csv", newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        prediction = np.empty(n)
        for row in rows:
            prediction[int(row["id"])] = float(row["prediction"])
        odds = np.exp(2 * x @ MU)
        self.assertGreater(np.corrcoef(prediction, odds / (1 + odds))[0, 1], 0.9)
        self.assertLess(((prediction < 0) | (prediction > 1)).mean(), 0.5 * (weight < 0).mean())


class DataPageTests(unittest.TestCase):
    def table(self, path, runs, seed, start=1):
        rng = np.random.default_rng(seed)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("id,run,event,label,weight,pt,eta,iso\n")
            number = start
            for run_number in runs:
                for _ in range(100):
                    label = int(rng.integers(2))
                    handle.write(f"r{run_number}e{number},{run_number},{number},{label},{1.0 if label else 0.5},{25 + 5 * label + rng.exponential(20):.5f},"
                                 f"{rng.normal():.5f},{rng.gamma(2, 0.05) * (1.5 - 0.7 * label):.6f}\n")
                    number += 1

    @unittest.skipUnless(HAS_XGB, "xgboost is not installed")
    def test_chain_as_printed(self):
        text = section(DATA_PAGE, "## From a table to a trained model")
        chain = commands(text)
        self.assertEqual([Path(c[1]).name for c in chain], ["check_training_inputs.py", "make_grouped_splits.py", "check_split_integrity.py", "train_bdt.py",
                                                            "apply_bdt.py"])
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "bdt.json").write_text(re.search(r"^```json\n(.*?)^```", text, re.S | re.M).group(1))
            self.table(folder / "events.csv", range(1, 61), 1)
            self.table(folder / "control.csv", range(901, 911), 2)
            for command in chain:
                result = run(command, folder)
                self.assertEqual(result.returncode, 0, f"{command[1]}: {result.stdout[-2000:]} {result.stderr[-2000:]}")
            groups = {}
            manifest = json.loads((folder / "folds.json").read_text())
            for name in (k for k in manifest if k.startswith("fold")):
                for event in manifest[name]:
                    groups.setdefault(event.split("e")[0], set()).add(name)
            self.assertEqual(len(groups), 60)
            self.assertTrue(all(len(v) == 1 for v in groups.values()))              # a run is never divided
            with open(folder / "bdt_run" / "scores.csv", newline="", encoding="utf-8") as handle:
                used = {(row["id"].split("e")[0], row["fold"]) for row in csv.DictReader(handle)}
            self.assertEqual(len(used), 60, "the training must use the folds of the manifest")
            summary = json.loads((folder / "bdt_run" / "run_summary.json").read_text())
            self.assertEqual(summary["training_sample_kind"], "simulation")
            with open(folder / "control_scores.csv", newline="", encoding="utf-8") as handle:
                self.assertEqual(len(list(csv.DictReader(handle))), 1000)

    def test_later_events_move_no_group(self):
        text = flat(section(DATA_PAGE, "## From a table to a trained model"))
        for words in ("the same command with `--extend folds.json` in place of `--salt` and `--folds` moves no old group and refuses a table that lacks old events",
                      "random groups, with `--stratify-column label --folds 5`, and add `--extend folds.json`", "leave out `--folds`"):
            self.assertIn(words, text)
        split = next(c for c in commands(section(DATA_PAGE, "## From a table to a trained model")) if c[1].endswith("make_grouped_splits.py"))
        common = [*split[:split.index("--mode")]]
        later = [a if a != "events.csv" else "more.csv" for a in common]
        cases = {"hash": (split[split.index("--mode"):split.index("--out")], ["--mode", "hash", "--extend", "folds.json"]),
                 "random": (["--stratify-column", "label", "--folds", "5"], ["--stratify-column", "label", "--folds", "5", "--extend", "folds.json"])}
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            self.table(folder / "events.csv", range(1, 41), 1)
            self.table(folder / "added.csv", range(41, 51), 2, start=4001)
            (folder / "more.csv").write_text((folder / "events.csv").read_text() + (folder / "added.csv").read_text().split("\n", 1)[1])
            for name, (first, second) in cases.items():
                with self.subTest(name):
                    for command in ([*common, *first, "--out", "folds.json"], [*later, *second, "--out", "more.json"]):
                        result = run(command, folder)
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                    earlier, extended = (json.loads((folder / f).read_text()) for f in ("folds.json", "more.json"))
                    for fold in (f"fold{k}" for k in range(5)):
                        self.assertLessEqual(set(earlier[fold]), set(extended[fold]))
                    self.assertEqual(sum(len(extended[f"fold{k}"]) for k in range(5)), 5000)
                    result = run([*common[:2], "added.csv", *common[3:], *second, "--out", "lost.json"], folder)
                    self.assertEqual(result.returncode, 2, "a table without the old events must be refused")
            # item 3 of the page and the learning curve: train, val and test, and a quarter of the training groups
            without = [a for a in split if a not in ("--folds", "5")]
            self.assertEqual(run(without, folder).returncode, 0)
            manifest = json.loads((folder / "folds.json").read_text())
            self.assertTrue({"train", "val", "test"} <= set(manifest))
            groups = manifest["groups"]
            keep = set(sorted({groups[i] for i in manifest["train"]})[::4])
            manifest["train"] = [i for i in manifest["train"] if groups[i] in keep]
            (folder / "folds.json").write_text(json.dumps(manifest))
            check = next(c for c in commands(section(DATA_PAGE, "## From a table to a trained model")) if c[1].endswith("check_split_integrity.py"))
            self.assertEqual(run(check, folder).returncode, 0)

    def test_background_efficiency_with_wrong_labels(self):
        self.assertIn("a background efficiency of 1% is measured as 7.9% at a signal efficiency of 70%", flat(section(DATA_PAGE, "## Labels from simulation truth")))
        self.assertAlmostEqual(0.9 * 0.01 + 0.1 * 0.70, 0.079)

    def test_named_sections_exist(self):
        for page in (DATA_PAGE, SUMMARY_PAGE):
            text = page.read_text(encoding="utf-8")
            for target, heading in re.findall(r"\]\(([\w-]+\.md)\),\s+\"([^\"]+)\"", text):
                other = (page.parent / target).read_text(encoding="utf-8")
                self.assertTrue(re.search(rf"(?m)^#+ {re.escape(flat(heading))}|\*\*{re.escape(flat(heading))}", other),
                                f"{page.name}: {target} has no heading {heading!r}")


if __name__ == "__main__":
    unittest.main()
