"""trigger_selection_optimize.py --out as part of a project: the draft against contracts/trigger_design.py check, one draft completed by hand that
passes, labels and source classes of every file, event keys in every file format, and uncertainties with a skim. All events are SYNTHETIC."""
import copy
import csv
import hashlib
import json
import math
import statistics
import tempfile
import unittest
from pathlib import Path

import numpy as np
from contracts import trigger_design, validate
from contracts.lineage import entries_digest
from tests.skills.hep_detector.test_trigger_selection_optimize import model, one_path_problem, run, small_problem, threshold, tool
from tests.skills.hep_detector.test_trigger_selection_optimize_drafts import answer, random_problem


def outputs(document, root, *options):
    """(report, {file name: document}) of a run in the project folder root."""
    (root / "problem.json").write_text(json.dumps(document), encoding="utf-8")
    report = answer(tool.main, "--input", root / "problem.json", "--out", root / "artifacts", "--root", root, *options)
    return report, {p.name: json.loads(p.read_text(encoding="utf-8")) for p in (root / "artifacts").glob("*.json")}


def project_findings(root):
    result = trigger_design.check_project(root, root / "artifacts")
    return result["findings"] + [f for d in result["designs"] for f in d["findings"]]


def written(path, document):
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(document), encoding="utf-8")
    return {"ref": path.relative_to(path.parents[1]).as_posix(), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def file_problem(root):
    """One path and one offline cut with a turn-on; every sample is a .csv file with an event number."""
    generator, start = np.random.default_rng(12), 2 ** 60
    document = one_path_problem([], [], [], event_key=["event"], condition_variable={"name": "intensity", "unit": "arbitrary"}, objective={"figure_of_merit": "yield"},
                                dead_time={"model": "non-paralyzable", "tau_s": 0.001, "minimum_live_fraction": 0.5, "rate": "after-prescales"},
                                offline=[{"id": "offline_cut", "logic": threshold("offline", 3.0), "plateau": {
                                    "threshold": {"gene": "edge"}, "abscissa": "offset", "analysis_range": [1.0, 9.0], "trigger_variable": "x",
                                    "curves": [{"bin": "all", "points": [{"x": x, "efficiency": e} for x, e in ((-2.0, 0.0), (0.0, 0.5), (0.9, 1.0), (10.0, 1.0))]}]}}])
    document["condition_bins"][0]["interval"] = [0.0, 1.0]
    document["prescale_columns"][0]["budget"].update(rate_hz=400.0, bandwidth_Bps=1e5)
    samples = []
    for role in ("optimization", "evaluation"):
        for sample in document["samples"]:
            true = generator.normal(1.0 if sample["kind"] == "rate" else 4.0, 1.0, 500)
            name = f"{role}_{sample['kind']}"
            with (root / f"{name}.csv").open("w", newline="", encoding="utf-8") as stream:
                writer = csv.writer(stream)
                writer.writerow(["event", "x", "offline"])
                writer.writerows(zip(range(start, start + 500), (true + generator.normal(0.0, 0.3, 500)).tolist(), true.tolist(), strict=True))
            start += 500
            samples.append({**{k: v for k, v in sample.items() if k != "events"}, "id": name, "role": role, "file": f"{name}.csv", "release_id": f"release_{role}"})
    return {**document, "samples": samples}


class ProjectCheck(unittest.TestCase):
    def test_a_completed_draft_passes(self):
        """What a user adds: the decision and exposure records before the search, then a value for every open leaf, then a new hash where a file changed."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            exposure = {"record_version": "1.0.0", "analysis": "synthetic", "source": {"snapshot_id": "synthetic", "sha256": "0" * 64}, "previous_sha256": None, "entries": [
                {"seq": i, "release_id": f"release_{role}", "via": {"kind": "session", "id": "synthetic"}, "seen": ["synthetic"], "time": f"2026-11-0{i}T00:00:00Z", "actor": "synthetic actor"}
                for i, role in ((1, "optimization"), (2, "evaluation"))]}
            decision = {"record_version": "1.0.0", "decision_id": "objective", "analysis": "synthetic", "decision": "SYNTHETIC: largest yield", "category": "selection",
                        "actor": {"kind": "human", "id": "synthetic actor"}, "time": "2026-11-10T00:00:00Z", "seen": {"through_seq": 2, "entries_sha256": entries_digest(exposure, 2)}, "artifacts": []}
            document = {**file_problem(root), "registration": written(root / "decisions" / "objective.json", decision)}
            report, files = outputs(document, root)
            self.assertEqual((report["status"], report["warnings"]), ("ok", []))
            self.assertEqual({f["code"] for f in project_findings(root) if f["severity"] == "error"}, {"lineage.exposure_unchecked"})   # the exposure record is still missing
            draft = files["trigger_design.json"]
            design, study = draft["extension"], written(root / "studies" / "comparison.json", {"note": "SYNTHETIC"})
            design["exposure_record"] = written(root / "records" / "exposure.json", exposure)
            design["graph"]["stages"][0].update(kind="software", streaming=False)
            design["graph"]["streams"][0]["event_content"] = "full event"
            design["objective"]["live_fraction"]["within_bin_term"] = 0.001
            design["rate_estimate"]["extrapolation"]["relative_uncertainty"] = 0.0
            design["paths"][0]["logic"]["unit"] = design["offline_binding"][0]["unit"] = "GeV"
            design["offline_binding"][0].update(object_multiplicity=1, plateau_threshold={"value": 2.0, "margin": 0.5}, turn_on={**design["offline_binding"][0]["turn_on"], "model": study})
            design["efficiency_plan"][0].update(method="tag-and-probe", reference_path="only", tag_and_probe={"tag": "first object", "probe": "second object", "event_fired_by": "tag"},
                                                bias_check={"status": "done", "method": "comparison", "result": {"difference": 0.001, "uncertainty": 0.002}, "file": study},
                                                sizing={"samples": ["evaluation_rate"], "prescale": 1, "weight_inflation": 1.0, "background_estimate": "sideband", "sideband_width_ratio": 2.0,
                                                        "bins": [{"bin": "all", "target_sigma": 0.03, "efficiency": 0.9, "signal_probes": 200, "background_pass": 5.0, "background_fail": 5.0}]})
            design["samples"][3]["roles"].append("reference-sizing")
            design["samples"][0]["roles"].append("online-input")
            design["online_inputs"] = {"data_model_agreement": [{"input": "x", "sample": "optimization_rate", "statistic": "Kolmogorov distance", "value": 0.01, "uncertainty": 0.01, "file": study}],
                                       "emulator_agreement": [{"path": "only", "agreeing_events": 999, "events": 1000, "file": study}]}
            higher = copy.deepcopy(design["rate_estimate"]["columns"])
            for stage in (s for c in higher for s in c["stages"]):
                del stage["pattern_table"]
                stage.update({k: 1.1 * v for k, v in stage.items() if k != "stage"})
            design["robustness"] = [{"id": "rate_up", "description": "all rates 10 percent higher", "must_hold": True, "columns": higher, "targets": [{"name": "yield", "value": 0.9, "minimum": 0.8}],
                                     "live_time": [{**e, "input_rate_hz": 1.1 * e["input_rate_hz"]} for e in design["rate_estimate"]["live_time"]]}]
            draft["unresolved_inputs"] = []
            written(root / "artifacts" / "trigger_design.json", draft)
            findings = project_findings(root)
            self.assertEqual([f for f in findings if f["severity"] != "warning"], [])
            self.assertEqual({f["code"] for f in findings}, {"trigger_design.td13_no_specification"})

    def test_drafts_of_random_problems(self):
        """Also with cross-fitting and with rate samples of different classes: nothing is wrong in a draft with status ok, only open."""
        seen = 0
        for seed in range(40):
            generator = np.random.default_rng([9, seed])
            document = random_problem(generator)
            for sample in document["samples"]:
                if sample["kind"] == "rate" and seed % 2:
                    source, origin, status = [("zero-bias", "data", "observed"), ("simulation", "simulation", "preliminary"), ("enhanced-bias-weighted", "synthetic", "synthetic")][int(generator.integers(3))]
                    sample.update(source_class=source, origin=origin, status=[status])
            with tempfile.TemporaryDirectory() as folder:
                report, files = outputs(document, Path(folder))
                if report["status"] != "ok" or "trigger_design.json" not in files:
                    continue
                seen += 1
                self.assertEqual({f["code"] for f in project_findings(Path(folder)) if f["severity"] == "error"}, set(), seed)
        self.assertGreater(seen, 8)

    def test_inputs_are_artifacts_only(self):
        with tempfile.TemporaryDirectory() as folder:
            _, files = outputs(small_problem(), Path(folder))
        run_record, draft = files["computational_run.json"], files["trigger_design.json"]
        self.assertEqual(run_record["inputs"], [])
        self.assertEqual([m["path"] for m in run_record["extension"]["input_manifest"]], ["problem.json"])
        self.assertEqual([(i["ref"], i["artifact_type"], i["status"]) for i in draft["inputs"]], [("artifacts/computational_run.json", "computational-run", run_record["status"])])


class Labels(unittest.TestCase):
    """Every output has the labels of all inputs that enter it, the most cautious one first."""

    def labelled(self, statuses, **changes):
        """small_problem with (origin, status, source class) for each kind of sample."""
        document = small_problem(**changes)
        for sample in document["samples"]:
            origin, status, *source = statuses[sample["kind"]]
            sample.update(origin=origin, status=status, **({"source_class": source[0]} if source else {}))
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(document, Path(folder))
            errors = [f for f in answer(validate.main, Path(folder) / "artifacts" / "trigger_design.json")["findings"] if f["severity"] == "error"]
        self.assertEqual(errors, [])
        return report, files, {s["name"]: s["status_label"] for s in files["cutflow.json"]["samples"]}

    def test_live_fraction_of_synthetic_rates(self):
        """The yields contain the live fraction; without dead time they do not."""
        statuses = {"rate": ("synthetic", ["synthetic"], "zero-bias"), "signal": ("simulation", ["validated-in-scope"]), "background": ("data", ["observed"])}
        report, files, cutflow = self.labelled(statuses)
        self.assertEqual((report["status_label"], report["status_labels"]), ("synthetic", ["synthetic", "unvalidated"]))
        self.assertEqual(cutflow, {"signal": "synthetic", "background": "synthetic"})
        for name in ("computational_run.json", "trigger_design.json"):
            self.assertEqual(files[name]["status"], ["synthetic", "unvalidated"])
        self.assertEqual(files["pareto.json"]["status"], ["synthetic", "optimization-biased", "unvalidated"])
        loose = [{**c, "budget": {"headroom": 0.0, "rate_hz": 1e6}} for c in small_problem()["prescale_columns"]]
        self.assertEqual(self.labelled(statuses, dead_time={"model": "none"}, prescale_columns=loose)[2], {"signal": "unvalidated", "background": "observed"})

    def test_simulated_rates_are_provisional(self):
        report, files, cutflow = self.labelled({"rate": ("simulation", ["preliminary"], "simulation"), "signal": ("simulation", ["validated-in-scope"]), "background": ("data", ["observed"])})
        self.assertEqual((report["status_label"], set(report["status_labels"])), ("provisional", {"provisional", "preliminary", "unvalidated"}))
        self.assertEqual(cutflow, {"signal": "provisional", "background": "provisional"})
        self.assertEqual(files["trigger_design.json"]["status"], report["status_labels"])

    def test_validated_input_does_not_validate_the_design(self):
        report = self.labelled({"rate": ("data", ["observed"], "zero-bias"), "signal": ("simulation", ["validated-in-scope"]), "background": ("data", ["validated-in-scope"])})[0]
        self.assertEqual(report["status_labels"], ["unvalidated"])
        self.assertTrue(any("validated-in-scope" in w for w in report["warnings"]))

    def test_failed_design(self):
        document = small_problem()
        for sample in document["samples"]:
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["live_time_s"] = 0.5
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(document, Path(folder))
        self.assertEqual(report["status"], "failed")
        self.assertEqual({s["status_label"] for s in files["cutflow.json"]["samples"]}, {"failed"})
        self.assertTrue(all("failed" in files[name]["status"] for name in ("pareto.json", "computational_run.json", "trigger_design.json")))

    def test_source_class_of_every_column(self):
        for classes, common in ((("zero-bias", "zero-bias", "simulation"), "simulation"), (("zero-bias", "zero-bias", "enhanced-bias-weighted"), "unknown"), (("zero-bias",) * 3, "zero-bias")):
            document = small_problem()
            for sample in document["samples"]:
                if sample["kind"] == "rate":
                    sample["source_class"] = dict(zip(("quiet", "busy", "peak"), classes, strict=True))[sample["condition_bin"]]
            with tempfile.TemporaryDirectory() as folder:
                draft = outputs(document, Path(folder))[1]["trigger_design.json"]
            rates = draft["extension"]["rate_estimate"]
            self.assertEqual(rates["source_class"], common)
            for column in rates["columns"]:
                self.assertEqual(column["source_class"], classes[2] if column["column"].startswith("high") else "zero-bias")
            self.assertEqual("provisional" in draft["status"], common == "simulation")


class EventKeys(unittest.TestCase):
    def test_every_file_format(self):
        """Numbers beyond 2^53 differ by 1: a conversion to floating point would make them equal."""
        with tempfile.TemporaryDirectory() as folder:
            root, start = Path(folder), 2 ** 63 - 60
            for ending in ("inline", ".json", ".csv", ".npz"):
                document = one_path_problem(*([float(v) for v in range(40)] for _ in range(3)), event_key=["run", "event"])
                document["prescale_columns"][0]["budget"]["rate_hz"] = 1e6
                document["samples"] += [{**s, "id": f"evaluation_{s['id']}", "role": "evaluation"} for s in document["samples"]]
                shared = copy.deepcopy(document)
                for name, problem, step in (("apart", document, 40), ("shared", shared, 39)):
                    for i, sample in enumerate(problem["samples"]):
                        events = {"x": sample["events"]["x"], "run": [-3] * 40, "event": list(range(start + i * step, start + i * step + 40))}
                        path = root / f"{name}_{i}{ending}"
                        if ending == "inline":
                            sample["events"] = events
                            continue
                        del sample["events"]
                        sample["file"] = path.name
                        if ending == ".json":
                            path.write_text(json.dumps(events), encoding="utf-8")
                        elif ending == ".npz":
                            np.savez(path, x=np.array(events["x"]), run=np.array(events["run"]), event=np.array(events["event"], np.uint64))
                        else:
                            with path.open("w", newline="", encoding="utf-8") as stream:
                                csv.writer(stream).writerows([list(events), *zip(*events.values(), strict=True)])
                self.assertEqual(tool.optimize(document, root)[0]["status"], "ok", ending)
                with self.assertRaisesRegex(model.Refusal, "1 equal event keys"):
                    tool.optimize(shared, root)

    def test_what_is_no_integer(self):
        for values in ([0.0, 1.0], ["0.5", "1"], [True, False], [2 ** 64, 1], [None, 1], np.array([0.0, 1.0]), [[1], [2]]):
            with self.assertRaisesRegex(model.InputError, "one integer of at most 64 bits"):
                model.event_keys({"event": values}, ["event"], 2, "sample")


class Reported(unittest.TestCase):
    """What the report and the draft say when something is known better or not at all."""

    def test_uncertainty_with_a_skim(self):
        """400 generated events, a skim that loses none that is accepted: the same uncertainty as without the skim, and as repetitions give."""
        def problem(values, skim):
            document = one_path_problem([0.5] * 40, [v for v in values if v > 0.1] if skim else values, [3.0] * 40, objective={"figure_of_merit": "yield"}, search_space=[{"name": "edge", "type": "levels", "levels": [0.2]}])
            document["samples"][1].update({"generated_weight": 400.0} if skim else {})
            document["prescale_columns"][0]["budget"]["rate_hz"] = 1e6
            return run(document)["chosen"]["optimization"]
        generator, figures, stated = np.random.default_rng(4), [], []
        for _ in range(150):
            values = generator.random(400).tolist()
            skimmed, whole = problem(values, True), problem(values, False)
            self.assertAlmostEqual(skimmed["figure_of_merit"], whole["figure_of_merit"], delta=1e-9)
            self.assertAlmostEqual(skimmed["figure_of_merit_uncertainty"], whole["figure_of_merit_uncertainty"], delta=1e-9)
            figures.append(skimmed["figure_of_merit"])
            stated.append(skimmed["figure_of_merit_uncertainty"])
        self.assertAlmostEqual(math.sqrt(statistics.fmean(s ** 2 for s in stated)) / statistics.stdev(figures), 1.0, delta=0.2)

    def test_no_event_of_the_evaluation_rate_sample(self):
        document = small_problem()
        for sample in document["samples"]:
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["events"].update({v: [-1.0] * 300 for v in "abc"})
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(document, Path(folder))
            errors = [f for f in answer(validate.main, Path(folder) / "artifacts" / "trigger_design.json")["findings"] if f["severity"] == "error"]
        self.assertEqual((report["status"], errors), ("incomplete", []))
        for column in files["trigger_design.json"]["extension"]["rate_estimate"]["columns"]:
            self.assertEqual(set(column["stages"][0].values()), {"trigger", "unknown"})

    def test_the_draft_lists_what_cross_fitting_does_not_give(self):
        """Both uncertainties are open items; neither checker finds an error in them."""
        document = small_problem(roles=("optimization",), cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1})
        with tempfile.TemporaryDirectory() as folder:
            report, files = outputs(document, Path(folder))
            valid = answer(validate.main, Path(folder) / "artifacts" / "trigger_design.json")
            project = project_findings(Path(folder))
        draft = files["trigger_design.json"]
        block = draft["extension"]["optimization"]
        self.assertEqual((report["status"], valid["ok"]), ("ok", True))
        self.assertEqual((block["figure_of_merit_uncertainty"], block["optimism"]["uncertainty"]), ("unknown", "unknown"))
        self.assertEqual(block["optimism"]["value"], report["optimism"]["value"])
        for place in ("optimization.figure_of_merit_uncertainty", "optimization.optimism.uncertainty"):
            self.assertIn(place, draft["unresolved_inputs"])
        self.assertIn("use a separate evaluation sample", str(draft["unresolved_inputs"]))
        self.assertEqual([f for f in valid["findings"] + project if f["severity"] == "error" and "optimi" in f["path"]], [])
        open_items = [f for f in project if f["severity"] == "unresolved" and "input_unresolved" in f["code"]]
        self.assertTrue(open_items)

    def test_roles_with_cross_fitting(self):
        document = small_problem(roles=("optimization",), cross_fitting={"folds": 2, "seed": 1, "minimum_effective_size": 1})
        with tempfile.TemporaryDirectory() as folder:
            _, files = outputs(document, Path(folder))
            found = {f["code"] for f in answer(validate.main, Path(folder) / "artifacts" / "trigger_design.json")["findings"]}
        self.assertNotIn("trigger_design.td13_sample_roles_differ", found)
        self.assertIn("optimization-biased", files["trigger_design.json"]["status"])      # its rates are from the events that chose the design
        design = files["trigger_design.json"]["extension"]
        self.assertTrue(all({"optimization", "evaluation"} <= set(s["roles"]) for s in design["samples"]))
        self.assertNotIn("evaluation sample", design["optimization"]["flatness"]["description"])


if __name__ == "__main__":
    unittest.main()
