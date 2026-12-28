"""modulation_series_fit.py c90-fit, joint stage-1 form: the reported Delta t is the maximum-likelihood estimate minus
its first-order bias (hep-statistics FUP4-BENCH, sci-fix C90-FIT-DT-FIRST-ORDER-BIAS).

- Oracle (independent implementation, located formula): the first-order bias of a least-squares estimate with known
  errors, B(beta_hat) = (D^T D)^-1 D^T xi_1 with xi_1,i = -(sigma^2 / 2) tr[(D^T D)^-1 d^2 mu_i / d beta^2]
  (Patriota and Lemonte, arXiv:0812.3612v3 = Stat. Probab. Lett. 79 (2009) 1655, sec. 4 "Special models", the
  univariate nonlinear model with Sigma = sigma^2 I; it agrees with Cook, Tsai and Wei 1986, Eq. (3), and with Box
  1971). Here it is evaluated in whitened form (sigma = 1) with the C90 model written out again (exp form, not the
  tool's tanh form) and every first and second derivative taken by central finite differences of that model, at the
  noise-free truth (where the maximum-likelihood estimate is the truth). The tool's reported Delta t must be
  830 - B to 1e-3 days (finite-difference accuracy about 1e-6 days).
- Invariants (property): the correction does not change when every time is shifted by a constant (t_rev moved) or
  when the ratio values and errors are scaled by one constant.
- Coverage of the bias claim (SLOW tier, HEP_SLOW_TESTS=1): 20000 Gaussian toys of a 7-bin, 80-rotation synthetic
  series with 8% errors (seed 20261220, a unit-test seed outside every study stream): the reported Delta t has a
  mean within 3 standard errors of the truth; the negative control (the maximum-likelihood Delta t, the pre-fix
  output) is below the truth by more than 3 standard errors and agrees with the first-order prediction within 3
  standard errors plus 25% of the prediction (second-order terms). The fast tier runs 300 of these toys as a smoke
  check (convergence only) and claims nothing.
All tolerances were fixed before the first run.
"""
from __future__ import annotations

import copy
import json
import math
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "hep-statistics" / "scripts"
for _p in (str(ROOT), str(SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

try:
    import numpy as np
    import scipy  # noqa: F401
    HAVE_SCIPY = True
except ImportError:  # pragma: no cover
    np = None
    HAVE_SCIPY = False

NEEDS_SCIPY = unittest.skipUnless(HAVE_SCIPY, "NumPy/SciPy missing")
AMS_RECORD = ROOT / "profiles" / "experiments" / "ams-02" / "datasets" / "positron-to-electron-ratio-br-2018.json"
EDGES = [1.0, 1.6, 2.5, 4.0, 6.0, 9.0, 14.0, 21.0]
TRUTH = {"transition_days": 830, "tau_days": 580, "rho": -0.33, "c_at_1gev": 1.0, "e_zero_gev": 20.0,
         "r0_rotations": 20}
START = {"transition_days": 600.0, "t_half_days": 0.0}
DELTA_80_SOURCE = 4.39          # C90: Delta_80 (VALIDATION CRFLUX-R4, ams02:C90)
ORACLE_TOL_DAYS = 1e-3
TOY_SEED, TOY_N, TOY_REL = 20261220, 20000, 0.08
SMOKE_N = 300


def model(t, r0, c, th, dt):
    """C90 Eq. (17) in its exp form: R0 [1 + C / (exp(-(t - t_half) / (Delta t / Delta_80)) + 1)]."""
    return r0 * (1.0 + c / (np.exp(-(t - th) / (dt / DELTA_80_SOURCE)) + 1.0))


def independent_bias(t, sigma, params, dt) -> float:
    """B for Delta t: params (nl, 3) of (R0, C, t_half) per low bin, sigma (len(t), nl); finite differences only."""
    nl = params.shape[0]
    npar = 1 + 3 * nl

    def point_params(k, theta):
        return theta[1 + 3 * k], theta[2 + 3 * k], theta[3 + 3 * k], theta[0]

    theta = np.concatenate([[dt], params.ravel()])
    steps = 1e-4 * np.maximum(np.abs(theta), 1.0)

    def mu(theta_):
        return np.stack([model(t, *point_params(k, theta_)) / sigma[:, k] for k in range(nl)], axis=1).ravel()

    D = np.zeros((t.size * nl, npar))
    for a in range(npar):
        e = np.zeros(npar)
        e[a] = steps[a]
        D[:, a] = (mu(theta + e) - mu(theta - e)) / (2 * steps[a])
    V = np.linalg.inv(D.T @ D)
    xi = np.zeros(t.size * nl)
    for k in range(nl):
        idx = [0, 1 + 3 * k, 2 + 3 * k, 3 + 3 * k]
        for ia, a in enumerate(idx):
            for b in idx[ia:]:
                ea = np.zeros(npar)
                eb = np.zeros(npar)
                ea[a] = steps[a]
                eb[b] = steps[b]
                second = (mu(theta + ea + eb) - mu(theta + ea - eb) - mu(theta - ea + eb) + mu(theta - ea - eb)) / (
                    4 * steps[a] * steps[b])
                w = V[a, b] * (1.0 if a == b else 2.0)
                rows = np.arange(t.size) * nl + k
                xi[rows] += -0.5 * w * second[rows]
    return float((V @ D.T @ xi)[0])


def synthetic(rel: float):
    import modulation_series_fit as tool
    periods = [{"bartels_rotation": r, "period": f"BR{r}", "data": {"edges": EDGES, "values": [0.2] * 7,
                                                                   "uncertainties": [{"values": [0.004] * 7}]}}
               for r in range(2440, 2520)]
    table = tool.RatioData({"extension": {"periods": periods, "dataset_id": "synthetic",
                                          "observable": {"variables": [{"name": "energy", "unit": "GeV"}]}}})
    truth = tool.c90_truth(table, TRUTH)
    d = copy.copy(table)
    d.y = truth["mean"]
    d.sigma = rel * truth["mean"]
    return d, truth


def truth_params(d, truth):
    lo = np.where(d.low)[0]
    return lo, np.array([[truth["bins"][i]["r0"], truth["bins"][i]["c"], truth["bins"][i]["t_half_days"]] for i in lo])


@NEEDS_SCIPY
class Oracle(unittest.TestCase):
    def check(self, d, truth):
        import modulation_series_fit as tool
        f = tool.c90_fit(d, truth["mean"], START)
        self.assertTrue(f["converged"], f.get("reason"))
        lo, q = truth_params(d, truth)
        b = independent_bias(d.t, d.sigma[:, lo], q, float(TRUTH["transition_days"]))
        self.assertLess(b, 0.0)
        self.assertAlmostEqual(f["stage1"]["transition_days"], TRUTH["transition_days"] - b, delta=ORACLE_TOL_DAYS)
        return b

    def test_synthetic_series_matches_the_located_first_order_bias(self):
        d, truth = synthetic(0.06)
        self.check(d, truth)

    @unittest.skipUnless(AMS_RECORD.is_file(), "the AMS-02 dataset records are absent (no-AMS run)")
    def test_t2_4_design_matches_the_located_first_order_bias(self):
        import modulation_series_fit as tool
        table = tool.RatioData(json.loads(AMS_RECORD.read_text(encoding="utf-8")))
        truth = tool.c90_truth(table, TRUTH)
        d = copy.copy(table)
        d.sigma = table.sigma * (truth["mean"] / table.y)
        b = self.check(d, truth)
        sd = 22.614                     # Fisher sigma of Delta t at this truth (VALIDATION CRFLUX-R4: 22.61 d)
        self.assertAlmostEqual(b / sd, -0.088, delta=0.005)


def implicit_bias(t, sigma, params, dt) -> float:
    """The same quantity without a bias formula: the least-squares estimate is the function theta(y) defined by the
    vanishing gradient of S = sum ((y - mu) / sigma)^2 / 2, and to first order its mean over Gaussian errors is
    theta(mu) + sum_i sigma_i^2 (d^2 theta / d y_i^2) / 2. SymPy differentiates S (up to third order in the parameters
    and once more in y); the derivatives of theta(y) follow from differentiating gradient(theta(y), y) = 0 twice."""
    import sympy as sp
    y, s, tt, r0, c, th, d = sp.symbols("y s t r0 c th d", real=True)
    mu = r0 * (1 + c / (sp.exp(-(tt - th) / (d / sp.Rational("4.39"))) + 1))
    loss = ((y - mu) / s) ** 2 / 2
    par = (d, r0, c, th)
    args = (tt, y, s, r0, c, th, d)

    def table(expr_of, *shape):
        cells = [expr_of(*i).subs(y, mu) for i in np.ndindex(*shape)]     # the data at the truth
        f = sp.lambdify(args, cells, "numpy", cse=True)
        return lambda *a: np.array([np.broadcast_to(v, np.shape(a[0])) for v in f(*a)]).reshape(*shape, -1)
    second = table(lambda a, b: sp.diff(loss, par[a], par[b]), 4, 4)
    third = table(lambda a, b, e: sp.diff(loss, par[a], par[b], par[e]), 4, 4, 4)
    grad_y = table(lambda a: sp.diff(loss, par[a], y), 4)
    second_y = table(lambda a, b: sp.diff(loss, par[a], par[b], y), 4, 4)
    nl = params.shape[0]
    npar = 1 + 3 * nl
    hess, cube = np.zeros((npar, npar)), np.zeros((npar, npar, npar))
    blocks = []
    for k in range(nl):
        idx = np.array([0, 1 + 3 * k, 2 + 3 * k, 3 + 3 * k])
        a = (t, np.zeros_like(t), sigma[:, k], *params[k], dt)
        hess[np.ix_(idx, idx)] += second(*a).sum(-1)
        cube[np.ix_(idx, idx, idx)] += third(*a).sum(-1)
        blocks.append((idx, grad_y(*a), second_y(*a), sigma[:, k]))
    inverse = np.linalg.inv(hess)
    total = 0.0
    for idx, gy, hy, sig in blocks:
        for i in range(t.size):
            first = -inverse[:, idx] @ gy[:, i]
            source = np.einsum("abc,b,c->a", cube, first, first)
            source[idx] += 2 * hy[:, :, i] @ first[idx]
            total += 0.5 * sig[i] ** 2 * float(-inverse[0] @ source)
    return total


@NEEDS_SCIPY
class FirstOrderMean(unittest.TestCase):
    """Two more oracles of the reported Delta t; tolerances fixed before the first run."""

    def test_reported_transition_against_the_sympy_expansion(self):
        """Symbolic: 830 minus the first-order mean shift of implicit_bias (SymPy derivatives), to 1e-3 days."""
        import modulation_series_fit as tool
        try:
            import sympy  # noqa: F401
        except ImportError:
            self.skipTest("SymPy is not installed")
        d, truth = synthetic(0.06)
        lo, q = truth_params(d, truth)
        shift = implicit_bias(d.t, d.sigma[:, lo], q, float(TRUTH["transition_days"]))
        self.assertLess(shift, -1.0)
        f = tool.c90_fit(d, truth["mean"], START)
        self.assertTrue(f["converged"], f.get("reason"))
        self.assertAlmostEqual(f["stage1"]["transition_days"], TRUTH["transition_days"] - shift, delta=ORACLE_TOL_DAYS)

    def test_reported_transition_has_the_true_mean_to_first_order(self):
        """General result: the bias E[estimate] - truth of an unbiased estimator is zero (PDG RPP 2024, sec. 40.2 (b)).
        The mean over the Gaussian errors is taken with the rule that is exact for polynomials up to third order in
        them: f(0) + sum_i [f(+h e_i) + f(-h e_i) - 2 f(0)] / (2 h^2), h = 1 standard deviation, one fit of the tool
        per point. The mean of the reported Delta t is 830 within 0.01 of its standard error; that of the
        maximum-likelihood estimate (the output before the fix) is not (negative control; its first guess, more than
        0.05 below, assumed a too small standard error and was replaced by the same 0.01 check)."""
        import modulation_series_fit as tool
        d, truth = synthetic(0.06)
        d.t, d.sigma, mean = d.t[::2], d.sigma[::2] / math.sqrt(2.0), truth["mean"][::2]

        def reported(y):
            f = tool.c90_fit(d, y, START)
            self.assertTrue(f["converged"], f.get("reason"))
            s1 = f["stage1"]
            return np.array([s1["transition_days"], s1.get("transition_days_mle", s1["transition_days"])]), s1[
                "transition_days_sigma"]
        centre, sd = reported(mean)
        total = centre.copy()
        for i, k in np.ndindex(d.t.size, d.sigma.shape[1]):
            if not d.low[k]:
                continue                          # stage 1 (Delta t) reads the bins below the split only
            for sign in (1.0, -1.0):
                y = mean.copy()
                y[i, k] += sign * d.sigma[i, k]
                total += 0.5 * (reported(y)[0] - centre)
        shift = (total - TRUTH["transition_days"]) / sd
        self.assertLess(abs(shift[0]), 0.01, (total, sd))
        self.assertGreater(abs(shift[1]), 0.01, (total, sd))   # negative control: uncorrected, the same check fails


@NEEDS_SCIPY
class Invariants(unittest.TestCase):
    def test_time_shift_and_scale_leave_the_correction_unchanged(self):
        import modulation_series_fit as tool
        d, truth = synthetic(0.06)
        base = tool.c90_fit(d, truth["mean"], START)["stage1"]
        shifted = copy.copy(d)
        shifted.t = d.t + 365.25
        s1 = tool.c90_fit(shifted, truth["mean"], dict(START, t_half_days=365.25))["stage1"]
        scaled = copy.copy(d)
        scaled.sigma = 7.0 * d.sigma
        s2 = tool.c90_fit(scaled, 7.0 * truth["mean"], START)["stage1"]
        for s in (s1, s2):
            self.assertAlmostEqual(s["transition_days_first_order_bias"], base["transition_days_first_order_bias"],
                                   delta=1e-6 * abs(base["transition_days_first_order_bias"]))
            self.assertAlmostEqual(s["transition_days"], base["transition_days"], delta=1e-6)


def toy_estimates(n: int):
    import modulation_series_fit as tool
    d, truth = synthetic(TOY_REL)
    rng = np.random.default_rng(TOY_SEED)
    rep, mle, failed = [], [], 0
    for _ in range(n):
        y = truth["mean"] + d.sigma * rng.standard_normal(d.sigma.shape)
        f = tool.c90_fit(d, y, START)
        if not f["converged"]:
            failed += 1
            continue
        rep.append(f["stage1"]["transition_days"])
        mle.append(f["stage1"].get("transition_days_mle", f["stage1"]["transition_days"]))
    lo, q = truth_params(d, truth)
    predicted = independent_bias(d.t, d.sigma[:, lo], q, float(TRUTH["transition_days"]))
    return np.array(rep), np.array(mle), failed, predicted


@NEEDS_SCIPY
class ToySmoke(unittest.TestCase):
    def test_toys_converge(self):
        rep, _, failed, _ = toy_estimates(SMOKE_N)
        self.assertLessEqual(failed, SMOKE_N // 100)
        self.assertTrue(np.all(np.isfinite(rep)))


@NEEDS_SCIPY
class ToyClosure(unittest.TestCase):
    def setUp(self):
        if os.environ.get("HEP_SLOW_TESTS") != "1":
            self.skipTest("slow: set HEP_SLOW_TESTS=1 (the toy closure of the bias claim)")

    def test_reported_transition_is_unbiased_and_the_mle_is_not(self):
        rep, mle, failed, predicted = toy_estimates(TOY_N)
        self.assertLessEqual(failed, TOY_N // 100)
        n = rep.size
        se_rep = rep.std(ddof=1) / math.sqrt(n)
        se_mle = mle.std(ddof=1) / math.sqrt(n)
        truth = float(TRUTH["transition_days"])
        self.assertLessEqual(abs(rep.mean() - truth), 3 * se_rep, (rep.mean(), se_rep))
        # negative control: the maximum-likelihood estimate (the output before the fix) is biased as predicted
        self.assertLess(mle.mean() - truth, -3 * se_mle, (mle.mean(), se_mle))
        self.assertLessEqual(abs((mle.mean() - truth) - predicted), 3 * se_mle + 0.25 * abs(predicted),
                             (mle.mean() - truth, predicted, se_mle))


if __name__ == "__main__":
    unittest.main()
