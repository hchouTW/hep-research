"""hep-statistics CMB-1: skills/hep-statistics/scripts/combine_likelihoods.py (spec Part B section 6.7 CMB-1).

Four-part test set (section 7.1), fast tier; tolerances fixed here before the first run:
- oracle: Gaussian inputs with shared systematics equal generalized least squares (combine_measurements.gls) with
  the covariance of the correlation model, at rho = 0, 0.3, 0.7 and 1, to 1e-6 sigma_comb; the asymmetric terms equal
  combine_asymmetric.py's Barlow likelihoods (1e-12) and independent asymmetric inputs its combined value and errors
  (1e-6); tabulated Poisson inputs with a shared normalization nuisance equal the exact pooled likelihood, profiled
  directly from the Poisson probabilities in this file (rho = 1 and rho = 0.5, the correlated non-Gaussian case),
  to POISSON_TOL = 1e-4 sigma_comb on the value and both interval ends (also the independent-curve product and the
  split-sample metamorphic test). Tightened from 0.01 sigma_comb after review r1 (N5): measured deviations are 7e-9 to
  6.2e-6 sigma_comb, set by the bicubic interpolation of the 169 x 41 tables and the reference's own Nelder-Mead and
  brentq tolerances; 1e-4 keeps a margin of 15 over the largest. A correlated asymmetric pair (rho = 0.6) equals a
  direct Nelder-Mead profile of the same model to 1e-6 sigma_comb (review r1, N2).
- coverage (smoke only; the acceptance is the preregistered study combination_coverage, docs/dev/hep-statistics-plan/
  studies/CMB-1, development record): 100 Gaussian toys within four binomial errors of 0.6827; the study script's
  determinism and that two partial runs merge to the one-run counts.
- negative benchmarks (review r1 added: rho_scan values outside [0, 1] rejected; every row of an attached scan gets
  the failure checks and the BLUE warning; a crossing without a sign change is a convergence failure): summing profile curves of two inputs with a fully shared systematic gives (s_s^2 + s_t^2)/2
  instead of s_s^2/2 + s_t^2, and the tool refuses it when the correlation is declared (curve-sum-independent); refused
  plans, undeclared or contradicted correlations, a constraint counted twice (stats.duplicate_auxiliary), a duplicated
  input; rejected inputs (exit 2); an undeclared rho without scan is incomplete (exit 3); negative BLUE weights warn;
  an interval cut by the POI range, a nuisance at its table edge and an unconverged fit fail.
- label and ledger propagation: the ledger reaches result_artifact.py and the publication gate summary; the contract
  equals the generated table and passes tool_contract.check.
Metamorphic tests: a Poisson sample split in two halves and combined equals the pooled sample; the input order does
not change the result; rho-scan rows equal separate combine runs. All inputs SYNTHETIC.
"""
import copy
import importlib.util
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
SCRIPT = SCRIPTS / "combine_likelihoods.py"
STUDY = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "CMB-1"
ENTRY = "skills/hep-statistics/scripts/combine_likelihoods.py"
POISSON_TOL = 1e-4   # sigma_comb (module docstring)
sys.path.insert(0, str(ROOT))

try:
    import numpy as np
    from scipy.optimize import brentq, minimize
except ImportError:  # pragma: no cover
    np = None

ASSUME = {"justification": "synthetic test assumption", "scope": "this test only"}
NO_NUMPY = ("import runpy, sys; sys.modules['numpy'] = None; sys.argv = [sys.argv[1]] + sys.argv[2:]; "
            "runpy.run_path(sys.argv[0], run_name='__main__')")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def dataset(i, quantity="x"):
    return {"id": i, "observable": {"quantity": quantity}, "auxiliary": [], "uncertainties": []}


def corr(a, b, source=None, independent=False):
    c = {"between": [a, b], "assumption": ASSUME}
    if independent:
        c["independent"] = True
    else:
        c["source"] = source
    return c


def gauss_doc(values, sigmas, shifts, rho, low=-20.0, high=20.0):
    """Gaussian inputs; shifts: list of {nuisance: shift}; every pair sharing a nuisance declares it."""
    ids = [f"m:{k}" for k in range(len(values))]
    lik = {i: {"kind": "gaussian", "value": v, "sigma": s, "shifts": sh} for i, v, s, sh in zip(ids, values, sigmas, shifts)}
    cors = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            common = sorted(set(shifts[a]) & set(shifts[b]))
            if common:
                cors += [corr(ids[a], ids[b], k) for k in common]
            else:
                cors.append(corr(ids[a], ids[b], independent=True))
    names = sorted({k for sh in shifts for k in sh})
    return {"poi": {"name": "mu", "low": low, "high": high}, "datasets": [dataset(i) for i in ids], "correlations": cors,
            "likelihoods": lik, "nuisances": {k: {"rho": rho.get(k, 0.0)} for k in names}}


def gls_reference(doc):
    import combine_measurements as cm
    ids = [d["id"] for d in doc["datasets"]]
    n = len(ids)
    c = np.zeros((n, n))
    for a, i in enumerate(ids):
        li = doc["likelihoods"][i]
        c[a, a] = li["sigma"] ** 2
        for b, j in enumerate(ids):
            lj = doc["likelihoods"][j]
            for k, s in li["shifts"].items():
                if k in lj["shifts"]:
                    c[a, b] += (1.0 if a == b else doc["nuisances"][k]["rho"]) * s * lj["shifts"][k]
    x, cov, _, _ = cm.gls([[doc["likelihoods"][i]["value"]] for i in ids], c)
    return float(x[0]), math.sqrt(cov[0][0])


# --------------------------------------------------------------------------- Poisson counting with a normalization
S, B, D = (30.0, 20.0), (20.0, 30.0), (0.10, 0.15)


def grids():
    return np.linspace(-0.6, 3.6, 169), np.linspace(-5.0, 5.0, 41)


def lam(mu, k, nu, s=S, b=B, d=D):
    return (mu * s[k] + b[k]) * (1.0 + d[k] * nu)


def poisson_doc(counts, rho, s=S, b=B, d=D, low=-0.5, high=3.5, constraint_removed=True, with_nuisance=True):
    mus, nus = grids()
    lik = {}
    for k, n in enumerate(counts):
        if with_nuisance:
            lt = lam(mus[:, None], k, nus[None, :], s, b, d)
            lik[f"e:{k}"] = {"kind": "table", "poi": mus.tolist(), "nuisance": "norm", "nuisance_values": nus.tolist(),
                             "nll": (lt - n * np.log(lt)).tolist(), "constraint_removed": constraint_removed}
        else:
            lt = lam(mus, k, 0.0, s, b, d)
            lik[f"e:{k}"] = {"kind": "table", "poi": mus.tolist(), "nll": (lt - n * np.log(lt)).tolist()}
    ids = sorted(lik)
    cors = [corr(ids[a], ids[c], "norm") if with_nuisance else corr(ids[a], ids[c], independent=True)
            for a in range(len(ids)) for c in range(a + 1, len(ids))]
    doc = {"poi": {"name": "mu", "low": low, "high": high}, "datasets": [dataset(i) for i in ids], "correlations": cors,
           "likelihoods": lik}
    if with_nuisance:
        doc["nuisances"] = {"norm": {"rho": rho}}
    return doc


def exact_pooled(counts, rho, s=S, b=B, d=D, low=-0.5, high=3.5):
    """Direct profile of prod_k Pois(n_k | lam_k(mu, nu_k)) x unit Gaussians, nu_k = sqrt(rho) th + sqrt(1-rho) eta_k."""
    m = len(counts)

    def nll(mu, p):
        th, eta = p[0], p[1:]
        f = 0.5 * (th * th + float(np.dot(eta, eta)))
        for k, n in enumerate(counts):
            x = lam(mu, k, math.sqrt(rho) * th + math.sqrt(1.0 - rho) * eta[k], s, b, d)
            if x <= 0:
                return 1e12
            f += x - n * math.log(x)
        return f
    start = np.zeros(1 + m)

    def prof(mu):
        best = minimize(lambda p: nll(mu, p), start, method="Nelder-Mead",
                        options={"xatol": 1e-10, "fatol": 1e-13, "maxiter": 40000, "maxfev": 80000})
        return best.fun
    grid = np.linspace(low, high, 81)
    vals = np.array([prof(x) for x in grid])
    j = int(np.argmin(vals))
    from scipy.optimize import minimize_scalar
    r = minimize_scalar(prof, bracket=(grid[max(j - 1, 0)], grid[j], grid[min(j + 1, len(grid) - 1)]),
                        options={"xtol": 1e-10})
    mu_hat, fmin = float(r.x), float(r.fun)
    lo = brentq(lambda x: prof(x) - fmin - 0.5, low, mu_hat, xtol=1e-10)
    hi = brentq(lambda x: prof(x) - fmin - 0.5, mu_hat, high, xtol=1e-10)
    return mu_hat, lo, hi


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if str(SCRIPTS) not in sys.path:
            sys.path.insert(0, str(SCRIPTS))
        cls.cl = load(SCRIPT, "combine_likelihoods_under_test")
        from core.stats import applicability
        cls.ap = applicability
        cls.tmp = tempfile.TemporaryDirectory()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def run_op(self, doc, command="combine", options=None, nuisance=None, rho=None):
        return self.cl.run(command, copy.deepcopy(doc), self.ap.parse_options(options or {}), nuisance, rho)

    def cli(self, doc, *args):
        p = Path(self.tmp.name) / "in.json"
        p.write_text(json.dumps(doc), encoding="utf-8")
        cp = subprocess.run([sys.executable, str(SCRIPT), *args[:1], "--input", str(p), *args[1:]],
                            capture_output=True, text=True, timeout=600, cwd=str(ROOT))
        return cp.returncode, json.loads(cp.stdout)

    @staticmethod
    def ledger(out):
        return {i["name"]: i for i in out["assumption_ledger"]}


class Oracles(Base):
    def test_gaussian_inputs_equal_gls_at_several_rho(self):
        values, sigmas = [1.0, 2.2, 0.4], [1.0, 1.5, 0.8]
        shifts = [{"lumi": 0.8, "calib": 0.3}, {"lumi": 0.5, "calib": -0.4}, {"lumi": 0.6}]
        for rho in (0.0, 0.3, 0.7, 1.0):
            doc = gauss_doc(values, sigmas, shifts, {"lumi": rho, "calib": 1.0 - rho})
            x, s = gls_reference(doc)
            out = self.run_op(doc)
            self.assertEqual(out["status"], "ok", out)
            self.assertAlmostEqual(out["value"], x, delta=1e-6 * s)
            self.assertAlmostEqual(out["minus"], s, delta=1e-6 * s)
            self.assertAlmostEqual(out["plus"], s, delta=1e-6 * s)

    def test_asymmetric_terms_equal_barlow(self):
        ca = load(SCRIPTS / "combine_asymmetric.py", "combine_asymmetric_oracle")
        for method in ("linear_variance", "linear_sigma"):
            t = self.cl.Parametric("a", {"kind": "asymmetric", "value": 1.9, "plus": 0.7, "minus": 0.5, "method": method})
            for x in (1.2, 1.7, 1.9, 2.4, 3.0):
                self.assertAlmostEqual(t.value_grad(x, [])[0], -ca.log_likelihood(x, 1.9, 0.7, 0.5, method), delta=1e-12)
                h = 1e-6   # derivative against a central difference
                num = (t.value_grad(x + h, [])[0] - t.value_grad(x - h, [])[0]) / (2 * h)
                self.assertAlmostEqual(t.value_grad(x, [])[2], num, delta=1e-6)

    def test_independent_asymmetric_inputs_equal_combine_asymmetric(self):
        ca = load(SCRIPTS / "combine_asymmetric.py", "combine_asymmetric_oracle2")
        meas = [{"name": "A", "value": 1.9, "plus": 0.7, "minus": 0.5}, {"name": "B", "value": 2.4, "plus": 0.6, "minus": 0.8}]
        ref = ca.combine_measurements({"measurements": meas})
        doc = {"poi": {"name": "mu", "low": -1.0, "high": 5.0}, "datasets": [dataset("m:A"), dataset("m:B")],
               "correlations": [corr("m:A", "m:B", independent=True)],
               "likelihoods": {f"m:{m['name']}": {"kind": "asymmetric", "value": m["value"], "plus": m["plus"],
                                                   "minus": m["minus"]} for m in meas}}
        out = self.run_op(doc)
        for key in ("value", "plus", "minus"):
            self.assertAlmostEqual(out[key], ref[key], delta=1e-6)

    def test_correlated_asymmetric_inputs_equal_a_direct_profile(self):
        """Barlow linear_variance inputs sharing a nuisance at rho = 0.6, against a Nelder-Mead profile over
        (theta, eta_a, eta_b) of the same model written out here."""
        from scipy.optimize import minimize_scalar
        doc = {"poi": {"name": "mu", "low": -3.0, "high": 6.0}, "datasets": [dataset("a"), dataset("b")],
               "correlations": [corr("a", "b", "s")], "nuisances": {"s": {"rho": 0.6}},
               "likelihoods": {"a": {"kind": "asymmetric", "value": 1.9, "plus": 0.7, "minus": 0.5, "shifts": {"s": 0.4}},
                               "b": {"kind": "asymmetric", "value": 2.6, "plus": 0.6, "minus": 0.9, "shifts": {"s": 0.3}}}}
        r = 0.6

        def term(x, v, sp, sm):
            return 0.5 * (x - v) ** 2 / (sp * sm + (sp - sm) * (x - v))

        def nll(mu, q):
            th, ea, eb = q
            na, nb = math.sqrt(r) * th + math.sqrt(1 - r) * ea, math.sqrt(r) * th + math.sqrt(1 - r) * eb
            return 0.5 * (th * th + ea * ea + eb * eb) + term(mu + 0.4 * na, 1.9, 0.7, 0.5) + term(mu + 0.3 * nb, 2.6, 0.6, 0.9)

        def prof(mu):
            return minimize(lambda q: nll(mu, q), np.zeros(3), method="Nelder-Mead",
                            options={"xatol": 1e-10, "fatol": 1e-13, "maxiter": 40000}).fun
        best = minimize_scalar(prof, bracket=(1.5, 2.2, 3.0))
        lo = brentq(lambda x: prof(x) - best.fun - 0.5, 0.5, best.x)
        hi = brentq(lambda x: prof(x) - best.fun - 0.5, best.x, 4.0)
        sigma = 0.5 * (hi - lo)
        out = self.run_op(doc)
        self.assertEqual(out["status"], "ok", out)
        for got, want in ((out["value"], best.x), (out["interval"][0], lo), (out["interval"][1], hi)):
            self.assertAlmostEqual(got, want, delta=1e-6 * sigma)

    def test_tabulated_poisson_equals_the_exact_pooled_likelihood(self):
        """The correlated non-Gaussian case: shared normalization at rho = 1 and rho = 0.5."""
        for counts, rho in (((50, 50), 1.0), ((44, 61), 0.5)):
            mu_hat, lo, hi = exact_pooled(counts, rho)
            sigma = 0.5 * (hi - lo)
            out = self.run_op(poisson_doc(counts, rho))
            self.assertEqual(out["status"], "ok", out)
            self.assertAlmostEqual(out["value"], mu_hat, delta=POISSON_TOL * sigma)
            self.assertAlmostEqual(out["interval"][0], lo, delta=POISSON_TOL * sigma)
            self.assertAlmostEqual(out["interval"][1], hi, delta=POISSON_TOL * sigma)

    def test_independent_profile_curves_equal_the_exact_product(self):
        counts = (38, 57)
        mu_hat, lo, hi = exact_pooled(counts, 0.0, d=(0.0, 0.0))
        out = self.run_op(poisson_doc(counts, 0.0, d=(0.0, 0.0), with_nuisance=False))
        sigma = 0.5 * (hi - lo)
        self.assertEqual(out["status"], "ok", out)
        for got, want in ((out["value"], mu_hat), (out["interval"][0], lo), (out["interval"][1], hi)):
            self.assertAlmostEqual(got, want, delta=POISSON_TOL * sigma)


class Coverage(Base):
    def test_gaussian_toy_coverage_smoke(self):
        rng = np.random.default_rng(202631999)
        covered, n = 0, 100
        for _ in range(n):
            th = rng.normal()
            x = [1.0 + 0.8 * th + rng.normal(), 1.0 + 0.5 * th + 1.5 * rng.normal()]
            out = self.run_op(gauss_doc(x, [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 1.0}))
            covered += out["interval"][0] <= 1.0 <= out["interval"][1]
        c, err = covered / n, math.sqrt(0.6827 * 0.3173 / n)
        self.assertLess(abs(c - 0.6827), 4 * err)

    def test_study_script_is_deterministic_and_partial_runs_merge(self):
        st = load(STUDY / "combination_coverage.py", "cmb1_study")
        prereg = json.loads((STUDY / "combination_coverage.prereg.json").read_text(encoding="utf-8"))
        per = prereg["toys_per_configuration"]
        items = [0, 1, 2, per, per + 1, 2 * per, 2 * per + 1, 3 * per]
        whole = st.run_items(prereg, items)
        self.assertEqual(whole, st.run_items(prereg, items))
        parts = [st.run_items(prereg, items[:3]), st.run_items(prereg, items[3:])]
        for k in whole:   # counts exactly, float sums to rounding (the merge adds in another order)
            if isinstance(whole[k], int):
                self.assertEqual(parts[0][k] + parts[1][k], whole[k], k)
            else:
                self.assertAlmostEqual(parts[0][k] + parts[1][k], whole[k], delta=1e-12, msg=k)
        self.assertEqual(sum(v for k, v in whole.items() if k.endswith("_toys")), len(items))
        self.assertFalse([k for k in whole if any(w in k for w in ("seed", "mean", "median"))])


class Negative(Base):
    def curve_doc(self, independent):
        ss, st = 1.0, 1.0
        mus = np.linspace(-6.0, 8.0, 281)
        lik = {}
        for i, x in (("m:A", 0.5), ("m:B", 1.5)):   # each input profiled its own copy of the shared systematic
            lik[i] = {"kind": "table", "poi": mus.tolist(), "nll": (0.5 * (mus - x) ** 2 / (ss ** 2 + st ** 2)).tolist()}
        return {"poi": {"name": "mu", "low": -5.0, "high": 7.0}, "datasets": [dataset("m:A"), dataset("m:B")],
                "correlations": [corr("m:A", "m:B", independent=True) if independent else corr("m:A", "m:B", "syst")],
                "likelihoods": lik}

    def test_curve_sum_underestimates_and_is_refused(self):
        wrong = self.run_op(self.curve_doc(independent=True))   # what a curve sum gives when the sharing is hidden
        self.assertAlmostEqual(wrong["plus"] ** 2, (1.0 + 1.0) / 2, delta=1e-6)
        joint = self.run_op(gauss_doc([0.5, 1.5], [1.0, 1.0], [{"syst": 1.0}, {"syst": 1.0}], {"syst": 1.0}))
        self.assertAlmostEqual(joint["plus"] ** 2, 1.0 / 2 + 1.0, delta=1e-6)
        rc, out = self.cli(self.curve_doc(independent=False), "combine")
        self.assertEqual(rc, 1)
        self.assertEqual(out["status"], "refused")
        item = self.ledger(out)["curve-sum-independent"]
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        self.assertIn("joint likelihood", item["note"])
        self.assertNotIn("value", out)

    def test_plan_refusals(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.0], [{}, {}], {})
        doc["datasets"][1]["observable"] = {"quantity": "y"}
        out = self.run_op(doc)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(self.ledger(out)["combination-plan"]["result"], "fail")
        doc = gauss_doc([1.0, 2.0], [1.0, 1.0], [{}, {}], {})
        doc["correlations"] = []   # independence is never assumed
        self.assertEqual(self.run_op(doc)["status"], "refused")

    def test_undeclared_or_contradicted_shared_nuisance_refused(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.0], [{"lumi": 0.5}, {"lumi": 0.5}], {"lumi": 0.5})
        doc["correlations"] = [corr("m:0", "m:1", independent=True)]
        out = self.run_op(doc)
        self.assertEqual(out["status"], "refused")
        self.assertIn("declared independent", self.ledger(out)["correlation-declared-consistent"]["note"])
        doc["nuisances"]["lumi"]["rho"] = 0.0   # rho 0: no correlation, the independence statement holds
        self.assertEqual(self.run_op(doc)["status"], "ok")

    def test_constraint_counted_twice_refused(self):
        out = self.run_op(poisson_doc((50, 50), 1.0, constraint_removed=False))
        self.assertEqual(out["status"], "refused")
        item = self.ledger(out)["constraint-counted-once"]
        self.assertIn("stats.duplicate_auxiliary", json.dumps(item))

    def test_duplicate_input_refused(self):
        """Fault injection (section 7.4): a fully correlated copy entered under a second id."""
        doc = gauss_doc([1.0, 1.0], [1.0, 1.0], [{"lumi": 0.5}, {"lumi": 0.5}], {"lumi": 1.0})
        out = self.run_op(doc)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(self.ledger(out)["duplicate-input"]["result"], "fail")

    def test_rejected_inputs(self):
        good = gauss_doc([1.0, 2.0], [1.0, 1.0], [{"lumi": 0.5}, {"lumi": 0.5}], {"lumi": 0.5})
        bad = []
        d = copy.deepcopy(good); d["nuisances"]["lumi"]["rho"] = 1.2; bad.append(d)
        d = copy.deepcopy(good); del d["likelihoods"]["m:1"]; bad.append(d)
        d = copy.deepcopy(good); del d["nuisances"]; bad.append(d)
        d = copy.deepcopy(good); d["likelihoods"]["m:0"]["sigma"] = -1; bad.append(d)
        d = copy.deepcopy(good); d["extra"] = 1; bad.append(d)
        d = poisson_doc((50, 50), 1.0, high=4.0); bad.append(d)   # beyond the table grid
        for d in bad:
            rc, out = self.cli(d, "combine")
            self.assertEqual((rc, out["status"]), (2, "rejected"), out)
        for vals in ([0.0, 1.5], [-0.5, 0.5]):   # review r1 B1: the rho_scan key of combine
            d = copy.deepcopy(good); d["nuisances"]["lumi"]["declared"] = False; d["rho_scan"] = {"lumi": vals}
            rc, out = self.cli(d, "combine")
            self.assertEqual((rc, out["status"]), (2, "rejected"), out)
            self.assertIn("[0, 1]", out["error"])
        rc, out = self.cli(good, "rho-scan", "--nuisance", "lumi", "--rho", "0,1.5")
        self.assertEqual(rc, 2)
        self.assertIn("rho-in-unit-interval", out["error"])
        rc, out = self.cli(good, "rho-scan", "--nuisance", "nope", "--rho", "0,1")
        self.assertEqual(rc, 2)

    def test_undeclared_rho_is_incomplete_without_scan_and_calibrated_with_it(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        doc["nuisances"]["lumi"]["declared"] = False
        rc, out = self.cli(doc, "combine")
        self.assertEqual((rc, out["status"]), (3, "incomplete"))
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        doc["rho_scan"] = {"lumi": [0.0, 0.5, 1.0]}
        rc, out = self.cli(doc, "combine")
        self.assertEqual((rc, out["status"]), (0, "ok"))
        self.assertEqual(self.ledger(out)["rho-declared"]["action"], "calibrated")
        rows = out["rho_scan"]["lumi"]["rows"]
        self.assertEqual([r["rho"] for r in rows], [0.0, 0.5, 1.0])
        self.assertAlmostEqual(rows[1]["value"], out["value"], delta=1e-9)

    def test_every_row_of_an_attached_scan_is_checked(self):
        """Review r1 B2: the scan that calibrates rho-declared gets the failure checks and the BLUE warning of the
        nominal fit, as in rho-scan; open-interval rows are counted in the spread."""
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 1.0}, {"lumi": 1.0}], {"lumi": 0.0}, low=0.25, high=2.6)
        doc["nuisances"]["lumi"]["declared"] = False
        doc["rho_scan"] = {"lumi": [0.0, 1.0]}
        nominal = copy.deepcopy(doc); del nominal["rho_scan"]; nominal["nuisances"]["lumi"]["declared"] = True
        self.assertEqual(self.run_op(nominal)["status"], "ok")   # the nominal interval lies inside the range
        rc, out = self.cli(doc, "combine")
        self.assertEqual((rc, out["status"]), (1, "failed"), out)
        self.assertEqual(self.ledger(out)["interval-inside-range"]["result"], "fail")
        rows = out["rho_scan"]["lumi"]["rows"]
        self.assertEqual([r["inside"] for r in rows], [True, False])
        self.assertEqual(out["rho_scan"]["lumi"]["spread"]["open_interval_rows"], 1)
        self.assertEqual(out["rho_scan"]["lumi"]["spread"]["open_interval_rho"], [1.0])
        self.assertNotEqual(self.ledger(out)["rho-declared"]["action"], "calibrated")
        self.assertEqual(self.run_op(doc, "rho-scan", nuisance="lumi", rho="0,1")["status"], "failed")
        # a negative BLUE weight only in the rho = 1 row of the attached scan warns
        doc = gauss_doc([1.0, 2.0], [0.5, 2.0], [{"lumi": 1.5}, {"lumi": 2.0}], {"lumi": 0.0})
        doc["nuisances"]["lumi"]["declared"] = False
        doc["rho_scan"] = {"lumi": [0.0, 1.0]}
        out = self.run_op(doc)
        self.assertEqual(out["status"], "ok", out)
        item = self.ledger(out)["blue-weights-positive"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertLess(out["rho_scan"]["lumi"]["rows"][1]["blue_min_weight"], 0)
        self.assertEqual(self.ledger(out)["rho-declared"]["action"], "calibrated")

    def test_crossing_without_a_sign_change_is_not_converged(self):
        """Review r1 N4: when the profile at the bracket ends shows no sign change the end is not a root."""
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        doc["grid_points"] = 41
        real, calls = self.cl.Problem.profile, [0]

        def shifted(s, mu, st):   # the grid scan (41) and the polish of the maximum (1) are left as they are
            calls[0] += 1
            v, p, ok = real(s, mu, st)
            return (v if calls[0] <= 42 else v + 100.0), p, ok
        with mock.patch.object(self.cl.Problem, "profile", shifted):
            out = self.run_op(doc)
        self.assertEqual(out["status"], "failed", out)
        self.assertEqual(self.ledger(out)["fit-converged"]["result"], "fail")

    def test_negative_blue_weight_warns(self):
        # covariance [[3.25, 2.25], [2.25, 6.25]]: C^-1 1 is proportional to (4, 1), both weights positive
        doc = gauss_doc([1.0, 2.0], [1.0, 2.0], [{"lumi": 1.5}, {"lumi": 1.5}], {"lumi": 1.0})
        rc, out = self.cli(doc, "combine")
        self.assertEqual(rc, 0)
        self.assertEqual(self.ledger(out)["blue-weights-positive"]["result"], "pass")
        # covariance [[2.5, 3], [3, 8]]: C^-1 1 is proportional to (5, -0.5), the second weight is negative
        doc = gauss_doc([1.0, 2.0], [0.5, 2.0], [{"lumi": 1.5}, {"lumi": 2.0}], {"lumi": 1.0})
        rc, out = self.cli(doc, "combine")
        self.assertEqual(rc, 0)
        item = self.ledger(out)["blue-weights-positive"]
        self.assertEqual((item["result"], item["action"]), ("fail", "warned"))
        self.assertLess(out["blue"]["weights"]["m:1"], 0)
        x, _ = gls_reference(doc)
        self.assertAlmostEqual(out["value"], x, delta=1e-6)
        self.assertLess(out["value"], 1.0)   # outside the range of the inputs
        self.assertTrue(any("negative weight" in w for w in out["warnings"]))
        self.assertEqual(self.ledger(self.run_op(poisson_doc((50, 50), 1.0)))["blue-weights-positive"]["result"],
                         "not-checked")

    def test_interval_cut_by_the_range_fails(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.0], [{}, {}], {}, low=1.2, high=10.0)
        doc["correlations"] = [corr("m:0", "m:1", independent=True)]
        rc, out = self.cli(doc, "combine")
        self.assertEqual((rc, out["status"]), (1, "failed"))
        self.assertEqual(self.ledger(out)["interval-inside-range"]["result"], "fail")

    def test_nuisance_at_the_table_edge_fails(self):
        doc = poisson_doc((50, 50), 1.0)
        for lik in doc["likelihoods"].values():   # cut the nuisance grid to [-5, -1.5]: the fit wants about 0
            lik["nuisance_values"] = lik["nuisance_values"][:15]
            lik["nll"] = [row[:15] for row in lik["nll"]]
        out = self.run_op(doc)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(self.ledger(out)["table-range"]["result"], "fail")

    def test_unconverged_fit_fails(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        real = self.cl.Problem.profile
        with mock.patch.object(self.cl.Problem, "profile", lambda s, mu, st: real(s, mu, st)[:2] + (False,)):
            out = self.run_op(doc)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(self.ledger(out)["fit-converged"]["result"], "fail")


class LedgerPropagation(Base):
    def artifact(self, out):
        ra = load(SCRIPTS / "result_artifact.py", "result_artifact_cmb1")
        a = SimpleNamespace(paradigm="frequentist", construction="profile-likelihood-wilks", test_statistic="q_mu",
                            coverage_check="not-checked", coverage_method="not studied (CMB-1 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="cmb1-ledger",
                            objective="CMB-1", created="2026-12-10")
        return ra.build(out, a, None)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        doc["nuisances"]["lumi"]["declared"] = False
        doc["rho_scan"] = {"lumi": [0.0, 1.0]}
        out = self.run_op(doc)
        art = self.artifact(out)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["rho-declared"]["action"], "calibrated")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "combine_likelihoods.json").read_text())
        table = self.ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), ["combine", "rho-scan"])
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_every_declared_condition_is_recorded(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        table = self.ap.table()["entries"][ENTRY]
        out = self.run_op(doc)
        self.assertEqual(set(self.ledger(out)), {c["id"] for c in table["combine"]["conditions"]})
        out = self.run_op(doc, "rho-scan", nuisance="lumi", rho="0,0.5,1")
        self.assertEqual(set(self.ledger(out)), {c["id"] for c in table["rho-scan"]["conditions"]})


class Metamorphic(Base):
    def test_split_sample_equals_pooled(self):
        """Two halves of one Poisson experiment (signal and background halved, the same normalization nuisance,
        rho = 1) combine to the pooled experiment."""
        half = poisson_doc((23, 27), 1.0, s=(15.0, 15.0), b=(10.0, 10.0), d=(0.1, 0.1))
        pooled_mu, lo, hi = exact_pooled((50,), 1.0, s=(30.0,), b=(20.0,), d=(0.1,))
        out = self.run_op(half)
        sigma = 0.5 * (hi - lo)
        for got, want in ((out["value"], pooled_mu), (out["interval"][0], lo), (out["interval"][1], hi)):
            self.assertAlmostEqual(got, want, delta=POISSON_TOL * sigma)

    def test_input_order_does_not_matter(self):
        doc = gauss_doc([1.0, 2.2, 0.4], [1.0, 1.5, 0.8], [{"lumi": 0.8}, {"lumi": 0.5}, {"lumi": 0.6, "c": 0.2}],
                        {"lumi": 0.6})
        ref = self.run_op(doc)
        rev = copy.deepcopy(doc)
        rev["datasets"] = rev["datasets"][::-1]
        out = self.run_op(rev)
        for key in ("value", "minus", "plus"):
            self.assertAlmostEqual(out[key], ref[key], delta=1e-8)
        p = self.run_op(poisson_doc((44, 61), 0.5))
        q = poisson_doc((44, 61), 0.5)
        q["datasets"] = q["datasets"][::-1]
        self.assertAlmostEqual(self.run_op(q)["value"], p["value"], delta=1e-7)

    def test_scan_rows_equal_separate_runs(self):
        doc = gauss_doc([1.0, 2.0], [1.0, 1.5], [{"lumi": 0.8}, {"lumi": 0.5}], {"lumi": 0.5})
        out = self.run_op(doc, "rho-scan", nuisance="lumi", rho="0,0.4,1")
        self.assertEqual(out["status"], "ok", out)
        for row in out["rho_scan"]["rows"]:
            d = copy.deepcopy(doc)
            d["nuisances"]["lumi"]["rho"] = row["rho"]
            x, s = gls_reference(d)
            self.assertAlmostEqual(row["value"], x, delta=1e-6 * s)
            self.assertAlmostEqual(row["plus"], s, delta=1e-6 * s)
        sp = out["rho_scan"]["spread"]
        self.assertAlmostEqual(sp["value_range"], sp["value_max"] - sp["value_min"], delta=1e-12)


class Cli(unittest.TestCase):
    def test_help_without_numpy(self):
        cp = subprocess.run([sys.executable, "-c", NO_NUMPY, str(SCRIPT), "--help"], capture_output=True, text=True,
                            timeout=600)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertIn("rho-scan", cp.stdout)

    def test_argparse_error_is_json(self):
        cp = subprocess.run([sys.executable, str(SCRIPT), "combine"], capture_output=True, text=True, timeout=600)
        self.assertEqual(cp.returncode, 2)
        self.assertEqual(json.loads(cp.stdout)["status"], "rejected")

    def test_missing_numpy_is_incomplete(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "in.json"
            p.write_text("{}", encoding="utf-8")
            cp = subprocess.run([sys.executable, "-c", NO_NUMPY, str(SCRIPT), "combine", "--input", str(p)],
                                capture_output=True, text=True, timeout=600)
        self.assertEqual(cp.returncode, 3, cp.stderr)
        self.assertIn("NumPy and SciPy", json.loads(cp.stdout)["error"])


if __name__ == "__main__":
    unittest.main()
