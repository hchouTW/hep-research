"""Lane B1: working points of train_bdt.py per bin, with uncertainties (assets/bdt_evaluation.py), and the selection objective.

Oracles: closed forms for shifted unit Gaussians; hep_metrics.efficiency_with_uncertainty and the binomial error for a given
cut; the spread over toys that repeat the choice; a row written twice under one event key is one event; efficiencies
recounted from scores.csv; the objective recomputed from the saved models. All data are SYNTHETIC."""
import contextlib
import csv
import importlib.util
import io
import itertools
import json
import math
import re
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path
from statistics import NormalDist

PLUGIN = Path(__file__).resolve().parents[3]
ML = PLUGIN / "skills" / "hep-ml"
sys.path[:0] = [str(PLUGIN), str(ML / "assets"), str(ML / "scripts")]
import bdt_evaluation  # noqa: E402
import bdt_inputs  # noqa: E402
import train_bdt  # noqa: E402
from fold_rules import is_validation  # noqa: E402

HAS_NUMPY = importlib.util.find_spec("numpy") is not None
HAS_XGB = HAS_NUMPY and importlib.util.find_spec("xgboost") is not None
HAS_SKLEARN = HAS_NUMPY and importlib.util.find_spec("sklearn") is not None
if HAS_NUMPY:
    import hep_metrics
    import numpy as np

WRITER, VALIDATOR = ML / "scripts" / "write_ml_artifact.py", PLUGIN / "contracts" / "validate.py"
UNIT = NormalDist()
CONFIG = {"features": ["f0", "f1"], "label": "label", "weight": "w", "event_number": "event", "folds": 3, "objective": "auc",
          "backend": "xgboost", "hyperparameters": {"max_depth": [3], "learning_rate": [0.3], "n_estimators": [25]},
          "working_point_efficiencies": [0.5, 0.8]}
OLD_FIELDS = ["target_signal_efficiency", "score_cut", "signal_efficiency", "background_efficiency", "computed_on"]
UNCERTAINTIES = ("signal_efficiency_uncertainty_fixed_cut", "background_efficiency_uncertainty_fixed_cut",
                 "background_efficiency_uncertainty_chosen_cut")
FIXED, CHOSEN = UNCERTAINTIES[1:]


def gaussians(rng, n, separation=1.0, negative=0.0, spread=0.0):
    """n signal and n background events whose score is a shifted unit Gaussian; weights of either sign."""
    label = np.repeat([1, 0], n)
    weight = np.where(rng.random(2 * n) < negative, -1.0, 1.0) * np.exp(spread * rng.normal(size=2 * n))
    return rng.normal(size=2 * n) + separation * label, label, weight


def point(score, label, weight, target=0.5, unit=None):
    return bdt_evaluation.working_points(np, score, label, weight, [target], unit)[0]


def background_there(separation, target):
    """Background efficiency of the cut with this signal efficiency, for unit Gaussians."""
    return 1 - UNIT.cdf(separation - UNIT.inv_cdf(target))


def table(rows=1800, seed=5, negative=0.1):
    """A feature that separates better at high energy; the energy is no feature."""
    rng = np.random.default_rng(seed)
    label, energy = np.arange(rows) % 2, rng.uniform(0, 100, rows)
    return {"event": np.arange(rows) + 50, "label": label, "energy": energy, "f0": rng.normal(label * (0.5 + energy / 50), 1.0),
            "f1": rng.normal(size=rows), "w": rng.uniform(0.5, 1.5, rows) * np.where(rng.random(rows) < negative, -1.0, 1.0)}


def train(folder, events, name="run", policy="abs-train-signed-eval", **config):
    folder, sample = Path(folder), events
    if isinstance(events, dict):
        sample = folder / f"{name}.npz"
        np.savez(sample, **events)
    (folder / f"{name}.json").write_text(json.dumps({**CONFIG, **config}), encoding="utf-8")
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = train_bdt.main(["--data", str(sample), "--config", str(folder / f"{name}.json"), "--negative-weights",
                               policy, "--status", "synthetic", "--out-dir", str(folder / name)])
    return code, json.loads(out.getvalue()), folder / name


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class GivenCut(unittest.TestCase):
    def test_the_old_fields_keep_their_place_and_value(self):
        score, label, weight = gaussians(np.random.default_rng(1), 500, negative=0.2)
        found = point(score, label, weight, 0.7)
        self.assertEqual(list(found)[:5], OLD_FIELDS)
        falling = np.argsort(-score[label == 1])
        reached = np.cumsum(weight[label == 1][falling]) / weight[label == 1].sum()
        self.assertEqual(found["score_cut"], score[label == 1][falling][np.searchsorted(reached, 0.7 - 1e-12)])
        for number, name in ((1, "signal_efficiency"), (0, "background_efficiency")):
            own = label == number
            self.assertAlmostEqual(found[name], weight[own & (score >= found["score_cut"])].sum() / weight[own].sum(), delta=1e-14)

    def test_the_uncertainty_for_a_given_cut_is_the_formula_of_hep_metrics(self):
        score, label, weight = gaussians(np.random.default_rng(2), 3000, negative=0.15, spread=0.7)
        found = point(score, label, weight, 0.7)
        for number, name in ((1, UNCERTAINTIES[0]), (0, FIXED)):
            own = label == number
            _, expected = hep_metrics.efficiency_with_uncertainty(score[own] >= found["score_cut"], weight[own])
            self.assertAlmostEqual(found[name] / expected, 1, delta=1e-10)

    def test_equal_weights_give_the_binomial_error_and_plain_counts(self):
        score, label, _ = gaussians(np.random.default_rng(3), 800)
        found = point(score, label, np.full(1600, 3e-7), 0.6)
        for name in ("signal", "background"):
            e = found[f"{name}_efficiency"]
            self.assertAlmostEqual(found[f"{name}_efficiency_uncertainty_fixed_cut"], math.sqrt(e * (1 - e) / 800), delta=1e-12)
            parts = found["entries"][name]
            self.assertEqual(parts["passing"]["rows"] + parts["failing"]["rows"], parts["all"]["rows"])
            for part in parts.values():
                self.assertAlmostEqual(part["n_eff"], part["rows"], delta=1e-6)
        self.assertAlmostEqual(found["background_rejection"], 1 / found["background_efficiency"], delta=1e-12)
        self.assertEqual((found["signal_efficiency_status"], found["statistics"], found["limitations"]), ("fixed-by-construction", "ok", []))

    def test_a_factor_on_all_weights_changes_no_number(self):
        score, label, weight = gaussians(np.random.default_rng(4), 900, negative=0.2)
        plain = point(score, label, weight)
        for factor in (1e-170, 1e170):
            other = point(score, label, weight * factor)
            for name in UNCERTAINTIES + ("signal_fraction_at_cut",):
                self.assertAlmostEqual(other[name] / plain[name], 1, delta=1e-9, msg=f"{name} {factor}")
            self.assertAlmostEqual(other["entries"]["background"]["passing"]["n_eff"] / plain["entries"]["background"]["passing"]["n_eff"], 1, delta=1e-9)


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class RepeatedChoice(unittest.TestCase):
    """Mean quoted uncertainty over the spread of its own kind, within 10%."""

    def ratios(self, make, separation, target, toys=500):
        """For a given cut, for a chosen cut with both formulas, and for the signal efficiency of the chosen cut."""
        rng, rows = np.random.default_rng(77), []
        true_cut = separation - UNIT.inv_cdf(target)
        for _ in range(toys):
            score, label, weight, unit = make(rng)
            found = point(score, label, weight, target, unit)
            own = label == 0
            there = weight[own & (score >= true_cut)].sum() / weight[own].sum()
            rows.append((found["background_efficiency"], found[FIXED], found[CHOSEN], there,
                         found["signal_efficiency"] - 1 + UNIT.cdf(found["score_cut"] - separation), found[UNCERTAINTIES[0]]))
        chosen, fixed_size, chosen_size, given, signal, signal_size = np.array(rows, dtype=float).T
        self.assertLess(abs(chosen.mean() - background_there(separation, target)), 0.25 * chosen.std())
        return {"given cut": fixed_size.mean() / given.std(), "chosen cut": chosen_size.mean() / chosen.std(),
                "chosen cut, formula for a given one": fixed_size.mean() / chosen.std(), "signal": signal_size.mean() / signal.std()}

    def check(self, ratios):
        for name in ("given cut", "chosen cut", "signal"):
            self.assertAlmostEqual(ratios[name], 1, delta=0.10, msg=f"{name}: {ratios}")

    def test_weights_of_either_sign(self):
        def make(rng):
            return *gaussians(rng, 900, 1.0, negative=0.2, spread=0.4), None
        ratios = self.ratios(make, 1.0, 0.8)
        self.check(ratios)
        self.assertLess(ratios["chosen cut, formula for a given one"], 0.80)

    def test_high_separation(self):
        def make(rng):
            return *gaussians(rng, 1500, 2.5, negative=0.05), None
        self.check(self.ratios(make, 2.5, 0.9))

    def test_three_rows_per_event(self):
        def make(rng):
            label, unit = np.repeat([1, 0], 900), np.repeat(np.arange(600), 3)
            weight = np.where(rng.random(600) < 0.1, -1.0, 1.0)[unit]
            score = (2 * rng.normal(size=600)[unit] + rng.normal(size=1800)) / math.sqrt(5)
            return score + label, label, weight, unit
        self.check(self.ratios(make, 1.0, 0.7))

    def test_signal_and_background_rows_in_one_event(self):
        """Each event has a true and a false candidate whose scores move together: a loose cut on one goes with the other."""
        def make(rng):
            unit = np.concatenate([np.arange(700)] * 2)
            label = np.repeat([1, 0], 700)
            score = (3 * rng.normal(size=700)[unit] + rng.normal(size=1400)) / math.sqrt(10)
            return score + label, label, np.ones(1400), unit
        self.check(self.ratios(make, 1.0, 0.7))


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class Events(unittest.TestCase):
    def test_a_row_written_twice_under_one_key_is_one_event(self):
        score, label, weight = gaussians(np.random.default_rng(5), 700, spread=0.4)
        once, twice = point(score, label, weight), point(*(np.tile(v, 2) for v in (score, label, weight)), unit=np.tile(np.arange(1400), 2))
        for name in UNCERTAINTIES:
            self.assertAlmostEqual(twice[name] / once[name], 1, delta=1e-9)
        for name in ("signal", "background"):
            for part, count in once["entries"][name].items():
                self.assertEqual(twice["entries"][name][part]["rows"], 2 * count["rows"])
                self.assertAlmostEqual(twice["entries"][name][part]["n_eff"] / count["n_eff"], 1, delta=1e-9)

    def test_events_that_all_pass_with_the_same_share(self):
        """A passing and a failing signal row in every event: the signal efficiency is 0.5 in every sample."""
        rng = np.random.default_rng(6)
        signal = np.concatenate([rng.uniform(1, 2, 200), rng.uniform(-1, 0, 200)])
        score, label = np.concatenate([signal, rng.normal(size=400)]), np.repeat([1, 0], 400)
        found = point(score, label, np.ones(800), 0.5, np.concatenate([np.tile(np.arange(200), 2), np.arange(200, 600)]))
        self.assertAlmostEqual(found[UNCERTAINTIES[0]], 0, delta=1e-12)
        self.assertAlmostEqual(found[CHOSEN], found[FIXED], delta=1e-6)

    @unittest.skipUnless(importlib.util.find_spec("scipy") is not None, "SciPy not installed")
    def test_the_same_share_for_any_number_of_rows(self):
        """One of k signal rows of every event passes: no sample moves the efficiency 1/k, so the error of a chosen cut is that of a given
        one, the binomial error of the background (SciPy). In binary arithmetic 1 - k (1/k) is not always summed to 0."""
        from scipy.stats import binom
        for k in range(2, 14):
            for spread in (0.0, 0.5):
                with self.subTest(rows=k, spread=spread):
                    rng = np.random.default_rng(k)
                    signal = np.concatenate([rng.uniform(1, 2, 300), rng.uniform(-1, 0, 300 * (k - 1))])
                    score, label = np.concatenate([signal, rng.normal(size=400)]), np.repeat([1, 0], [300 * k, 400])
                    weight = np.concatenate([np.tile(np.exp(spread * rng.normal(size=300)), k), np.ones(400)])
                    found = point(score, label, weight, 1 / k, np.concatenate([np.tile(np.arange(300), k), np.arange(300, 700)]))
                    self.assertEqual(found["limitations"], [])
                    self.assertAlmostEqual(found[CHOSEN], binom.std(400, found["background_efficiency"]) / 400, delta=1e-12)
                    self.assertEqual(found[UNCERTAINTIES[0]], 0)

    def test_one_event_with_another_share_counts(self):
        """300 events of three rows; in one of them two rows pass: the signal efficiency has the error sqrt(sum (n - 3 e)^2) / 900."""
        rng, passing = np.random.default_rng(3), np.zeros((300, 3), dtype=bool)
        passing[:, 0] = passing[0, 1] = True
        signal = np.where(passing, rng.uniform(1, 2, (300, 3)), rng.uniform(-1, 0, (300, 3))).ravel()
        score, label = np.concatenate([signal, rng.normal(size=400)]), np.repeat([1, 0], [900, 400])
        found = point(score, label, np.ones(1300), 301 / 900, np.concatenate([np.repeat(np.arange(300), 3), np.arange(300, 700)]))
        expected = math.sqrt(float(299 * (1 - Fraction(301, 300)) ** 2 + (2 - Fraction(301, 300)) ** 2)) / 900
        self.assertAlmostEqual(found[UNCERTAINTIES[0]] / expected, 1, delta=1e-9)

    def test_a_target_at_a_step_has_no_single_error(self):
        """Row weights that differ by 1e-10 put the efficiency of the passing group just above or below 1/3 at random, so a repeated choice
        takes the last row before the step or the first one behind it. The error is null, and the reason names the step."""
        cuts, silent = [], []
        for seed in range(40):
            rng = np.random.default_rng(seed)
            signal = np.concatenate([rng.uniform(1, 2, 300), rng.uniform(-1, 0, 600)])
            score, label = np.concatenate([signal, rng.normal(size=400)]), np.repeat([1, 0], [900, 400])
            weight = np.concatenate([1 + 1e-10 * rng.normal(size=900), np.ones(400)])
            found = point(score, label, weight, 1 / 3, np.concatenate([np.tile(np.arange(300), 3), np.arange(300, 700)]))
            cuts.append(found["score_cut"])
            if found[CHOSEN] is None:
                silent += found["limitations"]
        self.assertLess(min(cuts), 0)
        self.assertGreater(max(cuts), 1)
        self.assertGreater(len(silent), 20)
        self.assertTrue(all("the target lies at a step" in text for text in silent), silent)

    def test_equal_keys_get_one_number(self):
        self.assertIsNone(bdt_evaluation.event_units(np, ["5", "9", "7"]))
        self.assertEqual(bdt_evaluation.event_units(np, ["7", "9", "7", "8"]).tolist(), [0, 1, 0, 2])


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class SmallSamples(unittest.TestCase):
    def rare(self, passing):
        """200 signal rows with scores in (0, 1), 300 background rows, of which some are above the cut at 0.5."""
        signal = (np.arange(200) + 0.5) / 200
        background = np.concatenate([np.full(300 - passing, -1.0) - np.arange(300 - passing) / 1000, 2.0 + np.arange(passing)])
        return point(np.concatenate([signal, background]), np.repeat([1, 0], [200, 300]), np.ones(500), 0.5)

    def test_no_background_row_passes(self):
        found = self.rare(0)
        self.assertEqual((found["background_efficiency"], found["background_rejection"], found["statistics"]), (0.0, None, "statistics-limited"))
        self.assertEqual(found["entries"]["background"]["passing"], {"rows": 0, "n_eff": 0.0})
        self.assertIsNone(found[FIXED])
        self.assertIsNone(found[CHOSEN])
        self.assertIsNotNone(found[UNCERTAINTIES[0]])  # the signal has enough entries
        self.assertTrue(any("0 of 300" in text and "efficiency.py" in text for text in found["limitations"]), found["limitations"])

    def test_the_limit_is_ten_effective_entries(self):
        below, at = self.rare(9), self.rare(10)
        self.assertEqual((below["statistics"], below["background_rejection"], below[FIXED], below[CHOSEN]),
                         ("statistics-limited", 1 / (9 / 300), None, None))
        self.assertIn("background, passing: 9 effective entries (limit 10)", below["limitations"])
        self.assertEqual((at["statistics"], at["limitations"]), ("ok", []))
        self.assertGreater(at[FIXED], 0)

    def test_the_limit_holds_for_the_whole_class_too(self):
        """60 tied signal rows with +1 pass and 45 with -1 fail: enough in both parts, 15^2 / 105 = 2.1 effective entries in all."""
        score = np.concatenate([np.ones(60), -np.arange(1.0, 46.0), np.linspace(-1, 2, 100)])
        found = point(score, np.repeat([1, 0], [105, 100]), np.repeat([1.0, -1.0, 1.0], [60, 45, 100]), 0.5)
        entries = found["entries"]["signal"]
        self.assertEqual([round(entries[k]["n_eff"], 6) for k in ("passing", "failing", "all")], [60, 45, round(225 / 105, 6)])
        self.assertEqual((found["statistics"], found[UNCERTAINTIES[0]], found[CHOSEN]), ("statistics-limited", None, None))
        self.assertEqual(found["limitations"], ["signal, all: 2.14 effective entries (limit 10)"])

    def test_effective_and_not_raw_entries_decide(self):
        rng = np.random.default_rng(8)
        score, label, weight = gaussians(rng, 400)
        passing = np.flatnonzero((label == 0) & (score > 1))
        weight[passing[::2]] = -0.9
        found = point(score, label, weight, 0.5)
        self.assertGreater(found["entries"]["background"]["passing"]["rows"], 40)
        self.assertEqual(found["statistics"], "statistics-limited")
        self.assertIsNone(found[CHOSEN])

    def test_few_failing_signal_events(self):
        score, label, weight = gaussians(np.random.default_rng(9), 300)
        for target in (0.98, 1.0):
            found = point(score, label, weight, target)
            self.assertIsNone(found[UNCERTAINTIES[0]])
            self.assertIsNone(found[CHOSEN])
            self.assertGreater(found[FIXED], 0)  # a given cut needs the background alone
            self.assertTrue(any(text.startswith("signal, failing") for text in found["limitations"]))

    def test_a_negative_background_sum_above_the_cut_gives_no_rejection(self):
        score, label = np.concatenate([np.linspace(0, 1, 100)] * 2), np.repeat([1, 0], 100)
        weight = np.where((label == 0) & (score > 0.5), -0.5, 1.0)
        found = point(score, label, weight)
        self.assertLess(found["background_efficiency"], 0)
        self.assertIsNone(found["background_rejection"])


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class TiedScores(unittest.TestCase):
    def test_the_efficiency_reached_stands_beside_the_target(self):
        """Ten scores with a tenth of the signal each: a target of 0.45 gives 0.5."""
        score, label = np.concatenate([np.repeat(np.arange(10), 100)] * 2) / 10, np.repeat([1, 0], 1000)
        found = point(score, label, np.ones(2000), 0.45)
        self.assertAlmostEqual(found["signal_efficiency"], 0.5, delta=1e-12)
        self.assertAlmostEqual(found["signal_fraction_at_cut"], 0.1, delta=1e-12)
        self.assertAlmostEqual(found[UNCERTAINTIES[0]], math.sqrt(0.25 / 1000), delta=1e-12)
        self.assertGreater(found[FIXED], 0)
        self.assertIsNone(found[CHOSEN])  # every repeated choice gives this cut or its neighbor
        self.assertTrue(any(text.startswith("chosen cut: two repeated choices") for text in found["limitations"]))
        self.assertEqual(found["statistics"], "ok")

    def test_slope_and_jumps_of_the_repeated_choice(self):
        """A straight line has a slope and no jumps; a single step between 0.2 and 0.4 at the target has the variance 0.1^2."""
        line = bdt_evaluation._repeated_choice(np, lambda e: (e, 0.1 + 3 * (e - 0.5)), 0.5, 0.02)
        self.assertAlmostEqual(line["slope"], 3, delta=1e-9)
        self.assertAlmostEqual(line["jumps"], 0, delta=1e-12)
        self.assertAlmostEqual(line["same_cut"], 1 / bdt_evaluation.CHOICES, delta=1e-12)
        step = bdt_evaluation._repeated_choice(np, lambda e: (e > 0.5, np.where(e > 0.5, 0.4, 0.2)), 0.5, 0.02)
        self.assertAlmostEqual((step["slope"] * 0.02) ** 2 + step["jumps"], 0.2 ** 2 / 2, delta=3e-4)  # half of the choices are 0.2 away
        self.assertAlmostEqual(step["slope"] * 0.02, 0.1 * math.sqrt(2 / math.pi), delta=1e-3)  # half the step times E|z|
        self.assertAlmostEqual(step["same_cut"], 0.5, delta=1e-3)

    def test_the_written_formula(self):
        """The uncertainty of a chosen cut, computed here with plain sums over 101 repeated choices and over events."""
        rng = np.random.default_rng(42)
        away = np.array([UNIT.inv_cdf((i + 0.5) / 101) for i in range(101)])
        away /= math.sqrt((away ** 2).mean())
        for step in (0.0, 0.1):
            score, label, weight = gaussians(rng, 240, spread=0.5)
            score = np.floor(score / step + 0.5) * step if step else score
            unit = rng.integers(0, 300, 480)
            found = point(score, label, weight, 0.6, np.unique(unit, return_inverse=True)[1])
            share = {k: np.where(label == k, weight, 0.0) / weight[label == k].sum() for k in (0, 1)}

            def efficiency(k, cut):
                return share[k][score >= cut].sum()

            def variance(change):  # change: one column per case, one row per table row
                sums = np.zeros((300, change.shape[1]))
                np.add.at(sums, unit, change)
                return float((sums ** 2).sum(axis=0).mean())
            passed = score >= found["score_cut"]
            influence = {k: share[k] * (passed - efficiency(k, found["score_cut"])) for k in (0, 1)}
            sigma = math.sqrt(variance(influence[1][:, None]))
            self.assertAlmostEqual(sigma, found[UNCERTAINTIES[0]], delta=1e-12)
            choices = np.sort(score[label == 1])[::-1]
            cuts = np.array([next(c for c in choices if efficiency(1, c) >= 0.6 + sigma * a - 1e-12) for a in away])
            distance = np.array([efficiency(0, c) for c in cuts]) - efficiency(0, found["score_cut"])
            slope = (distance * away).mean() / sigma
            moved = (score[:, None] >= cuts).astype(float) - passed[:, None]
            rough = variance(share[0][:, None] * moved) + slope ** 2 * variance(share[1][:, None] * moved)
            kept = 1 - rough / (distance ** 2).mean()
            self.assertTrue(0.3 < kept < 0.97, kept)
            jumps = (distance ** 2).mean() - (slope * sigma) ** 2
            expected = variance((influence[0] - slope * math.sqrt(kept) * influence[1])[:, None]) + kept * jumps
            self.assertAlmostEqual(found[CHOSEN] / math.sqrt(expected), 1, delta=1e-9)

    def test_roughness_equals_the_sum_over_all_cuts(self):
        """The closed form against the plain sum over cuts and events, for one and for several rows per event."""
        rng = np.random.default_rng(41)
        score, weight, cuts = rng.normal(size=300).round(1), rng.normal(0.5, 1.0, 300), np.sort(rng.normal(0.3, 0.4, 11).round(1))
        cut = float(cuts[5])
        share = (score[:, None] >= cuts).mean(axis=1)
        for unit in (None, rng.integers(0, 90, 300)):
            events = np.arange(300) if unit is None else unit
            moved = weight[:, None] * ((score[:, None] >= cuts).astype(float) - (score >= cut)[:, None])
            sums = np.zeros((300, 11))
            np.add.at(sums, events, moved)
            expected = float((sums ** 2).mean(axis=1).sum()) / weight.sum() ** 2
            self.assertAlmostEqual(bdt_evaluation._roughness(np, unit, weight, score >= cut, share) / expected, 1, delta=1e-9)

    def test_small_steps_keep_the_spread(self):
        rng, rows = np.random.default_rng(12), []
        for _ in range(500):
            score, label, weight = gaussians(rng, 150)
            found = point(np.floor(score / 0.1 + 0.5) * 0.1, label, weight, 0.6)
            rows.append((found["background_efficiency"], found[CHOSEN]))
        value, size = np.array([row for row in rows if row[1] is not None]).T
        self.assertGreater(len(value), 300)
        self.assertAlmostEqual(size.mean() / value.std(), 1, delta=0.10)


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class Bins(unittest.TestCase):
    def sample(self, n=20000):
        rng = np.random.default_rng(21)
        parts = [gaussians(rng, n, d) for d in (1.0, 2.5)]
        return *(np.concatenate(v) for v in zip(*parts)), np.repeat([5.0, 15.0], 2 * n)

    def test_two_bins_with_known_separation(self):
        score, label, weight, energy = self.sample()
        block = bdt_evaluation.working_points_per_bin(np, score, label, weight, [0.5, 0.9], energy, [0, 10, 20])
        for one, separation in zip(block["bins"], (1.0, 2.5)):
            for found, target in zip(one["working_points"], (0.5, 0.9)):
                self.assertLess(abs(found["background_efficiency"] - background_there(separation, target)), 3 * found[CHOSEN])
                self.assertLess(abs(1 - UNIT.cdf(found["score_cut"] - separation) - target), 3 * found[UNCERTAINTIES[0]])
        together = point(score, label, weight, 0.5)
        for low in (5.0, 15.0):
            own = (energy == low) & (label == 1)
            reached, sigma = hep_metrics.efficiency_with_uncertainty(score[own] >= together["score_cut"])
            self.assertGreater(abs(reached - 0.5), 10 * sigma)

    def test_each_bin_equals_a_call_on_its_rows(self):
        rng = np.random.default_rng(22)
        score, label, weight = gaussians(rng, 1500, negative=0.1)
        value, unit = rng.uniform(0, 3, 3000), rng.integers(0, 1200, 3000)
        block = bdt_evaluation.working_points_per_bin(np, score, label, weight, [0.6], value, [0, 1, 3], unit)
        for one, own in zip(block["bins"], (value < 1, value >= 1)):
            here = np.unique(unit[own], return_inverse=True)[1]
            self.assertEqual(one["working_points"][0], point(score[own], label[own], weight[own], 0.6, here))
            self.assertEqual(one["signal"]["rows"], int((own & (label == 1)).sum()))
            self.assertAlmostEqual(one["background"]["weight_sum"], weight[own & (label == 0)].sum(), delta=1e-9)

    def test_edges_and_rows_outside(self):
        value = np.array([-1.0, 0.0, 9.9, 10.0, 20.0, 20.1, math.nan, math.inf])
        label = np.array([1, 1, 0, 1, 0, 0, 1, 0])
        block = bdt_evaluation.working_points_per_bin(np, np.arange(8.0), label, np.ones(8), [0.5], value, [0, 10, 20])
        self.assertEqual([(b["signal"]["rows"], b["background"]["rows"]) for b in block["bins"]], [(1, 1), (1, 1)])
        self.assertEqual(block["rows_outside"], {"signal": 2, "background": 2, "without_finite_value": 2})

    def test_single_precision_values_at_an_edge(self):
        """0.7 in single precision is below 0.7, and 0.1 is above 0.1; both belong to the bin of the decimal number."""
        single = np.array([0.1, 0.3, 0.7, 0.9], dtype=np.float32).astype(float)
        self.assertTrue(single[2] < 0.7 and single[0] > 0.1)

        def rows(value, edges):
            value = np.tile(value, 2)
            block = bdt_evaluation.working_points_per_bin(np, np.arange(float(len(value))), np.repeat([1, 0], len(value) // 2), np.ones(len(value)),
                                                          [0.5], value, edges)
            self.assertEqual([(b["low"], b["high"]) for b in block["bins"]], list(zip(edges[:-1], edges[1:])))
            return [b["signal"]["rows"] for b in block["bins"]]
        self.assertEqual(rows(single, [0.1, 0.3, 0.7, 0.9]), [1, 1, 2])
        self.assertEqual(rows(single, [0.0, 0.1]), [1])
        double = np.append(single, 0.2)  # one value that single precision cannot hold: nothing is rounded
        self.assertEqual(rows(double, [0.1, 0.3, 0.7, 0.9]), [2, 2, 1])
        self.assertEqual(rows(np.array([16777216.0, 16777218.0]), [16777215, 16777217, 16777219]), [1, 1])
        runs = np.arange(8388606.0, 8388614.0)  # from 2^23 on single precision has no halves: 8388608.5 would be 8388608
        self.assertEqual(rows(runs, [8388606.5, 8388608.5, 8388610.5, 8388612.5]), [2, 2, 2])
        self.assertEqual(rows(np.append(runs, np.nan), [8388606.5, 8388610.5, 8388612.5]), [4, 2])
        with self.assertRaisesRegex(train_bdt.InputError, "equal in single precision"):
            rows(single, [0.1, 0.1 + 1e-12, 0.9])

    def test_a_bin_whose_weights_cancel_up_to_rounding(self):
        weight = np.concatenate([np.ones(30), np.tile([0.1, 0.2, -0.3], 10)])
        self.assertNotEqual(weight[30:].sum(), 0)
        one, = bdt_evaluation.working_points_per_bin(np, np.arange(60.0), np.repeat([1, 0], 30), weight, [0.5], np.ones(60), [0, 2])["bins"]
        self.assertIsNone(one["working_points"][0]["background_efficiency"])
        self.assertIn("background", one["working_points"][0]["limitations"][0])

    def test_a_bin_without_a_usable_class_has_no_number(self):
        score, label, weight = gaussians(np.random.default_rng(23), 100)
        value = np.where(label == 1, 0.5, 1.5)
        value[-50:] = 0.5
        value[:50], weight[:50] = 2.5, -1.0
        value[100:120] = 2.5
        block = bdt_evaluation.working_points_per_bin(np, score, label, weight, [0.5, 0.9], value, [0, 1, 2, 3, 4])
        usable, no_signal, negative, empty = block["bins"]
        self.assertIsNotNone(usable["working_points"][0]["score_cut"])
        for one, text in ((no_signal, "(0 rows)"), (negative, "(50 rows)"), (empty, "(0 rows)")):
            self.assertEqual([found["target_signal_efficiency"] for found in one["working_points"]], [0.5, 0.9])
            for found in one["working_points"]:
                self.assertEqual(set(found), set(usable["working_points"][0]))
                self.assertTrue(all(found[k] is None for k in ("score_cut", "signal_efficiency", "background_efficiency", "background_rejection", *UNCERTAINTIES)))
                self.assertEqual(found["statistics"], "statistics-limited")
                self.assertIn(text, found["limitations"][0])
        json.dumps(block, allow_nan=False)


class Configuration(unittest.TestCase):
    def test_faults_are_named(self):
        good = {"column": "energy", "edges": [0, 1, 2]}
        base = {"task": "classification", "working_point_efficiencies": [0.5]}
        bdt_evaluation.check_config({**base, "working_point_bins": good})
        bdt_evaluation.check_config({**base, "working_point_bins": None})
        for bins, text in ((["energy"], "object"), ({"column": "energy"}, "object"), ({**good, "unit": "GeV"}, "object"),
                           ({**good, "column": 3}, "name"), ({**good, "column": ""}, "name"), ({**good, "edges": [1]}, "at least two"),
                           ({**good, "edges": "01"}, "at least two"), ({**good, "edges": [0, "1"]}, "finite"), ({**good, "edges": [False, True]}, "finite"),
                           ({**good, "edges": [0, math.inf]}, "finite"), ({**good, "edges": [0, math.nan, 1]}, "finite"),
                           ({**good, "edges": [0, 10 ** 400]}, "finite"), ({**good, "edges": [0, 2, 1]}, "increase"),
                           ({**good, "edges": [0, 1, 1]}, "increase"), ({**good, "edges": [2 ** 53, 2 ** 53 + 1]}, "increase")):
            with self.subTest(bins=str(bins)[:60]), self.assertRaisesRegex(train_bdt.InputError, text):
                bdt_evaluation.check_config({**base, "working_point_bins": bins})
        for sentinel in ("none", math.nan, None, [1]):
            with self.assertRaisesRegex(train_bdt.InputError, "missing_values of the bin column"):
                bdt_evaluation.check_config({**base, "working_point_bins": good, "missing_values": {"energy": sentinel}})
        with self.assertRaisesRegex(train_bdt.InputError, "classifier"):
            bdt_evaluation.check_config({"task": "regression", "working_point_efficiencies": [], "working_point_bins": good})
        with self.assertRaisesRegex(train_bdt.InputError, "working_point_efficiencies"):
            bdt_evaluation.check_config({**base, "working_point_efficiencies": [], "working_point_bins": good})

    def test_the_bin_column_is_read(self):
        cfg = {"mass_column": "mass", "working_point_bins": {"column": "energy", "edges": [0, 1]}}
        self.assertEqual(bdt_evaluation.needed_columns(cfg), ["mass", "energy"])
        self.assertEqual(bdt_evaluation.needed_columns({"mass_column": "mass"}), ["mass"])


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class CancelledWeights(unittest.TestCase):
    def check(self, weight):
        """12 rows, signal and background by turns, in two folds of six; returns the metrics and the warnings."""
        state = {"np": np, "y": np.tile([1, 0], 6), "w": np.array(weight), "fold": np.repeat([0, 1], 6), "warnings": []}
        metrics = {"auc_weighted": 0.5, "auc_weighted_per_fold": [0.6, 0.7]}
        bdt_evaluation._check_weight_sums(state, metrics)
        return metrics, state["warnings"]

    def test_exactly_0_in_one_fold_ends_the_run(self):
        with self.assertRaisesRegex(train_bdt.InputError, "of a class of fold 1 sum to 0"):
            self.check([1.0] * 6 + [1, 1, 1, 1, 1, -2])

    def test_rounding_in_one_fold(self):
        metrics, warnings = self.check([1.0] * 6 + [1, 0.1, 1, 0.2, 1, -0.3])
        self.assertEqual(metrics, {"auc_weighted": 0.5, "auc_weighted_per_fold": [0.6, None]})
        self.assertEqual(warnings, ["the physical weights of the background of fold 1 cancel up to rounding: the AUC of fold 1 is null"])

    def test_rounding_in_the_whole_sample(self):
        metrics, warnings = self.check([1, 0.1, 1, 0.2, 1, 0.1, 1, -0.3, 1, -0.2, 1, 0.1])
        self.assertEqual(metrics, {"auc_weighted": None, "auc_weighted_per_fold": [0.6, 0.7]})
        self.assertEqual(len(warnings), 1)
        self.assertIn("working points have no meaning", warnings[0])

    def test_a_small_net_weight_is_no_rounding(self):
        metrics, warnings = self.check([1, 1, 1, 1e-9, 1, -1] * 2)
        self.assertEqual((metrics["auc_weighted"], warnings), (0.5, []))


class Program:
    """The whole program in this process; mixed into one TestCase per backend."""

    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.folder = Path(top.name)

    def run_program(self, events, name="run", **config):
        return train(self.folder, events, name, backend=self.backend, **config)

    def test_bins_end_to_end(self):
        events = table()
        events["energy"][:3] = [-5.0, math.nan, 100.5]
        code, out, folder = self.run_program(events, working_point_bins={"column": "energy", "edges": [0, 40, 100]})
        self.assertEqual(code, 0, out)
        block = out["working_points_per_bin"]
        self.assertEqual(json.loads((folder / "run_summary.json").read_text())["working_points_per_bin"], block)
        self.assertEqual((block["column"], block["edges"]), ("energy", [0.0, 40.0, 100.0]))
        self.assertEqual(block["rows_outside"], {"signal": 1, "background": 2, "without_finite_value": 1})
        self.assertTrue(any("3 rows are in no bin" in text for text in out["warnings"]), out["warnings"])
        with open(folder / "scores.csv", newline="", encoding="utf-8") as handle:
            rows = [(float(r["score"]), int(r["label"]), float(r["weight"])) for r in csv.DictReader(handle)]
        score, label, weight = (np.array(v) for v in zip(*rows))
        energy = events["energy"]
        for one, own in zip(block["bins"], ((energy >= 0) & (energy < 40), (energy >= 40) & (energy <= 100))):
            for found in one["working_points"]:
                for number, name in ((1, "signal"), (0, "background")):
                    rows = own & (label == number)
                    passed = rows & (score >= found["score_cut"])
                    self.assertAlmostEqual(found[f"{name}_efficiency"], weight[passed].sum() / weight[rows].sum(), delta=1e-12)
                    self.assertEqual(found["entries"][name]["passing"]["rows"], int(passed.sum()))
                self.assertGreater(found["signal_efficiency"], found["target_signal_efficiency"] - 1e-9)
        low, high = (one["working_points"][1]["background_efficiency"] for one in block["bins"])
        self.assertGreater(low, high + 0.1)

    def test_without_bins_only_the_declared_fields_are_new(self):
        _, out, folder = self.run_program(table())
        self.assertNotIn("working_points_per_bin", out)
        self.assertNotIn("working_points_per_bin", json.loads((folder / "run_summary.json").read_text()))
        self.assertNotIn("working_point_bins", out["defaults_used"])
        self.assertEqual(set(out["working_point_definition"]) & set(UNCERTAINTIES), set(UNCERTAINTIES))
        self.assertFalse([text for text in out["warnings"] if "working point" in text])
        _, plain, _ = self.run_program(table(), "plain", working_point_efficiencies=[])
        self.assertEqual(plain["working_points"], [])
        self.assertNotIn("working_point_definition", plain)

    def test_a_sentinel_of_the_bin_column_is_a_missing_value(self):
        events = table(900)
        events["energy"] = events["energy"].astype(np.float32)
        events["energy"][:7] = -999.9
        code, out, _ = self.run_program(events, missing_values={"energy": -999.9},
                                        working_point_bins={"column": "energy", "edges": [-1000, 50, 101]})
        self.assertEqual((code, out["working_points_per_bin"]["rows_outside"]["without_finite_value"]), (0, 7))
        code, out, _ = self.run_program(events, "undeclared", working_point_bins={"column": "energy", "edges": [-1000, 50, 101]})
        self.assertEqual((code, out["working_points_per_bin"]["rows_outside"]["without_finite_value"]), (0, 0))

    def test_rows_of_one_event_count_once(self):
        events = {k: np.tile(v, 2) for k, v in table(900).items()}
        _, out, _ = self.run_program(events)
        for found in out["working_points"]:
            for name in ("signal", "background"):
                self.assertLess(found["entries"][name]["all"]["n_eff"], found["entries"][name]["all"]["rows"] / 2)

    def test_the_unit_is_the_event_also_when_folds_follow_periods(self):
        events = {**table(900), "id": np.arange(900), "period": np.array([f"P{i % 12:02d}" for i in range(900)]), "w": np.ones(900)}
        fold = {f"P{i:02d}": i % 3 for i in range(12)}
        manifest = {f"fold{k}": [str(i) for i, p in enumerate(events["period"]) if fold[p] == k] for k in range(3)}
        manifest["groups"] = {str(i): p for i, p in enumerate(events["period"].tolist())}
        path = self.folder / "folds.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        events["label"] = np.arange(900) // 12 % 2
        code, out, _ = self.run_program(events, id="id", fold_manifest=str(path), fold_group_columns=["period"])
        self.assertEqual((code, out["folds"]["method"]), (0, "manifest"), out.get("error"))
        for found in out["working_points"]:
            for count in found["entries"]["background"].values():
                self.assertAlmostEqual(count["n_eff"], count["rows"], delta=1e-6)  # 12 periods would be at most 12 entries

    def test_few_events_in_a_bin_and_tied_scores_give_a_warning(self):
        hyperparameters = {"max_depth": [1], "learning_rate": [0.3], "n_estimators": [2]}
        code, out, _ = self.run_program(table(negative=0.0), hyperparameters=hyperparameters,
                                        working_point_bins={"column": "energy", "edges": [0, 1, 100]})
        self.assertEqual(code, 0)
        text = " ".join(out["warnings"])
        self.assertIn("too few effective entries (limitations) in [0, 1] at 0.5", text)
        self.assertIn("above its target", text)

    def test_weights_that_cancel_up_to_rounding(self):
        events = table(900, negative=0.0)
        background = np.flatnonzero(events["label"] == 0)
        events["w"][background] = np.resize([0.1, 0.2, -0.3], len(background))
        self.assertEqual(len(background) % 3, 0)
        code, out, _ = self.run_program(events)
        self.assertEqual(code, 0, out)
        self.assertIsNone(out["metrics"]["test"]["auc_weighted"])
        self.assertTrue(any("the background cancel up to rounding" in text for text in out["warnings"]), out["warnings"])

    def test_bad_input_ends_with_a_message(self):
        bins = {"column": "energy", "edges": [0, 1]}
        named = {**table(300), "energy": np.array(["high"] * 300)}
        cancel = table(300, negative=0.0)
        cancel["w"] = np.where(cancel["label"] == 1, 1.0, np.where(np.arange(300) % 4 == 0, 1.0, -1.0))
        for events, config, text in ((table(300), {"working_point_bins": {"column": "momentum", "edges": [0, 1]}}, "momentum"),
                                     (table(300), {"working_point_bins": {"column": "energy", "edges": [1, 0]}}, "increase"),
                                     (named, {"working_point_bins": bins}, "not numeric"),
                                     (cancel, {}, "sum to 0")):
            with self.subTest(text=text):
                code, out, folder = self.run_program(events, **config)
                self.assertEqual((code, out["status"]), (2, "rejected"))
                self.assertIn(text, out["error"])
                self.assertFalse((folder / "run_summary.json").exists())


@unittest.skipUnless(HAS_XGB, "xgboost not installed")
class XgboostProgram(Program, unittest.TestCase):
    backend = "xgboost"

    def test_the_selection_objective_keeps_the_signed_weights(self):
        """The objective of the run, recomputed from its models with the physics weights; with |w| it is another number."""
        import xgboost
        events = table(3000, negative=0.3)
        code, out, folder = self.run_program(events, validation_fraction=0.3, working_point_efficiencies=[])
        self.assertEqual(code, 0)
        validation = np.array([is_validation(str(e), 0.3) for e in events["event"].tolist()])
        fold = events["event"] % 3
        matrix = xgboost.DMatrix(np.column_stack([events["f0"], events["f1"]]), feature_names=["f0", "f1"])
        values = {}
        for name, weight in (("signed", events["w"]), ("absolute", np.abs(events["w"]))):
            aucs = []
            for k in range(3):
                score = xgboost.Booster(model_file=str(folder / f"model_fold{k}.json")).predict(matrix)
                rows = validation & (fold != k)
                aucs.append(hep_metrics.weighted_auc(score[rows], events["label"][rows], weight[rows]))
            values[name] = float(np.mean(aucs))
        self.assertAlmostEqual(out["hyperparameters"]["mean_objective"], values["signed"], delta=1e-6)
        self.assertGreater(abs(values["signed"] - values["absolute"]), 1e-3)

    def test_the_objective_ignores_the_training_weights(self):
        rng = np.random.default_rng(31)
        score, label, weight = gaussians(rng, 300, negative=0.3)
        every = np.ones(600, dtype=bool)
        state = {"np": np, "cfg": {"objective": "auc", "asimov_scale": 1.0}, "y": label, "w": weight, "regression": False,
                 "fold": np.zeros(600), "validation_rows": [every], "used_in_training": every, "fold_weights": [np.abs(weight)]}
        for objective in ("auc", "asimov"):
            state["cfg"]["objective"] = objective
            expected = (bdt_evaluation.weighted_auc(np, score, label, weight) if objective == "auc"
                        else bdt_evaluation.best_asimov(np, score, label, weight, 1.0))
            self.assertEqual(bdt_evaluation.validation_objective(state, 0, score), expected)

    def test_the_run_becomes_a_valid_artifact(self):
        code, _, folder = self.run_program(table(), working_point_bins={"column": "energy", "edges": [0, 50, 100]})
        self.assertEqual(code, 0)
        artifact = self.folder / "artifact" / "bdt.json"
        artifact.parent.mkdir()
        for command in ([WRITER, "--run-summary", folder / "run_summary.json", "--out", artifact, "--status", "synthetic"], [VALIDATOR, artifact.parent]):
            done = subprocess.run([sys.executable, "-B", *map(str, command)], capture_output=True, text=True, timeout=600, cwd=self.folder)
            self.assertEqual(done.returncode, 0, done.stdout[-1500:] + done.stderr[-1500:])


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class RegressionWithNegativeWeights(unittest.TestCase):
    """A regression is evaluated with the signed weights; the run says when |w|, which most trainings use, gives another mean bias."""

    def sample(self, rng, rows=2000, shift=0.0, copies=1):
        """residual, weight, unit: 20% negative weights whose events have a mean residual that is higher by shift; every event copies times."""
        negative = rng.random(rows) < 0.2
        residual = rng.normal(size=rows) + shift * negative
        weight = np.where(negative, -1.0, 1.0) * rng.uniform(0.5, 1.5, rows)
        return np.repeat(residual, copies), np.repeat(weight, copies), np.repeat(np.arange(rows), copies) if copies > 1 else None

    def difference(self, residual, weight):
        return (weight * residual).sum() / weight.sum() - (np.abs(weight) * residual).sum() / np.abs(weight).sum()

    def test_both_values_and_the_error_of_their_difference(self):
        """The values against explicit sums; the error against the spread of the difference over 400 samples, also for rows of one event."""
        for copies in (1, 3):
            rng = np.random.default_rng(copies)
            spread = np.std([self.difference(*self.sample(rng, 1000, 1.0)[:2]) for _ in range(400)], ddof=1)
            residual, weight, unit = self.sample(rng, 1000, 1.0, copies)
            text = bdt_evaluation.signed_bias_warning(np, residual, weight, unit)
            signed, absolute, difference, error = (float(v.rstrip("):;.")) for v in re.findall(r"[-+]?\d+\.?\d*(?:e-?\d+)?(?= \(mean_bias|"
                                                   r" with \|| \+- |\. All)", text))
            self.assertAlmostEqual(absolute, np.average(residual, weights=np.abs(weight)), delta=1e-3)
            self.assertAlmostEqual(signed, (weight * residual).sum() / weight.sum(), delta=1e-3)
            self.assertAlmostEqual(difference, self.difference(residual, weight), delta=1e-3)
            self.assertAlmostEqual(error / spread, 1, delta=0.15)
            self.assertEqual(text, bdt_evaluation.signed_bias_warning(np, residual, 1e-200 * weight, unit))

    def test_a_difference_within_the_noise_is_not_named(self):
        """600 samples without a difference: the rate of a two-sided cut at 3 standard deviations is 0.27%."""
        rng = np.random.default_rng(8)
        named = sum(bdt_evaluation.signed_bias_warning(np, *self.sample(rng, 1000)) is not None for _ in range(600))
        self.assertLessEqual(named, 8)
        residual, weight, _ = self.sample(rng, shift=5.0)
        self.assertIsNone(bdt_evaluation.signed_bias_warning(np, residual, np.abs(weight)))
        self.assertIsNone(bdt_evaluation.signed_bias_warning(np, np.full(2000, 0.3), weight))  # the same residual everywhere

    def test_weights_without_a_positive_sum(self):
        text = bdt_evaluation.signed_bias_warning(np, np.array([1.0, 2.0]), np.array([1.0, -1.0]))
        self.assertIn("no positive sum", text)
        self.assertIn("+1.5", text)
        self.assertIsNone(bdt_evaluation.signed_mean_bias(np, np.array([1.0, 2.0]), np.array([1.0, -1.0])))

    def test_few_negative_events_are_not_named(self):
        """The limit that page and help state: 10 negative events among 50, whose residuals lie 20 widths away, give no warning. The value with the
        signed weights shows the difference. With 40 among 200 the warning comes."""
        for rows, named in ((50, False), (200, True)):
            residual = np.random.default_rng(4).normal(size=rows)
            weight = np.where(np.arange(rows) % 5, 1.0, -1.0)
            residual[weight < 0] += 20
            self.assertEqual(bdt_evaluation.signed_bias_warning(np, residual, weight) is not None, named)
            self.assertAlmostEqual(bdt_evaluation.signed_mean_bias(np, residual, weight), sum(weight * residual) / sum(weight), delta=1e-9)

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_the_run_says_which_weights_it_used(self):
        """The target of the events with negative weights is shifted, which no feature shows; the numbers of the run are those with signed weights."""
        rng = np.random.default_rng(12)
        with tempfile.TemporaryDirectory() as folder:
            for shift in (0.0, 2.0):
                x, negative = rng.uniform(0, 4, 1500), rng.random(1500) < 0.2
                events = {"event": np.arange(1500), "f0": x, "f1": rng.normal(size=1500), "w": np.where(negative, -1.0, 1.0),
                          "energy": 2 * x + rng.normal(0, 0.1, 1500) + shift * negative}
                code, out, run = train(folder, events, f"shift{shift:g}", label="energy", task="regression", objective="rmse", working_point_efficiencies=[])
                self.assertEqual(code, 0, out)
                with open(run / "scores.csv", newline="") as handle:
                    score = np.array([float(row["prediction"]) for row in csv.DictReader(handle)])
                residual = score - events["energy"]
                reported, signed = out["metrics"]["test"], np.average(residual, weights=events["w"])
                self.assertAlmostEqual(reported["mean_bias"], signed, delta=1e-5)
                square = np.average(residual ** 2, weights=events["w"])
                self.assertEqual(reported["rmse"] is None, bool(square < 0))
                if square >= 0:
                    self.assertAlmostEqual(reported["rmse"], math.sqrt(square), delta=1e-5)
                self.assertEqual(reported["mean_bias"], reported["mean_bias_signed_weights"])
                self.assertFalse([w for w in out["warnings"] if "the classifier learns" in w])
                self.assertEqual(len([w for w in out["warnings"] if "the regression learns" in w and w.endswith("evaluation uses the signed weights")]), 1)
                summary = json.loads((run / "run_summary.json").read_text())
                self.assertEqual(summary["weights"]["evaluation"]["weights"], "signed physical weights")
                self.assertIn("signed physical weights", reported["evaluated_on"])
                named = [w for w in out["warnings"] if "(mean_bias)" in w]
                self.assertEqual(len(named), 1 if shift else 0, out["warnings"])
                if shift:
                    self.assertIn(f"{signed:+.4g} (mean_bias) with the signed weights", named[0])

    def test_a_classifier_keeps_its_text(self):
        import bdt_weights
        self.assertTrue(bdt_weights.negative_weight_warning("abs-train-signed-eval", 3).endswith("evaluation uses the signed weights"))


def released_checks(pred, truth, w, bins=10):
    """The numbers of regression_checks up to release 0.101.0, for weights without a negative one."""
    def quantile(v, ww, q):
        o = np.argsort(v, kind="mergesort")
        c = np.cumsum(ww[o]) / ww.sum()
        return float(v[o][min(int(np.searchsorted(c, q)), len(v) - 1)])

    def binned(var):
        edges, rows = np.unique(np.quantile(var, np.linspace(0, 1, bins + 1))), []
        for lo, hi in zip(edges[:-1], edges[1:]):
            m = (var >= lo) & ((var < hi) | (hi == edges[-1]))
            if m.sum() >= 5:
                rows.append({"low": float(lo), "high": float(hi), "n": int(m.sum()), "response": quantile(ratio[m], aw[m], 0.5),
                             "resolution": 0.5 * (quantile(ratio[m], aw[m], 0.84) - quantile(ratio[m], aw[m], 0.16))})
        return rows
    ok = truth != 0
    ratio, aw = pred[ok] / truth[ok], np.abs(w[ok])
    med, res = quantile(ratio, aw, 0.5), 0.5 * (quantile(ratio, aw, 0.84) - quantile(ratio, aw, 0.16))
    return {"response_vs_truth": binned(truth[ok]), "response_vs_reco": binned(pred[ok]),
            "outlier_fraction": float(aw[np.abs(ratio - med) > 5 * res].sum() / aw.sum()) if res > 0 else 0.0}


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class SignedRegressionMetrics(unittest.TestCase):
    """RMSE, response, resolution and outliers with signed weights. Oracles: a density known in closed form; an event and its
    copy of opposite weight cancel; the released function where no weight is negative."""

    def numbers(self, pred, truth, w, bins=1):
        checks = bdt_evaluation.regression_checks(np, pred, truth, w, bins)
        row = checks["response_vs_truth"][0]
        return [bdt_evaluation.weighted_rmse(np, pred, truth, w), bdt_evaluation.signed_mean_bias(np, pred - truth, w),
                row["response"], row["resolution"], checks["outlier_fraction"]]

    @unittest.skipUnless(importlib.util.find_spec("scipy") is not None, "SciPy not installed")
    def test_a_density_known_in_closed_form(self):
        """0.6 N(0, 1) + 0.2 N(1.5, 0.5) - 0.2 N(1.5, 0.5): the signed density of the relative residual is N(0, 1)/10. Quantiles from SciPy."""
        from scipy.stats import norm
        rng = np.random.default_rng(3)
        u, size = rng.random(200000), 200000
        noise = np.where(u < 0.6, rng.normal(size=size), rng.normal(1.5, 0.5, size))
        w = np.where(u < 0.8, 1.0, -1.0)
        truth = rng.uniform(20, 60, size)
        checks = bdt_evaluation.regression_checks(np, truth * (1 + 0.1 * noise), truth, w, 4)
        rows = checks["response_vs_truth"]
        self.assertEqual(len(rows), 4)
        for row in rows:  # n_eff 18,000: error of the median 0.0012, twice that for the local negative weights
            self.assertAlmostEqual(row["response"], 1 + 0.1 * norm.ppf(0.5), delta=0.01)
            self.assertAlmostEqual(row["resolution"], 0.05 * (norm.ppf(0.84) - norm.ppf(0.16)), delta=0.01)
        self.assertLess(abs(checks["outlier_fraction"]), 1e-3)
        self.assertAlmostEqual(bdt_evaluation.weighted_rmse(np, 7 + noise, np.full(size, 7.0), w), 1.0, delta=0.03)
        self.assertIn("signed weights", checks["definition"])

    def test_an_event_and_its_copy_of_opposite_weight_change_nothing(self):
        rng = np.random.default_rng(4)
        for _ in range(20):
            truth, extra = rng.uniform(1, 2, 400), rng.uniform(1, 2, 60)
            pred, wrong = truth * rng.normal(1, 0.1, 400), extra * rng.normal(1.6, 0.1, 60)
            w = np.ones(400)
            want = self.numbers(pred, truth, w)
            got = self.numbers(np.concatenate([pred, wrong, wrong]), np.concatenate([truth, extra, extra]), np.concatenate([w, np.ones(60), -np.ones(60)]))
            np.testing.assert_allclose(got, want, rtol=1e-12, atol=1e-12)

    def test_no_change_without_negative_weights(self):
        """Equal to the last bit, also with ties, zeros, few events per bin and very small weights."""
        rng = np.random.default_rng(5)
        for rows, scale in ((40, 1.0), (60, 1e-200), (3000, 1.0)):
            truth = np.round(rng.normal(3, 2, rows), 1)
            pred = np.round(truth * rng.normal(1, 0.2, rows), 2)
            for w in (np.ones(rows), scale * rng.lognormal(0, 1, rows), scale * np.where(rng.random(rows) < 0.3, 0.0, 1.0)):
                got, want = bdt_evaluation.regression_checks(np, pred, truth, w), released_checks(pred, truth, w)
                self.assertEqual({key: got[key] for key in want}, want)
                self.assertEqual(bdt_evaluation.weighted_rmse(np, pred, truth, w), math.sqrt(np.sum(w * (pred - truth) ** 2) / np.sum(w)))

    def test_numbers_that_are_not_defined_are_null(self):
        truth, one = np.linspace(1, 2, 40), np.ones(40)
        pred, w = truth * (1 + np.linspace(-0.1, 0.1, 40)), one.copy()
        self.assertEqual(self.numbers(pred, truth, -one), [None] * 5)
        w[20:] = -1.0  # the sum is 0
        self.assertEqual(self.numbers(pred, truth, w), [None] * 5)
        w[20:] = [-1.0] * 15 + [1.0] * 5  # n_eff = 10^2 / 40 = 2.5: a median, no 16% quantile
        _, _, response, resolution, outliers = self.numbers(pred, truth, w)
        self.assertIsNotNone(response)
        self.assertEqual((resolution, outliers), (None, None))
        far, w = pred.copy(), one.copy()
        far[0], w[0] = 9.0, -1.0  # one event of negative weight far away: a negative mean square
        self.assertIsNone(bdt_evaluation.weighted_rmse(np, far, truth, w))
        self.assertIsNotNone(bdt_evaluation.signed_mean_bias(np, far - truth, w))

    def test_the_validation_rmse_for_every_sign_pattern(self):
        """All 256 signs of eight weights, in rational arithmetic: the root of sum(w r^2) / sum(w), where both sums allow it.
        Negative control: the released rule, |w|, misses the exact value for nearly every pattern with a negative sign."""
        absolute = math.sqrt(Fraction(1 * 9 + 2 * 1 + 3 * 4 + 5 * 4 + 6 * 1 + 7 * 16 + 9 * 1, 37))
        agree = 0
        size, residual = [1, 2, 3, 4, 5, 6, 7, 9], [3, -1, 2, 0, -2, 1, 4, -1]
        every, undefined = np.ones(8, dtype=bool), 0
        for signs in itertools.product((1, -1), repeat=8):
            w = [s * v for s, v in zip(signs, size)]
            state = {"np": np, "cfg": {"objective": "rmse"}, "y": np.zeros(8), "w": np.array(w, dtype=float), "regression": True, "fold": np.zeros(8),
                     "validation_rows": [every], "used_in_training": every, "fold_weights": [np.array(size, dtype=float)]}
            got = bdt_evaluation.validation_objective(state, 0, np.array(residual, dtype=float))
            net = sum(map(Fraction, w))
            square = sum(Fraction(a) * b * b for a, b in zip(w, residual)) / net if net else Fraction(-1)
            if net > 0 and square >= 0:
                self.assertAlmostEqual(got, -math.sqrt(square), delta=1e-14, msg=str(w))
                agree += abs(absolute - math.sqrt(square)) < 1e-9
            else:
                undefined += 1
                self.assertFalse(math.isfinite(got), w)
        self.assertGreater(undefined, 100)
        self.assertLess(agree, 5)  # one of them has no negative sign

    def test_the_warning_of_a_noisy_choice(self):
        """500 validation events: with 45% weights of -1 they count as 5, with 20% as 180. Without negative weights there is no warning."""
        def warning(negative, regression=True, rows=500):
            fold = np.arange(rows) // 100 % 2
            state = {"np": np, "w": np.where(np.arange(rows) % 100 < negative, -1.0, 1.0), "regression": regression, "fold": fold, "n_folds": 2,
                     "validation_rows": [fold == 1, fold == 0], "used_in_training": np.ones(rows, dtype=bool)}
            return bdt_evaluation.noisy_choice_warning(state)
        self.assertIn("500 validation events count as 5 effective ones", warning(45))
        self.assertIsNone(warning(20))
        self.assertIsNone(warning(45, regression=False))
        self.assertIsNone(warning(0, rows=20))

    def test_the_selection_uses_the_signed_weights(self):
        """Two constant predictions: the signed mean of the target is 0, the mean with |w| is 1."""
        y = np.array([0.0] * 60 + [2.0] * 20 + [2.0] * 20)
        w = np.array([1.0] * 80 + [-1.0] * 20)
        every = np.ones(100, dtype=bool)
        state = {"np": np, "cfg": {"objective": "rmse"}, "y": y, "w": w, "regression": True, "fold": np.zeros(100), "validation_rows": [every],
                 "used_in_training": every, "fold_weights": [np.abs(w)]}

        def objective(value):
            return bdt_evaluation.validation_objective(state, 0, np.full(100, value))
        self.assertGreater(objective(0.0), objective(0.8))
        self.assertAlmostEqual(objective(0.8), -0.8, delta=1e-12)
        state["y"] = np.where(w < 0, 9.0, y)
        self.assertEqual(objective(0.0), -math.inf)
        state["w"] = -np.abs(w)
        self.assertTrue(math.isnan(objective(0.0)))

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_run_whose_rmse_is_not_defined(self):
        """Far targets with negative weights: null and a warning with one point, a refusal when there is a point to choose."""
        rng = np.random.default_rng(13)
        x, negative = rng.uniform(0, 4, 900), rng.random(900) < 0.2
        events = {"event": np.arange(900), "f0": x, "f1": rng.normal(size=900), "w": np.where(negative, -1.0, 1.0), "energy": 2 + x + 40.0 * negative}
        common = {"label": "energy", "task": "regression", "objective": "rmse", "working_point_efficiencies": []}
        with tempfile.TemporaryDirectory() as folder:
            code, out, run = train(folder, events, **common)
            self.assertEqual((code, out["status"]), (0, "ok"), out)
            self.assertIsNone(out["metrics"]["test"]["rmse"])
            self.assertIsNone(out["hyperparameters"]["mean_objective"])
            self.assertIsNotNone(out["metrics"]["test"]["mean_bias"])
            self.assertTrue(any("do not define these numbers" in w and "rmse" in w for w in out["warnings"]), out["warnings"])
            self.assertTrue(any("validation RMSE is not defined" in w for w in out["warnings"]), out["warnings"])
            json.loads((run / "run_summary.json").read_text(), parse_constant=self.fail)
            code, out, _ = train(folder, events, "two", hyperparameters={"max_depth": [2, 3], "learning_rate": [0.3], "n_estimators": [10]}, **common)
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("the mean square is negative", out["error"])
            self.assertIn("a run with one hyperparameter point works", out["error"])


@unittest.skipUnless(HAS_NUMPY, "numpy not installed")
class TextSignalLabel(unittest.TestCase):
    """signal_label may be a text, as search_hyperparameters.py documents it."""

    def labels(self, values, wanted):
        return bdt_inputs.class_labels(np, values, wanted).tolist()

    def test_which_labels_are_signal(self):
        names = ["sig", " sig ", "bkg", "1", "1.0", "Sig", "signal"]
        for wanted, expected in (("sig", [1, 1, 0, 0, 0, 0, 0]), ("1", [0, 0, 0, 1, 1, 0, 0]), (1, [0, 0, 0, 1, 1, 0, 0]), (1.0, [0, 0, 0, 1, 1, 0, 0]),
                                 (" bkg", [0, 0, 1, 0, 0, 0, 0]), ("01", [0, 0, 0, 1, 1, 0, 0]), ("1_0", [0] * 7)):
            with self.subTest(wanted=wanted):
                self.assertEqual(self.labels(names, wanted), expected)
                self.assertEqual(self.labels(np.array(names), wanted), expected)
        self.assertEqual(self.labels(np.array([0, 1, 1]), "1"), [0, 1, 1])
        self.assertEqual(self.labels(np.array([0.0, 1.0]), "1"), [0, 1])
        for wanted in ([1], {"a": 1}, None, "", "  ", "nan", float("nan")):
            with self.subTest(wanted=wanted), self.assertRaisesRegex(bdt_inputs.InputError, "signal_label must be a number or a text"):
                self.labels(names, wanted)

    def test_a_signal_with_several_spellings_is_named(self):
        import table_reader
        for labels, wanted, texts in ((["01", "1", "2", " 1 "], "01", "'01', '1'"), (["1e5", "100000", "0"], "1e5", "'100000', '1e5'"), (["1", "01", "2"], 2, None),
                                      (["01", "0", "01"], 1, None), ([1, 0, 1], "1.0", None), (["sig", " sig", "bkg"], "sig", None)):
            for column in (labels, np.array(labels)):
                with self.subTest(labels=labels):
                    text = table_reader.signal_spellings(column, table_reader.signal_mask(column, wanted))
                    self.assertEqual(text is not None, texts is not None, text)
                    self.assertIn(texts or "", text or "")

    def test_a_label_in_other_capitals_is_named(self):
        import table_reader
        for labels, wanted, count, texts in ((["sig", "Sig", "bkg", " SIG ", "Sig"], "sig", 3, "'SIG', 'Sig'"), (["sig", " sig", "bkg", "signal"], "sig", 0, ""),
                                             (["S\u00fcd", "S\u00dcD", "x"], " S\u00fcd ", 1, "'S\u00dcD'"), (["1E5", "1e5", "0"], "1e5", 0, ""), ([1, 0, 1], 1, 0, "")):
            for column in (labels, np.array(labels)):
                with self.subTest(labels=labels):
                    mask = table_reader.signal_mask(column, wanted)
                    text = table_reader.signal_look_alikes(column, mask, wanted) or ""
                    self.assertEqual(text.startswith(f"{count} event(s) count as background"), count > 0, text)
                    self.assertIn(texts, text)

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_run_names_labels_in_other_capitals(self):
        """They stay background: the run is the one in which they have the other label."""
        events = table(400)
        other = np.where(np.arange(400) % 4 == 1, "Sig", "sig")
        columns = {"named": np.where(events["label"] == 1, other, "bkg"), "plain": np.where((events["label"] == 1) & (other == "sig"), "sig", "bkg")}
        with tempfile.TemporaryDirectory() as folder:
            found = {name: train(folder, {**events, "label": label}, name, signal_label="sig") for name, label in columns.items()}
        self.assertEqual([code for code, _, _ in found.values()], [0, 0])
        self.assertEqual(found["named"][1]["metrics"], found["plain"][1]["metrics"])
        self.assertEqual({name: sum("only by upper and lower case: 'Sig'" in w for w in out["warnings"]) for name, (_, out, _) in found.items()}, {"named": 1, "plain": 0})

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_run_names_the_spellings(self):
        events = table(400)
        signal = np.where(np.arange(400) % 4 == 1, "01", "1")
        with tempfile.TemporaryDirectory() as folder:
            for name, label, count in (("one", np.where(events["label"] == 1, "1", "0"), 0), ("two", np.where(events["label"] == 1, signal, "0"), 1)):
                code, out, _ = train(folder, {**events, "label": label}, name)
                self.assertEqual(code, 0, out)
                self.assertEqual(len([w for w in out["warnings"] if "ways to write the label" in w and "'01', '1'" in w]), count, out["warnings"])

    def test_an_event_without_a_class_is_refused(self):
        """Not background: by its row, in every form that an empty label has in a table."""
        for values in (["1", "0", "", "1", " "], ["sig", "bkg", "", "", "sig"], ["1", "0", "nan", "0", "NaN"], [1.0, 0.0, float("nan"), 1.0, float("nan")], [1, 0, None, 1, None]):
            forms = [values] if None in values else [values, np.array(values)]
            for column, wanted in itertools.product(forms, (0, 1, "sig")):
                with self.subTest(values=values, wanted=wanted), self.assertRaisesRegex(bdt_inputs.InputError, r"2 event\(s\) have an empty label, first in row 3 "):
                    bdt_inputs.class_labels(np, column, wanted)

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_file_with_empty_labels(self):
        """Both tools, for classes that are numbers and classes that are texts."""
        with tempfile.TemporaryDirectory() as folder:
            for names, wanted in ((("1", "0"), 1), (("sig", "bkg"), "sig")):
                events = table(400)
                label = np.where(events["label"] == 1, *names).astype("U3")
                label[[6, 9]] = ""
                path = Path(folder) / "events.csv"
                with open(path, "w", newline="") as handle:
                    writer = csv.writer(handle)
                    writer.writerow(events)
                    writer.writerows(zip(*[label if name == "label" else column for name, column in events.items()]))
                code, out, run = train(folder, path, f"run{names[0]}", signal_label=wanted)
                self.assertEqual(code, 2, out)
                self.assertRegex(out["error"], "2 event.s. have an empty label, first in row 7 ")
                self.assertFalse((run / "scores.csv").exists())

    @unittest.skipUnless(HAS_XGB, "xgboost not installed")
    def test_a_run_with_named_classes_is_the_run_with_numbers(self):
        events = table(600)
        named = {**events, "label": np.where(events["label"] == 1, "sig", "bkg")}
        with tempfile.TemporaryDirectory() as folder:
            found = [train(folder, events, "numbers"), train(folder, named, "names", signal_label="sig")]
            self.assertEqual([code for code, _, _ in found], [0, 0], found[1][1])
            self.assertEqual(found[0][1]["metrics"], found[1][1]["metrics"])
            code, out, _ = train(folder, named, "absent", signal_label="signal")
            self.assertEqual(code, 2)
            self.assertIn("both classes", out["error"])


@unittest.skipUnless(HAS_SKLEARN, "sklearn (scikit-learn) not installed")
class SklearnProgram(Program, unittest.TestCase):
    backend = "sklearn"


if __name__ == "__main__":
    unittest.main()
