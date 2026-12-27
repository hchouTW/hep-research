"""Uncertainties of trigger_selection_optimize.py on toys with an exact truth: figure of merit, optimism, flatness, and the bootstrap of the
cross-fitting. A limit is the expected value with about four standard deviations of its toy scatter. For the bootstrap the expected ratio comes from
1200 other toys (seed 93)."""
import math
import statistics
import unittest
import unittest.mock

import numpy as np

from tests.skills.hep_detector.test_trigger_selection_optimize import model, one_path_problem, run, small_problem, threshold, tool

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
            figures.append(model.evaluate(problem, tool.changed_events(events, lambda source, copies=generator.poisson(1.0, 3000): source.resampled(copies, generator)), design)["figure"])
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

    def test_cross_fitting_bootstrap(self):
        """Spread of the cross-fitted figure and of the optimism over 240 samples against the uncertainty stated by the bootstrap. The expected ratios are
        1.07 and 1.21, not 1: a replica has the noise of two samples, so its choice of a design varies more, and the variance is at least that of the
        split, which is a one-sided limit on a noisy number. Without the correction for the split they are 1.20 and 1.42."""
        plan = {"folds": 2, "seed": 1, "minimum_effective_size": 10, "bootstrap_replicas": 20}
        figures, optimism, stated, stated_optimism = [], [], [], []
        for seed in range(240):
            report = run(toy_problem(np.random.default_rng([43, seed]), roles=("optimization",), cross_fitting=plan))
            fitted = report["cross_fitting"]
            figures.append(fitted["figure_of_merit"])
            optimism.append(fitted["optimism"])
            stated.append(fitted["figure_of_merit_uncertainty"] ** 2)
            stated_optimism.append(fitted["optimism_uncertainty"] ** 2)
        ratios = [math.sqrt(statistics.fmean(v)) / statistics.stdev(x) for v, x in ((stated, figures), (stated_optimism, optimism))]
        print("bootstrap over spread", ratios, "mean optimism", statistics.fmean(optimism))
        self.assertGreater(statistics.fmean(optimism), 3 * statistics.stdev(optimism) / math.sqrt(240))     # held-out figures are lower
        self.assertAlmostEqual(ratios[0], 1.07, delta=0.2)
        self.assertAlmostEqual(ratios[1], 1.21, delta=0.22)


class CrossFitting(unittest.TestCase):
    PLAN = {"folds": 3, "seed": 1, "minimum_effective_size": 10, "bootstrap_replicas": 0}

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

    def test_every_replica_repeats_the_procedure(self):
        """Each replica searches on all its events and on the training part of each fold; both uncertainties follow from its figures and from other splits."""
        choices, figures, inside, right_search, right_cross_fit = [], [], [], tool.search, tool.cross_fit

        def spy_search(problem, events, settings):
            record = right_search(problem, events, settings)
            choices.append((bool(inside), sum(float(s.weight.sum()) for s in events.values()), record.choose()["figure"]))
            return record

        def spy_cross_fit(*arguments):
            inside.append(1)
            fitted = right_cross_fit(*arguments)
            inside.pop()
            figures.append(fitted["figure"])
            return fitted
        with unittest.mock.patch.object(tool, "search", spy_search), unittest.mock.patch.object(tool, "cross_fit", spy_cross_fit):
            fitted = run(toy_problem(np.random.default_rng(3), roles=("optimization",), cross_fitting={**self.PLAN, "bootstrap_replicas": 20}))["cross_fitting"]
        whole = [c for c in choices if not c[0]]
        self.assertEqual((len(whole), len(choices) - len(whole)), (1 + 20, 3 * (1 + 2 * 20)))
        self.assertEqual(len({total for _, total, _ in whole}), 21)               # every replica has other events
        again, split = figures[1::2], statistics.variance(figures[2::2])
        self.assertGreater(split, 0.0)
        optimism = [w[2] - a for w, a in zip(whole[1:], again, strict=True)]
        for key, values in (("figure_of_merit_uncertainty", again), ("optimism_uncertainty", optimism)):
            self.assertAlmostEqual(fitted[key], math.sqrt(max(statistics.variance(values) - split, split)), delta=1e-9)
        self.assertAlmostEqual(fitted["spread_over_splits"], math.sqrt(split), delta=1e-9)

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
