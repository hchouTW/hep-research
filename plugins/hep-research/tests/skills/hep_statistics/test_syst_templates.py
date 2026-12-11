"""skills/hep-statistics/scripts/syst_templates.py (hep-statistics MOD-2): handling of systematic templates.

Four-part set (spec Part B section 7.1):
- oracle: the code4p undershoot of the spec (nominal 1, up 15, down 0.5: -0.111 at theta = -1/3), the single-histosys
  threshold (down 0.05: up 11 stays positive, up 12 does not), the additive sum of two histosys shifts, normsys code0
  extrapolation; a degree-1 smoothing of an exactly linear variation returns it unchanged; average, mirror and
  larger-side templates by formula; the correlated decorrelation equals the hand-built shape-limit input and the rho
  scan ends equal the all-correlated and all-uncorrelated alternatives; vertical morphing at a template point returns
  the template; moment and horizontal morphing of Gaussian peaks with linear mean and width close; the quadratic
  (EFT) basis recovers b, I and Q exactly;
- coverage: the interval coverage of fits on template sets built by decorrelate and prune is the preregistered study
  docs/dev/hep-statistics-plan/studies/MOD-2/ (development record; source repository only), run as batch jobs; not
  claimed here;
- negative benchmarks: undeclared interpolation, a bound without its declaration, observed-data pruning decisions
  without the declaration, a target outside the template points, a missing era_correlation and a channel correlation
  are rejected (exit 2); averaging a one-sided variation is refused (exit 1); a mirrored template below 0, an
  expected yield <= 0 in a fit and the vertical morphing of a moving peak fail (exit 1); two template points give no
  closure (exit 3); a smoothing that removes a real step routes to the raw templates; a pruning that moves the POI
  routes to the full set;
- label and ledger: the ledger reaches result_artifact.py and the publication gate summary; the contract equals the
  generated table and passes tool_contract.check.
Acceptance (spec 6.4 MOD-2, every treatment has a "with versus without" comparison test): WithVersusWithout.
All inputs SYNTHETIC.
"""
import contextlib
import copy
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
from core.stats import likelihood_limits as ll  # noqa: E402

SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
ENTRY = "skills/hep-statistics/scripts/syst_templates.py"
OPERATIONS = ("fit", "positivity", "smooth", "symmetrize", "prune", "decorrelate", "morph")


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"mod2_{name}", SCRIPTS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


TOOL = load_script("syst_templates")


def cli(op, doc, *extra, appl=None, spec=None):
    with tempfile.TemporaryDirectory() as td:
        argv = [op, "--input", str(Path(td) / "in.json"), *extra]
        (Path(td) / "in.json").write_text(json.dumps(doc))
        if appl is not None:
            (Path(td) / "appl.json").write_text(json.dumps(appl))
            argv += ["--applicability", str(Path(td) / "appl.json")]
        if spec is not None:
            (Path(td) / "spec.json").write_text(json.dumps(spec))
            argv += ["--measurement-spec", str(Path(td) / "spec.json")]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = TOOL.main(argv)
    return code, json.loads(buf.getvalue())


def names(out):
    return {i["name"]: i for i in out["assumption_ledger"]}


def declare(*names_):
    return {"declarations": [{"name": n, "justification": "synthetic test"} for n in names_]}


B = [50.0, 40.0, 30.0, 22.0, 15.0, 10.0]
S = [2.0, 6.0, 8.0, 5.0, 2.0, 1.0]


def template_set(jes_up=None, jes_down=None, extra=()):
    up = jes_up or [b * (1 + 0.06 * (k - 2)) for k, b in enumerate(B)]
    down = jes_down or [b * (1 - 0.06 * (k - 2)) for k, b in enumerate(B)]
    nuis = [{"name": "bnorm", "kind": "background_norm", "hi": 1.05, "lo": 0.95, "interpolation": "code4"},
            {"name": "jes", "kind": "background_shape", "interpolation": "code4p", "up": up, "down": down,
             "up_err": [0.02 * b for b in B], "down_err": [0.02 * b for b in B]}]
    nuis += list(extra)
    return {"bins": [{"n": int(round(b + s)), "b": b, "s": s} for b, s in zip(B, S)], "nuisances": nuis}


TINY = {"name": "tiny", "kind": "background_shape", "interpolation": "code0",
        "up": [b * 1.0005 for b in B], "down": [b * 0.9995 for b in B]}


def one_bin(up, down, code="code4p"):
    return {"bins": [{"n": 1, "b": 1.0, "s": 1.0}],
            "nuisances": [{"name": "x", "kind": "background_shape", "interpolation": code, "up": [up], "down": [down]}]}


def eras_doc(corr="partial", rho=0.5, with_corr=True):
    eras = {"e1": {"bins": [{"n": 60, "b": 55.0, "s": 5.0}, {"n": 40, "b": 35.0, "s": 6.0}]},
            "e2": {"bins": [{"n": 70, "b": 65.0, "s": 6.0}, {"n": 45, "b": 42.0, "s": 7.0}]}}
    s = {"name": "jes", "kind": "background_shape", "interpolation": "code0",
         "up": {e: [x["b"] * 1.08 for x in v["bins"]] for e, v in eras.items()},
         "down": {e: [x["b"] * 0.93 for x in v["bins"]] for e, v in eras.items()}}
    if with_corr:
        s["era_correlation"] = corr
    if corr == "partial":
        s["rho"] = rho
    return {"eras": eras, "systematics": [s]}


EDGES = [60.0 + 2.0 * i for i in range(61)]


def peak(m, n_events=1000.0):
    d = NormalDist(m, 5.0 + 0.02 * (m - 100.0))
    return [n_events * (1 + 0.002 * (m - 100.0)) * (d.cdf(b) - d.cdf(a)) for a, b in zip(EDGES, EDGES[1:])]


def morph_doc(masses=(100.0, 110.0, 120.0, 130.0, 140.0)):
    return {"parameter": "mass", "edges": EDGES, "templates": [{"value": m, "counts": peak(m), "unweighted": True}
                                                               for m in masses]}


EFT_B, EFT_I, EFT_Q = [100.0, 80.0, 60.0, 40.0], [5.0, 8.0, 10.0, 12.0], [1.0, 2.0, 3.0, 5.0]


def eft_doc(cs=(-2.0, -1.0, 0.0, 1.0, 2.0)):
    return {"parameter": "cW", "edges": [0.0, 1.0, 2.0, 3.0, 4.0],
            "templates": [{"value": c, "counts": [b + c * i + c * c * q for b, i, q in zip(EFT_B, EFT_I, EFT_Q)],
                           "unweighted": True} for c in cs]}


class Positivity(unittest.TestCase):
    def test_code4p_undershoot_of_the_spec(self):
        code, out = cli("positivity", one_bin(15.0, 0.5), "--range", "1")
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "failed")
        entry = out["scan"]["per_nuisance"][0]["bins"][0]
        self.assertAlmostEqual(entry["min_content"], -1.0 / 9.0, places=6)
        self.assertAlmostEqual(entry["at_theta"], -1.0 / 3.0, places=4)
        # the largest safe box ends where the polynomial first reaches 0 (dense evaluation)
        a = out["safe_symmetric_bound"]
        first = next(-t / 1e5 for t in range(1, 100000) if 1 + ll._interp_shape(-t / 1e5, 1, 15, 0.5, "code4p") <= 0)
        self.assertAlmostEqual(a, -first, places=4)

    def test_single_histosys_threshold(self):
        self.assertEqual(cli("positivity", one_bin(11.0, 0.05), "--range", "1")[0], 0)
        self.assertEqual(cli("positivity", one_bin(12.0, 0.05), "--range", "1")[0], 1)

    def test_additive_sum_even_inside_unit_range(self):
        doc = {"bins": [{"n": 1, "b": 1.0, "s": 1.0}],
               "nuisances": [{"name": n, "kind": "background_shape", "interpolation": "code0", "up": [1.4],
                              "down": [0.4]} for n in ("a", "b")]}
        code, out = cli("positivity", doc, "--range", "1")
        self.assertEqual(code, 1)
        self.assertEqual(out["scan"]["per_nuisance"][0]["bins"], [])      # each alone stays positive
        self.assertAlmostEqual(out["scan"]["joint_non_positive"][0]["min_content"], -0.2, places=12)

    def test_normsys_code0_extrapolation(self):
        doc = {"bins": [{"n": 1, "b": 1.0, "s": 1.0}],
               "nuisances": [{"name": "n", "kind": "background_norm", "hi": 1.3, "lo": 0.7, "interpolation": "code0"}]}
        code, out = cli("positivity", doc)
        self.assertEqual(code, 1)
        self.assertAlmostEqual(out["scan"]["per_nuisance"][0]["min_factor"]["value"], 1 - 5 * 0.3, places=12)
        self.assertAlmostEqual(out["safe_symmetric_bound"], 1 / 0.3, places=6)
        doc["nuisances"][0]["interpolation"] = "code4"
        self.assertEqual(cli("positivity", doc)[0], 0)

    def test_declared_bound_needs_its_declaration_and_is_ledgered(self):
        code, out = cli("positivity", one_bin(15.0, 0.5), "--nuisance-bound", "0.2")
        self.assertEqual(code, 2)
        self.assertIn("nuisance-bound", out["error"])
        code, out = cli("positivity", one_bin(15.0, 0.5), "--nuisance-bound", "0.2", appl=declare("nuisance-bound"))
        self.assertEqual(code, 0)
        item = names(out)["nuisance-bound-declared"]
        self.assertEqual((item["result"], item["action"]), ("not-checked", "declared"))

    def test_guard_fails_a_fit_that_evaluates_a_negative_yield(self):
        doc = {"bins": [{"n": 0, "b": 1.0, "s": 0.0}, {"n": 5, "b": 2.0, "s": 3.0}],
               "nuisances": [{"name": "x", "kind": "background_shape", "interpolation": "code4p",
                              "up": [15.0, 2.0], "down": [0.5, 2.0]}]}
        code, out = cli("fit", doc, "--compare-on", "observed")
        self.assertEqual(code, 1)
        self.assertGreater(out["guard"]["non_positive"], 0)
        self.assertEqual(names(out)["expected-yield-positive"]["result"], "fail")
        code, out = cli("fit", doc, "--compare-on", "observed", "--nuisance-bound", "0.2",
                        appl=declare("nuisance-bound"))
        self.assertEqual(out["guard"]["non_positive"], 0)
        self.assertEqual(names(out)["expected-yield-positive"]["result"], "pass")

    def test_guard_flags_a_non_positive_total_below_zero_mu(self):
        """r1 B1: with --poi-lower < 0 only the total mu s + b goes <= 0; the guard must report it."""
        doc = {"bins": [{"n": 0, "b": 1.0, "s": 10.0}, {"n": 0, "b": 1.0, "s": 10.0}],
               "nuisances": [{"name": "x", "kind": "background_shape", "interpolation": "code0",
                              "up": [1.1, 1.1], "down": [0.9, 0.9]}]}
        code, out = cli("fit", doc, "--compare-on", "observed", "--poi-lower", "-5")
        self.assertEqual(code, 1)
        self.assertGreater(out["guard"]["non_positive"], 0)
        self.assertEqual(names(out)["expected-yield-positive"]["result"], "fail")
        self.assertIn("total", [b.get("sample") for b in out["guard"]["first"]["bins"]])
        # mu >= 0 (the default bound) keeps the total positive here
        code, out = cli("fit", doc, "--compare-on", "observed")
        self.assertEqual(out["guard"]["non_positive"], 0)

    def test_guard_flags_a_non_positive_normalization_factor(self):
        """r1 B1 (P11): a sigma normalization factor <= 0 times a negative shifted content is positive; flagged."""
        doc = {"bins": [{"n": 1, "b": 1.0, "s": 1.0}],
               "nuisances": [{"name": "n", "kind": "background_norm", "sigma": 0.5},
                             {"name": "x", "kind": "background_shape", "interpolation": "code0", "up": [2.0],
                              "down": [0.0]}]}
        ts = TOOL.TemplateSet(doc)
        bad = TOOL.Guard(ts, None).bad_bins([-2.0, -3.0], 0.0)
        self.assertIn({"bin": "all", "factor": "n", "value": 0.0}, bad)

    def test_undeclared_interpolation_is_rejected(self):
        doc = one_bin(1.2, 0.8)
        del doc["nuisances"][0]["interpolation"]
        code, out = cli("fit", doc)
        self.assertEqual(code, 2)
        self.assertIn("interpolation-declared", out["error"])


class Smoothing(unittest.TestCase):
    def test_linear_variation_is_unchanged_by_degree_one(self):
        code, out = cli("smooth", template_set(), "--nuisance", "jes", "--method", "poly", "--degree", "1")
        self.assertEqual(code, 0, out)
        j = out["shape_input"]["nuisances"][1]
        for a, b in zip(j["up"], template_set()["nuisances"][1]["up"]):
            self.assertAlmostEqual(a, b, places=9)
        self.assertLess(out["nuisances"][0]["sides"]["up"]["chi2"], 1e-12)
        self.assertEqual(out["nuisances"][0]["method"], "poly")
        self.assertEqual(out["nuisances"][0]["parameters"], {"degree": 1})

    def test_kernel_rows_are_normalized(self):
        s = TOOL._kernel_smoother(6, 1.5, [1.0, 2.0, 1.0, 3.0, 1.0, 1.0])
        for row in s:
            self.assertAlmostEqual(sum(row), 1.0, places=14)

    def test_a_real_step_is_kept_raw(self):
        up = [b * (1.10 if k >= 3 else 1.0) for k, b in enumerate(B)]
        down = [b * (0.90 if k >= 3 else 1.0) for k, b in enumerate(B)]
        doc = template_set(up, down)
        doc["nuisances"][1]["up_err"] = doc["nuisances"][1]["down_err"] = [0.002 * b for b in B]
        code, out = cli("smooth", doc, "--nuisance", "jes", "--method", "poly", "--degree", "0")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["nuisances"][0]["adopted"], "raw")
        item = names(out)["smoothing-keeps-shape"]
        self.assertEqual((item["result"], item["action"], item["method_switched_to"]), ("fail", "method-switched", "fit"))
        self.assertEqual(out["shape_input"]["nuisances"][1]["up"], up)

    def test_several_nuisances_record_one_item_with_the_worst_outcome(self):
        """r1 C1: the ledger keeps one item per condition; a route must not depend on the order of --nuisance."""
        step_up = [b * (1.10 if k >= 3 else 1.0) for k, b in enumerate(B)]
        step_dn = [b * (0.90 if k >= 3 else 1.0) for k, b in enumerate(B)]
        res = {"name": "res", "kind": "background_shape", "interpolation": "code0", "up": step_up, "down": step_dn,
               "up_err": [0.002 * b for b in B], "down_err": [0.002 * b for b in B]}
        for order in ("jes,res", "res,jes"):
            code, out = cli("smooth", template_set(extra=[res]), "--nuisance", order, "--method", "poly",
                            "--degree", "1")
            item = names(out)["smoothing-keeps-shape"]
            self.assertEqual((item["result"], item["action"]), ("fail", "method-switched"), order)
            self.assertEqual(item["evidence"]["value"]["kept_raw"], ["res"])
            adopted = {e["name"]: e["adopted"] for e in out["nuisances"]}
            self.assertEqual(adopted, {"jes": "smoothed", "res": "raw"})

    def test_non_positive_smoothed_template_fails(self):
        """r1 C2: a smoothed content <= 0 is a tool outcome (failed, ledgered), not a rejected input."""
        rel = [0.0, -0.3, -0.6, -0.9, -0.95, -0.98]
        down = [b * (1 + r) for b, r in zip(B, rel)]
        up = [b * (1 - r) for b, r in zip(B, rel)]
        doc = template_set(up, down)
        doc["nuisances"][1]["up_err"] = doc["nuisances"][1]["down_err"] = [0.5 * b for b in B]
        code, out = cli("smooth", doc, "--nuisance", "jes", "--method", "poly", "--degree", "1")
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(names(out)["template-nonnegative"]["result"], "fail")
        self.assertNotIn("comparison", out)

    def test_errors_are_required(self):
        doc = template_set()
        del doc["nuisances"][1]["up_err"]
        self.assertEqual(cli("smooth", doc, "--nuisance", "jes", "--method", "kernel")[0], 2)


class Symmetrization(unittest.TestCase):
    def test_average_formula(self):
        up = [b + 3.0 for b in B]
        down = [b - 1.0 for b in B]
        code, out = cli("symmetrize", template_set(up, down), "--nuisance", "jes", "--method", "average")
        self.assertEqual(code, 0, out)
        j = out["shape_input"]["nuisances"][1]
        self.assertEqual(j["up"], [b + 2.0 for b in B])
        self.assertEqual(j["down"], [b - 2.0 for b in B])

    def test_larger_side_is_chosen_for_the_whole_template(self):
        up = [b + (3.0 if k == 0 else 0.1) for k, b in enumerate(B)]      # up larger in one bin only
        down = [b - (0.5 if k == 0 else 1.0) for k, b in enumerate(B)]    # down larger in total
        code, out = cli("symmetrize", template_set(up, down), "--nuisance", "jes", "--method", "larger-side",
                        appl=declare("symmetric-effect"))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["nuisance"]["larger_side"], "down")
        j = out["shape_input"]["nuisances"][1]
        self.assertEqual(j["down"], down)
        self.assertEqual(j["up"], [2 * b - d for b, d in zip(B, down)])
        self.assertEqual(names(out)["symmetric-effect"]["action"], "declared")

    def test_mirroring_without_declaration_warns(self):
        code, out = cli("symmetrize", template_set(), "--nuisance", "jes", "--method", "mirror-up")
        self.assertEqual(code, 0)
        self.assertEqual(names(out)["symmetric-effect"]["action"], "warned")

    def test_same_direction_variation_is_refused_for_average(self):
        up = [b * 1.05 for b in B]
        down = [b * 1.03 for b in B]
        code, out = cli("symmetrize", template_set(up, down), "--nuisance", "jes", "--method", "average")
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(names(out)["variation-two-sided"]["result"], "fail")
        self.assertNotIn("shape_input", out)

    def test_one_sided_variation_is_refused_for_average(self):
        """r1 B2: down = nominal (a truly one-sided variation) would be halved by averaging."""
        up = [b * 1.10 for b in B]
        code, out = cli("symmetrize", template_set(up, list(B)), "--nuisance", "jes", "--method", "average")
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "refused")
        self.assertEqual(out["nuisance"]["smaller_side_share"], 0.0)
        self.assertEqual(names(out)["variation-not-one-sided"]["result"], "fail")
        self.assertNotIn("shape_input", out)
        code, out = cli("symmetrize", template_set(up, list(B)), "--nuisance", "jes", "--method", "one-sided")
        self.assertEqual(code, 0, out)

    def test_zero_mirror_fails(self):
        """r1 N4: a mirrored content of exactly 0 where the nominal is > 0 is not a template."""
        up = [b * (2.0 if k == 2 else 1.01) for k, b in enumerate(B)]
        down = [b * 0.99 for b in B]
        code, out = cli("symmetrize", template_set(up, down), "--nuisance", "jes", "--method", "mirror-up",
                        appl=declare("symmetric-effect"))
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["template-nonnegative"]["evidence"], {"bins": [2]})

    def test_negative_mirror_fails_and_is_never_clipped(self):
        up = [b * (3.5 if k == 5 else 1.01) for k, b in enumerate(B)]
        down = [b * 0.99 for b in B]
        code, out = cli("symmetrize", template_set(up, down), "--nuisance", "jes", "--method", "mirror-up",
                        appl=declare("symmetric-effect"))
        self.assertEqual(code, 1)
        self.assertEqual(out["shape_input"]["nuisances"][1]["down"][5], 2 * B[5] - up[5])
        self.assertLess(out["shape_input"]["nuisances"][1]["down"][5], 0)

    def test_two_point_rules(self):
        doc = template_set()
        doc["nuisances"][1]["two_point"] = True
        self.assertEqual(cli("symmetrize", doc, "--nuisance", "jes", "--method", "average")[0], 2)
        code, out = cli("symmetrize", doc, "--nuisance", "jes", "--method", "one-sided")
        self.assertEqual(code, 0, out)
        self.assertEqual(out["shape_input"]["nuisances"][1]["down"], B)


class Pruning(unittest.TestCase):
    def test_tiny_nuisance_is_pruned_and_large_ones_kept(self):
        code, out = cli("prune", template_set(extra=[TINY]))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["candidates"], ["tiny"])
        self.assertEqual(out["adopted"], "pruned")
        self.assertEqual([d["name"] for d in out["shape_input"]["nuisances"]], ["bnorm", "jes"])
        imp = {i["name"]: i["impact_over_sigma"] for i in out["impacts"]}
        self.assertGreater(imp["bnorm"], 0.1)

    def test_pruning_that_moves_the_poi_routes_to_the_full_set(self):
        appl = {"overrides": [{"condition": "pruning-poi-change", "value": 1e-9, "justification": "force the route"}]}
        code, out = cli("prune", template_set(extra=[TINY]), "--compare-on", "observed", appl=appl)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["adopted"], "full")
        self.assertEqual(len(out["shape_input"]["nuisances"]), 3)
        item = names(out)["pruning-poi-change"]
        self.assertEqual((item["action"], item["method_switched_to"]), ("method-switched", "fit"))

    def test_observed_decisions_need_the_declaration(self):
        self.assertEqual(cli("prune", template_set(), "--decision-data", "observed")[0], 2)
        code, out = cli("prune", template_set(), "--decision-data", "observed",
                        appl=declare("pruning-frozen-before-unblinding"))
        self.assertEqual(code, 0, out)

    def test_correlation_rows_are_removed(self):
        doc = template_set(extra=[TINY])
        doc["correlation"] = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.3], [0.0, 0.3, 1.0]]
        self.assertEqual(TOOL.without(doc, ["tiny"])["correlation"], [[1.0, 0.0], [0.0, 1.0]])


class Decorrelation(unittest.TestCase):
    def test_correlated_scheme_equals_the_hand_built_input(self):
        doc = eras_doc("correlated")
        code, out = cli("decorrelate", doc)
        self.assertEqual(code, 0, out)
        bins = doc["eras"]["e1"]["bins"] + doc["eras"]["e2"]["bins"]
        self.assertEqual(out["shape_input"]["bins"], bins)
        self.assertEqual(out["shape_input"]["nuisances"][0]["up"], [x["b"] * 1.08 for x in bins])
        self.assertEqual(len(out["shape_input"]["nuisances"]), 1)

    def test_uncorrelated_and_partial(self):
        code, out = cli("decorrelate", eras_doc("partial", 0.5))
        self.assertEqual(code, 0, out)
        si = out["shape_input"]
        self.assertEqual([d["name"] for d in si["nuisances"]], ["jes[e1]", "jes[e2]"])
        self.assertEqual(si["nuisances"][0]["up"][2:], [65.0, 42.0])     # e2 bins untouched by jes[e1]
        self.assertEqual(si["correlation"], [[1.0, 0.5], [0.5, 1.0]])
        scan = {r["rho"]: r for r in out["rho_scans"]["jes"]}
        self.assertEqual(scan[0.5]["change"], 0.0)
        self.assertEqual(scan[0.0]["with"], out["alternatives"]["all-uncorrelated"]["with"])
        self.assertEqual(scan[1.0]["with"], out["alternatives"]["all-correlated"]["with"])
        s = [scan[r]["with"]["sigma_mu"] for r in sorted(scan)]
        self.assertEqual(s, sorted(s))      # a positively correlated background shift widens sigma_mu

    def test_era_correlation_from_the_measurement_spec(self):
        spec = {"extension": {"systematics": [{"name": "jes", "source": "x", "effect": "shape", "applied_via": "y",
                                               "era_correlation": "uncorrelated"}]}}
        code, out = cli("decorrelate", eras_doc("uncorrelated", with_corr=False), spec=spec)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["schemes"], {"jes": "uncorrelated"})
        self.assertEqual(names(out)["era-correlation-declared"]["evidence"]["jes"]["source"], "measurement spec")

    def test_rejections(self):
        code, out = cli("decorrelate", eras_doc(with_corr=False))
        self.assertEqual(code, 2)
        self.assertIn("era_correlation", out["error"])
        doc = eras_doc("correlated")
        doc["channel_correlation"] = {}
        self.assertEqual(cli("decorrelate", doc)[0], 2)


class Morphing(unittest.TestCase):
    def test_vertical_at_a_template_point_is_the_template(self):
        code, out = cli("morph", morph_doc(), "--target", "120", "--method", "vertical")
        for a, b in zip(out["morphed"], peak(120.0)):
            self.assertAlmostEqual(a, b, places=9)

    def test_moment_and_horizontal_close_on_moving_peaks(self):
        for method in ("moment", "horizontal"):
            code, out = cli("morph", morph_doc(), "--target", "115", "--method", method)
            self.assertEqual(code, 0, (method, out["status"]))
            self.assertEqual(names(out)["morphing-closure"]["result"], "pass")
            exact = peak(115.0)
            dev = max(abs(a - b) for a, b in zip(out["morphed"], exact)) / max(exact)
            self.assertLess(dev, 0.02, method)
            self.assertAlmostEqual(sum(out["morphed"]), sum(exact), delta=1e-6 * sum(exact))

    def test_vertical_morphing_of_a_moving_peak_fails_closure(self):
        code, out = cli("morph", morph_doc(), "--target", "115", "--method", "vertical")
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["morphing-closure"]["result"], "fail")

    def test_quadratic_basis_is_exact_and_feeds_eft_scan(self):
        code, out = cli("morph", eft_doc(), "--target", "0.5", "--method", "quadratic")
        self.assertEqual(code, 0, out)
        eft = out["eft_scan_input"]
        for got, want in ((eft["b"], EFT_B), (eft["I"][0], EFT_I), (eft["Q"][0][0], EFT_Q)):
            for a, b in zip(got, want):
                self.assertAlmostEqual(a, b, places=9)
        for a, (b, i, q) in zip(out["morphed"], zip(EFT_B, EFT_I, EFT_Q)):
            self.assertAlmostEqual(a, b + 0.5 * i + 0.25 * q, places=9)

    def test_two_coefficient_basis(self):
        pts = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1)]

        def nu(c1, c2):
            return [10 + 2 * c1 - c2 + 0.5 * c1 * c1 + 0.3 * c1 * c2 + 0.2 * c2 * c2]
        doc = {"edges": [0.0, 1.0], "templates": [{"value": [a, b], "counts": nu(a, b), "unweighted": True}
                                                  for a, b in pts]}
        code, out = cli("morph", doc, "--target", "0.5,0.5", "--method", "quadratic")
        self.assertEqual(code, 0, out)
        self.assertAlmostEqual(out["morphed"][0], nu(0.5, 0.5)[0], places=9)
        self.assertAlmostEqual(out["eft_scan_input"]["Q"][0][1][0], 0.15, places=9)

    def test_two_coefficient_target_outside_the_hull_is_rejected(self):
        """r1 N6: (1, -1) is inside the bounding box of the points but outside their convex hull."""
        pts = [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1)]
        doc = {"edges": [0.0, 1.0], "templates": [{"value": [a, b], "counts": [10.0 + a + b], "unweighted": True}
                                                  for a, b in pts]}
        self.assertEqual(cli("morph", doc, "--target", "1,-1", "--method", "quadratic")[0], 2)
        self.assertEqual(cli("morph", doc, "--target", "0.5,0.5", "--method", "quadratic")[0], 0)

    def test_negative_benchmarks(self):
        self.assertEqual(cli("morph", morph_doc(), "--target", "150", "--method", "moment")[0], 2)
        code, out = cli("morph", morph_doc((100.0, 120.0)), "--target", "110", "--method", "moment")
        self.assertEqual(code, 3)
        self.assertEqual(names(out)["closure-point-available"]["result"], "fail")
        code, out = cli("morph", eft_doc((-1.0, 0.0, 1.0)), "--target", "0.5", "--method", "quadratic")
        self.assertEqual(code, 3)
        doc = morph_doc()
        del doc["templates"][0]["unweighted"]
        self.assertEqual(cli("morph", doc, "--target", "115", "--method", "moment")[0], 2)

    def test_quadratic_undershoot_fails(self):
        doc = {"edges": [0.0, 1.0], "templates": [{"value": c, "counts": [(c - 0.5) ** 2 - 0.05],
                                                   "errors": [0.1]} for c in (-1.0, 0.0, 1.0, 2.0)]}
        code, out = cli("morph", doc, "--target", "0.5", "--method", "quadratic")
        self.assertEqual(code, 1)
        self.assertEqual(names(out)["expected-yield-positive"]["result"], "fail")


class WithVersusWithout(unittest.TestCase):
    """Spec 6.4 MOD-2 acceptance: every treatment has a with versus without comparison."""

    def test_smoothing(self):
        doc = template_set()
        doc["nuisances"][1]["up"] = [u + (0.4 if k % 2 else -0.4) for k, u in enumerate(doc["nuisances"][1]["up"])]
        code, out = cli("smooth", doc, "--nuisance", "jes", "--method", "poly", "--degree", "1", "--compare-on",
                        "observed")
        c = out["comparison"]
        self.assertNotEqual(c["with"]["mu_hat"], c["without"]["mu_hat"])
        self.assertAlmostEqual(c["delta_mu_over_sigma"],
                               (c["with"]["mu_hat"] - c["without"]["mu_hat"]) / c["without"]["sigma_mu"], places=12)
        raw = cli("fit", doc, "--compare-on", "observed")[1]["result"]
        self.assertAlmostEqual(raw["mu_hat"], c["without"]["mu_hat"], places=12)

    def test_symmetrization(self):
        up = [b * 1.06 for b in B]
        down = [b * 0.98 for b in B]
        doc = template_set(up, down)
        for x, b, sv in zip(doc["bins"], B, S):
            x["n"] = int(round(1.05 * b + sv))     # data that pull the jes nuisance
        code, out = cli("symmetrize", doc, "--nuisance", "jes", "--method", "average", "--compare-on", "observed")
        c = out["comparison"]
        self.assertGreater(abs(c["delta_mu_over_sigma"]), 1e-4)
        self.assertIn("poi-shift-small", names(out))

    def test_pruning(self):
        code, out = cli("prune", template_set(extra=[TINY]), "--compare-on", "observed")
        c = out["comparison"]
        full = cli("fit", template_set(extra=[TINY]), "--compare-on", "observed")[1]["result"]
        self.assertAlmostEqual(c["without"]["mu_hat"], full["mu_hat"], places=12)
        self.assertLess(c["change"], 0.01)

    def test_decorrelation(self):
        code, out = cli("decorrelate", eras_doc("uncorrelated"))
        alt = out["alternatives"]["all-correlated"]
        self.assertGreater(alt["delta_sigma_over_sigma"], 0.0)

    def test_morphing(self):
        code, out = cli("morph", morph_doc(), "--target", "115", "--method", "moment")
        for c in out["closure"]:
            self.assertLess(c["chi2"], 0.01 * c["without_morphing"]["chi2"])


class Ledger(unittest.TestCase):
    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        code, out = cli("symmetrize", template_set(), "--nuisance", "jes", "--method", "mirror-up")
        ra = load_script("result_artifact")
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (MOD-2 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["observed"], backend=None, poi=["mu"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="mod2-ledger",
                            objective="MOD-2", created="2026-12-11")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["symmetric-effect"]["action"], "warned")

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "syst_templates.json").read_text())
        table = ap.table()["entries"][ENTRY]
        self.assertEqual(sorted(table), sorted(OPERATIONS))
        for o in contract["operations"]:
            self.assertEqual(o["applicability"], table[o["operation_id"]])
        from contracts.tool_contract import check
        res = check(contract, help_check=False)
        self.assertEqual(res["status"], "pass", res["findings"])

    def test_the_shape_input_runs_in_shape_limit_unchanged(self):
        code, out = cli("prune", template_set(extra=[TINY]))
        doc = copy.deepcopy(out["shape_input"])
        for d in doc["nuisances"]:
            d.pop("up_err", None)
            d.pop("down_err", None)
        res = ll.shape_limit(doc, 0.95, 0, 1)
        self.assertEqual(res["status"], "ok")


if __name__ == "__main__":
    unittest.main()
