"""hep-statistics DOM-11: the PDF and EFT tools on the general engines. SYNTHETIC.

pdf_reweighting.py, hessian_profiling.py and eft_scan.py keep their methods; DOM-11 adds the applicability declarations
and the assumption ledger (contracts/tool_contracts/{pdf_reweighting,hessian_profiling,eft_scan}.json), the model-spec/1
adapters hessian-profiling (in the script) and eft-quadratic (core/stats/eft_quadratic.py, the quadratic form that
syst_templates.py morph --method quadratic prints and hep-theory's eft_truncation.py inputs convert to). Tolerances,
fixed before comparing:
- outputs unchanged: every case of dom11_cases.py equals its fork-point output (dom11_golden.json) key by key, numbers
  within a relative 1e-9 (tests/_outputs.py numeric_differences; the fork and head runs on the package host were
  bit-identical, the slack covers other NumPy/BLAS builds), apart from the new assumption_ledger and, where a newly
  declared warn condition fires, a new warnings list whose entries each name that condition;
- model-spec agreement (spec 4 R1): |Delta NLL_adapter - Delta NLL_tool| <= 1e-8 + 1e-12 M, M the adapter's magnitude;
- the profile interval of core/stats/intervals.py on the eft-quadratic model equals the closed-form root within 1e-6
  and eft_scan.py's grid interval within one grid step;
- coverage (fast tier, no study claim): under the unconditional-prior ensemble of a linear Gaussian Hessian set with
  Delta chi^2 = 1 the profiled +-1 and +-1.96 uncertainty intervals of an observable cover the true value at 0.6827
  and 0.95 within delta = min(0.03, 0.3 (1 - C)) (spec 7.1; 3000 toys: N >= z^2 C (1 - C) / delta^2 with
  z = z_{1 - 0.05/4} = 2.24 for the m = 2 levels on both sides, binomial error <= 0.0085), seed 20261216.
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

from core.stats import applicability as ap  # noqa: E402
from core.stats import eft_quadratic as eq  # noqa: E402
from core.stats import model_adapters  # noqa: E402,F401
from core.stats import model_spec as ms  # noqa: E402
from tests._outputs import numeric_differences  # noqa: E402

import dom11_cases as dc  # noqa: E402
import eft_scan as es  # noqa: E402
import hessian_profiling as hp  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
# the warn conditions DOM-11 declared that fire on the fixed cases (the only new "warnings" entries allowed)
NEW_WARNINGS = {"eft-1d-coarse": ["wilks-regular-allowed-set"], "eft-1d-domain": ["allowed-set-inside-grid"],
                "eft-1d-edge": ["allowed-set-inside-grid"], "eft-2d": ["wilks-regular-allowed-set"],
                "eft-2d-edge": ["allowed-set-inside-grid", "wilks-regular-allowed-set"],
                "hp-non-linear": ["linearity"]}


def cli(script, *argv):
    proc = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, argv)], capture_output=True, text=True,
                          timeout=300)
    return proc.returncode, json.loads(proc.stdout)


def put(td, name, doc):
    p = Path(td) / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def items(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


def r1_tolerance(m_a, m_b):
    return 1e-8 + 1e-12 * max(m_a, m_b)


class OutputsUnchanged(unittest.TestCase):
    """DOM-11 acceptance: outputs identical to those before the change, apart from the new ledger fields."""

    @classmethod
    def setUpClass(cls):
        cls.golden = json.loads(dc.GOLDEN.read_text(encoding="utf-8"))
        cls.now = dc.run_all()

    def test_same_cases(self):
        self.assertEqual(sorted(self.now), sorted(self.golden))

    def test_every_case_is_unchanged_apart_from_the_ledger(self):
        for case_id, before in self.golden.items():
            with self.subTest(case=case_id):
                after = self.now[case_id]
                self.assertEqual(after["exit"], before["exit"])
                fresh = dict(after["stdout"])
                for key in dc.NEW_FIELDS:
                    if key not in before["stdout"]:
                        fresh.pop(key, None)
                if "warnings" in fresh and "warnings" not in before["stdout"]:
                    added = fresh.pop("warnings")
                    self.assertEqual([w.split(":", 1)[0] for w in added], NEW_WARNINGS.get(case_id), added)
                else:
                    self.assertNotIn(case_id, NEW_WARNINGS)
                self.assertEqual(numeric_differences(fresh, before["stdout"], rel=1e-9), [])

    def test_successful_and_refused_runs_carry_a_ledger(self):
        for case_id, res in self.now.items():
            with self.subTest(case=case_id):
                status = res["stdout"]["status"]
                if status == "ok" or (status == "refused" and case_id != "rw-refused-hessian-set"):
                    self.assertTrue(res["stdout"].get("assumption_ledger"), res["stdout"])
                else:   # rejected input (exit 2) and the undeclared Hessian-set refusal of pdf_reweighting.py
                    self.assertNotIn("assumption_ledger", res["stdout"])


class Declarations(unittest.TestCase):
    def test_declarations_equal_the_contracts_and_the_contracts_pass(self):
        from contracts.tool_contract import check
        for stem, op in (("hessian_profiling", "profile"), ("eft_scan", "scan"), ("pdf_reweighting", "reweight")):
            with self.subTest(tool=stem):
                contract = json.loads((ROOT / "contracts" / "tool_contracts" / f"{stem}.json").read_text())
                entry = f"skills/hep-statistics/scripts/{stem}.py"
                self.assertEqual(contract["operations"][0]["applicability"], ap.load(entry, op))
                res = check(contract)
                self.assertEqual(res["status"], "pass", res["findings"])

    def test_missing_declaration_is_incomplete(self):
        import contextlib
        import io
        key = str(ap.TABLE)
        saved = ap._table_cache.get(key)
        with tempfile.TemporaryDirectory() as td:
            hin = put(td, "h.json", dc._hessian())
            ein = put(td, "e.json", dc.M1)
            ap._table_cache[key] = {"entries": {}}
            try:
                for main, argv in ((hp.main, [str(hin)]), (es.main, ["scan", "--input", str(ein)])):
                    buf = io.StringIO()
                    with contextlib.redirect_stdout(buf):
                        code = main(argv)
                    self.assertEqual((code, json.loads(buf.getvalue())["status"]), (3, "incomplete"))
            finally:
                if saved is None:
                    ap._table_cache.pop(key, None)
                else:
                    ap._table_cache[key] = saved


class HessianLedger(unittest.TestCase):
    def test_linearity_warns_and_its_threshold_is_overridable(self):
        with tempfile.TemporaryDirectory() as td:
            p = put(td, "nl.json", dc._hessian(curvature=0.5))
            code, out = cli("hessian_profiling.py", p)
            self.assertEqual((code, out["status"]), (0, "ok"))
            it = items(out)["linearity"]
            self.assertEqual((it["result"], it["action"]), ("fail", "warned"))
            self.assertAlmostEqual(it["evidence"]["value"], 0.5, places=9)
            self.assertTrue(out["warnings"][0].startswith("linearity:"))
            opts = put(td, "o.json", {"overrides": [{"condition": "linearity", "value": 0.6,
                                                     "justification": "SYNTHETIC: a looser declared threshold"}]})
            code, out = cli("hessian_profiling.py", p, "--applicability", opts)
            it = items(out)["linearity"]
            self.assertEqual((code, it["result"], it["action"]), (0, "pass", "none"))
            self.assertEqual(it["override"]["value"], 0.6)
            self.assertNotIn("warnings", out)
            bad = put(td, "b.json", {"overrides": [{"condition": "hessian-set", "value": 1,
                                                    "justification": "not allowed"}]})
            code, out = cli("hessian_profiling.py", p, "--applicability", bad)
            self.assertEqual((code, out["status"]), (2, "rejected"))

    def test_rounding_level_asymmetry_does_not_fire(self):
        doc = dc._hessian()
        mem = np.array(doc["members"])
        one_up = np.nextafter(mem[0, 0], np.inf)
        mem[1::2, 0] = np.nextafter(one_up, np.inf)       # S_k+ two ulps above S_0, S_k- one ulp above
        mem[2::2, 0] = one_up
        doc["members"] = mem.tolist()   # point 0 insensitive: |D| and the asymmetry are both at the rounding level
        out = hp.profile(doc)
        self.assertGreater(out["linearity_max_relative_asymmetry"], 0.1)   # the reported heuristic is unchanged
        self.assertLessEqual(hp.linearity_check_value(doc), 1e-6)          # the check ignores rounding-level terms

    def test_refusal_ledger_names_the_condition(self):
        with tempfile.TemporaryDirectory() as td:
            doc = dc._hessian()
            code, out = cli("hessian_profiling.py", put(td, "r.json", dict(doc, error_type="replicas")))
            self.assertEqual((code, out["status"]), (1, "refused"))
            self.assertEqual([(i["name"], i["result"]) for i in out["assumption_ledger"]], [("hessian-set", "fail")])
            self.assertIn("pdf_reweighting.py", out["assumption_ledger"][0]["note"])

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        with tempfile.TemporaryDirectory() as td:
            code, out = cli("hessian_profiling.py", put(td, "nl.json", dc._hessian(curvature=0.5)))
        spec = __import__("importlib.util").util.spec_from_file_location("dom11_result_artifact",
                                                                          SCRIPTS / "result_artifact.py")
        ra = __import__("importlib.util").util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-11 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["w1"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="dom11-ledger",
                            objective="DOM-11", created="2026-12-16")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["linearity"]["action"], "warned")


class EftLedger(unittest.TestCase):
    def test_warn_conditions(self):
        with tempfile.TemporaryDirectory() as td:
            code, out = cli("eft_scan.py", "scan", "--input", put(td, "m.json", dc.M1))
            self.assertEqual((code, out["status"]), (0, "ok"))
            it = items(out)
            self.assertEqual((it["wilks-regular-allowed-set"]["result"], it["wilks-regular-allowed-set"]["action"]),
                             ("fail", "warned"))
            self.assertEqual(it["wilks-regular-allowed-set"]["evidence"], {"pieces": 2, "toy_belt": False})
            self.assertEqual(it["allowed-set-inside-grid"]["result"], "pass")
            code, out = cli("eft_scan.py", "scan", "--input", put(td, "m.json", dc.M1), "--toys", "20")
            self.assertEqual(items(out)["wilks-regular-allowed-set"]["result"], "pass")   # the toy belt is the reference
            self.assertNotIn("warnings", out)

    def test_rejections_carry_no_ledger_and_a_bad_override_is_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            dom = {"b": [1.0], "n": [3], "I": [[-1.0]], "Q": [[[0.0]]], "grid": [[2.0, 3.0, 5]]}
            code, out = cli("eft_scan.py", "scan", "--input", put(td, "d.json", dom))
            self.assertEqual((code, out["status"]), (2, "rejected"))
            self.assertNotIn("assumption_ledger", out)
            bad = put(td, "o.json", {"overrides": [{"condition": "poisson-domain", "holds": True,
                                                    "justification": "not allowed"}]})
            code, out = cli("eft_scan.py", "scan", "--input", put(td, "m.json", dc.M1), "--applicability", bad)
            self.assertEqual((code, out["status"]), (2, "rejected"))


class EftQuadraticForm(unittest.TestCase):
    def test_adapter_nll_equals_the_tool_nll(self):
        """R1 agreement: the pure-Python adapter against eft_scan.py's NumPy NLL, 1D and 2D."""
        for model in (dc.M1, dc.M2):
            k, _ = eq.validate(model)
            doc = eq.model_spec_document(model)
            m = ms.from_document(doc, dataset={"observed": model["n"]})
            axes = [np.linspace(lo, hi, int(p)) for lo, hi, p in model["grid"]]
            pts = np.stack(np.meshgrid(*axes, indexing="ij"), axis=-1).reshape(-1, k)
            tool = es.nll(model, pts)
            ref = int(np.argmin(np.where(np.isfinite(tool), tool, np.inf)))
            for j in range(0, len(pts), 7):
                a = m.nll(pts[j].tolist())
                if not math.isfinite(tool[j]):
                    self.assertEqual(a, math.inf)
                    continue
                d_new = a - m.nll(pts[ref].tolist())
                d_old = float(tool[j] - tool[ref])
                tol = r1_tolerance(m.magnitude(pts[j].tolist()), m.magnitude(pts[ref].tolist()))
                self.assertLessEqual(abs(d_new - d_old), tol)

    def test_domain_rule_matches_eft_scan(self):
        model = {"b": [1.0, 5.0], "n": [0, 5], "I": [[-1.0, 0.0]], "Q": [[[0.0, 0.0]]]}
        self.assertEqual(eq.nll(model, [1.0], model["n"]), math.inf)   # nu_1 = 0 in an empty bin: outside
        self.assertEqual(float(es.nll(model, np.array([1.0]))), math.inf)
        self.assertTrue(math.isfinite(eq.nll(model, [0.5], model["n"])))

    def test_morphing_output_is_the_form(self):
        st = __import__("syst_templates")
        pts = [{"value": v, "counts": [10 - 6 * v + v * v + 0.0, 4.0 + v], "errors": [0.1, 0.1]}
               for v in (-1.0, 0.0, 2.0)]
        coef = st.quadratic_basis(pts)
        form = st._eft_input(coef, 1)
        self.assertEqual(form, eq.from_morphing_basis(coef, 1))
        self.assertEqual(eq.validate(form), (1, 2))
        for p in pts:
            for got, want in zip(eq.expected(form, [p["value"]]), p["counts"]):
                self.assertAlmostEqual(got, want, places=10)
        two = [{"value": [a, b], "counts": [5 + a + 2 * b + 0.5 * a * a + 0.3 * a * b + 0.2 * b * b]}
               for a, b in ((0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (1, 1))]
        f2 = eq.from_morphing_basis(st.quadratic_basis([dict(t, errors=[0.1]) for t in two]), 2)
        self.assertAlmostEqual(f2["Q"][0][1][0], 0.15, places=10)   # the c1 c2 term split over Q_12 and Q_21
        self.assertAlmostEqual(eq.expected(f2, [2.0, -1.0])[0], 5 + 2 - 2 + 2 - 0.6 + 0.2, places=10)

    def test_truncation_inputs_convert_with_the_cross_term_once(self):
        bins = []
        for x_sm, a1, b12 in ((10.0, 1.5, 0.2), (4.0, -0.7, 0.05)):
            bins.append({"basis": "SYNTHETIC", "normalization": "C_i / Lambda^2", "input_scheme": "SYNTHETIC",
                         "lambda_tev": 2.0, "operators": ["a", "b"], "x_sm": x_sm, "linear": {"a": a1, "b": -0.5},
                         "quadratic": {"a*a": 0.3, "a*b": b12, "b*b": 0.1}, "points": [{"a": 0.5, "b": 1.0}],
                         "cross_term_convention": "B_ab multiplies C_a C_b once"})
        form = eq.from_truncation_bins(bins, ["a", "b"])
        with tempfile.TemporaryDirectory() as td:
            for j, doc in enumerate(bins):
                code, out = cli(ROOT / "skills" / "hep-theory" / "scripts" / "eft_truncation.py", put(td, f"t{j}.json", doc))
                self.assertEqual(code, 0, out)
                want = out["points"][0]["x_linear_plus_quadratic"]
                self.assertAlmostEqual(eq.expected(form, [0.5, 1.0])[j], want, places=12)
        with self.assertRaises(ValueError):
            eq.from_truncation_bins([dict(bins[0], quadratic={"a*b": 0.1, "b*a": 0.1})], ["a", "b"])

    def test_truncation_conversion_refuses_what_eft_truncation_refuses(self):
        """Each input eft_truncation.py refuses (non-zero exit) is refused by from_truncation_bins, and the valid base input
        is accepted by both (review note 7: an off-diagonal term without cross_term_convention was accepted)."""
        base = {"basis": "SYNTHETIC", "normalization": "C_i / Lambda^2", "input_scheme": "SYNTHETIC",
                "lambda_tev": 2.0, "operators": ["a", "b"], "x_sm": 10.0, "linear": {"a": 1.5},
                "quadratic": {"a*a": 0.3, "a*b": 0.2}, "cross_term_convention": "B_ab multiplies C_a C_b once"}
        drop = lambda key: {k: v for k, v in base.items() if k != key}   # noqa: E731
        bad = {"no convention": drop("cross_term_convention"), "no basis": drop("basis"),
               "no linear": drop("linear"), "empty scheme": dict(base, input_scheme=" "),
               "operator twice": dict(base, operators=["a", "a"]), "star in name": dict(base, operators=["a*b", "b"]),
               "lambda zero": dict(base, lambda_tev=0.0), "x_sm text": dict(base, x_sm="1"),
               "unknown linear": dict(base, linear={"z": 1.0}), "unknown pair": dict(base, quadratic={"a*z": 1.0}),
               "bad key": dict(base, quadratic={"a*b*a": 1.0}), "pair twice": dict(base, quadratic={"a*b": 1, "b*a": 1}),
               "nan term": dict(base, quadratic={"a*a": float("nan")}),
               "negative fraction": dict(base, quadratic_flag_fraction=-0.1), "points object": dict(base, points={})}
        script = ROOT / "skills" / "hep-theory" / "scripts" / "eft_truncation.py"
        with tempfile.TemporaryDirectory() as td:
            code, out = cli(script, put(td, "ok.json", base))
            self.assertEqual(code, 0, out)
            eq.from_truncation_bins([base], ["a", "b"])
            for label, doc in bad.items():
                with self.subTest(label):
                    (Path(td) / "bad.json").write_text(json.dumps(doc, allow_nan=True))
                    proc = subprocess.run([sys.executable, str(script), str(Path(td) / "bad.json")],
                                          capture_output=True, text=True, timeout=300)
                    self.assertNotEqual(proc.returncode, 0, proc.stdout)   # eft_truncation.py: 1 or 2
                    with self.assertRaises(ValueError):
                        eq.from_truncation_bins([doc], ["a", "b"])

    def test_generator_refuses_counts_outside_the_domain(self):
        """Review note 14: no toy is drawn where an expected count is <= 0 (no clipping to zero)."""
        from core.stats.toy_ensemble import EnsembleError
        form = {"b": [1.0, 5.0], "I": [[-1.0, 1.0]], "Q": [[[0.0, 0.0]]]}   # nu_0 = 1 - c
        m = ms.from_document(eq.model_spec_document(form), dataset={"observed": [1, 5]})
        for c in (1.0, 2.0):                                                 # nu_0 = 0 and -1
            with self.subTest(c=c), self.assertRaises(EnsembleError):
                m.toy_generator("plug-in", [c])
        m.toy_generator("plug-in", [0.5])                                    # inside the domain

    def test_profile_interval_of_the_general_engine(self):
        """intervals.py profile on the eft-quadratic model of a regular 1D case: the closed-form roots of
        q(c) = 2 [nu - n - n ln(nu / n)] = 1 (68.27%) within 1e-6, and eft_scan.py's grid interval within a step."""
        model = {"b": [10.0], "n": [12], "I": [[2.0]], "Q": [[[0.1]]]}
        doc = eq.model_spec_document(model, bounds=[[-4.0, 4.0]])
        with tempfile.TemporaryDirectory() as td:
            mp = put(td, "model.json", doc)
            dp = put(td, "data.json", {"observed": model["n"]})
            proc = subprocess.run([sys.executable, str(ROOT / "core" / "stats" / "intervals.py"), "profile", "--model",
                                   str(mp), "--dataset", str(dp), "--cl", "0.6827"], capture_output=True, text=True,
                                  timeout=300)
            out = json.loads(proc.stdout)
            self.assertEqual(proc.returncode, 0, out)
            scan_code, scan = cli("eft_scan.py", "scan", "--input", put(td, "s.json", dict(model, grid=[[-4.0, 4.0, 801]])),
                                  "--cl", "0.6827")
        from scipy import optimize, stats
        thr = stats.chi2.ppf(0.6827, 1)

        def q(c):
            nu = 10 + 2 * c + 0.1 * c * c
            return 2 * (nu - 12 - 12 * math.log(nu / 12)) - thr
        c_hat = -10.0 + math.sqrt(100.0 + 20.0)   # nu(c_hat) = n = 12: 0.1 c^2 + 2 c - 2 = 0
        lo, hi = optimize.brentq(q, -4, c_hat), optimize.brentq(q, c_hat, 4)
        self.assertAlmostEqual(out["mu_hat"], c_hat, delta=1e-6)
        self.assertAlmostEqual(out["interval"]["lower"], lo, delta=1e-6)
        self.assertAlmostEqual(out["interval"]["upper"], hi, delta=1e-6)
        self.assertEqual(out["model"]["implementation"], {"kind": "adapter", "ref": eq.ADAPTER_ID})
        self.assertEqual(scan_code, 0)
        (g_lo, g_hi), = scan["allowed_intervals_wilks"]
        self.assertLessEqual(abs(g_lo - lo), 0.01 + 1e-9)
        self.assertLessEqual(abs(g_hi - hi), 0.01 + 1e-9)

    def test_model_comparison_binds_the_adapter(self):
        """model_comparison.py information-criteria on two eft-quadratic documents (quadratic and linear-only form,
        same counts): each minimum -ln L equals the minimum of eft_quadratic.nll, k = 1, and the AIC difference is
        twice the NLL difference. Run as a command, so only the tool's own imports register the adapter."""
        from scipy import optimize
        quad = {"b": [10.0, 4.0], "I": [[2.0, 1.0]], "Q": [[[0.1, 0.3]]]}
        lin = {"b": [10.0, 4.0], "I": [[2.0, 1.0]], "Q": [[[0.0, 0.0]]]}
        n = [12, 7]
        models = {lab: {"model": eq.model_spec_document(f, bounds=[[-3.0, 3.0]]), "data": {"observed": n}}
                  for lab, f in (("quadratic", quad), ("linear", lin))}
        with tempfile.TemporaryDirectory() as td:
            code, out = cli("model_comparison.py", "information-criteria", "--input",
                            put(td, "ic.json", {"models": models}))
        self.assertEqual(code, 0, out)
        rows = out["models"]
        for lab, f in (("quadratic", quad), ("linear", lin)):
            best = optimize.minimize_scalar(lambda c: eq.nll(f, [c], n), bounds=(-3.0, 3.0), method="bounded",
                                            options={"xatol": 1e-10})
            self.assertEqual(rows[lab]["k"], 1)
            self.assertAlmostEqual(rows[lab]["nll"], best.fun, delta=1e-7)
        self.assertAlmostEqual(rows["quadratic"]["aic"] - rows["linear"]["aic"],
                               2 * (rows["quadratic"]["nll"] - rows["linear"]["nll"]), delta=1e-12)

    def test_generator_draws_at_the_expected_counts(self):
        from core.stats import toy_ensemble as te
        m = ms.from_document(eq.model_spec_document(dc.M1), dataset={"observed": dc.M1["n"]})
        res = te.run(te.EnsembleSpec("plug-in", 20261216, 400), m.toy_generator("plug-in", [3.0]), lambda toy, i: toy)
        counts = [v.main[0] for _, _, v in res["rows"]]
        self.assertLess(abs(sum(counts) / len(counts) - 1.0), 4 * math.sqrt(1.0 / 400))   # nu(3) = 1

    def test_malformed_forms_are_refused(self):
        for bad in ({"b": [1.0], "I": [[1.0, 2.0]], "Q": [[[0.0]]]}, {"b": [1.0], "I": [], "Q": []},
                    {"b": [1.0], "I": [[1.0]], "Q": [[[float("nan")]]]}, [1.0]):
            with self.subTest(form=bad), self.assertRaises(ValueError):
                eq.validate(bad)
        doc = eq.model_spec_document(dc.M1)
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(doc)                               # no observed block
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(doc, dataset={"observed": [1, 2]})  # wrong number of bins

    def test_documents_are_valid_model_specs(self):
        from contracts.schema import Report, validate
        from contracts.validate import check_model_form, check_model_spec
        docs = [eq.model_spec_document(dc.M1), eq.model_spec_document(dc.M2, bounds=[[-3, 9], [-6, 6]]),
                hp.model_spec_document(dc._hessian())]
        for d in docs:
            rep = Report()
            validate(d, "statistical_model.json", report=rep)
            check_model_form(d, rep, "$")
            if rep.ok:
                check_model_spec(d, "frequentist", rep, "$")
            self.assertEqual([f for f in rep.findings if f.severity == "error"], [], d)


class HessianAdapter(unittest.TestCase):
    def test_adapter_minimum_is_the_tool_solution(self):
        for doc in (dc._hessian(), dc._hessian(tol=0.01), dict(dc._hessian(), dynamic_tolerance=[[1, 1], [5, 5], [3, 3]])):
            out = hp.profile(doc)
            m = ms.from_document(hp.model_spec_document(doc), dataset={"data": doc["data"]})
            w = out["w_min"]
            at_min = m.nll(w)
            want = 0.5 * (out["chi2_new_data_after"] + out["penalty_P"])
            self.assertLessEqual(abs(at_min - want), r1_tolerance(m.magnitude(w), want))
            self.assertAlmostEqual(m.nll([0.0] * len(w)), 0.5 * out["chi2_new_data_before"], places=9)
            for k in range(len(w)):          # the gradient vanishes at w_min (central differences)
                h = 1e-5
                up, dn = list(w), list(w)
                up[k] += h
                dn[k] -= h
                self.assertLess(abs(m.nll(up) - m.nll(dn)) / (2 * h), 1e-5 * max(1.0, at_min))
                self.assertGreater(m.nll(up), at_min)

    def test_adapter_refuses_what_the_tool_refuses(self):
        doc = dc._hessian()
        with self.assertRaises(hp.ProfError):
            hp.model_spec_document(dict(doc, error_type="replicas"))
        d = hp.model_spec_document(doc)
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(d)                                         # no data block
        with self.assertRaises(ms.ModelSpecError):
            ms.from_document(d, dataset={"data": doc["data"][:-1]})     # data of the wrong length


class HessianCoverage(unittest.TestCase):
    def test_profiled_uncertainty_covers_under_the_prior_ensemble(self):
        rng = np.random.default_rng(20261216)
        base = dc._hessian(tol=1.0)
        mem = np.array(base["members"])
        y0, d_mat = mem[0], ((mem[1::2] - mem[2::2]) / 2.0).T
        obs = np.array(base["observables"]["O"])
        d_obs = (obs[1::2] - obs[2::2]) / 2.0
        chol = np.linalg.cholesky(np.array(base["covariance"]))
        n_toys, hits = 3000, {1.0: 0, 1.959964: 0}
        for _ in range(n_toys):
            w_true = rng.standard_normal(d_mat.shape[1])             # Delta chi^2 = 1: w ~ N(0, 1) per eigenvector
            y = y0 + d_mat @ w_true + chol @ rng.standard_normal(y0.size)
            o = hp.profile(dict(base, data=y.tolist()))["observables"]["O"]
            truth = obs[0] + d_obs @ w_true
            for z in hits:
                hits[z] += abs(o["central_after"] - truth) <= z * o["uncertainty_after"]
        for z, nominal in ((1.0, 0.6827), (1.959964, 0.95)):
            delta = min(0.03, 0.3 * (1 - nominal))
            cov = hits[z] / n_toys
            self.assertGreaterEqual(cov, nominal - delta, (z, cov))
            self.assertLessEqual(cov, nominal + delta, (z, cov))


if __name__ == "__main__":
    unittest.main()
