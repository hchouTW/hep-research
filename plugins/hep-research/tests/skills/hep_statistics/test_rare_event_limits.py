"""hep-statistics DOM-5: rare_event_limits.py (Yellin's maximum gap and optimum interval, the Rolke interval, the
counting discovery limit and the neutrino fog).
Fast tier: oracles, negative benchmarks, label and ledger propagation, property and metamorphic tests (spec Part B
sections 6.8 DOM-5 and 7.1-7.3). The acceptance criteria (Yellin coverage with a known background, the median against
a toy-calibrated unbinned profile likelihood) are the preregistered study docs/dev/hep-statistics-plan/studies/DOM-5/
(Slurm), whose script is tested in test_rare_event_limits_study.py; nothing here claims them."""
import contextlib
import decimal
import importlib.util
import io
import json
import math
import random
import statistics
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "rare_event_limits.py"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"dom5_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = load_script("rare_event_limits")
try:
    import numpy  # noqa: F401
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

FLAT = {"energies": [0.0, 10.0], "rates": [1.0, 1.0]}


def events_doc(events, spectrum=FLAT, window=(0.0, 10.0), **extra):
    return {"window": list(window), "events": list(events), "signal_spectrum": spectrum, **extra}


def cli(*args, doc=None, applicability=None):
    with tempfile.TemporaryDirectory() as scratch_dir:
        extra = []
        if doc is not None:
            p = Path(scratch_dir) / "in.json"
            p.write_text(doc if isinstance(doc, str) else json.dumps(doc))
            extra = ["--input", str(p)]
        if applicability is not None:
            q = Path(scratch_dir) / "app.json"
            q.write_text(json.dumps(applicability))
            extra += ["--applicability", str(q)]
        res = subprocess.run([sys.executable, str(SCRIPT), *args, *extra], capture_output=True, text=True, timeout=300)
    return res.returncode, json.loads(res.stdout)


def ledger(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def _root(t, near):
    """The root of t (a 2 Delta NLL - z^2 profile that changes sign once near `near`) by bisection over [near / 2,
    2 near], to 1e-12 relative."""
    lo, hi = 0.5 * near, 2.0 * near
    sign = t(lo) < 0
    assert sign != (t(hi) < 0), (near, t(lo), t(hi))
    while hi - lo > 1e-12 * hi:
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if (t(mid) < 0) == sign else (lo, mid)
    return 0.5 * (lo + hi)


def main_in_process(*argv):
    """R.main in this process (so module constants can be patched): (exit code, the printed JSON)."""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = R.main(list(argv))
    return code, json.loads(buf.getvalue())


def c0_decimal(x, mu, digits=150):
    """Eq. 2 summed in decimal arithmetic (the float inputs are exact): an oracle free of cancellation."""
    with decimal.localcontext() as ctx:
        ctx.prec = digits
        X, MU = decimal.Decimal(x), decimal.Decimal(mu)
        total, fact = decimal.Decimal(0), decimal.Decimal(1)
        for k in range(int(MU // X) + 1):
            if k:
                fact *= k
            d = k * X - MU
            total += (-k * X).exp() * (d ** k - (k * d ** (k - 1) if k else 0)) / fact
        return float(total)


class MaximumGapOracles(unittest.TestCase):
    def test_no_events_is_the_poisson_limit(self):
        for cl in (0.9, 0.95):
            r = R.max_gap_limit([], cl)
            self.assertAlmostEqual(r["upper_limit"], -math.log(1.0 - cl), places=9)
            self.assertAlmostEqual(R.c0(r["upper_limit"], r["upper_limit"]), cl, places=9)

    def test_c0_limits(self):
        self.assertAlmostEqual(R.c0(3.0, 3.0), 1.0 - math.exp(-3.0), places=12)
        self.assertEqual(R.c0(4.0, 3.0), 1.0)
        self.assertEqual(R.c0(0.0, 3.0), 0.0)
        # an integer mu / x (the k = m term of Yellin's form is singular as written; the expanded form is not)
        self.assertTrue(0.0 <= R.c0(2.0, 6.0) <= 1.0)
        xs = [0.5 * k for k in range(1, 13)]
        vals = [R.c0(x, 6.0) for x in xs]
        self.assertTrue(all(b >= a - 1e-12 for a, b in zip(vals, vals[1:])), vals)

    @unittest.skipUnless(HAVE_NUMPY, "NumPy")
    def test_c0_against_monte_carlo(self):
        """C0(x, mu) is the probability that the largest gap of a Poisson(mu) uniform sample is below x / mu."""
        import numpy as np
        rng = np.random.default_rng(20021)
        mu, k = 8.0, 20000
        for x in (2.0, 3.0, 4.5):
            n = rng.poisson(mu, size=k)
            hits = 0
            for m in n:
                u = np.sort(rng.random(m))
                g = np.diff(np.concatenate([[0.0], u, [1.0]])).max()
                hits += g * mu < x
            p = hits / k
            self.assertLess(abs(p - R.c0(x, mu)), 4.0 * math.sqrt(p * (1 - p) / k) + 1e-3, (x, p, R.c0(x, mu)))

    def test_spectrum_cdf_and_dm_direct_rate_input(self):
        s = R.Spectrum([0.0, 5.0, 10.0], [2.0, 1.0, 0.5], (0.0, 10.0))
        self.assertAlmostEqual(s.total, 7.5 + 3.75, places=12)
        self.assertAlmostEqual(s.cdf(5.0), 7.5 / 11.25, places=12)
        self.assertAlmostEqual(s.cdf(2.5), (2.5 * (2.0 + 1.5) / 2) / 11.25, places=12)
        out = {"rows": [{"er_kev": 1.0, "dR_dE_per_kg_day_kev": 2e-6}, {"er_kev": 11.0, "dR_dE_per_kg_day_kev": 1e-6}],
               "inputs": {"sigma_n_cm2": 1e-46}}
        events, spec, per_unit, note = R.parse_events_input(events_doc([], {"from": "dm_direct_rate", "output": out,
                                                                            "exposure": 1000.0}, (2.0, 10.0)))
        self.assertEqual(note["parameter"], "sigma_n_cm2")
        self.assertAlmostEqual(per_unit, spec.total * 1000.0 / 1e-46, delta=1e-6 * per_unit)

    def test_c0_large_mu_against_decimal(self):
        """Large mu: the terms reach far beyond 1e308 and cancel; the log-space terms with the decimal re-summation
        agree with a 150-digit sum (no OverflowError)."""
        for x, mu in ((3.8, 1000.0), (6.0, 600.0), (10.0, 1000.0), (12.366, 24745.0), (2.30259, 729.672)):
            ref = c0_decimal(x, mu)
            self.assertLess(abs(R.c0(x, mu) - ref), 1e-9, (x, mu, R.c0(x, mu), ref))

    def test_cli_two_thousand_events(self):
        """About 2000 events (the limit far above mu = 1000): JSON with a limit, not a traceback."""
        rng = random.Random(2002)
        events = sorted(round(rng.uniform(0.0, 10.0), 9) for _ in range(2000))
        code, out = cli("max-gap", doc=events_doc(events))
        self.assertEqual(code, 0, out)
        self.assertGreater(out["upper_limit"], 1000.0)
        self.assertLess(abs(c0_decimal(out["x_at_limit"], out["upper_limit"]) - 0.9), 1e-8)

    def test_cli_with_signal_per_unit(self):
        code, out = cli("max-gap", doc=events_doc([1.0, 2.5, 7.0], {"energies": [0, 5, 10], "rates": [2, 1, 0.5]},
                                                  signal_per_unit=4.0))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["gap"]["energies"], [2.5, 7.0])
        self.assertAlmostEqual(out["upper_limit_parameter"], out["upper_limit"] / 4.0, places=12)
        self.assertAlmostEqual(R.c0(out["x_at_limit"], out["upper_limit"]), 0.9, places=8)


@unittest.skipUnless(HAVE_NUMPY, "NumPy")
class OptimumInterval(unittest.TestCase):
    def test_registered_table_reproduced(self):
        """The registered C_max-bar values are what the calibration gives at the registered seed (first grid values)."""
        cal = R.OptimumCalibration()
        for cl in R.CAL_LEVELS:
            table = R.registered_table(cl)
            self.assertIsNotNone(table)
            for j in range(0, 40, 7):
                self.assertEqual(cal.at(j).quantile(cl)["value"], table[f"{R.MU_GRID[j]:.6g}"])

    def test_no_events_and_ordering_against_max_gap(self):
        cal = R.OptimumCalibration()
        empty = R.optimum_interval_limit([], 0.9, cal)
        # with no events C_max = 1 - exp(-mu): at the registered calibration the first excluded grid value is 2.35,
        # the first one above -ln 0.1 = 2.3026; the interpolated crossing lies at 2.30 (grid step 0.05)
        self.assertEqual(empty["upper_limit"], 2.35)
        self.assertEqual(empty["bracket"], [2.3, 2.35])
        self.assertAlmostEqual(empty["upper_limit_interpolated"], 2.30, delta=0.005)
        rng = random.Random(5)
        u = sorted(rng.random() for _ in range(8))
        oi = R.optimum_interval_limit(u, 0.9, cal)["upper_limit"]
        self.assertGreater(oi, 8 * 0.5)
        self.assertLess(oi, 40.0)

    def test_cli_ledger_and_table_mismatch_fails(self):
        doc = events_doc([1.0, 2.5, 7.0])
        code, out = cli("optimum-interval", doc=doc)
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["calibration-table-match"]["result"], "pass")
        self.assertEqual(led["no-background-subtraction"]["result"], "pass")
        self.assertIn("no background subtraction", led["no-background-subtraction"]["evidence"]["note"])
        self.assertEqual(out["calibration"]["seed"], R.CAL_SEED)
        # a tampered table: the run-time calibration no longer equals it
        bad = {k: v + 0.01 for k, v in R.registered_table(0.9).items()}
        with mock.patch.object(R, "registered_table", return_value=bad):
            from core.stats import applicability
            ctx = applicability.Context(applicability.load(R.ENTRY, "optimum-interval"), None, error=R.RareError)
            res = R.optimum_interval_limit([0.1, 0.25, 0.7], 0.9, R.OptimumCalibration(), bad)
            ctx.check("calibration-table-match", not res["table_mismatch"])
            self.assertEqual(ctx.status("ok"), "failed")

    def test_numpy_missing_is_incomplete(self):
        with mock.patch.dict(sys.modules, {"numpy": None}):
            with self.assertRaises(R.RareIncomplete):
                R.OptimumCalibration()


class YellinPaper(unittest.TestCase):
    """Checks against Yellin, Phys. Rev. D 66, 032005 (2002), read as arXiv:physics/0203002v2 (LaTeX source, 2026-12-17;
    claim ledger docs/dev/hep-statistics-plan/citations/DOM-5/). The paper gives no limit for a worked data set; what it
    states exactly is its Eq. 2 for C0, mu = 2.3026 as the smallest mu that can be excluded at 90%, Eq. B1
    (C_max-bar(0.9, mu) = 0.9 below the first threshold) and Table I (the thresholds where C_n(mu, mu) = P(mu, n + 1)
    reaches C_max-bar(0.9, mu))."""

    TABLE_I = [2.303, 3.890, 5.800, 7.491, 9.059, 10.548, 12.009, 13.433, 14.824, 16.196, 17.540, 18.891, 20.208,
               21.520, 22.821, 24.119, 25.400, 26.669, 27.926, 29.197, 30.457, 31.690, 32.972, 34.203, 35.422,
               36.632, 37.849, 39.108, 40.333, 41.546, 42.768, 43.978, 45.164, 46.351, 47.544, 48.734, 49.944,
               51.139]   # mu(n), n = 0 ... 37 (52.314 and 53.488 lie above the registered grid)

    @staticmethod
    def paper_c0(x, mu):
        """Eq. 2 as printed: sum_k (kx - mu)^k e^(-kx) / k! (1 + k / (mu - kx)), m = floor(mu / x)."""
        return sum((k * x - mu) ** k * math.exp(-k * x) / math.factorial(k) * (1.0 + k / (mu - k * x))
                   for k in range(int(math.floor(mu / x)) + 1))

    def test_eq2_as_printed(self):
        for x, mu in ((1.7, 5.0), (2.3, 3.1), (0.9, 7.3), (4.4, 12.0), (3.3, 20.2)):
            self.assertAlmostEqual(R.c0(x, mu), self.paper_c0(x, mu), places=10)

    def test_smallest_excludable_mu(self):
        self.assertAlmostEqual(R.max_gap_limit([], 0.9)["upper_limit"], 2.3026, places=4)

    @staticmethod
    def poisson_above(mu, n):
        """P(mu, n + 1) of Eq. 4: the probability of more than n events."""
        term, cdf = math.exp(-mu), 0.0
        for k in range(n + 1):
            cdf += term
            term *= mu / (k + 1)
        return 1.0 - cdf

    def test_eq_b1_cmax_bar_is_cl_below_the_first_threshold(self):
        """For 2.3026 < mu < 3.890 only empty intervals matter, so C_max-bar(0.9, mu) = 0.9 (Eq. B1): the registered
        Monte Carlo values agree within their noise (set A's C_0 and set B's quantile, a few times 0.002)."""
        table = R.registered_table(0.9)
        vals = [table[f"{mu:.6g}"] for mu in R.MU_GRID if 2.35 <= mu <= 3.85]
        self.assertGreater(len(vals), 20)
        for v in vals:
            self.assertLess(abs(v - 0.9), 0.01)

    def test_table_i_thresholds(self):
        """The thresholds solved on the registered table (linear interpolation between grid values of
        P(mu, n + 1) - C_max-bar) agree with Table I within 1.5 % for n = 1 ... 37. Observed: at most 1.40 % (n = 6) and
        1.21 % (n = 1), all others within 0.61 %; the spread is the Monte Carlo noise of the table (about 0.002 in
        C_max-bar) divided by the slope of P(mu, n + 1)."""
        table = R.registered_table(0.9)
        grid = R.MU_GRID
        for n in range(1, 38):
            f = [self.poisson_above(mu, n) - table[f"{mu:.6g}"] for mu in grid]
            cross = next(grid[i - 1] + (grid[i] - grid[i - 1]) * -f[i - 1] / (f[i] - f[i - 1])
                         for i in range(1, len(grid)) if grid[i - 1] > 2.3 and f[i - 1] < 0 <= f[i])
            self.assertLessEqual(abs(cross - self.TABLE_I[n]), 0.015 * self.TABLE_I[n], (n, cross, self.TABLE_I[n]))

    @unittest.skipUnless(HAVE_NUMPY, "NumPy")
    def test_nothing_excluded_below_2_3026(self):
        """No mu below 2.3026 can be excluded at 90% (Appendix B): small random data sets give optimum-interval
        limits of at least 2.3026."""
        cal = R.OptimumCalibration()
        rng = random.Random(17)
        for _ in range(8):
            u = sorted(rng.random() for _ in range(rng.randrange(0, 3)))
            self.assertGreaterEqual(R.optimum_interval_limit(u, 0.9, cal)["upper_limit"], 2.3026)


def _lambert_w(x, branch):
    """The real w with w e^w = x for -1/e < x < 0, by bisection: branch 0 in (-1, 0), branch -1 below -1."""
    inner, outer = -1.0, 0.0 if branch == 0 else -2.0
    while branch == -1 and outer * math.exp(outer) < x:   # w e^w rises to 0 as w -> -inf
        outer *= 2.0
    for _ in range(200):
        mid = 0.5 * (inner + outer)
        if mid * math.exp(mid) < x:
            inner = mid
        else:
            outer = mid
    return 0.5 * (inner + outer)


def _rolke_ends_closed_form(n, b, eff, cl):
    """Known b and efficiency, n > b: 2 [mu - n + n ln(n / mu)] = z^2 at the ends of mu = eff s + b, so
    mu = -n W(-exp(-1 - z^2 / (2 n))) on both real branches of the Lambert W function; the lower s is 0 at least."""
    z = statistics.NormalDist().inv_cdf((1 + cl) / 2)
    x = -math.exp(-1.0 - z * z / (2.0 * n))
    return tuple(max((-n * _lambert_w(x, k) - b) / eff, 0.0) for k in (0, -1))


def _rolke_ends(n, b, eff, cl):
    out, _ = R.rolke(R.RolkeSetup(n, b=b, eff=eff), cl, None)
    asym = out.get("rolke") or out["not_used"]["rolke_asymptotic"]
    return asym["lower"], asym["upper"]


@contextlib.contextmanager
def own_verdict():
    """The core fits as up to 0.93.0: the search in the parameters' own units with its own verdict. The search in standard
    deviations, which finds most of the minima that this one misses, is switched off."""
    from core.stats import scaled_fit
    with mock.patch.object(R.iv, "_certified", return_value=True), mock.patch.object(scaled_fit, "minimum", side_effect=lambda f, x, *_: (
            scaled_fit.Minimum(list(x), math.inf, False, ["not_repeated"]))):
        yield


class Rolke(unittest.TestCase):
    def test_known_background_endpoints(self):
        """Known b and efficiency: the ends solve 2 [(s + b) - n ln(s + b) - (n - n ln n)] = z^2 (z = 1.6449 at 90%)."""
        setup = R.RolkeSetup(50, b=10.0)
        out, _parts = R.rolke(setup, 0.9, None)
        z2 = 1.6448536269514722 ** 2
        t = lambda s: 2 * ((s + 10.0) - 50 * math.log(s + 10.0) - (50 - 50 * math.log(50)))  # noqa: E731
        lo, hi = out["interval"]["lower"], out["interval"]["upper"]
        self.assertAlmostEqual(t(lo), z2, delta=1e-4)
        self.assertAlmostEqual(t(hi), z2, delta=1e-4)
        self.assertLess(lo, 40.0)
        self.assertGreater(hi, 40.0)

    def test_nuisances_widen_the_interval(self):
        known, _ = R.rolke(R.RolkeSetup(50, b=10.0, eff=0.8), 0.9, None)
        unc, _ = R.rolke(R.RolkeSetup(50, b=10.0, sigma_b=3.0, eff=0.8, sigma_eff=0.08), 0.9, None)
        self.assertLess(unc["interval"]["lower"], known["interval"]["lower"])
        self.assertGreater(unc["interval"]["upper"], known["interval"]["upper"])

    @staticmethod
    def profile_t(n, s, b_hat_of_s, nll, s_hat, b_hat):
        return 2.0 * (nll(s, b_hat_of_s(s)) - nll(s_hat, b_hat))

    def test_off_measurement_endpoints_closed_form(self):
        """n ~ Pois(s + b), M ~ Pois(tau b): the profiled b solves (1 + tau) b^2 + ((1 + tau) s - n - M) b - M s = 0,
        the global fit is s = n - M / tau, b = M / tau; both ends give 2 Delta NLL = z^2."""
        n, m, tau = 50, 40, 2.0
        out, _ = R.rolke(R.RolkeSetup(n, off=m, tau=tau), 0.9, None)

        def b_of(s):
            a = (1 + tau) * s - n - m
            return (-a + math.sqrt(a * a + 4 * (1 + tau) * m * s)) / (2 * (1 + tau))

        def nll(s, b):
            return (s + b) - n * math.log(s + b) + tau * b - m * math.log(tau * b)
        z2 = 1.6448536269514722 ** 2
        for end in ("lower", "upper"):
            self.assertAlmostEqual(self.profile_t(n, out["interval"][end], b_of, nll, n - m / tau, m / tau), z2,
                                   delta=1e-4)

    def test_gaussian_background_endpoints_closed_form(self):
        """b measured as b0 +- sigma (Gaussian): the profiled b solves b^2 - (b0 - s - sigma^2) b
        - (n sigma^2 - s sigma^2 + b0 s) = 0, the global fit is s = n - b0, b = b0."""
        n, b0, sg = 50, 10.0, 3.0
        out, _ = R.rolke(R.RolkeSetup(n, b=b0, sigma_b=sg), 0.9, None)

        def b_of(s):
            bb, cc = b0 - s - sg * sg, n * sg * sg - s * sg * sg + b0 * s
            return 0.5 * (bb + math.sqrt(bb * bb + 4 * cc))

        def nll(s, b):
            return (s + b) - n * math.log(s + b) + 0.5 * ((b - b0) / sg) ** 2
        z2 = 1.6448536269514722 ** 2
        for end in ("lower", "upper"):
            self.assertAlmostEqual(self.profile_t(n, out["interval"][end], b_of, nll, n - b0, b0), z2, delta=1e-4)

    def test_known_efficiency_scales_the_interval(self):
        """A known efficiency e enters as e s: the interval in s is the e = 1 interval divided by e."""
        one, _ = R.rolke(R.RolkeSetup(50, b=10.0), 0.9, None)
        half, _ = R.rolke(R.RolkeSetup(50, b=10.0, eff=0.5), 0.9, None)
        for end in ("lower", "upper"):
            self.assertAlmostEqual(half["interval"][end], one["interval"][end] / 0.5, delta=1e-5)

    # FUP4-REUSE (gate-4 G4-1 kept): own bracketing, strict conditional fits
    def test_lower_end_on_the_bound_is_zero(self):
        """n below the background: the profile at s = 0 stays under the level, so the lower end is the bound 0."""
        out, _ = R.rolke(R.RolkeSetup(30, b=30.0), 0.9, None)
        self.assertEqual(out["interval"]["lower"], 0.0)
        self.assertGreater(out["interval"]["upper"], 0.0)

    def test_failed_profile_fit_fails_the_run(self):
        """Negative: a conditional fit that does not converge, also when refitted from the nearest converged one, stops
        the run (failed, exit 1) with the POI value."""
        real = R.iv.Problem.profile

        def flaky(prob, dataset, mu, glob, start=None):
            fit = real(prob, dataset, mu, glob, start)
            return SimpleNamespace(ok=False, reasons=["mocked"], x=fit.x, nll=fit.nll) if mu > 41.0 else fit
        with mock.patch.object(R.iv.Problem, "profile", flaky):
            code, out = main_in_process("rolke", "--n", "50", "--b", "10")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertIn("a profile fit failed at s = ", out["error"])

    # sci-fix ROLKE-PROFILE-REFIT: a failed conditional fit is refitted from the two nearest converged ones
    def test_failed_conditional_fit_is_refitted_from_the_nearest(self):
        """A conditional fit that fails from the global fit but converges from the nearest converged conditional fit
        is used (one refit), and the interval equals the run without the failure; a fit that converges at once is
        never refitted."""
        base, _ = R.rolke(R.RolkeSetup(50, b=10.0, sigma_b=3.0), 0.9, None)
        real = R.iv.Problem.profile
        starts = []

        def first_try_fails(prob, dataset, mu, glob, start=None):
            fit = real(prob, dataset, mu, glob, start)
            starts.append(start)
            if start is None and mu < 31.0:   # the lower side, after the upper side converged
                return SimpleNamespace(ok=False, reasons=["mocked"], x=fit.x, nll=fit.nll)
            return fit
        with mock.patch.object(R.iv.Problem, "profile", first_try_fails):
            out, _ = R.rolke(R.RolkeSetup(50, b=10.0, sigma_b=3.0), 0.9, None)
        self.assertNotIn("error", out)
        refits = [st for st in starts if st is not None]
        self.assertGreater(len(refits), 0)
        for end in ("lower", "upper"):
            self.assertAlmostEqual(out["interval"][end], base["interval"][end], delta=1e-5 * base["interval"][end])
        calls = []
        with mock.patch.object(R.iv.Problem, "profile", lambda *a, **k: calls.append(a[4] if len(a) > 4 else
                                                                                     k.get("start")) or real(*a, **k)):
            R.rolke(R.RolkeSetup(50, b=10.0, sigma_b=3.0), 0.9, None)
        self.assertTrue(all(st is None for st in calls))

    # FUP4-REUSE review r1 B1 (robust-fix ROLKE-BINOMIAL-EDGE): e = 1 with failed trials is an infinite NLL, not a crash
    def test_binomial_efficiency_at_one_is_infinite_nll(self):
        """Oracle: with m > k the binomial term -(m - k) ln(1 - e) tends to +inf as e -> 1, so e = 1 (the bound) is an
        infinite NLL; with k = m it is finite (the term vanishes)."""
        setup = R.RolkeSetup(30, b=3.0, eff_trials=10, eff_passed=8)
        self.assertEqual(setup.nll_parts([20.0, 3.0, 1.0], 30, setup.aux0), math.inf)
        full = R.RolkeSetup(30, b=3.0, eff_trials=10, eff_passed=10)
        self.assertTrue(math.isfinite(full.nll_parts([20.0, 3.0, 1.0], 30, full.aux0)))

    def test_refitted_ends_against_sympy_stats_likelihood(self):
        """Oracle (symbolic, third-party definitions): the likelihood built from sympy.stats' own Poisson(e s + b) and
        Binomial(1, e) densities for the same run (n 1000, b 0.1, 1 of 1, CL 0.999). For fixed s, sympy solves the
        score in e (clipped at the bound 1); the global fit at e = 1 solves the score in s. The ends of
        {s : 2 Delta NLL <= z^2}, found by bisection on that profile, agree with the printed ends to 1e-6 (lower) and
        1e-4 (upper) relative in s: the upper end lies where the profile is flat, so the core conditional fits' NLL
        tolerance moves it by about 1.4e-5 (review r2 S4)."""
        try:
            import sympy
            from sympy.stats import Binomial, Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        n, b, cl = 1000, 0.1, 0.999
        out, _ = R.rolke(R.RolkeSetup(n, b=b, eff_trials=1, eff_passed=1), cl, None)
        self.assertNotIn("error", out, out)
        ends = out.get("rolke") or out["not_used"]["rolke_asymptotic"]
        s_, e_ = sympy.symbols("s e", positive=True)
        log_pois = sympy.expand_log(sympy.log(density(Poisson("N", e_ * s_ + sympy.Rational(1, 10)))(n)), force=True)
        log_binom = sympy.expand_log(sympy.log(density(Binomial("K", 1, e_))(1)), force=True)
        nll = -(log_pois + log_binom)
        s_hat = [r for r in sympy.solve(sympy.diff(nll.subs(e_, 1), s_), s_) if r > 0]
        self.assertEqual(len(s_hat), 1)
        nll_min = nll.subs({e_: 1, s_: s_hat[0]})

        def profiled(s0):
            s0 = sympy.Rational(s0)   # the printed end, exactly
            num = sympy.numer(sympy.together(sympy.diff(nll.subs(s_, s0), e_)))
            roots = [r for r in sympy.Poly(num, e_).nroots(n=30) if r.is_real and r > 0]
            e0 = min([sympy.Integer(1)] + roots)
            return 2 * (nll.subs({s_: s0, e_: e0}) - nll_min)
        z2 = statistics.NormalDist().inv_cdf((1 + cl) / 2) ** 2
        t = lambda s0: float(sympy.N(profiled(s0), 30)) - z2  # noqa: E731
        for end, tol in (("lower", 1e-6), ("upper", 1e-4)):
            self.assertLess(abs(_root(t, ends[end]) / ends[end] - 1.0), tol, end)

    def test_large_n_binomial_efficiency_and_high_cl(self):
        """The review's repros: n 30000 and 100000 with a binomial efficiency, CL 0.9 and 0.9999, give JSON with an
        interval whose ends solve the profile equation (no traceback); the ends bracket s-hat."""
        for n, k, m, cl in ((100000, 40, 50, 0.9999), (30000, 8, 10, 0.9), (1000, 40, 50, 0.999)):
            out, _ = R.rolke(R.RolkeSetup(n, b=3.0, eff_trials=m, eff_passed=k), cl, None)
            self.assertNotIn("error", out, out)
            ends = out.get("rolke") or out["not_used"]["rolke_asymptotic"]
            self.assertLess(ends["lower"], ends["s_hat_bounded"])
            self.assertGreater(ends["upper"], ends["s_hat_bounded"])
            prob = R.iv.Problem(R.RolkeSetup(n, b=3.0, eff_trials=m, eff_passed=k).model(), "s")
            glob = prob.fit(None, None)
            for end in ("lower", "upper"):
                c = prob.profile(None, ends[end], glob)
                self.assertAlmostEqual(2 * (c.nll - glob.nll), ends["threshold"], delta=1e-3 * ends["threshold"],
                                       msg=(n, k, m, cl, end))

    def test_large_n_edge_case_is_json_not_a_traceback(self):
        """Negative (CLI): n 100000, b 3, 8 of 10 trials at CL 0.99 drove a conditional fit to e = 1, where ln(1 - e)
        raised (a traceback, no JSON); now the run ends as failed JSON with exit 1 or gives an interval."""
        code, out = cli("rolke", "--n", "100000", "--b", "3", "--eff-trials", "10", "--eff-passed", "8", "--cl", "0.99")
        self.assertIn(out["status"], ("ok", "failed", "incomplete"), out)
        self.assertEqual(code, {"ok": 0, "failed": 1, "incomplete": 3}[out["status"]], out)

    def test_passed_fraction_above_the_bound_is_not_rejected(self):
        """Negative (CLI; review r2 S3): k of m trials with k / m above 1 - 1e-9 (the bound of e when m > k) started the
        fit outside its bounds and was rejected (exit 2) as invalid input. The start is now clipped to the bound: 50
        events, b 2, 9999999999 of 1e10 trials gives the result for e = 1 (the known-efficiency ends to 1e-6; one
        failed trial is below the asymptotic-counts screen, so incomplete, exit 3)."""
        code, out = cli("rolke", "--n", "50", "--b", "2", "--eff-trials", "10000000000", "--eff-passed", "9999999999",
                        "--cl", "0.9")
        self.assertEqual((code, out["status"]), (3, "incomplete"), out)
        ends = out["not_used"]["rolke_asymptotic"]
        ref, _ = R.rolke(R.RolkeSetup(50, b=2.0), 0.9, None)
        for end in ("lower", "upper"):
            self.assertAlmostEqual(ends[end] / ref["rolke"][end], 1.0, delta=1e-6)

    def test_refit_with_a_nuisance_on_an_internal_bound_stays_failed(self):
        """Negative (CLI; review r2 B1): n 1, b 50, efficiency 0.5 +- 0.3 at CL 95 %. The refitted run printed the end
        where e reached its internal bound 1e-9 ([0, 5.4e8], exit 0). It fails (exit 1, no interval), and the error
        names the bound or the unbounded side (ROLKE-PROFILE-REFIT follow-up; ROLKE-UNBOUNDED-END)."""
        code, out = cli("rolke", "--n", "1", "--b", "50", "--efficiency", "0.5", "--sigma-eff", "0.3", "--cl", "0.95")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertIsNone(out.get("interval"), out)
        self.assertTrue("internal bound" in out["error"] or "unbounded" in out["error"], out["error"])

    # sci-fix ROLKE-UNBOUNDED-END (S1, user decision 2026-12-20): an upper end the likelihood does not have
    def test_unbounded_upper_end_fails_with_the_analytic_limit(self):
        """Oracle (analytic): n 1 below b 50 (known), efficiency 0.5 +- 0.3, CL 95 %. The fit is s = 0 with e at its
        mean; as s -> infinity e -> 0 with e s -> 0 again, so 2 Delta NLL tends to (0.5 / 0.3)^2 = 2.777..., below
        z^2 = 3.841: no finite upper end. FORK printed [0, 5.4e8], an end set by the bound e >= 1e-9."""
        code, out = cli("rolke", "--n", "1", "--b", "50", "--efficiency", "0.5", "--sigma-eff", "0.3", "--cl", "0.95")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertIn("unbounded on the upper side", out["error"])
        u = out["unbounded"]
        self.assertEqual((u["side"], u["parameter"]), ("upper", "e"))
        self.assertAlmostEqual(u["limit_2_delta_nll"], (0.5 / 0.3) ** 2, delta=1e-9)
        self.assertAlmostEqual(u["threshold"], statistics.NormalDist().inv_cdf(0.975) ** 2, delta=1e-12)

    def test_unbounded_upper_end_against_an_independent_profile(self):
        """Oracle (independent implementation, SciPy): for n 0, b 50 (known), efficiency 0.5 +- 0.3 at CL 95 % (FORK
        printed [0, 5.32e8]) the profile min_e [e s + b - n ln(e s + b) + (e - 0.5)^2 / 0.18] over e in (0, 1], by
        scipy.optimize.minimize_scalar (bounded, down to e = 1e-18), stays below z^2 from s = 1 to s = 1e13 (where
        e s <= 1e-5 even at that bound) and tends to 2.777...; the run fails as unbounded on the upper side."""
        from scipy.optimize import minimize_scalar
        n, b, e0, w = 0, 50.0, 0.5, 0.3
        def nll(s, e):
            mu = e * s + b
            return mu - n * math.log(mu) + 0.5 * ((e - e0) / w) ** 2
        def prof(s):
            r = minimize_scalar(lambda e: nll(s, e), bounds=(1e-18, 1.0), method="bounded", options={"xatol": 1e-16})
            return min(r.fun, nll(s, 1e-18), nll(s, 1.0))
        z2, base = statistics.NormalDist().inv_cdf(0.975) ** 2, nll(0.0, e0)
        values = [2 * (prof(10.0 ** k) - base) for k in range(14)]
        self.assertTrue(all(v < z2 for v in values), values)
        self.assertAlmostEqual(values[-1], (e0 / w) ** 2, delta=1e-3)
        code, out = cli("rolke", "--n", "0", "--b", "50", "--efficiency", "0.5", "--sigma-eff", "0.3", "--cl", "0.95")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertEqual(out["unbounded"]["side"], "upper", out)

    def test_unbounded_limit_against_sympy_stats_densities(self):
        """Oracle (symbolic, third-party definitions): n 0, b 50 (known), efficiency 0.5 +- 0.3 (FORK printed [0, 5.32e8]
        at CL 95 %). With sympy.stats' Poisson(e s + b) and Normal(e, 0.3) densities (the efficiency's measurement 0.5),
        the conditional minimum in e is e = 0.5 - 0.09 s, clipped at 0 for s >= 50 / 9; beyond it the profile no longer
        depends on s, so 2 Delta NLL tends to exactly 25 / 9, below z^2: the run fails as unbounded with that limit."""
        try:
            import sympy
            from sympy.stats import Normal, Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        s_, e_ = sympy.symbols("s e", nonnegative=True)
        e0, w, b = sympy.Rational(1, 2), sympy.Rational(3, 10), sympy.Integer(50)
        nll = -sympy.log(density(Poisson("N", e_ * s_ + b))(0)) - sympy.log(density(Normal("A", e_, w))(e0))
        nll = sympy.simplify(sympy.expand_log(nll, force=True))
        e_star = sympy.solve(sympy.diff(nll, e_), e_)
        self.assertEqual(e_star, [e0 - w ** 2 * s_])
        s_clip = sympy.solve(e_star[0], s_)[0]
        beyond = nll.subs(e_, 0)
        self.assertEqual(sympy.diff(beyond, s_), 0)
        limit = sympy.nsimplify(2 * (beyond - nll.subs({e_: e0, s_: 0})))
        self.assertEqual(limit, sympy.Rational(25, 9))
        before = sympy.simplify(2 * (nll.subs(e_, e_star[0]) - nll.subs({e_: e0, s_: 0})))
        self.assertEqual(sympy.simplify(before.subs(s_, s_clip) - limit), 0)   # continuous at the clip, rising to it
        code, out = cli("rolke", "--n", "0", "--b", "50", "--efficiency", "0.5", "--sigma-eff", "0.3", "--cl", "0.95")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertAlmostEqual(out["unbounded"]["limit_2_delta_nll"], float(limit), delta=1e-9)
        self.assertGreater(out["unbounded"]["threshold"], float(limit))

    def test_unbounded_exactly_when_the_efficiency_is_not_significant(self):
        """Oracle (analytic, located model): Rolke, Lopez and Conrad (arXiv:physics/0403059, sec. 2.2, p. 8) take
        x ~ Pois(e mu + b) and z ~ N(e, sigma_e); -2 ln lambda is the profile likelihood ratio (sec. 2.1, p. 4) and the
        interval ends where it reaches the chi2 quantile (sec. 2.3, p. 9). With b known, e = c / mu keeps the Poisson
        term at its best value for any mu while e -> 0, so -2 ln lambda -> (z / sigma_e)^2 as mu -> infinity, for every
        x. The interval is therefore unbounded exactly when (z / sigma_e)^2 is below the quantile: the condition for
        the ratio of two normal means that the denominator is not significantly different from 0 (von Luxburg and
        Franz, arXiv:0711.0198, sec. 2.1, p. 6). For z = 0.5, sigma_e = 0.3 the change is at CL 90.44 %: 95 % must
        fail with the limit 25/9; 90 % has a finite end, which solves -2 ln lambda = 2.7055 with the profiled e in
        closed form (a quadratic). Tolerances fixed before the first run: 1e-6 (limit), 1e-4 (the level)."""
        b, z, w = 50.0, 0.5, 0.3
        change = 2 * statistics.NormalDist().cdf(z / w) - 1
        self.assertTrue(0.90 < change < 0.95)
        for x in (0, 30, 50, 80):
            def nll(mu, e, x=x):
                rate = e * mu + b
                return rate - (x * math.log(rate) if x else 0.0) + 0.5 * ((e - z) / w) ** 2

            def profiled(mu, x=x):
                p, q = mu * mu * w * w + b - z * mu, w * w * mu * (b - x) - z * b
                e = (-p + math.sqrt(p * p - 4 * mu * q)) / (2 * mu)
                return nll(mu, max(e, 0.0), x)
            best = nll(max(0.0, (x - b) / z), z)
            with self.subTest(x=x, cl=0.90):
                out, _ = R.rolke(R.RolkeSetup(x, b=b, eff=z, sigma_eff=w), 0.90, None)
                end = (out.get("rolke") or out["not_used"]["rolke_asymptotic"])["upper"]
                self.assertAlmostEqual(2 * (profiled(end) - best), statistics.NormalDist().inv_cdf(0.95) ** 2,
                                       delta=1e-4)
            with self.subTest(x=x, cl=0.95):
                with self.assertRaises(R.RareFailed) as ctx:
                    R.rolke(R.RolkeSetup(x, b=b, eff=z, sigma_eff=w), 0.95, None)
                self.assertIn("unbounded on the upper side", str(ctx.exception))
                self.assertAlmostEqual(ctx.exception.fields["unbounded"]["limit_2_delta_nll"], 25 / 9, delta=1e-6)

    def test_pre_fix_emulation_prints_an_end_set_by_the_bound(self):
        """Negative control emulating the pre-fix code (both checks of ROLKE-UNBOUNDED-END switched off inside the
        test): n 0, b 50, efficiency 0.5 +- 0.3 at CL 95 % prints a finite upper end, and that end grows 1000-fold when
        the fit's bound of e moves from 1e-9 to 1e-12: it is the bound's, not the likelihood's."""
        ends = []
        with mock.patch.object(R.RolkeSetup, "limit_at_infinite_s", lambda self: None, create=True), \
                mock.patch.object(R.RolkeSetup, "internal_bound", lambda self, th: None, create=True):
            for lower in (1e-9, 1e-12):
                setup = R.RolkeSetup(0, b=50.0, eff=0.5, sigma_eff=0.3)
                setup.rows[2]["lower"] = lower
                out, _ = R.rolke(setup, 0.95, None)
                ends.append(out["interval"]["upper"])
        self.assertAlmostEqual(ends[1] / ends[0], 1000.0, delta=1.0)

    def test_unbounded_verdict_does_not_depend_on_the_internal_bound(self):
        """Invariant: moving the fit's bound of e from 1e-9 to 1e-12 must not change the verdict. FORK's upper end grew
        with the bound (5.32e8 -> 5.32e11, it was the bound's); now both give the same unbounded failure and limit."""
        verdicts = []
        for lower in (1e-9, 1e-12):
            setup = R.RolkeSetup(0, b=50.0, eff=0.5, sigma_eff=0.3)
            setup.rows[2]["lower"] = lower
            with self.assertRaises(R.RareFailed) as ctx:
                R.rolke(setup, 0.95, None)
            verdicts.append((ctx.exception.fields["unbounded"]["side"],
                             round(ctx.exception.fields["unbounded"]["limit_2_delta_nll"], 9)))
        self.assertEqual(verdicts[0], verdicts[1])

    def test_limit_fit_failure_fails_closed(self):
        """S4 hardening: when the fit with e fixed at its mean (the s -> infinity limit) does not converge while the
        global fit does, the run fails (not bracketed) rather than fall back to the scan, which can stop at a spurious
        finite end; with toys only the asymptotic upper end is withheld (marker limit_not_evaluated)."""
        self.assertFalse(math.isnan(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3).limit_at_infinite_s()))
        self.assertIsNone(R.RolkeSetup(1, b=50.0, eff_trials=50, eff_passed=40).limit_at_infinite_s())
        with mock.patch.object(R.RolkeSetup, "limit_at_infinite_s", lambda self: math.nan):
            with self.assertRaises(R.RareFailed) as ctx:
                R.rolke(R.RolkeSetup(1, b=3.0, eff=0.8, sigma_eff=0.08), 0.9, None)
            self.assertIn("not bracketed", str(ctx.exception))
            self.assertIn("could not be evaluated", str(ctx.exception))
            self.assertEqual(ctx.exception.fields["limit_not_evaluated"]["side"], "upper")
            self.assertIn("could not be evaluated", ctx.exception.fields["limit_not_evaluated"]["reason"])
            out, _ = R.rolke(R.RolkeSetup(0, b=50.0, eff=0.5, sigma_eff=0.3), 0.95,
                             None, (100, 202666999, "conditional-fixed-aux", 0.0, 50.0, 6))
        self.assertEqual((out.get("status", "ok"), out["interval"]), ("ok", {"lower": 0.0, "upper": 0.0}))
        self.assertIsNone(out["rolke"]["upper"])
        self.assertIn("limit_not_evaluated", out["rolke"])

    def test_limit_fit_evaluation_error_is_not_evaluated(self):
        """A model-evaluation error in the fit with e fixed at its mean gives NaN (limit_not_evaluated), not a
        traceback (review r4 nit)."""
        setup = R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3)
        with mock.patch.object(R.iv.Problem, "fit", side_effect=R.ms.ModelEvaluationError("the NLL raised")):
            self.assertTrue(math.isnan(setup.limit_at_infinite_s()))

    # sci-fix ROLKE-BINOMIAL-TOYS (S2, orchestrator ruling 2026-12-20): toy fits of a binomial efficiency near e = 1
    def test_binomial_toy_fit_near_one_against_sympy_stats(self):
        """Oracle (symbolic, sympy.stats densities): the toy dataset n' = 1 with 19 of 20 trials and b = 1 (known), the
        global fit. sympy.stats' Poisson(e s + 1) at 1 and Binomial(20, e) at 19: the score in e at s = 0 gives e = 19/20,
        and the derivative in s at s = 0 is e (1 - n' / b) = 0, with the Hessian positive in s >= 0: the minimum is
        (s, e) = (0, 19/20). The fit must converge there and reach that NLL (the constant offset of the two NLLs is
        taken at an unrelated point). FORK's fit stepped to e = 1, where -(m - k) ln(1 - e) raised (a failed toy)."""
        try:
            import sympy
            from sympy.stats import Binomial, Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        s_, e_ = sympy.symbols("s e", nonnegative=True)
        nll = -sympy.log(density(Poisson("N", e_ * s_ + 1))(1)) - sympy.log(density(Binomial("K", 20, e_))(19))
        nll = sympy.expand_log(sympy.simplify(nll), force=True)
        e_hat = sympy.solve(sympy.diff(nll.subs(s_, 0), e_), e_)
        self.assertEqual(e_hat, [sympy.Rational(19, 20)])
        self.assertEqual(sympy.simplify(sympy.diff(nll, s_).subs({s_: 0, e_: e_hat[0]})), 0)
        self.assertGreater(sympy.diff(nll, s_, 2).subs({s_: 0, e_: e_hat[0]}), 0)
        setup = R.RolkeSetup(3, b=1.0, eff_trials=20, eff_passed=19)
        prob = R.iv.Problem(setup.model(), "s")
        toy = {"observed": [1.0], "aux": [0.0, 19.0]}
        try:
            fit = prob.fit(toy, None)
        except R.ms.ModelEvaluationError as exc:
            self.fail(f"the toy fit raised: {exc}")
        self.assertTrue(fit.ok, fit.reasons)
        self.assertAlmostEqual(fit.x[0], 0.0, delta=1e-6)
        self.assertAlmostEqual(fit.x[2], 0.95, delta=1e-6)
        ref = (3.0, 1.0, 0.5)    # offset point: the module's NLL minus sympy's there
        offset = setup.nll_parts(ref, 1.0, [0.0, 19.0]) - float(nll.subs({s_: ref[0], e_: ref[2]}))
        expected = float(nll.subs({s_: 0, e_: e_hat[0]})) + offset
        self.assertAlmostEqual(fit.nll, expected, delta=1e-9 * abs(expected))

    def test_binomial_toys_near_one_have_no_failed_toys(self):
        """Behavioral (review r4 C1 repro): n 3, b 1, 19 of 20, CL 90 %, 100 toys at seed 880079, conditional-fixed-aux,
        0..20 in 11 points. FORK: incomplete [0, 6] with 67 failed toys (fits that reached e = 1), so mu = 0 was
        accepted with p = 0.10 from 59 toys; now ok [2, 6] with no failed toy (mu = 0: p = 0.06 from 100)."""
        code, out = cli("rolke", "--n", "3", "--b", "1", "--eff-trials", "20", "--eff-passed", "19", "--cl", "0.9",
                        "--toys", "100", "--seed", "880079", "--ensemble", "conditional-fixed-aux", "--poi-range", "0",
                        "20", "--points", "11")
        self.assertEqual((code, out["status"], out["interval"]), (0, "ok", {"lower": 2.0, "upper": 6.0}), out)
        rows = out["engine"]["construction"]["rows"]
        self.assertTrue(all(r["tests"]["two-sided"]["failed"] == 0 for r in rows), rows)
        self.assertEqual(rows[0]["tests"]["two-sided"]["n"], 100)

    # sci-fix ROLKE-BINOMIAL-EFFICIENCY-COORDINATE: fits with k / m close to 1
    def test_binomial_efficiency_near_one_closed_form(self):
        """No event (n = 0) and a known b: s-hat = 0 and e-hat = k / m. At fixed s the profiled e solves
        s e^2 - (s + m) e + k = 0, and the upper end solves 2 [NLL_p(s) - NLL_p(0)] = z^2, with
        NLL_p(s) = e s - k ln e - (m - k) ln(1 - e)."""
        z2 = 1.6448536269514722 ** 2
        for m, k in ((20, 19), (50, 49), (100, 97), (1000, 995), (10000, 9999), (100000, 99990)):
            def nll(s, _m=m, _k=k):
                b = s + _m
                e = 2 * _k / (b + math.sqrt(b * b - 4 * s * _k))
                fail = (_m - _k) / (_m + s * (1 - e)) if s else (_m - _k) / _m   # 1 - e, refined below
                for _ in range(60):   # (1 - e)(m + s e - ...) form without cancellation: 1 - e = (m - k) / (m - s e)
                    fail = (_m - _k) / (_m - s * (1 - fail))
                return (1 - fail) * s - _k * math.log1p(-fail) - (_m - _k) * math.log(fail)
            out, _ = R.rolke(R.RolkeSetup(0, b=5.0, eff_trials=m, eff_passed=k), 0.9, None)
            asym = out.get("not_used", {}).get("rolke_asymptotic") or out.get("rolke")
            self.assertIsNotNone(asym, (m, k, out.get("error")))
            self.assertAlmostEqual(asym["theta_hat"]["e"], k / m, delta=1e-3 * (m - k) / m)
            self.assertEqual(asym["lower"], 0.0)
            self.assertAlmostEqual(2 * (nll(asym["upper"]) - nll(0.0)), z2, delta=2e-4)

    def test_binomial_efficiency_near_one_against_scipy(self):
        """Oracle (third party): the profile of -ln[Poisson(n; e s + b) Binomial(k; m, e)] from scipy.stats, minimized over
        1 - e on a logarithmic scale by scipy.optimize; the upper end is its crossing of z^2, found by brentq."""
        try:
            from scipy import optimize, stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        z2 = float(stats.chi2.ppf(0.9, 1))
        for n, b, m, k in ((1, 1.0, 50, 49), (0, 2.0, 100, 98), (3, 5.0, 1000, 995), (2, 3.0, 10000, 9995)):
            def nll(s, u, _n=n, _b=b, _m=m, _k=k):
                fail = math.exp(u)
                return -stats.poisson.logpmf(_n, (1 - fail) * s + _b) - stats.binom.logpmf(_m - _k, _m, fail)

            def profile(s):
                return optimize.minimize_scalar(lambda u: nll(s, u), bounds=(math.log(0.01 / m), math.log(0.5)),
                                                method="bounded", options={"xatol": 1e-10}).fun
            least = profile(0.0)   # n <= b: the best signal is 0
            end = optimize.brentq(lambda s: 2 * (profile(s) - least) - z2, 1e-6, 50.0, xtol=1e-9)
            out, _ = R.rolke(R.RolkeSetup(n, b=b, eff_trials=m, eff_passed=k), 0.9, None)
            asym = out.get("not_used", {}).get("rolke_asymptotic") or out.get("rolke")
            self.assertIsNotNone(asym, (m, k, out.get("error")))
            self.assertAlmostEqual(asym["upper"], end, delta=2e-4 * end)

    def test_binomial_toys_near_one_converge(self):
        """n 3, b 1, 49 of 50, 100 toys: before, toy fits with k' near 50 failed, s = 0 was accepted from the toys
        left and the run ended incomplete with [0, 6]."""
        code, out = cli("rolke", "--n", "3", "--b", "1", "--eff-trials", "50", "--eff-passed", "49", "--cl", "0.9",
                        "--toys", "100", "--seed", "880079", "--ensemble", "conditional-fixed-aux", "--poi-range", "0",
                        "20", "--points", "11")
        self.assertEqual((code, out["status"], out["interval"]), (0, "ok", {"lower": 2.0, "upper": 6.0}), out)
        self.assertTrue(all(r["tests"]["two-sided"]["failed"] == 0 for r in out["engine"]["construction"]["rows"]))

    def test_all_trials_passed_keeps_the_fit_in_e(self):
        """k = m: the minimum is the bound e = 1 itself."""
        out, _ = R.rolke(R.RolkeSetup(60, b=20.0, eff_trials=50, eff_passed=50), 0.9, None)
        self.assertEqual(out["rolke"]["theta_hat"]["e"], 1.0)

    # sci-fix ROLKE-FIT-FAILED-CONVEX: a fit that does not converge takes the exact minimum of the convex problem
    def test_failed_fit_takes_the_stationary_point_of_sympy_stats(self):
        """Oracle (symbolic, sympy.stats densities): three events, no OFF event at tau = 2 and 50 of 50 trials, s = 0.
        The score in b of -ln[Poisson(b) at 3] - ln[Poisson(2 b) at 0] gives b = 1; -ln[Binomial(50, e) at 50] falls with
        e, so e = 1. The fit started from the global fit (b = 0, where Poisson(b) at 3 is 0) must end there."""
        try:
            import sympy
            from sympy.stats import Binomial, Poisson, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        b_, e_ = sympy.symbols("b e", positive=True)
        nll = -sympy.log(density(Poisson("N", b_))(3)) - sympy.log(density(Poisson("M", 2 * b_))(0))
        b_hat = sympy.solve(sympy.diff(sympy.expand_log(nll, force=True), b_), b_)
        self.assertEqual(b_hat, [1])
        slope = sympy.simplify(sympy.diff(-sympy.log(density(Binomial("K", 50, e_))(50)), e_))
        self.assertTrue(slope.is_negative)
        setup = R.RolkeSetup(3, off=0, tau=2.0, eff_trials=50, eff_passed=50)
        prob = R._RolkeProblem(setup.model(), setup)
        fit = prob.profile(None, 0.0, prob.fit())
        self.assertTrue(fit.ok, fit.reasons)
        for value, expected in zip(fit.x, (0.0, 1.0, 1.0)):
            self.assertAlmostEqual(value, expected, delta=1e-6)

    def test_flat_profile_end_without_events_closed_form(self):
        """Oracle (analytic): no event and 1 of 1 trials passed. The background separates, and min over e of
        e s - ln e is 1 + ln s for s >= 1, against 0 at s = 0: the upper end is exp(z^2 / 2 - 1), 5.3e5 at CL 0.9999999.
        Before, the conditional fits stopped and the run failed."""
        for cl in (0.999, 0.99999, 0.9999999):
            z = statistics.NormalDist().inv_cdf((1 + cl) / 2)
            try:
                out, _ = R.rolke(R.RolkeSetup(0, off=200, tau=0.5, eff_trials=1, eff_passed=1), cl, None)
            except R.RareFailed as exc:
                self.fail(f"CL {cl}: {exc}")
            end = (out.get("rolke") or out["not_used"]["rolke_asymptotic"])["upper"]
            self.assertAlmostEqual(end / math.exp(0.5 * z * z - 1.0), 1.0, delta=1e-4)

    def test_toys_with_an_off_count_of_zero_have_no_failed_fit(self):
        """n 0, no OFF event at tau 2, 999 of 1000, 100 toys: before, 152 toys failed (invalid_domain: their fits
        started at b = 0) and the run ended incomplete. The replaced fits are counted as an event."""
        with own_verdict():
            code, out = main_in_process("rolke", "--n", "0", "--off", "0", "--tau", "2", "--eff-trials", "1000", "--eff-passed",
                                        "999", "--cl", "0.9", "--toys", "100", "--seed", "990528", "--ensemble",
                                        "unconditional-prior", "--poi-range", "0", "20", "--points", "11")
        fits = out["engine"]["fit_diagnostics"]
        self.assertEqual((code, out["status"], fits["toy"]["failed"]), (0, "ok", 0), out.get("incomplete_reasons"))
        self.assertTrue(all(r["tests"]["two-sided"]["failed"] == 0 for r in out["engine"]["construction"]["rows"]))
        self.assertGreater(fits["events"]["rolke_exact_minimum"], 0)

    def test_failed_data_fits_take_the_closed_form_global_fit(self):
        """Oracle (analytic): with s free the terms separate, so b and e sit at their measurements and s = (n - b) / e. The
        fits of these data failed before (CL 0.9): 1000 events at b 2e-4 and efficiency 1e-4, and 25 events at b 0 +- 1 and
        0.02 +- 0.001."""
        for n, extra, expected in ((1000, {"b": 2e-4, "eff": 1e-4}, 9999998.0),
                                   (25, {"b": 0.0, "sigma_b": 1.0, "eff": 0.02, "sigma_eff": 0.001}, 1250.0)):
            out, _ = R.rolke(R.RolkeSetup(n, **extra), 0.9, None)
            self.assertIsNone(out.get("error"), (n, extra))
            self.assertAlmostEqual(out["rolke"]["s_hat_bounded"] / expected, 1.0, delta=1e-6)
            self.assertTrue(out["interval"]["lower"] < expected < out["interval"]["upper"])

    def test_a_correct_run_with_few_toys_seldom_fails_the_ensemble_check(self):
        """Oracle (third party): scipy.stats' Poisson probabilities. A correct run fails when all T toys show the same OFF
        count k and the check decides; over all k that has probability sum p_k^T, at most 1e-3. With the probability of the
        observed count alone as the limit (the check before) it was 2.2 % for 2 toys."""
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        setup = R.RolkeSetup(165, off=160, tau=1.0)
        chance = {k: stats.poisson.pmf(k, 160.0) for k in range(40, 400)}
        for toys in (2, 3, 5, 10, 50):
            with self.subTest(toys):
                fails = [k for k in chance if setup.ensemble_undecidable(
                    "conditional-fluctuated-aux", [[float(k)]] * toys, [[0.0, 160.0, 1.0]] * toys) is None]
                self.assertTrue(fails)
                self.assertLessEqual(math.fsum(chance[k] ** toys for k in fails), 1e-3)
        self.assertGreater(math.fsum(p ** 2 for p in chance.values() if p ** 2 < 1e-3), 0.02)

    def test_nearly_unbounded_end_uses_the_exact_minimum(self):
        """Relative widths just below 1 / z: 1e-5 in the NLL moves the upper end by a factor 2.5 (n 16408). The expected
        ends come from 40-digit arithmetic (mpmath) and the closed form of the best efficiency."""
        try:
            import mpmath as mp
        except ImportError:
            self.skipTest("mpmath is not installed")
        from core.stats.fit_diagnostics import newton_fit

        def own_unit(f, x, free, unit=None):
            return [max(1.0, abs(x[i])) for i in free]
        for n, eff, width in ((16408, 0.2876997777720587, 0.2876918579527216), (15021, 0.25854371998067516, 0.2585310339705878)):
            with self.subTest(n), mp.workdps(40):
                level = mp.erfinv(mp.mpf("0.6827")) ** 2
                e0, w = mp.mpf(eff), mp.mpf(width)

                def excess(log_s, n=n, e0=e0, w=w, level=level):
                    s = mp.exp(log_s)
                    k, q = e0 - s * w * w, 4 * n * w * w
                    e = q / 2 / (mp.sqrt(k * k + q) - k)
                    return s * e - n + n * mp.log(n / (s * e)) + ((e - e0) / w) ** 2 / 2 - level
                low, high = mp.log(100 * n), mp.log(mp.mpf(10) ** 13)
                for _ in range(90):
                    mid = (low + high) / 2
                    low, high = (mid, high) if excess(mid) < 0 else (low, mid)
                out, _ = R.rolke(R.RolkeSetup(n, b=0.0, eff=eff, sigma_eff=width), 0.6827, None)
                self.assertAlmostEqual(out["interval"]["upper"] / float(mp.exp(low)), 1.0, delta=1e-3)
                with mock.patch.object(R.iv, "resolved_fit", newton_fit, create=True), \
                        mock.patch.object(R.iv, "conditional_units", own_unit, create=True):     # also with coarse core fits
                    out, _ = R.rolke(R.RolkeSetup(n, b=0.0, eff=eff, sigma_eff=width), 0.6827, None)
                self.assertAlmostEqual(out["interval"]["upper"] / float(mp.exp(low)), 1.0, delta=1e-3)

    def test_limit_at_infinite_signal_takes_the_exact_minimum(self):
        """The limit of the profile for s -> infinity is a fit with e fixed: with 1000 events, b 2e-4 and e 1e-4 the
        engine's fit fails, and the limit is ln-density at mu = n plus (e / sigma)^2 / 2."""
        setup = R.RolkeSetup(1000, b=2e-4, eff=1e-4, sigma_eff=2e-5)
        with own_verdict():
            found = setup.limit_at_infinite_s()
        self.assertAlmostEqual(found, 1000 - 1000 * math.log(1000) + math.lgamma(1001) + 12.5, delta=1e-6)
        self.assertEqual(setup.replaced["asymptotic_interval"], 1)   # the replaced fit is counted with the interval

    def test_fit_without_a_finite_minimum_stays_failed_and_counted(self):
        """Negative: where the NLL is infinite everywhere (mocked) the fit fails, and the log counts it once as failed and
        as no replaced fit."""
        setup = R.RolkeSetup(3, b=1.0, eff_trials=50, eff_passed=49)
        prob = R._RolkeProblem(setup.model(), setup)
        with mock.patch.object(R.RolkeSetup, "nll_parts", lambda *a: math.inf):
            self.assertFalse(prob.fit(None, 0.0).ok)
        found = prob.log.summary()
        self.assertEqual((found["observed"]["fits"], found["observed"]["failed"], found["events"]), (1, 1, {}))

    def test_widths_beyond_a_double_keep_the_numerical_fit(self):
        """A width whose square overflows: the exact minimum cannot be computed, so the numerical fit is kept and the run
        ends with JSON, not a traceback. b is then free, and the lower end is 0; an efficiency known to 1e200 leaves the
        upper side unbounded. A failed fit without an exact minimum stays failed."""
        code, out = main_in_process("rolke", "--n", "50", "--b", "10", "--sigma-b", "1e155")
        self.assertEqual((code, out["status"], out["interval"]["lower"]), (0, "ok", 0.0))
        self.assertGreater(out["interval"]["upper"], 50.0)
        code, out = main_in_process("rolke", "--n", "50", "--b", "10", "--sigma-eff", "1e200")
        self.assertEqual((code, out["unbounded"]["side"]), (1, "upper"))
        setup = R.RolkeSetup(50, b=10.0, sigma_b=1.0)
        prob = R._RolkeProblem(setup.model(), setup)
        failed = R.iv.Fit([1.0, 1.0, 1.0], 0.0, False, ["mocked"], {}, None)
        lost = R.iv.Fit([math.nan] * 3, math.nan, True, [], {}, None)
        for exact in ({"side_effect": OverflowError}, {"side_effect": R.ms.ModelEvaluationError}, {"return_value": lost}):
            with mock.patch.object(R._RolkeProblem, "_numerical_fit", return_value=failed), \
                    mock.patch.object(R._RolkeProblem, "exact_minimum", **exact):
                self.assertIs(prob.fit(None, 1.0), failed)
        self.assertEqual(prob.log.summary()["events"], {})

    def test_every_replaced_fit_is_printed(self):
        """n 3, no OFF event at tau 2, 50 of 50, 20 toys: replaced_fits counts the fits of the asymptotic interval, of the
        toys' generation points and of the construction, and its sum is the number of all replaced fits of the run. A run
        without toys prints its count too, and a run with ordinary fits prints zeros."""
        total, real = [], R._RolkeProblem.fit

        def counted(prob, *args, **kwargs):
            before = prob.log.events[R.EXACT_EVENT]
            found = real(prob, *args, **kwargs)
            total.append(prob.log.events[R.EXACT_EVENT] - before)
            return found
        case = ("rolke", "--n", "3", "--off", "0", "--tau", "2", "--eff-trials", "50", "--eff-passed", "50")
        with own_verdict(), mock.patch.object(R._RolkeProblem, "fit", counted):
            _, out = main_in_process(*case, "--toys", "20", "--seed", "5", "--ensemble", "conditional-fixed-aux",
                                     "--poi-range", "0", "10", "--points", "3")
            count = out["replaced_fits"]
            self.assertEqual(sum(count.values()), sum(total))
            self.assertEqual(count["toy_construction"], out["engine"]["fit_diagnostics"]["events"]["rolke_exact_minimum"])
            self.assertTrue(all(count[k] > 0 for k in ("asymptotic_interval", "toy_generation", "toy_construction")), count)
            total.clear()
            _, out = main_in_process(*case)
            self.assertEqual((sum(out["replaced_fits"].values()), out["replaced_fits"]["asymptotic_interval"] > 0),
                             (sum(total), True))
        _, out = main_in_process("rolke", "--n", "30", "--b", "10", "--sigma-b", "1", "--efficiency", "0.5")
        self.assertEqual(set(out["replaced_fits"].values()), {0})

    def test_generation_point_whose_fit_failed_stops_the_run(self):
        """The toys' generation point is a conditional fit. When it fails (mocked), no toys are made at start values."""
        real = R._RolkeProblem.fit

        def fit(prob, *args, **kwargs):
            found = real(prob, *args, **kwargs)
            if prob.use == "toy_generation":
                found.ok, found.reasons = False, ["mocked"]
            return found
        with mock.patch.object(R._RolkeProblem, "fit", fit):
            code, out = main_in_process("rolke", "--n", "30", "--b", "10", "--sigma-b", "1", "--toys", "5", "--seed", "5",
                                        "--ensemble", "conditional-fixed-aux", "--poi-range", "0", "10", "--points", "2")
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertIn("generation point", out["error"])

    # sci-fix ROLKE-FLAT-PROFILE-END: a converged fit above the exact minimum moved the upper end of a flat profile
    def test_flat_profile_end_against_scipy_densities(self):
        """Oracle (third party): the upper end from scipy.stats' Poisson, binomial and normal densities, minimized over
        ln b and ln e by scipy.optimize (Nelder-Mead from three starts, no plugin code), and brentq in ln s. OFF 200 at
        tau 0.5 with 1 of 1 trials printed 7.5e7 instead of 4.3e10 (n 30000, CL 0.9999999).
        The Gaussian case, far from saturation, is a control: it was right before."""
        try:
            from scipy import optimize, stats
        except ImportError:
            self.skipTest("SciPy is not installed")

        def least(n, s, eff):   # s None: the global fit, over ln s too
            def nll(q):
                b, e = math.exp(q[0]), math.exp(min(q[1], 0.0))
                signal = e * (s if s is not None else math.exp(q[2]))
                term = (-stats.binom.logpmf(1, 1, e) if eff is None else
                        -stats.norm.logpdf(eff[0], e, eff[1]) + stats.norm.logpdf(0.0, 0.0, eff[1]))
                return (term - stats.poisson.logpmf(n, signal + b) - stats.poisson.logpmf(200, 0.5 * b)
                        + 1e3 * max(q[1], 0.0))
            best = math.inf
            for e0 in (0.9, min(1.0, 1.01 * (n - 400) / s), min(1.0, 2.0 * n / s)) if s is not None else (0.8, 0.9, 0.95):
                q0 = [math.log(400.0), math.log(e0)] + ([] if s is not None else [math.log((n - 400) / e0)])
                for _ in range(3):   # restarts of the simplex
                    r = optimize.minimize(nll, q0, method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-9,
                                                                                  "maxiter": 4000, "maxfev": 4000})
                    q0 = list(r.x)
                best = min(best, float(r.fun))
            return best
        for n, cl, eff in ((30000, 0.99999, None), (30000, 0.9999999, None),
                           (30000, 0.999, (0.8, 0.08))):
            z2 = float(stats.chi2.ppf(cl, 1))
            low = least(n, None, eff)
            out, _ = R.rolke(R.RolkeSetup(n, off=200, tau=0.5, **({"eff_trials": 1, "eff_passed": 1} if eff is None else
                                                                  {"eff": eff[0], "sigma_eff": eff[1]})), cl, None)
            end = math.exp(optimize.brentq(lambda v: 2 * (least(n, math.exp(v), eff) - low) - z2,
                                           math.log(1.05 * n / (eff or (1.0,))[0]), math.log(1e13), xtol=1e-7))
            asym = out.get("rolke") or out["not_used"]["rolke_asymptotic"]
            self.assertAlmostEqual(asym["upper"] / end, 1.0, delta=1e-4, msg=str((n, cl, eff, end)))

    def test_saturating_gaussian_efficiency_end_against_scipy_densities(self):
        """Oracle (third party): a Gaussian efficiency whose (e / sigma)^2 is just above z^2, so the profile levels off just
        above z^2. scipy.stats' Poisson and normal densities, minimized over ln e by scipy.optimize (bounded Brent, no plugin
        code), give the end by brentq in ln s. These ends were printed, status ok: n 100, CL 0.9 gave 143254.6 instead of
        333940.2. The last case, sigma / e = 0.58, was right before: every wrong end lay above 2000 sqrt(n)."""
        try:
            from scipy import optimize, stats
        except ImportError:
            self.skipTest("SciPy is not installed")

        def least(n, b, s, eff):
            r = optimize.minimize_scalar(lambda u: -stats.poisson.logpmf(n, math.exp(u) * s + b)
                                         - stats.norm.logpdf(eff[0], math.exp(u), eff[1]),
                                         bounds=(math.log((n - b) / s) - 0.5, min(0.0, math.log((n - b) / s) + 0.5)),
                                         method="bounded", options={"xatol": 1e-11})
            return float(r.fun)
        for n, b, eff, cl, wrong in ((100, 2.0, (0.5, 0.3038), 0.9, True), (50000, 100.0, (0.5, 0.2995), 0.9, True),
                                     (100, 2.0, (0.5, 0.502), 0.68, True), (1000, 100.0, (0.5, 0.255), 0.95, True),
                                     (1000, 100.0, (0.5, 0.1665), 0.9973, True), (100, 2.0, (0.5, 0.29), 0.9, False)):
            z2 = float(stats.chi2.ppf(cl, 1))
            low = -stats.poisson.logpmf(n, n) - stats.norm.logpdf(eff[0], eff[0], eff[1])
            out, _ = R.rolke(R.RolkeSetup(n, b=b, eff=eff[0], sigma_eff=eff[1]), cl, None)
            end = math.exp(optimize.brentq(lambda v: 2 * (least(n, b, math.exp(v), eff) - low) - z2,
                                           math.log(3 * n / eff[0]), math.log(1e10), xtol=1e-9))
            self.assertAlmostEqual(out["interval"]["upper"] / end, 1.0, delta=2e-4, msg=str((n, cl, eff, end)))
            self.assertEqual(end > 2000 * math.sqrt(n), wrong, (n, cl, eff, end))

    def test_exact_minimum_against_scipy(self):
        """Oracle (third party): exact_minimum itself, for every background and efficiency kind, global and at fixed signals,
        against scipy.optimize (L-BFGS-B from several starts) on a sum of scipy.stats log densities written here. Its
        point must have the NLL of its own coordinates and lie on the minimum: no lower NLL anywhere scipy looks."""
        try:
            from scipy import optimize, stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        backgrounds = ({"b": 3.0}, {"b": 3.0, "sigma_b": 1.0}, {"b": 0.0, "sigma_b": 1.0}, {"b": 0.5, "sigma_b": 4.0},
                       {"off": 0, "tau": 2.0}, {"off": 9, "tau": 0.5})
        efficiencies = ({"eff": 0.4}, {"eff": 0.4, "sigma_eff": 0.05}, {"eff": 0.9, "sigma_eff": 0.3},
                        {"eff_trials": 50, "eff_passed": 40}, {"eff_trials": 5, "eff_passed": 5})

        def density(n, bkg, eff):
            def nll(s, b, e):
                total = -stats.poisson.logpmf(n, e * s + b)
                if "tau" in bkg:
                    total -= stats.poisson.logpmf(bkg["off"], bkg["tau"] * b)
                elif "sigma_b" in bkg:
                    total -= stats.norm.logpdf(bkg["b"], b, bkg["sigma_b"])
                if "sigma_eff" in eff:
                    total -= stats.norm.logpdf(eff["eff"], e, eff["sigma_eff"])
                elif "eff_trials" in eff:
                    total -= stats.binom.logpmf(eff["eff_passed"], eff["eff_trials"], e)
                return float(total)
            return nll
        for n in (0, 2, 60):
            for bkg in backgrounds:
                for eff in efficiencies:
                    setup = R.RolkeSetup(n, **bkg, **eff)
                    prob = R._RolkeProblem(setup.model(), setup)
                    nll = density(n, bkg, eff)
                    e0, b0 = eff.get("eff", 0.8), bkg.get("b", 4.0)
                    vary_b, vary_e = "sigma_b" in bkg or "tau" in bkg, "eff" not in eff or "sigma_eff" in eff
                    for mu in (None, 0.0, 400.0):
                        x = prob.exact_minimum(None, mu).x

                        def point(q, mu=mu):   # (s, b, e) from the scaled free coordinates
                            q = list(q)
                            return (q.pop(0) * 100.0 if mu is None else mu, q.pop(0) * 10.0 if vary_b else b0,
                                    q.pop(0) if vary_e else e0)
                        size = (mu is None) + vary_b + vary_e
                        best = nll(*point([])) if not size else math.inf
                        for start in ((0.1, 0.3, 0.7), (0.02, 1.2, 0.05)) if size else ():
                            q0 = [v for v, used in zip(start, (mu is None, vary_b, vary_e)) if used]
                            box = [v for v, used in zip(((0, 50), (1e-9, 20), (1e-9, 1)), (mu is None, vary_b, vary_e)) if used]
                            r = optimize.minimize(lambda q: min(nll(*point(q)), 1e6), q0, method="L-BFGS-B", bounds=box,
                                                  options={"ftol": 1e-14, "gtol": 1e-9})
                            best = min(best, float(r.fun))
                        self.assertLess(nll(*x), best + 1e-7, (n, bkg, eff, mu, x))
                        self.assertGreater(nll(*x), best - 1e-3, (n, bkg, eff, mu, x))

    def test_flat_profile_rises_with_ln_s_against_sympy_stats(self):
        """Oracle (symbolic, sympy.stats densities): with e s and b held at their best values the NLL of 1 of 1 trials is
        -ln[Binomial(1, e) at 1] + constant = ln s + constant, so between two s with e < 1 the conditional NLL rises by
        exactly ln(s2 / s1). Also an invariant of any correct fit: the best e s and b do not depend on s. A kept fit lies
        within EDM_TOL = 1e-5 of the minimum: 2e-5 in a difference, sqrt(2e-5) = 0.0045 relative in e."""
        try:
            import sympy
            from sympy.stats import Binomial, density
        except ImportError:
            self.skipTest("SymPy is not installed")
        s_, mean = sympy.symbols("s mean", positive=True)
        term = sympy.expand_log(-sympy.log(density(Binomial("K", 1, mean / s_))(1)), force=True)
        rise = sympy.lambdify(s_, term - term.subs(s_, 1), "math")
        for n, off, tau in ((30000, 200, 0.5), (100000, 200, 0.5), (1000, 4, 2.0)):
            setup = R.RolkeSetup(n, off=off, tau=tau, eff_trials=1, eff_passed=1)
            prob = R._RolkeProblem(setup.model(), setup)
            glob = prob.fit()
            fits = [(s, prob.profile(None, s, glob)) for s in (3.0 * n, 100.0 * n, 1e4 * n)]
            for (s1, first), (s2, second) in zip(fits, fits[1:]):
                self.assertTrue(first.ok and second.ok)
                self.assertAlmostEqual(second.nll - first.nll, rise(s2) - rise(s1), delta=2e-5)
                self.assertAlmostEqual(second.x[2] * s2 / (first.x[2] * s1), 1.0, delta=0.01)

    def test_pre_fix_emulation_prints_an_end_inside_the_interval(self):
        """Negative control emulating the pre-fix code (no fit takes the exact minimum, and the core fit accepts a point
        beside a narrow minimum as before INTERVALS-PROFILE-STEP-TOO-COARSE): OFF 200 at tau 0.5, 1 of 1 trials, n 30000,
        CL 0.99999 gives an upper end where the exact profile is still far below z^2, so it is no end."""
        setup = R.RolkeSetup(30000, off=200, tau=0.5, eff_trials=1, eff_passed=1)
        with mock.patch.object(R._RolkeProblem, "exact_minimum", side_effect=ValueError, create=True), own_verdict():
            out, _ = R.rolke(setup, 0.99999, None)
        end = out["not_used"]["rolke_asymptotic"]["upper"]
        prob = R._RolkeProblem(setup.model(), setup)
        rise = 2.0 * (prob.exact_minimum(None, end).nll - prob.exact_minimum().nll)
        self.assertLess(rise, statistics.NormalDist().inv_cdf(1 - 5e-6) ** 2 - 1.0)

    def test_converged_fits_are_kept(self):
        """Negative control: where the numerical fit is right the exact minimum agrees with it, and no fit counts as replaced."""
        for extra in ({"b": 10.0, "sigma_b": 3.0}, {"off": 20, "tau": 2.0, "eff_trials": 50, "eff_passed": 49},
                      {"b": 10.0, "eff": 0.8, "sigma_eff": 0.08}):
            setup = R.RolkeSetup(50, **extra)
            prob = R._RolkeProblem(setup.model(), setup)
            glob = prob.fit()
            pairs = [(glob, prob._numerical_fit(None, None, ()))]
            pairs += [(prob.profile(None, mu, glob), prob._numerical_fit(None, mu, [glob.x])) for mu in (0.0, 20.0, 45.0, 90.0)]
            for exact, numerical in pairs:
                self.assertLessEqual(exact.nll, numerical.nll)
                for a, b in zip(exact.x, numerical.x):
                    self.assertAlmostEqual(a, b, delta=1e-4 * max(1.0, abs(b)))
            self.assertEqual(prob.log.summary()["events"], {})

    # sci-fix ROLKE-KNOWN-BACKGROUND-FLOOR: a known background below 0.001 was computed as 0.001
    def test_small_known_background_against_scipy_poisson(self):
        """Oracle (third party): the ends of {s : 2 ln[Pois(n; e s_hat + b) / Pois(n; e s + b)] <= z^2} from scipy.stats and
        brentq, with the background given. Before, b below 0.001 was held at 0.001: both ends were off by (0.001 - b) / e."""
        try:
            from scipy import optimize, stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        for n, b, eff, cl in ((1, 0.0, 1.0, 0.9), (3, 0.0, 0.5, 0.9), (20, 0.0, 1.0, 0.95), (20, 1e-4, 0.1, 0.95),
                              (1, 5e-4, 1.0, 0.9), (2, 0.0, 1.0, 0.9999999), (20, 0.002, 1.0, 0.95)):
            z2 = float(stats.chi2.ppf(cl, 1))
            t = lambda s: 2 * (stats.poisson.logpmf(n, n) - stats.poisson.logpmf(n, eff * s + b)) - z2  # noqa: E731, B023
            best = (n - b) / eff
            out, _ = R.rolke(R.RolkeSetup(n, b=b, eff=eff), cl, None)
            asym = out.get("rolke") or out["not_used"]["rolke_asymptotic"]
            self.assertEqual(asym["theta_hat"]["b"], b)
            for side, lo, hi in (("lower", 1e-12, best), ("upper", best, 40 * best + 40)):
                self.assertAlmostEqual(asym[side], optimize.brentq(t, lo, hi, xtol=1e-13), delta=3e-7 * max(1.0, hi / 40),
                                       msg=str((n, b, eff, cl, side)))

    def test_no_background_excludes_no_signal(self):
        """Exhaustive over n = 1 to 12: with b = 0 any event has probability 0 at s = 0, so the lower end is above 0,
        also at CL 0.9999999, where b = 0.001 gave 0 for n = 1 and 2."""
        for n in range(1, 13):
            for cl in (0.9, 0.999, 0.9999999):
                out, _ = R.rolke(R.RolkeSetup(n, b=0.0, eff_trials=50, eff_passed=49), cl, None)
                self.assertGreater((out.get("rolke") or out["not_used"]["rolke_asymptotic"])["lower"], 0.0, (n, cl))

    def test_lower_end_near_zero_keeps_its_digits(self):
        """Oracle (analytic): one event, b 0. The lower end solves 2 (mu - 1 - ln mu) = z^2 and is 2.7e-8 at CL 0.99999999; a
        stop at 1e-7 absolute printed 0 there and 1.95e-7 instead of 2.54e-7 at CL 0.9999999 with 4999 of 5000."""
        for cl in (0.9999999, 0.99999999, 0.999999999):
            self.assertAlmostEqual(_rolke_ends(1, 0.0, 1.0, cl)[0] / _rolke_ends_closed_form(1, 0.0, 1.0, cl)[0], 1.0, delta=1e-5)
        out, _ = R.rolke(R.RolkeSetup(1, b=0.0, eff_trials=5000, eff_passed=4999), 0.9999999, None)
        self.assertAlmostEqual(out["not_used"]["rolke_asymptotic"]["lower"] * 0.9998
                               / _rolke_ends_closed_form(1, 0.0, 1.0, 0.9999999)[0], 1.0, delta=1e-5)

    def test_toys_without_background_reject_no_signal(self):
        """n 3, b 0: every toy at s = 0 has no event, so s = 0 is rejected with the smallest p-value 1 / (toys + 1), and
        its infinite statistic is null with a note. No toy fails."""
        code, out = main_in_process("rolke", "--n", "3", "--b", "0", "--cl", "0.9", "--toys", "60", "--seed", "5",
                                    "--ensemble", "conditional-fixed-aux", "--poi-range", "0", "10", "--points", "6")
        self.assertEqual((code, out["status"]), (0, "ok"), out.get("error"))
        row = out["engine"]["construction"]["rows"][0]
        self.assertFalse(row["accepted"])
        two_sided = row["tests"]["two-sided"]
        self.assertEqual((two_sided["t_obs"], two_sided["k"], two_sided["n"], two_sided["p"]), (None, 0, 60, 1 / 61))
        self.assertIn("probability 0", row["note"])

    def test_background_start_values_keep_their_floor(self):
        """Negative control: the floor stays as the start value of a fitted background (OFF count or Gaussian), where the
        fit must not start at b = 0; the fitted values do not depend on it."""
        for extra in ({"off": 0, "tau": 2.0}, {"b": 0.0, "sigma_b": 1.0}):
            setup = R.RolkeSetup(5, **extra)
            self.assertEqual((setup.rows[1]["role"], setup.rows[1]["init"]), ("nuisance", 1e-3))
        self.assertEqual(R.RolkeSetup(5, b=0.0).rows[1]["init"], 0.0)

    def _check_closed_form(self, backgrounds):
        for b in backgrounds:
            for n, eff, cl in ((1, 1.0, 0.9), (3, 0.5, 0.9), (20, 1.0, 0.95), (20, 0.1, 0.999)):
                for found, expected in zip(_rolke_ends(n, b, eff, cl), _rolke_ends_closed_form(n, b, eff, cl)):
                    # the scan stops at 1e-7 max(1, s); 0.001 / eff, the shift of the defect, is more than 50 times that
                    self.assertAlmostEqual(found, expected, delta=3e-7 * max(1.0, expected), msg=str((n, b, eff, cl)))

    def test_small_known_background_ends_closed_form(self):
        """Oracle (analytic): Rolke, Lopez and Conrad's interval ends where -2 ln(lambda) rises by the chi-square percentile
        (arXiv:physics/0403059v5 sec. 2.1 p. 4, claim scifix:C2538). With b and the efficiency known this is solved by the
        Lambert W function (_rolke_ends_closed_form, evaluated here by bisection)."""
        for x, branch, expected in ((-math.log(2) / 2, 0, -math.log(2)), (-math.log(2) / 2, -1, -2 * math.log(2))):
            self.assertAlmostEqual(_lambert_w(x, branch), expected, delta=1e-12)   # W(-ln(2) / 2) = -ln 2 and -2 ln 2
        self._check_closed_form((0.0, 1e-4, 5e-4))

    def test_known_background_from_the_floor_on_closed_form(self):
        """Negative control: from b = 0.001 on the floor never acted, and the same closed form holds with and without it."""
        self._check_closed_form((1e-3, 2e-3, 0.5))

    def test_ends_in_the_mean_do_not_depend_on_the_known_background(self):
        """Invariant: the count depends on s only through mu = e s + b, so the ends in mu are the same for every b below the
        lower end. Before, they moved by 0.001 - b."""
        for n, eff, cl in ((3, 0.5, 0.9), (20, 1.0, 0.95)):
            ends = [[eff * s + b for s in _rolke_ends(n, b, eff, cl)] for b in (0.0, 1e-5, 1e-4, 5e-4, 1e-3, 0.02, 0.5)]
            for row in ends[1:]:
                for found, first in zip(row, ends[0]):
                    self.assertAlmostEqual(found, first, delta=6e-7 * max(1.0, first), msg=str((n, eff, cl)))

    def test_pre_fix_emulation_shifts_the_ends_by_the_floor(self):
        """Negative control emulating the pre-fix code: with the model's b held at 0.001 although 0 was given, both ends lie
        0.001 / eff below the closed form."""
        setup = R.RolkeSetup(20, b=0.0, eff=0.5)
        setup.rows[1]["init"] = 1e-3
        out, _ = R.rolke(setup, 0.95, None)
        for side, expected in zip(("lower", "upper"), _rolke_ends_closed_form(20, 0.0, 0.5, 0.95)):
            self.assertAlmostEqual(expected - out["interval"][side], 0.002, delta=3e-5)

    # sci-fix ROLKE-ENSEMBLE-CHECK-CONSTANT-AUX: toys whose auxiliary counts cannot vary failed the ensemble check
    def _ensemble_item(self, *extra, ensemble, toys="60", first="0"):
        code, out = main_in_process("rolke", "--n", "3", *extra, "--cl", "0.9", "--toys", toys, "--seed", "5", "--ensemble",
                                    ensemble, "--poi-range", first, "10", "--points", "3")
        return code, out, ledger(out)["ensemble-consistency"]

    def test_ensemble_check_with_auxiliary_counts_that_cannot_vary(self):
        """200 of 200 trials (e = 1: every toy has 200 passed), no OFF event at s = 0 fitted as b = 0, and a known background
        and efficiency (nothing auxiliary): the declared ensemble was generated, but its toys cannot show it. The check is
        not-checked with the reason and the run keeps its status; before, it failed the run."""
        for extra, ensemble in ((("--b", "1", "--eff-trials", "200", "--eff-passed", "200"), "conditional-fluctuated-aux"),
                                (("--b", "1"), "conditional-fluctuated-aux"), (("--b", "1"), "unconditional-prior")):
            code, out, item = self._ensemble_item(*extra, ensemble=ensemble)
            self.assertEqual((code, out["status"], item["result"]), (0, "ok", "not-checked"), (extra, ensemble, item))
            self.assertIn("cannot be told", item["note"])
            self.assertEqual((item["evidence"]["probability_equal_toys"], item["evidence"]["inspected_toys"]), (1.0, 50))

    def test_ensemble_check_passes_where_the_counts_vary(self):
        """Negative control: with failed trials or an OFF count the toys show the ensemble, and the check still decides."""
        for extra in (("--b", "1", "--eff-trials", "50", "--eff-passed", "40"), ("--off", "4", "--tau", "2")):
            for ensemble in ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior"):
                _, _, item = self._ensemble_item(*extra, ensemble=ensemble)
                self.assertEqual(item["result"], "pass", (extra, ensemble, item))

    def test_ensemble_mismatch_still_fails(self):
        """Negative control: toys generated as conditional-fixed-aux but declared conditional-fluctuated-aux (or the reverse,
        or a prior) fail the run where the counts would vary."""
        real = R.iv.te.run_model

        def generated_as(kind):
            def run_model(spec, model, theta, evaluate, *args, **kwargs):
                other = R.iv.te.EnsembleSpec(kind=kind, seed=spec.seed, n_toys=spec.n_toys)
                return real(other, model, theta, evaluate, *args, **kwargs)
            return run_model
        cases = (("conditional-fluctuated-aux", "conditional-fixed-aux", "40"), ("conditional-fixed-aux",
                 "conditional-fluctuated-aux", "40"), ("conditional-fluctuated-aux", "unconditional-prior", "50"))
        for declared, used, passed in cases:
            with mock.patch.object(R.iv.te, "run_model", generated_as(used)):
                code, out, item = self._ensemble_item("--b", "1", "--eff-trials", "50", "--eff-passed", passed,
                                                      ensemble=declared)
            self.assertEqual((code, out["status"], item["result"]), (1, "failed", "fail"), (declared, used, item))
        # Gaussian measurements never repeat, a prior draws where one nuisance is uncertain, a later grid value decides where
        # the first cannot (3 of 3 trials: e = 1 up to s = 3), and 5 toys with an OFF count of 4 repeat it in 3 of 10,000 runs
        for declared, toys, first, case in (
                ("conditional-fluctuated-aux", "60", "0", ("--b", "4", "--sigma-b", "1")),
                ("conditional-fluctuated-aux", "60", "0", ("--b", "1", "--efficiency", "0.5", "--sigma-eff", "0.05")),
                ("conditional-fluctuated-aux", "2", "0", ("--b", "4", "--sigma-b", "1", "--eff-trials", "3", "--eff-passed", "3")),
                ("unconditional-prior", "60", "0", ("--b", "4", "--sigma-b", "1")),
                ("unconditional-prior", "60", "0", ("--b", "1", "--eff-trials", "3", "--eff-passed", "3")),
                ("conditional-fluctuated-aux", "60", "3.05", ("--b", "1", "--eff-trials", "3", "--eff-passed", "3")),
                ("conditional-fluctuated-aux", "60", "3.28", ("--b", "1", "--eff-trials", "3", "--eff-passed", "3")),
                ("conditional-fluctuated-aux", "5", "0", ("--off", "4", "--tau", "2"))):
            with mock.patch.object(R.iv.te, "run_model", generated_as("conditional-fixed-aux")):
                code, out, item = self._ensemble_item(*case, ensemble=declared, toys=toys, first=first)
            self.assertEqual((code, out["status"], item["result"]), (1, "failed", "fail"), (declared, first, case, item))

    def test_one_toy_does_not_decide_the_ensemble(self):
        """One toy cannot show whether counts vary (toy_ensemble.py uses the same limit of two)."""
        for ensemble in ("conditional-fluctuated-aux", "unconditional-prior"):
            _, _, item = self._ensemble_item("--b", "4", "--sigma-b", "1", ensemble=ensemble, toys="1")
            self.assertEqual(item["result"], "not-checked", (ensemble, item))

    def test_undecided_ensemble_states_its_probability(self):
        """2 of 2 trials, no event, signals 2.0005 and 2.001, 20 toys: the note and the evidence give the bound from scipy.stats'
        binomial probability of one toy, to the power 20 - 1, at the later signal, where the toys tell more."""
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        _, out = main_in_process("rolke", "--n", "0", "--b", "1", "--eff-trials", "2", "--eff-passed", "2", "--toys", "20",
                                 "--seed", "5", "--ensemble", "conditional-fluctuated-aux", "--poi-range", "2.0005", "2.001",
                                 "--points", "2")
        item = ledger(out)["ensemble-consistency"]
        e = 2 / 2.001
        same = (stats.binom.pmf(2, 2, e) / stats.binom.sf(0, 2, e)) ** 19
        self.assertEqual((item["result"], item["evidence"]["signal"], item["evidence"]["inspected_toys"]), ("not-checked", 2.001, 20))
        self.assertAlmostEqual(item["evidence"]["probability_equal_toys"], same, delta=1e-6)
        self.assertIn(f"probability {same:.3g}", item["note"])

    def test_ensemble_check_against_the_scipy_probability(self):
        """Oracle (third party): no event, all m trials passed, toys at s = lo. The profiled efficiency is min(1, m / lo), and
        scipy.stats' binomial gives the probability that 50 toys all have m passed. Where it is above 0.9 the check cannot
        decide (the parent failed the run); below 1e-3 the counts vary and it passes."""
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        for m, lo, decided in ((3, 1.0, False), (3, 3.0003, False), (200, 200.002, False), (3, 6.0, True), (200, 230.0, True)):
            same = stats.binom.pmf(m, m, min(1.0, m / lo)) ** 50
            self.assertTrue(same < 1e-3 if decided else same > 0.9, (m, lo, same))
            code, out = main_in_process("rolke", "--n", "0", "--b", "1", "--eff-trials", str(m), "--eff-passed", str(m),
                                        "--toys", "50", "--seed", "5", "--ensemble", "conditional-fluctuated-aux",
                                        "--poi-range", str(lo), str(lo + 1e-5), "--points", "2")
            item = ledger(out)["ensemble-consistency"]
            self.assertEqual(item["result"], "pass" if decided else "not-checked", (m, lo, item))
            self.assertNotEqual((code, out["status"]), (1, "failed"), (m, lo))

    def test_constant_auxiliary_probability(self):
        """The bound on the probability of 50 toys as constant as these, one toy's to the power 49, against scipy.stats' Poisson and binomial (without 0 passed, which is
        no toy), with the limit of 1e-3; at 200 of 200, toys held at a count the declared ensemble cannot give (199) are
        decidable and fail."""
        try:
            from scipy import stats
        except ImportError:
            self.skipTest("SciPy is not installed")
        seen = set()
        for m, k in ((1, 1), (3, 3), (50, 50), (200, 200)):
            for e in (0.3, 0.9, 0.99, 0.999, 0.99999):
                for tau_b, off in ((0.0, 0), (0.01, 0), (0.2, 0), (2.0, 2)):
                    setup = R.RolkeSetup(3, off=off, tau=2.0, eff_trials=m, eff_passed=k)
                    one = stats.poisson.pmf(off, tau_b) * stats.binom.pmf(k, m, e) / stats.binom.sf(0, m, e)
                    expected = bool(one ** 49 >= 1e-3)
                    found = setup.ensemble_undecidable("conditional-fluctuated-aux", [[float(off), float(k)]] * 50,
                                                       [[0.0, 0.5 * tau_b, e]] * 50)
                    self.assertEqual(found is not None, expected, (m, k, e, tau_b, off, one ** 49))
                    if expected:
                        self.assertAlmostEqual(found / one ** 49, 1.0, delta=1e-6)
                    seen.add(expected)
        self.assertEqual(seen, {True, False})
        setup = R.RolkeSetup(3, b=1.0, eff_trials=200, eff_passed=200)
        point = [[0.0, 1.0, 1.0]] * 50
        self.assertIsNotNone(setup.ensemble_undecidable("conditional-fluctuated-aux", [[0.0, 200.0]] * 50, point))
        self.assertIsNone(setup.ensemble_undecidable("conditional-fluctuated-aux", [[0.0, 199.0]] * 50, point))
        for same, undecided in ((3e-3, True), (3e-4, False)):   # on both sides of the limit
            at = [[0.0, 1.0, same ** (1 / 10000)]] * 50
            found = setup.ensemble_undecidable("conditional-fluctuated-aux", [[0.0, 200.0]] * 50, at)
            self.assertEqual(found is not None, undecided, (same, found))
        drawn = [[0.0, 1.0, 1.0 - 1e-12 * i] for i in range(50)]   # points drawn from a prior: the check decides (a mismatch)
        self.assertIsNone(setup.ensemble_undecidable("conditional-fluctuated-aux", [[0.0, 200.0]] * 50, drawn))

    def test_toys_keep_the_calibrated_interval_and_withhold_the_unbounded_end(self):
        """With --toys the printed interval is the calibrated Feldman-Cousins construction, which the unbounded
        asymptotic profile does not make unbounded (review r3). For n 0, b 50, efficiency 0.5 +- 0.3, CL 95 %, 100 toys
        at seed 202666999 on 0..50 (6 points) FORK gave: conditional-fixed-aux ok [0, 0]; unconditional-prior
        incomplete [0, 50]; plug-in without --theta-gen rejected (exit 2). These stay; only rolke.upper (FORK
        5.32e8, the bound's) is replaced by null and the unbounded marker of the asymptotic failure."""
        base = ["rolke", "--n", "0", "--b", "50", "--efficiency", "0.5", "--sigma-eff", "0.3", "--cl", "0.95",
                "--toys", "100", "--seed", "202666999", "--poi-range", "0", "50", "--points", "6", "--ensemble"]
        expected = {"conditional-fixed-aux": (0, "ok", {"lower": 0.0, "upper": 0.0}),
                    "unconditional-prior": (3, "incomplete", {"lower": 0.0, "upper": 50.0})}
        for ensemble, (rc, status, interval) in expected.items():
            code, out = cli(*base, ensemble)
            self.assertEqual((code, out["status"], out["interval"]), (rc, status, interval), (ensemble, out))
            self.assertEqual(out["engine"]["ordering"], "feldman-cousins")
            self.assertEqual(out["rolke"]["lower"], 0.0)
            self.assertIsNone(out["rolke"]["upper"])
            u = out["rolke"]["unbounded"]
            self.assertEqual((u["side"], u["parameter"]), ("upper", "e"))
            self.assertAlmostEqual(u["limit_2_delta_nll"], (0.5 / 0.3) ** 2, delta=1e-9)
            self.assertNotIn("5318", json.dumps(out))
        code, out = cli(*base, "plug-in")
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("--theta-gen", out["error"])

    def test_toys_withhold_an_end_beyond_the_bound(self):
        """Toys with the second guard firing (limit check mocked out): the calibrated result stays and the asymptotic
        end set by e's bound is replaced by null and an end_beyond_bound marker."""
        with mock.patch.object(R.RolkeSetup, "limit_at_infinite_s", lambda self: None):
            out, _ = R.rolke(R.RolkeSetup(0, b=50.0, eff=0.5, sigma_eff=0.3), 0.95,
                             None, (100, 202666999, "conditional-fixed-aux", 0.0, 50.0, 6))
        self.assertEqual((out.get("status", "ok"), out["interval"]), ("ok", {"lower": 0.0, "upper": 0.0}))
        self.assertIsNone(out["rolke"]["upper"])
        self.assertEqual(out["rolke"]["end_beyond_bound"]["side"], "upper")

    def test_bounded_gaussian_efficiency_interval_is_unchanged(self):
        """Negative control: the same input at CL 50 % (z^2 = 0.455 below the limit 2.78) has a finite end and prints
        the FORK interval [0, 0.48494279384613037] unchanged; at CL 90 % (z^2 = 2.706, just below) it stays finite."""
        out, _ = R.rolke(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3), 0.5, None)
        self.assertEqual(out["interval"], {"lower": 0.0, "upper": 0.48494279384613037})
        out, _ = R.rolke(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3), 0.9, None)
        self.assertTrue(math.isfinite(out["interval"]["upper"]) and out["interval"]["upper"] < 10.0, out["interval"])

    def test_end_with_the_efficiency_on_its_lower_bound_fails(self):
        """Second guard: with the limit check out of the way (mocked), an end where e sits on its lower bound 1e-9 is
        not printed. It is not called unbounded (with a binomial efficiency the likelihood's end is finite, only beyond
        the fit's range): the run fails as not bracketed, with the value and the bound named. e on the upper bound
        1 - 1e-9 (m > k) is no internal end (the binomial NLL tends to +inf there), nor e = 1 with k = m."""
        with mock.patch.object(R.RolkeSetup, "limit_at_infinite_s", lambda self: None):
            with self.assertRaises(R.RareFailed) as ctx:
                R.rolke(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3), 0.95, None)
        self.assertNotIn("unbounded", ctx.exception.fields)
        u = ctx.exception.fields["end_beyond_bound"]
        self.assertEqual((u["side"], u["parameter"], u["bound"]), ("upper", "e", 1e-9))
        self.assertIn("not bracketed", str(ctx.exception))
        self.assertIn("sits on its internal bound", str(ctx.exception))
        self.assertNotIn("unbounded", str(ctx.exception))
        self.assertEqual(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3).internal_bound([1e8, 50.0, 1.5e-9]), ("e", 1.5e-9, 1e-9))
        self.assertIsNone(R.RolkeSetup(1, b=50.0, eff=0.5, sigma_eff=0.3).internal_bound([1e8, 50.0, 3e-9]))
        self.assertIsNone(R.RolkeSetup(5, b=3.0, eff_trials=50, eff_passed=40).internal_bound([5.0, 3.0, 1 - 1e-9]))
        self.assertIsNone(R.RolkeSetup(5, b=3.0, eff_trials=1, eff_passed=1).internal_bound([5.0, 3.0, 1.0]))

    def test_refit_agreement_is_relative_to_the_refits_nll(self):
        """Negative (review r2 S2): a failed conditional fit with NLL +inf (invalid_domain) made the agreement test
        REFIT_AGREE max(1, |inf|) accept any two converged refits. Two refits 1e-6 apart at NLL 100 (1e-8 relative)
        now stop the run; two that agree to 1e-12 are used."""
        def fit(ok, nll):
            return SimpleNamespace(ok=ok, nll=nll, x=[5.0, 1.0, 0.5], reasons=[] if ok else ["invalid_domain"])
        for second, accepted in ((100.0 + 1e-6, False), (100.0 + 1e-12, True)):
            calls = iter([fit(False, math.inf), fit(True, 100.0), fit(True, second)])
            prof = R._Profile(SimpleNamespace(profile=lambda dataset, mu, glob, start=None: next(calls)))
            prof.done = [(4.0, [4.0, 1.0, 0.5]), (6.0, [6.0, 1.0, 0.5])]
            if accepted:
                self.assertEqual(prof.profile(None, 5.0, None).nll, 100.0)
            else:
                with self.assertRaisesRegex(R.RareFailed, "a profile fit failed at s = 5"):
                    prof.profile(None, 5.0, None)

    def test_refitted_ends_match_the_closed_form_profile(self):
        """Oracle (analytic): known b, efficiency from 1 of 1 trials, n 1000 at CL 0.999 (a run that failed before the
        refit). For fixed s the profiled e solves s^2 e^2 + (s b - n s - s) e - b = 0 (the score of
        (e s + b) - n ln(e s + b) - ln e), clipped at 1; the global fit is e = 1, s = n - b. At both printed ends the
        closed-form ends (bisection) agree to 1e-6 (lower) and 1e-4 (upper) relative in s: the upper end lies where
        the profile is flat (d(2 Delta NLL)/ds about 9e-6), so the core conditional fits' NLL tolerance moves it by
        about 1.4e-5 (review r2 S4); the profile is below z^2 at 200 points inside."""
        n, b, cl = 1000, 0.1, 0.999
        out, _ = R.rolke(R.RolkeSetup(n, b=b, eff_trials=1, eff_passed=1), cl, None)
        self.assertNotIn("error", out, out)
        ends = out.get("rolke") or out["not_used"]["rolke_asymptotic"]

        def nll(s):
            q = s * b - n * s - s
            e = min(1.0, (-q + math.sqrt(q * q + 4 * s * s * b)) / (2 * s * s))
            mu = e * s + b
            return mu - n * math.log(mu) - math.log(e)
        z2 = statistics.NormalDist().inv_cdf((1 + cl) / 2) ** 2
        t = lambda s: 2 * (nll(s) - nll(n - b)) - z2  # noqa: E731
        for end, tol in (("lower", 1e-6), ("upper", 1e-4)):
            self.assertLess(abs(_root(t, ends[end]) / ends[end] - 1.0), tol, (end, ends[end], t(ends[end])))
        lo, hi = ends["lower"], ends["upper"]
        for i in range(1, 200):
            self.assertLess(t(lo + (hi - lo) * i / 200), 0.0, i)

    def test_model_evaluation_error_is_a_structured_failure(self):
        """Negative: an NLL that raises during the profile gives failed JSON (exit 1), never a traceback."""
        real = R.iv.Problem.profile

        def boom(prob, dataset, mu, glob, start=None):
            if mu > 45.0:
                raise R.ms.ModelEvaluationError("the NLL raised ValueError: math domain error")
            return real(prob, dataset, mu, glob, start)
        with mock.patch.object(R.iv.Problem, "profile", boom):
            code, out = main_in_process("rolke", "--n", "50", "--b", "10", "--cl", "0.999")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertIn("the NLL could not be evaluated", out["error"])

    def test_low_counts_need_calibration(self):
        code, out = cli("rolke", "--n", "3", "--off", "4", "--tau", "2", "--eff-trials", "50", "--eff-passed", "40")
        self.assertEqual(code, 3, out)
        self.assertEqual(out["incomplete_reasons"], ["calibration-not-done"])
        self.assertIsNone(out["interval"])
        self.assertIn("rolke_asymptotic", out["not_used"])
        self.assertEqual(ledger(out)["asymptotic-counts"]["action"], "none")

    def test_toys_switch_to_the_engine_construction(self):
        code, out = cli("rolke", "--n", "3", "--b", "1.0", "--sigma-b", "0.3", "--toys", "40", "--seed", "11",
                        "--ensemble", "conditional-fluctuated-aux", "--poi-range", "0", "9", "--points", "7")
        self.assertIn(code, (0, 3), out)
        led = ledger(out)
        self.assertEqual(led["asymptotic-counts"]["action"], "method-switched")
        self.assertIn("grid-resolution", led)   # the engine's neyman conditions are part of the ledger
        self.assertIsNotNone(out["interval"])
        self.assertIn("Feldman-Cousins", out["method"])

    def test_negatives(self):
        for args in (["--n", "3"], ["--n", "3", "--off", "2"], ["--n", "-1", "--b", "1"],
                     ["--n", "3", "--b", "1", "--eff-trials", "10"], ["--n", "3", "--b", "1", "--toys", "10"]):
            code, out = cli("rolke", *args)
            self.assertEqual(code, 2, (args, out))
            self.assertEqual(out["status"], "rejected")


class DiscoveryAndFog(unittest.TestCase):
    @staticmethod
    def poisson_sf(n, mu):
        """P(N >= n | mu), summed directly."""
        term, cdf = math.exp(-mu), 0.0
        for k in range(n):
            cdf += term
            term *= mu / (k + 1)
        return 1.0 - cdf

    def test_known_background_exact_poisson(self):
        """b = 3, z = 3, power 0.9: n_crit is the smallest n with P(N >= n | 3) <= 1 - Phi(3) (= 10), and the
        discovery limit the s with P(N >= 10 | s + 3) = 0.9, both from a direct Poisson sum."""
        alpha = 0.5 * math.erfc(3.0 / math.sqrt(2.0))
        nc = next(n for n in range(100) if self.poisson_sf(n, 3.0) <= alpha)
        self.assertEqual(nc, 10)
        lo, hi = 0.0, 50.0
        for _ in range(200):
            mid = 0.5 * (lo + hi)
            lo, hi = (mid, hi) if self.poisson_sf(nc, mid + 3.0) < 0.9 else (lo, mid)
        out, _ = R.discovery(3.0, 0.0, 3.0, 0.9, None, None)
        self.assertEqual(out["detail"]["n_critical"], nc)
        self.assertAlmostEqual(out["discovery_limit"], hi, delta=1e-7)

    def test_few_event_discovery_warns(self):
        code, out = cli("discovery", "--b", "1e-4")
        self.assertEqual(code, 0, out)
        item = ledger(out)["discovery-few-events"]
        self.assertEqual((item["action"], item["evidence"]["value"]["n_critical"]), ("warned", 1))
        self.assertTrue(any(w.startswith("discovery-few-events") for w in out["warnings"]))
        code, out = cli("discovery", "--b", "3")
        self.assertEqual(ledger(out)["discovery-few-events"]["result"], "pass")

    def test_known_background_is_unc4s_discovery_potential(self):
        eb = load_script("expected_bands")
        out, _ = R.discovery(3.0, 0.0, 3.0, 0.9, None, None)
        self.assertEqual(out["discovery_limit"], eb._discovery_potential(3.0, 3.0, 0.9)["signal_exact"])

    def test_sigma_b_is_the_asimov_median(self):
        sg = load_script("sensitivity_and_gof")
        out, _ = R.discovery(30.0, 3.0, 3.0, 0.5, 2.0, None)
        self.assertAlmostEqual(sg.z_asimov(out["discovery_limit"], 30.0, 3.0), 3.0, places=8)
        self.assertAlmostEqual(out["discovery_limit_parameter"], out["discovery_limit"] / 2.0, places=12)
        code, err = cli("discovery", "--b", "30", "--sigma-b", "3", "--power", "0.9")
        self.assertEqual(code, 2, err)

    def test_low_background_asimov_warns(self):
        code, out = cli("discovery", "--b", "2", "--sigma-b", "0.5")
        self.assertEqual(code, 0, out)
        self.assertEqual(ledger(out)["asimov-discovery-counts"]["action"], "warned")

    def test_fog_regimes(self):
        """n about 1 without background, about 2 Poisson limited, above 2 when a 10 % background uncertainty
        dominates (O'Hare 2021)."""
        free, _ = R.neutrino_fog({"signal_per_unit_exposure": 1.0, "background_per_exposure": 1e-6,
                                  "exposures": [10.0, 20.0, 40.0]}, None)
        self.assertAlmostEqual(free["rows"][1]["index_n"], 1.0, delta=0.05)
        poisson, _ = R.neutrino_fog({"signal_per_unit_exposure": 1.0, "background_per_exposure": 1.0,
                                     "exposures": [1e4, 2e4, 4e4]}, None)
        self.assertAlmostEqual(poisson["rows"][1]["index_n"], 2.0, delta=0.05)
        fog, _ = R.neutrino_fog({"signal_per_unit_exposure": 1.0, "background_per_exposure": 1.0,
                                 "background_uncertainty": 0.1, "exposures": [1e3, 1e4, 1e5, 1e6]}, None)
        self.assertGreater(fog["rows"][-2]["index_n"], 2.5)
        self.assertTrue(fog["rows"][-2]["fog"])
        self.assertTrue(all(r["method"] == "asimov-sigma-b" for r in fog["rows"]))

    def test_fog_negatives_and_method_change(self):
        code, out = cli("neutrino-fog", doc={"signal_per_unit_exposure": 1.0, "background_per_exposure": 1.0,
                                             "exposures": [3.0, 2.0, 1.0]})
        self.assertEqual(code, 2, out)
        code, out = cli("neutrino-fog", doc={"signal_per_unit_exposure": 1.0, "background_per_exposure": 1.0,
                                             "background_uncertainty": 0.2, "exposures": [1.0, 5.0, 20.0, 80.0]})
        self.assertEqual(code, 0, out)
        self.assertTrue(out["method_changes_at"])
        self.assertTrue(any(w.startswith("method-change") for w in out["warnings"]))


class ConditionsThatFire(unittest.TestCase):
    """Every condition whose on_fail is not 'warn always' has a run where it fires."""

    @unittest.skipUnless(HAVE_NUMPY, "NumPy")
    def test_limit_inside_grid_fails_without_a_limit(self):
        """A grid cut at mu = 0.95 (calibration at the registered seed): no events give a limit above it."""
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = Path(scratch_dir) / "in.json"
            p.write_text(json.dumps(events_doc([])))
            with mock.patch.object(R, "MU_GRID", R.MU_GRID[:10]):
                code, out = main_in_process("optimum-interval", "--input", str(p))
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        item = ledger(out)["limit-inside-grid"]
        self.assertEqual((item["result"], item["evidence"]["above"]), ("fail", True))
        self.assertIsNone(out["upper_limit"])
        self.assertIsNone(out["not_used"]["upper_limit"])

    @unittest.skipUnless(HAVE_NUMPY, "NumPy")
    def test_unregistered_cl_fails_and_moves_the_limit_to_not_used(self):
        """CL 0.8 has no registered table: registered-calibration fails, and the computed value is not a limit."""
        with tempfile.TemporaryDirectory() as scratch_dir:
            p = Path(scratch_dir) / "in.json"
            p.write_text(json.dumps(events_doc([])))
            with mock.patch.object(R, "MU_GRID", R.MU_GRID[:30]):
                code, out = main_in_process("optimum-interval", "--cl", "0.8", "--input", str(p))
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertEqual(ledger(out)["registered-calibration"]["result"], "fail")
        self.assertIsNone(out["upper_limit"])
        self.assertNotIn("upper_limit_parameter", out)
        self.assertGreater(out["not_used"]["upper_limit"], 1.6)   # -ln 0.2 = 1.609

    def test_calibration_toys_rejects(self):
        code, out = cli("calibrate", "--toys", "500", "--mu-max", "0.6")
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("calibration-toys", out["error"])

    def test_rolke_fit_failure_fails_with_the_ledger(self):
        """The whole fit is mocked: a failure of the engine's fit alone is replaced by the exact minimum."""
        failed = SimpleNamespace(ok=False, reasons=["mocked non-convergence"], x=[0.0, 10.0, 1.0], nll=0.0)
        with mock.patch.object(R._RolkeProblem, "fit", return_value=failed):
            code, out = main_in_process("rolke", "--n", "50", "--b", "10")
        self.assertEqual((code, out["status"]), (1, "failed"), out)
        self.assertEqual(ledger(out)["fit-converged"]["result"], "fail")
        self.assertIsNone(out["interval"])

    def test_background_uncertainty_negligible_warns(self):
        """A 50 % background uncertainty where the exact known-background tail is used (b <= 4 < 10): 0.5 sqrt(4) = 1
        exceeds 0.3."""
        code, out = cli("neutrino-fog", doc={"signal_per_unit_exposure": 1.0, "background_per_exposure": 1.0,
                                             "background_uncertainty": 0.5, "exposures": [1.0, 2.0, 4.0]})
        self.assertEqual(code, 0, out)
        item = ledger(out)["background-uncertainty-negligible"]
        self.assertEqual(item["action"], "warned")
        self.assertAlmostEqual(item["evidence"]["value"]["max_relative_sigma_b_over_sqrt_b"], 1.0, places=12)


class Negatives(unittest.TestCase):
    def test_rejected_inputs(self):
        cases = [events_doc([11.0]), {"window": [0, 10], "events": []},
                 events_doc([], {"energies": [1.0, 10.0], "rates": [1.0, 1.0]}),
                 events_doc([], {"energies": [0.0, 10.0], "rates": [0.0, 0.0]}),
                 events_doc([], {"energies": [0.0, 10.0, 5.0], "rates": [1.0, 1.0, 1.0]}),
                 events_doc([float("nan")]), "not json", {"window": [5, 1], "events": [], "signal_spectrum": FLAT}]
        for doc in cases:
            code, out = cli("max-gap", doc=doc)
            self.assertEqual(code, 2, (doc, out))
            self.assertEqual(out["status"], "rejected")
        code, out = cli("max-gap", "--cl", "1.5", doc=events_doc([]))
        self.assertEqual(code, 2, out)
        code, out = cli("discovery", "--b", "0")
        self.assertEqual(code, 2, out)

    def test_outside_window_names_the_condition(self):
        code, out = cli("max-gap", doc=events_doc([-1.0, 3.0]))
        self.assertEqual(code, 2)
        self.assertIn("events-inside-window", out["error"])


class LabelsAndLedger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate(self):
        code, out = cli("max-gap", doc=events_doc([2.0, 4.0]))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["label"], "[General method]")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="Yellin maximum gap", test_statistic="max-gap",
                            coverage_check="not-checked", coverage_method="not studied", coverage_value=None,
                            coverage_n_toys=None, label=["synthetic"], backend=None, poi=["mu"], model=None,
                            prior=None, sampler=None, assume_status=None, artifact_id="dom5", objective="DOM-5",
                            created="2026-12-17")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "rare_event_limits.json").read_text())
        from core.stats import applicability
        for op in contract["operations"]:
            self.assertEqual(applicability.load(R.ENTRY, op["operation_id"])["conditions"],
                             op["applicability"]["conditions"])

    def test_help_without_numpy(self):
        code = ("import sys; sys.modules['numpy'] = None; sys.modules['scipy'] = None; sys.argv = ['x', '--help'];"
                f"import runpy; runpy.run_path({str(SCRIPT)!r}, run_name='__main__')")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("optimum-interval", r.stdout)


class PropertyAndMetamorphic(unittest.TestCase):
    def test_energy_reparametrization_metamorphic(self):
        """A monotone change of the energy variable with the spectrum transformed by its Jacobian leaves u, the gaps
        and the limit unchanged (here E -> 3 E + 2 on a linear spectrum)."""
        ev = [1.0, 2.5, 7.0, 8.2]
        a = R.parse_events_input(events_doc(ev, {"energies": [0, 5, 10], "rates": [2, 1, 0.5]}))
        b = R.parse_events_input(events_doc([3 * x + 2 for x in ev], {"energies": [2, 17, 32],
                                                                    "rates": [2 / 3, 1 / 3, 0.5 / 3]}, (2.0, 32.0)))
        ua, ub = R.unit_positions(a[0], a[1]), R.unit_positions(b[0], b[1])
        for x, y in zip(ua, ub):
            self.assertAlmostEqual(x, y, places=12)
        self.assertAlmostEqual(R.max_gap_limit(ua, 0.9)["upper_limit"], R.max_gap_limit(ub, 0.9)["upper_limit"],
                               places=9)

    def test_adding_an_event_never_lowers_the_max_gap_limit(self):
        """An added event can only shorten the largest gap, which is evidence for more signal: the limit cannot fall."""
        rng = random.Random(3)
        for _ in range(60):
            u = [rng.random() for _ in range(rng.randrange(0, 12))]
            base = R.max_gap_limit(u, 0.9)["upper_limit"]
            more = R.max_gap_limit(u + [rng.random()], 0.9)["upper_limit"]
            self.assertGreaterEqual(more, base - 1e-9)

    def test_limit_increases_with_cl(self):
        u = [0.1, 0.4, 0.45, 0.9]
        self.assertLess(R.max_gap_limit(u, 0.8)["upper_limit"], R.max_gap_limit(u, 0.9)["upper_limit"])

    def test_max_gap_small_coverage(self):
        """Signal-only toys at mu = 5: the maximum-gap limit covers at least 90 % within 3 binomial sigma (300 toys;
        a smoke check of the fast tier, not the acceptance criterion)."""
        rng = random.Random(202669)
        mu, k, cover = 5.0, 300, 0
        for _ in range(k):
            n, t = 0, rng.expovariate(1.0)
            while t < mu:
                n, t = n + 1, t + rng.expovariate(1.0)
            u = [rng.random() for _ in range(n)]
            cover += R.max_gap_limit(u, 0.9)["upper_limit"] >= mu
        self.assertGreaterEqual(cover / k, 0.9 - 3 * math.sqrt(0.09 / k))


if __name__ == "__main__":
    unittest.main()
