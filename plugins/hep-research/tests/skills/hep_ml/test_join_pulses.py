"""Pulses of waveform_regressor.py through the splitting tool, the network trainer and the BDT trainer (join JN-5).

Expected values are closed forms written here: the optimal filter, the posterior mean of a flat and of a falling spectrum, and the
likelihood ratio of two known pulse shapes. Tolerances: card of the join. All pulses are SYNTHETIC."""
import csv
import functools
import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from tests.skills.hep_ml import interface_checks as checks  # noqa: E402

sys.path.insert(0, str(checks.ML / "assets"))
import waveform_regressor as wave  # noqa: E402

HAS_SCIPY = importlib.util.find_spec("scipy") is not None
needs_torch = unittest.skipUnless(importlib.util.find_spec("torch") and HAS_SCIPY, "PyTorch not installed")
needs_xgboost = unittest.skipUnless(importlib.util.find_spec("xgboost") and HAS_SCIPY, "xgboost not installed")

WHITE = {"sigma": 1.0, "correlation": 0.0}
SAMPLES = [f"sample_{i}" for i in range(10)]
SHAPE = np.maximum((np.arange(10) - 1.2) / 1.8, 0) ** 4 * np.exp(4 * (1 - np.maximum((np.arange(10) - 1.2) / 1.8, 0)))  # peak 1
SIGMA_F = 1 / math.sqrt(SHAPE @ SHAPE)
TOP = 20.0  # of the flat spectrum
FALL = 2.0  # the falling spectrum is exp(-A / FALL) from 0 to 10
DISTANCE = 1.5  # of the two pulse shapes, in units of the noise
SHIFT = 0.8  # of the signal sample across the difference of the shapes, in the same units; the weights take it away
FACTOR = 2.0 ** -13  # exact in binary numbers
NETWORK = ("--device", "cpu", "--hidden-dim", "64", "--dropout", "0", "--batch-size", "512", "--lr", "0.003", "--weight-decay", "0",
           "--status", "synthetic")
TREES = {"features": SAMPLES, "label": "label", "signal_label": 1, "weight": "weight", "id": "id", "event_number": "id", "folds": 3,
         "seed": 1, "backend": "xgboost", "objective": "auc", "early_stopping_rounds": 20, "training_sample_kind": "simulation",
         "hyperparameters": {"max_depth": [3], "learning_rate": [0.1], "n_estimators": [300]}}
FOLDER = None  # of all runs of this module


def call(script, *arguments, code=0):
    """The last JSON document that a tool prints."""
    res = subprocess.run([sys.executable, "-B", str(checks.ML / script), *map(str, arguments)], capture_output=True, text=True,
                         timeout=900, env={**os.environ, "OMP_NUM_THREADS": "1"})
    if res.returncode != code or "Traceback" in res.stderr:
        raise AssertionError(f"{script}: exit {res.returncode}\n{res.stdout[-2000:]}{res.stderr[-3000:]}")
    text = res.stdout.strip()
    return json.loads(text if text.startswith("{\n") else text.splitlines()[-1])


def write_pulses(name, waveforms, **columns):
    """A table with one column per sample."""
    np.savez(FOLDER / f"{name}.npz", id=np.arange(len(waveforms)), **dict(zip(SAMPLES, waveforms.T)), **columns)
    return FOLDER / f"{name}.npz"


def random_split(name, rows, held_out):
    """Independent pulses: every pulse is a group of its own; held_out pulses for the validation and as many for the test."""
    ids, cuts = [str(i) for i in range(rows)], (rows - 2 * held_out, rows - held_out)
    (FOLDER / f"{name}-split.json").write_text(json.dumps({"train": ids[:cuts[0]], "val": ids[cuts[0]:cuts[1]], "test": ids[cuts[1]:],
                                                           "groups": {i: f"pulse {i}" for i in ids}}))
    return FOLDER / f"{name}-split.json"


def falling_pulses(rows=90_000):
    """(waveforms, amplitudes, weights that make the spectrum flat). The weights have the mean 1 per unit of a flat spectrum."""
    rng = np.random.default_rng(71)
    amplitude = -FALL * np.log(1 - rng.random(rows) * (1 - math.exp(-10 / FALL)))
    density = np.exp(-amplitude / FALL) / (FALL * (1 - math.exp(-10 / FALL)))
    return amplitude[:, None] * SHAPE + rng.standard_normal((rows, 10)), amplitude, 0.1 / density


@functools.lru_cache(maxsize=None)
def network_run(name):
    """(summary, columns of the test sample, waveforms of the test sample) of train_classifier.py for one of the samples below."""
    options = ["--task", "regression", "--loss", "mse", "--label-col", "amplitude", "--epochs", "25"]
    if name == "flat":
        pulses = wave.generate_pulses(wave.read_config({"noise": WHITE, "amplitude": [0.0, TOP]}), 260_000, 31)
        waveforms, columns, held_out = pulses["waveforms"], {"amplitude": pulses["truth"]["amplitude"]}, 30_000
    elif name == "classes":
        waveforms, columns = classification_table()
        options, held_out = ["--task", "classification", "--label-col", "label", "--weight-col", "weight", "--epochs", "12"], 20_000
    else:
        waveforms, amplitude, weight = falling_pulses()
        columns, held_out = {"amplitude": amplitude}, 20_000
        if name != "falling, no weights":
            columns["weight"] = weight * (FACTOR if name == "falling, scaled weights" else 1.0)
            options += ["--weight-col", "weight"]
    key = name.replace(", ", "-").replace(" ", "-")
    table, split = write_pulses(key, waveforms, **columns), random_split(key, len(waveforms), held_out)
    call("assets/train_classifier.py", "--data", table, "--split-manifest", split, "--features", ",".join(SAMPLES), *options, *NETWORK,
         "--output-dir", FOLDER / key)
    summary = json.loads((FOLDER / key / "run_summary.json").read_text())
    found = read_columns(FOLDER / key / "test_scores.csv")
    return summary, found, waveforms[found["id"].astype(int)]


def read_columns(path):
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    return {name: np.array([float(row[name]) for row in rows]) for name in rows[0]}


def pulse_directions():
    """(difference of the two shapes, unit vector at right angles to it along which the signal sample is shifted)."""
    difference = wave.template(wave.read_config({"noise": WHITE})["pulse"], 0.0, 1.3) - SHAPE
    across = np.ones(10) - (np.ones(10) @ difference) / (difference @ difference) * difference
    return difference, across / math.sqrt(across @ across)


@functools.lru_cache(maxsize=None)
def classification_table(rows=60_000):
    """Two pulse shapes of one amplitude at the distance DISTANCE, class 1 the wider one, with weights of mean 1. The waveforms of
    class 1 are drawn around a mean that is SHIFT off, at right angles to the difference of the shapes, and the weights bring them back.
    A training that ignores the weights learns another direction, with an AUC that is 0.030 lower."""
    rng = np.random.default_rng(72)
    difference, across = pulse_directions()
    amplitude, shift = DISTANCE / math.sqrt(difference @ difference), SHIFT * across
    label, noise = rng.integers(0, 2, rows), rng.standard_normal((rows, 10))
    noise[label == 1] += shift
    weight = np.where(label == 1, np.exp(0.5 * shift @ shift - noise @ shift), rng.lognormal(-0.125, 0.5, rows))
    return amplitude * (SHAPE + label[:, None] * difference) + noise, {"label": label, "weight": weight}


@functools.lru_cache(maxsize=None)
def tree_run(factor, scale="mean-one", code=0):
    """(printed output, scores by id) of train_bdt.py on the same table, all weights times factor."""
    waveforms, columns = classification_table()
    key = f"trees-{factor}-{scale}"
    table = write_pulses(key, waveforms, label=columns["label"], weight=columns["weight"] * factor)
    (FOLDER / f"{key}.json").write_text(json.dumps({**TREES, "training_weight_scale": scale}))
    printed = call("scripts/train_bdt.py", "--data", table, "--config", FOLDER / f"{key}.json", "--negative-weights", "reject",
                   "--out-dir", FOLDER / key, "--status", "synthetic", code=code)
    if code:
        return printed, None
    found = read_columns(FOLDER / key / "scores.csv")
    order = np.argsort(found["id"])
    return printed, {name: values[order] for name, values in found.items()}


def likelihood_ratio(waveforms):
    """log ratio of the two known shapes, up to a constant: linear in the samples."""
    return waveforms @ pulse_directions()[0]


def learned_displacement(score, waveforms, weight):
    """Distance of the two classes across the difference of the shapes, in units of the noise, that the score P(class 1) stands for. The
    log odds of two Gaussians of unit covariance have the slopes of the difference of the means, which is DISTANCE along."""
    difference, across = pulse_directions()
    score = np.clip(score, 1e-6, 1 - 1e-6)
    along = waveforms @ difference / math.sqrt(difference @ difference)
    columns, root = np.stack([along, waveforms @ across, np.ones(len(along))], axis=1), np.sqrt(weight)
    slopes = np.linalg.lstsq(columns * root[:, None], np.log(score / (1 - score)) * root, rcond=None)[0]
    return DISTANCE * slopes[1] / slopes[0]


def weighted_auc(score, label, weight):
    """Probability that a signal event scores above a background event, ties count one half; events drawn by weight."""
    values, place = np.unique(score, return_inverse=True)
    signal, background = (np.bincount(place, weight * (label == c), len(values)) for c in (1, 0))
    below = np.cumsum(background) - background
    return float(signal @ (below + 0.5 * background) / (signal.sum() * background.sum()))


class SharedRuns(unittest.TestCase):
    """One folder and one training per sample for all tests of the module."""

    @classmethod
    def setUpClass(cls):
        global FOLDER
        if FOLDER is None:
            holder = tempfile.TemporaryDirectory()
            FOLDER = Path(holder.name)

            def discard():
                global FOLDER
                FOLDER = None
                for made in (classification_table, network_run, tree_run):
                    made.cache_clear()
                holder.cleanup()
            unittest.addModuleCleanup(discard)


@needs_torch
class PulseRegression(SharedRuns):
    def test_shape_and_filter_of_the_generator(self):
        """The pulse of this module, written without the asset, is the one of the generator."""
        np.testing.assert_allclose(wave.template(wave.read_config({"noise": WHITE})["pulse"]), SHAPE, atol=1e-12)
        self.assertAlmostEqual(SIGMA_F, 0.793, delta=0.0005)

    def test_resolution_is_that_of_the_filter(self):
        """P1. The bound holds for any estimator, so a better value means that the truth is in the samples."""
        _, found, waveforms = network_run("flat")
        filtered = waveforms @ SHAPE * SIGMA_F ** 2
        edges = np.linspace(3 * SIGMA_F, TOP - 3 * SIGMA_F, 16)
        ratios, errors = [], []
        for low, high in zip(edges[:-1], edges[1:]):
            rows = (found["label"] >= low) & (found["label"] < high)
            truth, resolution, rest = found["label"][rows], [], []
            for value in (found["score"][rows], filtered[rows]):
                slope, start = np.polyfit(truth, value, 1)
                rest.append((value - slope * truth - start) / slope)
                resolution.append(rest[-1].std())
            ratios.append(resolution[0] / resolution[1])
            errors.append(math.sqrt((1 - np.corrcoef(rest)[0, 1] ** 2) / rows.sum()))
            # the slopes are fitted on the same pulses; their difference moves the ratio too
            errors[-1] = math.hypot(errors[-1], np.std(rest[0] - rest[1]) / math.sqrt(rows.sum()) / truth.std())
        ratio, error = np.mean(ratios), math.sqrt(sum(e * e for e in errors)) / len(errors)
        self.assertLessEqual(ratio, 1.10)
        self.assertGreaterEqual(ratio, 1 - 3 * error)
        self.assertLess(error, 0.01)

    def test_shrinkage_at_both_edges(self):
        """P2. The spread below that of the filter comes with a bias; both are those of the ideal estimator."""
        from tests.skills.hep_ml.test_lane_p1 import edge_bin
        _, found, waveforms = network_run("flat")
        bias, spread, _ = edge_bin(TOP / SIGMA_F - 1, TOP / SIGMA_F)
        self.assertLess(bias, -0.5)
        for name, value, agrees in (("network", found["score"], True), ("filter", waveforms @ SHAPE * SIGMA_F ** 2, False)):
            for side, rows, sign in (("lower", found["label"] < SIGMA_F, -1), ("upper", found["label"] > TOP - SIGMA_F, 1)):
                error = (value - found["label"])[rows] / SIGMA_F
                with self.subTest(name, side=side):
                    self.assertEqual(abs(error.mean() - sign * bias) <= 0.10, agrees, error.mean())
                    self.assertEqual(abs(error.std() - spread) <= 0.10, agrees, error.std())

    def test_weights_replace_the_spectrum(self):
        """P3. With weights 1 / density the network learns the posterior mean of a flat spectrum, without them that of the falling one."""
        from scipy.stats import truncnorm

        def posterior_mean(waveforms, fall):
            value = waveforms @ SHAPE * SIGMA_F ** 2 - SIGMA_F ** 2 / fall
            return truncnorm.mean(-value / SIGMA_F, (10 - value) / SIGMA_F, value, SIGMA_F)
        expected = {}
        for name, fall in (("falling, weights", math.inf), ("falling, no weights", FALL)):
            _, found, waveforms = network_run(name)
            rows = (found["label"] >= 2.4) & (found["label"] <= 5)
            self.assertGreater(rows.sum(), 3000)
            expected[name] = np.mean((posterior_mean(waveforms, fall) - found["label"])[rows]) / SIGMA_F
            bias = np.mean((found["score"] - found["label"])[rows]) / SIGMA_F
            with self.subTest(name):
                self.assertAlmostEqual(bias, expected[name], delta=0.10)
        self.assertAlmostEqual(expected["falling, no weights"], -SIGMA_F / FALL, delta=0.06)
        self.assertAlmostEqual(expected["falling, weights"], 0.0, delta=0.06)

    def test_a_factor_on_all_weights_changes_nothing(self):
        """P4."""
        (plain, first, _), (scaled, second, _) = network_run("falling, weights"), network_run("falling, scaled weights")
        np.testing.assert_allclose(second["weight"], FACTOR * first["weight"], rtol=1e-12)
        np.testing.assert_allclose(second["score"], first["score"], rtol=1e-6)
        for key in ("rmse_weighted", "bias_weighted", "mean_absolute_error_weighted", "loss_weighted"):
            one, two = (summary["metrics"]["test"][key] for summary in (plain, scaled))
            self.assertAlmostEqual(two / one, 1.0, delta=1e-9, msg=key)

    def test_printed_errors_by_hand(self):
        """P7 for the regression: weighted sums over the file of scores."""
        for name in ("flat", "falling, weights"):
            summary, found, _ = network_run(name)
            total, error = math.fsum(found["weight"]), found["score"] - found["label"]
            printed = summary["metrics"]["test"]
            self.assertAlmostEqual(printed["rmse_weighted"], math.sqrt(math.fsum(found["weight"] * error ** 2) / total),
                                   delta=1e-9 * printed["rmse_weighted"])
            self.assertAlmostEqual(printed["bias_weighted"], math.fsum(found["weight"] * error) / total, delta=1e-9)

    def test_channels_and_runs_held_out(self):
        """P8. The two split commands of the page, and a training on each."""
        config = wave.read_config({"noise": WHITE, "amplitude": [0.0, 50.0], "channels": {"number": 40}})
        pulses = wave.generate_pulses(config, 24_000, 5)
        channel, run = pulses["channel"], np.random.default_rng(6).integers(0, 40, 24_000)
        table = write_pulses("channels", pulses["waveforms"], amplitude=pulses["truth"]["amplitude"], channel=channel, run=run)
        errors = {}
        for key, group in (("channel", channel), ("run", run)):
            split = FOLDER / f"by-{key}.json"
            call("scripts/make_grouped_splits.py", table, "--format", "npz", "--id-column", "id", "--group-column", key, "--seed", "1",
                 "--out", split)
            parts = {name: np.array([int(i) for i in json.loads(split.read_text())[name]]) for name in ("train", "val", "test")}
            self.assertEqual(sum(map(len, parts.values())), 24_000)
            for one, two in (("train", "val"), ("train", "test"), ("val", "test")):
                self.assertFalse(set(group[parts[one]]) & set(group[parts[two]]), f"{key}: {one}, {two}")
            self.assertGreater(len(parts["test"]), 1000)
            if key == "run":
                self.assertLessEqual(set(channel[parts["test"]]), set(channel[parts["train"]]))
            call("assets/train_classifier.py", "--data", table, "--split-manifest", split, "--features", ",".join(SAMPLES), "--task",
                 "regression", "--label-col", "amplitude", "--grouping-key", key, "--epochs", "8", *NETWORK, "--output-dir", FOLDER / f"by-{key}")
            summary = json.loads((FOLDER / f"by-{key}" / "run_summary.json").read_text())
            errors[key] = summary["metrics"]["test"]["rmse_weighted"]
            self.assertEqual(summary["metrics"]["test"]["n_events"], len(parts["test"]))
            self.assertEqual((summary["grouping_key"], summary["split_check"]["result"]), (key, "pass"))
        self.assertTrue(all(0 < e < 10 for e in errors.values()), errors)

    def test_checkpoint_of_the_pulse_asset(self):
        """P9. The trainer's loader reads it; inference.py, which does not know the model class, refuses it."""
        import training_loop
        config = {"noise": WHITE, "training": {"pulses": 2000, "validation_pulses": 500, "epochs": 2}, "test_pulses": 1000}
        (FOLDER / "small.json").write_text(json.dumps(config))
        call("assets/waveform_regressor.py", "--config", FOLDER / "small.json", "--out-dir", FOLDER / "small")
        model, checkpoint = training_loop.load_model(FOLDER / "small" / "checkpoint.pt")
        nominal = wave.generate_pulses(wave.read_config(config), 1000, 0, (3, 1))  # the test sample of the run
        pulses, metadata = nominal["waveforms"], checkpoint["metadata"]
        raw = training_loop.predict(model, wave.apply_preprocessing(pulses, metadata["preprocessing"], SAMPLES), output_kind="raw")
        np.testing.assert_array_equal(wave.estimate(model, metadata, pulses)["value"][:, 0], raw[:, 0])
        errors = json.loads((FOLDER / "small" / "report.json").read_text())["samples"]["nominal"]["targets"]["amplitude"]["errors"]
        self.assertAlmostEqual(errors["network"]["rms_error"], math.sqrt(np.mean((raw[:, 0] - nominal["truth"]["amplitude"]) ** 2)), delta=1e-6)
        table = write_pulses("unseen", pulses)
        refused = subprocess.run([sys.executable, "-B", str(checks.ML / "assets" / "inference.py"),
                                  str(FOLDER / "small" / "checkpoint.pt"), "--input", str(table), "--output", str(FOLDER / "unseen.csv")],
                                 capture_output=True, text=True, timeout=300)
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertNotIn("Traceback", refused.stderr)
        self.assertIn("PulseNetwork", refused.stdout + refused.stderr)
        self.assertFalse((FOLDER / "unseen.csv").exists())


class PulseClasses(SharedRuns):
    """P5 to P7. The likelihood ratio of two known shapes in white noise has the AUC Phi(distance / sqrt 2)."""

    def compare(self, score, rows, below):
        waveforms, columns = classification_table()
        label, weight = columns["label"][rows], columns["weight"][rows]
        best = weighted_auc(likelihood_ratio(waveforms[rows]), label, weight)
        entries = min(weight[label == c].sum() ** 2 / (weight[label == c] ** 2).sum() for c in (0, 1))
        exact = 0.5 * math.erfc(-DISTANCE / 2)
        self.assertAlmostEqual(exact, 0.8556, delta=0.0001)
        # Hanley and McNeil's upper limit of the variance for equal class sizes is AUC (1 - AUC) / n
        self.assertLess(abs(best - exact), 4 * math.sqrt(exact * (1 - exact) / entries))
        reached = weighted_auc(score, label, weight)
        self.assertGreaterEqual(reached, best - below)
        self.assertLessEqual(reached, best + 0.003)
        return reached

    @needs_torch
    def test_network(self):
        """P5b: a training with the square root of the weights learns the displacement SHIFT / 2, one without them SHIFT."""
        summary, found, waveforms = network_run("classes")
        self.assertAlmostEqual(learned_displacement(found["score"], waveforms, found["weight"]), 0.0, delta=0.10)
        reached = self.compare(found["score"], found["id"].astype(int), 0.01)
        self.assertAlmostEqual(summary["metrics"]["test"]["auc_weighted"], reached, delta=1e-9)

    @needs_xgboost
    def test_trees_with_small_weights(self):
        printed, found = tree_run(1e-4)
        reached = self.compare(found["score"], np.arange(len(found["id"])), 0.015)
        self.assertAlmostEqual(printed["metrics"]["test"]["auc_weighted"], reached, delta=1e-6)

    @needs_xgboost
    def test_trees_do_not_see_a_factor(self):
        (plain, first), (scaled, second) = tree_run(1.0), tree_run(1e-4)
        np.testing.assert_allclose(second["score"], first["score"], atol=1e-6)
        self.assertAlmostEqual(scaled["metrics"]["test"]["auc_weighted"], plain["metrics"]["test"]["auc_weighted"], delta=1e-9)

    @needs_xgboost
    def test_control_without_the_normalization(self):
        printed, _ = tree_run(1e-4, "none", code=1)
        self.assertEqual(printed["status"], "failed")


if __name__ == "__main__":
    unittest.main()
