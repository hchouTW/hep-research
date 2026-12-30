"""Lane K: weak_supervision_tests.py. Expected values come from closed forms (Li and Ma, normal and Student distributions), from toys of known
truth, or from the conditions of the package; the BDT parts need xgboost."""
import csv
import importlib.util
import json
import math
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
try:
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None
import weak_supervision_tests as tool  # noqa: E402
from contracts import validate  # noqa: E402

SCRIPT = ROOT / "skills" / "hep-ml" / "scripts" / "weak_supervision_tests.py"
UNSUPERVISED = ROOT / "contracts" / "fixtures" / "artifacts" / "valid" / "ml_v28_unsupervised_anomaly.json"
THREADS = {name: "1" for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}
TREES = {"folds": 5, "backend": "xgboost", "objective": "auc", "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [30]}}
# a user's classifier: difference of the class means, out of fold; MODE changes what it does wrong
USER_CHAIN = """
import csv, sys, time
import numpy as np
mode, table, out = sys.argv[1:4]
rows = np.genfromtxt(table, delimiter=",", names=True)
if mode == "wait":
    open(sys.argv[4], "w").write("started")
    time.sleep(600)
if mode == "break":
    sys.exit("no licence")
x = np.column_stack([rows["x0"], rows["x1"]])
y, fold = rows["in_signal_region"] == 1, (rows["event"] % 4).astype(int)
if mode == "split":
    fold = (rows["row"] % 4).astype(int)
score = np.empty(len(y))
for k in range(4):
    train = fold != k
    score[fold == k] = x[fold == k] @ (x[train & y].mean(0) - x[train & ~y].mean(0))
if mode == "mass":
    score = -abs(rows["mass"] - 150)
if mode == "massfold":
    fold = (rows["mass"] // 20).astype(int)
if mode == "constant":
    score[:] = 0
if mode == "gap":
    rows, score, fold = rows[1:], score[1:], fold[1:]
if mode == "nan":
    score[0] = np.nan
with open(out, "w", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["row", "score"] + ["fold"] * (mode != "pooled"))
    if mode == "nofold":
        fold = np.where(rows["row"] < 200, np.nan, fold)
    writer.writerows([int(r), repr(float(s))] + [k if mode == "nofold" else f"part {k}"] * (mode != "pooled") for r, s, k in zip(rows["row"], score, fold))
"""


def toys(seed, events, bump=0.0):
    """Falling mass on [100, 200) and two features; with bump, x0 is larger near mass 150."""
    rng = np.random.default_rng(seed)
    mass = 100 - 50 * np.log(1 - rng.random(events) * (1 - math.exp(-2)))
    x = rng.normal(size=(events, 2))
    x[:, 0] += bump * np.exp(-0.5 * ((mass - 150) / 10) ** 2)
    return {"mass": mass, "x0": x[:, 0], "x1": x[:, 1]}


def signal_toys(seed, events):
    rng = np.random.default_rng(seed)
    return {"mass": rng.normal(150, 4, events), "x0": rng.normal(2.5, 0.5, events), "x1": rng.normal(2.5, 0.5, events)}


def settings(**changes):
    cfg = {"features": ["x0", "x1"], "resonant_variable": "mass", "range": [100, 200], "signal_region": [140, 160], "background_sample": "simulation",
           "background_function": {"family": "expo-poly", "order": 1}, "selected_fraction": 0.1, "events_per_run": 1000, "classifier": {"train_bdt": TREES}}
    return {k: v for k, v in {**cfg, **changes}.items() if v is not None}


@unittest.skipUnless(np is not None, "numpy or scipy not installed")
class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def config(self, **changes):
        path = self.folder / "config.json"
        path.write_text(json.dumps(settings(**changes)))
        cfg = tool.read_config(path)
        cfg["folder"] = str(self.folder)
        return cfg

    def chain(self, **changes):
        return tool.Chain(self.config(**changes), str(self.folder))

    def user_chain(self, mode, *more):
        (self.folder / "user_chain.py").write_text(USER_CHAIN)
        return {"command": " ".join([sys.executable, "-B user_chain.py", mode, "{events} {scores}", *map(str, more)])}

    def call(self, *options, background=None, signal_events=None, status="synthetic", **changes):
        """Exit code, report on stdout and standard error of a call of the script."""
        (self.folder / "config.json").write_text(json.dumps(settings(**changes)))
        arguments = [sys.executable, "-B", str(SCRIPT), "--config", str(self.folder / "config.json"), "--out-dir", str(self.folder / "out"), "--status", status, *options]
        for name, table in (("--background", background), ("--signal", signal_events)):
            if table is not None:
                np.savez(self.folder / f"{name[2:]}.npz", **table)
                arguments += [name, str(self.folder / f"{name[2:]}.npz")]
        done = subprocess.run(arguments, capture_output=True, text=True, env={**os.environ, **THREADS, "TMPDIR": str(self.folder)},
                              timeout=600)
        self.assertNotIn("Traceback", done.stderr)
        return done.returncode, json.loads(done.stdout), done.stderr

    def assert_nothing_left(self):
        self.assertFalse((self.folder / "out").exists())
        self.assertEqual(list(self.folder.glob("weak-supervision-*")), [])


class FitTests(Case):
    def test_all_kept_events_in_the_signal_region(self):
        """Empty sidebands: n events in a region of width 20 of 100 give z^2 = 2 n ln(100/20) for a constant background, and the yield is n."""
        for function in ({"family": "bernstein", "order": 0}, {"family": "expo-poly", "order": 1}):  # the slope is 0 by symmetry
            chain = self.chain(background_function=function)
            low, high = chain.cfg["signal_region"]
            for n in (5, 100, 3000):
                with self.subTest(function=function, n=n):
                    z, fitted = chain.local_z(np.full(n, (low + high) / 2))
                    self.assertAlmostEqual(z, math.sqrt(2 * n * math.log(5)), delta=1e-6 * z)
                    self.assertEqual(fitted, n)

    def test_local_z_is_the_on_off_significance_for_a_flat_background(self):
        """Constant background, 16 sideband bins of 5 (width 80) and a signal region of width 20: on/off counting with alpha = 1/4."""
        chain = self.chain(background_function={"family": "bernstein", "order": 0})
        rng = np.random.default_rng(1)
        for on in (120, 100, 81):
            off = 400
            mass = np.concatenate([rng.uniform(140, 160, on), rng.uniform(100, 140, off // 2 - 13), rng.uniform(160, 200, off // 2 + 13)])
            alpha = 20 / 80
            expected = math.sqrt(2 * (on * math.log((1 + alpha) / alpha * on / (on + off)) + off * math.log((1 + alpha) * off / (on + off))))
            z, excess = chain.local_z(mass)
            self.assertAlmostEqual(z, math.copysign(expected, on - alpha * off), delta=1e-4)
            self.assertAlmostEqual(excess, on - alpha * off, delta=1e-3)

    def test_same_fraction_in_each_fold(self):
        chain = self.chain(selected_fraction=0.1)
        rng = np.random.default_rng(2)
        fold = np.repeat([0, 1, 2], [1000, 500, 300])
        score = rng.random(1800) + 10.0 * fold  # an offset between the folds
        keep = chain.cut(score, fold, rng)
        self.assertEqual([int(keep[fold == k].sum()) for k in range(3)], [100, 50, 30])
        for k in range(3):
            self.assertGreater(score[keep & (fold == k)].min(), score[~keep & (fold == k)].max())
        with self.assertRaisesRegex(tool.InputError, "keeps none"):
            chain.cut(score, np.arange(1800) // 3, rng)
        self.assertEqual(int(chain.cut(score, None, rng)[fold == 2].sum()), 180)  # one cut on all scores takes the fold with the offset only

    def test_ties_do_not_follow_the_row_order(self):
        chain = self.chain()
        keep = chain.cut(np.zeros(10_000), None, np.random.default_rng(3))
        self.assertEqual(int(keep.sum()), 1000)
        self.assertAlmostEqual(np.flatnonzero(keep).mean(), 5000, delta=5 * 10_000 / math.sqrt(12 * 1000))

    def test_reference_exchanges_whole_events(self):
        chain = self.chain()
        rng = np.random.default_rng(4)
        event = np.concatenate([np.arange(400), np.arange(400, 500), np.arange(400, 500)])  # 100 events come twice
        order = rng.permutation(600)
        x = rng.normal(size=(500, 2))[event][order]
        sample = {"x": x, "mass": rng.random(600), "event": event[order]}
        moved = chain.permuted(sample, rng)
        self.assertTrue(np.array_equal(np.sort(moved["x"][:, 0]), np.sort(x[:, 0])))
        self.assertEqual({tuple(r) for r in moved["x"].tolist()}, {tuple(r) for r in x.tolist()})  # rows stay together
        self.assertLess((moved["x"] == x).all(1).mean(), 0.05)
        for e in range(400, 500):
            self.assertEqual(len(np.unique(moved["x"][sample["event"] == e], axis=0)), 1)


class JudgementTests(Case):
    def series(self, seed, runs, control=0.0, reference=0.0, null=0.0, width=1.15):
        rng = np.random.default_rng(seed)
        return {"control": list(rng.normal(control, 1, runs)), "reference": list(rng.normal(reference, width, runs)), "null": list(rng.normal(null * width, width, runs))}

    def test_every_outcome(self):
        cfg = self.config()
        for outcome, reason, changes in (
                ("passed", "no-bump-found", {}), ("inconclusive", "background-model", {"control": 1.0, "null": 1.0, "reference": 1.0}),
                ("inconclusive", "background-model", {"control": -1.0}), ("failed", "no-k-folding", {"reference": 0.5}), ("inconclusive", "fold-offset", {"reference": -0.5, "null": -0.5}),
                ("failed", "sculpting", {"null": 1.0}), ("failed", "sculpting", {"null": -1.0})):
            with self.subTest(reason=reason, **changes):
                report = tool.judge(self.series(5, 400, **changes), 400, cfg)
                self.assertEqual((report["verdict"], report["reason"]), (outcome, reason), report["detail"])
        self.assertIn("a bump", tool.judge(self.series(5, 400, null=1.0), 400, cfg)["detail"])
        self.assertIn("a hole", tool.judge(self.series(5, 400, null=-1.0), 400, cfg)["detail"])
        few = tool.judge(self.series(6, 20), 20, cfg)
        self.assertEqual((few["verdict"], few["reason"]), ("inconclusive", "too-little-power"))
        self.assertEqual(tool.judge(self.series(6, 200), 9.0, cfg)["reason"], "too-few-runs")
        gaps = self.series(6, 100)
        gaps["null"][:3] = [None] * 3
        self.assertEqual(tool.judge(gaps, 100, cfg)["reason"], "fits-failed")

    def test_one_cut_on_all_folds(self):
        """An offset between folds lowers both series alike. It is never called sculpting, and one beyond the limit of -0.2 does not pass; a bump on top of it is found."""
        cfg = self.config()
        for runs in (100, 200, 500):
            for offset in (-0.15, -0.25):
                reasons = [tool.judge(self.series([7, runs, i], runs, reference=offset, null=offset / 1.15), runs, cfg, one_cut=True)["reason"] for i in range(100)]
                self.assertLessEqual(set(reasons), {"fold-offset"} if offset < -0.2 else {"fold-offset", "no-bump-found"}, (runs, offset))
                self.assertGreaterEqual(reasons.count("fold-offset"), 96)  # inside the limit, a pass is right but needs a lucky reference
        found = [tool.judge(self.series([8, i], 200, reference=-0.25, null=0.4), 200, cfg, one_cut=True) for i in range(50)]
        self.assertGreaterEqual(sum((r["verdict"], r["reason"]) == ("failed", "sculpting") for r in found), 45)
        # a hole of the chain alone: with one cut nobody can say where it comes from
        self.assertEqual(tool.judge(self.series([8, 1], 500, reference=0.1, null=-1.0), 500, cfg, one_cut=True)["reason"], "fold-offset")
        # the power that the output states: 0.8 for a shift of smallest_shift_found on top of the offset
        report = tool.judge(self.series(9, 200, reference=-0.25, null=-0.2), 200, cfg, one_cut=True)
        self.assertAlmostEqual(report["power"]["offset"], report["series"]["reference"]["mean_z"] / report["tests"]["width"])
        self.assertAlmostEqual(tool.power_of(report["power"]["smallest_shift_found"] + report["power"]["offset"], 200, 0.01 / 3, 199), 0.8, places=6)
        self.assertIn(f"{report['power']['smallest_shift_found']:.2f} is found here with a power of 0.8", report["detail"])
        # without an offset, enough runs exclude one
        self.assertEqual(tool.judge(self.series(10, 2000), 2000, cfg, one_cut=True)["verdict"], "passed")

    def test_a_hole_with_folds(self):
        """With a cut per fold a hole belongs to the selection; one that passes is named. An offset of the reference inside the limit of -0.2 is no reason, however many runs show it."""
        self.assertEqual(tool.judge(self.series(7, 5000, reference=-0.1), 5000, self.config())["verdict"], "passed")
        self.assertEqual(tool.judge(self.series(11, 500, reference=-0.1, null=-0.5), 500, self.config())["reason"], "sculpting")
        series = self.series(12, 100)
        series["null"] = list(1.15 * (np.array(series["null"]) - np.mean(series["null"])) / np.std(series["null"], ddof=1) - 0.36)  # 3.1 standard errors
        report = tool.judge(series, 100, self.config(error_rate=1e-4, sculpting=1.0, spread_ratio=9))
        self.assertEqual(report["verdict"], "passed", report["detail"])
        self.assertIn("a hole, for which no power is declared", report["detail"])
        self.assertIn("upward", report["detail"])
        self.assertNotIn("hole", tool.judge(self.series(13, 100), 100, self.config())["detail"])

    def test_bumps_and_holes_of_random_sign(self):
        """A mean of zero and a larger spread. Error rate of the test for normal, skew and long-tailed z, and the power that the output states."""
        cfg = self.config()
        series = self.series(14, 200)
        series["null"] = list(1.6 * np.array(series["null"]))
        report = tool.judge(series, 200, cfg)
        self.assertEqual((report["verdict"], report["reason"]), ("failed", "random-sign-sculpting"), report["detail"])
        for shift, reason in ((-0.5, "random-sign-sculpting"), (3.0, "sculpting")):  # the added scatter is 1.4: larger or smaller than the shift
            moved = {**series, "null": [z + shift for z in series["null"]]}
            self.assertEqual(tool.judge(moved, 200, cfg)["reason"], reason)
        # A failure is not hidden by equal scores, also when only the spread test sees it and the shift is the larger part: every z of the null is 1.1 from its
        # mean of -0.5, every z of the reference 1.0 from 0. So all 12 differences are positive (p = 2^-12), while 12 runs are too few for the other tests.
        side = np.tile([1.0, -1.0], 6)
        few = {"control": list(side), "reference": list(side), "null": list(1.1 * side - 0.5)}
        for part in (0.0, 0.9):
            report_of_few = tool.judge(few, 12, cfg, by_chance=part)
            self.assertEqual((report_of_few["verdict"], report_of_few["reason"]), ("failed", "sculpting"), report_of_few["detail"])
            self.assertGreater(min(report_of_few["tests"]["p_uniform"], report_of_few["tests"]["p_mean_above_zero"]), 0.01 / 3)
        # one cut on all folds: the offset is the reason, but the spread is named
        texts = [tool.judge({**self.series([18, i], 200, reference=-0.25), "null": list(np.random.default_rng([19, i]).normal(-0.25, 1.9, 200))}, 200, cfg, one_cut=True) for i in range(20)]
        offset = [r["detail"] for r in texts if r["reason"] == "fold-offset" and r["tests"]["p_spread_above_reference"] < 0.01 / 3]
        self.assertGreater(len(offset), 3)
        self.assertTrue(all("bumps in some runs and holes in others" in text for text in offset))
        self.assertAlmostEqual(report["tests"]["spread_ratio"], np.std(series["null"], ddof=1) / np.std(series["reference"], ddof=1))
        rng = np.random.default_rng(15)
        for draw, common in ((lambda: rng.normal(size=60), 1.0), (lambda: rng.gamma(4, size=60), 0.0), (lambda: rng.standard_t(5, 60), 0.0)):
            wrong = 0
            for _ in range(400):
                both = common * rng.normal(size=60)  # part that the two z of a run have in common
                wrong += tool.spread_test(draw() + both, draw() + both, 1.0) < 0.05
            wrong /= 400
            self.assertLess(wrong, 0.05 + 4 * math.sqrt(0.05 * 0.95 / 400))
            self.assertGreater(wrong, 0.01)
        ratio = tool.smallest_ratio(100, 0.01 / 3, 0.8)
        found = np.mean([tool.spread_test(ratio * rng.normal(size=100), rng.normal(size=100), 1.0) < 0.01 / 3 for _ in range(300)])
        self.assertGreater(found, 0.8 - 4 * math.sqrt(0.16 / 300))  # at least the stated power
        self.assertLess(tool.spread_test(5 * rng.normal(size=100), rng.normal(size=100), 1.0), 1e-5)  # below what 10,000 drawn signs can show
        self.assertIsNone(tool.smallest_ratio(12, 0.01 / 3, 0.8))
        passed = tool.judge(self.series(13, 100), 100, cfg)
        self.assertAlmostEqual(passed["power"]["smallest_spread_ratio_found"], ratio)
        self.assertIn(f"a spread of z from {ratio:.2f} times", passed["detail"])
        wide, narrow = 3 * rng.normal(size=50), rng.normal(size=50)
        self.assertLess(tool.spread_test(wide, narrow, 1.0), 0.001)
        self.assertGreater(tool.spread_test(wide, narrow, 0.02), 0.1)  # 50 runs that count as one
        few = tool.judge(self.series(16, 60), 60, cfg)  # enough for the shift, not for the spread
        self.assertEqual((few["reason"], few["power"]["power"] > 0.8), ("too-little-power", True))
        self.assertIn("random sign", few["detail"])

    def test_folds_that_follow_the_mass(self):
        table = toys(37, 3000)
        event = np.arange(3000)
        self.assertFalse(tool.fold_follows(event % 5, table["mass"], event))
        self.assertTrue(tool.fold_follows((table["mass"] // 20).astype(int) - 5, table["mass"], event))
        copies = np.repeat(np.arange(300), 10)  # ten copies of each event, all in its fold: no dependence
        self.assertFalse(tool.fold_follows(copies % 5, table["mass"][copies], copies))

    def test_equal_scores(self):
        fold = np.repeat([0, 1], 50)
        score = np.concatenate([np.arange(50.0), np.zeros(50)])
        keep = np.zeros(100, dtype=bool)
        keep[45:55] = True  # the five best of fold 0, and five of the fifty equal ones of fold 1
        self.assertEqual(tool.share_by_chance(score, keep, fold), 0.5)
        self.assertEqual(tool.share_by_chance(np.arange(100.0), np.arange(100) >= 90, None), 0.0)
        steps = np.repeat([0.0, 1.0], [87, 13])  # the cut takes 12 of the 13 events of the upper step: one was dropped by chance
        self.assertAlmostEqual(tool.share_by_chance(steps, np.arange(100) >= 88, None), 1 / 12)
        self.assertEqual(tool.judge(self.series(13, 100), 100, self.config(), by_chance=0.6)["reason"], "random-cut")
        self.assertEqual(tool.judge(self.series(13, 100, null=1.0), 100, self.config(), by_chance=0.6)["reason"], "sculpting")

    def test_the_fit_is_blamed_before_the_chain(self):
        """A mean of 0.17 from the fit alone is below 0.2, but 2,000 runs would see it in the chain and call it sculpting."""
        report = tool.judge(self.series(8, 2000, control=0.17, null=0.17), 2000, self.config())
        self.assertEqual(report["reason"], "background-model")

    def test_the_width_comes_from_the_reference_only(self):
        """A chain with a bump in every run and little spread: its own width would hide nothing but changes the numbers."""
        series = self.series(9, 100)
        for scale in (0.2, 1.0, 3.0):
            series["null"] = list(1.0 + scale * np.random.default_rng(10).normal(size=100))
            tests = tool.judge(series, 100, self.config())["tests"]
            self.assertAlmostEqual(tests["width"], float(np.std(series["reference"], ddof=1)), places=12)
            self.assertAlmostEqual(tests["mean_calibrated_z"], float(np.mean(series["null"])) / tests["width"], places=12)

    def test_false_alarms_and_power(self):
        """Normal toys: failures of a good chain at error rate 0.05 (raised, so that the count is large), and power of the closed form."""
        for runs in (12, 40):
            cfg = self.config(error_rate=0.05)
            wrong = sum(tool.judge(self.series([11, runs, i], runs), runs, cfg)["reason"] == "sculpting" for i in range(500)) / 500
            self.assertLess(wrong, 0.05 + 4 * math.sqrt(0.05 * 0.95 / 500))
            self.assertGreater(wrong, 0.01)
        rng, runs, level = np.random.default_rng(12), 30, 0.005
        found = 0
        for _ in range(1000):
            width = rng.normal(size=runs).std(ddof=1)
            found += tool.shift_tests(rng.normal(0.6, 1, runs), width, 1.0, runs - 1)["p_mean_above_zero"] < level
        expected = tool.power_of(0.6, runs, level, runs - 1)
        self.assertAlmostEqual(found / 1000, expected, delta=4 * math.sqrt(expected * (1 - expected) / 1000))
        self.assertAlmostEqual(tool.power_of(tool.smallest_shift(runs, level, runs - 1, 0.8), runs, level, runs - 1), 0.8, places=6)

    def test_runs_needed(self):
        """Normal approximation: (2.713 + 0.842)^2 / 0.5^2 = 50.6 for the shift, a few more for the estimated width;
        for the spread ratio of 1.6: d = a^2 - b^2 has the mean 1.56 and the variance 15.1,
        so (0.842 * 15.1^0.5 + 2.713 * (15.1 + 1.56^2)^0.5)^2 / 1.56^2 = 87.9."""
        level, shift_only = 0.01 / 3, self.config(spread_ratio=9)
        needed = tool.runs_needed(shift_only)
        self.assertTrue(51 <= needed <= 57, needed)
        self.assertGreaterEqual(tool.power_of(0.5, needed, level, needed - 1), 0.8)
        self.assertLess(tool.power_of(0.5, needed - 1, level, needed - 2), 0.8)
        self.assertIn(tool.runs_needed(self.config()), (88, 89))

    def test_independent_runs(self):
        rng = np.random.default_rng(13)
        apart = [np.arange(1000 * i, 1000 * (i + 1), dtype=np.uint64) for i in range(20)]
        self.assertEqual(tool.independent_runs(apart), 20)
        self.assertAlmostEqual(tool.independent_runs([apart[0]] * 20), 1.0)
        # runs drawn from a pool of 4,000 events share 1/4: the variance of a mean over the runs, from toys, against 1 / independent runs
        pool, runs, means = 4000, 20, []
        value = rng.normal(size=(400, pool))
        drawn = [rng.choice(pool, 1000, replace=False) for _ in range(runs)]
        for v in value:
            means.append(np.mean([v[rows].mean() for rows in drawn]))
        measured = (1 / 1000) / np.var(means)
        self.assertAlmostEqual(tool.independent_runs([rows.astype(np.uint64) for rows in drawn]) / measured, 1.0, delta=4 * math.sqrt(2 / 400))


class SampleTests(Case):
    def test_disjoint_subsets_of_whole_events(self):
        cfg = self.config(events_per_run=100, event_column="number")
        event = np.repeat(np.arange(1050), np.random.default_rng(14).integers(1, 4, 1050))
        subsets, left = tool.cut_into_runs({"event": event}, cfg)
        self.assertEqual((len(subsets), left), (10, 50))
        self.assertEqual({len(np.unique(event[rows])) for rows in subsets}, {100})
        used = np.concatenate([np.unique(event[rows]) for rows in subsets])
        self.assertEqual(len(np.unique(used)), len(used))
        self.assertEqual(sum(map(len, subsets)), int(np.isin(event, used).sum()))
        self.assertGreater(np.std(event[subsets[0]]), 200)  # drawn from the whole file, not a block of it

    def test_copies_are_refused(self):
        """A bootstrap sample: every row a number of its own, so copies go to different folds."""
        table = toys(15, 3000)
        rows = np.random.default_rng(15).integers(0, 3000, 12_000)
        code, report, _ = self.call(background={k: v[rows] for k, v in table.items()})
        self.assertEqual((code, report["status"]), (2, "rejected"))
        self.assertIn("copies", report["error"])
        self.assertIn("event_column", report["error"])
        self.assert_nothing_left()

    def test_a_weight_column_is_named(self):
        """Also in a report that ends early, and in the block for the ml-artifact; the numbers do not change."""
        table = toys(17, 3000)
        plain = self.call(background=table)[1]
        code, report, _ = self.call(background={**table, "mcWeight": np.full(3000, 0.5)})
        added = [n for n in report["notes"] if n not in plain.get("notes", [])]
        self.assertEqual(added, ["--background, not used: column mcWeight; every row counts once"])
        self.assertIn(added[0], report["anomaly_validation"]["background_only"]["notes"])
        self.assertEqual((report["verdict"], report["reason"], report["samples"]), (plain["verdict"], plain["reason"], plain["samples"]))

    def test_copies_stay_together_with_an_event_column(self):
        table = {**toys(16, 6000), "number": np.arange(6000)}
        rows = np.random.default_rng(16).integers(0, 6000, 6000)
        bootstrap = {k: v[rows] for k, v in table.items()}
        good = {"background": bootstrap, "events_per_run": 300, "event_column": "number"}
        code, report, _ = self.call("--jobs", "2", classifier=self.user_chain("folds"), **good)
        self.assertIn(code, (0, 1, 3))
        self.assertTrue(any("copies" in n for n in report["notes"]), report)
        for mode, words in (("split", "different folds"), ("pooled", "without a column fold")):
            code, report, _ = self.call(classifier=self.user_chain(mode), **good)
            self.assertEqual(code, 2)
            self.assertIn(words, report["error"])

    def test_a_generator_that_ignores_the_seed(self):
        np.savez(self.folder / "same.npz", **toys(17, 1000))
        (self.folder / "copy.py").write_text("import shutil, sys\nshutil.copy('same.npz', sys.argv[2])\n")
        code, report, _ = self.call("--jobs", "2", generator=f"{sys.executable} copy.py {{seed}} {{out}}", table_format="npz", events_per_run=None, runs=12,
                                    classifier={"command": f"{sys.executable} -c \"import sys,numpy as n; d=n.load(sys.argv[1]); n.savez(sys.argv[2],row=d['row'],score=d['x0'],fold=d['event']%3)\""
                                                           " {events} {scores}"})
        self.assertEqual((code, report["reason"]), (3, "too-few-runs"))
        self.assertAlmostEqual(report["independent_runs"], 1.0)
        self.assertTrue(any("share events" in n for n in report["notes"]))
        code, report, _ = self.call("--jobs", "2", generator=f"{sys.executable} copy.py {{seed}} {{out}}", table_format="npz", events_per_run=None, runs=12, identical_rows="expected",
                                    classifier={"command": f"{sys.executable} -c \"import sys,numpy as n; d=n.load(sys.argv[1]); n.savez(sys.argv[2],row=d['row'],score=d['x0'],fold=d['event']%3)\""
                                                           " {events} {scores}"})
        self.assertEqual((code, report["reason"], report["independent_runs"]), (3, "too-few-runs", 1.0))
        self.assertTrue(any("were not looked for" in n for n in report["anomaly_validation"]["background_only"]["notes"]))

    def test_blinded_region_and_status(self):
        table = toys(18, 3000)
        window = {"background_sample": "sidebands", "blinded_region": [160, 200], "range": [100, 160], "signal_region": [120, 140], "status": "observed"}
        code, report, _ = self.call(background=table, **window)
        self.assertEqual(code, 2)
        self.assertIn("inside the blinded region", report["error"])
        self.assertEqual(self.call(background=table, **{**window, "status": "synthetic"})[0], 2)
        self.assertEqual(self.call(background=table, status="observed")[0], 2)
        with self.assertRaisesRegex(tool.InputError, "overlap"):
            self.config(background_sample="sidebands", blinded_region=[140, 160])
        self.assertNotRegex(SCRIPT.read_text(), r'add_argument\("--(observed|data|unblind)')


class ConfigurationTests(Case):
    def test_mistakes_are_named(self):
        for words, changes in (
                ("features", {"features": []}), ("one of the features", {"features": ["x0", "mass"]}), ("unknown key bins", {"bins": 3}), ("lie inside range", {"signal_region": [90, 110]}),
                ("selected_fraction", {"selected_fraction": 1.5}), ("events_per_run is missing", {"events_per_run": None}), ("background_function", {"background_function": {"family": "line", "order": 1}}),
                ("too few for the 5 parameters", {"background_function": {"family": "expo-poly", "order": 4}, "sideband_bins": [2, 3]}), ("sqrt_s", {"background_function": {"family": "dijet", "order": 1}}),
                ("classifier", {"classifier": "bdt"}), ("label in train_bdt is set by this tool", {"classifier": {"train_bdt": {**TREES, "label": "y"}}}),
                ("does not use {scores}", {"classifier": {"command": "run {events}"}}), ("classifier", {"classifier": {"command": "run {events} {scores} {truth}"}}),
                ("fractions must be increasing", {"injection": {"fractions": [0.1, 0.05]}}), ("fractions missing", {"injection": {}}), ("above 0", {"injection": {"fractions": [0, 0.1]}}),
                ("one of the features", {"correlation_stress": {"feature": "z", "amounts": [1]}}), ("blinded_region goes with", {"background_sample": "sidebands"}),
                ("runs is missing", {"generator": "make {seed} {out}", "events_per_run": None}), ("without events_per_run", {"generator": "make {seed} {out}", "runs": 20}),
                ("hold the signal region as one bin", {"bin_edges": [100, 150, 200]}), ("seed", {"seed": -1}), ("rename", {"features": ["row"]}), ("error_rate", {"error_rate": True}),
                ("0 exactly when", {"signal_region": [100, 120]})):
            with self.subTest(words=words), self.assertRaisesRegex(tool.InputError, words.replace("{", r"\{")):
                self.config(**changes)

    def test_bin_edges_and_defaults(self):
        cfg = self.config(bin_edges=[100, 110, 125, 140, 160, 180, 200])
        self.assertEqual((cfg["region_bin"], len(cfg["edges"])), (3, 7))
        self.assertIn("error_rate", cfg["defaults_used"])
        self.assertNotIn("bin_edges", cfg["defaults_used"])
        self.assertEqual(self.config(signal_region=[100, 120], sideband_bins=[0, 9])["region_bin"], 0)

    def test_bad_files(self):
        for name, content in (("text", b"mass,x0\n1,2\n"), ("damaged", b"PK\x03\x04 cut")):
            path = self.folder / (name + (".csv" if name == "text" else ".npz"))
            path.write_bytes(content)
            code, report, _ = self.call("--background", str(path))
            self.assertEqual((code, report["status"]), (2, "rejected"), name)
        code, report, _ = self.call(background=toys(19, 500))
        self.assertIn("fewer than events_per_run", report["error"])
        code, report, _ = self.call(background={**toys(19, 3000), "x0": np.full(3000, np.inf)})
        self.assertIn("infinite", report["error"])
        code, report, _ = self.call(background=toys(19, 3000))
        self.assertEqual((code, report["reason"]), (3, "too-few-runs"))
        self.assertEqual(report["verdict"], "inconclusive")


class ChainTests(Case):
    """The whole script with a classifier that is fast enough for many runs."""

    def test_good_chain_injection_and_jobs(self):
        given = {"background": toys(20, 26_000), "signal_events": signal_toys(21, 4000), "classifier": self.user_chain("folds"), "sculpting": 1.0, "spread_ratio": 3, "error_rate": 0.1,
                 "injection": {"fractions": [0.05, 0.3], "runs": 10}}
        code, report, _ = self.call("--jobs", "2", **given)
        self.assertEqual((code, report["verdict"], report["reason"]), (0, "passed", "no-bump-found"), report.get("detail"))
        points = report["injection"]["points"]
        medians = [p["z_after"]["median"] for p in points]
        self.assertEqual([p["fraction"] for p in points], [0.0, 0.05, 0.3])
        self.assertTrue(medians[0] < medians[1] < medians[2], medians)
        self.assertGreater(medians[2], points[2]["z_before"]["median"] + 2)
        self.assertEqual(report["injection"]["smallest_useful_fraction"], 0.3)
        rows = list(csv.DictReader((self.folder / "out" / "runs.csv").read_text().splitlines()))
        after = [float(row["z"]) for row in rows if row["series"] == "injection" and row["amount"] == "0.3"]
        self.assertAlmostEqual(medians[2], float(np.median(after)) / report["tests"]["width"], places=9)
        before = [float(row["z"]) for row in rows if row["series"] == "injection, no cut" and row["amount"] == "0.3"]
        self.assertAlmostEqual(points[2]["z_before"]["median"], float(np.median(before)), places=9)
        self.assertLess(abs(points[2]["background_alone"]["mean_z"]), 4 * points[2]["background_alone"]["standard_error"])
        self.assertFalse(any("background alone" in n for n in report["notes"]))
        lines = (self.folder / "out" / "runs.csv").read_text().splitlines()
        self.assertEqual(len(lines), 1 + 26 * 4 + 2 * 2 * 10)
        self.assertEqual(json.loads((self.folder / "out" / "report.json").read_text()), report)
        self.assertEqual(sorted(p.name for p in (self.folder / "out").iterdir()), ["report.json", "runs.csv"])
        once = self.call("--jobs", "3", **given)[1]
        self.assertEqual(once, report)
        document = json.loads(UNSUPERVISED.read_text())
        document["extension"]["anomaly_validation"] = report["anomaly_validation"]
        self.assertEqual(validate.validate_artifact(document).findings, [])

    def test_sculpting_and_score_on_the_mass(self):
        code, report, _ = self.call("--jobs", "2", background=toys(22, 20_000, bump=1.0), classifier=self.user_chain("folds"), signal_events=signal_toys(23, 1000),
                                    injection={"fractions": [0.1], "runs": 10})
        self.assertEqual((code, report["verdict"], report["reason"]), (1, "failed", "sculpting"))
        self.assertGreater(report["tests"]["share_of_p_below_0.05"], 0.5)
        self.assertIn("not_run", report["injection"])
        code, report, _ = self.call("--jobs", "2", background=toys(24, 12_000), classifier=self.user_chain("mass"))
        self.assertEqual((code, report["reason"]), (1, "no-k-folding"))
        self.assertIn("uses the resonant variable", report["detail"])

    def test_sculpting_that_comes_with_the_signal(self):
        """0.5% of the background looks like the signal and sits near 150: too few to be learned alone, but the injected signal teaches the classifier to keep them."""
        background, alike = toys(38, 20_000), signal_toys(39, 100)
        rows = np.random.default_rng(38).choice(20_000, 100, replace=False)
        for name in background:
            background[name][rows] = alike[name]
        code, report, _ = self.call("--jobs", "2", background=background, signal_events=signal_toys(40, 4000), classifier=self.user_chain("folds"), error_rate=1e-9,
                                    injection={"fractions": [0.3], "runs": 20})
        self.assertEqual((code, report["reason"]), (3, "too-little-power"), report.get("detail"))  # 20 runs cannot see the null at this error rate; the injection still runs
        alone = report["injection"]["points"][1]["background_alone"]
        self.assertGreater(alone["mean_z"], report["tests"]["mean_calibrated_z"] + 0.2)
        self.assertTrue(any("background alone" in n for n in report["notes"]), report["notes"])

    def test_pooled_cut_is_named(self):
        code, report, _ = self.call("--jobs", "2", background=toys(25, 12_000), classifier=self.user_chain("pooled"))
        self.assertTrue(any("no fold per event" in n for n in report["notes"]), report)
        self.assertEqual((code, report["reason"]), (3, "fold-offset"))

    def test_constant_scores_are_named(self):
        code, report, _ = self.call("--jobs", "2", background=toys(35, 12_000), classifier=self.user_chain("constant"))
        self.assertEqual((code, report["reason"]), (3, "random-cut"))
        self.assertTrue(any("100% of the events" in n for n in report["notes"]), report["notes"])

    def test_correlation_stress(self):
        """x0 that follows the mass with 1 sd per sd makes a bump (the mean mass in the region is above the one of the sidebands); 0.0001 sd per sd makes none."""
        code, report, _ = self.call("--jobs", "2", background=toys(36, 40_000), classifier=self.user_chain("folds"), sculpting=1.0, spread_ratio=3, error_rate=0.05,
                                    correlation_stress={"feature": "x0", "amounts": [0.0001, 1.0], "runs": 20})
        self.assertEqual(code, 0, report.get("detail"))
        weak, strong = report["correlation_stress"]["points"]
        self.assertEqual((weak["runs"], weak["found"], strong["found"]), (20, False, True), (weak, strong))
        self.assertGreater(strong["mean_calibrated_z"], 0.5)
        self.assertLess(abs(weak["mean_calibrated_z"]), 0.5)

    def test_faults_of_the_command(self):
        table = toys(26, 12_000)
        for mode, code, words in (("break", 3, "no licence"), ("gap", 2, "exactly once"), ("nan", 2, "no finite number"), ("nofold", 2, "has no fold"), ("massfold", 2, "the fold depends on mass")):
            with self.subTest(mode=mode):
                found, report, _ = self.call(background=table, classifier=self.user_chain(mode))
                self.assertEqual(found, code)
                self.assertIn(words, report.get("detail", "") + report.get("error", ""))
                self.assert_nothing_left()
        found, report, _ = self.call(background=table, classifier=self.user_chain("wait", "mark"), timeout_s=1.5)
        self.assertEqual((found, report["reason"]), (3, "command-failed"))
        self.assertIn("timeout_s = 1.5", report["detail"])
        self.assertEqual(self.call(background=table, classifier={"command": "/no/such/program {events} {scores}"})[1]["reason"], "command-failed")

    def test_no_shell(self):
        (self.folder / "note.py").write_text("import json, sys\njson.dump(sys.argv[3:], open('arguments.json', 'w'))\nsys.exit(1)\n")
        self.call(background=toys(27, 12_000), classifier={"command": f"{sys.executable} note.py {{events}} {{scores}} '; touch made' $HOME `id` > x"})
        self.assertEqual(json.loads((self.folder / "arguments.json").read_text()), ["; touch made", "$HOME", "`id`", ">", "x"])
        self.assertFalse((self.folder / "made").exists())

    def test_the_command_cannot_see_the_injection(self):
        for name, values in signal_toys(28, 2000).items():
            if name == "mass":
                np.save(self.folder / "signal_mass.npy", values)
        np.save(self.folder / "signal_x.npy", np.column_stack([signal_toys(28, 2000)[f] for f in ("x0", "x1")]))
        chain = self.chain(classifier=self.user_chain("folds"), injection={"fractions": [0.5]})
        table = toys(29, 3000)
        sample = {"x": np.column_stack([table["x0"], table["x1"]]), "mass": table["mass"], "event": np.arange(3000)}
        rng = np.random.default_rng(29)
        mixed = chain.shuffled(chain.with_signal(sample, 0.5, rng), rng)
        count = int(mixed["injected"].sum())
        mean = 0.5 * ((table["mass"] >= 140) & (table["mass"] < 160)).sum()
        self.assertAlmostEqual(count, mean, delta=5 * math.sqrt(mean))
        for column in (np.arange(len(mixed["mass"])), mixed["event"]):  # neither the row nor the event number tells
            self.assertGreater(stats.ks_2samp(column[mixed["injected"]], column[~mixed["injected"]]).pvalue, 1e-4)
        written = {}
        chain.call = lambda command, fields, out, name: (written.update(header=Path(fields["events"]).read_text().splitlines()[0]), sys.exit())
        with self.assertRaises(SystemExit):
            chain.scores(mixed, 0, "injection")
        self.assertEqual(written["header"], "row,event,x0,x1,mass,in_signal_region")

    def test_interruption_leaves_nothing(self):
        table = toys(30, 12_000)
        np.savez(self.folder / "background.npz", **table)
        (self.folder / "out").mkdir()
        (self.folder / "out" / "report.json").write_text("earlier")
        mark = self.folder / "mark"
        (self.folder / "config.json").write_text(json.dumps(settings(classifier=self.user_chain("wait", mark))))
        for number in (signal.SIGTERM, signal.SIGINT):
            mark.unlink(missing_ok=True)
            running = subprocess.Popen([sys.executable, "-B", str(SCRIPT), "--background", str(self.folder / "background.npz"), "--config", str(self.folder / "config.json"),
                                        "--out-dir", str(self.folder / "out"), "--jobs", "2"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                       env={**os.environ, **THREADS, "TMPDIR": str(self.folder)})
            limit = time.time() + 60
            while not mark.exists() and time.time() < limit:
                time.sleep(0.05)
            self.assertTrue(mark.exists())
            running.send_signal(number)
            out, _ = running.communicate(timeout=60)
            self.assertEqual((running.returncode, json.loads(out)["reason"]), (3, "interrupted"))
            self.assertEqual(list(self.folder.glob("weak-supervision-*")), [])
            self.assertEqual([p.name for p in (self.folder / "out").iterdir()], ["report.json"])
            self.assertEqual((self.folder / "out" / "report.json").read_text(), "earlier")
            if Path("/proc").is_dir():
                left = [p for p in Path("/proc").glob("[0-9]*/cmdline") if str(mark).encode() in _read(p)]
                self.assertEqual(left, [])


def _read(path):
    try:
        return path.read_bytes()
    except OSError:
        return b""


@unittest.skipUnless(importlib.util.find_spec("xgboost"), "xgboost not installed")
class BuiltInTests(Case):
    def test_folds_of_the_trainer(self):
        """Scores and folds of train_bdt.py come back in the order of the rows: the fold is the event number modulo 5."""
        chain = self.chain()
        table = toys(31, 1500, bump=2.0)
        sample = chain.shuffled({"x": np.column_stack([table["x0"], table["x1"]]), "mass": table["mass"], "event": np.arange(1500)}, np.random.default_rng(31))
        score, fold = chain.scores(sample, 0, "null")
        self.assertTrue(np.array_equal(fold, sample["event"] % 5))
        near = (sample["mass"] >= 140) & (sample["mass"] < 160)
        self.assertGreater(stats.mannwhitneyu(score[near], score[~near]).statistic / (near.sum() * (~near).sum()), 0.75)

    def test_each_run_has_its_own_training_seed(self):
        chain = self.chain()
        table, seeds = toys(33, 500), []
        sample = {"x": np.column_stack([table["x0"], table["x1"]]), "mass": table["mass"], "event": np.arange(500)}

        def trainer(options):
            seeds.append(json.loads(Path(options.config).read_text())["seed"])
            raise tool.train_bdt.Stop("failed", detail="only the seed is wanted")
        with unittest.mock.patch.object(tool.train_bdt, "run", trainer):
            for run in (0, 1, 2, 0):
                with self.assertRaises(tool.NoResult):
                    chain.scores(sample, run, "null")
        self.assertEqual((len(set(seeds)), seeds[0]), (3, seeds[3]))

    def test_sculpting_is_found_and_the_reference_is_clean(self):
        code, report, _ = self.call("--jobs", "2", background=toys(32, 24_000, bump=1.5), events_per_run=2000)
        self.assertEqual((code, report["verdict"], report["reason"]), (1, "failed", "sculpting"), report.get("detail"))
        self.assertLess(abs(report["series"]["reference"]["mean_z"]), 4 * report["series"]["reference"]["standard_error"])

    def test_trees_without_a_split(self):
        trees = {**TREES, "hyperparameters": {**TREES["hyperparameters"], "min_child_weight": [5000]}}
        code, report, _ = self.call(background=toys(34, 12_000), events_per_run=1000, classifier={"train_bdt": trees})
        self.assertEqual((code, report["reason"]), (3, "fits-failed"))
        self.assertIn("null (12 of 12)", report["detail"])
        self.assertIn("split", report["detail"].split("times: ")[1])

    def test_a_refusal_of_the_trainer_is_passed_on(self):
        code, report, _ = self.call(background=toys(33, 12_000), classifier={"train_bdt": {**TREES, "folds": 1}})
        self.assertEqual(code, 2)
        self.assertIn("folds must be an integer", report["error"])


if __name__ == "__main__":
    unittest.main()
