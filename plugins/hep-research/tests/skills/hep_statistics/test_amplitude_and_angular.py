"""hep-statistics DOM-9: amplitude_and_angular.py (flavour and angular analyses). SYNTHETIC.

Four-part test set (spec section 7.1); tolerances fixed before running:
- oracles:
  * the resolution kernel int_0^inf e^(-z t) N(u - t; 0, sigma) dt (Faddeeva closed form, both branches) and its
    integral against scipy.integrate.quad: absolute 1e-10 of the kernel's scale;
  * the untagged decay-time density with S = C = dgamma = 0 equals core/stats/shapes.py's decay family (MOD-4) with a
    measured-time histogram acceptance: relative 1e-10 pointwise;
  * closed-form normalizations equal a composite Gauss-Legendre quadrature (relative 1e-10); a power acceptance's
    quadrature equals its own refinement (same rule, twice the panels; 1e-10), a convergence check, not an
    independent method;
  * Asimov fits (weights kind known equal to the expected density times quadrature weights) recover the true values:
    amplitude coefficients and time-fit S, C within 1e-4 absolute (newton_fit's EDM 1e-5 bounds the precision at
    about 0.005 sigma); moment coefficients on a Gauss-Legendre x uniform-phi grid within 1e-12;
  * the MC-integration influence d_i of the amplitude fit: refitting with the MC weights of a subset scaled by
    1 + eps (eps = 0.05) moves theta by eps sum_S d_i within 5% of the largest component (linearization);
  * the mistag-calibration Jacobian J of the time fit against refits at p0 +- 0.01: within 3%;
  * the sWeights covariance of a weighted mean (moment_covariance) equals sweighted_fit.py's independent stacked
    estimating-equation (asymptotic) error of its lifetime, sum w t / sum w: relative 1e-4; the sWeighted time-fit of
    tau alone (no tag, resolution or acceptance) gives the same lifetime (1e-6) and error (relative 1e-3);
  * tagging with a constant mistag: eps_eff = eps_tag (1 - 2 omega)^2 and A = (N+ - N-) / (N_tagged D), calibration
    error 2 |A| sigma_p0 / D: absolute 1e-12 for the efficiency, power and dilution; relative 1e-6 for the fitted A
    and its calibration error.
- coverage: judged by the preregistered DOM-9 recovery study (docs/dev/hep-statistics-plan/studies/DOM-9; development
  record), not by a committed test;
- negative benchmarks: every reject condition of every operation (the shared tag, calibration and weight conditions
  in time-fit as well as tagging), fit-converged (fail) in amplitude-fit and time-fit (newton_fit forced to fail) and
  in tagging (a likelihood without an interior minimum), normalization-verified (fail; the check forced off), the
  numerical-failure exit 1 and the missing-NumPy exit 3; the warn conditions effective-sample-size and
  physical-boundary;
- label and ledger propagation: declared conditions, warnings, overridable thresholds, the ledger in result_artifact.py,
  the model-spec/1 documents and adapter NLLs (spec 4 R1: |Delta NLL| <= 1e-8 + 1e-12 M).
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

import numpy as np  # noqa: E402

import amplitude_and_angular as aa  # noqa: E402
import dom9_synthetic as syn  # noqa: E402
from core.stats import applicability as ap  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import shapes  # noqa: E402

SCRIPT = SCRIPTS / "amplitude_and_angular.py"
SEED = 20261217      # tests only; not a study seed


def declared(*names):
    return {"overrides": [], "declarations": [{"name": n, "justification": "synthetic test"} for n in names],
            "decision_records": [], "evidence": []}


def run_cli(op, doc, applicability=None):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.json"
        p.write_text(json.dumps(doc))
        argv = [sys.executable, str(SCRIPT), op, "--input", str(p)]
        if applicability is not None:
            q = Path(d) / "app.json"
            q.write_text(json.dumps(applicability))
            argv += ["--applicability", str(q)]
        r = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    return r.returncode, json.loads(r.stdout)


def ledger(out):
    return {i["name"]: (i["result"], i["action"]) for i in out.get("assumption_ledger", [])}


# ------------------------------------------------------------------------------------------- oracles
class DecayOracles(unittest.TestCase):
    def test_kernel_and_its_integral_against_quadrature(self):
        from scipy.integrate import quad
        for z in (complex(0.66, 0.0), complex(0.66, -0.51), complex(2.5, -17.8), complex(0.3, 4.0)):
            for sigma in (0.04, 0.3):
                us = np.array([-8 * sigma, -sigma, 0.0, 0.5 * sigma, 3 * sigma, 1.0, 6.0])
                got = aa._kernel(np, z, us, sigma)
                for u, g in zip(us, got):
                    def f(t, part, u=u):
                        v = np.exp(-z * t) * math.exp(-0.5 * ((u - t) / sigma) ** 2) / (sigma * math.sqrt(2 * math.pi))
                        return v.real if part == "re" else v.imag
                    hi = max(u, 0.0) + 40 * sigma
                    pts = [max(u, 0.0)] if u > 0 else None
                    re = quad(f, 0, hi, args=("re",), points=pts, epsabs=1e-13, epsrel=1e-12, limit=400)[0] + \
                        quad(f, hi, np.inf, args=("re",), epsabs=1e-14, limit=400)[0]
                    im = quad(f, 0, hi, args=("im",), points=pts, epsabs=1e-13, epsrel=1e-12, limit=400)[0] + \
                        quad(f, hi, np.inf, args=("im",), epsabs=1e-14, limit=400)[0]
                    self.assertAlmostEqual(g.real, re, delta=1e-10, msg=(z, sigma, u))
                    self.assertAlmostEqual(g.imag, im, delta=1e-10, msg=(z, sigma, u))
                a, b = -0.3, 2.2
                ia = aa._kernel_integral(np, z, np.array([a, b]), sigma)
                want = quad(lambda u: aa._kernel(np, z, np.array([u]), sigma)[0].real, a, b, epsabs=1e-13, limit=400)[0]
                self.assertAlmostEqual((ia[1] - ia[0]).real, want, delta=1e-10)
        # sigma = 0: the bare exponential
        k = aa._kernel(np, 0.5, np.array([-1.0, 0.0, 2.0]), 0.0)
        np.testing.assert_allclose(k.real, [0.0, 1.0, math.exp(-1.0)], rtol=1e-15)

    def _model(self, physics, acceptance, sigma=0.05, bias=0.01, lo=0.2, hi=15.0):
        t = np.linspace(lo, hi, 7)
        acc = None
        if acceptance is not None:
            a = dict(acceptance, time="measured")
            acc = shapes.make("decay", {"tau": 1.0, "sigma_t": 0.0, "bias": 0.0}, 0.0, math.inf, {"acceptance": a})
        cal = (np.array([0.3]), np.zeros((1, 1)), 0.0)
        return aa.DecayModel(t, np.zeros_like(t), None, cal, lo, hi, physics, ["S"], sigma, bias, acc,
                             np.ones_like(t))

    def test_untagged_density_equals_the_mod4_decay_family(self):
        phys = {"tau": 1.52, "dm": 0.51, "S": 0.0, "C": 0.0, "dgamma": 0.0, "A_dg": 0.0}
        m = self._model(phys, syn.HIST_ACC)
        ref = shapes.make("decay", {"tau": 1.52, "sigma_t": 0.05, "bias": 0.01}, 0.2, 15.0,
                          {"acceptance": dict(syn.HIST_ACC, time="measured")})
        ts = np.array([0.25, 0.55, 0.9, 1.7, 3.3, 9.0, 14.5])
        E, _ = m.terms(phys, ts - 0.01)
        n, method = m.norm(phys)
        self.assertEqual(method, "analytic")
        mine = m.acceptance(ts) * E / n
        np.testing.assert_allclose(mine, [ref.pdf(float(x)) for x in ts], rtol=1e-10)

    def test_normalizations_against_quadrature(self):
        phys = {"tau": 1.5, "dm": 17.7, "S": 0.3, "C": 0.1, "dgamma": 0.09, "A_dg": -0.4}
        for acc in (None, syn.HIST_ACC):
            rel, method = self._model(phys, acc).verify_norm(phys)
            self.assertEqual(method, "analytic")
            self.assertLess(rel, 1e-10)
        rel, method = self._model(phys, {"kind": "power", "a": 2.0, "b": 1.5}).verify_norm(phys)
        self.assertEqual(method, "quadrature")
        self.assertLess(rel, 1e-10)


def decay_asimov(truth=syn.DECAY_TRUTH, cal=syn.CAL_TRUTH, n=20000.0, sigma=0.05):
    """Weighted Asimov sample: Gauss-Legendre nodes in t on each acceptance bin, tags +-1 and 0 (0.8 tagged), three
    eta values; weights = expected density x quadrature weight, scaled to n."""
    xs, ws = np.polynomial.legendre.leggauss(40)
    edges = syn.HIST_ACC["edges"]
    t, w = [], []
    for a, b in zip(edges, edges[1:]):
        for c, d in zip(np.linspace(a, b, 9)[:-1], np.linspace(a, b, 9)[1:]):
            t.append(0.5 * (d - c) * xs + 0.5 * (d + c))
            w.append(0.5 * (d - c) * ws)
    t, w = np.concatenate(t), np.concatenate(w)
    phys = {k: truth[k] for k in aa.PHYSICS}
    cal_t = (np.array([cal["p0"], cal["p1"]]), np.zeros((2, 2)), cal["eta_ref"])
    acc = shapes.make("decay", {"tau": 1.0, "sigma_t": 0.0, "bias": 0.0}, 0.0, math.inf,
                      {"acceptance": dict(syn.HIST_ACC, time="measured")})
    T, Q, ETA, W = [], [], [], []
    for eta in (0.15, 0.3, 0.42):
        for q, frac in ((1.0, 0.4), (-1.0, 0.4), (0.0, 0.2)):
            m = aa.DecayModel(t, np.full(t.size, q), np.full(t.size, eta), cal_t, 0.2, 15.0, phys, ["S", "C"], sigma,
                              0.0, acc, np.ones(t.size))
            dens = np.exp(m.logp([truth["S"], truth["C"]])) * m.acceptance(t)
            T.append(t)
            Q.append(np.full(t.size, q))
            ETA.append(np.full(t.size, eta))
            W.append(frac * 2.0 ** (q != 0) * dens * w)
    W = np.concatenate(W)
    W *= n / W.sum()
    doc = {"t": np.concatenate(T).tolist(), "tag": np.concatenate(Q).tolist(), "eta": np.concatenate(ETA).tolist(),
           "range": [0.2, 15.0], "physics": dict(phys, S=0.4, C=0.2), "free": ["S", "C"],
           "resolution": {"sigma_t": sigma}, "acceptance": dict(syn.HIST_ACC),
           "calibration": {"p0": cal["p0"], "p1": cal["p1"], "eta_ref": cal["eta_ref"],
                           "covariance": [[1e-4, 0.0], [0.0, 4e-4]]},
           "weights": {"kind": "known", "values": W.tolist()}}
    return doc


class AsimovRecovery(unittest.TestCase):
    def test_time_fit_recovers_the_truth(self):
        out = aa.op_time_fit(decay_asimov(), declared("no-tagging-asymmetry"))
        self.assertEqual(out["status"], "ok", out.get("fit"))
        self.assertAlmostEqual(out["parameters"]["S"], syn.DECAY_TRUTH["S"], delta=1e-4)
        self.assertAlmostEqual(out["parameters"]["C"], syn.DECAY_TRUTH["C"], delta=1e-4)
        self.assertEqual(ledger(out)["no-tagging-asymmetry"], ("not-checked", "declared"))
        self.assertGreater(out["uncertainty"]["calibration"]["S"], 0.0)
        tot = out["uncertainty"]["total"]["S"] ** 2
        self.assertAlmostEqual(tot, out["uncertainty"]["statistical"]["S"] ** 2
                               + out["uncertainty"]["calibration"]["S"] ** 2, delta=1e-12)

    def test_amplitude_fit_recovers_the_truth(self):
        rng = np.random.default_rng(SEED)
        m, x = rng.random(6000), 2 * rng.random(6000) - 1
        A = syn.amplitudes(m, x)
        tr = syn.AMP_TRUTH
        c = np.array([1.0, tr["re_P"] + 1j * tr["im_P"], tr["re_NR"] + 1j * tr["im_NR"]])
        dens = np.abs(A @ c) ** 2
        w = dens * 5000.0 / dens.sum()
        doc = {"components": ["S", "P", "NR"], "data": {"re": A.real.tolist(), "im": A.imag.tolist()},
               "mc": {"re": A.real.tolist(), "im": A.imag.tolist()},
               "weights": {"kind": "known", "values": w.tolist()}, "start": {"P": [1.0, 0.8], "NR": [-2.5, 3.5]}}
        out = aa.op_amplitude_fit(doc)
        self.assertEqual(out["status"], "ok")
        for k, v in tr.items():   # the MLE of an Asimov sample is the truth (FUP4-DOM9: parameters is bias-corrected)
            self.assertAlmostEqual(out["parameters_mle"][k], v, delta=1e-4, msg=k)
        ff = sum(f["value"] for f in out["fit_fractions"])
        self.assertGreater(ff, 0.5)   # interference: the fractions need not sum to 1

    def test_moments_on_a_quadrature_grid_are_exact(self):
        xs, wc = np.polynomial.legendre.leggauss(40)
        phi = -math.pi + (np.arange(64) + 0.5) * 2 * math.pi / 64
        C, P = np.meshgrid(xs, phi)
        Wc, _ = np.meshgrid(wc, phi)
        dens = syn.moments_density(C, P)
        w = (dens * Wc * (2 * math.pi / 64)).ravel()
        doc = {"variables": {"c": {"kind": "cos", "values": C.ravel().tolist()},
                             "phi": {"kind": "angle", "values": P.ravel().tolist()}},
               "basis": [{"c": {"legendre": 1}}, {"c": {"legendre": 2}}, {"phi": {"cos": 2}}, {"phi": {"sin": 2}},
                         {"c": {"legendre": 1}, "phi": {"cos": 2}}, {"c": {"legendre": 3}}, {"phi": {"cos": 1}}],
               "weights": {"kind": "known", "values": w.tolist()}}
        out = aa.op_moments(doc)
        _, truth = syn.moments_sample(np.random.default_rng(1), 10)
        truth.update({"c(legendre:3)": 0.0, "phi(cos:1)": 0.0})
        for k, v in truth.items():
            self.assertAlmostEqual(out["coefficients"][k], v, delta=1e-12, msg=k)
        self.assertAlmostEqual(out["constant_coefficient"], 1 / (4 * math.pi), delta=1e-15)


class CovarianceOracles(unittest.TestCase):
    def test_mc_influence_matches_a_refit(self):
        rng = np.random.default_rng(SEED + 1)
        doc, _ = syn.amplitude_sample(rng, 1500, 3000)
        out = aa.op_amplitude_fit(dict(doc, bias_correction=False))   # the influence is that of the MLE
        A = np.array(doc["data"]["re"]) + 1j * np.array(doc["data"]["im"])
        B = np.array(doc["mc"]["re"]) + 1j * np.array(doc["mc"]["im"])
        mw = np.ones(B.shape[0])
        model = aa.AmplitudeModel(A, B, mw, np.ones(A.shape[0]))
        th = np.array(list(out["parameters"].values()))
        res = aa.amplitude_uncertainties(model, aa.Weights(None, A.shape[0], aa._context("amplitude-fit", None)), th)
        subset = np.abs(B[:, 1]) > np.median(np.abs(B[:, 1]))
        eps = 0.05
        doc2 = dict(doc, mc=dict(doc["mc"], weights=np.where(subset, 1 + eps, 1.0).tolist()),
                    start={"P": th[0:2].tolist(), "NR": th[2:4].tolist()}, bias_correction=False)
        th2 = np.array(list(aa.op_amplitude_fit(doc2)["parameters"].values()))
        pred = eps * res["influence"][subset].sum(axis=0)
        scale = np.max(np.abs(pred))
        self.assertGreater(scale, 1e-3)
        np.testing.assert_allclose(th2 - th, pred, atol=0.05 * scale)
        np.testing.assert_allclose(res["mc"], res["influence"].T @ res["influence"], rtol=1e-12)

    def test_calibration_jacobian_matches_refits(self):
        doc = decay_asimov()
        opts = declared("no-tagging-asymmetry")
        out = aa.op_time_fit(doc, opts)
        t, q, eta, cal, lo, hi, phys, free, sigma, bias, acc = aa._decay_inputs(doc, aa._context("time-fit", opts))
        w = np.array(doc["weights"]["values"])
        model = aa.DecayModel(t, q, eta, cal, lo, hi, phys, free, sigma, bias, acc, w)
        wts = aa.Weights(doc["weights"], t.size, aa._context("time-fit", opts))
        th = np.array([out["parameters"]["S"], out["parameters"]["C"]])
        J = aa.decay_uncertainties(model, wts, th)["jacobian"]
        d = 0.01
        fits = []
        for s in (1, -1):
            d2 = json.loads(json.dumps(doc))
            d2["calibration"]["p0"] += s * d
            r = aa.op_time_fit(d2, opts)
            fits.append(np.array([r["parameters"]["S"], r["parameters"]["C"]]))
        fd = (fits[0] - fits[1]) / (2 * d)
        np.testing.assert_allclose(J[:, 0], fd, atol=0.03 * np.max(np.abs(fd)))

    def test_sweights_moment_covariance_equals_sweighted_fit(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("dom9_sweighted_fit", SCRIPTS / "sweighted_fit.py")
        sw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sw)
        rng = np.random.default_rng(SEED + 2)
        ns, nb = 600, 1400
        m = np.concatenate([np.clip(rng.normal(0.5, 0.05, ns), 0, 1), rng.random(nb)])
        t = np.concatenate([rng.exponential(1.0, ns), rng.exponential(0.3, nb)])
        ref = sw.chain(m, t, 0.5, 0.05)
        F = np.column_stack([sw.f_sig(m, 0.5, 0.05), np.ones_like(m)])
        ctx = aa._context("moments", declared("sweights-factorization", "sweights-shapes-fixed"))
        wts = aa.Weights({"kind": "sweights", "discriminant": F.tolist(), "component": 0}, m.size, ctx)
        mean, cov, method = aa.moment_covariance(t[:, None], wts)
        self.assertAlmostEqual(mean[0], ref["tau"], delta=1e-10)
        self.assertAlmostEqual(math.sqrt(cov[0, 0]) / ref["sigma"]["asymptotic"], 1.0, delta=1e-4)
        self.assertIn("Langenbruch", method)
        led = {i["name"]: i["action"] for i in ctx.ledger()}
        self.assertEqual(led["sweights-factorization"], "declared")

    def test_sweighted_lifetime_fit_equals_sweighted_fit(self):
        """time-fit with sWeights, tau free, no tag, no resolution or acceptance: the weighted ML lifetime is
        sum w t / sum w on [0, inf) and its asymptotic error is sweighted_fit.py's stacked one (relative 1e-3: the
        tool's Hessian and scores are finite differences; the range [0, 60] truncates below 1e-20)."""
        import importlib.util
        spec = importlib.util.spec_from_file_location("dom9_sweighted_fit2", SCRIPTS / "sweighted_fit.py")
        sw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sw)
        rng = np.random.default_rng(SEED + 18)
        ns, nb = 600, 1400
        m = np.concatenate([np.clip(rng.normal(0.5, 0.05, ns), 0, 1), rng.random(nb)])
        t = np.concatenate([rng.exponential(1.0, ns), rng.exponential(0.3, nb)])
        ref = sw.chain(m, t, 0.5, 0.05)
        F = np.column_stack([sw.f_sig(m, 0.5, 0.05), np.ones_like(m)])
        doc = {"t": t.tolist(), "tag": [0.0] * t.size, "calibration": {"p0": 0.3, "covariance": [[0.0]]},
               "range": [0.0, 60.0], "physics": {"tau": 1.0, "dm": 0.5, "S": 0.0, "C": 0.0}, "free": ["tau"],
               "resolution": {"sigma_t": 0.0}, "weights": {"kind": "sweights", "discriminant": F.tolist(),
                                                           "component": 0}}
        out = aa.op_time_fit(doc, declared("no-tagging-asymmetry", "sweights-factorization", "sweights-shapes-fixed"))
        self.assertEqual(out["status"], "ok", out.get("assumption_ledger"))
        self.assertAlmostEqual(out["parameters"]["tau"], ref["tau"], delta=1e-6)
        self.assertAlmostEqual(out["uncertainty"]["statistical"]["tau"] / ref["sigma"]["asymptotic"], 1.0, delta=1e-3)
        self.assertIn("Langenbruch", out["covariance"]["statistical_method"])

    def test_tagging_closed_forms(self):
        q = np.array([1.0] * 700 + [-1.0] * 500 + [0.0] * 300)
        sp = 0.01
        doc = {"tag": q.tolist(), "calibration": {"p0": 0.3, "covariance": [[sp ** 2]]}, "asymmetry": True}
        out = aa.op_tagging(doc)
        D = 0.4
        self.assertAlmostEqual(out["tagging_power"]["value"], 1200 / 1500 * D ** 2, delta=1e-12)
        self.assertAlmostEqual(out["effective_dilution"], D, delta=1e-12)
        a = (700 - 500) / (1200 * D)
        self.assertAlmostEqual(out["asymmetry"]["value"], a, delta=1e-6)
        self.assertAlmostEqual(out["asymmetry"]["calibration"] / (2 * a * sp / D), 1.0, delta=1e-6)
        self.assertAlmostEqual(out["tagging_power"]["calibration"], 1200 / 1500 * 4 * D * sp, delta=1e-12)


# ------------------------------------------------------------------------------------------- negative benchmarks
class Rejections(unittest.TestCase):
    def amp(self, **kw):
        rng = np.random.default_rng(SEED + 3)
        doc, _ = syn.amplitude_sample(rng, 300, 600)
        doc.update(kw)
        return doc

    def assert_rejected(self, op, doc, cond, app=None):
        code, out = run_cli(op, doc, app)
        self.assertEqual(code, 2, out)
        self.assertEqual(out["status"], "rejected")
        self.assertEqual(out.get("condition"), cond, out)

    def test_amplitude_rejections(self):
        d = self.amp()
        self.assert_rejected("amplitude-fit", dict(d, components=["S", "S", "NR"]), "amplitudes-valid")
        bad = json.loads(json.dumps(d))
        bad["data"]["im"] = [r[:2] for r in bad["data"]["im"]]
        self.assert_rejected("amplitude-fit", bad, "amplitudes-valid")
        self.assert_rejected("amplitude-fit", dict(d, mc=dict(d["mc"], weights=[1.0] * 599 + [0.0])),
                            "mc-weights-positive")
        dep = json.loads(json.dumps(d))
        for blk in ("data", "mc"):
            for part in ("re", "im"):
                for row in dep[blk][part]:
                    row[2] = 2.0 * row[0]
        self.assert_rejected("amplitude-fit", dep, "components-independent")
        self.assert_rejected("amplitude-fit", dict(d, weights={"kind": "signed"}), "weights-declared")
        self.assert_rejected("amplitude-fit", dict(d, weights={"kind": "known", "values": [1.0]}), "weights-declared")

    def test_moments_rejections(self):
        doc, _ = syn.moments_sample(np.random.default_rng(SEED + 4), 400)
        doc2 = json.loads(json.dumps(doc))
        doc2["variables"]["c"]["values"][0] = 1.5
        self.assert_rejected("moments", doc2, "variables-in-range")
        self.assert_rejected("moments", dict(doc, fold=[{"if_negative": "c", "negate": ["c"]}]), "fold-preserves-term")
        self.assert_rejected("moments", dict(doc, fold=[{"if_negative": "phi", "negate": ["phi"]}]),
                            "fold-preserves-term")
        sw = {"kind": "sweights", "discriminant": [[1.0]] * 400, "component": 0}
        self.assert_rejected("moments", dict(doc, weights=sw), "weights-declared")

    def test_even_terms_survive_a_fold(self):
        doc, _ = syn.moments_sample(np.random.default_rng(SEED + 5), 3000)
        doc = dict(doc, basis=[{"c": {"legendre": 2}}, {"phi": {"cos": 2}}, {"phi": {"sin": 2}}])
        plain = aa.op_moments(doc)
        folded = aa.op_moments(dict(doc, fold=[{"if_negative": "phi", "shift": "phi"},
                                               {"if_negative": "c", "negate": ["c"]}]))
        for k in plain["moments"]:
            self.assertAlmostEqual(folded["moments"][k], plain["moments"][k], delta=1e-12)

    def test_tagging_and_time_rejections(self):
        tag = {"tag": [1, -1, 2], "calibration": {"p0": 0.3, "covariance": [[1e-4]]}}
        self.assert_rejected("tagging", tag, "tags-valid")
        self.assert_rejected("tagging", {"tag": [1, -1, 0], "calibration": {"p0": 1.3, "covariance": [[1e-4]]}},
                            "mistag-in-unit-interval")
        self.assert_rejected("tagging", {"tag": [1, -1, 0], "calibration": {"p0": 0.3, "covariance": [[-1e-4]]}},
                            "calibration-covariance-valid")
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 6), 300)
        d = json.loads(json.dumps(doc))
        d["t"][0] = 20.0
        self.assert_rejected("time-fit", d, "events-inside-range")
        self.assert_rejected("time-fit", dict(doc, physics=dict(doc["physics"], tau=-1.0)), "parameters-in-domain")
        self.assert_rejected("time-fit", dict(doc, physics=dict(doc["physics"], dgamma=2.0)), "parameters-in-domain")
        self.assert_rejected("time-fit", dict(doc, acceptance=dict(doc["acceptance"], time="true")),
                            "acceptance-measured-time")

    def test_unidentified_time_fit_is_rejected(self):
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 7), 400)
        self.assert_rejected("time-fit", dict(doc, tag=[0.0] * len(doc["t"])), "dilution-nonzero",
                             declared("no-tagging-asymmetry"))
        cal = dict(doc["calibration"], p0=0.5, p1=0.0)
        self.assert_rejected("time-fit", dict(doc, calibration=cal), "dilution-nonzero",
                             declared("no-tagging-asymmetry"))

    def test_time_fit_tag_calibration_and_weight_rejections(self):
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 11), 300)
        bad = json.loads(json.dumps(doc))
        bad["tag"][0] = 2.0
        self.assert_rejected("time-fit", bad, "tags-valid")
        self.assert_rejected("time-fit", dict(doc, calibration=dict(doc["calibration"], p0=1.3)),
                             "mistag-in-unit-interval")
        cov = [[-1e-4, 0.0], [0.0, 1e-4]]
        self.assert_rejected("time-fit", dict(doc, calibration=dict(doc["calibration"], covariance=cov)),
                             "calibration-covariance-valid")
        self.assert_rejected("time-fit", dict(doc, weights={"kind": "signed"}), "weights-declared")
        n = len(doc["t"])
        self.assert_rejected("time-fit", dict(doc, weights={"kind": "known", "values": [-1.0] + [1.0] * (n - 1)}),
                             "weights-declared")

    def test_negative_known_weights_are_rejected(self):
        doc, _ = syn.moments_sample(np.random.default_rng(SEED + 12), 300)
        w = list(doc["weights"]["values"])
        w[0] = -1.0
        self.assert_rejected("moments", dict(doc, weights={"kind": "known", "values": w}), "weights-declared")

    def test_tagging_dilution_zero_is_rejected_and_a_boundary_fit_fails(self):
        zero = {"tag": [1, -1, 1, 0], "calibration": {"p0": 0.5, "covariance": [[1e-4]]}, "asymmetry": True}
        self.assert_rejected("tagging", zero, "dilution-nonzero")
        # every tagged event +1: the likelihood rises to the edge |A| = 1 / D, no interior minimum (review probe)
        edge = {"tag": [1, 1, 1, 1], "calibration": {"p0": 0.1, "covariance": [[0.0]]}, "asymmetry": True}
        code, out = run_cli("tagging", edge)
        self.assertEqual(code, 1, out)
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["fit-converged"], ("fail", "none"))
        self.assertNotIn("asymmetry", out)

    def test_unconverged_fits_fail(self):
        from unittest import mock
        from core.stats import fit_diagnostics as fd

        def never(f, x0, *a, **k):
            return fd.FitResult(list(x0), math.inf, "failed", ["forced by the test"], 0, None, "max_iterations")
        amp = Rejections.amp(self)
        dec, _ = syn.decay_sample(np.random.default_rng(SEED + 13), 300)
        for op, doc in (("amplitude-fit", amp), ("time-fit", dec)):
            with self.subTest(op), mock.patch.object(fd, "newton_fit", never):
                out = aa.OPERATIONS[op](doc, declared("no-tagging-asymmetry"))
                self.assertEqual(out["status"], "failed")
                self.assertEqual(ledger(out)["fit-converged"], ("fail", "none"))
                self.assertNotIn("parameters", out)

    def test_normalization_mismatch_fails(self):
        from unittest import mock
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 14), 300)
        with mock.patch.object(aa.DecayModel, "verify_norm", lambda self, v: (1e-3, "analytic")):
            out = aa.op_time_fit(doc, declared("no-tagging-asymmetry"))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(ledger(out)["normalization-verified"], ("fail", "none"))

    def test_numerical_failure_is_exit_1_with_a_reason(self):
        import contextlib
        import io
        from unittest import mock

        def singular(doc, options=None):
            raise np.linalg.LinAlgError("Singular matrix")
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "in.json"
            p.write_text("{}")
            buf = io.StringIO()
            with mock.patch.dict(aa.OPERATIONS, {"moments": singular}), contextlib.redirect_stdout(buf):
                code = aa.main(["moments", "--input", str(p)])
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 1)
        self.assertEqual(out["status"], "failed")
        self.assertIn("LinAlgError", out["error"])

    def test_missing_numpy_is_incomplete(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "in.json"
            p.write_text(json.dumps({"tag": [1], "calibration": {"p0": 0.3, "covariance": [[0.0]]}}))
            code = ("import runpy, sys; sys.modules['numpy'] = None; sys.modules['scipy'] = None; "
                    f"sys.argv = [{str(SCRIPT)!r}, 'tagging', '--input', {str(p)!r}]; "
                    f"runpy.run_path({str(SCRIPT)!r}, run_name='__main__')")
            r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 3, r.stderr[-800:])
        self.assertNotIn("Traceback", r.stderr)
        self.assertEqual(json.loads(r.stdout)["status"], "incomplete")


# ------------------------------------------------------------------------------------------- labels and ledger
class LedgerAndLabels(unittest.TestCase):
    def test_undeclared_assumptions_warn_and_declared_ones_do_not(self):
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 8), 1500)
        code, out = run_cli("time-fit", doc)
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["no-tagging-asymmetry"], ("fail", "warned"))
        self.assertTrue(any(w.startswith("no-tagging-asymmetry") for w in out["warnings"]))
        code, out = run_cli("time-fit", doc, declared("no-tagging-asymmetry"))
        self.assertEqual(code, 0)
        self.assertNotIn("warnings", out)
        self.assertEqual(ledger(out)["normalization-verified"], ("pass", "none"))

    def test_mc_share_warns_and_its_threshold_is_overridable(self):
        doc, _ = syn.amplitude_sample(np.random.default_rng(SEED + 9), 1000, 1000)
        code, out = run_cli("amplitude-fit", doc)
        self.assertEqual(code, 0)
        self.assertEqual(ledger(out)["mc-integration-share"], ("fail", "warned"))
        for k, v in out["uncertainty"]["total"].items():
            self.assertAlmostEqual(v ** 2, out["uncertainty"]["statistical"][k] ** 2
                                   + out["uncertainty"]["mc_integration"][k] ** 2, delta=1e-12)
            self.assertGreater(out["uncertainty"]["mc_integration"][k], 0.0)
        app = {"overrides": [{"condition": "mc-integration-share", "value": 10.0, "justification": "test"}]}
        code, out = run_cli("amplitude-fit", doc, app)
        self.assertEqual(ledger(out)["mc-integration-share"], ("pass", "none"))
        bad = {"overrides": [{"condition": "components-independent", "value": 1.0, "justification": "x"}]}
        code, out = run_cli("amplitude-fit", doc, bad)
        self.assertEqual(code, 2)

    def test_sweights_moments_carry_the_declarations(self):
        rng = np.random.default_rng(SEED + 10)
        doc, _ = syn.moments_sample(rng, 800)
        n = len(doc["variables"]["c"]["values"])
        m = rng.random(n)
        F = np.column_stack([np.exp(-0.5 * ((m - 0.5) / 0.1) ** 2) / 0.2507, np.ones(n)])
        doc = dict(doc, weights={"kind": "sweights", "discriminant": F.tolist(), "component": 0})
        code, out = run_cli("moments", doc)
        self.assertEqual(code, 0, out)
        led = ledger(out)
        self.assertEqual(led["sweights-factorization"], ("fail", "warned"))
        self.assertEqual(led["sweights-shapes-fixed"], ("fail", "warned"))
        self.assertIn("Langenbruch", out["covariance"]["method"])

    def test_sweights_declarations_in_amplitude_and_time_fits(self):
        rng = np.random.default_rng(SEED + 15)
        amp, _ = syn.amplitude_sample(rng, 300, 600)
        dec, _ = syn.decay_sample(rng, 300)
        for op, doc, n in (("amplitude-fit", amp, len(amp["data"]["re"])), ("time-fit", dec, len(dec["t"]))):
            m = rng.random(n)
            F = np.column_stack([np.exp(-0.5 * ((m - 0.5) / 0.1) ** 2) / 0.2507, np.ones(n)])
            doc = dict(doc, weights={"kind": "sweights", "discriminant": F.tolist(), "component": 0})
            with self.subTest(op):
                out = aa.OPERATIONS[op](doc, declared("no-tagging-asymmetry"))
                led = ledger(out)
                self.assertEqual(led["sweights-factorization"], ("fail", "warned"))
                self.assertEqual(led["sweights-shapes-fixed"], ("fail", "warned"))
                out = aa.OPERATIONS[op](doc, declared("no-tagging-asymmetry", "sweights-factorization",
                                                      "sweights-shapes-fixed"))
                self.assertEqual(ledger(out)["sweights-factorization"][1], "declared")
                self.assertEqual(ledger(out)["sweights-shapes-fixed"][1], "declared")

    def test_small_moment_sample_warns(self):
        doc, _ = syn.moments_sample(np.random.default_rng(SEED + 16), 50)
        out = aa.op_moments(doc)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(ledger(out)["effective-sample-size"], ("fail", "warned"))

    def test_estimates_outside_the_physical_region_warn(self):
        q = [1.0] * 900 + [-1.0] * 100
        out = aa.op_tagging({"tag": q, "calibration": {"p0": 0.3, "covariance": [[1e-4]]}, "asymmetry": True})
        self.assertGreater(abs(out["asymmetry"]["value"]), 1.0)
        self.assertEqual(ledger(out)["physical-boundary"], ("fail", "warned"))
        truth = dict(syn.DECAY_TRUTH, S=1.15, C=0.0)
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 17), 4000, truth=truth)
        doc = dict(doc, physics=dict(doc["physics"], S=0.7))
        out = aa.op_time_fit(doc, declared("no-tagging-asymmetry"))
        self.assertEqual(out["status"], "ok")
        s2c2 = out["parameters"]["S"] ** 2 + out["parameters"]["C"] ** 2
        self.assertGreater(s2c2, 1.0)
        self.assertEqual(ledger(out)["physical-boundary"], ("fail", "warned"))

    def test_ledger_reaches_the_artifact_and_the_gate_summary(self):
        import importlib.util
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location("dom9_result_artifact", SCRIPTS / "result_artifact.py")
        ra = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ra)
        doc, _ = syn.decay_sample(np.random.default_rng(SEED + 11), 1200)
        _, out = run_cli("time-fit", doc)
        a = SimpleNamespace(paradigm="frequentist", construction="other", test_statistic="none",
                            coverage_check="not-checked", coverage_method="not studied (DOM-9 probe)",
                            coverage_value=None, coverage_n_toys=None, label=["synthetic"], backend=None, poi=["S"],
                            model=None, prior=None, sampler=None, assume_status=None, artifact_id="dom9-ledger",
                            objective="DOM-9", created="2026-12-17")
        art = ra.build(out, a, None)
        self.assertEqual(json.dumps(art["extension"]["assumption_ledger"], sort_keys=True),
                         json.dumps(out["assumption_ledger"], sort_keys=True))
        from contracts.validate import publication_gate, validate_artifact
        self.assertTrue(validate_artifact(art).ok, validate_artifact(art).as_dict())
        summary = {i["name"]: i for i in publication_gate(art)["ledger_summary"]}
        self.assertEqual(summary["no-tagging-asymmetry"]["action"], "warned")

    def test_missing_declaration_is_incomplete(self):
        old = aa.ENTRY
        try:
            aa.ENTRY = "skills/hep-statistics/scripts/not_declared.py"
            with self.assertRaises(ap.DeclarationMissing):
                aa._context("moments", None)
        finally:
            aa.ENTRY = old

    def test_declarations_equal_the_contract(self):
        contract = json.loads((ROOT / "contracts" / "tool_contracts" / "amplitude_and_angular.json").read_text())
        for op in contract["operations"]:
            self.assertEqual(ap.load(aa.ENTRY, op["operation_id"]), op["applicability"])
        self.assertEqual(sorted(o["operation_id"] for o in contract["operations"]), sorted(aa.OPERATIONS))


class ModelSpecDocuments(unittest.TestCase):
    def test_adapter_nll_equals_the_tool_nll(self):
        rng = np.random.default_rng(SEED + 12)
        doc, _ = syn.amplitude_sample(rng, 500, 1000)
        A = np.array(doc["data"]["re"]) + 1j * np.array(doc["data"]["im"])
        B = np.array(doc["mc"]["re"]) + 1j * np.array(doc["mc"]["im"])
        model = aa.AmplitudeModel(A, B, np.ones(B.shape[0]), np.ones(A.shape[0]))
        msd = aa.model_spec_document("amplitude-fit", aa.doc_amplitude_parts(doc["components"], A, B,
                                                                             np.ones(B.shape[0]), np.ones(A.shape[0])))
        spec = aa._bind(msd)
        ref = [1.0, 0.8, -2.0, 3.0]
        for th in ([1.2, 1.0, -3.0, 4.0], [0.5, -0.2, 1.0, 1.0]):
            dn = (spec.nll(th) - spec.nll(ref)) - (model.nll(th) - model.nll(ref))
            self.assertLessEqual(abs(dn), 1e-8 + 1e-12 * abs(model.nll(th)))
        d2, _ = syn.decay_sample(rng, 400)
        ctx = aa._context("time-fit", declared("no-tagging-asymmetry"))
        args = aa._decay_inputs(d2, ctx)
        dm = aa.DecayModel(*args, np.ones(len(d2["t"])))
        sd = aa._bind(aa.model_spec_document("time-fit", aa.decay_parts(d2, dm)))
        for th in ([0.7, 0.0], [0.2, -0.3]):
            self.assertLessEqual(abs((sd.nll(th) - sd.nll([0.5, 0.1])) - (dm.nll(th) - dm.nll([0.5, 0.1]))),
                                 1e-8 + 1e-12 * abs(dm.nll(th)))

    def test_documents_are_valid_model_specs(self):
        rng = np.random.default_rng(SEED + 13)
        doc, _ = syn.amplitude_sample(rng, 200, 400)
        A = np.array(doc["data"]["re"]) + 1j * np.array(doc["data"]["im"])
        B = np.array(doc["mc"]["re"]) + 1j * np.array(doc["mc"]["im"])
        msd = aa.model_spec_document("amplitude-fit", aa.doc_amplitude_parts(doc["components"], A, B,
                                                                             np.ones(B.shape[0]), np.ones(A.shape[0])))
        blocks = msd.pop("_blocks")
        rep = ms.check_document(msd, dataset=blocks)
        self.assertEqual(rep.get("status"), "ok", rep)
        self.assertIn(aa.AMPLITUDE_ID, ms.registered_adapters())
        self.assertIn(aa.DECAY_ID, ms.registered_adapters())


class Cli(unittest.TestCase):
    def test_help_and_malformed_input(self):
        r = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0)
        for op in aa.OPERATIONS:
            code, out = run_cli(op, {"unexpected": 1})
            self.assertEqual(code, 2, (op, out))
            self.assertEqual(out["status"], "rejected")


if __name__ == "__main__":
    unittest.main()
