"""hep-statistics TST-4: combine_pvalues.py, the combination of p-values (spec Part B section 6.3 TST-4).

Four-part test set (section 7.1): oracle (SciPy's combine_pvalues for Fisher, weighted Stouffer and Tippett; closed
forms; Brown's covariance against Monte Carlo and the Kost-McDermott polynomial; the parametrization of
scipy.stats.landau against scipy.stats.levy_stable; the tail against the Landau density printed by Wilson 2019), coverage (size of every method in toys), negative benchmarks (rejected inputs, every
route, the failures of Fisher and Stouffer without a dependence correction, the uncorrected harmonic mean) and ledger
propagation (a route reaches the statistical result and the publication gate). Metamorphic checks: permutation
invariance, weight scaling, repeating one test under full correlation. All inputs SYNTHETIC.

Toy design, fixed before the first run (TST-4 record, Design); these fast-tier checks do not claim the acceptance
criterion of the harmonic mean p-value, which the preregistered study hmp_size does
(docs/dev/hep-statistics-plan/studies/TST-4/, development record):
- Independence (seed 20261216): L = 10 uniform p-values, N = 20000 families; fisher, stouffer, weighted stouffer
  (w_i = i + 1), tippett at alpha 0.01, 0.05, 0.1 (m_a = 12 comparisons): |rate - alpha| <= z_{1-0.05/24} sigma,
  sigma = sqrt(alpha (1 - alpha) / N) (the methods are exact).
- Dependence (seed 20261217): L = 10 one-sided Gaussian statistics, equicorrelated rho = 0.5, N = 20000, alpha =
  0.05 (m_a = 7): Fisher and Stouffer without correction exceed alpha + z_{1-0.05/7} sigma (negative tests);
  Stouffer with the declared correlation |rate - alpha| <= z_{1-0.05/14} sigma (exact); Brown one-sided and
  two-sided |rate - alpha| <= 0.2 alpha + z_{1-0.05/14} sigma (an approximation; declared tolerance 0.2 alpha);
  Tippett (Sidak rule) and Bonferroni rate <= alpha + z_{1-0.05/7} sigma (conservative).
- Harmonic mean (seed 20261218): L = 100, N = 20000, alpha = 0.05 (m_a = 2): the uncorrected harmonic mean exceeds
  alpha + z_{1-0.05/2} sigma; the corrected one |rate - alpha| <= 0.1 alpha + z_{1-0.05/4} sigma.
Section 7.1: binomial error <= 0.01 needs N >= 2500 at alpha 0.1; 20000 is used.
"""
import contextlib
import importlib.util
import io
import json
import math
import random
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
    from scipy import special, stats
except ImportError:  # pragma: no cover
    np = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/combine_pvalues.py"
P4 = [0.01, 0.2, 0.3, 0.04]
N_TOYS = 20000
STD = NormalDist()


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"tst4_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


CP = load_script("combine_pvalues")


def cli(op, doc, *extra, appl=None):
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / "in.json"
        path.write_text(doc if isinstance(doc, str) else json.dumps(doc))
        argv = [op, "--input", str(path), *extra]
        if appl is not None:
            ap_path = Path(td) / "appl.json"
            ap_path.write_text(json.dumps(appl))
            argv += ["--applicability", str(ap_path)]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = CP.main(argv)
    return code, json.loads(buf.getvalue())


def item(out, name, source=None):
    hits = [i for i in out.get("assumption_ledger", []) if i["name"] == name
            and (source is None or i["source"] == f"applicability:{source}")]
    return hits[0] if hits else None


def equicorr(m, rho):
    return [[1.0 if i == j else rho for j in range(m)] for i in range(m)]


def z_upper(a):
    return STD.inv_cdf(1.0 - a)


def indep(ps, side="one-sided"):
    return {"pvalues": ps, "dependence": "independent", "sidedness": side}


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Oracle(unittest.TestCase):
    def test_methods_equal_scipy_combine_pvalues(self):
        rnd = random.Random(20261216)
        for _ in range(100):
            m = rnd.randint(1, 50)
            ps = [rnd.uniform(1e-6, 1.0) for _ in range(m)]
            w = [rnd.uniform(0.1, 3.0) for _ in range(m)]
            ref = stats.combine_pvalues(ps, method="fisher")
            self.assertAlmostEqual(CP.fisher(ps)["statistic"]["value"], ref.statistic, delta=1e-9 * ref.statistic)
            self.assertLessEqual(abs(CP.fisher(ps)["combined_p"] - ref.pvalue), 1e-12 + 1e-9 * ref.pvalue)
            ref = stats.combine_pvalues(ps, method="stouffer", weights=w)
            got = CP.stouffer(ps, w, CP._correlation({"pvalues": ps, "correlation": None}))
            self.assertLessEqual(abs(got["combined_p"] - ref.pvalue), 1e-12 + 1e-9 * ref.pvalue)
            ref = stats.combine_pvalues(ps, method="tippett")
            self.assertLessEqual(abs(CP.tippett(ps)["combined_p"] - ref.pvalue), 1e-12 + 1e-9 * ref.pvalue)

    def test_closed_forms(self):
        for p in (1e-300, 1e-8, 0.03, 0.5, 1.0):
            self.assertAlmostEqual(CP.fisher([p])["combined_p"], p, delta=1e-12 * p)
            self.assertAlmostEqual(CP.tippett([p])["combined_p"], p, delta=1e-15)
            self.assertAlmostEqual(CP.bonferroni([p])["combined_p"], p, delta=0)
        for p in (1e-8, 0.03, 0.5):
            self.assertAlmostEqual(CP.stouffer([p], None, [[1.0]])["combined_p"], p, delta=1e-12 * p)
        p1, p2 = 0.02, 0.3
        self.assertAlmostEqual(CP.fisher([p1, p2])["combined_p"], p1 * p2 * (1 - math.log(p1 * p2)), places=14)
        self.assertEqual(CP.bonferroni([0.01, 0.2, 0.3])["combined_p"], 0.03)
        self.assertEqual(CP.bonferroni([0.5, 0.6])["combined_p"], 1.0)

    def test_tiny_p_values_keep_precision(self):
        got = CP.fisher([1e-150, 1e-150])["combined_p"]  # P(chi2_4 > x) = e^{-x/2} (1 + x/2), x/2 = 300 ln 10
        self.assertAlmostEqual(got / (1e-300 * (1 + 300 * math.log(10))), 1.0, places=9)
        self.assertGreater(CP.stouffer([1e-100, 1e-100], None, equicorr(2, 0.0))["combined_p"], 0.0)

    def test_brown_covariance(self):
        for two in (False, True):
            a, rem = CP.hermite_coefficients(two)
            self.assertLess(rem, 5e-4)
            self.assertEqual(CP.brown_covariance(0.0, two), 0.0)
            self.assertAlmostEqual(CP.brown_covariance(1.0, two), 4.0, delta=rem + 1e-9)
        for rho in (-0.9, -0.5, 0.1, 0.3, 0.5, 0.7, 0.9, 0.99):  # Kost and McDermott (2002) polynomial, one-sided
            poly = 3.263 * rho + 0.710 * rho ** 2 + 0.027 * rho ** 3
            self.assertAlmostEqual(CP.brown_covariance(rho, False), poly, delta=3e-4)
            self.assertAlmostEqual(CP.brown_covariance(rho, True), CP.brown_covariance(-rho, True), places=12)
        rng = np.random.default_rng(20261219)
        n = 400_000
        for rho in (0.5, 0.9):
            z1 = rng.standard_normal(n)
            z2 = rho * z1 + math.sqrt(1 - rho * rho) * rng.standard_normal(n)
            for two in (False, True):
                if two:
                    f1 = -2 * (math.log(2) + special.log_ndtr(-np.abs(z1)))
                    f2 = -2 * (math.log(2) + special.log_ndtr(-np.abs(z2)))
                else:
                    f1, f2 = -2 * special.log_ndtr(-z1), -2 * special.log_ndtr(-z2)
                prod = (f1 - f1.mean()) * (f2 - f2.mean())
                mc, err = prod.mean(), prod.std() / math.sqrt(n)
                self.assertLess(abs(CP.brown_covariance(rho, two) - mc), 5 * err, (rho, two))

    def test_brown_equals_fisher_when_independent(self):
        ps = [0.01, 0.2, 0.3, 0.04, 0.5]
        got = CP.brown(ps, equicorr(5, 0.0), False)
        self.assertAlmostEqual(got["combined_p"], CP.fisher(ps)["combined_p"], delta=1e-13)
        self.assertEqual((got["brown"]["scale"], got["brown"]["degrees_of_freedom"]), (1.0, 10.0))
        none = CP.brown(ps, None, False)  # no declared matrix: the identity without building it
        self.assertEqual((none["combined_p"], none["brown"]["variance"]), (got["combined_p"], 20.0))

    def test_tail_equals_wilsons_printed_density(self):
        """Oracle from the source (Wilson 2019, Eq. 4, PMC6347718): P(Y >= y) for the density printed there,
        f(x | mu, sigma) = 1/(pi sigma) int_0^inf exp(-t (x - mu)/sigma - (2/pi) t ln t) sin(2t) dt, mu = ln L +
        0.874, sigma = pi/2; integrating over x gives (1/pi) int_0^inf exp(-t u - (2/pi) t ln t) sin(2t)/t dt,
        u = (y - mu)/sigma. Tolerance 1e-3 relative covers Wilson's rounding of the location (observed below 1e-4)."""
        from scipy import integrate

        def printed_sf(y, m):
            u = (y - (math.log(m) + 0.874)) / (math.pi / 2)

            def f(t):
                return math.exp(-t * u - (2 / math.pi) * t * math.log(t)) * math.sin(2 * t) / t if t > 0 else 2.0
            return integrate.quad(f, 0.0, math.inf, limit=500)[0] / math.pi
        for m in (10, 1000):
            for y in (20.0, 100.0, 1000.0):
                ref = printed_sf(y, m)
                self.assertAlmostEqual(CP.landau_tail(y, m), ref, delta=1e-3 * ref, msg=(m, y))

    def test_harmonic_mean_landau_law(self):
        for m in (10, 100, 1000):
            for y in (CP.landau_location(m) - 1, CP.landau_location(m) + 3, 50.0, 400.0):
                ref = float(stats.levy_stable.sf(y, 1.0, 1.0, loc=CP.landau_location(m), scale=math.pi / 2))
                self.assertAlmostEqual(CP.landau_tail(y, m), ref, delta=1e-6 * max(ref, 1e-3), msg=(m, y))
        self.assertAlmostEqual(CP.LANDAU_LOCATION_CONSTANT, 0.874, delta=5e-4)  # Wilson (2019) rounds it to 0.874
        out = CP.harmonic_mean_pvalue([1e-9] + [0.5] * 99)  # a tiny harmonic mean: the corrected p tends to the HMP
        self.assertAlmostEqual(out["combined_p"] / out["harmonic_mean"], 1.0, delta=1e-3)


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Metamorphic(unittest.TestCase):
    def test_permutation_invariance(self):
        rnd = random.Random(7)
        ps = [rnd.uniform(0.001, 1) for _ in range(12)]
        q = ps[::-1]
        for f in (CP.fisher, CP.tippett, CP.bonferroni, CP.harmonic_mean_pvalue):
            self.assertAlmostEqual(f(ps)["combined_p"], f(q)["combined_p"], delta=1e-14)
        r = equicorr(12, 0.3)
        self.assertAlmostEqual(CP.brown(ps, r, False)["combined_p"], CP.brown(q, r, False)["combined_p"], delta=1e-14)

    def test_weight_scaling(self):
        ps, w = [0.01, 0.2, 0.3, 0.04], [1.0, 2.0, 0.5, 3.0]
        r = equicorr(4, 0.4)
        a = CP.stouffer(ps, w, r)["combined_p"]
        self.assertAlmostEqual(a, CP.stouffer(ps, [7 * x for x in w], r)["combined_p"], delta=1e-14)

    def test_one_test_repeated_under_full_correlation(self):
        for p in (0.001, 0.04, 0.3):
            ps = [p] * 5
            full = equicorr(5, 1.0)
            self.assertAlmostEqual(CP.stouffer(ps, None, full)["combined_p"], p, delta=1e-12)
            self.assertAlmostEqual(CP.brown(ps, full, False)["combined_p"], p, delta=1e-9 * max(p, 1e-3))
            self.assertAlmostEqual(CP.brown(ps, full, True)["combined_p"], p, delta=2e-4 * p)


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Size(unittest.TestCase):
    """Coverage part: the size of each method in toys (design in the module docstring)."""

    def test_exact_methods_under_independence(self):
        rng = np.random.default_rng(20261216)
        u = 1.0 - rng.random((N_TOYS, 10))
        w = np.arange(1, 11, dtype=float)
        zs = -special.ndtri(u)
        got = {"fisher": stats.chi2.sf(-2 * np.log(u).sum(axis=1), 20),
               "stouffer": special.ndtr(-zs.sum(axis=1) / math.sqrt(10)),
               "stouffer-weighted": special.ndtr(-(zs @ w) / math.sqrt(float(w @ w))),
               "tippett": -np.expm1(10 * np.log1p(-u.min(axis=1)))}
        row = [float(x) for x in u[0]]
        self.assertAlmostEqual(got["fisher"][0], CP.fisher(row)["combined_p"], delta=1e-12)
        self.assertAlmostEqual(got["stouffer-weighted"][0], CP.stouffer(row, list(w), equicorr(10, 0.0))["combined_p"],
                               delta=1e-12)
        self.assertAlmostEqual(got["tippett"][0], CP.tippett(row)["combined_p"], delta=1e-12)
        z = z_upper(0.05 / 24)
        for name, p in got.items():
            for a in (0.01, 0.05, 0.1):
                rate, sigma = float(np.mean(p <= a)), math.sqrt(a * (1 - a) / N_TOYS)
                self.assertLessEqual(abs(rate - a), z * sigma, (name, a, rate))

    def dependent_toys(self, two_sided=False):
        rng = np.random.default_rng(20261217)
        rho, m = 0.5, 10
        g = math.sqrt(rho) * rng.standard_normal((N_TOYS, 1)) + math.sqrt(1 - rho) * rng.standard_normal((N_TOYS, m))
        if two_sided:
            logp = math.log(2) + special.log_ndtr(-np.abs(g))
        else:
            logp = special.log_ndtr(-g)
        return g, logp, equicorr(m, rho)

    def test_dependence_negative_tests_and_corrections(self):
        g, logp, r = self.dependent_toys()
        a, sigma = 0.05, math.sqrt(0.05 * 0.95 / N_TOYS)
        z_one, z_two = z_upper(0.05 / 7), z_upper(0.05 / 14)
        x = -2 * logp.sum(axis=1)
        naive_fisher = stats.chi2.sf(x, 20)
        naive_stouffer = special.ndtr(-g.sum(axis=1) / math.sqrt(10))
        dep_stouffer = special.ndtr(-g.sum(axis=1) / math.sqrt(10 + 90 * 0.5))
        row = [float(v) for v in np.exp(logp[0])]
        b = CP.brown(row, r, False)
        brown = stats.chi2.sf(x / b["brown"]["scale"], b["brown"]["degrees_of_freedom"])
        self.assertAlmostEqual(brown[0], b["combined_p"], delta=1e-12)
        self.assertAlmostEqual(dep_stouffer[0], CP.stouffer(row, None, r)["combined_p"], delta=1e-12)
        pmin = np.exp(logp.min(axis=1))
        tippett, bonf = -np.expm1(10 * np.log1p(-pmin)), np.minimum(1.0, 10 * pmin)
        pairs = (("naive-fisher", naive_fisher), ("naive-stouffer", naive_stouffer), ("stouffer", dep_stouffer),
                 ("brown", brown), ("tippett", tippett), ("bonferroni", bonf))
        rate = {k: float(np.mean(v <= a)) for k, v in pairs}
        self.assertGreater(rate["naive-fisher"] - a, z_one * sigma, rate)  # Fisher without correction fails
        self.assertGreater(rate["naive-stouffer"] - a, z_one * sigma, rate)  # Stouffer without correction fails
        self.assertLessEqual(abs(rate["stouffer"] - a), z_two * sigma, rate)
        self.assertLessEqual(abs(rate["brown"] - a), 0.2 * a + z_two * sigma, rate)
        self.assertLessEqual(rate["tippett"], a + z_one * sigma, rate)
        self.assertLessEqual(rate["bonferroni"], a + z_one * sigma, rate)

    def test_brown_two_sided(self):
        g, logp, r = self.dependent_toys(two_sided=True)
        a, sigma = 0.05, math.sqrt(0.05 * 0.95 / N_TOYS)
        b = CP.brown([float(v) for v in np.exp(logp[0])], r, True)
        brown = stats.chi2.sf(-2 * logp.sum(axis=1) / b["brown"]["scale"], b["brown"]["degrees_of_freedom"])
        self.assertAlmostEqual(brown[0], b["combined_p"], delta=1e-12)
        self.assertLessEqual(abs(float(np.mean(brown <= a)) - a), 0.2 * a + z_upper(0.05 / 14) * sigma)

    def test_harmonic_mean(self):
        rng = np.random.default_rng(20261218)
        u = 1.0 - rng.random((N_TOYS, 100))
        y = (1.0 / u).mean(axis=1)
        corrected = np.minimum(1.0, stats.landau.sf((y - CP.landau_location(100)) / CP.LANDAU_SCALE))
        self.assertAlmostEqual(corrected[0], CP.harmonic_mean_pvalue([float(v) for v in u[0]])["combined_p"],
                               delta=1e-12)
        a, sigma = 0.05, math.sqrt(0.05 * 0.95 / N_TOYS)
        uncorrected = float(np.mean(1.0 / y <= a))
        self.assertGreater(uncorrected - a, z_upper(0.05 / 2) * sigma)  # anti-conservative: never a p-value
        self.assertLessEqual(abs(float(np.mean(corrected <= a)) - a), 0.1 * a + z_upper(0.05 / 4) * sigma)


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Toys(unittest.TestCase):
    def test_toys_agree_with_the_exact_dependent_stouffer(self):
        doc = {"pvalues": P4, "dependence": "gaussian", "sidedness": "one-sided", "correlation": equicorr(4, 0.5)}
        _, exact = cli("stouffer", doc)
        code, out = cli("toys", doc, "--statistic", "stouffer", "--toys", "19999", "--seed", "3")
        self.assertEqual((code, out["status"], out["method"]), (0, "ok", "toys"))
        p, b = exact["combined_p"], 19999
        self.assertLess(abs(out["combined_p"] - p), 4 * math.sqrt(p * (1 - p) / b) + 1 / (b + 1))
        self.assertEqual(out["toys"]["n_toys"], b)
        _, again = cli("toys", doc, "--statistic", "stouffer", "--toys", "19999", "--seed", "3")
        self.assertEqual(again["combined_p"], out["combined_p"])  # reproducible for one seed

    def test_toys_agree_with_brown_and_fisher(self):
        doc = {"pvalues": P4, "dependence": "independent", "sidedness": "one-sided"}
        _, exact = cli("fisher", doc)
        _, out = cli("toys", doc, "--statistic", "fisher", "--toys", "19999", "--seed", "4")
        p = exact["combined_p"]
        self.assertLess(abs(out["combined_p"] - p), 4 * math.sqrt(p * (1 - p) / 19999) + 1e-4)
        for stat in ("tippett", "hmp"):
            code, out = cli("toys", doc, "--statistic", stat, "--toys", "999", "--seed", "4")
            self.assertEqual((code, out["status"]), (0, "ok"))
            self.assertEqual(out["combined_p"], (1 + out["toys"]["n_at_or_above"]) / 1000)


    def test_toys_agree_with_brown_under_dependence(self):
        """Toys with the declared correlation against Brown's approximation, one- and two-sided (6 statistics,
        equicorrelated 0.6): |toys - brown| <= 0.15 brown + 4 sigma_MC (Brown is an approximation)."""
        ps = [0.02, 0.08, 0.15, 0.3, 0.05, 0.4]
        for side in ("one-sided", "two-sided"):
            doc = {"pvalues": ps, "dependence": "gaussian", "sidedness": side, "correlation": equicorr(6, 0.6)}
            _, brown = cli("brown", doc)
            _, out = cli("toys", doc, "--statistic", "fisher", "--toys", "19999", "--seed", "5")
            p = brown["combined_p"]
            self.assertLess(abs(out["combined_p"] - p), 0.15 * p + 4 * math.sqrt(p * (1 - p) / 19999), msg=side)

    def test_two_sided_toys(self):
        """Independent two-sided p-values are uniform: toys of Fisher's statistic equal the exact Fisher p within
        4 sigma_MC; toys of the Stouffer sum keep the request but say that the direction is lost."""
        doc = {"pvalues": [0.02, 0.08, 0.15, 0.3, 0.05, 0.4], "dependence": "independent", "sidedness": "two-sided"}
        _, exact = cli("fisher", doc)
        _, out = cli("toys", doc, "--statistic", "fisher", "--toys", "19999", "--seed", "6")
        p = exact["combined_p"]
        self.assertLess(abs(out["combined_p"] - p), 4 * math.sqrt(p * (1 - p) / 19999) + 1e-4)
        code, out = cli("toys", doc, "--statistic", "stouffer", "--toys", "999", "--seed", "6")
        self.assertEqual((code, out["status"], out["method"]), (0, "ok", "toys"))
        self.assertTrue(any("direction of the effects is lost" in n for n in out["notes"]))
        _, one = cli("toys", dict(doc, sidedness="one-sided"), "--statistic", "stouffer", "--toys", "999", "--seed", "6")
        self.assertNotIn("notes", one)


@unittest.skipIf(np is None, "needs NumPy and SciPy")
class Scaling(unittest.TestCase):
    def test_many_independent_tests_need_no_dense_matrix(self):
        """L = 20000 independent p-values: no L x L matrix is built (step-8 finding 4); each operation runs in well
        under the bound and stouffer equals sum z / sqrt(L)."""
        import time
        rnd = random.Random(7)
        ps = [0.001 + 0.999 * rnd.random() for _ in range(20000)]
        doc = indep(ps)
        for op, extra in (("stouffer", ()), ("fisher", ()), ("brown", ()), ("toys", ("--statistic", "stouffer",
                                                                                      "--toys", "99", "--seed", "1"))):
            start = time.monotonic()
            code, out = cli(op, doc, *extra)
            self.assertEqual((code, out["status"], out["method"]), (0, "ok", op))
            self.assertLess(time.monotonic() - start, 30.0, msg=op)  # dense: about 60 s at L = 20000, then memory
        _, out = cli("stouffer", doc)
        z = math.fsum(CP.z_score(p) for p in ps) / math.sqrt(len(ps))
        self.assertAlmostEqual(out["statistic"]["value"], z, delta=1e-9)


class Negative(unittest.TestCase):
    def test_rejected_inputs(self):
        cases = [
            "not json", [], {"pvalues": []}, {"pvalues": "x"}, {"pvalues": [0.1, None]}, {"pvalues": [0.1, True]},
            {"pvalues": [0.1], "extra": 1}, {"pvalues": [0.1], "dependence": "loose"},
            {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided"},
            {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided",
             "correlation": [[1, 2], [2, 1]]},
            {"pvalues": [0.1, 0.2, 0.3], "dependence": "gaussian", "sidedness": "one-sided",
             "correlation": [[1, 0.9, -0.9], [0.9, 1, 0.9], [-0.9, 0.9, 1]]},
            {"pvalues": [0.1, 0.2], "weights": [1.0]}, {"pvalues": [0.1, 0.2], "weights": [1.0, 0.0]},
            {"pvalues": [0.1, 0.2], "weights": [1.0, -1.0]}, {"pvalues": {"a": 0.1, "b": 0.2}, "weights": [1.0, 1.0]},
            {"pvalues": {"a": 0.1, "b": 0.2}, "weights": {"b": 1.0, "a": 1.0}},
            '{"pvalues": {"a": 0.1, "a": 0.2}}',
        ]
        for doc in cases:
            for op in ("fisher", "stouffer", "hmp"):
                with self.subTest(doc=doc, op=op):
                    code, out = cli(op, doc)
                    self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_p_range_is_the_declared_reject(self):
        for ps in ([0.0, 0.1], [1.1, 0.1], [-0.1, 0.2]):
            for op in CP.OPERATIONS:
                extra = ("--statistic", "fisher", "--toys", "99", "--seed", "1") if op == "toys" else ()
                code, out = cli(op, indep(ps), *extra)
                self.assertEqual(code, 2)
                self.assertIn("p-values-in-unit-interval", out["error"])

    def test_zero_variance_stouffer_is_rejected(self):
        doc = {"pvalues": [0.1, 0.2], "dependence": "gaussian", "sidedness": "one-sided",
               "correlation": [[1, -1], [-1, 1]]}
        code, out = cli("stouffer", doc)
        self.assertEqual(code, 2)
        self.assertIn("zero variance", out["error"])

    def test_toy_options(self):
        doc = {"pvalues": P4, "dependence": "independent", "sidedness": "one-sided"}
        for extra in (("--toys", "98", "--seed", "1"), ("--toys", "1000001", "--seed", "1"),
                      ("--toys", "999", "--seed", "-1")):
            code, out = cli("toys", doc, "--statistic", "fisher", *extra)
            self.assertEqual(code, 2, extra)
        code, out = cli("toys", {"pvalues": P4, "dependence": "independent"}, "--statistic", "fisher", "--toys", "99",
                        "--seed", "1")
        self.assertEqual(code, 2)
        self.assertIn("sidedness", out["error"])

    def test_routes(self):
        g = {"pvalues": P4, "dependence": "gaussian", "sidedness": "one-sided", "correlation": equicorr(4, 0.5)}
        g2 = dict(g, sidedness="two-sided")
        neg = dict(g, correlation=[[1, -0.2, -0.2, -0.2], [-0.2, 1, -0.2, -0.2], [-0.2, -0.2, 1, -0.2],
                                   [-0.2, -0.2, -0.2, 1]])
        many = indep([0.01 * (k + 1) for k in range(12)])
        expected = [
            ("fisher", indep(P4), ["fisher"]), ("fisher", g, ["fisher", "brown"]),
            ("fisher", {"pvalues": P4}, ["fisher", "brown", "bonferroni"]),
            ("fisher", {"pvalues": P4, "dependence": "prds", "sidedness": "one-sided"},
             ["fisher", "brown", "bonferroni"]),
            ("brown", g2, ["brown"]), ("brown", {"pvalues": P4}, ["brown", "bonferroni"]),
            ("stouffer", indep(P4), ["stouffer"]), ("stouffer", g, ["stouffer"]),
            ("stouffer", indep(P4, "two-sided"), ["stouffer", "fisher"]),
            ("stouffer", {"pvalues": P4, "dependence": "independent"}, ["stouffer", "fisher"]),
            ("stouffer", g2, ["stouffer", "fisher", "brown"]),
            ("stouffer", {"pvalues": P4, "sidedness": "one-sided"}, ["stouffer", "bonferroni"]),
            ("tippett", g2, ["tippett"]), ("tippett", g, ["tippett"]), ("tippett", neg, ["tippett", "bonferroni"]),
            ("tippett", {"pvalues": P4}, ["tippett", "bonferroni"]),
            ("hmp", many, ["hmp"]), ("hmp", indep(P4), ["hmp", "tippett"]), ("hmp", g, ["hmp", "bonferroni"]),
            ("toys", {"pvalues": P4, "sidedness": "one-sided"}, ["toys", "bonferroni"]),
            ("bonferroni", {"pvalues": P4}, ["bonferroni"]),
        ]
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "combine_pvalues.json").read_text())
        method = {o["operation_id"]: o["applicability"]["method"] for o in contract["operations"]}
        for op, doc, route in expected:
            with self.subTest(op=op, route=route):
                extra = ("--statistic", "fisher", "--toys", "99", "--seed", "1") if op == "toys" else ()
                if np is None and set(route) & set(CP.NEEDS_SCIPY):
                    continue
                code, out = cli(op, doc, *extra)
                self.assertEqual((code, out["status"], out["route"], out["method"]), (0, "ok", route, route[-1]))
                for a, b in zip(route, route[1:]):  # each hop is a method-switched item of the operation left
                    switched = [i for i in out["assumption_ledger"]
                                if i["source"] == f"applicability:{method[a]}" and i.get("action") == "method-switched"]
                    self.assertEqual([i["method_switched_to"] for i in switched], [b])
                self.assertTrue(0 <= out["combined_p"] <= 1)

    def test_likelihood_fallback_warns_unless_declared(self):
        code, out = cli("bonferroni", {"pvalues": P4})
        it = item(out, "likelihood-combination-unavailable")
        self.assertEqual((code, out["status"], it["result"], it["action"]), (0, "ok", "fail", "warned"))
        self.assertTrue(any("combine_likelihoods.py" in w for w in out["warnings"]))
        appl = {"declarations": [{"name": "likelihood-combination-unavailable",
                                  "justification": "only published p-values exist (synthetic test)"}]}
        code, out = cli("bonferroni", {"pvalues": P4}, appl=appl)
        it = item(out, "likelihood-combination-unavailable")
        self.assertEqual((it["result"], it["action"]), ("not-checked", "declared"))
        self.assertNotIn("warnings", out)

    def test_p_equal_one_and_underflow_are_valid_json(self):
        code, out = cli("stouffer", indep([1.0, 0.5]))
        self.assertEqual((code, out["combined_p"], out["combined_z"]), (0, 1.0, None))
        self.assertIsNone(out["z_scores"][0])
        code, out = cli("fisher", indep([1e-300] * 8))
        self.assertEqual(code, 0)
        self.assertGreaterEqual(out["combined_p"], 0.0)

    def test_a_missing_declaration_is_incomplete_not_ok(self):
        with mock.patch.object(ap, "load", side_effect=ap.DeclarationMissing("no entry")):
            code, out = cli("fisher", indep(P4))
        self.assertEqual((code, out["status"]), (3, "incomplete"))

    def test_missing_scipy_is_incomplete(self):
        with mock.patch.object(CP, "_scientific", side_effect=CP.Incomplete("needs NumPy and SciPy")):
            gauss = {"pvalues": P4, "dependence": "gaussian", "sidedness": "one-sided", "correlation": equicorr(4, .1)}
            for op, doc in (("brown", indep(P4)), ("hmp", indep([0.1] * 12)), ("fisher", gauss)):
                code, out = cli(op, doc)
                self.assertEqual((code, out["status"]), (3, "incomplete"), op)

    def test_help_needs_no_numpy(self):
        import subprocess
        code = ("import sys; sys.modules['numpy'] = None; sys.modules['scipy'] = None; sys.argv = ['x', '--help'];"
                f"import runpy; runpy.run_path({str(SCRIPTS / 'combine_pvalues.py')!r}, run_name='__main__')")
        res = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("fisher", res.stdout)
        doc = indep(P4)
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "in.json"
            path.write_text(json.dumps(doc))
            code = ("import sys; sys.modules['numpy'] = None; sys.modules['scipy'] = None;"
                    f"sys.argv = ['x', 'fisher', '--input', {str(path)!r}];"
                    f"import runpy; runpy.run_path({str(SCRIPTS / 'combine_pvalues.py')!r}, run_name='__main__')")
            res = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)  # fisher, stouffer, tippett, bonferroni: standard library
        self.assertEqual(json.loads(res.stdout)["method"], "fisher")


class Ledger(unittest.TestCase):
    def artifact(self, out):
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="p-value",
                            coverage_check="not-checked", coverage_method="not studied (TST-4 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="tst4-ledger",
                            objective="TST-4", created="2026-12-16")
        return ra.build(out, a, None)

    def test_route_reaches_the_artifact_and_the_gate_summary(self):
        code, out = cli("tippett", {"pvalues": P4})
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["tippett-dependence"]["action"], "method-switched")
        self.assertEqual(summary["likelihood-combination-unavailable"]["action"], "warned")

    def test_holds_override_keeps_fisher_and_is_recorded(self):
        appl = {"overrides": [{"condition": "fisher-independence", "holds": True,
                               "justification": "the analyses share no events (synthetic test)"}]}
        code, out = cli("fisher", {"pvalues": P4}, appl=appl)
        self.assertEqual((code, out["route"]), (0, ["fisher"]))
        it = item(out, "fisher-independence")
        self.assertEqual((it["result"], it["action"], it["override"]["kind"]), ("fail", "none", "assumption"))
        from contracts.validate import publication_gate
        g = publication_gate(self.artifact(out))
        self.assertIn("fisher-independence", [i["name"] for i in g["ledger_summary"]])

    @unittest.skipIf(np is None, "needs NumPy and SciPy")
    def test_threshold_override_of_the_number_of_tests(self):
        appl = {"overrides": [{"condition": "hmp-number-of-tests", "value": 2,
                               "justification": "illustration (synthetic test)"}]}
        code, out = cli("hmp", indep(P4), appl=appl)
        self.assertEqual((code, out["route"]), (0, ["hmp"]))
        it = item(out, "hmp-number-of-tests")
        self.assertEqual((it["result"], it["override"]["kind"], it["override"]["value"]), ("pass", "threshold", 2))

    def test_p_range_override_is_refused(self):
        appl = {"overrides": [{"condition": "p-values-in-unit-interval", "holds": True, "justification": "x"}]}
        code, out = cli("bonferroni", {"pvalues": P4}, appl=appl)
        self.assertEqual(code, 2)

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "combine_pvalues.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(CP.OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
