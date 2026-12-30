"""Lane J: sbi_diagnostics.py, posterior draws and ratio estimates against exact laws, enumerations and known faults."""
import contextlib
import io
import itertools
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
try:
    import numpy as np
    from scipy import stats
except ImportError as exc:
    raise unittest.SkipTest("needs NumPy and SciPy") from exc

SCRIPT = Path(__file__).resolve().parents[3] / "skills" / "hep-ml" / "scripts" / "sbi_diagnostics.py"
sys.path.insert(0, str(SCRIPT.parent))
import sbi_diagnostics as tool  # noqa: E402

INDEPENDENT = ["--kind", "posterior", "--draws-are", "independent"]
BINNED = [*INDEPENDENT, "--data-columns", "x"]
AVERAGE = [*INDEPENDENT, "--average-only"]
CHAINS = ["--kind", "posterior", "--draws-are", "correlated", "--data-columns", "x"]
LOG_RATIO = ["--kind", "ratio", "--log-ratio-column", "log_r"]
HALF = math.sqrt(0.5)


def call_file(path, *options):
    text = io.StringIO()
    with contextlib.redirect_stdout(text), contextlib.redirect_stderr(io.StringIO()):
        code = tool.main(["--estimates", str(path), *options])
    return code, json.loads(text.getvalue())


def call(columns, *options):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "estimates.npz"
        np.savez(path, **columns)
        return call_file(path, *options)


def normal(seed, simulations, draws, width=1.0, shift=0.0):
    """Prior N(0, 1), x = theta + N(0, 1): the exact posterior is N(x / 2, 1 / 2)."""
    rng = np.random.default_rng([77, seed])
    theta = rng.standard_normal(simulations)
    x = theta + rng.standard_normal(simulations)
    return {"truth": theta, "x": x, "draws": x[:, None] / 2 + HALF * (shift + width * rng.standard_normal((simulations, draws)))}


def log_uniform(seed, simulations, draws, decades, resolution):
    """ln theta uniform, measured with a constant error: exact posterior, a truncated normal of ln theta."""
    rng = np.random.default_rng([79, seed])
    top = decades * math.log(10)
    theta = top * rng.random(simulations)
    x = theta + resolution * rng.standard_normal(simulations)
    values = stats.truncnorm.rvs((-x[:, None]) / resolution, (top - x[:, None]) / resolution, size=(simulations, draws), random_state=rng)
    return {"truth": np.exp(theta), "x": np.exp(x), "draws": np.exp(x[:, None] + resolution * values)}


def thinned_counts(seed, simulations, draws):
    """theta ~ Poisson(6), x ~ Binomial(theta, 1/2): theta - x given x is Poisson(3)."""
    rng = np.random.default_rng([80, seed])
    theta = rng.poisson(6, simulations)
    x = rng.binomial(theta, 0.5)
    return {"truth": theta * 1.0, "x": x * 1.0, "draws": 1.0 * x[:, None] + rng.poisson(3, (simulations, draws))}


def chains(seed, simulations, draws, coefficient):
    d, z = normal(seed, simulations, 1), np.random.default_rng([78, seed]).standard_normal((simulations, draws))
    for k in range(1, draws):
        z[:, k] = coefficient * z[:, k - 1] + math.sqrt(1 - coefficient ** 2) * z[:, k]
    return {**d, "draws": d["x"][:, None] / 2 + HALF * z}


def gaussians(seed, distance, events=10_000):
    label = np.repeat([0, 1], events)
    x = np.random.default_rng([79, seed]).standard_normal(2 * events) + distance * label
    return {"label": label, "log_r": distance * x - distance ** 2 / 2}


class RankLaw(unittest.TestCase):
    def test_equal_values_get_uniform_ranks(self):
        """Three independent binary values, all eight outcomes with their probabilities: every rank has probability 1/3."""
        rng, chance = np.random.default_rng(1), 0.3
        total = np.zeros(3)
        for values in itertools.product((0.0, 1.0), repeat=3):
            weight = math.prod(chance if v else 1 - chance for v in values)
            ranks = tool.random_ranks(np.full(20_000, values[0]), np.tile(values[1:], (20_000, 1)), rng)
            total += weight * np.bincount(ranks, minlength=3) / 20_000
        np.testing.assert_allclose(total, 1 / 3, atol=0.01)

    def test_nominal_levels_and_shares_count_ranks(self):
        """Every rank once: observed equals nominal and the count statistics vanish, also when no number of groups divides L + 1."""
        for draws in (7, 98, 99, 100, 1000):
            ranks = np.arange(draws + 1)
            for entry in tool.interval_coverage(ranks, draws):
                self.assertAlmostEqual(entry["observed"], entry["nominal"], places=12)
            for point, value in tool.distance_curve(ranks, draws):
                self.assertAlmostEqual(point, value, places=12)
            edges, shares = tool.rank_groups(draws, 10_000)
            scores = tool.shape_scores(edges, shares)
            counts = 50 * np.histogram(ranks, bins=edges - 0.5)[0]
            np.testing.assert_allclose(tool.count_statistics(counts[None], shares, scores), 0, atol=1e-6)
            np.testing.assert_allclose((scores * shares) @ scores.T, np.eye(len(scores)), atol=1e-9)

    def test_p_value_is_valid_for_few_simulations(self):
        """All count tables with their multinomial probabilities: P(p <= a) is at most a."""
        for draws, simulations in ((2, 4), (3, 6), (2, 9)):
            rank_law = tool.RankTest(draws, simulations, 40_000, np.random.default_rng(3))
            tables = np.array([c for c in itertools.product(range(simulations + 1), repeat=draws + 1) if sum(c) == simulations])
            chance = stats.multinomial.pmf(tables, simulations, rank_law.shares)
            p = rank_law.p_values(tables)
            for a in (0.01, 0.05, 0.1, 0.3, 0.5):
                self.assertLessEqual(chance[p <= a].sum(), a + 3 * math.sqrt(a / 40_000))
            self.assertLess(p.min(), 0.1)

    def test_box_does_not_single_out_the_true_value(self):
        d = normal(1, 300, 1)
        one = tool.distance_box(d["truth"][:, None] + 5, d["draws"][:, :, None])
        two = tool.distance_box(d["draws"], d["truth"][:, None, None] + 5)
        np.testing.assert_allclose(one, two)


class PosteriorReport(unittest.TestCase):
    def test_all_tests_are_corrected_for(self):
        rng = np.random.default_rng(5)
        d = normal(2, 1500, 40)
        two = {"truth": np.stack([d["truth"], rng.standard_normal(1500)], 1), "x": d["x"], "y": rng.standard_normal(1500),
               "draws": np.stack([d["draws"], rng.standard_normal((1500, 40))], 2)}
        _, report = call(two, *INDEPENDENT, "--data-columns", "x,y", "--data-bins", "4")
        self.assertEqual(report["error_rate"]["tests"], 3 * (1 + 4 + 4))
        self.assertEqual(len(report["tests"]), 27)
        ordered = sorted(t["p_value"] for t in report["tests"])
        self.assertAlmostEqual(min(t["adjusted_p_value"] for t in report["tests"]), min(1, 27 * ordered[0]), places=9)
        self.assertEqual({w["uninformative"] for w in report["sharpness"]}, {True, False})

    def test_false_alarms_of_the_whole_report(self):
        """40 correct reports with 14 tests each: 2 alarms expected, 20 without a correction."""
        alarms = sum(call({**normal(10 + k, 1200, 19), "y": normal(900 + k, 1200, 1)["x"]}, *INDEPENDENT, "--data-columns", "x,y", "--data-bins", "6")[0] == 1
                     for k in range(40))
        self.assertLessEqual(alarms, 8)

    def test_known_faults_have_the_right_shape(self):
        for width, shift, shape in ((0.7, 0, "too-narrow"), (1.4, 0, "too-wide"), (1, 0.3, "shifted-high"), (1, -0.3, "shifted-low")):
            code, report = call(normal(3, 2000, 100, width, shift), *BINNED)
            self.assertEqual((code, report["verdict"]), (1, "miscalibrated"))
            found = next(t for t in report["findings"] if t["where"] == "all simulations" and t["quantity"] == "truth")
            self.assertEqual(found["shape"], [shape])
            if shift:
                self.assertAlmostEqual(found["posterior_shift_in_widths"], shift, delta=0.1)
            else:
                self.assertAlmostEqual(found["true_spread_over_posterior_width"], 1 / width, delta=0.1)

    def test_correct_posterior_passes(self):
        code, report = call(normal(4, 3000, 100), *BINNED)
        self.assertEqual((code, report["status"], report["verdict"], report["reasons"]), (0, "ok", "no-problem-found", []))
        self.assertAlmostEqual(report["sharpness"][0]["posterior_over_prior_width"], HALF, delta=0.03)
        block = report["sbi_validation"]
        self.assertEqual(block["handoff"], "hep-statistics")
        self.assertTrue(block["coverage"] and block["sbc"] and block["tarp"])

    def test_block_in_the_artifact(self):
        """The steps of references/sbi-training.md: the block in the run summary, and a calibration record for task inference."""
        report = call(normal(4, 3000, 100), *BINNED)[1]
        coverage = report["sbi_validation"]["coverage"]["intervals"]["truth"][0]["observed"]
        summary = {"task": "inference", "features": ["x"], "labels": ["truth"], "grouping_key": "simulation", "training_domain": {"x": [-4, 4]},
                   "model_hash": "sha256:" + "0" * 64, "status": "synthetic", "sbi_validation": report["sbi_validation"]}
        calibration = {"calibration": {"method": "none, posterior as trained", "fit_sample": "training simulations",
                                       "validation": {"metric": "coverage of the 68% interval", "sample": "test simulations", "after": coverage}}}
        with tempfile.TemporaryDirectory() as folder:
            for name, content in (("summary", summary), ("calibration", calibration)):
                (Path(folder) / f"{name}.json").write_text(json.dumps(content))
            command = [sys.executable, "-B", str(SCRIPT.parent / "write_ml_artifact.py"), "--run-summary", "summary.json", "--output-semantics", "density-ratio",
                       "--status", "synthetic", "--out", "artifact.json"]
            for more, code in (([], 1), (["--calibration", "calibration.json"], 0)):
                done = subprocess.run([*command, *more], cwd=folder, capture_output=True, text=True, timeout=600)
                self.assertEqual(done.returncode, code, done.stdout + done.stderr)
                self.assertEqual("ml.calibration_missing" in done.stdout, code == 1)
            self.assertIn("coverage", json.loads((Path(folder) / "artifact.json").read_text())["extension"]["sbi_validation"])

    def test_local_fault_and_prior(self):
        """Draws of the prior are correct on average, and wrong in bins of the data."""
        d = {**normal(5, 3000, 1), "draws": np.random.default_rng(6).standard_normal((3000, 100))}
        code, report = call(d, *AVERAGE)
        self.assertEqual((code, report["verdict"]), (0, "uninformative"))
        code, report = call(d, *BINNED)
        self.assertEqual(code, 1)
        self.assertTrue(all(t["where"] != "all simulations" for t in report["findings"]))
        code, report = call(d, *INDEPENDENT)
        self.assertEqual((code, report["verdict"]), (3, "inconclusive"))

    def test_columns_that_are_not_data(self):
        d = normal(6, 3000, 200)
        mean = d["draws"].mean(axis=1)
        for name, column in {"mean": mean, "function": np.exp(-mean), "median": np.median(d["draws"], axis=1), "truth": d["truth"] * 1.0,
                             "square": d["truth"] ** 2, "first draw": d["draws"][:, 0]}.items():
            code, report = call({**d, "x": column}, *BINNED)
            self.assertFalse(report["data_columns"][0]["used"], name)
            self.assertNotEqual(code, 0)
        for name, column in {"exact": d["x"], "monotone": np.exp(d["x"]), "rounded": np.round(d["x"]), "useless": np.arange(3000.0)}.items():
            self.assertTrue(call({**d, "x": column}, *BINNED)[1]["data_columns"][0]["used"], name)
        noisy = d["truth"] + 0.3 * np.random.default_rng(1).standard_normal(3000)
        self.assertIn("computed from the true value", call({**d, "x": noisy}, *BINNED)[1]["data_columns"][0]["notes"][0])
        for forbidden in ("truth", "draws"):
            self.assertEqual(call(d, *INDEPENDENT, "--data-columns", forbidden)[0], 2)

    def test_rounded_input_is_checked_too(self):
        """Rounding makes some draws equal to the true value by chance; this must not switch a check off."""
        d = normal(30, 4000, 150)
        rng = np.random.default_rng(31)
        copies = np.take_along_axis(d["draws"], rng.integers(0, 60, (4000, 150)), 1)
        for places in (3, 4, 5):
            def rounded(columns):
                return {k: np.round(v, places) for k, v in columns.items()}
            self.assertTrue(places == 5 or (rounded(d)["draws"] == rounded(d)["truth"][:, None]).any())
            for name, column in {"truth": np.exp(d["truth"]), "mean": np.exp(d["draws"].mean(axis=1)), "draw": d["draws"][:, 7]}.items():
                code, report = call(rounded({**d, "x": column}), *BINNED)
                self.assertFalse(report["data_columns"][0]["used"], (places, name))
                self.assertNotEqual(code, 0)
            code, report = call(rounded({**d, "draws": copies}), *BINNED)
            self.assertEqual(code, 3)
            self.assertIn("copies", report["independence"]["found"][0])
            report = call(rounded(d), *BINNED)[1]
            self.assertTrue(report["data_columns"][0]["used"])
            self.assertEqual(report["independence"]["found"], [])

    def test_whole_numbers(self):
        """The true value and a function of it are named; checks that whole numbers do not allow are listed; equal rows of few draws are chance."""
        d = thinned_counts(32, 4000, 50)
        for column, reason in ((d["truth"], "is the true value"), (d["truth"] ** 2, "fixes the true value")):
            entry = call({**d, "x": column}, *BINNED)[1]["data_columns"][0]
            self.assertIn(reason, entry["problem"])
        for draws in (3, 4, 5, 50):
            report = call(thinned_counts(33, 2000, draws), *BINNED)[1]
            self.assertEqual(report["independence"]["found"], [], draws)
            self.assertTrue(report["data_columns"][0]["used"], draws)
            self.assertIn("whole numbers", str(report["independence"]["not_looked_at"]))
            self.assertTrue(any("not every check" in n for n in report["notes"]))
        twice = {k: np.concatenate([v, v]) for k, v in normal(34, 1000, 3).items()}
        self.assertIn("same draws", call(twice, *BINNED)[1]["independence"]["found"][-1])

    def test_widths_that_vary_from_simulation_to_simulation(self):
        """A measured energy with constant relative resolution over four decades is data; a function of the true energy is not."""
        for simulations, resolution in ((300, 0.05), (3000, 0.05), (3000, 0.01), (1000, 0.2)):
            d = log_uniform(35, simulations, 60, 4, resolution)
            report = call(d, *BINNED)[1]
            self.assertTrue(report["data_columns"][0]["used"], (simulations, resolution, report["data_columns"]))
            self.assertNotIn("notes", report["data_columns"][0])
        for name, column in {"truth": d["truth"] ** 2, "mean": np.log(d["draws"].mean(axis=1))}.items():
            self.assertFalse(call({**d, "x": column}, *BINNED)[1]["data_columns"][0]["used"], name)

    def test_two_modes_and_no_noise(self):
        rng = np.random.default_rng(36)
        size = rng.standard_normal(2000)
        x = size + 0.01 * rng.standard_normal(2000)
        values = np.exp(x[:, None] + 0.01 * rng.standard_normal((2000, 60))) * rng.choice([-1, 1], (2000, 60))
        modes = {"truth": np.exp(size) * rng.choice([-1, 1], 2000), "x": np.exp(x), "draws": values}
        theta, half = rng.standard_normal((2000, 2)), HALF * rng.standard_normal((2000, 60))
        total = theta.sum(axis=1)
        exact = {"truth": theta, "x": total, "draws": np.stack([total[:, None] / 2 + half, total[:, None] / 2 - half], 2)}
        for name, d in {"two modes": modes, "sum without noise": exact}.items():
            column = call(d, *BINNED)[1]["data_columns"][0]
            self.assertTrue(column["used"], (name, column))
        ignorant = {**exact, "draws": rng.standard_normal((2000, 60, 2))}
        self.assertIn("linear function of the true values", call(ignorant, *BINNED)[1]["data_columns"][0]["problem"])

    def test_wide_posterior_is_miscalibrated_and_its_column_used(self):
        rng = np.random.default_rng(37)
        theta = rng.standard_normal(3000)
        x = theta + 0.1 * rng.standard_normal(3000)
        code, report = call({"truth": theta, "x": x, "draws": x[:, None] + rng.standard_normal((3000, 60))}, *BINNED)
        self.assertEqual((code, report["data_columns"][0]["used"]), (1, True))
        self.assertIn("too wide", report["data_columns"][0]["notes"][0])

    def test_width_against_the_prior(self):
        """For normal laws the ratio of the widths; defined for heavy tails and classes too."""
        rng = np.random.default_rng(38)
        for width in (0.05, 0.5, 1.0):
            self.assertAlmostEqual(tool.width_ratio(rng.standard_normal(20_000), width * rng.standard_normal((20_000, 9)), rng) / width, 1, delta=0.04)
        a = rng.standard_normal(3000)
        tails = {"truth": a + 0.05 * rng.standard_cauchy(3000), "x": a, "draws": a[:, None] + 0.05 * rng.standard_cauchy((3000, 60))}
        report = call(tails, *BINNED)[1]
        self.assertLess(report["sharpness"][0]["posterior_over_prior_width"], 0.3)
        self.assertNotIn("notes", report["data_columns"][0])
        self.assertAlmostEqual(tool.width_ratio(rng.integers(0, 2, 20_000), rng.integers(0, 2, (20_000, 9)), rng), 1, delta=0.05)

    def test_weights_are_mentioned(self):
        d = normal(39, 1000, 30)
        report = call({**d, "weight": np.ones((1000, 30))}, *BINNED)[1]
        self.assertTrue(any("weight is not used" in n for n in report["notes"]))
        report = call({**d, "event_weights": np.ones(1000)}, *BINNED)[1]  # one per simulation: the name tells
        self.assertTrue(any("event_weights is not used" in n for n in report["notes"]))

    def test_a_column_with_one_value_per_draw_is_named(self):
        """Under any name, as array, list column and table with one row per draw; the verdict stays. Others are not named."""
        d = normal(39, 1000, 30)
        plain = call(d, *BINNED)
        self.assertEqual(plain[1]["notes"], [])
        ones = np.random.default_rng(1).random((1000, 30))
        others = {"seed_number": np.arange(1000), "features": np.ones((1000, 4)), "source": np.array(["a"] * 1000), "one": ones[:, :1]}
        code, report = call({**d, **others, "w": ones, "importance": ones[:, :, None]}, *BINNED)
        self.assertEqual([n.split()[1] for n in report["notes"]], ["w", "importance"])
        self.assertTrue(all("one value per draw" in n and "resample" in n for n in report["notes"]))
        self.assertEqual((code, report["verdict"], report["tests"]), (plain[0], plain[1]["verdict"], plain[1]["tests"]))
        joint = {"truth": np.stack([d["truth"], d["x"]], 1), "x": d["x"], "draws": np.stack([d["draws"], ones], 2), "w": ones}
        self.assertEqual([n.split()[1] for n in call(joint, *BINNED)[1]["notes"] if n.startswith("column")], ["w"])

    def test_a_column_per_draw_in_other_layouts_is_named(self):
        d, count, length = normal(40, 60, 20), 60, 20
        spread = np.random.default_rng(2).random((count, length))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "long.csv"
            rows = [f"s{i},{float(d['truth'][i])!r},{float(d['draws'][i, k])!r},{float(spread[i, k])!r},{i % 3},text" for k in range(length) for i in range(count)]
            path.write_text("id,truth,draws,w,period,name\n" + "\n".join(rows) + "\n")
            notes = call_file(path, *AVERAGE, "--simulation-column", "id")[1]["notes"]
            self.assertEqual([n.split()[1] for n in notes if n.startswith("column")], ["w"])
            holes = [r if k % 7 else r.replace(r.split(",")[3], "") for k, r in enumerate(rows)]
            path.write_text("id,truth,draws,w,period,name\n" + "\n".join(holes) + "\n")
            notes = [n for n in call_file(path, *AVERAGE, "--simulation-column", "id")[1]["notes"] if n.startswith("column")]
        self.assertEqual([n.split()[1] for n in notes], ["w"])  # an empty cell: said, not left out in silence
        self.assertIn("could not be read as numbers", notes[0])
        lists = {name: np.empty(count, dtype=object) for name in ("draws", "w", "tracks")}
        for i in range(count):
            size = 15 + i % 6
            lists["draws"][i], lists["w"][i], lists["tracks"][i] = d["draws"][i, :size], spread[i, :size], spread[i, : 1 + i % 4]
        table = {"truth": d["truth"], **lists}
        with mock.patch.object(tool.table_reader, "read_table", lambda path, names, **_: {n: table[n].copy() for n in names}), \
                mock.patch.object(tool.table_reader, "table_columns", lambda path, **_: list(table)):
            notes = call({"nothing": np.zeros(1)}, *AVERAGE)[1]["notes"]
        self.assertEqual([n.split()[1] for n in notes if n.startswith("column")], ["w"])

    def test_bins_keep_equal_values_together(self):
        values = np.repeat([1.0, 2.0, 3.0, 4.0], [500, 3, 400, 97])
        group = tool.equal_content_bins(values, 4)
        self.assertEqual(group.max() + 1, len(np.unique(group)))
        self.assertGreaterEqual(np.bincount(group).min(), 97)
        for v in np.unique(values):
            self.assertEqual(len(np.unique(group[values == v])), 1)
        self.assertEqual(np.bincount(tool.equal_content_bins(np.arange(1000.0), 10)).tolist(), [100] * 10)

    def test_coverage_in_bins_of_the_true_value_has_no_verdict(self):
        """The closed form is far from nominal at the edge of the prior: about 19% to 20% for |theta| near 2, 78% and more near 0."""
        code, report = call(normal(7, 20_000, 99), *BINNED, "--true-value-bins", "10")
        self.assertEqual(code, 0)
        for b in report["coverage_by_true_value"]["bins"]:
            cut = round((1 - b["coverage"][0]["nominal"]) * 50)
            theta, noise = np.linspace(b["from"], b["to"], 41), np.linspace(-6, 6, 241)
            chance = stats.norm.cdf((theta[:, None] - (theta[:, None] + noise) / 2) / HALF)
            inside = stats.binom.cdf(99 - cut, 99, chance) - stats.binom.cdf(cut - 1, 99, chance)
            expected = np.average((inside * stats.norm.pdf(noise)).sum(1) / stats.norm.pdf(noise).sum(), weights=stats.norm.pdf(theta))
            self.assertLess(abs(b["coverage"][0]["observed"] - expected), 4.5 * math.sqrt(expected * (1 - expected) / b["simulations"]))


class Power(unittest.TestCase):
    def test_shares_of_no_fault_are_the_null_shares(self):
        """Without a fault every rank is equally likely, with equal values too: exact, not a simulation."""
        rng = np.random.default_rng(8)
        for draws in (np.sort(rng.random((50, 30)), 1), np.sort(rng.integers(0, 3, (50, 30)), 1).astype(float), np.zeros((50, 30))):
            edges, shares = tool.rank_groups(29, 100)
            np.testing.assert_allclose(tool.faulty_shares(lambda u: u, draws, edges).mean(axis=0), shares, atol=1e-12)

    def test_power_is_that_of_the_input(self):
        """At 75 simulations the reported power is the fraction of faulty posteriors found; it is 1 at 2,000 and nothing for constant draws."""
        reported = [i["power"] for i in call(normal(9, 75, 100), *AVERAGE)[1]["power"]["injections"][:2]]
        for power, (width, shift) in zip(reported, ((0.7, 0), (1, -0.3))):
            self.assertTrue(0.2 < power < 0.9)
            found = np.mean([call(normal(100 + k, 75, 100, width, shift), *AVERAGE)[0] == 1 for k in range(60)])
            self.assertLess(abs(found - power), 0.2)
        self.assertGreater(call(normal(9, 2000, 100), *AVERAGE)[1]["power"]["minimum"], 0.99)
        d = normal(9, 2000, 100)
        d["draws"][:] = 0.0
        self.assertLess(call(d, *AVERAGE)[1]["power"]["minimum"], 0.05)

    def test_small_samples_are_inconclusive(self):
        constant = {"truth": np.ones(3000), "x": normal(1, 3000, 1)["x"], "draws": np.ones((3000, 50))}
        for name, d in {"50 simulations": normal(11, 50, 99), "one simulation": normal(12, 1, 99), "one draw": normal(13, 3000, 1),
                        "constants": constant}.items():
            code, report = call(d, *BINNED)
            self.assertEqual((code, report["status"], report["verdict"]), (3, "incomplete", "inconclusive"), name)
            self.assertTrue(report["reasons"])


class Independence(unittest.TestCase):
    def test_draws_that_are_not_independent_are_noticed(self):
        rng = np.random.default_rng(14)
        d = normal(14, 1500, 200)
        cases = {"chains": chains(14, 1500, 200, 0.5), "copies": {**d, "draws": np.take_along_axis(d["draws"], rng.integers(0, 100, (1500, 200)), 1)},
                 "file twice": {k: np.concatenate([v, v]) for k, v in d.items()}, "same numbers": {**d, "draws": d["x"][:, None] / 2 + HALF * rng.standard_normal(200)}}
        for name, columns in cases.items():
            code, report = call(columns, *BINNED)
            self.assertEqual((code, report["verdict"]), (3, "inconclusive"), name)
            self.assertTrue(report["independence"]["found"], name)

    def test_honest_draws_are_not_refused(self):
        rng = np.random.default_rng(15)
        d = normal(15, 1500, 200)
        discrete = {"truth": rng.poisson(3, 1500).astype(float), "x": rng.random(1500), "draws": rng.poisson(3, (1500, 200)).astype(float)}
        for name, columns in {"float32": {k: v.astype("float32") for k, v in d.items()}, "rounded": {**d, "draws": np.round(d["draws"], 2)},
                              "sorted": {**d, "draws": np.sort(d["draws"], 1)}, "counts": discrete}.items():
            self.assertEqual(call(columns, *BINNED)[1]["independence"]["found"], [], name)

    def test_shared_parameter_points_are_mentioned(self):
        d = normal(17, 1500, 20)
        _, report = call({**d, "truth": np.repeat(d["truth"][:150], 10)}, *BINNED)
        self.assertTrue(any("share a parameter point" in n for n in report["notes"]))

    def test_chains_are_thinned(self):
        """0.9^38 is the first power below 0.02; 0.5^6 for the coefficient 0.5."""
        for coefficient, least, most in ((0.9, 30, 45), (0.5, 5, 8)):
            code, report = call(chains(16, 1500, 1500, coefficient), *CHAINS)
            record = report["independence"]["thinning"]
            self.assertTrue(least <= record["every"] <= most, record)
            self.assertEqual(report["draws_per_simulation"], record["kept"])
            expected = 1500 * (1 - coefficient) / (1 + coefficient)
            self.assertAlmostEqual(record["effective_size"], expected, delta=0.15 * expected)
            self.assertEqual(code, 0)
        code, report = call(chains(16, 500, 100, 0.95), *CHAINS)
        self.assertEqual((code, report["verdict"]), (3, "inconclusive"))
        self.assertIn("tenth of their length", report["reasons"][0])
        self.assertLessEqual(record["autocorrelation_limit"], 0.03)
        code, report = call(chains(16, 20, 50, 0.8), *CHAINS)
        self.assertEqual(code, 3)
        self.assertIn("cannot be shown", report["reasons"][0])


class Ratios(unittest.TestCase):
    def test_exact_ratio(self):
        for distance in (0.5, 1):
            code, report = call(gaussians(1, distance), *LOG_RATIO)
            self.assertEqual((code, report["verdict"]), (0, "no-problem-found"))
            for entry in report["identities"]:
                self.assertAlmostEqual(entry["mean"], 1, delta=5 * entry["standard_error"])
                exact = math.sqrt(math.expm1(distance ** 2) / 10_000)
                self.assertAlmostEqual(entry["standard_error"], exact, delta=0.1 * exact)
        d = gaussians(1, 1)
        _, plain = call({"label": d["label"], "r": np.exp(d["log_r"])}, "--kind", "ratio", "--ratio-column", "r")
        np.testing.assert_allclose([t["p_value"] for t in plain["tests"]], [t["p_value"] for t in call(d, *LOG_RATIO)[1]["tests"]], rtol=1e-6)

    def test_rare_large_ratios_give_no_verdict(self):
        for distance in (2, 3):
            code, report = call(gaussians(4, distance), *LOG_RATIO)
            self.assertEqual((code, report["verdict"]), (3, "inconclusive"))
            self.assertFalse(report["identities"][0]["tested"])
            self.assertLess(report["identities"][0]["effective_events"], 1000)

    def test_a_tail_seen_only_in_the_other_sample_counts(self):
        """The ratio is large in a 1e-4 of p0 and a tenth of p1: 1,000 events of p0 show none, those of p1 show it."""
        own = np.full(1000, 0.9 / 0.9999)
        other = np.where(np.arange(1000) < 100, 1000.0, 0.9 / 0.9999)
        entry = tool.identity(own, other, "E0[r] = 1")
        self.assertFalse(entry["tested"])
        self.assertTrue(tool.identity(own, own, "E0[r] = 1")["tested"])

    def test_faulty_ratios_and_mixed_up_columns(self):
        d = gaussians(3, 1)
        for change, words in ((lambda v: v + math.log(1.35), None), (lambda v: v / 0.7, None), (lambda v: -v, "p0/p1"), (np.exp, "as a ratio")):
            code, report = call({**d, "log_r": change(d["log_r"])}, *LOG_RATIO)
            self.assertEqual((code, report["verdict"]), (1, "miscalibrated"))
            self.assertEqual([w for w in ("p0/p1", "as a ratio") if any(w in n for n in report["notes"])], [words] if words else [])
        impossible = {**d, "log_r": np.where(np.arange(20_000) == 19_999, -np.inf, d["log_r"])}
        self.assertEqual(call(impossible, *LOG_RATIO)[0], 1)

    def test_constant_ratio_is_uninformative_or_inconclusive(self):
        label = np.repeat([0, 1], 5000)
        code, report = call({"label": label, "log_r": np.zeros(10_000)}, *LOG_RATIO)
        self.assertEqual((code, report["verdict"]), (3, "inconclusive"))
        self.assertLess(report["power"]["injections"][0]["power"], 0.05)

    def test_binomial_bound(self):
        """Sums of unequal Bernoulli variables, exact law by convolution: P(p <= a) is at most a."""
        rng = np.random.default_rng(4)
        for size, scale in ((30, 1.0), (200, 0.05), (60, 0.5)):
            chance = scale * rng.random(size)
            law = np.array([1.0])
            for c in chance:
                law = np.convolve(law, [1 - c, c])
            p = tool.binomial_p(np.arange(size + 1), size, chance.mean())
            for a in (0.001, 0.01, 0.05, 0.2):
                self.assertLessEqual(law[p <= a].sum(), a)


class Files(unittest.TestCase):
    def test_one_row_per_draw_gives_the_same_ranks(self):
        d = normal(20, 400, 20)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "long.csv"
            rows = [f"s{i},{d['truth'][i]!r},{d['x'][i]!r},{d['draws'][i, k]!r}" for k in range(20) for i in range(400)]
            path.write_text("id,truth,x,draws\n" + "\n".join(rows).replace("np.float64(", "").replace(")", "") + "\n")
            _, table = call_file(path, *BINNED, "--simulation-column", "id")
            path.write_text("id,truth,draws\n1,0.5,1\n1,0.6,2\n")
            self.assertEqual(call_file(path, *AVERAGE, "--simulation-column", "id")[0], 2)
        order = np.argsort([f"s{i}" for i in range(400)])
        _, arrays = call({k: v[order] for k, v in d.items()}, *BINNED)
        self.assertEqual([t["p_value"] for t in table["tests"] if t["quantity"] == "truth"], [t["p_value"] for t in arrays["tests"] if t["quantity"] == "truth"])

    def test_different_numbers_of_draws(self):
        d = normal(21, 2000, 60)
        rows = [f"{i},{float(d['truth'][i])!r},{float(d['x'][i])!r},{float(v)!r}" for i in range(2000) for v in np.sort(d["draws"][i, : 40 + i % 21])]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "long.csv"
            path.write_text("id,truth,x,draws\n" + "\n".join(rows) + "\n")
            code, report = call_file(path, *BINNED, "--simulation-column", "id")
        self.assertEqual((code, report["draws_per_simulation"]), (0, 40))  # sorted draws: the first 40 would be a biased choice
        self.assertIn("chosen at random", report["notes"][0])

    def test_list_columns(self):
        """List columns of Parquet and ROOT come from the reader as one array per row; two parameters keep their joint draws."""
        d = normal(24, 1500, 30)
        rows = np.empty(1500, dtype=object)
        other = np.empty(1500, dtype=object)
        for i, row in enumerate(d["draws"]):
            rows[i], other[i] = row[: 25 + i % 6], row[: 25 + i % 6] + 1
        table = {"truth": d["truth"], "second": d["truth"] + 1, "x": d["x"], "draws": rows, "second_draws": other}
        with mock.patch.object(tool.table_reader, "read_table", lambda path, names, **_: {n: table[n].copy() for n in names}):
            code, report = call({"truth": np.zeros(1)}, *BINNED, "--truth-columns", "truth,second", "--draw-columns", "draws,second_draws")
        self.assertEqual((code, report["draws_per_simulation"]), (0, 25))
        first, second = (t["p_value"] for t in report["tests"][:2])
        self.assertEqual(first, second)

    def test_bad_input_is_rejected(self):
        d = normal(22, 100, 20)
        bad = {**d, "draws": np.where(np.arange(20) == 3, np.nan, d["draws"])}
        ratio = gaussians(1, 1, 100)
        cases = [(bad, BINNED), ({**d, "draws": d["draws"].T}, BINNED), ({**d, "x": d["draws"]}, BINNED), (d, ["--kind", "posterior", "--average-only"]),
                 (d, [*INDEPENDENT, "--data-columns", "nothing"]), (d, [*BINNED, "--ratio-column", "x"]), (d, [*BINNED, "--error-rate", "0"]),
                 (d, [*BINNED, "--truth-columns", "truth,x"]), ({**d, "truth": np.empty(0), "x": np.empty(0), "draws": np.empty((0, 5))}, BINNED),
                 (ratio, ["--kind", "ratio"]), (ratio, ["--kind", "ratio", "--ratio-column", "log_r"]), ({**ratio, "label": ratio["label"] + 1}, LOG_RATIO),
                 ({**ratio, "label": 0 * ratio["label"]}, LOG_RATIO), (ratio, [*LOG_RATIO, "--data-columns", "log_r"]),
                 ({**ratio, "log_r": np.full(200, np.nan)}, LOG_RATIO)]
        for number, (columns, options) in enumerate(cases):
            code, report = call(columns, *options)
            self.assertEqual((code, report["status"]), (2, "rejected"), number)
            self.assertTrue(report["error"])

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as folder:
            path, out = Path(folder) / "estimates.npz", Path(folder) / "report.json"
            np.savez(path, **normal(23, 1500, 50))
            command = [sys.executable, str(SCRIPT), "--kind", "posterior", "--draws-are", "independent", "--data-columns", "x", "--status", "synthetic"]
            done = subprocess.run([*command, "--estimates", str(path), "--out", str(out)], capture_output=True, text=True, timeout=120)
            self.assertEqual((done.returncode, done.stderr), (0, ""))
            self.assertEqual(json.loads(done.stdout), json.loads(out.read_text()))
            self.assertEqual(json.loads(done.stdout)["status_label"], "synthetic")
            out.unlink()
            for options in (["--estimates", str(path) + ".missing", "--out", str(out)], ["--estimates", str(path), "--out", str(path)]):
                done = subprocess.run([*command, *options], capture_output=True, text=True, timeout=120)
                self.assertEqual(done.returncode, 2)
                self.assertNotIn("Traceback", done.stderr)
                self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
