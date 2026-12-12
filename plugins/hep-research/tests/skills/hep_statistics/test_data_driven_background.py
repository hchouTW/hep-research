"""skills/hep-statistics/scripts/data_driven_background.py (hep-statistics MOD-7): oracles, negative benchmarks, the
applicability conditions, the propagation of the ledger and metamorphic relations (spec Part B section 6.4 MOD-7,
section 7.1).

Four-part set (spec Part B section 7.1):
- oracle: the ABCD saturated solution mu = (n_A - kappa n_B n_C / n_D) / s_A and b_A = kappa n_B n_C / n_D (blinded);
  the blinded interval against the delta method at large counts; the ON/OFF significance against li_ma_significance.py
  and its interval against an independent closed-form profile; the matrix-method likelihood against the inversion
  inside the physical region and the inversion against a direct 2x2 solve; the fake factor F (N - p); kappa and the
  Fisher exact test against SciPy and against cutflow_factorization.py (the odds ratio); the linear sideband
  coefficients against an exact linear density; the Garwood interval against the chi2 quantiles;
- coverage and bias: the study docs/dev/hep-statistics-plan/studies/MOD-7/ (development record; source repository
  only) runs as batch jobs; not claimed here (test_data_driven_background_study runs its script at small N);
- negative benchmarks: kappa without uncertainty is rejected; an empty control region is refused; a zero kappa cell
  fails; r <= f and a fake factor without uncertainty are rejected; negative estimates are reported negative (never
  truncated) with a warning; low counts route the sideband subtraction to the ON/OFF likelihood; a small r - f warns;
  a test of kappa = 1 that does not reject at low statistics warns about its power; malformed inputs are rejected;
- label and ledger: the ledger reaches result_artifact.py and the publication gate; overrides and declarations are
  recorded; the contract equals the generated table and passes tool_contract.check.
All inputs SYNTHETIC.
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
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/data_driven_background.py"
OPERATIONS = ("abcd", "kappa", "transfer", "on-off", "matrix-method", "fake-factor")
Z68 = 0.9998150936147446  # z of cl 0.6827


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod7_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


BACKGROUND_TOOL = load_script("data_driven_background")


def run(*argv, appl=None):
    """(exit code, stdout JSON) of one in-process run."""
    with tempfile.TemporaryDirectory() as td:
        args = list(argv)
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            args += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            try:
                code = BACKGROUND_TOOL.main(args)
            except SystemExit as exc:  # argparse errors
                code = exc.code
    return code, json.loads(buf.getvalue())


def items(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


def abcd(counts, signal="30,0,0,0", kappa="1", rel="0.1", *extra, appl=None):
    return run("abcd", "--counts", counts, "--signal", signal, "--kappa", kappa, "--kappa-rel-unc", rel,
               "--kappa-source", "mc", *extra, appl=appl)


NO_CONTAMINATION = {"declarations": [{"name": "no-signal-contamination", "justification": "synthetic test"}]}


class AbcdOracles(unittest.TestCase):
    def test_saturated_solution_without_contamination(self):
        code, out = abcd("130,210,190,400", appl=NO_CONTAMINATION)
        self.assertEqual(code, 0, out)
        b = 1.0 * 210 * 190 / 400
        self.assertAlmostEqual(out["mu"]["estimate"], (130 - b) / 30, delta=1e-5)
        prof = out["mu"]["profiled"]
        for x, n in (("b_B", 210), ("b_C", 190), ("b_D", 400)):
            self.assertAlmostEqual(prof[x], n, delta=1e-3 * n)
        self.assertAlmostEqual(prof["kappa"], 1.0, delta=1e-5)
        self.assertAlmostEqual(out["region_by_region"]["estimate"], (130 - b) / 30, places=12)
        lo, hi = out["mu"]["interval"]
        self.assertLess(lo, out["mu"]["estimate"])
        self.assertGreater(hi, out["mu"]["estimate"])
        self.assertEqual(items(out)["signal-contamination"]["action"], "declared")

    def test_interval_endpoints_are_at_the_declared_level(self):
        code, out = abcd("130,210,190,400", "30,6,6,1", appl=None)
        self.assertEqual(code, 0, out)
        counts = {"A": 130, "B": 210, "C": 190, "D": 400}
        sig = {"A": 30.0, "B": 6.0, "C": 6.0, "D": 1.0}
        nll, start, _ = BACKGROUND_TOOL.abcd_unblinded(counts, sig, 1.0, 0.1)
        prof = BACKGROUND_TOOL.Profile(nll, start)
        fmin = prof.value(out["mu"]["estimate"])
        for t in out["mu"]["interval"]:
            self.assertAlmostEqual(2 * (prof.value(t) - fmin), Z68 ** 2, delta=2e-3)

    def test_blinded_prediction_and_its_interval_at_large_counts(self):
        n = {"B": 40000, "C": 30000, "D": 60000}
        code, out = abcd(f"blind,{n['B']},{n['C']},{n['D']}", "30,0,0,0", "1.2", "0.001", appl=NO_CONTAMINATION)
        self.assertEqual(code, 0, out)
        b = 1.2 * n["B"] * n["C"] / n["D"]
        self.assertAlmostEqual(out["background_A"]["estimate"], b, delta=1e-6 * b)
        sigma = b * math.sqrt(sum(1 / v for v in n.values()) + 0.001 ** 2)
        lo, hi = out["background_A"]["interval"]
        self.assertAlmostEqual((hi - lo) / 2, Z68 * sigma, delta=0.01 * sigma)
        self.assertNotIn("mu", out)

    def test_contamination_moves_the_estimate_above_the_subtraction(self):
        code, out = abcd("130,210,210,402", "30,10,10,2")
        self.assertEqual(code, 0, out)
        self.assertGreater(out["mu"]["estimate"], out["region_by_region"]["estimate"] + 0.2)
        self.assertNotIn("signal-contamination", items(out))  # in the model: the condition does not apply


class OnOffOracles(unittest.TestCase):
    def test_significance_equals_the_reference_script(self):
        lima = load_script("li_ma_significance")
        for n_on, n_off, alpha in ((15, 5, 0.5), (40, 100, 0.2), (3, 20, 0.1)):
            code, out = run("on-off", "--n-on", str(n_on), "--n-off", str(n_off), "--alpha", str(alpha))
            self.assertIn(code, (0,), out)
            ref = lima.li_ma_significance(n_on, n_off, alpha)
            ref = ref["significance"] if isinstance(ref, dict) else ref
            self.assertAlmostEqual(out["significance"], ref, delta=1e-6)
            self.assertAlmostEqual(out["signal"]["estimate"], n_on - alpha * n_off, delta=1e-5 * max(1, n_on))

    def test_interval_against_the_closed_form_profile(self):
        n_on, n_off, alpha = 25, 60, 0.25

        def b_hat(s):  # maximum over b of Poisson(n_on | s + a b) Poisson(n_off | b): root of a quadratic
            a = alpha
            qa = a * (1 + a)
            qb = (1 + a) * s - a * (n_on + n_off)
            qc = -n_off * s
            return (-qb + math.sqrt(qb * qb - 4 * qa * qc)) / (2 * qa)

        def nll(s):
            b = b_hat(s)
            return (s + alpha * b) - n_on * math.log(s + alpha * b) + b - n_off * math.log(b)
        code, out = run("on-off", "--n-on", str(n_on), "--n-off", str(n_off), "--alpha", str(alpha))
        s_hat = n_on - alpha * n_off
        for t in out["signal"]["interval"]:
            self.assertAlmostEqual(2 * (nll(t) - nll(s_hat)), Z68 ** 2, delta=2e-3)

    def test_alpha_uncertainty_widens_the_interval(self):
        args = ["on-off", "--n-on", "40", "--n-off", "100", "--alpha", "0.2"]
        _, exact = run(*args)
        _, unc = run(*args, "--alpha-rel-unc", "0.2")
        w = lambda o: o["signal"]["interval"][1] - o["signal"]["interval"][0]
        self.assertGreater(w(unc), w(exact) * 1.02)
        self.assertLess(abs(unc["significance"]), abs(exact["significance"]))


class FakeRateOracles(unittest.TestCase):
    def test_matrix_inversion_and_likelihood_agree_inside_the_physical_region(self):
        r, f, nt, nl = 0.9, 0.2, 240, 260
        code, out = run("matrix-method", "--n-tight", str(nt), "--n-loose-not-tight", str(nl), "--real-eff",
                        f"{r},0.01", "--fake-eff", f"{f},0.02")
        self.assertEqual(code, 0, out)
        # direct solve of [N_T, N_L] = [[r, f], [1 - r, 1 - f]] [nu_r, nu_f]
        det = r * (1 - f) - f * (1 - r)
        nu_f = (r * nl - (1 - r) * nt) / det
        self.assertAlmostEqual(out["traditional"]["estimate"], f * nu_f, places=9)
        self.assertAlmostEqual(out["likelihood"]["estimate"], f * nu_f, delta=1e-4 * f * nu_f)
        self.assertAlmostEqual(out["estimate"], out["likelihood"]["estimate"])

    def test_fake_factor_estimate(self):
        code, out = run("fake-factor", "--n-anti", "120", "--fake-factor", "0.25", "--fake-factor-rel-unc", "0.1",
                        "--prompt", "20", "--prompt-rel-unc", "0.2")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["traditional"]["estimate"], 25.0, places=12)
        self.assertAlmostEqual(out["likelihood"]["estimate"], 25.0, delta=1e-4)
        lo, hi = out["likelihood"]["interval"]
        self.assertTrue(lo < 25 < hi)

    def test_nu_real_hat_is_the_maximum(self):
        nt, nl = 37, 55
        for t, r, f in ((5.0, 0.8, 0.3), (0.0, 0.95, 0.1), (30.0, 0.7, 0.4)):
            nu = BACKGROUND_TOOL.nu_real_hat(nt, nl, t, r, f)
            g = lambda v: (BACKGROUND_TOOL.pois(nt, r * v + t) + BACKGROUND_TOOL.pois(nl, (1 - r) * v + (1 - f) * t / f))
            grid = [max(0.0, nu + d) for d in (-1.0, -0.1, -0.01, 0.01, 0.1, 1.0)]
            for v in grid:
                self.assertLessEqual(g(nu), g(v) + 1e-12)


class KappaOracles(unittest.TestCase):
    def kappa_file(self, regions):
        td = tempfile.mkdtemp()
        p = Path(td) / "yields.json"
        p.write_text(json.dumps({"regions": regions}))
        return str(p)

    def test_counts(self):
        reg = {"A": 50, "B": 200, "C": 150, "D": 500}
        code, out = run("kappa", "--yields", self.kappa_file(reg), "--source", "mc")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["kappa"]["value"], 50 * 500 / (200 * 150), places=12)
        self.assertAlmostEqual(out["kappa"]["sigma_log"], math.sqrt(1 / 50 + 1 / 200 + 1 / 150 + 1 / 500), places=12)
        self.assertEqual(out["for_abcd"]["kappa_rel_unc"], out["kappa"]["sigma_log"])
        self.assertIn("does not show independence", out["statement"])

    @unittest.skipIf(stats is None, "SciPy is needed for the reference")
    def test_fisher_exact_equals_scipy(self):
        for cells in ((12, 5, 3, 9), (50, 200, 150, 500), (0, 4, 7, 2), (30, 30, 30, 30)):
            ref = stats.fisher_exact([[cells[0], cells[1]], [cells[2], cells[3]]]).pvalue
            self.assertAlmostEqual(BACKGROUND_TOOL.fisher_pvalue(*cells), ref, delta=1e-9)

    def test_weighted_yields_use_wald(self):
        reg = {x: {"sumw": w, "sumw2": w * 0.5} for x, w in zip("ABCD", (20.0, 80.0, 60.0, 200.0))}
        code, out = run("kappa", "--yields", self.kappa_file(reg), "--source", "validation")
        self.assertEqual(code, 0, out)
        sig = math.sqrt(sum(0.5 / w for w in (20.0, 80.0, 60.0, 200.0)))
        self.assertAlmostEqual(out["kappa"]["sigma_log"], sig, places=12)
        self.assertIn("Wald", out["kappa"]["test"]["method"])
        self.assertNotIn("counts", out)

    @unittest.skipIf(np is None, "NumPy and SciPy are needed for the cutflow route")
    def test_cutflow_route_equals_the_sel3_odds_ratio(self):
        cf = load_script("cutflow_factorization")
        asset = ROOT / "skills" / "hep-measurement" / "assets" / "cutflow.synthetic.json"
        doc, view, sample, sel, _ = cf.load(str(asset), None)
        steps = [s for s in sel.steps if s != sel.root and s in sel.flagged]
        x, y = steps[0], steps[1]
        code, out = run("kappa", "--cutflow", str(asset), "--pair", f"{x}:{y}", "--source", "mc")
        self.assertIn(code, (0, 1), out)
        base, cuts = sel.resolve(f"{x},{y}", None, None, 2)
        pred, w = sel.predicates(base, cuts)
        cw, cs, cn = cf.table_of(pred[0], pred[1], w)
        ref = cf.odds_ratio(cw, cs, cn if sel.unweighted else None, 0.6827)["sample"]
        if ref is None:
            self.assertIsNone(out["kappa"]["value"])
        else:
            self.assertAlmostEqual(out["kappa"]["value"], ref, delta=1e-12 * ref)


class TransferOracles(unittest.TestCase):
    def test_linear_sidebands_reproduce_a_linear_density(self):
        dens = lambda lo, hi: 3.0 * (hi - lo) + 0.5 * 2.0 * (hi * hi - lo * lo)  # integral of 3 + 2 x
        left, right, window = (0.0, 1.0), (2.5, 4.0), (1.0, 2.5)
        cl_, cr_, _ = BACKGROUND_TOOL.sidebands_linear(left, right, window, 0, 0)
        self.assertAlmostEqual(cl_ * dens(*left) + cr_ * dens(*right), dens(*window), places=10)

    def test_widths_and_mc_ratios(self):
        code, out = run("transfer", "--n-cr", "100", "--sr-width", "1", "--cr-width", "4", "--shape-rel-unc", "0.05")
        self.assertEqual(code, 0, out)
        bsr = out["background_SR"]
        self.assertAlmostEqual(bsr["estimate"], 25.0)
        self.assertAlmostEqual(bsr["sigma_stat"], 0.25 * 10)
        self.assertAlmostEqual(bsr["components_abs"]["shape_declared"], 25.0 * 0.05)
        code, out = run("transfer", "--n-cr", "100", "--mc-sr", "40,4", "--mc-cr", "160,16")
        self.assertEqual(code, 0, out)
        rel = math.sqrt(4 / 40 ** 2 + 16 / 160 ** 2)
        self.assertAlmostEqual(out["background_SR"]["components_abs"]["mc_statistics"], 25.0 * rel, places=12)

    @unittest.skipIf(stats is None, "SciPy is needed for the reference")
    def test_garwood_interval(self):
        self.assertIsNone(BACKGROUND_TOOL.garwood(BACKGROUND_TOOL.GARWOOD_MAX + 1, 0.6827))
        for n in (0, 1, 7, 40, BACKGROUND_TOOL.GARWOOD_MAX):
            lo, hi = BACKGROUND_TOOL.garwood(n, 0.6827)
            ref_lo = 0.0 if n == 0 else stats.chi2.ppf((1 - 0.6827) / 2, 2 * n) / 2
            ref_hi = stats.chi2.ppf(1 - (1 - 0.6827) / 2, 2 * n + 2) / 2
            self.assertAlmostEqual(lo, ref_lo, delta=1e-9 * max(1, ref_lo))
            self.assertAlmostEqual(hi, ref_hi, delta=1e-9 * ref_hi)


class NegativeBenchmarks(unittest.TestCase):
    def test_kappa_without_uncertainty_is_rejected(self):
        code, out = abcd("130,210,190,400", "30,0,0,0", "1", "0")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        self.assertIn("kappa-uncertainty", out["error"])

    def test_empty_control_region_is_refused(self):
        code, out = abcd("5,8,6,0", "3,0,0,0", appl=NO_CONTAMINATION)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertNotIn("mu", out)
        self.assertEqual(items(out)["control-regions-nonempty"]["result"], "fail")

    def test_negative_mu_is_reported_negative(self):
        code, out = abcd("70,210,190,400", appl=NO_CONTAMINATION)
        self.assertEqual(code, 0, out)
        self.assertLess(out["mu"]["estimate"], -0.5)
        self.assertEqual(items(out)["estimate-nonnegative"]["action"], "warned")

    def test_low_counts_warn_on_the_asymptotic_interval(self):
        code, out = abcd("6,8,5,9", "3,0,0,0", appl=NO_CONTAMINATION)
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["asymptotic-counts"]["action"], "warned")

    def test_missing_contamination_warns_without_a_declaration(self):
        code, out = abcd("130,210,190,400")
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["signal-contamination"]["action"], "warned")

    def test_zero_kappa_cell_fails(self):
        p = Path(tempfile.mkdtemp()) / "y.json"
        p.write_text(json.dumps({"regions": {"A": 0, "B": 20, "C": 30, "D": 40}}))
        code, out = run("kappa", "--yields", str(p), "--source", "mc")
        self.assertEqual((code, out["status"]), (1, "failed"))
        self.assertIsNone(out["kappa"]["value"])

    def test_low_power_test_of_kappa_warns(self):
        p = Path(tempfile.mkdtemp()) / "y.json"
        p.write_text(json.dumps({"regions": {"A": 6, "B": 10, "C": 9, "D": 16}}))
        code, out = run("kappa", "--yields", str(p), "--source", "mc")
        self.assertEqual(code, 0, out)
        self.assertFalse(out["kappa"]["test"]["rejects"])
        self.assertEqual(items(out)["independence-test-power"]["action"], "warned")
        self.assertGreater(out["kappa"]["detectable_deviation"], 1.25)

    def test_matrix_method_refusals_and_warnings(self):
        code, out = run("matrix-method", "--n-tight", "10", "--n-loose-not-tight", "20", "--real-eff", "0.3,0.01",
                        "--fake-eff", "0.4,0.01")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        # close efficiencies and a negative inversion: warned, reported negative, likelihood at its bound 0
        code, out = run("matrix-method", "--n-tight", "70", "--n-loose-not-tight", "40", "--real-eff", "0.6,0.02",
                        "--fake-eff", "0.55,0.02")
        self.assertEqual(code, 0, out)
        it = items(out)
        self.assertEqual(it["efficiency-separation"]["action"], "warned")
        self.assertLess(out["traditional"]["estimate"], 0)
        self.assertEqual(it["estimate-nonnegative"]["action"], "warned")
        self.assertGreaterEqual(out["likelihood"]["estimate"], 0.0)
        self.assertLess(out["likelihood"]["estimate"], 1e-3)
        self.assertTrue(out["likelihood"]["estimate_at_lower_bound"])
        self.assertTrue(out["likelihood"]["lower"].get("at_bound"))

    def test_fake_factor_refusal_and_negative_traditional(self):
        code, out = run("fake-factor", "--n-anti", "50", "--fake-factor", "0.3", "--fake-factor-rel-unc", "0")
        self.assertEqual((code, out["status"]), (2, "rejected"))
        code, out = run("fake-factor", "--n-anti", "15", "--fake-counts", "40,160", "--prompt", "25",
                        "--prompt-rel-unc", "0.1")
        self.assertEqual(code, 0, out)
        self.assertLess(out["traditional"]["estimate"], 0)
        self.assertGreaterEqual(out["likelihood"]["estimate"], 0.0)

    def test_low_counts_route_the_subtraction_to_on_off(self):
        code, out = run("transfer", "--n-cr", "8", "--alpha", "0.5", "--alpha-rel-unc", "0.1", "--n-sr", "9")
        self.assertEqual(code, 0, out)
        it = items(out)
        self.assertEqual(it["gaussian-counts"]["action"], "method-switched")
        self.assertEqual(it["gaussian-counts"]["method_switched_to"], "on-off")
        self.assertIn("on_off", out)
        self.assertAlmostEqual(out["on_off"]["signal"]["estimate"], 9 - 4.0, delta=1e-4)
        code, out = run("transfer", "--n-cr", "80", "--alpha", "0.5", "--alpha-rel-unc", "0.1", "--n-sr", "50")
        self.assertNotIn("on_off", out)
        self.assertEqual(items(out)["gaussian-counts"]["result"], "pass")

    def test_malformed_inputs_are_rejected(self):
        bad = [["abcd", "--counts", "1,2,3", "--signal", "1,0,0,0", "--kappa", "1", "--kappa-rel-unc", "0.1",
                "--kappa-source", "mc"],
               ["abcd", "--counts", "10,20,30,40", "--signal", "0,0,0,0", "--kappa", "1", "--kappa-rel-unc", "0.1",
                "--kappa-source", "mc"],
               ["abcd", "--counts", "10,20,30,40", "--signal", "1,0,0,0", "--kappa", "1", "--kappa-rel-unc", "0.1",
                "--kappa-source", "signal-region"],
               ["on-off", "--n-on", "-1", "--n-off", "3", "--alpha", "1"],
               ["on-off", "--n-on", "1", "--n-off", "3", "--alpha", "0"],
               ["on-off", "--n-on", "1", "--n-off", "3", "--alpha", "1", "--cl", "1.5"],
               ["transfer", "--n-cr", "5"],
               ["transfer", "--n-cr", "5", "--alpha", "1", "--sr-width", "1", "--cr-width", "2"],
               ["kappa", "--source", "mc"],
               ["matrix-method", "--n-tight", "5", "--n-loose-not-tight", "5", "--real-counts", "5/5",
                "--fake-counts", "1/5"]]
        for argv in bad:
            with self.subTest(argv=argv):
                code, out = run(*argv)
                self.assertEqual((code, out["status"]), (2, "rejected"))


class Ledger(unittest.TestCase):
    def test_threshold_override_is_recorded(self):
        appl = {"overrides": [{"condition": "asymptotic-counts", "value": 5, "justification": "synthetic test"}],
                **NO_CONTAMINATION}
        code, out = abcd("6,8,5,9", "3,0,0,0", appl=appl)
        it = items(out)["asymptotic-counts"]
        self.assertEqual(it["result"], "pass")
        self.assertEqual(it["override"]["value"], 5)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        code, out = abcd("130,210,190,400")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="profile-likelihood-wilks", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-7 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod7-ledger",
                            objective="MOD-7", created="2026-12-12")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["signal-contamination"]["action"], "warned")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "data_driven_background.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
            self.assertTrue(o["applicability"]["conditions"])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


def independent_profile(nll, starts, t):
    """min over the nuisances of nll(t, x) by Nelder-Mead from several starts (SciPy), independent of Profile."""
    from scipy.optimize import minimize
    best = math.inf
    for x0 in starts:
        r = minimize(lambda x: nll(t, list(x)), x0, method="Nelder-Mead",
                     options={"xatol": 1e-10, "fatol": 1e-12, "maxiter": 40000, "maxfev": 40000})
        best = min(best, r.fun)
    return best


class ReviewR1Regressions(unittest.TestCase):
    """Cases of the step-8 review r1 (B1: wrong ok endpoints from a stalled root search; B2: failed runs at routine
    low counts; C1, C3)."""

    def test_on_off_endpoint_with_empty_off_region(self):
        code, out = run("on-off", "--n-on", "1", "--n-off", "0", "--alpha", "2")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertAlmostEqual(out["signal"]["interval"][0], -0.189, delta=2e-3)  # closed form; r1 found -0.594
        nll, start = BACKGROUND_TOOL.on_off_profile(1, 0, 2.0, 0.0)
        f0 = nll(out["signal"]["estimate"], [])
        for t in out["signal"]["interval"]:
            self.assertAlmostEqual(2 * (nll(t, []) - f0), Z68 ** 2, delta=1e-3)

    @unittest.skipIf(stats is None, "SciPy is needed for the independent profile")
    def test_abcd_upper_endpoint_against_an_independent_profile(self):
        code, out = abcd("30,6,25,10", "10,1,1,0.2", "1.1", "0.15")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertAlmostEqual(out["mu"]["interval"][1], 3.0736, delta=2e-3)  # r1: 3.0176 with status ok
        counts = {"A": 30, "B": 6, "C": 25, "D": 10}
        sig = {"A": 10.0, "B": 1.0, "C": 1.0, "D": 0.2}
        nll, start, _ = BACKGROUND_TOOL.abcd_unblinded(counts, sig, 1.1, 0.15)
        f0 = independent_profile(nll, [start(out["mu"]["estimate"])], out["mu"]["estimate"])
        for t in out["mu"]["interval"]:
            q = 2 * (independent_profile(nll, [start(t), start(out["mu"]["estimate"])], t) - f0)
            self.assertAlmostEqual(q, Z68 ** 2, delta=5e-3)

    @unittest.skipIf(stats is None, "SciPy is needed for the independent profile")
    def test_matrix_method_endpoints_against_an_independent_profile(self):
        cases = [("0", "200", ["--real-eff", "0.9,0.03", "--fake-eff", "0.2,0.03"]),
                 ("3", "200", ["--real-eff", "0.9,0.03", "--fake-counts", "30/100"]),
                 ("20", "200", ["--real-eff", "0.9,0.03", "--fake-eff", "0.5,0.05"]),
                 ("400", "5", ["--real-eff", "0.7,0.05", "--fake-counts", "30/100"])]
        for nt, nl, eff in cases:
            with self.subTest(nt=nt, nl=nl, eff=eff):
                code, out = run("matrix-method", "--n-tight", nt, "--n-loose-not-tight", nl, *eff)
                self.assertEqual((code, out["status"]), (0, "ok"), out)
                lik = out["likelihood"]
                r, sr, rc = BACKGROUND_TOOL._eff_input(eff[1] if eff[0] == "--real-eff" else None, None, "real")
                f_val = eff[3] if eff[2] == "--fake-eff" else None
                f_cnt = eff[3] if eff[2] == "--fake-counts" else None
                f, sf, fc = BACKGROUND_TOOL._eff_input(f_val, f_cnt, "fake")
                nll = BACKGROUND_TOOL.matrix_profile(int(nt), int(nl), BACKGROUND_TOOL._eff_nll(r, sr, rc),
                                                     BACKGROUND_TOOL._eff_nll(f, sf, fc))

                def starts(t):
                    f0 = min(f, t / (t + float(nl))) if t > 0 else f
                    return [[BACKGROUND_TOOL._logit(r), BACKGROUND_TOOL._logit(max(f0, 1e-9))],
                            [BACKGROUND_TOOL._logit(r), BACKGROUND_TOOL._logit(f)]]
                est = lik["estimate"]
                fmin = independent_profile(nll, starts(max(est, 1e-9)), max(est, 1e-9))
                for side, t in zip(("lower", "upper"), lik["interval"]):
                    end = lik[side]
                    if end.get("at_bound"):
                        q = 2 * (independent_profile(nll, starts(1e-6), 1e-6) - fmin)
                        self.assertLess(q, Z68 ** 2)  # the profile stays below z^2 down to the bound 0
                    else:
                        q = 2 * (independent_profile(nll, starts(t), t) - fmin)
                        self.assertAlmostEqual(q, Z68 ** 2, delta=5e-3)

    def test_routine_low_counts_are_ok(self):
        for counts in ("1,20,20,40", "3,20,20,40", "2,3,4,5"):
            with self.subTest(counts=counts):
                code, out = abcd(counts, "5,0,0,0", appl=NO_CONTAMINATION)
                self.assertEqual((code, out["status"]), (0, "ok"), out)
                lo, hi = out["mu"]["interval"]
                self.assertTrue(lo < out["mu"]["estimate"] < hi)
        for n_off in ("1", "5", "30"):
            with self.subTest(n_off=n_off):
                code, out = run("on-off", "--n-on", "0", "--n-off", n_off, "--alpha", "0.5")
                self.assertEqual((code, out["status"]), (0, "ok"), out)
                self.assertAlmostEqual(out["signal"]["estimate"], -0.5 * int(n_off), delta=1e-6)
        code, out = run("transfer", "--n-cr", "5", "--alpha", "0.2", "--alpha-rel-unc", "0.1", "--n-sr", "0")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual(items(out)["gaussian-counts"]["action"], "method-switched")

    def test_empty_signal_region_is_a_valid_boundary_minimum(self):
        code, out = abcd("0,20,20,40", "5,0,0,0", appl=NO_CONTAMINATION)
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertAlmostEqual(out["mu"]["estimate"], -2.0, delta=1e-4)  # lambda_A = 0 at the saturated b_A = 10
        self.assertEqual(items(out)["boundary-minimum"]["result"], "pass")

    def test_zero_control_count_routes_like_on_off(self):
        code, tr = run("transfer", "--n-cr", "0", "--alpha", "0.5", "--alpha-rel-unc", "0.1", "--n-sr", "3")
        self.assertEqual((code, tr["status"]), (0, "ok"), tr)
        _, oo = run("on-off", "--n-on", "3", "--n-off", "0", "--alpha", "0.5", "--alpha-rel-unc", "0.1")
        self.assertEqual(tr["on_off"]["signal"]["interval"], oo["signal"]["interval"])

    def test_negative_sideband_extrapolation_is_refused(self):
        code, out = run("transfer", "--sidebands", "0,1,1,2", "--signal-window", "4,5", "--n-left", "8",
                        "--n-right", "2", "--n-sr", "3")
        self.assertEqual((code, out["status"]), (1, "refused"), out)
        self.assertEqual(items(out)["routable-transfer"]["result"], "fail")

    def test_zero_sumw2_with_nonzero_sumw_is_rejected(self):
        p = Path(tempfile.mkdtemp()) / "y.json"
        p.write_text(json.dumps({"regions": {x: {"sumw": 10.0, "sumw2": 0.0} for x in "ABCD"}}))
        code, out = run("kappa", "--yields", str(p), "--source", "mc")
        self.assertEqual((code, out["status"]), (2, "rejected"))


class ReviewR2Regressions(unittest.TestCase):
    """Cases of the step-8 review r2: B1-r2 (matrix-method small-t basin gave a wrong ok), B2-r2 (on-off n_on = 0 with
    an uncertain alpha failed), C1 (on-off boundary-minimum), C2 (transfer low-count outputs)."""

    @unittest.skipIf(stats is None, "SciPy is needed for the independent profile")
    def test_matrix_method_small_tight_counts(self):
        from scipy.optimize import minimize
        for nt in ("0", "1", "2"):
            with self.subTest(n_tight=nt):
                code, out = run("matrix-method", "--n-tight", nt, "--n-loose-not-tight", "30", "--real-eff",
                                "0.6,0.05", "--fake-eff", "0.45,0.05")
                self.assertEqual((code, out["status"]), (0, "ok"), out)
                lik = out["likelihood"]
                self.assertGreater(lik["estimate"], 5.0)  # r2: 0 with interval [0, 22.9]
                nll = BACKGROUND_TOOL.matrix_profile(int(nt), 30, BACKGROUND_TOOL._eff_nll(0.6, 0.05, None),
                                                     BACKGROUND_TOOL._eff_nll(0.45, 0.05, None))

                def ind(t):
                    best = math.inf
                    for r0 in (0.3, 0.46, 0.6, 0.8):
                        for f0 in (0.05, 0.2, 0.3, 0.45):
                            if f0 < r0:
                                x = minimize(lambda x: nll(t, list(x)), [BACKGROUND_TOOL._logit(r0),
                                             BACKGROUND_TOOL._logit(f0)], method="Nelder-Mead",
                                             options={"xatol": 1e-10, "fatol": 1e-12, "maxiter": 20000})
                                best = min(best, x.fun)
                    return best
                fmin = ind(lik["estimate"])
                for t in [lik["interval"][0] + k * (lik["interval"][1] - lik["interval"][0]) / 8 for k in range(9)]:
                    self.assertGreaterEqual(ind(t), fmin - 1e-4)  # no point below the reported minimum
                for t in lik["interval"]:
                    self.assertAlmostEqual(2 * (ind(t) - fmin), Z68 ** 2, delta=5e-3)
                self.assertIsNone(lik.get("grid_check", {}).get("below_minimum_at"))

    def test_on_off_empty_on_region_with_uncertain_alpha(self):
        failed = 0
        for n_off in range(0, 31, 3):
            for alpha in (0.07, 0.1, 0.13):
                code, out = run("on-off", "--n-on", "0", "--n-off", str(n_off), "--alpha", str(alpha),
                                "--alpha-rel-unc", "0.1")
                failed += out["status"] != "ok"
                if n_off > 0 and out["status"] == "ok":
                    self.assertEqual(items(out)["boundary-minimum"]["result"], "pass")
        self.assertEqual(failed, 0)

    def test_transfer_low_control_counts_warn(self):
        code, out = run("transfer", "--n-cr", "0", "--alpha", "0.5", "--shape-rel-unc", "0.1")
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["control-counts"]["action"], "warned")
        self.assertIsNotNone(out["background_SR"]["stat_interval_exact"])

    def test_routed_extrapolation_warns_and_widens(self):
        code, out = run("transfer", "--sidebands", "0,1,1,2", "--signal-window", "4,5", "--n-left", "4",
                        "--n-right", "4", "--n-sr", "3")
        self.assertEqual((code, out["status"]), (0, "ok"), out)
        self.assertEqual(items(out)["sideband-extrapolation"]["action"], "warned")
        self.assertTrue(any(w.startswith("sideband-extrapolation") for w in out["warnings"]))
        self.assertFalse(out["signal_gaussian"]["valid"])
        lo, hi = out["on_off"]["signal"]["interval"]
        self.assertGreater(hi - lo, 2 * out["background_SR"]["sigma"])  # not narrower than the linear error (r2)

    def test_refused_route_records_no_switch(self):
        code, out = run("transfer", "--sidebands", "0,1,1,2", "--signal-window", "4,5", "--n-left", "8",
                        "--n-right", "4", "--n-sr", "3")
        self.assertEqual((code, out["status"]), (1, "refused"))
        g = items(out)["gaussian-counts"]
        self.assertEqual(g["action"], "none")
        self.assertNotIn("method_switched_to", g)


class Metamorphic(unittest.TestCase):
    """Relabelling the two ABCD axes (B <-> C with their signal yields) leaves every result unchanged; kappa is the
    same under the swap of the axes, and inverts under the swap of pass and fail of one axis (A <-> B, C <-> D)."""

    def test_axis_swap_leaves_abcd_unchanged(self):
        rng = random.Random(202653901)
        for _ in range(3):
            nb, nc, nd = (rng.randint(80, 400) for _ in range(3))
            na = rng.randint(60, 200)
            sb, sc = rng.uniform(0, 8), rng.uniform(0, 8)
            _, one = abcd(f"{na},{nb},{nc},{nd}", f"25,{sb},{sc},1")
            _, two = abcd(f"{na},{nc},{nb},{nd}", f"25,{sc},{sb},1")
            self.assertAlmostEqual(one["mu"]["estimate"], two["mu"]["estimate"], delta=1e-5)
            for k in (0, 1):
                self.assertAlmostEqual(one["mu"]["interval"][k], two["mu"]["interval"][k], delta=1e-4)

    def test_kappa_under_relabelling(self):
        cells = {"A": 40, "B": 90, "C": 70, "D": 300}
        w = {x: float(v) for x, v in cells.items()}
        k = BACKGROUND_TOOL.kappa_from_cells(w, w, cells, 0.6827, 0.05)
        swap = {"A": 40, "B": 70, "C": 90, "D": 300}
        ks = BACKGROUND_TOOL.kappa_from_cells({x: float(v) for x, v in swap.items()}, {x: float(v) for x, v in swap.items()},
                                  swap, 0.6827, 0.05)
        flip = {"A": 90, "B": 40, "C": 300, "D": 70}
        kf = BACKGROUND_TOOL.kappa_from_cells({x: float(v) for x, v in flip.items()}, {x: float(v) for x, v in flip.items()},
                                  flip, 0.6827, 0.05)
        self.assertAlmostEqual(k["value"], ks["value"], places=12)
        self.assertAlmostEqual(k["value"] * kf["value"], 1.0, places=12)
        self.assertAlmostEqual(k["test"]["p_value"], kf["test"]["p_value"], places=12)


if __name__ == "__main__":
    unittest.main()
