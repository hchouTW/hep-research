"""R1 acceptance (hep-statistics R1b): existing tool models agree with an independent builtin implementation of the
same model-spec/1 document (task spec Part B section 4 R1; design R1a-design.md section 8, items 1-3 and 9).

Acceptance models (each compared between two independent evaluation paths, D13; registered here before any run):
  M1  likelihood-limits-shape (likelihood_limits._ShapeModel through its adapter) vs builtin binned-poisson: one
      channel, 3 bins, signal with a lumi normalization (hi/lo, code4) and a background normalization (hi/lo, code4),
      Gaussian constraints; parameters mu, lumi, bnorm (k = 3);
  M2  template-fit naive (template_fit._ll_naive) vs builtin binned-poisson: 4 bins, 2 templates with their MC
      counts; parameters y_sig, y_bkg (k = 2);
  M3  template-fit bb (template_fit._ll_bb) vs builtin binned-poisson-bb, same card and MC counts (k = 2);
  M4  covariance-fit line (covariance_fit fit's plain chi2, through its adapter) vs builtin gaussian-chi2/line:
      6 correlated points (k = 2);
  M5  covariance-fit broken-power-law vs builtin gaussian-chi2/broken-power-law: 8 correlated points (k = 4).
Registered rules (none relaxed; A2 point 7):
  1. Delta NLL: points = the MLE, +-1 sigma and +-3 sigma along each parameter (4k + 1), then points drawn uniformly in
     the box MLE +- 3 sigma with random.Random(20261207) until there are 20 in all; theta_ref = the MLE (of the old
     implementation); |dNLL_new - dNLL_old| <= 1e-8 + 1e-12 M, M = the largest magnitude() of the two implementations at
     theta and theta_ref. Every builtin's normalization is analytic, so the integration term is 0. Statistical floor:
     the tolerance must be <= 0.005 at every point. Sigma: sqrt of the diagonal of the inverse Hessian of the old NLL
     at the old MLE (central differences).
  1b. Constant terms across data: [NLL(theta, D1) - NLL(theta, D2)] agrees between the paths (same tolerance) after
     adding back the declared dropped terms (ln n! when the declaration names it), at the MLE and two other points;
     a copy that declares constants "full" while dropping ln n! fails it.
  2. Negative control per model: the builtin path with one yield (or one data value) times 1.01 exceeds the
     tolerance at >= 1 point.
  3. MLE: |theta_hat_new - theta_hat_old| <= 0.01 sigma_i per parameter (old MLE from the tool's own fit, twin from
     newton_fit on the builtin, started at the builtin's own init); M1 compares the 68.27% profile-interval endpoints
     of mu within 0.01 sigma, M4 those of the slope b (added after the step-8 review).
Added after the step-8 review (2026-12-07; rules 1-3 unchanged): one extra point per lower-bounded parameter on its
bound (rule 1); template_fit's Barlow-Beeston likelihood is discontinuous at a yield of exactly 0, so M3 asserts the
adapter's refusal there (+inf) and compares at the tool's clamp 1e-9.
  9. Independence: core/stats/model_spec.py imports none of likelihood_limits, template_fit, covariance_fit,
     broken_power_law.
All inputs SYNTHETIC. Float64 throughout (asserted).
"""
import ast
import copy
import math
import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from core.stats import model_adapters  # noqa: E402,F401  (registers likelihood-limits-shape and template-fit)
from core.stats import model_spec as ms  # noqa: E402
from core.stats.fit_diagnostics import newton_fit  # noqa: E402

try:
    import numpy as np
    sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
    import covariance_fit as cov_fit  # noqa: E402  (registers covariance-fit)
except ImportError:  # pragma: no cover
    np = cov_fit = None

SEED = 20261207
N_POINTS = 20
FLOOR = 0.005


def tolerance(m_values) -> float:
    return 1e-8 + 1e-12 * max(m_values)


def hessian(f, x, steps):
    k = len(x)
    h = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i, k):
            def at(si, sj):
                z = list(x)
                z[i] += si * steps[i]
                z[j] += sj * steps[j]
                return f(z)
            h[i][j] = h[j][i] = (at(1, 1) - at(1, -1) - at(-1, 1) + at(-1, -1)) / (4 * steps[i] * steps[j])
    return h


def sigmas(f, x):
    steps = [1e-4 * max(1.0, abs(v)) for v in x]
    inv = ms._solve_dense  # small dense solves: column by column
    h = hessian(f, x, steps)
    k = len(x)
    cov_cols = [inv(h, [1.0 if r == c else 0.0 for r in range(k)]) for c in range(k)]
    return [math.sqrt(cov_cols[i][i]) for i in range(k)]


def points(mle, sig):
    pts = [list(mle)]
    for i in range(len(mle)):
        for m in (-3, -1, 1, 3):
            z = list(mle)
            z[i] += m * sig[i]
            pts.append(z)
    rng = random.Random(SEED)
    while len(pts) < N_POINTS:
        pts.append([v + (2 * rng.random() - 1) * 3 * s for v, s in zip(mle, sig)])
    return pts


def boundary_points(model, mle):
    """Review item 1 (added after step 8): one extra point per parameter with a lower bound, that parameter on its
    bound and the others at the MLE (a yield of exactly 0 is inside the domain)."""
    out = []
    for i, p in enumerate(model.parameters):
        if p.lower is not None:
            z = list(mle)
            z[i] = p.lower
            out.append(z)
    return out


def worst(old, twin, pts, ref):
    """(max |dNLL_new - dNLL_old| / tolerance, max tolerance) over the points."""
    o_ref, n_ref = old.nll(ref), twin.nll(ref)
    m_ref = [old.magnitude(ref), twin.magnitude(ref)]
    ratio, tmax = 0.0, 0.0
    for th in pts:
        d_old, d_new = old.nll(th) - o_ref, twin.nll(th) - n_ref
        assert isinstance(d_old, float) and isinstance(d_new, float)
        if not (math.isfinite(d_old) and math.isfinite(d_new)):
            ratio = math.inf          # every acceptance point is inside the domain of both paths
            continue
        tol = tolerance(m_ref + [old.magnitude(th), twin.magnitude(th)])
        ratio, tmax = max(ratio, abs(d_new - d_old) / tol), max(tmax, tol)
    return ratio, tmax


def newton_mle(model, x0):
    r = newton_fit(lambda x: model.nll(x), list(x0))
    return r.x


class Case:
    """One acceptance model: old (tool through its adapter), twin (builtin) and a perturbed builtin."""

    def __init__(self, name, old, twin, bad, old_mle):
        self.name, self.old, self.twin, self.bad = name, old, twin, bad
        self.mle = list(old_mle)
        self.sig = sigmas(lambda x: old.nll(x), self.mle)
        self.eval_points = points(self.mle, self.sig)
        self.bound_points = boundary_points(old, self.mle)


# --------------------------------------------------------------------------------------------- model builders
def shape_card():
    return {"poi": "mu", "ensemble": "conditional-fluctuated-aux",
            "channels": [{"name": "sr", "role": "signal-region", "observed": [14, 11, 6]}],
            "samples": [{"name": "sig", "channel": "sr", "yields": [2.0, 4.5, 3.0],
                         "modifiers": [{"type": "poi", "parameter": "mu"},
                                       {"type": "constrained-normalization", "parameter": "lumi", "hi": 1.05, "lo": 0.96}]},
                        {"name": "bkg", "channel": "sr", "yields": [10.0, 6.0, 2.5],
                         "modifiers": [{"type": "constrained-normalization", "parameter": "bnorm", "hi": 1.2, "lo": 0.85}]}],
            "constraints": [{"parameter": "lumi", "kind": "auxiliary-measurement", "aux_id": "lumi-meas", "form": "gaussian"},
                            {"parameter": "bnorm", "kind": "auxiliary-measurement", "aux_id": "bkg-cr", "form": "gaussian"}]}


def with_impl(card, kind, ref, family="binned-poisson", params=None):
    d = copy.deepcopy(card)
    d["schema"] = "model-spec/1"
    d["nll"] = {"family": family, "implementation": {"kind": kind, "ref": ref}, "constants": "theta-free-dropped",
                "dropped_terms": ["ln n!", "ln(sqrt(2 pi)) of the Gaussian constraints"]}
    if params is not None:
        d["parameters"] = params
    return d


SHAPE_PARAMS = [{"name": "mu", "role": "poi", "init": 1.0}, {"name": "lumi", "role": "nuisance", "init": 0.0,
                                                               "constraint": "lumi-meas"},
                {"name": "bnorm", "role": "nuisance", "init": 0.0, "constraint": "bkg-cr"}]


def m1():
    card = shape_card()
    old = ms.from_document(with_impl(card, "adapter", "likelihood-limits-shape", params=SHAPE_PARAMS))
    twin = ms.from_document(with_impl(card, "builtin", "binned-poisson", params=SHAPE_PARAMS))
    bad_card = copy.deepcopy(card)
    bad_card["samples"][1]["yields"][0] *= 1.01
    bad = ms.from_document(with_impl(bad_card, "builtin", "binned-poisson", params=SHAPE_PARAMS))
    tool = old._binding.notes["model"]
    mu, th, _ = tool.glob(tool.n, tool.aux_obs())
    by_name = dict(zip(old._binding.notes["nuisance_names"], th))     # the tool orders its nuisances by sample
    return Case("M1 likelihood-limits-shape", old, twin, bad, [mu] + [by_name[nm] for nm in old.names[1:]])


TEMPLATE_MC = [[40.0, 80.0, 50.0, 30.0], [120.0, 60.0, 30.0, 90.0]]   # raw MC counts per template
TEMPLATE_DATA = [30, 34, 19, 27]


def template_card(mc=TEMPLATE_MC):
    tot = [sum(r) for r in mc]
    return {"poi": "y_sig", "ensemble": "plug-in",
            "channels": [{"name": "sr", "role": "signal-region", "observed": list(TEMPLATE_DATA)}],
            "samples": [{"name": nm, "channel": "sr", "yields": [v / t for v in row],
                         "modifiers": [{"type": "poi" if nm == "sig" else "free-normalization", "parameter": f"y_{nm}"}]}
                        for nm, row, t in zip(("sig", "bkg"), mc, tot)],
            "constraints": []}


TEMPLATE_PARAMS = [{"name": "y_sig", "role": "poi", "init": 50.0, "lower": 0.0},
                   {"name": "y_bkg", "role": "nuisance", "init": 60.0, "lower": 0.0}]


def m2(kind="naive"):
    from core.stats import template_fit as tf
    family = "binned-poisson" if kind == "naive" else "binned-poisson-bb"
    builtin = "binned-poisson" if kind == "naive" else "binned-poisson-bb"
    mc_counts = {"mc_counts": [v for row in TEMPLATE_MC for v in row]}
    card = template_card()
    old = ms.from_document(with_impl(card, "adapter", "template-fit", family, TEMPLATE_PARAMS), dataset=mc_counts)
    twin = ms.from_document(with_impl(card, "builtin", builtin, family, TEMPLATE_PARAMS), dataset=mc_counts)
    bad_card = template_card()
    bad_card["samples"][1]["yields"][0] *= 1.01
    bad_mc = dict(mc_counts) if kind == "naive" else {"mc_counts": [v * (1.01 if i == 4 else 1.0)
                                                                     for i, v in enumerate(mc_counts["mc_counts"])]}
    bad = ms.from_document(with_impl(bad_card, "builtin", builtin, family, TEMPLATE_PARAMS), dataset=bad_mc)
    y, _, _ = tf.fit_yields(list(map(float, TEMPLATE_DATA)), TEMPLATE_MC, [sum(r) for r in TEMPLATE_MC], kind)
    return Case(f"M{2 if kind == 'naive' else 3} template-fit {kind}", old, twin, bad, y)


CHI2_X = {"line": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
          "broken-power-law": [1.0, 1.6, 2.5, 4.0, 6.3, 10.0, 16.0, 25.0]}
CHI2_TRUE = {"line": [1.2, 0.45], "broken-power-law": [math.log(50.0), 2.0, 2.8, math.log(5.0)]}


def chi2_blocks(family):
    x = CHI2_X[family]
    n = len(x)
    pred = ms.chi2_prediction(family, CHI2_TRUE[family], x)
    rng = random.Random(SEED + n)
    err = [0.08 * abs(p) + 0.05 for p in pred]
    corr = [[1.0 if i == j else 0.3 * math.exp(-abs(i - j)) for j in range(n)] for i in range(n)]
    cov = [[corr[i][j] * err[i] * err[j] for j in range(n)] for i in range(n)]
    lower = ms._cholesky([v for row in cov for v in row], n)
    z = [rng.gauss(0.0, 1.0) for _ in range(n)]
    y = [p + sum(lower[i][k] * z[k] for k in range(i + 1)) for i, p in enumerate(pred)]
    return {"x": x, "y": y, "cov": cov}


def chi2_doc(family, kind):
    names = ms.CHI2_FAMILIES[family]
    d = {"schema": "model-spec/1",
         "parameters": [{"name": nm, "role": "poi", "init": v} for nm, v in zip(names, CHI2_TRUE[family])],
         "nll": {"family": "gaussian-chi2", "constants": "theta-free-dropped",
                 "dropped_terms": ["ln det C", "n ln(2 pi) / 2"],
                 "implementation": {"kind": kind, "ref": "covariance-fit" if kind == "adapter" else f"gaussian-chi2/{family}"}},
         "metadata": {"provenance": {"covariance_fit_model": family}}}
    return d


def m_chi2(family):
    blocks = chi2_blocks(family)
    old = ms.from_document(chi2_doc(family, "adapter"), dataset=blocks)
    twin = ms.from_document(chi2_doc(family, "builtin"), dataset=blocks)
    bad_blocks = copy.deepcopy(blocks)
    bad_blocks["y"][2] *= 1.01
    bad = ms.from_document(chi2_doc(family, "builtin"), dataset=bad_blocks)
    start = CHI2_TRUE[family] if family == "broken-power-law" else None
    r = cov_fit.fit(blocks["y"], blocks["cov"], family, blocks["x"], start=start)
    return Case(f"M{4 if family == 'line' else 5} covariance-fit {family}", old, twin, bad, r["theta"])


def cases():
    out = [m1(), m2("naive"), m2("bb")]
    if cov_fit is not None:
        out += [m_chi2("line"), m_chi2("broken-power-law")]
    return out


# ------------------------------------------------------------------------------------------------------- tests
class DeltaNllAgreement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = cases()

    def test_at_least_three_models(self):
        self.assertGreaterEqual(len({c.name.split()[1] for c in self.cases}), 3)

    def test_delta_nll_within_tolerance(self):
        for c in self.cases:
            with self.subTest(model=c.name):
                self.assertEqual(len(c.eval_points), N_POINTS)
                extra = c.bound_points
                if "bb" in c.name:
                    # template_fit._ll_bb is discontinuous at a yield of exactly 0 (it drops the template's MC term
                    # sum (m ln m - m)); its adapter keeps the domain y > 0, the builtin is the continuous limit
                    for th in extra:
                        self.assertEqual(c.old.nll(th), math.inf)
                        self.assertTrue(math.isfinite(c.twin.nll(th)))
                    extra = [[max(v, 1e-9) for v in th] for th in extra]   # the tool's own clamp
                ratio, tmax = worst(c.old, c.twin, c.eval_points + extra, c.mle)
                self.assertLessEqual(tmax, FLOOR, "tolerance above the statistical floor: not an acceptance model")
                self.assertLessEqual(ratio, 1.0, f"{c.name}: |dNLL_new - dNLL_old| / tol = {ratio:.3g}")

    def test_negative_control_fails(self):
        for c in self.cases:
            with self.subTest(model=c.name):
                ratio, _ = worst(c.old, c.bad, c.eval_points, c.mle)
                self.assertGreater(ratio, 1.0, f"{c.name}: the perturbed model passed (ratio {ratio:.3g})")

    def test_float64(self):
        for c in self.cases:
            for m in (c.old, c.twin):
                self.assertIs(type(m.nll(c.mle)), float)
                self.assertEqual(sys.float_info.mant_dig, 53)

    def test_mle_agrees(self):
        for c in self.cases:
            with self.subTest(model=c.name):
                new_mle = newton_mle(c.twin, c.twin.init())     # the twin's own start (review item 9)
                for i, (a, b, s) in enumerate(zip(c.mle, new_mle, c.sig)):
                    self.assertLessEqual(abs(a - b), 0.01 * s, f"{c.name} parameter {i}: {a} vs {b}, sigma {s}")


class ProfileInterval(unittest.TestCase):
    def test_mu_interval_endpoints(self):
        c = m1()
        tool = c.old._binding.notes["model"]
        n, aux = tool.n, tool.aux_obs()

        def prof_old(mu):
            return tool.cond(mu, n, aux)[1]

        def prof_new(mu):
            return newton_fit(lambda t: c.twin.nll([mu] + list(t)), [0.0, 0.0]).fval
        mu_hat = c.mle[0]
        ends = []
        for prof in (prof_old, prof_new):
            v0 = prof(mu_hat)
            pair = []
            for side in (-1, 1):
                lo, hi = mu_hat, mu_hat + side * 5 * c.sig[0]
                for _ in range(60):
                    mid = 0.5 * (lo + hi)
                    if prof(mid) - v0 < 0.5:
                        lo = mid
                    else:
                        hi = mid
                pair.append(0.5 * (lo + hi))
            ends.append(pair)
        for a, b in zip(*ends):
            self.assertLessEqual(abs(a - b), 0.01 * c.sig[0])


class ProfileIntervalChi2(unittest.TestCase):
    """Review item 8: the 68.27% profile interval of the M4 slope b, each path profiling a with newton_fit on its
    own NLL; endpoints within 0.01 sigma_b."""

    @unittest.skipIf(cov_fit is None, "NumPy not installed")
    def test_slope_interval_endpoints(self):
        c = m_chi2("line")
        ends = []
        for model in (c.old, c.twin):
            def prof(b, model=model):
                return newton_fit(lambda t: model.nll([t[0], b]), [c.mle[0]]).fval
            v0 = prof(c.mle[1])
            pair = []
            for side in (-1, 1):
                lo, hi = c.mle[1], c.mle[1] + side * 5 * c.sig[1]
                for _ in range(60):
                    mid = 0.5 * (lo + hi)
                    if prof(mid) - v0 < 0.5:
                        lo = mid
                    else:
                        hi = mid
                pair.append(0.5 * (lo + hi))
            ends.append(pair)
        for a, b in zip(*ends):
            self.assertLessEqual(abs(a - b), 0.01 * c.sig[1])


def ln_factorials(counts):
    return math.fsum(math.lgamma(v + 1.0) for v in counts)


def restored(model, theta, counts):
    """NLL with the declared dropped ln n! added back (the binned families)."""
    dropped = model.doc["nll"].get("dropped_terms") or []
    v = model.nll(theta, {"observed": counts})
    return v + (ln_factorials(counts) if model.doc["nll"].get("constants") != "full" and "ln n!" in dropped else 0.0)


class ConstantsAcrossData(unittest.TestCase):
    def test_cross_dataset_difference(self):
        c = m1()
        d1 = [14, 11, 6]
        d2 = [9, 15, 4]
        pts = [c.mle, c.eval_points[1], c.eval_points[-1]]
        for th in pts:
            old = restored(c.old, th, d1) - restored(c.old, th, d2)
            twin = restored(c.twin, th, d1) - restored(c.twin, th, d2)
            tol = tolerance([c.old.magnitude(th), c.twin.magnitude(th)])
            self.assertLessEqual(abs(old - twin), tol)

    def test_misdeclared_constants_fail(self):
        c = m1()
        doc = copy.deepcopy(c.twin.doc)
        doc["nll"]["constants"] = "full"           # wrong: the builtin drops ln n!
        doc["nll"].pop("dropped_terms")
        wrong = ms.from_document(doc)
        d1, d2 = [14, 11, 6], [9, 15, 4]
        th = c.mle
        old = restored(c.old, th, d1) - restored(c.old, th, d2)
        twin = restored(wrong, th, d1) - restored(wrong, th, d2)
        self.assertGreater(abs(old - twin), tolerance([c.old.magnitude(th), wrong.magnitude(th)]))


class StudyScript(unittest.TestCase):
    """Fast tier of the toy-CLs study (A9.6): the preregistration's schema, determinism, and two partial runs that
    sum to the one-run counts. The acceptance itself is the batch study, not this test."""

    def test_partial_runs_merge(self):
        study = ROOT / "docs" / "dev" / "hep-statistics-plan" / "studies" / "R1b"
        if not study.is_dir():
            self.skipTest("development records are not in the upload package")
        import json
        sys.path.insert(0, str(study))
        import toy_cls
        prereg = json.loads((study / "toy_cls.prereg.json").read_text(encoding="utf-8"))
        for k in ("alpha", "beta", "m", "seed", "chunk_size", "items", "models", "max_failed_fraction"):
            self.assertIn(k, prereg)
        self.assertEqual(prereg["m"], sum(len(e["points"]) for e in prereg["models"]))
        self.assertEqual(prereg["items"], max(p["n_toys"] for e in prereg["models"] for p in e["points"]))
        small = json.loads(json.dumps(prereg))
        small["models"] = small["models"][1:]                 # the one-bin model keeps the test fast
        small["models"][0]["points"] = small["models"][0]["points"][-2:]
        whole = toy_cls.run(small, 0, 4)
        part = toy_cls.run(small, 0, 2)
        for k, v in toy_cls.run(small, 2, 4).items():
            part[k] = part.get(k, 0) + v
        self.assertEqual(whole, part)
        self.assertEqual(whole, toy_cls.run(small, 0, 4))
        self.assertTrue(all(isinstance(v, int) for v in whole.values()))
        self.assertFalse([k for k in whole if any(w in k for w in ("seed", "mean", "median"))])
        # disjoint point sets (toy-cls3 merge refusal): point 0 ends at toy 2, so chunk [2, 4) covers point 1 only;
        # every chunk still writes the full key set, and the key-wise sum equals one chunk over both
        small["models"][0]["points"][0]["n_toys"] = 2
        first, second = toy_cls.run(small, 0, 2), toy_cls.run(small, 2, 4)
        self.assertEqual(set(first), set(second))
        self.assertEqual(set(first), set(toy_cls.all_keys(small)))
        mu0 = small["models"][0]["points"][0]["mu"]
        self.assertEqual(second[toy_cls.key(small["models"][0]["name"], mu0, "old", "sb", "n")], 0)
        self.assertEqual({k: first[k] + second[k] for k in first}, toy_cls.run(small, 0, 4))


class Independence(unittest.TestCase):
    def test_builtin_imports_no_tool_model(self):
        tree = ast.parse((ROOT / "core" / "stats" / "model_spec.py").read_text(encoding="utf-8"))
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names |= {a.name for a in node.names}
            elif isinstance(node, ast.ImportFrom):
                names.add(node.module or "")
                names |= {f"{node.module}.{a.name}" for a in node.names}
        for banned in ("likelihood_limits", "template_fit", "covariance_fit", "broken_power_law"):
            self.assertFalse([n for n in names if banned in n], banned)


if __name__ == "__main__":
    unittest.main()
