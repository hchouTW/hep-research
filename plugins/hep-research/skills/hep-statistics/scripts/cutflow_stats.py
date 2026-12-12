#!/usr/bin/env python3
"""Efficiencies of cutflows read from cutflow/1 documents (hep-statistics SEL-2; other cutflow tools are separate scripts).
Needs NumPy and SciPy. Reads the document through contracts/cutflow.py (rules CF-01 to CF-15) and builds on
efficiency.py (the SEL-1 intervals); the reference is skills/hep-statistics/references/cutflow-statistics.md.

efficiency            for one sample: conditional efficiencies eps_k = W_k / W_parent and cumulative efficiencies
                      E_k = W_k / W_top (W the weighted yield, the count n for unit or constant weights), each with an
                      interval, and the full covariance of the cumulative efficiencies, of the conditional efficiencies
                      and of the yields. The covariance comes from the cross-step products C_ab = sum over the events
                      passing a and b of w_a w_b (Cov(W_a, W_b) = C_ab for Poisson-fluctuating events) by the delta
                      method; for unit or constant weights this is exactly Cov(E_j, E_k) = (E_jk - E_j E_k)/n_top
                      (E_k (1 - E_j)/n_top for nested steps). C_ab is derived for nested steps without a weight
                      change between them (sumw2 of the later one), zero across children declared partition or
                      disjoint, taken from weight_products, or computed from the event table; otherwise it is null
                      with a reason and the run is incomplete. Intervals: unit or constant weights Wilson (default) or
                      Jeffreys with the Brown-Cai-DasGupta boundary modification, Clopper-Pearson, or Wald (only on
                      request, with a warning), with a one-sided bound beside the interval when nothing or everything
                      passes; non-negative weights the same at the effective counts (eps n_eff, n_eff), or the normal
                      approximation for wald; signed weights or an efficiency above 1: the normal approximation, not
                      clipped to [0, 1] (warned); a weight change between the two steps keeps the effective counts
                      inside [0, 1] (warned: both undercover when few events fail, or when the population's
                      effective number of failures n_eff (1 - eps) is small, as with an upward scale factor; the
                      row's own n_eff (1 - eps) is no diagnostic: check with the bootstrap). A zero plug-in
                      variance (at eps = 0 or 1, or to rounding) is flagged (zero_variance; the effective counts then
                      fall back to Kish's n_eff; no interval for normal-approximation rows).
                      A conditional efficiency whose parent count (or, signed weights, parent sum) is 0 is null with
                      its reason ("undefined: n_parent=0").
                      When the probability that a reported conditional efficiency is undefined is not negligible
                      (more than 0.001 [Proposal]), conditioning on all of them being defined correlates them: routes to
                      efficiency-toys. Weighted samples with an effective sample size below 10 [Proposal] route to
                      efficiency-bootstrap. Binned cutflows: the same per bin (efficiencies of different bins are
                      independent: no event lies in two bins). A consistency block compares the quadrature sum of the
                      conditional relative errors along each path with the relative error of the cumulative efficiency
                      (they telescope: equal for unit weights). Never add the relative errors of cumulative yields or
                      cumulative efficiencies in quadrature: they are strongly correlated.
efficiency-toys       efficiency, with the covariance of the conditional efficiencies from parametric toys (multinomial
                      at the plug-in cell fractions, fixed n_top), conditional on every reported conditional efficiency
                      being defined; unit or constant weights; cells from children declared partition or disjoint, or
                      from the event table (otherwise the run is incomplete: toy-cells-unavailable).
efficiency-bootstrap  efficiency from an event-level Poisson(1) bootstrap of the event table (percentile intervals,
                      bootstrap covariances); weighted or signed samples; without an event table the run is incomplete.
variation             (SEL-5) whether a cut variation's shift of a result is statistical: Barlow's subset test
                      (hep-ex/0207026). For nested selections (the tighter cut selects a subset) the statistical error
                      of the difference is sigma_diff^2 = sigma_sub^2 - sigma_full^2, per part (data; and the
                      simulation-derived correction when it changes with the cut), never with an absolute value;
                      disjoint selections use sigma_1^2 + sigma_2^2; partial overlaps the correlation from the Poisson
                      bootstrap (UNC-2). A scan over three or more cut values adds one trend (slope) test by
                      generalized least squares with the covariance from the subset structure (Cov = variance of the
                      looser selection), instead of per-point corrections; several variations without a trend use
                      Bonferroni (warned: conservative). A shift is listed as systematic only when the decisive test is
                      significant (level 0.05 [Proposal]) or a physics reason is given; the reasons are in the ledger.
                      Preconditions: an efficient estimator, an independent complement, sigma_sub > sigma_full for
                      every nested pair and a known overlap correlation; when one fails the run routes to
                      variation-bootstrap. Input: a results document (--variations) or a cutflow/1 document (--cutflow
                      with --sample, --mc-sample, --nominal, --varied, --cut-value: efficiency-corrected yields
                      W_k / E_k, relations from the tree).
variation-bootstrap   variation from Poisson-bootstrap replicas paired by replica index: given in the results document
                      (UNC-2 weights) or computed from the cutflow event tables; without them the run is incomplete.

Every operation checks its declared applicability conditions (contracts/tool_contracts/cutflow_stats.json, through
core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives overrides.

Usage: cutflow_stats.py efficiency --cutflow FILE [--sample NAME --cl 0.6827 --method wilson|jeffreys|clopper-pearson|wald
                                   --no-boundary-modification --n-toys 20000 --n-boot 2000 --seed 1]
       cutflow_stats.py efficiency-toys --cutflow FILE [--sample NAME --cl --method --no-boundary-modification
                                        --n-toys 20000 --seed 1]
       cutflow_stats.py efficiency-bootstrap --cutflow FILE [--sample NAME --cl --n-boot 2000 --seed 1]
       cutflow_stats.py variation|variation-bootstrap --variations FILE
       cutflow_stats.py variation|variation-bootstrap --cutflow FILE --sample DATA --mc-sample MC --nominal STEP
                                  --varied STEP,... [--cut-value STEP=VALUE ... --n-boot 2000 --seed 1]
Exit codes: 0 ok; 1 refused or failed; 2 bad input (also a rejected cutflow/1 document or a published sample);
3 incomplete (missing counts, covariance inputs, event table or bootstrap replicas, or the applicability declaration
missing). Output JSON labelled [General method].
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
import csv
import gzip
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

try:  # --help works without them; main() refuses to run without them
    import numpy as np
    from scipy import stats
except ImportError:  # pragma: no cover
    np = stats = None  # type: ignore[assignment]

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/cutflow_stats.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.6827
METHODS = ("wilson", "jeffreys", "clopper-pearson", "wald")
UNWEIGHTED = ("unit", "constant")
MAX_TOYS = 1_000_000      # toy-count cap (partitioning; not overridable)
MAX_BOOT = 100_000        # bootstrap-replicate cap (partitioning; not overridable)
BATCH = 2000              # toys or replicates per vectorized batch (memory)


class CutflowStatsError(ValueError):
    """Malformed or out-of-range input (exit 2)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _plugin_root() -> str:
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)
    return root


def _efficiency():
    """The sibling efficiency.py (SEL-1 intervals), loaded from this folder."""
    mod = sys.modules.get("hep_statistics_efficiency")
    if mod is None:
        spec = importlib.util.spec_from_file_location("hep_statistics_efficiency", Path(__file__).with_name("efficiency.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["hep_statistics_efficiency"] = mod
        spec.loader.exec_module(mod)
    return mod


def _applicability():
    _plugin_root()
    from core.stats import applicability
    return applicability


def _cutflow_module():
    _plugin_root()
    from contracts import cutflow
    return cutflow


def _context(operation: str, options: dict):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), options, error=CutflowStatsError)


def _no_constant(name):
    raise CutflowStatsError(f"{name} is not allowed in the input")


# ------------------------------------------------------------------------------------------------ the sample model
class CellsUnavailable(CutflowStatsError):
    """The multinomial cells of the toys cannot be formed from the aggregates (the run is incomplete, not rejected)."""


class SampleModel:
    """One sample of a validated cutflow/1 document: its usable steps (counts entries), their nearest usable parents,
    the top step (denominator of the cumulative efficiencies) and the inputs of the cross-step products."""

    def __init__(self, view, sample: dict, base_dir: Path | None, bin_index: int | None = None):
        self.view, self.sample, self.base_dir, self.bin_index = view, sample, base_dir, bin_index
        self.name = sample["name"]
        self.weights = sample["weights"]
        self.unweighted = self.weights in UNWEIGHTED
        self.order = [s["name"] for s in view.steps]
        self.doc_parent = dict(view.parent)
        self.forms, self.counts = {}, {}
        for st in self.order:
            form, c = view.entry(sample, st)
            if form == "counts" and bin_index is not None:
                bins = c.get("bins")
                if not bins or bin_index >= len(bins):
                    form, c = "not-provided", None
                else:
                    c = view.entry({**sample, "yields": {st: bins[bin_index]}}, st)[1]
            if form == "counts" and c.get("n") is None and c.get("sumw") is None:
                form = "not-provided"
            self.forms[st] = form
            self.counts[st] = c if form == "counts" else None
        self.blocked = {}   # step -> reason why it has no usable value (masked, missing)
        for st in self.order:
            f = self.forms[st]
            if f == "masked":
                self.blocked[st] = "masked (blinded)"
            elif f not in ("counts", "not-applicable"):
                self.blocked[st] = f"missing: {f}"
        self.parent = {}    # usable step -> nearest ancestor that is not not-applicable (may be blocked or None)
        for st in self.order:
            p = self.doc_parent[st]
            while p is not None and self.forms[p] == "not-applicable":
                p = self.doc_parent[p]
            self.parent[st] = p
        self.usable = [st for st in self.order if self.forms[st] == "counts"]
        tops = [st for st in self.usable if self.parent[st] is None]
        if not tops:
            raise CutflowStatsError(f"sample {self.name!r} has no step with counts at the top of its tree")
        if len(tops) > 1:
            raise CutflowStatsError(f"sample {self.name!r} has several top steps {tops} (the root is not-applicable and "
                                    "more than one step below it has counts): no common denominator")
        self.top = tops[0]
        for st in self.usable:   # every usable step must hang below the top through counts or blocked steps
            node = st
            while self.parent[node] is not None:
                node = self.parent[node]
            if node != self.top:
                raise CutflowStatsError(f"step {st!r} of sample {self.name!r} is not below the top step {self.top!r}")
        self.events = None
        if sample.get("events") and base_dir is not None:
            self.events = read_events(view, sample, base_dir, self.forms, bin_index)

    # -- totals
    def n(self, st):
        return self.counts[st].get("n")

    def w(self, st) -> float | None:
        v = self.counts[st].get("sumw")
        return None if v is None else float(v)

    def s(self, st) -> float | None:
        v = self.counts[st].get("sumw2")
        return None if v is None else float(v)

    # -- tree helpers
    def path(self, st) -> list:
        """Document steps from the root to st."""
        out = []
        while st is not None:
            out.append(st)
            st = self.doc_parent[st]
        return out[::-1]

    def is_ancestor(self, a, b) -> bool:
        return a in self.path(b)

    def change_between(self, a, b) -> bool:
        """A declared weight change on a counts step below a, down to and including b (a an ancestor of b)."""
        p = self.path(b)
        if a not in p:
            return False
        return any(self.forms[x] == "counts" and "weight_change" in self.sample["yields"][x] for x in p[p.index(a) + 1:])

    def product(self, a, b) -> tuple:
        """(C_ab, how) or (None, reason): C_ab = sum over events passing a and b of w_a w_b."""
        if self.events is not None:
            return self.events.product(a, b), "event table"
        if a == b:
            v = self.s(a)
            return (v, "sumw2") if v is not None else (None, f"sumw2 of {a!r} missing")
        if self.is_ancestor(b, a):
            a, b = b, a
        if self.is_ancestor(a, b):
            if not self.change_between(a, b):
                v = self.s(b)
                return (v, f"nested: sumw2 of {b!r}") if v is not None else (None, f"sumw2 of {b!r} missing")
            if self.bin_index is None:
                for wp in self.sample.get("weight_products", []):
                    if wp["ancestor"] == a and wp["descendant"] == b:
                        return float(wp["value"]), "weight_products"
            return None, (f"a weight change lies between {a!r} and {b!r}: C_ab needs weight_products "
                          f"{'(totals only) ' if self.bin_index is not None else ''}or the event table")
        pa, pb = self.path(a), self.path(b)
        lca = [x for x, y in zip(pa, pb) if x == y][-1]
        decl = self.view.step(lca).get("children")
        if decl in ("partition", "disjoint"):
            return 0.0, f"disjoint: children of {lca!r} declared {decl}"
        return None, f"{a!r} and {b!r} may overlap (children of {lca!r} not declared disjoint): C_ab needs the event table"


def read_events(view, sample: dict, base_dir: Path, forms: dict, bin_index=None):
    """The event table of a validated sample: survival and weight per step for every event (row) of the root."""
    ev = sample["events"]
    raw = (base_dir / ev["path"]).read_bytes()
    text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    flags, sw = ev["flag_columns"], ev.get("step_weight_columns", {})
    predicate = ev["flag_semantics"] == "predicate"
    wcol = ev.get("weight_column")
    surv, wt = {}, {}
    for st in view.steps:
        name, par = st["name"], st["parent"]
        if par is None:
            surv[name] = np.ones(len(rows), dtype=bool)
            wt[name] = (np.array([float(r[wcol]) for r in rows]) if wcol else np.ones(len(rows)))
            continue
        if name in flags:
            v = np.array([(r.get(flags[name]) or "").strip() == "1" for r in rows], dtype=bool)
        else:
            v = np.ones(len(rows), dtype=bool)   # a not-applicable step is transparent
        surv[name] = (surv[par] & v) if predicate else v
        wt[name] = np.array([float(r[sw[name]]) for r in rows]) if name in sw else wt[par]
    keep = np.ones(len(rows), dtype=bool)
    if bin_index is not None:
        edges = view.document["binning"]["edges"]
        x = np.array([float(r[ev["bin_column"]]) for r in rows])
        keep = (x >= edges[bin_index]) & (x < edges[bin_index + 1])
    return EventTable({k: v[keep] for k, v in surv.items()}, {k: v[keep] for k, v in wt.items()})


class EventTable:
    def __init__(self, surv: dict, wt: dict):
        self.surv, self.wt = surv, wt

    def column(self, st) -> "np.ndarray":
        """w_i at step st for the events passing st, 0 elsewhere."""
        return np.where(self.surv[st], self.wt[st], 0.0)

    def product(self, a, b) -> float:
        return float(np.sum(self.column(a) * self.column(b)))


# ------------------------------------------------------------------------------------------------ delta method
def _ratio_cov(m: SampleModel, num1, den1, num2, den2, prod) -> tuple:
    """Cov(W_num1/W_den1, W_num2/W_den2) by the delta method from the products C (prod(a, b) -> (value, how));
    (value, None) or (None, reason)."""
    terms = [(num1, 1.0 / m.w(den1)), (den1, -m.w(num1) / m.w(den1) ** 2)]
    terms2 = [(num2, 1.0 / m.w(den2)), (den2, -m.w(num2) / m.w(den2) ** 2)]
    total = 0.0
    for a, ga in terms:
        for b, gb in terms2:
            c, how = prod(a, b)
            if c is None:
                return None, how
            total += ga * gb * c
    return total, None


def _interval(m: SampleModel, k_step, d_step, est, var, cl, method, modified) -> dict:
    eff = _efficiency()
    out = {}
    if m.unweighted:
        k, n = m.n(k_step), m.n(d_step)
        lo, hi = eff.interval_of(method, k, n, cl, modified)
        out["interval"] = [lo, hi]
        out["interval_method"] = method + (" (Brown-Cai-DasGupta boundary modification)"
                                           if modified and method in ("wilson", "jeffreys") else "")
        bound = eff.one_sided(k, n, cl)
        if bound is not None:
            out["one_sided"] = bound
        return out
    z = float(stats.norm.ppf(0.5 + cl / 2))
    # an efficiency outside [0, 1] (a weight change that raises the weight) is not a binomial fraction: the
    # effective-count intervals do not apply and the normal approximation is used (warned: it undercovers when few
    # events fail). Inside [0, 1] a weight change between the steps keeps the effective-count interval (variance
    # matched; warned as an approximation): the normal interval there covers worse near the boundary (review r2 B3).
    not_binomial = not (0.0 <= est <= 1.0)
    if m.weights != "signed":
        if not_binomial:
            out["interval_not_binomial"] = True
        elif m.change_between(d_step, k_step):
            out["weight_change_between"] = True
    if m.weights == "signed" or method == "wald" or var is None or not_binomial:
        if var is None:
            out["interval"] = None
            out["interval_method"] = "not available: the variance needs a missing C_ab"
            return out
        sd = math.sqrt(max(var, 0.0))
        out["interval"] = [est - z * sd, est + z * sd]
        out["interval_method"] = "normal approximation est +- z sigma (delta method), not clipped to [0, 1]"
        return out
    n_eff = _n_eff(m, d_step, est, var)
    out["n_eff"] = n_eff
    a = 1 - cl
    if method == "jeffreys":
        k_eff = est * n_eff
        lo = 0.0 if est <= 0 else float(stats.beta.ppf(a / 2, k_eff + 0.5, n_eff - k_eff + 0.5))
        hi = 1.0 if est >= 1 else float(stats.beta.ppf(1 - a / 2, k_eff + 0.5, n_eff - k_eff + 0.5))
        out["interval_method"] = "Jeffreys at the effective counts (eps n_eff, n_eff)"
    elif method == "clopper-pearson":
        k_eff = est * n_eff
        lo = 0.0 if est <= 0 else float(stats.beta.ppf(a / 2, k_eff, n_eff - k_eff + 1))
        hi = 1.0 if est >= 1 else float(stats.beta.ppf(1 - a / 2, k_eff + 1, n_eff - k_eff))
        out["interval_method"] = "Clopper-Pearson (Beta quantiles) at the effective counts (eps n_eff, n_eff)"
    else:
        lo, hi = eff.wilson_score(est, n_eff, cl)
        out["interval_method"] = "Wilson score at the effective counts (eps n_eff, n_eff)"
    out["interval"] = [lo, hi]
    return out


def _n_eff(m: SampleModel, d_step, est, var) -> float:
    """Variance-matching eps (1 - eps)/Var, or Kish W^2/sumw2 of the denominator when eps is 0 or 1 or the variance
    is zero to rounding (the ZERO_VARIANCE_RTOL of the zero_variance flag; review r3 C10)."""
    if 0 < est < 1 and var is not None and var > (ZERO_VARIANCE_RTOL * max(1.0, abs(est))) ** 2:
        return est * (1 - est) / var
    s = m.s(d_step)
    return (m.w(d_step) ** 2 / s) if s else float("inf")


def _matrix(m, steps, cov_fn) -> dict:
    mat, reasons = [[None] * len(steps) for _ in steps], {}
    for i, a in enumerate(steps):
        for j in range(i, len(steps)):
            v, why = cov_fn(a, steps[j])
            mat[i][j] = mat[j][i] = v
            if v is None:
                reasons[f"{a}|{steps[j]}"] = why
    out = {"steps": list(steps), "matrix": mat}
    if reasons:
        out["null_reasons"] = reasons
    return out


def efficiency_table(m: SampleModel, cl: float = DEFAULT_CL, method: str = "wilson", modified: bool = True) -> dict:
    """Conditional and cumulative efficiencies of one sample (or one bin of it) with intervals and covariances."""
    prod = m.product
    top = m.top
    cond, cum, missing = [], [], []
    defined = []   # steps with a defined conditional efficiency
    for st in m.order:
        if st == top or m.forms[st] == "not-applicable" or not m.is_ancestor(top, st):
            continue
        p = m.parent[st]
        row = {"step": st, "parent": p}
        if st in m.blocked:
            row.update(estimate=None, reason=m.blocked[st])
            cond.append(row)
            cum.append({"step": st, "estimate": None, "reason": m.blocked[st]})
            if m.blocked[st].startswith("missing"):
                missing.append(st)
            continue
        row.update(n=m.n(st), sumw=m.w(st))
        if p in m.blocked:
            row.update(estimate=None, reason=f"parent {p!r} {m.blocked[p]}")
        elif m.w(p) is None or m.w(st) is None:
            row.update(estimate=None, reason="sumw missing")
        elif m.n(p) == 0 or (m.n(p) is None and m.w(p) == 0):
            row.update(estimate=None, reason="undefined: n_parent=0")
        elif m.w(p) == 0:
            row.update(estimate=None, reason="undefined: sumw_parent=0" + (" (signed weights cancel)"
                                                                           if m.weights == "signed" else ""))
        else:
            est = m.w(st) / m.w(p)
            var, why = _ratio_cov(m, st, p, st, p, prod)
            row.update(n_parent=m.n(p), estimate=est, sigma=None if var is None else math.sqrt(max(var, 0.0)))
            if why:
                row["sigma_null_reason"] = why
            row.update(_interval(m, st, p, est, var, cl, method, modified))
            defined.append(st)
        cond.append(row)
        crow = {"step": st, "n": m.n(st), "sumw": m.w(st)}
        if not m.w(top):
            crow.update(estimate=None, reason="undefined: the top step is empty")
        else:
            est = m.w(st) / m.w(top)
            var, why = _ratio_cov(m, st, top, st, top, prod)
            crow.update(estimate=est, sigma=None if var is None else math.sqrt(max(var, 0.0)))
            if why:
                crow["sigma_null_reason"] = why
            crow.update(_interval(m, st, top, est, var, cl, method, modified))
        cum.append(crow)
    cum_steps = [r["step"] for r in cum if r.get("estimate") is not None]
    cum_cov = _matrix(m, cum_steps, lambda a, b: _ratio_cov(m, a, top, b, top, prod))
    cond_cov = _matrix(m, defined, lambda a, b: _ratio_cov(m, a, m.parent[a], b, m.parent[b], prod))
    cond_cov["method"] = ("delta method (first order): conditional efficiencies along one path are uncorrelated "
                          "martingale differences when no step is likely to be empty")
    out = {"top": top, "n_top": m.n(top), "sumw_top": m.w(top), "conditional": cond, "cumulative": cum,
           "cumulative_covariance": cum_cov, "conditional_covariance": cond_cov,
           "yield_covariance": yield_covariance(m), "consistency": consistency(m, cond, cum)}
    out["covariance_method"] = ("multinomial: exact for the cumulative efficiencies of unit or constant weights"
                                if m.unweighted else
                                "delta method with Poisson-fluctuating events: Cov(W_a, W_b) = C_ab, Cov(E_j, E_k) = "
                                "[C_jk - E_k C_0j - E_j C_0k + E_j E_k C_00]/W_0^2")
    out["covariance_inputs"] = "event table" if m.events is not None else "aggregates"
    zero = [r for r in cond + cum if r.get("estimate") is not None and r.get("sigma") is not None
            and r["sigma"] <= ZERO_VARIANCE_RTOL * max(1.0, abs(r["estimate"]))]
    if zero:
        normal = [r["step"] for r in zero if str(r.get("interval_method", "")).startswith("normal")]
        out["zero_variance"] = {"steps": list(dict.fromkeys(r["step"] for r in zero)), "note": ZERO_VARIANCE_NOTE}
        if normal:
            out["zero_variance"].update(no_interval_steps=list(dict.fromkeys(normal)), no_interval_note=NO_INTERVAL_NOTE)
    out["missing_steps"] = missing
    out["covariance_complete"] = not any("null_reasons" in x for x in (cum_cov, cond_cov)) and all(
        r.get("sigma_null_reason") is None for r in cond + cum)
    return out


ZERO_VARIANCE_RTOL = 1e-7   # sigma below this fraction of max(1, |eps|): zero up to rounding (weighted sums cancel)
ZERO_VARIANCE_NOTE = ("plug-in variance 0 at the boundary (nothing or everything passes): the covariance entry is not an "
                      "uncertainty; use the binomial interval or the one-sided bound of that efficiency")
NO_INTERVAL_NOTE = ("these rows have a normal-approximation interval (signed weights, wald, or an efficiency above 1): at "
                    "zero variance it has zero width and no one-sided bound exists, so no interval is available from "
                    "the aggregates; use efficiency-bootstrap with the event table")


def yield_covariance(m: SampleModel) -> dict:
    steps = [st for st in m.usable]
    model = m.sample.get("initial_count")
    if model not in ("poisson", "fixed"):
        return {"steps": steps, "matrix": None, "reason": "initial_count not declared: the yield covariance depends on "
                                                          "whether the top count is Poisson or fixed"}
    n0 = m.n(m.top)

    def cov(a, b):
        c, why = m.product(a, b)
        if c is None:
            return None, why
        if model == "fixed":
            if not n0:
                return None, "fixed top count of 0"
            return c - m.w(a) * m.w(b) / n0, None
        return c, None
    out = _matrix(m, steps, cov)
    out["model"] = ("Poisson top count: Cov(W_a, W_b) = C_ab" if model == "poisson" else
                    "fixed top count n_top: Cov(W_a, W_b) = C_ab - W_a W_b / n_top")
    return out


def consistency(m: SampleModel, cond: list, cum: list) -> list:
    """Quadrature sum of the conditional relative errors along the path from the top against the relative error of
    the cumulative efficiency: Var(eps_k)/eps_k^2 = 1/n_k - 1/n_parent telescopes to 1/n_K - 1/n_top (unit weights)."""
    by_cond = {r["step"]: r for r in cond}
    out = []
    for r in cum:
        st = r["step"]
        if r.get("estimate") in (None, 0) or r.get("sigma") is None:
            continue
        node, acc, ok = st, 0.0, True
        while node != m.top:
            c = by_cond.get(node)
            if c is None or c.get("estimate") in (None, 0) or c.get("sigma") is None:
                ok = False
                break
            acc += (c["sigma"] / c["estimate"]) ** 2
            node = m.parent[node]
        if not ok:
            continue
        q, f = math.sqrt(acc), r["sigma"] / abs(r["estimate"])
        out.append({"step": st, "quadrature_of_conditional": q, "cumulative_relative_error": f,
                    "relative_difference": (q - f) / f if f else None})
    return out


# ------------------------------------------------------------------------------------------------ toys and bootstrap
def _cells(m: SampleModel) -> tuple:
    """(counts per cell, incidence matrix cells x steps) of an unweighted sample: from the event table (one cell per
    survival pattern) or from a tree whose multi-child splits are declared partition or disjoint."""
    steps = list(m.usable)
    if m.events is not None:
        top_rows = m.events.surv[m.top]
        pats = np.stack([m.events.surv[st][top_rows] for st in steps], axis=1)
        uniq, counts = np.unique(pats, axis=0, return_counts=True)
        return counts.astype(np.int64), uniq.astype(np.int64), steps, "event table"
    if m.blocked:
        raise CellsUnavailable("toys need every step's count: masked or missing steps "
                               f"{sorted(m.blocked)} (give the event table)")
    kids = {st: [c for c in steps if m.parent[c] == st] for st in steps}
    for st, ch in kids.items():
        for i, x in enumerate(ch):   # disjointness is declared at the lowest common ancestor, as in product()
            for y in ch[i + 1:]:
                c, why = m.product(x, y)
                if c != 0.0:
                    raise CellsUnavailable(f"{why}: the toys need the event table")
    counts, inc = [], []
    for st in steps:
        c = m.n(st) - sum(m.n(x) for x in kids[st])
        if c < 0:
            raise CellsUnavailable(f"the children of {st!r} hold more events than {st!r}: no multinomial cells")
        counts.append(c)
        inc.append([1 if m.is_ancestor(x, st) else 0 for x in steps])
    return np.array(counts, dtype=np.int64), np.array(inc, dtype=np.int64), steps, "declared disjoint children"


def conditional_toys(m: SampleModel, report_steps: list, n_toys: int, seed: int, probs=None) -> dict:
    """Covariance of the conditional efficiencies of report_steps over multinomial toys at the plug-in cell fractions
    (or probs), fixed n_top, conditional on every one of them being defined (parent count > 0)."""
    counts, inc, steps, how = _cells(m)
    n0 = int(m.n(m.top))
    p = (counts / counts.sum()) if probs is None else np.asarray(probs, dtype=float)
    idx = {st: j for j, st in enumerate(steps)}
    num = [idx[st] for st in report_steps]
    den = [idx[m.parent[st]] for st in report_steps]
    rng = np.random.default_rng(seed)
    acc = 0
    s1 = np.zeros(len(report_steps))
    s2 = np.zeros((len(report_steps), len(report_steps)))
    for start in range(0, n_toys, BATCH):
        draws = rng.multinomial(n0, p, size=min(BATCH, n_toys - start))
        ns = draws @ inc
        d = ns[:, den]
        ok = np.all(d > 0, axis=1)
        e = ns[ok][:, num] / d[ok]
        acc += int(ok.sum())
        s1 += e.sum(axis=0)
        s2 += e.T @ e
    out = {"toys": n_toys, "accepted": acc, "cells_from": how, "seed": seed, "steps": list(report_steps)}
    if acc < 2:
        out.update(matrix=None, correlation=None, reason="fewer than 2 toys with every efficiency defined")
        return out
    mean = s1 / acc
    cov = (s2 - acc * np.outer(mean, mean)) / (acc - 1)
    sd = np.sqrt(np.clip(np.diag(cov), 0, None))
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = cov / np.outer(sd, sd)
    out.update(matrix=cov.tolist(), correlation=[[None if not math.isfinite(x) else max(-1.0, min(1.0, float(x)))
                                                  for x in row] for row in corr])
    return out


def prob_undefined(m: SampleModel, report_steps: list) -> float:
    """Union bound on the probability that a reported conditional efficiency is undefined: sum over their distinct
    parents of P(n_parent = 0) = (1 - n_parent/n_top)^n_top (nested binomial at the plug-in values, fixed n_top)."""
    n0 = m.n(m.top)
    if not n0:
        return 0.0   # every conditional efficiency below an empty top is undefined, deterministically
    total = 0.0
    for p in dict.fromkeys(m.parent[st] for st in report_steps):
        if p == m.top:
            continue
        total += (1.0 - m.n(p) / n0) ** n0
    return min(total, 1.0)


def bootstrap_table(m: SampleModel, cl: float, n_boot: int, seed: int) -> dict:
    """Event-level Poisson(1) bootstrap of the conditional and cumulative efficiencies."""
    from core.stats import resample
    steps = [st for st in m.usable]
    cols = np.stack([m.events.column(st) for st in steps], axis=1)
    idx = {st: j for j, st in enumerate(steps)}
    top = idx[m.top]
    cond_steps = [st for st in steps if st != m.top and m.parent[st] in idx]
    cum_steps = [st for st in steps if st != m.top]
    rng = np.random.default_rng(seed)
    reps_c, reps_e = [], []
    bad = 0
    for start in range(0, n_boot, BATCH // 10 or 1):
        k = min(BATCH // 10 or 1, n_boot - start)
        mult = rng.poisson(1.0, size=(k, cols.shape[0]))
        wsum = mult @ cols
        den_c = wsum[:, [idx[m.parent[st]] for st in cond_steps]] if cond_steps else np.zeros((k, 0))
        den_e = wsum[:, [top]]
        ok = np.all(den_c > 0, axis=1) & (den_e[:, 0] > 0)
        bad += int(np.count_nonzero(~ok))
        if cond_steps:
            reps_c.append(wsum[ok][:, [idx[st] for st in cond_steps]] / den_c[ok])
        reps_e.append(wsum[ok][:, [idx[st] for st in cum_steps]] / den_e[ok])
    used = sum(r.shape[0] for r in reps_e)
    if used < max(2, n_boot // 2):
        raise CutflowStatsError("most bootstrap replicates have a non-positive denominator: the efficiencies are not "
                                "defined")
    rc = np.concatenate(reps_c) if reps_c else np.zeros((used, 0))
    re = np.concatenate(reps_e)

    def rows(sts, reps, den_of):
        out = []
        for j, st in enumerate(sts):
            d = den_of(st)
            est = m.w(st) / m.w(d) if m.w(d) else None
            vals = sorted(reps[:, j].tolist())
            lo, hi = resample.percentile_interval(vals, cl)
            out.append({"step": st, "denominator": d, "estimate": est, "sigma": float(np.std(reps[:, j], ddof=1)),
                        "interval": [lo, hi], "interval_method": "Poisson-bootstrap percentile (not clipped)"})
        return out
    cond = rows(cond_steps, rc, lambda st: m.parent[st])
    cum = rows(cum_steps, re, lambda st: m.top)
    return {"top": m.top, "conditional": cond, "cumulative": cum,
            "cumulative_covariance": {"steps": cum_steps, "matrix": np.cov(re, rowvar=False, ddof=1).reshape(
                len(cum_steps), len(cum_steps)).tolist()},
            "conditional_covariance": {"steps": cond_steps, "matrix": (np.cov(rc, rowvar=False, ddof=1).reshape(
                len(cond_steps), len(cond_steps)).tolist() if len(cond_steps) else [])},
            "bootstrap": {"replicates": n_boot, "used": used, "nonpositive_denominator": bad,
                          "nonpositive_fraction": bad / n_boot, "seed": seed},
            "covariance_method": "event-level Poisson(1) bootstrap of the event table"}


# ------------------------------------------------------------------------------------------------ input
def load(path: str, sample_name: str | None):
    """(report, view, sample, base_dir) of a cutflow/1 file; rejected documents raise with the validator report."""
    p = Path(path)
    try:
        document = json.loads(p.read_text(encoding="utf-8"), parse_constant=_no_constant)
    except OSError as exc:
        raise CutflowStatsError(f"cannot read {path}: {exc}") from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise CutflowStatsError(f"{path} is not a JSON document: {exc}") from None
    report, view = _cutflow_module().read_cutflow(document, p.resolve().parent)
    if view is None:
        err = CutflowStatsError("the cutflow/1 document is rejected by contracts/cutflow.py")
        err.report = report
        raise err
    eligible = [s for s in view.samples if s["kind"] in ("data", "mc")]
    if sample_name is None:
        if len(eligible) != 1:
            raise CutflowStatsError(f"name one sample with --sample: {[s['name'] for s in eligible]}")
        sample = eligible[0]
    else:
        match = [s for s in view.samples if s["name"] == sample_name]
        if not match:
            raise CutflowStatsError(f"no sample {sample_name!r}; samples: {[s['name'] for s in view.samples]}")
        sample = match[0]
        if sample["kind"] == "published":
            raise CutflowStatsError(f"sample {sample_name!r} is published (no counting model): cutflow comparison "
                                    "is a later subcommand (SEL-6)")
    return report, view, sample, p.resolve().parent


def _validator(report: dict) -> dict:
    out = {"status": report["status"], "cutflow_id": report.get("cutflow_id")}
    shown = [f for f in report.get("findings", []) if f.get("severity") != "info"]
    if shown:
        out["findings"] = shown
    return out


def _base(a, report, sample, operation) -> dict:
    return {"label": LABEL, "operation": operation, "cutflow_id": report.get("cutflow_id"), "sample": sample["name"],
            "sample_kind": sample["kind"], "weights": sample["weights"], "status_label": sample.get("status_label"),
            "cl": a.cl, "validator": _validator(report)}


def _status_from(out: dict, report: dict, tables: list) -> tuple:
    reasons = []
    if report["status"] == "incomplete":
        reasons.append("cutflow-incomplete")
    if any(t.get("missing_steps") for t in tables):
        reasons.append("counts-missing")
    if any(not t.get("covariance_complete", True) for t in tables):
        reasons.append("covariance-inputs-insufficient")
    return ("incomplete" if reasons else "ok"), reasons


def _check(a):
    if getattr(a, "cl", None) is not None and not (0 < a.cl < 1):
        raise CutflowStatsError(f"--cl must lie in (0, 1), got {a.cl}")
    if getattr(a, "n_toys", None) is not None and not 100 <= a.n_toys <= MAX_TOYS:
        raise CutflowStatsError(f"--n-toys must lie in [100, {MAX_TOYS}] (larger studies: partition them)")
    if getattr(a, "n_boot", None) is not None and not 100 <= a.n_boot <= MAX_BOOT:
        raise CutflowStatsError(f"--n-boot must lie in [100, {MAX_BOOT}] (larger: partition them)")


def _merge(first, second: dict) -> dict:
    """A routed run: the origin's ledger (with its method-switched item) followed by the target's."""
    out = second
    out["assumption_ledger"] = first.ledger() + out.get("assumption_ledger", [])
    if first.warnings:
        out["warnings"] = first.warnings + [w for w in out.get("warnings", []) if w not in first.warnings]
    out["status"] = first.status(out.get("status", "ok"))
    return out


def _finish(ctx, out, own_status, reasons):
    if reasons:
        out["incomplete_reasons"] = list(reasons)
    res = ctx.finish(out, base=own_status)
    return res


def _covariance_conditions(ctx, out, tables, toy_cells: str | None = None):
    """covariance-inputs-complete (the incomplete covariance is named in the ledger, not only in the status) and the
    note on zero plug-in variances at the boundary."""
    nulls = sorted({k for t in tables for c in ("cumulative_covariance", "conditional_covariance")
                    for k in (t.get(c) or {}).get("null_reasons", {})} |
                   {r["step"] for t in tables for r in t["conditional"] + t["cumulative"] if r.get("sigma_null_reason")})
    missing = sorted({st for t in tables for st in t.get("missing_steps", [])})
    evidence = {"null_entries": nulls, "missing_steps": missing}
    if toy_cells:   # the conditional toys could not run: the covariance they give is missing (review r2 C8)
        evidence["toy_cells_unavailable"] = toy_cells
    ctx.check("covariance-inputs-complete", not (nulls or missing or toy_cells), evidence=evidence)
    zero = sorted({st for t in tables for st in (t.get("zero_variance") or {}).get("steps", [])})
    if zero:
        out.setdefault("warnings", []).append(f"zero plug-in variance for {zero}: {ZERO_VARIANCE_NOTE}")
    none = sorted({st for t in tables for st in (t.get("zero_variance") or {}).get("no_interval_steps", [])})
    if none:
        out.setdefault("warnings", []).append(f"no interval at zero variance for {none}: {NO_INTERVAL_NOTE}")


def _interval_conditions(ctx, a, m):
    ctx.check("wald-requested", a.method == "wald")
    if m.unweighted:
        ctx.check("boundary-modification", not (a.no_boundary_modification and a.method in ("wilson", "jeffreys")))


# ------------------------------------------------------------------------------------------------ operations
def run_efficiency(a, opts, loaded=None):
    ctx = _context("efficiency", opts)
    report, view, sample, base = loaded or load(a.cutflow, a.sample)
    m = SampleModel(view, sample, base)
    _interval_conditions(ctx, a, m)
    table = efficiency_table(m, a.cl, a.method, not a.no_boundary_modification)
    defined = table["conditional_covariance"]["steps"]
    if m.unweighted:
        pu = prob_undefined(m, defined)
        ctx.check("steps-defined-probable", pu)
        if ctx.fired.get("steps-defined-probable") == "route":
            return _merge(ctx, run_toys(a, opts, (report, view, sample, base)))
    else:
        effs = [r for r in table["conditional"] + table["cumulative"] if r.get("estimate") is not None]
        n_effs = [r["n_eff"] if "n_eff" in r else _n_eff(m, r.get("parent") or table["top"], r["estimate"],
                                                         None if r.get("sigma") is None else r["sigma"] ** 2)
                  for r in effs]
        low = min(n_effs) if n_effs else None
        ctx.check("effective-sample-size", low)
        if ctx.fired.get("effective-sample-size") == "route":
            return _merge(ctx, run_bootstrap(a, opts, (report, view, sample, base)))
        ctx.check("signed-weight-intervals", sample["weights"] != "signed")
    out = _base(a, report, sample, "efficiency")
    tables = [table]
    out.update(method=a.method, boundary_modification=(not a.no_boundary_modification) if m.unweighted else None,
               **table)
    if view.document.get("binning"):
        nb = len(view.document["binning"]["edges"]) - 1
        bins = []
        for j in range(nb):
            try:
                bm = SampleModel(view, sample, base, j)
                bt = efficiency_table(bm, a.cl, a.method, not a.no_boundary_modification)
                bt.pop("yield_covariance", None)
                bins.append({"bin": j, "edges": view.document["binning"]["edges"][j:j + 2], **bt})
                tables.append(bt)
            except CutflowStatsError as exc:
                bins.append({"bin": j, "estimate": None, "reason": str(exc)})
        out["bins"] = bins
        out["bin_correlation"] = ("efficiencies of different bins are independent (no event lies in two bins); the "
                                  "per-bin yields are independent only for a Poisson top count, multinomial for a fixed "
                                  "one")
    if not m.unweighted:
        rows = [r for t in tables for r in t["conditional"] + t["cumulative"]]
        above = sorted({r["step"] for r in rows if r.get("interval_not_binomial") and r.get("interval") is not None})
        changed = sorted({r["step"] for r in rows if r.get("weight_change_between") and r.get("interval") is not None})
        ctx.check("effective-count-interval", not (above or changed),
                  evidence={"above_one_normal_interval": above, "weight_change_effective_count": changed})
    _covariance_conditions(ctx, out, tables)
    status, reasons = _status_from(out, report, tables)
    return _finish(ctx, out, status, reasons)


def run_toys(a, opts, loaded=None):
    ctx = _context("efficiency-toys", opts)
    report, view, sample, base = loaded or load(a.cutflow, a.sample)
    m = SampleModel(view, sample, base)
    if not m.unweighted:
        raise CutflowStatsError("efficiency-toys is for unit or constant weights; weighted samples: efficiency-bootstrap")
    table = efficiency_table(m, a.cl, a.method, not a.no_boundary_modification)
    _interval_conditions(ctx, a, m)
    defined = table["conditional_covariance"]["steps"]
    ctx.check("toy-count", a.n_toys)
    try:
        toys = conditional_toys(m, defined, a.n_toys, a.seed)
    except CellsUnavailable as exc:   # small counts and no event table: incomplete, never a silent delta method
        out = _base(a, report, sample, "efficiency-toys")
        table["conditional_covariance"]["method"] = ("delta method only (first order): not valid when a step is likely "
                                                     "to be empty; the conditional toys could not run")
        out.update(method=a.method, boundary_modification=not a.no_boundary_modification, **table,
                   error=f"the conditional toys need the multinomial cells: {exc}")
        _covariance_conditions(ctx, out, [table], toy_cells=str(exc))
        status, reasons = _status_from(out, report, [table])
        return _finish(ctx, out, "incomplete", list(dict.fromkeys(reasons + ["toy-cells-unavailable"])))
    ctx.check("accepted-toys", toys["accepted"])
    table["conditional_covariance"] = {
        **toys, "method": "parametric toys: multinomial at the plug-in cell fractions with n_top fixed, conditional on "
                          "every reported conditional efficiency being defined (ensemble plug-in)",
        "delta_method": table["conditional_covariance"]["matrix"]}
    out = _base(a, report, sample, "efficiency-toys")
    out.update(method=a.method, boundary_modification=not a.no_boundary_modification, **table)
    _covariance_conditions(ctx, out, [table])
    status, reasons = _status_from(out, report, [table])
    return _finish(ctx, out, status, reasons)


def run_bootstrap(a, opts, loaded=None):
    ctx = _context("efficiency-bootstrap", opts)
    report, view, sample, base = loaded or load(a.cutflow, a.sample)
    m = SampleModel(view, sample, base)
    out = _base(a, report, sample, "efficiency-bootstrap")
    ctx.check("bootstrap-replicates", a.n_boot)
    if m.events is None:
        out.update(error="the bootstrap needs the event table (events) of the sample; give it, or C_ab and a larger "
                         "effective sample size for the delta method")
        return _finish(ctx, out, "incomplete", ["event-table-missing"])
    table = bootstrap_table(m, a.cl, a.n_boot, a.seed)
    ctx.check("bootstrap-denominator-positive", table["bootstrap"]["nonpositive_fraction"])
    outside = [r["step"] for r in table["conditional"] + table["cumulative"]
               if r["interval"][0] < 0 or r["interval"][1] > 1]
    ctx.check("interval-inside-unit", not outside, evidence={"steps_outside": outside})
    out.update(**table)
    status, reasons = _status_from(out, report, [])
    return _finish(ctx, out, status, reasons)


# ------------------------------------------------------------------------------------------------ cut variations (SEL-5)
RELATIONS = ("subset", "superset", "disjoint", "overlap")
ESTIMATOR_KINDS = ("maximum-likelihood", "least-squares", "counting", "other")
EFFICIENT_KINDS = ("maximum-likelihood", "least-squares", "counting")
MC_CORRECTIONS = ("none", "fixed", "changes-with-cut")
TIGHTER = ("higher", "lower")
VARIATION_KEYS = {"quantity", "estimator", "complement_independent", "mc_correction", "nested", "tighter", "nominal",
                  "variations", "bootstrap", "description"}
POINT_KEYS = {"name", "cut", "value", "sigma", "mc_sigma", "events", "relation", "correlation", "mc_correlation",
              "physics_reason"}
BOOTSTRAP_KEYS = {"scheme", "first_replica", "replicas", "mc_replicas", "chain"}
MAX_POINTS = 200          # nominal plus variations in one run (input size; not overridable)


def _number(x, what: str, positive: bool = False, allow_none: bool = False):
    if x is None and allow_none:
        return None
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        raise CutflowStatsError(f"{what} must be a finite number")
    if positive and not x > 0:
        raise CutflowStatsError(f"{what} must be positive")
    return float(x)


class VariationSet:
    """The nominal result (index 0) and its variations, the pairwise relations of their event samples and what the
    tests need: for each part (data; simulation when the correction changes with the cut) the standard errors and the
    relation of every pair (nested with the looser one named, disjoint, overlap with its correlation, or unknown)."""

    def __init__(self, points: list, mc_correction: str, efficient: bool, complement_independent: bool,
                 quantity: str, source: str):
        self.points, self.mc_correction, self.source = points, mc_correction, source
        self.efficient, self.complement_independent, self.quantity = efficient, complement_independent, quantity
        self.pairs = {}   # (i, j) i < j -> {"kind": nested|disjoint|overlap|unknown, "looser", "rho", "mc_rho", ...}

    @property
    def mc_part(self) -> bool:
        return self.mc_correction == "changes-with-cut"

    def names(self) -> list:
        return [p["name"] for p in self.points]

    def pair(self, i: int, j: int) -> dict:
        return self.pairs[(min(i, j), max(i, j))]

    # -- covariance from the subset structure (Barlow): nested Cov = variance of the looser (larger) sample
    def part_cov(self, i: int, j: int, mc: bool):
        key, rho_key = ("mc_sigma", "mc_rho") if mc else ("sigma", "rho")
        si, sj = self.points[i][key], self.points[j][key]
        if i == j:
            return si * si
        p = self.pair(i, j)
        if p["kind"] == "nested":
            s = self.points[p["looser"]][key]
            return s * s
        if p["kind"] == "disjoint":
            return 0.0
        if p["kind"] == "overlap" and p.get(rho_key) is not None:
            return p[rho_key] * si * sj
        return None

    def covariance(self):
        """The covariance matrix of all results (data part plus simulation part), or (None, reason)."""
        n = len(self.points)
        mat = [[0.0] * n for _ in range(n)]
        for i in range(n):
            for j in range(i, n):
                v = self.part_cov(i, j, False)
                if v is None:
                    return None, f"the correlation of {self.points[i]['name']!r} and {self.points[j]['name']!r} is unknown"
                if self.mc_part:
                    w = self.part_cov(i, j, True)
                    if w is None:
                        return None, (f"the simulation correlation of {self.points[i]['name']!r} and "
                                      f"{self.points[j]['name']!r} is unknown")
                    v += w
                mat[i][j] = mat[j][i] = v
        return mat, None

    def nested_excess(self, pairs) -> list:
        """(i, j, part, relative excess (sigma_T^2 - sigma_L^2) / sigma_L^2) for every nested pair in pairs."""
        out = []
        for i, j in pairs:
            p = self.pair(i, j)
            if p["kind"] != "nested":
                continue
            lo = p["looser"]
            hi = j if lo == i else i
            for part, key in (("data", "sigma"), ("simulation", "mc_sigma")):
                if part == "simulation" and not self.mc_part:
                    continue
                sl, st = self.points[lo][key], self.points[hi][key]
                out.append((lo, hi, part, (st * st - sl * sl) / (sl * sl)))
        return out

    def min_complement_events(self, pairs):
        """The smallest event count among the subsets and the complements the tests use (None when not given)."""
        vals = []
        for i, j in pairs:
            ni, nj = self.points[i].get("events"), self.points[j].get("events")
            if ni is None or nj is None:
                return None
            p = self.pair(i, j)
            vals += [min(ni, nj), abs(ni - nj)] if p["kind"] == "nested" else [ni, nj]
        return min(vals) if vals else None


def _relation_pairs(points: list, nested: bool, tighter: str | None) -> dict:
    """Pair relations of a results document: from the cut values for a declared nested scan, otherwise each
    variation's declared relation to the nominal (variation pairs unknown)."""
    pairs = {}
    n = len(points)
    if nested:
        sign = 1.0 if tighter == "higher" else -1.0
        for i in range(n):
            for j in range(i + 1, n):
                ci, cj = points[i]["cut"], points[j]["cut"]
                looser = i if sign * ci < sign * cj else j
                pairs[(i, j)] = {"kind": "nested", "looser": looser}
        for j in range(1, n):
            declared = points[j].get("relation")
            implied = "subset" if pairs[(0, j)]["looser"] == 0 else "superset"
            if declared is not None and declared != implied:
                raise CutflowStatsError(f"variation {points[j]['name']!r} declares relation {declared!r}, but the cut "
                                        f"values of a nested scan (tighter {tighter}) make it a {implied} of the nominal")
            points[j]["relation"] = implied
        return pairs
    for j in range(1, n):
        rel = points[j].get("relation")
        if rel not in RELATIONS:
            raise CutflowStatsError(f"variation {points[j]['name']!r} needs relation (one of {', '.join(RELATIONS)}) "
                                    "unless the document declares a nested scan")
        if rel in ("subset", "superset"):
            pairs[(0, j)] = {"kind": "nested", "looser": 0 if rel == "subset" else j}
        elif rel == "disjoint":
            pairs[(0, j)] = {"kind": "disjoint"}
        else:
            pairs[(0, j)] = {"kind": "overlap", "rho": points[j].get("correlation"),
                             "mc_rho": points[j].get("mc_correlation")}
        for i in range(1, j):
            pairs[(i, j)] = {"kind": "unknown"}
    return pairs


def _point(raw, where: str, mc_part: bool, nominal: bool) -> dict:
    if not isinstance(raw, dict):
        raise CutflowStatsError(f"{where} must be an object")
    extra = set(raw) - POINT_KEYS
    if extra:
        raise CutflowStatsError(f"{where}: unknown fields {sorted(extra)}")
    name = raw.get("name", "nominal" if nominal else None)
    if not isinstance(name, str) or not name:
        raise CutflowStatsError(f"{where} needs a name")
    p = {"name": name, "cut": _number(raw.get("cut"), f"{where} cut", allow_none=True),
         "value": _number(raw.get("value"), f"{where} value"),
         "sigma": _number(raw.get("sigma"), f"{where} sigma (statistical error from data)", positive=True)}
    if mc_part:
        p["mc_sigma"] = _number(raw.get("mc_sigma"), f"{where} mc_sigma (statistical error of the simulation-derived "
                                "correction; mc_correction is changes-with-cut)", positive=True)
    ev = raw.get("events")
    if ev is not None:
        _number(ev, f"{where} events")
        if ev < 0:
            raise CutflowStatsError(f"{where} events must be non-negative")
        p["events"] = float(ev)
    for k in ("correlation", "mc_correlation"):
        if raw.get(k) is not None:
            r = _number(raw[k], f"{where} {k}")
            if not -1.0 <= r <= 1.0:
                raise CutflowStatsError(f"{where} {k} must lie in [-1, 1]")
            p[k] = r
    if raw.get("relation") is not None:
        if nominal:
            raise CutflowStatsError("the nominal result takes no relation")
        p["relation"] = raw["relation"]
    if raw.get("physics_reason") is not None:
        if not isinstance(raw["physics_reason"], str) or not raw["physics_reason"].strip():
            raise CutflowStatsError(f"{where} physics_reason must be a non-empty text")
        p["physics_reason"] = raw["physics_reason"].strip()
    return p


def variation_set_from_document(document) -> VariationSet:
    """A results document (cut-variation input, documented in references/cutflow-statistics.md)."""
    if not isinstance(document, dict):
        raise CutflowStatsError("the variations document must be a JSON object")
    extra = set(document) - VARIATION_KEYS
    if extra:
        raise CutflowStatsError(f"unknown fields in the variations document: {sorted(extra)}")
    est = document.get("estimator")
    if not isinstance(est, dict) or est.get("kind") not in ESTIMATOR_KINDS or not isinstance(est.get("efficient"), bool):
        raise CutflowStatsError(f"estimator must be {{\"kind\": one of {', '.join(ESTIMATOR_KINDS)}, \"efficient\": "
                                "true|false}: Barlow's subset formula holds only for efficient estimators")
    mc = document.get("mc_correction")
    if mc not in MC_CORRECTIONS:
        raise CutflowStatsError(f"mc_correction must be one of {', '.join(MC_CORRECTIONS)} (no default): a "
                                "simulation-derived correction that changes with the cut needs the same subset treatment")
    ci = document.get("complement_independent")
    if not isinstance(ci, bool):
        raise CutflowStatsError("complement_independent (true|false) is required: Barlow's formula needs the events "
                                "removed by the tighter cut to be independent of the subset")
    nested = document.get("nested", False)
    if not isinstance(nested, bool):
        raise CutflowStatsError("nested must be true or false")
    tighter = document.get("tighter")
    if nested and tighter not in TIGHTER:
        raise CutflowStatsError(f"a nested scan needs tighter: {' or '.join(TIGHTER)} (which cut values select subsets)")
    variations = document.get("variations")
    if not isinstance(variations, list) or not variations:
        raise CutflowStatsError("variations must be a non-empty list")
    if len(variations) + 1 > MAX_POINTS:
        raise CutflowStatsError(f"at most {MAX_POINTS - 1} variations in one run")
    mc_part = mc == "changes-with-cut"
    points = [_point(document.get("nominal"), "nominal", mc_part, True)]
    points += [_point(v, f"variations[{k}]", mc_part, False) for k, v in enumerate(variations)]
    names = [p["name"] for p in points]
    if len(set(names)) != len(names):
        raise CutflowStatsError("result names must be unique")
    cuts = [p["cut"] for p in points]
    if nested:
        if any(c is None for c in cuts):
            raise CutflowStatsError("a nested scan needs the cut value of every result")
        if len(set(cuts)) != len(cuts):
            raise CutflowStatsError("the cut values of a nested scan must be distinct")
    quantity = document.get("quantity", "result")
    if not isinstance(quantity, str):
        raise CutflowStatsError("quantity must be a text")
    vs = VariationSet(points, mc, est["efficient"] and est["kind"] in EFFICIENT_KINDS, ci, quantity, "results")
    vs.estimator = dict(est)
    vs.pairs = _relation_pairs(points, nested, tighter)
    vs.nested = nested
    vs.bootstrap = document.get("bootstrap")
    return vs


def variation_set_from_cutflow(view, data_sample, mc_sample, base: Path, nominal: str, varied: list,
                               cut_values: dict) -> VariationSet:
    """Efficiency-corrected yields x_k = W_k / E_k (W_k the data yield at step k, E_k = W_k^mc / W_top^mc the
    cumulative simulation efficiency) at the nominal step and each varied step of one cutflow/1 document. The subset
    relations come from the tree; an overlap's correlation from the cross-step products C_ab."""
    md = SampleModel(view, data_sample, base)
    mm = SampleModel(view, mc_sample, base)
    steps = [nominal] + list(varied)
    if len(set(steps)) != len(steps):
        raise CutflowStatsError("the nominal and varied steps must be distinct")
    if len(steps) > MAX_POINTS:
        raise CutflowStatsError(f"at most {MAX_POINTS - 1} varied steps in one run")
    unknown = sorted(set(cut_values) - set(steps))
    if unknown:
        raise CutflowStatsError(f"--cut-value names steps that are not compared: {unknown}")
    for m, role in ((md, "data"), (mm, "simulation")):
        for st in steps:
            if st not in m.forms:
                raise CutflowStatsError(f"no step {st!r} in the cutflow")
            if m.forms[st] != "counts":
                raise CutflowStatsError(f"step {st!r} of the {role} sample {m.name!r} has no counts ({m.forms[st]})")
            if not m.is_ancestor(m.top, st):
                raise CutflowStatsError(f"step {st!r} is not below the top step of {m.name!r}")
    w_top = mm.w(mm.top)
    if not w_top or w_top <= 0:
        raise CutflowStatsError("the simulation top step is empty: no efficiency correction")
    points = []
    var_e = {}
    for st in steps:
        w, s, wm = md.w(st), md.s(st), mm.w(st)
        if w is None or s is None or wm is None or mm.s(st) is None:
            raise CutflowStatsError(f"step {st!r}: sumw and sumw2 are needed in both samples")
        if not wm > 0 or not w > 0:
            raise CutflowStatsError(f"step {st!r}: the data and simulation yields must be positive")
        e = wm / w_top
        ve, why = _ratio_cov(mm, st, mm.top, st, mm.top, mm.product)
        if ve is None:
            raise CutflowStatsError(f"step {st!r}: the simulation efficiency variance needs {why}")
        var_e[st] = ve
        x = w / e
        points.append({"name": st, "cut": cut_values.get(st), "value": x, "sigma": math.sqrt(s) / e,
                       "mc_sigma": abs(x) * math.sqrt(max(ve, 0.0)) / e, "events": float(md.n(st)) if md.n(st) is not None
                       else None, "efficiency": e, "sumw": w})
    for p in points:
        if not p["sigma"] > 0 or not p["mc_sigma"] > 0:
            raise CutflowStatsError(f"step {p['name']!r}: zero statistical error (no events or an efficiency of 1): "
                                    "nothing to test")
    for p in points[1:]:
        p["relation"] = ("subset" if md.is_ancestor(nominal, p["name"]) else
                         "superset" if md.is_ancestor(p["name"], nominal) else None)
    vs = VariationSet(points, "changes-with-cut", md.unweighted and mm.unweighted, True,
                      "efficiency-corrected yield W_k / E_k", "cutflow")
    vs.estimator = {"kind": "counting", "efficient": md.unweighted and mm.unweighted}
    for i in range(len(steps)):
        for j in range(i + 1, len(steps)):
            a, b = steps[i], steps[j]
            if md.is_ancestor(a, b) or md.is_ancestor(b, a):
                vs.pairs[(i, j)] = {"kind": "nested", "looser": i if md.is_ancestor(a, b) else j}
                continue
            c, how = md.product(a, b)
            cm, why = _ratio_cov(mm, a, mm.top, b, mm.top, mm.product)
            if c is not None and c == 0.0 and how.startswith("disjoint"):
                vs.pairs[(i, j)] = {"kind": "disjoint"}
                if i == 0:
                    points[j]["relation"] = "disjoint"
                continue
            rho = None if c is None else c / math.sqrt(md.s(a) * md.s(b))
            mc_rho = None if cm is None else cm / math.sqrt(var_e[a] * var_e[b])
            vs.pairs[(i, j)] = {"kind": "overlap", "rho": rho, "mc_rho": mc_rho,
                                "rho_source": how if c is not None else None, "rho_missing": None if c is not None else how}
            if i == 0:
                points[j].update(relation="overlap", correlation=rho, mc_correlation=mc_rho)
    vs.nested = all(p["kind"] == "nested" for p in vs.pairs.values())
    vs.bootstrap = None
    vs.models = (md, mm)
    vs.steps = steps
    return vs


def difference_tests(vs: VariationSet) -> list:
    """For each variation: shift = x_var - x_nom and its statistical error. Nested (one sample a subset of the other):
    sigma_diff^2 = sigma_sub^2 - sigma_full^2 per part (Barlow, hep-ex/0207026), never an absolute value: a negative
    value is returned as such (the precondition subset-error-larger fails). Disjoint: sigma_1^2 + sigma_2^2. Overlap:
    sigma_1^2 + sigma_2^2 - 2 rho sigma_1 sigma_2 with the correlation of the Poisson bootstrap (UNC-2)."""
    out = []
    nom = vs.points[0]
    for j in range(1, len(vs.points)):
        v = vs.points[j]
        p = vs.pair(0, j)
        row = {"variation": v["name"], "relation": v.get("relation"), "shift": v["value"] - nom["value"]}
        parts = {}
        for part, key, rho_key in (("data", "sigma", "rho"), ("simulation", "mc_sigma", "mc_rho")):
            if part == "simulation" and not vs.mc_part:
                continue
            s0, s1 = nom[key], v[key]
            if p["kind"] == "nested":
                lo, hi = (s0, s1) if p["looser"] == 0 else (s1, s0)
                parts[part] = hi * hi - lo * lo
            elif p["kind"] == "disjoint":
                parts[part] = s0 * s0 + s1 * s1
            elif p.get(rho_key) is not None:
                parts[part] = s0 * s0 + s1 * s1 - 2.0 * p[rho_key] * s0 * s1
            else:
                parts[part] = None
        row["method"] = {"nested": "barlow-subset", "disjoint": "independent-difference"}.get(
            p["kind"], "overlap-correlation")
        row["variance_parts"] = parts
        total = None if any(x is None for x in parts.values()) else sum(parts.values())
        if total is None:
            row.update(sigma_diff=None, z=None, p_value=None, reason="the overlap correlation is missing (UNC-2 Poisson "
                                                                     "bootstrap)")
        elif not total > 0 or any(x <= 0 for x in parts.values()):
            row.update(sigma_diff=None, z=None, p_value=None,
                       reason="sigma_sub^2 - sigma_full^2 is not positive: the subset error is not larger than the "
                              "full-sample error (not an efficient estimator, or errors estimated from fluctuating "
                              "data); not hidden by an absolute value")
        else:
            sd = math.sqrt(total)
            z = row["shift"] / sd
            row.update(sigma_diff=sd, z=z, p_value=float(2.0 * stats.norm.sf(abs(z))))
        out.append(row)
    return out


def trend_fit(values, cuts, cov, ref: float) -> dict:
    """Generalized least squares x_i = a + b (c_i - ref) with the full covariance; the slope test z = b / sigma_b
    (two-sided normal p-value) and the chi-square of the straight line. Raises np.linalg.LinAlgError when the
    covariance is not positive definite."""
    x = np.asarray(values, dtype=float)
    c = np.asarray(cuts, dtype=float) - ref
    v = np.asarray(cov, dtype=float)
    chol = np.linalg.cholesky(v)
    design = np.stack([np.ones_like(c), c], axis=1)
    wx = np.linalg.solve(chol, x)
    wd = np.linalg.solve(chol, design)
    fisher = wd.T @ wd
    beta_cov = np.linalg.inv(fisher)
    beta = beta_cov @ (wd.T @ wx)
    resid = wx - wd @ beta
    slope_sd = math.sqrt(beta_cov[1, 1])
    z = float(beta[1] / slope_sd)
    return {"intercept": float(beta[0]), "slope": float(beta[1]), "slope_sigma": slope_sd, "z": z,
            "p_value": float(2.0 * stats.norm.sf(abs(z))), "chi2": float(resid @ resid), "ndf": int(len(x) - 2),
            "cut_reference": ref}


def _trend(vs: VariationSet, cov, why) -> dict:
    cuts = [p["cut"] for p in vs.points]
    if len(vs.points) < 3:
        return {"available": False, "reason": "one variation: the difference test is the test"}
    if any(c is None for c in cuts):
        return {"available": False, "reason": "the trend needs the cut value of every result"}
    if len(set(cuts)) != len(cuts):
        return {"available": False, "reason": "the trend needs distinct cut values"}
    if cov is None:
        return {"available": False, "reason": why}
    try:
        fit = trend_fit([p["value"] for p in vs.points], cuts, cov, cuts[0])
    except np.linalg.LinAlgError:
        return {"available": False, "reason": "the covariance of the results is not positive definite (subset errors "
                                              "not increasing along the scan, or a correlation of +-1)"}
    return {"available": True, **fit}


def _decide(ctx, vs: VariationSet, tests: list, trend: dict) -> dict:
    """The statistical judgement: one decisive test (the trend for a scan, the difference test for one variation,
    Bonferroni over the difference tests otherwise), and which variations are listed as systematic, with the reason."""
    alpha = ctx.threshold("shift-consistent-with-statistics")
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0.0 < alpha < 1.0:
        raise CutflowStatsError(f"the significance level of shift-consistent-with-statistics must lie in (0, 1), got "
                                f"{alpha!r}")
    usable = [t for t in tests if t.get("p_value") is not None]
    if trend.get("available"):
        basis, p = "trend-test", trend["p_value"]
    elif len(tests) == 1:
        basis, p = "difference-test", tests[0].get("p_value")
    else:
        basis = "bonferroni-over-differences"
        p = None if len(usable) < len(tests) else min(1.0, len(tests) * min(t["p_value"] for t in tests))
        ctx.check("trend-available", False, evidence={"reason": trend.get("reason")})
    ctx.check("shift-consistent-with-statistics", p)
    significant = p is not None and p < alpha
    listed, kept = [], []
    for t, pt in zip(tests, vs.points[1:]):
        if basis == "trend-test":
            hit = significant
            why = f"trend test significant (p = {p:.3g} < {alpha})" if hit else None
        else:
            q = t.get("p_value")
            q = None if q is None else (q if basis == "difference-test" else min(1.0, len(tests) * q))
            hit = q is not None and q < alpha
            why = f"{basis} significant (p = {q:.3g} < {alpha})" if hit else None
        if pt.get("physics_reason"):
            why = (why + "; " if why else "") + f"physics reason: {pt['physics_reason']}"
        if why:
            listed.append({"variation": t["variation"], "shift": t["shift"], "reason": why})
        else:
            kept.append(t["variation"])
    ctx.check("systematic-listing", True, evidence={"listed": listed, "not_listed": kept})
    return {"basis": basis, "p_value": p, "alpha": alpha, "significant": significant, "listed_as_systematic": listed,
            "not_listed": kept,
            "note": ("a shift consistent with its uncorrelated statistics is not added as a systematic uncertainty (it "
                     "would double-count the statistical error); a listed shift is an effect to explain before it is "
                     "quoted; which sources enter the budget is decided in hep-measurement (systematics.md)")}


def _check_level(ctx) -> None:
    """The significance level of shift-consistent-with-statistics (default or override) must lie in (0, 1); checked
    before any route, so a run that ends incomplete rejects an invalid level too (review r2 N12)."""
    alpha = ctx.threshold("shift-consistent-with-statistics")
    if isinstance(alpha, bool) or not isinstance(alpha, (int, float)) or not 0.0 < alpha < 1.0:
        raise CutflowStatsError(f"the significance level of shift-consistent-with-statistics must lie in (0, 1), got "
                                f"{alpha!r}")


def _variation_preconditions(ctx, vs: VariationSet, test_pairs) -> bool:
    """The Barlow preconditions; True when the run must switch to the Poisson bootstrap (route)."""
    ctx.check("estimator-efficient", vs.efficient, evidence=dict(getattr(vs, "estimator", {})))
    ctx.check("complement-independent", vs.complement_independent)
    excess = vs.nested_excess(test_pairs)
    worst = min((e[3] for e in excess), default=None)
    bad = [{"looser": vs.points[a]["name"], "tighter": vs.points[b]["name"], "part": part, "relative_excess": e}
           for a, b, part, e in excess if not e > 0]
    ctx.check("subset-error-larger", worst, message=None if not bad else (
        "sigma_sub is not larger than sigma_full for " + ", ".join(
            f"{b['tighter']} in {b['looser']} ({b['part']}, relative excess {b['relative_excess']:.3g})" for b in bad) +
        ": the estimator is not efficient or the errors were estimated from fluctuating data; switched to the Poisson "
        "bootstrap (never an absolute value)"))
    overlaps = [(i, j) for i, j in test_pairs if vs.pair(i, j)["kind"] == "overlap"]
    missing = [vs.points[j]["name"] for i, j in overlaps
               if vs.pair(i, j).get("rho") is None or (vs.mc_part and vs.pair(i, j).get("mc_rho") is None)]
    ctx.check("overlap-correlation-given", not missing, evidence={"missing": missing})
    ctx.check("large-sample", vs.min_complement_events(test_pairs))
    ctx.check("simulation-correction-treated", vs.mc_correction != "fixed", evidence={"mc_correction": vs.mc_correction})
    return any(ctx.fired.get(c) == "route" for c in ("estimator-efficient", "complement-independent",
                                                     "subset-error-larger", "overlap-correlation-given"))


def _test_pairs(vs: VariationSet) -> list:
    """The pairs whose covariance the tests use: nominal with each variation, plus every pair for a scan trend."""
    n = len(vs.points)
    pairs = [(0, j) for j in range(1, n)]
    cuts_known = all(p["cut"] is not None for p in vs.points)
    if n >= 3 and cuts_known and all(vs.pairs[(i, j)]["kind"] != "unknown" for i in range(n) for j in range(i + 1, n)):
        pairs = [(i, j) for i in range(n) for j in range(i + 1, n)]
    return pairs


def _load_variations(a):
    """(VariationSet, base output) from --variations or from --cutflow with --sample, --mc-sample, --nominal, --varied."""
    if bool(a.variations) == bool(a.cutflow):
        raise CutflowStatsError("give exactly one of --variations FILE and --cutflow FILE")
    if a.variations:
        try:
            document = json.loads(Path(a.variations).read_text(encoding="utf-8"), parse_constant=_no_constant)
        except OSError as exc:
            raise CutflowStatsError(f"cannot read {a.variations}: {exc}") from None
        except (UnicodeDecodeError, ValueError) as exc:
            raise CutflowStatsError(f"{a.variations} is not a JSON document: {exc}") from None
        vs = variation_set_from_document(document)
        return vs, {"label": LABEL, "input": "results", "quantity": vs.quantity}
    if not (a.mc_sample and a.nominal and a.varied):
        raise CutflowStatsError("--cutflow needs --mc-sample (the efficiency correction: raw yields of nested "
                                "selections are not estimates of one quantity), --nominal and --varied")
    report, view, sample, base = load(a.cutflow, a.sample)
    if sample["kind"] == "published":
        raise CutflowStatsError("a published sample has no counting model")
    mc = [s for s in view.samples if s["name"] == a.mc_sample]
    if not mc or mc[0]["kind"] != "mc":
        raise CutflowStatsError(f"--mc-sample {a.mc_sample!r} must name an mc sample of the document")
    if mc[0]["name"] == sample["name"]:
        raise CutflowStatsError("--mc-sample must differ from --sample")
    if view.document.get("binning"):
        raise CutflowStatsError("variation compares totals: binned cutflows are not supported (give per-bin results "
                                "as a --variations document)")
    cut_values = {}
    for item in a.cut_value or []:
        name, sep, val = item.rpartition("=")
        if not sep or not name:
            raise CutflowStatsError(f"--cut-value takes STEP=VALUE, got {item!r}")
        try:
            cut_values[name] = _number(float(val), f"--cut-value {name}")
        except ValueError:
            raise CutflowStatsError(f"--cut-value {item!r}: not a number") from None
    varied = [s for s in a.varied.split(",") if s]
    vs = variation_set_from_cutflow(view, sample, mc[0], base, a.nominal, varied, cut_values)
    out = {"label": LABEL, "input": "cutflow", "cutflow_id": report.get("cutflow_id"), "sample": sample["name"],
           "mc_sample": a.mc_sample, "quantity": vs.quantity, "validator": _validator(report)}
    vs.report = report
    return vs, out


def _points_out(vs: VariationSet) -> list:
    keep = ("name", "cut", "value", "sigma", "mc_sigma", "events", "relation", "correlation", "mc_correlation",
            "efficiency", "sumw", "physics_reason")
    return [{k: p[k] for k in keep if p.get(k) is not None} for p in vs.points]


def run_variation(a, opts, loaded=None):
    ctx = _context("variation", opts)
    _check_level(ctx)
    vs, out = loaded or _load_variations(a)
    pairs = _test_pairs(vs)
    if _variation_preconditions(ctx, vs, pairs):
        return _merge(ctx, run_variation_bootstrap(a, opts, (vs, dict(out))))
    out.update(operation="variation", mc_correction=vs.mc_correction, points=_points_out(vs))
    tests = difference_tests(vs)
    cov, why = vs.covariance() if len(vs.points) >= 3 else (None, None)
    trend = _trend(vs, cov, why)
    if trend.get("available"):
        trend["method"] = ("generalized least squares on the cut value, covariance from the subset structure (nested: "
                           "Cov = variance of the looser selection; disjoint: 0; overlap: rho sigma sigma)")
    out.update(tests=tests, trend=trend, decision=_decide(ctx, vs, tests, trend),
               method="Barlow subset test (hep-ex/0207026): sigma_diff^2 = sigma_sub^2 - sigma_full^2 for nested "
                      "selections; ordinary difference error for disjoint ones; the UNC-2 correlation for overlaps")
    status, reasons = "ok", []
    if getattr(vs, "report", None) is not None and vs.report["status"] == "incomplete":
        status, reasons = "incomplete", ["cutflow-incomplete"]
    if out["decision"]["p_value"] is None:
        status, reasons = "incomplete", reasons + ["test-not-computable"]
    return _finish(ctx, out, status, reasons)


# -- the Poisson bootstrap of the variations (route target)
def _replica_matrix(block: dict, names: list, key: str):
    reps = block.get(key)
    if not isinstance(reps, dict):
        raise CutflowStatsError(f"bootstrap {key} must be an object {{result name: [replica values]}}")
    missing = [n for n in names if n not in reps]
    if missing:
        raise CutflowStatsError(f"bootstrap {key} lacks the results {missing}")
    extra = sorted(set(reps) - set(names))
    if extra:
        raise CutflowStatsError(f"bootstrap {key} names unknown results {extra}")
    lengths = {len(reps[n]) if isinstance(reps[n], list) else -1 for n in names}
    if len(lengths) != 1 or -1 in lengths:
        raise CutflowStatsError(f"bootstrap {key}: every result needs a list of the same number of replicas")
    rows = []
    for n in names:
        col = []
        for v in reps[n]:
            if v is None:
                col.append(float("nan"))
            else:
                col.append(_number(v, f"bootstrap {key} {n} replica"))
        rows.append(col)
    return np.array(rows, dtype=float).T   # replicas x results


def _cutflow_replicas(vs: VariationSet, n_boot: int, seed: int):
    """Replicas of x_k = W_k / E_k from the event tables with the UNC-2 weights (single-analysis scheme, the given
    seed; data and simulation in different namespaces, so their weights are independent)."""
    from core.stats import poisson_bootstrap as pb
    md, mm = vs.models
    steps = vs.steps
    reps = []
    for m, space in ((md, "cutflow-variation-data"), (mm, "cutflow-variation-simulation")):
        scheme = pb.normalize_scheme({"scope": "single-analysis", "seed": seed, "namespace": space})
        cols = [m.top] + steps if m is mm else steps
        a_mat = np.stack([m.events.column(st) for st in cols], axis=1)
        hashes = [pb.event_hash(scheme, [i]) for i in range(a_mat.shape[0])]
        reps.append(pb.bootstrap_sums(hashes, a_mat, 0, n_boot))
    wd, wm = reps
    with np.errstate(divide="ignore", invalid="ignore"):
        eff = wm[:, 1:] / wm[:, :1]
        x = wd / eff
    x[~np.isfinite(x)] = np.nan
    return x


def run_variation_bootstrap(a, opts, loaded=None):
    ctx = _context("variation-bootstrap", opts)
    _check_level(ctx)
    if not ctx.threshold("replicas-centring-checkable") >= 0:
        raise CutflowStatsError("the replica count of replicas-centring-checkable must not be negative")
    vs, out = loaded or _load_variations(a)
    out.update(operation="variation-bootstrap", mc_correction=vs.mc_correction, points=_points_out(vs))
    names = vs.names()
    mc_reps = None
    if vs.source == "cutflow":
        md, mm = vs.models
        if md.events is None or mm.events is None:
            out.update(error="the Poisson bootstrap needs the event tables (events) of both samples")
            return _finish(ctx, out, "incomplete", ["event-table-missing"])
        ctx.check("bootstrap-replicates", a.n_boot)
        reps = _cutflow_replicas(vs, a.n_boot, a.seed)
        boot = {"replicas": a.n_boot, "seed": a.seed, "weights": "UNC-2 Poisson(1) event weights, "
                "single-analysis scheme (data and simulation in separate namespaces)", "first_replica": 0}
    else:
        block = vs.bootstrap
        if block is None:
            out.update(error="the Poisson bootstrap needs replicas: rerun the nominal and every varied selection (and "
                             "the simulation correction, if it changes with the cut) on the same UNC-2 weights "
                             "(core/stats/poisson_bootstrap.py weights) and give them in the bootstrap block")
            return _finish(ctx, out, "incomplete", ["bootstrap-replicas-missing"])
        if not isinstance(block, dict) or set(block) - BOOTSTRAP_KEYS:
            raise CutflowStatsError(f"bootstrap must be an object with fields {sorted(BOOTSTRAP_KEYS)}")
        from core.stats import poisson_bootstrap as pb
        try:
            scheme = pb.normalize_scheme(block.get("scheme"))
        except pb.BootstrapError as exc:
            raise CutflowStatsError(f"bootstrap scheme: {exc}") from None
        reps = _replica_matrix(block, names, "replicas")
        if vs.mc_part:
            if block.get("mc_replicas") is None:
                out.update(error="mc_correction is changes-with-cut: the bootstrap needs mc_replicas, the RESULT values "
                                 "(same units as value) recomputed with the nominal data and the simulation correction "
                                 "of each simulation replica; not replicas of the correction factor itself")
                return _finish(ctx, out, "incomplete", ["mc-replicas-missing"])
            mc_reps = _replica_matrix(block, names, "mc_replicas")
        counts = {"data": int(reps.shape[0])}
        if mc_reps is not None:
            counts["simulation"] = int(mc_reps.shape[0])
        ctx.check("bootstrap-replicates", min(counts.values()),
                  message=f"replica counts {counts}: a standard error of a difference from fewer replicas has visible "
                          "Monte Carlo noise, and so has the trend covariance")
        boot = {"replicas": int(reps.shape[0]), "scheme_digest": pb.scheme_digest(scheme),
                "first_replica": block.get("first_replica", 0), "chain": block.get("chain")}
    good = np.all(np.isfinite(reps), axis=1)
    dropped = {"data": int(np.count_nonzero(~good))}
    fractions = [float(np.mean(~good))]
    reps = reps[good]
    if mc_reps is not None:
        mc_good = np.all(np.isfinite(mc_reps), axis=1)
        dropped["simulation"] = int(np.count_nonzero(~mc_good))
        fractions.append(float(np.mean(~mc_good)))
        mc_reps = mc_reps[mc_good]
    ctx.check("replicas-defined", max(fractions))
    values = np.array([p["value"] for p in vs.points])
    offsets = {}
    for part, mat in (("data", reps), ("simulation", mc_reps)):
        if mat is None or mat.shape[0] < 2:
            continue
        sd = np.std(mat, axis=0, ddof=1)
        gap = np.abs(np.mean(mat, axis=0) - values)
        off = np.where(sd > 0, gap / np.where(sd > 0, sd, 1.0), np.where(gap > 0, np.inf, 0.0))
        offsets[part] = float(np.max(off))
    # the 10-replica rule applies per part (review r3 C7): a short simulation set never skips the data check
    sizes = {part: int(mat.shape[0]) for part, mat in (("data", reps), ("simulation", mc_reps)) if mat is not None}
    short = sorted(part for part, n in sizes.items() if n < ctx.threshold("replicas-centring-checkable"))
    ctx.check("replicas-centring-checkable", min(sizes.values()),
              message=f"too few replicas in {short} ({ {k: sizes[k] for k in short} }) for the replicas-are-results "
                      "check of that part: the replica mean is itself too noisy; that part is not checked")
    checked = {part: off for part, off in offsets.items() if part not in short}
    boot["centring_not_checked"] = [part for part in short if part in offsets]
    if checked:
        worst = max(checked.values())
        ctx.check("replicas-are-results", worst if math.isfinite(worst) else 1e300,
                  message=f"the replica means lie {checked} replica standard deviations from the results (replica "
                          f"counts { {k: sizes[k] for k in checked} }), far beyond their sampling spread: the replicas "
                          "are probably not the RESULT values (same units as value) recomputed per replica, for example "
                          "replicas of a correction factor")
    elif offsets:
        ctx.check("replicas-are-results", None)   # every part too short: see replicas-centring-checkable (r2 C6)
    boot["dropped_undefined"] = dropped
    boot["used"] = int(reps.shape[0])
    if mc_reps is not None:
        boot["used_simulation"] = int(mc_reps.shape[0])
    if reps.shape[0] < 2 or (mc_reps is not None and mc_reps.shape[0] < 2):
        out.update(bootstrap=boot, error="fewer than two defined replicas")
        return _finish(ctx, out, "incomplete", ["bootstrap-replicas-undefined"])
    cov = np.atleast_2d(np.cov(reps, rowvar=False, ddof=1))
    if mc_reps is not None:
        cov = cov + np.atleast_2d(np.cov(mc_reps, rowvar=False, ddof=1))
    pairs = _test_pairs(vs) if vs.source == "cutflow" else [(0, j) for j in range(1, len(names))]
    ctx.check("large-sample", vs.min_complement_events(pairs))
    tests = []
    for j in range(1, len(names)):
        shift = vs.points[j]["value"] - vs.points[0]["value"]
        var = float(cov[0, 0] + cov[j, j] - 2.0 * cov[0, j])
        row = {"variation": names[j], "relation": vs.points[j].get("relation"), "shift": shift,
               "method": "poisson-bootstrap-difference"}
        if var > 0:
            sd = math.sqrt(var)
            row.update(sigma_diff=sd, z=shift / sd, p_value=float(2.0 * stats.norm.sf(abs(shift / sd))))
        else:
            row.update(sigma_diff=None, z=None, p_value=None, reason="zero bootstrap variance of the difference")
        tests.append(row)
    trend = _trend(vs, cov.tolist(), None)
    if trend.get("available"):
        trend["method"] = "generalized least squares on the cut value, Poisson-bootstrap covariance of the results"
    out.update(bootstrap=boot, tests=tests, trend=trend, decision=_decide(ctx, vs, tests, trend),
               method="Poisson bootstrap (UNC-2 weights): the variance of each difference and the covariance of the "
                      "scan from replicas paired by replica index")
    status, reasons = "ok", []
    if out["decision"]["p_value"] is None:
        status, reasons = "incomplete", ["test-not-computable"]
    return _finish(ctx, out, status, reasons)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    for name in ("efficiency", "efficiency-toys", "efficiency-bootstrap"):
        p = sub.add_parser(name)
        p.add_argument("--cutflow", required=True, help="the cutflow/1 JSON document (event tables relative to it)")
        p.add_argument("--sample", default=None, help="sample name (required when the document has several)")
        p.add_argument("--cl", type=float, default=DEFAULT_CL)
        if name != "efficiency-bootstrap":
            p.add_argument("--method", choices=METHODS, default="wilson")
            p.add_argument("--no-boundary-modification", action="store_true")
            p.add_argument("--n-toys", type=int, default=20000)
        if name != "efficiency-toys":
            p.add_argument("--n-boot", type=int, default=2000)
        p.add_argument("--seed", type=int, default=1)
        _applicability().add_argument(p)
    for name in ("variation", "variation-bootstrap"):
        p = sub.add_parser(name)
        p.add_argument("--variations", default=None, help="results document: the nominal and varied results with "
                       "their errors and relations (references/cutflow-statistics.md#cut-variations)")
        p.add_argument("--cutflow", default=None, help="or a cutflow/1 document: efficiency-corrected yields at steps")
        p.add_argument("--sample", default=None, help="with --cutflow: the data sample")
        p.add_argument("--mc-sample", default=None, help="with --cutflow: the mc sample of the efficiency correction")
        p.add_argument("--nominal", default=None, help="with --cutflow: the nominal step")
        p.add_argument("--varied", default=None, help="with --cutflow: comma-separated varied steps")
        p.add_argument("--cut-value", action="append", default=None, metavar="STEP=VALUE",
                       help="with --cutflow: the cut value of a step (all of them for the trend test)")
        p.add_argument("--n-boot", type=int, default=2000, help="replicas of the cutflow bootstrap")
        p.add_argument("--seed", type=int, default=1, help="seed of the cutflow bootstrap weights")
        _applicability().add_argument(p)
    return ap


RUNNERS = {"efficiency": run_efficiency, "efficiency-toys": run_toys, "efficiency-bootstrap": run_bootstrap,
           "variation": run_variation, "variation-bootstrap": run_variation_bootstrap}
EXIT = {"ok": 0, "refused": 1, "failed": 1, "incomplete": 3}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "NumPy and SciPy are required"}))
        return 2
    try:
        _check(a)
        ap = _applicability()
        opts = ap.read_options(a.applicability, CutflowStatsError)
        out = RUNNERS[a.command](a, opts)
    except ImportError as exc:  # pragma: no cover
        print(json.dumps({"status": "rejected", "error": f"cannot import a plugin module: {exc}"}))
        return 2
    except CutflowStatsError as exc:   # bad input only; an internal error is not reported as the user's
        doc = {"status": "rejected", "error": str(exc)}
        if getattr(exc, "report", None) is not None:
            doc["validator"] = exc.report
        print(json.dumps(doc))
        return 2
    except RuntimeError as exc:  # DeclarationMissing is a RuntimeError
        print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                          "error": str(exc)}))
        return 3
    out.setdefault("status", "ok")
    try:
        text = json.dumps(out, indent=1, allow_nan=False)
    except ValueError as exc:   # a NaN or infinity would be invalid JSON and is never a result
        print(json.dumps({"status": "failed", "error": f"non-finite number in the output ({exc}): internal error"}))
        return 1
    print(text)
    return EXIT.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
