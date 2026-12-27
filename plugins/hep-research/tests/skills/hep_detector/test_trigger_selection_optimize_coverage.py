"""trigger_selection_optimize.py: one rate sample for two prescale columns, the minimum live fraction as a condition of the search, the reported
hypervolume, the step of the flatness for a real gene, a budget exceeded on held-out events, and the start of the search for different seeds. The
expected values are calculated here. All events are SYNTHETIC."""
import copy
import itertools
import json
import tempfile
import unittest

from tests.skills.hep_detector import test_trigger_selection_optimize_toys as toys
from tests.skills.hep_detector import trigger_selection_gate_inputs as inputs
from tests.skills.hep_detector.test_trigger_selection_optimize import BIN_EDGES, by_hand, disagreement, model, one_path_problem, run, small_problem, tool

SPACE = {"edge": (0.5, 1.0, 1.5, 2.0), "k": (2, 3), "cut": (0.5, 1.0, 1.5)}       # search space of small_problem


def use_by_hand(document, result):
    """Largest rate or bandwidth over its allowed value; budgets apply to each condition bin."""
    columns = {c["id"]: c["budget"] for c in document["prescale_columns"]}
    return max(result[name][b["id"]] / (columns[b["prescale_column"]][key] * (1.0 - columns[b["prescale_column"]]["headroom"]))
               for b in document["condition_bins"] for name, key in (("rate", "rate_hz"), ("bandwidth", "bandwidth_Bps")) if key in columns[b["prescale_column"]])


class RateSamples(unittest.TestCase):
    def test_one_rate_sample_for_two_prescale_columns(self):
        """The same events give another rate in each prescale column. The event loop reads one copy of the sample per condition bin."""
        shared = small_problem()
        copies = [s for s in shared["samples"] if s["kind"] != "rate"]
        shared["samples"] = list(copies)
        for role in ("optimization", "evaluation"):
            sample = next(s for s in small_problem()["samples"] if s["id"] == f"{role}_rate_busy")
            shared["samples"].append({**sample, "condition_bin": list(BIN_EDGES)})
            copies += [{**sample, "condition_bin": name} for name in BIN_EDGES]
        reference = {**shared, "samples": [{**s, "id": f"sample_{i}"} for i, s in enumerate(copies)]}
        report = run(shared)
        for block, role in [(b, "optimization") for b in report["front"]] + [(report["chosen"][r], r) for r in ("optimization", "evaluation")]:
            rates = by_hand(reference, block["design"], role)["rate"]
            self.assertGreater(rates["busy"] / rates["peak"], 1.05)     # else the case would show nothing
            self.assertLess(disagreement(reference, block, role), 1e-12)


class LiveFraction(unittest.TestCase):
    def test_minimum_decides_in_the_search(self):
        """Without evaluation samples only the search can reject a design whose live fraction is too low."""
        candidates = [{"edge": 1.5, "k": 2, "cut": 1.0}, {"edge": 2.0, "k": 2, "cut": 1.0}]
        document = small_problem(roles=("optimization",), search={"method": "user-candidates", "candidates": candidates})
        better, other = (by_hand(document, c) for c in candidates)
        lowest = [min(r["live"].values()) for r in (better, other)]
        self.assertGreater(better["figure"], other["figure"])
        self.assertLess(lowest[0], lowest[1])
        self.assertLess(max(use_by_hand(document, r) for r in (better, other)), 1.0)            # the budgets allow both
        for minimum, wanted in ((lowest[0] - 1e-6, 0), (lowest[0] + 1e-6, 1), (lowest[1] - 1e-6, 1), (lowest[1] + 1e-6, None)):
            with self.subTest(minimum=minimum):
                document["dead_time"]["minimum_live_fraction"] = minimum
                report = run(document)
                self.assertEqual([c["optimization"]["within_constraints"] for c in report["candidates"]], [value >= minimum for value in lowest])
                if wanted is None:
                    self.assertEqual((report["status"], report["feasible"], report["chosen"]), ("failed", False, None))
                else:
                    self.assertEqual((report["status"], report["chosen"]["design"]), ("ok", candidates[wanted]))


class Hypervolume(unittest.TestCase):
    def test_reported_value_is_the_area_of_the_front(self):
        """Area between the front of all 24 designs, use 1 and half of the best figure: a sum of rectangles, from the event loop."""
        document = small_problem(seed=2, roles=("optimization",))
        results = [by_hand(document, dict(zip(SPACE, values, strict=True))) for values in itertools.product(*SPACE.values())]
        points = sorted((use_by_hand(document, r), r["figure"]) for r in results)
        points = [(use, figure) for use, figure in points if use <= 1.0]
        floor = max(figure for _, figure in points) / 2
        area, height, steps = 0.0, floor, 0
        for (use, figure), following in zip(points, [use for use, _ in points[1:]] + [1.0], strict=True):       # height: best figure up to this use
            steps += figure > height
            height = max(height, figure)
            area += (height - floor) * (following - use)
        self.assertGreaterEqual(steps, 3)
        for search in ({"method": "grid"}, {"method": "nsga2", "seed": 5, "max_evaluations": 400, "population": 20}):
            reported = run({**document, "search": search})["search"]["hypervolume"]
            self.assertAlmostEqual(reported["value"], area, delta=1e-12)
            self.assertAlmostEqual(reported["reference_point"][0], floor, delta=1e-12)
            self.assertEqual(reported["reference_point"][1], 1.0)
            if "history" in reported:
                self.assertAlmostEqual(reported["history"][-1]["hypervolume"], area, delta=1e-12)


class Flatness(unittest.TestCase):
    def test_step_of_a_real_gene(self):
        """The neighbours of a real gene lie one step of the range away, here [0.5, 2.5], and not outside the range."""
        for center, step, neighbours in ((1.5, None, [1.4, 1.6]), (1.5, 0.2, [1.1, 1.9]), (2.4, 0.1, [2.2, 2.5]), (0.5, 0.1, [0.7])):
            with self.subTest(center=center, step=step):
                document = small_problem(search={"method": "user-candidates", "candidates": [{"edge": center, "k": 3, "cut": 1.0}]})
                document["search_space"][0] = {"name": "edge", "type": "real", "low": 0.5, "high": 2.5}
                if step is not None:
                    document["flatness_step"] = step
                report = run(document)["flatness"]
                self.assertEqual(report["step"], 0.05 if step is None else step)
                rows = sorted((r for r in report["neighbours"] if r["gene"] == "edge"), key=lambda r: r["value"])
                self.assertEqual(len(rows), len(neighbours))
                figure = by_hand(document, {"edge": center, "k": 3, "cut": 1.0}, "evaluation")["figure"]
                for row, value in zip(rows, neighbours, strict=True):
                    self.assertAlmostEqual(row["value"], value, delta=1e-12)
                    expected = by_hand(document, {"edge": value, "k": 3, "cut": 1.0}, "evaluation")["figure"]
                    self.assertNotEqual(expected, figure)
                    self.assertAlmostEqual(row["figure_of_merit"], expected, delta=1e-12)
                    self.assertAlmostEqual(row["relative_figure"], expected / figure, delta=1e-12)


class HeldOutBudget(unittest.TestCase):
    PLAN = {**toys.CrossFitting.PLAN, "folds": 3, "seed": 1, "minimum_effective_size": 1}

    def problem(self):
        """Budget 10 Hz. One event of 12 Hz lies between the two thresholds, 0 and 2. The choice from all events sees it and takes the threshold 2, and so do
        two folds. The fold that holds it out takes the threshold 0, which has more signal, and its held-out events then exceed the budget."""
        document = one_path_problem([0.5] * 31 + [2.5] * 5, [1.5] * 200 + [2.5] * 50, [2.5] * 20 + [0.5] * 5 + [-1.0] * 100, cross_fitting=self.PLAN)
        rate = document["samples"][0]
        rate["events"]["w"], rate["weight_column"] = [12.0] + [0.1] * 30 + [1.0] * 5, "w"
        document["search_space"][0]["levels"] = [0.0, 2.0]
        return document

    def test_exceeded_budget_fails_the_run(self):
        report = run(self.problem())
        self.assertEqual(report["chosen"]["design"], {"edge": 2.0})
        self.assertLess(report["chosen"]["optimization"]["use"], 1.0)
        self.assertEqual(sorted(f["design"]["edge"] for f in report["cross_fitting"]["fold_results"]), [0.0, 2.0, 2.0])
        self.assertIn("exceeded", {row["verdict"] for row in report["cross_fitting"]["limits"].values()})
        self.assertEqual((report["status"], report["feasible"]), ("failed", False))

    def test_verdict_on_both_sides_of_a_limit(self):
        """A rate or bandwidth just above its allowed value (budget less headroom) is exceeded, just below it holds."""
        document = small_problem(roles=("optimization",))
        problem = model.Problem(document, ".")
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        result = model.evaluate(problem, events, {"edge": 1.5, "k": 3, "cut": 1.0})
        for name, quantity, allowed in (("peak", "rate_hz", 48.0), ("busy", "rate_hz", 54.0), ("quiet", "bandwidth_Bps", 12600.0)):
            for factor in (0.999, 1.001):
                with self.subTest(condition_bin=name, quantity=quantity, factor=factor):
                    changed = copy.deepcopy(result["bins"])
                    changed[name][quantity] = factor * allowed
                    limits = tool.judge_folds(problem, [{"share": 1.0, "events": events, "result": {**result, "bins": changed}}])
                    exceeded = [key for key, row in limits.items() if row["verdict"] == "exceeded"]
                    self.assertEqual(exceeded, [f"{quantity}, column {'high' if name == 'peak' else 'low'}"] if factor > 1 else [])
                    self.assertEqual({row["verdict"] for key, row in limits.items() if key not in exceeded}, {"holds"})


class FirstPopulation(unittest.TestCase):
    def test_seeds_start_from_different_designs(self):
        """The first 100 designs that are evaluated, recorded outside the tool; the run stops after the first population."""
        document = small_problem(count=50, roles=("optimization",), search={"method": "nsga2", "max_evaluations": 100, "population": 100})
        document["search_space"][0] = {"name": "edge", "type": "real", "low": 0.5, "high": 2.0}
        first = []
        for seed in (1, 2, 3, 3):
            document["search"]["seed"] = seed
            with tempfile.TemporaryDirectory() as folder:
                _, report, record = inputs.run_recorded(document, folder)
            self.assertEqual((len(record["first_designs"]), report["search"]["evaluations"]), (100, 100))
            first.append(json.dumps(record["first_designs"]))
        self.assertEqual(len(set(first[:3])), 3, "different seeds must start from different designs")
        self.assertEqual(first[2], first[3])                             # the same seed repeats the run


if __name__ == "__main__":
    unittest.main()
