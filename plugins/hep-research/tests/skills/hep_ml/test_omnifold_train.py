"""omnifold_train.py: declarations, ratios against closed forms and the D'Agostini iterations, cross-fitting, bootstrap, verdicts, output."""
import contextlib
import importlib.util
import io
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import scipy.spatial  # noqa: F401  before a test takes entries out of sys.modules
import scipy.stats  # noqa: F401

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-ml" / "scripts"))
import omnifold_train as tool  # noqa: E402
from core.stats.statistical_toys import _unfold  # noqa: E402

HAS_XGBOOST = importlib.util.find_spec("xgboost") is not None
HAS_TORCH = importlib.util.find_spec("torch") is not None
SMEARING, EDGES = 0.5, [-9.0, -1.0, -0.4, 0.0, 0.4, 1.0, 9.0]
SMALL = {"effective_events": 1, "support_resolution": 1, "detector_resolution": 1}  # for samples that are too small for a verdict
FEWER = "the simulation has fewer effective events"
RESULT = ("run_status", "verdict", "ok_covers", "reasons", "warnings")  # also in the block that write_ml_artifact.py copies
EARLY = {"detector_error_rate": 1e-12, "detector_resolution": 1}  # compared iteration by iteration with an expected state that does not describe the data yet
SELECTIONS = {"id": "id", "group": "id", "particle_selection": "pass_particle", "detector_selection": "pass_detector"}


def configuration(**changes) -> dict:
    """Few iterations, compared with the expected state after each of them: stopping is declared early."""
    return {**{"particle_features": ["t"], "detector_features": ["r"], "iterations": 3, "fakes": "none", "inefficiency": "none", "background": "none",
               "negative_weights": "none", "simulation": {"id": "id", "group": "id"}, "measured": {"id": "id", "group": "id", "kind": "simulation"},
               "folds": 3, "members": 1, "closure": False, "stopping": "early", "histograms": {"t": {"column": "t", "edges": EDGES}}}, **changes}


def events(seed: int, number: int, mean: float = 0.0, width: float = 1.0, first_id: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    t = rng.normal(mean, width, number)
    return {"id": np.arange(first_id, first_id + number), "t": t, "r": t + rng.normal(0, SMEARING, number)}


def measured_part(sample: dict, *more) -> dict:
    return {k: sample[k] for k in ("id", "r", *more)}


def closed_form(iterations: int, truth_mean: float = 0.2, truth_width: float = 0.8) -> np.ndarray:
    """Mean and width for a Gaussian truth and the prior N(0, 1): everything stays Gaussian."""
    mean, variance, found = 0.0, 1.0, []
    for _ in range(iterations):
        k = variance / (variance + SMEARING ** 2)
        mean, variance = mean + k * (truth_mean - mean), k ** 2 * (truth_width ** 2 + SMEARING ** 2) + k * SMEARING ** 2
        found.append((mean, variance ** 0.5))
    return np.array(found)


def moments(weight, t) -> np.ndarray:
    mean = weight.T @ t / weight.sum(axis=0)
    return np.column_stack([mean, np.sqrt((weight * (t[:, None] - mean) ** 2).sum(axis=0) / weight.sum(axis=0))])


class ToolCase(unittest.TestCase):
    def setUp(self):
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def write(self, simulation, measured, config, background=None) -> list[str]:
        for name, table in (("simulation", simulation), ("measured", measured), ("background", background)):
            if table is not None:
                np.savez(self.folder / f"{name}.npz", **table)
        (self.folder / "config.json").write_text(config if isinstance(config, str) else json.dumps(config))
        self.out = self.folder / f"unfolded{len(list(self.folder.iterdir()))}"
        while self.out.exists():
            self.out = self.out.with_name(self.out.name + "x")
        return ["--simulation", str(self.folder / "simulation.npz"), "--measured", str(self.folder / "measured.npz"), "--config",
                str(self.folder / "config.json"), "--out-dir", str(self.out), "--status", "synthetic"]

    def call(self, simulation, measured, config, *options, background=None) -> tuple[int, dict]:
        arguments = self.write(simulation, measured, config, background)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(io.StringIO()):
            code = tool.main([*arguments, *options])
        self.assertEqual([p.name for p in self.folder.iterdir() if p.name.startswith(".")], [])
        return code, json.loads(printed.getvalue())

    def unfold(self, simulation, measured, config, *options, code=0, background=None, small=False) -> tuple[dict, dict, dict]:
        """weights.npz, run_summary.json and stdout. small: the simulation is smaller than the data, and this is the only reason against the result."""
        found, report = self.call(simulation, measured, config, *options, background=background)
        self.assertEqual(found, 3 if small else code, report)
        if small:
            self.assertEqual([FEWER in reason for reason in report["reasons"]], [True], report)
        with np.load(self.out / "weights.npz") as arrays:
            weights = {k: arrays[k] for k in arrays.files}
        return weights, json.loads((self.out / "run_summary.json").read_text()), report

    def histograms(self) -> dict:
        return json.loads((self.out / "histograms.json").read_text())

    def refused(self, config, *words, simulation=None, measured=None, options=(), background=None):
        code, report = self.call(simulation or events(1, 60), measured or measured_part(events(2, 60, first_id=1000)), config, *options, background=background)
        self.assertEqual((code, report["status"]), (2, "rejected"), report)
        for word in words:
            self.assertIn(word, report["error"])
        self.assertFalse(self.out.exists())


def lossy(seed: int, number: int, mean: float, width: float, first_id: int = 0) -> dict:
    """Events with an efficiency of 0.5 to 0.9, and 15% fakes with a density of their own."""
    rng = np.random.default_rng([seed, 1])
    seen = events(seed, number, mean, width, first_id)
    kept = rng.random(number) < 0.5 + 0.4 / (1 + np.exp(-2 * seen["t"]))
    fakes = int(0.15 * number)
    return {"id": np.arange(first_id, first_id + number + fakes), "t": np.r_[seen["t"], np.full(fakes, np.nan)],
            "r": np.r_[np.where(kept, seen["r"], np.nan), rng.normal(-1, 0.7, fakes)],
            "pass_particle": np.r_[np.ones(number), np.zeros(fakes)], "pass_detector": np.r_[kept, np.ones(fakes)]}


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class DeclarationTests(ToolCase):
    def test_a_missing_declaration_is_named(self):
        for name in ("fakes", "inefficiency", "background", "negative_weights"):
            with self.subTest(name):
                config = configuration()
                del config[name]
                self.refused(config, f'"{name}" is missing', "required declaration")

    def test_a_declaration_that_the_table_contradicts(self):
        sample = lossy(1, 200, 0, 1)
        self.refused(configuration(simulation=SELECTIONS, inefficiency="learned"), "fakes is declared", "30 simulated event(s)", simulation=sample)
        self.refused(configuration(simulation=SELECTIONS, fakes="prior"), "inefficiency is declared", simulation=sample)
        self.refused(configuration(fakes="learned"), "simulation.particle_selection")
        weighted = {**events(1, 60), "w": np.r_[-1.0, np.ones(59)]}
        by_weight = {"id": "id", "group": "id", "weight": "w"}
        self.refused(configuration(simulation=by_weight), "1 event(s) have a negative weight", '"signed"', simulation=weighted)

    def test_a_declared_group_that_is_not_there_gives_a_warning(self):
        sample = {**events(1, 300), "pass_particle": np.ones(300), "pass_detector": np.ones(300)}
        _, summary, _ = self.unfold(sample, measured_part(events(2, 300, first_id=1000)), configuration(
            simulation=SELECTIONS, fakes="learned", inefficiency="none", iterations=1, limits=SMALL))
        self.assertIn("the simulation has no such event", " ".join(summary["warnings"]))

    def test_configuration_errors(self):
        for changes, word in (({"iterations": 0}, "iterations"), ({"iterations": True}, "iterations"), ({"iterations": 2.5}, "iterations"), ({"colour": 1}, "colour"),
                              ({"fakes": "drop"}, "fakes"), ({"background": "some"}, "background"), ({"folds": 0}, "folds"),
                              ({"backend": "forest"}, "backend"), ({"training": {"epochs": 3}}, "epochs"), ({"training": {"rounds": 0}}, "rounds"),
                              ({"bootstrap": {"replicas": 1}}, "covariance"), ({"bootstrap": {"replicas": 3, "sources": ["truth"]}}, "sources"),
                              ({"histograms": {"t": {"column": "t", "edges": [1, 0]}}}, "growing"), ({"particle_features": []}, "particle_features"),
                              ({"measured": {"id": "id", "group": "id"}}, "kind"), ({"measured": {"id": "id", "kind": "data"}}, "fold_manifest"),
                              ({"measured": {"id": "id", "group": "id", "kind": "data"}}, "region"),
                              ({"measured": {"id": "id", "group": "id", "kind": "data", "region": "signal"}}, "region"),
                              ({"detector_features": ["id"]}, "event number"), ({"folds": 100}, "leaves a fold empty")):
            with self.subTest(changes):
                self.refused(configuration(**changes), word)
        self.refused('{"iterations": 1, "iterations": 2}', "repeated key")
        self.refused("[1]", "JSON object")
        self.refused(configuration(), "--prior-weights", options=("--prior-weights", "t"))
        self.refused(configuration(iterations=100, bootstrap={"replicas": 10000}), "GB", options=("--max-weights-size", "0.1"))
        self.refused(configuration(background={"treatment": "subtract-from-data", "file": "background.npz", "id": "id", "group": "id"}), "add-to-simulation")

    def test_damaged_tables(self):
        good = events(1, 60)
        for name, change, word in (("nan", {"r": np.r_[np.nan, good["r"][1:]]}, "row 1"), ("twice", {"id": np.r_[0, 0, good["id"][2:]]}, "more than once"),
                                   ("float32", {"id": (good["id"] + 2 ** 25).astype(np.float32)}, "float32"), ("huge", {"t": good["t"] * 1e300}, "row"),
                                   ("missing", {"r": None}, "r")):
            with self.subTest(name):
                table = {k: v for k, v in {**good, **change}.items() if v is not None}
                self.refused(configuration(), word, simulation=table)
        self.refused(configuration(simulation=SELECTIONS, inefficiency="prior"), "0 and 1",
                     simulation={**good, "pass_particle": np.ones(60), "pass_detector": np.full(60, 0.5)})
        arguments = self.write(good, measured_part(good), configuration())
        (self.folder / "simulation.npz").write_bytes(b"PK damaged")
        done = subprocess.run([sys.executable, "-B", tool.__file__, *arguments], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertNotIn("Traceback", done.stderr)


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class RatioTests(ToolCase):
    def test_equal_samples_give_weights_of_one(self):
        sample = events(3, 2000)
        weights, *_ = self.unfold(sample, measured_part(sample), configuration(training={"subsample": 1.0}))
        np.testing.assert_allclose(weights["weight"], 1.0, atol=1e-5)

    def test_shifted_gaussian_follows_the_closed_form(self):
        for step_two in ("full", "incremental"):
            with self.subTest(step_two):
                sample = events(4, 20_000)
                weights, *_ = self.unfold(sample, measured_part(events(5, 20_000, 0.2, 0.8, 10 ** 6)), configuration(step_two=step_two, limits=EARLY))
                found = moments(weights["weight"], sample["t"])
                np.testing.assert_allclose(found, closed_form(3), atol=0.035)
                self.assertLess(abs(found[2, 1] - 0.8), abs(found[0, 1] - 0.8))

    def test_yield_without_scaling(self):
        """renormalize false: the ratio of the class sums alone gives the yield; here 6,000 measured against 20,000 simulated events."""
        sample = events(19, 20_000)
        weights, summary, _ = self.unfold(sample, measured_part(events(20, 6000, 0.1, 0.9, 10 ** 6)), configuration(renormalize=False))
        np.testing.assert_allclose(weights["weight"].sum(axis=0), 6000, rtol=0.03)
        self.assertGreater(abs(weights["weight"].sum(axis=0) / 6000 - 1).max(), 1e-9)

    def test_binned_limit_is_the_iterative_bayesian_unfolding(self):
        """Lost events, weights and a yield that differs from the simulation included."""
        rng = np.random.default_rng(6)
        sample, seen = events(7, 8000), events(8, 6000, 0.2, 0.8, 10 ** 6)
        kept = rng.random(8000) < 0.6 + 0.1 * np.clip(sample["t"], -2, 2)
        weight = rng.choice([0.5, 1.5], 8000)
        bins = {level: np.searchsorted(EDGES, sample[level], side="right") - 1 for level in "tr"}
        seen_bin = np.searchsorted(EDGES, seen["r"], side="right") - 1
        table = {"id": sample["id"], "t": sample["t"], "w": weight, "pass_particle": np.ones(8000), "pass_detector": kept.astype(float),
                 **{f"{level}{j}": (bins[level] == j) * 1.0 for level in "tr" for j in range(6)}}
        measured = {"id": seen["id"], **{f"r{j}": (seen_bin == j) * 1.0 for j in range(6)}}
        config = configuration(particle_features=[f"t{j}" for j in range(6)], detector_features=[f"r{j}" for j in range(6)], folds=1, inefficiency="learned",
                               simulation={**SELECTIONS, "weight": "w"}, training={"rounds": 200, "rounds_of_averages": 200, "subsample": 1.0})
        counts = np.histogram2d(bins["r"][kept], bins["t"][kept], (np.arange(7), np.arange(7)), weights=weight[kept])[0]
        generated = np.bincount(bins["t"], weight, 6)
        response = counts / generated
        expected = np.array(_unfold(np.bincount(seen_bin, minlength=6).tolist(), response.tolist(), response.sum(axis=0).tolist(), generated.tolist(), 3))
        _, summary, _ = self.unfold(table, measured, config, small=True)
        found = np.array([entry["contents"] for entry in self.histograms()["iterations"]])
        np.testing.assert_allclose(found, expected, rtol=0.003)
        self.assertIn("folds is 1", " ".join(summary["warnings"]))

    def test_unmatched_events(self):
        """Declared, the yield and the mean come back; left out, the yield is wrong by the efficiency and the fakes."""
        sample, seen = lossy(9, 20_000, 0, 1), lossy(10, 20_000, 0.3, 0.9, 10 ** 6)
        measured = {k: seen[k][seen["pass_detector"] == 1] for k in ("id", "r")}
        weights, summary, _ = self.unfold(sample, measured, configuration(simulation=SELECTIONS, fakes="prior", inefficiency="learned", iterations=5))
        rows = weights["in_particle_selection"]
        self.assertEqual(weights["weight"][~rows].max(), 0)
        last = weights["weight"][rows][:, -1]
        self.assertAlmostEqual(last.sum() / 20_000, 1.0, delta=0.035)
        self.assertAlmostEqual(float(last @ sample["t"][rows] / last.sum()), 0.28, delta=0.045)
        block = summary["reweighting_validation"]["unmatched_events"]
        self.assertEqual((block["fakes"]["events"], block["fakes"]["treatment"]), (3000, "prior"))
        self.assertGreater(block["inefficiency"]["weight_fraction"], 0.2)
        matched = (sample["pass_particle"] == 1) & (sample["pass_detector"] == 1)
        weights, *_ = self.unfold({k: v[matched] for k, v in sample.items()}, measured, configuration(iterations=5), small=True)
        self.assertLess(weights["weight"][:, -1].sum() / 20_000, 0.92)

    def test_learned_fakes_and_prior_inefficiency_in_bins(self):
        """One detector bin and one particle bin: the numbers follow by hand. 100 generated, 80 of them seen, 20 fakes, 150 measured."""
        table = {"id": np.arange(120), "t": np.r_[np.zeros(100), np.full(20, np.nan)], "r": np.r_[np.zeros(80), np.full(20, np.nan), np.zeros(20)],
                 "pass_particle": np.r_[np.ones(100), np.zeros(20)], "pass_detector": np.r_[np.ones(80), np.zeros(20), np.ones(20)]}
        measured = {"id": np.arange(1000, 1150), "r": np.zeros(150)}
        for fakes, inefficiency, expected in (("learned", "learned", (150.0, 150.0)), ("prior", "learned", (150.0, 100 * 1.5 * 150 / 140)),
                                              ("learned", "prior", (140.0, 140 * (0.8 * 150 / 140 + 0.2)))):
            with self.subTest(fakes=fakes, inefficiency=inefficiency):
                weights, _, report = self.unfold(table, measured, configuration(simulation=SELECTIONS, fakes=fakes, inefficiency=inefficiency, iterations=2, folds=1,
                                                                         histograms={}, training={"subsample": 1.0}, limits={"effective_events": 10, "support_resolution": 1}), code=3)
                self.assertEqual(report["reasons"][0], "the detector level cannot be compared: no feature varies")
                self.assertEqual([FEWER in reason for reason in report["reasons"][1:]], [True] if fakes == "prior" else [])  # 80 against 130, or 80 against 75
                np.testing.assert_allclose(weights["weight"].sum(axis=0), expected, rtol=1e-4)

    def test_background_and_signed_weights(self):
        sample, seen = events(11, 20_000), events(12, 20_000, 0.2, 0.8, 10 ** 6)
        rng = np.random.default_rng(13)
        measured = {"id": np.r_[seen["id"], np.arange(3000) + 3 * 10 ** 6], "r": np.r_[seen["r"], rng.normal(-1, 0.7, 3000)]}
        background = {"id": np.arange(12_000), "r": rng.normal(-1, 0.7, 12_000), "w": np.full(12_000, 0.25)}
        for treatment in ("add-to-simulation", "subtract-from-data"):
            with self.subTest(treatment):
                entry = {"treatment": treatment, "file": "background.npz", "id": "id", "group": "id", "weight": "w"}
                weights, *_ = self.unfold(sample, measured, configuration(background=entry, negative_weights="signed", iterations=4, limits=EARLY), background=background)
                self.assertAlmostEqual(weights["weight"][:, -1].sum() / 20_000, 1.0, delta=0.025)
                self.assertAlmostEqual(moments(weights["weight"], sample["t"])[-1, 0], 0.2, delta=0.04)
        extra = events(14, 8000, 0.5, 0.7, 2 * 10 ** 6)  # 4,000 events of weight 1 and 4,000 of weight -1 cancel
        signed = {k: np.r_[sample[k], extra[k]] for k in sample}
        signed["w"] = np.r_[np.ones(24_000), -np.ones(4000)]
        weights, *_ = self.unfold(signed, measured_part(seen), configuration(negative_weights="signed", simulation={"id": "id", "group": "id", "weight": "w"}, limits=EARLY), small=True)
        self.assertTrue((weights["weight"][24_000:] < 0).all())
        np.testing.assert_allclose(moments(weights["weight"], signed["t"]), closed_form(3), atol=0.05)

    def test_a_probability_near_one_stays_finite(self):
        """Measured events in a region of their own: no infinite weight, and the verdict says that the yield went elsewhere."""
        sample, seen = events(15, 4000), events(16, 4000, first_id=10 ** 6)
        seen["r"][:400] += 20
        loose = {"learning_rate": 1.0, "reg_lambda": 0, "min_child_weight": 0, "rounds_of_averages": 12}
        code, report = self.call(sample, measured_part(seen), configuration(training={"rounds": 400, **loose}))
        self.assertEqual((code, report["reason"], self.out.exists()), (3, "ratio-not-finite", False))
        self.assertIn("events of one class only", report["detail"])
        code, report = self.call(sample, measured_part(seen), configuration(training={"rounds": 12, **loose}))
        self.assertEqual((code, report["verdict"]), (3, "inconclusive"))
        self.assertIn("outside the range of the simulation", " ".join(report["reasons"]))
        with np.load(self.out / "weights.npz") as arrays:
            self.assertTrue(np.isfinite(arrays["weight"]).all())
            np.testing.assert_allclose(arrays["weight"].sum(axis=0), 4000, rtol=1e-6)


def inconclusive(case, sample, measured, config, *words, options=(), background=None) -> dict:
    code, report = case.call(sample, measured, config, *options, background=background)
    case.assertEqual((code, report["status"], report["verdict"]), (3, "incomplete", "inconclusive"), report)
    for word in words:
        case.assertIn(word, " ".join(report["reasons"]))
    return report


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class NothingBehindItTests(ToolCase):
    """Inputs for which weights can be computed but mean nothing. All with the default training and the default limits."""

    def quick(self, **changes) -> dict:
        return configuration(**{"iterations": 2, "folds": 2, "histograms": {}, **changes})

    def islands(self, seed: int, number: int, first_id: int = 0) -> dict:
        sample = events(seed, number, first_id=first_id)
        far = np.arange(number) % 2 * 20.0
        return {**sample, "t": sample["t"] + far, "r": sample["r"] + far}

    def test_measured_events_in_a_gap(self):
        """2% of the measured events between two islands of the simulation, first in one feature, then in the corner of a correlated pair."""
        sample, seen = self.islands(17, 20_000), measured_part(self.islands(18, 20_000, 10 ** 6))
        seen["r"][:400] = np.random.default_rng(1).normal(10, 0.5, 400)
        report = inconclusive(self, sample, seen, self.quick(), "where the simulation has almost no event, in r (")
        self.assertNotIn("outside the range", " ".join(report["reasons"]))
        entry = report["support"]["measured_without_simulation"]
        self.assertAlmostEqual(entry["share"], 0.02, delta=0.008)
        self.assertAlmostEqual(entry["smallest_share_found"], 0.015)
        sample, seen = events(17, 20_000), events(18, 20_000, first_id=10 ** 6)
        for seed, table in enumerate((sample, seen)):
            table["s"] = table["r"] + np.random.default_rng(seed).normal(0, 0.3, 20_000)
        seen["r"][:500], seen["s"][:500] = (np.random.default_rng(k).normal(mean, 0.2, 500) for k, mean in ((3, 1.7), (4, -1.7)))
        inconclusive(self, sample, measured_part(seen, "s"), self.quick(detector_features=["r", "s"]), "in s and r (")

    def test_background_explains_measured_events_without_simulation(self):
        rng = np.random.default_rng(19)
        sample, seen = events(20, 10_000), measured_part(events(21, 10_000, first_id=10 ** 6))
        seen = {"id": np.r_[seen["id"], np.arange(1000) + 2 * 10 ** 6], "r": np.r_[seen["r"], rng.normal(8, 0.3, 1000)]}
        background = {"id": np.arange(5000), "r": rng.normal(8, 0.3, 5000), "w": np.full(5000, 0.2)}
        for treatment in ("add-to-simulation", "subtract-from-data"):
            entry = {"treatment": treatment, "file": "background.npz", "id": "id", "group": "id", "weight": "w"}
            self.unfold(sample, seen, self.quick(background=entry, negative_weights="signed"), background=background)
            background_elsewhere = {**background, "r": background["r"] - 8}
            inconclusive(self, sample, seen, self.quick(background=entry, negative_weights="signed"), "almost no event, in r", background=background_elsewhere)

    def test_measured_sample_too_small_or_dominated(self):
        sample, good = events(22, 5000), measured_part(events(23, 5000, first_id=10 ** 6))
        by_weight = {"id": "id", "group": "id", "weight": "w", "kind": "simulation"}
        few = {k: v[:20] for k, v in good.items()}
        inconclusive(self, sample, few, self.quick(), "measured sample (less background and fakes): effective_events 20 is below 100")
        runs = {**good, "run": good["id"] % 4}
        measured = {"id": "id", "group": "run", "kind": "simulation"}
        inconclusive(self, sample, runs, self.quick(measured=measured, folds=1), "measured sample (less background and fakes): effective_events 4 is below 100")
        for share in (0.1, 0.5):
            heavy = {**good, "w": np.r_[share / (1 - share) * 4999, np.ones(4999)]}
            inconclusive(self, sample, heavy, self.quick(measured=by_weight), "measured sample (less background and fakes): ", f"largest_share {share:g} is above 0.05")
        rng = np.random.default_rng(24)
        swamped = {"id": np.arange(10_300) + 10 ** 6, "r": np.r_[good["r"][:300], rng.normal(0, 1, 10_000)]}
        background = {"id": np.arange(10_000), "r": rng.normal(0, 1, 10_000)}
        entry = {"treatment": "add-to-simulation", "file": "background.npz", "id": "id", "group": "id"}
        inconclusive(self, sample, swamped, self.quick(background=entry), "measured sample (less background and fakes): effective_events", background=background)
        self.unfold(sample, {k: v[:1000] for k, v in good.items()}, self.quick())

    def test_lost_events_without_a_declaration(self):
        rng = np.random.default_rng(25)
        sample, seen = events(26, 5000), events(27, 5000, first_id=10 ** 6)
        for table in (sample, seen):
            table["t"], table["r"] = np.exp(table["t"]), np.exp(table["r"])
        lost, passed = rng.random(5000) < 0.3, measured_part(seen)
        for value in (-999.0, -9999.0, -1.0, 9999.0):
            with self.subTest(value):
                self.refused(self.quick(), "detector-level selection", f"r = {value:g}", "simulation.detector_selection",
                             simulation={**sample, "r": np.where(lost, value, sample["r"])}, measured=passed)
        self.refused(self.quick(), "row", simulation={**sample, "r": np.where(lost, np.nan, sample["r"])}, measured=passed)
        self.refused(self.quick(), "particle-level selection", "declare fakes", simulation={**sample, "t": np.where(lost, -999.0, sample["t"])}, measured=passed)
        few = rng.random(5000) < 0.1  # between unmatched_share and support_resolution
        inconclusive(self, {**sample, "r": np.where(few, -5.0, sample["r"])}, passed, self.quick(), "of the simulated weight lies where almost no event was")
        for value in (-5.0, 0.0):  # no usual default
            inconclusive(self, {**sample, "r": np.where(lost, value, sample["r"])}, passed, self.quick(), "of the simulated weight lies where almost no event was")

    def test_a_missing_quantity_of_a_selected_event_is_no_lost_event(self):
        rng = np.random.default_rng(28)
        sample, seen = events(29, 5000), events(30, 5000, first_id=10 ** 6)
        for table in (sample, seen):
            absent = rng.random(5000) < 0.3
            table["s"], table["u"] = np.where(absent, -999.0, rng.exponential(1, 5000)), np.where(absent, -999.0, rng.exponential(1, 5000))
        self.unfold(sample, measured_part(seen, "s"), self.quick(detector_features=["r", "s"], particle_features=["t", "u"]))
        self.unfold(sample, measured_part(seen, "s"), self.quick(detector_features=["s"], limits={"refolding": 1}))  # the measured sample has it too
        config = self.quick(detector_features=["s"], particle_features=["u"], limits={"refolding": 1})
        self.refused(config, "missing_quantity_values", simulation=sample, measured=measured_part(seen, "s"))
        self.unfold(sample, measured_part(seen, "s"), {**config, "missing_quantity_values": [-999]})

    def test_units_and_a_feature_that_is_constant_in_one_sample(self):
        sample, seen = events(31, 5000), measured_part(events(32, 5000, first_id=10 ** 6))
        inconclusive(self, sample, {**seen, "r": seen["r"] * 1000}, self.quick(), "outside the range")
        weightless = {**sample, "w": np.where(sample["r"] > 1, 1e-9, 1.0)}  # events, but no weight
        inconclusive(self, weightless, seen, self.quick(simulation={"id": "id", "group": "id", "weight": "w"}), "almost no event, in r")
        inconclusive(self, sample, {**seen, "r": seen["r"] / 1000}, self.quick(), "of the simulated weight lies")
        report = inconclusive(self, sample, {**seen, "r": np.round(seen["r"], 1)}, self.quick(iterations=4), "the width of r")  # rounded in one sample only
        self.assertNotIn("almost no event", " ".join(report["reasons"]))  # no region is empty, but the trees learn the steps
        self.unfold(sample, {**seen, "r": np.round(seen["r"], 2)}, self.quick())
        for constant_in in (0, 1):
            tables = [{**table, "s": np.random.default_rng(33 + i).normal(size=5000)} for i, table in enumerate((sample, seen))]
            tables[constant_in]["s"] = np.zeros(5000)
            inconclusive(self, *tables, self.quick(detector_features=["r", "s"]), "almost no event")
        _, summary, _ = self.unfold({**sample, "s": np.zeros(5000)}, {**seen, "s": np.zeros(5000)}, self.quick(detector_features=["r", "s"]))
        self.assertIn("s: one value in all events", " ".join(summary["warnings"]))
        _, _, report = self.unfold({**sample, "s": np.full(5000, 0.1)}, {**seen, "s": np.full(5000, 0.1)}, self.quick(detector_features=["r", "s"]))
        self.assertEqual(report["reasons"], [])  # any constant, not only 0

    def test_simulation_too_small(self):
        inconclusive(self, events(34, 400), measured_part(events(35, 20_000, first_id=10 ** 6)), self.quick(), "support_resolution")
        sample = lossy(36, 20_000, 0, 1)
        kept = np.flatnonzero((sample["pass_particle"] == 1) & (sample["pass_detector"] == 1))[60:]
        sample["pass_detector"][kept] = 0
        seen = measured_part(events(37, 5000, first_id=10 ** 6))
        report = inconclusive(self, sample, seen, self.quick(simulation=SELECTIONS, fakes="learned", inefficiency="learned"),
                              "simulated events that pass both selections: effective_events 60")
        self.assertIn("measured sample (less background and fakes): effective_events", " ".join(report["reasons"]))  # nearly all are fakes

    def test_prior_weights_without_support(self):
        sample, seen = events(38, 5000), measured_part(events(39, 5000, first_id=10 ** 6))
        sample["cut"], sample["spike"] = (sample["t"] < 0.5) * 1.0, np.where(sample["t"] > 1, 1e-9, 1.0)
        sample["ten"] = np.full(5000, 10.0)
        config = self.quick()
        report = inconclusive(self, sample, seen, config, "prior weights cut: ", "of the unfolded yield lies where this factor is 0 or below", options=("--prior-weights", "cut"))
        self.assertTrue(all(reason.startswith("prior weights cut") for reason in report["reasons"]))
        inconclusive(self, sample, seen, config, "prior weights spike: ", options=("--prior-weights", "spike"))
        fakes = lossy(40, 5000, 0, 1)
        fakes["ten"] = np.full(len(fakes["id"]), 10.0)
        measured = {k: lossy(41, 5000, 0, 1, 10 ** 6)[k] for k in ("id", "r", "pass_detector")}
        measured = {k: measured[k][measured["pass_detector"] == 1] for k in ("id", "r")}
        _, summary, _ = self.unfold(fakes, measured, self.quick(simulation=SELECTIONS, fakes="prior", inefficiency="learned"), "--prior-weights", "ten")
        for entry in summary["reweighting_validation"]["prior_dependence"]["priors"]["ten"]:
            self.assertAlmostEqual(entry["yield_relative_shift"], 0, delta=1e-6)

    def test_a_shift_of_one_width_does_not_run_away(self):
        """Leaves count effective events; with leaves in units of the mean weight the mean went on to 1.02 to 1.27."""
        for seed, number in ((60, 10_000), (62, 10_000), (64, 5_000)):
            with self.subTest(seed=seed):
                sample, seen = events(seed, number), events(seed + 1, number, 1.0, 1.0, 10 ** 6)
                weights, summary, _ = self.unfold(sample, measured_part(seen), self.quick(iterations=5, folds=5, stopping="converged"))
                self.assertAlmostEqual(moments(weights["weight"], sample["t"])[-1, 0], seen["t"].mean(), delta=0.06)
                self.assertLess(summary["refolding"]["r"]["after"][-1], 3 * summary["refolding"]["r"]["error"])

    def test_a_result_that_still_moves_is_not_converged(self):
        sample, seen = events(82, 10_000), measured_part(events(83, 10_000, 0.8, 1.0, 10 ** 6))
        config = self.quick(folds=5, limits={"refolding_distance": 9}, stopping="converged")
        report = inconclusive(self, sample, seen, config, "not-converged: iteration 2 still changed the mean of t by", "Use more iterations")
        self.assertEqual(len(report["reasons"]), 1, report["reasons"])
        entry = report["convergence"]
        steps = np.abs(np.diff(closed_form(2, 0.8, 1.0), axis=0)) / closed_form(2, 0.8, 1.0)[1, 1]
        self.assertAlmostEqual(entry["features"]["t"]["mean"][1], steps[0, 0], delta=0.03)
        self.assertEqual((entry["moving"], entry["limit"], len(entry["largest_change"])), (True, 0.02, 2))
        _, summary, _ = self.unfold(sample, seen, {**config, "stopping": "early"})
        self.assertIn("not-converged: iteration 2 still changed the mean of t", " ".join(summary["warnings"]))
        _, summary, _ = self.unfold(sample, seen, {**config, "iterations": 6})
        self.assertFalse(summary["convergence"]["moving"])
        wide = {**sample, "v": np.exp(-0.4 * (sample["t"] - 1) ** 2)}  # only this prior still moves
        code, report = self.call(wide, measured_part(events(84, 10_000, 0.0, 1.0, 10 ** 6)), config, "--prior-weights", "v")
        self.assertEqual(code, 3, report)
        self.assertTrue(all(reason.startswith("prior weights v: ") for reason in report["reasons"]), report["reasons"])
        self.assertIn("not-converged", " ".join(report["reasons"]))

    def test_the_change_per_iteration(self):
        """By hand: mean, width and yield, each one alone."""
        t = np.array([-1.0, 1.0] * 5000)
        ones, passed = np.ones(10_000), np.ones(10_000, dtype=bool)
        one = tool.Sample(None, np.arange(10_000), None, ones, passed, passed, np.column_stack([t, 0 * t]), None)
        config = {"limits": tool.LIMITS, "particle_features": ["t", "flat"]}
        tilted = np.where(t > 0, 1.1, 0.9)  # mean 0.1, width sqrt(0.99)
        record, reason = tool.convergence(np, config, one, ones, [ones, tilted], 10_000.0)
        self.assertAlmostEqual(record["features"]["t"]["mean"][1], 0.1 / 0.99 ** 0.5)
        self.assertNotIn("flat", record["features"])
        self.assertIn("the mean of t by 0.101", reason)
        self.assertIsNone(tool.convergence(np, config, one, ones, [tilted, tilted], 10_000.0)[1])
        self.assertIn("the yield by 0.05", tool.convergence(np, config, one, ones, [ones, 1.05 * ones], 10_000.0)[1])
        self.assertIsNone(tool.convergence(np, config, one, ones, [1.05 * ones], 10_000.0)[1])  # the luminosity alone
        spread = np.where(np.arange(10_000) < 5000, 1.0, 3.0) * t
        one.X_particle = spread[:, None]
        outer = np.where(np.abs(spread) > 2, 1.1, 0.9)
        self.assertIn("the width of t", tool.convergence(np, {**config, "particle_features": ["t"]}, one, ones, [ones, outer], 10_000.0)[1])
        record, reason = tool.convergence(np, config | {"particle_features": ["t"]}, one, ones, [ones, 1.05 * ones], 50.0)  # half an error is 0.07
        self.assertGreater(record["limit"], 0.07)
        self.assertIsNone(reason)

    def several(self, seed: int, number: int, features: int, shift: float, first_id: int = 0) -> dict:
        """Independent features, shifted by +shift, -shift, ..."""
        rng = np.random.default_rng(seed)
        t = rng.normal(size=(number, features)) + shift * np.where(np.arange(features) % 2, -1, 1)
        r = t + rng.normal(0, SMEARING, t.shape)
        return {"id": np.arange(first_id, first_id + number), **{f"t{j}": t[:, j] for j in range(features)}, **{f"r{j}": r[:, j] for j in range(features)}}

    def names(self, level: str, features: int) -> list:
        return [f"{level}{j}" for j in range(features)]

    def test_several_features_share_the_trees(self):
        """4 features: 50 trees do not learn all of them at once, the later iterations do. Trees that start anew stop at 0.09 widths."""
        sample, seen = self.several(90, 10_000, 4, 0.4), self.several(91, 10_000, 4, 0.0)
        sample, seen = {**seen, "id": sample["id"]}, {**sample, "id": sample["id"] + 10 ** 6}
        config = self.quick(particle_features=self.names("t", 4), detector_features=self.names("r", 4), iterations=5, folds=5, stopping="converged")
        weights, summary, _ = self.unfold(sample, {k: v for k, v in seen.items() if not k.startswith("t")}, config)
        last = weights["weight"][:, -1]
        for j in range(4):
            self.assertAlmostEqual(last @ sample[f"t{j}"] / last.sum(), seen[f"t{j}"].mean(), delta=0.045)
        self.assertEqual((summary["detector_tests"]["tests"], summary["detector_tests"]["failed"]), (4 * 3 + 6 * 2, 0))
        # a training so short that the last iteration still misses the data, although it hardly moves
        short = {**config, "training": {"rounds": 3, "rounds_of_averages": 3, "learning_rate": 0.03}}
        report = inconclusive(self, sample, {k: v for k, v in seen.items() if not k.startswith("t")}, short, "does not describe the measured sample: ")
        self.assertNotIn("not-converged", " ".join(report["reasons"]))

    def test_two_folds_stay_stable(self):
        """With a training that starts anew the difference between the two folds doubles in every iteration."""
        for backend in ("xgboost", *(["torch"] if HAS_TORCH else [])):
            with self.subTest(backend):
                sample, seen = events(92, 5000), events(93, 5000, 0.5, 1.0, 10 ** 6)
                weights, *_ = self.unfold(sample, measured_part(seen), self.quick(iterations=12, folds=2, backend=backend, limits={"last_change": 0.05}))
                np.testing.assert_allclose(moments(weights["weight"], sample["t"])[[5, 11], 0], seen["t"].mean(), atol=0.06)
                effective = weights["weight"].sum(axis=0) ** 2 / (weights["weight"] ** 2).sum(axis=0)
                self.assertGreater(effective[11], 0.7 * effective[3])

    def level_sample(self, X, weight=None, groups=None) -> "tool.Sample":
        passed = np.ones(len(X), dtype=bool)
        return tool.Sample(None, np.arange(len(X)) if groups is None else groups, None, np.ones(len(X)) if weight is None else weight, passed, passed, X, X)

    def level_tests(self, simulated, measured, background=None, treatment="none", **limits) -> tuple:
        names = self.names("r", simulated.X_detector.shape[1])
        config = {"limits": {**tool.LIMITS, **limits}, "detector_features": names, "particle_features": names,
                  "background": "none" if background is None else {"treatment": treatment}}
        return tool.detector_tests(np, config, simulated, simulated.weight, measured, background)

    def test_a_constant_feature_does_not_tell_two_samples_apart(self):
        """sci-fix CONSTANT-FEATURE-DETECTOR-TESTS, independent implementation: the Kolmogorov-Smirnov test of SciPy gives equal constants p = 1. Before, the
        error of their mean was a rounding error, so equal constants were 60 and more errors apart. Another constant is still found."""
        from scipy.stats import ks_2samp
        rng = np.random.default_rng(5)
        first, second, weight = rng.normal(size=20000), rng.normal(size=5000), rng.uniform(0.5, 1.5, 20000)
        for value in (0.1, 1 / 3, 0.5, 91.2, 1e5 + 0.1):
            for other in (value, 1.01 * value):
                X, Y = np.column_stack([first, np.full(20000, value)]), np.column_stack([second, np.full(5000, other)])
                found, _ = self.level_tests(self.level_sample(X, weight), self.level_sample(Y), detector_error_rate=1e-3)
                with self.subTest(value=value, other=other):
                    self.assertEqual(found["failed"] == 0, ks_2samp(X[:, 1], Y[:, 1]).pvalue == 1)
                    self.assertIsNone(found["smallest_particle_shift_found"][self.names("r", 2)[1]])
            constant, moving = np.full(20000, value), value + rng.normal(size=20000)
            for X, Y in ((constant, moving[:5000]), (moving, constant[:5000])):  # one value in one sample only: its mean is still tested
                found, _ = self.level_tests(self.level_sample(np.column_stack([first, X]), weight), self.level_sample(np.column_stack([second, Y])))
                (mean,) = [entry for entry in found["results"] if entry["test"] == f"the mean of {self.names('r', 2)[1]}"]
                self.assertGreater(mean["error"], 0.005)  # the scatter of the sample that varies
                if X is constant:
                    self.assertIsNone(found["smallest_particle_shift_found"][self.names("r", 2)[1]])

    def test_two_different_constants_always_fail(self):
        """Before, the mean was tested only if rounding gave it an error above 0, and the cells miss a simulated constant above the measured one."""
        rng = np.random.default_rng(2)
        first, second, spread = rng.normal(size=4096), rng.normal(size=1024), rng.uniform(0.5, 1.5, 4096)
        for weight in (np.ones(4096), spread):
            for simulated, measured in ((0.5, 0.25), (0.25, 0.5), (1.0, 0.0), (0.0, 1.0), (91.2, 0.1), (0.5, 0.5), (0.0, 0.0), (0.1, 0.1)):
                X, Y = np.column_stack([first, np.full(4096, simulated)]), np.column_stack([second, np.full(1024, measured)])
                found, reasons = self.level_tests(self.level_sample(X, weight), self.level_sample(Y), detector_error_rate=1e-3)
                with self.subTest(simulated=simulated, measured=measured):
                    self.assertEqual(found["failed"] > 0, simulated != measured, found["results"])
                    self.assertEqual("one value in each sample" in " ".join(reasons), simulated != measured)
                    json.dumps(found, allow_nan=False)

    def test_a_constant_feature_never_moves(self):
        """The mean of a constant is the same in every iteration. Before, its change in units of its width was a ratio of two rounding errors, up to 3."""
        rng, judged = np.random.default_rng(1), 0
        for _ in range(300):
            rows, value = int(rng.integers(100, 3000)), float(rng.choice([0.1, 1 / 3, 91.2, 1e5 + 0.1, rng.uniform(0, 100)]))
            sample = self.level_sample(np.column_stack([rng.normal(size=rows), np.full(rows, value)]), rng.uniform(0.5, 1.5, rows))
            config = {"particle_features": ["t", "constant"], "limits": tool.LIMITS}
            record, _ = tool.convergence(np, config, sample, sample.weight, [rng.uniform(0.8, 1.2, rows) for _ in range(3)], 1e4)
            self.assertIn("t", record["features"])
            judged += "constant" in record["features"]
        self.assertEqual(judged, 0)

    def test_the_tests_at_detector_level_by_hand(self):
        rng = np.random.default_rng(94)
        X, Y, weight = rng.normal(size=(4000, 2)), rng.normal(size=(3000, 2)), rng.choice([0.5, 2.0], 4000)
        Y[:, 1] = 0.6 * Y[:, 0] + 0.8 * Y[:, 1]
        report, reasons = self.level_tests(self.level_sample(X, weight), self.level_sample(Y))
        found = {entry["test"]: entry for entry in report["results"]}
        self.assertEqual(len(found), 2 * 3 + 2)
        first, second = np.average(X, axis=0, weights=weight), Y.mean(axis=0)
        error = np.sqrt((weight ** 2 @ (X - first) ** 2) / weight.sum() ** 2 + Y.var(axis=0) / 3000)
        for j in range(2):
            entry = found[f"the mean of r{j}"]
            self.assertAlmostEqual(entry["difference"], first[j] - second[j])
            self.assertAlmostEqual(entry["error"], error[j])
            self.assertAlmostEqual(entry["limit"], 0.05 / 2 / 2)
            self.assertAlmostEqual(found[f"the width of r{j}"]["limit"], 0.05 / 2 / 6)
            self.assertAlmostEqual(found[f"the width of r{j}"]["error"], (1 / 3000 / 2 + (weight ** 2).sum() / weight.sum() ** 2 / 2) ** 0.5, delta=0.002)
            self.assertAlmostEqual(report["smallest_shift_found"][f"r{j}"], (2.4977 + 1.28) * error[j] / Y[:, j].std(), places=3)
        self.assertEqual(report["failed"], 2)  # only the pair shows the correlation
        self.assertIn("r1 and r0", reasons[0])
        self.assertLess(found["the covariance of r1 and r0"]["probability"], 1e-9)
        self.assertLess(found["the shares in cells of r1 and r0"]["probability"], 1e-9)
        # counts in cells by hand, equal weights
        report, _ = self.level_tests(self.level_sample(X[:, :1]), self.level_sample(Y[:, :1]))
        cells = report["results"][-1]
        edges = [-np.inf, *np.quantile(Y[:, 0], np.linspace(0, 1, 11)[1:-1]), np.inf]
        a, b = np.histogram(X[:, 0], edges)[0] / 4000, np.histogram(Y[:, 0], edges)[0] / 3000
        covariance = (np.diag(a) - np.outer(a, a)) / 4000 + (np.diag(b) - np.outer(b, b)) / 3000
        self.assertEqual(cells["degrees_of_freedom"], 9)
        self.assertAlmostEqual(cells["chi_square"], float((a - b)[1:] @ np.linalg.solve(covariance[1:, 1:], (a - b)[1:])), places=6)
        # two peaks with the mean and the width of the data: only the cells differ
        peaks = np.where(rng.random((4000, 1)) < 0.5, -0.9, 0.9) + rng.normal(0, 0.19 ** 0.5, (4000, 1))
        report, reasons = self.level_tests(self.level_sample(peaks), self.level_sample(rng.normal(size=(4000, 1))))
        self.assertIn("the shares in cells of r0", reasons[0])
        # rows of one group are one event
        groups = np.repeat(np.arange(400), 10)
        copies = self.level_tests(self.level_sample(np.repeat(X[:400], 10, axis=0), groups=groups), self.level_sample(Y))[0]["results"][0]
        self.assertAlmostEqual(copies["error"], (X[:400, 0].var() / 400 + Y[:, 0].var() / 3000) ** 0.5)

    def test_background_in_the_tests_at_detector_level(self):
        rng = np.random.default_rng(95)
        X, Y = rng.normal(size=(8000, 1)), np.r_[rng.normal(size=(8000, 1)), rng.normal(3, 0.5, (2000, 1))]
        background = self.level_sample(rng.normal(3, 0.5, (8000, 1)), np.full(8000, 0.25))
        for treatment in ("add-to-simulation", "subtract-from-data"):
            for scale in (1.0, 3.0):  # the scale of the simulation is free, that of the background is not
                simulated = self.level_sample(X, np.full(8000, scale))
                self.assertEqual(self.level_tests(simulated, self.level_sample(Y), background, treatment)[1], [], (treatment, scale))
        self.assertTrue(self.level_tests(self.level_sample(X), self.level_sample(Y))[1])

    def test_rates_of_the_tests_at_detector_level(self):
        """Independent samples: false alarms near 5%, and the stated smallest shift is found in about 9 of 10."""
        alarms = found = 0
        for seed in range(150):
            rng = np.random.default_rng([96, seed])
            X, Y = rng.normal(size=(1500, 3)), rng.normal(size=(1500, 3))
            report, _ = self.level_tests(self.level_sample(X), self.level_sample(Y))
            alarms += report["failed"] > 0
            Y[:, 2] -= report["smallest_shift_found"]["r2"] * Y[:, 2].std()
            found += self.level_tests(self.level_sample(X), self.level_sample(Y))[0]["failed"] > 0
        self.assertLess(alarms, 17)
        self.assertGreater(alarms, 0)
        self.assertGreater(found, 118)

    def test_a_check_that_can_see_little_says_so(self):
        rng = np.random.default_rng(97)
        few = [self.level_sample(rng.normal(size=(300, 1))) for _ in range(2)]
        self.assertIn("too small to check the result at detector level", self.level_tests(*few)[1][0])
        sample, seen = events(98, 4000), measured_part(events(99, 8000, first_id=10 ** 6))
        sample["u"] = rng.normal(size=4000)  # nothing measured follows it
        sample["s"], seen["s"] = 0.25 * sample["t"] + rng.normal(size=4000), rng.normal(0, 1.03, 8000)
        _, summary, _ = self.unfold(sample, {k: seen[k] for k in ("id", "s")}, self.quick(particle_features=["t", "u"], detector_features=["s"]), small=True)
        text = " ".join(summary["warnings"])
        self.assertIn("u: none, no detector-level feature follows it", text)
        self.assertIn("t: from 0.", text)
        shifts = summary["detector_tests"]["smallest_particle_shift_found"]
        self.assertIsNone(shifts["u"])
        self.assertAlmostEqual(shifts["t"], summary["detector_tests"]["smallest_shift_found"]["s"] * 1.03 / 0.25, delta=0.06)

    def test_a_simulation_smaller_than_the_data_needs_replicas(self):
        text = FEWER
        sample, seen = events(110, 3000), measured_part(events(111, 3000, first_id=10 ** 6))
        _, summary, report = self.unfold(sample, seen, self.quick())  # the same number is enough
        self.assertNotIn(text, " ".join(summary["warnings"]))
        self.assertEqual((report["ok_covers"], summary["ok_covers"]), (tool.OK_COVERS,) * 2)
        fewer = {k: v[1:] for k, v in sample.items()}
        report = inconclusive(self, fewer, seen, self.quick(), text + " (2999) than the measured sample (3000)", "bootstrap.replicas")
        self.assertEqual(len(report["reasons"]), 1)
        inconclusive(self, fewer, seen, self.quick(bootstrap={"replicas": 2, "sources": ["measured"]}), text)
        for sources in (["simulation"], ["measured", "simulation"]):
            _, summary, _ = self.unfold(fewer, seen, self.quick(bootstrap={"replicas": 2, "sources": sources}))
            self.assertIn(text, " ".join(summary["warnings"]))
            self.assertIn("With 2 replicas this scatter is itself uncertain by about 71%", " ".join(summary["warnings"]))
        # the weights count, not the rows: 6,000 rows of 3,600 effective events
        weighted = {**events(112, 6000), "w": np.tile([0.1, 1.1, 0.6], 2000) ** 2}
        size = weighted["w"].sum() ** 2 / (weighted["w"] ** 2).sum()
        config = self.quick(simulation={"id": "id", "group": "id", "weight": "w"})
        for number, small in ((int(size) - 50, False), (int(size) + 50, True)):
            partner = measured_part(events(113, number, first_id=10 ** 6))
            if small:
                inconclusive(self, weighted, partner, config, text)
            else:
                self.unfold(weighted, partner, config)

    def test_a_prior_that_does_not_reach_the_data_is_named(self):
        sample, seen = events(100, 10_000), measured_part(events(101, 10_000, first_id=10 ** 6))
        sample["v"] = np.exp(-0.5 * (sample["t"] - 0.7) ** 2)
        report = inconclusive(self, sample, seen, self.quick(limits={"refolding_distance": 9}), "prior weights v: after the last iteration the reweighted simulation does "
                              "not describe the measured sample", options=("--prior-weights", "v"))
        self.assertTrue(all(reason.startswith("prior weights v") for reason in report["reasons"]), report["reasons"])

    def test_the_training_goes_on_from_the_start(self):
        rng = np.random.default_rng(102)
        X, start = rng.normal(size=(3000, 1)).astype(np.float32), rng.normal(size=3000)
        label, weight, groups = 1 / (1 + np.exp(-start)), np.ones(3000), np.arange(3000)  # the start is the answer: nothing to learn
        for sign in (1, -1):  # -1: the way through the gradient
            weight[:10] = sign
            trainer = tool.XgboostTrainer({**tool.TRAINING["xgboost"], "subsample": 1.0}, 1)
            np.testing.assert_allclose(trainer.margin(trainer.fit(X, label, weight, groups, 1, start, True), X, start), start, atol=1e-3)
        with mock.patch.object(trainer.xgboost, "train") as train:
            for average, rounds in ((False, 50), (True, 100)):
                trainer.fit(X, label, np.abs(weight), groups, 1, start, average)
                self.assertEqual(train.call_args.args[2], rounds)

    def test_iterations_that_move_away_from_the_data(self):
        sample, seen = events(60, 10_000), measured_part(events(61, 10_000, 1.0, 1.0, 10 ** 6))
        noisy = {"rounds": 300, "min_child_weight": 0.1, "max_depth": 6}
        report = inconclusive(self, sample, seen, self.quick(iterations=5, folds=5, training=noisy), "moves away from the measured r again")
        entry = report["refolding"]["r"]
        self.assertEqual(entry["smallest_at_iteration"], int(np.argmin(entry["after"])) + 1)
        self.assertIn(5, entry["risen_at_iterations"])
        inconclusive(self, sample, seen, self.quick(training={"rounds": 5}), "does not describe the measured r")  # stopped too early

    def test_a_rise_below_one_error_is_no_drift(self):
        r = np.random.default_rng(80).normal(size=(4000, 1))
        ones, passed = np.ones(4000), np.ones(4000, dtype=bool)
        one, other = (tool.Sample(None, np.arange(4000), None, ones, passed, passed, None, r) for _ in range(2))
        config = {"limits": tool.LIMITS, "detector_features": ["r"], "background": "none"}
        for size, found in ((0.03, False), (0.12, True)):  # distances of about 0.012 and 0.05; one error is 0.022
            nominal = [np.ones(4000), 1 + size * np.sign(r[:, 0])]
            record, reasons = tool.refolding(np, config, one, ones, other, None, nominal, 4000.0)
            self.assertEqual("risen_at_iterations" in record["r"], found, record)
            self.assertEqual(any("moves away" in text for text in reasons), found)

    def test_the_weight_of_an_event_in_a_leaf(self):
        label = np.array([0.0, 0.0, 0.0, 0.0, 1.0, 1.0])
        self.assertEqual(tool.XgboostTrainer.weight_of_an_event(np.full(6, 3.0), label), 1)
        weight = np.array([1.0, 1.0, 1.0, 5.0, 2.0, 2.0])
        self.assertAlmostEqual(tool.XgboostTrainer.weight_of_an_event(weight, label), 28 * 4 / 64)
        trainer = tool.XgboostTrainer({**tool.TRAINING["xgboost"], "min_child_weight": 10}, 1)
        with mock.patch.object(trainer.xgboost, "train") as train:  # the trees get the limit in effective events
            trainer.fit(np.arange(6.0)[:, None], label, weight, np.arange(6), 0)
        self.assertAlmostEqual(train.call_args.args[0]["min_child_weight"], 10 * 28 * 4 / 64)

    def test_many_equal_values_at_the_edge_are_no_empty_region(self):
        """Exact zeros in both samples; the first other value differs between them."""
        def zeros(seed, share, features):
            rng = np.random.default_rng(seed)
            return np.where(rng.random((8000, features)) < share, 0.0, rng.exponential(1, (8000, features)))
        for share, features in ((0.3, 1), (0.05, 2), (0.3, 2)):
            for seed in range(3):
                with self.subTest(share=share, features=features, seed=seed):
                    self.assertEqual(self.support(zeros(seed, share, features), zeros(seed + 100, share, features))[1], [])
        self.assertTrue(self.support(zeros(1, 0, 1), zeros(2, 0.3, 1))[1])  # in the measured sample only
        for steps in ((5, 10), (10, 5)):  # rounded to 0.2 in one sample and to 0.1 in the other: the larger cell counts
            draws = (np.random.default_rng(k).normal(size=(8000, 1)) for k in (5, 6))
            self.assertEqual(self.support(*(np.round(x * n) / n for x, n in zip(draws, steps)))[1], [])

    def support(self, simulated, measured) -> tuple:
        ones = [np.ones(len(X)) for X in (simulated, measured)]
        one, other = (tool.Sample(None, np.arange(len(X)), None, w, w > 0, w > 0, None, X.astype(np.float32)) for X, w in zip((simulated, measured), ones))
        config = {"limits": tool.LIMITS, "detector_features": [f"r{j}" for j in range(simulated.shape[1])], "seed": 0}
        return tool.judge_support(np, config, one, ones[0], other, None)

    def test_the_stated_smallest_share_is_found(self):
        """Between 2,000 and 20,000 events, where the events at the edge of the group matter."""
        for number in (2000, 4000, 5000, 6000, 8000, 10_000, 14_000):
            found = 0
            for seed in range(10):
                rng = np.random.default_rng([seed, number])
                simulated, measured = (np.where(rng.random(number) < 0.5, 0, 20) + rng.normal(0, 1.1, number) for _ in range(2))
                share = max(0.015, 0.01 + 60 / number, 80 / number)
                inside = rng.random(number) < share
                measured[inside] = rng.normal(10, 0.5, inside.sum())
                record, reasons = self.support(simulated[:, None], measured[:, None])
                self.assertAlmostEqual(record["measured_without_simulation"]["smallest_share_found"], share)
                found += bool(reasons)
            self.assertGreaterEqual(found, 9, number)

    def test_a_repeated_value_at_particle_level_must_be_declared(self):
        sample, seen = events(70, 10_000), measured_part(events(71, 12_000, first_id=10 ** 6))
        fakes = events(72, 2000, first_id=10_000)
        for value in (-5.0, 0.0):  # events without a particle level, none declared
            table = {k: np.r_[sample[k], fakes[k]] for k in sample}
            table["t"][10_000:] = value
            report = inconclusive(self, table, seen, self.quick())
            self.assertIn(f"2000 simulated event(s), 0.167 of the weight, hold one repeated value in every particle-level feature (t = {value:g})",
                          " ".join(report["reasons"]))
            _, summary, _ = self.unfold(table, seen, self.quick(missing_quantity_values=[value]))
            self.assertNotIn("repeated value", " ".join(summary["warnings"]))
        few = {**sample, "t": np.where(np.arange(10_000) < 60, -5.0, sample["t"])}  # 0.6%, below repeated_share
        _, summary, _ = self.unfold(few, measured_part(events(71, 10_000, first_id=10 ** 6)), self.quick())
        self.assertIn("60 simulated event(s)", " ".join(summary["warnings"]))
        rng = np.random.default_rng(73)
        for t in (rng.poisson(6, 10_000), rng.integers(0, 3, 10_000), np.round(rng.normal(size=10_000), 1)):  # counts, codes, rounded numbers
            tables = [{"id": np.arange(10_000) + k * 10 ** 6, "t": t.astype(float), "r": t + rng.normal(0, 0.5, 10_000)} for k in (0, 1)]
            _, summary, _ = self.unfold(tables[0], measured_part(tables[1]), self.quick())
            self.assertNotIn("repeated value", " ".join(summary["warnings"]))

    def test_detector_level_without_relation_to_the_particle_level(self):
        sample = events(42, 5000)
        sample["t"] = sample["t"][::-1].copy()
        inconclusive(self, sample, measured_part(events(43, 5000, 0.5, 0.8, 10 ** 6)), self.quick(), "is no closer to the measured r than before")


@unittest.skipUnless(HAS_XGBOOST, "xgboost not installed")
class RunTests(ToolCase):
    def test_one_event_with_most_of_the_weight_is_inconclusive(self):
        sample = {**events(20, 3000), "w": np.ones(3000)}
        sample["w"][5] = 2000.0
        code, report = self.call(sample, measured_part(events(21, 3000, first_id=10 ** 6)), configuration(simulation={"id": "id", "group": "id", "weight": "w"}))
        self.assertEqual((code, report["status"], report["verdict"]), (3, "incomplete", "inconclusive"))
        for word in ("iteration 1", "iteration 3", "effective_events", "largest_share"):
            self.assertIn(word, " ".join(report["reasons"]))
        self.assertTrue((self.out / "weights.npz").is_file())
        self.assertEqual([entry["enough_events"] for entry in report["checks"]], [False] * 3)

    def test_the_effective_number_counts_groups(self):
        """3,000 rows in 30 groups are at most 30 effective events."""
        sample = events(22, 3000)
        sample["run"] = sample["id"] // 100
        code, report = self.call(sample, measured_part(events(23, 3000, first_id=10 ** 6)), configuration(simulation={"id": "id", "group": "run"}))
        self.assertEqual(code, 3)
        self.assertLessEqual(report["checks"][0]["effective_events"], 30)

    def test_no_event_is_scored_by_a_model_that_saw_its_group(self):
        sample = events(24, 600)
        sample["run"] = sample["id"] // 4
        seen_rows, scored = [], []

        class Recorder(tool.XgboostTrainer):
            def fit(self, X, label, weight, groups, *rest):
                model = super().fit(X, label, weight, groups, *rest)
                seen_rows.append((model, set(X[:, 0].tolist())))
                return model

            def margin(self, model, X, start=None):
                scored.append(({x for m, rows in seen_rows if m is model for x in rows}, set(X[:, 0].tolist())))
                return super().margin(model, X, start)
        with mock.patch.object(tool, "XgboostTrainer", Recorder):
            self.unfold(sample, measured_part(events(25, 600, first_id=10 ** 6)), configuration(
                simulation={"id": "id", "group": "run"}, iterations=1, limits=SMALL), small=True)
        self.assertTrue(scored)
        group = {np.float32(v): g for level in "tr" for v, g in zip(sample[level], sample["run"])}
        for trained, applied in scored:
            self.assertFalse(trained & applied)
            self.assertFalse({group[v] for v in map(np.float32, trained) if v in group} & {group[v] for v in map(np.float32, applied) if v in group})

    def test_folds_are_those_of_make_grouped_splits(self):
        sample = events(26, 300)
        sample["run"], sample["block"] = sample["id"] // 20, sample["id"] % 2
        by_group = {"id": "id", "group": ["run", "block"]}
        measured = measured_part(events(27, 300, first_id=10 ** 6))
        arguments = self.write(sample, measured, configuration(simulation=by_group))
        manifest = self.folder / "folds.json"
        subprocess.run([sys.executable, "-B", str(ROOT / "skills/hep-ml/scripts/make_grouped_splits.py"), arguments[1], "--id-column", "id", "--group-column",
                        "run", "block", "--folds", "3", "--mode", "hash", "--salt", "omnifold", "--case-sensitive", "--out", str(manifest)], check=True, capture_output=True, timeout=300)
        limits = {**SMALL, "largest_share": 1}
        first, *_ = self.unfold(sample, measured, configuration(simulation=by_group, limits=limits), small=True)
        second, summary, _ = self.unfold(sample, measured, configuration(simulation={"id": "id", "fold_manifest": "folds.json"}, limits=limits), small=True)
        np.testing.assert_array_equal(first["weight"], second["weight"])
        self.assertEqual(summary["grouping_key"], "groups of the fold manifest")
        third, *_ = self.unfold(sample, measured, configuration(simulation=by_group, limits=limits, fold_salt="other"), small=True)
        self.assertFalse(np.array_equal(first["weight"], third["weight"]))
        self.refused(configuration(simulation={"id": "id", "fold_manifest": "folds.json"}), "not in folds.json", simulation=events(1, 60, first_id=5000))
        self.refused(configuration(folds=4, simulation={"id": "id", "fold_manifest": "folds.json"}), "folds is 4", simulation=sample)

    def test_members_replicas_and_priors(self):
        sample = events(28, 1500)
        sample["v"] = np.exp(0.5 * sample["t"])
        sample["constant"] = np.full(1500, 7.0)
        config = configuration(iterations=2, members=3, bootstrap={"replicas": 4}, folds=2, training={"rounds": 20}, limits=EARLY)
        weights, summary, report = self.unfold(sample, measured_part(events(29, 1500, 0.2, 0.8, 10 ** 6)), config, "--prior-weights", "v", "constant")
        self.assertEqual({k: v.shape for k, v in weights.items() if v.ndim > 1},
                         {"weight": (1500, 2), "member_weight": (1500, 3, 2), "replica_weight": (1500, 4, 2), "prior_variation_weight": (1500, 2, 2)})
        np.testing.assert_allclose(weights["member_weight"].mean(axis=1), weights["weight"], rtol=1e-5)
        self.assertGreater(np.abs(weights["member_weight"][:, 0] - weights["member_weight"][:, 1]).max(), 1e-4)
        zero = (weights["replica_weight"] == 0).all(axis=2).mean(axis=0)
        np.testing.assert_allclose(zero, np.exp(-1), atol=0.06)
        entries = self.histograms()["iterations"]
        for i, entry in enumerate(entries):
            contents = np.array([np.histogram(sample["t"], EDGES, weights=weights["replica_weight"][:, r, i].astype(float))[0] for r in range(4)])
            np.testing.assert_allclose(entry["replica_covariance"], np.cov(contents, rowvar=False), rtol=1e-3, atol=1e-2)
            np.testing.assert_allclose(entry["contents"], np.histogram(sample["t"], EDGES, weights=weights["weight"][:, i])[0], rtol=1e-9)
            np.testing.assert_allclose(entry["prior_shift"]["constant"], 0, atol=0.05)  # a constant factor is no other prior
            self.assertGreater(max(map(abs, entry["prior_shift"]["v"])), 1)
            filled = np.histogram(sample["t"], EDGES, weights=weights["prior_variation_weight"][:, 0, i])[0]
            np.testing.assert_allclose(entry["prior_shift"]["v"], filled - entry["contents"], atol=1e-2)
            self.assertAlmostEqual(weights["prior_variation_weight"][:, 0, i].sum(), 1500, delta=1)  # the ratios times the varied weights, not the nominal ones
        self.assertIn("rank 3", " ".join(report["warnings"]))
        self.assertEqual(summary["trainings"], 2 * 2 * 2 * (3 + 4 + 2 * 3))
        self.assertEqual(set(summary["reweighting_validation"]["prior_dependence"]["priors"]), {"v", "constant"})

    def test_poisson_numbers_go_by_group_and_not_by_row(self):
        groups = np.array([5, 5, 9, 2, 9])
        order = np.array([3, 0, 4, 1, 2])
        drawn = tool.poisson_weights(np, 1, "poisson-measured", 0, groups)
        self.assertEqual((drawn[0], drawn[2]), (drawn[1], drawn[4]))
        np.testing.assert_array_equal(tool.poisson_weights(np, 1, "poisson-measured", 0, groups[order]), drawn[order])
        many = np.arange(5000)
        first, second = (tool.poisson_weights(np, 1, stream, 0, many) for stream in ("poisson-measured", "poisson-simulation"))
        self.assertLess(abs(np.corrcoef(first, second)[0, 1]), 0.06)
        self.assertAlmostEqual(first.mean(), 1, delta=0.06)

    def test_sources_of_the_bootstrap(self):
        sample = events(30, 1000)
        weights, *_ = self.unfold(sample, measured_part(events(31, 1000, first_id=10 ** 6)), configuration(
            iterations=1, bootstrap={"replicas": 2, "sources": ["measured"]}, training={"rounds": 5, "subsample": 1.0}))  # no other random number is left
        self.assertGreater(weights["replica_weight"].min(), 0)
        self.assertFalse(np.array_equal(weights["replica_weight"][:, 0], weights["replica_weight"][:, 1]))

    def test_same_seed_same_result(self):
        sample, measured = events(32, 1000), measured_part(events(33, 1000, first_id=10 ** 6))
        found = [self.unfold(sample, measured, configuration(seed=seed))[0]["weight"] for seed in (1, 1, 2)]
        np.testing.assert_array_equal(found[0], found[1])
        self.assertFalse(np.array_equal(found[0], found[2]))

    def test_closure_run_and_artifact(self):
        sample = events(34, 6000)
        _, summary, _ = self.unfold(sample, measured_part(events(35, 6000, 0.2, 0.8, 10 ** 6)), configuration(closure=True, iterations=2, limits=EARLY))
        closure = summary["reweighting_validation"]["closure"]
        self.assertEqual(closure["status"], "ran")
        for entry in closure["iterations"]:
            self.assertAlmostEqual(entry["yield_over_truth"], 1, delta=1e-6)
            self.assertLess(entry["largest_relative_difference"], 0.15)
            self.assertGreater(entry["largest_relative_difference"], 0)
        self.assertEqual(set(summary["reweighting_validation"]), {*RESULT, "closure", "prior_dependence", "unmatched_events"})
        block = self.artifact()["extension"]["reweighting_validation"]
        self.assertEqual((block["closure"]["status"], block["run_status"], block["verdict"], block["reasons"]), ("ran", "ok", "ok", []))

    def artifact(self) -> dict:
        """The ml-artifact that write_ml_artifact.py makes of the last run; the contract check of the writer must pass."""
        path = self.folder / "artifact.json"
        done = subprocess.run([sys.executable, "-B", str(ROOT / "skills/hep-ml/scripts/write_ml_artifact.py"), "--run-summary", str(self.out / "run_summary.json"),
                               "--out", str(path)], capture_output=True, text=True, timeout=300)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual([f for f in json.loads(done.stdout)["findings"] if f.get("severity", f.get("level")) == "error"], [])
        return json.loads(path.read_text())

    def test_the_artifact_of_an_inconclusive_run_says_so(self):
        """The writer copies the block reweighting_validation only, so the verdict, its reasons and the warnings must stand in it."""
        sample, seen = events(120, 1500), measured_part(events(121, 3000, 0.2, 0.8, 10 ** 6))
        report = inconclusive(self, sample, seen, configuration(limits=EARLY), FEWER)
        self.assertTrue(report["warnings"])  # stopping is declared early
        block = self.artifact()["extension"]["reweighting_validation"]
        self.assertEqual({k: block.get(k) for k in RESULT}, {"run_status": "incomplete", **{k: report[k] for k in RESULT if k != "run_status"}})
        self.assertEqual(json.loads((self.out / "run_summary.json").read_text())["run_status"], "incomplete")

    def test_an_early_iteration_has_no_verdict_of_its_own(self):
        """Enough events in every iteration says nothing about the result there: a run that ends at the first one is inconclusive."""
        sample, seen = events(122, 4000), measured_part(events(123, 4000, 1.0, 1.0, 10 ** 6))
        found = {}
        for iterations in (4, 1):
            weights, summary, report = self.unfold(sample, seen, configuration(iterations=iterations), code=3)
            for checks in (summary["checks"], report["checks"]):
                self.assertEqual([entry["enough_events"] for entry in checks], [True] * iterations)
                self.assertFalse(any("verdict" in entry for entry in checks))
            found[iterations] = weights["weight"][:, 0], " ".join(report["reasons"])
        np.testing.assert_array_equal(found[4][0], found[1][0])
        self.assertIn("does not describe the measured sample", found[1][1])
        self.assertIn("last iteration", tool.OK_COVERS)

    def test_a_closure_run_that_fails_keeps_the_result(self):
        sample = events(44, 3000)
        run = tool.Unfolding.run

        def stopped(unfolding, simulation, *rest, **named):
            if len(simulation) < 3000:
                raise tool.Unfinished("incomplete", verdict="inconclusive", reason="no-net-weight", detail="step 1")
            return run(unfolding, simulation, *rest, **named)
        with mock.patch.object(tool.Unfolding, "run", stopped):
            weights, summary, report = self.unfold(sample, measured_part(events(45, 3000, first_id=10 ** 6)), configuration(closure=True, iterations=1))
        self.assertEqual(len(weights["weight"]), 3000)
        self.assertEqual(summary["reweighting_validation"]["closure"], {"status": "not-run", "reason": "no-net-weight: step 1"})
        self.assertIn("closure run did not end", " ".join(report["warnings"]))

    def test_the_part_outside_the_edges_is_given(self):
        sample = {**events(46, 3000), "k": np.random.default_rng(47).normal(0, 1, 3000)}
        weights, _, report = self.unfold(sample, measured_part(events(48, 3000, first_id=10 ** 6)), configuration(
            iterations=1, histograms={"k": {"column": "k", "edges": [0, 0.5, 2]}}))
        self.assertIn("k is no particle feature", " ".join(report["warnings"]))
        self.assertIn("outside its edges", " ".join(report["warnings"]))
        share = weights["weight"][sample["k"] < 0].sum() / weights["weight"].sum()
        self.assertAlmostEqual(self.histograms()["iterations"][0]["outside_edges"]["k"]["below"], share)

    def test_the_halves_of_the_closure_share_no_group(self):
        rows, names = 400, [str(i // 4) for i in range(400)]
        passed = np.ones(rows, dtype=bool)
        code = np.array([int(name) for name in names])
        marker = np.arange(rows, dtype=np.float32)[:, None]
        sample = tool.Sample(None, code, code % 3, np.ones(rows), passed, code % 2 == 0, marker, marker)
        simulated, pseudo, rest, truth = tool.closure_samples(np, sample, None, {"simulation": names}, "a")
        self.assertIsNone(rest)
        self.assertEqual(sorted([*simulated.X_particle[:, 0], *truth.X_particle[:, 0]]), list(range(rows)))
        self.assertFalse(set(simulated.groups) & set(truth.groups))
        self.assertGreater(min(len(simulated), len(truth)), 100)
        self.assertEqual(sorted(pseudo.X_detector[:, 0]), sorted(truth.X_particle[truth.detector][:, 0]))

    def test_same_events_in_two_folds_are_reported(self):
        sample = events(36, 300)
        arguments = self.write(sample, measured_part(sample), configuration())
        subprocess.run([sys.executable, "-B", str(ROOT / "skills/hep-ml/scripts/make_grouped_splits.py"), arguments[1], "--id-column", "id", "--group-column", "id",
                        "--folds", "3", "--seed", "4", "--out", str(self.folder / "folds.json")], check=True, capture_output=True, timeout=300)
        _, summary, _ = self.unfold(sample, measured_part(sample), configuration(simulation={"id": "id", "fold_manifest": "folds.json"}, limits=SMALL))
        self.assertIn("in two tables in different folds", " ".join(summary["warnings"]))

    def test_nothing_is_overwritten_and_nothing_half_written(self):
        sample, measured = events(37, 300), measured_part(events(38, 300, first_id=1000))
        arguments = self.write(sample, measured, configuration())
        self.out.mkdir()
        (self.out / "kept.txt").write_text("kept")
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(tool.main(arguments), 2)
        self.assertIn("nothing is overwritten", printed.getvalue())
        config = configuration(iterations=100, members=50, bootstrap={"replicas": 50})
        announced = ("import sys\nimport omnifold_train as tool\ntrain = tool.Unfolding.run\n"
                     "def run(*given, **named):\n    print('training', file=sys.stderr, flush=True)\n    return train(*given, **named)\n"
                     "tool.Unfolding.run = run\nsys.exit(tool.main(sys.argv[1:]))")
        unfolding_run = subprocess.Popen([sys.executable, "-B", "-c", announced, *self.write(sample, measured, config)], stdout=subprocess.PIPE,
                                         stderr=subprocess.PIPE, text=True, env={**os.environ, "PYTHONPATH": str(Path(tool.__file__).parent)})
        while (line := unfolding_run.stderr.readline()) and line != "training\n":
            pass
        self.assertEqual(line, "training\n")
        unfolding_run.send_signal(signal.SIGTERM)
        printed, errors = unfolding_run.communicate(timeout=300)
        self.assertEqual((unfolding_run.returncode, json.loads(printed)["status"]), (3, "incomplete"), errors)
        self.assertIn("SIGTERM", json.loads(printed)["reason"])
        self.assertEqual({p.name for p in self.folder.iterdir()} - {"unfolded3"}, {"simulation.npz", "measured.npz", "config.json"})


class BackendTests(ToolCase):
    def test_a_missing_backend_is_named(self):
        for backend in ("xgboost", "torch"):
            with self.subTest(backend), mock.patch.dict(sys.modules, {backend: None, "training_loop": None}):
                code, report = self.call(events(1, 60), measured_part(events(2, 60, first_id=1000)), configuration(backend=backend))
                self.assertEqual((code, report["status"]), (3, "missing-dependency"), report)
                self.assertIn("pip install", report["install"])
                self.assertFalse(self.out.exists())

    @unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
    def test_network_backend(self):
        """The trainer modules give the closed form too; soft labels, signed weights and the validation part included."""
        sample = events(40, 6000)
        extra = events(41, 8000, 1.0, 0.7, 2 * 10 ** 6)
        table = {k: np.r_[sample[k], extra[k]] for k in sample}
        table["w"] = np.r_[np.ones(10_000), -np.ones(4000)]
        config = configuration(backend="torch", folds=2, iterations=2, limits=EARLY, negative_weights="signed", simulation={"id": "id", "group": "id", "weight": "w"})
        weights, summary, _ = self.unfold(table, measured_part(events(42, 6000, 0.2, 0.8, 10 ** 6)), config, small=True)
        np.testing.assert_allclose(moments(weights["weight"], table["t"]), closed_form(2), atol=0.12)
        self.assertAlmostEqual(weights["weight"][:, 0].sum(), 6000, delta=1)
        self.assertTrue(summary["environment"]["framework"].startswith("torch 2"))

    @unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
    def test_a_network_that_learned_noise_is_not_used(self):
        rng = np.random.default_rng(43)
        trainer = tool.TorchTrainer(tool.TRAINING["torch"], 1)
        X, start = rng.normal(size=(2000, 1)).astype(np.float32), rng.normal(size=2000)
        for shift, used in ((0.0, 0.0), (1.0, 1.0)):
            label = 1 / (1 + np.exp(-start - shift * X[:, 0]))
            model = trainer.fit(X, label, np.ones(2000), np.arange(2000), 1, start)
            self.assertEqual(float(model[0].size), used)
            np.testing.assert_allclose(trainer.margin(model, X, start), start + shift * X[:, 0], atol=1.0 if used else 1e-6)

    @unittest.skipUnless(HAS_TORCH, "PyTorch not installed")
    def test_a_constant_feature_is_not_scaled(self):
        """The spread of equal numbers can be 1e-15, which gave a row with another value a margin of 1e10."""
        rng = np.random.default_rng(3)
        x = rng.normal(size=2000)
        label = (rng.random(2000) < 1 / (1 + np.exp(-x))).astype(float)
        for value in (0.1, 91.2, 0.5):
            trainer = tool.TorchTrainer(tool.TRAINING["torch"], 1)
            model = trainer.fit(np.column_stack([x, np.full(2000, value)]), label, np.ones(2000), np.arange(2000), 1)
            self.assertEqual(model[2][1], 1.0)
            same, other = (trainer.margin(model, np.array([[0.0, value * factor]])) for factor in (1, 1 + 1e-3))
            self.assertLess(abs(float(other[0] - same[0])), 0.5)


if __name__ == "__main__":
    unittest.main()
