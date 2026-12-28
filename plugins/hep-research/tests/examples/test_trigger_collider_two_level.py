"""examples/trigger-collider-two-level: joint design of a two-level trigger and an offline selection, on SYNTHETIC events.

The committed output is reproduced, the truth of the closure equals a direct count of generated events, the planted fault moves one reference only, both
designs are judged alike, and the design fits its contract. The gates with 200 replicas are in test_trigger_collider_two_level_closure.py."""
import contextlib
import hashlib
import importlib.util
import io
import json
import math
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from contracts.lineage import entries_digest
from tests._outputs import without_writer_versions

PLUGIN = Path(__file__).resolve().parents[2]
SCRIPT = PLUGIN / "examples" / "trigger-collider-two-level" / "run.py"
FIRST_STEPS = PLUGIN / "docs/dev/trigger-selection/evidence/examples/trigger-collider-two-level_first_steps.py"
DESIGN_ENSEMBLE = FIRST_STEPS.with_name("trigger-collider-two-level_design_ensemble.json")
TEST_SEED = 640001                                  # of the tests here; neither a gate seed nor one of the registered ensembles

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_DEPS = True
except ImportError:
    HAVE_DEPS = False


def load():
    spec = importlib.util.spec_from_file_location("trigger_collider_two_level_run", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["trigger_collider_two_level_run"] = module
    spec.loader.exec_module(module)
    return module


def readme_text():
    """The README of the example, with every line break and run of spaces as one space."""
    return " ".join((SCRIPT.parent / "README.md").read_text(encoding="utf-8").split())


def first_steps_of(example):
    """The evidence script on the first steps, working on this copy of the example."""
    spec = importlib.util.spec_from_file_location("trigger_collider_first_steps", FIRST_STEPS)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, run=example), mock.patch.object(sys, "path", list(sys.path)):
        spec.loader.exec_module(module)
    return module


def differences(a, b, place=""):
    """Where two JSON documents differ; numbers are compared to 1e-6, because the last digits of a fit depend on the platform."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [f"{place}: keys"] if set(a) != set(b) else [d for k in a for d in differences(a[k], b[k], f"{place}/{k}")]
    if isinstance(a, list) and isinstance(b, list):
        return [f"{place}: length"] if len(a) != len(b) else [d for i, (x, y) in enumerate(zip(a, b)) for d in differences(x, y, f"{place}/{i}")]
    if type(a) in (int, float) and type(b) in (int, float):
        return [] if math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9) else [f"{place}: {a} and {b}"]
    return [] if a == b else [f"{place}: {a!r} and {b!r}"]


def without_hashes(document):
    """The document without file hashes and without the versions that wrote it."""
    if isinstance(document, dict):
        return {k: without_hashes(v) for k, v in without_writer_versions(document).items() if k not in ("sha256", "output_hashes", "version")}
    return [without_hashes(v) for v in document] if isinstance(document, list) else document


@unittest.skipUnless(HAVE_DEPS, "NumPy and SciPy are required")
class Example(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = load()
        with cls.example.repro.on():
            cls.results, cls.parts = cls.example.results(cls.example.SEED)
        cls.study = cls.parts["study"]
        cls.artifact = json.loads((SCRIPT.parent / "output/artifacts/trigger_design.json").read_text(encoding="utf-8"))["extension"]

    def test_output_is_reproduced_and_every_check_passed(self):
        committed = json.loads((SCRIPT.parent / "output" / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(differences(committed, json.loads(json.dumps(self.results))), [])
        self.assertTrue(all(committed["checks"].values()), committed["checks"])
        self.assertIn("SYNTHETIC", committed["label"])

    def test_both_designs_are_judged_alike(self):
        """The sequential design is a point of the joint search, so on the events of the search the joint one is at least as good."""
        run, sequential = self.example, self.study["sequential"]["design"]
        self.assertEqual({n: v in run.FULL_SPACE[n] for n, v in sequential.items()}, dict.fromkeys(run.FULL_SPACE, True))
        same_events = run.compare(self.study["work"], self.study["joint"], sequential, role="optimization")
        self.assertGreaterEqual(same_events["gain"], 0.0)
        for design in ("joint", "sequential"):
            self.assertLessEqual(same_events[design]["use_of_search_budget"], 1.0)

    def test_the_gain_depends_on_the_first_sequential_step(self):
        """Without the plateau rule in the first step the gain is there even if its acceptance is that of the joint design; with the rule it is 0. Two looser
        acceptances give 0 without the rule."""
        run, study, joint = self.example, self.study, self.study["joint"]
        rows = {(*row["acceptance_gev"].values(), row["plateau_rule_in_first_step"]): row for row in self.results["sequential_with_other_acceptances"]}
        cuts = (joint["lepton_cut"], joint["met_cut"])
        self.assertEqual({key: tuple(row["design"].values()) for key, row in rows.items()}, {
            (30.0, 130.0, False): (33.0, 120.0, 49.0, 168.0), (30.0, 158.0, False): (45.0, 120.0, 49.0, 168.0),
            (30.0, 168.0, False): (30.0, 130.0, 49.0, 178.0), (*cuts, False): (45.0, 130.0, 49.0, 178.0), (*cuts, True): tuple(joint.values())})
        for key, row in rows.items():
            gain = self.results["comparison"]["gain"] if row["design"]["hlt_met"] == 130.0 else 0.0
            self.assertAlmostEqual(row["gain"], gain, delta=1e-8, msg=key)
        repeated = run.sequential_search(study["samples"], study["l1"], study["turn_on"], (run.LEPTON_CUTS[0], run.MET_CUTS[0]))
        self.assertEqual(repeated, study["sequential"])

    def test_the_rule_needs_an_acceptance_that_a_trigger_permits(self):
        """No lepton threshold of the list permits a cut of 30 GeV, whatever the met cut and the budget. With the rule for met only, the first step for 168 GeV
        finds the joint design. The neighbor: the cuts of the joint design with the rule for both, in the test above."""
        run, study = self.example, self.study
        offset = max(c["plateau_offset_gev"] for c in study["turn_on"]["lepton"])
        self.assertGreater(min(run.LEPTON_THRESHOLDS) + offset, run.LEPTON_CUTS[0])
        for factor in (1.0, 5.0):
            with mock.patch.dict(run.SOFTWARE_BUDGET, {q: factor * v for q, v in run.SOFTWARE_BUDGET.items() if q in ("rate_hz", "bandwidth_Bps")}):
                for met in (run.MET_CUTS[0], *run.OTHER_MET_ACCEPTANCES):
                    with self.subTest(met=met, factor=factor), self.assertRaisesRegex(RuntimeError, "trigger-first"):
                        run.sequential_search(study["samples"], study["l1"], study["turn_on"], (run.LEPTON_CUTS[0], met), plateau=True)
        gain = first_steps_of(run).gain_with_the_rule_for_met_only(study)
        self.assertAlmostEqual(gain, 0.0, delta=1e-12)
        record = json.loads(FIRST_STEPS.with_suffix(".json").read_text(encoding="utf-8"))["first_steps"]["30, 168 GeV, for met only"]
        self.assertIn(f"the lepton plateau starts {offset:.1f} GeV above the threshold, so a cut of {run.LEPTON_CUTS[0]:g} GeV permits thresholds up to "
                      f"{run.LEPTON_CUTS[0] - offset:.1f} GeV, and the lowest of the list is {min(run.LEPTON_THRESHOLDS):g} GeV. With the rule for both cuts "
                      "the first step finds no trigger in these rows. With the rule for met only, the row with 30 and 168 GeV gives the thresholds and "
                      f"cuts of the joint design, and the gain is {round(abs(gain), 3):g}. In the 30 studies with other seeds the mean gain is then "
                      f"{record['mean']:.3f} +- {record['uncertainty_of_the_mean']:.3f}, and it is 0 in {record['studies_with_gain_zero']} of them.",
                      readme_text())

    def test_the_numbers_in_the_readme_are_those_of_the_results(self):
        """The other results that the text of the README quotes, from the study and from the record of the 2000 studies."""
        found, record = self.results, json.loads(DESIGN_ENSEMBLE.read_text(encoding="utf-8"))
        gain, joint, sequential = found["comparison"], found["comparison"]["joint"], found["comparison"]["sequential"]
        many, quantile = record["gain"], record["gain"]["quantiles"]
        met, optimism, added = [c["plateau_offset_gev"] for c in found["turn_on"]["met"]], found["optimism"], found["incremental"]
        light, measured = added["light_signal_efficiency"], found["single_lepton_efficiency"]
        pairs, reference = (measured["methods"][m]["above_offline_cut"] for m in ("tag_and_probe", "orthogonal_reference"))
        shift, faults = measured["bias_check"], found["closure"]["injection"]
        a, b = joint["uncertainty"], sequential["uncertainty"]
        both = [(d["hlt_lepton"], d["hlt_met"], d["lepton_cut"], d["met_cut"]) for d in (found["joint_design"], found["sequential_design"]["design"])]
        more_background = next(v["relative_figure"] for v in found["variations"] if v["id"] == "background_rate_up")
        text = readme_text()
        for phrase in (
                "| HLT thresholds (lepton, met) | " + " | ".join(f"{d[0]:g}, {d[1]:g} GeV" for d in both) + " |",
                "| Offline cuts (lepton, met) | " + " | ".join(f"{d[2]:g}, {d[3]:g} GeV" for d in both) + " |",
                f"| Mean significance, evaluation events | {joint['mean_significance']:.2f} | {sequential['mean_significance']:.2f} |",
                f"allows no met cut below {min(self.example.MET_THRESHOLDS) + max(met):.0f} GeV",
                f"**Gain: {gain['gain']:.3f} +- {gain['paired_uncertainty']:.3f}.**",
                f"the two figures, {a:.2f} and {b:.2f}, would give {math.hypot(a, b):.2f} if",
                f"Over {record['studies']} repetitions with other seeds the mean gain is {many['mean']:.3f}, about {100 * many['relative_mean']:.0f} % of",
                f"lie between {quantile['0.16']:.3f} and {quantile['0.84']:.3f}. In {100 * many['share_with_gain_and_uncertainty_zero']:.0f} % both",
                f"with 10 % more background it keeps {more_background:.3f} of its value",
                f"The met plateau starts {met[0]:.0f} GeV above the threshold at low pileup and {met[2]:.0f} GeV above it at high pileup",
                f"here it does so by {min(c['margin_gev'] for c in found['plateau_margins']['met'].values()):.0f} GeV",
                f"on the evaluation events is {optimism['value']:.2f} +- {optimism['uncertainty']:.2f} here",
                f"({added['thresholds_gev']['added_lepton']:g} and {added['thresholds_gev']['added_met']:g} GeV) is added",
                f"It costs {added['cost']['high']['bandwidth_Bps'] / 1e6:.0f} MB/s at high pileup",
                f"in its region from {light['menu']:.3f} to {light['menu_and_path']:.3f}.",
                f"at its own threshold of {measured['threshold_gev']:g} GeV. Above the offline cut the results are {pairs['value']:.4f} +- "
                f"{pairs['uncertainty']:.4f} and {reference['value']:.4f} +- {reference['uncertainty']:.4f}.",
                f"finds a relative shift of {shift['relative_shift']:.4f} +- {shift['uncertainty']:.4f}",
                f"its threshold is {found['closure']['threshold_gev']:g} GeV",
                f"sees a shift of {100 * faults['strong']['relative_shift']:.1f} %; it does not see one of {100 * faults['weak']['relative_shift']:.2f} %"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_the_mean_gains_in_the_readme_are_those_of_the_record(self):
        """The last column of the table, against the 30 recorded studies; one of them is made again, so that a change of the model is noticed."""
        record = json.loads(FIRST_STEPS.with_suffix(".json").read_text(encoding="utf-8"))
        self.assertEqual([s["seed"] for s in record["studies"]], list(range(650300, 650330)))
        script = first_steps_of(self.example)
        self.assertEqual(differences(record["first_steps"], self.example.plain(script.summary(record["studies"]))), [])
        self.assertEqual(differences(record["studies"][0], self.example.plain(script.study(650300))), [])
        readme = (SCRIPT.parent / "README.md").read_text(encoding="utf-8")
        table = [[cell.strip() for cell in line.strip("| ").split("|")] for line in readme[readme.index("| First-step acceptance"):].splitlines()[2:8]]
        shown = {f"{cells[0]}, {cells[1]}": cells[-1] for cells in table}
        self.assertEqual(shown, {name: "0 in all 30" if row["studies_with_gain_zero"] == 30 else f"{row['mean']:.2f}"
                                 for name, row in record["first_steps"].items() if not name.endswith("for met only")})

    def test_why_the_first_step_takes_the_higher_met_threshold(self):
        """The two reasons in the README. Acceptance of 30 and 168 GeV: more signal, by a lepton threshold that the budget allows only with 130 GeV. Acceptance
        of the joint cuts: equal signal, less bandwidth."""
        run, study = self.example, self.study
        events = [s for s in study["samples"] if s["role"] == "optimization"]

        def judged(acceptance, *designs):
            cuts = run.offline_cuts(study["turn_on"], dict(zip(("lepton", "met"), acceptance)), plateau=False)
            space = {n: run.FULL_SPACE[n] for n in ("hlt_lepton", "hlt_met")}
            _, work = run.search(run.problem("trigger-first", events, study["l1"], space, cuts, "efficiency-at-budget"))
            found = [run.optimizer.evaluate(work["problem"], work["events"]["optimization"], {"hlt_lepton": a, "hlt_met": b}) for a, b in designs]
            return [(r["figure"], r["use"]) for r in found]
        taken, same_lepton, joint = judged((30.0, 168.0), (30.0, 130.0), (30.0, 120.0), (45.0, 120.0))
        self.assertGreater(taken[0], joint[0])
        self.assertGreater(taken[1], joint[1])
        self.assertAlmostEqual(taken[0], same_lepton[0], delta=1e-12)
        self.assertGreater(same_lepton[1], 1.0)
        taken, joint = judged((49.0, 168.0), (45.0, 130.0), (45.0, 120.0))
        self.assertAlmostEqual(taken[0], joint[0], delta=1e-12)
        self.assertLess(taken[1], joint[1])

    def test_the_readme_gives_the_rows_of_the_first_step(self):
        readme = readme_text()
        self.assertIn("the first sequential step does not use the plateau rule", readme)
        gain = self.results["comparison"]
        for row in self.results["sequential_with_other_acceptances"]:
            design, acceptance, rule = row["design"], row["acceptance_gev"], row["plateau_rule_in_first_step"]
            start = "cuts of the joint design" if acceptance["lepton"] == design["lepton_cut"] else f"30, {acceptance['met']:g} GeV"
            shown = f"{gain['gain']:.3f} +- {gain['paired_uncertainty']:.3f}" if row["gain"] else "0"
            self.assertIn(f"| {start} | {'yes' if rule else 'no'} | {design['hlt_lepton']:g}, {design['hlt_met']:g} GeV | {design['lepton_cut']:g}, "
                          f"{design['met_cut']:g} GeV | {shown} |", readme)
        self.assertIn("Knowing the final cuts is not enough", readme)
        for wrong in ("sees no difference between met thresholds", "badly chosen first goal", "whole gain comes from the goal"):
            self.assertNotIn(wrong, readme)

    def test_the_references_of_a_met_path_have_the_same_pileup(self):
        """The noise of met grows with the pileup. With prescales that change it differently, the bias check would not be centered on zero."""
        run = self.example
        for path in ("l1_met", "met"):
            _, *both = run.REFERENCES[path]
            profiles = [[run.PRESCALES[c].get(reference, 1) for c in run.COLUMNS] for reference in both]
            self.assertEqual(profiles, [[1, 1, 1]] * 2, path)

    def test_the_largest_path_bias_check_is_judged_and_named(self):
        checks, judged = {p: m["bias_check"] for p, m in self.results["path_efficiencies"].items()}, self.results["largest_path_bias_check"]
        pulls = {p: c["difference"] / c["uncertainty"] for p, c in checks.items()}
        path = max(pulls, key=lambda p: abs(pulls[p]))
        self.assertEqual((judged["path"], judged["checks"]), (path, 7))
        self.assertAlmostEqual(judged["pull"], pulls[path], delta=1e-6)
        self.assertAlmostEqual(math.erfc(judged["limit"] / math.sqrt(2.0)) * 7, 0.01, delta=1e-8)
        self.assertTrue(judged["within_limit"])
        readme = readme_text()
        self.assertIn(f"The largest one, for `{path}`, is {abs(pulls[path]):.2f} sigma from zero", readme)
        self.assertIn(f"is {judged['limit']:.2f} sigma", readme)
        note = next(p["notes"] for p in self.artifact["efficiency_plan"] if p["id"] == f"{path}_reference")
        self.assertIn(f"{pulls[path]:.2f} sigma from zero", note)
        with mock.patch.dict(checks[path], pull=-3.3):
            self.assertFalse(self.example.judge_path_checks(self.results["path_efficiencies"])["within_limit"])

    def test_the_lepton_threshold_of_the_joint_design_is_a_tie_break(self):
        """As the README says: behind the offline cuts every lepton threshold gives the same significance, and the chosen one needs the least bandwidth."""
        run, joint = self.example, self.study["joint"]
        judged = [run.compare(self.study["work"], {**joint, "hlt_lepton": value}, joint, role="optimization")["joint"] for value in run.LEPTON_THRESHOLDS]
        self.assertEqual(len({f"{j['mean_significance']:.9g}" for j in judged}), 1)
        use = [j["use_of_search_budget"] for j in judged]
        self.assertEqual(run.LEPTON_THRESHOLDS[use.index(min(use))], joint["hlt_lepton"])
        self.assertIn("tie-break, not an optimum", (SCRIPT.parent / "README.md").read_text(encoding="utf-8"))

    def test_the_path_plans_have_the_uncertainty_of_the_prescaled_reference(self):
        """The result of a plan is counted on the events that its own sizing gives: signal probes divided by the prescale."""
        plans = {p["id"]: p for p in self.artifact["efficiency_plan"] if p["id"].endswith("_reference") and p["id"] != "single_lepton_reference"}
        self.assertEqual(set(plans), {f"{p}_reference" for p in self.example.REFERENCES})
        for name, plan in plans.items():
            kept = sum(c["signal_probes"] / c["prescale"] for c in plan["sizing"]["bins"][0]["columns"])
            value, found = plan["result"]["value"], self.results["path_efficiencies"][name.removesuffix("_reference")]
            self.assertLess(abs(found["reference_events"] - kept), 5.0 * math.sqrt(kept), name)
            expected = math.sqrt(max(value * (1 - value), 1.0 / kept) / kept)
            self.assertLess(abs(plan["result"]["uncertainty"] / expected - 1.0), 0.15, name)

    def test_the_paired_uncertainty_uses_the_common_events(self):
        comparison, run = self.study["comparison"], self.example
        separate = math.hypot(comparison["joint"]["uncertainty"], comparison["sequential"]["uncertainty"])
        self.assertLess(comparison["paired_uncertainty"], separate)
        self.assertGreater(comparison["paired_uncertainty"], 0.0)
        itself = run.compare(self.study["work"], self.study["joint"], self.study["joint"])
        self.assertEqual((itself["gain"], itself["paired_uncertainty"]), (0.0, 0.0))

    def test_every_variation_is_reported_and_a_failed_budget_is_seen(self):
        run = self.example
        self.assertEqual([v["id"] for v in self.results["variations"]], list(run.VARIATIONS))
        with mock.patch.dict(run.SOFTWARE_BUDGET, bandwidth_Bps=1.0e9):
            failed = run.vary(self.study)
        self.assertEqual([v["id"] for v in failed], list(run.VARIATIONS))
        self.assertFalse(any(v["budgets_hold"] for v in failed))

    def test_more_background_lowers_the_figure_of_merit(self):
        """All background rates 10 % higher: the offline background too. Compared with the Asimov significance of the nominal yields."""
        yields = self.study["report"]["chosen"]["evaluation"]["yields"]

        def mean_significance(background):
            total = [yields[s] + background for s in self.example.SIGNALS]
            return np.mean([math.sqrt(2 * (n * math.log(n / background) - (n - background))) for n in total])
        expected = mean_significance(1.1 * yields["electroweak"]) / mean_significance(yields["electroweak"])
        self.assertLess(expected, 0.96)
        found = {v["id"]: v["relative_figure"] for v in self.results["variations"]}
        self.assertAlmostEqual(found["background_rate_up"], expected, delta=1e-6)

    def test_the_lepton_path_is_measured_at_the_threshold_of_the_design(self):
        """Bins, sizing, bias check and result of both plans belong to the chosen path, not to the path of the closure."""
        run, measured = self.example, self.results["single_lepton_efficiency"]
        design = self.results["joint_design"]
        threshold, cut = design["hlt_lepton"], design["lepton_cut"]
        self.assertNotEqual(threshold, run.CLOSURE_THRESHOLD)
        self.assertEqual((measured["threshold_gev"], self.results["closure"]["threshold_gev"]), (threshold, run.CLOSURE_THRESHOLD))
        edges = measured["probe_bin_edges_gev"]
        _, truth = run.bin_average(threshold, run.PROBE_SCALE, run.IDENTIFIED, edges)
        plans = {p["id"]: p for p in self.artifact["efficiency_plan"]}
        for name, method in (("single_lepton_pairs", "tag_and_probe"), ("single_lepton_reference", "orthogonal_reference")):
            plan, found = plans[name], measured["methods"][method]
            np.testing.assert_allclose([b["efficiency"] for b in plan["sizing"]["bins"]], truth, rtol=1e-6)
            self.assertEqual([b["bin"] for b in plan["sizing"]["bins"]], [f"{a:g}-{b:g}" for a, b in zip(edges, edges[1:])])
            self.assertLessEqual(max(found["predicted_sigma"]), measured["target_sigma"])
            self.assertLess(np.abs((np.array(found["value"]) - truth) / found["predicted_sigma"]).max(), 4.0)
            self.assertAlmostEqual(plan["result"]["value"], found["above_offline_cut"]["value"], delta=1e-8)
            self.assertLess(abs(plan["result"]["value"] - truth[np.array(edges[:-1]) >= cut].mean()), 4.0 * plan["result"]["uncertainty"])
            self.assertAlmostEqual(plan["bias_check"]["result"]["difference"], measured["bias_check"]["relative_shift"], delta=1e-8)
            self.assertIn(f"{threshold:g} GeV", plan["bias_check"]["method"])
            self.assertIn(f"{run.CLOSURE_THRESHOLD:g} GeV", plan["notes"])
        self.assertFalse(measured["bias_check"]["flagged"])

    def test_the_gain_of_the_added_path_counts_every_physics_path(self):
        """The jet path too, with its prescale: an event that only this path keeps counts with the probability that it is kept."""
        run, l1, design, added = self.example, self.study["l1"], self.study["joint"], self.results["incremental"]
        events = next(s["events"] for s in self.study["samples"] if s["id"] == "evaluation_light")
        inside = (events["lepton"] >= run.ADDED_REGION["lepton"]) & (events["met"] >= run.ADDED_REGION["met"])
        paths = run.software_logic(design["hlt_lepton"], design["hlt_met"])
        fired = {p: run.fires(run.all_of(l1[run.SEEDS[p]], paths[p]), events) for p in ("single_lepton", "dilepton", "met", "jet")}
        never_prescaled = fired["single_lepton"] | fired["dilepton"] | fired["met"]
        self.assertEqual([run.PRESCALES[c].get("jet", 1) for c in run.COLUMNS], [1, 1, 2])
        kept = np.where(never_prescaled, 1.0, fired["jet"] * np.where(events["pileup"] >= 50.0, 0.5, 1.0))[inside]
        chosen = added["thresholds_gev"]
        joined = (run.fires(l1["l1_lepton"], events) | run.fires(l1["l1_met"], events)) & (events["identified"] > 0)
        joined &= (events["hlt_lepton"] >= chosen["added_lepton"]) & (events["hlt_met"] >= chosen["added_met"])
        gained = (1.0 - kept) * joined[inside]
        found = added["light_signal_efficiency"]
        self.assertGreater(kept.mean(), never_prescaled[inside].mean())
        for name, expected in (("menu", kept.mean()), ("menu_and_path", (kept + gained).mean()), ("gain", gained.mean()),
                               ("paired_uncertainty", gained.std(ddof=1) / math.sqrt(len(gained)))):
            self.assertAlmostEqual(found[name], expected, delta=1e-8, msg=name)

    def test_the_added_path_costs_what_no_other_path_kept(self):
        added = self.results["incremental"]
        for column in added["cost"].values():
            self.assertGreater(column["bandwidth_Bps"], 0.0)
            self.assertAlmostEqual(column["rate_hz"], column["unique_rate_hz"], delta=1e-6 * column["rate_hz"])      # one added path: both are the same rate
        self.assertGreater(added["light_signal_efficiency"]["gain"], 0.0)

    def test_the_records_follow_the_seed(self):
        """A run with another seed: its records name this seed, and the recorded command repeats the run. The study itself is not made again here."""
        for seed, options in ((self.example.SEED, []), (77001, ["--seed", "77001"])):
            with self.subTest(seed=seed), tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(self.example, "results", return_value=(self.results, self.parts)) as study:
                self.assertEqual(self.example.main(["--out", folder, *options]), 0)
                study.assert_called_once_with(seed)
                run, exposure, decision = (json.loads((Path(folder) / name).read_text(encoding="utf-8")) for name in
                                           ("artifacts/search_run.json", "records/exposure.json", "decisions/objective.json"))
                command, = run["extension"]["commands"]
                self.assertEqual(shlex.split(command), ["python3", "examples/trigger-collider-two-level/run.py", *options])
                study.reset_mock()
                self.example.main([*shlex.split(command)[2:], "--out", folder])
                study.assert_called_once_with(seed)
                self.assertEqual(run["extension"]["seeds"]["study"], seed)
                self.assertEqual(exposure["source"], {"snapshot_id": f"seed {seed} of run.py", "sha256": hashlib.sha256(str(seed).encode()).hexdigest()})
                self.assertEqual(decision["seen"]["entries_sha256"], entries_digest(exposure, 1))

    def test_the_record_of_the_run_names_its_inputs_and_follows_them(self):
        """The hashed results hold numbers from both samples: both are inputs with their hashes, and the record is dated after they were opened."""
        committed = SCRIPT.parent / "output"
        run, design, exposure, decision = (json.loads((committed / name).read_text(encoding="utf-8")) for name in (
            "artifacts/search_run.json", "artifacts/trigger_design.json", "records/exposure.json", "decisions/objective.json"))
        self.assertEqual(run["extension"]["input_manifest"], [{"path": f"samples/{role}.json", "sha256": hashlib.sha256(
            (committed / f"samples/{role}.json").read_bytes()).hexdigest()} for role in ("optimization", "evaluation")])
        opened = {entry["release_id"]: entry["time"] for entry in exposure["entries"]}
        times = [opened["calibration"], decision["time"], opened["optimization"], opened["evaluation"], run["provenance"]["created"]]
        self.assertEqual(times, sorted(set(times)))
        self.assertGreaterEqual(design["provenance"]["created"], run["provenance"]["created"])
        self.assertIn("The times in the decision, the exposure record and the two artifacts are invented", readme_text())

    def test_the_project_is_reproduced_and_fits_the_contract(self):
        """Design, records and hashes written anew: they pass the project check, as the committed ones do, and hold the committed numbers."""
        from contracts import trigger_design, validate
        from contracts.lineage import main as lineage
        committed = SCRIPT.parent / "output"
        with tempfile.TemporaryDirectory() as folder:
            fresh = Path(folder)
            with self.example.repro.on():
                self.example.write_project(fresh, self.results, self.parts)
            names = {p.relative_to(committed).as_posix() for p in committed.rglob("*") if p.is_file()}
            self.assertEqual({p.relative_to(fresh).as_posix() for p in fresh.rglob("*") if p.is_file()}, names)
            self.assertLessEqual(len(names), 10)
            for name in sorted(names):
                # Hashes are left out: on another machine the last digits of the results differ, and with them the hash of the file.
                documents = [without_hashes(json.loads((root / name).read_text(encoding="utf-8"))) for root in (committed, fresh)]
                self.assertEqual(differences(*documents), [], name)
            for root in (committed, fresh):
                result = trigger_design.check_project(root, root / "artifacts")
                findings = result["findings"] + [f for design in result["designs"] for f in design["findings"]]
                self.assertEqual(len(result["designs"]), 1)
                self.assertEqual({(f["severity"], f["code"]) for f in findings}, {("warning", "trigger_design.td13_no_specification")}, findings)
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(lineage(["decision", str(root / "decisions/objective.json"), "--exposure", str(root / "records/exposure.json")]), 0)
        document = json.loads((committed / "artifacts" / "trigger_design.json").read_text(encoding="utf-8"))
        self.assertEqual([f.code for f in validate.validate_artifact(document).findings], ["trigger_design.project_check_required"] * 2)
        document["extension"]["rate_estimate"]["columns"][2]["stages"][1]["or_rate_hz"] *= 1.01
        self.assertTrue(any(f.severity == "error" for f in validate.validate_artifact(document).findings))


@unittest.skipUnless(HAVE_DEPS, "NumPy and SciPy are required")
class ClosureModel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = load()
        cls.model = cls.example.closure_model()

    def test_truth_equals_a_count_of_generated_events(self):
        """The integral of the model against the fraction of generated leptons that pass the path, decided by the thresholds on the online quantities."""
        run, generator = self.example, np.random.default_rng(TEST_SEED)
        events, _ = run.draw_events(generator, "electroweak", run.analysis_pileup(generator, 2_000_000))
        path = run.all_of(run.l1_logic(run.L1_MENUS["medium"])["l1_lepton"], run.software_logic(run.CLOSURE_THRESHOLD, 120.0)["single_lepton"])
        passed = run.fires(path, events)
        total, _ = np.histogram(events["lepton"], run.PROBE_EDGES)
        count, _ = np.histogram(events["lepton"][passed], run.PROBE_EDGES)
        truth = self.model["truth"][:10]
        pulls = (count / total - truth) / np.sqrt(truth * (1 - truth) / total)
        self.assertLess(np.abs(pulls).max(), 4.0, pulls)
        self.assertLess(np.abs((total / total.sum() - self.model["share"]) / np.sqrt(self.model["share"] / total.sum())).max(), 4.0)

    def test_reference_acceptance_equals_a_count_of_generated_events(self):
        run, generator = self.example, np.random.default_rng(TEST_SEED + 1)
        for pileup in (25.0, 60.0):
            events, weight = run.draw_events(generator, "electroweak", np.full(500_000, pileup))
            path = run.all_of(run.l1_logic(run.L1_MENUS["medium"])["l1_met"], run.software_logic(40.0, 120.0)["met_reference"])
            kept = weight * run.fires(path, events)
            expected = np.interp(pileup, run.PILEUP_GRID, run.reference_acceptance(run.PROCESSES["electroweak"]["met"][2]))
            self.assertLess(abs(kept.mean() - expected), 4.0 * kept.std() / math.sqrt(len(kept)))

    def test_the_fault_moves_the_reference_and_nothing_else(self):
        run, model = self.example, self.model
        low, high, time = np.array(list(run.COLUMNS.values())).T
        analysis = run.in_column(run.PILEUP_GRID, dict(zip(run.COLUMNS, time / (high - low)))) * run.PILEUP_GRID
        for strength in run.injection_strengths(model).values():
            efficiency = run.pass_probability(80.0, run.PILEUP_GRID, run.CLOSURE_THRESHOLD, strength["coupling"])
            self.assertTrue((efficiency >= 0).all() and (efficiency <= 1).all())
            self.assertAlmostEqual(np.average(efficiency, weights=analysis) / run.IDENTIFIED, 1.0, delta=2e-4)
            self.assertAlmostEqual(np.average(efficiency, weights=model["kept"]) / run.IDENTIFIED - 1.0, strength["relative_shift"], delta=1e-6)

    def test_reported_variance_is_the_registered_one_at_the_expected_counts(self):
        """With the expected counts the estimate is the truth, and its variance that of reference_sizing.py, background subtraction included."""
        run, model = self.example, self.model
        _, background_pass = run.bin_average(run.CLOSURE_THRESHOLD, run.BACKGROUND_SCALE, run.BACKGROUND_IDENTIFIED)
        truth, signal, background = model["truth"][:10], model["probes"].reshape(2, -1), model["background"]
        counts = {"tag_and_probe": {"window": np.array([[signal[0] * truth + background * background_pass], [signal[0] + background]]),
                                    "sideband": run.SIDEBAND_RATIO * np.array([[background * background_pass], [background]])},
                  "orthogonal_reference": {"window": np.array([[signal[1] * truth], [signal[1]]])}}
        found = run.estimate(counts)
        np.testing.assert_allclose(found["value"][0], model["truth"], rtol=1e-12)
        np.testing.assert_allclose(np.sqrt(found["variance"][0]), model["sigma"], rtol=1e-9)
        self.assertTrue((found["low"][0] < model["truth"]).all() and (found["high"][0] > model["truth"]).all())

    def test_every_bin_has_ten_events_of_the_rarer_outcome(self):
        self.assertGreater((self.model["probes"] * np.minimum(self.model["truth"], 1 - self.model["truth"])).min(), 10.0)

    def test_registered_strengths(self):
        strengths = self.example.injection_strengths(self.model)
        self.assertGreaterEqual(strengths["weak"]["power_of_the_mean_pull"], 0.999)
        self.assertGreaterEqual(strengths["strong"]["shift_over_check_uncertainty"], 6.0)

    def test_a_few_replicas(self):
        """Smoke test: shapes, finite values, and a strong fault that is seen in every one of 20 replicas."""
        run, generator = self.example, np.random.default_rng(TEST_SEED + 2)
        coupling = run.injection_strengths(self.model)["strong"]["coupling"]
        found = run.estimate(run.closure_counts(generator, self.model, 20, coupling))
        self.assertEqual({k: v.shape for k, v in found.items()}, dict.fromkeys(("value", "variance", "low", "high"), (20, 20)))
        self.assertTrue(all(np.isfinite(v).all() for v in found.values()))
        self.assertTrue(run.bias_check(self.model, found)["flagged"].all())


if __name__ == "__main__":
    unittest.main()
