"""skills/hep-statistics/scripts/background_functions.py (hep-statistics MOD-3): the command line, its applicability
conditions and the propagation of the spurious-signal systematic and the ledger.

Four-part set (spec Part B section 7.1; the engine oracles are in tests/core/test_background_families.py):
- oracle: the F statistic and the Wilks q equal the formulas on the reported deviances (1e-9); the total error of a
  signal yield equals sqrt(error^2 + S_spur^2) with S_spur the spurious-signal maximum of that function (exact); the
  envelope interval of a single candidate with penalty 0 equals that function's profile-likelihood interval
  (1e-3 of the yield error);
- coverage: the bias and discrete-profiling coverage studies (docs/dev/hep-statistics-plan/studies/MOD-3/,
  development record; source repository only) run as batch jobs; not claimed here;
- negative benchmarks: a with/without-peak comparison is refused (exit 1); a non-nested or irregular (exp-sum) pair
  and low counts route to toys and are incomplete without them (exit 3); a signal yield or an envelope without the
  spurious-signal test is incomplete (exit 3); an envelope without coverage toys is incomplete; a function above
  the spurious-signal threshold is rejected by the scan (refused when none passes) and refused by signal-fit; a scan
  whose settings differ is rejected (exit 2); a missing threshold, alpha or penalty is rejected (no default); a
  signal at the edge of the range is refused; the template MC precision needs --mc-toys (exit 3) and is calibrated
  with them;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; a route keeps the
  ledger of the operation routed from; the contract equals the generated table and passes tool_contract.check.
Metamorphic (section 7.3): translating the variable (edges, signal mass and scan masses by +c) leaves the order
selection, the yield, its error and the spurious signal of the translation-invariant families (expo-poly,
bernstein) unchanged (1e-6 relative). Property: the deviance of consecutive nested orders never increases. All
inputs SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/background_functions.py"
OPERATIONS = ("order-select", "order-toys", "spurious-signal", "signal-fit", "discrete-profile")
EDGES = [100.0 + 2.0 * i for i in range(41)]
SQRT_S = 1000.0
SIGNAL = {"mass": 140.0, "width": 2.0}
THRESHOLD = {"kind": "fraction-of-data-error", "value": 0.2}
DECLARE = {"declarations": [{"name": "template-background-only", "justification": "synthetic Asimov template"},
                            {"name": "template-normalized-to-data", "justification": "synthetic Asimov template"},
                            {"name": "template-mc-error-negligible", "justification": "synthetic Asimov template"}]}
F = lambda fam, k: {"family": fam, "order": k}  # noqa: E731


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod3_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(module, op, doc, *extra, appl=None, files=None):
    with tempfile.TemporaryDirectory() as td:
        argv = [op, "--input", str(Path(td) / "in.json")]
        (Path(td) / "in.json").write_text(json.dumps(doc))
        for name, content in (files or {}).items():
            (Path(td) / name).write_text(json.dumps(content))
        argv += [str(Path(td) / e[1:]) if isinstance(e, str) and e.startswith("@") else e for e in extra]
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
    return code, json.loads(buf.getvalue())


def toy_diagnostic(tool, doc, extra, appl):
    """Shown only in a failure message: the host (CPU, BLAS) and, per template toy, its first Poisson counts and the
    fitted yields at each mass, so a platform-dependent toy fit can be located from a CI log."""
    import platform
    from unittest import mock
    from core.stats import background_families as families
    real, rows = families.yield_scan, []

    def wrapper(spec, edges, template, masses, width, sqrt_s=None, template_variance=None, error=None):
        res = real(spec, edges, template, masses, width, sqrt_s, template_variance, error or families.FamilyError)
        if template_variance is None:
            rows.append({"toy_head": [float(x) for x in list(template)[:3]],
                         "yields": [(r["mass"], r["yield"]) for r in res["rows"]], "failed": res["failed_masses"]})
        return res
    with mock.patch.object(families, "yield_scan", wrapper):
        cli(tool, "spurious-signal", doc, *extra, appl=appl)
    cpu = ""
    try:
        cpu = next(ln for ln in Path("/proc/cpuinfo").read_text().splitlines() if ln.startswith("model name"))
    except (OSError, StopIteration):
        cpu = platform.processor()
    blas = np.__config__.CONFIG.get("Build Dependencies", {}).get("blas", {}) if np is not None else {}
    return json.dumps({"machine": platform.machine(), "cpu": cpu, "blas": [blas.get("name"), blas.get("version")],
                       "numpy": np.__version__, "toys": rows}, default=str)


def dijet_bkg(edges=EDGES, scale=1.0):
    """Expected counts of the 3-parameter dijet function 5e-4 (1 - z)^9 / z^4.5, z = x / 1000 (falls by about 8)."""
    from core.stats import background_families as families
    m = families.Model(F("dijet", 1), edges, SQRT_S)
    return [scale * v for v in m.background([math.log(5e-4), 9.0, 4.5])]


def expo_bkg(edges=EDGES, norm=800.0):
    """Expected counts of norm exp(-3 u) per unit x, u = (x - lo) / (hi - lo)."""
    from core.stats import background_families as families
    m = families.Model(F("expo-poly", 1), edges)
    return list(m.background([math.log(norm), -3.0]))


def double_expo_bkg(edges=EDGES):
    """800 exp(-3 u) + 300 exp(-u / 2) per unit x: data that identify exp-sum-2. On a single exponential exp-sum-2 is
    degenerate (one component is redundant) and whether its fit ends at a stationary point is set by rounding (PR #481
    CI: converged here, not on a CI runner; 1 of 5 Poisson seeds converges), so the exp-sum routing tests use this."""
    from core.stats import background_families as families
    m = families.Model(F("expo-poly", 1), edges)
    return [a + b for a, b in zip(m.background([math.log(800.0), -3.0]), m.background([math.log(300.0), -0.5]))]

def gauss(edges, mass, width):
    from core.stats import background_families as families
    return list(families.signal_template(edges, mass, width))


def poisson(means, seed):
    return [int(v) for v in np.random.default_rng(seed).poisson(means)]


def items(out):
    return {i["name"]: i for i in out.get("assumption_ledger", [])}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class OrderSelection(unittest.TestCase):
    def setUp(self):
        self.tool = load_script("background_functions")

    def test_f_test_and_wilks_on_the_reported_deviances(self):
        counts = poisson(expo_bkg(), 11)
        doc = {"edges": EDGES, "counts": counts, "candidates": [F("expo-poly", 1), F("expo-poly", 2),
                                                                F("expo-poly", 3)], "alpha": 0.05}
        code, out = cli(self.tool, "order-select", doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["selected"], "expo-poly-1")
        from scipy import stats
        for p in out["pairs"]:
            ds, dl = p["deviance"]
            ks, kl = p["n_parameters"]
            f = (ds - dl) / (kl - ks) / (dl / (40 - kl))
            self.assertAlmostEqual(p["statistic"], max(0.0, f), delta=1e-9)
            self.assertAlmostEqual(p["p_value_asymptotic"], float(stats.f.sf(max(0.0, f), kl - ks, 40 - kl)),
                                   delta=1e-9)
            self.assertLessEqual(dl, ds + 1e-9)               # property: nested deviances never increase
        code, out = cli(self.tool, "order-select", doc, "--order-test", "wilks")
        self.assertEqual(code, 0, out)
        for p in out["pairs"]:
            self.assertAlmostEqual(p["statistic"], p["deviance"][0] - p["deviance"][1], delta=1e-9)
        self.assertEqual(items(out)["nested-pairs"]["result"], "pass")

    def test_a_steep_spectrum_needs_a_higher_order(self):
        counts = poisson(dijet_bkg(scale=100.0), 12)
        doc = {"edges": EDGES, "counts": counts, "candidates": [F("expo-poly", 1), F("expo-poly", 2),
                                                                F("expo-poly", 3)], "alpha": 0.05}
        code, out = cli(self.tool, "order-select", doc)
        self.assertEqual(code, 0, out)
        self.assertTrue(out["pairs"][0]["rejects_smaller"])     # one exponential cannot follow a dijet shape
        self.assertNotEqual(out["selected"], "expo-poly-1")

    def test_peak_comparison_is_refused(self):
        doc = {"edges": EDGES, "counts": poisson(expo_bkg(), 1), "candidates": [F("expo-poly", 1), F("expo-poly", 2)],
               "alpha": 0.05, "signal": SIGNAL}
        code, out = cli(self.tool, "order-select", doc)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertIn("Davies", items(out)["no-peak-comparison"]["note"])

    def test_routes_without_toys_are_incomplete(self):
        for cands, counts in (([F("expo-poly", 2), F("power-law", 2)], poisson(expo_bkg(), 2)),
                              ([F("exp-sum", 1), F("exp-sum", 2)], poisson(double_expo_bkg(), 2))):
            code, out = cli(self.tool, "order-select", {"edges": EDGES, "counts": counts, "candidates": cands,
                                                      "alpha": 0.05})
            self.assertEqual((code, out["status"]), (3, "incomplete"), out)
            it = items(out)
            fired = [n for n in ("nested-pairs", "regular-nesting") if it[n]["action"] == "method-switched"]
            self.assertEqual(len(fired), 1)
            self.assertEqual(it[fired[0]]["method_switched_to"], "order-toys")
            self.assertEqual(it["toys-for-route"]["result"], "fail")
        low = poisson(expo_bkg(norm=8.0), 3)
        code, out = cli(self.tool, "order-select", {"edges": EDGES, "counts": low, "candidates": [F("expo-poly", 1),
                                                                                               F("expo-poly", 2)],
                                                  "alpha": 0.05})
        self.assertEqual(code, 3, out)
        self.assertEqual(items(out)["asymptotic-counts"]["action"], "method-switched")

    def test_route_runs_order_toys_and_keeps_the_ledger(self):
        counts = poisson(expo_bkg(norm=150.0), 4)
        doc = {"edges": EDGES, "counts": counts, "candidates": [F("expo-poly", 1), F("power-law", 1)], "alpha": 0.05,
               "toys": {"n": 99, "seed": 5, "ensemble": "plug-in"}}
        code, out = cli(self.tool, "order-select", doc)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["operation"], "order-toys")
        self.assertEqual(out["method_switched_from"], "order-select")
        pair = out["pairs"][0]
        self.assertEqual(pair["nesting"], "none")
        cal = pair["calibration"]
        for side in ("under_smaller", "under_larger"):
            c = cal[side]
            self.assertEqual(c["n_toys"], 99)
            self.assertAlmostEqual(c["p_value"], (1 + c["exceedances"] + c["n_failed"]) / 100, places=12)
        sources = [i["source"] for i in out["assumption_ledger"]]
        self.assertIn("applicability:background-order-selection", sources)
        self.assertIn("applicability:background-order-toys", sources)
        self.assertEqual(items(out)["ensemble-consistency"]["result"], "pass")
        bad = dict(doc, toys={"n": 99, "seed": 5, "ensemble": "unconditional-prior"})
        code, out = cli(self.tool, "order-toys", bad)
        self.assertEqual(code, 2)

    def test_no_residual_dof_routes_and_overparametrized_rejected(self):
        # review r1 B1 (probes os_dof0, os_dof0_ep, os_overparam): 4 bins
        base = {"edges": [0.0, 1.0, 2.0, 3.0, 4.0], "counts": [400, 300, 250, 200], "alpha": 0.05}
        for cands in ([F("bernstein", 2), F("bernstein", 3)], [F("expo-poly", 2), F("expo-poly", 3)]):
            code, out = cli(self.tool, "order-select", dict(base, candidates=cands))
            self.assertEqual((code, out["status"]), (3, "incomplete"), out)
            self.assertEqual(items(out)["f-test-dof"]["action"], "method-switched")
            self.assertNotIn("rejects_smaller", out["pairs"][0])
        code, out = cli(self.tool, "order-select", dict(base, candidates=[F("expo-poly", 3), F("expo-poly", 4)]))
        self.assertEqual((code, out["status"]), (2, "rejected"), out)
        self.assertIn("not identified", out["error"])
        code, out = cli(self.tool, "order-select", dict(base, candidates=[F("bernstein", 2), F("bernstein", 3)]),
                        "--order-test", "wilks")
        self.assertIn(code, (0, 3), out)                     # Wilks needs no residual degrees of freedom

    def test_irregular_pair_reports_no_asymptotic_p(self):
        counts = poisson(double_expo_bkg(), 2)
        code, out = cli(self.tool, "order-select", {"edges": EDGES, "counts": counts, "alpha": 0.05,
                                                  "candidates": [F("exp-sum", 1), F("exp-sum", 2)]})
        self.assertEqual(code, 3)
        self.assertNotIn("p_value_asymptotic", out["pairs"][0])          # review r1 N4
        self.assertIn("none", out["pairs"][0]["asymptotic_reference"])

    def test_order_toys_refuses_a_peak_before_the_toy_check(self):
        doc = {"edges": EDGES, "counts": poisson(expo_bkg(), 1), "candidates": [F("expo-poly", 1), F("expo-poly", 2)],
               "alpha": 0.05, "signal": SIGNAL}
        code, out = cli(self.tool, "order-toys", doc)                      # review r1 N3: no toys given
        self.assertEqual((code, out["status"]), (1, "refused"))

    def test_rejected_inputs(self):
        base = {"edges": EDGES, "counts": poisson(expo_bkg(), 1), "candidates": [F("expo-poly", 1), F("expo-poly", 2)]}
        for doc in (base, dict(base, alpha=0.0), dict(base, alpha=0.05, candidates=[F("expo-poly", 1)]),
                    dict(base, alpha=0.05, counts=[0.5] * 40), dict(base, alpha=0.05, extra=1),
                    dict(base, alpha=0.05, candidates=[F("dijet", 1), F("dijet", 2)])):
            code, out = cli(self.tool, "order-select", doc)
            self.assertEqual((code, out["status"]), (2, "rejected"), doc.keys())


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SpuriousAndYield(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("background_functions")
        cls.template = dijet_bkg(scale=100.0)
        cls.scan_doc = {"edges": EDGES, "template": cls.template, "sqrt_s": SQRT_S, "signal_width": 2.0,
                        "masses": {"start": 120.0, "stop": 160.0, "step": 10.0}, "threshold": THRESHOLD,
                        "candidates": [F("expo-poly", 1), F("dijet", 1), F("expo-poly", 3)]}
        code, cls.scan = cli(cls.tool, "spurious-signal", cls.scan_doc, appl=DECLARE)
        assert code == 0, cls.scan
        cls.counts = poisson([b + 300.0 * s for b, s in zip(cls.template, gauss(EDGES, 140.0, 2.0))], 21)

    def test_scan_accepts_the_true_family_and_rejects_a_poor_one(self):
        c = self.scan["candidates"]
        self.assertEqual(c["expo-poly-1"]["verdict"], "exceeds-threshold")
        self.assertEqual(c["dijet-1"]["verdict"], "below-threshold")
        self.assertLess(c["dijet-1"]["spurious_signal"]["max_abs_yield"], 1e-3 * c["dijet-1"]["rows"][0]["error_data"])
        self.assertIn("dijet-1", self.scan["accepted"])
        self.assertIn("expo-poly-1", self.scan["rejected"])
        self.assertEqual(c["dijet-1"]["systematic"], c["dijet-1"]["spurious_signal"]["max_abs_yield"])
        self.assertEqual(items(self.scan)["template-background-only"]["action"], "declared")

    def test_scan_refused_when_no_candidate_passes(self):
        code, out = cli(self.tool, "spurious-signal", dict(self.scan_doc, candidates=[F("expo-poly", 1)]), appl=DECLARE)
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(items(out)["candidate-below-threshold"]["result"], "fail")

    def test_threshold_is_required_and_edges_refused(self):
        doc = {k: v for k, v in self.scan_doc.items() if k != "threshold"}
        code, out = cli(self.tool, "spurious-signal", doc, appl=DECLARE)
        self.assertEqual(code, 2)
        code, out = cli(self.tool, "spurious-signal", dict(self.scan_doc, masses=[101.0]), appl=DECLARE)
        self.assertEqual((code, out["status"]), (1, "refused"))

    def test_unknown_mc_error_needs_a_declaration(self):
        # review r1 C2: without template_variance the MC error is unknown (null), not 0
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0])
        decl = {"declarations": DECLARE["declarations"][:2]}
        code, out = cli(self.tool, "spurious-signal", doc, appl=decl)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(items(out)["template-mc-error-negligible"]["result"], "fail")
        rec = out["candidates"]["dijet-1"]
        self.assertIsNone(rec["spurious_signal"]["mc_error_at_max"])
        self.assertTrue(all(r["error_mc"] is None for r in rec["rows"]))
        self.assertIsNone(rec["mc_precision"])
        code, out = cli(self.tool, "spurious-signal", doc, appl=DECLARE)
        self.assertEqual(code, 0, out)
        self.assertEqual(items(out)["template-mc-error-negligible"]["action"], "declared")

    def test_allowance_above_the_threshold_fails(self):
        # review r1 C3: a template whose own statistics swamp the threshold cannot decide the comparison
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0],
                   template_variance=[25.0 * v for v in self.template])
        code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
        it = items(out)["allowance-below-threshold"]
        self.assertGreater(it["evidence"]["value"]["allowance_over_threshold"], 1.0)
        self.assertEqual((code, out["status"], it["result"]), (1, "failed", "fail"))

    def test_template_toy_failures_are_a_ledger_condition(self):
        # review r2 C6: failed template toys counted, recorded and judged by the overridable toy-failures-max
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0],
                   template_variance=[0.0144 * v for v in self.template])
        code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
        rec = out["candidates"]["dijet-1"]["mc_toys"]
        self.assertEqual(rec["n"], rec["used"] + rec["failed"])
        self.assertIn("masses_retried_from_background_only", rec)
        it = items(out)["toy-failures-max"]
        self.assertEqual(it["evidence"]["value"]["failed_fraction"]["dijet-1"], rec["failed_fraction"])
        appl = dict(DECLARE, overrides=[{"condition": "toy-failures-max", "value": 0.2,
                                         "justification": "test of the override"}])
        code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=appl)
        self.assertEqual(items(out)["toy-failures-max"]["override"]["value"], 0.2)

    def _faulty_scans(self, drop_first, drop_second=()):
        """Wrap background_families.yield_scan for the template toys (called without a template variance): toy i loses
        its first mass if i is in drop_first (not retried) and its second mass if i is in drop_second (retried)."""
        from unittest import mock
        from core.stats import background_families as families
        real, calls = families.yield_scan, {"n": 0}

        def wrapper(spec, edges, template, masses, width, sqrt_s=None, template_variance=None, error=None):
            res = real(spec, edges, template, masses, width, sqrt_s, template_variance, error or families.FamilyError)
            if template_variance is not None:
                return res
            i = calls["n"]
            calls["n"] += 1
            for idx, drop in ((0, drop_first), (1, drop_second)):
                if i in drop:
                    m = float(masses[idx])
                    res["rows"] = [r for r in res["rows"] if r["mass"] != m]
                    res["failed_masses"] = sorted(set(res["failed_masses"]) | {m})
            return res
        return mock.patch.object(families, "yield_scan", wrapper)

    def test_failed_template_toys_drive_the_outcome(self):
        # review r3 N17: the threshold decides, the override changes it, the retry rescues, N12 not-checked
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0],
                   template_variance=[0.0144 * v for v in self.template])
        with self._faulty_scans(drop_first={0}):                        # 1 of 5 toys fails (20% > 2%)
            code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
        rec = out["candidates"]["dijet-1"]
        self.assertEqual((rec["verdict"], rec["mc_toys"]["failed"]), ("not-measured", 1))
        self.assertEqual(items(out)["toy-failures-max"]["action"], "warned")
        self.assertEqual(items(out)["allowance-below-threshold"]["result"], "not-checked")      # N12
        appl = dict(DECLARE, overrides=[{"condition": "toy-failures-max", "value": 0.5, "justification": "test"}])
        with self._faulty_scans(drop_first={0}):
            code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=appl)
        self.assertEqual(code, 0, out)
        self.assertNotEqual(out["candidates"]["dijet-1"]["verdict"], "not-measured")
        with self._faulty_scans(drop_first=set(), drop_second={0, 1, 2}):  # warm-start failures the retry rescues
            code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
        mc = out["candidates"]["dijet-1"]["mc_toys"]
        self.assertEqual((mc["failed"], mc["masses_retried_from_background_only"], mc["masses_rescued_by_the_retry"]),
                         (0, 3, 3))
        with self._faulty_scans(drop_first=set(range(5))):              # every toy fails
            code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3",
                            appl=dict(DECLARE, overrides=[{"condition": "toy-failures-max", "value": 1.0,
                                                          "justification": "test"}]))
        self.assertEqual(out["candidates"]["dijet-1"]["note"], "no template toy succeeded")          # N16

    def test_signal_operations_count_the_yield(self):
        # review r2 N10: bernstein-3 plus the yield has 5 parameters on 4 bins
        doc = {"edges": [100.0, 120.0, 140.0, 160.0, 180.0], "counts": [400, 300, 250, 200],
               "function": F("bernstein", 3), "signal": {"mass": 140.0, "width": 5.0}}
        code, out = cli(self.tool, "signal-fit", doc)
        self.assertEqual(code, 2)
        self.assertIn("with the signal yield", out["error"])

    def test_scan_settings_include_the_edges(self):
        # review r1 N5: same range and bin count, other binning -> rejected
        doc = {"edges": EDGES, "counts": self.counts, "sqrt_s": SQRT_S, "function": F("dijet", 1), "signal": SIGNAL}
        other = list(EDGES)
        other[1] += 0.5
        code, out = cli(self.tool, "signal-fit", dict(doc, edges=other), "--spurious-signal", "@spur.json",
                        files={"spur.json": self.scan})
        self.assertEqual(code, 2)
        self.assertIn("settings_sha256", out["error"])
        self.assertIn("bin edges", out["error"])                         # review r2 N15

    def test_template_mc_precision_needs_toys(self):
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0],
                   template_variance=[0.0144 * v for v in self.template])
        code, out = cli(self.tool, "spurious-signal", doc, appl=DECLARE)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertEqual(items(out)["template-mc-precision"]["result"], "fail")
        code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
        if code != 0:
            self.fail(f"{out}\n{toy_diagnostic(self.tool, doc, ('--mc-toys', '5', '--seed', '3'), DECLARE)}")
        it = items(out)["template-mc-precision"]
        self.assertEqual((it["result"], it["action"]), ("fail", "calibrated"))
        self.assertIsNotNone(out["candidates"]["dijet-1"]["mc_toys"]["allowance"])

    def test_allowance_compared_at_the_deciding_mass_not_the_rounding_maximum(self):
        # PR #481 CI (AMD runner): the nominal yields are rounding-level (~1e-10) when the template is the candidate,
        # so the mass of the largest |yield| is chosen by rounding; the allowance is compared at the verdict's worst
        # mass instead, the same on every host (0.89 here; 1.44 when compared at 150 GeV)
        from unittest import mock
        from core.stats import background_families as families
        doc = dict(self.scan_doc, candidates=[F("dijet", 1)], masses=[130.0, 150.0],
                   template_variance=[0.0144 * v for v in self.template])
        real, ratios = families.yield_scan, []
        for top in (130.0, 150.0):
            def wrapper(spec, edges, template, masses, width, sqrt_s=None, template_variance=None, error=None, top=top):
                res = real(spec, edges, template, masses, width, sqrt_s, template_variance,
                           error or families.FamilyError)
                if template_variance is not None:
                    for r in res["rows"]:
                        r["yield"] = 1e-9 if r["mass"] == top else 1e-11
                return res
            with mock.patch.object(families, "yield_scan", wrapper):
                code, out = cli(self.tool, "spurious-signal", doc, "--mc-toys", "5", "--seed", "3", appl=DECLARE)
            self.assertEqual(code, 0, out)
            ratios.append(items(out)["allowance-below-threshold"]["evidence"]["value"]["allowance_over_threshold"])
        self.assertAlmostEqual(ratios[0], ratios[1], delta=1e-6)

    def test_signal_fit_carries_the_spurious_signal(self):
        doc = {"edges": EDGES, "counts": self.counts, "sqrt_s": SQRT_S, "function": F("expo-poly", 3),
               "signal": SIGNAL}
        code, out = cli(self.tool, "signal-fit", doc)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIsNone(out["signal"]["total_error"])
        code, out = cli(self.tool, "signal-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": self.scan})
        rec = self.scan["candidates"]["expo-poly-3"]
        s = out["signal"]
        if rec["verdict"] == "below-threshold":
            self.assertEqual(code, 0, out)
        else:
            self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(s["spurious_systematic"], rec["spurious_signal"]["max_abs_yield"])
        self.assertEqual(s["total_error"], math.hypot(s["error"], s["spurious_systematic"]))
        self.assertIn("look_elsewhere.py", s["local_significance"]["global"])

    def test_signal_fit_refuses_a_rejected_function_and_mismatched_settings(self):
        doc = {"edges": EDGES, "counts": self.counts, "sqrt_s": SQRT_S, "function": F("expo-poly", 1),
               "signal": SIGNAL}
        code, out = cli(self.tool, "signal-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": self.scan})
        self.assertEqual((code, out["status"]), (1, "refused"))
        self.assertEqual(items(out)["spurious-signal-below-threshold"]["result"], "fail")
        bad = dict(doc, function=F("dijet", 1), signal={"mass": 140.0, "width": 3.0})
        code, out = cli(self.tool, "signal-fit", bad, "--spurious-signal", "@spur.json", files={"spur.json": self.scan})
        self.assertEqual(code, 2)
        self.assertIn("settings_sha256", out["error"])
        code, out = cli(self.tool, "signal-fit", dict(doc, signal={"mass": 101.0, "width": 2.0}))
        self.assertEqual((code, out["status"]), (1, "refused"))
        incomplete = dict(self.scan, status="incomplete")
        code, out = cli(self.tool, "signal-fit", dict(doc, function=F("dijet", 1)), "--spurious-signal", "@spur.json",
                        files={"spur.json": incomplete})
        self.assertEqual(code, 3)

    def test_dijet_signal_fit_ok(self):
        doc = {"edges": EDGES, "counts": self.counts, "sqrt_s": SQRT_S, "function": F("dijet", 1), "signal": SIGNAL}
        code, out = cli(self.tool, "signal-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": self.scan})
        self.assertEqual(code, 0, out)
        s = out["signal"]
        self.assertLess(abs(s["yield"] - 300.0), 4 * s["error"])
        self.assertGreater(s["local_significance"]["z"], 0)

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        doc = {"edges": EDGES, "counts": self.counts, "sqrt_s": SQRT_S, "function": F("dijet", 1), "signal": SIGNAL}
        code, out = cli(self.tool, "signal-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": self.scan})
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-3 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod3-ledger",
                            objective="MOD-3", created="2026-12-11")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        names = {i["name"] for i in publication_gate(art)["ledger_summary"]} | {i["name"] for i in
                                                                              out["assumption_ledger"]}
        self.assertIn("spurious-signal-below-threshold", names)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class DiscreteProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tool = load_script("background_functions")
        b = expo_bkg(norm=400.0)
        cls.scan_doc = {"edges": EDGES, "template": b, "signal_width": 2.0, "masses": [130.0, 140.0, 150.0],
                        "threshold": {"kind": "events", "value": 50.0},
                        "candidates": [F("expo-poly", 1), F("bernstein", 3)]}
        code, cls.scan = cli(cls.tool, "spurious-signal", cls.scan_doc, appl=DECLARE)
        assert code == 0, cls.scan
        cls.counts = poisson([x + 60.0 * s for x, s in zip(b, gauss(EDGES, 140.0, 2.0))], 31)
        cls.doc = {"edges": EDGES, "counts": cls.counts, "candidates": [F("expo-poly", 1), F("bernstein", 3)],
                   "signal": SIGNAL, "penalty_per_parameter": 1.0}

    def test_needs_the_spurious_test_and_coverage_toys(self):
        code, out = cli(self.tool, "discrete-profile", self.doc)
        self.assertEqual(code, 3)
        self.assertEqual(items(out)["spurious-signal-measured"]["result"], "fail")
        code, out = cli(self.tool, "discrete-profile", self.doc, "--spurious-signal", "@s.json",
                        files={"s.json": self.scan})
        self.assertEqual(code, 3)
        self.assertEqual(items(out)["coverage-checked"]["result"], "fail")
        env = out["envelope"]
        lo, hi = env["interval"]
        self.assertLess(lo, env["mu_hat"])
        self.assertGreater(hi, env["mu_hat"])
        tlo, thi = env["total_interval"]
        self.assertLessEqual(tlo, lo)
        self.assertGreaterEqual(thi, hi)
        self.assertEqual(env["spurious_systematic"],
                         max(self.scan["candidates"][c]["systematic"] for c in ("expo-poly-1", "bernstein-3")))
        code, out = cli(self.tool, "discrete-profile", {k: v for k, v in self.doc.items()
                                                      if k != "penalty_per_parameter"})
        self.assertEqual(code, 2)

    def test_single_candidate_equals_its_profile_interval(self):
        from core.stats import background_families as families
        doc = dict(self.doc, candidates=[F("expo-poly", 1)], penalty_per_parameter=0.0)
        code, out = cli(self.tool, "discrete-profile", doc, "--spurious-signal", "@s.json", files={"s.json": self.scan})
        lo, hi = out["envelope"]["interval"]
        m = families.Model(F("expo-poly", 1), EDGES)
        m.signal = families.signal_template(EDGES, 140.0, 2.0)
        best = families.fit(m, self.counts, "free")
        err = math.sqrt(best["cov"][-1, -1])
        for end in (lo, hi):
            r = families.fit(m, self.counts, end, [best["theta"]])
            self.assertAlmostEqual(2 * (r["nll"] - best["nll"]), 1.0, delta=2e-3)
        self.assertLess(abs((hi - lo) / 2 - err), 0.1 * err)

    def test_coverage_toys(self):
        doc = dict(self.doc, candidates=[F("expo-poly", 1)])
        code, out = cli(self.tool, "discrete-profile", doc, "--spurious-signal", "@s.json", "--coverage-toys", "50",
                        "--seed", "7", files={"s.json": self.scan})
        self.assertIn(code, (0, 1), out)
        cov = out["envelope"]["coverage"]["per_truth"]["expo-poly-1"]
        self.assertEqual(cov["toys"], 50)
        self.assertEqual(items(out)["coverage-checked"]["result"], "pass")
        c = out["envelope"]["coverage"]
        self.assertEqual(c["toys_required_section_7_1"],
                         math.ceil(NormalDist().inv_cdf(1 - 0.05) ** 2 * 0.6827 * 0.3173 / 0.03 ** 2))
        self.assertEqual(items(out)["coverage-toy-count"]["action"], "warned")   # review r1 C4: 50 < 1301
        self.assertEqual(items(out)["envelope-coverage"]["result"], "pass" if code == 0 else "fail")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Metamorphic(unittest.TestCase):
    def test_translation_of_the_variable(self):
        tool = load_script("background_functions")
        b = expo_bkg(norm=400.0)
        counts = poisson([x + 60.0 * s for x, s in zip(b, gauss(EDGES, 140.0, 2.0))], 41)
        shifted = [e + 37.0 for e in EDGES]
        outs = []
        for edges, mass in ((EDGES, 140.0), (shifted, 177.0)):
            scan_doc = {"edges": edges, "template": b, "signal_width": 2.0, "masses": [mass - 10.0, mass, mass + 10],
                        "threshold": {"kind": "events", "value": 50.0}, "candidates": [F("bernstein", 3)]}
            code, scan = cli(tool, "spurious-signal", scan_doc, appl=DECLARE)
            doc = {"edges": edges, "counts": counts, "function": F("bernstein", 3),
                   "signal": {"mass": mass, "width": 2.0}}
            code, out = cli(tool, "signal-fit", doc, "--spurious-signal", "@s.json", files={"s.json": scan})
            outs.append((scan["candidates"]["bernstein-3"]["systematic"], out["signal"]["yield"],
                         out["signal"]["error"]))
            sel = cli(tool, "order-select", {"edges": edges, "counts": counts, "alpha": 0.05,
                                           "candidates": [F("expo-poly", 1), F("expo-poly", 2)]})[1]
            outs[-1] += (sel["pairs"][0]["statistic"],)
        for a, b2 in zip(*outs):
            self.assertAlmostEqual(a, b2, delta=1e-6 * max(1.0, abs(a)))


class Contract(unittest.TestCase):
    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "background_functions.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_help_without_numpy_imports(self):
        import subprocess
        r = subprocess.run([sys.executable, "-I", str(SCRIPTS / "background_functions.py"), "--help"],
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("order-select", r.stdout)


if __name__ == "__main__":
    unittest.main()
