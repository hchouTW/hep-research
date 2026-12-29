"""examples/trigger-space-spectrometer: regeneration of the committed output, the project check of the design, the generating model against direct
calculations, and planted faults (PlantedFaultTest). The closure gates are in test_trigger_space_spectrometer_closure.py."""
from __future__ import annotations

import contextlib
import functools
import io
import json
import os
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
ACCIDENTALS = PLUGIN / "docs" / "dev" / "trigger-selection" / "evidence" / "examples" / "trigger-space-spectrometer_accidentals.json"
TIGHT_BUDGET_HZ, TIGHT_DESIGN = 7500.0, {"threshold": 2.5, "planes": 3, "offline_cut": 3.0}      # the README quotes them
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

    def test_input_of_the_search_names_its_samples_beside_it(self):
        """Its hash is in the committed files, so a path of the machine or of a temporary folder would change them in every run."""
        problem = read(self.project / "samples" / "trigger_selection_optimize.input.json")
        self.assertEqual([sample["file"] for sample in problem["samples"]], [Path(sample["file"]).name for sample in problem["samples"]])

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

    def test_expected_accidentals_are_those_of_the_simulated_hits(self):
        """300 s of hits in a bin where second-order terms are below 1 %: about 18,600 coincidences.
        The rate that counts two side pairs more than once is 4.5 % higher."""
        e, c, seconds = self.example, 3, 300.0
        count = e.count_triples(e.hit_stream(np.random.default_rng(424243), c, seconds))
        self.assertLess(abs(count / seconds - sum(e.expected_accidentals(c).values())), 3 * np.sqrt(count) / seconds)

    def test_design_states_the_observed_accidentals_beside_the_independent_ones(self):
        region = self.results["coincidence"]["regions"]["outside_validity"]
        design = read(self.project / "artifacts" / "trigger_design.json")["extension"]
        observed = f"{region['independence_test']['accidentals_observed_hz']:.0f} +- "
        nodes = [path["logic"] for path in design["paths"] if "accidentals" in path["logic"]]
        self.assertEqual(len(nodes), 3)
        for node in nodes:
            self.assertIn(observed, node["accidentals"]["notes"])
            self.assertIn(observed, node["channel_independence"]["assumption"])

    def test_independence_test_shows_the_dependence(self):
        """The result of the test beside 'tested and wrong' is the pair excess: far from the zero of independent planes, and the rate of the side pairs."""
        planes = self.results["coincidence"]["regions"]["outside_validity"]["independence_test"]
        for path in read(self.project / "artifacts" / "trigger_design.json")["extension"]["paths"]:
            if "channel_independence" in path["logic"]:
                stated = path["logic"]["channel_independence"]["test"]
                self.assertAlmostEqual(stated["result"] / stated["uncertainty"], planes["pair_excess_sigma"], places=6)
                self.assertGreater(stated["result"], 5 * stated["uncertainty"])
                self.assertLess(abs(stated["result"] - planes["true_side_pair_rate_hz"]), 4 * stated["uncertainty"])

    def test_model_of_the_turn_on_is_in_the_file_that_the_design_names(self):
        turn_on = read(self.project / "artifacts" / "trigger_design.json")["extension"]["offline_binding"][0]["turn_on"]
        source = read(self.project / turn_on["model"]["ref"])["turn_on"]
        self.assertEqual([point["x"] for point in turn_on["bins"][0]["curve"]], [point["offline_score"] for point in source["points"]])
        for stated, point in zip(turn_on["bins"][0]["curve"], source["points"]):
            expected = stats.norm.cdf((stated["x"] - source["threshold"]) / source["online_resolution"])
            self.assertAlmostEqual(stated["efficiency"], point["efficiency"], places=9)
            self.assertAlmostEqual(stated["efficiency"], expected, places=9)

    def test_no_agreement_of_data_and_model_is_claimed(self):
        """Every sample is synthetic, so the design has nothing to compare."""
        design = read(self.project / "artifacts" / "trigger_design.json")["extension"]
        self.assertEqual({sample["origin"] for sample in design["samples"]}, {"synthetic"})
        self.assertNotIn("data_model_agreement", design["online_inputs"])
        self.assertIn("no data are compared", design["online_inputs"]["notes"])

    def test_report_names_the_path_of_every_efficiency(self):
        lines = (self.project / "report.md").read_text(encoding="utf-8").splitlines()
        headers = [line for line, below in zip(lines, lines[1:]) if below.startswith("|---")]
        titles = [title for line in headers for title in line.split("|") if "fficiency" in title]
        self.assertEqual(len(titles), 4)
        self.assertEqual([title for title in titles if "`charge_one`" not in title and "`negative`" not in title], [])

    def test_a_flagged_bias_check_of_any_path_fails_a_criterion(self):
        self.assertEqual({name: self.results["pass"].get(name) for name in self.example.bias_criteria(self.results)}, self.example.bias_criteria(self.results))
        for name in ("bias_check", "negative_bias_check", "high_charge_bias_check"):
            closure = {**self.results["closure"], name: {**self.results["closure"][name], "flagged": True}}
            self.assertIn(False, self.example.bias_criteria({**self.results, "closure": closure}).values(), name)

    def test_negative_path_has_its_own_bias_check(self):
        """The plan holds the check on negative particles; over replicas its z is a standard normal, and it is no wider than the first target of the sizing."""
        design, closure = read(self.project / "artifacts" / "trigger_design.json")["extension"], self.results["closure"]
        plans = {plan["id"]: plan["bias_check"] for plan in design["efficiency_plan"]}
        stated = plans["efficiency_of_negative_from_unbiased"]
        self.assertEqual(stated["result"], {key: closure["negative_bias_check"][key] for key in ("difference", "uncertainty")})
        self.assertNotEqual(stated["result"], plans["efficiency_of_charge_one_from_unbiased"]["result"])
        self.assertIn("path negative", stated["method"])
        self.assertIn("negative particles", stated["method"])
        self.assertLess(closure["negative_bias_check"]["uncertainty"], self.example.TARGET_NEGATIVE[0])
        z = [self.example.negative_check([424244, i], self.results["prescales"])["z"] for i in range(400)]
        self.assertLess(abs(np.mean(z)), 4 / np.sqrt(400))
        self.assertLess(abs(np.std(z) - 1), 4 / np.sqrt(800))

    def test_budget_shares_are_the_rates_of_the_paths_over_the_budget(self):
        """Within the rounding up to 1e-4, against the rate of every particle that fires the path in the generating model."""
        e, prescales = self.example, self.results["prescales"]
        design = read(self.project / "artifacts" / "trigger_design.json")["extension"]
        shares = {path["id"]: path["budget_share"] for path in design["paths"] if "budget_share" in path}
        crossing = sum(rate for name, (rate, *_) in e.SPECIES.items() if name != "side_pair")
        rates = {"unbiased": crossing * e.AT_LEAST_THREE + e.ACCIDENTAL_HZ, "calorimeter": crossing * e.CALORIMETER_SHARE}
        self.assertEqual(set(shares), set(rates))
        for path, rate in rates.items():
            after = max(rate / np.array([prescales[column][path] for column in e.COLUMNS])[e.COLUMN_OF_BIN]) / e.RATE_BUDGET_HZ
            self.assertAlmostEqual(shares[path], after, delta=0.1 * after + 1e-4)

    def test_budgets_exclude_no_candidate(self):
        candidates = self.results["search"]["candidates"]
        self.assertEqual(candidates["within_constraints"], candidates["with_the_offline_cut_on_the_plateau"])
        for text in (COMMITTED_OUTPUT / "report.md", COMMITTED_OUTPUT.parent / "README.md"):
            self.assertIn("budgets exclude no candidate", text.read_text(encoding="utf-8"))

    def test_formula_of_independent_planes_is_that_of_a_direct_count(self):
        region = self.results["coincidence"]["regions"]["inside_validity"]
        expected = three_of_four_rate(region["singles_hz"], self.example.WINDOW_S)
        self.assertAlmostEqual(region["independent_planes"]["rate_hz"] / expected, 1, delta=0.003)

    def test_hash_of_the_draft_does_not_depend_on_the_number_of_threads(self):
        """The same search with one and with four threads allowed by the caller. The numbers differ in the last digits if the tool follows the caller."""
        files = {role: [self.project / "samples" / f"{kind}_{role}.npz" for kind in ("rate", "signal")] for role in ("optimization", "evaluation")}
        problem, hashes = self.example.search_problem(files, self.results["prescales"]), set()
        for threads in "14":
            with tempfile.TemporaryDirectory() as name, mock.patch.dict(os.environ, dict.fromkeys(self.example.ONE_THREAD, threads)):
                self.example.optimize(problem, Path(name), "--out", Path(name) / "out", "--root", name, "--created", self.example.SEARCH_TIME)
                hashes.add(read(Path(name) / "out" / "computational_run.json")["extension"]["draft_sha256"])
        self.assertEqual(len(hashes), 1)

    def test_numbers_in_the_readme(self):
        """Each number of a result that the README quotes, from the results, the generating model or the stored study of the accidentals."""
        e, found, hits = self.example, self.results, read(ACCIDENTALS)["cutoff_01"]
        search, region, negative = found["search"], found["coincidence"]["regions"]["outside_validity"], found["closure"]["negative_bias_check"]
        planes, expected = region["independence_test"], e.expected_accidentals(0)
        true = {name: 1 - value / search["true_binned_yields"]["binned"] for name, value in search["true_binned_yields"].items()}
        lost = {name: [round(100 * x) for x in sorted((true[name], search["paired_differences"][name]["relative_difference"]))]
                for name in ("efficiency_only", "mean_rate")}
        self.assertEqual(len(set(lost["efficiency_only"])), 1)
        random_share = max(e.expected_accidentals(c)["three_random_hits"] / found["orbit"]["input_rate_hz"][c] for c in range(e.BINS))
        in_samples = e.ACCIDENTAL_HZ[0]
        above_formula = in_samples / (expected["side_pair_and_random_hit"] + expected["two_side_pairs"])
        above_hits = in_samples / (hits["observed_hz"] - expected["three_random_hits"])
        side_pair, rate = e.SPECIES["side_pair"], e.true_input_rate(e.CHOSEN, found["prescales"])[0]
        with mock.patch.dict(e.SPECIES, side_pair=(side_pair[0] / above_hits, *side_pair[1:])):
            change = rate / e.true_input_rate(e.CHOSEN, found["prescales"])[0] - 1
        delayed = hits["from_delayed_planes_hz"] / hits["observed_hz"] - 1
        text = " ".join((COMMITTED_OUTPUT.parent / "README.md").read_text(encoding="utf-8").split())
        for phrase in (
                "no veto, online charge one | " + ", ".join(str(found["prescales"][column]["charge_one"]) for column in e.COLUMNS) + " |",
                f"their own secondaries ({100 * e.SPECIES['heavy'][1]:.0f} % of them in this model)",
                f"takes the loosest one and loses {lost['efficiency_only'][0]} % of the yield",
                f"takes a too tight one and loses {lost['mean_rate'][0]} to {lost['mean_rate'][1]} %:",
                f"the hits give {planes['accidentals_observed_hz']:.0f} +- {planes['accidentals_observed_error_hz']:.0f} Hz, independent planes "
                f"{region['independent_planes']['rate_hz']:.0f} Hz.",
                f"an estimate {100 * delayed:.0f} % too high in that bin",
                f"of any candidate is {search['candidates']['largest_input_rate_hz'] / 1e3:.0f} kHz, "
                f"and {e.RATE_BUDGET_HZ * (1 - e.HEADROOM) / 1e3:.0f} kHz are allowed",
                f"With a rate budget of {TIGHT_BUDGET_HZ / 1e3:g} kHz the search would move to the threshold {TIGHT_DESIGN['threshold']:g}.",
                f"It reaches {negative['uncertainty']:.3f}, about the targets of its sizing ({min(e.TARGET_NEGATIVE):.3f} to {max(e.TARGET_NEGATIVE):.3f})",
                f"In the low-cutoff column alone it reaches only {negative['uncertainty_by_column'][0]:.2f},",
                f"with the probability {e.LOOSER_REFERENCE['inefficiency']:.4f}, from the plane efficiency of {e.PLANE_EFFICIENCY:g} in the model",
                f"({expected['three_random_hits']:.0f} Hz at the lowest cutoff by the leading-order formula, "
                f"at most {np.ceil(100 * random_share):.0f} % of the input rate)",
                f"it is {100 * (above_formula - 1):.0f} % above the leading-order formula and {100 * (above_hits - 1):.0f} % above simulated hits; "
                f"the input rate changes by {100 * change:.2f} %.",
                f"resolution of the online score in the model ({found['turn_on']['online_resolution']:g})"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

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

    def test_tight_rate_budget(self):
        """With 7500 Hz the search leaves the chosen design, and the project check refuses that design."""
        columns = self.example.search_problem(self.files, self.results["prescales"])["prescale_columns"]
        for column in columns:
            column["budget"]["rate_hz"] = TIGHT_BUDGET_HZ
        self.assertEqual(self.search(prescale_columns=columns)["design"], TIGHT_DESIGN)
        status, findings = self.edited_project(lambda design: design["graph"]["stages"][0]["budget"].update(rate_hz=TIGHT_BUDGET_HZ))
        self.assertEqual(status, "error")
        self.assertIn(("error", "trigger_design.td4_budget_exceeded"), findings)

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
