"""Lane Q1: correct_inputs.py. Toys with a known map between simulation and data; rows A1 to D5 of the lane's card."""
import contextlib
import importlib
import importlib.util
import io
import json
import math
import shutil
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

HAS_NUMPY = importlib.util.find_spec("numpy") is not None and importlib.util.find_spec("scipy") is not None
HAS_XGBOOST = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
if HAS_NUMPY:
    import numpy as np
import correct_inputs as tool  # noqa: E402
import domain_shift_report  # noqa: E402

THREADS = 2
PAIR = {"features": ["width", "depth"], "conditioning": ["energy", "angle"], "tolerances": {"ks": 0.03, "correlation": 0.04},
        "validation": {"events": "validation_events.npz", "target": "validation_target.npz", "description": "synthetic"},
        "replicas": 0, "classifier": "bdt"}


def pair_sample(rows, rng, as_target, mean_energy=1.0):
    """Two correlated features with a known conditional distribution (card, A1)."""
    energy, angle = rng.exponential(mean_energy, rows), rng.uniform(-1, 1, rows)
    rho, shift, width = (0.7, 0.2, 1.15) if as_target else (0.3, 0.0, 1.0)
    first = rng.normal(size=rows)
    second = rho * first + math.sqrt(1 - rho ** 2) * rng.normal(size=rows)
    return {"energy": energy, "angle": angle, "width": 0.3 * energy + shift + width * first,
            "depth": 0.2 * angle ** 2 + shift + width * second}


def exact_pair(table):
    """The exact corrected values of simulated rows: the Rosenblatt map between the two Gaussians."""
    first = table["width"] - 0.3 * table["energy"]
    rest = (table["depth"] - 0.2 * table["angle"] ** 2 - 0.3 * first) / math.sqrt(1 - 0.3 ** 2)
    return np.column_stack([0.3 * table["energy"] + 0.2 + 1.15 * first,
                            0.2 * table["angle"] ** 2 + 0.2 + 1.15 * (0.7 * first + math.sqrt(1 - 0.7 ** 2) * rest)])


def rows_of(C, Y, w=None, groups=None):
    """A sample as the tool keeps it."""
    C, Y = (np.column_stack(a) if isinstance(a, (list, tuple)) else a for a in (C, Y))
    return {"path": "toy", "C": C.astype(float), "Y": Y.astype(float), "w": np.ones(len(C)) if w is None else w.astype(float),
            "g": np.arange(len(C)) if groups is None else groups, "labels": groups, "grouped": groups is not None}


def settings(features, conditions=("x",), **more):
    document = {"features": features, "conditioning": list(conditions), "tolerances": {"ks": 0.05, "correlation": 0.05},
                "validation": {"events": "a", "target": "b", "description": "c"}, "id_column": "id", "replicas": 0, **more}
    return tool.check_config(document)[0]


def fitted(config, events, target):
    return tool.Chain.fit(tool.Trees(config, THREADS), config, events, target)


def distance(a, b, wa=None, wb=None):
    return tool.largest_distance(a, np.ones(len(a)) if wa is None else wa, b, np.ones(len(b)) if wb is None else wb)


class Workspace:
    """A folder with the four tables and a configuration, and calls of the tool in this process."""

    def __init__(self, folder, rows=4000, seed=1, **config):
        self.folder, self.config = Path(folder), {**PAIR, **config}
        rng = np.random.default_rng(seed)
        self.tables = {}
        for sample in ("control", "validation"):
            for side in ("events", "target"):
                self.tables[f"{sample}_{side}"] = pair_sample(rows, rng, side == "target")
        self.tables["other"] = pair_sample(rows, rng, False)

    def save(self):
        for name, table in self.tables.items():
            np.savez(self.folder / f"{name}.npz", id=np.arange(len(table["energy"])), **table)
        (self.folder / "config.json").write_text(json.dumps(self.config))
        return self

    def call(self, *arguments):
        text = io.StringIO()
        with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = tool.main([str(a) for a in arguments])
            except SystemExit as exc:
                code = exc.code
        return code, checks.strict_json_text(text.getvalue()) if hasattr(checks, "strict_json_text") else json.loads(text.getvalue())

    def fit(self, *more, out="out"):
        f = self.folder
        return self.call("--events", f / "control_events.npz", "--target", f / "control_target.npz", "--config", f / "config.json",
                         "--out-dir", f / out, "--threads", THREADS, "--status", "synthetic", *more)

    def report(self, out="out"):
        return json.loads((self.folder / out / "closure_report.json").read_text())


@contextlib.contextmanager
def workspace(**options):
    with tempfile.TemporaryDirectory() as folder:
        yield Workspace(folder, **options)


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class KnownPairTests(unittest.TestCase):
    """A1, A3, B1: one run of the whole tool with 40,000 rows per sample."""

    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.work = Workspace(cls.temporary.name, rows=40_000).save()
        cls.code, cls.answer = cls.work.fit("--apply", cls.work.folder / "other.npz", cls.work.folder / "control_events.npz")
        cls.report = cls.work.report()

    def test_closes_on_the_held_out_half(self):
        self.assertEqual((self.code, self.answer["status"], self.answer["verdict"]), (0, "ok", "closes"), self.answer)
        control = self.report["control"]
        self.assertEqual(control["rows"], {"events": 20_000, "target": 20_000})
        self.assertLessEqual(control["largest_ks"], 0.02)
        self.assertLessEqual(control["largest_correlation_difference"], 0.02)
        self.assertEqual(control["before_correction"]["verdict"], "does-not-close")

    @staticmethod
    def separation(first, second):
        """|AUC - 0.5| of a boosted classifier trained on every other row and scored on the rest."""
        import xgboost
        X, y = np.vstack([first, second]), np.repeat([0, 1], [len(first), len(second)])
        train = np.arange(len(y)) % 2 == 0
        booster = xgboost.train({"objective": "binary:logistic", "max_depth": 4, "eta": 0.1, "min_child_weight": 10, "nthread": THREADS},
                                xgboost.DMatrix(X[train], y[train]), 150)
        score = booster.predict(xgboost.DMatrix(X[~train]))
        values = [score[y[~train] == side] for side in (0, 1)]
        ordered = np.sort(values[0])
        below = (np.searchsorted(ordered, values[1], "left") + np.searchsorted(ordered, values[1], "right")) / 2
        return abs(below.mean() / len(ordered) - 0.5)

    def test_classifier_separation_falls_by_five(self):
        """On the closure half, with a classifier that is no part of the tool."""
        config = tool.check_config(self.work.config)[0]
        chosen = [~tool.halves({"g": np.arange(40_000)}, tool.random_numbers(config["seed"], "halves", number)) for number in (0, 1)]
        columns = ("energy", "angle", "width", "depth")
        target = np.column_stack([self.work.tables["control_target"][c] for c in columns])[chosen[1]]
        before = np.column_stack([self.work.tables["control_events"][c] for c in columns])[chosen[0]]
        with np.load(self.work.folder / "out" / "control_events.corrected.npz") as written:
            after = np.column_stack([written[c] for c in columns])[chosen[0]]
        self.assertGreater(self.separation(before, target), 0.1)
        self.assertGreaterEqual(self.separation(before, target), 5 * self.separation(after, target))

    def test_split_test_is_reported(self):
        """A1 and A3: |AUC - 0.5| of the split test falls by at least 5; the verdict does not depend on it."""
        for sample in ("control", "validation"):
            after, before = self.report[sample]["split_test"], self.report[sample]["before_correction"]["split_test"]
            self.assertEqual(checks.split_test_problems(after), [])
            self.assertEqual((after["classifier"], sum(after["n_test_groups"].values())), ("bdt", sum(self.report[sample]["rows"].values()) // 2))
            self.assertTrue(before["rejects"])
            self.assertGreaterEqual(abs(before["auc"] - 0.5), 5 * abs(after["auc"] - 0.5))

    def test_values_are_those_of_the_exact_map(self):
        table = self.work.tables["other"]
        with np.load(self.work.folder / "out" / "other.corrected.npz") as written:
            found = np.column_stack([written["width"], written["depth"]])
            np.testing.assert_array_equal(written["width_uncorrected"], table["width"])
            np.testing.assert_array_equal(written["energy"], table["energy"])
            self.assertLessEqual(written["correction_out_of_domain"].mean(), 0.01)
        error = np.sqrt(((found - exact_pair(table)) ** 2).mean(axis=0))
        self.assertLessEqual(error.max(), 0.10)

    def test_stored_correction_gives_the_same_values(self):
        """D3: later, in another row order and in two parts."""
        table = self.work.tables["other"]
        order = np.random.default_rng(0).permutation(len(table["energy"]))
        for name, rows in (("part_one", order[:7]), ("part_two", order[7:])):
            np.savez(self.work.folder / f"{name}.npz", id=rows, **{k: v[rows] for k, v in table.items()})
        code, answer = self.work.call("--correction", self.work.folder / "out" / "correction", "--apply", self.work.folder / "part_one.npz",
                                      self.work.folder / "part_two.npz", "--out-dir", self.work.folder / "later", "--threads", THREADS)
        self.assertEqual((code, answer["verdict"], answer["status_labels"]), (0, "closes", ["synthetic", "unvalidated"]), answer)
        with np.load(self.work.folder / "out" / "other.corrected.npz") as whole:
            for name in ("part_one", "part_two"):
                with np.load(self.work.folder / "later" / f"{name}.corrected.npz") as part:
                    for column in ("width", "depth", "correction_out_of_domain"):
                        np.testing.assert_array_equal(part[column], whole[column][part["id"]])

    def test_inconsistent_correction_is_refused(self):
        """Fitting hashes, but a state that can not be used: exit 2, since exit 1 is a verdict."""
        def state(**changes):
            return lambda record: record["chains"][0][0][0]["state"].update(changes)
        for name, change in (("scale", state(scale="a")), ("centre", state(centre=[1, 2, 3, 4, 5])), ("levels", state(levels=[0.1, 0.5])),
                             ("offset", lambda r: r["chains"][0][1][1]["state"].pop("offset")), ("infinite", state(offset=[1e308] * 5)),
                             ("farthest", lambda r: r["domain"].pop("farthest")), ("low", lambda r: r["domain"].pop("condition_low")),
                             ("range", lambda r: r["domain"].update(data_low=["x", "y"])), ("spike", lambda r: r["domain"].pop("spike_at")),
                             ("inputs", lambda r: r.pop("inputs"))):
            with self.subTest(name), tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "correction"
                shutil.copytree(self.work.folder / "out" / "correction", copy)
                record = json.loads((copy / "correction.json").read_text())
                del record["content_sha256"]
                change(record)
                (copy / "correction.json").write_text(json.dumps({**record, "content_sha256": tool.content_digest(record)}))
                code, answer = self.work.call("--correction", copy, "--apply", self.work.folder / "other.npz", "--out-dir", Path(folder) / "later")
                self.assertEqual((code, answer["status"]), (2, "rejected"), answer)
                self.assertIn("damaged correction", answer["error"])
                self.assertFalse((Path(folder) / "later").exists())

    def test_damaged_correction_is_refused(self):
        for damage in ("trees", "exchanged", "record", "missing"):
            with self.subTest(damage), tempfile.TemporaryDirectory() as folder:
                copy = Path(folder) / "correction"
                shutil.copytree(self.work.folder / "out" / "correction", copy)
                if damage == "trees":
                    path = next(copy.glob("*quantiles.json"))
                    path.write_bytes(path.read_bytes()[:-20])
                elif damage == "exchanged":     # both files can be read: only the hash tells
                    first, second = sorted(copy.glob("*quantiles.json"))[:2]
                    contents = first.read_bytes(), second.read_bytes()
                    self.assertNotEqual(*contents)
                    first.write_bytes(contents[1])
                    second.write_bytes(contents[0])
                elif damage == "missing":
                    next(copy.glob("*quantiles.json")).unlink()
                else:
                    record = json.loads((copy / "correction.json").read_text())
                    record["chains"][0][0][0]["state"]["scale"] *= 1.5      # can be used: only the hash tells
                    (copy / "correction.json").write_text(json.dumps(record))
                code, answer = self.work.call("--correction", copy, "--apply", self.work.folder / "other.npz", "--out-dir", Path(folder) / "later")
                self.assertEqual((code, answer["status"]), (2, "rejected"), answer)
                self.assertFalse((Path(folder) / "later").exists())


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class ChainTests(unittest.TestCase):
    """What the chain does to features with known distributions."""

    def pair(self, rows, seed, **more):
        rng = np.random.default_rng(seed)
        config = settings(["width", "depth"], ("energy", "angle"), **more)
        tables = [pair_sample(rows, rng, side) for side in (False, True, False, True)]
        return config, [rows_of([t["energy"], t["angle"]], [t[f["name"]] for f in config["features"]]) for t in tables], tables

    def test_unchained_correction_misses_the_correlation(self):
        """A2: both variants fix the distributions; only the chain fixes the correlation."""
        found = {}
        for chained in (True, False):
            config, (events, target, judged, reference), _ = self.pair(20_000, 2, chained=chained)
            moved = fitted(config, events, target).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
            result = tool.compare_samples({**judged, "Y": moved}, reference, config, 0.0)
            self.assertLess(result["largest_ks"], 0.03)
            found[chained] = result
        self.assertLess(found[True]["largest_correlation_difference"], 0.03)
        self.assertGreater(found[False]["largest_correlation_difference"], 0.3)
        self.assertEqual(found[False]["verdict"], "does-not-close")

    def test_both_orders_of_the_chain(self):
        """B6."""
        for order in (["width", "depth"], ["depth", "width"]):
            rng = np.random.default_rng(3)
            config = settings(order, ("energy", "angle"))
            events, target, judged, reference = (rows_of([t["energy"], t["angle"]], [t[name] for name in order]) for t in
                                                 (pair_sample(40_000, rng, side) for side in (False, True, False, True)))
            moved = fitted(config, events, target).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
            result = tool.compare_samples({**judged, "Y": moved}, reference, config, 0.0)
            self.assertLessEqual(result["largest_ks"], 0.02, order)
            self.assertLessEqual(result["largest_correlation_difference"], 0.02, order)

    def test_equal_populations_are_left_alone(self):
        """B5."""
        for seed in range(5):
            rng = np.random.default_rng(100 + seed)
            config = settings(["width", "depth"], ("energy", "angle"))
            events, target, judged, reference = (rows_of([t["energy"], t["angle"]], [t["width"], t["depth"]]) for t in
                                                 (pair_sample(20_000, rng, False) for _ in range(4)))
            moved = fitted(config, events, target).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
            self.assertLessEqual(np.sqrt(((moved - judged["Y"]) ** 2).mean(axis=0)).max(), 0.10)
            self.assertNotEqual(tool.compare_samples({**judged, "Y": moved}, reference, config, 0.0)["verdict"], "does-not-close")

    def spike_sample(self, rows, rng, middle, scale, upper=False):
        x = rng.uniform(0, 1, rows)
        value = np.where(rng.random(rows) < middle + 0.2 * (x - 0.5), 0.0, rng.exponential(scale * (1 + x), rows))
        return x, -value if upper else value

    def test_spike(self):
        """B2: more and fewer rows in the spike than in data, at the lower and at the upper edge."""
        for simulated, real, upper in ((0.3, 0.5, False), (0.5, 0.3, False), (0.3, 0.5, True)):
            with self.subTest(simulated=simulated, upper=upper):
                rng = np.random.default_rng(7)
                config = settings([{"name": "isolation", "kind": "spike", "spike_at": 0}])
                draws = [self.spike_sample(30_000, rng, m, s, upper) for m, s in ((simulated, 1.0), (real, 1.3)) * 2]
                events, target, judged, reference = (rows_of([x], [y]) for x, y in draws)
                moved = fitted(config, events, target).correct(judged["C"], judged["Y"], rng.random(judged["Y"].shape))[:, 0]
                x = judged["C"][:, 0]
                for low in (0, 1 / 3, 2 / 3):
                    part = (x >= low) & (x < low + 1 / 3)
                    self.assertAlmostEqual((moved[part] == 0).mean(), real + 0.2 * (low + 1 / 6 - 0.5), delta=0.02)
                sign = -1 if upper else 1
                self.assertTrue((moved * sign >= 0).all())
                self.assertLessEqual(distance(moved[moved != 0], reference["Y"][:, 0][reference["Y"][:, 0] != 0]), 0.03)
                # a row leaves the spike only when data have fewer there, and the other way round
                stayed, before = moved == 0, judged["Y"][:, 0] == 0
                self.assertLess((before & ~stayed).mean() if real > simulated else (~before & stayed).mean(), 0.01)

    def test_integer_feature(self):
        """B3."""
        rng = np.random.default_rng(8)
        config = settings([{"name": "hits", "kind": "integer", "lower": 0}])
        events, target, judged = (rows_of([rng.uniform(0, 1, 40_000)], [rng.poisson(mean, 40_000)]) for mean in (4, 5, 4))
        moved = fitted(config, events, target).correct(judged["C"], judged["Y"], rng.random(judged["Y"].shape))[:, 0]
        np.testing.assert_array_equal(moved, np.round(moved))
        self.assertGreaterEqual(moved.min(), 0)
        for k in range(15):
            self.assertAlmostEqual((moved == k).mean(), math.exp(-5) * 5 ** k / math.factorial(k), delta=0.015)

    def test_declared_bounds_are_kept(self):
        """A bounded feature stays inside without clipping: its extremes move with the outermost quantile."""
        rng = np.random.default_rng(9)
        config = settings([{"name": "fraction", "lower": 0, "upper": 1}])
        events, target, judged, reference = (rows_of([rng.uniform(0, 1, 20_000)], [rng.beta(a, b, 20_000)]) for a, b in ((2, 3), (3, 2)) * 2)
        moved = fitted(config, events, target).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))[:, 0]
        self.assertTrue(((moved > 0) & (moved < 1)).all())
        self.assertEqual(len(np.unique(moved)), len(moved))
        self.assertLess(distance(moved, reference["Y"][:, 0]), 0.03)

    @staticmethod
    def random_feature(rng, name):
        """(declaration, function that draws n values, largest and smallest whole or real value that may appear)."""
        kind = rng.choice(["continuous", "spike", "integer"])
        low, high = [(None, None), (0, None), (None, 0), (-2.5, 4.5)][rng.integers(4)]
        feature = {"name": name, "kind": str(kind), **{k: v for k, v in (("lower", low), ("upper", high)) if v is not None}}

        def body(n, moved):
            y = rng.gamma(2, 0.5 + 0.2 * moved, n)
            y = y + low if low is not None else (high - y if high is not None else rng.normal(0.2 * moved, 1, n))
            if None not in (low, high):
                y = low + (high - low) * rng.beta(1 + moved, 1.5, n)
            if kind == "integer":
                return np.clip(np.round(y), *(None if b is None else step(b) for b, step in ((low, math.ceil), (high, math.floor))))
            # some rows exactly on a bound, fewer than a spike would have
            y[:3], y[3:6] = (y[:3] if low is None else low), (y[3:6] if high is None else high)
            return y
        if kind != "spike":
            return feature, body
        below = rng.random() < 0.5
        edge = (low if below else high)
        far = -999 if below else 999
        spike = edge if edge is not None and rng.random() < 0.5 else far

        def with_spike(n, moved):
            y = body(n, moved)
            return np.where(rng.random(n) < rng.uniform(0.05, 0.6), spike, y)
        return {**feature, "spike_at": spike}, with_spike

    def test_no_value_crosses_a_declared_bound(self):
        """Any combination of kinds, bounds and spikes, for rows that reach beyond the fit; also for replicas."""
        spikes = set()
        for seed in range(24):
            with self.subTest(seed):
                rng = np.random.default_rng([44, seed])
                features, draws = zip(*(self.random_feature(rng, f"f{k}") for k in range(3)))
                config = settings(list(features), training={"rounds": 8, "min_child_weight": 20})
                events, target = (rows_of([rng.uniform(0, 1, 2500)], [d(2500, side) for d in draws]) for side in (0, 1))
                chain = fitted(config, events, target)
                n = 20_000
                C, Y = rng.uniform(-1, 2, (n, 1)), np.column_stack([d(n, 0) for d in draws])
                uniform = rng.random(Y.shape)
                uniform[:50], uniform[50:100] = 0, np.nextafter(1, 0)
                moved = chain.correct(C, Y, uniform)
                self.assertTrue(np.isfinite(moved).all())
                for feature, before, after in zip(config["features"], Y.T, moved.T):
                    body = after
                    if feature["kind"] == "spike":
                        body = after[after != feature["spike_at"]]
                        self.assertFalse(tool.on_spike(feature, body).any())
                        others = before[before != feature["spike_at"]]
                        self.assertEqual(set(np.sign(body - feature["spike_at"])), set(np.sign(others - feature["spike_at"])))
                        spikes.add((feature["lower"], feature["upper"], feature["spike_at"]))
                    if feature["kind"] == "integer":
                        np.testing.assert_array_equal(body, np.round(body))
                    self.assertGreaterEqual(body.min(), -np.inf if feature["lower"] is None else feature["lower"], feature)
                    self.assertLessEqual(body.max(), np.inf if feature["upper"] is None else feature["upper"], feature)
        self.assertGreater(len(spikes), 6)

    def test_integer_bounds_are_whole_numbers(self):
        feature = settings([{"name": "h", "kind": "integer", "lower": 0.3, "upper": 3.7}])["features"][0]
        self.assertEqual((feature["lower"], feature["upper"]), (1, 3))

    def test_rounding_at_a_bound(self):
        """Values next to a spike stay apart from it in single precision; the last whole number is not passed."""
        rng = np.random.default_rng(52)
        config = settings([{"name": "y", "kind": "spike", "spike_at": 1000}])
        events, target = (rows_of([rng.uniform(0, 1, 5000)], [1000 + np.where(rng.random(5000) < share, 0, rng.exponential(scale, 5000))])
                          for share, scale in ((0.5, 1), (0.2, 0.1)))
        Y = np.full((100_000, 1), 1000.0)      # rows that leave the spike, some of them at the very lowest level
        moved = fitted(config, events, target).correct(np.full(Y.shape, 0.5), Y, np.linspace(0, 1, len(Y), endpoint=False)[:, None])
        self.assertFalse(tool.on_spike(config["features"][0], moved[moved != 1000]).any())
        self.assertTrue((moved >= 1000).all())
        feature = settings([{"name": "h", "kind": "integer", "upper": 0}])["features"][0]
        chain = fitted(settings([feature]), *(rows_of([rng.uniform(0, 1, 5000)], [-rng.poisson(mean, 5000)]) for mean in (1, 1.5)))
        last = chain.links[0][1]
        knots = last.at(np.array([[0.5]]))[0]
        with unittest.mock.patch.object(tool.Conditional, "level_of", lambda *_: np.array([700.0])):
            self.assertEqual(last.value_at(np.array([700.0]), knots)[0], 0.5)       # rounded to the bound of the smeared values
            self.assertEqual(chain.correct(np.array([[0.5]]), np.array([[0.0]]), np.array([[0.9]]))[0, 0], 0)

    def test_far_spike_beside_a_bounded_body(self):
        """A default of -999 beside values above 0, and its mirror image: distribution, range and flags of the other values."""
        for sign in (1, -1):
            with self.subTest(sign):
                rng = np.random.default_rng(45)
                bound = {"lower": 0} if sign > 0 else {"upper": 0}
                config = settings([{"name": "y", "kind": "spike", "spike_at": -999 * sign, **bound}])

                def sample(share, scale):
                    return rows_of([rng.uniform(0, 1, 30_000)],
                                   [sign * np.where(rng.random(30_000) < share, -999.0, rng.exponential(scale, 30_000))])
                events, target, judged, reference = (sample(*a) for a in ((0.4, 1.0), (0.2, 1.3)) * 2)
                moved = fitted(config, events, target).correct(judged["C"], judged["Y"], rng.random(judged["Y"].shape))
                self.assertLessEqual(distance(moved[:, 0], reference["Y"][:, 0]), 0.03)
                body = moved[moved != -999 * sign] * sign
                self.assertGreaterEqual(body.min(), 0)
                domain = tool.Domain.fit(config["features"], events, target, rng)
                for before, after, reason in ((-500, 1, "feature-outside-range"), (1, -400, "corrected-outside-data-range"), (-999, -999, None),
                                              (1, 1, None)):
                    flags = domain.flags(np.array([[0.5]]), np.array([[before * sign]]), np.array([[after * sign]]))
                    self.assertEqual([k for k, v in flags.items() if v[0]], [reason] if reason else [])

    def test_order_of_the_rows_is_kept(self):
        """At fixed conditions the map rises, far into both tails."""
        config, (events, target, *_), _ = self.pair(10_000, 4)
        steps = np.linspace(-30, 30, 2001)
        C = np.tile([1.0, 0.2], (len(steps), 1))
        moved = fitted(config, events, target).correct(C, np.column_stack([steps, steps]), np.zeros((len(steps), 2)))[:, 0]
        self.assertTrue(np.isfinite(moved).all())
        self.assertTrue((np.diff(moved) > 0).all())

    def test_negative_weights_in_simulation(self):
        """B4: the sign fraction depends on the feature, so |w| describes another distribution."""
        rng = np.random.default_rng(10)

        def signed(rows):
            x, y = rng.uniform(0, 1, rows), rng.normal(size=rows)
            return rows_of([x], [y + x], np.where(rng.random(rows) < 0.4 / (1 + np.exp(-2 * y)), -1.0, 1.0))
        config = settings(["y"], negative_weights="average")
        events, judged = signed(40_000), signed(40_000)
        target, reference = (rows_of([x], [1.2 * rng.normal(size=40_000) + x]) for x in rng.uniform(0, 1, (2, 40_000)))
        self.assertAlmostEqual((events["w"] < 0).mean(), 0.2, delta=0.01)
        found, chains = {}, {}
        for name, weights in (("signed", events["w"]), ("absolute", np.abs(events["w"]))):
            chains[name] = fitted(config, {**events, "w": weights}, target)
            moved = chains[name].correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
            found[name] = distance(moved[:, 0], reference["Y"][:, 0], judged["w"])
        self.assertLessEqual(found["signed"], 0.03)
        self.assertGreater(found["absolute"], 0.03)
        # the judgement of the tool uses the signs as well
        domain = tool.Domain.fit(config["features"], events, target, rng)
        result = tool.judge(tool.Trees(config, THREADS), chains["signed"], [], domain, judged, reference, (events, target), 0.0, 0)
        self.assertLessEqual(result["largest_ks"], 0.03)

    def test_background_subtracted_from_data(self):
        """B4: data = signal and background with weight 1, and a background sample with weight -1."""
        rng = np.random.default_rng(11)
        rows = 30_000
        x = rng.uniform(0, 1, 2 * rows)
        y = np.concatenate([rng.normal(0.2, 1, rows), rng.normal(1.5, 0.7, rows // 2), rng.normal(1.5, 0.7, rows - rows // 2)])
        w = np.concatenate([np.ones(rows + rows // 2), -np.ones(rows - rows // 2)])
        config = settings(["y"], negative_weights="average")
        events, judged = (rows_of([rng.uniform(0, 1, rows)], [rng.normal(size=rows)]) for _ in range(2))
        pure = rng.normal(0.2, 1, 40_000)
        found = {}
        for name, weights in (("signed", w), ("absolute", np.abs(w))):
            moved = fitted(config, events, rows_of([x], [y], weights)).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
            found[name] = distance(moved[:, 0], pure)
        self.assertLessEqual(found["signed"], 0.03)
        self.assertGreater(found["absolute"], 0.03)

    def test_what_is_in_the_data_is_absorbed(self):
        """A second component in 10% of the data closes on such data; the distance to the pure sample stays below that fraction."""
        rng = np.random.default_rng(13)
        config = settings(["y"])

        def mixed(rows):
            return rows_of([rng.uniform(0, 1, rows)], [np.where(rng.random(rows) < 0.1, rng.normal(4, 0.3, rows), rng.normal(size=rows))])
        events, judged = (rows_of([rng.uniform(0, 1, 40_000)], [rng.normal(size=40_000)]) for _ in range(2))
        moved = fitted(config, events, mixed(40_000)).correct(judged["C"], judged["Y"], np.zeros_like(judged["Y"]))
        self.assertEqual(tool.compare_samples({**judged, "Y": moved}, mixed(40_000), config, 0.0)["verdict"], "closes")
        wrong = distance(moved[:, 0], rng.normal(size=40_000))
        self.assertGreater(wrong, 0.05)
        self.assertLess(wrong, 0.1 + 0.02)

    def test_weights_have_no_scale(self):
        """A constant factor on all weights changes no value (D2)."""
        config, (events, target, judged, _), _ = self.pair(3000, 5)
        zero = np.zeros_like(judged["Y"])
        one = fitted(config, events, target).correct(judged["C"], judged["Y"], zero)
        two = fitted(config, {**events, "w": events["w"] * 2 ** -20}, {**target, "w": target["w"] * 1024}).correct(judged["C"], judged["Y"], zero)
        np.testing.assert_allclose(one, two, atol=1e-9)

    def test_replicas_differ_and_the_main_fit_is_repeatable(self):
        config, (events, target, judged, _), _ = self.pair(3000, 6)
        trees, zero = tool.Trees(config, THREADS), np.zeros_like(judged["Y"])
        counts = tuple(tool.group_counts(s, np.random.default_rng(1)) for s in (events, target))
        self.assertEqual(counts[0].sum(), 3000)
        self.assertGreater((counts[0] == 0).sum(), 900)
        first, again = (tool.Chain.fit(trees, config, events, target).correct(judged["C"], judged["Y"], zero) for _ in range(2))
        replica = tool.Chain.fit(trees, config, events, target, (1,), counts).correct(judged["C"], judged["Y"], zero)
        np.testing.assert_array_equal(first, again)
        self.assertGreater(np.sqrt(((first - replica) ** 2).mean()), 0.02)

    def test_domain(self):
        """D4: outside the range, in a gap, beyond the features; few flags for the same population."""
        rng = np.random.default_rng(12)
        x = np.concatenate([rng.uniform(0, 1, 10_000), rng.uniform(2, 3, 10_000)])
        events, target = (rows_of([rng.permutation(x)], [rng.normal(size=20_000)]) for _ in range(2))
        domain = tool.Domain.fit(settings(["y"])["features"], events, target, np.random.default_rng(0))
        for condition, y, moved, reason in ((3.5, 0, 0, "condition-outside-range"), (1.5, 0, 0, "condition-in-sparse-region"),
                                            (0.5, 9, 0, "feature-outside-range"), (0.5, 0, -9, "corrected-outside-data-range"), (0.5, 0, 0, None)):
            flags = domain.flags(np.array([[condition]]), np.array([[y]]), np.array([[moved]]))
            for name, flagged in flags.items():
                if name == reason or reason is None:
                    self.assertEqual(bool(flagged[0]), name == reason, (condition, name))
        same = domain.flags(rng.choice(x, 20_000)[:, None] + rng.uniform(-1e-6, 1e-6, (20_000, 1)), np.zeros((20_000, 1)), np.zeros((20_000, 1)))
        self.assertLessEqual(same["condition-in-sparse-region"].mean(), 0.01)


    def test_a_constant_condition_has_one_scale_whatever_its_last_digit(self):
        """Its spread is 0 or 1e-14; another value is outside the range in both cases, but was "in a sparse region" in the second only."""
        for value in (0.5, 0.1, 91.2, 1e5 + 0.1):
            rng = np.random.default_rng(6)
            events, target = (rows_of([rng.normal(size=4000), np.full(4000, value)], [rng.normal(size=4000)]) for _ in range(2))
            domain = tool.Domain.fit(settings(["y"], ("x", "c"))["features"], events, target, np.random.default_rng(0))
            self.assertEqual(domain.state["scale"][1], 1.0)
            flags = domain.flags(np.array([[0.0, value + 0.01]]), np.zeros((1, 1)), np.zeros((1, 1)))
            self.assertEqual([k for k, v in flags.items() if v[0]], ["condition-outside-range"], value)


@unittest.skipUnless(HAS_NUMPY, "numpy or scipy not installed")
class VerdictTests(unittest.TestCase):
    """Three verdicts from distances of samples with a known difference. The rates over all cases are a study."""

    def gaussians(self, rows, shift, rng, groups=None, offset=0.0, weights=None):
        found = []
        for mean in (0.0, shift):
            codes = None if groups is None else np.arange(rows) % groups
            y = rng.normal(mean, 1, rows) + (0 if groups is None else rng.normal(0, offset, groups)[codes])
            found.append(rows_of([rng.uniform(0, 1, rows)], [y], None if weights is None else weights(rng, rows), codes))
        return found

    @staticmethod
    def shift_for(ks, spread=1.0):
        from scipy.stats import norm
        return 2 * spread * norm.ppf((1 + ks) / 2)

    def verdicts(self, toys, rows, ks, **more):
        config = settings(["y"])
        rng = np.random.default_rng(20)
        return [tool.compare_samples(*self.gaussians(rows, self.shift_for(ks), rng, **more), config, 0.0, (toy,))["verdict"] for toy in range(toys)]

    def test_large_samples_decide(self):
        self.assertEqual(self.verdicts(3, 40_000, 0.0), ["closes"] * 3)
        self.assertEqual(self.verdicts(3, 40_000, 0.10), ["does-not-close"] * 3)

    def test_small_samples_do_not(self):
        """300 rows can not show 0.05; nothing is called closed."""
        self.assertEqual(set(self.verdicts(20, 300, 0.0)), {"inconclusive"})

    def test_rate_at_the_tolerance(self):
        """At most 5% expected; 11 of 100 has a probability of 1% at 5%."""
        found = self.verdicts(100, 5000, 0.05)
        self.assertLessEqual(found.count("closes"), 11)
        self.assertLessEqual(found.count("does-not-close"), 11)

    def test_groups_carry_the_error(self):
        """30 runs with offsets of 0.6 and no difference of the populations: 200 rows per run look like 6,000 rows."""
        config, rng, found = settings(["y"], tolerances={"ks": 0.02, "correlation": 0.5}), np.random.default_rng(21), []
        for toy in range(60):
            samples = self.gaussians(6000, 0.0, rng, groups=30, offset=0.6)
            by_group = tool.compare_samples(*samples, config, 0.0, (toy,))["verdict"]
            by_row = tool.compare_samples(*({**s, "g": np.arange(6000)} for s in samples), config, 0.0, (toy,))["verdict"]
            found.append((by_group, by_row))
        self.assertLessEqual(sum(a == "does-not-close" for a, _ in found), 9)
        self.assertGreater(sum(b == "does-not-close" for _, b in found), 9)

    def test_few_groups_give_no_verdict(self):
        samples = self.gaussians(6000, 1.0, np.random.default_rng(22), groups=8)
        result = tool.compare_samples(*samples, settings(["y"]), 0.0)
        self.assertEqual((result["verdict"], result["reason"]), ("inconclusive", "too-few-effective-groups"))

    def test_heavy_weights_count_as_few_rows(self):
        def weights(rng, rows):
            return np.where(np.arange(rows) < 5, rows, 1.0)
        result = tool.compare_samples(*self.gaussians(20_000, 0.0, np.random.default_rng(23), weights=weights), settings(["y"]), 0.0)
        self.assertEqual((result["verdict"], result["reason"]), ("inconclusive", "too-few-effective-groups"))

    def test_exact_distance(self):
        """Against a plain loop, with ties and weights of both signs."""
        rng = np.random.default_rng(24)
        a, b = rng.integers(0, 6, 40).astype(float), rng.integers(1, 7, 30).astype(float)
        wa, wb = rng.choice([1.0, 2.0, -0.5], 40), rng.choice([1.0, 3.0, -0.5], 30)
        expected = max(abs(sum(w for v, w in zip(a, wa) if v <= x) / sum(wa) - sum(w for v, w in zip(b, wb) if v <= x) / sum(wb)) for x in range(8))
        self.assertAlmostEqual(tool.largest_distance(a, wa, b, wb), expected, places=12)

    def test_signed_weights_are_used_with_their_sign(self):
        """Rows that cancel leave the populations equal; their absolute weights would not."""
        rng = np.random.default_rng(25)
        y, extra = rng.normal(size=30_000), rng.normal(3, 0.5, 6000)
        x = rng.uniform(0, 1, 42_000)
        events = rows_of([x], [np.concatenate([y, extra, extra + 1e-9])], np.concatenate([np.ones(30_000), np.ones(6000), -np.ones(6000)]))
        target = rows_of([rng.uniform(0, 1, 30_000)], [rng.normal(size=30_000)])
        self.assertEqual(tool.compare_samples(events, target, settings(["y"]), 0.0)["verdict"], "closes")
        self.assertEqual(tool.compare_samples({**events, "w": np.abs(events["w"])}, target, settings(["y"]), 0.0)["verdict"], "does-not-close")

    def test_background_widens_the_bound(self):
        """D5: at f = 0.04 a tolerance of 0.05 can not be reached any more, at 0.01 it can."""
        samples = self.gaussians(40_000, 0.0, np.random.default_rng(26))
        self.assertEqual(tool.compare_samples(*samples, settings(["y"]), 0.01)["verdict"], "closes")
        widened = tool.compare_samples(*samples, settings(["y"]), 0.04)
        self.assertEqual(widened["verdict"], "inconclusive")
        plain = tool.compare_samples(*samples, settings(["y"]), 0.0)
        for a, b in zip(widened["entries"], plain["entries"]):
            self.assertAlmostEqual(a["upper"] - b["upper"], 0.04 if a["statistic"] == "ks" else 0.0, places=12)

    def test_condition_bins_see_what_the_sum_hides(self):
        rng = np.random.default_rng(27)
        x = rng.uniform(0, 1, (2, 40_000))
        events, target = rows_of([x[0]], [rng.normal(size=40_000)]), rows_of([x[1]], [rng.normal(np.where(np.abs(x[1] - 0.5) < 0.25, 0.4, -0.4), 0.9)])
        loose = {"tolerances": {"ks": 0.08, "correlation": 0.08}}
        self.assertEqual(tool.compare_samples(events, target, settings(["y"], **loose), 0.0)["verdict"], "closes")
        binned = tool.compare_samples(events, target, settings(["y"], condition_bins={"x": [0, 0.25, 0.75, 1]}, **loose), 0.0)
        self.assertEqual(binned["verdict"], "does-not-close")

    def test_last_bin_holds_its_upper_edge(self):
        rng = np.random.default_rng(46)
        samples = [rows_of([np.repeat([0.0, 1.0], 2000)], [rng.normal(size=4000)]) for _ in range(2)]
        result = tool.compare_samples(*samples, settings(["y"], condition_bins={"x": [0, 0.5, 1]}), 0.0)
        last = [e for e in result["entries"] if e["selection"]][-1]
        self.assertEqual((last["reason"], round(last["effective_groups"]["events"])), (None, 2000))

    def test_cut_sees_a_tail_that_the_distance_does_not(self):
        """2% of the data in a far tail: closes at 0.05, and a cut in the tail is wrong by a factor of about 6."""
        rng = np.random.default_rng(47)

        def sample(tail):
            y = np.where(rng.random(40_000) < tail, rng.uniform(3, 6, 40_000), rng.normal(0.2, 1.1, 40_000))
            return rows_of([rng.uniform(0, 1, 40_000)], [y])
        cut = {"name": "tight", "above": {"y": 3.2}, "tolerance": 0.002}
        events, target = sample(0), sample(0.02)
        self.assertEqual(tool.compare_samples(events, target, settings(["y"]), 0.0)["verdict"], "closes")
        result = tool.compare_samples(events, target, settings(["y"], cuts=[cut]), 0.0)
        entry = result["entries"][-1]
        self.assertEqual((result["verdict"], entry["statistic"], entry["state"]), ("does-not-close", "cut", "does-not-close"))
        for side, table in (("events", events), ("target", target)):
            self.assertAlmostEqual(entry["efficiency"][side], (table["Y"][:, 0] > 3.2).mean(), places=12)
        self.assertGreater(entry["efficiency"]["target"], 5 * entry["efficiency"]["events"])
        self.assertEqual(tool.compare_samples(events, sample(0), settings(["y"], cuts=[cut]), 0.0)["verdict"], "closes")
        # a background of 2% may explain the difference
        self.assertNotEqual(tool.compare_samples(events, target, settings(["y"], cuts=[cut]), 0.02)["verdict"], "does-not-close")

    def test_cut_on_two_features_and_empty_cut(self):
        rng = np.random.default_rng(48)
        samples = [rows_of([rng.uniform(0, 1, 20_000)], [rng.normal(size=20_000), rng.normal(size=20_000)]) for _ in range(2)]
        cuts = [{"name": "both", "above": {"a": 0}, "below": {"b": 0}, "tolerance": 0.05}, {"name": "none", "above": {"a": 50}, "tolerance": 0.5}]
        result = tool.compare_samples(*samples, settings(["a", "b"], cuts=cuts), 0.0)
        both, none = result["entries"][-2:]
        Y = samples[0]["Y"]
        self.assertAlmostEqual(both["efficiency"]["events"], ((Y[:, 0] > 0) & (Y[:, 1] < 0)).mean(), places=12)
        self.assertEqual((both["state"], none["state"], none["reason"]), ("closes", "inconclusive", "too-few-rows-pass-the-cut"))
        self.assertEqual((result["verdict"], result["reason"]), ("inconclusive", "too-few-rows-pass-the-cut"))

    def test_errors_that_rest_on_few_rows_do_not_close(self):
        """Without a failing row, or with nearly all rows at one value, the estimated error is 0 and says nothing."""
        rng = np.random.default_rng(53)

        def samples(off, continuous):       # off: rows that differ from the common value 0
            return [rows_of([rng.uniform(0, 1, 4000)], [np.r_[rng.normal(5, 1, off), np.zeros(4000 - off)] if not continuous
                                                       else np.r_[rng.normal(size=4000 - off), np.full(off, -50.0)]]) for _ in range(2)]
        for off, reason in ((0, "too-few-rows-fail-the-cut"), (24, "too-few-rows-fail-the-cut"), (25, None)):
            with self.subTest("cut", off=off):
                entry = tool.compare_samples(*samples(off, True), settings(["y"], cuts=[{"name": "loose", "above": {"y": -20}, "tolerance": 0.1}]),
                                             0.0)["entries"][-1]
                self.assertEqual((entry["state"], entry["reason"]), ("inconclusive" if reason else "closes", reason))
        for off, reason in ((24, "too-few-rows-off-the-most-common-value"), (25, None)):
            with self.subTest("distance and correlation", off=off):
                config = settings(["y"], tolerances={"ks": 0.1, "correlation": 0.9})
                entries = [e for e in tool.compare_samples(*samples(off, False), config, 0.0)["entries"] if e["of"] == "feature"]
                self.assertEqual({e["statistic"] for e in entries}, {"ks", "correlation"})
                self.assertEqual({(e["state"], e["reason"]) for e in entries}, {("inconclusive" if reason else "closes", reason)})
        few = [rows_of([rng.uniform(0, 1, 24)], [rng.normal(size=24)]) for _ in range(2)]
        self.assertNotEqual(tool.compare_samples(*few, settings(["y"], tolerances={"ks": 0.99, "correlation": 0.99}), 0.0)["verdict"], "closes")

    def test_twelve_groups_can_close(self):
        """The 25 rows are rows. Groups need 10, also among the rows that carry the error, and have a reason of their own."""
        loose = {"ks": 0.5, "correlation": 0.5}
        rng = np.random.default_rng(54)
        samples = self.gaussians(6000, 0.0, rng, groups=12)
        cut = [{"name": "c", "above": {"y": 1}, "tolerance": 0.4}]
        self.assertEqual(tool.compare_samples(*samples, settings(["y"], tolerances=loose, cuts=cut), 0.0)["verdict"], "closes")
        for sample in samples:              # the rows above 5 are many, but of 9 groups
            sample["Y"][:, 0] = np.where((sample["g"] < 9) & (rng.random(6000) < 0.2), rng.uniform(6, 7, 6000), np.minimum(sample["Y"][:, 0], 4))
        cut[0]["above"] = {"y": 5}
        result = tool.compare_samples(*samples, settings(["y"], tolerances=loose, cuts=cut), 0.0)
        self.assertEqual((result["verdict"], result["reason"]), ("inconclusive", "too-few-groups-to-close"))
        self.assertEqual(result["reason_entry"]["statistic"], "cut")

    def test_correlation_rests_on_the_common_rows(self):
        """40 rows off the common value in each column, 0 in both: no verdict on their correlation. With 200 common rows it closes."""
        rng = np.random.default_rng(55)
        for common, verdict, reason in ((0, "inconclusive", "too-few-rows-off-the-most-common-value"), (24, "inconclusive",
                                        "too-few-rows-off-the-most-common-value"), (200, "closes", None)):
            with self.subTest(common=common):
                samples = []
                for _ in range(2):
                    Y = np.zeros((20_000, 2))
                    Y[:40 + common, 0], Y[40:80 + common, 1] = rng.exponential(1, 40 + common), rng.exponential(1, 40 + common)
                    samples.append(rows_of([rng.uniform(0, 1, 20_000)], [Y[:, 0], Y[:, 1]]))
                config = settings([{"name": n, "kind": "spike", "spike_at": 0} for n in "ab"], tolerances={"ks": 0.1, "correlation": 0.2})
                result = tool.compare_samples(*samples, config, 0.0)
                self.assertEqual((result["verdict"], result["reason"]), (verdict, reason))
                self.assertEqual(result["reason_entry"], reason and {"statistic": "correlation", "columns": ["a", "b"], "selection": None})

    def test_differing_conditions_are_no_failure_of_the_correction(self):
        rng = np.random.default_rng(28)
        x = rng.uniform(0, 1, 20_000), rng.uniform(0, 1, 20_000) ** 1.5
        result = tool.compare_samples(*(rows_of([v], [3 * v + rng.normal(size=20_000)]) for v in x), settings(["y"]), 0.0)
        self.assertEqual((result["verdict"], result["reason"]), ("inconclusive", "conditions-differ"))


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class RunTests(unittest.TestCase):
    """The command line with small samples."""

    def test_transfer_outside_the_control_region(self):
        """A4: the mismodelling grows with a condition; the validation sample lies beyond the control sample."""
        with workspace(features=["y"], conditioning=["x"]) as work:
            rng = np.random.default_rng(30)
            for sample, low in (("control", 0.0), ("validation", 1.0)):
                for side in ("events", "target"):
                    x = rng.uniform(low, low + 1, 40_000)
                    work.tables[f"{sample}_{side}"] = {"energy": x, "x": x, "y": rng.normal(size=40_000) + (0.8 * x ** 2 if side == "target" else 0)}
            code, answer = work.save().fit()
            self.assertEqual((code, answer["status"], answer["verdict"]), (1, "failed", "does-not-close"), answer)
            self.assertEqual((answer["control"]["verdict"], answer["validation"]["verdict"]), ("closes", "does-not-close"))
            self.assertGreaterEqual(answer["validation"]["out_of_domain"], 0.95)
            self.assertEqual(answer["status_labels"], ["failed", "synthetic"])
            code, answer = work.call("--correction", work.folder / "out" / "correction", "--apply", work.folder / "validation_events.npz",
                                     "--out-dir", work.folder / "later", "--status", "synthetic")
            self.assertEqual((code, answer["status"], answer["status_labels"]), (1, "failed", ["failed", "synthetic"]))

    def test_transfer_with_a_missing_condition(self):
        """A4: the mismodelling depends on a variable that is no condition and differs between the samples."""
        with workspace(features=["y"], conditioning=["x"]) as work:
            rng = np.random.default_rng(31)
            for sample, share in (("control", 0.2), ("validation", 0.7)):
                for side in ("events", "target"):
                    x, late = rng.uniform(0, 1, 40_000), rng.random(40_000) < share
                    work.tables[f"{sample}_{side}"] = {"energy": x, "x": x, "y": rng.normal(size=40_000) + (0.6 * late if side == "target" else 0)}
            code, answer = work.save().fit()
            self.assertEqual((code, answer["control"]["verdict"], answer["validation"]["verdict"]), (1, "closes", "does-not-close"), answer)
            self.assertLess(answer["validation"]["out_of_domain"], 0.05)

    def test_conditions_that_differ(self):
        """B7: features equal at equal conditions; the matching makes the comparison fair."""
        for match in (True, False):
            with self.subTest(match=match), workspace(match_conditions=match) as work:
                rng = np.random.default_rng(32)
                for sample in ("control", "validation"):
                    for side, mean in (("events", 1.0), ("target", 1.3)):
                        work.tables[f"{sample}_{side}"] = pair_sample(40_000, rng, False, mean)
                code, answer = work.save().fit()
                control = work.report()["control"]
                if match:
                    self.assertEqual((code, answer["verdict"]), (0, "closes"), answer)
                    self.assertLess(max(e["value"] for e in control["entries"] if e["statistic"] == "ks"), 0.02)
                    self.assertLess(control["matching_of_conditions"]["effective_rows_after"], 19_900)
                    self.assertLessEqual(max(c["rms"] for c in control["change_of_values"].values()), 0.10)
                else:
                    self.assertEqual((code, answer["control"]["reason"]), (3, "conditions-differ"), answer)

    def test_small_samples_are_inconclusive(self):
        with workspace(rows=1500, replicas=2) as work:
            code, answer = work.save().fit("--apply", work.folder / "other.npz")
            self.assertEqual((code, answer["status"], answer["verdict"]), (3, "incomplete", "inconclusive"), answer)
            names = {p.name for p in (work.folder / "out").iterdir()}
            self.assertEqual(names, {"correction", "closure_report.json", "other.corrected.npz", "other.corrected.r01.npz", "other.corrected.r02.npz",
                                     "other.corrected.npz.json"})
            side = json.loads((work.folder / "out" / "other.corrected.npz.json").read_text())
            self.assertEqual((side["status"], side["verdict"], side["status_labels"]), ("incomplete", "inconclusive", ["synthetic", "unvalidated"]))
            with np.load(work.folder / "out" / "other.corrected.npz") as main, np.load(work.folder / "out" / "other.corrected.r01.npz") as one, \
                    np.load(work.folder / "out" / "other.corrected.r02.npz") as two:
                self.assertEqual(set(one.files), {"id", "energy", "angle", "width", "depth"})
                self.assertGreater(np.abs(one["width"] - two["width"]).mean(), 0.01)
                self.assertGreater(np.abs(one["width"] - main["width"]).mean(), 0.01)
            report = work.report()
            self.assertGreater(report["validation"]["replicas"]["depth"]["rms_spread_per_row"], 0.01)
            self.assertIn("seed", report["defaults_used"])
            self.assertNotIn("replicas", report["defaults_used"])

    def test_too_few_rows_write_nothing(self):
        with workspace(rows=600) as work:
            code, answer = work.save().fit()
            self.assertEqual((code, answer["status"], answer["verdict"], answer["reason"]), (3, "incomplete", "inconclusive", "too-few-rows"))
            self.assertFalse((work.folder / "out").exists())
            self.assertFalse(list(work.folder.glob(".correct*")))

    def test_groups_are_not_split(self):
        with workspace(rows=3000, group_column={"events": None, "target": "run"}) as work:
            for name in ("control_target", "validation_target"):
                work.tables[name]["run"] = np.arange(3000) % 40
            code, answer = work.save().fit()
            self.assertEqual(code, 3, answer)
            report = work.report()
            self.assertEqual(report["control"]["rows"]["target"], 1500)
            self.assertAlmostEqual(report["control"]["entries"][0]["effective_groups"]["target"], 20)
            self.assertTrue(any("40 group(s) of the data" in w for w in report["warnings"]))
            sample = tool.read_sample(work.folder / "control_target.npz", "target", tool.check_config(work.config)[0])
            first = tool.halves(sample, np.random.default_rng(0))
            self.assertFalse(set(sample["g"][first]) & set(sample["g"][~first]))

    def test_kind_of_the_groups_in_the_split_test(self):
        """One name for the groups of both tables says one kind, two names two kinds; the user's word goes first, and the report says what was used."""
        labels = {"events": np.repeat(np.arange(100, 140), 10), "target": np.repeat(np.arange(120.0, 160.0), 10)}
        def record(columns, given=None, labels=labels):
            seen = {}
            def spy(Xr, wr, gr, Xt, wt, gt, **options):
                seen.update(options, groups=(gr, gt))
                return original(Xr, wr, gr, Xt, wt, gt, **options)
            rng, sides = np.random.default_rng(12), []
            for side, column in zip(("events", "target"), columns):
                kept = labels[side] if column else None
                sides.append({"path": side, "C": rng.normal(size=(400, 1)), "Y": rng.normal(size=(400, 1)), "w": np.ones(400), "labels": kept, "grouped": column is not None,
                              "g": np.arange(400) if kept is None else np.unique(kept, return_inverse=True)[1]})
            config = {"group_column": dict(zip(("events", "target"), columns)), "same_group_kind": given, "confidence_level": 0.95, "seed": 0, "classifier": "logistic"}
            original = domain_shift_report.split_test
            with unittest.mock.patch.object(domain_shift_report, "split_test", spy):
                return tool.split_test_record(*sides, config), seen
        for columns, given, used, shown in ((("run", "run"), None, True, True), (("run", "file"), None, False, False), (("run", "file"), True, True, True),
                                            (("run", "run"), False, False, False), (("run", None), None, False, None), ((None, None), None, True, None)):
            with self.subTest(columns=columns, given=given):
                result, seen = record(columns, given)
                self.assertEqual((seen["same_group_kind"], result["same_group_kind"]), (used, shown))
                self.assertEqual(result["status"], "ok")
                if shown:  # 20 runs are in both files: they are recognised by their labels, not by their place in a list
                    self.assertEqual(set(seen["groups"][0].tolist()) & set(seen["groups"][1].tolist()), set(range(120, 140)))
        unnamed = {**labels, "events": np.where(labels["events"] == 100, np.nan, labels["events"])}
        self.assertEqual(record(("run", "run"), None, unnamed)[0]["same_group_kind"], False)
        with self.assertRaisesRegex(tool.InputError, "same_group_kind: events: group_column: a group label is not finite"):
            record(("run", "run"), True, unnamed)

    def test_groups_of_both_samples_in_a_whole_run(self):
        with workspace(rows=3000, group_column="run") as work:
            for table in work.tables.values():
                table["run"] = np.arange(len(table["energy"])) % 60
            code, answer = work.save().fit()
            self.assertIn(code, (0, 1, 3), answer)
            for sample in ("control", "validation"):
                for part in (work.report()[sample], work.report()[sample]["before_correction"]):
                    self.assertIs(part["split_test"]["same_group_kind"], True)
        for bad in (1, 0, "true", []):
            with self.assertRaisesRegex(tool.InputError, "same_group_kind: need null, true or false"):
                tool.check_config({**work.config, "same_group_kind": bad})

    def test_judged_rows_entered_no_fit(self):
        """Neither the correction, nor the domain, nor the matching of the conditions has seen a row it is judged on."""
        def seen(*samples):
            return {row.tobytes() for s in samples for row in s["C"]}
        fits, matched = [], []
        original = tool.Chain.fit, tool.matching_weights, tool.judge

        def fit(trees, config, events, target, *more):
            fits.append(seen(events, target))
            return original[0](trees, config, events, target, *more)

        def matching(trees, train, judged):
            matched.append((seen(*train), seen(judged)))
            return original[1](trees, train, judged)

        def judge(trees, chain, replicas, domain, events, target, *more):
            self.assertFalse(set().union(*fits) & seen(events, target))
            return original[2](trees, chain, replicas, domain, events, target, *more)
        with workspace(rows=1500, replicas=2) as work, unittest.mock.patch.object(tool.Chain, "fit", fit), \
                unittest.mock.patch.object(tool, "matching_weights", matching), unittest.mock.patch.object(tool, "judge", judge):
            code, answer = work.save().fit()
        self.assertEqual((code, len(fits), len(matched)), (3, 3, 3), answer)
        for train, judged in matched:
            self.assertTrue(train and judged)
            self.assertFalse(train & judged)

    def test_same_rows_in_single_precision_are_found(self):
        rng = np.random.default_rng(49)
        first = rows_of([rng.normal(size=500)], [rng.normal(size=500)])
        rounded = {**first, "C": first["C"].astype(np.float32).astype(float), "Y": first["Y"].astype(np.float32).astype(float)}
        self.assertEqual(tool.shared_rows(first, rounded), 1.0)
        self.assertEqual(tool.shared_rows(first, rows_of([rng.normal(size=500)], [rng.normal(size=500)])), 0.0)

    def test_marks_in_any_table_are_named(self):
        """An undeclared -999 in few rows: too few for a refusal, but named in the warnings, also for a stored correction."""
        with workspace(rows=1500) as work:
            work.config["id_column"] = "id"
            work.tables["other"]["width"][:3] = -999
            work.tables["control_target"]["depth"][:8] = work.tables["control_target"]["depth"].max() + 0.5
            code, answer = work.save().fit("--apply", work.folder / "other.npz")
            self.assertEqual(code, 3, answer)
            text = "\n".join(answer["warnings"])
            self.assertRegex(text, "other.npz: 'width' has 1 repeated value.*: -999.0 \\(3 rows\\)")
            self.assertRegex(text, "control_target.npz: 'depth' has 1 repeated value.*\\(8 rows\\)")
            self.assertEqual(text.count("apart from the other values"), 2)
            self.assertRegex(text, "validation, events: 100% of the ids")
            code, answer = work.call("--correction", work.folder / "out" / "correction", "--apply", work.folder / "other.npz", "--out-dir",
                                     work.folder / "later")
            self.assertRegex("\n".join(answer["warnings"]), "'width' has .* -999.0")
        notes = tool.mark_notes("t.csv", "n", [(float(v), 2 + (v == 30)) for v in range(11, 40)])
        self.assertEqual(len(notes), 1)
        self.assertIn("'n' has 29 repeated value(s) apart from the other values: 30.0 (3 rows), 11.0 (2 rows), 12.0 (2 rows), ...", notes[0])
        self.assertEqual(tool.mark_notes("t.csv", "n", []), [])
        rng = np.random.default_rng(50)
        self.assertEqual(tool.repeated_marks(rng.exponential(1, 100_000).astype(np.float32), False), [])
        self.assertEqual(tool.repeated_marks(rng.poisson(3, 100_000), True), [])
        self.assertEqual(tool.repeated_marks(np.append(rng.poisson(3, 1000), [-999, -999]), True), [(-999.0, 2)])

    def test_data_are_never_corrected(self):
        with workspace(rows=1500) as work:
            work.save()
            for name in ("control_target", "validation_target"):
                code, answer = work.fit("--apply", work.folder / f"{name}.npz")
                self.assertEqual((code, answer["status"]), (2, "rejected"))
                self.assertIn("never corrected", answer["error"])
            self.assertEqual(work.fit()[0], 3)
            for name in ("control_target", "validation_target"):
                shutil.copy(work.folder / f"{name}.npz", work.folder / "renamed.npz")
                code, answer = work.call("--correction", work.folder / "out" / "correction", "--apply", work.folder / "renamed.npz",
                                         "--out-dir", work.folder / "later")
                self.assertEqual(code, 2)
                self.assertIn("never corrected", answer["error"])

    def test_every_setting_has_an_effect(self):
        """No setting is taken and then ignored: each one changes the corrected values, the comparison or the warnings."""
        changes = {
            "weight_column": {"weight_column": "w"}, "group_column": {"group_column": "g"}, "id_column": {"id_column": "id"},
            "target_background_fraction": {"target_background_fraction": {"control": 0.0, "validation": 0.01}}, "chained": {"chained": False},
            "match_conditions": {"match_conditions": False}, "condition_bins": {"condition_bins": {"energy": [0, 1, 9]}},
            "cuts": {"cuts": [{"name": "c", "below": {"depth": 0}, "tolerance": 0.1}]}, "replicas": {"replicas": 2},
            "confidence_level": {"confidence_level": 0.9}, "quantile_levels": {"quantile_levels": 11}, "seed": {"seed": 1},
            "tolerances": {"tolerances": {"ks": 0.9, "correlation": 0.04}}, "lower": {"features": [{"name": "width", "lower": -60}, "depth"]},
            "upper": {"features": ["width", {"name": "depth", "upper": 60}]},
            **{f"training.{k}": {"training": {k: v}} for k, v in (("rounds", 20), ("max_depth", 2), ("eta", 0.3), ("min_child_weight", 5))}}
        self.assertEqual({k.split(".")[0] for k in changes} | {"negative_weights", "classifier", "same_group_kind"},
                         {*tool.DEFAULTS, "tolerances", "lower", "upper"})

        def outcome(work, changed):
            before = work.config
            work.config = {**before, **changed}
            with tempfile.TemporaryDirectory() as folder:
                code, answer = work.save().fit("--apply", work.folder / "other.npz", out=f"{folder}/out")
                work.config = before
                self.assertIn(code, (0, 1, 3), answer)
                report = json.loads((Path(folder) / "out" / "closure_report.json").read_text())
                with np.load(Path(folder) / "out" / "other.corrected.npz") as written:
                    values = [written[c].tolist() for c in ("width", "depth")]
            return json.dumps([values, report["warnings"], report["control"], report["validation"]], sort_keys=True)
        with workspace(rows=1200, classifier="logistic") as work:
            rng = np.random.default_rng(51)
            for table in work.tables.values():
                table.update(w=rng.uniform(0.5, 1.5, 1200), g=np.arange(1200) // 2)
            plain = outcome(work, {})
            self.assertEqual(plain, outcome(work, {}))
            for name, changed in changes.items():
                with self.subTest(name):
                    self.assertNotEqual(plain, outcome(work, changed))

    def test_unexpected_error_is_not_exit_1(self):
        """Exit 1 means does-not-close and nothing else."""
        with unittest.mock.patch.object(tool, "run", side_effect=ZeroDivisionError("x")), workspace(rows=5) as work:
            code, answer = work.call("--out-dir", work.folder / "out")
        self.assertEqual((code, answer["status"]), (2, "rejected"))
        self.assertIn("ZeroDivisionError", answer["error"])

    def test_random_numbers_follow_the_id(self):
        """D3 for spike features: another row order gives every row the same value."""
        with workspace(rows=6000, features=[{"name": "isolation", "kind": "spike", "spike_at": 0}], conditioning=["energy"],
                       id_column=["event", "photon"]) as work:
            rng = np.random.default_rng(33)
            for name, table in work.tables.items():
                share, rows = (0.3 if "target" in name else 0.5), len(table["energy"])     # rows leave the spike: these use the number
                table.update(isolation=np.where(rng.random(rows) < share, 0, rng.exponential(1, rows)).astype(np.float32),
                             event=np.arange(rows) // 2 + 2 ** 53, photon=np.arange(rows) % 2)
            order = rng.permutation(6000)
            work.tables["shuffled"] = {k: v[order] for k, v in work.tables["other"].items()}
            code, answer = work.save().fit("--apply", work.folder / "other.npz", work.folder / "shuffled.npz")
            self.assertIn(code, (0, 3), answer)
            with np.load(work.folder / "out" / "other.corrected.npz") as one, np.load(work.folder / "out" / "shuffled.corrected.npz") as two:
                np.testing.assert_array_equal(one["isolation"][order], two["isolation"])
                np.testing.assert_array_equal(one["event"], work.tables["other"]["event"])
                self.assertAlmostEqual((one["isolation"] == 0).mean(), 0.3, delta=0.04)
            del work.tables["other"]["photon"]
            work.config["id_column"] = "event"
            code, answer = work.save().fit("--apply", work.folder / "other.npz", out="again")
            self.assertEqual(code, 2, answer)
            self.assertIn("repeat an id", answer["error"])

    def test_csv_keeps_other_columns_as_stored(self):
        with workspace(rows=1500) as work:
            table = work.save().tables["other"]
            lines = ["name,energy,angle,width,depth,note"]
            lines += [f"{k:05d},{float(table['energy'][k])!r},{float(table['angle'][k])!r},{float(table['width'][k])!r},{float(table['depth'][k])!r},a b"
                      for k in range(50)]
            (work.folder / "table.csv").write_text("\n".join(lines) + "\n")
            code, answer = work.fit("--apply", work.folder / "table.csv", "--keep-columns", "name,energy")
            self.assertEqual(code, 3, answer)
            written = (work.folder / "out" / "table.corrected.csv").read_text().splitlines()
            self.assertEqual(written[0], "name,energy,width,depth,width_uncorrected,depth_uncorrected,correction_out_of_domain")
            self.assertEqual(written[8].split(",")[:2], ["00007", repr(float(table["energy"][7]))])
            self.assertEqual(float(written[8].split(",")[4]), table["width"][7])

    def test_bad_input(self):
        """D1: exit 2 with a reason, and nothing written."""
        def drop(name, column):
            return lambda work: work.tables[name].pop(column)

        def put(name, column, row, value):
            return lambda work: work.tables[name][column].__setitem__(row, value)

        def configure(**changes):
            return lambda work: work.config.update(changes)

        def same_tables(work):
            work.tables["validation_target"] = work.tables["control_target"]

        def shared_rows(work):
            rows = work.tables["validation_events"]
            for key, values in rows.items():
                values[:200] = work.tables["control_events"][key][:200]

        def one_value(work):
            work.tables["control_target"]["width"][:90] = 0.5
        def other_side(work):
            for name, table in work.tables.items():
                table["width"] = np.where(np.arange(1500) % 5 == 0, 0, np.abs(table["width"]) * (-1 if name == "validation_target" else 1))
            work.config.update(features=[{"name": "width", "kind": "spike", "spike_at": 0}], id_column="id")
        cases = {
            "other side of its spike": other_side,
            "beyond 1e\\+100": put("control_events", "width", 5, 1e200),
            "weight_column is also": configure(weight_column="width"),
            "id_column is also": configure(id_column="width"),
            "at least one entry": configure(cuts=[{"name": "c", "tolerance": 0.1}]),
            "tolerance must be a number above 0": configure(cuts=[{"name": "c", "tolerance": 0, "above": {"width": 1}}]),
            "above and below are objects": configure(cuts=[{"name": "c", "tolerance": 0.1, "above": {"energy": 1}}]),
            "fewer than two whole numbers": configure(features=[{"name": "width", "kind": "integer", "lower": 0.2, "upper": 1.5}], id_column="id"),
            "\\['width'\\] not found": drop("control_events", "width"),
            "'angle' is not finite": put("validation_target", "angle", 5, np.nan),
            "'depth' is not finite": put("other", "depth", 5, np.inf),
            "not continuous": one_value,
            "same content": same_tables,
            "must be independent": shared_rows,
            "unknown keys \\['order'\\]": configure(order=["width"]),
            "missing keys \\['correlation'\\]": configure(tolerances={"ks": 0.1}),
            "name its id_column": configure(features=[{"name": "width", "kind": "integer"}]),
            "is declared integer": configure(features=[{"name": "width", "kind": "integer"}], id_column="id"),
            "both sides of its spike": configure(features=[{"name": "width", "kind": "spike", "spike_at": 0}], id_column="id"),
            "beyond its declared lower": configure(features=[{"name": "width", "lower": 0}]),
            "named twice": configure(conditioning=["width"]),
            "one refit gives no spread": configure(replicas=1),
            "no such file": configure(validation={"events": "absent.npz", "target": "validation_target.npz", "description": "x"}),
            "ks must be a number": configure(tolerances={"ks": True, "correlation": 0.1}),
        }
        for message, change in cases.items():
            with self.subTest(message), workspace(rows=1500) as work:
                change(work)
                code, answer = work.save().fit("--apply", work.folder / "other.npz")
                self.assertEqual((code, answer["status"]), (2, "rejected"), answer)
                self.assertRegex(answer["error"], message)
                self.assertFalse((work.folder / "out").exists())
                self.assertFalse(list(work.folder.glob(".correct*")))

    def test_negative_weights_need_a_decision(self):
        with workspace(rows=3000, weight_column={"events": "w", "target": None}) as work:
            rng = np.random.default_rng(34)
            for name in ("control_events", "validation_events"):
                work.tables[name]["w"] = np.where(rng.random(3000) < 0.1, -1.0, 1.0)
            code, answer = work.save().fit()
            self.assertEqual(code, 2)
            self.assertIn('"negative_weights": "average"', answer["error"])
            work.config["negative_weights"] = "average"
            code, answer = work.save().fit()
            self.assertEqual(code, 3, answer)
            self.assertEqual(work.report()["control"]["split_test"]["reason"], "negative-weights")

    def test_command_line_refusals(self):
        with workspace(rows=1500) as work:
            f = work.save().folder
            for arguments, message in ((("--out-dir", f / "out"), "needs --events"),
                                       (("--correction", f, "--out-dir", f / "out"), "needs --apply"),
                                       (("--correction", f, "--config", f / "config.json", "--apply", f / "other.npz", "--out-dir", f / "out"), "takes no"),
                                       (("--correction", f, "--apply", f / "other.npz", "--out-dir", f / "out"), "no such file"),
                                       (("--events", f / "control_events.npz", "--target", f / "control_target.npz", "--config", f / "config.json",
                                         "--keep-columns", "energy", "--out-dir", f / "out"), "there are none"),
                                       (("--corr", f, "--out-dir", f / "out"), "unrecognized")):
                code, answer = work.call(*arguments)
                self.assertEqual((code, answer["status"]), (2, "rejected"))
                self.assertIn(message, answer["error"])
            (f / "out").mkdir()
            (f / "out" / "mine").write_text("x")
            code, answer = work.fit()
            self.assertEqual(code, 2)
            self.assertEqual([p.name for p in (f / "out").iterdir()], ["mine"])


class ContractTests(unittest.TestCase):
    def test_split_test_fixture(self):
        """The split-test result this lane uses (I5)."""
        for result in checks.strict_json(checks.FIXTURES / "split_test.json").values():
            self.assertEqual(checks.split_test_problems(result), [])

    @unittest.skipUnless(HAS_NUMPY, "numpy or scipy not installed")
    def test_missing_xgboost(self):
        """D2: named with its remedy, exit 3, nothing written."""
        with workspace(rows=50) as work:
            present = sys.modules.get("xgboost")
            sys.modules["xgboost"] = None
            try:
                code, answer = work.save().fit()
            finally:
                sys.modules.pop("xgboost")
                if present is not None:
                    sys.modules["xgboost"] = present
            self.assertEqual((code, answer["status"]), (3, "missing-dependency"))
            self.assertIn("xgboost", answer["install"])
            self.assertFalse((work.folder / "out").exists())


if __name__ == "__main__":
    unittest.main()
