"""efficiency_correction_factors.py. Oracles: variances by hand; a direct minimization of the full binomial likelihood;
Clopper-Pearson limits; the factors, covariance and fit repeated from the output file alone; toys with known factors for the
coverage (thresholds and seeds registered before the code was added; full counts with HEP_SLOW_TESTS=1). All inputs are
SYNTHETIC."""
import contextlib
import copy
import importlib.util
import io
import json
import math
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
from scipy import optimize, stats

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-detector" / "scripts" / "efficiency_correction_factors.py"
EXAMPLE = PLUGIN / "skills" / "hep-detector" / "assets" / "efficiency-correction-factors.example.json"
SLOW = os.environ.get("HEP_SLOW_TESTS") == "1"

spec = importlib.util.spec_from_file_location("efficiency_correction_factors", SCRIPT)
factors = importlib.util.module_from_spec(spec)
spec.loader.exec_module(factors)
EDGES = [1.0, 2.0, 5.0, 10.0, 20.0, 50.0]
BASE = {"variable": {"name": "rigidity", "unit": "GV"}, "edges": EDGES, "mode": "binned",
        "data": {"pass": [170, 360, 460, 285, 95], "total": [200, 400, 500, 300, 100]},
        "mc": {"pass": [1760, 3680, 4700, 2880, 970], "total": [2000, 4000, 5000, 3000, 1000]}}
MODEL = {**BASE, "mode": "model", "model": "log-linear"}


def edited(doc, **changes):
    doc = copy.deepcopy(doc)
    doc.update(changes)
    return {k: v for k, v in doc.items() if v is not None}


JUNK = (None, True, "a", [], {}, ["constant"], {"a": 1}, -1, 0, 10 ** 400, float("nan"), [[1]])


def places(doc, path=()):
    """every position in a JSON document, one representative per list"""
    out = [path] if path else []
    items = doc.items() if isinstance(doc, dict) else list(enumerate(doc))[:1] if isinstance(doc, list) else ()
    return out + [p for key, value in items for p in places(value, (*path, key))]


def replaced(doc, path, value):
    doc = copy.deepcopy(doc)
    here = doc
    for key in path[:-1]:
        here = here[key]
    here[path[-1]] = value
    return doc


def cli(doc, *extra):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "input.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
        text = io.StringIO()
        with contextlib.redirect_stdout(text):
            code = factors.main(["--input", str(path), *extra])
    return code, json.loads(text.getvalue())


def result(doc):
    return factors.correction_factors(doc)[0]


class Correction(unittest.TestCase):
    def ends(self, code, text, doc):
        found, out = cli(doc)
        self.assertEqual((found, out["status"]), (code, {1: "refused", 2: "rejected"}[code]), text)
        self.assertIn(text, out["error"])
        self.assertNotIn("covariance", out)


class Binned(Correction):
    def test_equal_inputs(self):
        same = edited(BASE, mc=BASE["data"])
        weighted = edited(BASE, mc={"pass_weights": [[0.5] * k for k in BASE["data"]["pass"]],
                                    "fail_weights": [[0.5] * (n - k) for k, n in zip(*BASE["data"].values())]})

        def check():
            for doc in (same, weighted, {**same, "mode": "model", "model": "constant"}):
                for row in result(doc)["bins"]:
                    self.assertAlmostEqual(row["factor"], 1, places=9)
        check()
        original = factors.read_mc
        with mock.patch.object(factors, "read_mc", lambda doc, size: {**original(doc, size), "eff": original(doc, size)["eff"] * 0.99}):
            with self.assertRaises(AssertionError):
                check()

    def test_variance_by_hand(self):
        row = result(BASE)["bins"][0]
        d, m = 170 / 200, 1760 / 2000
        self.assertAlmostEqual(row["factor"], d / m, places=14)
        relative = (1 - d) / 170 + (1 - m) / 1760
        self.assertAlmostEqual(row["variance"], (d / m) ** 2 * relative, places=14)
        self.assertAlmostEqual(row["data"]["efficiency_variance"], d * (1 - d) / 200, places=14)

    def test_weighted_variance_by_hand(self):
        """weights 1, 2, 3 pass and 4 fails: W = 10, eff = 0.6, variance (0.4^2 14 + 0.6^2 16)/10^2, more than 0.6 0.4 30/10^2"""
        doc = edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]}, mc={"pass_weights": [[1, 2, 3]], "fail_weights": [[4]]})
        sums = edited(doc, mc={"pass_sumw": [6], "pass_sumw2": [14], "total_sumw": [10], "total_sumw2": [30], "all_weights_positive": True})
        variance = (0.16 * 14 + 0.36 * 16) / 10 ** 2
        for d in (doc, sums):
            row = result(d)["bins"][0]
            self.assertAlmostEqual(row["mc"]["efficiency"], 0.6, places=14)
            self.assertAlmostEqual(row["mc"]["efficiency_variance"], variance, places=14)
            self.assertAlmostEqual(row["variance"], (0.8 * 0.2 / 100 + (0.8 / 0.6) ** 2 * variance) / 0.36, places=14)
        # broad weights of the passing events only: W = 12.5, eff = 0.8, and the squared weights of all events give more
        broad = edited(doc, mc={"pass_weights": [[6, 2, 2]], "fail_weights": [[0.5] * 5]})
        row = result(broad)["bins"][0]
        self.assertAlmostEqual(row["mc"]["efficiency_variance"], 0.8 * 0.2 * (36 + 8 + 1.25) / 12.5 ** 2, places=14)
        self.assertGreater(row["mc"]["efficiency_variance"], (0.04 * 44 + 0.64 * 1.25) / 12.5 ** 2)
        self.assertEqual(row["mc"]["variance_form"], "all weights together")
        # general first-order propagation of A/B with Cov(A, B) = S_pass
        a, b, sa, sb = 6, 10, 14, 30
        self.assertAlmostEqual(variance, sa / b ** 2 + a * a * sb / b ** 4 - 2 * a * sa / b ** 3, places=14)

    def test_which_weighted_variance(self):
        """passing events of weight 3, failing ones of weight 1: 200 of each are enough for the first-order form, 199 are not"""
        for passing, failing, form in ((400, 200, "first order"), (400, 199, "all weights together"), (400, 0, "surrogate"),
                                       (200, 400, "first order"), (199, 400, "all weights together")):
            with self.subTest(passing=passing, failing=failing):
                out, warnings = factors.correction_factors({**edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]}),
                                                            "mc": {"pass_weights": [[3.0] * passing], "fail_weights": [[1.0] * failing]}})
                w, row = 3 * passing + failing, out["bins"][0]["mc"]
                e = 3 * passing / w
                self.assertEqual(row["variance_form"], form)
                first, together = ((1 - e) ** 2 * 9 * passing + e * e * failing) / w ** 2, e * (1 - e) * (9 * passing + failing) / w ** 2
                if failing:
                    self.assertAlmostEqual(row["efficiency_variance"], first if form == "first order" else together, places=15)
                self.assertEqual(any("times the first-order one" in text for text in warnings), form == "all weights together" and together > 2 * first)
                self.assertEqual(any("missing by chance" in text for text in warnings), form == "first order" and together > 1.5 * first)
                self.assertEqual(any("missing by chance" in text for text in warnings), (passing, failing) == (400, 200))
        few = {**edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]}), "mc": {"pass_weights": [[1.1] * 90], "fail_weights": [[1.0] * 10]}}
        self.assertFalse(any("times the first-order one" in text for text in factors.correction_factors(few)[1]))  # nearly equal variances
        self.assertNotIn("variance_form", result(BASE)["bins"][0]["mc"])

    def test_sums_in_single_precision(self):
        rng = np.random.default_rng(6)
        for k in range(300):
            width, failing = 0.5 + k % 5 / 4, k % 3  # with none and one the relations hold only up to rounding
            passing = [rng.lognormal(0, width, int(10 ** rng.uniform(0, 5))) for _ in range(5)]
            fails = [rng.lognormal(0, width, failing) for _ in range(5)]
            sums = {"pass_sumw": [p.sum() for p in passing], "pass_sumw2": [(p * p).sum() for p in passing],
                    "total_sumw": [p.sum() + f.sum() for p, f in zip(passing, fails)], "total_sumw2": [(p * p).sum() + (f * f).sum() for p, f in zip(passing, fails)]}
            bins = result({**BASE, "mc": {**{key: np.array(v, np.float32).tolist() for key, v in sums.items()}, "all_weights_positive": True}})["bins"]
            for i, row in enumerate(bins):
                self.assertTrue(row["mc"]["efficiency_variance"] > 0)
                self.assertAlmostEqual(row["mc"]["efficiency"], sums["pass_sumw"][i] / sums["total_sumw"][i], delta=3e-7)
        one = edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]})
        # single precision: the squared weight 1e-4 of one failing event is lost in the sum 1e4 of all, its weight 0.01 is not
        lost = result({**one, "mc": {"pass_sumw": [1e4], "pass_sumw2": [1e4], "total_sumw": [1e4 + 0.01], "total_sumw2": [1e4], "all_weights_positive": True}})["bins"][0]["mc"]
        self.assertAlmostEqual(lost["efficiency"], 1e4 / (1e4 + 0.01), places=14)
        self.assertAlmostEqual(lost["efficiency_variance"] / (1e4 * 0.01 * 1e4 / (1e4 + 0.01) ** 4), 1, places=8)
        # a difference as small as the rounding of both sums: every event passes
        for changes in ({"total_sumw": [1e4 + 1e-4]}, {"total_sumw2": [1e4 + 1e-4]}):
            mc = {"pass_sumw": [1e4], "pass_sumw2": [1e4], "total_sumw": [1e4], "total_sumw2": [1e4], "all_weights_positive": True, **changes}
            found = result({**one, "mc": mc})["bins"][0]
            row = found["mc"]
            self.assertEqual(found["flags"], ["mc: every event passes; surrogate variance"])
            self.assertEqual((row["efficiency"], row["variance_form"]), (1, "surrogate"))
            self.assertGreater(row["efficiency_variance"], 1e-9)
        printed = {"pass_sumw": [900.0], "pass_sumw2": [900.0], "total_sumw": [901.0], "total_sumw2": [901.1], "all_weights_positive": True}
        self.ends(2, "in full precision", {**edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]}), "mc": printed})

    def test_edge_bins_have_no_zero_variance(self):
        doc = edited(BASE, data={"pass": [0, 400, 460, 285, 95], "total": BASE["data"]["total"]}, mc={"pass": [1760, 3680, 5000, 0, 970], "total": BASE["mc"]["total"]})
        rows = result(doc)["bins"]
        self.assertEqual(rows[0]["factor"], 0)
        self.assertAlmostEqual(rows[0]["data"]["efficiency_variance"], ((1 - ((1 - 0.6827) / 2) ** (1 / 200)) / 2 / stats.norm.isf((1 - 0.6827) / 2)) ** 2, places=12)
        self.assertAlmostEqual(rows[1]["data"]["efficiency_variance"], ((1 - ((1 - 0.6827) / 2) ** (1 / 400)) / 2 / stats.norm.isf((1 - 0.6827) / 2)) ** 2, places=12)
        self.assertGreater(rows[2]["mc"]["efficiency_variance"], 0)
        self.assertTrue(all("surrogate" in rows[i]["flags"][0] for i in range(3)))
        self.assertEqual((rows[3]["factor"], rows[3]["variance"], rows[3]["flags"]), (None, None, ["MC efficiency zero: factor undefined"]))
        self.assertEqual(rows[4]["flags"], [])
        at_95 = result({**doc, "confidence_level": 0.95})["bins"][0]["data"]["efficiency_variance"]
        self.assertAlmostEqual(at_95 / ((1 - 0.025 ** (1 / 200)) / 2 / stats.norm.isf(0.025)) ** 2, 1, places=9)
        full = edited(BASE, edges=[0, 1], data={"pass": [80], "total": [100]}, mc={"pass_weights": [[2.0, 2.0, 2.0]], "fail_weights": [[]]})
        lost = (1 - ((1 - 0.6827) / 2) ** (1 / 3)) / 2 / stats.norm.isf((1 - 0.6827) / 2)
        self.assertAlmostEqual(result(full)["bins"][0]["mc"]["efficiency_variance"], lost ** 2, places=12)  # three effective events

    def test_bins_without_a_factor_leave_the_covariance(self):
        doc = edited(BASE, data={"pass": [170, 0, 460, 285, 95], "total": [200, 0, 500, 300, 100]}, evaluate_at=[3.0, 6.0])
        for d in (doc, {**doc, "mode": "model", "model": "constant"}):
            out, warnings = factors.correction_factors(d)
            self.assertEqual(out["covariance"]["bins"].tolist(), [0, 2, 3, 4])
            self.assertEqual(np.shape(out["covariance"]["matrix"]), (4, 4))
            self.assertEqual((out["bins"][1]["factor"], out["bins"][1]["flags"]), (None, ["no data events"]))
            self.assertTrue(any("no factor in bins [1]" in w for w in warnings))
        self.assertEqual(result(doc)["outside_range"].tolist(), [3.0])
        first = {**MODEL, "data": {"pass": [0, 360, 460, 285, 95], "total": [0, 400, 500, 300, 100]}, "evaluate_at": [1.5, 3.0],
                 "systematics": [{"name": "bias", "sigma": [0.1, 0.2, 0.3, 0.4, 0.5], "correlation": "full"}]}
        out = result(first)
        self.assertEqual((out["fit"]["fitted_range"], out["outside_range"].tolist()), ([2.0, 50.0], [1.5]))
        np.testing.assert_allclose(np.diag(out["covariance"]["components"]["bias"]), np.square([0.2, 0.3, 0.4, 0.5]))


class Model(Correction):
    def test_equals_a_direct_minimization(self):
        k, n, m, big_m = (np.array(v, float) for v in (*MODEL["data"].values(), *MODEL["mc"].values()))
        for model in factors.MODELS:
            out = result({**MODEL, "model": model})
            design = factors.basis(model, out["x"], out["fit"]["x_reference"] or 1.0)
            size = design.shape[1]

            def minus_log(q):
                e = q[size:]
                p = design @ q[:size] * e
                if min(p.min(), e.min()) <= 0 or max(p.max(), e.max()) >= 1:
                    return 1e9
                return -(k * np.log(p) + (n - k) * np.log1p(-p) + m * np.log(e) + (big_m - m) * np.log1p(-e)).sum()
            start = np.concatenate([out["fit"]["parameters"] + 0.3 * np.sqrt(np.diag(out["fit"]["covariance"])), m / big_m - 0.004])
            best = optimize.minimize(minus_log, start, method="BFGS", options={"gtol": 1e-6})
            with self.subTest(model=model):
                np.testing.assert_allclose(out["fit"]["parameters"], best.x[:size], atol=2e-5)
                np.testing.assert_allclose(np.sqrt(np.diag(out["fit"]["covariance"])), np.sqrt(np.diag(self.curvature(minus_log, best.x)))[:size], rtol=0.05)

    @staticmethod
    def curvature(f, x):
        step, unit = 1e-4, np.eye(len(x)) * 1e-4
        return np.linalg.inv([[(f(x + a + b) - f(x + a - b) - f(x - a + b) + f(x - a - b)) / 4 / step ** 2 for b in unit] for a in unit])

    def test_every_data_event_passes_in_a_bin(self):
        """the efficiency in data is at its limit 1 there; oracle: likelihood maximized over the MC efficiencies for each factor"""
        k, n, m, big_m = (np.array(v, float) for v in ([200, 388, 485, 291], [200, 400, 500, 300], [1862, 3600, 4500, 2700], [2000, 4000, 5000, 3000]))

        def minus_log(factor):
            total = 0.0
            for a, b, c, d in zip(k, n, m, big_m):
                def bin_value(e):
                    p = min(factor * e, 1 - 1e-15)
                    return -(a * math.log(p) + (b - a) * math.log1p(-p) + c * math.log(e) + (d - c) * math.log1p(-e))
                total += optimize.minimize_scalar(bin_value, bounds=(0.5, min(1, 1 / factor) - 1e-12), method="bounded", options={"xatol": 1e-11}).fun
            return total
        best = optimize.minimize_scalar(minus_log, bounds=(1.0, 1.15), method="bounded", options={"xatol": 1e-9}).x
        out, warnings = factors.correction_factors({**MODEL, "model": "constant", "edges": EDGES[:5], "data": {"pass": k.tolist(), "total": n.tolist()},
                                                    "mc": {"pass": m.tolist(), "total": big_m.tolist()}})
        self.assertGreater(best * m[0] / big_m[0], 1)  # the limit matters in the first bin
        self.assertAlmostEqual(out["fit"]["parameters"][0], best, places=6)
        self.assertTrue(any("fewer than 5 expected" in w for w in warnings))
        many = {"data": {key: [10 * v for v in values] for key, values in MODEL["data"].items()}}
        self.assertFalse(any("fewer than 5 expected" in w for w in factors.correction_factors({**MODEL, **many})[1]))

    def test_constant_is_fully_correlated(self):
        out, warnings = factors.correction_factors({**MODEL, "model": "constant"})
        matrix = out["covariance"]["matrix"]
        np.testing.assert_allclose(matrix, matrix[0, 0], rtol=1e-12)
        self.assertEqual(np.linalg.matrix_rank(matrix), 1)
        self.assertEqual(out["covariance"]["validation"], "warn")
        self.assertTrue(any("rank" in w for w in warnings))

    def test_goodness_of_fit(self):
        out = result({**MODEL, "model": "constant"})["fit"]["goodness_of_fit"]
        self.assertEqual(out["degrees_of_freedom"], 4)
        self.assertAlmostEqual(out["p_value"], float(stats.chi2.sf(out["value"], 4)), places=12)
        bad, warnings = factors.correction_factors({**MODEL, "model": "constant", "data": {"pass": [100, 360, 460, 285, 95], "total": MODEL["data"]["total"]}})
        self.assertLess(bad["fit"]["goodness_of_fit"]["p_value"], 1e-6)
        self.assertTrue(any("does not describe" in w for w in warnings))

    def test_unweighted_events_as_weights(self):
        """equal weights give the fit of the counts"""
        k, n = MODEL["mc"].values()
        weights = {"pass_weights": [[3.0] * v for v in k], "fail_weights": [[3.0] * (t - v) for v, t in zip(k, n)]}
        a, b = result(MODEL)["fit"], result({**MODEL, "mc": weights})["fit"]
        np.testing.assert_allclose(a["parameters"], b["parameters"], rtol=1e-8)
        np.testing.assert_allclose(a["covariance"], b["covariance"], rtol=1e-6)

    def toys(self, seed, toys, case, level):
        model, truth, eff, n, big_m = case
        rng, inside, small = np.random.default_rng(seed), 0, 0
        x = np.sqrt(np.multiply(EDGES[1:], EDGES[:-1]))
        factor = truth[0] + (truth[1] * np.log(x) if len(truth) > 1 else 0)
        for _ in range(toys):
            doc = {**BASE, "mode": "model", "model": model, "confidence_level": level, "data": {"pass": rng.binomial(n, eff * factor, 5).tolist(), "total": [n] * 5},
                   "mc": {"pass": rng.binomial(big_m, eff, 5).tolist(), "total": [big_m] * 5}}
            fit = result(doc)["fit"]
            lo, hi = fit["parameter_intervals"]["intervals"][-1]
            inside += lo <= truth[-1] <= hi
            small += fit["goodness_of_fit"]["p_value"] < 0.05
        return inside / toys, small / toys

    def test_coverage(self):
        toys, tolerance, limit = (4000, 0.025, 0.065) if SLOW else (400, 0.07, 0.09)
        cases = [("constant", (0.98,), 0.9, 500, 2000), ("constant", (0.98,), 0.98, 1000, 4000), ("log-linear", (0.95, 0.01), 0.9, 500, 2000),
                 ("log-linear", (0.95, 0.01), 0.97, 2000, 2000)]
        for k, (case, level) in enumerate((c, cl) for c in cases for cl in (0.6827, 0.95)):
            with self.subTest(case=case, level=level):
                inside, small = self.toys([20261501, k], toys, case, level)
                self.assertLessEqual(abs(inside - level), tolerance)
                self.assertLessEqual(small, limit)
        original = factors.fit
        with mock.patch.object(factors, "fit", lambda design, k, n, m, big_m: {
                **original(design, k, n, m, big_m), "covariance": original(design, k, n, m * 1e3, big_m * 1e3)["covariance"]}):  # MC statistics forgotten
            self.assertLess(self.toys([1], 400, ("constant", (0.98,), 0.9, 500, 500), 0.6827)[0], 0.6127)


    def weighted_toys(self, seed, toys, efficiency, events, widths, ratio=1.0, model="constant", rare=None):
        """fractions of experiments: intervals at 95 % and 68.27 % that contain the truth, misses at 95 % without a mark, model rejected at 5 %, warned

        widths: of the log-normal weights of passing and failing events; ratio: mean weight of failing events over that of passing ones; rare
        (fraction, weight): weight 1 and a few heavy ones instead. The last fraction counts the notice on the assumption about the weights"""
        rng, count = np.random.default_rng(seed), np.zeros(6)
        chance = efficiency * ratio / (1 - efficiency + efficiency * ratio)  # so that the weighted efficiency is the declared one
        for _ in range(toys):
            passing = rng.random((5, events)) < chance
            if rare:
                w = np.where(rng.random((5, events)) < rare[0], float(rare[1]), 1.0)
            else:
                width = np.where(passing, *widths)
                w = np.exp(rng.normal(0, 1, (5, events)) * width - width ** 2 / 2) * np.where(passing, 1, ratio)
            sums = {"pass_sumw": (w * passing).sum(1), "pass_sumw2": (w * w * passing).sum(1), "total_sumw": w.sum(1), "total_sumw2": (w * w).sum(1)}
            out, warnings = factors.correction_factors({**MODEL, "model": model, "data": {"pass": rng.binomial(50000, efficiency, 5).tolist(), "total": [50000] * 5},
                                                        "mc": {**{key: v.tolist() for key, v in sums.items()}, "all_weights_positive": True}})
            fit = out["fit"]
            distance = abs(fit["parameters"][-1] - (model == "constant")) / math.sqrt(fit["covariance"][-1, -1])
            wide = distance <= stats.norm.isf(0.025)
            count += (wide, distance <= stats.norm.isf(0.3173 / 2), not wide and not fit["parameter_intervals"]["approximate"],
                      fit["goodness_of_fit"]["p_value"] < 0.05, any("times the first-order one" in text for text in warnings),
                      any("missing by chance" in text for text in warnings))
        return count / toys

    def test_coverage_with_broad_weights(self):
        toys, at_95, at_68, missed = (2000, 0.925, 0.638, 0.075) if SLOW else (300, 0.90, 0.58, 0.10)
        independent = [(e, m, s) for e in (0.98, 0.9, 0.6) for m in (1000, 4000) for s in (0.5, 1.0, 1.5)] if SLOW else [(0.98, 1000, 1.0), (0.9, 1000, 1.5)]
        for k, case in enumerate(independent):
            with self.subTest(case=case):
                inside, narrow, *_ = self.weighted_toys([20261502, k], toys, case[0], case[1], (case[2], case[2]))
                self.assertGreaterEqual(inside, at_95)
                self.assertGreaterEqual(narrow, at_68)
        for k, (e, m, ratio) in enumerate([(e, m, r) for e in (0.98, 0.6) for m in (1000, 4000) for r in (3.0, 6.0)] if SLOW else [(0.98, 1000, 3.0)]):
            with self.subTest(efficiency=e, events=m, ratio=ratio):
                self.assertLessEqual(self.weighted_toys([20261502, 100 + k], toys, e, m, (1.0, 1.0), ratio)[2], missed)
        with mock.patch.object(factors, "NUMEROUS", 0.0):  # first-order variance at any number of events
            self.assertLess(self.weighted_toys([2], 300, 0.98, 1000, (1.0, 1.0))[0], 0.88)

    def test_rare_heavy_weights_are_marked(self):
        """intervals can be too short with more than 200 effective events; what counts here is that they say so"""
        same = (1.0, 1.0)
        cases = [(0.9, 20000, same, 1.0, "constant", (0.001, 100)), (0.9, 20000, same, 1.0, "constant", (0.001, 30)), (0.9, 60000, same, 1.0, "constant", (0.0003, 100)),
                 (0.95, 40000, same, 1.0, "constant", (0.001, 100)), (0.9, 40000, (1.5, 1.5))]
        for k, case in enumerate(cases if SLOW else cases[:1]):
            with self.subTest(case=case):
                toys = 300 if not SLOW else 1000 if case[1] >= 40000 else 2000
                self.assertLessEqual(self.weighted_toys([20261504, k], toys, *case)[2], 0.045)
        for k, width in enumerate((0.5, 1.0) if SLOW else ()):
            with self.subTest(width=width):
                self.assertLessEqual(self.weighted_toys([20261504, 100 + k], 2000, 0.9, 20000, (width, width))[5], 0.01)
        with mock.patch.object(factors, "ASSUMED_RATIO", 1e9):  # no notice
            self.assertGreater(self.weighted_toys([4], 300, *cases[0])[2], 0.045)

    def test_coverage_with_larger_passing_weights(self):
        toys, at_95, at_68, rejected = (2000, (0.925, 0.975), (0.638, 0.728), (0.03, 0.075)) if SLOW else (300, (0.91, 0.985), (0.60, 0.77), (0.015, 0.10))
        near, one = (0.2, 0.2), (1.0, 0.01)
        enough = [(0.9, 4000, near, 1 / 3), (0.9, 20000, near, 1 / 3), (0.7, 4000, near, 0.1), (0.7, 20000, near, 0.1), (0.95, 8000, one), (0.95, 20000, one),
                  (0.9, 4000, near, 1 / 3, "log-linear"), (0.9, 20000, (1.0, 1.0), 1.0, "log-linear")]
        for k, case in enumerate(enough if SLOW else enough[:1]):
            with self.subTest(case=case):
                inside, narrow, _, bad, *_ = self.weighted_toys([20261503, k], toys, *case)
                for value, (low, high) in ((inside, at_95), (narrow, at_68), (bad, rejected)):
                    self.assertGreaterEqual(value, low)
                    self.assertLessEqual(value, high)
        if SLOW:
            for k, case in enumerate([(0.9, 500, near, 1 / 3), (0.7, 1000, near, 0.1), (0.95, 1000, one)]):
                with self.subTest(few=case):
                    inside, _, _, _, warned, _ = self.weighted_toys([20261503, 100 + k], toys, *case)
                    self.assertGreaterEqual(inside, 0.925)
                    self.assertGreaterEqual(warned, 0.5)
            inside, _, silent, *_ = self.weighted_toys([20261503, 200], toys, 0.9, 20000, (1.5, 1.5))
            self.assertGreaterEqual(inside, 0.885)
            self.assertLessEqual(silent, 0.075)
        with mock.patch.object(factors, "NUMEROUS", 1e9):  # the larger variance at any number of events
            inside, _, _, bad, *_ = self.weighted_toys([3], 300, *enough[0])
            self.assertGreater(inside, 0.985)
            self.assertLess(bad, 0.015)

class Range(Correction):
    def test_nothing_outside(self):
        def check():
            for doc in (BASE, MODEL, {**MODEL, "model": "constant"}):
                out = result({**doc, "evaluate_at": [0.999, 1.0, 3.3, 50.0, 50.001, 200.0]})
                self.assertEqual([e["x"] for e in out["evaluated"]], [1.0, 3.3, 50.0])
                self.assertEqual(list(out["outside_range"]), [0.999, 50.001, 200.0])
        check()
        source = SCRIPT.read_text(encoding="utf-8")
        guard = "inside = (wanted >= edges[used[0]]) & (wanted <= edges[used[-1] + 1])"
        self.assertEqual(source.count(guard), 1)
        free = importlib.util.module_from_spec(spec)
        exec(compile(source.replace(guard, "inside = np.ones(len(wanted), bool)"), str(SCRIPT), "exec"), free.__dict__)
        with mock.patch.object(factors, "correction_factors", free.correction_factors), self.assertRaises(AssertionError):
            check()

    def test_values(self):
        out, warnings = factors.correction_factors({**MODEL, "evaluate_at": [3.0, 70.0]})
        a, b = out["fit"]["parameters"]
        gradient = np.array([1, math.log(3.0 / out["fit"]["x_reference"])])
        self.assertAlmostEqual(out["evaluated"][0]["factor"], a + b * gradient[1], places=12)
        self.assertAlmostEqual(out["evaluated"][0]["statistical_sigma"], math.sqrt(gradient @ out["fit"]["covariance"] @ gradient), places=12)
        self.assertTrue(any("extrapolation is a separate step" in w for w in warnings))
        out = result({**BASE, "evaluate_at": [3.0, 5.0]})
        self.assertEqual([e["bin"] for e in out["evaluated"]], [1, 2])


class OutputFile(Correction):
    SYSTEMATICS = [{"name": "model choice", "sigma": [0.01, 0.005, 0.0, -0.005, -0.01], "correlation": "full"},
                   {"name": "reference bias", "sigma": [0.004] * 5, "correlation": "none"}]

    def test_repeated_from_the_file(self):
        for doc in (BASE, MODEL, {**MODEL, "model": "constant"}):
            code, out = cli({**doc, "systematics": self.SYSTEMATICS}, "--status", "synthetic")
            self.assertEqual((code, out["status_label"]), (0, "synthetic"))
            size = len(out["edges"]) - 1
            self.assertEqual((len(out["bins"]), np.shape(out["covariance"]["matrix"])), (size, (size, size)))
            np.testing.assert_allclose(sum(np.array(c) for c in out["covariance"]["components"].values()), out["covariance"]["matrix"], atol=1e-18)
            again = {"variable": out["variable"], "edges": out["edges"], "x": out["x"], "mode": out["mode"], "confidence_level": out["confidence_level"],
                     **({"model": out["fit"]["model"]} if "fit" in out else {}),
                     **{name: {key: [row[name][key] for row in out["bins"]] for key in ("pass", "total")} for name in ("data", "mc")}}
            repeated = cli(again)[1]
            self.assertEqual(repeated["bins"], out["bins"])
            np.testing.assert_allclose(repeated["covariance"]["matrix"], out["covariance"]["components"]["statistical"], rtol=1e-9)
            if "fit" in out:
                fit = out["fit"]
                t = np.log(np.array(out["x"]) / fit["x_reference"]) if fit["x_reference"] else np.zeros(size)
                self.assertTrue(np.allclose([r["factor"] for r in out["bins"]], sum(p * t ** j for j, p in enumerate(fit["parameters"])), rtol=1e-12))

    def test_weighted_sums_repeated_from_the_file(self):
        rng = np.random.default_rng(2)
        doc = {**MODEL, "mc": {"pass_weights": [rng.uniform(0.5, 2, 900).tolist()] * 5, "fail_weights": [rng.uniform(0.5, 2, 90).tolist()] * 5}}
        out = cli(doc)[1]
        sums = {key: [row["mc"][key] for row in out["bins"]] for key in factors.SUMS}
        again = cli({**doc, "mc": {**sums, "all_weights_positive": True}})[1]
        np.testing.assert_allclose(again["fit"]["parameters"], out["fit"]["parameters"], rtol=1e-9)

    def test_components(self):
        out = result({**BASE, "systematics": self.SYSTEMATICS})
        sigma = np.array(self.SYSTEMATICS[0]["sigma"])
        np.testing.assert_allclose(out["covariance"]["components"]["model choice"], np.outer(sigma, sigma))
        np.testing.assert_allclose(out["covariance"]["matrix"], np.diag([r["variance"] for r in out["bins"]]) + np.outer(sigma, sigma) + 0.004 ** 2 * np.eye(5))

    def test_covariance_that_is_not_positive_semidefinite(self):
        rho = np.eye(5)
        rho[0, 1] = rho[1, 0] = rho[1, 2] = rho[2, 1] = 0.9
        rho[0, 2] = rho[2, 0] = -0.9
        bad = [{"name": "bias", "sigma": [0.5] * 5, "correlation": rho.tolist()}]
        self.ends(1, "not valid", {**BASE, "systematics": bad})
        rho[0, 2] = rho[2, 0] = 0.9
        self.assertEqual(cli({**BASE, "systematics": [{**bad[0], "correlation": rho.tolist()}]})[0], 0)


class Guards(Correction):
    def test_bad_input(self):
        counts, sums = BASE["mc"], {"pass_sumw": [1.0] * 5, "pass_sumw2": [0.5] * 5, "total_sumw": [2.0] * 5, "total_sumw2": [0.9] * 5, "all_weights_positive": True}
        weights = {"pass_weights": [[1.0]] * 5, "fail_weights": [[1.0]] * 5}
        for text, changes in (("more events pass", {"data": {"pass": [201, 1, 1, 1, 1], "total": BASE["data"]["total"]}}), ("whole numbers", {"mc": {**counts, "pass": [0.5] * 5}}),
                              ("weighted-bootstrap", {"mc": {**weights, "fail_weights": [[1.0], [-0.1], [1.0], [1.0], [1.0]]}}),
                              ("weighted-bootstrap", {"mc": {**weights, "pass_weights": [[0.0]] * 5}}), ("weighted-bootstrap", {"mc": {**sums, "all_weights_positive": False}}),
                              ("weighted-bootstrap", {"mc": {**sums, "pass_sumw": [-1.0] * 5}}), ("not a part of all", {"mc": {**sums, "pass_sumw": [3.0] * 5}}),
                              ("do not fit together", {"mc": {**sums, "total_sumw2": [5.0] * 5}}),
                              ("of the failing events", {"mc": {**sums, "pass_sumw": [9.0] * 5, "pass_sumw2": [5.0] * 5, "total_sumw": [10.0] * 5, "total_sumw2": [10.0] * 5}}),
                              ("of the failing events", {"mc": {**sums, "pass_sumw": [10.0] * 5, "pass_sumw2": [9.0] * 5, "total_sumw": [10.0] * 5, "total_sumw2": [10.0] * 5}}),
                              ("of the failing events", {"mc": {**sums, "pass_sumw": [9.0] * 5, "pass_sumw2": [10.0] * 5, "total_sumw": [10.0] * 5, "total_sumw2": [10.0] * 5}}),
                              ("with mode model", {"mode": "model", "model": ["constant"]}), ("one of them", {"mode": ["binned", "model"]}), ("one of them", {"mode": None}),
                              ("none with mode binned", {"model": "constant"}), ("with mode model", {"mode": "model"}), ("with mode model", {"mode": "model", "model": "spline"}),
                              ("must increase", {"edges": [1, 2, 2, 3, 4, 5]}), ("entries for 5 bins", {"data": {"pass": [1], "total": [1]}}),
                              ("above 0", {"edges": [0, 1, 2, 3, 4, 5], "mode": "model", "model": "log-linear"}), ("lie in its bin", {"x": [1.5, 1.5, 7, 15, 30]}),
                              ("unknown entries", {"evaluate": [1]}), ("variable", {"variable": "rigidity"}), ("confidence_level", {"confidence_level": 1}),
                              ("declare the correlation", {"systematics": [{"name": "a", "sigma": [1] * 5}]}), ("own name", {"systematics": [{"name": "statistical", "sigma": [1] * 5, "correlation": "full"}]}),
                              ("symmetric 5 x 5", {"systematics": [{"name": "a", "sigma": [1] * 5, "correlation": [[1] * 5] * 4}]}), ("finite numbers", {"evaluate_at": ["a"]})):
            with self.subTest(text=text, changes=changes):
                self.ends(2, text, edited(BASE, **changes))
        self.ends(2, "cannot read", "{")
        self.ends(2, "only 1 usable bins", {**MODEL, "data": {"pass": [170, 0, 0, 0, 0], "total": [200, 0, 0, 0, 0]}})

    def test_any_malformed_input_ends_in_json(self):
        weighted = {**MODEL, "mc": {"pass_weights": [[1.0, 2.0]] * 5, "fail_weights": [[1.0]] * 5}, "evaluate_at": [3.0], "x": [1.5, 3, 7, 15, 30],
                    "systematics": [{"name": "a", "sigma": [0.1] * 5, "correlation": np.eye(5).tolist()}]}
        for doc in (weighted, {**BASE, "confidence_level": 0.9}):
            for place in places(doc):
                for value in JUNK:
                    code, out = cli(replaced(doc, place, value))
                    self.assertIn((code, out["status"]), ((0, "ok"), (1, "refused"), (2, "rejected")), (place, value))

    def test_warnings_for_weights_and_systematics(self):
        heavy = {**MODEL, "mc": {"pass_weights": [[1.0] * 500] * 5, "fail_weights": [[1.0] * 30 + [20.0]] * 5}}
        out, warnings = factors.correction_factors(heavy)
        self.assertTrue(any("in bins [0, 1, 2, 3, 4] the passing or the failing events have larger weights" in w for w in warnings))
        self.assertTrue(out["fit"]["parameter_intervals"]["approximate"])
        self.assertIn("mc: variance rests on few large weights", result({**heavy, "mode": "binned", "model": None})["bins"][0]["flags"])
        many = {"data": {key: [10 * v for v in values] for key, values in MODEL["data"].items()}}
        for text, expected, doc in (
                ("few large weights", True, {**heavy, **many}), ("few events", True, MODEL), ("many events", False, {**MODEL, **many}),
                ("few failing events of equal weight", False, {**MODEL, **many, "mc": {"pass_weights": [[1.0] * 500] * 5, "fail_weights": [[1.0] * 30] * 5}}),
                ("many failing events of larger weight", False, {**MODEL, **many, "mc": {"pass_weights": [[1.0] * 5000] * 5, "fail_weights": [[2.0] * 300] * 5}}),
                ("100 failing events of larger weight", True, {**MODEL, **many, "mc": {"pass_weights": [[1.0] * 5000] * 5, "fail_weights": [[2.0] * 100] * 5}}),
                ("many passing events of weight 3", True, {**MODEL, **many, "mc": {"pass_weights": [[3.0] * 1000] * 5, "fail_weights": [[1.0] * 300] * 5}}),
                ("many passing events of weight 1.2", False, {**MODEL, **many, "mc": {"pass_weights": [[1.2] * 1000] * 5, "fail_weights": [[1.0] * 300] * 5}})):
            with self.subTest(text=text):
                self.assertIs(result(doc)["fit"]["parameter_intervals"]["approximate"], expected)
        declared = {**BASE, "evaluate_at": [3.0], "systematics": [{"name": "a", "sigma": [0.1] * 5, "correlation": "none"}]}
        self.assertTrue(any("leaves out the declared systematics" in w for w in factors.correction_factors(declared)[1]))

    def test_refusals(self):
        self.ends(1, "no bin has events", {**BASE, "data": {"pass": [0] * 5, "total": [0] * 5}})
        self.ends(1, "no data event passes", {**MODEL, "data": {"pass": [0] * 5, "total": [10] * 5}})

        twice = {"edges": [1, 2, 3], "x": [2, 2], "data": {"pass": [90, 80], "total": [100, 100]}, "mc": {"pass": [900, 900], "total": [1000, 1000]}}
        self.ends(1, "not determined by the bins", {**MODEL, **twice, "model": "linear"})

    def test_example(self):
        code, out = cli(json.loads(EXAMPLE.read_text(encoding="utf-8")), "--status", "synthetic")
        self.assertEqual((code, out["status"]), (0, "ok"))
        defaults = cli(BASE)[1]["defaults_used"]
        self.assertEqual(defaults["status"], "unvalidated")
        self.assertEqual(defaults["thresholds"], {"first_order_variance_from_effective_events": 200, "variance_ratio_fragile": 1.1,
                                                  "variance_ratio_cautious": 2, "variance_ratio_assumed": 1.5, "approximate_below_expected_events": 5})
        self.assertIn("efficiency.py", out["intervals_from"]["factor"])
        self.assertTrue((PLUGIN / factors.EFFICIENCY).is_file())


if __name__ == "__main__":
    unittest.main()
