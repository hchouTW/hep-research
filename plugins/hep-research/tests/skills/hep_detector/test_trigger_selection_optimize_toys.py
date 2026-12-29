"""Uncertainties of trigger_selection_optimize.py on toys with an exact truth: figure of merit, optimism, flatness, and the mean of
the cross-fitted figure, which has no uncertainty. A limit is the expected value with about four standard deviations of its toy scatter."""
import math
import statistics
import unittest
import unittest.mock

import numpy as np

from tests.skills.hep_detector.test_trigger_selection_optimize import model, one_path_problem, resampled, run, small_problem, threshold, tool

TAU, LIVE_TIME, CLOCK = 2e-3, 2.0, 100.0
EVENTS = {"rate": 400, "signal": 400, "background": 400}
MEANS = {"rate": 0.0, "signal": 1.2, "background": 0.4}
RATES = {"signal": 0.1, "background": 0.3}
LEVELS = [0.0, 0.3, 0.6, 0.9, 1.2, 1.5]


def exact_figure(edge):
    """Significance of x > edge for unit Gaussians; weights are independent of x."""
    passed = {kind: 0.5 * math.erfc((edge - mean) / math.sqrt(2)) for kind, mean in MEANS.items()}
    live = 1.0 / (1.0 + TAU * passed["rate"] * EVENTS["rate"] / LIVE_TIME)
    s, b = (RATES[k] * CLOCK * live * passed[k] for k in ("signal", "background"))
    return math.sqrt(2.0 * ((s + b) * math.log1p(s / b) - s))


def toy_problem(generator, roles=("optimization", "evaluation"), levels=None, **changes):
    document = one_path_problem([], [], [], dead_time={"model": "non-paralyzable", "tau_s": TAU, "rate": "after-prescales"})
    samples = []
    for role in roles:
        for template in document["samples"]:
            kind = template["kind"]
            count = generator.poisson(EVENTS[kind]) if kind == "rate" else EVENTS[kind]
            weights = np.ones(count) if kind == "rate" else generator.exponential(1.0, count)
            sample = {**template, "id": f"{role}_{kind}", "role": role, "weight_column": "w", "events": {"x": (MEANS[kind] + generator.standard_normal(count)).tolist(), "w": weights.tolist()}}
            if kind == "rate":
                sample["live_time_s"] = LIVE_TIME
            samples.append(sample)
    document["samples"] = samples
    document["prescale_columns"][0]["budget"]["rate_hz"] = 1e4
    document["processes"] = [{"id": k, "kind": k, "rate_per_live_second": {"all": a}} for k, a in RATES.items()]
    document["search_space"] = [{"name": "edge", "type": "levels", "levels": levels or LEVELS}]
    return {**document, **changes}


class Toys(unittest.TestCase):
    def test_figure_and_optimism(self):
        """400 pairs of samples; the search picks one of six designs."""
        pulls, optimism, widths, own_pulls = [], [], [], []
        for seed in range(400):
            report = run(toy_problem(np.random.default_rng([41, seed])))
            here, there = (report["chosen"][role] for role in ("optimization", "evaluation"))
            truth = exact_figure(there["design"]["edge"])
            pulls.append((there["figure_of_merit"] - truth) / there["figure_of_merit_uncertainty"])
            optimism.append(report["optimism"]["value"])
            widths.append(report["optimism"]["uncertainty"])
            self.assertAlmostEqual(widths[-1], math.hypot(here["figure_of_merit_uncertainty"], there["figure_of_merit_uncertainty"]), delta=1e-12)
            self.assertAlmostEqual(optimism[-1], here["figure_of_merit"] - there["figure_of_merit"], delta=1e-12)
            own_pulls.append((optimism[-1] - (here["figure_of_merit"] - truth)) / report["optimism"]["uncertainty_for_this_design"])
        print("figure pull", statistics.fmean(pulls), statistics.stdev(pulls), "optimism", statistics.fmean(optimism), statistics.stdev(optimism), "stated", statistics.fmean(widths))
        self.assertLess(abs(statistics.fmean(pulls)), 0.25)
        self.assertLess(abs(statistics.stdev(pulls) - 1.0), 0.15)
        self.assertLess(abs(statistics.stdev(own_pulls) - 1.0), 0.15)
        self.assertGreater(statistics.fmean(optimism), 3 * statistics.stdev(optimism) / 20)      # the search looks better than it is
        self.assertLess(statistics.stdev(optimism) / statistics.fmean(widths), 1.15)
        self.assertGreater(statistics.stdev(optimism) / statistics.fmean(widths), 0.9)

    def test_events_that_several_bins_share(self):
        """The same signal events serve three condition bins; adding the bins in quadrature would be too small. Jackknife as reference."""
        document = small_problem(roles=("optimization",))
        problem = model.Problem(document, ".")
        design = {"edge": 1.0, "k": 2, "cut": 1.0}
        events = tool.read_events(document, problem, ".")[0]["optimization"]
        stated = tool.size_of(tool.Spread(problem, events, model.evaluate(problem, events, design)).figure_influence())
        generator, figures = np.random.default_rng(8), []
        for _ in range(600):
            figures.append(model.evaluate(problem, tool.changed_events(events, lambda source, copies=generator.poisson(1.0, 3000): resampled(source, copies, generator)), design)["figure"])
        self.assertAlmostEqual(stated / statistics.stdev(figures), 1.0, delta=0.15)

    def test_paired_uncertainty_of_the_flatness(self):
        """The ratio of two figures on the same events; the truth is known."""
        pulls, unpaired = [], []
        for seed in range(300):
            document = toy_problem(np.random.default_rng([42, seed]), search={"method": "user-candidates", "candidates": [{"edge": 0.6}]})
            report = run(document)
            for row in report["flatness"]["neighbours"]:
                pulls.append((row["relative_figure"] - exact_figure(row["value"]) / exact_figure(0.6)) / row["relative_uncertainty"])
                unpaired.append(row["relative_uncertainty"] / (math.sqrt(2) * report["chosen"]["evaluation"]["figure_of_merit_uncertainty"] / report["chosen"]["evaluation"]["figure_of_merit"]))
        self.assertLess(abs(statistics.stdev(pulls) - 1.0), 0.2)
        self.assertLess(statistics.fmean(unpaired), 0.8)

    def test_mean_of_the_cross_fitted_figure(self):
        """Yield of x > edge without dead time: on average over the samples it is the true yield of the designs that the folds chose, also if a budget
        changes the choice. For the significance with a loose budget the figure on the events that chose the design is higher."""
        for levels, budget in (([0.0, 1.5], 1e4), ([0.5, 1.5], 61.7)):
            differences, designs = [], set()
            for seed in range(250):
                document = toy_problem(np.random.default_rng([43, seed]), roles=("optimization",), levels=levels, cross_fitting=CrossFitting.PLAN, dead_time={"model": "none"}, objective={"figure_of_merit": "yield"})
                document["prescale_columns"][0]["budget"]["rate_hz"] = budget
                fitted = run(document)["cross_fitting"]
                if fitted["figure_of_merit"] != "unknown":
                    edges = [f["design"]["edge"] for f in fitted["fold_results"]]
                    designs.update(edges)
                    differences.append(fitted["figure_of_merit"] - statistics.fmean(RATES["signal"] * CLOCK * 0.5 * math.erfc((e - MEANS["signal"]) / math.sqrt(2)) for e in edges))
            print("cross-fitted yield - truth", statistics.fmean(differences), "+-", statistics.stdev(differences) / math.sqrt(len(differences)))
            self.assertEqual((designs, len(differences)), ({0.0} if budget == 1e4 else {0.5, 1.5}, 250))
            self.assertLess(abs(statistics.fmean(differences)), 4 * statistics.stdev(differences) / math.sqrt(250))
            self.assertLess(statistics.stdev(differences), 0.5)
        optimism = [run(toy_problem(np.random.default_rng([43, seed]), roles=("optimization",), cross_fitting=CrossFitting.PLAN))["optimism"]["value"] for seed in range(200)]
        self.assertGreater(statistics.fmean(optimism), 3 * statistics.stdev(optimism) / math.sqrt(200))


class CrossFitting(unittest.TestCase):
    PLAN = {"folds": 3, "seed": 1, "minimum_effective_size": 10}

    def test_folds_are_disjoint_and_complete(self):
        document = toy_problem(np.random.default_rng(1), roles=("optimization",), cross_fitting=self.PLAN)
        seen = []
        right = model.EventSet.part

        def spy(events, chosen, share, normalized=True):
            seen.append((events.sample, share, chosen.copy()))
            return right(events, chosen, share, normalized)
        with unittest.mock.patch.object(model.EventSet, "part", spy):
            report = run(document)
        signal = [(share, c) for name, share, c in seen if name == "optimization_signal"]
        held, trained = [c for share, c in signal[-3:]], [c for share, c in signal[:3]]          # held out: one at a time for fold_results, at the end
        np.testing.assert_array_equal(np.sum(held, axis=0), 1)
        self.assertLessEqual(max(map(np.sum, held)) - min(map(np.sum, held)), 1)
        self.assertEqual({tuple(~c) for c in trained}, {tuple(c) for c in held})
        fitted = report["cross_fitting"]
        self.assertNotIn("optimization_label", str(fitted))
        yields = [math.fsum(f["yields"][k] for f in fitted["fold_results"]) / 3 for k in ("signal", "background")]     # equal live fractions up to the scatter of the rate
        self.assertAlmostEqual(fitted["figure_of_merit"], model.asimov_significance(*yields), delta=0.02)
        self.assertEqual(report["optimism"]["uncertainty"], "unknown")

    def test_no_uncertainty(self):
        """Loose budget, budget at the true rate of the looser cut, near-tie, one cut that always wins, real gene: no number, and a reason."""
        counting = {"dead_time": {"model": "none"}, "objective": {"figure_of_merit": "yield"}}
        cases = {"loose": ({}, 1e4), "binding": ({"levels": [0.5, 1.5], **counting}, 61.7), "near-tie": ({"levels": [0.3, 1.1]}, 1e4), "one winner": ({"levels": [0.0, 3.0], **counting}, 1e4),
                 "real gene": ({"search_space": [{"name": "edge", "type": "real", "low": 0.0, "high": 2.0}], "search": {"method": "nsga2", "seed": 1, "max_evaluations": 200, "population": 20}}, 1e4)}
        for name, (changes, budget) in cases.items():
            for seed in range(3):
                document = toy_problem(np.random.default_rng([45, seed]), roles=("optimization",), cross_fitting=self.PLAN, **changes)
                document["prescale_columns"][0]["budget"]["rate_hz"] = budget
                report = run(document)
                fitted = report["cross_fitting"]
                self.assertIsInstance(fitted["figure_of_merit"], float, name)
                self.assertEqual({fitted["figure_of_merit_uncertainty"], fitted["optimism_uncertainty"], report["optimism"]["uncertainty"]}, {"unknown"}, name)
                self.assertIn("use a separate evaluation sample", fitted["reason_for_no_uncertainty"])
                self.assertIn(fitted["reason_for_no_uncertainty"], str(report["warnings"]))

    def test_replicas_are_refused(self):
        with self.assertRaisesRegex(model.InputError, "bootstrap_replicas: remove this entry.*use a separate evaluation sample"):
            run(small_problem(roles=("optimization",), cross_fitting={**self.PLAN, "bootstrap_replicas": 20}))

    def test_smallest_effective_size(self):
        report = run(toy_problem(np.random.default_rng(2), roles=("optimization",), cross_fitting={**self.PLAN, "minimum_effective_size": 1000}))
        self.assertEqual(report["status"], "incomplete")
        self.assertFalse(report["cross_fitting"]["large_enough"])
        sizes = [n for f in report["cross_fitting"]["fold_results"] for part in f["effective_events"].values() for n in part.values()]
        sizes += [b["effective_rate_events"] for f in report["cross_fitting"]["fold_results"] for c in f["columns"] for b in c["condition_bins"]]
        self.assertEqual(report["cross_fitting"]["smallest_effective_size"], min(sizes))

    def test_fewer_events_than_folds(self):
        document = one_path_problem([0.5] * 3, [3.0], [3.0] * 3, cross_fitting=self.PLAN)
        self.assertEqual(run(document)["status"], "incomplete")

    def test_not_together_with_evaluation_samples(self):
        with self.assertRaisesRegex(model.InputError, "either"):
            run(small_problem(cross_fitting=self.PLAN))

    def test_budget_of_the_folds(self):
        """A budget that the choice meets only by chance is judged on the events that did not choose."""
        generator = np.random.default_rng(5)
        document = toy_problem(generator, roles=("optimization",), cross_fitting=self.PLAN)
        document["paths"][0]["logic"] = threshold("x", {"gene": "edge"})
        document["prescale_columns"][0]["budget"]["rate_hz"] = 60.0
        report = run(document)
        row = report["cross_fitting"]["limits"]["rate_hz, column all"]
        self.assertEqual(row["verdict"] == "exceeded", row["value"] > 60.0)
        self.assertEqual(report["feasible"], "not-evaluated" if row["verdict"] == "holds" else False)
        self.assertIn("the chosen design itself was not tested", report["budget_verdict"])


if __name__ == "__main__":
    unittest.main()
