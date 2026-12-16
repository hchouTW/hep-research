"""hep-statistics TST-1: two_sample.py, core/stats/distribution_tests.py and split_consistency.py --mode unbinned
(spec Part B section 6.3 TST-1).

Four-part test set (section 7.1), fast tier (it never claims the acceptance, which the preregistered studies
uniformity and power judge; docs/dev/hep-statistics-plan/studies/TST-1, development record):
- oracle: the energy distance equals scipy.stats.energy_distance squared (weighted, 1D); the KS statistic equals
  scipy.stats.ks_2samp; the Anderson-Darling statistic equals Pettitt's formula written out independently (no ties);
  MMD and kNN equal direct loops; the one-sample KS statistic and its exact p-value equal scipy.stats.kstest (exact);
  the one-sample AD statistic equals its defining sum; the permutation p-value of KS agrees with the exact two-sample
  KS p-value of SciPy within four Monte Carlo errors; tolerances 1e-12 relative unless stated.
- coverage (smoke only): the Lilliefors failure as a negative test, fixed before the first run: n = 50 Gaussian
  values, mean and standard deviation fitted to each sample, 2000 toys (seed 20261207), the Kolmogorov p-value with
  the fitted parameters; asserted P(p <= 0.05) < 0.05 - z_0.95 sigma (sigma = sqrt(0.05 0.95 / 2000), one-sided:
  the naive reference is far too conservative); the routed parametric bootstrap gives a p-value inside (0, 1].
- negative benchmarks: rejected inputs (exit 2), the routes (weighted permutation -> bootstrap, fitted parameters or
  ad -> gof-parametric-bootstrap), knn refused by the bootstrap (exit 1), caps.
- label and ledger propagation: the route reaches result_artifact.py and the publication gate summary; the contract
  equals the generated table and passes tool_contract.check.
Ties (step-8 review): kNN with tied distances equals a direct loop that shares the places at the k-th distance, does
not depend on the event or sample order (also at 1500 events in 2 and 3 coordinates), keeps its size on integer data
(100 toys, B = 99, at most 15 rejections at alpha 0.05), stays below 1 GB at the 5000-event cap on integer data, and
is unchanged on continuous data; both goodness-of-fit operations warn on tied values.
Metamorphic tests: event order within a sample, sample order, a common weight factor per sample, a translation of all
events, and relabelling (the median bandwidth is label-free) leave the statistic unchanged; the same seed gives the
same p-value. All inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    import scipy.stats as scipy_stats
except ImportError:  # pragma: no cover
    np = scipy_stats = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/two_sample.py"
OPERATIONS = ("permutation", "bootstrap", "gof-reference", "gof-parametric-bootstrap")


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"tst1_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(module, argv_head, doc, *extra, appl=None):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "in.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        argv = [*argv_head, "--input", str(path), *extra]
        if appl is not None:
            ap_path = Path(td) / "appl.json"
            ap_path.write_text(json.dumps(appl))
            argv += ["--applicability", str(ap_path)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
    return code, json.loads(buf.getvalue())


def item(out, name, source=None):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name
            and (source is None or i["source"].endswith(source))]
    return hits[0] if hits else None


def samples_doc(rng, n=(40, 50), d=1, shift=0.0, weights=False):
    out = []
    for i, ni in enumerate(n):
        ev = rng.normal(shift * i, 1.0, size=(ni, d))
        s = {"id": f"s{i}", "events": (ev[:, 0] if d == 1 else ev).tolist()}
        if weights:
            s["weights"] = rng.uniform(0.5, 2.0, ni).tolist()
        out.append(s)
    return {"samples": out}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Oracle(unittest.TestCase):
    def setUp(self):
        from core.stats import distribution_tests as dt
        self.dt = dt
        rng = np.random.default_rng(11)
        self.a, self.b = rng.normal(size=37), rng.normal(0.3, 1.2, size=52)
        self.wa, self.wb = rng.uniform(0.5, 2, 37), rng.uniform(0.5, 2, 52)

    def stat(self, name, weighted=False, **kw):
        w = [self.wa, self.wb] if weighted else None
        return self.dt.Statistic(name, self.dt.Pooled([self.a, self.b], w), **kw)

    def test_energy_equals_scipy_energy_distance_squared(self):
        s = self.stat("energy", weighted=True)
        factor = 37 * 52 / 89
        ref = scipy_stats.energy_distance(self.a, self.b, self.wa, self.wb) ** 2
        self.assertAlmostEqual(s.observed() / factor, ref, delta=1e-12 * max(1, ref))

    def test_ks_equals_scipy(self):
        self.assertAlmostEqual(self.stat("ks").observed(), scipy_stats.ks_2samp(self.a, self.b).statistic, delta=1e-12)

    def test_anderson_darling_equals_pettitt_formula(self):
        z = np.sort(np.r_[self.a, self.b])
        n = z.size
        total = 0.0
        for j in range(1, n):
            fa, fb, h = (self.a <= z[j - 1]).mean(), (self.b <= z[j - 1]).mean(), j / n
            total += (fa - fb) ** 2 / (h * (1 - h)) / n
        ref = total * 37 * 52 / n
        self.assertAlmostEqual(self.stat("ad").observed(), ref, delta=1e-10 * ref)

    def test_kernel_and_neighbour_statistics_equal_direct_loops(self):
        x = np.r_[self.a, self.b]
        lab = np.r_[np.zeros(37), np.ones(52)]
        dist = np.abs(x[:, None] - x[None, :])
        h = float(np.median(dist[np.triu_indices(89, 1)]))
        kern = np.exp(-dist ** 2 / (2 * h * h))
        ia, ib = lab == 0, lab == 1
        ref = kern[np.ix_(ia, ia)].mean() + kern[np.ix_(ib, ib)].mean() - 2 * kern[np.ix_(ia, ib)].mean()
        s = self.stat("mmd")
        self.assertAlmostEqual(s.observed() / (37 * 52 / 89), ref, delta=1e-12)
        self.assertAlmostEqual(s.info["bandwidth"], h, delta=1e-15)
        same = 0.0
        for e in range(89):
            order = sorted((dist[e, j], j) for j in range(89) if j != e)[:5]
            same += sum(lab[j] == lab[e] for _, j in order) / 5
        self.assertAlmostEqual(self.stat("knn", neighbours=5).observed(), same / 89, delta=1e-12)

    def test_one_sample_ks_and_exact_p_equal_scipy(self):
        x = np.random.default_rng(3).normal(0.2, 1.1, 60)
        par = {"mu": 0.0, "sigma": 1.0}
        d = float(self.dt.gof_statistic("ks", "gaussian", par, x))
        ref = scipy_stats.kstest(x, "norm", method="exact")
        self.assertAlmostEqual(d, ref.statistic, delta=1e-12)
        self.assertAlmostEqual(self.dt.kolmogorov_p(d, 60), ref.pvalue, delta=1e-10)

    def test_one_sample_anderson_darling_equals_its_sum(self):
        x = np.sort(np.random.default_rng(4).exponential(1.3, 40))
        n = 40
        cdf = [1 - math.exp(-v) for v in x]
        ref = -n - sum((2 * i - 1) * (math.log(cdf[i - 1]) + math.log(1 - cdf[n - i])) for i in range(1, n + 1)) / n
        got = float(self.dt.gof_statistic("ad", "exponential", {"rate": 1.0}, x))
        self.assertAlmostEqual(got, ref, delta=1e-9 * abs(ref))

    def test_permutation_p_agrees_with_exact_ks(self):
        rng = np.random.default_rng(5)
        a, b = rng.normal(size=12), rng.normal(0.8, 1, size=14)
        stat = self.dt.Statistic("ks", self.dt.Pooled([a, b]))
        res = self.dt.permutation_null(stat, 20000, np.random.default_rng(6))
        ref = scipy_stats.ks_2samp(a, b, method="exact").pvalue
        self.assertLess(abs(res["p_value"] - ref), 4 * math.sqrt(ref * (1 - ref) / 20000) + 1e-4)
        self.assertEqual(res["p_value"], (1 + res["exceedances"]) / 20001)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Lilliefors(unittest.TestCase):
    """Negative test fixed before the first run (module docstring)."""

    def test_kolmogorov_p_with_fitted_parameters_is_not_uniform(self):
        from core.stats import distribution_tests as dt
        rng = np.random.default_rng(20261207)
        toys, alpha = 2000, 0.05
        hits = 0
        for _ in range(toys):
            x = rng.normal(size=50)
            par = {k: float(v) for k, v in dt.fit_family("gaussian", x).items()}
            hits += dt.kolmogorov_p(float(dt.gof_statistic("ks", "gaussian", par, x)), 50) <= alpha
        bound = alpha - NormalDist().inv_cdf(0.95) * math.sqrt(alpha * (1 - alpha) / toys)
        self.assertLess(hits / toys, bound)

    def test_fitted_parameters_route_to_the_parametric_bootstrap(self):
        ts = load_script("two_sample")
        x = np.random.default_rng(8).normal(1, 2, 50).tolist()
        code, out = cli(ts, ["gof-reference", "--statistic", "ks", "--seed", "1"], {"sample": x, "family": "gaussian"})
        self.assertEqual((code, out["operation"], out["method_switched_from"]), (0, "gof-parametric-bootstrap",
                                                                                 "gof-reference"))
        self.assertTrue(out["refit_each_replicate"])
        it = item(out, "parameters-independent-of-sample")
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]),
                         ("fail", "method-switched", "gof-parametric-bootstrap"))
        self.assertTrue(0 < out["p_value"] <= 1)
        doc = {"sample": x, "family": "gaussian", "parameters": {"mu": 1.0, "sigma": 2.0},
               "parameters_source": "external"}
        code, out = cli(ts, ["gof-reference", "--statistic", "ks"], doc)
        self.assertEqual((code, out["operation"]), (0, "gof-reference"))
        self.assertNotIn("method_switched_from", out)
        code, out = cli(ts, ["gof-reference", "--statistic", "ad", "--seed", "2"], doc)
        self.assertEqual((out["operation"], out["refit_each_replicate"]), ("gof-parametric-bootstrap", False))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Negative(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ts = load_script("two_sample")

    def run_two(self, op, doc, *extra, appl=None, stat="energy"):
        return cli(self.ts, [op, "--statistic", stat, "--seed", "1", "--resamples", "199", *extra], doc, appl=appl)

    def test_rejected_inputs(self):
        rng = np.random.default_rng(1)
        good = samples_doc(rng)
        bad = [
            {"samples": good["samples"][:1]},
            {"samples": [dict(good["samples"][0]), dict(good["samples"][0])]},
            {"samples": good["samples"], "extra": 1},
            {"samples": [{"id": "a", "events": [1.0]}, good["samples"][1]]},
            {"samples": [{"id": "a", "events": [1.0, float("nan")]}, good["samples"][1]]},
            {"samples": [{"id": "a", "events": [[1, 2], [3]]}, good["samples"][1]]},
            {"samples": [{"id": "a", "events": [1.0, 2.0], "weights": [1.0]}, good["samples"][1]]},
            {"samples": [{"id": "a", "events": [[1, 2], [3, 4]]}, good["samples"][1]]},
            {"samples": [{"id": "a", "events": [1.0, 2.0], "weights": [0.0, 0.0]}, good["samples"][1]]},
        ]
        for doc in bad:
            code, out = self.run_two("permutation", doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), doc)
        code, out = self.run_two("permutation", '{"samples": [], "samples": []}')
        self.assertEqual(code, 2)
        code, out = self.run_two("permutation", good, "--bandwidth", "-1", stat="mmd")
        self.assertEqual(code, 2)
        two_d = samples_doc(rng, d=2)
        for stat in ("ks", "ad"):
            code, out = self.run_two("permutation", two_d, stat=stat)
            self.assertEqual(code, 2)
            self.assertIn("one-dimensional", out["error"])

    def test_negative_weights_are_rejected(self):
        doc = samples_doc(np.random.default_rng(2), weights=True)
        doc["samples"][1]["weights"][3] = -0.5
        for op in ("permutation", "bootstrap"):
            code, out = self.run_two(op, doc)
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertIn("non-negative-weights", out["error"])

    def test_weighted_permutation_routes_to_the_bootstrap(self):
        doc = samples_doc(np.random.default_rng(3), n=(130, 140), weights=True)
        code, out = self.run_two("permutation", doc)
        self.assertEqual((code, out["operation"], out["method_switched_from"]), (0, "bootstrap", "permutation"))
        it = item(out, "weight-exchangeability")
        self.assertEqual((it["result"], it["action"], it["method_switched_to"]), ("fail", "method-switched", "bootstrap"))
        appl = {"declarations": [{"name": "joint-exchangeable", "justification": "both samples from one weighted "
                                                                                 "generator (synthetic test)"}]}
        code, out = self.run_two("permutation", doc, appl=appl)
        self.assertEqual((code, out["operation"]), (0, "permutation"))
        self.assertEqual(item(out, "weight-exchangeability")["result"], "pass")

    def test_constant_weights_within_samples_permute_as_unweighted(self):
        rng = np.random.default_rng(4)
        doc = samples_doc(rng)
        plain = self.run_two("permutation", doc)[1]
        doc["samples"][0]["weights"] = [3.0] * 40
        doc["samples"][1]["weights"] = [0.5] * 50
        code, out = self.run_two("permutation", doc)
        self.assertEqual((code, out["operation"]), (0, "permutation"))
        self.assertEqual(out["p_value"], plain["p_value"])
        self.assertAlmostEqual(out["statistic_observed"], plain["statistic_observed"], delta=1e-12)

    def test_neighbour_statistic_bootstrap_is_refused(self):
        code, out = self.run_two("bootstrap", samples_doc(np.random.default_rng(5)), stat="knn")
        self.assertEqual((code, out["status"], out["p_value"]), (1, "refused", None))
        code, out = self.run_two("permutation", samples_doc(np.random.default_rng(5), weights=True), stat="knn")
        self.assertEqual((code, out["status"], out["method_switched_from"]), (1, "refused", "permutation"))

    def test_goodness_of_fit_inputs(self):
        x = np.random.default_rng(6).normal(size=30).tolist()
        bad = [{"sample": x[:4], "family": "gaussian"},
               {"sample": x, "family": "cauchy"},
               {"sample": x, "family": "gaussian", "parameters": {"mu": 0, "sigma": 1}},
               {"sample": x, "family": "gaussian", "parameters_source": "external"},
               {"sample": x, "family": "uniform"},
               {"sample": x, "family": "exponential"},
               {"sample": x, "family": "gaussian", "parameters": {"mu": 0, "sigma": -1}, "parameters_source": "external"},
               {"sample": [1.0] * 10, "family": "gaussian"}]
        for doc in bad:
            code, out = cli(self.ts, ["gof-parametric-bootstrap", "--statistic", "ks", "--seed", "1"], doc)
            self.assertEqual(code, 2, doc)

    def test_caps(self):
        doc = samples_doc(np.random.default_rng(7))
        code, out = self.run_two("permutation", doc, "--resamples", "100001")
        self.assertEqual(code, 2)
        self.assertIn("not lifted", out["error"])
        with mock.patch.object(self.ts, "MAX_PAIRWISE", 50):
            code, out = self.run_two("permutation", doc)
            self.assertEqual(code, 2)
            code, out = self.run_two("permutation", doc, "--allow-outside-validated-range")
            self.assertEqual(code, 0)
            self.assertTrue(out.get("caps_exceeded") or out.get("outside_validated_range"), out.keys())
        self.ts._plugin_import("_caps").allow_outside(False)

    def test_bootstrap_below_the_validated_effective_size_needs_the_override(self):
        # user decision A4 #5 (2026-12-07): the validated range n_eff >= 100 is enforced, not only warned about
        doc = samples_doc(np.random.default_rng(9), n=(40, 50))
        code, out = self.run_two("bootstrap", doc)
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("--allow-outside-validated-range", out["error"])
        code, out = self.run_two("bootstrap", doc, "--allow-outside-validated-range")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["range_label"], "outside-validated-range")
        self.assertIn("bootstrap smallest effective sample size", [e["cap"] for e in out["outside_validated_range"]])
        self.assertEqual(item(out, "validated-sample-size")["result"], "fail")
        self.ts._plugin_import("_caps").allow_outside(False)
        code, out = self.run_two("bootstrap", samples_doc(np.random.default_rng(9), n=(120, 130)))
        self.assertEqual(code, 0, out)
        self.assertNotIn("range_label", out)

    def test_validated_effective_size_matches_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "two_sample.json").read_text())
        boot = next(o for o in contract["operations"] if o["operation_id"] == "bootstrap")
        cond = next(c for c in boot["applicability"]["conditions"] if c["id"] == "validated-sample-size")
        self.assertEqual(cond["threshold"]["value"], self.ts.MIN_BOOTSTRAP_N_EFF)
        caps = {c["cap"]: c for c in boot["applicability"]["validated_range"]}
        self.assertEqual(caps["bootstrap smallest effective sample size"]["limit"], self.ts.MIN_BOOTSTRAP_N_EFF)
        self.assertTrue(caps["bootstrap smallest effective sample size"]["overridable"])

    def test_override_of_an_unknown_condition_is_rejected(self):
        appl = {"overrides": [{"condition": "bh-dependence", "holds": True, "justification": "x"}]}
        code, out = self.run_two("permutation", samples_doc(np.random.default_rng(8)), appl=appl)
        self.assertEqual(code, 2)

    def test_missing_declaration_is_incomplete(self):
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            code, out = self.run_two("permutation", samples_doc(np.random.default_rng(9)))
        self.assertEqual((code, out["status"]), (3, "incomplete"))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Metamorphic(unittest.TestCase):
    def setUp(self):
        from core.stats import distribution_tests as dt
        self.dt = dt
        rng = np.random.default_rng(21)
        self.a, self.b = rng.normal(size=(30, 2)), rng.normal(0.4, 1, size=(41, 2))
        self.wa, self.wb = rng.uniform(0.2, 3, 30), rng.uniform(0.2, 3, 41)

    def value(self, name, a, b, wa=None, wb=None, d1=False):
        if d1:
            a, b = a[:, 0], b[:, 0]
        w = None if wa is None else [wa, wb]
        return self.dt.Statistic(name, self.dt.Pooled([a, b], w)).observed()

    def test_invariances(self):
        perm_a, perm_b = np.random.default_rng(1).permutation(30), np.random.default_rng(2).permutation(41)
        for name in ("energy", "mmd", "knn", "ad", "ks"):
            d1 = name in ("ad", "ks")
            ref = self.value(name, self.a, self.b, self.wa, self.wb, d1)
            # event order within each sample
            self.assertAlmostEqual(ref, self.value(name, self.a[perm_a], self.b[perm_b], self.wa[perm_a],
                                                   self.wb[perm_b], d1), delta=1e-9 * max(1, abs(ref)), msg=name)
            # a common weight factor per sample
            self.assertAlmostEqual(ref, self.value(name, self.a, self.b, 7 * self.wa, 0.3 * self.wb, d1),
                                   delta=1e-9 * max(1, abs(ref)), msg=name)
            # a translation of all events
            self.assertAlmostEqual(ref, self.value(name, self.a + 5.0, self.b + 5.0, self.wa, self.wb, d1),
                                   delta=1e-7 * max(1, abs(ref)), msg=name)
            # the sample order
            self.assertAlmostEqual(ref, self.value(name, self.b, self.a, self.wb, self.wa, d1),
                                   delta=1e-9 * max(1, abs(ref)), msg=name)

    def test_median_bandwidth_is_label_free(self):
        pooled = np.vstack([self.a, self.b])
        swapped = self.dt.Pooled([pooled[:50], pooled[50:]])
        h1 = self.dt.Statistic("mmd", self.dt.Pooled([self.a, self.b])).info["bandwidth"]
        h2 = self.dt.Statistic("mmd", swapped).info["bandwidth"]
        self.assertEqual(h1, h2)

    def test_same_seed_same_p(self):
        ts = load_script("two_sample")
        doc = samples_doc(np.random.default_rng(31), n=(130, 140), weights=True)
        outs = [cli(ts, ["bootstrap", "--statistic", "ad", "--seed", "4", "--resamples", "199"],
                    {"samples": [{"id": s["id"], "events": s["events"], "weights": s["weights"]}
                                 for s in doc["samples"]]})[1] for _ in range(2)]
        self.assertEqual(outs[0]["p_value"], outs[1]["p_value"])

    def test_centered_bootstrap_statistic_is_zero_without_resampling(self):
        stat = self.dt.Statistic("energy", self.dt.Pooled([self.a, self.b], [self.wa, self.wb]))
        zeros = [np.zeros((71, 1)), np.zeros((71, 1))]
        self.assertEqual(float(stat.value(zeros)[0]), 0.0)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ties(unittest.TestCase):
    """Tied and discrete data (step-8 review B1, B2): the kNN neighbours must not depend on the event order, and the
    goodness-of-fit operations warn on ties."""

    def setUp(self):
        from core.stats import distribution_tests as dt
        self.dt = dt

    def neighbour_statistic(self, a, b, kk=5):
        return self.dt.Statistic("knn", self.dt.Pooled([a, b]), neighbours=kk)

    def test_tied_neighbours_share_the_remaining_places(self):
        rng = np.random.default_rng(41)
        a, b = rng.integers(0, 5, 25).astype(float), rng.integers(0, 5, 15).astype(float)
        x, lab, kk = np.r_[a, b], np.r_[np.zeros(25), np.ones(15)], 5
        same = 0.0
        for e in range(40):
            others = [j for j in range(40) if j != e]
            d = np.abs(x[others] - x[e])
            r = np.sort(d)[kk - 1]
            closer = [j for j, dj in zip(others, d) if dj < r]
            tied = [j for j, dj in zip(others, d) if dj == r]
            same += (sum(lab[j] == lab[e] for j in closer)
                     + (kk - len(closer)) / len(tied) * sum(lab[j] == lab[e] for j in tied)) / kk
        s = self.neighbour_statistic(a, b)
        self.assertAlmostEqual(s.observed(), same / 40, delta=1e-12)
        self.assertGreater(s.info["events_with_tied_kth_neighbour"], 0)

    def test_tied_neighbours_do_not_depend_on_the_event_order(self):
        rng = np.random.default_rng(42)
        a, b = rng.integers(0, 4, (60, 2)).astype(float), rng.integers(0, 4, (30, 2)).astype(float)
        ref = self.neighbour_statistic(a, b).observed()
        self.assertAlmostEqual(ref, self.neighbour_statistic(b, a).observed(), delta=1e-12)
        shuffled = self.neighbour_statistic(a[rng.permutation(60)], b[rng.permutation(30)])
        self.assertAlmostEqual(ref, shuffled.observed(), delta=1e-12)

    def test_tied_neighbours_do_not_depend_on_the_order_of_many_events(self):
        # review R2-B1: at N = 1500 the Gram form of the distances put coincident events 0 or about 3e-8 apart by
        # matrix position; the kNN distances are now computed pair by pair from the coordinate differences
        rng = np.random.default_rng(45)
        for gen in ("integers", "grid"):
            if gen == "integers":
                a, b = rng.integers(0, 4, (1125, 3)).astype(float), rng.integers(0, 4, (375, 3)).astype(float)
            else:
                a, b = np.round(rng.normal(size=(1125, 2)) * 2) / 2, np.round(rng.normal(size=(375, 2)) * 2) / 2
            scale = np.vstack([a, b]).std(axis=0)
            a, b = a / scale, b / scale
            ref = self.neighbour_statistic(a, b).observed()
            shuffled = self.neighbour_statistic(a[rng.permutation(1125)], b[rng.permutation(375)]).observed()
            self.assertAlmostEqual(ref, shuffled, delta=1e-12, msg=gen)
            self.assertAlmostEqual(ref, self.neighbour_statistic(b, a).observed(), delta=1e-12, msg=gen)

    def test_tied_neighbours_stay_within_memory_at_the_cap(self):
        # review R2-B2: the tied rows are evaluated in blocks; integers 0..4 at the cap of 5000 pooled events (tie
        # groups of about 1000) peaked at 0.43 GB with 256 resamples, about 12 GB before the blocks
        # ru_maxrss is in KiB on Linux and in bytes on macOS; the printed value is MiB on both
        code = ("import resource, sys, numpy as np; sys.path.insert(0, sys.argv[1]); "
                "from core.stats import distribution_tests as dt; rng = np.random.default_rng(1); "
                "s = dt.Statistic('knn', dt.Pooled([rng.integers(0, 5, 2500).astype(float), "
                "rng.integers(0, 5, 2500).astype(float)])); dt.permutation_null(s, 256, rng); "
                "rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss; "
                "print(rss / (1024 * 1024 if sys.platform == 'darwin' else 1024))")
        out = subprocess.run([sys.executable, "-c", code, str(ROOT)], capture_output=True, text=True, timeout=300,
                             check=True)
        self.assertLess(float(out.stdout.split()[-1]), 1000.0)

    def test_continuous_neighbours_are_unchanged(self):
        rng = np.random.default_rng(43)
        s = self.neighbour_statistic(rng.normal(size=(50, 3)), rng.normal(size=(40, 3)))
        self.assertIsNone(s.nn_tied)
        self.assertEqual(s.info["events_with_tied_kth_neighbour"], 0)

    def test_neighbour_permutation_keeps_its_size_on_integer_data(self):
        # integers 0..4 under H0, 90 then 30 events: the pooled-order tie-break rejected in every sample (review B1)
        rng = np.random.default_rng(20261208)
        for sizes in ((90, 30), (30, 90)):
            rejected = 0
            for _ in range(100):
                a, b = (rng.integers(0, 5, n).astype(float) for n in sizes)
                rejected += self.dt.permutation_null(self.neighbour_statistic(a, b), 99, rng)["p_value"] <= 0.05
            self.assertLessEqual(rejected, 15, sizes)
            self.assertGreaterEqual(rejected, 1, sizes)

    def test_goodness_of_fit_warns_on_ties(self):
        ts = load_script("two_sample")
        x = np.random.default_rng(44).normal(size=200)
        doc = {"family": "gaussian", "parameters": {"mu": 0.0, "sigma": 1.0}, "parameters_source": "external"}
        for op in ("gof-reference", "gof-parametric-bootstrap"):
            argv = [op, "--statistic", "ks", "--seed", "1"] + (["--resamples", "199"] if "bootstrap" in op else [])
            code, out = cli(ts, argv, {**doc, "sample": (np.round(x * 4) / 4).tolist()})
            it = item(out, "no-ties")
            self.assertEqual((code, it["result"], it["action"]), (0, "fail", "warned"), op)
            self.assertIn("grows with n", it["note"])
            code, out = cli(ts, argv, {**doc, "sample": x.tolist()})
            self.assertEqual(item(out, "no-ties")["result"], "pass", op)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def artifact(self, out):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="energy",
                            coverage_check="not-checked", coverage_method="not studied (TST-1 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="tst1-ledger",
                            objective="TST-1", created="2026-12-07")
        return ra.build(out, a, None)

    def test_route_reaches_the_artifact_and_the_gate_summary(self):
        ts = load_script("two_sample")
        doc = samples_doc(np.random.default_rng(41), n=(130, 140), weights=True)
        code, out = cli(ts, ["permutation", "--statistic", "energy", "--seed", "1", "--resamples", "199"], doc)
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["weight-exchangeability"]["action"], "method-switched")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "two_sample.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SplitConsistencyUnbinned(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sc = load_script("split_consistency")

    def splits(self, shift=0.0):
        rng = np.random.default_rng(51)
        return {"splits": [{"id": f"era-{i}", "events": rng.normal(shift * (i == 2), 1, size=(40 + 5 * i, 2)).tolist()}
                           for i in range(3)]}

    def test_three_splits_with_ledger_and_verdict(self):
        code, out = cli(self.sc, ["--mode", "unbinned", "--seed", "2", "--alpha", "0.01", "--resamples", "499"],
                        self.splits(shift=1.0))
        self.assertEqual((code, out["status"], out["verdict"]), (1, "fail", "inconsistent"))
        self.assertEqual(out["overall"]["operation"], "permutation")
        self.assertTrue(item(out, "exchangeable-under-null"))
        code, out = cli(self.sc, ["--mode", "unbinned", "--seed", "2", "--alpha", "0.01", "--resamples", "499"],
                        self.splits())
        self.assertEqual((code, out["verdict"]), (0, "consistent"))
        self.assertEqual(len(out["splits"]), 3)

    def test_small_split_bootstrap_needs_the_override(self):
        args = ["--mode", "unbinned", "--seed", "2", "--calibration", "bootstrap", "--resamples", "199"]
        code, out = cli(self.sc, args, self.splits())
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("--allow-outside-validated-range", out["error"])
        code, out = cli(self.sc, args + ["--allow-outside-validated-range"], self.splits())
        self.assertEqual(code, 0, out)
        self.assertEqual(out["range_label"], "outside-validated-range")

    def test_unbinned_inputs_are_checked(self):
        code, out = cli(self.sc, ["--mode", "unbinned", "--alpha", "0.01"], self.splits())
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = cli(self.sc, ["--mode", "unbinned", "--seed", "1", "--toys", "10"], self.splits())
        self.assertEqual(code, 2)
        code, out = cli(self.sc, ["--mode", "unbinned", "--seed", "1"], {"splits": self.splits()["splits"][:1]})
        self.assertEqual(code, 2)
        code, out = cli(self.sc, ["--mode", "unbinned", "--seed", "1"],
                        {"splits": [{"id": "a", "values": [1], "covariance": [[1]]}] * 2})
        self.assertEqual(code, 2)

    def test_gaussian_mode_is_unchanged_by_default(self):
        doc = {"splits": [{"id": "a", "values": [1.0], "covariance": [[1.0]]},
                          {"id": "b", "values": [2.0], "covariance": [[1.0]]}]}
        code, out = cli(self.sc, [], doc)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["overall"]["chi2"], 0.5, delta=1e-12)
        self.assertNotIn("mode", out)


if __name__ == "__main__":
    unittest.main()
