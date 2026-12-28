"""examples/trigger-space-spectrometer: regeneration of the committed output, the project check of the design, the generating model against direct
calculations, and planted faults (PlantedFaultTest). The closure gates are in test_trigger_space_spectrometer_closure.py."""
from __future__ import annotations

import contextlib
import functools
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

try:
    import numpy as np
    from scipy import integrate, stats
    from contracts import lineage, trigger_design
    from contracts.validate import validate_artifact
    from tests._outputs import numeric_differences, text_differences, without_writer_versions
    from tests.examples import test_trigger_space_spectrometer_closure as ensembles
except ImportError:
    np = None

PLUGIN = Path(__file__).resolve().parents[2]
COMMITTED_OUTPUT = PLUGIN / "examples" / "trigger-space-spectrometer" / "output"
HASHES = ("sha256", "output_hashes", "script_sha256", "draft_sha256", "plugin_release", "version")    # and what a release or a contract changes
# The README explains each of them.
WARNINGS = {"trigger_design.online_inputs_not_stated", "trigger_design.td5_variable_not_bound", "trigger_design.td13_no_specification"}


@functools.lru_cache
def regenerated_project() -> tuple:
    """The whole project with its samples, and the results; written once for all tests of this module."""
    folder, example = tempfile.TemporaryDirectory(), ensembles.load_example()
    unittest.addModuleCleanup(regenerated_project.cache_clear)
    unittest.addModuleCleanup(folder.cleanup)
    with example.repro.on():
        return Path(folder.name) / "project", example.run(Path(folder.name) / "project")


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def without_hashes(node):
    if isinstance(node, dict):
        return {key: without_hashes(value) for key, value in node.items() if key not in HASHES}
    return [without_hashes(value) for value in node] if isinstance(node, list) else node


def project_findings(project: Path) -> tuple:
    """Status and findings (severity, code) of the project check."""
    report = trigger_design.check_project(project, project / "artifacts", project / "decisions", project / "exposure.json")
    return report["status"], [(f["severity"], f["code"]) for f in report["findings"] + [f for d in report["designs"] for f in d["findings"]]]


def yield_pull(results: dict) -> float:
    """Yield of the binned search on the evaluation events against the generating model, in units of its uncertainty."""
    search = results["search"]
    return (search["evaluation_yield"] - search["true_binned_yields"]["binned"]) / search["evaluation_yield_uncertainty"]


def three_of_four_rate(singles_hz: float, window_s: float) -> float:
    """Random coincidences of 3 of 4 equal planes: a hit opens the window, and at least two of the other three planes have a hit in it."""
    return 4 * singles_hz * float(stats.binom.sf(1, 3, -np.expm1(-singles_hz * window_s)))


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class SpaceSpectrometerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example, (cls.project, cls.results) = ensembles.load_example(), regenerated_project()

    def test_every_criterion_passes(self):
        self.assertEqual([name for name, passed in self.results["pass"].items() if not passed], [])

    def test_committed_output_is_regenerated(self):
        """Numbers with a tolerance. Another machine may give other last digits, so the hashes of regenerated files are left out."""
        for name in self.example.COMMITTED:
            fresh, committed = self.project / name, COMMITTED_OUTPUT / name
            with self.subTest(name):
                if name.endswith(".md"):
                    self.assertEqual(text_differences(fresh.read_text(encoding="utf-8"), committed.read_text(encoding="utf-8")), [])
                else:
                    self.assertEqual(numeric_differences(*(without_writer_versions(without_hashes(read(path))) for path in (fresh, committed))), [])
        self.assertEqual({path.relative_to(COMMITTED_OUTPUT).as_posix() for path in COMMITTED_OUTPUT.rglob("*") if path.is_file()}, set(self.example.COMMITTED))
        self.assertLessEqual(len(self.example.COMMITTED), 10)

    def test_committed_files_name_each_other_by_their_hashes(self):
        design = read(COMMITTED_OUTPUT / "artifacts" / "trigger_design.json")["extension"]
        named = [design["objective"]["registration"], design["exposure_record"], design["optimization"]["search_run"], design["optimization"]["pareto_file"],
                 design["efficiency_plan"][0]["bias_check"]["file"]]
        self.assertEqual([lineage.file_sha256(COMMITTED_OUTPUT / item["ref"]) for item in named], [item["sha256"] for item in named])

    def test_design_passes_the_rules_and_the_project_check(self):
        for folder in (self.project, COMMITTED_OUTPUT):
            document = read(folder / "artifacts" / "trigger_design.json")
            self.assertEqual((document["status"], document["unresolved_inputs"]), (["synthetic"], []))
            self.assertEqual([f for f in validate_artifact(document).findings if f.severity != "warning"], [])
        status, findings = project_findings(self.project)
        self.assertEqual((status, {code for _, code in findings}, {severity for severity, _ in findings}), ("ok", WARNINGS, {"warning"}))

    def test_objective_was_decided_before_anything_was_opened(self):
        with contextlib.redirect_stdout(io.StringIO()) as answer:
            code = lineage.main(["decision", str(COMMITTED_OUTPUT / "decisions" / "objective.json"), "--exposure", str(COMMITTED_OUTPUT / "exposure.json")])
        report = json.loads(answer.getvalue())
        self.assertEqual((code, report["status"], report["exposure_at_decision"]["state"]), (0, "valid", "unexposed"))

    def test_yield_of_the_search_is_that_of_the_model(self):
        self.assertLess(abs(yield_pull(self.results)), 4)

    def test_formula_of_independent_planes_is_that_of_a_direct_count(self):
        region = self.results["coincidence"]["regions"]["inside_validity"]
        expected = three_of_four_rate(region["singles_hz"], self.example.WINDOW_S)
        self.assertAlmostEqual(region["independent_planes"]["rate_hz"] / expected, 1, delta=0.003)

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


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class PlantedFaultTest(unittest.TestCase):
    """Each fault must break a requirement that the correct example meets. Faults of the closure are in test_trigger_space_spectrometer_closure.py."""
    @classmethod
    def setUpClass(cls):
        cls.example, (cls.project, cls.results) = ensembles.load_example(), regenerated_project()
        cls.files = {role: [cls.project / "samples" / f"{kind}_{role}.npz" for kind in ("rate", "signal")] for role in ("optimization", "evaluation")}

    def search(self, **changes) -> dict:
        """The binned search of the example with some entries of its input replaced."""
        problem = {**self.example.search_problem(self.files, self.results["prescales"]), **changes}
        with tempfile.TemporaryDirectory() as name:
            return self.example.optimize(problem, Path(name))["chosen"]

    def edited_project(self, edit, extra=None) -> tuple:
        with tempfile.TemporaryDirectory() as name:
            project = Path(name) / "project"
            shutil.copytree(self.project, project)
            path = project / "artifacts" / "trigger_design.json"
            document = read(path)
            edit(document["extension"])
            path.write_text(json.dumps(document), encoding="utf-8")
            if extra:
                extra(project)
            return project_findings(project)

    def test_dropped_live_fraction(self):
        self.assertEqual(self.search()["design"], self.example.CHOSEN)
        self.assertNotEqual(self.search(dead_time={"model": "none"})["design"], self.example.CHOSEN)

    def test_live_fraction_at_the_mean_rate(self):
        averaged = self.example.search_problem(self.files, self.results["prescales"], "mean_rate")
        self.assertNotEqual(self.search(**averaged)["design"], self.example.CHOSEN)

    def test_live_time_exposure_counts_the_dead_time_twice(self):
        problem = self.example.search_problem(self.files, self.results["prescales"])
        live = self.results["orbit"]["live_fraction"]
        chosen = self.search(condition_bins=[{**b, "wall_clock_s": b["wall_clock_s"] * f} for b, f in zip(problem["condition_bins"], live)])["evaluation"]
        search = {**self.results["search"], "evaluation_yield": chosen["figure_of_merit"],
                  "evaluation_yield_uncertainty": chosen["figure_of_merit_uncertainty"]}
        self.assertGreater(abs(yield_pull({"search": search})), 4)

    def test_missing_number_of_combinations(self):
        """The tool without C(4, 3) = 4 against the direct count."""
        sys.path.insert(0, str(self.example.TOOLS))
        self.addCleanup(sys.path.remove, str(self.example.TOOLS))
        import coincidence_logic
        region, formula = self.results["coincidence"]["regions"]["inside_validity"], coincidence_logic.leading_order
        arguments = ["accidentals", "--status", "synthetic", *(part for name, value in (
            ("required_channels", 3), ("channels", 4), ("rate_hz", region["singles_hz"]), ("width_s", self.example.WINDOW_S),
            ("window_convention", "first-hit-opens-window")) for part in ("--set", f"{name}={value}"))]

        def ratio():
            with contextlib.redirect_stdout(io.StringIO()) as answer:
                coincidence_logic.main(arguments)
            return json.loads(answer.getvalue())["contract"]["accidentals"]["rate_hz"] / three_of_four_rate(region["singles_hz"], self.example.WINDOW_S)
        self.assertAlmostEqual(ratio(), 1, delta=0.003)
        with mock.patch.object(coincidence_logic, "leading_order", lambda *a: formula(*a) / 4):
            self.assertGreater(abs(ratio() - 1), 0.7)

    def test_same_sample_for_search_and_evaluation(self):
        def edit(design):
            design["optimization"]["evaluation_samples"] = design["optimization"]["optimization_samples"]
        status, findings = self.edited_project(edit)
        self.assertEqual(status, "error")
        self.assertIn(("error", "trigger_design.td6_samples_not_disjoint"), findings)
        with tempfile.TemporaryDirectory() as name:
            problem = self.example.search_problem({**self.files, "evaluation": self.files["optimization"]}, self.results["prescales"])
            with self.assertRaisesRegex(RuntimeError, "share events"):
                self.example.optimize(problem, Path(name))

    def test_reading_a_blinded_observable(self):
        """The signal sample as recorded data, in a project whose measurement blinds the offline score above 10."""
        sys.path.insert(0, str(PLUGIN / "tests" / "contracts"))
        self.addCleanup(sys.path.remove, str(PLUGIN / "tests" / "contracts"))
        from make_fixtures import measurement_v26

        def specification(project):
            def bind(document, extension):
                document.update(required_capabilities=["measurement:trigger-design-v1"], inputs=[{
                    "ref": "artifacts/trigger_design.json", "artifact_type": "trigger-design", "status": ["synthetic"],
                    "sha256": lineage.file_sha256(project / "artifacts" / "trigger_design.json")}])
                extension.update(trigger_design_ref="artifacts/trigger_design.json",
                                 blinding={"blinded": True, "mask": {"intervals": [{"variable": "offline_score", "low": 10.0, "high": 20.0}]}})
                extension["corrections"][0]["trigger_plan_ref"] = "efficiency_of_negative_from_unbiased"
            (project / "artifacts" / "measurement_spec.json").write_text(json.dumps(measurement_v26(bind)), encoding="utf-8")

        def codes(high):
            def edit(design):
                sample = next(s for s in design["samples"] if s["id"] == "signal_evaluation")
                sample.update(origin="data", regions_read=[], observables_read=[{"variable": "offline_score", "low": 0.0, "high": high}])
            return {code for _, code in self.edited_project(edit, specification)[1] if ".td13_" in code or ".spec_" in code}
        self.assertEqual(codes(10.0), set())
        self.assertEqual(codes(12.0), {"trigger_design.td13_blinded_data_read"})


if __name__ == "__main__":
    unittest.main()
