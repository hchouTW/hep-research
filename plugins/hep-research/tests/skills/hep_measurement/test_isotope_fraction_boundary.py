"""FIX-ISOTOPE-BOUNDARY (hep-statistics R7b M3, INF-1 open issue 2): isotope_fraction.py at a valid boundary minimum.

At a valid boundary minimum (plan section 3.7) every identified fraction gets a toy-calibrated 68.27% interval, the
Feldman-Cousins construction of the INF-1 engine (core/stats/intervals.py neyman_grid) on the bin's likelihood
through the model-spec adapter fraction_model, with the data and the MC template counts regenerated in every toy
(ensemble conditional-fluctuated-aux); the asymptotic profile interval stays as profile_interval_68. Oracles: the
chi2(1) distribution of the profile likelihood ratio for a regular, well-identified fraction (separated input; the
negative control with the MC counts held fixed undercovers, review r1 B1); an independent in-test toy construction
(scipy minimizers, NumPy toys, MC regenerated, own seed) on the same likelihood at a fraction the asymptotic interval
excludes (E2 input); the FORK (688c4ed1a) outputs of the example configuration, whose bins are interior and must not
change. Inputs are SYNTHETIC."""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[3]
SCRIPT = PLUGIN / "skills" / "hep-measurement" / "scripts" / "isotope_fraction.py"
CONFIG = PLUGIN / "skills" / "hep-measurement" / "assets" / "isotope-fraction.example.json"
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))
from core.stats import template_fit as tf  # noqa: E402

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

A, B = [200, 100, 30, 5, 1, 1], [1, 1, 5, 30, 100, 200]   # the pure-A input of test_fault_injection
TEMPLATES, GENERATED = {"A": A, "B": B}, {"A": 1000, "B": 1000}
PURE = [float(x) for x in A]
ASYMPTOTIC_LOWER = 0.99321    # ORACLE_PURE_A_LOWER_68 of test_fault_injection (independent profile minimization)
TOYS, SEED = 20, 11

# FORK 688c4ed1a outputs of the example configuration with the data of test_isotope_fraction.Fractions (seed 7):
# both bins converged (interior); fractions per bin {isotope: (value, Hessian error)}
FORK_EXAMPLE = [
    {"7Be": (0.5466944585780442, 0.00679837217369644), "9Be": (0.31082416975942145, 0.006442491618479343),
     "10Be": (0.1424813716625344, 0.004833998994553394)},
    {"7Be": (0.5547793518911857, 0.00685678128347512), "9Be": (0.30234521232880174, 0.006681222120252041),
     "10Be": (0.14287543578001252, 0.005131543209965557)}]
FORK_ROW_KEYS = ["fit_outcome", "fractions", "nuisance_shifts", "overlap", "rigidity_bin", "yields"]


def load():
    spec = importlib.util.spec_from_file_location("isotope_fraction_boundary", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def routed(iso, toys, seed):
    row = iso.fit_bin(PURE, TEMPLATES, GENERATED, {})
    iso.boundary_route(row, PURE, TEMPLATES, GENERATED, {}, toys, seed, 0)
    return row


def oracle_p_value(d, templates, mc, mu, toys, seed):
    """Independent toy p-value P(t >= t_obs) of the two-sided profile likelihood ratio t at fraction mu for two
    isotopes without background: -ln L(f, S) = -template_fit._ll_bb with yields (S f, S (1 - f)); S profiled by scipy's
    bounded scalar minimizer, the global fit by L-BFGS-B over f in [0, 1] from three starts and the profile at both
    ends; toys drawn by NumPy at the conditional best fit, the data as Poisson counts and the MC template counts as
    Poisson counts around the measured ones (regenerated in every toy)."""
    from scipy.optimize import minimize, minimize_scalar
    a, b = templates
    scale = [sum(d) * mc[0] / max(sum(a), 1.0), sum(d) * mc[1] / max(sum(b), 1.0)]
    s_hi = 20.0 * max(scale)

    def nll(f, s, dd, m):
        return -tf._ll_bb(dd, m, mc, [max(s * f, 1e-9), max(s * (1 - f), 1e-9)])

    def prof(f, dd, m):
        r = minimize_scalar(lambda s: nll(f, s, dd, m), bounds=(1e-3, s_hi), method="bounded",
                            options={"xatol": 1e-7 * s_hi})
        return r.fun, r.x

    def t(f, dd, m):
        best = min(prof(0.0, dd, m)[0], prof(1.0, dd, m)[0])
        for f0 in (0.2, 0.5, 0.9):
            r = minimize(lambda z: nll(z[0], z[1], dd, m), [f0, 0.5 * sum(scale)], method="L-BFGS-B",
                         bounds=[(0.0, 1.0), (1e-3, s_hi)])
            best = min(best, r.fun)
        return max(0.0, 2.0 * (prof(f, dd, m)[0] - best))

    t_obs = t(mu, d, [a, b])
    s_mu = prof(mu, d, [a, b])[1]
    mean = [s_mu * (mu * x / mc[0] + (1 - mu) * y / mc[1]) for x, y in zip(a, b)]
    rng = np.random.default_rng(seed)
    ts = []
    for _ in range(toys):
        dd = [float(v) for v in rng.poisson(mean)]
        m = [[float(v) for v in rng.poisson(a)], [float(v) for v in rng.poisson(b)]]
        ts.append(t(mu, dd, m))
    return sum(1 for v in ts if v >= t_obs - 1e-9) / toys


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class PureABoundary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.iso = load()
        cls.row = routed(cls.iso, TOYS, SEED)

    def test_the_boundary_bin_is_routed_with_seed_and_toy_count_recorded(self):
        row = self.row
        self.assertEqual(row["fit_outcome"], "converged-at-boundary")
        rec = row["boundary_route"]
        self.assertTrue(rec["run"])
        self.assertEqual(rec["parameters_at_bound"], {"fraction": "upper"})
        self.assertEqual(rec["toys_per_grid_value"], TOYS)
        self.assertEqual(rec["seed_base"], SEED)
        det = rec["fractions"]["A"]
        self.assertEqual(det["seed"], self.iso.boundary_seed(SEED, 0, "A"))
        self.assertEqual(det["status"], "ok", det)
        self.assertEqual(det["ordering"], "feldman-cousins")
        self.assertAlmostEqual(det["cl"], 0.682689492)
        a = row["fractions"]["A"]
        self.assertIn("toy-calibrated", a["interval_68_method"])
        self.assertIn(f"{TOYS} toys", a["interval_68_method"])

    def test_the_asymptotic_interval_is_kept_for_comparison(self):
        a = self.row["fractions"]["A"]
        self.assertIsNone(a["error"])
        self.assertAlmostEqual(a["profile_interval_68"][0], ASYMPTOTIC_LOWER, delta=1e-3)
        self.assertEqual(a["profile_interval_68"][1], 1.0)

    def test_toy_calibrated_interval_ends_at_the_bound(self):
        lo, hi = self.row["fractions"]["A"]["toy_calibrated_interval_68"]
        self.assertEqual(hi, 1.0)
        self.assertGreater(lo, 0.98)
        self.assertLess(lo, 1.0)

    def test_two_isotopes_mirror(self):
        lo, hi = self.row["fractions"]["A"]["toy_calibrated_interval_68"]
        b = self.row["fractions"]["B"]["toy_calibrated_interval_68"]
        self.assertEqual(b, [1.0 - hi, 1.0 - lo])
        self.assertEqual(self.row["boundary_route"]["fractions"]["B"]["mirrored_from"], "A")

    def test_composition_uncertainty_uses_the_toy_calibrated_interval(self):
        a = self.row["fractions"]["A"]
        lo, hi = a["toy_calibrated_interval_68"]
        self.assertAlmostEqual(self.iso._uncertainty(a), 0.5 * (hi - lo), delta=1e-15)

    def test_the_ensemble_regenerates_the_mc_templates(self):
        det = self.row["boundary_route"]["fractions"]["A"]
        self.assertEqual(det["ensemble"], "conditional-fluctuated-aux")
        self.assertEqual(self.row["boundary_route"]["ensemble"], "conditional-fluctuated-aux")
        self.assertIn("MC template counts regenerated", self.row["fractions"]["A"]["interval_68_method"])

    def test_refined_end_is_never_narrower_and_errors_are_recorded(self):
        # review r1 N2: the reported end is the innermost rejected point, outside the last accepted one
        det = self.row["boundary_route"]["fractions"]["A"]
        lo, acc = det["interval"][0], det["last_accepted"][0]
        self.assertLess(lo, acc)
        self.assertAlmostEqual(acc - lo, det["end_resolution"][0], delta=1e-12)
        self.assertAlmostEqual(det["p_mc_error_at_threshold"], math.sqrt(0.317310508 * 0.682689492 / TOYS),
                               delta=1e-6)

    def test_end_mc_error_is_recorded_and_exceeds_the_bisection_resolution(self):
        # review r2 C1: the lower end's Monte Carlo error (binomial p error over the bracketing slope); the end at
        # the physical bound has none. At 20 toys it exceeds end_resolution, so the CLI warns (imprecise_ends).
        det = self.row["boundary_route"]["fractions"]["A"]
        err = det["end_mc_error"]
        self.assertIsNone(err[1])
        self.assertTrue(1e-4 < err[0] < 5e-3, err)
        self.assertGreater(err[0], det["end_resolution"][0])
        self.assertEqual(self.row["boundary_route"]["fractions"]["B"]["end_mc_error"], err[::-1])
        flagged = self.iso.imprecise_ends(self.row["boundary_route"]["fractions"])
        self.assertEqual([w.split(" end ")[0] for w in flagged], ["A lower"])

    def test_no_grid_value_duplicates_the_fitted_fraction(self):
        # review r1 N7
        grid = self.row["boundary_route"]["fractions"]["A"]["grid"]
        width = grid[-1] - grid[0]
        self.assertTrue(all(b - a > 1e-4 * width for a, b in zip(grid, grid[1:])), grid)


def _separated():
    """Two well-separated isotopes, data = A + B, and a flat background whose fitted yield goes to 0 (test_fault_injection
    _separated_input): a regular, well-identified fraction routed by the background on its bound."""
    return [float(x + y) for x, y in zip(A, B)], {"A": A, "B": B}, {"A": 1000, "B": 1000}, {"flat": [10] * 6}


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class EnsembleCalibration(unittest.TestCase):
    """Review r1 B1: the Barlow-Beeston likelihood carries the MC-template statistics, so toys must regenerate the MC
    counts. Oracle: for the separated input, a regular fraction, t at the asymptotic lower end f = 0.4717 follows
    chi2(1): mean 1 and P(t >= 1) = 0.317. Negative control: with the MC counts held fixed t is too small
    (undercoverage).
    Review r2 N2: 400 toys and both statistics, bands of about 2.5 sigma (mean +-0.18, sigma sqrt(2/400) = 0.071;
    P(t >= 1) +-0.06, sigma 0.023). Measured: regenerated MC 0.953 and 0.310, fixed MC 0.669 and 0.220, outside both
    bands (the mean by 0.15, about 3 sigma of the fixed-MC ensemble)."""
    MU, N, SEED = 0.4717, 400, 77
    MEAN_BAND, TAIL, TAIL_BAND = 0.18, 0.3173, 0.06

    @classmethod
    def setUpClass(cls):
        from core.stats import intervals as engine
        cls.iso = load()
        d, t, g, bkg = _separated()
        row = cls.iso.fit_bin(d, t, g, bkg)
        cls.row = row
        y = [row["yields"][k] for k in ("A", "B", "flat")]
        cls.means, cls.tails = {}, {}
        for ens in ("conditional-fluctuated-aux", "conditional-fixed-aux"):
            model, _ = cls.iso.fraction_model(d, [A, B, bkg["flat"]], [1000.0, 1000.0, 60.0], 2, 0, y, ensemble=ens)
            prob = engine.Problem(model, "fraction")
            res = engine._toy_values(prob, ens, cls.SEED, cls.N,
                                     cls.MU, lambda ds, p=prob: engine._stat_on(p, ds, cls.MU, "two-sided"))
            v = engine._ok_values(res)
            cls.means[ens] = sum(v) / len(v)
            cls.tails[ens] = sum(x >= 1.0 for x in v) / len(v)

    def test_routed_by_the_background_on_its_bound(self):
        d, t, g, bkg = _separated()
        model, _ = self.iso.fraction_model(d, [A, B, bkg["flat"]], [1000.0, 1000.0, 60.0], 2, 0,
                                           [self.row["yields"][k] for k in ("A", "B", "flat")])
        from core.stats import intervals as engine
        glob = engine.Problem(model, "fraction").fit(None)
        self.assertTrue(glob.ok)
        self.assertEqual({model.names[j]: s for j, s in glob.at_bound.items()}, {"background_0": "lower"})

    def test_regenerated_mc_gives_chi2_one(self):
        ens = "conditional-fluctuated-aux"
        self.assertLess(abs(self.means[ens] - 1.0), self.MEAN_BAND, self.means)
        self.assertLess(abs(self.tails[ens] - self.TAIL), self.TAIL_BAND, self.tails)

    def test_fixed_mc_negative_control_fails_the_oracle(self):
        ens = "conditional-fixed-aux"
        self.assertLess(self.means[ens], 1.0 - self.MEAN_BAND, self.means)
        self.assertLess(self.tails[ens], self.TAIL - self.TAIL_BAND, self.tails)


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class IndependentConstructionE2(unittest.TestCase):
    """Review r1 N1: an independent toy construction (oracle_p_value) on the E2 input of test_fault_injection (two
    isotopes of equal mass, example configuration), at f = 0.5, far outside the asymptotic interval [0.784, 1], where
    the toy p-value and the chi2(1) p-value of the same t_obs differ by more than the toy error: the tool's toy p-value
    agrees with the independent one and both lie above the asymptotic one (measured 0.30, 0.22 and 0.090 with 100
    toys each, binomial error about 0.04; 0.19 for the tool before review r2 N1, whose sec. 3.3 generator now also
    puts events in bin 13, n = 1 with no MC in either template, where the oracle generates none). A construction that
    reproduced the asymptotic p-value fails."""
    MU, N, ROUTE_TOYS = 0.5, 100, 20

    @classmethod
    def setUpClass(cls):
        from core.stats import intervals as engine
        cls.iso = load()
        cfg = json.loads(CONFIG.read_text())
        cfg["isotopes"] = [{"name": "A", "mass_gev": 8.39}, {"name": "B", "mass_gev": 8.39}]
        cfg.pop("nuisances")
        t = cls.iso.build_templates(dict(cfg, mc_events_per_isotope=200000), seed=99)
        d = [float(round(0.05 * (a + b))) for a, b in zip(t["templates"][0]["A"], t["templates"][0]["B"])]
        base = cls.iso.build_templates(cfg, seed=3)
        tm, g = base["templates"][0], base["generated"]
        cls.row = cls.iso.fit_bin(d, tm, g, {})
        y = [cls.row["yields"]["A"], cls.row["yields"]["B"]]
        model, _ = cls.iso.fraction_model(d, [tm["A"], tm["B"]], [g["A"], g["B"]], 2, 0, y)
        fc_row = engine.neyman_grid(engine.Problem(model, "fraction"), "feldman-cousins", 0.682689492, [cls.MU],
                                    cls.N, 5, "conditional-fluctuated-aux")["rows"][0]["tests"]["two-sided"]
        cls.p_tool = cls.iso._accepted(fc_row)[0]
        cls.routed = json.loads(json.dumps(cls.row))   # review r2 C1: the routed bin at ROUTE_TOYS toys
        cls.iso.boundary_route(cls.routed, d, tm, g, {}, cls.ROUTE_TOYS, 3, 0)
        cls.p_asymptotic = math.erfc(math.sqrt(max(fc_row["t_obs"], 0.0) / 2.0))   # P(chi2(1) >= t_obs)
        cls.p_oracle = None
        try:
            import scipy  # noqa: F401
        except ImportError:
            return
        cls.p_oracle = oracle_p_value(d, [tm["A"], tm["B"]], [g["A"], g["B"]], cls.MU, cls.N, 2026)

    def test_asymptotic_interval_excludes_the_point(self):
        lo, hi = self.row["fractions"]["A"]["profile_interval_68"]
        self.assertGreater(lo, self.MU + 0.05)

    def test_the_lower_end_has_a_large_mc_error_and_warns(self):
        # review r2 C1: the p-value curve is flat (dp/df about 0.8), so the end's Monte Carlo error is far above the
        # bisection resolution: 0.033-0.048 at 100 toys (seeds 3, 4), about sqrt(100 / 20) times that at 20 toys
        det = self.routed["boundary_route"]["fractions"]["A"]
        self.assertEqual(det["status"], "ok", det)
        err = det["end_mc_error"][0]
        self.assertTrue(0.02 < err < 0.3, det)
        self.assertGreater(err, det["end_resolution"][0])
        self.assertTrue(any(w.startswith("A lower end") for w in self.iso.imprecise_ends(
            self.routed["boundary_route"]["fractions"])))

    def test_tool_agrees_with_the_independent_construction_not_with_chi2(self):
        if self.p_oracle is None:
            self.skipTest("the independent construction needs scipy")
        vals = (self.p_tool, self.p_oracle, self.p_asymptotic)
        sig = math.sqrt(max(self.p_oracle * (1 - self.p_oracle), 0.05) * 2.0 / self.N)
        self.assertLess(abs(self.p_tool - self.p_oracle), 4 * sig, vals)
        self.assertGreater(self.p_tool, self.p_asymptotic + 0.06, vals)
        self.assertGreater(self.p_oracle, self.p_asymptotic + 0.06, vals)


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class EndMcErrorRule(unittest.TestCase):
    """Review r2 C1: imprecise_ends flags an end whose end_mc_error exceeds its end_resolution or 10% of the
    interval width, and nothing else (no error at a physical bound, mirrored fractions skipped)."""
    def test_rule(self):
        iso = load()
        base = {"status": "ok", "interval": [0.5, 1.0], "end_resolution": [0.01, 0.0]}
        self.assertEqual(iso.imprecise_ends({"A": dict(base, end_mc_error=[0.009, None])}), [])
        self.assertEqual(len(iso.imprecise_ends({"A": dict(base, end_mc_error=[0.011, None])})), 1)
        wide = dict(base, end_resolution=[0.2, 0.0])
        self.assertEqual(len(iso.imprecise_ends({"A": dict(wide, end_mc_error=[0.051, None])})), 1)
        self.assertEqual(iso.imprecise_ends({"A": dict(wide, end_mc_error=[0.049, None])}), [])
        self.assertEqual(iso.imprecise_ends({"B": dict(base, end_mc_error=[0.5, None], mirrored_from="A")}), [])

    def test_slope_and_clipping(self):
        iso = load()
        self.assertAlmostEqual(iso.end_mc_error(0.25, 0.4, 0.2, 0.6, 0.5, 100),
                               math.sqrt(0.25 * 0.75 / 100) / 2.0, delta=1e-12)
        self.assertAlmostEqual(iso.end_mc_error(0.0, 0.4, 0.0, 0.6, 0.5, 100),
                               math.sqrt(0.01 * 0.99 / 100) / 4.0, delta=1e-12)
        self.assertIsNone(iso.end_mc_error(0.3, 0.3, 0.3, 0.6, 0.5, 100))


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class Determinism(unittest.TestCase):
    def test_same_seed_same_record_other_seed_other_toys(self):
        iso = load()
        r1, r2 = routed(iso, 8, 5), routed(iso, 8, 5)
        self.assertEqual(json.dumps(r1, sort_keys=True), json.dumps(r2, sort_keys=True))
        r3 = routed(iso, 8, 6)
        self.assertNotEqual(r1["boundary_route"]["fractions"]["A"]["seed"],
                            r3["boundary_route"]["fractions"]["A"]["seed"])

    def test_zero_toys_keeps_the_asymptotic_interval(self):
        iso = load()
        row = routed(iso, 0, 5)
        self.assertFalse(row["boundary_route"]["run"])
        self.assertIn("--boundary-toys 0", row["boundary_route"]["reason"])
        self.assertNotIn("toy_calibrated_interval_68", row["fractions"]["A"])
        self.assertIn("profile_interval_68", row["fractions"]["A"])


@unittest.skipUnless(HAVE_NUMPY, "isotope_fraction.py needs numpy")
class InteriorBinsUnchanged(unittest.TestCase):
    def test_example_configuration_matches_fork(self):
        iso = load()
        cfg = json.loads(CONFIG.read_text())
        TRUE = {"7Be": 0.55, "9Be": 0.30, "10Be": 0.15}
        truth = iso.build_templates(dict(cfg, mc_events_per_isotope=400000), seed=1007)
        rng = np.random.default_rng(7)
        bins = []
        for k in range(len(cfg["rigidity_edges"]) - 1):
            shapes = {i: np.array(truth["templates"][k][i]) / truth["generated"][i] for i in TRUE}
            mu = sum(6000 * TRUE[i] * shapes[i] / sum(TRUE[j] * shapes[j].sum() for j in TRUE) for i in TRUE)
            bins.append(rng.poisson(mu).tolist())
        res = iso.fit_all(cfg, {"bins": bins}, seed=3)
        for row, ref in zip(res["bins"], FORK_EXAMPLE):
            self.assertEqual(sorted(row), FORK_ROW_KEYS)        # no boundary_route, no new field
            self.assertEqual(row["fit_outcome"], "converged")
            for name, (v, e) in ref.items():
                self.assertEqual(sorted(row["fractions"][name]), ["error", "value"])
                self.assertAlmostEqual(row["fractions"][name]["value"], v, delta=1e-12)
                # the fork's Hessian carried the rounding of the large terms of ln L, up to 6.4e-8 here (sci-fix
                # TEMPLATE-FIT-HESSIAN-ROUNDING); the values are identical
                self.assertAlmostEqual(row["fractions"][name]["error"] / e, 1.0, delta=1e-6)


class Refusals(unittest.TestCase):
    def test_negative_boundary_toys_rejected(self):
        iso = load()
        with tempfile.TemporaryDirectory() as d:
            counts = Path(d) / "d.json"
            counts.write_text(json.dumps({"bins": [[1] * 15, [1] * 15]}), encoding="utf-8")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                code = iso.main(["fit", "--config", str(CONFIG), "--data", str(counts), "--seed", "1",
                                 "--boundary-toys", "-1"])
        if not HAVE_NUMPY:
            self.skipTest("fit needs numpy")
        self.assertEqual(code, 2)
        self.assertIn("--boundary-toys", json.loads(buf.getvalue())["error"])


if __name__ == "__main__":
    unittest.main()
