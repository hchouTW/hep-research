"""examples/trigger-streaming-reduction: the truth against direct calculations, the registered strengths of the planted fault, the design under the
validator, and the committed outputs regenerated. The closure gates have a module of their own."""
from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
