"""trigger_selection_optimize.py: what it may say without data (rates and live fractions that no event shows, menus that select nothing), copied events, and
files of others in the output folder. All events are SYNTHETIC."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from tests.skills.hep_detector.test_trigger_selection_optimize import model, one_path_problem, run, small_problem, tool
from tests.skills.hep_detector.test_trigger_selection_optimize_project import outputs

LIVE = {"model": "non-paralyzable", "tau_s": 0.002, "rate": "after-prescales", "minimum_live_fraction": 0.9}


def values(seed, shift, count=200):
    return (shift + np.random.default_rng(seed).standard_normal(count)).tolist()


def live_problem(here, there, roles=("optimization", "evaluation"), **changes):
    """A minimum live fraction without a budget; here and there: rate events of the two roles, seen for 1 ms."""
    document = one_path_problem(here, values(1, 2.0), values(2, 1.0), **{"dead_time": LIVE, **changes})
    del document["prescale_columns"][0]["budget"]
    document["samples"][0]["live_time_s"] = 1e-3
    if "evaluation" in roles:
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation", "events": {"x": x}} for s, x in zip(document["samples"], (there, values(3, 2.0), values(4, 1.0)), strict=True)]
    return document


class WithoutData(unittest.TestCase):
    NONE, LOW = [-1.0 - i / 7 for i in range(20)], [-2.0 - i / 7 for i in range(20)]

    def test_minimum_live_fraction_without_a_kept_rate_event(self):
        """84 % limit of the rate: 1841 Hz, a live fraction of 0.21; before, the condition counted as kept."""
        report = run(live_problem(self.NONE, self.LOW))
        self.assertEqual((report["status"], report["feasible"], report["budget_verdict"]), ("incomplete", "unknown", "unknown"))
        self.assertEqual({report["chosen"][role]["live_fraction"]["verdict"] for role in ("optimization", "evaluation")}, {"unknown"})
        self.assertIn("minimum live fraction cannot be judged", str(report["warnings"]))
        self.assertIn("minimum live fraction", str(report["open_points"]))

    def test_one_role_is_enough(self):
        few = {"search_space": [{"name": "edge", "type": "levels", "levels": [0.0]}], "dead_time": {**LIVE, "minimum_live_fraction": 0.3}}
        for here, there in ((self.NONE, [0.5]), ([0.5], self.NONE)):
            report = run(live_problem(here, there, **few))
            self.assertEqual((report["status"], report["feasible"]), ("incomplete", "unknown"), report["warnings"])
        self.assertEqual(run(live_problem([0.5], [0.7], **few))["feasible"], True)

    def test_a_given_rate_needs_no_event(self):
        document = live_problem(self.NONE, self.LOW, dead_time={**LIVE, "rate": "given"})
        document["condition_bins"][0]["input_rate_hz"] = 10.0
        report = run(document)
        self.assertEqual((report["feasible"], report["chosen"]["evaluation"]["live_fraction"]["verdict"]), (True, "holds"))

    def test_designs_of_the_front_and_candidates(self):
        """within_constraints of a design whose rate is not known."""
        report = run(live_problem(self.NONE, self.LOW, search={"method": "user-candidates", "candidates": [{"edge": 1.0}]}))
        self.assertEqual({b["within_constraints"] for b in (*report["front"], *report["candidates"][0].values())}, {"unknown"})

    def test_menu_that_is_switched_off(self):
        """Only prescale 0 keeps the budget; before: status ok with the figure 0."""
        document = one_path_problem([0.5 + i / 50 for i in range(40)], values(1, 2.0), values(2, 1.0), objective={"figure_of_merit": "yield"},
                                    search_space=[{"name": "edge", "type": "levels", "levels": [0.0]}, {"name": "d", "type": "levels", "levels": [0, 1]}])
        document["prescale_columns"][0].update(prescales={"only": {"gene": "d"}}, budget={"headroom": 0.0, "rate_hz": 1.0})
        report = run(document)
        self.assertEqual((report["status"], report["feasible"], report["chosen"]), ("failed", False, None))
        self.assertIn("no path that is on", report["reason"])

    def test_figure_of_0(self):
        report = run(one_path_problem([0.5] * 5, [-1.0 - i / 9 for i in range(9)], values(2, 1.0), objective={"figure_of_merit": "yield"}))
        self.assertEqual(report["chosen"]["optimization"]["figure_of_merit"], 0.0)
        self.assertIn("best figure of merit is 0", str(report["warnings"]))


class CopiedEvents(unittest.TestCase):
    def test_copies_inside_an_evaluation_sample(self):
        """Every event four times: half of the uncertainty."""
        document = small_problem()
        self.assertNotIn("another one", str(run(document)["warnings"]))
        for sample in document["samples"]:
            if sample["role"] == "evaluation":
                sample["events"] = {k: v * 4 for k, v in sample["events"].items()}
        self.assertIn("If they are copies, the uncertainties are too small", str(run(document)["warnings"]))

    @staticmethod
    def pair(generator, shared, draw):
        """Signal samples of both roles as float32 numbers, with this many common events."""
        document = one_path_problem(values(1, 0.0), [], [], event_key=[])
        del document["event_key"]
        document["samples"] += [{**s, "id": f"other_{s['id']}", "role": "evaluation"} for s in document["samples"]]
        first, second = (draw(generator, 300) for _ in range(2))
        for name, column in second.items():
            column[:shared] = first[name][:shared]
        order = generator.permutation(300)
        for i, sample in enumerate(document["samples"]):
            x = first if i == 1 else {k: v[order] for k, v in second.items()} if i == 4 else {"x": generator.standard_normal(300), "w": generator.uniform(0.5, 1.5, 300)}
            sample.update(weight_column="w", events={k: v.astype(np.float32).tolist() for k, v in x.items()})
        return document

    def test_part_of_a_float32_sample(self):
        """20 of 300 events; the numbers have no more digits than float32."""
        def smooth(generator, count):
            return {"x": generator.standard_normal(count), "w": generator.uniform(0.5, 1.5, count)}
        for seed in range(5):
            warnings = str(run(self.pair(np.random.default_rng([1, seed]), 20, smooth))["warnings"])
            self.assertRegex(warnings, "signal_sample .*may share events .20 pairs")

    def test_independent_float32_samples(self):
        """No warning, also with repeated values, coarse values, a grid, and two different distributions."""
        def draws(generator, count):
            yield "smooth", generator.standard_normal(count), generator.standard_normal(count)
            yield "grid", generator.integers(0, 3000, count) / 4096 * 1.7, generator.integers(0, 3000, count) / 4096 * 1.7
            yield "peak", generator.integers(0, 300, count) / 4096 * 1.7, generator.integers(0, 9000, count) / 4096 * 1.7
            yield "heavy", np.exp(3 * generator.standard_normal(count)), np.exp(generator.standard_normal(count))
            yield "atoms", np.where(generator.random(count) < 0.7, 0.123456, generator.standard_normal(count)), np.where(generator.random(count) < 0.7, 0.123456, generator.standard_normal(count))
        doubt = np.log(model.DOUBTFUL_PROBABILITY / 48)
        for seed in range(400):
            for name, first, second in draws(np.random.default_rng([2, seed]), 1000):
                found = model.chance_of_single_pairs(*(v.astype(np.float32) for v in (first, second)))
                self.assertGreater(found[2], doubt, (name, seed, found))


class OutputFolder(unittest.TestCase):
    NAMES = ("computational_run.json", "cutflow.json", "pareto.json", "trigger_design.json")

    def refused(self, document, root):
        """A run that must change nothing in the folder."""
        before = {p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}
        (root / "problem.json").write_text(json.dumps(document), encoding="utf-8")
        with self.assertRaises(SystemExit) as stopped, mock.patch("sys.stdout"), mock.patch("sys.stderr"):
            tool.main(["--input", str(root / "problem.json"), "--out", str(root / "artifacts"), "--root", str(root)])
        self.assertEqual(stopped.exception.code, 2)
        self.assertEqual({p.name: p.read_bytes() for p in (root / "artifacts").iterdir()}, before)

    def test_files_of_others_stay(self):
        for name in (*self.NAMES, "cutflow_notes.csv"):
            with tempfile.TemporaryDirectory() as folder:
                (Path(folder) / "artifacts").mkdir()
                (Path(folder) / "artifacts" / name).write_text("{}", encoding="utf-8")
                self.refused({"malformed": True}, Path(folder))
                self.refused(small_problem(count=60), Path(folder))

    def test_a_changed_file_stays_and_an_unchanged_one_goes(self):
        document = small_problem(count=60)
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for _ in range(2):                                            # the second run replaces the files of the first one
                outputs(document, root)
                self.assertLessEqual(set(self.NAMES), {p.name for p in (root / "artifacts").iterdir()})
            for name in ("cutflow.json", "pareto.json", "trigger_design.json", *[p.name for p in (root / "artifacts").glob("*.csv")][:1]):
                path = root / "artifacts" / name
                kept = path.read_bytes()
                path.write_bytes(kept.replace(b"small", b"completed", 1) if name.endswith("json") else kept + b"\n")
                self.refused(document, root)
                path.write_bytes(kept)
            report, _ = outputs({**document, "dead_time": {**document["dead_time"], "minimum_live_fraction": 1.0}}, root)
            self.assertEqual((report["status"], list((root / "artifacts").iterdir())), ("failed", []))     # a failed run leaves no older design


class LabelsOfTheOutcome(unittest.TestCase):
    def test_files_and_report(self):
        cases = {"ok": small_problem(count=60), "failed": small_problem(count=60), "incomplete": live_problem(WithoutData.NONE, WithoutData.LOW)}
        for column in cases["failed"]["prescale_columns"]:
            column["budget"] = {"headroom": 0.0, "rate_hz": 1e6}
        for sample in cases["failed"]["samples"]:                         # ten times the rate on the evaluation events
            if sample["role"] == "evaluation" and sample["kind"] == "rate":
                sample["live_time_s"] = 1e-6
        expected = {"ok": ["synthetic"], "failed": ["failed", "synthetic"], "incomplete": ["synthetic", "unvalidated"]}
        for status, document in cases.items():
            with tempfile.TemporaryDirectory() as folder:
                report, files = outputs(document, Path(folder))
            self.assertEqual((report["status"], report["status_labels"], report["status_label"]), (status, expected[status], expected[status][0]))
            self.assertEqual(set(files), set(OutputFolder.NAMES))
            for name, labels in ((k, f["status"]) for k, f in files.items() if k != "cutflow.json"):          # that has one label for each sample
                self.assertEqual(labels, sorted(labels, key=tool.CAUTION.index), name)
                self.assertLessEqual(set(expected[status]), set(labels), name)

    def test_no_design(self):
        report = run(small_problem(count=60, dead_time={"model": "non-paralyzable", "tau_s": 0.01, "rate": "after-prescales", "minimum_live_fraction": 1.0}))
        self.assertEqual((report["status"], report["status_labels"]), ("failed", ["failed", "synthetic"]))


if __name__ == "__main__":
    unittest.main()
