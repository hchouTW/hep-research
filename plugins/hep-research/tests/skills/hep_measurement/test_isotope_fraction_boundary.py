"""FIX-ISOTOPE-BOUNDARY (hep-statistics R7b M3, INF-1 open issue 2): isotope_fraction.py at a valid boundary minimum.

At a valid boundary minimum (plan section 3.7) every identified fraction gets a toy-calibrated 68.27% interval, the
Feldman-Cousins construction of the INF-1 engine (core/stats/intervals.py neyman_grid) on the bin's likelihood
through the model-spec adapter fraction_model; the asymptotic profile interval stays as profile_interval_68. Oracles:
an independent in-test Feldman-Cousins construction (scipy minimizers, NumPy toys, its own seeds) on the same
likelihood for the pure-A input of tests/core/test_fault_injection.py; the FORK (688c4ed1a) outputs of the example
configuration, whose bins are interior and must not change. Inputs are SYNTHETIC."""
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
TOYS, SEED = 40, 11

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


def oracle_p_values(grid, toys, seed):
    """Independent Feldman-Cousins construction for the pure-A input: -ln L(f, S) of template_fit._ll_bb with yields
    (S f, S (1 - f)); S profiled by scipy's bounded scalar minimizer, the global fit by L-BFGS-B over f in [0, 1] from
    two starts and the profile at both ends; toys drawn by NumPy at the conditional best fit (MC templates fixed).
    Returns the toy p-value P(t >= t_obs) at each grid value."""
    from scipy.optimize import minimize, minimize_scalar
    m, mc = [A, B], [1000.0, 1000.0]

    def nll(f, s, d):
        return -tf._ll_bb(d, m, mc, [max(s * f, 1e-9), max(s * (1 - f), 1e-9)])

    def prof(f, d):
        r = minimize_scalar(lambda s: nll(f, s, d), bounds=(1.0, 20000.0), method="bounded",
                            options={"xatol": 1e-6})
        return r.fun, r.x

    def nll_min(d):
        s0 = 1000.0 * sum(d) / 337.0
        best = min(prof(0.0, d)[0], prof(1.0, d)[0])
        for f0 in (0.99, 0.5):
            r = minimize(lambda z: nll(z[0], z[1], d), [f0, s0], method="L-BFGS-B",
                         bounds=[(0.0, 1.0), (1.0, 20000.0)])
            best = min(best, r.fun)
        return best

    def t(mu, d):
        return max(0.0, 2.0 * (prof(mu, d)[0] - nll_min(d)))

    rng = np.random.default_rng(seed)
    out = []
    for mu in grid:
        t_obs = t(mu, PURE)
        s = prof(mu, PURE)[1]
        mean = [(s * mu * a + s * (1 - mu) * b) / 1000.0 for a, b in zip(A, B)]
        ts = [t(mu, [float(v) for v in rng.poisson(mean)]) for _ in range(toys)]
        out.append(sum(1 for v in ts if v >= t_obs - 1e-9) / toys)
    return out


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

    def test_matches_an_independent_feldman_cousins_construction(self):
        try:
            import scipy  # noqa: F401
        except ImportError:
            self.skipTest("the independent construction needs scipy")
        det = self.row["boundary_route"]["fractions"]["A"]
        grid = det["grid"]
        ref = oracle_p_values(grid, TOYS, 2026)
        for mu, p, q in zip(grid, det["p_values"], ref):
            # two independent toy sets of TOYS each (plus the counted failed toys): 4 sigma of the difference
            sig = math.sqrt(max(q * (1 - q), 0.05) * 2.0 / TOYS)
            self.assertLess(abs(p - q), 4 * sig + det["failed_toys"] / TOYS, (mu, p, q))
        # the accepted ends agree within one coarse grid step (the bisection refines between grid points)
        alpha = 1 - det["cl"]
        lo_ref = min(mu for mu, q in zip(grid, ref) if q > alpha)
        step = grid[1] - grid[0]
        lo = self.row["fractions"]["A"]["toy_calibrated_interval_68"][0]
        self.assertLess(abs(lo - lo_ref), 1.5 * step, (lo, lo_ref, grid, ref, det["p_values"]))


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
                self.assertAlmostEqual(row["fractions"][name]["error"], e, delta=1e-12)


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
