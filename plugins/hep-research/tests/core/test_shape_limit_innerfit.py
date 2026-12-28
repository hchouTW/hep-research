"""FIX-SHAPE-LIMIT-INNERFIT (sci-fix SHAPE-NUISANCE-BOUND): a fit of the shape model whose minimum lies where a linear
normalization factor 1 + sigma theta reaches 0 (the lower end of its domain; a Gaussian or gamma constraint allows it)
stopped against that edge with the interior verdict failed (invalid_domain_nearby: its central differences leave the
domain), so shape-limit --cls-toys runs on the one-bin card P of T2-F2 were incomplete. _ShapeModel._edge_fit places
the nuisance on its bound, refits the other parameters there and accepts the point only under the first- and
second-order KKT conditions (fit_diagnostics.boundary_minimum); every other failure stays a failure.

Regression inputs: card P of T2-F2 recentered on smoke draws toy_seed(202665901, j), j = 8 and 13 (outside every study
stream), whose inner toys failed at the parent commit d747843ae (15 and 26 failed toys at --cls-toys 300); the inner
toy data below are two of those failed toys. Oracles are closed forms: with the background factor at 0 and n events,
-ln L = mu s - n log(mu s) + const + (theta - a)^2 / 2."""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats.fit_diagnostics import FitResult, newton_fit  # noqa: E402

CARD_J8 = {"bins": [{"n": 2, "b": 2.3748260704907205, "s": 1.0}],
           "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.25265008139144246}]}
SEED_J8 = 635995923335027489
CARD_J13 = {"bins": [{"n": 9, "b": 1.9441011072538004, "s": 1.0}],
            "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.30862592370391084}]}
# a failed conditional fit (toy of j = 8) and a failed global fit (toy of j = 13) at the parent commit
COND_TOY = {"mu": 0.8847119872458439, "ns": [0], "aux": [-3.5457100120019414]}
GLOB_TOY = {"ns": [5], "aux": [-3.262379881460295]}
# observed data whose global fit ends on mu = 0 with the background factor at 0 (the mu = 0 branch with a nuisance bound)
STUDIES = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "FIX-SHAPE-LIMIT-INNERFIT"
SMOKE_SEED = 202665911   # outside the study stream 202665101-202665103
EDGE_OBS = {"bins": [{"n": 0, "b": 3.0, "s": 1.0}],
            "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.9}]}


def edge_of(sigma):
    """The smallest float theta with 1 + sigma theta > 0, computed here independently of the module."""
    t = -1.0 / sigma
    while not 1.0 + sigma * t > 0.0:
        t = math.nextafter(t, math.inf)
    return t


def shape_model(doc):
    bins, nuis, chol = ll._load_shape(doc)
    return ll._ShapeModel(bins, nuis, chol)


def run_cli(args, doc):
    with tempfile.TemporaryDirectory() as scratch_dir:
        path = Path(scratch_dir) / "card.json"
        path.write_text(json.dumps(doc))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = ll.main([args[0], "--input", str(path), *args[1:]])
    return code, json.loads(out.getvalue())


class FactorEdge(unittest.TestCase):
    def test_edge_is_the_smallest_positive_factor(self):
        for d in ({"kind": "background_norm", "prior": "gaussian", "sigma": 0.30862592370391084},
                  {"kind": "signal_norm", "prior": "gamma", "sigma": 0.3},
                  {"kind": "background_norm", "prior": "gaussian", "sigma": 0.2}):
            t = ll._factor_edge(d)
            self.assertGreater(1.0 + d["sigma"] * t, 0.0)
            self.assertLessEqual(1.0 + d["sigma"] * math.nextafter(t, -math.inf), 0.0)

    def test_no_edge_for_other_nuisances(self):
        self.assertIsNone(ll._factor_edge({"kind": "background_norm", "prior": "lognormal", "sigma": 0.2}))
        self.assertIsNone(ll._factor_edge({"kind": "background_norm", "prior": "gaussian", "hi": 1.3, "lo": 0.7,
                                           "interpolation": "code0"}))
        self.assertIsNone(ll._factor_edge({"kind": "background_shape", "up": [1.0], "down": [1.0]}))


class Oracle(unittest.TestCase):
    """The fits that failed at the parent commit now converge on the bound, at the closed-form minimum (analytic
    oracle; only the API of the parent is used, so the parent fails these tests by assertion)."""

    def test_conditional_fit_on_the_background_bound(self):
        m = shape_model(CARD_J8)
        mu, ns, aux = COND_TOY["mu"], COND_TOY["ns"], COND_TOY["aux"]
        plain = newton_fit(lambda x: m.nll(mu, x, ns, aux), [0.0])
        self.assertFalse(plain.ok)                                   # the interior verdict fails here
        self.assertIn("invalid_domain_nearby", plain.reasons)
        m.log.context = "toy"
        th, val = m.cond(mu, ns, aux)
        self.assertEqual(m.log.failures("toy"), 0)
        edge = edge_of(CARD_J8["nuisances"][0]["sigma"])
        self.assertEqual(th, [edge])
        # n = 0: -ln L = mu s + b f + (theta - a)^2 / 2, f = 1 + sigma theta below 1e-15 on the bound
        self.assertAlmostEqual(val, mu + 0.5 * (edge - aux[0]) ** 2, delta=1e-12)
        # the bound is a minimum: the derivative into the domain, b sigma + (theta - a), is positive
        self.assertGreater(2.3748260704907205 * 0.25265008139144246 + edge - aux[0], 0.1)

    def test_global_fit_on_the_background_bound(self):
        m = shape_model(CARD_J13)
        ns, aux = GLOB_TOY["ns"], GLOB_TOY["aux"]
        m.log.context = "toy"
        mu_hat, th, val = m.glob(ns, aux)
        self.assertEqual(m.log.failures("toy"), 0)
        edge = edge_of(CARD_J13["nuisances"][0]["sigma"])
        self.assertEqual(list(th), [edge])
        self.assertAlmostEqual(mu_hat, 5.0, delta=1e-3)               # background 0: mu-hat = n / s
        exact = 5.0 - 5.0 * math.log(5.0) + 0.5 * (edge - aux[0]) ** 2
        self.assertAlmostEqual(val, exact, delta=1e-7)

    def test_mu_zero_branch_with_the_nuisance_on_its_bound(self):
        m = shape_model(EDGE_OBS)
        mu_hat, th, val = m.glob(m.n, m.aux_obs())
        self.assertEqual(m.log.failures("observed"), 0)
        self.assertEqual((mu_hat, list(th)), (0.0, [edge_of(0.9)]))
        self.assertAlmostEqual(val, 0.5 / 0.81, delta=1e-12)          # n = 0, mu = 0, f = 0: (1 / sigma)^2 / 2
        self.assertEqual(sum(m.log.summary()["observed"].get("boundary_minima", {}).values()), 1)

    def test_wide_gaussian_limit_is_ok_and_unchanged(self):
        # tests/core/test_stats_likelihood_limits.py PriorTests with the background width 0.7: 17 observed fits at
        # large mu failed against the bound at the parent (status failed); the limit itself is the parent's value
        d = {"bins": [{"n": 4, "b": 3.0, "s": 1.0}, {"n": 9, "b": 7.0, "s": 2.0}, {"n": 14, "b": 13.0, "s": 1.5},
                      {"n": 6, "b": 6.0, "s": 0.5}], "cl": 0.95,
             "nuisances": [{"name": "bkg_norm", "kind": "background_norm", "sigma": 0.7, "prior": "gaussian"},
                           {"name": "sig_norm", "kind": "signal_norm", "sigma": 0.1, "prior": "gaussian"}]}
        out = ll.shape_limit(d, 0.95, 0, 1)
        self.assertEqual(out["fit_diagnostics"]["observed"]["failed"], 0)
        self.assertEqual(out["status"], "ok")
        self.assertAlmostEqual(out["asymptotic_observed_upper_limit"] / 4.741938550901152, 1.0, delta=1e-9)   # the search end


try:
    import scipy.optimize as sopt
except ImportError:   # optional: the independent minimizer needs SciPy
    sopt = None


@unittest.skipIf(sopt is None, "needs SciPy")
class IndependentMinimizer(unittest.TestCase):
    """Independent implementation: SciPy's bounded minimizers over the closed domain (factor >= 0, mu >= 0) from
    several starts find the same minimum, on the bound."""

    def wrap(self, f):
        return lambda v: (lambda r: r if math.isfinite(r) else 1e300)(f(list(v)))

    def test_conditional_fit_matches_bounded_scalar_search(self):
        m = shape_model(CARD_J8)
        mu, ns, aux = COND_TOY["mu"], COND_TOY["ns"], COND_TOY["aux"]
        edge = edge_of(CARD_J8["nuisances"][0]["sigma"])
        g = self.wrap(lambda x: m.nll(mu, x, ns, aux))
        ref = min((sopt.minimize_scalar(lambda t: g([t]), bounds=(edge, edge + w), method="bounded",
                                        options={"xatol": 1e-12}) for w in (0.5, 2.0, 20.0)), key=lambda o: o.fun)
        m.log.context = "toy"
        th, val = m.cond(mu, ns, aux)
        self.assertEqual(m.log.failures("toy"), 0)
        self.assertLess(abs(float(ref.x) - edge), 1e-6)
        self.assertLessEqual(val, float(ref.fun) + 1e-12)               # not above the reference
        self.assertAlmostEqual(val, float(ref.fun), delta=1e-7)         # its bounded search stops within xatol

    def test_global_fit_matches_a_bounded_quasi_newton_search(self):
        m = shape_model(CARD_J13)
        ns, aux = GLOB_TOY["ns"], GLOB_TOY["aux"]
        edge = edge_of(CARD_J13["nuisances"][0]["sigma"])
        g = self.wrap(lambda v: m.nll(v[0], v[1:], ns, aux))
        ref = min((sopt.minimize(g, [m0, t0], method="L-BFGS-B", bounds=[(0.0, None), (edge, None)],
                                 options={"ftol": 1e-15, "gtol": 1e-12})
                   for m0 in (0.5, 2.0, 5.0, 10.0) for t0 in (edge + 1e-6, edge + 1.0, 0.0)), key=lambda o: o.fun)
        m.log.context = "toy"
        mu_hat, th, val = m.glob(ns, aux)
        self.assertEqual(m.log.failures("toy"), 0)
        self.assertLess(abs(float(ref.x[1]) - edge), 1e-6)
        self.assertAlmostEqual(val, float(ref.fun), delta=1e-7)
        self.assertAlmostEqual(mu_hat, float(ref.x[0]), delta=1e-3)


# step-8 review r1 probe cards (`$HUB/.hepstats/tmp/review-FIX-SHAPE-LIMIT-INNERFIT-r1/probe.json`, probe seeds 777001)
PROBE_336 = {"doc": {"bins": [{"n": 0, "b": 0.962, "s": 0.548}, {"n": 3, "b": 5.311, "s": 1.592},
                              {"n": 2, "b": 5.939, "s": 0.45}],
                     "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.9, "prior": "gaussian"},
                                   {"name": "bn2", "kind": "background_norm", "sigma": 0.3, "prior": "gaussian"}]},
             "ns": [0, 3, 2], "aux": [0.4238251534139523, -1.796211673472789],
             "ref_f": 26.689805792735005}   # SciPy L-BFGS-B, 31 starts, at mu = 15: bn on its edge, bn2 interior
PROBE_215 = {"doc": {"bins": [{"n": 9, "b": 1.582, "s": 0.733}],
                     "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.7, "prior": "gaussian"},
                                   {"name": "sn", "kind": "signal_norm", "sigma": 0.5, "prior": "gaussian"}]},
             "ns": [9], "aux": [-2.6653880893522524, -4.135175127205891]}
PROBE_11 = {"doc": {"bins": [{"n": 1, "b": 0.625, "s": 1.382}, {"n": 0, "b": 1.791, "s": 1.84}],
                    "nuisances": [{"name": "bn", "kind": "background_norm", "sigma": 0.7, "prior": "gaussian"},
                                  {"name": "sn", "kind": "signal_norm", "sigma": 0.8, "prior": "gaussian"}]},
            "ns": [1, 0], "aux": [-2.543966799384396, -1.5615202098973255]}


class MultiFactorGuard(unittest.TestCase):
    """Two linear factors (review r1 C1): the lowest accepted edge placement is kept, and a global fit whose mu-hat
    runs away while a linear signal factor goes to 0 (no minimum) stays failed. At 14ac89744 these tests fail by
    assertion: it put the stopped fit's nearest factor on its edge and accepted a higher local point (t = 336), and
    it accepted mu-hat = 6419 (t = 215) and 155 (t = 11) as converged."""

    def test_two_background_norms_keep_the_lower_edge(self):
        m = shape_model(PROBE_336["doc"])
        th, val = m.cond(15.0, PROBE_336["ns"], PROBE_336["aux"])
        self.assertEqual(m.log.failures("observed"), 0)
        self.assertEqual(th[0], edge_of(0.9))                         # bn on its edge, not bn2
        self.assertGreater(1.0 + 0.3 * th[1], 0.4)
        self.assertAlmostEqual(val, PROBE_336["ref_f"], delta=1e-9)

    def assert_runaway_stays_failed(self, probe):
        m = shape_model(probe["doc"])
        m.glob(probe["ns"], probe["aux"])
        self.assertGreaterEqual(m.log.failures("observed"), 1)

    def test_runaway_mu_with_a_vanishing_signal_factor_stays_failed(self):
        self.assert_runaway_stays_failed(PROBE_215)

    def test_diverging_mu_two_bin_card_stays_failed(self):
        self.assert_runaway_stays_failed(PROBE_11)

    def test_mu_above_its_size_bound_is_rejected(self):
        # a converging but runaway mu on the bound: -ln L with its minimum at mu = 1e6, theta increasing into the domain
        m = shape_model(CARD_J8)
        edge = m.edge[0]
        f = lambda v: 1e-12 * (v[0] - 1e6) ** 2 + (v[1] - edge) if v[1] >= edge else ll.INVALID   # noqa: E731
        r = FitResult([1e6, edge + 1e-5], f([1e6, edge + 1e-5]), "failed", ["invalid_domain_nearby"])
        self.assertIsNot(m._edge_fit(f, r, 1), r)                     # no bound on mu: accepted
        self.assertIs(m._edge_fit(f, r, 1, 1e3), r)


class JointBoundBranch(unittest.TestCase):
    """Negative benchmark of _glob_from's mu = 0 branch with a nuisance on its bound (review r1 N2): the conditional
    fit at mu = 0 is accepted on the bound, but -ln L falls with mu there, so the joint KKT check fails and the
    failure is recorded."""

    def test_joint_kkt_failure_is_recorded(self):
        class Synthetic(ll._ShapeModel):
            def nll(self, mu, th, ns, aux):
                if not (math.isfinite(mu) and math.isfinite(th[0])) or mu < 0.0 or not 1.0 + 0.9 * th[0] > 0.0:
                    return ll.INVALID
                return (mu - 1.0) ** 2 + (th[0] - self.edge[0])
        bins, nuis, chol = ll._load_shape(EDGE_OBS)
        m = Synthetic(bins, nuis, chol)
        mu_hat, th, val = m._glob_from([0], [0.0], [-1.0, 0.0])      # an invalid start: the mu = 0 branch
        self.assertEqual((mu_hat, list(th)), (0.0, [m.edge[0]]))
        self.assertEqual(m.bound_minima["observed"]["parameters"], ["bn"])
        self.assertEqual(m.log.summary()["observed"]["reasons"], {"boundary_kkt_violated": 1})


class BoundCounts(unittest.TestCase):
    """The new output: valid minima on a nuisance bound, by context (fit_diagnostics nuisance_bound_minima)."""

    def test_counted_by_context_with_the_nuisance_name(self):
        m = shape_model(CARD_J8)
        self.assertEqual(m.edge, [edge_of(CARD_J8["nuisances"][0]["sigma"])])
        m.log.context = "toy"
        m.cond(COND_TOY["mu"], COND_TOY["ns"], COND_TOY["aux"])
        self.assertEqual(m.bound_minima, {"toy": {"parameters": ["bn"], "strict": 1}})
        self.assertNotIn("nuisance_bound_minima", ll._fit_summary(m.log))
        fd = ll._fit_summary(m.log, 0, 0, m.bound_minima)
        self.assertEqual(fd["nuisance_bound_minima"]["toy"], {"parameters": ["bn"], "strict": 1})
        self.assertEqual(fd["status"], "ok")


class StillFailed(unittest.TestCase):
    """Negative benchmarks: _edge_fit returns the failed fit unchanged unless the bound is a valid minimum."""

    def setUp(self):
        self.m = shape_model(CARD_J8)
        self.edge = self.m.edge[0]

    def failed(self, x, fval):
        return FitResult([x], fval, "failed", ["invalid_domain_nearby", "line_search_stalled"])

    def test_interior_point_lower_than_the_bound(self):
        f = lambda x: (x[0] - (self.edge + 0.5)) ** 2   # noqa: E731
        r = self.failed(self.edge + 1e-5, f([self.edge + 0.5]))
        self.assertIs(self.m._edge_fit(f, r, 0), r)

    def test_kkt_violated(self):
        f = lambda x: -x[0]   # noqa: E731  (decreasing into the domain: the bound is not a minimum)
        r = self.failed(self.edge + 1e-5, f([self.edge + 1e-5]))
        self.assertIs(self.m._edge_fit(f, r, 0), r)

    def test_factor_far_from_zero(self):
        f = lambda x: x[0] ** 2   # noqa: E731
        r = self.failed(-1.0, 1.0)
        self.assertIs(self.m._edge_fit(f, r, 0), r)
        self.assertEqual(self.m.bound_minima, {})

    def test_lognormal_card_is_untouched(self):
        doc = {"bins": CARD_J8["bins"],
               "nuisances": [{"name": "bn", "kind": "background_norm", "constraint": "lognormal", "sigma": 0.2}]}
        m = shape_model(doc)
        r = self.failed(-50.0, 0.0)
        self.assertIs(m._edge_fit(lambda x: 0.0, r, 0), r)


class ToyClsRun(unittest.TestCase):
    def test_card_p_run_is_ok_with_its_bound_minima_counted(self):
        out = ll.shape_limit(CARD_J8, 0.95, 0, SEED_J8, cls_toys=300)
        self.assertEqual(out["status"], "ok")                         # incomplete (15 failed toys) at d747843ae
        self.assertEqual(out["toy_cls"]["toys_with_a_failed_fit"], 0)
        nb = out["fit_diagnostics"]["nuisance_bound_minima"]
        self.assertEqual(nb["toy"]["parameters"], ["bn"])
        self.assertEqual(nb["toy"]["strict"], 16)
        self.assertNotIn("observed", nb)
        self.assertIn("boundary_minimum", nb["criterion"])


class LedgerPropagation(unittest.TestCase):
    def test_cli_names_mu_and_the_nuisance_in_one_boundary_item(self):
        code, out = run_cli(["shape-limit", "--seed", "3"], EDGE_OBS)
        self.assertEqual(out["fit_diagnostics"]["status"], "ok")      # failed (178 failed fits) at d747843ae
        self.assertEqual(out["fit_diagnostics"]["observed"]["failed"], 0)
        self.assertEqual(code, 3)                                     # incomplete only through asymptotic-counts
        items = [i for i in out["assumption_ledger"] if i["name"] == "boundary-minimum"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["evidence"]["parameters"], ["mu", "bn"])
        self.assertEqual(items[0]["result"], "pass")
        self.assertEqual(sum(items[0]["evidence"]["minima"].values()),
                         sum(out["fit_diagnostics"]["observed"]["boundary_minima"].values())
                         + sum(v for k, v in out["fit_diagnostics"]["nuisance_bound_minima"]["observed"].items()
                               if k != "parameters"))
        fc = next(i for i in out["assumption_ledger"] if i["name"] == "fit-converged")
        self.assertEqual(fc["result"], "pass")


@unittest.skipUnless(STUDIES.is_dir(), "development records are absent (installed package)")
class StudyScript(unittest.TestCase):
    """The study script at small N (never the criterion): additive integer counts, two partial runs merge to the whole,
    determinism, inconclusive on an incomplete merge."""

    def test_shape_limit_coverage_fixed_at_small_n(self):
        spec = importlib.util.spec_from_file_location("fix_innerfit_study", STUDIES / "shape_limit_coverage_fixed.py")
        study = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(study)
        p = json.loads((STUDIES / "shape_limit_coverage_fixed.prereg.json").read_text(encoding="utf-8"))
        self.assertEqual(p["seed"], 202665101)
        p.update(seed=SMOKE_SEED, toys_per_configuration=2, items=2,
                 tool_arguments=["--cls-toys", "100", "--cls-points", "8"])
        p["configurations"] = [c for c in p["configurations"] if c["model"] == "P"]
        whole = study.run(p, 0, 2)
        parts = [study.run(p, 0, 1), study.run(p, 1, 2)]
        self.assertEqual({k: parts[0][k] + parts[1][k] for k in whole}, whole)
        self.assertEqual(study.run(p, 0, 1), parts[0])
        for key in whole:
            self.assertFalse(any(w in key for w in ("seed", "mean", "median")), key)
            self.assertIsInstance(whole[key], int)
        self.assertIn("P_inner_bound_minima", whole)
        self.assertEqual(whole["P_toys"], 2)
        self.assertEqual(study.verdict(p, parts[0])["verdict"], "inconclusive")


if __name__ == "__main__":
    unittest.main()
