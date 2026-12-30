"""Limits, fits and toys where the search for the lowest minimum of -ln L is hard: limits that must solve their own equation, fits that end
on a bound or on a kink, best fits that are not unique, very many events, toys, contours and fast oscillations. The expected numbers come
from a second likelihood (test_several_minima.Second), from scipy fits with many starts, or from an equivalent model without the problem."""
import json
import math
import random
import statistics
import unittest
from pathlib import Path
from unittest import mock

from tests.core.test_several_minima import Second, iv, ms, numpy, optimize, run

CARDS = json.loads((Path(__file__).parent / "fixtures" / "lowest_minimum.json").read_text(encoding="utf-8"))
NORMAL = statistics.NormalDist()


def least(f, starts, lower=None):
    """The smallest of scipy's Nelder-Mead fits of f from the starts, with the first parameter at least lower."""
    def bounded(z):
        v = 1e12 if lower is not None and z[0] < lower else f(list(z))
        return v if math.isfinite(v) else 1e12
    best = min((optimize.minimize(bounded, s, method="Nelder-Mead", options={"maxiter": 4000, "xatol": 1e-8, "fatol": 1e-10}) for s in starts),
               key=lambda r: r.fun)
    return best.fun, list(best.x)


def two_bins(free, observed=(60, 75), signal=(5.0, 12.0)):
    """A card with two bins and the free normalizations given as (name, yields); mu >= 0."""
    samples = [{"name": n, "channel": "c", "yields": list(y), "modifiers": [{"type": "free-normalization", "parameter": n}]} for n, y in free]
    samples.append({"name": "s", "channel": "c", "yields": list(signal), "modifiers": [{"type": "poi", "parameter": "mu"}]})
    samples.append({"name": "fixed", "channel": "c", "yields": [10.0, 10.0], "modifiers": []})
    return {"schema_version": "1.0", "name": "card", "channels": [{"name": "c", "role": "signal-region", "observed": list(observed)}],
            "samples": samples, "constraints": [], "poi": "mu",
            "parameters": [{"name": "mu", "role": "poi", "init": 0.1, "lower": 0.0},
                           *({"name": n, "role": "nuisance", "init": 1.0, "lower": 0.0} for n, _ in free)]}


@unittest.skipIf(optimize is None, "needs SciPy")
class Limits(unittest.TestCase):
    def test_a_limit_solves_its_own_equation(self):
        """Oracle: the second likelihood on the Asimov data set: sqrt(q) at the +1 sigma CLs+b limit is Phi^-1(cl) + 1. A step of the
        followed fits gave 1.90212, where -ln L was the lowest one but sqrt(q) was too small."""
        code, out = run("cls", CARDS["equation"], "--cl", "0.99")
        self.assertEqual(code, 0)
        limit = out["expected_clsb"]["+1sigma"]
        second, at = Second(CARDS["equation"]), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        self.assertAlmostEqual(math.sqrt(2.0 * asimov.lowest(limit, [at])), NORMAL.inv_cdf(0.99) + 1.0, delta=3e-3)
        self.assertAlmostEqual(limit, 1.92821, delta=2e-5)

    def test_limits_between_two_minima_close_together(self):
        """The Asimov data have two minima 0.19 widths apart. The search at the -2 and -1 sigma limits found the higher one only, although the
        fits at larger mu had seen the other: 0.000359 and 0.000518. Oracle: sqrt(q) of the second likelihood is Phi^-1(cl_s) + k."""
        doc = CARDS["close_minima"]
        code, out = run("cls", doc, "--cl", "0.68")
        self.assertEqual(code, 0)
        second, at = Second(doc), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        for name, k in (("-2sigma", -2.0), ("-1sigma", -1.0), ("median", 0.0)):
            mu = out["expected"][name]
            low = asimov.lowest(mu, [[mu, v] for v in (-0.6, -0.4, -0.3, -0.1, 0.1)]) - asimov.lowest(None, [at])
            self.assertAlmostEqual(math.sqrt(2.0 * low), NORMAL.inv_cdf(1.0 - 0.32 * NORMAL.cdf(k)) + k, delta=3e-3)
        self.assertAlmostEqual(out["expected"]["-1sigma"], 0.00056309, delta=1e-7)

    def test_a_limit_beyond_a_flat_best_fit(self):
        """Up to mu = 17.39 the background takes up the signal: q is the rounding of the fits, 1e-9 on the data and 1e-21 on the Asimov
        data, and the CLs+b formula gave p = 0 for it. Oracle: q rises only beyond (0.93.0: the same CLs limits)."""
        code, out = run("cls", CARDS["flat_up_to_the_limit"], "--cl", "0.8")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["upper_limit"], 17.578589, delta=2e-6)
        second = Second(CARDS["flat_up_to_the_limit"])
        starts = [[out["clsb_upper_limit"], k, n0, n1] for k in (0.0, 0.05) for n0 in (-0.2, 0.0) for n1 in (-0.3, 0.0)]
        rise = second.lowest(out["clsb_upper_limit"], starts) - second.lowest(None, [[5.0, 0.8, 0.0, 0.0], [10.0, 0.5, 0.0, 0.0]])
        self.assertAlmostEqual(math.sqrt(2.0 * rise), NORMAL.inv_cdf(0.8), delta=3e-3)

    def test_a_shape_limit_solves_its_own_equation(self):
        """The two forms of the expected CLs+b median agree; the followed fits gave 1.7720 for the first."""
        from core.stats import likelihood_limits as ll
        out = ll.shape_limit(CARDS["equation_shape"], 0.95, 0, 1)
        self.assertEqual(out["status"], "ok", out["fit_diagnostics"])
        self.assertAlmostEqual(out["asymptotic_asimov_median_expected_limit"], out["asymptotic_expected_limits"]["clsb"]["median"], delta=1e-5)
        self.assertAlmostEqual(out["asymptotic_asimov_median_expected_limit"], 2.30161, delta=1e-4)

    def test_solves_tells_a_step_from_a_root(self):
        self.assertTrue(iv.solves(lambda m: 2.0 - m, 2.0, 0.0, 5.0))
        self.assertTrue(iv.solves(lambda m: 1e5 * (2.0 - m), 2.0 + 1e-7, 0.0, 5.0))           # steep: the precision of the root search
        self.assertFalse(iv.solves(lambda m: 1.0 if m < 2.0 else -0.5, 2.0, 0.0, 5.0))
        self.assertFalse(iv.solves(lambda m: 0.3 if m < 2.1 else -0.5, 2.0, 0.0, 5.0))
        self.assertTrue(iv.solves(lambda m: 0.3 if m <= 2.0 else -math.inf, 2.0, 0.0, 5.0))    # the model ends there
        self.assertTrue(iv.solves(lambda m: -1.0, 0.0, 0.0, 5.0))                              # the limit is the lowest value

    def test_a_step_that_stays_refuses_the_limit(self):
        """Negative control: a fit that ends too high above mu = 0.2, also with the full search, gives no limit."""
        real = iv.Problem.fit

        def high(problem, dataset=None, mu=None, *args, **kw):
            fit = real(problem, dataset, mu, *args, **kw)
            if mu is not None and mu > 0.2:
                fit.nll += 5.0
            return fit
        with mock.patch.object(iv.Problem, "fit", high):
            code, out = run("cls", CARDS["steps"], "--cl", "0.68")
        self.assertNotEqual(code, 0)
        self.assertIn("jumps", json.dumps(out))

    def test_a_root_search_keeps_the_nearest_minima_on_both_sides(self):
        """Oracle: the second likelihood. The +2 sigma limit was 0.2931 when only the last minima were followed."""
        code, out = run("cls", CARDS["steps"], "--cl", "0.95")
        self.assertEqual(code, 0)
        second, at = Second(CARDS["steps"]), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        for name, n in (("median", 0.0), ("+2sigma", 2.0)):
            q = 2.0 * (asimov.lowest(out["expected"][name], [at]) - asimov.lowest(None, [at]))
            self.assertAlmostEqual(math.sqrt(q), NORMAL.inv_cdf(1.0 - 0.05 * NORMAL.cdf(n)) + n, delta=5e-3)

    def test_very_many_events(self):
        """Oracle: the second likelihood is too coarse at 1e10 events; the limits must scale: sqrt(q) of the plugin's own objective,
        minimized again along the axes of its residuals from the printed points. Every fit here was refused before."""
        code, out = run("cls", CARDS["high_counts"], "--cl", "0.95")
        self.assertEqual(code, 0, out)
        bands = list(out["expected"].values())
        self.assertEqual(bands, sorted(bands))
        self.assertGreater(out["upper_limit"], out["expected"]["median"])


class NotUnique(unittest.TestCase):
    """Two free normalizations with proportional templates: only their sum is determined. Oracle: the card with one of them."""
    ONE = two_bins([("k", (30.0, 24.0))])
    TWO = two_bins([("k", (30.0, 24.0)), ("m", (15.0, 12.0))])

    def test_limits_are_those_of_the_card_with_one_normalization(self):
        _, want = run("cls", self.ONE, "--cl", "0.95")
        code, got = run("cls", self.TWO, "--cl", "0.95")
        self.assertEqual(code, 0, got)
        self.assertAlmostEqual(got["upper_limit"], want["upper_limit"], delta=1e-4 * want["upper_limit"])
        for name, v in want["expected"].items():
            self.assertAlmostEqual(got["expected"][name], v, delta=1e-4 * v)
        self.assertTrue(any(w.startswith("best-fit-not-unique") for w in got["warnings"]), got["warnings"])
        self.assertFalse(any(w.startswith("best-fit-not-unique") for w in want.get("warnings", [])))

    def test_a_test_of_one_value_is_that_of_the_card_with_one_normalization(self):
        _, want = run("lrt", self.ONE, "--mu0", "3")
        code, got = run("lrt", self.TWO, "--mu0", "3")
        self.assertEqual(code, 0, got)
        self.assertAlmostEqual(got["t"], want["t"], delta=1e-5)

    def test_a_profile_interval_is_that_of_the_card_with_one_normalization(self):
        """mu is determined although the two normalizations are not; refused before."""
        _, want = run("profile", self.ONE, "--cl", "0.95")
        code, got = run("profile", self.TWO, "--cl", "0.95")
        self.assertEqual(code, 0, got)
        self.assertAlmostEqual(got["mu_hat"], want["mu_hat"], delta=1e-4)
        for end in ("lower", "upper"):
            self.assertAlmostEqual(got["interval"][end], want["interval"][end], delta=2e-4 * want["interval"]["upper"])
        self.assertTrue(any(w.startswith("best-fit-not-unique") for w in got["warnings"]), got["warnings"])

    def test_a_profile_interval_around_a_level_poi(self):
        """The signal has the shape of a free background: every mu from 0 to 3.5 fits equally well, and the interval ends where -ln L has risen.
        Oracle: 0.93.0 (4.293749) and the second likelihood. No best-fit mu is given."""
        doc = CARDS["signal_like_background"]
        code, out = run("profile", doc, "--cl", "0.95")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["interval"]["lower"], 0.0)
        self.assertAlmostEqual(out["interval"]["upper"], 4.293749, delta=2e-4)
        second = Second(doc)
        rise = second.lowest(out["interval"]["upper"], [[4.2, 0.0, 0.0], [4.2, 0.1, 0.1]]) - second.lowest(None, [[1.0, 0.8, 0.0]])
        self.assertAlmostEqual(math.sqrt(2.0 * rise), NORMAL.inv_cdf(0.975), delta=3e-3)
        self.assertIsNone(out["mu_hat"])
        self.assertAlmostEqual(out["mu_hat_range"]["to"], 3.5365, delta=0.05)

    def test_a_level_part_that_ends_on_a_bound_is_seen(self):
        """The best fit is certified at mu = 0, one end of a level part, in a card without a constrained nuisance. It was printed as the best
        fit, and profile went on to neyman. Oracle: the interval for the free sum of both, which gives mu <= k_hat * 30 / 6."""
        doc = two_bins([("k", (30.0, 24.0))], observed=(66, 60), signal=(6.0, 4.8))
        fit = iv.Problem(ms.from_document(doc)).fit(None, None)
        self.assertTrue(fit.usable)
        self.assertFalse(fit.ok)
        self.assertEqual(fit.level["parameter"], "mu")
        code, out = run("profile", doc, "--cl", "0.95")
        self.assertEqual(code, 0, out)
        alone = two_bins([], observed=(66, 60), signal=(6.0, 4.8))
        _, want = run("profile", alone, "--cl", "0.95")
        self.assertAlmostEqual(out["interval"]["upper"], want["interval"]["upper"], delta=1e-3)
        self.assertEqual(out["interval"]["lower"], 0.0)

    def test_no_profile_interval_where_the_poi_has_no_limit(self):
        """Negative control: a background with the signal's shape that can be negative."""
        doc = two_bins([("k", (5.0, 12.0)), ("m", (15.0, 12.0))])
        for p in doc["parameters"][1:]:
            p.pop("lower")
        code, out = run("profile", doc, "--cl", "0.95")
        self.assertNotEqual(code, 0)
        self.assertNotIn("interval", out)
        self.assertIn("do not limit the POI", out["error"])

    def test_one_bin_and_two_undetermined_combinations(self):
        """Signal and both halves of a background have one shape in one bin. Refused before; oracle: the card with the background in one piece."""
        doc = CARDS["one_bin_split"]
        one = json.loads(json.dumps(doc))
        first, second = one["samples"][:2]
        self.assertEqual(first["modifiers"][1:], second["modifiers"][1:])
        first["yields"] = [a + b for a, b in zip(first["yields"], second["yields"])]
        one["samples"].remove(second)
        gone = second["modifiers"][0]["parameter"]
        one["parameters"] = [p for p in one["parameters"] if p["name"] != gone]
        _, want = run("cls", one, "--cl", "0.95")
        code, got = run("cls", doc, "--cl", "0.95")
        self.assertEqual(code, 0, got)
        for key in ("upper_limit", "clsb_upper_limit"):
            self.assertAlmostEqual(got[key], want[key], delta=1e-4 * want["upper_limit"])
        for name, v in want["expected"].items():
            self.assertAlmostEqual(got["expected"][name], v, delta=1e-4 * v)

    def test_the_level_part_is_that_of_the_last_best_fit(self):
        """A run that starts again from a lower minimum kept the level part of the higher one, in which q was set to 0."""
        problem = iv.Problem(ms.from_document(self.ONE))
        problem.level = {"parameter": "mu", "from": 0.0, "to": 5.0, "flat": True}
        problem.fit(None, 3.0)
        self.assertIsNotNone(problem.level)                  # a conditional fit is no best fit
        problem.fit(None, None)
        self.assertIsNone(problem.level)

    def test_a_limit_where_the_asimov_data_do_not_constrain_the_signal(self):
        """q of the Asimov data is 0 up to mu = 5.62, and its rounding, 1e-16, set the CLs+b limit: 4.88288, just above mu-hat 4.88276.
        Oracle: the second likelihood: q of the Asimov data 0 below 5.6 and above 0.001 at 5.8."""
        doc = CARDS["no_width"]
        code, out = run("cls", doc, "--cl", "0.9")
        self.assertEqual(code, 0, out)
        limit = out["clsb_upper_limit"]
        second, at = Second(doc), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {})
        q = [2.0 * asimov.lowest(limit * part, [[limit, 0.6, 0.95], [limit, 0.5, 0.9]]) for part in (0.99, 1.03)]
        self.assertLess(q[0], 1e-5)
        self.assertGreater(q[1], 1e-3)
        self.assertTrue(any(w.startswith("clsb-limit-without-width") for w in out["warnings"]))
        with mock.patch.object(iv.Problem, "_undetermined", return_value=0):          # the level part of the Asimov fit is not seen
            _, unseen = run("cls", doc, "--cl", "0.9")
        self.assertAlmostEqual(unseen["clsb_upper_limit"], 5.6219, delta=1e-3)
        _, ordinary = run("cls", self.TWO, "--cl", "0.9")
        self.assertFalse(any(w.startswith("clsb-limit-without-width") for w in ordinary["warnings"]))

    def test_the_cls_limit_where_the_asimov_data_do_not_constrain_the_signal(self):
        """q of the Asimov data is 0 up to mu = 18.5. CLs is exp(-q / 2) there, its limit for a small q of the Asimov data, and not 1.
        Oracle: q of the second likelihood is -2 ln(1 - cl)."""
        doc = CARDS["no_width_cls"]
        code, out = run("cls", doc, "--cl", "0.9")
        self.assertEqual(code, 0, out)
        second, limit = Second(doc), out["upper_limit"]
        q = 2.0 * (second.lowest(limit, [[limit, 0.25, 1.05]]) - second.lowest(None, [[15.7, 0.21, 1.05]]))
        self.assertAlmostEqual(q, -2.0 * math.log(0.1), delta=5e-3)
        self.assertAlmostEqual(limit, 16.66239, delta=1e-4)
        self.assertNotIn("the data has the same minimum", json.dumps(out["warnings"]))      # that of the data is unique, on a bound
        self.assertIn("the Asimov data has the same minimum", json.dumps(out["warnings"]))

    def test_errors_stay_refused_in_plain_words(self):
        code, out = run("wald", self.TWO)
        self.assertNotEqual(code, 0)
        self.assertIn("the best fit is not unique", json.dumps(out))

    def test_a_signal_like_a_free_background_has_no_limit(self):
        """Negative control: with the signal template proportional to a background that can be negative, no value of mu is excluded."""
        doc = two_bins([("k", (5.0, 12.0)), ("m", (15.0, 12.0))])
        for p in doc["parameters"][1:]:
            p.pop("lower")
        code, out = run("cls", doc, "--cl", "0.95")
        self.assertNotEqual(code, 0)
        self.assertNotIn("upper_limit", out)

    def test_the_number_of_undetermined_combinations_is_counted(self):
        """The message of a refused fit said "more than one combination" for any fit without a certificate, also with a determined model."""
        self.assertEqual(iv.minima.undetermined([[1.0, 2.0], [3.0, 4.0]]), 0)
        self.assertEqual(iv.minima.undetermined([[1.0, 1.0], [1.0, 1.0001]]), 0)
        self.assertEqual(iv.minima.undetermined([[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]]), 2)
        self.assertEqual(iv.minima.undetermined([[1e-9, 0.0], [0.0, 1.0]]), 0)        # a small unit is no lack of information
        determined = iv.Problem(ms.from_document(two_bins([("b", (30.0, 40.0))])))
        with mock.patch.object(iv, "_certified", return_value=False), mock.patch.object(
                iv.scaled_fit, "minimum", side_effect=lambda f, x, *_: iv.scaled_fit.Minimum(list(x), f(x), False, ["no_certificate"])):
            fit = determined.fit(None, None)
        self.assertFalse(fit.ok)
        self.assertFalse([r for r in fit.reasons if r.startswith("undetermined")], fit.reasons)

    def test_a_falling_likelihood_is_no_level_one(self):
        """Negative control of minima.level: a value that still falls along the direction, by little, does not stand."""
        def conditional(value, _start):
            return True, -1e-3 * value, [value]
        got = iv.minima.level(conditional, lambda x: -1e-3 * x[0], 0, [1.0], -1e-3, [0.0], [None])
        self.assertIsInstance(got, str)

    def test_no_background_only_hypothesis_is_said_so(self):
        doc = two_bins([("k", (30.0, 0.0))])
        doc["samples"] = doc["samples"][:-1]
        code, out = run("cls", doc, "--cl", "0.95")
        self.assertNotEqual(code, 0)
        self.assertIn("no expected counts", json.dumps(out))


@unittest.skipIf(optimize is None, "needs SciPy")
class Safeguards(unittest.TestCase):
    """The steps around the search, one at a time: each test fails when its step is left out."""

    def test_an_asimov_data_set_is_searched_around_its_own_auxiliary_values(self):
        problem = iv.Problem(ms.from_document(CARDS["equation"]))
        aux = [a + 1.5 for a in problem.model.blocks["aux"]]
        other = problem.on({"observed": problem.model.blocks["observed"], "aux": aux})
        before, after = list(problem._centres.values()), list(other._centres.values())
        self.assertTrue(before)
        for (a, width), (b, same), value in zip(before, after, aux):
            self.assertAlmostEqual(b, value, places=12)
            self.assertAlmostEqual(b - a, 1.5, places=12)
            self.assertEqual(width, same)

    def test_the_best_fit_of_the_asimov_data_gets_the_full_search(self):
        """The Problem of the Asimov data set reports the minima that its best fit saw; a fit without the search sees one only."""
        seen, real = [], iv.Problem._descents

        def look(prob, found, expand, points, held):
            seen.append((prob, dict(held), prob.scan))
            return real(prob, found, expand, points, held)
        with mock.patch.object(iv.Problem, "_descents", look):
            self.assertEqual(run("cls", CARDS["equation"], "--cl", "0.99")[0], 0)
        first = seen[0][0]
        self.assertIsNotNone(first.asimov)
        self.assertTrue([1 for prob, held, scan in seen if prob is first.asimov and not held and not scan])

    def test_a_limit_beside_a_refused_fit_is_searched_again(self):
        """A root search takes the side of a refused fit from its -ln L; a root within 2 % of such a fit is not taken from it."""
        for distance, again in ((0.01, True), (0.05, False)):
            with self.subTest(distance):
                fits = []

                class One:
                    poi, scan, side_only, level = "mu", False, None, None

                    def __init__(self):
                        self.pool = [[0.0]]

                    def fit_record(self, _dataset, _glob):
                        return self
                measured, asimov = One(), One()

                def statistic(mu, prob):
                    fits.append(prob.scan)
                    if prob.scan and prob is measured:
                        prob.side_only.append(2.0 * (1.0 + distance))
                    return mu * mu
                chosen = mock.Mock(statistic=statistic)
                values, *_ = iv._searched_limits(measured, asimov, (None, None), chosen,
                                                 [(lambda q, _a: lambda mu: 4.0 - q(mu), iv.MEASURED, 100.0)], (0.0, 1.0))
                self.assertAlmostEqual(values[0], 2.0, places=6)
                self.assertEqual(fits.count(False) > 3, again, fits)

    def test_a_minimum_seen_at_one_limit_is_tried_at_the_others(self):
        """The full search at the upper limit finds a second minimum, which is higher there and lower at the lower limit, where no search
        finds it. Exact: the lower limit solves mu^2 + 0.75 mu - 2.5 = 4."""
        branches = {0.0: lambda mu: mu * mu, 1.0: lambda mu: mu * mu + 0.75 * mu - 2.5}

        class One:
            poi, scan, side_only, level = "mu", False, None, None

            def __init__(self):
                self.pool = [[0.0]]

            def fit_record(self, _dataset, _glob):
                return self

        def statistic(mu, prob):
            points = {x[0] for x in prob.pool} | ({1.0} if mu > 3.0 and not prob.scan else set())
            prob.pool = sorted(([x] for x in points), key=lambda x: branches[x[0]](mu))
            return branches[prob.pool[0][0]](mu)
        equations = [(lambda q, _a, _h=height: lambda mu: _h - q(mu), iv.MEASURED, 100.0) for height in (4.0, 16.0)]
        (low, high), *_ = iv._searched_limits(One(), One(), (None, None), mock.Mock(statistic=statistic), equations, (0.0, 1.0))
        self.assertAlmostEqual(low, 0.5 * (-0.75 + math.sqrt(0.75 ** 2 + 26.0)), places=6)
        self.assertAlmostEqual(high, 4.0, places=6)

    def test_a_shape_limit_above_a_lower_fit_is_searched_again(self):
        """The followed fits give -ln L 1 at the root and the full search 0: the root search must run again."""
        from core.stats import likelihood_limits as ll
        model = mock.Mock(k=1, better_global={}, follow=False)
        model.aux_obs.return_value = [0.0]
        calls = []

        def limits():
            calls.append(model.follow)
            return [1.0]
        model.cond.side_effect = lambda mu, ns, aux: ([0.0], 1.0 if model.follow and len(calls) == 1 else 0.0)
        out = ll._ShapeModel.searched(model, limits, [[(5.0,)]], [lambda mu: 1.0 - mu])
        self.assertEqual((out, calls), ([1.0], [True, True]))


@unittest.skipIf(optimize is None, "needs SciPy")
class SteepValleys(unittest.TestCase):
    """One systematic with both variations on one side and of different sizes: the valley on the other side of 0 can be many times steeper than
    the known one. Descents took the known valley's length for their first step, jumped over 0 and lost the minimum that they started in."""

    @staticmethod
    def shape(doc, at_least=0.0, mu=None, counts=None):
        """The lowest -ln L of the template model: scipy from starts on both sides of every nuisance."""
        from core.stats import likelihood_limits as ll
        doc = {k: v for k, v in doc.items() if k != "cl"}
        model, rng = ll._ShapeModel(*ll._load_shape(doc, asymptotic=True)), random.Random(7)
        counts = model.n if counts is None else counts(model)
        size = 3.0 * math.sqrt(sum(model.b)) / sum(model.s)
        starts = [[size * rng.uniform(0.0, 1.0), *(side * rng.choice((0.1, 0.5, 1.0, 2.0)) for _ in range(model.k))]
                  for side in (1.0, -1.0) for _ in range(12)]
        if mu is None:
            return least(lambda z: model.nll(z[0], z[1:], counts, model.aux_obs()), starts, at_least)[0]
        return least(lambda z: model.nll(mu, z, counts, model.aux_obs()), [s[1:] for s in starts])[0]

    def test_a_significance(self):
        """13.390 (3.66 sigma) before; the reviewer's independent fit gives 1.9557."""
        from core.stats import likelihood_limits as ll
        doc = CARDS["steep_code1"]
        out = ll.shape_significance({k: v for k, v in doc.items() if k != "cl"}, 0, 1)
        self.assertAlmostEqual(out["q0_observed"], 2.0 * (self.shape(doc, mu=0.0) - self.shape(doc)), delta=1e-3)
        self.assertAlmostEqual(out["q0_observed"], 1.9557, delta=1e-3)

    def test_limits(self):
        """Observed 3.6255 and 12.391, median 3.634 and 4.076 before. Oracle: q at the limit is Phi^-1(cl)^2."""
        from core.stats import likelihood_limits as ll
        for key, observed, median in (("steep_one_bin", 9.0291, 9.0378), ("steep_limit", 9.8448, 13.8721), ("steep_median", None, 16.7291)):
            with self.subTest(key):
                doc = CARDS[key]
                try:
                    out = ll.shape_limit(doc, 0.95, 0, 1)
                except ll.LikelihoodError as refused:            # the versions before the search refuse one of the cards
                    self.fail(refused)
                self.assertEqual(out["status"], "ok", out["fit_diagnostics"])
                target = NORMAL.inv_cdf(doc["cl"])
                limit, expected = out["asymptotic_observed_upper_limit"], out["asymptotic_asimov_median_expected_limit"]
                self.assertAlmostEqual(math.sqrt(2.0 * (self.shape(doc, mu=limit) - self.shape(doc))), target, delta=3e-3)
                rise = self.shape(doc, mu=expected, counts=lambda m: m.b) - self.shape(doc, mu=0.0, counts=lambda m: m.b)
                self.assertAlmostEqual(math.sqrt(2.0 * rise), target, delta=3e-3)
                self.assertAlmostEqual(expected, median, delta=1e-3 * median)
                self.assertAlmostEqual(out["asymptotic_expected_limits"]["clsb"]["median"], expected, delta=1e-4 * expected)
                if observed is not None:
                    self.assertAlmostEqual(limit, observed, delta=1e-3 * observed)

    def test_a_template_fit(self):
        """mu -0.153, 1.03 above the minimum, before."""
        import syst_templates as st
        doc = CARDS["steep_shape"]
        fit = st.Run("fit", compare_on="observed", poi_lower=-50.0).fit(st.TemplateSet({k: v for k, v in doc.items() if k != "cl"}))
        self.assertAlmostEqual(fit["nll"], self.shape(doc, -50.0), delta=1e-4)
        self.assertAlmostEqual(fit["mu_hat"], 2.609, delta=2e-3)

    def test_a_kink_with_a_weak_slope_beside_a_smooth_one(self):
        """Refused with no_certificate, right in 0.93.0: a second nuisance on its kink, without a slope, was tested with the first one free,
        whose own kink then failed the test."""
        import syst_templates as st
        doc = CARDS["weak_kink"]
        fit = st.Run("fit", compare_on="observed", poi_lower=-50.0).fit(st.TemplateSet({k: v for k, v in doc.items() if k != "cl"}))
        self.assertTrue(fit["ok"], fit["reasons"])
        self.assertAlmostEqual(fit["nll"], self.shape(doc, -50.0), delta=1e-4)

    def test_two_different_medians_are_no_result(self):
        """asymptotic_asimov_median_expected_limit and clsb.median are one quantity: a difference is searched again, then it fails."""
        from core.stats import likelihood_limits as ll
        real, calls = ll._asymptotic_cls_results, []

        def shifted(wrong):
            def results(*args):
                out = real(*args)
                calls.append(1)
                if wrong(len(calls)):
                    out["asymptotic_expected_limits"]["clsb"]["median"] *= 1.01
                return out
            return results
        doc = CARDS["steep_one_bin"]
        with mock.patch.object(ll._ShapeModel, "searched", lambda self, limits, *_: limits()):
            for wrong, status in ((lambda _n: False, "ok"), (lambda n: n == 1, "ok"), (lambda _n: True, "failed")):
                calls.clear()
                with mock.patch.object(ll, "_asymptotic_cls_results", shifted(wrong)):
                    out = ll.shape_limit(doc, 0.95, 0, 1)
                self.assertEqual(out["status"], status)
        self.assertIn("median_expected_limits_disagree", out["fit_diagnostics"]["observed"]["reasons"])

    @staticmethod
    def ends(f, curvature, start, sides=(0,)):
        expand = iv.minima.Differences(f, [[curvature]], [0], [-2.0], sides)
        return [e[1][0] for e in iv.minima.search(expand, [[start]], [0], [None], [None]) if e[3]]

    def test_a_descent_stays_on_its_side_of_a_kink(self):
        """Minima at -2 (the known one, curvature 1) and at 0.1 (curvature 400), with a kink between them, and lower at -2."""
        def f(x):
            return 0.5 * (x[0] + 2.0) ** 2 if x[0] < 0.0 else 200.0 * (x[0] - 0.1) ** 2
        for start in (0.05, 0.5, 1.5, 3.0):
            self.assertAlmostEqual(self.ends(f, 1.0, start)[0], 0.1, places=4)
        self.assertAlmostEqual(self.ends(f, 1.0, -1.0)[0], -2.0, places=3)
        self.assertAlmostEqual(self.ends(f, 1.0, 0.5, ())[0], 0.1, places=4)     # the measured curvature alone is enough here

    def test_a_step_during_a_descent_does_not_cross_a_kink(self):
        """Far out the right valley is as flat as the known one, so that the measured curvature is right at the start and the step leads over 0."""
        def f(x):
            return 0.5 * (x[0] + 2.0) ** 2 - 1.0 if x[0] < 0.0 else 40.0 * (math.sqrt(1.0 + (x[0] - 0.4) ** 2) - 1.0)
        self.assertAlmostEqual(self.ends(f, 1.0, 6.0)[0], 0.4, places=3)
        self.assertLess(self.ends(f, 1.0, 6.0, ())[0], 0.0)              # negative control: the same descent without sides
        found = iv._Lowest(f, [0], [None], [None])
        self.assertTrue(found.attempt([-1.5]))
        ends = iv.other_minima(found, {0: (0.0, 1.0)})
        self.assertTrue([e for e in ends if abs(e[1][0] - 0.4) < 1e-3], ends)

    def test_a_descent_goes_on_beyond_a_kink_when_it_falls_there(self):
        """And from a start on the kink itself it takes the side that falls."""
        def f(x):
            return 0.5 * (x[0] + 2.0) ** 2 if x[0] < 0.0 else 2.0 + 30.0 * x[0]
        for start in (3.0, 0.0):
            self.assertAlmostEqual(self.ends(f, 1.0, start)[0], -2.0, places=3)

        def falls_to_both(x):
            return 0.5 * (x[0] + 2.0) ** 2 if x[0] < 0.0 else 2.0 + 0.5 * (x[0] - 1.0) ** 2 - 0.5
        self.assertAlmostEqual(self.ends(falls_to_both, 1.0, 0.0)[0], -2.0, places=3)

        def lowest_at_the_kink(x):
            return 5.0 * abs(x[0]) + 0.5 * x[0] ** 2
        for start in (3.0, 0.0, -2.0):
            self.assertAlmostEqual(self.ends(lowest_at_the_kink, 1.0, start)[0], 0.0, places=6)

    def test_the_curvature_where_a_descent_starts(self):
        """Oracle: the Hessian of a quadratic form with the correlation of the other side."""
        def f(x):
            c = 3.0 if x[1] < 0.0 else -6.0
            return 0.5 * (2.0 * x[0] ** 2 + 2.0 * c * x[0] * x[1] + 40.0 * x[1] ** 2)
        expand = iv.minima.Differences(f, [[2.0, 3.0], [3.0, 40.0]], [0, 1], [0.0, -1.0], (1,))
        for side, c in ((1.0, -6.0), (-1.0, 3.0)):
            expand.side = {1: side}
            x = [0.3, side]
            got = expand._local(x, f(x))
            for a, b, v in ((0, 0, 2.0), (0, 1, c), (1, 0, c), (1, 1, 40.0)):
                self.assertAlmostEqual(got[a][b], v, delta=1e-4)


@unittest.skipIf(optimize is None, "needs SciPy")
class ShapeFits(unittest.TestCase):
    def shape(self, key, mu=None):
        """(lowest -ln L of scipy from 30 starts, the saturated value, model) of a shape card."""
        from core.stats import likelihood_limits as ll
        model, rng = ll._ShapeModel(*ll._load_shape(CARDS[key], asymptotic=True)), random.Random(4)
        size = max((sum(model.n) - sum(model.b)) / sum(model.s), 0.3)
        starts = [[size * rng.uniform(0.0, 1.5), *(rng.gauss(0.0, 1.2) for _ in range(model.k))] for _ in range(30)]
        value, _ = least(lambda z: model.nll(z[0], z[1:], model.n, model.aux_obs()), starts, 0.0)
        return value, ll._nll_saturated(model, model.n, model.aux_obs())

    def test_a_fit_on_a_bound_is_searched_too(self):
        """The fit is accepted at mu = 0 without a curvature matrix, and the search was skipped: theta -1.143, 1.58 above the minimum."""
        import syst_templates as st
        doc = CARDS["on_a_bound"]
        ts = st.TemplateSet(doc)
        fit = st.Run("fit", compare_on="observed").fit(ts)
        counts = [b["n"] for b in doc["bins"]]
        rng = random.Random(3)
        value, _ = least(lambda z: ts.model.nll(z[0], z[1:], counts, [0.0]), [[rng.uniform(0, 1), rng.gauss(0, 1.5)] for _ in range(20)], 0.0)
        self.assertAlmostEqual(fit["nll"], value, delta=1e-4)
        self.assertAlmostEqual(next(iter(fit["theta"].values())), 0.970, delta=2e-3)

    def test_a_fit_beside_a_kink_does_not_leave_the_domain(self):
        """The repeated search from an end on a kink made trial steps to theta = -1111, where the yields are negative, and the guard of the
        positive yields failed a correct fit. Oracle: scipy; and no point that the fit itself visits has a negative yield."""
        import syst_templates as st
        doc = CARDS["steps_from_a_kink"]
        ts = st.TemplateSet(doc)
        out = st.Run("fit", compare_on="observed")
        fit = out.fit(ts)
        self.assertEqual([g.non_positive for g in out.guards], [0] * len(out.guards))
        self.assertTrue(out.guards and out.guards[0].evaluated)
        counts, rng = [b["n"] for b in doc["bins"]], random.Random(4)
        starts = [[rng.uniform(0, 1), rng.gauss(0, 1.5), rng.gauss(0, 1.5)] for _ in range(30)]
        value, _ = least(lambda z: ts.model.nll(z[0], z[1:], counts, [0.0] * ts.k), starts, 0.0)
        self.assertAlmostEqual(fit["nll"], value, delta=1e-4)

    def test_a_minimum_very_near_a_kink_is_accepted(self):
        """The minimum lies 0.0032 widths beside the kink of n1, less than a step of the certificate, and was refused (no_certificate).
        Oracle: scipy from 30 starts."""
        import syst_templates as st
        doc = CARDS["near_a_kink"]
        ts = st.TemplateSet(doc)
        fit = st.Run("fit", compare_on="observed", poi_lower=-50.0).fit(ts)
        self.assertTrue(fit["ok"], fit["reasons"])
        counts, rng = [b["n"] for b in doc["bins"]], random.Random(5)
        starts = [[rng.uniform(0, 3), *(rng.gauss(0, 1) for _ in range(ts.k))] for _ in range(30)]
        value, _ = least(lambda z: ts.model.nll(z[0], z[1:], counts, [0.0] * ts.k), starts, -50.0)
        self.assertAlmostEqual(fit["nll"], value, delta=1e-4)
        self.assertAlmostEqual(fit["theta"]["n1"], 0.0032, delta=1e-4)

    def test_a_descent_out_of_the_range_of_a_double_ends(self):
        """A descent went to a normalization of 1e-170: ZeroDivisionError, and no output at all. The limit is that of 0.93.0."""
        from core.stats import likelihood_limits as ll
        out = ll.shape_limit(CARDS["far_descent"], 0.95, 0, 1)
        self.assertEqual(out["status"], "ok", out["fit_diagnostics"])
        self.assertAlmostEqual(out["asymptotic_observed_cls_upper_limit"], 7.162088, delta=1e-4)
        far = iv.minima._distance([1e200, 0.0], [0.0, 0.0], [0, 1], [[1.0, 0.0]])
        self.assertEqual(far, math.inf)

    def test_a_descent_of_a_card_out_of_the_range_of_a_double_ends(self):
        """cls ended with "intermediate overflow in fsum". Oracle: sqrt(q) of the second likelihood at the median limit is Phi^-1(cl_s)."""
        doc = CARDS["far_card"]
        code, out = run("cls", doc, "--cl", "0.9")
        self.assertEqual(code, 0)
        second, at = Second(doc), list(out["detail"]["asimov_at"])
        asimov = second.on(second.counts(at), {n: at[second.names.index(n)] for n in second.width})
        self.assertAlmostEqual(math.sqrt(2.0 * asimov.lowest(out["expected"]["median"], [at])), NORMAL.inv_cdf(0.95), delta=3e-3)

    def test_goodness_of_fit_on_kinks_and_beside_them(self):
        """12.347 and 3.8157 before: the lower end of the search lay on a kink, where no fit was certified, and the second minimum lay on
        the other side of a kink, 0.05 widths away."""
        from core.stats import likelihood_limits as ll
        for key, expected in (("uncertified_end", 10.6691), ("beside_a_kink", 3.81337)):
            with self.subTest(key):
                value, saturated = self.shape(key)
                out = ll.shape_gof(CARDS[key], 0, 1)
                self.assertEqual(out["status"], "ok")
                self.assertAlmostEqual(out["statistic"], 2.0 * (value - saturated), delta=1e-4)
                self.assertAlmostEqual(out["statistic"], expected, delta=1e-4)

    def test_a_search_that_cannot_start_is_reported(self):
        from core.stats import likelihood_limits as ll
        with mock.patch.object(iv.minima.Differences, "__call__", lambda self, x: (math.inf, None, None)):
            out = ll.shape_gof(CARDS["beside_a_kink"], 0, 1)
        self.assertTrue(any(w.startswith("several-minima-not-searched") for w in out["warnings"]), out.get("warnings"))
        self.assertFalse(any("not-searched" in w for w in ll.shape_gof(CARDS["beside_a_kink"], 0, 1).get("warnings", [])))

    def test_a_shape_fit_above_a_point_of_the_search_is_refused(self):
        """Negative control: a fit that ends above a point which the search has seen is not printed as good."""
        from core.stats import likelihood_limits as ll
        real = ll._ShapeModel._others

        def lower(model, f, r, *args):
            starts = real(model, f, r, *args)
            model.lowest_end = r.fval - 1.0
            return starts
        with mock.patch.object(ll._ShapeModel, "_others", lower):
            out = ll.shape_gof(CARDS["uncertified_end"], 0, 1)
        self.assertEqual(out["status"], "failed")
        self.assertIn("refused_start_is_lower", out["fit_diagnostics"]["observed"]["reasons"])

    def test_a_kink_without_a_slope_is_decided_from_its_sides(self):
        """f = x^2 for x > 0 and 9 x^2 for x < 0 in each of two parameters: the minimum at 0 has no curvature. Moved by a term that lets it
        fall on one side, it is none."""
        def f(x):
            return sum(v * v * (1.0 if v > 0 else 9.0) for v in x[:2]) + (x[2] - 1.0) ** 2
        got = iv.at_kinks(f, [1e-3, -1e-3, 1.0], [0, 1], [0, 1, 2], [None] * 3, [None] * 3)
        self.assertIsNotNone(got)
        self.assertEqual(got.at_bound, {0: "kink", 1: "kink"})
        self.assertLess(max(abs(a - b) for a, b in zip(got.x, (0.0, 0.0, 1.0))), 1e-5)
        lower = iv.at_kinks(lambda x: f(x) - 4.0 * max(x[0], 0.0) * max(x[1], 0.0) * math.exp(-x[0] ** 2), [1e-3, 1e-3, 1.0], [0, 1], [0, 1, 2], [None] * 3, [None] * 3)
        self.assertIsNone(lower)

    def test_template_fit_on_a_kink_gives_the_value(self):
        import syst_templates as st
        doc = {"bins": [{"n": 100, "b": 100.0, "s": 4.0}, {"n": 100, "b": 100.0, "s": 8.0}, {"n": 100, "b": 100.0, "s": 4.0}],
               "nuisances": [{"name": "x", "kind": "background_shape", "interpolation": "code0", "up": [110.0, 100.0, 100.0], "down": [100.0, 100.0, 95.0]}]}
        out = st.Run("fit", compare_on="observed", poi_lower=-50.0).fit(st.TemplateSet(doc))
        self.assertTrue(out["ok"], out)
        self.assertAlmostEqual(out["mu_hat"], 0.0, delta=1e-5)


@unittest.skipIf(optimize is None, "needs SciPy")
class ToysContoursOscillations(unittest.TestCase):
    def test_toys_look_for_minima_that_the_data_do_not_show(self):
        """Oracle: the second likelihood on a generated data set. From the starts of the data alone t was 2.9882."""
        problem = iv.Problem(ms.from_document(CARDS["toy"]))
        problem.fit(None)
        self.assertEqual(problem.several, {})
        for block in CARDS["toy_sets"]:
            dataset, mu = {k: block[k] for k in ("observed", "aux")}, block["mu"]
            second = Second(CARDS["toy"])
            toy = second.on(list(block["observed"]), dict(zip(second.width, block["aux"])))
            got = problem.fit(dataset, mu), problem.fit(dataset)
            t = 2.0 * (toy.lowest(mu, [got[0].x]) - toy.lowest(None, [got[1].x]))
            self.assertAlmostEqual(iv._stat_on(problem, dataset, mu, "two-sided"), t, delta=2e-3)
            self.assertAlmostEqual(t, 2.9058, delta=2e-3)

    def test_a_minimum_that_two_parameters_reach_together(self):
        """The first fit ends at mu = 0. A lower minimum lies at mu = 0.2 with n0 displaced; a start with n0 displaced alone lies so high
        that n0 went back before mu could follow, and the best fit was 0.183 too high. Oracle: the second likelihood from a grid of starts."""
        problem = iv.Problem(ms.from_document(CARDS["two_move_together"]))
        block = CARDS["two_move_together_set"]
        problem.fit(None)
        toy = Second(CARDS["two_move_together"])
        toy = toy.on(list(block["observed"]), dict(zip(toy.width, block["aux"])))
        starts = [[mu, n0, 0.5] for mu in (0.0, 0.1, 0.2, 0.3) for n0 in (-1.0, 0.0, 0.5, 1.0)]
        got = problem.fit(block)
        self.assertAlmostEqual(got.x[0], 0.20442, delta=1e-4)
        at = toy(got.x)
        self.assertAlmostEqual(at, toy.lowest(None, starts), delta=1e-4)

    def test_a_contour_follows_the_lowest_minimum(self):
        """Oracle: scipy from 12 starts at four points of the contour. The kinds of the templates give two minima."""
        from core.stats import likelihood_limits as ll
        base = CARDS["equation_shape"]
        scale = min(1.0, 300.0 / sum(b["n"] for b in base["bins"]))
        doc = {"bins": [{"n": round(b["n"] * scale), "b": b["b"] * scale, "s1": b["s"] * scale, "s2": 0.1 * b["b"] * scale * (1 + i % 2)}
                        for i, b in enumerate(base["bins"])],
               "nuisances": [{**d, **({k: [v * scale for v in d[k]] for k in ("up", "down")} if "up" in d else {})} for d in base["nuisances"]
                             if d["kind"] != "signal_shape"]}
        out = ll.profile_contour(doc, (0.6827,), 8)
        self.assertEqual(out["status"], "ok")
        self.assertTrue(any(w.startswith("several-minima") for w in out["warnings"]))
        model, rng = ll._TwoPoiModel(*ll._load_two_poi(doc)), random.Random(1)
        starts = [[rng.gauss(0, 1.3) for _ in range(model.k)] for _ in range(12)]
        hat = [out["best_fit"]["mu1"], out["best_fit"]["mu2"]]

        def f(m1, m2, th):
            return model.nll(m1, m2, th, model.n, model.m1.aux_obs())
        base_value, _ = least(lambda z: f(z[0], z[1], z[2:]), [[*hat, *s] for s in starts])
        entry = out["contours"]["0.6827"]
        for a, b in entry["points"][::2]:
            value, _ = least(lambda z, a=a, b=b: f(a, b, z), starts)
            self.assertAlmostEqual(2.0 * (value - base_value), entry["q_level"], delta=5e-3)

    def test_fast_oscillations(self):
        """Oracle: a grid with 40 points per oscillation, refined. The scan was cut at 200 points: 3.042 instead of 3.762."""
        import oscillation_stats as osc
        exp = osc.parse_experiment(CARDS["fast_oscillation"])
        problem = osc.OscProblem(osc.build_model(exp), exp)
        fit = problem.fit(None)
        self.assertAlmostEqual(fit.x[exp.names.index("dm2")], 3.7618, delta=1e-3)
        self.assertFalse(any("coarse" in w for w in problem.minima_warnings()))
        with mock.patch.object(osc, "SPLITTING_POINTS", 20):
            cut = osc.OscProblem(osc.build_model(exp), exp)
            cut.fit(None)
        self.assertTrue(any(w.startswith("splitting-scan-coarse") for w in cut.minima_warnings()))

    def test_the_gaussian_tail_does_not_end_at_zero(self):
        """Oracle: erfc."""
        import oscillation_stats as osc
        for z in (1.0, 8.0, 12.0, 30.0):
            t0 = 25.0
            got = osc.gaussian_tail(-t0 + 2.0 * math.sqrt(t0) * z, t0, True, -1.0)
            self.assertAlmostEqual(got / (0.5 * math.erfc(z / math.sqrt(2.0))), 1.0, delta=1e-9)

    def test_a_singular_curvature_ends_a_descent(self):
        """A division by zero before."""
        expand = iv.minima.Differences(lambda x: 0.0, [[1.0, 0.0], [0.0, 1.0]], [0, 1])
        expand([0.0, 0.0])
        expand.h = [[1.0, 0.0], [0.0, 0.0]]
        self.assertIsNone(expand([0.0, 0.0])[1])


if __name__ == "__main__":
    unittest.main()
