"""hep-statistics UNC-5: fisher_forecast.py and core/stats/fisher.py (Fisher forecasts and experiment design).

Fast tier (spec Part B sections 6.5 UNC-5 and 7.1-7.4): oracles (the acceptance criterion: agreement with the analytic
result for a linear Gaussian model; analytic Poisson counting forms), the consolidation (degeneracy.fisher_screen and
identify.measures are the core implementation, unchanged), the toy comparison at small N (behaviour only, no claim:
the comparison criterion for nonlinear models is the pre-registered study studies/UNC-5/fisher_toys), negative
benchmarks, label and ledger propagation (projection to the artifact, the publication gate and hep-detector's
expected-precision read-back), metamorphic tests and fault injection. Toy seeds here are outside the study's stream.
"""
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from core.stats import fisher as FI  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "fisher_forecast.py"


def load_script(name, path=None):
    spec = importlib.util.spec_from_file_location(f"unc5_{name}", path or SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(spec, *args, applicability=None):
    with tempfile.TemporaryDirectory() as scratch_dir:
        p = Path(scratch_dir) / "spec.json"
        p.write_text(json.dumps(spec))
        extra = []
        if applicability is not None:
            a = Path(scratch_dir) / "app.json"
            a.write_text(json.dumps(applicability))
            extra = ["--applicability", str(a)]
        res = subprocess.run([sys.executable, str(SCRIPT), "forecast", "--spec", str(p), *args, *extra],
                             capture_output=True, text=True, timeout=300)
    return res.returncode, json.loads(res.stdout)


def eye(n, s=1.0):
    return [[s * s if i == j else 0.0 for j in range(n)] for i in range(n)]


def line_spec(xs, sig, **extra):
    return {"form": "linear-gaussian", "parameters": ["a", "b"], "design_matrix": [[1.0, x] for x in xs],
            "covariance": [[s * s if i == j else 0.0 for j in range(len(xs))] for i, s in enumerate(sig)], **extra}


def counting_card(s=3.0, b=2.0, constraint=None, width=0.2, n=7):
    mods = []
    cons = []
    if constraint:
        mods = [{"type": "constrained-normalization", "parameter": "nb"}]
        cons = [{"parameter": "nb", "form": constraint, "width": width, "aux_id": "aux_nb"}]
    return {"poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [n]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": mods}],
            "constraints": cons}


def chi2_line_doc():
    return {"schema": "model-spec/1",
            "parameters": [{"name": "a", "role": "poi", "init": 2.0}, {"name": "b", "role": "poi", "init": 1.0}],
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": "gaussian-chi2/line"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}}


class Oracles(unittest.TestCase):
    """Acceptance (UNC-5): agreement with the analytic result for a linear Gaussian model, tolerance 1e-10 relative
    (pre-registered here: float64 linear algebra on well-conditioned 2 x 2 to 5 x 5 problems)."""

    def test_straight_line_weighted_least_squares(self):
        xs, sig = [0.0, 1.0, 2.5, 4.0, 7.0], [1.0, 0.5, 2.0, 1.5, 0.8]
        w = [1 / s ** 2 for s in sig]
        S, Sx, Sxx = sum(w), sum(wi * x for wi, x in zip(w, xs)), sum(wi * x * x for wi, x in zip(w, xs))
        det = S * Sxx - Sx * Sx
        want = {"a": math.sqrt(Sxx / det), "b": math.sqrt(S / det)}
        rho = -Sx / math.sqrt(S * Sxx)
        code, out = cli(line_spec(xs, sig, theta0={"a": 2.0, "b": 0.5}), "--poi", "b")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["label"], "projection")
        for n in ("a", "b"):
            self.assertAlmostEqual(out["marginal_errors"][n] / want[n], 1.0, delta=1e-10)
        self.assertAlmostEqual(out["correlation"][0][1], rho, delta=1e-10)
        self.assertAlmostEqual(out["conditional_errors"]["b"], 1 / math.sqrt(Sxx), delta=1e-12)
        self.assertAlmostEqual(out["expected_relative_uncertainty"], want["b"] / 0.5, delta=1e-10)
        self.assertLess(out["asimov_quadratic"]["deviation"], 1e-9)

    def test_correlated_mean(self):
        rho = 0.6
        spec = {"form": "linear-gaussian", "parameters": ["m"], "design_matrix": [[1.0], [1.0]],
                "covariance": [[1.0, rho], [rho, 1.0]]}
        code, out = cli(spec)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["marginal_errors"]["m"], math.sqrt((1 + rho) / 2), delta=1e-12)

    def test_model_spec_line_equals_linear_form(self):
        xs, sig = [0.5, 1.0, 2.0, 3.5], [0.3, 0.4, 0.2, 0.5]
        cov = [[s * s if i == j else 0.0 for j in range(4)] for i, s in enumerate(sig)]
        _, lin = cli(line_spec(xs, sig))
        code, ms = cli({"form": "model-spec", "model": chi2_line_doc(), "dataset": {"x": xs, "cov": cov}})
        self.assertEqual(code, 0, ms)
        for n in ("a", "b"):
            self.assertAlmostEqual(ms["marginal_errors"][n] / lin["marginal_errors"][n], 1.0, delta=1e-8)
        self.assertLess(ms["asimov_quadratic"]["deviation"], 1e-6)

    def test_poisson_counting_with_constraints(self):
        s, b, w = 3.0, 20.0, 0.1
        nu = s + b
        cases = {"lognormal": nu + (b * math.log1p(w)) ** 2, "poisson": nu + (b * w) ** 2}
        for form, var in cases.items():
            with self.subTest(form):
                code, out = cli({"form": "model-spec", "model": counting_card(s, b, form, w)}, "--poi", "mu")
                self.assertIn(code, (0, 3), out)
                self.assertAlmostEqual(out["marginal_errors"]["mu"] / (math.sqrt(var) / s), 1.0, delta=1e-6)
        code, out = cli({"form": "model-spec", "model": counting_card(s, b)})
        self.assertAlmostEqual(out["marginal_errors"]["mu"], math.sqrt(nu) / s, delta=1e-7)

    def test_jacobian_poisson_equals_model_spec(self):
        _, ms = cli({"form": "model-spec", "model": counting_card(4.0, 30.0, "lognormal", 0.2)})
        spec = {"form": "jacobian-poisson", "parameters": ["mu", "nb"], "jacobian": [[4.0, 30.0 * math.log1p(0.2)]],
                "expected": [34.0], "priors": {"nb": 1.0}}
        code, jp = cli(spec)
        self.assertEqual(code, 0, jp)
        self.assertAlmostEqual(jp["marginal_errors"]["mu"] / ms["marginal_errors"]["mu"], 1.0, delta=1e-6)

    def test_asimov_quadratic_single_bin(self):
        s, b = 3.0, 2.0
        nu = s + b
        r = math.sqrt(nu)
        want = max(abs(d - 0.5) / 0.5 for d in (r - nu * math.log1p(1 / r), -r - nu * math.log1p(-1 / r)))
        code, out = cli({"form": "model-spec", "model": counting_card(s, b)})
        self.assertEqual(code, 3)
        self.assertAlmostEqual(out["asimov_quadratic"]["deviation"], want, delta=1e-6)
        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])

    def test_exposure_projection_matches_project_uncertainty(self):
        PU = load_script("project_uncertainty")
        s, b, w = 5.0, 40.0, 0.1
        nu, bl = s + b, b * math.log1p(w)
        code, out = cli({"form": "model-spec", "model": counting_card(s, b, "lognormal", w)}, "--poi", "mu",
                        "--k", "1,4,25")
        self.assertIn(code, (0, 3))
        model = {"stat": 0.0, "systematics": [{"name": "x", "scaling": "mixed", "a": bl / s, "b": math.sqrt(nu) / s,
                                               "grows": False}]}
        model2 = {"stat": math.sqrt(nu) / s, "systematics": [{"name": "x", "scaling": "floor", "sigma": bl / s,
                                                               "grows": False}]}
        for row in out["projections"]:
            want = PU.project(model2, row["k"])["total"]
            self.assertAlmostEqual(row["marginal_errors"]["mu"] / want, 1.0, delta=1e-6)
            self.assertAlmostEqual(PU.systematic_at(model["systematics"][0], 1.0), PU.project(model2, 1.0)["total"])
        _, plain = cli({"form": "model-spec", "model": counting_card(s, b)}, "--k", "4")
        self.assertAlmostEqual(plain["projections"][0]["marginal_errors"]["mu"],
                               PU.project({"stat": math.sqrt(nu) / s, "systematics": []}, 4.0)["total"], delta=1e-7)


class Consolidation(unittest.TestCase):
    """degeneracy.fisher_screen and core/simcal/identify.measures call core/stats/fisher.py (moved unchanged)."""

    def test_degeneracy_screen_is_the_core_screen(self):
        dg = load_script("degeneracy")
        f = np.array([[4.0, 1.9999], [1.9999, 1.0]])
        a = dg.fisher_screen(f, ["x", "y"], np.array([2.0, 2.0]))
        b = FI.eigen_screen(f, ["x", "y"], np.array([2.0, 2.0]))
        self.assertEqual(json.dumps(a[1]), json.dumps(b[1]))
        self.assertEqual(a[0], b[0])
        self.assertEqual(len(a[2]), len(b[2]))

    def test_identify_measures_is_the_core_measures(self):
        try:
            from core.simcal import identify
        except ImportError as exc:  # SciPy missing
            self.skipTest(str(exc))
        cov = np.array([[1.0, 0.3, 0.1], [0.3, 2.0, -0.4], [0.1, -0.4, 0.5]])
        self.assertEqual(identify.measures(cov, [1.0, 2.0, 3.0]), FI.correlation_measures(cov, [1.0, 2.0, 3.0]))

    def test_forecast_identifiability_and_information_gain(self):
        spec = line_spec([0.0, 1.0, 2.0], [1.0, 1.0, 1.0], prior_ranges={"a": [-10.0, 10.0], "b": [-6.0, 6.0]})
        code, out = cli(spec)
        self.assertEqual(code, 0)
        sp = {"a": 20 / math.sqrt(12), "b": 12 / math.sqrt(12)}
        for n in ("a", "b"):
            self.assertAlmostEqual(out["information_gain"][n], out["marginal_errors"][n] / sp[n], delta=1e-12)
        self.assertAlmostEqual(out["identifiability"]["lambda_min"], 1 - abs(out["correlation"][0][1]), delta=1e-12)


class ToyComparison(unittest.TestCase):
    """The run-time comparison with toys at small N (behaviour; seeds outside the study stream)."""

    def test_linear_model_toys_agree(self):
        xs = [0.5, 1.0, 2.0, 3.5, 5.0]
        cov = eye(5, 0.4)
        code, out = cli({"form": "model-spec", "model": chi2_line_doc(), "dataset": {"x": xs, "cov": cov}},
                        "--toys", "1500", "--seed", "91")
        self.assertEqual(code, 0, out.get("error"))
        comp = out["toy_comparison"]
        self.assertEqual(comp["verdict"], "holds")
        self.assertEqual(comp["ensemble"], "plug-in")
        self.assertEqual(out["forecast_errors_from"], "fisher")
        names = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual(names["ensemble-consistency"]["result"], "pass")
        self.assertEqual(names["asimov-quadratic"]["result"], "pass")

    def test_boundary_model_switches_to_toys(self):
        card = counting_card(5.0, 1.0)
        doc = {**card, "schema": "model-spec/1",
               "parameters": [{"name": "mu", "role": "poi", "init": 0.2, "lower": 0.0}],
               "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}
        code, out = cli({"form": "model-spec", "model": doc}, "--toys", "400", "--seed", "92", "--poi", "mu")
        comp = out["toy_comparison"]
        self.assertEqual(comp["verdict"], "fails", comp)
        self.assertEqual(out["forecast_errors_from"], "toys")
        self.assertAlmostEqual(out["forecast_errors"]["mu"], comp["parameters"]["mu"]["toy_sd"])
        item = next(i for i in out["assumption_ledger"] if i["name"] == "asimov-quadratic")
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]),
                         ("fail", "method-switched", "toy-spread"))
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["expected_relative_uncertainty"], comp["parameters"]["mu"]["toy_sd"] / 0.2)

    def test_too_few_toys_is_undecided(self):
        code, out = cli({"form": "model-spec", "model": counting_card(3.0, 2.0)}, "--toys", "20", "--seed", "93")
        self.assertEqual(code, 3)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("calibration-undecided", out["incomplete_reasons"])

    def test_failed_toy_fits_fail_the_run(self):
        # one toy count n = 0 with an unbounded mu leaves the fit at the edge of the domain (nu = 0): failed fits
        code, out = cli({"form": "model-spec", "model": counting_card(3.0, 2.0)}, "--toys", "300", "--seed", "7",
                        applicability={"overrides": [{"condition": "toy-fit-failures", "value": 0.0,
                                                      "justification": "test: no failed fit tolerated"}]})
        self.assertGreater(out["toy_comparison"]["failed_fits"], 0)
        self.assertEqual((code, out["status"]), (1, "failed"))

    def test_spread_and_rule_arithmetic(self):
        x = [0.0, 1.0, 2.0, 3.0, 4.0]
        sp = FI.spread_from_sums(FI.moment_sums(x))
        self.assertAlmostEqual(sp["sd"], math.sqrt(2.5))
        self.assertAlmostEqual(sp["kurtosis"], 1.7)  # m4 / m2^2 = 6.8 / 4
        merged = {k: a + b for (k, a), b in zip(FI.moment_sums(x[:2]).items(), FI.moment_sums(x[2:]).values())}
        self.assertEqual(merged, FI.moment_sums(x))
        rule = FI.approximation_rule(1.0, {"sd": 1.25, "rel_se": 0.01}, 0.1, m=4)
        self.assertEqual(rule["verdict"], "fails")
        self.assertAlmostEqual(rule["delta"], -0.2)
        self.assertEqual(FI.approximation_rule(1.0, {"sd": 1.05, "rel_se": 0.01}, 0.1)["verdict"], "holds")
        self.assertEqual(FI.approximation_rule(1.0, {"sd": 1.05, "rel_se": 0.05}, 0.1)["verdict"], "undecided")


def bounded_counting_doc(s, b, init, upper=None, lower=0.0):
    par = {"name": "mu", "role": "poi", "init": init}
    if lower is not None:
        par["lower"] = lower
    if upper is not None:
        par["upper"] = upper
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [0]}],
            "samples": [{"name": "s", "channel": "c", "yields": [s], "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": [b], "modifiers": []}], "constraints": [],
            "parameters": [par],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}


class BoundaryToys(unittest.TestCase):
    """theta0 on or near a bound with --toys (review r1 B1, r2 B1-r2): toy fits run in u = x / sigma (sigma the Fisher
    conditional error, not centred), start one error inside a lower or upper bound, and accept a boundary minimum only
    by a KKT test in error units shifted to the bound. Oracle: the bounded MLE of one Poisson bin, clip((n - b) / s,
    lo, hi), at sigma from 1 to 1e5 and at 1e8 counts. Seeds 4243-4249 (not study); 40 toys each (fast tier)."""

    def toy_estimates_against_closed_form(self, s, b, init, seed, upper=None, n_toys=40):
        from core.stats.toy_ensemble import rng_factory_for, toy_seed
        ff = load_script("fisher_forecast")
        prob, _ = ff.build({"form": "model-spec", "model": bounded_counting_doc(s, b, init, upper)})
        est, fails, kind, _, _ = ff.run_toys(prob, n_toys, seed, [None])
        self.assertEqual(fails, 0, (s, b, init, upper))
        gen = prob.model.toy_generator(kind, prob.toy[2])
        make = rng_factory_for(prob.model.rng)
        sigma = math.sqrt(init * s + b) / s
        for i, e in enumerate(est):
            toy = gen(make(toy_seed(seed, i)), i)
            n = (toy.main["observed"] if isinstance(toy.main, dict) else list(toy.main))[0]
            want = max(0.0, (n - b) / s)
            if upper is not None:
                want = min(want, upper)
            self.assertLess(abs(e[0] - want) / sigma, 0.01, (s, b, i, n, e[0], want))
            if want in (0.0, upper):            # on the bound, or a converged fit within 1e-4 errors of it
                self.assertLess(abs(e[0] - want) / sigma, 1e-4, (s, b, i, n, e[0], want))

    def test_theta0_on_lower_bound_estimates_equal_the_bounded_mle(self):
        self.toy_estimates_against_closed_form(5.0, 25.0, 0.0, 4243)

    def test_wide_unit_parameter_no_false_boundary_acceptance(self):
        self.toy_estimates_against_closed_form(0.001, 1.0e4, 0.0, 4244)      # sigma_mu = 1e5
        self.toy_estimates_against_closed_form(0.01, 1.0e4, 5000.0, 4245)    # sigma_mu = 1e4, theta0 inside

    def test_high_statistics_fits_do_not_stall(self):
        self.toy_estimates_against_closed_form(1.0e8, 0.0, 1.0, 4248)        # 1e8 counts, theta0 / sigma = 1e4

    def test_upper_bound(self):
        self.toy_estimates_against_closed_form(5.0, 25.0, 1.0, 4249, upper=1.0)    # theta0 on the upper bound
        self.toy_estimates_against_closed_form(5.0, 25.0, 0.5, 4250, upper=1.0)    # upper bound 0.5 sigma above
        self.toy_estimates_against_closed_form(5.0, 25.0, 0.0, 4251, upper=0.5)    # on lower, upper 0.5 sigma above

    def per_toy_against_closed_form(self, s, b, init, seed, n_toys, lower=0.0, upper=None):
        """Toy by toy (run_toys with one toy at index i): the failures, and the estimates more than 0.01 sigma from
        the bounded MLE clip((n - b) / s, lower, upper)."""
        from core.stats.toy_ensemble import rng_factory_for, toy_seed
        ff = load_script("fisher_forecast")
        prob, _ = ff.build({"form": "model-spec", "model": bounded_counting_doc(s, b, init, upper, lower)})
        sigma = math.sqrt(max(init * s + b, 1e-300)) / s
        gen = prob.model.toy_generator(ff.TOY_KIND[prob.family], prob.toy[2])
        make = rng_factory_for(prob.model.rng)
        fails, off = 0, []
        for i in range(n_toys):
            est, nf, *_ = ff.run_toys(prob, 1, seed, [None], start=i)
            fails += nf
            if est:
                toy = gen(make(toy_seed(seed, i)), i)
                n = (toy.main["observed"] if isinstance(toy.main, dict) else list(toy.main))[0]
                want = (n - b) / s
                want = want if lower is None else max(want, lower)
                want = want if upper is None else min(want, upper)
                if abs(est[0][0] - want) / sigma > 0.01:
                    off.append((i, est[0][0], want))
        return fails, off

    def test_bounds_whose_error_unit_round_trip_is_inexact(self):
        # (1.313 / sigma) * sigma and (0.753 / sigma) * sigma are one ulp outside the bound (review r3 B1-r3.1)
        for lo, hi, init in ((1.313, None, 1.313), (None, 0.753, 0.753)):
            fails, off = self.per_toy_against_closed_form(5.0, 25.0, init, 4252, 20, lower=lo, upper=hi)
            self.assertEqual((fails, off), (0, []), (lo, hi))

    def test_unresolved_minima_fail_and_are_never_accepted_off(self):
        # sigma_mu = 1e4 at 1e8 background counts, and 1e10 counts with theta0 on the bound: the stencil is below the
        # rounding of -ln L near theta0 (review r3 B1-r3.2); failures are allowed, wrong estimates are not
        for s, b, lo in ((1.0, 1.0e8, None), (1.0e8, 1.0e10, 0.0)):
            fails, off = self.per_toy_against_closed_form(s, b, 0.0, 4253, 8, lower=lo)
            self.assertEqual(off, [], (s, b))

    def test_kkt_in_error_units_refuses_an_interior_minimum(self):
        ff = load_script("fisher_forecast")
        fit = SimpleNamespace(ok=False)
        for bound in (0.0, -5000.0):              # the bound 0 or 5000 errors from 0 (the step does not grow)
            for delta in (1e-3, 0.1, 2.0):        # the minimum delta errors inside the bound u >= bound
                for off in (0.0, 1e7):
                    def f(u, delta=delta, off=off, bound=bound):
                        return (math.inf if u[0] < bound else
                                off + 0.5 * ((u[0] - bound - delta) ** 2 + (u[1] - 1) ** 2))
                    fit.x, fit.fval = [bound, 0.0], f([bound, 0.0])
                    got = ff._boundary_minimum(f, fit, [(bound, None), (None, None)])
                    if got is not None:           # only the inward retry may accept, and then at the interior minimum
                        self.assertAlmostEqual(got[0] - bound, delta, delta=1e-3 * max(1.0, delta), msg=(bound, delta))

                    def g(u, delta=delta, off=off, bound=bound):   # true minimum beyond the bound: accepted on it
                        return (math.inf if u[0] < bound else
                                off + 0.5 * ((u[0] - bound + delta) ** 2 + (u[1] - 1) ** 2))
                    fit.x, fit.fval = [bound, 0.0], g([bound, 0.0])
                    got = ff._boundary_minimum(g, fit, [(bound, None), (None, None)])
                    self.assertIsNotNone(got)
                    self.assertEqual(got[0], bound)
                    self.assertAlmostEqual(got[1], 1.0, delta=1e-4)

    def test_cli_theta0_on_bound_returns_json(self):
        for s in (5.0, 0.001):
            code, out = cli({"form": "model-spec", "model": bounded_counting_doc(s, 1.0e4 if s < 1 else 25.0, 0.0)},
                            "--toys", "40", "--seed", "4246", "--poi", "mu")
            self.assertIn(code, (0, 1, 3), out)
            comp = out["toy_comparison"]
            self.assertEqual(comp["failed_fits"], 0, comp)
            self.assertEqual(comp["verdict"], "fails")            # the bound halves the spread
            self.assertEqual(out["forecast_errors_from"], "toys")

    def test_no_toy_spread_is_undecided_not_rejected(self):
        code, out = cli({"form": "model-spec", "model": bounded_counting_doc(1.0, 0.001, 0.0)},
                        "--toys", "20", "--seed", "4247", "--poi", "mu")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["toy_comparison"]["verdict"], "undecided")
        self.assertIn("no toy spread", out["toy_comparison"]["parameters"]["mu"]["note"])


class CovarianceFixedConvention(unittest.TestCase):
    """Review r1 B3: one convention for every Gaussian form. The given covariance (covariance, dataset.cov) is the
    total at k = 1, covariance_fixed the part of it that stays: at k, (C - C_fixed) / k + C_fixed."""

    def test_linear_and_model_spec_forms_agree(self):
        xs, sig = [0.5, 1.0, 2.0, 3.5], [0.3, 0.4, 0.2, 0.5]
        cov = eye(4)
        for i, s_ in enumerate(sig):
            cov[i][i] = s_ * s_
        cf = [[0.5 * cov[i][j] for j in range(4)] for i in range(4)]
        _, plain = cli(line_spec(xs, sig, covariance_fixed=0), "--k", "1,4")
        _, lin = cli(line_spec(xs, sig, covariance_fixed=cf), "--k", "1,4")
        code, ms = cli({"form": "model-spec", "model": chi2_line_doc(), "dataset": {"x": xs, "cov": cov},
                        "covariance_fixed": cf}, "--k", "1,4")
        self.assertIn(code, (0, 3), ms)
        for n in ("a", "b"):
            self.assertAlmostEqual(lin["marginal_errors"][n] / plain["marginal_errors"][n], 1.0, delta=1e-12)
            self.assertAlmostEqual(lin["projections"][0]["marginal_errors"][n] / plain["marginal_errors"][n], 1.0,
                                   delta=1e-12)
            # half the covariance stays: sigma(k) = sigma(1) sqrt(0.5 / k + 0.5) for a scaled diagonal covariance
            want = plain["marginal_errors"][n] * math.sqrt(0.5 / 4 + 0.5)
            self.assertAlmostEqual(lin["projections"][1]["marginal_errors"][n] / want, 1.0, delta=1e-10)
            self.assertAlmostEqual(ms["projections"][1]["marginal_errors"][n] / want, 1.0, delta=1e-7)
            self.assertAlmostEqual(ms["marginal_errors"][n] / lin["marginal_errors"][n], 1.0, delta=1e-7)

    def test_boolean_covariance_fixed_is_refused_in_every_form(self):
        xs, sig = [0.5, 1.0, 2.0], [0.3, 0.4, 0.2]
        code, out = cli(line_spec(xs, sig, covariance_fixed=False), "--k", "4")
        self.assertEqual(code, 2, out)
        code, out = cli({"form": "model-spec", "model": chi2_line_doc(), "dataset": {"x": xs, "cov": eye(3, 0.3)},
                         "covariance_fixed": False}, "--k", "4")
        self.assertEqual(code, 2, out)


class NegativeBenchmarks(unittest.TestCase):
    def test_rejections(self):
        good = line_spec([0.0, 1.0, 2.0], [1.0, 1.0, 1.0])
        bad = {
            "no form": {k: v for k, v in good.items() if k != "form"},
            "unknown form": {**good, "form": "quadratic"},
            "wrong columns": {**good, "parameters": ["a", "b", "c"]},
            "not positive definite": {**good, "covariance": [[1.0, 2.0, 0.0], [2.0, 1.0, 0.0], [0.0, 0.0, 1.0]]},
            "asymmetric": {**good, "covariance": [[1.0, 0.5, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]},
            "duplicate names": {**good, "parameters": ["a", "a"]},
            "non-finite": {**good, "design_matrix": [[1.0, "x"], [1.0, 1.0], [1.0, 2.0]]},
            "zero expectation": {"form": "jacobian-poisson", "parameters": ["m"], "jacobian": [[1.0]],
                                 "expected": [0.0]},
            "unsupported family": {"form": "model-spec", "model": {**counting_card(), "schema": "model-spec/1",
                                   "parameters": [{"name": "mu", "role": "poi", "init": 1.0}],
                                   "nll": {"family": "binned-poisson-bb", "implementation":
                                           {"kind": "builtin", "ref": "binned-poisson-bb"}}}},
            "theta0 outside bounds": {"form": "model-spec", "model": counting_card(3.0, 2.0, "poisson"),
                                      "theta0": {"nb": -1.0}},
            "unknown prior": {**good, "priors": {"zz": 1.0}},
            "bad prior range": {**good, "prior_ranges": {"a": [1.0, 1.0]}},
        }
        for name, spec in bad.items():
            with self.subTest(name):
                code, out = cli(spec)
                self.assertEqual((code, out["status"]), (2, "rejected"), out)
        cases = [((good, "--poi", "zz"), "poi"), ((good, "--toys", "100", "--seed", "1"), "model-spec"),
                 ((good, "--k", "4"), "covariance_fixed"), ((good, "--k", "0"), "exposure"),
                 (({"form": "model-spec", "model": counting_card()}, "--toys", "100"), "--seed"),
                 ((good, "--tau-approx", "1.5"), "tau"), ((good, "--toys", "5", "--seed", "1"), "toys")]
        for args, word in cases:
            with self.subTest(args[1:]):
                code, out = cli(*args)
                self.assertEqual(code, 2, out)
                self.assertIn(word, out["error"])
        code, out = cli(good, applicability={"overrides": [{"condition": "fisher-nondegenerate", "value": 1}]})
        self.assertEqual(code, 2)

    def test_missing_spec_file(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "forecast", "--spec", "/nonexistent/spec.json"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 2)
        self.assertEqual(json.loads(res.stdout)["status"], "rejected")


class LabelsAndLedger(unittest.TestCase):
    def test_projection_reaches_the_artifact_and_fails_the_gate(self):
        code, out = cli(line_spec([0.0, 1.0, 2.0], [1.0, 1.0, 1.0], theta0={"a": 1.0, "b": 2.0}), "--poi", "b")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="likelihood-only", construction=None, test_statistic=None,
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["asimov"], backend=None, poi=["b"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="unc5", objective="UNC-5",
                            created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertIn("projection", art["status"])
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate
        gate = publication_gate(art)
        self.assertEqual(gate["status"], "failed")
        self.assertIn("gate.projection", json.dumps(gate))

    def test_expected_precision_read_back_by_design_estimates(self):
        """hep-detector's design evaluation: fisher_forecast -> result_artifact (asimov) -> precision-from-result."""
        spec = {"form": "model-spec", "model": counting_card(30.0, 100.0, "lognormal", 0.05)}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            (p / "spec.json").write_text(json.dumps(spec))
            fo = subprocess.run([sys.executable, str(SCRIPT), "forecast", "--spec", str(p / "spec.json"), "--poi", "mu"],
                                capture_output=True, text=True, timeout=120)
            out = json.loads(fo.stdout)
            self.assertEqual(fo.returncode, 0, out)
            (p / "fc.json").write_text(fo.stdout)
            ra = subprocess.run([sys.executable, str(SCRIPTS / "result_artifact.py"), "--paradigm", "likelihood-only",
                                 "--cli-output", str(p / "fc.json"), "--poi", "mu", "--label", "asimov",
                                 "--artifact-id", "unc5-forecast", "--out", str(p / "result.json")],
                                capture_output=True, text=True, timeout=120)
            self.assertEqual(ra.returncode, 0, ra.stdout + ra.stderr)
            de = subprocess.run([sys.executable, str(ROOT / "skills" / "hep-detector" / "scripts" / "design_estimates.py"),
                                 "precision-from-result", "--result", str(p / "result.json")],
                                capture_output=True, text=True, timeout=120)
            self.assertEqual(de.returncode, 0, de.stdout)
            got = json.loads(de.stdout)["expected_relative_uncertainty"]
            self.assertAlmostEqual(got, out["expected_relative_uncertainty"], delta=1e-12)
            art = json.loads((p / "result.json").read_text())
            self.assertEqual(sorted(art["status"]), ["asimov", "projection"])

    def test_threshold_override_is_recorded(self):
        app = {"overrides": [{"condition": "asimov-quadratic", "value": 0.6, "justification": "test override"}]}
        code, out = cli({"form": "model-spec", "model": counting_card(3.0, 2.0)}, applicability=app)
        self.assertEqual(code, 0)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "asimov-quadratic")
        self.assertEqual((item["result"], item["override"]["value"]), ("pass", 0.6))

    def test_jacobian_forms_leave_linearity_not_checked_and_warn_at_low_counts(self):
        spec = {"form": "jacobian-poisson", "parameters": ["m"], "jacobian": [[2.0]], "expected": [3.0]}
        code, out = cli(spec)
        self.assertEqual(code, 0)
        items = {i["name"]: i for i in out["assumption_ledger"]}
        self.assertEqual(items["asimov-quadratic"]["result"], "not-checked")
        self.assertEqual((items["expected-counts"]["result"], items["expected-counts"]["action"]), ("fail", "warned"))
        self.assertTrue(any(w.startswith("expected-counts") for w in out["warnings"]))


class MetamorphicAndFaults(unittest.TestCase):
    def test_reparametrization_and_permutation(self):
        xs, sig = [0.0, 1.0, 3.0, 4.0], [1.0, 2.0, 1.0, 0.5]
        _, base = cli(line_spec(xs, sig))
        c = 7.0
        spec = line_spec(xs, sig)
        spec["design_matrix"] = [[1.0, x / c] for x in xs]          # b' = c b
        _, scaled = cli(spec)
        self.assertAlmostEqual(scaled["marginal_errors"]["b"], c * base["marginal_errors"]["b"], delta=1e-10)
        self.assertAlmostEqual(scaled["marginal_errors"]["a"], base["marginal_errors"]["a"], delta=1e-12)
        perm = line_spec(xs, sig)
        perm["parameters"] = ["b", "a"]
        perm["design_matrix"] = [[x, 1.0] for x in xs]
        _, p = cli(perm)
        for n in ("a", "b"):
            self.assertAlmostEqual(p["marginal_errors"][n], base["marginal_errors"][n], delta=1e-12)

    def test_doubling_the_exposure(self):
        code, out = cli({"form": "jacobian-poisson", "parameters": ["m", "n"], "jacobian": [[1.0, 2.0], [3.0, 1.0]],
                         "expected": [50.0, 80.0]}, "--k", "2")
        self.assertEqual(code, 0)
        for n in ("m", "n"):
            self.assertAlmostEqual(out["projections"][0]["marginal_errors"][n] * math.sqrt(2),
                                   out["marginal_errors"][n], delta=1e-12)

    def test_degenerate_direction_warns_and_gives_no_marginal(self):
        spec = {"form": "linear-gaussian", "parameters": ["a", "b"], "design_matrix": [[1.0, 2.0], [2.0, 4.0]],
                "covariance": eye(2)}
        code, out = cli(spec)
        self.assertEqual(code, 0)
        self.assertIsNone(out["marginal_errors"])
        self.assertEqual(len(out["degenerate_directions"]), 1)
        v = out["degenerate_directions"][0]
        self.assertAlmostEqual(abs(v["a"] / v["b"]), 2.0, delta=1e-9)   # a + 2 b is measured, 2 a - b is not
        item = next(i for i in out["assumption_ledger"] if i["name"] == "fisher-nondegenerate")
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        out_prior = cli({**spec, "priors": {"b": 1.0}})[1]
        self.assertIsNotNone(out_prior["marginal_errors"])

    def test_prior_box_screen(self):
        spec = line_spec([0.0, 1.0], [10.0, 10.0], prior_ranges={"a": [-1.0, 1.0], "b": [-1.0, 1.0]})
        code, out = cli(spec)
        self.assertGreaterEqual(len(out["degenerate_directions"]), 1)   # sigma beyond half the prior box
        self.assertIsNotNone(out["marginal_errors"])

    def test_boundary_theta0_needs_calibration(self):
        doc = {**counting_card(5.0, 1.0), "schema": "model-spec/1",
               "parameters": [{"name": "mu", "role": "poi", "init": 0.0, "lower": 0.0}],
               "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                       "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}
        code, out = cli({"form": "model-spec", "model": doc})
        self.assertEqual(code, 3)
        item = next(i for i in out["assumption_ledger"] if i["name"] == "asimov-quadratic")
        self.assertEqual(item["result"], "fail")

    def test_near_singular_covariance_is_used_not_repaired(self):
        e = 1e-9
        spec = {"form": "linear-gaussian", "parameters": ["m"], "design_matrix": [[1.0], [1.0]],
                "covariance": [[1.0, 1.0 - e], [1.0 - e, 1.0]]}
        code, out = cli(spec)
        self.assertEqual(code, 0)
        self.assertAlmostEqual(out["marginal_errors"]["m"], math.sqrt(1 - e / 2), delta=1e-6)


if __name__ == "__main__":
    unittest.main()
