"""examples/trigger-streaming-reduction: the truth against direct calculations, the registered strengths of the planted fault, the design under the
validator, and the committed outputs regenerated. The closure gates have a module of their own."""
from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import integrate, stats

PLUGIN = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(PLUGIN), str(Path(__file__).resolve().parent)]
from contracts.trigger_design import check_project  # noqa: E402
from contracts.validate import validate_artifact  # noqa: E402
from tests._outputs import without_writer_versions  # noqa: E402
from trigger_closure import Z_BIAS  # noqa: E402

EXAMPLE = PLUGIN / "examples" / "trigger-streaming-reduction"
COMMITTED_OUTPUT = EXAMPLE / "output"
RUN_SPECIFICATION = importlib.util.spec_from_file_location("trigger_streaming_reduction_run", EXAMPLE / "run.py")
run = importlib.util.module_from_spec(RUN_SPECIFICATION)
RUN_SPECIFICATION.loader.exec_module(run)

WEAK_LOSS, STRONG_LOSS = 0.007, 0.14        # probability that an unreduced slice is lost, per background interaction in it
REPLICAS = 200
# Share of 1000 streams in which the interval of the control count holds the exact rate: of the example, and Poisson. The slow test measures both.
STREAMS, STREAM_SEED, COVERAGE, POISSON_COVERAGE = 1000, 990001, 0.945, 0.805


def chosen_design() -> tuple:
    summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
    return summary["search"]["chosen"]["threshold_gev"], summary["sizing"]["prescale"]


def reference_replicas(seed: int, replicas: int, threshold: float, prescale: int, loss: float = 0.0) -> dict:
    """Independent repetitions of both references: counts of shape (replicas, bins) and the bias check of each."""
    rng = np.random.default_rng(seed)
    rows = {"unreduced": [], "injected": [], "checks": []}
    for _ in range(replicas):
        unreduced, injected = run.unreduced_counts(rng, threshold, prescale, loss), run.injected_counts(rng, threshold)
        rows["unreduced"].append(unreduced)
        rows["injected"].append(injected)
        rows["checks"].append(run.bias_check(unreduced, injected))
    return {"checks": rows["checks"], **{name: tuple(np.array([row[i] for row in rows[name]]) for i in (0, 1)) for name in ("unreduced", "injected")}}


def expected_probes(prescale: int):
    return run.SIGNAL_RATE_HZ.sum() * run.LIVE_TIME_S * run.CONTENT["full"][1] / prescale * run.bin_shares()


class Truth(unittest.TestCase):
    def test_equals_an_integral_written_out(self):
        """Every factor of the model once more, by adaptive integration, for one energy bin on the turn-on and one on the plateau."""
        threshold, pulse = 1.65, np.array([0.3, 0.8, 1.0, 0.8, 0.55, 0.35, 0.2, 0.1])
        gain = pulse.sum() / (pulse ** 2).sum()
        width = 0.2 * math.sqrt(1.0 / (pulse ** 2).sum() + gain ** 2 / 4.0)
        for loss in (0.0, STRONG_LOSS):
            found, left = run.true_efficiency(threshold, loss)
            for i in (3, 8):
                low, high = run.ENERGY_EDGES[i], run.ENERGY_EDGES[i + 1]
                passing = total = stored = 0.0
                norm = integrate.quad(lambda e: math.exp(-e / 1.5), low, high)[0]
                for share, mean in ((1 / 6, 2.0), (2 / 6, 4.0), (3 / 6, 6.0)):
                    for n in range(40):
                        weight = share * stats.poisson.pmf(n, mean) * math.exp(-loss * n)
                        inner = integrate.quad(lambda e: math.exp(-e / 1.5) * stats.norm.cdf((e - 0.06 * gain * n - threshold) / width), low, high)[0]
                        passing, total, stored = passing + weight * inner / norm, total + weight, stored + weight
                self.assertAlmostEqual(found[i], 0.98 * passing / total, delta=1e-8)
                self.assertAlmostEqual(left, stored, delta=1e-10)

    def test_equals_a_large_simulation(self):
        threshold, _ = chosen_design()
        for seed, loss in ((101, 0.0), (102, STRONG_LOSS)):
            truth, _ = run.true_efficiency(threshold, loss)
            passed, total = run.unreduced_counts(np.random.default_rng(seed), threshold, 10, loss)
            chi2 = ((passed / total - truth) ** 2 / (truth * (1.0 - truth) / total)).sum()
            self.assertGreater(stats.chi2.sf(chi2, len(truth)), 1e-4, (seed, loss))

    def test_both_methods_have_the_same_population(self):
        rng = np.random.default_rng(103)
        threshold, _ = chosen_design()
        passed_u, all_u = run.unreduced_counts(rng, threshold, 10)
        counts = np.sum([run.injected_counts(rng, threshold) for _ in range(80)], axis=0)
        pooled = (passed_u + counts[0]) / (all_u + counts[1])
        z = (passed_u / all_u - counts[0] / counts[1]) / np.sqrt(pooled * (1 - pooled) * (1 / all_u + 1 / counts[1]))
        self.assertGreater(stats.chi2.sf((z ** 2).sum(), len(z)), 1e-4)

    def test_bin_shares(self):
        energy = run.signal_energy(np.random.default_rng(104), run.ENERGY_EDGES[0], run.ENERGY_EDGES[-1], 400_000)
        counts = np.histogram(energy, run.ENERGY_EDGES)[0]
        self.assertAlmostEqual(run.bin_shares().sum(), 1.0, delta=1e-12)
        self.assertGreater(stats.chisquare(counts, run.bin_shares() * len(energy)).pvalue, 1e-4)


class PlantedFault(unittest.TestCase):
    """The registered strengths, calculated; no gate runs here."""

    def setUp(self):
        self.threshold, self.prescale = chosen_design()
        self.truth, _ = run.true_efficiency(self.threshold)

    def shifted(self, loss: float):
        shifted, left = run.true_efficiency(self.threshold, loss)
        return shifted, expected_probes(self.prescale) * left

    def test_weak_loss_has_the_registered_power(self):
        shifted, probes = self.shifted(WEAK_LOSS)
        mean_shift = ((shifted - self.truth) / np.sqrt(self.truth * (1 - self.truth) / probes)).mean()
        self.assertGreaterEqual(stats.norm.cdf(mean_shift * math.sqrt(REPLICAS * len(self.truth)) - Z_BIAS), 0.999)

    def test_strong_loss_is_six_sigma_of_the_check(self):
        shifted, probes = self.shifted(STRONG_LOSS)
        shares = run.bin_shares()
        sigma = math.sqrt(shares ** 2 @ (shifted * (1 - shifted) / probes + self.truth * (1 - self.truth) / run.INJECTED_PER_BIN))
        self.assertGreaterEqual(shares @ (shifted - self.truth) / sigma, 6.0)

    def test_every_bin_has_ten_passing_and_ten_failing_clusters(self):
        probes = np.minimum(expected_probes(self.prescale), run.INJECTED_PER_BIN)
        self.assertGreaterEqual((probes * np.minimum(self.truth, 1 - self.truth)).min(), 10.0)

    def test_check_on_a_few_replicas(self):
        nominal = reference_replicas(105, 20, self.threshold, self.prescale)
        strong = reference_replicas(106, 20, self.threshold, self.prescale, STRONG_LOSS)
        self.assertLessEqual(sum(check["flagged"] for check in nominal["checks"]), 3)
        self.assertGreaterEqual(sum(check["flagged"] for check in strong["checks"]), 19)
        self.assertEqual(nominal["unreduced"][0].shape, (20, len(self.truth)))
        self.assertTrue((nominal["injected"][1] == run.INJECTED_PER_BIN).all())

    def test_check_without_probes_is_flagged(self):
        empty = (np.zeros(10, int), np.zeros(10, int))
        self.assertTrue(run.bias_check(empty, (np.full(10, 5), np.full(10, 10)))["flagged"])


def written_out_fake_rate(interactions_per_s: float, shares: dict, multiplicity: int) -> float:
    """The compound-Poisson formula: an interaction with s simultaneous hits makes a burst if the window held m - s to m - 1 hits before it."""
    mean = interactions_per_s * run.WINDOW_S
    sizes = np.zeros(max(shares) + 1)
    sizes[list(shares)] = list(shares.values())
    held, hits_of_n = np.zeros(multiplicity), np.array([1.0])          # P(hits in the window), P(hits of n interactions)
    for probability in stats.poisson.pmf(np.arange(multiplicity), mean):          # every interaction has at least one hit
        held[:len(hits_of_n)] += probability * hits_of_n
        hits_of_n = np.convolve(hits_of_n, sizes)[:multiplicity]
    return interactions_per_s * sum(share * held[multiplicity - s:].sum() for s, share in shares.items())


class FakeBursts(unittest.TestCase):
    def test_every_fake_rate_equals_the_formula_written_out(self):
        burst = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))["burst"]
        shares = {int(size): share for size, share in burst["measured_hits_per_interaction"].items()}
        conditions = {"nominal": (1.0, burst["fake_rate_hz"]), "background_up": (1.15, burst["fake_rate_hz_shifted"]["background_up"]),
                      "background_surge": (1.6, burst["fake_rate_hz_shifted"]["background_surge"])}
        self.assertEqual(set(burst["fake_rate_hz_shifted"]), set(conditions) - {"nominal"})
        for name, (factor, rates) in conditions.items():
            for column, interactions_per_s in {"low": 2.0e5, "mid": 4.0e5, "high": 6.0e5}.items():
                expected = written_out_fake_rate(interactions_per_s * factor, shares, 70)
                self.assertTrue(math.isclose(rates[column], expected, rel_tol=1e-6), (name, column, rates[column], expected))
        self.assertTrue(math.isclose(burst["control"]["predicted_hz"], written_out_fake_rate(6.0e5, shares, 45), rel_tol=1e-6))

    def test_uncertainty_of_the_fake_rates_is_the_spread_of_random_draws(self):
        """Measure the hits of 6e5 interactions again and again, and put each result through the formula written out."""
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        shares = {int(size): share for size, share in summary["burst"]["measured_hits_per_interaction"].items()}
        draws = np.random.default_rng(110).multinomial(600_000, list(shares.values()), 1500) / 600_000
        design = json.loads((COMMITTED_OUTPUT / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
        stated = {"nominal": design["rate_estimate"]["columns"], **{row["id"]: row["columns"] for row in design["robustness"]}}
        self.assertEqual(set(stated), {"nominal", *run.VARIATIONS})
        spread, percent = {}, {}
        for name, columns in stated.items():
            factor = {"background_up": 1.15, "background_surge": 1.6}.get(name, 1.0)
            for column in columns:
                interactions_per_s = {"low": 2.0e5, "mid": 4.0e5, "high": 6.0e5}[column["column"]] * factor
                if interactions_per_s not in spread:
                    spread[interactions_per_s] = np.std([written_out_fake_rate(interactions_per_s, dict(zip(shares, draw)), 70) for draw in draws], ddof=1)
                (monitor,) = [stage for stage in column["stages"] if stage["stage"] == "burst_monitor"]
                with self.subTest(condition=name, column=column["column"]):
                    self.assertTrue(0.92 < monitor["or_rate_uncertainty_hz"] / spread[interactions_per_s] < 1.08,
                                    (monitor["or_rate_uncertainty_hz"], spread[interactions_per_s]))
                    self.assertAlmostEqual(monitor["bandwidth_uncertainty_Bps"] / monitor["bandwidth_Bps"],
                                           monitor["or_rate_uncertainty_hz"] / monitor["or_rate_hz"], delta=1e-9)
                if name == "nominal":
                    percent[column["column"]] = f"{100 * monitor['or_rate_uncertainty_hz'] / monitor['or_rate_hz']:.1f} %"
        text = " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split())
        self.assertIn(f"{percent['high']} at the highest intensity, {percent['mid']} at the middle one and {percent['low']} at the lowest", text)
        self.assertIn(f"{percent['low']} (low), {percent['mid']} (mid), {percent['high']} (high)", design["rate_estimate"]["extrapolation"]["notes"])

    def test_stated_sensitivity_to_the_interaction_rate(self):
        """The rate of the interactions is taken as known; the README and the design say so, with the slope of the formula written out."""
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        shares = {int(size): share for size, share in summary["burst"]["measured_hits_per_interaction"].items()}
        slope, more = {}, {}
        for column, rate in {"low": 2.0e5, "mid": 4.0e5, "high": 6.0e5}.items():
            below, nominal, above = (written_out_fake_rate(factor * rate, shares, 70) for factor in (0.999, 1.0, 1.001))
            slope[column], more[column] = math.log(above / below) / math.log(1.001 / 0.999), 100 * (above / nominal - 1)
        design = json.loads((COMMITTED_OUTPUT / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
        self.assertIn("rate of the background interactions is taken as known, and its uncertainty is not included: d ln(fake rate) / d ln(interaction rate) = "
                      f"{slope['low']:.1f} (low), {slope['mid']:.1f} (mid), {slope['high']:.1f} (high)", design["rate_estimate"]["extrapolation"]["notes"])
        text = " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split())
        counted = 1.0 / math.sqrt(6.0e5 * run.QUIET_STREAM_S)
        for stated in ("**The rate of the background interactions is taken as known.**",
                       f"0.1 % more interactions give {more['high']:.1f} % more fake bursts at the highest intensity and {more['low']:.1f} % more at the lowest "
                       f"(logarithmic slopes {slope['high']:.1f} and {slope['low']:.1f})",
                       f"with a relative uncertainty of {100 * counted:.2f} %, it would add another {100 * counted * slope['high']:.1f} %"):
            self.assertIn(stated, text)
        self.assertIn("with the rate of the interactions taken as known", run.report_text(summary))

    def coverage(self, streams: int, seed: int) -> dict:
        """Streams of 1 s: how often the interval of the example, and the Poisson one, hold the exact rate; and the spread of the counts."""
        rng, exact = np.random.default_rng(seed), written_out_fake_rate(6.0e5, run.HITS, 45)
        held, held_poisson, rates, variances = 0, 0, [], []
        for _ in range(streams):
            moments = np.sort(rng.random(rng.poisson(6.0e5)))
            result = run.clumped_interval(np.repeat(moments, rng.choice(list(run.HITS), len(moments), p=list(run.HITS.values()))), 1.0, 45)
            low, high = result["interval_hz"]
            rate = 0.5 * (low + high)
            held += low <= exact <= high
            held_poisson += stats.chi2.ppf(0.025, 2 * rate) / 2 <= exact <= stats.chi2.isf(0.025, 2 * rate + 2) / 2
            rates.append(rate)
            variances.append(result["uncertainty_hz"] ** 2)
        return {"held": held / streams, "held_poisson": held_poisson / streams, "mean_over_exact": float(np.mean(rates) / exact),
                "uncertainty_over_spread": float(np.sqrt(np.mean(variances)) / np.std(rates, ddof=1))}

    def test_interval_of_the_control_count_covers(self):
        """In 1000 streams 94.5 %. A Poisson error, which takes every burst as independent, is too small by a factor of 1.5."""
        result = self.coverage(100, 107)
        self.assertGreaterEqual(result["held"], 0.90, result)
        self.assertLess(result["held_poisson"], 0.90, result)
        self.assertTrue(0.8 < result["uncertainty_over_spread"] < 1.25, result)

    @unittest.skipUnless(os.environ.get("HEP_SLOW_TESTS") == "1", "slow; run with HEP_SLOW_TESTS=1")
    def test_coverage_in_a_thousand_streams(self):
        result = self.coverage(STREAMS, STREAM_SEED)
        print(f"\ncontrol count: {json.dumps(result)}", file=sys.stderr)
        self.assertTrue(0.93 <= result["held"] <= 0.97, result)
        # two streams of freedom: one that lies on an edge of its interval can change sides in the last digit of another machine
        self.assertAlmostEqual(result["held"], COVERAGE, delta=0.0021)
        self.assertAlmostEqual(result["held_poisson"], POISSON_COVERAGE, delta=0.0021)

    def test_the_readme_gives_the_coverage_that_the_slow_test_measures(self):
        text = " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split())
        self.assertIn(f"in {STREAMS} simulated streams it held the exact rate in {100 * POISSON_COVERAGE:.1f} %, not in 95 %. The example takes the variance "
                      f"from blocks of {1e3 * run.BLOCK_S:.0f} ms, and this interval held it in {100 * COVERAGE:.1f} %", text)

    def test_the_other_numbers_of_the_readme(self):
        text = " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split())
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        burst, surge = summary["burst"], summary["conditions"]["background_surge"]
        orders = math.log10(burst["fake_rate_hz"]["high"] / burst["fake_rate_hz_if_hits_were_independent"])
        for stated in (f"one slice in {summary['sizing']['prescale']} is stored whole, for a width of {summary['sizing']['target_sigma']} in each energy bin",
                       f"The search leaves {run.SEARCH_HEADROOM:.0%} of each limit free, the design only {run.HEADROOM:.0%}".replace("%", " %"),
                       f"at least {burst['multiplicity']} hits in a sliding window of {1e6 * burst['window_s']:.0f} us",
                       f"comes out {-run.TAIL_GEV * (run.BASELINE @ run.ENERGY_WEIGHTS):.2f} GeV lower per interaction",
                       f"{100 * run.MASKED_SHARE:.0f} % lie in channels that the software masks",
                       f"With {100 * (surge['shift']['interactions'] - 1):.0f} % more background the burst monitor fires at "
                       f"{surge['columns']['high']['fake_burst_rate_hz']:.0f} Hz",
                       f"lower by {['eight', 'nine', 'ten'][round(orders) - 8]} orders of magnitude"):
            self.assertIn(stated, text)

    def test_report_check_and_design_use_one_uncertainty(self):
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        control = summary["burst"]["control"]
        counted, name = control["counted"], "the rate of fake bursts counted in the stream agrees with the scan statistics"
        low, high = counted["interval_hz"]
        self.assertAlmostEqual((high - low) / 2, 1.959964 * counted["uncertainty_hz"], delta=1e-4)
        self.assertGreater(counted["variance_over_mean"], 1.5)
        self.assertIn(f"{counted['rate_hz']:.0f} +- {counted['uncertainty_hz']:.0f} counted (95 % interval {low:.0f} to {high:.0f}",
                      run.report_text(summary))
        for predicted, agrees in ((low * 1.001, True), (high * 0.999, True), (low * 0.999, False), (high * 1.001, False)):
            control["predicted_hz"] = predicted
            self.assertEqual(run.checks(summary)[name], agrees, predicted)
        design = json.loads((COMMITTED_OUTPUT / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))["extension"]
        (burst,) = [path for path in design["paths"] if path["id"] == "beam_burst"]
        independence = burst["logic"]["channel_independence"]["test"]
        self.assertAlmostEqual(independence["uncertainty"] / independence["result"], counted["uncertainty_hz"] / counted["rate_hz"], delta=1e-9)

    def test_a_stored_burst_holds_every_slice_of_the_window(self):
        start = np.random.default_rng(108).random(1000) * run.SLICE_S
        touched = np.floor((start + run.WINDOW_S) / run.SLICE_S) - np.floor(start / run.SLICE_S) + 1
        self.assertEqual(set(touched), {run.BURST_BYTES / run.UNREDUCED_BYTES})


def project_report(root: Path) -> tuple:
    """(status, findings) of the project check of the only design in this folder."""
    report = check_project(root, root / "artifacts", None, root / "exposure.json")
    (design,) = report["designs"]
    return report["status"], report["findings"] + design["findings"]


class Artifacts(unittest.TestCase):
    def test_committed_design_passes_the_project_check(self):
        status, findings = project_report(COMMITTED_OUTPUT)
        self.assertEqual(status, "ok", findings)
        self.assertEqual({(finding["severity"], finding["code"], finding["path"]) for finding in findings}, {
            ("warning", "trigger_design.td4_budget_exceeded", "$.extension.robustness.background_surge.columns.high.burst_monitor"),
            ("warning", "trigger_design.td13_no_specification", "$.extension.samples")})

    def test_committed_artifacts_validate(self):
        for path in sorted((COMMITTED_OUTPUT / "artifacts").iterdir()):
            report = validate_artifact(json.loads(path.read_text(encoding="utf-8")))
            self.assertEqual([finding.code for finding in report.findings if finding.severity != "warning"], [], path.name)

    def test_objective_is_registered_before_the_evaluation_sample_is_seen(self):
        """The optimization sample was open at that time, and the record says so; the evaluation sample and the references were not."""
        decision, exposure = (json.loads((COMMITTED_OUTPUT / name).read_text(encoding="utf-8")) for name in ("objective_decision.json", "exposure.json"))
        seen = exposure["entries"][:decision["seen"]["through_seq"]]
        self.assertEqual([entry["release_id"] for entry in seen], ["optimization-sample"])
        self.assertTrue(all(entry["time"] > decision["time"] for entry in exposure["entries"][len(seen):]))
        self.assertGreater(json.loads((COMMITTED_OUTPUT / "artifacts" / "search_run.json").read_text(encoding="utf-8"))["provenance"]["created"], decision["time"])
        done = subprocess.run([sys.executable, "-B", str(PLUGIN / "contracts" / "lineage.py"), "decision", str(COMMITTED_OUTPUT / "objective_decision.json"),
                               "--exposure", str(COMMITTED_OUTPUT / "exposure.json")], capture_output=True, text=True, timeout=120)
        self.assertEqual((done.returncode, json.loads(done.stdout)["status"]), (0, "valid"), done.stdout + done.stderr)

    def test_the_run_ends_after_its_last_sample_and_lists_the_samples(self):
        """The summary that the run hashes holds results of every sample, so an earlier date would contradict the exposure record."""
        record, design, exposure = (json.loads((COMMITTED_OUTPUT / name).read_text(encoding="utf-8")) for name in (
            "artifacts/search_run.json", "artifacts/trigger_design.json", "exposure.json"))
        for artifact in (record, design):
            self.assertGreater(artifact["provenance"]["created"], max(entry["time"] for entry in exposure["entries"]))
        manifest = {item["path"]: item["sha256"] for item in record["extension"]["input_manifest"]}
        self.assertEqual(manifest, {sample["file"]["ref"]: sample["file"]["sha256"] for sample in design["extension"]["samples"]})
        for path, digest in {**manifest, **record["extension"]["output_hashes"]}.items():
            self.assertEqual(hashlib.sha256((COMMITTED_OUTPUT / path).read_bytes()).hexdigest(), digest, path)
        self.assertIn("The times in the decision, the exposure record and the run are those of an invented history.",
                      " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split()))

    def test_the_design_names_the_samples_that_were_used(self):
        design, exposure = (json.loads((COMMITTED_OUTPUT / name).read_text(encoding="utf-8")) for name in ("artifacts/trigger_design.json", "exposure.json"))
        design = design["extension"]
        files = {sample["id"]: json.loads((COMMITTED_OUTPUT / sample["file"]["ref"]).read_text(encoding="utf-8")) for sample in design["samples"]}
        self.assertEqual([entry["release_id"] for entry in exposure["entries"]], [sample["release_id"] for sample in design["samples"]])
        (agreement,) = design["online_inputs"]["data_model_agreement"]
        parts = {part["seed"]: part for part in files[agreement["sample"]]["parts"]}
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(parts[run.SEEDS["recorded"]]["unreduced_clusters"], summary["online_inputs"]["data_events"])
        for plan in design["efficiency_plan"]:
            self.assertEqual(plan["sizing"]["samples"], "not-applicable")          # both are calculated from constants
            self.assertEqual(plan["bias_check"]["samples"], [agreement["sample"]])
        self.assertEqual(parts[run.SEEDS["references"]]["unreduced_clusters"], sum(summary["efficiency"]["unreduced"]["total"]))
        self.assertEqual(files["quiet-stream"]["seed"], run.SEEDS["burst"])
        self.assertIn("quiet-stream", design["rate_estimate"]["samples"])
        reduction, monitor = design["rate_estimate"]["extrapolation"]["form"].split("; ")
        self.assertEqual(reduction, "reduction: none, measured in every column")
        self.assertRegex(monitor, f"^burst_monitor: calculated .* in the column {files['quiet-stream']['intensity']}$")

    def test_a_cluster_is_kept_only_by_its_own_channel(self):
        """The definition is written where a reader looks for it, and the counting follows it: background clusters do not change the result."""
        text = " ".join(run.__doc__.split())
        self.assertIn("A cluster counts as kept only if its own channel passes the threshold.", text)
        self.assertIn("it counts as kept only if this channel passes the threshold", " ".join((EXAMPLE / "README.md").read_text(encoding="utf-8").split()))
        threshold, _ = chosen_design()
        first = run.unreduced_counts(np.random.default_rng(109), threshold, 10)
        with mock.patch.object(run, "CLUSTER_PROBABILITY", 0.9):
            second = run.unreduced_counts(np.random.default_rng(109), threshold, 10)
        self.assertTrue((np.array(first) == np.array(second)).all())

    def test_a_broken_budget_is_an_error(self):
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        summary["conditions"]["online_scale_up"]["columns"]["high"]["bandwidth_Bps"] = run.STORAGE_LIMIT_BYTES_PER_S
        with tempfile.TemporaryDirectory() as folder:
            run.write_project(Path(folder), summary)
            status, findings = project_report(Path(folder))
            self.assertEqual(status, "error")
            self.assertIn("trigger_design.td4_budget_exceeded", [finding["code"] for finding in findings if finding["severity"] == "error"])


class Outputs(unittest.TestCase):
    def same(self, regenerated, committed, path="$"):
        if isinstance(committed, dict):
            self.assertEqual(list(regenerated), list(committed), path)
            for key in committed:
                # Another machine gives other last digits, so numbers are compared with a tolerance and hashes of regenerated files not at all.
                if key not in ("sha256", "output_hashes", "version"):          # version: of the tool, a new one with each contract
                    self.same(regenerated[key], committed[key], f"{path}.{key}")
        elif isinstance(committed, list):
            self.assertEqual(len(regenerated), len(committed), path)
            for i, (a, b) in enumerate(zip(regenerated, committed)):
                self.same(a, b, f"{path}[{i}]")
        elif isinstance(committed, float) and isinstance(regenerated, (int, float)):
            self.assertTrue(math.isclose(regenerated, committed, rel_tol=1e-9, abs_tol=1e-15), f"{path}: {regenerated} against {committed}")
        else:
            self.assertEqual(regenerated, committed, path)

    def test_regenerated_outputs_equal_the_committed_ones(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(run.main(["--out", folder]), 0)
            names = sorted(path.relative_to(folder).as_posix() for path in Path(folder).rglob("*") if path.is_file())
            self.assertEqual(names, sorted(path.relative_to(COMMITTED_OUTPUT).as_posix() for path in COMMITTED_OUTPUT.rglob("*") if path.is_file()))
            self.assertLessEqual(len(names), 10)
            for name in names:
                if name.endswith(".json"):
                    regenerated, committed = (json.loads((base / name).read_text(encoding="utf-8")) for base in (Path(folder), COMMITTED_OUTPUT))
                    self.same(without_writer_versions(regenerated), without_writer_versions(committed), name)
            self.assertEqual(project_report(Path(folder))[0], "ok")
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        self.assertEqual(run.report_text(summary), (COMMITTED_OUTPUT / "report.md").read_text(encoding="utf-8"))

    def test_optimism_and_variations_are_reported(self):
        summary = json.loads((COMMITTED_OUTPUT / "summary.json").read_text(encoding="utf-8"))
        self.assertGreater(summary["search"]["optimism"]["uncertainty"], 0.0)
        self.assertEqual(set(summary["conditions"]), {"nominal", *run.VARIATIONS})
        self.assertTrue(all(row["holds"] for row in summary["conditions"].values() if row["must_hold"]))
        self.assertFalse(summary["conditions"]["background_surge"]["holds"])
        self.assertTrue(all(summary["checks"].values()))


if __name__ == "__main__":
    unittest.main()
