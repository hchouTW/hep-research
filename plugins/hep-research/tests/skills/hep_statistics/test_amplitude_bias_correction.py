"""hep-statistics FUP4-DOM9: the first-order bias correction of amplitude_and_angular.py amplitude-fit. SYNTHETIC.

Four-part test set (spec section 7.1); tolerances fixed before running:
- oracles, on a discrete population: L phase-space points, data = point l repeated n_l times, MC = every point
  repeated R times with weights mw_l / R, mw_l = n_l / t_l(theta0), so that the model probabilities
  p_l(theta0) = mw_l t_l / sum mw t equal n_l / N exactly. The maximum-likelihood estimate of the data is then theta0
  and every sample moment equals the model expectation. The subtracted bias is b(R) = parameters(bias_correction
  false) - parameters(default), the same fitted point. Its MC part is a sum of products of two per-MC-event
  influences, each 1 / R, over L R events, so it is exactly proportional to 1 / R while the data part does not depend
  on R: the data part is (R2 b(R2) - R1 b(R1)) / (R2 - R1) (R1 = 1, R2 = 3; Richardson, exact here);
  * independent implementation of the literature formula (Cox and Snell 1968, J. R. Stat. Soc. B 30, 248, eq. 20 in
    the usual transcription b^s = kappa^sr kappa^tu (kappa_rt,u + kappa_rtu / 2) / N; the paper was not read for
    this test, the formula is transcribed): cumulants of ln p_l by central finite differences of the defining
    expression (not the tool's analytic derivatives), K = 3 components on 40 points: relative 2e-3 of max |b|;
  * analytic: a saturated 3-point model with A = (1, 0), (0, 1), (1, 1) has t = 1, |c|^2, |1 + c|^2, so
    re c = (rho_3 - rho_2 - 1) / 2 with count ratios rho_a = (n_a / mw_a) / (n_1 / mw_1); the multinomial ratio bias
    E[rho^_a] - rho_a = rho_a / (N p_1) + O(N^-2) gives b(re c) = (rho_3 - rho_2) / (2 N p_1): relative 2e-3;
  * exhaustive: the same 3-point model at N = 4000 (counts 1200, 800, 2000): the exact sampling mean of the MLE's
    re c over every multinomial outcome (n_1 = 0 and outcomes without a real im c excluded, total excluded mass
    below 1e-9; the MLE per outcome from the closed form above) minus re c0 equals the tool's first-order data part
    within relative 1e-2 (the second-order term is about 1e-3 here);
  * symbolic (SymPy): a saturated model of three components on five points, the 1 / N term of the mean of theta(q) by
    implicit differentiation in exact rationals, all four coefficients: relative 2e-3;
- coverage: judged by the preregistered FUP4-DOM9 recovery3 study (docs/dev/hep-statistics-plan/studies/FUP4-DOM9;
  development record), not by a committed test;
- property (metamorphic): scaling component k's amplitudes by s maps its corrected coefficient to c_k / s (the
  expansion is equivariant under linear reparametrization); a global phase of every amplitude and a permutation of
  the events leave the corrected estimate unchanged: 1e-3 of the error (fit precision);
- negative benchmarks: weights kind sweights and bias_correction false give no correction (parameters equal the
  MLE, the uncertainty equals the MLE uncertainty, the reason is stated); a non-boolean bias_correction is rejected
  (exit 2);
- label and ledger propagation: the assumption ledger is identical with and without the correction; the reported
  covariance is J V J^T of the MLE covariance V with the reported jacobian J (relative 1e-9).
"""
import json
import math
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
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

SCRIPT = SCRIPTS / "amplitude_and_angular.py"
SEED = 20261219      # tests only; not a study seed


def _doc(names, data_rows, mc_rows, mc_w, start):
    return {"components": names, "data": {"re": data_rows.real.tolist(), "im": data_rows.imag.tolist()},
            "mc": {"re": mc_rows.real.tolist(), "im": mc_rows.imag.tolist(), "weights": mc_w.tolist()},
            "start": start}


def population(points, counts, theta0, replicas):
    """The discrete-population document (module docstring) and p_l(theta0)."""
    K = points.shape[1]
    c = np.concatenate([[1.0], np.asarray(theta0[0::2]) + 1j * np.asarray(theta0[1::2])])
    t = np.abs(points @ c) ** 2
    mw = counts / t
    data_rows = np.repeat(points, counts, axis=0)
    mc_rows = np.repeat(points, replicas, axis=0)
    names = ["S", "P", "NR"][:K] if K <= 3 else [f"c{k}" for k in range(K)]
    start = {names[k]: [float(theta0[2 * k - 2]), float(theta0[2 * k - 1])] for k in range(1, K)}
    return _doc(names, data_rows, mc_rows, np.repeat(mw / replicas, replicas), start), counts / counts.sum()


def data_part(points, counts, theta0):
    """The data part of the subtracted bias by the 1 / R extrapolation (module docstring); also b(1), b(3)."""
    b = {}
    for r in (1, 3):
        doc, _ = population(points, counts, theta0, r)
        on, off, b[r] = correction(doc)
        assert on["status"] == "ok", on.get("fit")   # only keys that existed before the correction (parent records)
        np.testing.assert_allclose(list(off["parameters"].values()), theta0, atol=1e-5)
    return (3 * b[3] - b[1]) / 2, b


def correction(doc, options=None):
    """(default output, bias_correction-false output, b = parameters(false) - parameters(default)), the
    subtracted bias at the same fitted point."""
    on = aa.op_amplitude_fit(doc, options)
    off = aa.op_amplitude_fit(dict(doc, bias_correction=False), options)
    names = list(off["parameters"])
    return on, off, np.array([off["parameters"][k] - on["parameters"][k] for k in names])


def cox_snell(points, mw, theta0, n_events, h=1e-3):
    """b = K^-1 (kappa_rs,t + kappa_rst / 2) K^-1 / N with expectations over p_l(theta0); derivatives of
    ln p_l(theta) = ln(mw_l t_l) - ln sum_j mw_j t_j by central finite differences."""
    p = len(theta0)

    def logp(th):
        c = np.concatenate([[1.0], np.asarray(th[0::2]) + 1j * np.asarray(th[1::2])])
        t = mw * np.abs(points @ c) ** 2
        return np.log(t) - math.log(t.sum())

    E = np.eye(p) * h
    th0 = np.asarray(theta0, float)

    def grad(th):
        return np.column_stack([(logp(th + E[r]) - logp(th - E[r])) / (2 * h) for r in range(p)])

    def hess(th):
        return np.stack([(grad(th + E[r]) - grad(th - E[r])) / (2 * h) for r in range(p)], axis=1)
    g, H = grad(th0), hess(th0)
    T = np.stack([(hess(th0 + E[r]) - hess(th0 - E[r])) / (2 * h) for r in range(p)], axis=1)
    pl = np.exp(logp(th0))
    Kinfo = -np.einsum("l,lrs->rs", pl, H)
    k21 = np.einsum("l,lrs,lt->rst", pl, H, g)
    k3 = np.einsum("l,lrst->rst", pl, T)
    Ki = np.linalg.inv(Kinfo)
    return Ki @ np.einsum("rtu,tu->r", k21 + 0.5 * k3, Ki) / n_events


class LiteratureFormula(unittest.TestCase):
    def test_correction_equals_cox_snell_on_a_discrete_population(self):
        rng = np.random.default_rng(SEED)
        L = 40
        points = syn.amplitudes(rng.random(L), 2 * rng.random(L) - 1)
        counts = rng.integers(20, 60, L)
        theta0 = np.array([syn.AMP_TRUTH[k] for k in ("re_P", "im_P", "re_NR", "im_NR")])
        b, _ = data_part(points, counts, theta0)
        c = np.concatenate([[1.0], theta0[0::2] + 1j * theta0[1::2]])
        ref = cox_snell(points, counts / np.abs(points @ c) ** 2, theta0, int(counts.sum()))
        scale = np.max(np.abs(ref))
        self.assertGreater(scale, 1e-3)
        np.testing.assert_allclose(b, ref, atol=2e-3 * scale)


class AnalyticRatio(unittest.TestCase):
    def test_saturated_three_point_model(self):
        points = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]], dtype=complex)
        counts = np.array([300, 200, 500])
        theta0 = np.array([0.6, 0.8])
        b, _ = data_part(points, counts, theta0)
        c = 0.6 + 0.8j
        rho2, rho3 = abs(c) ** 2, abs(1 + c) ** 2
        ref = (rho3 - rho2) / (2 * counts.sum() * counts[0] / counts.sum())
        self.assertAlmostEqual(b[0], ref, delta=2e-3 * abs(ref))


class ExhaustiveEnumeration(unittest.TestCase):
    def test_saturated_three_point_model_matches_the_exact_sampling_mean(self):
        from scipy.special import gammaln
        points = np.array([[1.0, 0.0], [0.0, 1.0], [1.0, 1.0]], dtype=complex)
        counts = np.array([1200, 800, 2000])
        theta0 = np.array([0.6, 0.8])
        b, _ = data_part(points, counts, theta0)
        N = int(counts.sum())
        p = counts / N
        t = np.array([1.0, abs(0.6 + 0.8j) ** 2, abs(1.6 + 0.8j) ** 2])
        mw = counts / t
        mean, mass, excluded = 0.0, 0.0, 0.0
        for n1 in range(N + 1):
            n2 = np.arange(N - n1 + 1)
            n3 = N - n1 - n2
            w = np.exp(gammaln(N + 1) - gammaln(n1 + 1) - gammaln(n2 + 1) - gammaln(n3 + 1)
                       + n1 * math.log(p[0]) + n2 * math.log(p[1]) + n3 * math.log(p[2]))
            if n1 == 0:
                excluded += w.sum()
                continue
            r2, r3 = (n2 / mw[1]) / (n1 / mw[0]), (n3 / mw[2]) / (n1 / mw[0])
            re = (r3 - r2 - 1) / 2
            ok = r2 - re ** 2 > 0
            mean += (w[ok] * re[ok]).sum()
            mass += w[ok].sum()
            excluded += w[~ok].sum()
        self.assertLess(excluded, 1e-9)
        exact = mean / mass - theta0[0]
        self.assertAlmostEqual(b[0], exact, delta=1e-2 * abs(exact))


class SymbolicExpansion(unittest.TestCase):
    """Three components on five points: four fractions fix the four parameters, so the model is saturated and the MLE
    is the function theta(q) of the observed fractions q defined by the ratios p_l(theta) / p_5(theta) = q_l / q_5."""
    POINTS = ((1, 0, 0), (1, 1, 0), (1, 1j, 0), (1, 0, 1), (1, 0.5j, 1j))
    COUNTS, THETA0 = (300, 260, 180, 240, 220), ("3/5", "4/5", "-2/5", "3/10")

    def expansion(self):
        """Mean of theta(q) - theta(p) to order 1 / N, in exact rationals: SymPy differentiates the defining equations
        implicitly (first and second derivatives of theta(q)) and takes the covariance of the fractions from the
        logarithm of the multinomial moment generating function; no likelihood, score or bias formula enters."""
        import sympy as sp
        th = sp.symbols("a b c d", real=True)
        c = [sp.Integer(1), th[0] + sp.I * th[1], th[2] + sp.I * th[3]]
        at = dict(zip(th, map(sp.Rational, self.THETA0)))
        amp = [sum(sp.nsimplify(x) * y for x, y in zip(row, c)) for row in self.POINTS]
        t = [sp.expand(sp.re(a) ** 2 + sp.im(a) ** 2) for a in amp]
        n = sum(self.COUNTS)
        p = [sp.Rational(k, n) for k in self.COUNTS]
        w = [q / v.subs(at) for q, v in zip(p, t)]
        q = sp.symbols("q1:5")
        rest = 1 - sum(q)
        eqs = [w[k] * t[k] * rest - q[k] * w[4] * t[4] for k in range(4)]
        f = [sp.Function(s.name)(*q) for s in th]
        eqs = [e.subs(dict(zip(th, f))) for e in eqs]
        here = {**dict(zip(f, at.values())), **dict(zip(q, p))}

        def solved(order):
            """Values of the derivatives of theta(q) with respect to the variables `order`, from the equations."""
            unknown = [g.diff(*order) for g in f]
            symbols = sp.symbols("u1:5")
            rows = [sp.diff(e, *order).doit().subs(dict(zip(unknown, symbols))).subs(known).subs(here) for e in eqs]
            sol = sp.solve(rows, symbols, dict=True)[0]
            return dict(zip(unknown, (sol[s] for s in symbols)))
        known = {}
        for a in q:
            known.update(solved((a,)))
        s = sp.symbols("s1:6")
        log_mgf = sp.log(sum(x * sp.exp(y) for x, y in zip(p, s)))
        zero = {y: 0 for y in s}
        bias = [sp.Integer(0)] * 4
        for i in range(4):
            for j in range(i, 4):
                cov = sp.diff(log_mgf, s[i], s[j]).subs(zero) / n
                second = solved((q[i], q[j]))
                for k, g in enumerate(f):
                    bias[k] += (sp.Rational(1, 2) if i == j else 1) * second[g.diff(q[i], q[j])] * cov
        self.assertTrue(all(b.is_Rational for b in bias), bias)
        return np.array([float(b) for b in bias])

    def test_three_components_against_the_sympy_expansion(self):
        """Oracle (symbolic): the subtracted data part equals the exact 1 / N term for all four coefficients, relative
        2e-3 of the largest (the tolerance of the other oracles here), and it is not small on the scale of the test."""
        try:
            want = self.expansion()
        except ImportError:
            self.skipTest("SymPy is not installed")
        points = np.array(self.POINTS, dtype=complex)
        theta0 = np.array([float(Fraction(x)) for x in self.THETA0])
        b, _ = data_part(points, np.array(self.COUNTS), theta0)
        scale = np.max(np.abs(want))
        self.assertGreater(scale, 1e-3)
        np.testing.assert_allclose(b, want, atol=2e-3 * scale)


class Properties(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(SEED + 1)
        cls.doc, _ = syn.amplitude_sample(rng, 800, 2000)
        cls.out = aa.op_amplitude_fit(cls.doc)

    def transformed(self, fn):
        doc = json.loads(json.dumps(self.doc))
        for blk in ("data", "mc"):
            z = np.array(doc[blk]["re"]) + 1j * np.array(doc[blk]["im"])
            z = fn(z)
            doc[blk]["re"], doc[blk]["im"] = z.real.tolist(), z.imag.tolist()
        return doc

    def test_scaling_a_component_rescales_its_corrected_coefficient(self):
        s = 2.5
        doc = self.transformed(lambda z: z * np.array([1.0, 1.0, s]))
        doc["start"] = {"P": self.doc["start"]["P"], "NR": [v / s for v in self.doc["start"]["NR"]]}
        out = aa.op_amplitude_fit(doc)
        err = self.out["uncertainty"]["total"]
        for k in ("re_P", "im_P"):
            self.assertAlmostEqual(out["parameters"][k], self.out["parameters"][k], delta=1e-3 * err[k])
        for k in ("re_NR", "im_NR"):
            self.assertAlmostEqual(s * out["parameters"][k], self.out["parameters"][k], delta=1e-3 * err[k])
            self.assertAlmostEqual(s * out["bias_correction"]["bias"][k], self.out["bias_correction"]["bias"][k],
                                   delta=1e-3 * err[k])

    def test_global_phase_and_event_order_leave_it_unchanged(self):
        rng = np.random.default_rng(SEED + 2)
        perm_d, perm_m = rng.permutation(800), rng.permutation(2000)
        doc = self.transformed(lambda z: z * np.exp(0.7j))
        for blk, perm in (("data", perm_d), ("mc", perm_m)):
            for part in ("re", "im"):
                doc[blk][part] = [doc[blk][part][i] for i in perm]
        out = aa.op_amplitude_fit(doc)
        for k, v in self.out["parameters"].items():
            self.assertAlmostEqual(out["parameters"][k], v, delta=1e-3 * self.out["uncertainty"]["total"][k])


class NegativeAndLedger(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(SEED + 3)
        cls.doc, _ = syn.amplitude_sample(rng, 400, 1000)
        cls.on = aa.op_amplitude_fit(cls.doc)

    def assert_uncorrected(self, out, reason):
        corr = out["bias_correction"]
        self.assertFalse(corr["applied"])
        self.assertIn(reason, corr["reason"])
        self.assertEqual(out["parameters"], out["parameters_mle"])
        self.assertEqual(out["uncertainty"], out["uncertainty_mle"])

    def test_disabled_correction_reports_the_mle(self):
        off = aa.op_amplitude_fit(dict(self.doc, bias_correction=False))
        self.assert_uncorrected(off, "disabled")
        self.assertEqual(off["parameters"], self.on["parameters_mle"])
        self.assertTrue(self.on["bias_correction"]["applied"])
        self.assertNotEqual(self.on["parameters"], self.on["parameters_mle"])

    def test_sweights_fits_are_not_corrected(self):
        rng = np.random.default_rng(SEED + 4)
        sig, _ = syn.amplitude_sample(rng, 400, 1000)
        nb = 150
        bkg = syn.amplitudes(rng.random(nb), 2 * rng.random(nb) - 1)
        m = np.concatenate([np.clip(rng.normal(0.5, 0.05, 400), 0, 1), rng.random(nb)])
        F = np.column_stack([np.exp(-0.5 * ((m - 0.5) / 0.05) ** 2) / (0.05 * math.sqrt(2 * math.pi)), np.ones(m.size)])
        doc = dict(sig, data={"re": sig["data"]["re"] + bkg.real.tolist(), "im": sig["data"]["im"] + bkg.imag.tolist()},
                   weights={"kind": "sweights", "discriminant": F.tolist(), "component": 0})
        out = aa.op_amplitude_fit(doc)
        self.assertEqual(out["status"], "ok", out.get("fit"))
        self.assert_uncorrected(out, "sweights")

    def test_non_boolean_switch_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "in.json"
            p.write_text(json.dumps(dict(self.doc, bias_correction="yes")))
            r = subprocess.run([sys.executable, str(SCRIPT), "amplitude-fit", "--input", str(p)],
                               capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 2, r.stdout)
        self.assertEqual(json.loads(r.stdout)["status"], "rejected")

    def test_ledger_is_unchanged_and_the_covariance_is_mapped(self):
        off = aa.op_amplitude_fit(dict(self.doc, bias_correction=False))
        self.assertEqual(self.on["assumption_ledger"], off["assumption_ledger"])
        names = self.on["covariance"]["parameters"]
        J = np.array(self.on["bias_correction"]["jacobian"])
        for part in ("statistical", "mc_integration"):
            V = np.array(off["covariance"][part])
            np.testing.assert_allclose(np.array(self.on["covariance"][part]), J @ V @ J.T, rtol=1e-9, atol=1e-15)
        tot = np.array(self.on["covariance"]["total"])
        for i, k in enumerate(names):
            self.assertAlmostEqual(self.on["uncertainty"]["total"][k], math.sqrt(tot[i, i]), delta=1e-12)
            self.assertAlmostEqual(self.on["uncertainty_mle"]["total"][k], off["uncertainty"]["total"][k],
                                   delta=1e-12)


if __name__ == "__main__":
    unittest.main()
