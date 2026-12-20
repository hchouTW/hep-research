"""skills/hep-statistics/scripts/nonparametric_background.py (hep-statistics MOD-5): the command line, its
applicability conditions and the propagation of the spurious-signal systematic and the ledger.

Four-part set (spec Part B section 7.1; the engine oracles are in tests/core/test_nonparametric.py):
- oracle: the total error of a signal yield equals sqrt(error^2 + S_spur^2) with S_spur the spurious-signal
  operation's maximum (exact); the KDE bin expectations sum to the total weight with reflection;
- coverage: the injection-recovery study (docs/dev/hep-statistics-plan/studies/MOD-5/, development record; source
  repository only) runs as batch jobs; not claimed here;
- negative benchmarks: a signal yield without the spurious-signal test is incomplete (exit 3); a spurious signal above
  the declared threshold is refused (exit 1) in the scan and in the fit that reads it; a length or knot bound below
  the declared multiple of the signal width is refused unless overridden with a justification; a signal at the edge
  of the fit range is refused; undeclared signal-free hyperparameter data is refused; a mismatched spurious-signal
  file is rejected (exit 2); a fit reading a scan that is failed or incomplete is incomplete (exit 3); the template
  MC precision needs --mc-toys (exit 3) and is calibrated with them; the
  unreflected KDE and an oversmoothing bandwidth warn; a bandwidth below the signal width is refused; negative
  weights are rejected; a missing threshold is rejected (no default);
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check.
Metamorphic: scaling the spectrum, its variances and the template by c > 0 (values kind) scales the yield, its error
and the spurious signal by c to 1e-6 relative (amplitude scaling of section 7.3; the default amplitude scale is
computed in the reference-scaled space, which is invariant). All inputs
SYNTHETIC.
"""
import contextlib
import importlib.util
import io
import json
import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

# FUP4-TESTS: one BLAS/OpenMP thread, set before NumPy loads, also for the scripts this module starts. Otherwise OpenBLAS
# starts a spinning thread per CPU of the affinity mask in every process, and modules run in parallel oversubscribe the
# job's CPUs (gate-4 load timeouts). A caller's explicit setting is kept.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ.setdefault(_v, "1")

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from core.stats import applicability as ap  # noqa: E402

try:
    import numpy as np
    import scipy  # noqa: F401
except ImportError:  # pragma: no cover
    np = None

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/nonparametric_background.py"
OPERATIONS = ("gp-fit", "spline-fit", "spurious-signal", "kde")
EDGES = [100.0 + 1.5 * i for i in range(41)]
CENTERS = [0.5 * (a + b) for a, b in zip(EDGES, EDGES[1:])]
SIGNAL = {"mass": 130.0, "width": 2.0}
THRESHOLD = {"kind": "fraction-of-data-error", "value": 0.2}


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod5_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def cli(module, op, doc, *extra, appl=None, files=None):
    with tempfile.TemporaryDirectory() as td:
        argv = [op, "--input", str(Path(td) / "in.json")]
        (Path(td) / "in.json").write_text(json.dumps(doc))
        for name, content in (files or {}).items():
            (Path(td) / name).write_text(json.dumps(content))
        extra = [str(Path(td) / e[1:]) if isinstance(e, str) and e.startswith("@") else e for e in extra]
        argv += extra
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(Path(td) / "appl.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = module.main(argv)
    return code, json.loads(buf.getvalue())


def bkg(scale=1.0):
    """A dijet-like falling shape: 220 (1 - z)^5 / z^3, z = x / 300 (outside the log-quadratic reference family)."""
    return [scale * 220.0 * (1 - x / 300.0) ** 5 / (x / 300.0) ** 3 for x in CENTERS]


def template_doc(y=None, scale=1.0, **kw):
    b = bkg(scale)
    doc = {"edges": EDGES, "template": y or b, "data_variance": [scale * v for v in bkg()] if scale != 1.0 else b,
           "signal_width": 2.0, "masses": {"start": 114.0, "stop": 146.0, "step": 4.0}, "threshold": THRESHOLD}
    doc.update(kw)
    return doc


def spectrum(seed=1, inject=250.0):
    rng = np.random.default_rng(seed)
    from core.stats import nonparametric as NP
    s = NP.gaussian_template(EDGES, SIGNAL["mass"], SIGNAL["width"])
    return rng.poisson(np.asarray(bkg()) + inject * s).astype(float).tolist()


def names(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class SpuriousSignalCarried(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nb = load_script("nonparametric_background")
        cls.spur = {m: cli(cls.nb, "spurious-signal", template_doc(), "--method", m) for m in ("gp", "spline")}

    def test_scan_passes_on_a_smooth_template(self):
        for m, (code, out) in self.spur.items():
            self.assertEqual(code, 0, (m, out.get("warnings")))
            self.assertEqual(out["spurious_signal"]["verdict"], "below-threshold")
            self.assertEqual(out["systematic"], out["spurious_signal"]["max_abs_yield"])
            self.assertEqual(names(out)["spurious-signal-below-threshold"]["result"], "pass")

    def test_fit_carries_the_spurious_signal_as_a_systematic(self):
        for m in ("gp", "spline"):
            _, spur = self.spur[m]
            doc = {"edges": EDGES, "y": spectrum(), "signal": SIGNAL}
            code, out = cli(self.nb, f"{m}-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": spur})
            self.assertEqual(code, 0, out)
            sg = out["signal"]
            self.assertEqual(sg["spurious_systematic"], spur["systematic"])
            self.assertAlmostEqual(sg["total_error"], math.hypot(sg["error"], spur["systematic"]), delta=1e-12)
            self.assertGreater(sg["yield"], 0.0)
            self.assertEqual(names(out)["spurious-signal-measured"]["result"], "pass")

    def test_yield_without_the_test_is_incomplete(self):
        code, out = cli(self.nb, "gp-fit", {"edges": EDGES, "y": spectrum(), "signal": SIGNAL})
        self.assertEqual(code, 3)
        self.assertEqual(out["status"], "incomplete")
        self.assertIn("calibration-not-done", out["incomplete_reasons"])
        self.assertIsNone(out["signal"]["total_error"])

    def test_mismatched_test_is_rejected(self):
        _, spur = self.spur["gp"]
        for doc, extra in (({"edges": EDGES, "y": spectrum(), "signal": SIGNAL, "trend_order": 2}, ()),
                           ({"edges": EDGES, "y": spectrum(), "signal": {"mass": 148.0, "width": 2.0}}, ())):
            code, out = cli(self.nb, "gp-fit", doc, "--spurious-signal", "@spur.json", files={"spur.json": spur})
            self.assertEqual(code, 2, out)
        code, out = cli(self.nb, "spline-fit", {"edges": EDGES, "y": spectrum(), "signal": SIGNAL},
                        "--spurious-signal", "@spur.json", files={"spur.json": spur})
        self.assertEqual(code, 2)

    def test_detrending_without_signal_needs_no_test(self):
        code, out = cli(self.nb, "gp-fit", {"edges": EDGES, "y": spectrum(inject=0.0), "length_bounds": [6.0, 120.0]})
        self.assertEqual(code, 0, out)
        self.assertNotIn("signal", out)
        self.assertEqual(len(out["residuals"]), 40)
        self.assertNotIn("spurious-signal-measured", names(out))


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Refusals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nb = load_script("nonparametric_background")

    def bumpy(self):
        return [b * (1.0 + 0.06 * math.exp(-0.5 * ((x - 128.0) / 3.0) ** 2)) for b, x in zip(bkg(), CENTERS)]

    def test_spurious_signal_above_threshold_is_refused(self):
        code, out = cli(self.nb, "spurious-signal", template_doc(self.bumpy()), "--method", "gp")
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["spurious_signal"]["verdict"], "exceeds-threshold")
        code2, out2 = cli(self.nb, "gp-fit", {"edges": EDGES, "y": spectrum(), "signal": SIGNAL},
                          "--spurious-signal", "@spur.json", files={"spur.json": out})
        self.assertEqual(code2, 1)
        self.assertEqual(names(out2)["spurious-signal-below-threshold"]["result"], "fail")

    def test_short_length_bound_is_refused_unless_overridden(self):
        doc = {"edges": EDGES, "y": spectrum(), "signal": SIGNAL, "length_bounds": [2.0, 120.0]}
        code, out = cli(self.nb, "gp-fit", doc)
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["length-bound-vs-signal-width"]["result"], "fail")
        appl = {"overrides": [{"condition": "length-bound-vs-signal-width", "value": 1.0,
                               "justification": "SYNTHETIC: absorption benchmark"}]}
        code, out = cli(self.nb, "gp-fit", doc, appl=appl)
        self.assertEqual(code, 3)          # runs; still incomplete without the spurious-signal test
        item = names(out)["length-bound-vs-signal-width"]
        self.assertEqual((item["result"], item["override"]["value"]), ("pass", 1.0))

    def test_short_knot_spacing_is_refused(self):
        code, out = cli(self.nb, "spline-fit", {"edges": EDGES, "y": spectrum(), "signal": SIGNAL,
                                                "knot_spacing": 2.0})
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["knot-spacing-vs-signal-width"]["result"], "fail")

    def test_signal_at_the_edge_is_refused(self):
        code, out = cli(self.nb, "gp-fit", {"edges": EDGES, "y": spectrum(), "signal": {"mass": 102.0, "width": 2.0}})
        self.assertEqual(code, 1)
        code, out = cli(self.nb, "spurious-signal", template_doc(masses=[102.0, 130.0]), "--method", "gp")
        self.assertEqual(code, 1)

    def test_hyperparameter_data_must_be_declared_signal_free(self):
        doc = {"edges": EDGES, "y": spectrum(), "signal": SIGNAL, "hyperparameter_data": {"y": spectrum(2, 0.0)}}
        code, out = cli(self.nb, "gp-fit", doc)
        self.assertEqual(code, 1)
        appl = {"declarations": [{"name": "hyperparameter-data-signal-free", "justification": "SYNTHETIC sideband"}]}
        code, out = cli(self.nb, "gp-fit", doc, appl=appl)
        self.assertEqual(code, 3)
        self.assertEqual(out["hyperparameters"]["fitted_on"], "separate signal-free data")

    def test_rejections(self):
        nb = self.nb
        doc = template_doc()
        del doc["threshold"]
        self.assertEqual(cli(nb, "spurious-signal", doc, "--method", "gp")[0], 2)
        self.assertEqual(cli(nb, "gp-fit", {"edges": EDGES, "y": bkg()[:-1]})[0], 2)
        self.assertEqual(cli(nb, "gp-fit", {"edges": EDGES, "y": bkg()})[0], 2)     # no width, no length bounds
        self.assertEqual(cli(nb, "gp-fit", {"edges": EDGES, "y": bkg(), "knot_spacing": 4.0, "signal": SIGNAL})[0], 2)
        self.assertEqual(cli(nb, "kde", {"events": [0.1] * 5, "edges": [0, 1, 2]}, "--seed", "1")[0], 2)
        ev = list(np.random.default_rng(1).uniform(0, 1, 50))
        w = [1.0] * 49 + [-1.0]
        self.assertEqual(cli(nb, "kde", {"events": ev, "weights": w, "edges": [0, 0.5, 1]}, "--seed", "1")[0], 2)

    def test_unresolved_posterior_fails(self):
        from core.stats import nonparametric as NP
        old = dict(NP.GRID_POINTS)
        NP.GRID_POINTS["gp"] = 2
        try:
            code, out = cli(self.nb, "gp-fit", {"edges": EDGES, "y": spectrum(inject=0.0),
                                                "length_bounds": [6.0, 120.0]})
        finally:
            NP.GRID_POINTS.update(old)
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(names(out)["hyperparameter-posterior-resolved"]["result"], "fail")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class TemplatePrecision(unittest.TestCase):
    def test_noisy_template_needs_and_gets_the_allowance(self):
        nb = load_script("nonparametric_background")
        rng = np.random.default_rng(21)
        tvar = [2.0 * v for v in bkg()]            # MC with half the data statistics
        y = (np.asarray(bkg()) + rng.standard_normal(40) * np.sqrt(tvar)).tolist()
        # threshold 2.15 of the data error: the raw maximum (2.02 of the data error at the worst mass) is below it, the
        # template's MC error at the maximum (about 1.14 of the data error) is above half of it, so the scan is
        # incomplete without toys
        doc = template_doc(y, template_variance=tvar, threshold={"kind": "fraction-of-data-error", "value": 2.15})
        code, out = cli(nb, "spurious-signal", doc, "--method", "gp")
        self.assertEqual((code, out["status"]), (3, "incomplete"), out["spurious_signal"])
        self.assertEqual(out["spurious_signal"]["verdict"], "below-threshold")
        item = names(out)["template-mc-precision"]
        self.assertEqual((item["result"], item["action"]), ("fail", "none"))
        code, out = cli(nb, "spurious-signal", doc, "--method", "gp", "--mc-toys", "200", "--seed", "5")
        self.assertEqual((code, out["status"]), (0, "ok"))
        item = names(out)["template-mc-precision"]
        self.assertEqual(item["action"], "calibrated")
        self.assertGreater(out["mc_toys"]["allowance"], 0.0)
        self.assertEqual(out["spurious_signal"]["allowance"], out["mc_toys"]["allowance"])
        self.assertEqual(out["systematic"], out["spurious_signal"]["max_abs_yield"])   # not reduced
        code2, out2 = cli(nb, "spurious-signal", doc, "--method", "gp", "--mc-toys", "200", "--seed", "5")
        self.assertEqual(out2["mc_toys"], out["mc_toys"])                                # same seed, same result


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class ScanStatusCarried(unittest.TestCase):
    """A spurious-signal file whose status is not ok measured nothing: the fit reading it is incomplete (review r1
    B3), never ok with a total error."""

    def fit_with(self, nb, spur):
        return cli(nb, "gp-fit", {"edges": EDGES, "y": spectrum(), "signal": SIGNAL}, "--spurious-signal", "@s.json",
                   files={"s.json": spur})

    def test_incomplete_scan(self):
        nb = load_script("nonparametric_background")
        rng = np.random.default_rng(21)
        tvar = [2.0 * v for v in bkg()]
        y = (np.asarray(bkg()) + rng.standard_normal(40) * np.sqrt(tvar)).tolist()
        doc = template_doc(y, template_variance=tvar, threshold={"kind": "fraction-of-data-error", "value": 2.15})
        code, spur = cli(nb, "spurious-signal", doc, "--method", "gp")
        self.assertEqual(spur["status"], "incomplete")
        code, out = self.fit_with(nb, spur)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIsNone(out["signal"]["total_error"])
        self.assertEqual(out["signal"]["spurious_signal_file_status"], "incomplete")
        self.assertEqual(names(out)["spurious-signal-measured"]["result"], "fail")

    def test_failed_scan(self):
        from core.stats import nonparametric as NP
        nb = load_script("nonparametric_background")
        old = dict(NP.GRID_POINTS)
        NP.GRID_POINTS["gp"] = 2                      # a two-point grid is never resolved
        try:
            code, spur = cli(nb, "spurious-signal", template_doc(), "--method", "gp")
        finally:
            NP.GRID_POINTS.update(old)
        self.assertEqual((code, spur["status"]), (1, "failed"))
        code, out = self.fit_with(nb, spur)
        self.assertEqual((code, out["status"]), (3, "incomplete"))
        self.assertIsNone(out["signal"]["total_error"])


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class KdeCli(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.nb = load_script("nonparametric_background")
        rng = np.random.default_rng(31)
        cls.events = rng.exponential(1.0, 2000)
        cls.events = cls.events[cls.events < 5.0].tolist()
        cls.edges = [0.25 * i for i in range(21)]

    def test_reflection_and_mass(self):
        code, out = cli(self.nb, "kde", {"events": self.events, "edges": self.edges}, "--seed", "1",
                        "--resamples", "60")
        self.assertEqual(code, 0)
        self.assertAlmostEqual(sum(out["expected"]), len(self.events), delta=1e-6)
        self.assertEqual(names(out)["boundary-corrected"]["result"], "pass")
        self.assertEqual(len(out["covariance"]), 20)

    def test_warnings_and_refusal(self):
        code, out = cli(self.nb, "kde", {"events": self.events, "edges": self.edges}, "--seed", "1",
                        "--resamples", "60", "--boundary", "none", "--bandwidth", "1.0")
        self.assertEqual(code, 0)
        warned = {w.split(":")[0] for w in out["warnings"]}
        self.assertTrue({"boundary-corrected", "smoothing-bias-small", "enough-resamples"} <= warned, warned)
        self.assertLess(sum(out["expected"]), len(self.events))     # mass lost beyond the edges
        code, out = cli(self.nb, "kde", {"events": self.events, "edges": self.edges}, "--seed", "1",
                        "--resamples", "60", "--signal-width", "1.0")
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["bandwidth-vs-signal-width"]["result"], "fail")


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Metamorphic(unittest.TestCase):
    def test_amplitude_scaling(self):
        nb = load_script("nonparametric_background")
        y = spectrum(4)
        outs = []
        # with the log-quadratic reference r scales by c and the scaled spectrum is unchanged: the default amplitude
        # scale (computed in the scaled space) and every hyperparameter are invariant
        for c in (1.0, 3.0):
            tdoc = {"edges": EDGES, "template": [c * v for v in bkg()], "data_variance": [c * c * v for v in bkg()],
                    "signal_width": 2.0, "masses": [122.0, 130.0, 138.0], "threshold": THRESHOLD}
            _, spur = cli(nb, "spurious-signal", tdoc, "--method", "gp")
            doc = {"edges": EDGES, "y": [c * v for v in y], "kind": "values",
                   "variance": [c * c * v for v in bkg()], "signal": SIGNAL}
            code, out = cli(nb, "gp-fit", doc, "--spurious-signal", "@s.json", files={"s.json": spur})
            self.assertEqual(code, 0, out)
            outs.append(out["signal"])
        for k in ("yield", "error", "spurious_systematic"):
            # exact invariance up to floating point (measured about 3e-8 relative; review r1 N3)
            self.assertAlmostEqual(outs[1][k], 3.0 * outs[0][k], delta=1e-6 * abs(3.0 * outs[0][k]) + 1e-9)


@unittest.skipIf(np is None, "NumPy and SciPy are needed")
class Ledger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        nb = load_script("nonparametric_background")
        code, out = cli(nb, "kde", {"events": list(np.random.default_rng(2).uniform(0, 1, 300)),
                                    "edges": [0.1 * i for i in range(11)]}, "--seed", "1", "--resamples", "60",
                        "--boundary", "none")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-5 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["b"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod5-ledger",
                            objective="MOD-5", created="2026-12-10")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["boundary-corrected"]["action"], "warned")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "nonparametric_background.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])


if __name__ == "__main__":
    unittest.main()
