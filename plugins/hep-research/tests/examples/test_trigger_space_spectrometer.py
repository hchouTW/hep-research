"""examples/trigger-space-spectrometer: regeneration of the committed output, and the generating model against direct calculations. No closure gate."""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

try:
    import numpy as np
    from scipy import integrate
    from contracts.validate import validate_artifact
    from tests._outputs import json_file_differences, text_differences
    from tests.examples import test_trigger_space_spectrometer_closure as ensembles
except ImportError:
    np = None

OUTPUT = Path(__file__).resolve().parents[2] / "examples" / "trigger-space-spectrometer" / "output"


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class SpaceSpectrometerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = ensembles.load_example()
        cls.folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.folder.cleanup)
        with contextlib.redirect_stdout(io.StringIO()), cls.example.repro.on():
            cls.results, cls.draft = cls.example.run(Path(cls.folder.name))

    def test_every_criterion_passes(self):
        self.assertEqual([name for name, passed in self.results["pass"].items() if not passed], [])

    def test_committed_output_is_regenerated(self):
        for name in ("results.json", "rate_table.json"):
            self.assertEqual(json_file_differences(Path(self.folder.name) / name, OUTPUT / name), [], name)
        fresh, committed = ((folder / "report.md").read_text(encoding="utf-8") for folder in (Path(self.folder.name), OUTPUT))
        self.assertEqual(text_differences(fresh, committed), [])
        self.assertEqual({path.name for path in OUTPUT.iterdir()}, {"results.json", "rate_table.json", "report.md"})

    def test_ensembles_use_the_prescales_of_the_sizing(self):
        self.assertEqual(self.results["prescales"], ensembles.PRESCALES)

    def test_veto_survival_is_the_average_over_the_orbit_position(self):
        e = self.example
        for c in range(e.BINS):
            def survival(u, weight=0.0):
                return np.exp(-e.VETO_HZ[c] * e.VETO_WIDTH_S * (0.2 + 1.6 * u)) * (1 + weight * (2 * u - 1))
            self.assertAlmostEqual(integrate.quad(survival, 0, 1)[0], e.veto_survival(c), places=12)
            self.assertAlmostEqual(integrate.quad(survival, 0, 1, args=(0.5,))[0], e.biased_survival(0.5)[c], places=12)

    def test_input_rate_and_efficiency_of_generated_events(self):
        """30 rate samples and 30 signal samples of a seed of this test: rate, and efficiency of the chosen design, per bin within 4.5 sigma."""
        e, rates, passed, probes = self.example, [], np.zeros(self.example.BINS), np.zeros(self.example.BINS)
        rng = np.random.default_rng(424242)
        for _ in range(30):
            rates.append(ensembles.input_rates(e, e.rate_sample(rng, 0), e.CHOSEN))
            signal = e.signal_sample(rng, 0)
            offline = (signal["planes_hit"] >= 3) & (signal["offline_score"] >= e.CHOSEN["offline_cut"])
            fired = e.fired_paths(signal, e.CHOSEN)["negative"]
            probes += np.bincount(signal["orbit_bin"][offline], minlength=e.BINS)
            passed += np.bincount(signal["orbit_bin"][offline & fired], minlength=e.BINS)
        pull = (np.mean(rates, axis=0) - e.true_input_rate(e.CHOSEN, ensembles.PRESCALES)) / (np.std(rates, axis=0, ddof=1) / np.sqrt(30))
        self.assertLess(np.abs(pull).max(), 4.5)
        truth = e.negative_efficiency()
        self.assertLess(np.abs((passed / probes - truth) / np.sqrt(truth * (1 - truth) / probes)).max(), 4.5)

    def test_the_two_terms_of_the_mean_rate_error_add_up(self):
        """Binned minus mean-rate yield = -tau T cov_t(eps A, m) + T <eps A> (<f> - f(mean n)), m the recorded rate. Both terms are positive here at every
        candidate, so they cannot cancel."""
        e = self.example
        for design in ensembles.designs(e):
            y = e.true_yields(design, ensembles.PRESCALES)
            share, signal = e.TIME_SHARE, y["kept_per_bin"] / e.WALL_CLOCK_S
            recorded = y["input_rate_hz"] * y["live_fraction"]
            covariance = share @ (signal * recorded) - (share @ signal) * (share @ recorded)
            linear = -e.DEAD_TIME_S * e.MISSION_S * covariance
            jensen = e.MISSION_S * (share @ signal) * (share @ y["live_fraction"] - 1 / (1 + share @ y["input_rate_hz"] * e.DEAD_TIME_S))
            self.assertAlmostEqual((linear + jensen) / (y["binned"] - y["mean_rate"]), 1, places=9)
            self.assertGreater(linear, 0)
            self.assertGreater(jensen, 0)

    def test_every_closure_bin_has_enough_passing_and_failing_probes(self):
        e, truth = self.example, self.example.closure_truth(ensembles.PRESCALES)
        self.assertGreater((e.expected_probes(ensembles.PRESCALES)["unbiased"] * np.minimum(truth, 1 - truth)).min(), 40)

    def test_design_artifact_leaves_only_the_gap_of_the_schema(self):
        """Until trigger-design/1 a reference that is looser than the path is refused (schema-decisions.md, row looser-reference)."""
        def reference(name):
            return {"ref": name, "sha256": "0" * 64}
        document = self.example.design_artifact(self.draft, self.results, {
            "results": reference("output/results.json"), "registration": reference("decisions/objective.json"),
            "exposure_record": reference("records/exposure.json")})
        self.assertEqual(document["unresolved_inputs"], [])
        findings = {(f.severity, f.code) for f in validate_artifact(document).findings if f.severity != "warning"}
        self.assertEqual(findings, {("error", "trigger_design.td1_reference_not_independent")})


if __name__ == "__main__":
    unittest.main()
