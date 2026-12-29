#!/usr/bin/env python3
"""Resonance searches: BumpHunter, template scans in mass and width with the look-elsewhere effect, and signal plus
interference with a coupling of either sign (hep-statistics DOM-8). NumPy and SciPy are imported when used.

Every result is labeled [General method]; nothing here is the performance of any experiment. The mass and width of a
resonance are undefined when its amplitude is zero (the Davies problem), so every global p-value over a scan comes from
background-only toys of the whole scan, never from a local asymptotic formula; the Euler-characteristic expansion of
the look-elsewhere effect is a cross-check of those toys. Toys use toy_ensemble.toy_seed(seed, i).

Subcommands:
  bumphunter   BumpHunter (Choudalakis 2011) on a binned spectrum with a known background: every window of
               --min-width to --max-width contiguous bins, the Poisson probability of at least the observed count in
               the window (--sides excess; deficit: at most; both), the statistic t = -ln(smallest p) over all windows,
               and the global p = the fraction of background-only toys whose t reaches the observed one (exact
               Poisson tails, in log space below the double range: ln_local_p; no sideband requirement). The local
               p of the best window is reported with the trials factor (global / local).
  scan         template scan: q0 (one-sided, amplitude >= 0, known background: the q0 of look_elsewhere.py) at every
               signal template; templates are Gaussian shapes on a mass x width grid, or reference templates at a
               few masses morphed between neighbours (vertical, horizontal or moment morphing of syst_templates.py,
               MOD-2) with a leave-one-out closure check. Global p from background-only toys of the whole field; the
               look-elsewhere expansion from the same toys: Gross-Vitells (one width, upcrossings at the first
               --fit-levels value) or the Vitells-Gross Euler characteristic (two or more widths;
               core/stats/euler_characteristic.py, TST-5), with its run-time check against the toys.
  interference-test
               signal plus interference: nu_k = b_k + g^2 S_k + g I_k (S_k >= 0; I_k of either sign; optional
               Gaussian-constrained normalization nuisances on the background, or on the signal, scaling S and I by
               the same factor; the factor of a nuisance theta of width w is the HistFactory code-4 response of
               model_spec.py: (1 + w)^theta above theta = 1, (1 - w)^(-theta) below -1, a polynomial between, not
               1 + w theta). The test of g = 0 is done in g with both signs allowed: q = 2 (NLL(g = 0, nuisances
               profiled) - NLL_min) on the model-spec/1 card of the model (core/stats/model_spec.py) with the INF-1
               fits (core/stats/intervals.py) started on both sides of 0. The local p comes from toys (--toys);
               an asymptotic reference is computed only where a closed form holds (--asymptotic): constant
               r = I_k / S_k (P(q > u) = 2 Phi(-sqrt u) for u <= d^2 and Phi(-sqrt u) + Phi(-(u + d^2) / (2 d))
               above, d = h_min / sigma_h, h = g^2 + r g, h_min = min(r^2 / 4, min_k b_k / S_k), sigma_h =
               (sum S_k^2 / b_k)^(-1/2), profiled with nuisances). Different S and I shapes are always calibrated
               with toys: the asymptotic request is then incomplete without --toys (with different shapes chi2_1 is
               not a conservative bound). kappa = 3 sigma_g^2 / sigma_h, sigma_g = (sum I_k^2 / b_k)^(-1/2), is
               reported with the flag interference_dominated (kappa <= 0.05 [Proposal]), but no p-value is read
               from it: the chi2_1 reference it suggests is not studied.
               "points" (several masses or widths) gives a local q per point and the global p of the largest from
               the same toys.
  interference-interval
               the set of g values not excluded at --cl on a grid over g_range: --construction fc (Neyman with the
               two-sided profile ratio, Feldman-Cousins ordering, intervals.neyman_grid) or cls (CLs with the
               two-sided statistic t_g, both signs, intervals.cls_scan run outward from g = 0 for g >= 0 and
               g <= 0; a CLs value that the toys do not resolve makes the run incomplete). The allowed set is
               reported as its disjoint branches, never as their hull: branches are split at every gap in the grid
               and at every g interval that is not tested (excluded, see below). Branch ends are the outermost
               accepted grid values (inner) and the next grid values that were tested and rejected (outer, clipped
               to g_range and the intervals not tested; an unresolved CLs value is passed over). The true
               end of the branch lies between them, apart from the toy error. A separate accepted region between two
               rejected grid values is not seen. When no grid value next to g_hat is accepted, or a CLs limit
               excludes g_hat, the tool warns that the grid is too coarse (grid-too-coarse): g_hat itself
               always belongs to the set.
               Plug-in toys are made at --theta-gen (JSON {nuisance: value}, required with plug-in), the same point for
               every g. CLs rows carry their toy MC
               range (cls-mc-resolved warns where it contains alpha); a side where CLs is accepted again beyond its
               first crossing gets no single-crossing limit (cls-single-crossing warns; read the branches).
Expected-yield positivity (Part B section 3.7): points where any b_k + g^2 S_k + g I_k < 0 are outside the
parameter space (a declared bound; the ledger lists the g intervals excluded at the nominal nuisances); the model's
-ln L is +inf there. With nuisances the bound moves with them. A best fit can lie on the bound when a bin that reaches 0
there has no observed event: such a fit is accepted when the first- and second-order KKT conditions hold on the moving
bound (the likelihood falls neither along the bound nor away from it), in toys as on the data, and fails otherwise.
It is reported as the ledger item boundary-minimum and "g_hat_on_positivity_bound" (data) and as
"toy_fits_on_positivity_bound" (interference-interval, toy fits over the whole grid, absent when 0). A grid value that
lies on the bound to rounding and has no finite -ln L on the data is moved inside by at most 1e-9 relative.
The likelihood can have several separate minima in g (beyond an excluded interval, or pairs of opposite sign): a scan
of g_range gives a start for each and the deepest is kept. A free fit fails when any point at which -ln L was evaluated
on the way lies more than 1e-4 below its result. A minimum that no evaluated point shows can still be missed. The fits
were compared with an independent minimizer for up to 1e7 observed events, expected counts per bin up to 1e6 at g = 0
and g_range up to +-100, with at most two nuisances; above 1e7 events the tool warns (event-count-unchecked): there a
minimum on a bound that a nuisance moves is found up to about 1e-11 times the number of events too high in -ln L, or
the fit fails.
Grid values of interference-interval that are excluded at the nominal nuisances can be allowed at pulled ones. The
conditional ensembles test every such g at which the fit of the nuisances on the data converges, with toys generated at
that fit; plug-in tests every such g at which the --theta-gen point gives no negative expected count and that fit
converges. The size of t on the data does not matter. Such a row carries "excluded_at_nominal" and "theta_gen"; the
evidence of expected-yield-positive lists these g, and "grid"."untested_g" the g intervals that remain. Every other such
g is named with its reason in the warning "excluded-g-reachable" (also in that evidence): no converged fit, a
--theta-gen point that does not allow it, no pull within 40 prior widths that allows it (a numerical cap; the fit
itself can go further), or unconditional-prior, whose
toys draw nuisances for which the expected counts are negative. A preregistered study with one nuisance of 1% to
20% found the stated coverage with these g for the conditional ensembles; plug-in was not studied.
At an allowed g the conditional toys come from the generator of core/stats. Where its fit of the nuisances does not
converge (the best fit lies on the moving bound, or g is next to the nominal bound) they are generated at the tool's own
conditional best fit: "generation"."tool_fit_g" lists every g with such toys, and its row carries "theta_gen". When that
fit fails too the run fails (fit-converged, exit 1) and names the g.
A CLs limit whose crossing lies between two grid values with an interval between them that is not tested is named in
"cls_limits"."interpolated_across_untested_g" and in the warning "limit-across-untested-g".
An outer branch end stops at an interval that is not tested. That is a limit of the grid, not a rejection by toys: with
nuisances the allowed region can continue into the interval. No warning says so when the interval lies between two
neighbouring grid values; it then stays excluded at the nominal nuisances (more --points put values into it).
A declared physical region ("physical_region") that itself contains such a point is refused (exit 1).
Exact symmetry: with constant r, no bin with S_k = 0 and I_k != 0, and nuisances that scale S and I together (the
only kind this input allows), nu is invariant under g -> -g - r: the test of g = 0 is also the test of g = -r, the
interval is reported with both branches, and a CLs exclusion is a statement about the pair.

Input JSON (bumphunter, scan): {"background": [b_k > 0], "observed": [n_k integers >= 0], "bin_edges": [B + 1]
  (optional for bumphunter), "signal": {"kind": "gaussian", "masses": [...], "widths": [...]} or {"kind": "morph",
  "method": "vertical" | "horizontal" | "moment", "reference": [{"mass": m, "template": [B values >= 0]}, ...],
  "masses": [...]}} (scan; bin_edges required).
Input JSON (interference-*): {"background", "observed", "signal": [S_k >= 0], "interference": [I_k], "g_range":
  [lo < 0 < hi], optional "physical_region": [lo <= 0 <= hi] inside g_range, optional "nuisances": [{"name",
  "width" in (0, 1), "applies_to": "background" | "signal"}], optional "points": [{"label", "signal",
  "interference"}] (interference-test only; replaces signal and interference)}.
Usage: resonance_search.py bumphunter --input F --toys N --seed S [--min-width 1] [--max-width W] [--sides excess]
       resonance_search.py scan --input F --toys N --seed S [--fit-levels 1 2]
       resonance_search.py interference-test --input F (--toys N --seed S --ensemble KIND | --asymptotic)
         [--theta-gen JSON]
       resonance_search.py interference-interval --input F --construction fc|cls --toys N --seed S --ensemble KIND
         [--theta-gen JSON] [--cl 0.95] [--points 41]
Applicability (contracts/tool_contracts/resonance_search.json through core/stats/applicability_table.json): every
subcommand prints "assumption_ledger"; --applicability FILE takes overrides and declarations.
Exit codes: 0 ok; 1 refused or failed (a physical region with negative expectations, a failed fit on the data, a
morphing closure failure); 2 rejected input (also yields above MAX_YIELD = 1e12, the Poisson toy range); 3 incomplete
(NumPy or SciPy missing, a route that needs toys that were not given, failed toy fits, an unresolved CLs value, a
morphing without a closure point, the applicability declaration missing).
Importable: load_spectrum, log_poisson_tail, window_statistic, bumphunter, templates_for, scan_fields, scan,
load_interference, interference_card, regime, closed_form_p, signed_problem, q_at_zero, interference_test,
interference_interval.
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import math
import sys
from pathlib import Path

_PLUGIN = Path(__file__).resolve().parents[3]
_SCRIPTS = Path(__file__).resolve().parent
for _p in (str(_PLUGIN), str(_SCRIPTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/resonance_search.py"
SIDES = ("excess", "deficit", "both")
MORPH_METHODS = ("vertical", "horizontal", "moment")
ENSEMBLES = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
MAX_TOYS = 1_000_000          # toys of one run (partitioning cap, not overridable)
MAX_BINS = 2000
MAX_TEMPLATES = 20000          # masses x widths of one scan
MAX_POINTS = 50                # interference points of one test
MAX_GRID = 401                 # g grid values of interference-interval
MAX_PULL = 40.0                # prior widths: an excluded g that needs a larger pull is not tested (numerical cap)
MAX_TOY_FITS = 2_000_000       # grid values x toys of interference-interval
TOY_CHUNK = 2000               # toys per vectorized block of scan and bumphunter (memory only)
KAPPA_MAX = 0.05               # [Proposal] interference dominance: 3 sigma_g^2 / sigma_h at or below this
R_TOL = 1e-9                   # [Proposal] relative tolerance of a constant I_k / S_k
CHECKED_COUNT = 1e7            # total events up to which the fits in g were compared with an independent minimizer
MAX_YIELD = 1e12               # largest background, observed count or expected count over g_range (Poisson toys)
TAIL_TERMS = 100000            # terms of the log-space Poisson tail series before its geometric bound is used
ENSEMBLE_SAMPLE_TOYS = 50


class SearchError(ValueError):
    """Unusable input (rejected, exit 2)."""


def _np():
    import numpy
    return numpy


# ------------------------------------------------------------------------------------------------ input
def _vector(doc: dict, key: str, n: int | None = None, low: float | None = None, strict: bool = False) -> list:
    v = doc.get(key)
    if not isinstance(v, list) or not v:
        raise SearchError(f"{key} must be a non-empty list of numbers")
    out = []
    for x in v:
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
            raise SearchError(f"{key} holds a non-finite or non-numeric value")
        if low is not None and (x < low or (strict and x == low)):
            raise SearchError(f"{key} values must be {'>' if strict else '>='} {low}")
        out.append(float(x))
    if n is not None and len(out) != n:
        raise SearchError(f"{key} has {len(out)} values, expected {n}")
    return out


def _counts(doc: dict, n: int) -> list:
    obs = _vector(doc, "observed", n, 0.0)
    if any(x != int(x) for x in obs):
        raise SearchError("observed must hold integer counts")
    return [int(x) for x in obs]


def load_spectrum(doc) -> dict:
    """background (> 0) and observed (integers) of a binned spectrum."""
    if not isinstance(doc, dict):
        raise SearchError("the input must be a JSON object")
    b = _vector(doc, "background", low=0.0, strict=True)
    if len(b) > MAX_BINS:
        raise SearchError(f"at most {MAX_BINS} bins")
    obs = _counts(doc, len(b))
    if max(b) > MAX_YIELD or max(obs) > MAX_YIELD:
        raise SearchError(f"background and observed values must be at most {MAX_YIELD:g} (Poisson toys)")
    return {"background": b, "observed": obs}


def _toys_seed(toys, seed) -> None:
    if toys is None or seed is None:
        raise SearchError("--toys and --seed are required")
    if not 1 <= toys <= MAX_TOYS:
        raise SearchError(f"--toys must lie in [1, {MAX_TOYS}] (partition larger runs)")


def _toy_counts(b, start: int, stop: int, seed: int):
    """Background-only Poisson toys start <= i < stop, toy i from numpy default_rng(toy_seed(seed, i))."""
    np = _np()
    from core.stats.toy_ensemble import toy_seed
    lam = np.asarray(b, float)
    return np.stack([np.random.default_rng(toy_seed(seed, i)).poisson(lam) for i in range(start, stop)])


def _binomial(k: int, n: int) -> dict:
    lo, hi = clopper_pearson_95(k, n)
    out = {"p": k / n, "exceedances": k, "toys": n, "interval_95": [lo, hi]}
    if k == 0:
        out["upper_bound_95"] = 1.0 - 0.05 ** (1.0 / n)
        out["note"] = "no toy reached the observed value: p is bounded above only"
    return out


def clopper_pearson_95(k: int, n: int) -> tuple:
    from core.stats.tail_estimation import clopper_pearson
    return clopper_pearson(k, n, 0.95)


def _phi_bar(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2.0))


# --------------------------------------------------------------------------------------------- bumphunter
def log_poisson_tail(k, lam, upper: bool):
    """ln P(N >= k) (upper, k > lam) or ln P(N <= k) (lower, k < lam) for Poisson(lam), in log space: ln of the
    probability of k plus ln of the series sum_j prod_i lam / (k + i) (upper) or prod_i (k - i + 1) / lam (lower).
    Used where SciPy's logsf / logcdf underflow to -inf. After TAIL_TERMS terms the rest of an upper series is
    replaced by its geometric bound (a smaller t: conservative)."""
    np = _np()
    from scipy.special import gammaln
    k = np.asarray(k, float)
    lam = np.asarray(lam, float)
    head = k * np.log(lam) - lam - gammaln(k + 1.0)
    total = np.ones_like(k)
    term = np.ones_like(k)
    for j in range(1, TAIL_TERMS + 1):
        term = term * (lam / (k + j) if upper else np.maximum(k - j + 1.0, 0.0) / lam)
        total = total + term
        if np.all(term <= 1e-17 * total):
            break
    else:
        if upper:
            ratio = lam / (k + TAIL_TERMS + 1.0)
            total = total + term * ratio / (1.0 - ratio)
    return head + np.log(total)


def window_statistic(counts, b, wmin: int, wmax: int, sides: str):
    """t = -ln(smallest window p) for each row of counts [T, B]; returns (t, width, first bin) of the best window of
    each row (arrays of length T)."""
    np = _np()
    from scipy import stats
    n = np.atleast_2d(np.asarray(counts, float))
    lam = np.asarray(b, float)
    cn = np.concatenate([np.zeros((n.shape[0], 1)), np.cumsum(n, axis=1)], axis=1)
    cb = np.concatenate([[0.0], np.cumsum(lam)])
    best = np.full(n.shape[0], -np.inf)
    bw = np.zeros(n.shape[0], int)
    bs = np.zeros(n.shape[0], int)
    for w in range(wmin, wmax + 1):
        nw = cn[:, w:] - cn[:, :-w]
        lw = cb[w:] - cb[:-w]
        t = np.zeros_like(nw)
        if sides in ("excess", "both"):
            up = nw > lw
            ls = stats.poisson.logsf(nw - 1, lw)
            bad = up & ~np.isfinite(ls)
            if bad.any():
                ls[bad] = log_poisson_tail(nw[bad], np.broadcast_to(lw, nw.shape)[bad], True)
            t = np.where(up, -ls, t)
        if sides in ("deficit", "both"):
            dn = nw < lw
            lc = stats.poisson.logcdf(nw, lw)
            bad = dn & ~np.isfinite(lc)
            if bad.any():
                lc[bad] = log_poisson_tail(nw[bad], np.broadcast_to(lw, nw.shape)[bad], False)
            t = np.maximum(t, np.where(dn, -lc, 0.0))
        t = np.maximum(t, 0.0)
        j = np.argmax(t, axis=1)
        tj = t[np.arange(t.shape[0]), j]
        better = tj > best
        best = np.where(better, tj, best)
        bw = np.where(better, w, bw)
        bs = np.where(better, j, bs)
    return best, bw, bs


def bumphunter(spec: dict, wmin: int, wmax: int, sides: str, toys: int, seed: int, ctx) -> dict:
    np = _np()
    b, n = spec["background"], spec["observed"]
    nb = len(b)
    if not 1 <= wmin <= wmax <= nb:
        raise SearchError(f"window widths need 1 <= --min-width <= --max-width <= {nb} bins")
    if sides not in SIDES:
        raise SearchError(f"--sides must be one of {', '.join(SIDES)}")
    _toys_seed(toys, seed)
    t_obs, w_obs, s_obs = (x[0] for x in window_statistic([n], b, wmin, wmax, sides))
    t_obs, w_obs, s_obs = float(t_obs), int(w_obs), int(s_obs)
    exceed = 0
    for a in range(0, toys, TOY_CHUNK):
        tt, _, _ = window_statistic(_toy_counts(b, a, min(toys, a + TOY_CHUNK), seed), b, wmin, wmax, sides)
        exceed += int(np.sum(tt >= t_obs - 1e-9 * max(1.0, t_obs)))
    glob = _binomial(exceed, toys)
    p_local = math.exp(-t_obs)
    ctx.check("toys-reach-observed", exceed > 0, evidence={"exceedances": exceed, "toys": toys})
    window: dict = {"first_bin": s_obs, "width_bins": w_obs, "observed": int(sum(n[s_obs:s_obs + w_obs])),
                    "background": math.fsum(b[s_obs:s_obs + w_obs]), "local_p": p_local, "ln_local_p": -t_obs}
    if p_local == 0.0:
        window["note"] = "local_p underflows a double: ln_local_p is the value"
    if "bin_edges" in spec:
        window["range"] = [spec["bin_edges"][s_obs], spec["bin_edges"][s_obs + w_obs]]
    ln_tf = math.log(glob["p"]) + t_obs if glob["exceedances"] else None
    tf = math.exp(ln_tf) if ln_tf is not None and ln_tf < 700.0 else None
    return {"statistic": "bumphunter t = -ln(smallest window p)", "sides": sides,
            "window_widths": [wmin, wmax], "t_observed": t_obs, "best_window": window,
            "global": {**glob, "method": "toys", "seed": seed}, "trials_factor": tf}


# ------------------------------------------------------------------------------------------------- scan
def _edges(doc: dict, nb: int) -> list:
    e = _vector(doc, "bin_edges", nb + 1)
    if any(b2 <= b1 for b1, b2 in zip(e, e[1:])):
        raise SearchError("bin_edges must increase strictly")
    return e


def _unit(t: list) -> list:
    s = math.fsum(t)
    if not s > 0:
        raise SearchError("a signal template has no positive content inside the bins")
    return [v / s for v in t]


def templates_for(doc: dict, nb: int) -> dict:
    """Unit-normalized templates [W x M] (lists) of the scan's signal block, with the closure check of morphing."""
    sig = doc.get("signal")
    edges = _edges(doc, nb)
    if not isinstance(sig, dict) or sig.get("kind") not in ("gaussian", "morph"):
        raise SearchError("signal must be an object with kind gaussian or morph")
    masses = _vector(sig, "masses")
    if any(m2 <= m1 for m1, m2 in zip(masses, masses[1:])):
        raise SearchError("signal.masses must increase strictly")
    if sig["kind"] == "gaussian":
        widths = _vector(sig, "widths", low=0.0, strict=True)
        if any(w2 <= w1 for w1, w2 in zip(widths, widths[1:])):
            raise SearchError("signal.widths must increase strictly")
        if len(masses) * len(widths) > MAX_TEMPLATES:
            raise SearchError(f"at most {MAX_TEMPLATES} templates")
        rows = []
        for w in widths:
            row = []
            for m in masses:
                cdf = [0.5 * math.erfc(-(x - m) / (w * math.sqrt(2.0))) for x in edges]
                row.append(_unit([c2 - c1 for c1, c2 in zip(cdf, cdf[1:])]))
            rows.append(row)
        return {"templates": rows, "masses": masses, "widths": widths, "edges": edges, "closure": None}
    from syst_templates import morph_pair
    method = sig.get("method")
    if method not in MORPH_METHODS:
        raise SearchError(f"signal.method must be one of {', '.join(MORPH_METHODS)}")
    ref = sig.get("reference")
    if not isinstance(ref, list) or len(ref) < 2:
        raise SearchError("signal.reference must list at least two {mass, template} objects")
    pts = []
    for r in ref:
        if not isinstance(r, dict):
            raise SearchError("each signal.reference entry must be an object")
        m = r.get("mass")
        if isinstance(m, bool) or not isinstance(m, (int, float)) or not math.isfinite(m):
            raise SearchError("signal.reference[].mass must be a number")
        pts.append((float(m), _unit(_vector(r, "template", nb, 0.0))))
    pts.sort()
    if any(p2[0] <= p1[0] for p1, p2 in zip(pts, pts[1:])):
        raise SearchError("signal.reference masses must be distinct")
    if masses[0] < pts[0][0] or masses[-1] > pts[-1][0]:
        raise SearchError("signal.masses must lie inside the reference masses (no extrapolation)")

    def at(m, table):
        for (m1, h1), (m2, h2) in zip(table, table[1:]):
            if m1 <= m <= m2:
                return _unit(morph_pair(edges, h1, h2, (m - m1) / (m2 - m1), method))
        raise SearchError(f"mass {m:g} is outside the reference masses")
    closure = []
    for k in range(1, len(pts) - 1):
        held = pts[k]
        pred = at(held[0], pts[:k] + pts[k + 1:])
        closure.append({"mass": held[0], "l1_distance": math.fsum(abs(a - c) for a, c in zip(pred, held[1]))})
    if len(masses) > MAX_TEMPLATES:
        raise SearchError(f"at most {MAX_TEMPLATES} templates")
    return {"templates": [[at(m, pts) for m in masses]], "masses": masses, "widths": None, "edges": edges,
            "closure": closure, "method": method}


def scan_fields(counts, b, tmpl):
    """q0 fields [T, W, M] of the rows of counts [T, B] (look_elsewhere.q0_scan on the flattened templates)."""
    np = _np()
    from look_elsewhere import q0_scan
    t = np.asarray(tmpl, float)
    w, m, nb = t.shape
    q = q0_scan(np.atleast_2d(np.asarray(counts, float)), np.asarray(b, float), t.reshape(w * m, nb))
    return q.reshape(-1, w, m)


def _field_summary(fields, levels):
    """Per toy: the maximum, the Euler characteristic at each level (2D) or the upcrossings at levels[0] (1D)."""
    np = _np()
    from core.stats import euler_characteristic as ec
    mx = fields.reshape(fields.shape[0], -1).max(axis=1)
    if fields.shape[1] >= 2 and fields.shape[2] >= 2:
        return mx, ec.euler_samples(fields, levels)
    from look_elsewhere import upcrossings
    return mx, np.asarray(upcrossings(fields[:, 0, :], levels[0]), float)[:, None]


def scan(doc: dict, spec: dict, toys: int, seed: int, levels: list, ctx) -> dict:
    np = _np()
    from core.stats import euler_characteristic as ec
    _toys_seed(toys, seed)
    if len(levels) < 1 or any(not u > 0 for u in levels) or sorted(set(levels)) != list(levels):
        raise SearchError("--fit-levels must be positive and increasing")
    tp = templates_for(doc, len(spec["background"]))
    tmpl = np.asarray(tp["templates"], float)
    b = np.asarray(spec["background"], float)
    two_d = tmpl.shape[0] >= 2 and tmpl.shape[1] >= 2
    if tmpl.shape[0] >= 2 and tmpl.shape[1] < 2:
        raise SearchError("a scan over several widths needs at least two masses")
    if two_d and len(levels) < 2:
        raise SearchError("a mass x width scan fits N1 and N2: give two or more --fit-levels")
    if tp["closure"] is not None:
        if not tp["closure"]:
            ctx.check("closure-point-available", False, evidence={"reference_points": len(doc["signal"]["reference"])},
                      message="no reference template is left over for a closure test (at least three reference "
                              "masses); add a reference template")
        else:
            ctx.check("closure-point-available", True, evidence={"closure_points": len(tp["closure"])})
            worst = max(c["l1_distance"] for c in tp["closure"])
            ctx.check("morph-closure", worst, evidence={"max_l1_distance": worst, "points": tp["closure"]})
    q_obs_field = scan_fields([spec["observed"]], b, tmpl)[0]
    iw, im = np.unravel_index(int(np.argmax(q_obs_field)), q_obs_field.shape)
    q_obs = float(q_obs_field[iw, im])
    t_best = tmpl[iw, im]
    under = float(np.sum(b[t_best >= 0.01 * t_best.max()]))
    ctx.check("asymptotic-counts", under)
    maxima, ecs, nbr = [], [], []
    for a in range(0, toys, TOY_CHUNK):
        f = scan_fields(_toy_counts(b, a, min(toys, a + TOY_CHUNK), seed), b, tmpl)
        mx, e = _field_summary(f, levels)
        maxima.append(mx)
        ecs.append(e)
        if a == 0 and f.shape[0] >= 2:
            nbr.append(f)
    maxima = np.concatenate(maxima)
    ecs = np.concatenate(ecs)
    k = int(np.sum(maxima >= q_obs - 1e-9 * max(1.0, q_obs)))
    brute = _binomial(k, toys)
    ctx.check("toys-reach-observed", k > 0, evidence={"exceedances": k, "toys": toys})
    p_local = _phi_bar(math.sqrt(max(q_obs, 0.0)))
    null = ec.local_null({"kind": "q0"})
    lee: dict = {"local_null": "q0 (half chi2_0 + half chi2_1)", "fit_levels": list(levels)}
    if two_d:
        lee["method"] = "euler-characteristic"
        corr = None
        if nbr and nbr[0].shape[1] >= 2:
            corr = ec.neighbour_correlation(nbr[0])
        lee["neighbour_correlation"] = corr
        try:
            coef = ec.fit_coefficients(ecs, levels, null)
        except ec.EulerError as exc:
            coef = None
            lee["error"] = str(exc)
    else:
        lee["method"] = "gross-vitells"
        corr = None
        if nbr and nbr[0].shape[2] >= 2:
            c1 = nbr[0][:, 0, :] - nbr[0][:, 0, :].mean(axis=0)
            den = math.sqrt(float(np.sum(c1[:, :-1] ** 2)) * float(np.sum(c1[:, 1:] ** 2)))
            corr = {"axis_mass": float(np.sum(c1[:, :-1] * c1[:, 1:])) / den if den > 0 else 0.0}
            corr["min"] = corr["axis_mass"]
        lee["neighbour_correlation"] = corr
        n_up = float(ecs[:, 0].mean())
        var = float(ecs[:, 0].var(ddof=1)) / toys if toys > 1 else math.inf
        c0 = levels[0]
        scale = math.exp(c0 / 2.0)
        coef = {"n1": n_up * scale, "n2": 0.0, "covariance": [[var * scale * scale, 0.0], [0.0, 0.0]],
                "local_null": null, "mean_upcrossings": n_up, "reference_level": c0}
    use_lee = False
    if coef is not None:
        p_lee, s_lee = ec.global_p(q_obs, coef, null) if q_obs > 0 else (1.0, 0.0)
        lee.update({"n1": coef["n1"], "n2": coef["n2"], "covariance": coef["covariance"], "global_p": p_lee,
                    "global_p_error": s_lee})
        chk = ec.toy_check(maxima, coef, null, q_obs)
        lee["toy_check"] = chk
        ok_grid = ctx.check("grid-resolution", corr["min"] if corr else None)["result"] == "pass"
        ok_dom = ctx.check("lee-domain", p_lee)["result"] == "pass"
        ctx.check("lee-toy-check", chk.get("outcome") == "holds" if chk.get("outcome") != "undecided" else None,
                  evidence={"outcome": chk.get("outcome"), "verdict": chk.get("verdict")})
        use_lee = ok_grid and ok_dom and k < 10 and chk.get("outcome") == "holds"
    headline = {"p": lee["global_p"], "method": lee["method"], "note": "the toys reach the observed maximum fewer "
                "than 10 times; the expansion, checked against the toys at the highest level they resolve, is used"} \
        if use_lee else {"p": brute["p"], "method": "toys"}
    best = {"mass": tp["masses"][im], "q0": q_obs, "local_p": p_local,
            "local_z": math.sqrt(max(q_obs, 0.0)), "background_under_signal": under}
    if tp["widths"] is not None:
        best["width"] = tp["widths"][iw]
    return {"signal": {"kind": doc["signal"]["kind"], "masses": len(tp["masses"]),
                       "widths": len(tp["widths"]) if tp["widths"] else 1, "morphing": tp.get("method"),
                       "closure": tp["closure"]},
            "best": best, "global": {**headline, "toys": {**brute, "seed": seed}, "look_elsewhere": lee},
            "trials_factor": headline["p"] / p_local if p_local > 0 and headline["p"] > 0 else None}


# ------------------------------------------------------------------------------------------ interference
def load_interference(doc, allow_points: bool) -> dict:
    spec = load_spectrum(doc)
    nb = len(spec["background"])
    if "points" in doc:
        if not allow_points:
            raise SearchError("points is an input of interference-test only")
        pts = doc["points"]
        if not isinstance(pts, list) or not 1 <= len(pts) <= MAX_POINTS:
            raise SearchError(f"points must list 1 to {MAX_POINTS} objects")
        if "signal" in doc or "interference" in doc:
            raise SearchError("give either points or signal and interference")
        rows = []
        for k, p in enumerate(pts):
            if not isinstance(p, dict):
                raise SearchError("each point must be an object")
            rows.append({"label": str(p.get("label", k)), "signal": _vector(p, "signal", nb, 0.0),
                         "interference": _vector(p, "interference", nb)})
    else:
        rows = [{"label": "point", "signal": _vector(doc, "signal", nb, 0.0),
                 "interference": _vector(doc, "interference", nb)}]
    for r in rows:
        if not any(s > 0 for s in r["signal"]) and not any(i != 0 for i in r["interference"]):
            raise SearchError(f"point {r['label']}: signal and interference are both zero")
    rng = _vector(doc, "g_range", 2)
    if not rng[0] < 0.0 < rng[1]:
        raise SearchError("g_range must be [lo, hi] with lo < 0 < hi (both signs of g are tested)")
    big = max(abs(rng[0]), abs(rng[1]))
    for r in rows:
        top = max(bk + big * big * sk + big * abs(ik)
                  for bk, sk, ik in zip(spec["background"], r["signal"], r["interference"]))
        if not top <= MAX_YIELD:
            raise SearchError(f"point {r['label']}: b + g^2 S + |g I| reaches {top:g} over g_range, above "
                              f"{MAX_YIELD:g} (Poisson toys)")
    phys = None
    if "physical_region" in doc:
        phys = _vector(doc, "physical_region", 2)
        if not (rng[0] <= phys[0] <= 0.0 <= phys[1] <= rng[1]) or phys[0] == phys[1]:
            raise SearchError("physical_region must be [lo, hi] inside g_range with lo <= 0 <= hi")
    nus = doc.get("nuisances", [])
    if not isinstance(nus, list):
        raise SearchError("nuisances must be a list")
    seen = set()
    for x in nus:
        if not isinstance(x, dict) or not isinstance(x.get("name"), str) or not x["name"] or x["name"] in seen \
                or x["name"] == "g":
            raise SearchError("each nuisance needs a distinct name (not g)")
        seen.add(x["name"])
        w = x.get("width")
        if isinstance(w, bool) or not isinstance(w, (int, float)) or not 0 < w < 1:
            raise SearchError(f"nuisance {x['name']}: width must lie in (0, 1)")
        if x.get("applies_to") not in ("background", "signal"):
            raise SearchError(f"nuisance {x['name']}: applies_to must be background or signal")
    return {**spec, "points": rows, "g_range": rng, "physical_region": phys, "nuisances": nus}


def interference_card(spec: dict, point: dict, ensemble: str | None) -> dict:
    """The model-spec/1 card of nu_k = b_k f_b + (g^2 S_k + g I_k) f_s: g as two poi modifiers on S and one on I,
    each nuisance a Gaussian constrained normalization (code 4) on the background or on both signal samples."""
    def mods(target):
        return [{"type": "constrained-normalization", "parameter": x["name"]} for x in spec["nuisances"]
                if x["applies_to"] == target]
    g = [{"type": "poi", "parameter": "g"}]
    doc: dict = {"channels": [{"name": "sr", "observed": list(spec["observed"])}],
                 "samples": [{"name": "background", "channel": "sr", "yields": list(spec["background"]),
                              "modifiers": mods("background")},
                             {"name": "signal", "channel": "sr", "yields": list(point["signal"]),
                              "modifiers": g + g + mods("signal")},
                             {"name": "interference", "channel": "sr", "yields": list(point["interference"]),
                              "modifiers": g + mods("signal")}],
                 "constraints": [{"parameter": x["name"], "form": "gaussian", "width": float(x["width"]),
                                  "aux_id": f"{x['name']}_aux"} for x in spec["nuisances"]],
                 "parameters": [{"name": "g", "role": "poi", "init": 0.0, "lower": spec["g_range"][0],
                                 "upper": spec["g_range"][1]}] +
                               [{"name": x["name"], "role": "nuisance", "init": 0.0, "constraint": f"{x['name']}_aux"}
                                for x in spec["nuisances"]]}
    if ensemble is not None:
        doc["ensemble"] = ensemble
    return doc


def _excluded(b, s, i, lo: float, hi: float) -> list:
    """The g intervals inside [lo, hi] where some bin has b + g^2 s + g i < 0 (nominal nuisances), merged."""
    out = []
    for bk, sk, ik in zip(b, s, i):
        if sk > 0:
            disc = ik * ik - 4.0 * sk * bk
            if disc > 0:
                r1, r2 = sorted(((-ik - math.sqrt(disc)) / (2 * sk), (-ik + math.sqrt(disc)) / (2 * sk)))
                out.append((r1, r2))
        elif ik != 0:
            root = -bk / ik
            out.append((root, math.inf) if ik < 0 else (-math.inf, root))
    cut = sorted((max(a, lo), min(c, hi)) for a, c in out if max(a, lo) < min(c, hi))
    merged: list = []
    for a, c in cut:
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], c)
        else:
            merged.append([a, c])
    return merged


def _profiled_inverse_info(model, dnu: list) -> float:
    """1 / (J_xx - J_x,theta J_theta^-1 J_theta,x) at g = 0, nominal nuisances, Asimov b-only data: J from Poisson
    bins (d nu_k / dx) (d nu_k / dy) / nu_k plus the unit Gaussian constraints; dnu: d nu / dx per bin."""
    np = _np()
    from core.stats import model_spec as ms
    card = ms._Card(model.doc, model.parameters)
    th0 = model.init()
    nu0 = card.expected(th0)
    cols = [dnu]
    for j in range(1, len(th0)):
        up, dn = list(th0), list(th0)
        up[j] += 1e-6
        dn[j] -= 1e-6
        e1, e2 = card.expected(up), card.expected(dn)
        cols.append([(a - c) / 2e-6 for a, c in zip(e1, e2)])
    k = len(cols)
    jm = [[math.fsum(cols[a][q] * cols[c][q] / nu0[q] for q in range(len(nu0))) + (1.0 if a == c and a > 0 else 0.0)
           for c in range(k)] for a in range(k)]
    if jm[0][0] <= 0:
        return math.inf
    if k == 1:
        return 1.0 / jm[0][0]
    full = np.asarray(jm, float)
    eff = float(full[0, 0] - full[0, 1:] @ np.linalg.solve(full[1:, 1:], full[1:, 0]))
    return 1.0 / eff if eff > 0 else math.inf


def regime(spec: dict, point: dict, model) -> dict:
    """sigma_g, sigma_h, constant r, d, kappa and the exact symmetry of one point (nominal nuisances, b-only Asimov)."""
    b, s, i = spec["background"], point["signal"], point["interference"]
    var_g = _profiled_inverse_info(model, list(i)) if any(v != 0 for v in i) else math.inf
    var_h = _profiled_inverse_info(model, list(s)) if any(v > 0 for v in s) else math.inf
    sig_g, sig_h = math.sqrt(var_g), math.sqrt(var_h)
    rs = [ik / sk for sk, ik in zip(s, i) if sk > 0]
    orphan = any(sk == 0 and ik != 0 for sk, ik in zip(s, i))
    r = rs[0] if rs else None
    # relative to the ratio itself; an interference of 0 may be left as a rounding, 1e-14 of sqrt(background / signal)
    least = 1e-14 * math.sqrt(max(0.0, min((bk / sk for bk, sk in zip(b, s) if sk > 0), default=0.0)))
    constant = bool(rs) and not orphan and all(abs(x - rs[0]) <= max(R_TOL * max(map(abs, rs)), least) for x in rs)
    out: dict = {"sigma_g": sig_g if math.isfinite(sig_g) else None, "sigma_h": sig_h if math.isfinite(sig_h) else None,
                 "constant_ratio": constant, "r": r if constant else None, "symmetric": constant}
    if constant:
        h_min = min(rs[0] * rs[0] / 4.0, min(bk / sk for bk, sk in zip(b, s) if sk > 0))
        out["h_min"] = h_min
        out["d"] = h_min / sig_h if math.isfinite(sig_h) and sig_h > 0 else None
    kappa = 3.0 * var_g / sig_h if math.isfinite(var_g) and math.isfinite(sig_h) and sig_h > 0 else (
        0.0 if not any(v > 0 for v in s) else None)
    out["kappa"] = kappa
    out["interference_dominated"] = kappa is not None and kappa <= KAPPA_MAX   # reported only: the chi2_1 route is
    out["closed_form"] = "constant-ratio" if constant else None               # not studied, so no p is read from it
    return out


def closed_form_p(u: float, d: float | None) -> float:
    """P(q > u | g = 0) for constant r: 2 Phi(-sqrt u) for u <= d^2, Phi(-sqrt u) + Phi(-(u + d^2) / (2 d)) above;
    d = 0 gives half chi2_0 + half chi2_1, d = None (infinite) chi2_1."""
    if u <= 0:
        return 1.0
    if d is None:
        return 2.0 * _phi_bar(math.sqrt(u))
    if d <= 0:
        return _phi_bar(math.sqrt(u))
    if u <= d * d:
        return 2.0 * _phi_bar(math.sqrt(u))
    return _phi_bar(math.sqrt(u)) + _phi_bar((u + d * d) / (2.0 * d))


def _intervals():
    from core.stats import intervals
    return intervals


# ------------------------------------------------------------------------- minima on the positivity bound
def _inverse_code4(y: float, hi: float, lo: float, poly: list) -> float:
    """theta with code-4 response y > 0. The response of a width in (0, 1) increases strictly in theta."""
    if y >= hi:
        return math.log(y) / math.log(hi)
    if y <= lo:
        return -math.log(y) / math.log(lo)
    a, c, t = -1.0, 1.0, (y - 1.0) / (hi - lo) * 2.0
    for _ in range(200):
        t = t if a < t < c else 0.5 * (a + c)
        v, d = 1.0, 0.0
        for k, b in enumerate(poly):
            v += b * t ** (k + 1)
            d += (k + 1) * b * t ** k
        if v > y:
            c = t
        else:
            a = t
        step = (v - y) / d if d > 0 else math.inf
        if abs(step) <= 1e-16 or c - a <= 1e-16:
            break
        t -= step
    return t


def _ceiling(b, s, i, sign: float, reach: float) -> list:
    """The pieces [x0, x1, k] of 0 <= x <= reach (g = sign x) on which bin k needs the largest background: bin k has
    b_k R + g^2 S_k + g I_k >= 0 for R >= rho_k = x (m_k x + c_k), m_k = -S_k / b_k, c_k = -sign I_k / b_k. The largest
    line m_k x + c_k changes from one bin to another at fixed g, whatever the nuisances."""
    m = [-sk / bk for bk, sk in zip(b, s)]
    c = [-sign * ik / bk for bk, ik in zip(b, i)]
    k = max(range(len(b)), key=lambda q: (c[q], m[q]))
    x, out = 0.0, []
    while True:
        nxt = min((((c[k] - c[q]) / (m[q] - m[k]), -m[q], q) for q in range(len(b)) if m[q] > m[k]),
                  default=(math.inf, 0.0, k))
        end = max(x, nxt[0])
        if end >= reach:
            out.append([x, reach, k])
            return out
        if end > x:
            out.append([x, end, k])
        x, k = end, nxt[2]


class _Watched:
    """A -ln L that remembers the lowest point it was evaluated at (scan points, starts, trial steps)."""

    def __init__(self, f):
        self.f, self.low, self.x = f, math.inf, None

    def __call__(self, x):
        v = self.f(x)
        if v < self.low:
            self.low, self.x = v, list(x)
        return v


class _BoundSearch:
    """Fits in coordinates where the positivity bound is a fixed bound, for minima on it or next to it.

    Expected counts: nu_k = b_k F_b(theta) + (g^2 S_k + g I_k) F_s(theta), F_b, F_s > 0. All of them are >= 0 exactly
    when R(theta) = F_b / F_s >= rho(g) = max_k -(g^2 S_k + g I_k) / b_k. Without nuisances R = 1: the allowed g are
    fixed intervals, each fitted between its ends. With nuisances the bound moves with them: one nuisance is replaced
    by the coordinate y = (R - rho(g)) / s_y >= 0, a one-to-one smooth change of coordinates on each piece of g where
    one bin sets rho (_ceiling), so the bound is y = 0 for every g and every other nuisance. The active-set fit and
    the first- and second-order KKT conditions of core/stats/intervals.py (_bounded_fit, boundary_minimum) then apply
    as for a parameter bound: y = 0 is accepted only if the likelihood falls neither along the bound nor away from it.
    Coordinates are in units of 1 / sqrt(curvature), so that the fixed tolerances of those checks are small against
    the statistical error."""
    MARGIN = 1e-12      # the bound is approached to this relative distance (rounding of nu_k at the bound)
    SCAN = 40           # intervals of the scan of g_range that sets the starts
    EDGE = 1e-9         # two points within this relative distance in g are the same
    WELLS = 240         # intervals of the scan of g_range for separate minima (wells)
    SPLIT = 4           # scan intervals between two neighbouring turning points of the bins' terms
    LADDER = 14         # decades of the distance to an end searched for the start of a fit
    COARSE = 0.02       # finite-difference step over the standard error above which a fit is repeated in _chart

    def __init__(self, model, spec: dict, point: dict):
        from core.stats import model_spec as ms
        self.b, self.s, self.i = spec["background"], point["signal"], point["interference"]
        self.lo, self.hi = spec["g_range"]
        self.card = ms._Card(model.doc, model.parameters)
        self.p = model.index("g")
        self.n_par = len(model.parameters)
        self.nuis = []                          # (index, +1 on the background / -1 on the signal, hi, lo, poly)
        for x in spec["nuisances"]:
            w = float(x["width"])
            self.nuis.append((model.index(x["name"]), 1 if x["applies_to"] == "background" else -1, 1.0 + w, 1.0 - w,
                              ms.code4_poly(1.0 + w, 1.0 - w)))
        self.code4 = ms.code4_factor
        self._grid = None
        self.solved = max(self.nuis, key=lambda q: q[2], default=None)      # the nuisance that y replaces (widest)
        if self.nuis:
            left = [[-x1, -x0, k] for x0, x1, k in reversed(_ceiling(self.b, self.s, self.i, -1.0, -self.lo))]
            self.pieces = left + _ceiling(self.b, self.s, self.i, 1.0, self.hi)
        else:
            cut = _excluded(self.b, self.s, self.i, self.lo, self.hi)
            ends = [self.lo] + [e for pair in cut for e in pair] + [self.hi]
            self.pieces = [[a, c, None] for a, c in zip(ends[::2], ends[1::2]) if a < c or a in (self.lo, self.hi)]

    def fit_data(self, dataset) -> tuple:
        d = dataset or {}
        return d.get("observed", self.card.observed), d.get("aux", self.card.aux_nominal)

    def rho(self, g: float, k: int | None = None) -> float:
        if k is not None:
            return -g * (g * self.s[k] + self.i[k]) / self.b[k]
        return max(-g * (g * sk + ik) / bk for bk, sk, ik in zip(self.b, self.s, self.i))

    def ratio(self, x, skip: int | None = None) -> float:
        r = 1.0
        for j, sg, hi, lo, poly in self.nuis:
            if j != skip:
                r *= self.code4(x[j], hi, lo, poly) ** sg
        return r

    def _well_grid(self) -> dict:
        """The part of the scan in wells() that no data set changes (made once): the g values (g_range uniformly, 8
        values in every interval that positivity separates, however short, and the ends of the pieces: bounds of g
        and values where another bin sets the bound) and, with one nuisance or none, the expected counts on them."""
        if self._grid is None:
            np = _np()
            cut = _excluded(self.b, self.s, self.i, self.lo, self.hi)
            ends = [self.lo] + [e for pair in cut for e in pair] + [self.hi]
            g = np.unique(np.concatenate([np.linspace(self.lo, self.hi, self.WELLS + 1)] + [
                a + (c - a) * (np.arange(8) + 0.5) / 8 for a, c in zip(ends[::2], ends[1::2]) if a < c]
                + [[e for q in self.pieces for e in q[:2]]]))
            b, s, i = (np.asarray(v, float) for v in (self.b, self.s, self.i))
            self._grid = {"g": g, "b": b, "s": s, "i": i, "h": g[:, None] ** 2 * s + g[:, None] * i,
                          "t": np.linspace(-8.0, 8.0, 33)}
            if len(self.nuis) < 2:
                t = self._grid["t"][None, :] if self.nuis else np.zeros((1, 1))
                self._grid["fixed"] = self._counts(np.broadcast_to(t, (len(g), t.shape[1])), 1.0, 1.0,
                                                   self._grid["h"])
        return self._grid

    def _turning_values(self, n, r: float):
        """More g values of the scan, from the data: the term nu_k - n_k ln nu_k of bin k turns only where nu_k has
        its smallest value in g or equals n_k. Every separate minimum lies between the first and the last of these
        g, and the uniform scan can step over a pair of them (a wide g_range). r: F_b / F_s at the start values."""
        np = _np()
        q = self._grid
        b, s, i = q["b"] * r, q["s"], q["i"]
        with np.errstate(all="ignore"):
            root = np.sqrt(np.maximum(i * i - 4.0 * s * (b - n), 0.0))
            far = -0.5 * (i + np.where(i >= 0, root, -root))        # stable roots of s g^2 + i g + b - n
            g = np.concatenate([-i / (2.0 * s), far / s, (b - n) / far])
        g = np.unique(g[(g > self.lo) & (g < self.hi)])             # drops nan and inf
        if len(g) < 2:
            return g
        step = np.diff(g)
        near = step < self.SPLIT * (self.hi - self.lo) / self.WELLS
        parts = g[:-1][near][:, None] + step[near][:, None] * np.arange(1, self.SPLIT) / self.SPLIT
        return np.concatenate([g, parts.ravel()])

    def _counts(self, t, fb: float, fs: float, h) -> tuple:
        """(sum of nu, ln nu, allowed) at the scan's g (rows; h = g^2 S + g I) and values t of the solved nuisance
        (columns); fb, fs: the responses of the other nuisances."""
        np = _np()
        b = self._grid["b"]
        if self.solved is not None:
            _j, sg, hi, lo, poly = self.solved
            r = np.where(np.abs(t) < 1.0, 1.0 + sum(c * t ** (k + 1) for k, c in enumerate(poly)),
                         np.where(t >= 1.0, hi ** np.maximum(t, 1.0), lo ** np.maximum(-t, 1.0)))
            fb, fs = (fb * r, fs) if sg > 0 else (fb, fs * r)
        shape = (*t.shape, 1)
        nu = np.broadcast_to(fb, t.shape).reshape(shape) * b \
            + np.broadcast_to(fs, t.shape).reshape(shape) * h[:, None, :]
        return nu.sum(-1), np.log(np.maximum(nu, 1e-300)), (nu >= -1e-12 * b).all(-1)

    def _profile(self, n, h, fb: float, fs: float, a0: float, fixed) -> tuple:
        """-ln L minimized over the widest nuisance on the scan's grid of it, and the value of that nuisance, per row
        of h."""
        np = _np()
        rows, t0 = np.arange(len(h)), self._grid["t"]
        t = np.broadcast_to(t0, (len(rows), len(t0))) if self.nuis else np.zeros((len(rows), 1))
        for step in (0.5, 0.125, 0.03125) if self.nuis else (0.0,):
            total, logs, ok = fixed if fixed is not None and step in (0.5, 0.0) else self._counts(t, fb, fs, h)
            v = np.where(ok, total - logs @ n + 0.5 * (t - a0) ** 2, np.inf)
            k = v.argmin(1)
            best, at = v[rows, k], t[rows, k]
            if step == 0.5:             # beyond the grid while the lowest value lies on its edge
                edge = np.nonzero((k == 0) | (k == len(t0) - 1))[0]
                for _ in range(6):
                    if not len(edge):
                        break
                    far = at[edge, None] + np.sign(at[edge, None]) * t0[len(t0) // 2:]
                    total, logs, ok = self._counts(far, fb, fs, h[edge])
                    v = np.where(ok, total - logs @ n + 0.5 * (far - a0) ** 2, np.inf)
                    k = v.argmin(1)
                    e = np.arange(len(edge))
                    lower = v[e, k] < best[edge]
                    best[edge], at[edge] = np.where(lower, v[e, k], best[edge]), np.where(lower, far[e, k], at[edge])
                    edge = edge[lower & (k == far.shape[1] - 1)]
            t = at[:, None] + step * np.arange(-4, 5) / 4.0
        return best, at

    def wells(self, dataset) -> list:
        """[(g below, g above, x)]: a point next to every local minimum in g of -ln L, minimized over the widest
        nuisance (the others at their auxiliary values), on a scan of g_range. g^2 and g terms of several bins, and
        the intervals that positivity separates, give minima that a fit started elsewhere does not reach."""
        np = _np()
        counts, aux = self.fit_data(dataset)
        n = np.asarray(counts, float)
        q = self._well_grid()
        base = [0.0] * self.n_par
        for (j, _form, _w), a in zip(self.card.constraints, aux):
            base[j] = float(a)
        fb = fs = 1.0
        for j, sg, hi, lo, poly in self.nuis:
            if j != self.solved[0]:
                r = self.code4(base[j], hi, lo, poly)
                fb, fs = (fb * r, fs) if sg > 0 else (fb, fs * r)
        a0 = base[self.solved[0]] if self.nuis else 0.0
        best, at = self._profile(n, q["h"], fb, fs, a0, q.get("fixed"))
        g = q["g"]
        more = self._turning_values(n, self.ratio(base))
        if len(more):
            b2, a2 = self._profile(n, more[:, None] ** 2 * q["s"] + more[:, None] * q["i"], fb, fs, a0, None)
            g = np.concatenate([g, more])
            order = np.argsort(g, kind="stable")
            g, best, at = g[order], np.concatenate([best, b2])[order], np.concatenate([at, a2])[order]
        last = len(g) - 1
        low = np.nonzero((best < np.inf) & (best <= np.concatenate(([np.inf], best[:-1])))
                         & (best <= np.concatenate((best[1:], [np.inf]))))[0]
        out = []
        for m in low:
            x = list(base)
            x[self.p] = float(g[m])
            if self.nuis:
                x[self.solved[0]] = float(at[m])
            out.append((float(g[max(0, m - 1)]), float(g[min(last, m + 1)]), x))
        return out

    def _put(self, x: list, r: float) -> bool:
        """Set the solved nuisance of x so that R(theta) = r; False when no such value exists."""
        j, sg, hi, lo, poly = self.solved
        try:
            y = (r / self.ratio(x, j)) ** sg if r > 0 else 0.0
        except (OverflowError, ZeroDivisionError):      # a trial step to a value whose response overflows
            return False
        if not (0.0 < y < math.inf):
            return False
        x[j] = _inverse_code4(y, hi, lo, poly)
        return True

    def _chart(self, x: list, piece, free_g: bool, counts):
        """Coordinates around x: (to_x, start, lower, upper). Order: g (when free), y, the other nuisances."""
        g0 = x[self.p]
        rest = [q[0] for q in self.nuis if self.solved is not None and q[0] != self.solved[0]]
        k = piece[2]
        ref = piece[0] if abs(g0 - piece[0]) <= abs(piece[1] - g0) else piece[1]
        y0 = max(0.0, self.ratio(x) - self.rho(g0, k)) if self.nuis else None

        def raw(dg, dy, dr):
            z = list(x)
            z[self.p] = g0 + dg
            for j, v in zip(rest, dr):
                z[j] = x[j] + v
            if self.nuis:
                f = self.rho(z[self.p], k)
                if not self._put(z, f + self.MARGIN * max(1.0, abs(f)) + y0 + dy):
                    return None
            return z
        dims = ([("g", 1e-5 * max(abs(g0), 0.01 * (self.hi - self.lo)))] if free_g else []) \
            + ([("y", 1e-5 * max(self.ratio(x), 1e-3))] if self.nuis else []) + [(j, 1e-5) for j in rest]
        scale = []
        for what, e in dims:
            nu, th = [], []
            for m in (0.0, 1.0, 2.0):
                z = raw(m * e if what == "g" else 0.0, m * e if what == "y" else 0.0,
                        [m * e if what == j else 0.0 for j in rest])
                if z is None:
                    return None
                nu.append(self.card.expected(z))
                th.append(z)
            h = math.fsum(((th[1][q[0]] - th[0][q[0]]) / e) ** 2 for q in self.nuis)
            for n, v0, v1, v2 in zip(counts, *nu):
                d1, d2 = (v1 - v0) / e, (v2 - 2.0 * v1 + v0) / e ** 2
                h += n * (d1 / v0) ** 2 + abs((1.0 - n / v0) * d2) if n > 0 and v0 > 0 else (abs(d2) if n == 0 else 0.0)
            scale.append(1.0 / math.sqrt(h) if 0.0 < h < math.inf else (self.hi - self.lo if what == "g" else 1.0))
        a = 1 if free_g else 0
        sy = scale[a] if self.nuis else None
        # the difference steps of core/stats grow with |u|: u is counted from x where the natural origin is far away
        far = 100.0
        if free_g and abs(g0 - ref) > far * scale[0]:
            ref = g0
        yr = y0 if self.nuis and y0 > far * sy else 0.0
        zero = [x[j] if abs(x[j]) > far * scale[a + 1 + q] else 0.0 for q, j in enumerate(rest)]

        def to_x(u):
            z = list(x)
            if free_g:
                z[self.p] = min(piece[1], max(piece[0], ref + scale[0] * u[0]))
            for q, j in enumerate(rest):
                z[j] = zero[q] + scale[a + 1 + q] * u[a + 1 + q]
            if self.nuis:
                f = self.rho(z[self.p], k)
                if not self._put(z, f + self.MARGIN * max(1.0, abs(f)) + max(0.0, yr + sy * u[a])):
                    return None
            return z
        u0 = ([(g0 - ref) / scale[0]] if free_g else []) + ([(y0 - yr) / sy] if self.nuis else []) \
            + [(x[j] - zero[q]) / scale[a + 1 + q] for q, j in enumerate(rest)]
        lower = ([(piece[0] - ref) / scale[0]] if free_g else []) + ([0.0 - yr / sy] if self.nuis else []) \
            + [None] * len(rest)
        upper = ([(piece[1] - ref) / scale[0]] if free_g else []) + ([None] if self.nuis else []) + [None] * len(rest)
        return to_x, u0, lower, upper, a

    def _inside(self, x: list, f) -> list:
        """x moved inside the domain when it lies on the bound to rounding (-ln L not finite there)."""
        if math.isfinite(f(x)):
            return x
        z = list(x)
        if self.nuis:
            v = self.rho(x[self.p])
            return z if self._put(z, max(self.ratio(x), v + self.MARGIN * max(1.0, abs(v)))) else x
        z[self.p] = next((v for v in (self.nudge(x[self.p], sg, f) for sg in (1.0, -1.0)) if v is not None), z[self.p])
        return z

    def _toward(self, f, x: list, piece, bracket) -> list:
        """The start of a descent next to the bound: with events in a bin that reaches 0 there, -ln L has a barrier on
        the bound and its minimum can lie at any small distance from it, where a scan point says little and the
        curvature at the scan point is no scale. The distance (from an end of the piece in g inside bracket, or of
        F_b / F_s from the bound) is searched over LADDER decades, then by golden section in its logarithm."""
        best, z = f(x), x
        lines = []
        if not self.nuis:
            for end, sg in ((piece[0], 1.0), (piece[1], -1.0)):
                if bracket[0] <= end <= bracket[1]:
                    lines.append((abs(piece[1] - piece[0]), lambda d, _e=end, _s=sg: self._at(_e + _s * d)))
        elif self.ratio(x) - self.rho(x[self.p]) < 0.05:
            r0 = max(0.0, self.rho(x[self.p]))

            def on(d):
                w = list(x)
                return w if self._put(w, r0 + d) else None
            lines.append((1.0, on))

        def at(line, e):
            w = line[1](line[0] * 10.0 ** e)
            if w is None or (not self.nuis and not bracket[0] <= w[self.p] <= bracket[1]):
                return math.inf, w
            return f(w), w
        for line in lines:
            val = [(at(line, -float(e)), -float(e)) for e in range(1, self.LADDER + 1)]
            (v, w), e = min(val, key=lambda q: q[0][0])
            if not v < best:
                continue
            best, z = v, w
            a, c, r = e - 1.0, e + 1.0, 0.5 * (math.sqrt(5.0) - 1.0)
            for _ in range(8):
                e0, e1 = c - r * (c - a), a + r * (c - a)
                (v0, w0), (v1, w1) = at(line, e0), at(line, e1)
                a, c = (a, e1) if v0 <= v1 else (e0, c)
                for v, w in ((v0, w0), (v1, w1)):
                    if v < best:
                        best, z = v, w
        return z

    def _deviance(self, z: list, counts, aux) -> float:
        """-ln L up to a constant of the data, as a sum of small terms: at 1e7 events the rounding of -ln L itself is
        larger than its second differences."""
        out = []
        for n, v in zip(counts, self.card.expected(z)):
            if v < 0.0 or (n > 0 and v <= 0.0) or not math.isfinite(v):
                return math.inf
            out.append(v if not n > 0 else v - n - n * (math.log1p((v - n) / n) if v > 0.5 * n else math.log(v / n)))
        return math.fsum(out) + 0.5 * math.fsum((z[c[0]] - a) ** 2 for c, a in zip(self.card.constraints, aux))

    def _same(self, f, x: list, z: list, counts, aux) -> bool:
        """Whether _deviance and the -ln L of the model card change by the same amount (to rounding) to z from x, from
        g = 0 and from two points beside it: the fits below use the first, every reported value is the second."""
        c, v = f(z), self._deviance(z, counts, aux)
        points = [x] + [[g if j == self.p else 0.0 for j in range(len(z))]
                        for g in (0.0, 0.01 * self.lo, 0.01 * self.hi)]
        for w in points:
            a, u = f(w), self._deviance(w, counts, aux)
            if math.isfinite(a) and math.isfinite(u) and \
                    abs((c - a) - (v - u)) > 1e-7 * max(1.0, abs(v - u)) + 1e-14 * max(abs(a), abs(c)):
                return False
        return True

    def coarse(self, x: list, counts, free_g: bool) -> bool:
        """Whether the fixed steps of core/stats (1e-4 max(1, |x|)) are not small against the standard errors at x, so
        that a fit in g and the nuisances themselves stops too early (many events, or a wide g_range)."""
        g, nu = x[self.p], self.card.expected(x)
        fs = 1.0
        for j, sg, hi, lo, poly in self.nuis:
            fs *= self.code4(x[j], hi, lo, poly) if sg < 0 else 1.0
        info = math.fsum((fs * (2.0 * g * s + i)) ** 2 / v for s, i, v in zip(self.s, self.i, nu) if v > 0) \
            if free_g else 0.0
        wide = max((q[2] - 1.0 for q in self.nuis), default=0.0)
        return 1e-4 * max(1.0, abs(g)) * math.sqrt(info) > self.COARSE \
            or 1e-4 * wide * math.sqrt(math.fsum(counts)) > self.COARSE

    def _derivatives(self, x: list, n, aux, idx: list) -> tuple:
        """Gradient and Hessian of -ln L at an interior point x for the parameters idx, from the model's formula."""
        np = _np()
        q = self._well_grid()
        g, parts = x[self.p], {}
        fb = fs = 1.0
        for j, sg, hi, lo, poly in self.nuis:
            v = self.code4(x[j], hi, lo, poly)
            if abs(x[j]) < 1.0:
                d1 = sum((k + 1) * c * x[j] ** k for k, c in enumerate(poly)) / v
                d2 = sum((k + 1) * k * c * x[j] ** (k - 1) for k, c in enumerate(poly) if k) / v
            else:
                d1 = math.log(hi) if x[j] > 0 else -math.log(lo)
                d2 = d1 * d1
            parts[j] = (sg, d1, d2)
            fb, fs = (fb * v, fs) if sg > 0 else (fb, fs * v)
        back, sig, slope = q["b"] * fb, g * (g * q["s"] + q["i"]) * fs, (2.0 * g * q["s"] + q["i"]) * fs
        nu = back + sig
        first = [slope if a == self.p else (back if parts[a][0] > 0 else sig) * parts[a][1] for a in idx]
        some = np.where(n > 0, nu, 1.0)                 # an empty bin has the term nu alone, also at nu = 0
        w1, w2 = 1.0 - n / some, n / some ** 2
        grad = np.array([w1 @ d for d in first])
        hess = np.empty((len(idx), len(idx)))
        for r, a in enumerate(idx):
            for c, e in enumerate(idx[:r + 1]):
                if a == e:
                    second = 2.0 * q["s"] * fs if a == self.p else (back if parts[a][0] > 0 else sig) * parts[a][2]
                elif self.p in (a, e):
                    o = e if a == self.p else a
                    second = slope * parts[o][1] if parts[o][0] < 0 else 0.0 * nu
                elif parts[a][0] == parts[e][0]:
                    second = (back if parts[a][0] > 0 else sig) * parts[a][1] * parts[e][1]
                else:
                    second = 0.0 * nu
                hess[r, c] = hess[c, r] = w1 @ second + (w2 * first[r]) @ first[c]
        for (j, _form, _w), a in zip(self.card.constraints, aux):
            if j in idx:
                k = idx.index(j)
                grad[k] += x[j] - a
                hess[k, k] += 1.0
        return grad, hess

    def _interior(self, f, x: list, free_g: bool, counts, aux, known):
        """A minimum off the bound, for models with nuisances: where g^2 S dominates, g and a nuisance on the signal
        are nearly interchangeable, and the finite differences of core/stats do not resolve the flat direction of
        that valley. Damped Newton steps with exact derivatives go to its floor; then the ordinary fit and verdict
        of core/stats run in the coordinates in which the exact Hessian there is the unit matrix. None: no minimum
        found this way (it may lie on the bound or at an end of g_range). known: verified minima; the one that the
        walk ends in (within 1e-3 standard errors) is returned without another verdict. When the walk runs into an end
        of g_range, the fit at that end (_at_end)."""
        np = _np()
        iv = _intervals()
        idx = ([self.p] if free_g else []) + [q[0] for q in self.nuis]
        n = np.asarray(counts, float)
        most = np.array([0.05 * (self.hi - self.lo) if j == self.p else 2.0 for j in idx])
        z, v, lam, ends = list(x), self._deviance(x, counts, aux), 1e-3, []
        if not math.isfinite(v):
            return None

        def moved(step):
            w = list(z)
            for k, j in enumerate(idx):
                w[j] = z[j] + float(step[k])
            if not self.lo <= w[self.p] <= self.hi:
                ends[:] = [self.lo if w[self.p] < self.lo else self.hi]
            return w if self.lo <= w[self.p] <= self.hi and all(abs(w[j]) < 60.0 for j in idx if j != self.p) else None
        def at_end():
            return self._at_end(f, [ends[0] if j == self.p else q for j, q in enumerate(z)], counts, aux, known) \
                if ends and free_g else None
        try:
            for _ in range(80):
                grad, hess = self._derivatives(z, n, aux, idx)
                d = np.sqrt(np.maximum(np.abs(np.diag(hess)), 1e-300))
                gs, hs = grad / d, hess / np.outer(d, d)
                done = True
                ends.clear()
                for _try in range(14):
                    vals, vecs = np.linalg.eigh(hs)
                    step = -(vecs @ ((vecs.T @ gs) / (np.abs(vals) + lam))) / d
                    step = step / max(1.0, float(np.max(np.abs(step) / most)))      # no jump into another valley
                    w = moved(step)
                    u = self._deviance(w, counts, aux) if w is not None else math.inf
                    if u < v:
                        done = v - u < 1e-12 and lam < 1e-6
                        z, v, lam = w, u, max(lam / 10.0, 1e-12)
                        break
                    lam *= 10.0
                if done:
                    break
            grad, hess = self._derivatives(z, n, aux, idx)
            root = np.linalg.cholesky(hess)
            for r in known:
                if np.linalg.norm(root.T @ np.array([r.x[j] - z[j] for j in idx])) < 1e-3:
                    return r
            axes = np.linalg.inv(root).T                           # z + axes u has the unit Hessian at u = 0
        except (np.linalg.LinAlgError, ValueError, OverflowError, ZeroDivisionError):
            return at_end()
        if not np.all(np.isfinite(axes)):
            return at_end()

        def h(u):
            w = moved(axes @ np.asarray(u, float))
            return math.inf if w is None or not math.isfinite(f(w)) else self._deviance(w, counts, aux)
        r = iv._bounded_fit(h, [0.0] * len(idx), list(range(len(idx))), [None] * len(idx), [None] * len(idx))
        w = moved(axes @ np.asarray(r.x, float))
        if not r.ok or w is None:
            return at_end()
        out = iv.Fit(w, f(w), True)
        out.on_bound, out.g_end = False, None
        return out

    def _at_end(self, f, x: list, counts, aux, known=()):
        """A minimum at the end of g_range that x lies on, off the positivity bound, for models with nuisances: the
        nuisances are fitted at that g (_interior), and boundary_minimum judges the end in coordinates that follow the
        fitted nuisances when g moves inside. None: no such minimum."""
        np = _np()
        iv = _intervals()
        r = self._interior(f, x, False, counts, aux, ())
        if r is None:
            return None
        for k in known:
            if getattr(k, "g_end", None) == r.x[self.p] and max(abs(a - c) for a, c in zip(k.x, r.x)) < 1e-6:
                return k
        side = 1.0 if x[self.p] == self.lo else -1.0
        idx = [q[0] for q in self.nuis]
        try:
            _g, hess = self._derivatives(r.x, np.asarray(counts, float), aux, [self.p, *idx])
            follow = -np.linalg.solve(hess[1:, 1:], hess[1:, 0])
            axes = np.linalg.inv(np.linalg.cholesky(hess[1:, 1:])).T
        except np.linalg.LinAlgError:
            return None
        info = float(hess[0, 0] + hess[0, 1:] @ follow)
        unit = min(1.0 / math.sqrt(info) if info > 0 else math.inf, 0.1 * (self.hi - self.lo))

        def h(u):
            dg = side * unit * float(u[0])
            w, step = list(r.x), follow * dg + axes @ np.asarray(u[1:], float)
            w[self.p] = r.x[self.p] + dg
            for k, j in enumerate(idx):
                w[j] += float(step[k])
            return math.inf if u[0] < 0 or not math.isfinite(f(w)) else self._deviance(w, counts, aux)
        kkt = iv.boundary_minimum(h, [0.0] * (len(idx) + 1), 0, 0.0)
        if not kkt.ok:
            return None
        out = iv.Fit(r.x, r.nll, True, [], {}, kkt.as_dict())
        out.on_bound, out.g_end = False, r.x[self.p]
        return out

    def _descend(self, f, x: list, piece, free_g: bool, counts, aux, bracket=None, known=()):
        """One fit from x inside a piece; refitted in the coordinates of its end point when it does not pass. A fit
        that ends above its start is not good, whatever its verdict."""
        iv = _intervals()
        out = None
        if free_g or self.nuis:
            step = (self.hi - self.lo) / self.SCAN
            x = self._toward(f, x, piece, bracket or (x[self.p] - step, x[self.p] + step))
        first, start = f(x), x
        if self.nuis:
            r = self._interior(f, x, free_g, counts, aux, known)
            if r is not None and r.nll <= first + iv.DNLL_TOL and self._same(f, x, r.x, counts, aux):
                return r
        for _ in range(3):
            chart = self._chart(x, piece, free_g, counts)
            if chart is None:
                break
            to_x, u0, lower, upper, a = chart

            def h(u, _to=to_x, _lo=lower, _up=upper):
                if not all(math.isfinite(v) and (lb is None or v >= lb) and (ub is None or v <= ub)
                           for v, lb, ub in zip(u, _lo, _up)):
                    return math.inf
                z = _to(u)
                return math.inf if z is None or not math.isfinite(f(z)) else self._deviance(z, counts, aux)
            r = iv._bounded_fit(h, u0, list(range(len(u0))), lower, upper)
            if not r.ok and r.at_bound:
                r = self._active_sets(h, r, a if self.nuis else None, free_g, lower, upper)
            z = to_x(r.x)
            if z is None:
                break
            y_on = r.at_bound.get(a) == "lower" if self.nuis else None
            out = iv.Fit(z, f(z), r.ok, r.reasons, {}, r.boundary)
            out.on_bound = y_on if self.nuis else (0 in r.at_bound and self.rho(z[self.p]) >= 1.0 - self.EDGE)
            out.g_end = z[self.p] if free_g and 0 in r.at_bound else None
            if out.ok and out.nll > first + iv.DNLL_TOL:
                out.ok, out.reasons = False, ["ends_above_its_start"]
            if out.ok and not self._same(f, start, z, counts, aux):
                out.ok, out.reasons = False, ["likelihood_mismatch"]
            if r.ok or out.nll > f(x) + 1e-9:
                break
            x = z
        if self.nuis and free_g and out is not None and not out.ok and out.x[self.p] in (self.lo, self.hi):
            r = self._at_end(f, out.x, counts, aux, known)
            if r is not None and r.nll <= min(first, out.nll) + iv.DNLL_TOL and self._same(f, start, r.x, counts, aux):
                return r
        return out

    def _active_sets(self, h, r, y: int | None, free_g: bool, lower, upper):
        """A fit that stalled and was pinned at a bound where it is no minimum. The active set of _bounded_fit pins a
        stalled fit at every bound within STALL_TOL, also when the minimum lies that close to an end of the piece, or
        when the piece is that short and the other end is the minimum. So try every active set of y = 0 and the two
        ends in g: the other parameters are fitted with the set held, and the unchanged first- and second-order
        conditions (boundary_minimum) decide on the set. The lowest set that passes is returned, else r."""
        iv = _intervals()
        ends: list = [{}] + ([{0: False}, {0: True}] if free_g else [])
        sets = [q for e in ends for q in ([e, {**e, y: False}] if y is not None else [e]) if q]
        best = r
        for fixed in sets:
            u = [float(v) for v in r.x]
            for k, up in fixed.items():
                u[k] = upper[k] if up else lower[k]
            if free_g and 0 not in fixed:
                inside = [min(max(u[0], lower[0] + 0.5), 0.5 * (lower[0] + upper[0])),
                          max(min(u[0], upper[0] - 0.5), 0.5 * (lower[0] + upper[0]))]
                u[0] = inside[0] if u[0] - lower[0] < upper[0] - u[0] else inside[1]
            if not math.isfinite(h(u)):
                continue
            rest = [k for k in range(len(u)) if k not in fixed]
            s = iv._bounded_fit(h, u, rest, lower, upper) if rest else iv.Fit(u, h(u), True)
            if not s.ok or (best.ok and s.nll >= best.nll):
                continue
            held = {**fixed, **{k: v == "upper" for k, v in s.at_bound.items()}}
            idx = sorted(held)
            kkt = iv.boundary_minimum(h, s.x, idx, [upper[k] if held[k] else lower[k] for k in idx],
                                      free=[k for k in rest if k not in held], upper=[held[k] for k in idx])
            if kkt.ok:
                best = iv.Fit(s.x, s.nll, True, [], {k: "upper" if held[k] else "lower" for k in idx}, kkt.as_dict())
        return best

    def _inner(self, piece, f) -> list:
        """A piece without nuisances with its ends moved inside the domain by the rounding of nu_k."""
        a, c = self.nudge(piece[0], 1.0, f), self.nudge(piece[1], -1.0, f)
        return piece if a is None or c is None or a > c else [a, c, piece[2]]

    def nudge(self, g: float, sign: float, f):
        """The nearest g on the side sign with a finite -ln L, within EDGE of g (None: there is none). Lengths are
        relative to size, the larger of g and the width of g_range, since g has no natural unit."""
        step, size = 0.0, max(abs(g), self.hi - self.lo)
        while step <= self.EDGE * size:
            v = g + sign * step
            if self.lo <= v <= self.hi and math.isfinite(f(self._at(v))):
                return v
            step = max(2.0 * step, 1e-16 * size)
        return None

    def usable(self, g: float, f) -> float:
        """A grid value on the bound to rounding, moved to the nearest g with a finite -ln L on the data (toys cannot
        be generated otherwise); every other value unchanged."""
        if math.isfinite(f(self._at(g))):
            return g
        return next((v for v in (self.nudge(g, sg, f) for sg in (1.0, -1.0)) if v is not None), g)

    def _at(self, g: float) -> list:
        x = [0.0] * self.n_par
        x[self.p] = g
        return x

    def _starts(self, f, pieces, aux) -> list:
        """(piece index, x) at the local minima in g of -ln L at the auxiliary values of the nuisances, or on the
        bound where these are not allowed."""
        base = [0.0] * self.n_par
        for (j, _form, _w), a in zip(self.card.constraints, aux):
            base[j] = float(a)
        r0 = self.ratio(base)
        pts = []
        h = (self.hi - self.lo) / self.SCAN
        for q, (a, c, k) in enumerate(pieces):
            m = max(2, int(math.ceil((c - a) / h)))
            row = []
            for t in range(m + 1):
                x = list(base)
                x[self.p] = a + (c - a) * t / m if t < m else c
                if self.nuis:
                    v = self.rho(x[self.p], k)
                    v += self.MARGIN * max(1.0, abs(v))
                    if v > r0 and not self._put(x, v):
                        continue
                row.append((f(x), q, x))
            pts.append(row)
        out = []
        for row in pts:
            for t, (v, q, x) in enumerate(row):
                if math.isfinite(v) and (t == 0 or v <= row[t - 1][0]) and (t == len(row) - 1 or v <= row[t + 1][0]):
                    out.append((q, x))
        return out

    @staticmethod
    def explained(g0: float, g1: float, v: float, seen: list, p: int, tol: float) -> bool:
        """Whether a converged fit lies between the scan values g0 and g1 around a well and not above its scan point."""
        return any(r.ok and g0 <= r.x[p] <= g1 and r.nll <= v + tol for r in seen)

    def search(self, f, dataset, seen: list, given: list, best):
        """The global search of every free fit. best: the lowest converged result of the ordinary fits (seen). Every
        well of the scan that no converged fit explains, and every point known to lie below best (a start that was
        given, a fit that failed there), is descended from (global_fit). best is replaced only by a -ln L lower by
        more than DNLL_TOL. The lowest point that f was evaluated at is descended from as well while it lies below the
        result; the caller fails the fit when it still does at the end."""
        iv = _intervals()
        tol = iv.DNLL_TOL
        counts, _aux = self.fit_data(dataset)
        wells = [(g0, g1, self._inside(x, f)) for g0, g1, x in self.wells(dataset)]
        extra = [w for w in wells if not self.explained(w[0], w[1], f(w[2]), seen, self.p, tol)]
        extra += [(None, None, x) for x in [*given, *(r.x for r in seen if not r.ok)]
                  if not best.ok or f(x) < best.nll - tol]
        if best.ok and self.coarse(best.x, counts, True):
            extra.append((None, None, best.x))
        full = not best.ok
        for _ in range(4):
            if extra:
                found = self.global_fit(f, dataset, seen, extra, full)
                if not found.ok and not full:
                    found = self.global_fit(f, dataset, seen, extra, True)
                if not best.ok or not found.ok or found.nll < best.nll - tol:
                    best = found
            # f remembers its lowest value: also a trial step of a fit or a scan point may lie below the result
            if best.ok and f.low >= best.nll - tol:
                break
            if f.x is None or any(x == f.x for _a, _c, x in extra):
                break
            extra = [(None, None, f.x)]
            seen = [*seen, best] if best.ok else seen
        return best

    def global_fit(self, f, dataset, seen: list, extra: list, full: bool):
        """The lowest minimum over g and the nuisances. seen: the fits already made (the converged ones are
        candidates); extra: (g below, g above, point) to descend from, the g range None when not known; full: also
        from the local minima of _starts. Fails when any point lies below the lowest verified minimum by more than
        DNLL_TOL (a descent that did not end in a minimum)."""
        iv = _intervals()
        counts, aux = self.fit_data(dataset)
        pieces = self.pieces if self.nuis else [self._inner(q, f) for q in self.pieces]
        starts = [(q, x, None) for q, x in self._starts(f, pieces, aux)] if full else []
        for g0, g1, x in extra:
            for q, (a, c, _k) in enumerate(pieces):
                slack = self.EDGE * (self.hi - self.lo)
                if a - slack <= x[self.p] <= c + slack:
                    z = list(x)
                    z[self.p] = min(c, max(a, x[self.p]))
                    if math.isfinite(f(z)):
                        starts.append((q, z, None if g0 is None else (g0, g1)))
        good, bad = [r for r in seen if r.ok], [r for r in seen if not r.ok]
        for q, x, bracket in starts:
            if pieces[q][0] == pieces[q][1]:                # one allowed g: a bound at an end of g_range
                r = iv.Fit(x, f(x), True)
                r.on_bound = r.g_end = None
                good.append(r)
                continue
            r = self._descend(f, x, pieces[q], True, counts, aux, bracket, good)
            if r is None:
                continue
            if r in good:
                continue
            if (r.ok or not r.on_bound) and r.g_end is not None and self.nuis and r.g_end not in (self.lo, self.hi):
                r = self._across(f, r, pieces, q, counts, aux)      # the end of a piece is no bound of g
            (good if r.ok else bad).append(r)
        if not good:
            return iv.Fit(min(bad, key=lambda r: r.nll).x if bad else self._at(0.0), math.inf, False,
                          ["no_minimum_found"])
        best = good[0]
        for r in good[1:]:
            if r.nll < best.nll - 1e-12:
                best = r
        if any(r.nll < best.nll - iv.DNLL_TOL for r in bad):
            return iv.Fit(best.x, best.nll, False, ["lower_point_without_minimum"])
        return best

    def _across(self, f, r, pieces, q: int, counts, aux):
        """A minimum at a g where the bin that sets the bound changes. Off the bound the likelihood is smooth there
        and the ordinary coordinates decide; on it the minimum must hold on the other side too."""
        iv = _intervals()
        if not r.on_bound:
            box = [[v if j == self.p else None for j in range(self.n_par)] for v in (self.lo, self.hi)]
            again = iv._bounded_fit(f, r.x, list(range(self.n_par)), *box)
            again.on_bound = False
            return again
        other = q + 1 if r.g_end >= pieces[q][1] else q - 1
        o = self._descend(f, r.x, pieces[other], True, counts, aux)
        if o is None or not o.ok:
            return iv.Fit(r.x, r.nll, False, ["boundary_not_a_minimum"])
        return o if o.nll < r.nll - 1e-12 else r

    def conditional_fit(self, f, dataset, g: float, seen: list):
        """The lowest minimum over the nuisances at a fixed g (without nuisances: the point itself, moved inside the
        domain when g lies on the bound to rounding)."""
        iv = _intervals()
        counts, aux = self.fit_data(dataset)
        if not self.nuis:
            for sg in (1.0, -1.0):
                v = self.nudge(g, sg, f)
                if v is not None:
                    return iv.Fit([v], f([v]), True)
            return iv.Fit([g], math.inf, False, ["invalid_domain"])
        k = max(range(len(self.b)), key=lambda q: self.rho(g, q))
        base = self._at(g)
        for (j, _form, _w), a in zip(self.card.constraints, aux):
            base[j] = float(a)
        v = self.rho(g, k)
        starts = []
        for extra in (0.0, 0.01, 0.1):
            x = list(base)
            if self._put(x, max(self.ratio(base), v + self.MARGIN * max(1.0, abs(v)) + extra)):
                starts.append(x)
        starts = [x for x in starts + [list(r.x) for r in seen] if math.isfinite(f(x))]
        fits = [r for r in (self._descend(f, x, [g, g, k], False, counts, aux) for x in starts) if r is not None]
        good = [r for r in fits if r.ok]
        if not good:
            return iv.Fit(base, math.inf, False, ["no_minimum_found"])
        best = min(good, key=lambda r: r.nll)
        if any(r.nll < best.nll - iv.DNLL_TOL for r in fits if not r.ok):
            return iv.Fit(best.x, best.nll, False, ["lower_point_without_minimum"])
        return best


def _make_signed(base):
    class _Signed(base):
        """intervals.Problem whose global fits start on both sides of g = 0 (and at the extra starts), keeping the
        lowest -ln L: with g^2 and g terms the likelihood in g can have two minima of different depth."""

        def __init__(self, model, poi, g_starts, bound=None):
            super().__init__(model, poi)
            self.g_starts = [float(v) for v in g_starts]
            self.bound = bound                  # _BoundSearch, or None: no search on the positivity bound

        def fit(self, dataset=None, mu=None, starts=()):
            if mu is not None:
                return self._conditional(dataset, mu, starts)
            iv = _intervals()
            f = self.nll_fn(dataset) if self.bound is None else _Watched(self.nll_fn(dataset))
            base_x = self.model.init()
            cand = [list(x) for x in starts]
            for g0 in self.g_starts:
                x0 = list(base_x)
                x0[self.p] = g0
                cand.append(x0)
            best = None
            seen = []
            for x0 in cand:
                x0 = [self._inside(j, v) if j in self.free else v for j, v in enumerate(x0)]
                if not math.isfinite(f(x0)):
                    continue
                r = iv._bounded_fit(f, x0, self.free, self.lower, self.upper)
                seen.append(r)
                if best is None or (r.ok and (not best.ok or r.nll < best.nll - 1e-12)):
                    best = r
            if best is None:
                best = iv.Fit(base_x, math.inf, False, ["no_finite_start"])
            low = min((r for r in seen if not r.ok and math.isfinite(r.nll)), key=lambda r: r.nll, default=None)
            if self.bound is None and best.ok and low is not None and low.nll < best.nll - iv.LOWER_TOL:
                best = iv.Fit(low.x, low.nll, False, ["refused_start_is_lower", *low.reasons], low.at_bound)
            # the starts above reach only the minima around g = 0 and -r / 2, and not those on the positivity bound
            if self.bound is not None:
                best = self.bound.search(f, dataset, seen, cand[:len(starts)], best)
                if best.ok and f.low < best.nll - iv.DNLL_TOL:      # never a result above a point that was evaluated
                    best = iv.Fit(best.x, best.nll, False, ["lower_point_without_minimum"])
                self._note(best)
            best.constant = self.model.objective_constant(dataset)
            self.log.record(iv._Verdict(best))
            return best

        def nll_fn(self, dataset=None):
            from core.stats.model_spec import ModelEvaluationError
            plain = super().nll_fn(dataset)

            def f(x):
                try:
                    return plain(x)
                except ModelEvaluationError as exc:      # a trial step to a nuisance value whose response overflows
                    if isinstance(exc.__cause__, OverflowError):
                        return math.inf
                    raise
            return f

        def _conditional(self, dataset, mu, starts):
            iv = _intervals()
            if self.bound is None:
                return super().fit(dataset, mu, starts)
            log, self.log = self.log, iv.FitLog()    # one record per fit: the final verdict
            try:
                r = super().fit(dataset, mu, starts)
            finally:
                self.log = log
            if not r.ok:
                r = self.bound.conditional_fit(self.nll_fn(dataset), dataset, float(mu), [r])
                self._note(r)
            elif self.bound.nuis and self.bound.coarse(r.x, self.bound.fit_data(dataset)[0], False):
                again = self.bound.conditional_fit(self.nll_fn(dataset), dataset, float(mu), [r])
                if again.nll < r.nll - iv.DNLL_TOL:
                    r = again
            r.constant = self.model.objective_constant(dataset)
            self.log.record(iv._Verdict(r))
            return r

        def _note(self, r):
            if r.ok and getattr(r, "on_bound", False):
                self.log.boundary_minimum((r.boundary or {}).get("regime", "strict"))
    return _Signed


def signed_problem(model, g_starts, bound=None):
    """An intervals.Problem on g whose global fits start on both sides of 0 (intervals is imported lazily). bound: the
    _BoundSearch that finds minima on the positivity bound (_bind gives it)."""
    return _make_signed(_intervals().Problem)(model, "g", g_starts, bound)


def _g_starts(reg: dict, rng: list) -> list:
    scale = reg["sigma_g"] or (math.sqrt(reg["sigma_h"]) if reg["sigma_h"] else 1.0)
    out = [0.0]
    for a in (1.0, 3.0):
        for sg in (1.0, -1.0):
            v = sg * a * scale
            if rng[0] < v < rng[1]:
                out.append(v)
    if reg.get("r") is not None and rng[0] < -reg["r"] / 2.0 < rng[1]:
        out.append(-reg["r"] / 2.0)
    return out


def q_at_zero(prob, dataset=None) -> tuple:
    """(q, global fit) for the test of g = 0: q = 2 (NLL(0, nuisances profiled) - NLL_min), both signs of g."""
    glob = prob.fit(dataset, None)
    if not glob.ok:
        return math.nan, glob
    t, glob, cond = prob.t_stat(dataset, 0.0, glob)
    if not cond.ok or not math.isfinite(t):
        return math.nan, glob
    return t, glob


def _on_bound(glob) -> bool:
    """Whether a converged fit is a minimum on the positivity bound."""
    return bool(glob.ok and getattr(glob, "on_bound", False))


def _bound_item(ctx, fits: list) -> None:
    """The boundary-minimum ledger item (Part B section 3.7) of the fits on the data that end on the bound."""
    from core.stats.fit_diagnostics import boundary_ledger_item
    minima: dict = {}
    for g in fits:
        if _on_bound(g):
            reg = (g.boundary or {}).get("regime", "strict")
            minima[reg] = minima.get(reg, 0) + 1
    ctx.guard_item(boundary_ledger_item(["g"], minima, note=(
        "the best fit lies on the expected-yield positivity bound (a bin with no observed event has b + g^2 S + g I = "
        "0 there) and the first- and second-order Karush-Kuhn-Tucker conditions hold: a valid boundary minimum; no "
        "Hessian error applies, p-values and intervals come from the toys")))


def _bind(spec: dict, point: dict, ensemble: str | None):
    from core.stats import model_spec as ms
    try:
        model = ms.from_document(interference_card(spec, point, ensemble))
    except ms.ModelSpecError as exc:
        raise SearchError(f"model: {exc}") from exc
    reg = regime(spec, point, model)
    return model, reg, signed_problem(model, _g_starts(reg, spec["g_range"]), _BoundSearch(model, spec, point))


def _left_out(spec: dict, grid: list) -> tuple:
    """(near, far): the grid values of interference-interval that are excluded at the nominal nuisances (inside an
    excluded interval, or an end of g_range beyond the bound), split by whether nuisance values within MAX_PULL prior
    widths give every expected count >= 0. The responses are monotonic, so the largest F_b / F_s has every nuisance at
    an end of that range."""
    if not spec["nuisances"]:
        return [], []
    from core.stats import model_spec as ms
    p, (lo, hi) = spec["points"][0], spec["g_range"]
    exc = _excluded(spec["background"], p["signal"], p["interference"], lo, hi)
    most = 1.0
    for x in spec["nuisances"]:
        up, down = 1.0 + float(x["width"]), 1.0 - float(x["width"])
        sg = 1 if x["applies_to"] == "background" else -1
        poly = ms.code4_poly(up, down)
        most *= max(ms.code4_factor(t, up, down, poly) ** sg for t in (-MAX_PULL, MAX_PULL))
    near, far = [], []
    for g in grid:
        need = max(-g * (g * s + i) / b for b, s, i in zip(spec["background"], p["signal"], p["interference"]))
        if any(a < g < c for a, c in exc) or (g in (lo, hi) and need > 1.0 + 1e-9):
            (near if need <= most else far).append(g)
    return near, far


NOT_TESTED = {
    "pull-cap": f"no pull within {MAX_PULL:g} prior widths gives every expected count >= 0; the tool tests no such g",
    "no-fit": "the fit of the nuisances on the data does not converge there",
    "theta-gen": "the --theta-gen point gives a negative expected count there",
    "prior-draws": "unconditional-prior draws nuisances that give a negative expected count there",
}


def _pulled_points(prob, glob, ensemble: str, plug: dict | None, near: list, far: list) -> tuple:
    """({g: generation point}, {reason: [g]}) of the grid values excluded at the nominal nuisances (_left_out):
    those that are tested and, by the reasons of NOT_TESTED, the others. A g is tested whatever its t on the
    data: with fixed auxiliary values, and in CLs, a g with a large t can be accepted. The fit of the nuisances on the
    data at g must converge (finite -ln L, so every expected count >= 0; on the moving bound under the KKT
    conditions), and the ensemble must have a valid generation point there:
    - conditional-*: that fit itself, the point the kind is defined by (toy_ensemble.py);
    - plug-in: the --theta-gen point, when it gives every expected count >= 0 at g, at any pull;
    - unconditional-prior: none. The nuisances of its toys are drawn from the prior, and at such a g the draws around
      the nominal value give negative expected counts (the generator would set them to 0: no toys of this model)."""
    out: dict = {}
    left: dict = {}
    nll = prob.nll_fn(None)
    for g in sorted([*near, *far]):
        th = _generation_point(prob.model, ensemble, plug, g) if ensemble == "plug-in" else None
        if ensemble == "unconditional-prior":
            why = "prior-draws"
        elif th is not None and not math.isfinite(nll(th)):
            why = "theta-gen"
        elif th is None and g in far:
            why = "pull-cap"
        else:
            fit = prob.profile(None, g, glob)
            if fit.ok and math.isfinite(fit.nll):
                out[g] = list(th or fit.x)
                continue
            why = "no-fit"
        left.setdefault(why, []).append(g)
    return out, left


def _left_out_warning(left: dict) -> str:
    def named(gs):
        return ", ".join(f"{g:.6g}" for g in gs) if len(gs) <= 12 else (
            f"{', '.join(f'{g:.6g}' for g in gs[:3])}, ..., {gs[-1]:.6g} ({len(gs)} values, all in the evidence of "
            "expected-yield-positive)")
    return ("excluded-g-reachable: an expected count is negative at the nominal nuisances, but not at pulled ones, at "
            "grid values that were not tested, so the interval may omit allowed values: " +
            "; ".join(f"g = {named(gs)} ({NOT_TESTED[why]})" for why, gs in left.items()))


def _across(limits: dict, halves: dict, excluded: list, unresolved: list) -> dict:
    """{limit name: [g below, g above]} of the CLs limits whose crossing lies somewhere between two grid values with
    a g interval that is not tested between them. halves: the grid values of each side, outward from g = 0. Where CLs is
    unresolved before the first rejected g, core/stats gives that g itself as the limit: the crossing then lies between
    it and the last resolved g."""
    out: dict = {}
    for name in ("upper_g", "lower_g", "expected_upper_g", "expected_lower_g"):
        v = limits[name]
        half = halves["upper_g" if "upper" in name else "lower_g"]
        for band, x in (v.items() if isinstance(v, dict) else [("", v)]):
            for k, (a, c) in enumerate(zip(half, half[1:])):
                if x == c:
                    a = next((g for g in reversed(half[:k + 1]) if g not in unresolved), half[0])
                a, c = min(a, c), max(a, c)
                if x is not None and (a < x < c or x == half[k + 1]) and any(p < c and q > a for p, q in excluded):
                    out[f"{name} {band}".strip()] = [a, c]
    return out


def _refused_points(prob, glob, ensemble: str, grid: list) -> tuple:
    """({g: conditional best fit on the data}, [g without a converged fit]) of the allowed grid values at which
    core/stats generates no conditional toys: its fit of the nuisances starts at their nominal values and knows no
    moving bound, so it does not converge when the best fit lies on that bound (an empty bin) or when g is so close to
    the nominal bound that its first steps leave the domain. The tool's fit has the same target, the smallest -ln L over
    the nuisances where every expected count is >= 0, and accepts a point on the bound by the KKT conditions. Every g at
    which core/stats does converge is left to it."""
    from core.stats.toy_ensemble import EnsembleError
    out: dict = {}
    failed: list = []
    nll = prob.nll_fn(None)
    for g in grid:
        start = prob.model.init()
        start[prob.p] = g
        if math.isfinite(nll(start)):
            try:
                prob.model.toy_generator(ensemble, start)
                continue
            except EnsembleError:
                pass
        fit = prob.profile(None, g, glob)
        if fit.ok and math.isfinite(fit.nll):
            out[g] = list(fit.x)
        else:
            failed.append(g)
    return out, failed


class _HeldModel:
    """The model of a run with grid values at which core/stats generates no conditional toys (points: g -> conditional
    best fit on the data): those excluded at the nominal nuisances, where its fit starts and -ln L is infinite, and
    those of _refused_points. Here theta() puts the fitted nuisances in, and the toys of such a g are drawn exactly
    there: by the same builtin generator on a card whose nuisances are held (role fixed; the auxiliary measurements
    still fluctuate). Everything else, all other g included, is the model itself."""

    def __init__(self, model, points: dict):
        from core.stats import model_spec as ms
        doc = {**model.doc, "parameters": [{**q, "role": "fixed" if q["role"] == "nuisance" else q["role"]}
                                           for q in model.doc["parameters"]]}
        self._model, self._points, self._p = model, points, model.index("g")
        self._held = ms.from_document(doc)

    def __getattr__(self, name):
        return getattr(self._model, name)

    def theta(self, theta) -> list:
        th = self._model.theta(theta)
        return list(self._points.get(th[self._p], th))

    def toy_generator(self, kind: str, theta, aux_obs=None):
        th = self.theta(theta)
        return (self._held if th[self._p] in self._points else self._model).toy_generator(kind, th, aux_obs)


def _untested(excluded: list, grid: list, pulled: dict, dropped: list) -> list:
    """The g intervals that the grid does not test. An excluded interval that holds no tested grid value (pulled) stays
    as it is; in one that does, every run of neighbouring grid values that are not tested is one, from its first to its
    last. dropped: ends of g_range that are not tested (an excluded interval is cut there)."""
    out: list = []
    for a, c in excluded:
        if not any(a <= g <= c for g in pulled):
            out.append([a, c])
            continue
        run: list = []
        for g in [v for v in grid if a < v < c or v in dropped and a <= v <= c] + [None]:
            if g is not None and g not in pulled:
                run.append(g)
            elif run:
                out.append([run[0], run[-1]])
                run = []
    return out


def _physical_region(ctx, spec: dict) -> list:
    """The excluded g intervals of every point (nominal nuisances), and the check of a declared physical region."""
    out = []
    for p in spec["points"]:
        exc = _excluded(spec["background"], p["signal"], p["interference"], *spec["g_range"])
        out.append({"label": p["label"], "excluded_g": exc})
    phys = spec["physical_region"]
    bad = [] if phys is None else [o["label"] for o in out
                                   if any(a < phys[1] and c > phys[0] for a, c in o["excluded_g"])]
    if phys is not None:
        ctx.check("physical-region-positive", not bad,
                  evidence={"physical_region": phys, "points_with_negative_expectation": bad})
    return out


def _yield_item(ctx, pos: list, left: dict | None = None, pulled: list | None = None) -> None:
    """The ledger item of the excluded intervals. left, pulled: the grid values in them that are not tested, by reason,
    and those that are (_pulled_points). They are only added to the evidence."""
    evidence: dict = {"excluded": pos}
    if left:
        evidence["left_out_but_reachable_g"] = left
    if pulled:
        evidence["tested_at_pulled_nuisances_g"] = pulled
        evidence["note"] = ("the excluded intervals hold at the nominal nuisances only: the grid values in "
                            "tested_at_pulled_nuisances_g lie in them, are tested, and can be accepted")
    ctx.check("expected-yield-positive", not any(o["excluded_g"] for o in pos), evidence=evidence)


def _positivity(ctx, spec: dict) -> list:
    """The excluded g intervals of every point, with their ledger items."""
    out = _physical_region(ctx, spec)
    _yield_item(ctx, out)
    return out


def _ensemble_item(ctx, prob, kind: str, sample: list) -> None:
    if not sample:
        return
    aux = [list(s[0]) for s in sample] if any(s[0] for s in sample) else None
    gen = [list(s[1]) for s in sample]
    conditional = None
    if kind == "plug-in" and aux is not None:
        conditional = prob.fit(None, 0.0).x
    ctx.ensemble(kind, aux, gen, conditional)


def _generation_point(model, ensemble: str, plug: dict | None, g: float = 0.0) -> list:
    """The toys' generation point: g and nominal nuisances, or the --theta-gen nuisances for the plug-in ensemble."""
    th = model.init()
    if ensemble == "plug-in":
        if plug is None:
            raise SearchError("the plug-in ensemble needs --theta-gen (JSON {nuisance: value}: the point the toys are "
                              "generated at, the same for every g)")
        for name, v in plug.items():
            if name not in model.names or name == "g":
                raise SearchError(f"--theta-gen: {name!r} is not a nuisance of the model")
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                raise SearchError(f"--theta-gen: {name!r} needs a finite number")
            th[model.index(name)] = float(v)
    elif plug is not None:
        raise SearchError("--theta-gen is an input of the plug-in ensemble only")
    th[model.index("g")] = float(g)
    return th


def _generation_record(ensemble: str, plug: dict | None) -> dict:
    if ensemble == "plug-in":
        return {"ensemble": ensemble, "nuisances": dict(plug or {}), "note": "the toys of every g are generated at "
                "these nuisance values (--theta-gen; unnamed nuisances nominal), not at the conditional fit of g"}
    return {"ensemble": ensemble, "note": "generation point set by the ensemble kind (core/stats/toy_ensemble.py)"}


def interference_test(spec: dict, toys, seed, ensemble, asymptotic: bool, ctx, plug: dict | None = None) -> dict:
    from core.stats import toy_ensemble as te
    iv = _intervals()
    if not asymptotic:
        _toys_seed(toys, seed)
        if ensemble not in ENSEMBLES:
            raise SearchError(f"--ensemble is required with toys: one of {', '.join(ENSEMBLES)}")
    elif toys is not None:
        _toys_seed(toys, seed)
        if ensemble not in ENSEMBLES:
            raise SearchError(f"--ensemble is required with toys: one of {', '.join(ENSEMBLES)}")
    pos = _positivity(ctx, spec)
    if ctx.fired.get("physical-region-positive") == "refuse":
        return {"positivity": pos, "points": []}
    bound = [_bind(spec, p, ensemble) for p in spec["points"]]
    rows = []
    globs = []
    for (_model, reg, prob), p, ps in zip(bound, spec["points"], pos):
        q, glob = q_at_zero(prob)
        globs.append(glob)
        rows.append({"label": p["label"], "q": q if math.isfinite(q) else None, "fit_ok": glob.ok and math.isfinite(q),
                     "g_hat": glob.x[0] if glob.ok else None, "regime": reg, "excluded_g": ps["excluded_g"]})
        if _on_bound(glob):
            rows[-1]["g_hat_on_positivity_bound"] = True
    fits_ok = all(r["fit_ok"] for r in rows)
    ctx.check("fit-converged", fits_ok, evidence={"failed": [r["label"] for r in rows if not r["fit_ok"]]})
    _bound_item(ctx, globs)
    sym = [r["label"] for r in rows if r["regime"]["symmetric"]]
    ctx.check("two-branch-symmetry", not sym, evidence={"symmetric_points": sym,
                                                       "partner": "g -> -g - r"})
    for r in rows:
        if r["regime"]["symmetric"]:
            r["also_tests"] = {"g": -r["regime"]["r"], "reason": "nu(g) = nu(-g - r) exactly"}
    if not fits_ok:
        return {"positivity": pos, "points": rows}
    out: dict = {"positivity": pos, "points": rows}
    if _count_warning(spec["observed"]):
        out["warnings"] = _count_warning(spec["observed"])
    if asymptotic:
        minb = min(spec["background"][k] for k in range(len(spec["background"]))
                   if any(p["signal"][k] > 0 or p["interference"][k] != 0 for p in spec["points"]))
        ok_counts = ctx.check("asymptotic-counts", minb)["result"] == "pass"
        forms = {r["label"]: r["regime"]["closed_form"] for r in rows}
        ok_form = ctx.check("closed-form-regime", all(forms.values()), evidence=forms)["result"] == "pass"
        if ok_counts and ok_form:
            for r in rows:
                reg = r["regime"]
                r["asymptotic_p"] = closed_form_p(r["q"], reg.get("d"))
                r["asymptotic_reference"] = "constant-ratio closed form"
        if toys is None:
            if not (ok_counts and ok_form) or len(rows) > 1:
                ctx.check("toys-given", False)   # calibrate: incomplete without toys (and the global p needs them)
            else:
                ctx.check("toys-given", None, evidence={"reason": "not needed: one point with a constant I/S ratio, "
                                                        "the closed form applies and no toys were asked for"})
            if len(rows) > 1:
                out["global"] = {"p": None, "note": "the largest local q over the points has no asymptotic reference "
                                 "(Davies): give --toys"}
            return out
    gen_th = _generation_point(bound[0][0], ensemble, plug)
    sample: list = []
    vals: list = []

    def evaluate(toy, index):
        if len(sample) < ENSEMBLE_SAMPLE_TOYS:
            sample.append((list(toy.aux), list(toy.theta_gen)))
        qs = []
        for model, _reg, prob in bound:
            prob.log.context = "toy"
            q, _g = q_at_zero(prob, iv.toy_dataset(model, toy))
            if not math.isfinite(q):
                raise te.ToyFailure("fit_failed")
            qs.append(q)
        vals.append(qs)
        return max(qs)
    res = te.run_model(te.EnsembleSpec(kind=ensemble, seed=seed, n_toys=toys), bound[0][0], gen_th, evaluate)
    for _m, _r, prob in bound:
        prob.log.context = "observed"
    failed = res["generated"] - len(vals)
    _ensemble_item(ctx, bound[0][2], ensemble, sample)
    for j, r in enumerate(rows):
        k = sum(1 for qs in vals if qs[j] >= r["q"] - 1e-9 * max(1.0, r["q"]))
        r["local_p_toys"] = _binomial(k, len(vals)) if vals else None
        if "asymptotic_p" in r and vals:
            r["asymptotic_vs_toys"] = {"asymptotic": r["asymptotic_p"], "toys": k / len(vals)}
    ctx.check("toys-given", True)
    if len(rows) > 1:
        qmax = max(r["q"] for r in rows)
        k = sum(1 for qs in vals if max(qs) >= qmax - 1e-9 * max(1.0, qmax))
        out["global"] = {**_binomial(k, len(vals)), "method": "toys", "statistic": "largest local q over the points"} \
            if vals else None
    out["toys"] = {"generated": res["generated"], "failed": failed, "seed": seed, "ensemble": ensemble,
                   "outcomes": res.get("outcomes"), "generation": _generation_record(ensemble, plug)}
    if failed:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["toy-fits-failed"]
    return out


class _TwoSided:
    """The CLs statistic with both signs of g: t_g = 2 (NLL(g, profiled) - NLL_min), the global minimum over both
    signs (the q-mu forms of R8 assume an upper limit on a non-negative POI)."""
    name = "t-two-sided"

    def statistic(self, mu, fit):
        return max(0.0, 2.0 * (fit["profile"](mu) - fit["nll_hat"]))


def _branches(rows: list, excluded: list) -> list:
    """Disjoint runs of accepted grid values (rows sorted in g): a run ends at a value not accepted (also an
    unresolved one, accepted None) and at every excluded g interval between two neighbouring grid values."""
    out: list = []
    cur = None
    for r in rows:
        if r["accepted"] is True:
            if cur is not None and any(cur[1] <= a and c <= r["g"] for a, c in excluded):
                out.append(cur)
                cur = None
            cur = [r["g"], r["g"]] if cur is None else [cur[0], r["g"]]
        elif cur is not None:
            out.append(cur)
            cur = None
    if cur is not None:
        out.append(cur)
    return out


def _reentry(half: list) -> list:
    """Grid values of one half-scan (ordered outward from g = 0) accepted after the first resolved exclusion."""
    out: list = []
    crossed = False
    for r in half:
        if r["accepted"] is False:
            crossed = True
        elif r["accepted"] is True and crossed:
            out.append(r["g"])
    return out


def _cls_interval(row: dict) -> list:
    """The toy MC range of CLs = (k_sb / n_sb) / (k_b / n_b): the 95% Clopper-Pearson ends of CLs+b over those of
    CLb (lower over upper, upper over lower)."""
    s0, s1 = clopper_pearson_95(row["k_sb"], row["n_sb"])
    b0, b1 = clopper_pearson_95(row["k_b"], row["n_b"])
    return [s0 / b1, s1 / b0 if b0 > 0 else math.inf]


def _outer(branches: list, rows: list, excluded: list, lo: float, hi: float) -> list:
    """Each branch widened on both sides to the next grid value that was tested and rejected (accepted False), stopped
    at g_range and at the excluded intervals. The end of the allowed region around the branch lies inside, apart from
    the toy error. An unresolved value (accepted None) says nothing, so the search goes on beyond it, also across
    another branch: the outer ranges of two branches can then overlap. Two branches with one rejected value between
    them share it as an outer end."""
    rejected = [r["g"] for r in rows if r["accepted"] is False]
    out = []
    for a, c in branches:
        x0 = max([g for g in rejected if g < a], default=lo)
        x1 = min([g for g in rejected if g > c], default=hi)
        for e0, e1 in excluded:
            if e1 <= a:
                x0 = max(x0, e1)
            if e0 >= c:
                x1 = min(x1, e0)
        out.append([max(lo, x0), min(hi, x1)])
    return out


def _count_warning(observed: list) -> list:
    """[a warning] when a data set has more events than the range in which the fits were compared with others."""
    total = math.fsum(observed)
    if total <= CHECKED_COUNT:
        return []
    return [f"event-count-unchecked: {total:.3g} observed events; the fits were compared with an independent minimizer "
            f"up to {CHECKED_COUNT:g} events, and rounding limits them beyond"]


def _grid_warning(g_hat: float, rows: list, excluded: list, limits: dict | None) -> list:
    """[a warning] when the grid is too coarse to show the accepted set around the best fit: neither grid value next to
    g_hat in its allowed interval is accepted, or a CLs limit lies on the wrong side of g_hat."""
    ends = [-math.inf] + [e for q in excluded for e in q] + [math.inf]
    tol = 1e-9 * max(abs(v) for v in (g_hat, *(r["g"] for r in rows)))
    a, c = next(((a, c) for a, c in zip(ends[::2], ends[1::2]) if a - tol <= g_hat <= c + tol), (-math.inf, math.inf))
    near = [r for r in rows if a - tol <= r["g"] <= c + tol]
    sides = [max((r for r in near if r["g"] <= g_hat), key=lambda r: r["g"], default=None),
             min((r for r in near if r["g"] >= g_hat), key=lambda r: r["g"], default=None)]
    alone = not any(r is not None and r["accepted"] is True for r in sides)
    wrong = []
    for name, sign in (("upper_g", 1.0), ("lower_g", -1.0)):
        v = (limits or {}).get(name)
        if v is not None and sign * (g_hat - v) > 0:
            wrong.append(f"cls_limits {name} = {v:.6g} lies on the wrong side of g_hat")
    if not alone and not wrong:
        return []
    text = f"grid-too-coarse: g_hat = {g_hat:.6g} always belongs to the allowed set, "
    text += "but no grid value next to it is accepted" if alone else "but a limit read from the grid excludes it"
    lost = sorted({r["g"] for r in sides if r is not None and r["accepted"] is None})
    cause, remedy = "the step is too large for these data", "use more --points or a narrower g_range"
    if lost:
        cause = f"the toys do not resolve CLs at the next grid value g = {', '.join(f'{g:.6g}' for g in lost)}"
        remedy = "use more --toys; more --points or a narrower g_range alone does not resolve it"
    return [text + ("; " + "; ".join(wrong) if wrong else "") + f": {cause}. The branch around g_hat is missing or cut "
            f"in allowed_branches, allowed_branches_outer and empty; {remedy}"]


def _plug_in_ends(prob, nll, th: list, ends: list) -> None:
    """Refuse a plug-in run whose grid holds an end of g_range beyond the positivity bound that the model cannot
    describe: no finite -ln L at the generation point, or no fit of the nuisances on the data there."""
    for g in ends:
        at = list(th)
        at[prob.p] = g
        if not math.isfinite(nll(prob.bound._at(g))) and not (math.isfinite(nll(at)) and prob.fit(None, g).ok):
            raise SearchError(f"the g_range end g = {g:g} lies beyond the expected-yield positivity bound (inside an "
                              "excluded interval) and the plug-in ensemble keeps it as a grid value, but the model "
                              "has no valid generation point or fit there: choose a g_range that ends at an allowed g")


def interference_interval(spec: dict, construction: str, cl: float, points: int, toys, seed, ensemble, ctx,
                          plug: dict | None = None) -> dict:
    from core.stats.toy_ensemble import ToyFailure
    iv = _intervals()
    _toys_seed(toys, seed)
    if ensemble not in ENSEMBLES:
        raise SearchError(f"--ensemble is required: one of {', '.join(ENSEMBLES)}")
    if construction not in ("fc", "cls"):
        raise SearchError("--construction must be fc or cls")
    if not 0.5 <= cl < 1.0:
        raise SearchError("--cl must lie in [0.5, 1)")
    if not 3 <= points <= MAX_GRID:
        raise SearchError(f"--points must lie in [3, {MAX_GRID}]")
    if (points + 1) * toys * (2 if construction == "cls" else 1) > MAX_TOY_FITS:
        raise SearchError(f"grid values x toys above {MAX_TOY_FITS}: partition the run")
    lo, hi = spec["g_range"]
    # min: the last value can round to just above hi, where the model has no likelihood
    grid = sorted(set([min(hi, lo + (hi - lo) * k / (points - 1)) for k in range(points)] + [0.0]))
    pos = _physical_region(ctx, spec)
    if ctx.fired.get("physical-region-positive") == "refuse":
        _yield_item(ctx, pos)
        return {"positivity": pos}
    model, reg, prob = _bind(spec, spec["points"][0], ensemble)
    glob = prob.fit(None, None)
    excl, nll = pos[0]["excluded_g"], prob.nll_fn(None)
    near, far = _left_out(spec, grid)
    if plug is None and spec["nuisances"]:        # an end on the bound to rounding that cannot be moved inside it
        near += [g for g in grid if g in (lo, hi) and g not in [*near, *far] and any(g in e for e in excl)
                 and prob.bound.usable(g, nll) == g and not math.isfinite(nll(prob.bound._at(g)))]
    pulled, left = _pulled_points(prob, glob, ensemble, plug, near, far) if glob.ok else ({}, {})
    _yield_item(ctx, pos, left, list(pulled))
    inside = [prob.bound.usable(g, nll) for g in grid if not any(a < g < c for a, c in excl)]
    if plug is None:
        # an excluded interval cut at an end of g_range: that end is not on the bound but beyond it (no finite -ln L at
        # the nominal nuisances, where toys are generated)
        inside = [g for g in inside if g not in (lo, hi) or not any(g in e for e in excl)
                  or math.isfinite(nll(prob.bound._at(g)))]
    else:
        _plug_in_ends(prob, nll, _generation_point(model, ensemble, plug), [g for g in inside if g in (lo, hi)
                                                                             and any(g in e for e in excl)])
    if pulled:
        inside = sorted({*inside, *pulled})
        # from here on: what the grid does not test
        excl = _untested(excl, grid, pulled, [g for g in (lo, hi) if g not in inside])
    ctx.check("fit-converged", glob.ok, evidence={"reasons": glob.reasons})
    _bound_item(ctx, [glob])
    ctx.check("two-branch-symmetry", not reg["symmetric"], evidence={"r": reg.get("r"), "partner": "g -> -g - r"})
    ctx.flip_flopping()
    out: dict = {"construction": construction, "cl": cl, "regime": reg, "positivity": pos,
                 "g_hat": glob.x[0] if glob.ok else None, "grid": {"values": len(inside), "excluded_by_positivity":
                                                                   len(grid) - len(inside)}}
    if pulled:
        out["grid"].update(tested_at_pulled_nuisances=len(pulled), untested_g=excl)
    if _on_bound(glob):
        out["g_hat_on_positivity_bound"] = True
    warned = _count_warning(spec["observed"])
    if pulled:
        warned.append(f"tested-beyond-nominal-bound: {len(pulled)} grid values where an expected count is negative "
                      "at the nominal nuisances are tested at pulled ones and can be accepted (excluded_at_nominal "
                      "in the rows)")
    if left:
        warned.append(_left_out_warning(left))
    if warned:
        out["warnings"] = warned
    if not glob.ok:
        return out
    sample: list = []
    _generation_point(model, ensemble, plug)          # validates --theta-gen
    out["generation"] = _generation_record(ensemble, plug)
    held: dict = {}
    if spec["nuisances"] and ensemble.startswith("conditional"):
        refused, bad = _refused_points(prob, glob, ensemble, [g for g in inside if g not in pulled])
        if bad:
            ctx.check("fit-converged", False, evidence={"error": (
                "no conditional toys can be generated at g = " + ", ".join(f"{g:.6g}" for g in bad) + ": the fit of "
                "the nuisances on the data does not converge there, neither in core/stats nor in this tool; another "
                "g_range or --points moves the grid values")})
            return out
        held = {**pulled, **refused}
        if refused:
            out["generation"]["conditional_fit_of_the_tool"] = (
                "at an allowed grid value whose row has a theta_gen the generator of core/stats does not reach the "
                "conditional best fit (on the moving positivity bound, or g next to the nominal bound): the toys are "
                "generated at the tool's own conditional best fit")
        if held:
            out["generation"]["tool_fit_g"] = sorted(held)
            prob.model = _HeldModel(model, held)
    if pulled:
        out["generation"]["excluded_at_nominal"] = (
            "a grid value where an expected count is negative at the nominal nuisances is tested with toys generated "
            "at the theta_gen of its row: " + ("the --theta-gen point" if ensemble == "plug-in" else
                                               "the conditional best fit of the nuisances on the data"))
    unresolved: list = []
    try:
        if construction == "fc":
            res = iv.neyman_grid(prob, "feldman-cousins", cl, inside, toys, seed, ensemble, plug=plug, sample=sample)
            rows = [{"g": r["mu"], "accepted": r["accepted"], "p": r["tests"]["two-sided"]["p"]} for r in res["rows"]]
            failed = res["failed_toys"]
        else:
            stat = _TwoSided()
            # both half-scans start at g = 0 (the background-only hypothesis, CLs about 1), so the first crossing
            # is interpolated from g = 0 outward
            pos_g = [g for g in inside if g >= 0.0]
            neg_g = [g for g in reversed(inside) if g <= 0.0]
            rp = iv.cls_scan(prob, stat, cl, pos_g, toys, seed, ensemble, plug=plug, sample=sample)
            rn = iv.cls_scan(prob, stat, cl, neg_g, toys, seed, ensemble, plug=plug)
            alpha = 1.0 - cl
            rows_d = {}
            for rr in rn["rows"] + rp["rows"]:
                if rr["mu"] == 0.0 and 0.0 in rows_d:
                    continue                       # g = 0 from the positive half-scan is kept
                row = {"g": rr["mu"], "cls": rr["cls"], "k_b": rr["k_b"],
                       "accepted": None if rr["cls"] is None else rr["cls"] >= alpha}
                if rr["cls"] is not None:
                    row["cls_mc_interval"] = _cls_interval(rr)
                    row["mc_straddles_alpha"] = row["cls_mc_interval"][0] < alpha < row["cls_mc_interval"][1]
                if rr["cls"] is None:
                    row["note"] = "unresolved: no background-only toy reached the observed t_g (CLb < 1 / toys)"
                    unresolved.append(rr["mu"])
                rows_d[rr["mu"]] = row
            rows = [rows_d[g] for g in sorted(rows_d)]
            failed = rp["failed_toys"] + rn["failed_toys"]
            limits = {"upper_g": rp["observed_upper_limit"], "lower_g": rn["observed_upper_limit"],
                      "expected_upper_g": rp["expected"], "expected_lower_g": rn["expected"]}
            reentry = {"upper_g": _reentry([rows_d[g] for g in pos_g]),
                       "lower_g": _reentry([rows_d[g] for g in neg_g])}
            bad = sorted(k for k, v in reentry.items() if v)
            ctx.check("cls-single-crossing", not bad, evidence={"limits": bad, "accepted_beyond_crossing":
                                                                {k: v for k, v in reentry.items() if v}})
            for k in bad:
                limits[k] = None
            if bad:
                limits["not_reported"] = bad
                limits["note"] = ("the observed CLs is accepted again beyond its first crossing of alpha on this side "
                                  "of g = 0: a single-crossing limit would misstate the allowed set; use "
                                  "allowed_branches")
            across = _across(limits, {"upper_g": pos_g, "lower_g": neg_g}, excl, unresolved)
            if across:
                limits["interpolated_across_untested_g"] = across
                out.setdefault("warnings", []).append(
                    "limit-across-untested-g: CLs crosses 1 - CL between two grid values with an interval of g between "
                    "them that is not tested, so the limit is not located by toys: " + "; ".join(
                        f"cls_limits {name} between {a:.6g} and {c:.6g}" for name, (a, c) in across.items()) +
                    ". Read allowed_branches")
            out["cls_limits"] = limits
            straddle = [r["g"] for r in rows if r.get("mc_straddles_alpha")]
            ctx.check("cls-mc-resolved", not straddle, evidence={"g": straddle})
            out["cls_statistic"] = ("t_g two-sided over both signs of g (the q-mu forms assume a non-negative POI); "
                                    "with the exact symmetry, g and -g - r are the same hypothesis")
    except iv.FitFailed as exc:
        ctx.check("fit-converged", False, evidence={"error": str(exc)})
        return out
    except ToyFailure:                              # cls_scan: a conditional fit on the data (toys count their own)
        ctx.check("fit-converged", False, evidence={"error": "a fit on the data at a grid value failed"})
        return out
    except iv.IntervalsError as exc:
        raise SearchError(str(exc)) from exc
    _ensemble_item(ctx, prob, ensemble, sample)
    for row in rows:
        point = pulled.get(row["g"], held.get(row["g"]))
        if row["g"] in pulled:
            row["excluded_at_nominal"] = True
        if point is not None:
            row["theta_gen"] = {n: v for n, v in zip(model.names, point) if n != "g"}
    br = _branches(rows, excl)
    edge = bool(br) and (br[0][0] == inside[0] or br[-1][1] == inside[-1])
    ctx.check("grid-edge", not edge, evidence={"branches": br})
    out.update({"rows": rows, "allowed_branches": br, "allowed_branches_outer": _outer(br, rows, excl, lo, hi),
                "empty": not br, "failed_toys": failed, "toys_per_grid_value": toys, "seed": seed,
                "ensemble": ensemble})
    coarse = _grid_warning(glob.x[0], rows, excl, out.get("cls_limits"))
    if coarse:
        out["warnings"] = [*out.get("warnings", []), *coarse]
    on_bound = sum(prob.log.boundary["toy"].values())
    if on_bound:
        out["toy_fits_on_positivity_bound"] = on_bound
    if reg["symmetric"]:
        out["symmetry"] = {"partner": "g -> -g - r", "r": reg["r"],
                           "note": "every allowed g has its partner -g - r in the allowed set (up to the grid)"}
    reasons = (["toy-fits-failed"] if failed else []) + (["cls-unresolved"] if unresolved else [])
    if unresolved:
        out["unresolved_g"] = unresolved
    if reasons:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = reasons
    return out


# ------------------------------------------------------------------------------------------------- CLI
def build_parser() -> argparse.ArgumentParser:
    from core.stats import applicability
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("bumphunter", "scan", "interference-test", "interference-interval"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True)
        p.add_argument("--toys", type=int, required=name != "interference-test")
        p.add_argument("--seed", type=int, required=name != "interference-test")
        applicability.add_argument(p)
        if name == "bumphunter":
            p.add_argument("--min-width", type=int, default=1)
            p.add_argument("--max-width", type=int)
            p.add_argument("--sides", default="excess")
        elif name == "scan":
            p.add_argument("--fit-levels", type=float, nargs="+", default=[1.0, 2.0])
        else:
            p.add_argument("--ensemble", required=name == "interference-interval")
            p.add_argument("--theta-gen", help="plug-in ensemble: JSON object {nuisance: value} the toys are made at")
            if name == "interference-test":
                p.add_argument("--asymptotic", action="store_true")
            else:
                p.add_argument("--construction", required=True)
                p.add_argument("--cl", type=float, default=0.95)
                p.add_argument("--points", type=int, default=41)
    return ap


def _read(path: str) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise SearchError(f"cannot read the input: {exc}") from exc
    except ValueError as exc:
        raise SearchError(f"the input is not JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise SearchError("the input must be a JSON object")
    return doc


def execute(args, ctx) -> dict:
    doc = _read(args.input)
    if args.cmd == "bumphunter":
        spec = load_spectrum(doc)
        if "bin_edges" in doc:
            spec["bin_edges"] = _edges(doc, len(spec["background"]))
        wmax = args.max_width if args.max_width is not None else max(1, len(spec["background"]) // 2)
        return bumphunter(spec, args.min_width, wmax, args.sides, args.toys, args.seed, ctx)
    if args.cmd == "scan":
        return scan(doc, load_spectrum(doc), args.toys, args.seed, list(args.fit_levels), ctx)
    plug = None
    if args.theta_gen is not None:
        try:
            plug = json.loads(args.theta_gen)
        except ValueError as exc:
            raise SearchError(f"--theta-gen is not JSON: {exc}") from exc
        if not isinstance(plug, dict):
            raise SearchError("--theta-gen must be a JSON object {nuisance: value}")
    if args.cmd == "interference-test":
        return interference_test(load_interference(doc, True), args.toys, args.seed, args.ensemble, args.asymptotic,
                                 ctx, plug)
    return interference_interval(load_interference(doc, False), args.construction, args.cl, args.points, args.toys,
                                 args.seed, args.ensemble, ctx, plug)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        import numpy  # noqa: F401
        import scipy  # noqa: F401
    except ImportError:
        print(json.dumps({"status": "incomplete", "error": "NumPy and SciPy are required"}))
        return 3
    from core.stats import applicability
    try:
        options = applicability.read_options(args.applicability, SearchError)
        ctx = applicability.Context(applicability.load(ENTRY, args.cmd), options, error=SearchError)
    except applicability.DeclarationMissing as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc)}))
        return 3
    except SearchError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    try:
        res = execute(args, ctx)
    except SearchError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    res = ctx.finish(res, res.pop("status", "ok"))
    out = {"tool": "resonance_search", "command": args.cmd, "label": LABEL, **res}
    print(json.dumps(_jsonable(out), indent=1, allow_nan=False))
    return {"ok": 0, "failed": 1, "refused": 1, "incomplete": 3}.get(out["status"], 1)


def _jsonable(x):
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_jsonable(v) for v in x]
    if hasattr(x, "item") and not isinstance(x, (str, bytes)):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


if __name__ == "__main__":
    sys.exit(main())
