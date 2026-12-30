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
from unittest import mock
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


def rare(seed, prior, factor=1.0, signals=10000, backgrounds=10000, separation=1.2):
    """Log-odds that are too high by ln(factor), labels, and weights that set the prior. Classes `separation` standard deviations apart."""
    rng = np.random.default_rng(seed)
    y = np.r_[np.ones(signals), np.zeros(backgrounds)].astype(int)
    z = separation * (rng.normal(size=y.size) + separation * y) - separation ** 2 / 2 + math.log(prior / (1 - prior))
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
        """[R5] 40 signal and 60 background events with weights 2 and 3, all with p = 0.25."""
        y = np.r_[np.ones(40), np.zeros(60)]
        table = cal.log_odds_table(np.full(100, math.log(1 / 3)), y, np.where(y == 1, 2.0, 3.0))
        row = table["bins"][0]
        self.assertAlmostEqual(row["bias"], math.log(1 / 3) - math.log(80 / 180), places=12)
        self.assertAlmostEqual(row["uncertainty"], math.sqrt(1 / 40 + 1 / 60), places=12)    # p equal: 1/n1 + 1/n0
        self.assertAlmostEqual(table["offset"], row["bias"], places=9)
        self.assertAlmostEqual(table["offset_uncertainty"], row["uncertainty"], places=9)
        self.assertAlmostEqual(row["effective_signal"], 40.0, places=9)
        self.assertAlmostEqual(row["effective_background"], 60.0, places=9)

    def test_uncertainty_with_different_scores_by_hand(self):
        """The spread of p inside the bin enters: influence of every event summed by hand; 10 copies of 24 events."""
        y = np.repeat(np.r_[np.ones(12), np.zeros(12)], 10)
        p = np.repeat(np.r_[np.full(6, 0.5), np.full(6, 0.2), np.full(6, 0.2), np.full(6, 0.1)], 10)
        w = np.where(y == 1, 1.0, 4.0) / 10
        p1, p0 = 6 * 0.5 + 6 * 0.2 + 24 * 0.2 + 24 * 0.1, 6 * 0.5 + 6 * 0.8 + 24 * 0.8 + 24 * 0.9
        terms = [(1, .5 / p1 - .5 / p0 - 1 / 12), (1, .2 / p1 - .8 / p0 - 1 / 12), (4, .2 / p1 - .8 / p0 + 1 / 48),
                 (4, .1 / p1 - .9 / p0 + 1 / 48)]
        row = cal.log_odds_table(cal.logit(p), y, w)["bins"][0]
        self.assertAlmostEqual(row["bias"], math.log(p1 / p0) - math.log(12 / 48), places=12)
        self.assertAlmostEqual(row["uncertainty"], math.sqrt(sum(6 * (a * b) ** 2 for a, b in terms) / 10), places=12)

    def test_entries_of_a_sum(self):
        """[card, steps 11 and 12] equal terms count one by one, one large term counts alone, and events that must exist count."""
        y = np.arange(400) % 2 == 0
        z, w, one = np.zeros(400), np.full(400, 1e-200), np.ones(400)
        self.assertAlmostEqual(cal.term_entries(z, y, w, (one, one)), 400, places=6)
        heavy = w.copy()
        heavy[0] = 1e-197
        self.assertLess(cal.term_entries(z, y, heavy, (one, one)), 2)
        self.assertAlmostEqual(cal.term_entries(z, y, w, (one, one), np.arange(400) // 4), 200, places=6)   # 100 groups, 2 classes
        self.assertEqual(cal.term_entries(z, y, w, (0 * one, 0 * one)), 0.0)
        # terms of 1e-130 beside a number that enters no sum (the signal term at the place of a background event)
        far = np.where(y, 10.0, 5.0)
        small = np.where(y, 1e-130, 1.0), np.where(y, 0.0, 1e-130)
        self.assertAlmostEqual(cal.term_entries(far, y, one, small), 400, places=6)
        # 100 signal events of weight 1 at z = 2, 100 background events of weight 50 at z = -9 and none at z = 2, where the
        # signal implies a weight of 100 exp(-2), or 0.27 events; the background implies a signal of 5000 exp(-9) at z = -9.
        # Terms: 1 for signal, exp(z) for background
        z, y = np.repeat([2.0, -9.0], 100), np.repeat([True, False], 100)
        w, size = np.where(y, 1.0, 50.0), (np.ones(200), np.exp(z))
        expected = [5000 * math.exp(-9) + 100 * (50 * math.exp(-9)) ** k + 50 ** (k - 1) * 100 * math.exp(-2) * math.exp(2 * k) for k in (2, 3)]
        self.assertAlmostEqual(cal.term_entries(z, y, w, size), (100 + expected[0]) ** 3 / (100 + expected[1]) ** 2, places=9)

    def test_power_of_a_bin_by_hand(self):
        """All scores equal: a loss of signal by f is a bias of -ln f with the variance 1 / (f n1) + 1 / n0."""
        y = np.repeat([1, 0], [300, 20000]) == 1
        found = cal._detectable_bias(np.full(y.size, -4.2), y, np.ones(y.size), 3.0)
        need = lambda d: (3.0 + 1.2815515655) * math.sqrt(math.exp(d) / 300 + 1 / 20000)
        self.assertGreaterEqual(found, need(found))
        self.assertLess(found - 0.0101, need(found - 0.0101))
        self.assertTrue(math.isinf(cal._detectable_bias(np.full(60, 0.0), np.arange(60) % 2 == 0, np.ones(60), 3.0)))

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
            self.assertEqual(table["n_bins_not_judged"], 0)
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
        many, few = cal.log_odds_edges(*fit, (10000, 10000)), cal.log_odds_edges(*fit, (1000, 10000))
        self.assertGreaterEqual(many.size, 10)
        z, y, w = fit
        idx = np.searchsorted(many, z)
        for c in (0, 1):
            self.assertGreaterEqual(np.bincount(idx[y == c]).min(), 100)
        self.assertLess(np.bincount(idx[y == 1])[:-1].max(), 0.15 * 10000)
        self.assertLess(few.size, many.size)
        self.assertGreaterEqual(few.size, 2)
        self.assertEqual(cal.log_odds_edges(*fit, (50, 10000)).size, 0)

    def test_range_without_enough_events_stays_apart(self):
        """Separation 3, signal at 1e-3: the signal-like range has no background to judge it; the rest is still judged."""
        rng = np.random.default_rng([20, 0])
        samples = []
        for _ in range(2):
            y = np.repeat([1, 0], 10000)
            z = 3 * (rng.normal(size=y.size) + 3 * y) - 4.5 + math.log(1e-3 / 0.999)
            samples.append((z, y, np.where(y == 1, 1e-3, 0.999) / 10000))
        table = self.judged(*samples[1], samples[0])
        self.assertGreater(table["n_bins_used"], 2)
        self.assertIsNone(table["bins"][-1]["bias"])
        self.assertEqual(table["verdict"], "inconclusive")

    def test_equal_scores_stay_together(self):
        """[S6] one score, written with two last digits."""
        z = np.repeat([-2.9444389791664407, -2.9444389791664403, -1.3], [2000, 2000, 4000])
        y = np.random.default_rng(21).random(z.size) < cal.sigmoid(z)
        edges = cal.log_odds_edges(z, y, np.ones(z.size), (1e4, 1e4))
        self.assertEqual(edges.size, 1)
        self.assertAlmostEqual(edges[0], (-2.9444389791664403 - 1.3) / 2, places=9)

    def test_separated_rare_signal_gives_no_false_alarm(self):
        """[S1] calibrated, prior 1e-5, separation 5: 45 % of such samples were called biased."""
        for seed in range(12):
            rng = np.random.default_rng([22, seed])
            fit, evaluation = ((5 * (rng.normal(size=20000) + 5 * y) - 12.5 + math.log(1e-5), y, np.where(y == 1, 1e-5, 1) / 10000)
                               for y in [np.repeat([1, 0], 10000)] * 2)
            table = self.judged(*evaluation, fit)
            self.assertEqual((table["verdict"], table["offset"]), ("inconclusive", None))
            self.assertLess(table["offset_entries"], 25)
        self.assertIn("effective terms", cal.log_odds_comment(table))

    def test_one_bin_is_never_compatible(self):
        """[S4] prior 0.5, separation 5, slope 0.67: everything is in one bin, where the errors cancel."""
        rng = np.random.default_rng(23)
        y = np.repeat([1, 0], 20000)
        z = 0.67 * (5 * (rng.normal(size=y.size) + 5 * y) - 12.5)
        table = cal.log_odds_table(z, y)
        self.assertLess(table["detectable_offset"], math.log(1.25))
        self.assertEqual(table["verdict"], "inconclusive")
        self.assertIn("error of the shape", cal.log_odds_comment(table))

    def test_compatible_names_what_could_be_missed(self):
        table = self.judged(*rare([24, 1], 0.5), rare([24, 0], 0.5))
        self.assertEqual(table["verdict"], "compatible")
        missed = table["largest_bias_that_could_be_missed"]
        self.assertEqual(missed["detectable"], max(r["detectable"] for r in table["bins"]))
        self.assertIn(f"factor of {math.exp(missed['detectable']):.3g} could have been missed (log-odds", cal.log_odds_comment(table))
        self.assertAlmostEqual(table["detectable_offset"] / table["offset_uncertainty"],
                               2.9352 + 1.2816 + 2.5 / math.sqrt(table["offset_entries"]), places=3)
        # an error of that size in that bin is found: the signal there is less frequent than the scores say
        z, y, w = rare([24, 1], 0.5)
        inside = (z > (missed["lo"] or -99)) & (z <= (missed["hi"] or 99)) & (y == 1)
        edges = [r["hi"] for r in table["bins"][:-1]]
        self.assertEqual(cal.log_odds_table(z, y, np.where(inside, 0.3 * w, w), edges)["verdict"], "biased")
        # and a bin without this power forbids the verdict
        with mock.patch.object(cal, "TOLERATED_BIN_ODDS", math.exp(missed["detectable"]) - 1e-3):
            self.assertEqual(cal.log_odds_table(z, y, w, edges)["verdict"], "inconclusive")
        with mock.patch.object(cal, "TOLERATED_ODDS", math.exp(table["detectable_offset"]) - 1e-3):
            self.assertEqual(cal.log_odds_table(z, y, w, edges)["verdict"], "inconclusive")
        # three looks: offset, largest bin, all bins together
        table = cal.log_odds_table(z + 0.05, y, w, edges)
        pulls = [r["bias"] / r["uncertainty"] for r in table["bins"]]
        single = [math.erfc(abs(v) / math.sqrt(2)) for v in (table["offset"] / table["offset_uncertainty"], max(pulls, key=abs))]
        looks = single[0], len(pulls) * single[1], cal.chi_square_tail(sum(v * v for v in pulls), len(pulls))
        self.assertLess(3 * min(looks), 1)
        self.assertAlmostEqual(table["p_value"], 3 * min(looks), places=12)

    def test_numbers_beyond_a_float(self):
        """[S7] detectable sizes above 709 ended the program."""
        self.assertEqual(cal._odds(800.0), "exp(800)")
        rng = np.random.default_rng(25)
        y = np.repeat([1, 0], 100)
        with np.errstate(over="ignore"):
            for stretch in (30, 1e3, 1e300):
                z = stretch * (2 * y - 1) * rng.uniform(1, 2, y.size)
                z[0] = -z[0]
                table = cal.log_odds_table(z, y, None, [0.0])
                self.assertNotEqual(table["verdict"], "compatible")
                self.assertIsInstance(cal.log_odds_comment(table), str)

    def test_correlated_groups(self):
        """[S6] ten copies of every event with a tenth of the weight: with groups the same numbers, without them alarms."""
        z, y, w = rare([26, 0], 1e-2, signals=2000, backgrounds=2000)
        group = np.repeat(np.arange(z.size), 10)
        edges = [-5.0, -4.0]
        single = cal.log_odds_table(z, y, w, edges)
        copies = [np.repeat(v, 10) for v in (z, y, w / 10)]
        grouped, plain = cal.log_odds_table(*copies, edges, groups=group), cal.log_odds_table(*copies, edges)
        for name in ("offset", "offset_uncertainty", "chi_square", "p_value", "offset_entries", "detectable_offset"):
            self.assertAlmostEqual(grouped[name] / single[name], 1, places=6, msg=name)
        for a, b in zip(grouped["bins"], single["bins"]):
            self.assertAlmostEqual(a["uncertainty"], b["uncertainty"], places=9)
            self.assertAlmostEqual(a["detectable"], b["detectable"], places=9)
        self.assertAlmostEqual(plain["offset_uncertainty"] * math.sqrt(10), single["offset_uncertainty"], places=9)
        change, expected = (cal.log_odds_change(1.1 * s[0], *s, groups=g)[0] for s, g in ((copies, group), ((z, y, w), None)))
        self.assertAlmostEqual(change["loss_pull"], expected["loss_pull"], places=6)
        np.testing.assert_allclose(cal.log_odds_edges(*copies, (1e4, 1e4), groups=group), cal.log_odds_edges(z, y, w, (1e4, 1e4)),
                                   atol=0.01)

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
        self.assertIn("log-odds 50 to inf: 0 effective signal entries", cal.log_odds_comment(table))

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
        verdict = lambda names: [{"verdict": v} for v in names]
        for changes, after, expected in (
                (["better"], ["compatible"], "improved"), (["better"], ["biased"], "improved"), (["none"], ["biased"], "biased"),
                (["worse"], ["biased"], "worse"), (["better", "worse"], ["compatible"] * 2, "worse"), (["none"], ["compatible"], "no-op-within-floor"),
                (["none"], ["inconclusive"], "inconclusive"), (["inconclusive"], ["compatible"], "no-op-within-floor"),
                (["none"] * 2, ["compatible", "inconclusive"], "inconclusive"), (["none"] * 2, ["compatible", "biased"], "biased")):
            before = verdict(["compatible"] * len(after))
            self.assertEqual(cal.log_odds_outcome(verdict(changes), before, verdict(after)), expected, (changes, after))
        self.assertEqual(cal.log_odds_outcome(*map(verdict, (["inconclusive"], ["biased"], ["compatible"]))), "improved")
        self.assertEqual(cal.log_odds_outcome(*map(verdict, (["none"], ["biased"], ["compatible"]))), "no-op-within-floor")

    def test_paired_change(self):
        """[S5] the pull by hand; the map there and back; no change."""
        z, y, w = rare([27, 0], 1e-3, signals=1000)
        wrong = z + math.log(1.5)
        change, losses = cal.log_odds_change(wrong, z, y, w)
        p, q = 1 / (1 + np.exp(-wrong)), 1 / (1 + np.exp(-z))
        gain = w * (np.where(y == 1, np.log(q), np.log1p(-q)) - np.where(y == 1, np.log(p), np.log1p(-p)))
        self.assertAlmostEqual(change["loss_pull"], gain.sum() / math.sqrt(np.sum(gain ** 2)), places=6)
        self.assertAlmostEqual(losses[1].sum(), -np.sum(w * np.where(y == 1, np.log(q), np.log1p(-q))), places=12)
        self.assertAlmostEqual(change["pull_limit"], 2.807, places=3)                      # two-sided 0.005
        self.assertEqual((change["verdict"], cal.log_odds_change(z, wrong, y, w)[0]["verdict"]), ("better", "worse"))
        self.assertEqual(cal.log_odds_change(z, z, y, w)[0]["verdict"], "none")
        few = np.r_[0:4, 1000:1100]
        self.assertEqual(cal.log_odds_change(wrong[few], z[few], y[few], w[few])[0]["verdict"], "inconclusive")

    def test_offset_that_moves_away_is_worse(self):
        """[S6] the shape is repaired and the loss falls, but the odds are too high by more than before."""
        z, y, w = rare([28, 0], 1e-2)
        middle = math.log(1e-2 / 0.99)
        sharp = 3 * (z - middle) + middle
        change, _ = cal.log_odds_change(sharp + 0.3 - cal.log_odds_offset(sharp, y, w)[0], z + 0.6, y, w)
        self.assertGreater(change["loss_pull"], change["pull_limit"])
        self.assertAlmostEqual(change["offset_moved_away"], 0.3, delta=0.1)
        self.assertEqual(change["verdict"], "worse")


class FitSample(unittest.TestCase):
    def test_labels_as_numbers_and_as_booleans(self):
        """Labels 0 and 1 as whole numbers index events instead of selecting them (it misled review 2)."""
        z, y, w = rare(63, 1e-2, separation=2)
        size = cal.sigmoid(-z), cal.sigmoid(z)
        for function in (lambda y: cal._offset(z, y, w)["entries"], lambda y: cal.term_entries(z, y, w, size), lambda y: cal._bin_entries(z, y, w),
                         lambda y: cal._bin_terms(z, y, w)[:2], lambda y: cal._detectable_bias(z, y, w, 3.0)):
            self.assertEqual(function(y), function(y == 1))
            self.assertEqual(function(y.astype(float)), function(y == 1))

    def test_terms_of_offset_and_slope(self):
        """The smaller count of the terms of the equation and of its derivative, before and after the map."""
        first = set()
        for separation in (1.2, 2):
            z, y, w = rare(64, 1e-3, separation=separation)
            after = 1.3 * z + 0.4
            slopes, offsets = [], []
            for v in (z, after):
                q, rest = cal.sigmoid(v), cal.sigmoid(-v)
                slopes += [cal.term_entries(v, y == 1, w, (v * rest, v * q)), cal.term_entries(v, y == 1, w, (v ** 2 * q * rest,) * 2)]
                offsets.append(cal._offset(v, y == 1, w)["entries"])
            expected = {"offset": min(offsets), "slope": min(slopes)}
            first.add(slopes.index(min(slopes)) % 2)
            self.assertNotEqual(*offsets)
            for pair in ((z, after), (after, z)):
                self.assertEqual(cal.fit_sample_terms(pair, y, w), expected)
                tested = cal._log_odds_test((pair[0],) * 2, (pair[1],) * 2, (y, w, None), (y, w, None), 15, 0.01)
                self.assertEqual(tested["fit_terms"], expected)
        self.assertEqual(first, {0, 1})                     # either equation can be the one with fewer terms
        self.assertEqual(cal.fit_sample_terms((z, z), np.ones_like(y), w), {"offset": 0.0, "slope": 0.0})

    def test_advice(self):
        def case(before="compatible", after="compatible", change="none", offset=100.0, slope=100.0):
            return {"before": {"verdict": before}, "after": {"verdict": after}, "change": {"verdict": change},
                    "fit_terms": {"offset": offset, "slope": slope}}
        def advice(method="platt", **k):
            return cal._map_warnings({"pair a/b": case(**k)}, method, "--known")
        self.assertEqual(advice(), [])
        self.assertEqual(advice(offset=25.0), [])
        for method, name, expected in (("platt", "offset", 1), ("platt", "slope", 1), ("vector", "slope", 1), ("isotonic", "offset", 1),
                                       ("isotonic", "slope", 0), ("temperature", "offset", 0), ("temperature", "slope", 1)):
            self.assertEqual(len(advice(method, **{name: 24.9})), expected, (method, name))
        shared = {"a": case(slope=100.0), "rare": case(slope=3.0)}                  # one temperature: the class with most terms decides
        self.assertEqual(cal._map_warnings(shared, "temperature", "--known"), [])
        self.assertEqual(len(cal._map_warnings(shared, "vector", "--known")), 1)
        self.assertIn("the uncorrected scores are biased as well", advice(before="biased", offset=3.0)[0])
        self.assertIn("--known and --method temperature", advice(before="biased", offset=3.0)[0])
        for method in ("platt", "isotonic", "vector", "temperature"):
            for before, how, wanted in (("compatible", None, "; keep the uncorrected scores"),
                                        ("inconclusive", None, "; keep the uncorrected scores" + CommandLine.UNDECIDED),
                                        ("compatible", "HOW", "; " + CommandLine.KNOWN + "HOW)"),
                                        ("inconclusive", "HOW", "; " + CommandLine.KNOWN + "HOW)" + CommandLine.UNDECIDED),
                                        ("biased", "HOW", "; the scores with the known prior change applied are biased as well: enrich the "
                                                          "background in the signal-like range, or check that prior change")):
                texts = cal._map_warnings({"": case(before=before, offset=3.0, slope=3.0)}, method, "--known", how)
                self.assertEqual(len(texts), 1)
                self.assertTrue(texts[0].endswith(wanted), (method, before, how, texts))
            brought = cal._map_warnings({"": case(before="inconclusive", after="biased")}, method, "--known", "HOW")
            self.assertTrue(brought[0].endswith("before it: " + CommandLine.KNOWN + "HOW)" + CommandLine.UNDECIDED))
        mixed = {"a": case(slope=3.0), "b": case(before="inconclusive", slope=3.0)}
        self.assertIn(CommandLine.UNDECIDED, cal._map_warnings(mixed, "temperature", "--known")[0])
        self.assertNotIn("keep", advice(before="biased", offset=3.0)[0])
        self.assertTrue(advice(before="inconclusive", after="biased")[0].startswith("pair a/b: the log-odds are biased after the map"))
        self.assertEqual(advice(before="biased", after="biased"), [])
        self.assertEqual(advice(before="inconclusive", after="biased", change="better"), [])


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
        """code None: 0 or 3, for tests that do not look at the verdict."""
        r = subprocess.run([sys.executable, "-B", str(ASSET), "--fit", str(fit), "--eval", str(evaluation), "--status", "synthetic",
                            *([] if "--no-id-check" in options else ["--id-col", "id"]), *map(str, options)],
                           capture_output=True, text=True, timeout=120)
        self.assertIn(r.returncode, (0, 3) if code is None else (code,), r.stdout[-1500:] + r.stderr[-1500:])
        self.assertNotIn("Traceback", r.stderr)
        report = json.loads(r.stdout, parse_constant=lambda c: self.fail(f"non-strict JSON constant {c}"))
        self.assertEqual(report["status_label"], "synthetic")
        self.assertEqual(report["status"], {0: "ok", 1: "not-converged", 2: "rejected", 3: "incomplete"}[r.returncode])
        self.assertEqual("calibration" in report, r.returncode in (0, 3))
        if "calibration" in report:
            self.assertEqual("(verdict inconclusive" in r.stderr, report["verdict"] == "inconclusive")
            self.assertEqual(r.stderr.count("warning:"), len(report["bias_warnings"]) + len(report["map_warnings"]) + (report["verdict"] == "inconclusive"))
            after = report["log_odds"]["after"]
            verdicts = [t["verdict"] for t in ([after] if "verdict" in after else [*after.values(), *report["log_odds"].get("pairs", {}).get("after", {}).values()])]
            self.assertEqual(len(report["bias_warnings"]), verdicts.count("biased"))
            self.assertTrue(set(report["bias_warnings"]) <= set(report["calibration"]["warnings"]))
            for text in [*report["bias_warnings"], *report["map_warnings"]]:
                self.assertIn(text, r.stderr)
                self.assertIn(text, report["warnings"])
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
                                "--working-point", "tau/light=0.5", code=None)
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
        plain, named = self.run_tool(val, evaluation, code=None), self.run_tool(*names, code=None)
        self.assertEqual(plain["calibration"]["params"], named["calibration"]["params"])
        turned = self.run_tool(*names, "--method", "vector", "--classes", "tau,bottom,charm,light", code=None)
        straight = self.run_tool(*names, "--method", "vector", code=None)
        self.assertEqual(turned["calibration"]["classes"], CLASSES[::-1])
        np.testing.assert_allclose(turned["calibration"]["params"]["scale"], straight["calibration"]["params"]["scale"][::-1], atol=1e-6)
        self.assertNotIn("whole-number labels", " ".join(turned["warnings"]))
        self.assertIn("whole-number labels", " ".join(self.run_tool(val, evaluation, "--classes", "tau,bottom,charm,light", code=None)["warnings"]))

    def test_logits_equal_probabilities(self):
        """A constant added to all logits of an event changes no probability, so it must not change the map."""
        files, (p, y), (q, v) = self.samples(events=3_000)
        move = np.random.default_rng(32).normal(0, 3, (3_000, 1))
        logits = [self.class_file(n, np.log(s) + move, t, first=f) for n, s, t, f in (("a.csv", p, y, 0), ("b.csv", q, v, 3000))]
        first, second = self.run_tool(*files, "--method", "vector", code=None), self.run_tool(*logits, "--method", "vector", "--score-kind", "logit", code=None)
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
        out = self.run_tool(*parts, *change, code=None)
        self.assertEqual(checks.class_calibration_problems(out, CLASSES), [])
        self.assertEqual(out["calibration"]["method"], "vector")
        fitted = out["fit_details"]["fitted_temperature"]
        self.assertAlmostEqual(fitted, 2.0, delta=0.06)
        np.testing.assert_allclose(checks.apply_class_calibration(p, out["calibration"]),
                                   softmax((np.log(p) + np.log(ratio)) / fitted), atol=1e-9)
        self.assertNotIn("prior_shift", out)                            # inference.py would refuse or repeat it
        free, shifted = self.run_tool(*parts, "--method", "vector", code=None), self.run_tool(*parts, "--method", "vector", *change, code=None)
        for name in ("scale", "offset"):                                # the offsets absorb the change
            np.testing.assert_allclose(free["calibration"]["params"][name], shifted["calibration"]["params"][name], atol=1e-6)

    def test_signed_weights_reach_fit_and_metrics(self):
        rng = np.random.default_rng(34)
        w = np.where(rng.random(8_000) < 0.15, -1.0, 1.0) * np.where(np.arange(8_000) % 2, 0.3, 1.7)
        files, (p, y), (q, v) = self.samples(w=w)
        out = self.run_tool(*files, "--method", "vector", code=None)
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
        out = self.run_tool(*files, "--method", "vector", code=None)
        self.assertEqual((out["outcome_basis"]["basis"], out["calibration"]["outcome"]), ("log-odds", "improved"))
        self.assertEqual(out["calibration"]["validation"]["metric"], "log-loss")
        self.assertEqual([c["verdict_before"] for c in out["per_class"]][2], "biased")
        self.assertAlmostEqual(out["log_odds"]["before"]["rare"]["offset"], math.log(3), delta=0.1)
        self.assertEqual(out["per_class"][2]["verdict_after"], "compatible")
        self.assertAlmostEqual(out["log_odds"]["after"]["rare"]["p_value_limit"], 0.01 / 3)
        fixed = self.run_tool(*files, "--method", "temperature", code=None)           # one number cannot repair one class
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
        out = self.run_tool(files[0], self.class_file("three.csv", q[keep], v[keep], first=5000), code=3)
        self.assertEqual(out["per_class"][3]["verdict_after"], "inconclusive")
        self.assertIn("nothing is said", " ".join(out["calibration"]["warnings"]))
        self.assertEqual(out["outcome_basis"]["basis"], "log-odds")
        self.assertIn("class tau", out["inconclusive_tests"])
        self.assertEqual(out["verdict"], "inconclusive")

    def test_single_precision(self):
        """[C4]"""
        files, (p, y), (q, v) = self.samples(events=4_000)
        single = [self.class_file(n, s.astype(np.float32).astype(float), t, first=f) for n, s, t, f in (("a.csv", p, y, 0), ("b.csv", q, v, 4000))]
        first, second = self.run_tool(*files, "--method", "vector", code=None), self.run_tool(*single, "--method", "vector", code=None)
        np.testing.assert_allclose(first["calibration"]["params"]["scale"], second["calibration"]["params"]["scale"], atol=1e-4)

    def test_undecided_new_call_is_incomplete_and_complete_in_content(self):
        """[card, step 19] exit 3 with the map; the old call keeps exit 0 and warns; worse and biased are results."""
        few = self.rare_files(1e-3, 1.0, signals=60)
        old = self.run_tool(*few, "--method", "platt")
        self.assertEqual((old["verdict"], old["inconclusive_tests"]), ("inconclusive", ["signal against background"]))
        for option in (("--outcome-basis", "auto"), ("--output-semantics", "probability"), ("--group-col", "id")):
            undecided = self.run_tool(*few, "--method", "platt", *option, code=3)
            self.assertEqual((undecided["verdict"], undecided["calibration"]["params"]), ("inconclusive", old["calibration"]["params"]))
        common = self.rare_files(0.5, 1.0, signals=60)                  # the ECE decides, the test beside it is undecided
        self.assertNotEqual(self.run_tool(*common, "--method", "platt")["verdict"], "inconclusive")
        self.run_tool(*common, "--method", "platt", "--outcome-basis", "ece", code=3)
        good, bad = rare([45, 1], 1e-3), rare([45, 2], 1e-3, 3.0)
        files = self.binary_file("a.csv", *bad), self.binary_file("b.csv", *good, first=bad[0].size)
        out = self.run_tool(*files, "--method", "platt", "--output-semantics", "density-ratio")
        self.assertEqual((out["verdict"], out["calibration"]["outcome"]), ("worse", "worse"))

    def apart(self, separation, prior, seed=60):
        """Two files of calibrated log-odds for classes `separation` standard deviations apart, 10,000 events each."""
        for k, name in enumerate(("val.csv", "test.csv")):
            yield self.binary_file(name, *rare([seed, k], prior, separation=separation), first=k * 20_000)

    def test_fit_sample_that_does_not_determine_the_map(self):
        """[review 2, Q2-R2-1] a few heavy events carry the fit, however many events there are; converged is not right."""
        text = "the fit sample does not determine the map"
        for prior in (1e-3, 1e-5):
            files = list(self.apart(5, prior))
            for method in ("platt", "isotonic"):
                old = self.run_tool(*files, "--method", method)
                self.assertEqual(len([t for t in old["map_warnings"] if text in t and "keep the uncorrected scores" in t]), 1)
                self.assertIn(text, " ".join(old["calibration"]["warnings"]))
                self.assertLess(old["fit_sample_terms"]["signal against background"]["offset"], 25)
            self.run_tool(*files, "--method", "platt", "--output-semantics", "density-ratio", code=3)
        for separation, prior in ((1.2, 1e-3), (1.2, 0.5), (2, 1e-2), (2, 0.5), (3, 0.5)):
            files = list(self.apart(separation, prior))
            for method in ("platt", "isotonic", "temperature"):
                self.assertNotIn("the fit sample", " ".join(self.run_tool(*files, "--method", method)["map_warnings"]), (separation, prior, method))

    def test_temperature_is_asked_for_its_own_terms(self):
        """[review 2, Q2-R2-1] at separation 2 the offset lacks terms, the temperature does not."""
        out = self.run_tool(*self.apart(2, 1e-3), "--method", "temperature")
        terms = out["fit_sample_terms"]["signal against background"]
        self.assertTrue(terms["offset"] < 25 < terms["slope"], terms)
        self.assertEqual(out["map_warnings"], [])
        out = self.run_tool(*self.apart(6, 1e-2), "--method", "temperature")
        self.assertIn("may not determine the temperature", " ".join(out["map_warnings"]))
        self.assertIn("does not determine the map", " ".join(self.run_tool(*self.apart(6, 0.5), "--method", "platt")["map_warnings"]))   # slope only

    def test_bias_that_a_temperature_leaves(self):
        """[T8-3-M1] odds wrong by exp(0.4), which no temperature corrects: the ECE hardly changes, so the verdict is no-op-within-floor."""
        for classes in (2, 3):
            with self.subTest(classes=classes):
                files = []
                for k in range(2):
                    rng = np.random.default_rng([8, 3, k])
                    y = rng.integers(0, classes, 6000)
                    x = rng.normal(size=(6000, classes)) + 1.5 * np.eye(classes)[y]
                    z = 1.5 * x + 0.4 * np.eye(classes)[-1]     # right without the second term
                    if classes == 2:
                        files.append(self.binary_file(f"b{k}.csv", z[:, 1] - z[:, 0], y, first=k * 6000))
                    else:
                        files.append(self.class_file(f"c{k}.csv", np.exp(cal.log_softmax(z)), y, classes=CLASSES[:3], first=k * 6000))
                out = self.run_tool(*files, "--method", "temperature")
                self.assertEqual((out["verdict"], out["calibration"]["outcome"], out["outcome_basis"]["basis"]), ("no-op-within-floor",) * 2 + ("ece",))
                last = out["log_odds"]["after"] if classes == 2 else out["log_odds"]["after"][CLASSES[2]]
                self.assertAlmostEqual(last["offset"], 0.4, delta=0.15)
                size = f"the calibrated log-odds are biased (p = {last['p_value']:.2g}): offset {last['offset']:+.3g} +- "
                for texts in (out["warnings"], out["calibration"]["warnings"]):
                    self.assertEqual(sum(size in t and (classes == 2 or f"class {CLASSES[2]}" in t) for t in texts), 1, texts)

    def test_calibrated_scores_are_rarely_called_biased(self):
        """Rate 1% for exactly calibrated scores, without a fitted map. 200 samples: more than 7 has a probability of 0.1%."""
        found = {}
        for classes in (2, 3):
            found[classes] = 0
            for k in range(200):
                rng = np.random.default_rng([8, 4, classes, k])
                y = rng.integers(0, classes, 1500)
                z = 1.5 * (rng.normal(size=(1500, classes)) + 1.5 * np.eye(classes)[y])
                sides = [z[:, 1] - z[:, 0]] if classes == 2 else [cal.one_vs_rest_log_odds(cal.log_softmax(z), c) for c in range(3)]
                tests = {str(c): cal._log_odds_test((s, s), (s, s), (y == (1 if classes == 2 else c), np.ones(1500), None),
                                                    (y == (1 if classes == 2 else c), np.ones(1500), None), 15, 0.01 / len(sides))
                         for c, s in enumerate(sides)}
                found[classes] += bool(cal._warn_of_bias(tests, []))
        self.assertLessEqual(max(found.values()), 7, found)

    def test_map_that_brings_a_bias_in(self):
        """[review 2, Q2-R2-2] the fit file has other odds than the evaluation file, whose scores are calibrated."""
        for prior in (1e-3, 0.5):
            good, bad = rare([61, 1], prior), rare([61, 2], prior, 3.0)
            files = self.binary_file("a.csv", *bad), self.binary_file("b.csv", *good, first=bad[0].size)
            out = self.run_tool(*files, "--method", "platt")
            self.assertEqual(len(out["map_warnings"]), 1)
            self.assertIn("biased after the map and were not found to be before it: keep the uncorrected", out["map_warnings"][0])
            # with the ECE as basis the calibration block of an old call stays as it was
            self.assertEqual(out["map_warnings"][0] in out["calibration"]["warnings"], prior < 0.01)

    KNOWN = "keep the scores with the known prior change applied, without the fitted map ("
    UNDECIDED = "; the evaluation sample does not decide whether these scores are calibrated either"

    def test_scores_to_keep_with_and_without_a_prior_change(self):
        """[review 3, Q2-R3-1] the scores before the map have the known change applied; those in the file do not."""
        clean = list(self.apart(4, 1e-3))
        shifted = [self.binary_file(f"wrong{k}.csv", *rare([60, k], 1e-3, 3.0, separation=4), first=k * 20_000) for k in (0, 1)]
        for method in ("platt", "isotonic", "temperature"):
            plain = self.run_tool(*clean, "--method", method)
            known = self.run_tool(*shifted, "--method", method, "--prior-ratio-change", 1 / 3)
            for out, wanted, other in ((plain, ": keep the uncorrected scores" + self.UNDECIDED, "prior change"),
                                       (known, ": " + self.KNOWN + "hep_metrics.undo_prior_shift(p, r) with r = 0.3333333333333333, or add ln r", "uncorrected")):
                self.assertEqual(out["log_odds"]["before"]["verdict"], "inconclusive")
                self.assertIn("the fit sample", out["map_warnings"][0])
                for text in out["map_warnings"]:                        # a second one when the map brings a bias in
                    self.assertIn(wanted, text.replace(";", ":", 1) if "the fit sample" in text else text)
                    self.assertTrue(text.endswith(self.UNDECIDED))
                    self.assertNotIn(other, text)

    def test_the_way_described_gives_the_scores_before_the_map(self):
        """[review 3, Q2-R3-1] scores changed by hand as the message says, judged without the option."""
        spec = importlib.util.spec_from_file_location("hep_metrics", ASSET.with_name("hep_metrics.py"))
        metrics = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(metrics)
        samples = [rare([65, k], 1e-3, 3.0) for k in (0, 1)]
        def table(out, name=None):
            t = out["log_odds"]["before"]
            t = t if name is None else t[name]
            return t["verdict"], [t["offset"], t["offset_uncertainty"], *(v for r in t["bins"] for v in (r["bias"] or 0.0, r["uncertainty"] or 0.0))]
        def same(first, second):
            self.assertEqual(first[0], second[0])
            np.testing.assert_allclose(first[1], second[1], atol=1e-7)
        files = [self.binary_file(f"b{k}.csv", *s, first=k * 20_000) for k, s in enumerate(samples)]
        known = table(self.run_tool(*files, "--method", "platt", "--prior-ratio-change", 0.25))
        self.assertNotEqual(known[1][0], table(self.run_tool(*files, "--method", "platt"))[1][0])
        for kind in ("prob", "logit"):
            by_hand = []
            for k, (z, y, w) in enumerate(samples):
                score = metrics.undo_prior_shift(cal.sigmoid(z), 0.25) if kind == "prob" else z + math.log(0.25)
                by_hand.append(self.write(f"h{k}.csv", {"id": [f"e{k * 20_000 + i}" for i in range(y.size)], "label": list(y), "weight": list(w),
                                                        "score": list(score)}))
            same(known, table(self.run_tool(*by_hand, "--method", "platt", "--score-kind", kind)))
        files, _, _ = self.samples(VECTOR)
        options = ("--class-prior-change", "charm=3", "--class-prior-change", "tau=0.2")
        known = self.run_tool(*files, "--method", "vector", *options, code=None)
        ratio = np.array([1, 3, 1, 0.2])
        for kind in ("prob", "logit"):
            by_hand = []
            for k in (0, 1):
                p, y = scored(8_000, 30 + k, VECTOR)
                p = p * ratio / (p * ratio).sum(axis=1, keepdims=True) if kind == "prob" else np.log(p) + np.log(ratio)
                by_hand.append(self.class_file(f"h{k}.csv", p, y, first=k * 8_000))
            out = self.run_tool(*by_hand, "--method", "vector", "--score-kind", kind, code=None)
            for name in CLASSES:
                same(table(known, name), table(out, name))

    def test_undetermined_class_is_named(self):
        fraction = np.array([0.6, 0.399, 0.001])
        files = []
        for k, name in enumerate(("val.csv", "test.csv")):
            rng, y = np.random.default_rng([62, k]), np.arange(30_000) % 3
            p = softmax(1.8 * (rng.normal(size=(y.size, 3)) + 1.8 * np.eye(3)[y]) + np.log(fraction))
            files.append(self.class_file(name, p, y, fraction[y] / 1e4, ["a", "b", "rare"], first=k * y.size))
        out = self.run_tool(*files, "--method", "vector", code=None)
        self.assertTrue(any(t.startswith("class rare: the fit sample does not determine the map") for t in out["map_warnings"]))
        self.assertFalse(any(t.startswith("class a: the fit") for t in out["map_warnings"]), out["fit_sample_terms"])
        change = ("--class-prior-change", "rare=1")
        known = [t for t in self.run_tool(*files, "--method", "vector", *change, code=None)["map_warnings"] if t.startswith("class rare: the fit")]
        self.assertIn(self.KNOWN + "multiply every score_<class> by the ratio given for its class, 1 if none, and divide by the sum", known[0])
        # one temperature for all classes: the common ones determine it
        self.assertFalse(any("temperature:" in t for t in self.run_tool(*files, code=None)["map_warnings"]))

    def unequal(self, events=60_000):
        """Three classes, log-odds twice too sharp around the prior; one temperature then moves the rare class away."""
        fraction = np.array([0.6, 0.395, 0.005])
        for k, name in enumerate(("val.csv", "test.csv")):
            rng, y = np.random.default_rng([46, k]), np.arange(events) % 3
            p = softmax(2 * 1.5 * (rng.normal(size=(events, 3)) + 1.5 * np.eye(3)[y]) + np.log(fraction))
            yield self.class_file(name, p, y, fraction[y] * 3 / events, ["a", "b", "rare"], first=k * events)

    def test_class_that_gets_worse_decides(self):
        """[S6]"""
        files = list(self.unequal())
        for basis in ("log-odds", "ece"):
            out = self.run_tool(*files, "--outcome-basis", basis)
            block, change = out["calibration"], out["log_odds"]["change"]
            self.assertEqual((block["outcome"], out["worse_in"], out["verdict"]), ("worse", ["class rare"], "worse"))
            self.assertIn("class rare worse", " ".join(block["warnings"]))
            self.assertEqual(change["a"]["verdict"], "better")
            self.assertLess(block["validation"]["after"], block["validation"]["before"])       # the mean hides it
            self.assertGreater(out["log_odds"]["after"]["rare"]["offset"], out["log_odds"]["before"]["rare"]["offset"])

    def test_ratio_of_two_classes_is_tested(self):
        """[S6] every class is calibrated against the rest, p_a / p_b is wrong by factors of 2 to 4."""
        told = np.array([[.05, .05, .9], [.05, .2, .75], [.2, .05, .75], [.2, .2, .6]])
        true = np.array([[.08, .02, .9], [.02, .23, .75], [.17, .08, .75], [.23, .17, .6]])
        files = []
        for k, name in enumerate(("val.csv", "test.csv")):
            rng = np.random.default_rng([47, k])
            spread, group = np.exp(0.3 * rng.normal(size=(60_000, 2))), rng.integers(0, 4, 60_000)
            p, q = (np.c_[table[group][:, :2] * spread, np.zeros(60_000)] for table in (told, true))
            for v in (p, q):
                v[:, 2] = 1 - v.sum(axis=1)
            keep = np.minimum(p[:, 2], q[:, 2]) > 0.05
            files.append(self.class_file(name, p[keep], draw(q[keep], rng), classes=["a", "b", "c"], first=k * 60_000))
        out = self.run_tool(*files, "--method", "vector", "--output-semantics", "density-ratio")
        pairs = out["log_odds"]["pairs"]["after"]
        self.assertEqual(list(pairs), ["a/b", "a/c", "b/c"])
        self.assertEqual(pairs["a/b"]["verdict"], "biased")
        self.assertAlmostEqual(pairs["a/b"]["p_value_limit"], 0.01 / 3)
        self.assertEqual(out["calibration"]["outcome"], "biased")
        self.assertIn("pair a/b", " ".join(out["warnings"]))
        # by hand: the events of the two classes, ln(p_a / p_b) as log-odds
        with open(files[1], encoding="utf-8") as handle:
            rows = [r for r in csv.DictReader(handle) if r["label"] in "01"]
        z = np.array([math.log(float(r["score_a"]) / float(r["score_b"])) for r in rows])
        d, unc = cal.log_odds_offset(z, [r["label"] == "0" for r in rows])
        table = out["log_odds"]["pairs"]["before"]["a/b"]
        self.assertAlmostEqual(table["offset"], d, places=6)
        self.assertAlmostEqual(table["offset_uncertainty"], unc, places=6)
        self.assertNotIn("pairs", self.run_tool(*files, "--method", "vector", code=None)["log_odds"])

    def test_correlated_rows(self):
        """[S6] ten rows per object: repeated ids are noticed, named groups are used, shared and empty groups refused."""
        files, copies = [], []
        for k, name in enumerate(("val", "test")):
            z, y, w = rare([48, k], 0.5, signals=1000, backgrounds=1000)
            table = {"id": [f"{name}{i}" for i in range(y.size)], "label": y, "score": cal.sigmoid(z)}
            files.append(self.write(f"{name}.csv", table))
            rows = {n: np.repeat(v, 10) for n, v in table.items()}
            copies.append(self.write(f"{name}10.csv", {**rows, "object": rows["id"], "row": [f"{name}{i}" for i in range(10 * y.size)],
                                                       "same": ["x"] * (10 * y.size), "gaps": ["7", "", *rows["id"][2:-1], " "], "blank": ["", *rows["id"][1:]]}))
        options = ("--method", "platt")
        single, repeated = self.run_tool(*files, *options), self.run_tool(*copies, *options)
        self.assertIn("events are independent", single["log_odds"]["assumption"])
        self.assertIn("same id are one group", repeated["log_odds"]["assumption"])
        self.assertIn("18000 rows repeat the id", " ".join(repeated["warnings"]))
        named = self.run_tool(*copies, *options, "--no-id-check", "--group-col", "object", code=None)
        self.assertIn("'object'", named["log_odds"]["assumption"])
        for out in (repeated, named):
            self.assertAlmostEqual(out["log_odds"]["before"]["offset_uncertainty"], single["log_odds"]["before"]["offset_uncertainty"], places=6)
        self.assertIn("'gaps' is empty for 2 event(s), first event 2", self.run_tool(*copies, "--id-col", "gaps", code=2)["error"])
        self.assertIn("1 groups", self.run_tool(*copies, "--no-id-check", "--group-col", "same", code=2)["error"])
        self.assertIn("one group name per event", self.run_tool(*copies, "--no-id-check", "--group-col", "blank", code=2)["error"])
        self.assertIn("one group name per event", self.run_tool(*copies, "--no-id-check", "--group-col", "none", code=2)["error"])

    def test_groups_reach_the_working_points(self):
        rng = np.random.default_rng(49)
        p, y = np.repeat(softmax(rng.normal(size=(600, 3))), 10, axis=0), np.repeat(np.arange(600) % 3, 10)
        sample = np.log(p), y, np.ones(6000)
        single = tuple(v[::10] for v in sample)
        plain, grouped = (cal.ratio_working_point(sample, sample, 0, 1, 0.6, g) for g in (None, np.arange(6000) // 10))
        expected = cal.ratio_working_point(single, single, 0, 1, 0.6)
        name = "numerator_efficiency_uncertainty"
        self.assertAlmostEqual(grouped[name], expected[name], places=9)
        self.assertAlmostEqual(plain[name] * math.sqrt(10), expected[name], places=9)

    # ---- two classes

    def test_separated_samples_that_worked_before(self):
        """[S7] saturated and strongly separated scores: a diagnostic must not end the call."""
        for k, separation in enumerate((6, 12, 60)):
            for method in ("platt", "temperature", "isotonic"):
                files = []
                for part in (0, 1):
                    rng, y = np.random.default_rng([12, k, part]), np.repeat([0, 1], 1000)
                    z = rng.normal(size=2000) + separation * (y - 0.5)
                    files.append(self.binary_file(f"{part}.csv", z, y, first=part * 2000))
                self.run_tool(*files, "--method", method)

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
            self.assertEqual(validation["metric"], "ece" if prior == 0.5 else "log-loss")
            self.assertAlmostEqual(validation["after"], out["metrics"]["ece_after" if prior == 0.5 else "nll_after"])
            self.assertLess(validation["after"], validation["before"] - validation["floor"])
        # a prior correction in the wrong direction makes it a factor of 9, the right one repairs it before the fit
        out = self.run_tool(*files, "--prior-ratio-change", 3)
        self.assertAlmostEqual(out["log_odds"]["before"]["offset"], math.log(9), delta=0.12)
        out = self.run_tool(*files, "--prior-ratio-change", 1 / 3)
        self.assertEqual((out["log_odds"]["before"]["verdict"], out["calibration"]["outcome"]), ("compatible", "no-op-within-floor"))

    def test_basis_can_be_chosen(self):
        files = self.rare_files(0.5)
        for options, basis in ((("--output-semantics", "density-ratio"), "log-odds"), (("--outcome-basis", "log-odds"), "log-odds"),
                               (("--outcome-basis", "ece", "--output-semantics", "density-ratio"), "ece")):
            self.assertEqual(self.run_tool(*files, "--method", "platt", *options, code=None)["outcome_basis"]["basis"], basis)
        for prior, basis in ((0.0099, "log-odds"), (0.0101, "ece"), (0.995, "log-odds")):
            self.assertEqual(self.run_tool(*self.rare_files(prior), code=None)["outcome_basis"]["basis"], basis)

    def test_too_few_events(self):
        """[R4] five signal events, then sixty: too few to say anything, too few to call it calibrated."""
        out = self.run_tool(*self.rare_files(1e-3, 1.0, signals=5), "--method", "platt")
        self.assertEqual((out["log_odds"]["after"]["verdict"], out["calibration"]["outcome"]), ("inconclusive", "inconclusive"))
        self.assertIsNone(out["log_odds"]["after"]["offset"])
        self.assertIn("not decide whether the log-odds are calibrated (5 effective signal", " ".join(out["calibration"]["warnings"]))
        self.assertIsInstance(out["calibration"]["validation"]["after"], float)       # contracts/validate.py needs a number
        out = self.run_tool(*self.rare_files(1e-3, 1.0, signals=60), "--method", "platt")
        self.assertEqual((out["log_odds"]["after"]["verdict"], out["calibration"]["outcome"]), ("inconclusive", "inconclusive"))
        self.assertGreater(out["log_odds"]["after"]["detectable_offset"], math.log(1.25))
        self.assertIn("is found with 90 % probability above a factor of", " ".join(out["calibration"]["warnings"]))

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
        for statement in ("written, not shown to be right", "fixed class totals", "often really wrong", "keep the uncorrected scores", "empirical margin",
                          "keep the scores with the known prior change applied, without the fitted map", "No warning does not mean"):
            self.assertIn(statement, " ".join(now.split()))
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
