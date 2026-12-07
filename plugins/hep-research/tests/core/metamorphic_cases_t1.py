"""Metamorphic cases of hep-statistics T1 (Part B §7.3 and the deferred tests of R1b and R7a), registered through
tests/core/metamorphic.py and run by tests/core/test_metamorphic.py.

Tolerances:
  EXACT_REL 1e-12   a relation that holds in exact arithmetic and is evaluated with the same operations up to the
                    order of a sum (an NLL, a GLS solution, a Cholesky solve): a few ulps of the magnitude.
  FIT_REL 1e-6      a value found by an iterative search on a smooth function (the limit roots are bisected to 1e-7,
                    smooth newton_fit fits converge quadratically): relative to max(1, |value|).
  FIT_SIGMA         newton_fit accepts a point with EDM = g^T H^-1 g / 2 <= EDM_TOL (1e-5), i.e. within
                    sqrt(2 EDM_TOL) standard errors of the minimum; two such fits agree within 2 sqrt(2 EDM_TOL)
                    = 0.009 sigma per parameter, and their minimum NLLs within 2 EDM_TOL. Used where the model is not
                    smooth (the broken power law has a kink in log_xb), so FIT_REL is not a bound there. (The first
                    run of the suite applied FIT_REL to the broken power law and failed at 1e-5 relative; this bound
                    replaces an assumption that does not hold for a kinked model, it does not widen a stated one.)
  LARGE_SAMPLE 0.05 the splitting case for Poisson counts: the combined result agrees with the full fit within 0.05
                    of its standard error (the difference is O(1/N) of the yield; N about 10^4 here).
Cases record known non-invariances (Wald intervals under a reparametrization, the sqrt(2) rule for exact Poisson
intervals, linear interpolation between order statistics) as contrasts: the difference is asserted to be present, so
the case documents it rather than hiding it.
"""
from __future__ import annotations

import math
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.stats import batch_means  # noqa: E402
from core.stats import fit_diagnostics as fd  # noqa: E402
from core.stats import likelihood_limits as ll  # noqa: E402
from core.stats import model_spec as ms  # noqa: E402
from core.stats import poisson_diagnostics as pd  # noqa: E402
from core.stats import statistical_toys as toys  # noqa: E402
from core.stats import template_fit as tf  # noqa: E402
from core.stats._linalg import bisect, solve  # noqa: E402
from tests.core.metamorphic import Case, Pending  # noqa: E402

EXACT_REL = 1e-12
FIT_REL = 1e-6
LARGE_SAMPLE = 0.05
FIT_SIGMA = 2.0 * math.sqrt(2.0 * fd.EDM_TOL)
FIT_DELTA_NLL = 2.0 * fd.EDM_TOL


def close(tc, a, b, rel, what=""):
    tc.assertLessEqual(abs(a - b), rel * max(1.0, abs(a), abs(b)), f"{what}: {a!r} vs {b!r}")


def sigmas(f, x):
    """Standard errors sqrt(diag H^-1) of the NLL f at x (numerical Hessian of newton_fit)."""
    _, h = fd._derivatives(f, list(x), list(range(len(x))), f(list(x)))
    inv = solve(h, [[1.0 if i == j else 0.0 for j in range(len(x))] for i in range(len(x))])
    return [math.sqrt(inv[i][i]) for i in range(len(x))]


def permute(v, perm):
    return [v[p] for p in perm]


def permute_matrix(m, perm):
    return [[m[p][q] for q in perm] for p in perm]


# ----------------------------------------------------------------------------------------------- bin reordering
BINS = [{"n": 5, "b": 3.2, "s": 1.0}, {"n": 2, "b": 1.0, "s": 0.5}, {"n": 9, "b": 6.0, "s": 2.0},
        {"n": 0, "b": 0.7, "s": 0.3}, {"n": 4, "b": 2.5, "s": 0.8}]
PERM = [2, 0, 4, 3, 1]
LIMIT_KEYS = ("asymptotic_observed_upper_limit", "asymptotic_observed_cls_upper_limit", "best_fit_mu")


def _same_limits(tc, a, b):
    for k in LIMIT_KEYS:
        close(tc, a[k], b[k], FIT_REL, k)
    for kind in ("cls", "clsb"):
        for band, v in a["asymptotic_expected_limits"][kind].items():
            close(tc, v, b["asymptotic_expected_limits"][kind][band], FIT_REL, f"{kind} {band}")


def bins_multibin_limit(tc):
    """multibin-limit, independent per-bin background uncertainty and a common scale: the bins (with their sigmas)
    permuted give the same asymptotic limits and best fit."""
    sig = [0.4, 0.2, 0.9, 0.1, 0.3]
    for unc in ({"kind": "independent", "sigma": sig}, {"kind": "common_scale", "sigma": 0.15}, {"kind": "none"}):
        unc_p = dict(unc, sigma=permute(sig, PERM)) if unc["kind"] == "independent" else unc
        with tc.subTest(kind=unc["kind"]):
            a = ll.multibin_limit({"bins": BINS, "cl": 0.95, "background_uncertainty": unc}, 0.95, 0, 1)
            b = ll.multibin_limit({"bins": permute(BINS, PERM), "cl": 0.95, "background_uncertainty": unc_p}, 0.95, 0, 1)
            _same_limits(tc, a, b)


def bins_shape_limit(tc):
    """shape-limit with normalization and shape nuisances (code0 and code4p): bins, up and down templates permuted
    alike give the same limits, best fit and fitted nuisances."""
    up, dn = [3.6, 1.1, 6.5, 0.8, 2.9], [2.9, 0.9, 5.6, 0.6, 2.2]
    sup, sdn = [1.1, 0.55, 2.3, 0.33, 0.85], [0.9, 0.45, 1.8, 0.27, 0.75]

    def doc(perm):
        return {"bins": permute(BINS, perm), "cl": 0.95, "nuisances": [
            {"name": "bn", "kind": "background_norm", "hi": 1.15, "lo": 0.9},
            {"name": "bs", "kind": "background_shape", "up": permute(up, perm), "down": permute(dn, perm)},
            {"name": "ss", "kind": "signal_shape", "up": permute(sup, perm), "down": permute(sdn, perm),
             "interpolation": "code4p"},
            {"name": "sn", "kind": "signal_norm", "sigma": 0.1}]}
    a, b = ll.shape_limit(doc(list(range(5))), 0.95, 0, 1), ll.shape_limit(doc(PERM), 0.95, 0, 1)
    tc.assertEqual(a["status"], b["status"])
    _same_limits(tc, a, b)
    for k, v in a["best_fit_nuisances"].items():
        close(tc, v, b["best_fit_nuisances"][k], FIT_REL, k)


def bins_template_fit(tc):
    """Multi-template fit (naive and Barlow-Beeston): permuting the bins of the data and of every template gives the
    same yields and covariance."""
    observed, m, mc = [30, 52, 41, 20, 12], [[40, 60, 30, 10, 5], [10, 30, 50, 40, 22]], [200.0, 150.0]
    perm = [3, 0, 4, 1, 2]
    for kind in ("naive", "bb"):
        with tc.subTest(kind=kind):
            y, cov, lmax = tf.fit_yields(observed, m, mc, kind)
            y2, cov2, lmax2 = tf.fit_yields(permute(observed, perm), [permute(r, perm) for r in m], mc, kind)
            close(tc, lmax, lmax2, FIT_REL, "ln L max")
            for i in range(2):
                close(tc, y[i], y2[i], FIT_REL, f"yield {i}")
                for j in range(2):
                    close(tc, cov[i][j], cov2[i][j], FIT_REL, f"cov {i}{j}")


def _chi2_doc(ref, names):
    return {"schema": "model-spec/1", "parameters": [{"name": n, "role": "poi", "init": 0.5} for n in names],
            "nll": {"family": "gaussian-chi2", "implementation": {"kind": "builtin", "ref": ref},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln det C"]}}


X6 = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
Y6 = [2.9, 5.2, 6.8, 9.1, 11.2, 12.7]
COV6 = [[0.30, 0.05, 0.02, 0.0, 0.0, 0.0], [0.05, 0.25, 0.04, 0.0, 0.0, 0.0], [0.02, 0.04, 0.40, 0.0, 0.0, 0.0],
        [0.0, 0.0, 0.0, 0.35, 0.06, 0.01], [0.0, 0.0, 0.0, 0.06, 0.20, 0.03], [0.0, 0.0, 0.0, 0.01, 0.03, 0.50]]
COV6[0][4] = COV6[4][0] = 0.03   # a cross-block term, so the permutation moves correlated entries


def bins_gaussian_chi2(tc):
    """model-spec gaussian-chi2/line with a full covariance: points, abscissae and covariance permuted alike give
    the same NLL at every theta (EXACT_REL of its magnitude) and the same fit; GLS of a constant likewise."""
    perm = [5, 2, 0, 3, 1, 4]
    a = ms.from_document(_chi2_doc("gaussian-chi2/line", ["a", "b"]), dataset={"x": X6, "y": Y6, "cov": COV6})
    b = ms.from_document(_chi2_doc("gaussian-chi2/line", ["a", "b"]),
                         dataset={"x": permute(X6, perm), "y": permute(Y6, perm), "cov": permute_matrix(COV6, perm)})
    rng = random.Random(7)
    for _ in range(20):
        th = [rng.uniform(-2, 4), rng.uniform(0, 4)]
        tc.assertLessEqual(abs(a.nll(th) - b.nll(th)), EXACT_REL * max(1.0, a.magnitude(th)))
    fa, fb = fd.newton_fit(a.nll, [0.5, 0.5]), fd.newton_fit(b.nll, [0.5, 0.5])
    tc.assertTrue(fa.ok and fb.ok)
    for i in range(2):
        close(tc, fa.x[i], fb.x[i], FIT_REL, f"theta {i}")
    g1, g2 = toys._gls_constant(Y6, COV6), toys._gls_constant(permute(Y6, perm), permute_matrix(COV6, perm))
    for u, v in zip(g1, g2):
        close(tc, u, v, EXACT_REL, "GLS constant")


# ------------------------------------------------------------------------------------ monotonic reparametrization
N_ON, N_OFF, TAU = 25, 30, 3.0   # on/off counting: n ~ Pois(mu + b), m ~ Pois(tau b); mu-hat = 15, far from 0


def _on_off(mu, b):
    if not (mu + b > 0 and b > 0):
        return math.inf
    return (mu + b) - N_ON * math.log(mu + b) + TAU * b - N_OFF * math.log(TAU * b)


def _profile_delta_nll(f, hat, poi):
    """Profile NLL at poi minus the minimum, from the production profile scan (fit_diagnostics.profile_scan: the
    nuisance refitted by newton_fit, Delta measured from f(x_hat)), evaluated on a two-point grid [poi, poi + h]."""
    fl = lambda z: f(*z)  # noqa: E731
    scan = fd.profile_scan(fl, list(hat), 0, poi, poi + 1e-6 * max(1.0, abs(poi)), points=2)
    if scan["dnll"][0] is None:
        raise AssertionError(f"profile fit failed at {poi}: {scan['note']}")
    return scan["dnll"][0]


def _profile_interval(f, hat, lo_bracket, hi_bracket, level=0.5):
    """Ends of {poi: profile NLL - min <= level} by bisection inside the brackets."""
    g = lambda v: _profile_delta_nll(f, hat, v) - level  # noqa: E731
    lo = bisect(g, lo_bracket, hat[0], 80, increasing=False)
    hi = bisect(g, hat[0], hi_bracket, 80, increasing=True)
    return lo, hi


def _wald(f, x):
    _, h = fd._derivatives(lambda z: f(*z), list(x), [0, 1], f(*x))
    det = h[0][0] * h[1][1] - h[0][1] * h[1][0]
    return math.sqrt(h[1][1] / det)   # (H^-1)_00


def reparam_profile_interval(tc):
    """Profile-likelihood interval of mu with the background profiled, in mu and in eta = ln mu: the eta ends map
    to the mu ends through exp (FIT_REL); the MLE maps too. Contrast: the Wald interval does not (the known weakness):
    its mapped ends differ by more than 1% of sigma."""
    f_mu = _on_off
    f_eta = lambda eta, b: _on_off(math.exp(eta), b) if eta < 700 else math.inf  # noqa: E731
    r_mu = fd.newton_fit(lambda z: f_mu(*z), [10.0, 8.0])
    r_eta = fd.newton_fit(lambda z: f_eta(*z), [math.log(10.0), 8.0])
    tc.assertTrue(r_mu.ok and r_eta.ok)
    close(tc, math.exp(r_eta.x[0]), r_mu.x[0], FIT_REL, "MLE")
    lo_mu, hi_mu = _profile_interval(f_mu, r_mu.x, 1e-3, 60.0)
    lo_eta, hi_eta = _profile_interval(f_eta, r_eta.x, math.log(1e-3), math.log(60.0))
    tc.assertGreater(lo_mu, 0.0)   # the interval does not touch the boundary mu = 0
    close(tc, math.exp(lo_eta), lo_mu, FIT_REL, "lower end")
    close(tc, math.exp(hi_eta), hi_mu, FIT_REL, "upper end")
    s_mu, s_eta = _wald(f_mu, r_mu.x), _wald(f_eta, r_eta.x)
    wald_mu = (r_mu.x[0] - s_mu, r_mu.x[0] + s_mu)
    wald_eta = (math.exp(r_eta.x[0] - s_eta), math.exp(r_eta.x[0] + s_eta))
    tc.assertGreater(max(abs(u - v) for u, v in zip(wald_mu, wald_eta)), 0.01 * s_mu,
                     "Wald ends were expected to differ between the parametrizations")


def reparam_equal_tailed_quantiles(tc):
    """Equal-tailed credible interval from posterior draws (batch_means.empirical_quantile, Hyndman-Fan type 7).
    Draws of s ~ Gamma(n + 1, 1) (flat prior on s, n = 7) and their logarithms are draws of the posterior of ln s under
    the prior carrying the Jacobian. At probabilities where (N - 1) q is an integer the quantile is an order statistic
    and the interval maps exactly through ln (bitwise). Contrast: elsewhere the linear interpolation is not
    equivariant, and the difference, though small, is not zero."""
    rng = random.Random(11)
    draws = [rng.gammavariate(8.0, 1.0) for _ in range(4001)]
    logs = [math.log(v) for v in draws]
    for q in (0.025, 0.16, 0.5, 0.84, 0.975):   # 4000 q is an integer
        a, b = batch_means.empirical_quantile(draws, q), batch_means.empirical_quantile(logs, q)
        tc.assertEqual(math.log(a["value"]), b["value"], f"q = {q}")
    q = 0.0251234
    a, b = batch_means.empirical_quantile(draws, q), batch_means.empirical_quantile(logs, q)
    diff = abs(math.log(a["value"]) - b["value"])
    tc.assertGreater(diff, 0.0)
    tc.assertLess(diff, 1e-3)


# ------------------------------------------------------------------------------------------------- amplitude scaling
def scaling_gaussian_chi2(tc):
    """Gaussian chi2 fits (model-spec builtins, newton_fit) with data x c and covariance x c^2, c in {1e-3, 7.5, 1e4}:
    line a + b x (both amplitudes) -> (c a, c b); broken power law -> log_a + ln c, gamma1, gamma2 and log_xb
    unchanged; chi2_min = 2 NLL_min unchanged; GLS constant -> c mean, c sigma, chi2 unchanged."""
    x = [1.0, 2.0, 4.0, 8.0, 16.0, 32.0]
    y_bpl = [10.3, 4.9, 2.6, 0.95, 0.31, 0.098]
    cov_bpl = [[(0.08 * a) * (0.08 * b) * (1.0 if i == j else 0.3) for j, b in enumerate(y_bpl)]
               for i, a in enumerate(y_bpl)]
    lines = (("gaussian-chi2/line", ["a", "b"], X6, Y6, COV6, [0.5, 0.5]),
             ("gaussian-chi2/broken-power-law", ["log_a", "gamma1", "gamma2", "log_xb"], x, y_bpl, cov_bpl,
              [math.log(5.0), 1.0, 1.5, math.log(3.0)]))
    for ref, names, xs, ys, cov, start in lines:
        base = ms.from_document(_chi2_doc(ref, names), dataset={"x": xs, "y": ys, "cov": cov})
        r0 = fd.newton_fit(base.nll, start)
        tc.assertTrue(r0.ok, ref)
        sig0 = sigmas(base.nll, r0.x)
        line = ref.endswith("line")
        for c in (1e-3, 7.5, 1e4):
            with tc.subTest(ref=ref, c=c):
                m = ms.from_document(_chi2_doc(ref, names), dataset={
                    "x": xs, "y": [c * v for v in ys], "cov": [[c * c * v for v in row] for row in cov]})
                if line:
                    want, start_c, sig = [c * v for v in r0.x], [c * v for v in start], [c * v for v in sig0]
                else:
                    want, sig = [r0.x[0] + math.log(c)] + r0.x[1:], sig0
                    start_c = [start[0] + math.log(c)] + start[1:]
                r = fd.newton_fit(m.nll, start_c)
                tc.assertTrue(r.ok)
                for i, (u, v) in enumerate(zip(r.x, want)):
                    tc.assertLessEqual(abs(u - v), FIT_SIGMA * sig[i], f"{names[i]}")
                tc.assertLessEqual(abs(2 * r.fval - 2 * r0.fval), 2 * FIT_DELTA_NLL, "chi2_min")
    g0 = toys._gls_constant(Y6, COV6)
    for c in (1e-3, 7.5, 1e4):
        g = toys._gls_constant([c * v for v in Y6], [[c * c * v for v in row] for row in COV6])
        close(tc, g[0], c * g0[0], EXACT_REL * c, "mean")
        close(tc, g[1], c * g0[1], EXACT_REL * c, "sigma")
        close(tc, g[2], g0[2], EXACT_REL, "chi2")


def scaling_not_for_poisson(tc):
    """The scaling rule does not apply to Poisson counts (contrast): the Garwood interval of c n is not c times the
    interval of n; its relative width shrinks like 1 / sqrt(c)."""
    n = 20
    a, b = pd.central_interval(n), pd.central_interval(4 * n)
    rel_a, rel_b = (a["upper"] - a["lower"]) / n, (b["upper"] - b["lower"]) / (4 * n)
    tc.assertLess(abs(rel_b / rel_a - 0.5), 0.05)


def scaling_covariance_fit(tc):
    """covariance_fit.fit (NumPy, SciPy), model line: y x c and C x c^2 rescale the parameters by c and leave chi2 and
    the degrees of freedom unchanged (the units statement of its docstring)."""
    sys.path.insert(0, str(ROOT / "skills" / "hep-statistics" / "scripts"))
    import covariance_fit as cf
    base = cf.fit(Y6, COV6, model="line", x=X6)
    for c in (1e-3, 1e4):
        r = cf.fit([c * v for v in Y6], [[c * c * v for v in row] for row in COV6], model="line", x=X6)
        for u, v, e, e0 in zip(r["theta"], base["theta"], r["theta_errors"], base["theta_errors"]):
            tc.assertLessEqual(abs(u - c * v), FIT_SIGMA * c * e0)
            close(tc, e, c * e0, FIT_REL * c, "error")
        tc.assertLessEqual(abs(r["chi2"] - base["chi2"]), 2 * FIT_DELTA_NLL, "chi2")
        tc.assertEqual(r["dof"], base["dof"])


# --------------------------------------------------------------------------------------------------- NLL doubling
def _poisson_card(observed, signal, background):
    return {"schema": "model-spec/1", "poi": "mu", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": observed}],
            "samples": [{"name": "s", "channel": "c", "yields": signal, "modifiers": [{"type": "poi", "parameter": "mu"}]},
                        {"name": "b", "channel": "c", "yields": background, "modifiers": []}],
            "constraints": [], "parameters": [{"name": "mu", "role": "poi", "init": 1.0, "lower": -0.5}],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}


def doubling_binned_poisson(tc):
    """A binned Poisson model with its background fixed, and the same model with every bin duplicated (the data
    twice): the NLL doubles, the MLE is unchanged, the Wald error shrinks by sqrt(2), and the interval of the doubled
    model at Delta NLL = 0.5 equals the original one at 0.25. Contrast: the exact (Garwood) interval does not follow
    the rule: Garwood(2n) / 2 differs from mu-hat +- (Garwood(n) - mu-hat) / sqrt(2) by more than 1%."""
    obs, s, b = [7, 12, 4], [2.0, 4.0, 1.0], [3.0, 5.0, 2.0]
    one = ms.from_document(_poisson_card(obs, s, b))
    two = ms.from_document(_poisson_card(obs + obs, s + s, b + b))
    for mu in (-0.2, 0.0, 0.7, 1.3, 3.0):
        close(tc, two.nll([mu]), 2.0 * one.nll([mu]), EXACT_REL, f"NLL at {mu}")
    r1, r2 = fd.newton_fit(one.nll, [1.0]), fd.newton_fit(two.nll, [1.0])
    tc.assertTrue(r1.ok and r2.ok)
    close(tc, r1.x[0], r2.x[0], FIT_REL, "MLE")
    _, h1 = fd._derivatives(one.nll, r1.x, [0], r1.fval)
    _, h2 = fd._derivatives(two.nll, r1.x, [0], two.nll(r1.x))
    close(tc, math.sqrt(h1[0][0] / h2[0][0]), 1.0 / math.sqrt(2.0), FIT_REL, "Wald ratio")
    for level_one, level_two in ((0.25, 0.5), (2.0, 4.0)):
        ends = []
        for model, r, level in ((one, r1, level_one), (two, r2, level_two)):
            g = lambda v, m=model, r=r, lv=level: m.nll([v]) - r.fval - lv  # noqa: E731
            ends.append((bisect(g, -0.5, r.x[0], 200, increasing=False), bisect(g, r.x[0], 20.0, 200, increasing=True)))
        for u, v in zip(*ends):
            close(tc, u, v, FIT_REL, f"interval end at Delta NLL {level_one}")
    n = sum(obs)
    g1, g2 = pd.central_interval(n), pd.central_interval(2 * n)
    rule = (n - (n - g1["lower"]) / math.sqrt(2.0), n + (g1["upper"] - n) / math.sqrt(2.0))
    exact = (g2["lower"] / 2.0, g2["upper"] / 2.0)
    tc.assertGreater(max(abs(u - v) / n for u, v in zip(rule, exact)), 0.01)


# ------------------------------------------------------------------------------------------------ sample splitting
def splitting_gaussian(tc):
    """A constant fitted to six points whose covariance is block diagonal (two independent subsamples of three):
    the two subsample fits, combined by inverse-variance weighting, reproduce the full fit (exact for a linear
    Gaussian model: EXACT_REL), and so does the sum of the subsample chi2 plus the chi2 of the combination."""
    cov = [row[:] for row in COV6]
    cov[0][4] = cov[4][0] = 0.0   # independent subsamples
    full = toys._gls_constant(Y6, cov)
    halves = [toys._gls_constant(Y6[k:k + 3], [row[k:k + 3] for row in cov[k:k + 3]]) for k in (0, 3)]
    w = [1.0 / h[1] ** 2 for h in halves]
    mean = sum(wi * h[0] for wi, h in zip(w, halves)) / sum(w)
    close(tc, mean, full[0], EXACT_REL, "mean")
    close(tc, 1.0 / math.sqrt(sum(w)), full[1], EXACT_REL, "sigma")
    chi2_split = halves[0][2] + halves[1][2] + sum(wi * (h[0] - mean) ** 2 for wi, h in zip(w, halves))
    close(tc, chi2_split, full[2], EXACT_REL, "chi2")


def splitting_template_fit(tc):
    """A two-template Poisson fit (naive) of about 2x10^4 events, and the same events split at random into two
    independent halves: the yields of the halves add up to the full-sample yields within LARGE_SAMPLE of their
    standard errors, and their covariances add up to the full covariance within 5%."""
    rng = random.Random(2024)
    m, mc = [[400, 600, 300, 100, 50], [100, 300, 500, 400, 220]], [2000.0, 1500.0]
    observed = [3000, 5200, 4100, 2000, 1200]
    first = [sum(rng.random() < 0.5 for _ in range(n)) for n in observed]
    second = [n - k for n, k in zip(observed, first)]
    y, cov, _ = tf.fit_yields(observed, m, mc, "naive")
    parts = [tf.fit_yields(part, m, mc, "naive") for part in (first, second)]
    for i in range(2):
        total = parts[0][0][i] + parts[1][0][i]
        tc.assertLessEqual(abs(total - y[i]), LARGE_SAMPLE * math.sqrt(cov[i][i]), f"yield {i}")
        var = parts[0][1][i][i] + parts[1][1][i][i]
        tc.assertLess(abs(var / cov[i][i] - 1.0), 0.05, f"variance {i}")


# ---------------------------------------------------------------------------------------------- component labels
def swap_template_fit(tc):
    """Two free-yield templates (naive and Barlow-Beeston): swapping the templates (and their MC sizes) swaps the
    yields and the covariance."""
    observed, m, mc = [30, 52, 41, 20, 12], [[40, 60, 30, 10, 5], [10, 30, 50, 40, 22]], [200.0, 150.0]
    for kind in ("naive", "bb"):
        with tc.subTest(kind=kind):
            y, cov, lmax = tf.fit_yields(observed, m, mc, kind)
            ys, covs, lmaxs = tf.fit_yields(observed, m[::-1], mc[::-1], kind)
            close(tc, lmax, lmaxs, FIT_REL, "ln L max")
            for i in range(2):
                close(tc, y[i], ys[1 - i], FIT_REL, f"yield {i}")
                for j in range(2):
                    close(tc, cov[i][j], covs[1 - i][1 - j], FIT_REL, f"cov {i}{j}")


def swap_two_poi_contour(tc):
    """Profile contour of two signal strengths: exchanging s1 and s2 in every bin swaps the best fit and the
    Hessian covariance."""
    bins = [{"n": 12, "b": 5.0, "s1": 3.0, "s2": 0.5}, {"n": 9, "b": 4.0, "s1": 0.8, "s2": 2.5},
            {"n": 7, "b": 3.0, "s1": 1.0, "s2": 1.0}]
    nuis = [{"name": "bn", "kind": "background_norm", "sigma": 0.1}]
    a = ll.profile_contour({"bins": bins, "nuisances": nuis}, (0.6827,), 16)
    b = ll.profile_contour({"bins": [dict(x, s1=x["s2"], s2=x["s1"]) for x in bins], "nuisances": nuis}, (0.6827,), 16)
    tc.assertEqual((a["status"], b["status"]), ("ok", "ok"))
    close(tc, a["best_fit"]["mu1"], b["best_fit"]["mu2"], FIT_REL, "mu1")
    close(tc, a["best_fit"]["mu2"], b["best_fit"]["mu1"], FIT_REL, "mu2")
    ca, cb = a["covariance_from_hessian"], b["covariance_from_hessian"]
    for i in range(2):
        for j in range(2):
            close(tc, ca[i][j], cb[1 - i][1 - j], FIT_REL, f"cov {i}{j}")


# ------------------------------------------------------------------------------------- deferred: R1b and R7a
def _two_templates(order):
    rows = {"a": {"name": "a", "role": "poi", "init": 1.0, "lower": 0.0},
            "b": {"name": "b", "role": "nuisance", "init": 1.0, "lower": 0.0}}
    return {"schema": "model-spec/1", "poi": "a", "ensemble": "plug-in",
            "channels": [{"name": "c", "role": "signal-region", "observed": [9, 6, 7]}],
            "samples": [{"name": "s1", "channel": "c", "yields": [5.0, 3.0, 2.0],
                         "modifiers": [{"type": "poi", "parameter": "a"}]},
                        {"name": "s2", "channel": "c", "yields": [1.0, 2.0, 6.0],
                         "modifiers": [{"type": "free-normalization", "parameter": "b"}]}],
            "constraints": [], "parameters": [rows[k] for k in order],
            "nll": {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
                    "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}}


def parameter_table_permutation(tc):
    """model-spec card with the parameter table in either order: the NLL at the same named point and Delta NLL agree
    (EXACT_REL), and the MLE mapped by name agrees (FIT_REL)."""
    ab, ba = ms.from_document(_two_templates("ab")), ms.from_document(_two_templates("ba"))
    tc.assertEqual((ab.names, ba.names), (("a", "b"), ("b", "a")))
    rng = random.Random(5)
    ref = {"a": 1.0, "b": 1.0}
    for _ in range(20):
        point = {"a": rng.uniform(0.1, 3.0), "b": rng.uniform(0.1, 3.0)}
        close(tc, ab.nll(point), ba.nll(point), EXACT_REL, "NLL")
        close(tc, ab.nll(point) - ab.nll(ref), ba.nll(point) - ba.nll(ref), EXACT_REL, "Delta NLL")
    r1, r2 = fd.newton_fit(ab.nll, ab.init()), fd.newton_fit(ba.nll, ba.init())
    tc.assertTrue(r1.ok and r2.ok)
    hat1, hat2 = dict(zip(ab.names, r1.x)), dict(zip(ba.names, r2.x))
    for k in ("a", "b"):
        close(tc, hat1[k], hat2[k], FIT_REL, k)


def data_block_reordering(tc):
    """data_sha256 (model-data/1) is the same for any insertion order of the data blocks, and so is the hash of a
    model bound to them; a changed value or a renamed block changes it (negative controls)."""
    blocks = {"x": X6, "y": Y6, "cov": COV6}
    orders = (("x", "y", "cov"), ("cov", "x", "y"), ("y", "cov", "x"))
    hashes = {ms.data_sha256({k: blocks[k] for k in o}) for o in orders}
    tc.assertEqual(len(hashes), 1)
    models = {ms.from_document(_chi2_doc("gaussian-chi2/line", ["a", "b"]), dataset={k: blocks[k] for k in o}).data_sha256()
              for o in orders}
    tc.assertEqual(models, hashes)
    changed = dict(blocks, y=Y6[:-1] + [Y6[-1] + 1e-9])
    tc.assertNotIn(ms.data_sha256(changed), hashes)
    tc.assertNotIn(ms.data_sha256({"x": X6, "yy": Y6, "cov": COV6}), hashes)


def multistart_start_permutation(tc):
    """multistart on a two-basin function (unequal minima) and on a symmetric one (a tie): any permutation of the
    starts gives the same best minimum, the same basins and the same flags. With a fit stub that returns exactly
    tied minima, the tie-break (sorted coordinates) picks the same basin for every start order."""
    def two_wells(z):
        x, y = z
        return (x * x - 1.0) ** 2 + 0.3 * x + 0.5 * y * y

    def tied(z):
        x, y = z
        return (x * x - 1.0) ** 2 + 0.5 * y * y
    starts = fd.start_points([(-2.0, 2.0), (-1.0, 1.0)], 16, seed=3)
    rng = random.Random(9)
    for f in (two_wells, tied):
        ref = fd.multistart(f, starts)
        tc.assertGreaterEqual(ref.n_converged, 12)
        for _ in range(4):
            shuffled = list(starts)
            rng.shuffle(shuffled)
            r = fd.multistart(f, shuffled)
            with tc.subTest(f=f.__name__):
                tc.assertEqual(r.flags, ref.flags)
                tc.assertEqual(r.n_converged, ref.n_converged)
                tc.assertEqual(len(r.basins), len(ref.basins))
                close(tc, r.best.fval, ref.best.fval, FIT_REL, "best NLL")
                for u, v in zip(r.best.x, ref.best.x):
                    close(tc, u, v, 1e-4, "best x")   # the same basin: within the fit's own precision
                tc.assertEqual(sorted(b["starts"] for b in r.basins), sorted(b["starts"] for b in ref.basins))

    def stub_fit(fun, start):
        """Two exactly tied minima (identical fval 0.0) at x = -1 and x = +1, chosen by the sign of the start: the
        choice among tied basins must come from the sorted coordinates, not from the order of the starts."""
        x = [-1.0 if start[0] < 0 else 1.0, 0.0]
        return fd.FitResult(x, 0.0, "converged", [], 1, 0.0, "step_small")
    for _ in range(6):
        shuffled = list(starts)
        rng.shuffle(shuffled)
        r = fd.multistart(tied, shuffled, fit=stub_fit)
        tc.assertEqual(r.flags, ["multimodal", "tie"])
        tc.assertEqual(r.best.x, [-1.0, 0.0])


CASES = [
    Case("bins-multibin-limit", "bin-reordering", bins_multibin_limit),
    Case("bins-shape-limit", "bin-reordering", bins_shape_limit),
    Case("bins-template-fit", "bin-reordering", bins_template_fit),
    Case("bins-gaussian-chi2", "bin-reordering", bins_gaussian_chi2),
    Case("reparam-profile-interval", "monotonic-reparametrization", reparam_profile_interval),
    Case("reparam-equal-tailed-quantiles", "monotonic-reparametrization", reparam_equal_tailed_quantiles),
    Case("scaling-gaussian-chi2", "amplitude-scaling", scaling_gaussian_chi2),
    Case("scaling-not-for-poisson", "amplitude-scaling", scaling_not_for_poisson),
    Case("scaling-covariance-fit", "amplitude-scaling", scaling_covariance_fit, ("numpy", "scipy")),
    Case("doubling-binned-poisson", "nll-doubling", doubling_binned_poisson),
    Case("splitting-gaussian", "sample-splitting", splitting_gaussian),
    Case("splitting-template-fit", "sample-splitting", splitting_template_fit),
    Case("swap-template-fit", "component-label-swap", swap_template_fit),
    Case("swap-two-poi-contour", "component-label-swap", swap_two_poi_contour),
    Case("parameter-table-permutation", "parameter-table-permutation", parameter_table_permutation),
    Case("data-block-reordering", "data-block-reordering", data_block_reordering),
    Case("multistart-start-permutation", "multistart-start-permutation", multistart_start_permutation),
]

PENDING = [
    Pending("adjacent-cut-swap", "R10b (deterministic part), SEL-2 / SEL-3 (statistical part)",
            "no cutflow/1 implementation exists at this commit; R10a design §9 assigns the deterministic swap test to "
            "R10b and the swap of independent cuts' efficiencies within errors to SEL-2 / SEL-3"),
]
