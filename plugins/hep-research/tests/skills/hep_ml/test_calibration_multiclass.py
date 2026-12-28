"""Lane Q2: calibration.py for more than two classes (I8) and the bias of the log-odds for rare signals.

Expected values come from the construction of the samples, hand calculations, SciPy, exhaustive searches and the formula of
I8 in interface_checks.py, which is written independently of calibration.py. The numbers in brackets are the card's rows.
"""
import csv
import importlib.util
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

ASSET = ROOT / "skills" / "hep-ml" / "assets" / "calibration.py"
spec = importlib.util.spec_from_file_location("calibration", ASSET)
cal = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cal)

CLASSES = ["light", "charm", "bottom", "tau"]
SCALE, OFFSET = [0.5, 0.8, 1.3, 0.7], [0.0, 0.4, -0.6, 0.9]


def softmax(u):
    e = np.exp(u - u.max(axis=1, keepdims=True))
    return e / e.sum(axis=1, keepdims=True)


def draw(p, rng):
    """One class index per row of the probabilities p."""
    return np.minimum((rng.random((len(p), 1)) > np.cumsum(p, axis=1)).sum(axis=1), p.shape[1] - 1)


def scored(events, seed, block, spread=1.5):
    """Scores p of a model, and labels drawn from the calibrated probabilities of `block` (formula of I8)."""
    rng = np.random.default_rng(seed)
    p = softmax(rng.normal(0, spread, (events, 4)))
    return p, draw(checks.apply_class_calibration(p, block), rng)


def temperature_block(value):
    return {"method": "temperature", "params": {"temperature": value}}


VECTOR = {"method": "vector", "params": {"scale": SCALE, "offset": OFFSET}}


def rare(seed, prior, factor=1.0, signals=10000, backgrounds=10000):
    """Log-odds that are too high by ln(factor), labels, and weights that set the prior. Separation 1.2 standard deviations."""
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(signals), np.zeros(backgrounds)].astype(int)
    z = 1.2 * (rng.normal(size=y.size) + 1.2 * y) - 0.72 + math.log(prior / (1 - prior))
    return z + math.log(factor), y, np.where(y == 1, prior / signals, (1 - prior) / backgrounds)


class ClassMaps(unittest.TestCase):
    def test_known_temperature(self):
        """[M1] over- and under-confident models of four classes."""
        for truth in (3.0, 0.5):
            p, y = scored(200_000, 1, temperature_block(truth), spread=3.0 if truth > 1 else 0.7)
            res = cal.fit_class_temperature(cal.class_log_probability(p), y)
            self.assertAlmostEqual(res["temperature"], truth, delta=0.06)
            self.assertFalse(res["at_bound"])

    def test_known_scales_and_offsets(self):
        """[M2]"""
        p, y = scored(200_000, 2, VECTOR)
        res = cal.fit_vector_scaling(cal.class_log_probability(p), y)
        self.assertTrue(res["converged"])
        np.testing.assert_allclose(res["scale"], SCALE, atol=0.06)
        np.testing.assert_allclose(res["offset"], OFFSET, atol=0.1)
        self.assertEqual(res["offset"][0], 0.0)

    def test_signed_weights_against_a_general_minimizer(self):
        """[M3]"""
        try:
            from scipy.optimize import minimize
        except ImportError:
            self.skipTest("SciPy")
        p, y = scored(20_000, 3, VECTOR)
        rng = np.random.default_rng(4)
        w = rng.lognormal(0, 0.5, y.size) * np.where(rng.random(y.size) < 0.15, -1, 1)
        z = np.log(p)

        def loss(theta):
            q = softmax(z * theta[:4] + np.r_[0.0, theta[4:]])
            return -np.sum(w * np.log(q[np.arange(y.size), y])) / w.sum()

        other = minimize(loss, np.r_[np.ones(4), np.zeros(3)], method="BFGS", options={"gtol": 1e-9})
        res = cal.fit_vector_scaling(z, y, w)
        self.assertTrue(res["converged"])
        np.testing.assert_allclose([*res["scale"], *res["offset"][1:]], other.x, atol=1e-3)
        self.assertAlmostEqual(res["nll"], other.fun, delta=1e-8)
        best = min(np.linspace(0.3, 3, 2701), key=lambda t: loss(np.r_[np.full(4, 1 / t), np.zeros(3)]))
        self.assertAlmostEqual(cal.fit_class_temperature(z, y, w)["temperature"], best, delta=1e-3)

    def test_two_columns_agree_with_the_two_class_fit(self):
        """[M4]"""
        rng = np.random.default_rng(5)
        logits = rng.normal(0, 4, 20_000)
        y = (rng.random(logits.size) < cal.sigmoid(logits / 2)).astype(int)
        q = cal.sigmoid(logits)
        z = cal.class_log_probability(np.column_stack([cal.sigmoid(-logits), q]))
        self.assertAlmostEqual(cal.fit_class_temperature(z, y)["temperature"], cal.fit_temperature(logits, y)["temperature"],
                               delta=1e-4)

    def test_weights_equal_copies_and_opposite_weights_cancel(self):
        """[M5]"""
        p, y = scored(4_000, 6, VECTOR)
        z = np.log(p)
        w = np.random.default_rng(7).integers(1, 4, y.size)
        for fit, names in ((cal.fit_vector_scaling, ("scale", "offset")), (cal.fit_class_temperature, ("temperature",))):
            weighted, copies = fit(z, y, w), fit(np.repeat(z, w, axis=0), np.repeat(y, w))
            extra = z[:500][:, ::-1]
            pairs = fit(np.vstack([z, extra, extra]), np.r_[y, y[:500], y[:500]], np.r_[w, np.full(500, 2.0), np.full(500, -2.0)])
            for name in names:
                np.testing.assert_allclose(weighted[name], copies[name], atol=1e-5)
                np.testing.assert_allclose(weighted[name], pairs[name], atol=1e-5)
                np.testing.assert_allclose(fit(z, y, w * 1e-9)[name], weighted[name], atol=1e-5)

    def test_rare_class_by_weights(self):
        """A class with a weighted fraction of 1e-6 still gets its offset."""
        p, y = scored(60_000, 8, VECTOR)
        ratio = np.array([1.0, 1.0, 1.0, 1e-6])
        res = cal.fit_vector_scaling(np.log(p), y, ratio[y])
        self.assertTrue(res["converged"])
        self.assertAlmostEqual(res["offset"][3], OFFSET[3] + math.log(1e-6), delta=0.1)
        self.assertAlmostEqual(res["scale"][3], SCALE[3], delta=0.06)

    def test_separated_classes_do_not_converge(self):
        z = np.log(np.full((300, 3), 0.1) + 0.7 * np.eye(3)[np.arange(300) % 3])
        self.assertFalse(cal.fit_vector_scaling(z, np.arange(300) % 3)["converged"])

    def test_score_that_is_the_same_for_every_event(self):
        """Scale and offset of that class cannot be told apart: the map is found, and "flat" says so."""
        rng = np.random.default_rng(9)
        first = rng.uniform(0.1, 0.7, 5_000)
        p = np.column_stack([first, 0.8 - first, np.full(first.size, 0.2)])
        y = draw(p, rng)
        res = cal.fit_vector_scaling(np.log(p), y)
        self.assertEqual((res["converged"], res["flat"]), (True, True))
        q = checks.apply_class_calibration(p, {"method": "vector", "params": res})
        self.assertAlmostEqual(q[:, 2].mean(), np.mean(y == 2), places=8)        # condition of a minimum
        other = cal.fit_vector_scaling(np.log(np.column_stack([first, 0.7 * (1 - first), 0.3 * (1 - first)])), y)
        self.assertEqual((other["converged"], other["flat"]), (True, False))

    def test_loss_that_falls_without_end_does_not_converge(self):
        """Signed weights: a direction in which the loss has a maximum is no solution."""
        z = np.log([[0.6, 0.2, 0.2], [0.2, 0.6, 0.2], [0.2, 0.2, 0.6], [0.5, 0.3, 0.2], [0.3, 0.2, 0.5]])
        self.assertFalse(cal.fit_vector_scaling(z, [0, 1, 2, 1, 0], [3.0, 3.0, 1.0, -2.0, -2.0])["converged"])

    def test_every_class_needs_positive_net_weight(self):
        z = np.log(np.full((4, 3), 1 / 3))
        with self.assertRaisesRegex(ValueError, "positive net weight"):
            cal.fit_vector_scaling(z, [0, 1, 2, 2], [1, 1, 1, -1])
        with self.assertRaisesRegex(ValueError, "positive net weight"):
            cal.fit_class_temperature(z, [0, 1, 1, 0])

    def test_log_odds_against_the_rest_keep_precision(self):
        """p = 1 - 1e-20 is 1.0 in double precision; its log-odds are 46.05."""
        log_p = np.array([[0.0, math.log(0.6e-20), math.log(0.4e-20)]])
        self.assertAlmostEqual(cal.one_vs_rest_log_odds(log_p, 0)[0], 20 * math.log(10), places=9)
        self.assertAlmostEqual(cal.one_vs_rest_log_odds(np.log([[0.2, 0.3, 0.5]]), 1)[0], math.log(0.3 / 0.7), places=12)


class Reliability(unittest.TestCase):
    def test_one_class_by_hand(self):
        """[M7] six events, weights, two bins; class 1 against the rest."""
        p = np.array([[.7, .2, .1], [.1, .4, .5], [.2, .3, .5], [.3, .6, .1], [.0, .9, .1], [.2, .8, .0]])
        y, w = np.array([0, 1, 2, 1, 1, 0]), np.array([1.0, 2, 1, 1, 2, -0.5])
        with np.errstate(divide="ignore"):
            rep = cal.class_calibration_report(np.log(p), y, w, n_bins=2)
        low, high = rep["per_class"][1]["table"]["bins"]
        self.assertAlmostEqual(low["mean_pred"], (0.2 + 0.8 + 0.3) / 4, places=12)
        self.assertAlmostEqual(low["observed"], 2 / 4, places=12)
        self.assertAlmostEqual(high["mean_pred"], (0.6 + 1.8 - 0.4) / 2.5, places=12)
        self.assertAlmostEqual(high["observed"], 3 / 2.5, places=12)
        expected = (4 * abs(0.5 - 0.325) + 2.5 * abs(1.2 - 0.8)) / 6.5
        self.assertAlmostEqual(rep["per_class"][1]["ece"], expected, places=12)
        self.assertAlmostEqual(rep["ece"], np.mean([r["ece"] for r in rep["per_class"]]), places=12)


class LogOdds(unittest.TestCase):
    def test_one_bin_by_hand(self):
        """[R5] 20 signal and 30 background events with weights 2 and 3, all with p = 0.25."""
        y = np.r_[np.ones(20), np.zeros(30)]
        table = cal.log_odds_table(np.full(50, math.log(1 / 3)), y, np.where(y == 1, 2.0, 3.0))
        row = table["bins"][0]
        self.assertAlmostEqual(row["bias"], math.log(1 / 3) - math.log(40 / 90), places=12)
        self.assertAlmostEqual(row["uncertainty"], math.sqrt(1 / 20 + 1 / 30), places=12)    # p equal: 1/n1 + 1/n0
        self.assertAlmostEqual(table["offset"], row["bias"], places=9)
        self.assertAlmostEqual(table["offset_uncertainty"], row["uncertainty"], places=9)
        self.assertEqual((row["effective_signal"], row["effective_background"]), (20.0, 30.0))

    def test_uncertainty_with_different_scores_by_hand(self):
        """The spread of p inside the bin enters: influence of every event summed by hand."""
        y = np.r_[np.ones(12), np.zeros(12)]
        p = np.r_[np.full(6, 0.5), np.full(6, 0.2), np.full(6, 0.2), np.full(6, 0.1)]
        w = np.r_[np.full(12, 1.0), np.full(12, 4.0)]
        p1, p0 = 6 * 0.5 + 6 * 0.2 + 24 * 0.2 + 24 * 0.1, 6 * 0.5 + 6 * 0.8 + 24 * 0.8 + 24 * 0.9
        terms = [(1, .5 / p1 - .5 / p0 - 1 / 12), (1, .2 / p1 - .8 / p0 - 1 / 12), (4, .2 / p1 - .8 / p0 + 1 / 48),
                 (4, .1 / p1 - .9 / p0 + 1 / 48)]
        row = cal.log_odds_table(cal.logit(p), y, w)["bins"][0]
        self.assertAlmostEqual(row["bias"], math.log(p1 / p0) - math.log(12 / 48), places=12)
        self.assertAlmostEqual(row["uncertainty"], math.sqrt(sum(6 * (a * b) ** 2 for a, b in terms)), places=12)

    def test_chi_square_tail(self):
        """[R5]"""
        try:
            from scipy.stats import chi2
        except ImportError:
            self.skipTest("SciPy")
        for k in (1, 2, 3, 4, 7, 15, 40):
            for x in (0.0, 0.01, 1.0, 5.0, 30.0, 200.0):
                self.assertAlmostEqual(cal.chi_square_tail(x, k), chi2.sf(x, k), delta=1e-10)

    def judged(self, z, y, w, fit):
        entries = [cal.effective_entries(w[y == c]) for c in (1, 0)]
        return cal.log_odds_table(z, y, w, cal.log_odds_edges(fit[0], fit[1], fit[2], entries))

    def test_factor_three_at_every_prior(self):
        """[R1, R2] the same factor is found at each prior, while ECE vanishes with it."""
        errors = []
        for n, prior in enumerate((0.5, 1e-3, 1e-5)):
            fit, evaluation = rare([10, n], prior, 3.0), rare([11, n], prior, 3.0)
            table = self.judged(*evaluation, fit)
            self.assertEqual(table["verdict"], "biased")
            self.assertLess(table["offset_uncertainty"], 0.03)
            self.assertLess(abs(table["offset"] - math.log(3)), 4 * table["offset_uncertainty"])
            self.assertGreater(table["n_bins_used"], 5)
            if prior < 0.1:                                              # in every bin, not only on average
                for row in table["bins"]:
                    self.assertLess(abs(row["bias"] - math.log(3)), 4.5 * row["uncertainty"])
            errors.append(cal.calibration_report(cal.sigmoid(evaluation[0]), *evaluation[1:])["ece"])
            right = self.judged(*rare([13, n], prior), rare([12, n], prior))
            self.assertEqual(right["verdict"], "compatible")
            self.assertLess(abs(right["offset"]), 4 * right["offset_uncertainty"])
        self.assertLess(errors[2], 1e-3 * errors[0])

    def test_error_of_the_shape_is_found_without_an_offset(self):
        """Log-odds stretched around the point where the offset vanishes: only the bins see it."""
        z, y, w = rare([14, 0], 0.5)
        stretched = 1.4 * z
        stretched = stretched - cal.log_odds_offset(stretched, y, w)[0]
        table = self.judged(stretched, y, w, (stretched, y, w))
        self.assertLess(abs(table["offset"]), 1e-6)
        self.assertEqual(table["verdict"], "biased")

    def test_edges_follow_the_fit_sample_and_the_size_of_the_other(self):
        fit = rare([15, 0], 1e-3)
        many, few = cal.log_odds_edges(*fit, (10000, 10000)), cal.log_odds_edges(*fit, (100, 10000))
        self.assertEqual(many.size, 14)
        z, y, _ = fit
        shares = np.bincount(np.searchsorted(many, z[y == 1]), minlength=15) / np.sum(y == 1)
        self.assertLess(shares.max(), 0.15)             # equal shares of (signal + background) / 2: at most 2 / 15 of the signal
        self.assertLessEqual(few.size, 3)
        self.assertGreaterEqual(few.size, 1)
        self.assertEqual(cal.log_odds_edges(*fit, (20, 10000)).size, 0)

    def test_one_heavy_event_counts_as_one(self):
        """1,000 signal events, one of them with half of the weight: 4 effective entries, too few."""
        self.assertAlmostEqual(cal.effective_entries([999.0, *np.ones(999)]), 1998 ** 2 / (999 ** 2 + 999), places=9)
        self.assertEqual(cal.effective_entries([1.0, -1.0]), 0.0)
        z, y, w = rare([19, 0], 0.5, signals=1000)
        w[0] = 999 * w[1]
        self.assertEqual(cal.log_odds_table(z, y, w)["verdict"], "inconclusive")
        self.assertIsNone(cal.log_odds_table(z, y, w)["offset"])

    def test_bin_that_cannot_be_judged_is_not_called_compatible(self):
        """Calibrated log-odds, and one more bin that holds no event."""
        z, y, w = rare([18, 0], 0.5)
        self.assertEqual(cal.log_odds_table(z, y, w, [1.5])["verdict"], "compatible")
        table = cal.log_odds_table(z, y, w, [1.5, 50.0])
        self.assertEqual((table["n_bins_not_judged"], table["verdict"]), (1, "inconclusive"))
        self.assertIn("1 of 3 bins", cal.log_odds_comment(table))

    def test_offset_with_signed_weights(self):
        """A root of the estimating equation, checked by inserting it."""
        z, y, w = rare([16, 0], 1e-3, 3.0)
        w = w * np.where(np.random.default_rng(17).random(y.size) < 0.15, -1, 1)
        d, unc = cal.log_odds_offset(z, y, w)
        q = 1 / (1 + np.exp(-(z - d)))
        self.assertAlmostEqual(np.sum(w * (y - q)) / np.sum(w * y), 0, delta=1e-9)
        self.assertAlmostEqual(unc, math.sqrt(np.sum((w * (y - q)) ** 2)) / np.sum(w * q * (1 - q)), places=12)
        self.assertIsNone(cal.log_odds_offset(z, y, np.where(y == 1, -1.0, 1.0)))

    def test_outcome(self):
        def table(verdict, error=1.0, floor=0.1):
            return {"verdict": verdict, "mean_abs_bias": error, "mean_abs_bias_floor": floor}
        for before, after, expected in (
                (table("biased", 1.0), table("compatible", 0.1), "improved"), (table("biased", 1.0), table("biased", 0.3), "improved"),
                (table("biased", 1.0), table("biased", 0.95), "biased"), (table("compatible", 0.1), table("biased", 0.9), "worse"),
                (table("inconclusive", 0.9), table("inconclusive", 0.1), "inconclusive"),
                (table("compatible", 0.1), table("compatible", 0.1), "no-op-within-floor"),
                (table("compatible", 0.1), table("inconclusive", 0.1), "inconclusive"),
                (table("inconclusive", None), table("compatible", 0.1), "inconclusive")):
            self.assertEqual(cal.log_odds_outcome([before], [after]), expected, (before, after))
        self.assertEqual(cal.log_odds_outcome([table("compatible", 0.1)] * 2, [table("compatible", 0.1), table("biased", 0.2)]), "biased")


class WorkingPoints(unittest.TestCase):
    def test_against_exhaustive_search(self):
        """[M8] tied scores and signed weights included."""
        p, y = scored(3_000, 20, VECTOR)
        p = np.round(p, 2) + 0.01                                       # ties
        p /= p.sum(axis=1, keepdims=True)
        w = np.where(np.random.default_rng(21).random(y.size) < 0.15, -1.0, 1.0)
        first, second = slice(0, 1500), slice(1500, None)
        for i, j, target in ((2, 1, 0.7), (0, 3, 0.25), (3, 2, 1.0)):
            s = p[:, i] / (p[:, i] + p[:, j])
            own = y[first] == i
            cuts = np.unique(s[first][own])
            passing = {c: w[first][own][s[first][own] >= c].sum() / w[first][own].sum() for c in cuts}
            best = max(c for c in cuts if passing[c] >= target - 1e-12)
            point = cal.ratio_working_point((np.log(p[first]), y[first], w[first]), (np.log(p[second]), y[second], w[second]), i, j, target)
            pair = np.isin(y[first], (i, j))
            self.assertTrue(np.array_equal(s[first][pair] >= point["cut"], s[first][pair] >= best - 1e-9))
            for name, c in (("numerator", i), ("denominator", j)):
                own = y[second] == c
                eff = w[second][own][s[second][own] >= point["cut"]].sum() / w[second][own].sum()
                self.assertAlmostEqual(point[f"{name}_efficiency"], eff, delta=1e-9)

    def test_uncertainty_is_binomial_for_unit_weights(self):
        p, y = scored(4_000, 22, VECTOR)
        point = cal.ratio_working_point((np.log(p), y, np.ones(y.size)), (np.log(p), y, np.ones(y.size)), 2, 1, 0.5)
        eff, n = point["denominator_efficiency"], np.sum(y == 1)
        self.assertAlmostEqual(point["denominator_efficiency_uncertainty"], math.sqrt(eff * (1 - eff) / n), places=12)


class CommandLine(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def write(self, name, columns):
        with open(self.dir / name, "w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(columns)
            writer.writerows(zip(*[[repr(float(v)) if isinstance(v, (float, np.floating)) else v for v in c] for c in columns.values()]))
        return self.dir / name

    def class_file(self, name, p, y, w=None, classes=CLASSES, first=0):
        return self.write(name, {"id": [f"e{first + i}" for i in range(len(y))], "label": list(y),
                                 "weight": list(np.ones(len(y)) if w is None else w),
                                 **{f"score_{c}": list(p[:, k]) for k, c in enumerate(classes)}})

    def binary_file(self, name, z, y, w=None, first=0):
        return self.write(name, {"id": [f"e{first + i}" for i in range(len(y))], "label": list(y),
                                 "weight": list(np.ones(len(y)) if w is None else w), "score": list(cal.sigmoid(z))})

    def run_tool(self, fit, evaluation, *options, code=0):
        r = subprocess.run([sys.executable, "-B", str(ASSET), "--fit", str(fit), "--eval", str(evaluation), "--status", "synthetic",
                            *([] if "--no-id-check" in options else ["--id-col", "id"]), *map(str, options)],
                           capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, code, r.stdout[-1500:] + r.stderr[-1500:])
        self.assertNotIn("Traceback", r.stderr)
        report = json.loads(r.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON constant {c}"))
        self.assertEqual(report["status_label"], "synthetic")
        self.assertEqual(report["status"], {0: "ok", 1: "not-converged", 2: "rejected"}[code])
        if code:
            self.assertNotIn("calibration", report)
        return report

    def samples(self, block=VECTOR, events=8_000, w=None):
        (p, y), (q, v) = scored(events, 30, block), scored(events, 31, block)
        return (self.class_file("val.csv", p, y, w), self.class_file("test.csv", q, v, w, first=events)), (p, y), (q, v)

    # ---- more than two classes

    def test_file_fits_the_interface(self):
        """[M6]"""
        files, _, (q, v) = self.samples()
        summary = self.dir / "run_summary.json"
        summary.write_text(json.dumps({"model_hash": "sha256:" + "ab" * 32, "labels": CLASSES}))
        for method in ("temperature", "vector"):
            out = self.run_tool(*files, "--method", method, "--run-summary", summary, "--working-point", "bottom/charm=0.7",
                                "--working-point", "tau/light=0.5")
            self.assertEqual(checks.class_calibration_problems(out, CLASSES), [])
            block = out["calibration"]
            self.assertEqual((block["method"], block["scope"], out["model_hash"]), (method, "classwise", "sha256:" + "ab" * 32))
            r = checks.apply_class_calibration(q, block)
            np.testing.assert_allclose(np.exp(cal.class_map_log_probability(np.log(q), block["params"])), r, atol=1e-9)
            for c, name in enumerate(CLASSES):
                expected = cal.calibration_report(r[:, c], v == c)
                self.assertAlmostEqual(out["per_class"][c]["ece_after"], expected["ece"], places=9)
                self.assertEqual(len(out["reliability"]["after"][name]["bins"]), 15)
            point = out["ratio_working_points"][0]
            s = r[:, 2] / (r[:, 2] + r[:, 1])
            for name, c in (("numerator", 2), ("denominator", 1)):
                self.assertAlmostEqual(point[f"{name}_efficiency"], np.mean(s[v == c] >= point["cut"]), delta=1e-9)
            self.assertAlmostEqual(point["numerator_efficiency"], 0.7, delta=0.05)
        self.assertEqual(block["outcome"], "improved")
        self.assertLess(block["validation"]["after"], block["validation"]["before"])

    def test_labels_as_names_and_chosen_order(self):
        (val, evaluation), (p, y), (q, v) = self.samples(events=3_000)
        names = [self.class_file(n, s, [CLASSES[k] for k in t], first=f) for n, s, t, f in (("a.csv", p, y, 0), ("b.csv", q, v, 3000))]
        plain, named = self.run_tool(val, evaluation), self.run_tool(*names)
        self.assertEqual(plain["calibration"]["params"], named["calibration"]["params"])
        turned = self.run_tool(*names, "--method", "vector", "--classes", "tau,bottom,charm,light")
        straight = self.run_tool(*names, "--method", "vector")
        self.assertEqual(turned["calibration"]["classes"], CLASSES[::-1])
        np.testing.assert_allclose(turned["calibration"]["params"]["scale"], straight["calibration"]["params"]["scale"][::-1], atol=1e-6)
        self.assertNotIn("whole-number labels", " ".join(turned["warnings"]))
        self.assertIn("whole-number labels", " ".join(self.run_tool(val, evaluation, "--classes", "tau,bottom,charm,light")["warnings"]))

    def test_logits_equal_probabilities(self):
        """A constant added to all logits of an event changes no probability, so it must not change the map."""
        files, (p, y), (q, v) = self.samples(events=3_000)
        move = np.random.default_rng(32).normal(0, 3, (3_000, 1))
        logits = [self.class_file(n, np.log(s) + move, t, first=f) for n, s, t, f in (("a.csv", p, y, 0), ("b.csv", q, v, 3000))]
        first, second = self.run_tool(*files, "--method", "vector"), self.run_tool(*logits, "--method", "vector", "--score-kind", "logit")
        for name in ("scale", "offset"):
            np.testing.assert_allclose(first["calibration"]["params"][name], second["calibration"]["params"][name], atol=1e-6)
        self.assertAlmostEqual(first["metrics"]["ece_after"], second["metrics"]["ece_after"], places=6)

    def test_prior_change_is_part_of_the_map(self):
        """[M9] a model trained with other class fractions, temperature 2: softmax((ln p + ln r) / 2)."""
        ratio = np.array([1.0, 0.2, 3.0, 0.5])
        rng = np.random.default_rng(33)
        parts = []
        for name, first in (("val.csv", 0), ("test.csv", 40_000)):
            p = softmax(rng.normal(0, 1.5, (40_000, 4)))
            y = draw(softmax((np.log(p) + np.log(ratio)) / 2), rng)
            parts.append(self.class_file(name, p, y, first=first))
        change = [o for c, r in zip(CLASSES, ratio) if r != 1 for o in ("--class-prior-change", f"{c}={r}")]
        out = self.run_tool(*parts, *change)
        self.assertEqual(checks.class_calibration_problems(out, CLASSES), [])
        self.assertEqual(out["calibration"]["method"], "vector")
        fitted = out["fit_details"]["fitted_temperature"]
        self.assertAlmostEqual(fitted, 2.0, delta=0.06)
        np.testing.assert_allclose(checks.apply_class_calibration(p, out["calibration"]),
                                   softmax((np.log(p) + np.log(ratio)) / fitted), atol=1e-9)
        self.assertNotIn("prior_shift", out)                            # inference.py would refuse or repeat it
        free, shifted = self.run_tool(*parts, "--method", "vector"), self.run_tool(*parts, "--method", "vector", *change)
        for name in ("scale", "offset"):                                # the offsets absorb the change
            np.testing.assert_allclose(free["calibration"]["params"][name], shifted["calibration"]["params"][name], atol=1e-6)

    def test_signed_weights_reach_fit_and_metrics(self):
        rng = np.random.default_rng(34)
        w = np.where(rng.random(8_000) < 0.15, -1.0, 1.0) * np.where(np.arange(8_000) % 2, 0.3, 1.7)
        files, (p, y), (q, v) = self.samples(w=w)
        out = self.run_tool(*files, "--method", "vector")
        res = cal.fit_vector_scaling(np.log(p), y, w)
        np.testing.assert_allclose(out["calibration"]["params"]["scale"], res["scale"], atol=1e-9)
        r = checks.apply_class_calibration(q, out["calibration"])
        self.assertAlmostEqual(out["per_class"][3]["ece_after"], cal.calibration_report(r[:, 3], v == 3, w)["ece"], places=9)
        self.assertEqual(out["inputs"]["eval"]["n_negative_weights"], int(np.sum(w < 0)))

    def test_rare_class_is_judged_on_log_odds(self):
        """One class of three with a fraction of 1e-4 by weights and odds wrong by 3."""
        rng = np.random.default_rng(35)
        files = []
        fraction = np.array([0.6, 0.3999, 1e-4])
        for name, first in (("val.csv", 0), ("test.csv", 30_000)):
            y = np.arange(30_000) % 3
            x = rng.normal(size=(y.size, 3)) + 1.2 * np.eye(3)[y]
            p = softmax(1.2 * x + np.log(fraction * [1, 1, 3]))
            files.append(self.class_file(name, p, y, fraction[y], ["a", "b", "rare"], first))
        out = self.run_tool(*files, "--method", "vector")
        self.assertEqual((out["outcome_basis"]["basis"], out["calibration"]["outcome"]), ("log-odds", "improved"))
        self.assertEqual(out["calibration"]["validation"]["metric"], "mean-abs-log-odds-bias")
        self.assertEqual([c["verdict_before"] for c in out["per_class"]][2], "biased")
        self.assertAlmostEqual(out["log_odds"]["before"]["rare"]["offset"], math.log(3), delta=0.1)
        self.assertEqual(out["per_class"][2]["verdict_after"], "compatible")
        self.assertAlmostEqual(out["log_odds"]["after"]["rare"]["p_value_limit"], 0.01 / 3)
        fixed = self.run_tool(*files, "--method", "temperature")           # one number cannot repair one class
        self.assertEqual(fixed["per_class"][2]["verdict_after"], "biased")
        self.assertIn("class rare", " ".join(fixed["calibration"]["warnings"]))

    def test_class_input_that_is_refused(self):
        """[C2]"""
        files, (p, y), _ = self.samples(events=300)
        bad = {
            "add up": self.class_file("a.csv", p * 0.9, y), "class index": self.class_file("b.csv", p, [*y[:-1], 4]),
            "nor one of": self.class_file("c.csv", p, [*y[:-1], "strange"]), "no number": self.class_file("d.csv", p, y, [*y[:-1], "x"]),
            "non-finite": self.class_file("e.csv", np.r_[p[:-1], [[math.nan] * 4]], y),
            "for two classes": self.write("f.csv", {"id": ["1"], "label": [0], "score_a": [0.5], "score_b": [0.5]}),
            "positive net weight": self.class_file("g.csv", p, np.zeros(300, int))}
        for says, path in bad.items():
            with self.subTest(says):
                self.assertIn(says, self.run_tool(path, files[1], code=2)["error"])
        for says, options in (
                ("need two different classes", ("--working-point", "bottom/top=0.7")), ("positive number", ("--working-point", "bottom/charm=x")),
                ("must be in (0, 1]", ("--working-point", "bottom/charm=1.5")), ("need each class once", ("--class-prior-change", "top=2")),
                ("temperature or vector", ("--method", "platt")), ("--class-prior-change", ("--prior-ratio-change", 2)),
                ("different names", ("--classes", "light,charm,top"))):
            with self.subTest(says):
                self.assertIn(says, self.run_tool(*files, *options, code=2)["error"])
        summary = self.dir / "run.json"
        summary.write_text(json.dumps({"model_hash": "sha256:" + "ab" * 32, "labels": CLASSES[::-1]}))
        self.assertIn("not the labels", self.run_tool(*files, "--run-summary", summary, code=2)["error"])
        self.assertIn("shared event ids", self.run_tool(files[0], self.class_file("same.csv", p[:200], y[:200]), code=2)["error"])

    def test_fit_without_a_minimum_gives_no_map(self):
        y = np.arange(300) % 3
        p = np.full((300, 3), 0.1) + 0.7 * np.eye(3)[y]
        files = [self.class_file(n, p, y, classes=["a", "b", "c"], first=f) for n, f in (("v.csv", 0), ("t.csv", 300))]
        self.run_tool(*files, "--method", "vector", code=1)

    def test_class_missing_in_the_evaluation_sample(self):
        files, _, (q, v) = self.samples(events=2_000)
        keep = v != 3
        out = self.run_tool(files[0], self.class_file("three.csv", q[keep], v[keep], first=5000))
        self.assertEqual(out["per_class"][3]["verdict_after"], "inconclusive")
        self.assertIn("nothing is said", " ".join(out["calibration"]["warnings"]))
        self.assertEqual((out["outcome_basis"]["basis"], out["calibration"]["outcome"]), ("log-odds", "inconclusive"))

    def test_single_precision(self):
        """[C4]"""
        files, (p, y), (q, v) = self.samples(events=4_000)
        single = [self.class_file(n, s.astype(np.float32).astype(float), t, first=f) for n, s, t, f in (("a.csv", p, y, 0), ("b.csv", q, v, 4000))]
        first, second = self.run_tool(*files, "--method", "vector"), self.run_tool(*single, "--method", "vector")
        np.testing.assert_allclose(first["calibration"]["params"]["scale"], second["calibration"]["params"]["scale"], atol=1e-4)

    # ---- two classes

    def rare_files(self, prior, factor=3.0, signals=10000):
        z, y, w = rare([40, signals], prior, factor, signals)
        v, t, u = rare([41, signals], prior, factor, signals)
        return self.binary_file("val.csv", z, y, w), self.binary_file("test.csv", v, t, u, first=z.size)

    def test_rare_signal(self):
        """[R1] through the command line, at the prior where ECE called this a no-op."""
        for prior in (0.5, 1e-3, 1e-5):
            files = self.rare_files(prior)
            out = self.run_tool(*files, "--method", "platt", "--binning", "equal-mass")
            before, after = out["log_odds"]["before"], out["log_odds"]["after"]
            self.assertEqual((before["verdict"], after["verdict"], out["calibration"]["outcome"]), ("biased", "compatible", "improved"))
            self.assertLess(abs(before["offset"] - math.log(3)), 4 * before["offset_uncertainty"])
            self.assertLess(abs(after["offset"]), 4 * after["offset_uncertainty"])
            basis = "ece" if prior == 0.5 else "log-odds"
            self.assertEqual(out["outcome_basis"]["basis"], basis)
            self.assertAlmostEqual(out["outcome_basis"]["signal_fraction"], prior, delta=1e-9)
            validation = out["calibration"]["validation"]
            self.assertEqual(validation["metric"], "ece" if prior == 0.5 else "mean-abs-log-odds-bias")
            self.assertAlmostEqual(validation["after"], out["metrics"]["ece_after"] if prior == 0.5 else after["mean_abs_bias"])
        # a prior correction in the wrong direction makes it a factor of 9, the right one repairs it before the fit
        out = self.run_tool(*files, "--prior-ratio-change", 3)
        self.assertAlmostEqual(out["log_odds"]["before"]["offset"], math.log(9), delta=0.12)
        out = self.run_tool(*files, "--prior-ratio-change", 1 / 3)
        self.assertEqual((out["log_odds"]["before"]["verdict"], out["calibration"]["outcome"]), ("compatible", "no-op-within-floor"))

    def test_basis_can_be_chosen(self):
        files = self.rare_files(0.5)
        for options, basis in ((("--output-semantics", "density-ratio"), "log-odds"), (("--outcome-basis", "log-odds"), "log-odds"),
                               (("--outcome-basis", "ece", "--output-semantics", "density-ratio"), "ece")):
            self.assertEqual(self.run_tool(*files, "--method", "platt", *options)["outcome_basis"]["basis"], basis)
        for prior, basis in ((0.0099, "log-odds"), (0.0101, "ece"), (0.995, "log-odds")):
            self.assertEqual(self.run_tool(*self.rare_files(prior))["outcome_basis"]["basis"], basis)

    def test_too_few_events(self):
        """[R4] five signal events, then sixty: too few to say anything, too few to call it calibrated."""
        out = self.run_tool(*self.rare_files(1e-3, 1.0, signals=5), "--method", "platt")
        self.assertEqual((out["log_odds"]["after"]["verdict"], out["calibration"]["outcome"]), ("inconclusive", "inconclusive"))
        self.assertIsNone(out["log_odds"]["after"]["offset"])
        self.assertIn("too small to judge the log-odds (5 effective signal", " ".join(out["calibration"]["warnings"]))
        self.assertIsInstance(out["calibration"]["validation"]["after"], float)       # contracts/validate.py needs a number
        out = self.run_tool(*self.rare_files(1e-3, 1.0, signals=60), "--method", "platt")
        self.assertEqual((out["log_odds"]["after"]["verdict"], out["calibration"]["outcome"]), ("inconclusive", "inconclusive"))
        self.assertGreater(out["log_odds"]["after"]["detectable_offset"], math.log(1.25))
        self.assertIn("would have been found with about 90 % probability", " ".join(out["calibration"]["warnings"]))

    def test_isotonic_map_with_zero_probability(self):
        """Isotonic regression gives p = 0 below the first signal event: log-odds of minus infinity stay out of the output."""
        out = self.run_tool(*self.rare_files(1e-3), "--method", "isotonic")
        self.assertEqual(out["calibration"]["params"]["y"][0], 0.0)
        self.assertGreater(out["log_odds"]["after"]["n_bins_used"], 5)
        self.assertEqual(out["calibration"]["outcome"], "improved")

    def test_rounded_scores_are_reported(self):
        z, y, w = rare([42, 0], 0.5, signals=500, backgrounds=500)
        first = self.binary_file("a.csv", 20 * z, y, w)
        second = self.write("b.csv", {"id": [f"x{i}" for i in range(y.size)], "label": list(y), "score": [float(v) for v in 40 * z]})
        out = self.run_tool(first, second)
        text = " ".join(out["warnings"])
        self.assertIn("outside [0, 1]", text)
        self.assertNotIn("outside", " ".join(self.run_tool(first, second, "--score-kind", "logit")["warnings"]))

    def test_damaged_input(self):
        """[C2]"""
        good = self.binary_file("good.csv", *rare([43, 0], 0.5, signals=100, backgrounds=100))
        cases = {
            "number.json": "5", "null.json": "null", "text.json": '"a"', "list.json": "[1, 2]", "mixed.json": '[{"score": 1}, 3]',
            "broken.json": '{"score": [0.1', "scalar.json": '{"score": 0.5, "label": 1, "id": "a"}',
            "huge.json": '{"score": [0.5, 1' + "0" * 400 + '], "label": [0, 1], "id": ["a", "b"]}',
            "none.json": '{"score": [0.5, null], "label": [0, 1], "id": ["a", "b"]}',
            "nested.json": '{"score": [[0.5], [0.1]], "label": [0, 1], "id": ["a", "b"]}',
            "length.json": '{"score": [0.5, 0.2], "label": [0, 1], "id": ["a"]}',
            "labels.json": '{"score": [0.5, 0.2], "label": {"a": 1}, "id": ["a", "b"]}',
            "weights.json": '{"score": [0.5, 0.2], "label": [0, 1], "weight": 2, "id": ["a", "b"]}',
            "deep.json": "[" * 100000, "event.json": '[{"score": 0.5, "label": 1, "id": "a"}, {"score": 0.5, "id": "b"}]',
            "class.json": '{"score_a": [1, 0], "score_b": [0], "score_c": [0, 1], "label": [0, 1], "id": ["a", "b"]}',
            "class_label.json": '{"score_a": [1, 0], "score_b": [0, 0], "score_c": [0, 1], "label": [[], {}], "id": ["a", "b"]}',
            "empty.csv": "", "header.csv": "id,score,label\n", "short.csv": "id,label,score\na,1,0.5\nb,0\n",
            "text.csv": "id,label,score\na,1,high\n", "no_label.csv": "id,score\na,0.5\n", "nul.csv": "id,label,score\na,1,\0\n",
            "nan.csv": "id,label,score\na,1,nan\nb,0,0.5\n", "one_class.csv": "id,label,score\na,1,0.3\nb,1,0.5\n"}
        for name, text in cases.items():
            with self.subTest(name):
                (self.dir / name).write_text(text)
                self.run_tool(self.dir / name, good, code=2)
                if name != "one_class.csv":
                    self.run_tool(good, self.dir / name, code=2)
        # an evaluation sample without background worked before; nothing can be said about it
        self.assertEqual(self.run_tool(good, self.dir / "one_class.csv")["calibration"]["outcome"], "inconclusive")
        (self.dir / "bytes.csv").write_bytes(b"id,label,score\n\xff\xfe,1,0.5\n")
        self.run_tool(self.dir / "bytes.csv", good, code=2)
        self.run_tool(self.dir / "missing.csv", good, code=2)
        (self.dir / "run.json").write_text("[1]")
        other = self.binary_file("other.csv", *rare([44, 0], 0.5, signals=100, backgrounds=100), first=900)
        self.run_tool(good, other, "--run-summary", self.dir / "run.json", code=2)
        for option in (("--method", "vector"), ("--working-point", "a/b=0.5"), ("--class-prior-change", "a=1")):
            self.assertIn("three or more", self.run_tool(good, other, *option, code=2)["error"])

    def test_shortened_options_keep_their_meaning(self):
        """[C3] every unique abbreviation of the options before this lane is still unique."""
        before = ["--help", "--status", "--fit", "--eval", "--method", "--score-kind", "--bins", "--binning", "--id-col", "--no-id-check",
                  "--allow-same-sample", "--isotonic-negative-weights", "--model-hash", "--run-summary", "--prior-ratio-change"]
        now = subprocess.run([sys.executable, "-B", str(ASSET), "--help"], capture_output=True, text=True, timeout=60).stdout
        options = set(re.findall(r"--[a-z][a-z-]*[a-z]", now))
        self.assertLessEqual(set(before), options)
        for option in before:
            for size in range(3, len(option)):
                short = option[:size]
                if sum(o.startswith(short) for o in before) == 1:
                    self.assertEqual([o for o in options if o.startswith(short)], [option], short)


class FixtureTests(unittest.TestCase):
    def test_class_calibration_fixture(self):
        document = checks.strict_json(checks.FIXTURES / "class_calibration.json")
        self.assertEqual(checks.class_calibration_problems(document), [])
        p = softmax(np.random.default_rng(50).normal(0, 2, (100, 4)))
        np.testing.assert_allclose(np.exp(cal.class_map_log_probability(np.log(p), document["calibration"]["params"])),
                                   checks.apply_class_calibration(p, document["calibration"]), atol=1e-12)


if __name__ == "__main__":
    unittest.main()
