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

Every operation checks its declared applicability conditions (contracts/tool_contracts/cutflow_stats.json, through
core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives overrides.

Usage: cutflow_stats.py efficiency --cutflow FILE [--sample NAME --cl 0.6827 --method wilson|jeffreys|clopper-pearson|wald
                                   --no-boundary-modification --n-toys 20000 --n-boot 2000 --seed 1]
       cutflow_stats.py efficiency-toys --cutflow FILE [--sample NAME --cl --method --no-boundary-modification
                                        --n-toys 20000 --seed 1]
       cutflow_stats.py efficiency-bootstrap --cutflow FILE [--sample NAME --cl --n-boot 2000 --seed 1]
Exit codes: 0 ok; 1 refused or failed; 2 bad input (also a rejected cutflow/1 document or a published sample);
3 incomplete (missing counts, covariance inputs or event table, or the applicability declaration missing). Output
JSON labelled [General method].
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
    if not (0 < a.cl < 1):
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
    return ap


RUNNERS = {"efficiency": run_efficiency, "efficiency-toys": run_toys, "efficiency-bootstrap": run_bootstrap}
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
