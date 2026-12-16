#!/usr/bin/env python3
"""Cutflow comparison and synchronization on cutflow/1 documents (hep-statistics SEL-6). Standard library only.

Reads one or two cutflow/1 documents through contracts/cutflow.py (rules CF-01 to CF-15) and compares two samples
step by step. Steps are matched by name; in two documents a step compared must have the same parent name on both
sides. The conditional efficiency of step k is eps_k = W_k / W_r, with r the nearest ancestor that has counts on both
sides (normally the parent) and W the count n for unit or constant weights, sumw otherwise.

stepwise     data versus simulation (or any two statistically independent samples): compares the conditional
             efficiencies, never the cumulative yields, with a two-sided test per step and a familywise correction
             over the steps (Holm by default). Unit or constant weights on both sides: Fisher's exact test on the 2x2
             table (pass, fail) x (A, B). Otherwise a normal test of eps_A - eps_B with delta-method variances
             Var(eps_k) = [C_kk - 2 eps C_rk + eps^2 C_rr] / W_r^2 (C_ab = sum over the events passing a and b of
             w_a w_b; C_kk = sumw2_k; C_rk = sumw2_k without a weight change on the path, otherwise from the declared
             weight products or the event table); a step whose C_rk cannot be formed is null with a reason and the run
             is incomplete. Samples that share events (both event tables, matched by key) route to paired.
cumulative   a stepwise comparison of cumulative yields double counts (cumulative yields of successive steps are
             strongly correlated): always routes to stepwise, with a warning in the ledger.
paired       two selections or frameworks on the same events (event tables with key columns): at step k, among the
             events that pass r in both, b_k pass k only in A and c_k only in B; exact McNemar test (b_k against
             Binomial(b_k + c_k, 1/2)), familywise correction over the steps. Event weights are not used.
sync         synchronization of two frameworks on the same events. The outcome is deterministic, so every discordant
             event is a difference of definition or code, not a fluctuation: the primary metric at each step is the
             number of discordant events b + c (survival differs; an event absent from one table fails every step
             there), and its fraction (b + c) / (a + b + c), compared with the pre-registered tolerance; the
             discordant events are listed by key. The exact McNemar p-value of b against c is a secondary test of a
             systematic difference of the pass rates only: b = c = 500 gives p = 1 although the sync has failed.
             Without event tables on both sides it routes to sync-counts.
sync-counts  a sync from counts only: |n_A - n_B| (and its fraction of max(n_A, n_B)) against the tolerance, without
             statistical errors; |n_A - n_B| is only a lower bound on b + c (always warned).
published    a recast (mc sample) against a published cutflow (published sample): per step the deviation of the
             conditional efficiencies eps_rec - eps_pub against the allowance tau eps_pub + z_{1-alpha/(2m)} sigma,
             tau the pre-registered relative tolerance (--tolerance-fraction), m the number of steps compared, sigma
             from both sides' statistical errors: the recast's as in stepwise, the publication's from its stated
             uncertainties as nested statistical errors, Var = [s_k^2 (1 - 2 eps) + eps^2 s_r^2] / Y_r^2 (declared
             condition published-uncertainty-statistical); without stated uncertainties only the recast's error
             enters (warned). Cumulative ratios are printed for reading only (correlated across steps, not tested).

Every operation checks its declared applicability conditions (contracts/tool_contracts/cutflow_compare.json, through
core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives overrides
(skills/hep-statistics/references/applicability.md). Published samples are accepted only by published.
Binned cutflows are compared on their totals.

Usage: cutflow_compare.py stepwise|cumulative --cutflow FILE [--other FILE] [--sample-a NAME] [--sample-b NAME]
                                             [--steps S1,S2] [--level 0.05] [--correction holm|bonferroni]
       cutflow_compare.py paired --cutflow FILE [--other FILE --sample-a --sample-b --steps --level --correction]
       cutflow_compare.py sync|sync-counts --cutflow FILE [--other FILE --sample-a --sample-b --steps]
                                          (--tolerance-count N | --tolerance-fraction F) [--max-listed 1000]
       cutflow_compare.py published --cutflow FILE [--other FILE] [--published NAME] [--recast NAME] [--steps]
                                    --tolerance-fraction TAU [--alpha 0.05]
Exit codes: 0 ok (also a failed sync or a disagreeing comparison: that is the result); 2 bad input (also a rejected
cutflow/1 document); 3 incomplete (numbers needed for a step are missing, or the applicability declaration is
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
import io
import json
import math
import statistics
import sys
from pathlib import Path

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/cutflow_compare.py"  # key of the declarations in the applicability table
OPERATIONS = ("stepwise", "cumulative", "paired", "sync", "sync-counts", "published")
CORRECTIONS = ("holm", "bonferroni")
UNWEIGHTED = ("unit", "constant")
TIE = 1e-7              # relative tolerance for equal probabilities in the exact two-sided tests (as R's fisher.test)
TAIL_STOP = 1e-18       # a tail sum stops when the next term is below this fraction of the sum
EXIT = {"ok": 0, "refused": 1, "failed": 1, "incomplete": 3}


class CompareError(ValueError):
    """Malformed or out-of-range input (exit 2)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _add_plugin_root() -> None:
    root = str(Path(__file__).resolve().parents[3])
    if root not in sys.path:
        sys.path.insert(0, root)


def _applicability():
    _add_plugin_root()
    from core.stats import applicability
    return applicability


def _multiplicity():
    _add_plugin_root()
    from core.stats import multiplicity
    return multiplicity


def _cutflow_module():
    _add_plugin_root()
    from contracts import cutflow
    return cutflow


def _context(operation: str, options: dict):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), options, error=CompareError)


def _routed(options: dict, target: str) -> dict:
    """The options for the target of a route. The overrides were validated against the origin's conditions (an
    unknown name is rejected there), so they belong to the origin and decided the route: they are passed on only for
    conditions the target declares as well. Declarations are passed on unchanged."""
    if not options:
        return options
    names = {c["id"] for c in _applicability().load(ENTRY, target).get("conditions", [])}
    return {**options, "overrides": [o for o in options.get("overrides", []) if o["condition"] in names]}


# ------------------------------------------------------------------------------------------------ exact tests
def _log_comb(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _tail_sum(logpmf, start: int, stop: int, step: int) -> float:
    """sum of exp(logpmf(x)) for x from start towards stop (inclusive) in steps of +-1, stopping once the terms are
    negligible (the pmf decreases monotonically in that direction from start: unimodal distributions)."""
    total, x = 0.0, start
    while (step > 0 and x <= stop) or (step < 0 and x >= stop):
        term = math.exp(logpmf(x))
        total += term
        if term < TAIL_STOP * total:
            break
        x += step
    return total


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided p-value of Fisher's exact test for the 2x2 table [[a, b], [c, d]] (rows: the two samples; columns:
    pass, fail): the sum of the hypergeometric probabilities not above that of the observed table (relative tie
    tolerance 1e-7, as R's fisher.test). Exact, hence conservative: P(p <= alpha) <= alpha under the null."""
    for v in (a, b, c, d):
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise CompareError("the 2x2 table needs non-negative integer counts")
    n1, n2, k = a + b, c + d, a + c
    big = n1 + n2
    lo, hi = max(0, k - n2), min(n1, k)
    if lo == hi:
        return 1.0
    norm = _log_comb(big, k)

    def logpmf(x):
        return _log_comb(n1, x) + _log_comb(n2, k - x) - norm

    mode = min(hi, max(lo, ((n1 + 1) * (k + 1)) // (big + 2)))
    limit = logpmf(a) + TIE
    if a <= mode:   # left tail x <= a; right tail: the first x >= mode with logpmf <= limit (pmf decreases there)
        x_left, lo_r, hi_r = a, max(a + 1, mode), hi + 1   # mode itself when a is the other point of a plateau
        while lo_r < hi_r:
            mid = (lo_r + hi_r) // 2
            if logpmf(mid) <= limit:
                hi_r = mid
            else:
                lo_r = mid + 1
        x_right = lo_r
    else:
        x_right, lo_l, hi_l = a, lo - 1, min(a - 1, mode)
        while lo_l < hi_l:          # last x <= mode with logpmf <= limit (pmf increases on [lo, mode])
            mid = (lo_l + hi_l + 1) // 2
            if logpmf(mid) <= limit:
                lo_l = mid
            else:
                hi_l = mid - 1
        x_left = lo_l
    p = 0.0
    if x_left >= lo:
        p += _tail_sum(logpmf, x_left, lo, -1)
    if x_right <= hi:
        p += _tail_sum(logpmf, x_right, hi, 1)
    return min(1.0, p)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value: min(1, 2 P(X <= min(b, c))), X ~ Binomial(b + c, 1/2); 1 when b + c = 0."""
    for v in (b, c):
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise CompareError("discordant counts must be non-negative integers")
    total = b + c
    small = min(b, c)
    if total == 0 or 2 * small >= total:
        return 1.0
    half = total * math.log(0.5)
    return min(1.0, 2.0 * _tail_sum(lambda x: _log_comb(total, x) + half, small, 0, -1))


def normal_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


# ------------------------------------------------------------------------------------------------ input
def _no_constant(name):
    raise CompareError(f"{name} is not allowed in the input")


def _no_duplicate_keys(pairs):
    keys = [k for k, _ in pairs]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    if dup:
        raise CompareError(f"repeated key(s) in the input: {', '.join(dup)}")
    return dict(pairs)


def _read_document(path: str) -> tuple:
    """(report, view, base_dir) of a cutflow/1 file; a rejected document is an input error."""
    p = Path(path)
    try:
        document = json.loads(p.read_text(encoding="utf-8"), parse_constant=_no_constant,
                              object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise CompareError(f"cannot read {path}: {exc}") from None
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CompareError(f"{path} is not JSON: {exc}") from None
    base = p.resolve().parent
    report, view = _cutflow_module().read_cutflow(document, base)
    if view is None:
        first = [f"{f['code']} at {f['path']}: {f['message']}" for f in report["findings"] if f["severity"] == "error"]
        raise CompareError(f"{path} is not a valid cutflow/1 document (rejected): {'; '.join(first[:3])}")
    return report, view, base


class Side:
    """One sample of one validated cutflow/1 document."""

    def __init__(self, path: str, report: dict, view, base: Path, sample: dict):
        self.path, self.report, self.view, self.base, self.sample = path, report, view, base, sample
        self.name, self.kind, self.weights = sample["name"], sample["kind"], sample["weights"]
        self.unweighted = self.weights in UNWEIGHTED
        self.parent = dict(view.parent)
        self.order = [s["name"] for s in view.steps]
        self._events = None
        self._events_read = False

    # -- per-step numbers
    def form(self, step: str) -> str:
        if step not in self.parent:
            return "not-a-step"
        return self.view.entry(self.sample, step)[0]

    def numbers(self, step: str) -> dict | None:
        """{n, sumw, sumw2, uncertainty} of a counts entry (totals of a binned one), or None."""
        if self.form(step) != "counts":
            return None
        tot = self.view.totals(self.sample, step)
        if tot is None:
            return None
        raw = self.sample["yields"].get(step) or {}
        return {"n": tot.get("n"), "sumw": tot.get("sumw"), "sumw2": tot.get("sumw2"),
                "uncertainty": raw.get("uncertainty")}

    def yield_of(self, step: str):
        """W of a step: n for unit or constant weights; sumw otherwise (published: sumw, else n)."""
        num = self.numbers(step)
        if num is None:
            return None
        if self.unweighted:
            return num["n"]
        return num["sumw"] if num["sumw"] is not None else (num["n"] if self.kind == "published" else None)

    def weight_change(self, step: str) -> bool:
        raw = self.sample["yields"].get(step)
        return isinstance(raw, dict) and "weight_change" in raw

    def path_changes(self, ancestor: str, step: str) -> bool:
        """A weight change declared at any step of the path (ancestor, step]."""
        node = step
        while node is not None and node != ancestor:
            if self.weight_change(node):
                return True
            node = self.parent[node]
        return False

    def weight_product(self, ancestor: str, step: str):
        for wp in self.sample.get("weight_products", []):
            if wp["ancestor"] == ancestor and wp["descendant"] == step:
                return float(wp["value"])
        return None

    # -- event table
    def events(self) -> dict | None:
        """{key tuple: (survival {step: bool}, weight {step: float})} from the event table that contracts/cutflow.py
        checked (sha256, columns, flags, aggregates); None without a checked table."""
        if self._events_read:
            return self._events
        self._events_read = True
        ev = self.sample.get("events")
        derived = (self.report.get("derived") or {}).get(self.name) or {}
        if not ev or not derived.get("event_table_checked"):
            return None
        raw = (self.base / ev["path"]).read_bytes()
        text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
        flags, sw_cols = ev["flag_columns"], ev.get("step_weight_columns", {})
        predicate = ev["flag_semantics"] == "predicate"
        unit = 1.0 if self.weights != "constant" else float(self.sample["weight_value"])
        out = {}
        for row in csv.DictReader(io.StringIO(text, newline="")):
            key = tuple(row[k] for k in ev["key_columns"])
            w0 = float(row[ev["weight_column"]]) if "weight_column" in ev else unit
            surv, wt = {}, {}
            for name in self.order:
                par = self.parent[name]
                if par is None:
                    surv[name], wt[name] = True, w0
                    continue
                v = (row.get(flags[name]) or "").strip() if name in flags else "1"
                surv[name] = (surv[par] and v == "1") if predicate else v == "1"
                wt[name] = float(row[sw_cols[name]]) if name in sw_cols else wt[par]
            out[key] = (surv, wt)
        self._events = out
        return out

    def key_columns(self) -> list | None:
        ev = self.sample.get("events")
        return list(ev["key_columns"]) if ev else None


def _pick(view, wanted: str | None, kinds: tuple, role: str, path: str) -> dict:
    eligible = [s for s in view.samples if s["kind"] in kinds]
    if wanted is not None:
        for s in view.samples:
            if s["name"] == wanted:
                if s["kind"] not in kinds:
                    raise CompareError(f"sample {wanted!r} of {path} is of kind {s['kind']}; {role} needs "
                                       f"{' or '.join(kinds)}" + ("" if "published" in kinds else
                                                                  " (published cutflows: use the published operation)"))
                return s
        raise CompareError(f"{path} has no sample named {wanted!r}")
    if len(eligible) != 1:
        raise CompareError(f"name the {role} sample of {path} ({len(eligible)} samples of kind "
                           f"{' or '.join(kinds)})")
    return eligible[0]


def load_sides(a, kinds_a: tuple, kinds_b: tuple, roles=("A", "B")) -> tuple:
    """The two sides: two samples of one document (--cutflow only) or one sample of each of two (--other)."""
    rep_a, view_a, base_a = _read_document(a.cutflow)
    if a.other:
        rep_b, view_b, base_b = _read_document(a.other)
        sa = _pick(view_a, a.sample_a, kinds_a, roles[0], a.cutflow)
        sb = _pick(view_b, a.sample_b, kinds_b, roles[1], a.other)
        return Side(a.cutflow, rep_a, view_a, base_a, sa), Side(a.other, rep_b, view_b, base_b, sb)
    rep_b, view_b, base_b = rep_a, view_a, base_a
    if a.sample_a is None or a.sample_b is None:
        if kinds_a == kinds_b:
            eligible = [s for s in view_a.samples if s["kind"] in kinds_a]
            if len(eligible) != 2 or a.sample_a or a.sample_b:
                raise CompareError(f"name both samples of {a.cutflow} (--sample-a, --sample-b): it has "
                                   f"{len(eligible)} samples of kind {' or '.join(kinds_a)}")
            sa, sb = eligible
        else:
            sa = _pick(view_a, a.sample_a, kinds_a, roles[0], a.cutflow)
            sb = _pick(view_a, a.sample_b, kinds_b, roles[1], a.cutflow)
    else:
        sa = _pick(view_a, a.sample_a, kinds_a, roles[0], a.cutflow)
        sb = _pick(view_a, a.sample_b, kinds_b, roles[1], a.cutflow)
    if sa["name"] == sb["name"]:
        raise CompareError("the two sides are the same sample")
    return Side(a.cutflow, rep_a, view_a, base_a, sa), Side(a.cutflow, rep_b, view_b, base_b, sb)


def common_steps(sa: Side, sb: Side, wanted: str | None, include_root: bool = False) -> list:
    """Step names of both trees in A's order (same parent name on both sides, else an input error)."""
    for name in sa.order:
        if name in sb.parent and sa.parent[name] != sb.parent[name]:
            raise CompareError(f"step {name!r} has parent {sa.parent[name]!r} in {sa.path} and {sb.parent[name]!r} "
                               f"in {sb.path}: the step trees differ")
    names = [s for s in sa.order if s in sb.parent and (include_root or sa.parent[s] is not None)]
    if wanted:
        chosen = [s.strip() for s in wanted.split(",") if s.strip()]
        unknown = [s for s in chosen if s not in names]
        if unknown:
            raise CompareError(f"--steps names steps not in both trees (or the root): {', '.join(unknown)}")
        names = [s for s in names if s in chosen]
    if not names:
        raise CompareError("no step to compare: the two trees share no step below the root")
    return names


def reference_step(sides: tuple, step: str):
    """The nearest ancestor of step with counts on every side (normally the parent), or None."""
    node = sides[0].parent[step]
    while node is not None:
        if all(s.form(node) == "counts" for s in sides):
            return node
        node = sides[0].parent[node]
    return None


def _not_counts_reason(side: Side, step: str) -> str:
    f = side.form(step)
    return "masked (blinded)" if f == "masked" else f"missing ({f}) in sample {side.name!r}"


# ------------------------------------------------------------------------------------------------ efficiencies
def cross_product(side: Side, ref: str, step: str):
    """(C_ref,step, how): sumw2 of step without a weight change on the path, else the declared weight product, else the
    event table; (None, reason) when none applies."""
    num = side.numbers(step)
    if not side.path_changes(ref, step):
        return (num["sumw2"], "sumw2 of the step (no weight change on the path)") if num["sumw2"] is not None else \
            (None, f"sumw2 missing at {step!r}")
    wp = side.weight_product(ref, step)
    if wp is not None:
        return wp, "declared weight product"
    ev = side.events()
    if ev is not None:
        return math.fsum(w[ref] * w[step] for s, w in ev.values() if s[step]), "event table"
    return None, (f"a weight change on the path ({ref!r}, {step!r}] and neither a weight product for the pair nor an "
                  "event table: C_ab cannot be formed")


def conditional_efficiency(w_k, w_r, c_kk=None, c_rr=None, c_rk=None, unweighted: bool = True) -> dict:
    """eps = W_k / W_r with its variance: binomial eps (1 - eps) / n_r for unit weights; otherwise the delta method
    [C_kk - 2 eps C_rk + eps^2 C_rr] / W_r^2. {eps, variance, n_eff} or {eps: None, reason}."""
    if w_r is None or w_k is None:
        return {"eps": None, "reason": "yield missing"}
    if w_r == 0:
        return {"eps": None, "reason": "undefined: n_parent=0" if unweighted else "undefined: W_parent=0"}
    eps = w_k / w_r
    if unweighted:
        return {"eps": eps, "variance": eps * (1.0 - eps) / w_r, "n_eff": float(w_r), "variance_method": "binomial"}
    if None in (c_kk, c_rr, c_rk):
        return {"eps": eps, "variance": None, "reason": "weight sums for the variance missing"}
    var = (c_kk - 2.0 * eps * c_rk + eps * eps * c_rr) / (w_r * w_r)
    if var < 0:
        return {"eps": eps, "variance": None,
                "reason": f"negative delta-method variance {var!r}: the weight sums are inconsistent"}
    return {"eps": eps, "variance": var, "n_eff": (w_r * w_r / c_rr) if c_rr > 0 else 0.0,
            "variance_method": "delta method"}


def side_efficiency(side: Side, ref: str, step: str) -> dict:
    w_k, w_r = side.yield_of(step), side.yield_of(ref)
    if side.unweighted:
        out = conditional_efficiency(w_k, w_r, unweighted=True)
        out.update({"yield": w_k, "reference_yield": w_r})
        return out
    nk, nr = side.numbers(step), side.numbers(ref)
    c_rk, how = cross_product(side, ref, step)
    out = conditional_efficiency(w_k, w_r, nk["sumw2"], nr["sumw2"], c_rk, unweighted=False)
    out.update({"yield": w_k, "reference_yield": w_r, "cross_product": c_rk, "cross_product_from": how})
    if c_rk is None and out.get("eps") is not None:
        out["reason"] = how
    return out


def published_conditional(y_k, y_r, s_k=None, s_r=None) -> dict:
    """eps_pub = Y_k / Y_r with Var = [s_k^2 (1 - 2 eps) + eps^2 s_r^2] / Y_r^2 from the stated uncertainties taken as
    nested statistical errors (Cov(Y_r, Y_k) = s_k^2); variance 0 and uncertainty_given false without them."""
    out = {"yield": y_k, "reference_yield": y_r, "uncertainty": s_k, "reference_uncertainty": s_r}
    if y_k is None or y_r is None:
        out.update(eps=None, reason="published yield missing")
        return out
    if y_r == 0:
        out.update(eps=None, reason="undefined: published reference yield 0")
        return out
    eps = y_k / y_r
    out["eps"] = eps
    if s_k is None or s_r is None:
        out.update(variance=0.0, uncertainty_given=False)
        return out
    var = (s_k * s_k * (1.0 - 2.0 * eps) + eps * eps * s_r * s_r) / (y_r * y_r)
    out["uncertainty_given"] = True
    if var < 0:
        out.update(variance=None, reason=f"the stated uncertainties ({s_k!r} at the step, {s_r!r} at its reference) "
                                         "are not nested statistical errors: negative variance")
        return out
    out["variance"] = var
    return out


def published_efficiency(side: Side, ref: str, step: str) -> dict:
    return published_conditional(side.yield_of(step), side.yield_of(ref), side.numbers(step)["uncertainty"],
                                 side.numbers(ref)["uncertainty"])


# ------------------------------------------------------------------------------------------------ operations
def compare_step(ea: dict, eb: dict, counts: tuple | None = None) -> dict:
    """The test of one step: Fisher's exact test when counts = (k_A, n_A, k_B, n_B) are given (unit or constant
    weights on both sides), else the normal test of eps_A - eps_B with the summed variances. {difference, test,
    p_value[, z]} or, when the normal test is undefined, {difference, test, reason}."""
    out = {"difference": ea["eps"] - eb["eps"]}
    if counts is not None:
        ka, na, kb, nb = counts
        out.update(test="fisher-exact", p_value=fisher_exact(ka, na - ka, kb, nb - kb))
        return out
    var = ea["variance"] + eb["variance"]
    out["test"] = "normal (delta method)"
    if var <= 0:
        out["reason"] = "both variances are zero (efficiencies 0 or 1): the normal test is undefined"
        return out
    out["z"] = out["difference"] / math.sqrt(var)
    out["p_value"] = normal_two_sided(out["z"])
    return out


def published_verdict(er: dict, ep: dict, tau: float, z: float) -> dict:
    """One step of a published comparison: deviation eps_rec - eps_pub against tau |eps_pub| + z sigma."""
    sigma = math.sqrt(er["variance"] + ep["variance"])
    dev = er["eps"] - ep["eps"]
    allowance = tau * abs(ep["eps"]) + z * sigma
    return {"deviation": dev, "relative_deviation": (dev / ep["eps"]) if ep["eps"] else None, "sigma": sigma,
            "pull": (dev / sigma) if sigma > 0 else None, "allowance": allowance, "agrees": abs(dev) <= allowance}


def allowance_quantile(alpha: float, m: int) -> float:
    """z_{1 - alpha / (2 m)}: the two-sided Bonferroni quantile over m steps."""
    return statistics.NormalDist().inv_cdf(1.0 - alpha / (2 * m))


def _family(rows: list, level: float, correction: str) -> dict:
    tested = [r for r in rows if r.get("p_value") is not None]
    out = {"correction": correction, "level": level, "m": len(tested)}
    if tested:
        mt = _multiplicity()
        ps = [r["p_value"] for r in tested]
        for r, adj, rej in zip(tested, mt.adjust(ps, correction), mt.reject(ps, correction, level)):
            r["adjusted_p"], r["rejected"] = adj, rej
        out["n_rejected"] = sum(r["rejected"] for r in tested)
        out["error_rate"] = mt.ERROR_RATE[correction]
    else:
        out["n_rejected"] = 0
    return out


def _shared_fraction(sa: Side, sb: Side):
    """Shared event keys of two checked tables: (fraction of A's events, fraction of B's events, count); Nones
    without both tables."""
    ea, eb = sa.events(), sb.events()
    if ea is None or eb is None:
        return None, None, None
    if len(sa.key_columns()) != len(sb.key_columns()):
        raise CompareError("the two event tables have different numbers of key columns")
    shared = len(set(ea) & set(eb))
    return (shared / len(ea) if ea else 0.0), (shared / len(eb) if eb else 0.0), shared


def run_stepwise(a, opts):
    ctx = _context("stepwise", opts)
    sa, sb = load_sides(a, ("data", "mc"), ("data", "mc"))
    steps = common_steps(sa, sb, a.steps)
    frac_a, frac_b, shared = _shared_fraction(sa, sb)
    # Pairing is inferred only between samples of the same kind (two frameworks, two data periods, two simulations)
    # and only when most events of BOTH tables are shared: data and simulation are never paired automatically, and a
    # small overlap is not taken as pairs (warned as event-keys-not-paired). Keys cannot show whether equal keys are
    # the same events: two independent same-kind samples keyed by row index ARE paired, silently; the user keeps the
    # unpaired test with an override (holds true, justified).
    if frac_a is None:
        overlap, basis = None, "not checkable: an event table is missing on one side"
    elif sa.kind != sb.kind:
        overlap, basis = None, f"not evaluated: {sa.kind} and {sb.kind} samples are never paired automatically"
    else:
        overlap, basis = min(frac_a, frac_b), "event keys: the smaller of the two shared fractions"
    ctx.check("samples-unpaired", overlap, evidence={"paired_overlap_fraction": overlap, "shared_events": shared,
                                                     "shared_fraction_a": frac_a, "shared_fraction_b": frac_b,
                                                     "basis": basis})
    if ctx.fired.get("samples-unpaired") == "route":
        return _merge(ctx, run_paired(a, _routed(opts, "paired")))
    if frac_a is None:
        ctx.check("samples-independent")
    else:
        ctx.check("event-keys-not-paired", max(frac_a, frac_b),
                  evidence={"shared_events": shared, "shared_fraction_a": frac_a, "shared_fraction_b": frac_b})
    rows, incomplete, ess = [], [], []
    for st in steps:
        row = {"step": st}
        rows.append(row)
        missing = [s for s in (sa, sb) if s.form(st) != "counts"]
        if missing:
            row["reason"] = "; ".join(_not_counts_reason(s, st) for s in missing)
            if any(s.form(st) != "masked" for s in missing):
                incomplete.append(st)
            continue
        ref = reference_step((sa, sb), st)
        if ref is None:
            row["reason"] = "no ancestor with counts on both sides: no conditional efficiency"
            continue
        row["reference_step"] = ref
        ea, eb = side_efficiency(sa, ref, st), side_efficiency(sb, ref, st)
        row["a"], row["b"] = ea, eb
        for s, e in ((sa, ea), (sb, eb)):
            if not s.unweighted and e.get("n_eff") is not None:
                ess.append({"sample": s.name, "step": st, "reference_step": ref, "n_eff": e["n_eff"]})
        if ea.get("eps") is None or eb.get("eps") is None:
            row["reason"] = "; ".join(f"{s.name}: {e['reason']}" for s, e in ((sa, ea), (sb, eb)) if e.get("eps") is None)
            if not all(str(e.get("reason", "")).startswith("undefined") for e in (ea, eb) if e.get("eps") is None):
                incomplete.append(st)
            continue
        if not (sa.unweighted and sb.unweighted) and (ea.get("variance") is None or eb.get("variance") is None):
            row["reason"] = "; ".join(f"{s.name}: {e.get('reason')}" for s, e in ((sa, ea), (sb, eb))
                                      if e.get("variance") is None)
            incomplete.append(st)
            continue
        counts = None
        if sa.unweighted and sb.unweighted:
            counts = (int(sa.yield_of(st)), int(sa.yield_of(ref)), int(sb.yield_of(st)), int(sb.yield_of(ref)))
        row.update(compare_step(ea, eb, counts))
    if ess:
        low = min(ess, key=lambda e: e["n_eff"])
        ctx.check("effective-sample-size", low["n_eff"], evidence={"lowest": low})
    out = {"label": LABEL, "operation": "stepwise", "method": "conditional-efficiency-comparison",
           "compared": "conditional efficiencies eps_k = W_k / W_reference (never cumulative yields)",
           "sides": _sides_info(sa, sb), "steps": rows, "family": _family(rows, a.level, a.correction)}
    if incomplete:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = [f"step {st!r} could not be compared" for st in incomplete]
    return ctx.finish(out)


def run_cumulative(a, opts):
    ctx = _context("cumulative", opts)
    ctx.check("cumulative-steps-correlated", True)
    return _merge(ctx, run_stepwise(a, _routed(opts, "stepwise")))


def run_paired(a, opts):
    ctx = _context("paired", opts)
    sa, sb = load_sides(a, ("data", "mc"), ("data", "mc"))
    steps = common_steps(sa, sb, a.steps)
    ea, eb = sa.events(), sb.events()
    if ea is None or eb is None:
        lacking = [s.name for s, e in ((sa, ea), (sb, eb)) if e is None]
        return ctx.finish({"label": LABEL, "operation": "paired", "method": "paired-conditional-mcnemar",
                           "sides": _sides_info(sa, sb), "incomplete_reasons": ["event-table-missing"],
                           "error": f"the paired test needs checked event tables on both sides (missing: "
                                    f"{', '.join(lacking)})"}, base="incomplete")
    if len(sa.key_columns()) != len(sb.key_columns()):
        raise CompareError("the two event tables have different numbers of key columns")
    matched = sorted(set(ea) & set(eb))
    unmatched = len(ea) + len(eb) - 2 * len(matched)
    total = len(set(ea) | set(eb))
    ctx.check("events-matched", unmatched / total if total else 0.0,
              evidence={"unmatched_events": unmatched, "matched_events": len(matched)})
    ctx.check("event-counts-unweighted", not (sa.unweighted and sb.unweighted),
              evidence={"weights": {sa.name: sa.weights, sb.name: sb.weights}})
    rows = []
    for st in steps:
        ref = sa.parent[st]
        at_risk = [k for k in matched if ea[k][0][ref] and eb[k][0][ref]]
        both = sum(1 for k in at_risk if ea[k][0][st] and eb[k][0][st])
        b = sum(1 for k in at_risk if ea[k][0][st] and not eb[k][0][st])
        c = sum(1 for k in at_risk if eb[k][0][st] and not ea[k][0][st])
        n = len(at_risk)
        row = {"step": st, "reference_step": ref, "at_risk": n, "pass_both": both, "pass_a_only": b,
               "pass_b_only": c, "eps_a": (both + b) / n if n else None, "eps_b": (both + c) / n if n else None,
               "test": "exact McNemar"}
        if n:
            row["p_value"] = mcnemar_exact(b, c)
        else:   # nothing to compare: no p-value, and the step is not counted in the family's m
            row.update(p_value=None, reason="undefined: no matched event passes the reference step in both")
        rows.append(row)
    out = {"label": LABEL, "operation": "paired", "method": "paired-conditional-mcnemar",
           "compared": "conditional pass rates among the events that pass the reference step in both",
           "sides": _sides_info(sa, sb), "matched_events": len(matched), "unmatched_events": unmatched,
           "steps": rows, "family": _family(rows, a.level, a.correction)}
    if not matched:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = ["no event key occurs in both tables: nothing is paired"]
    return ctx.finish(out)


def _tolerance(a) -> dict:
    if a.tolerance_count is None and a.tolerance_fraction is None:
        raise CompareError("a sync needs its pre-registered tolerance: --tolerance-count N and/or "
                           "--tolerance-fraction F")
    if a.tolerance_count is not None and a.tolerance_count < 0:
        raise CompareError("--tolerance-count must be >= 0")
    if a.tolerance_fraction is not None and not (math.isfinite(a.tolerance_fraction) and 0 <= a.tolerance_fraction <= 1):
        raise CompareError("--tolerance-fraction must lie in [0, 1]")
    return {"count": a.tolerance_count, "fraction": a.tolerance_fraction}


def _within(tol: dict, count: float, fraction: float) -> bool:
    return ((tol["count"] is None or count <= tol["count"]) and
            (tol["fraction"] is None or fraction <= tol["fraction"]))


def _key_dict(cols: list, key: tuple) -> dict:
    return dict(zip(cols, key))


def run_sync(a, opts):
    ctx = _context("sync", opts)
    tol = _tolerance(a)
    if a.max_listed < 0:
        raise CompareError("--max-listed must be >= 0")
    sa, sb = load_sides(a, ("data", "mc"), ("data", "mc"))
    steps = common_steps(sa, sb, a.steps, include_root=True)
    ea, eb = sa.events(), sb.events()
    ctx.check("event-keys-available", ea is not None and eb is not None,
              evidence={"event_tables": {sa.name: ea is not None, sb.name: eb is not None}})
    if ctx.fired.get("event-keys-available") == "route":
        return _merge(ctx, run_sync_counts(a, _routed(opts, "sync-counts")))
    cols = sa.key_columns()
    if len(cols) != len(sb.key_columns()):
        raise CompareError("the two event tables have different numbers of key columns")
    keys = sorted(set(ea) | set(eb))
    only_a, only_b = [k for k in keys if k not in eb], [k for k in keys if k not in ea]
    ctx.check("same-input-events", (len(only_a) + len(only_b)) / len(keys) if keys else 0.0,
              evidence={"only_in_a": len(only_a), "only_in_b": len(only_b), "events_in_union": len(keys)})
    never = ({}, {})
    rows = []
    for st in steps:
        both = b = c = 0
        listed = []
        for k in keys:
            pa = (ea.get(k) or never)[0].get(st, False)
            pb = (eb.get(k) or never)[0].get(st, False)
            if pa and pb:
                both += 1
            elif pa or pb:
                if pa:
                    b += 1
                else:
                    c += 1
                if len(listed) < a.max_listed:
                    listed.append({"key": _key_dict(cols, k), "passes": "a-only" if pa else "b-only",
                                   "in_tables": "both" if k in ea and k in eb else ("a" if k in ea else "b")})
        union = both + b + c
        fraction = (b + c) / union if union else 0.0
        rows.append({"step": st, "pass_both": both, "pass_a_only": b, "pass_b_only": c, "discordant": b + c,
                     "discordant_fraction": fraction, "within_tolerance": _within(tol, b + c, fraction),
                     "secondary_mcnemar_p": mcnemar_exact(b, c), "discordant_events": listed,
                     "listed_truncated": (b + c) > len(listed)})
    passed = all(r["within_tolerance"] for r in rows)
    out = {"label": LABEL, "operation": "sync", "method": "framework-sync-discordance",
           "primary_metric": "discordant events b + c per step against the pre-registered tolerance",
           "secondary": "exact McNemar p of b against c: a systematic pass-rate difference only; never a sync verdict",
           "tolerance": tol, "sides": _sides_info(sa, sb), "events_in_union": len(keys),
           "only_in_a": [_key_dict(cols, k) for k in only_a[:a.max_listed]],
           "only_in_b": [_key_dict(cols, k) for k in only_b[:a.max_listed]],
           "steps": rows, "sync_passed": passed,
           "failed_steps": [r["step"] for r in rows if not r["within_tolerance"]]}
    return ctx.finish(out)


def run_sync_counts(a, opts):
    ctx = _context("sync-counts", opts)
    tol = _tolerance(a)
    sa, sb = load_sides(a, ("data", "mc"), ("data", "mc"))
    steps = common_steps(sa, sb, a.steps, include_root=True)
    ctx.check("event-level-agreement-unverified", False)
    rows, incomplete = [], []
    for st in steps:
        na, nb = (sa.numbers(st) or {}).get("n"), (sb.numbers(st) or {}).get("n")
        row = {"step": st, "n_a": na, "n_b": nb}
        rows.append(row)
        if na is None or nb is None:
            row["reason"] = "; ".join(_not_counts_reason(s, st) if s.form(st) != "counts" else
                                      f"n missing in sample {s.name!r}" for s, n in ((sa, na), (sb, nb)) if n is None)
            incomplete.append(st)
            continue
        diff = abs(na - nb)
        frac = diff / max(na, nb) if max(na, nb) else 0.0
        row.update(count_difference=diff, difference_fraction=frac, within_tolerance=_within(tol, diff, frac),
                   discordant_lower_bound=diff)
        wa, wb = (sa.numbers(st) or {}).get("sumw"), (sb.numbers(st) or {}).get("sumw")
        if wa is not None and wb is not None:
            row["sumw_a"], row["sumw_b"] = wa, wb
    judged = [r for r in rows if "within_tolerance" in r]
    out = {"label": LABEL, "operation": "sync-counts", "method": "framework-sync-counts",
           "primary_metric": "|n_A - n_B| per step against the pre-registered tolerance (no statistical errors)",
           "tolerance": tol, "sides": _sides_info(sa, sb), "steps": rows,
           "sync_passed": bool(judged) and not incomplete and all(r["within_tolerance"] for r in judged),
           "failed_steps": [r["step"] for r in judged if not r["within_tolerance"]]}
    if incomplete:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = [f"step {st!r} has no count on both sides" for st in incomplete]
    return ctx.finish(out)


def run_published(a, opts):
    ctx = _context("published", opts)
    tau = a.tolerance_fraction
    if tau is None or not (math.isfinite(tau) and tau >= 0):
        raise CompareError("published needs its pre-registered relative tolerance --tolerance-fraction TAU >= 0")
    if not (math.isfinite(a.alpha) and 0 < a.alpha < 1):
        raise CompareError("--alpha must lie in (0, 1)")
    a.sample_a, a.sample_b = a.recast, a.published
    rec, pub = load_sides(a, ("mc",), ("published",), roles=("recast", "published"))
    steps = common_steps(rec, pub, a.steps)
    rows, usable, incomplete, ess = [], [], [], []
    for st in steps:
        row = {"step": st}
        rows.append(row)
        if pub.form(st) != "counts":
            row["reason"] = f"not in the published cutflow ({pub.form(st)})"
            continue
        if rec.form(st) != "counts":
            row["reason"] = _not_counts_reason(rec, st)
            if rec.form(st) != "masked":
                incomplete.append(st)
            continue
        ref = reference_step((rec, pub), st)
        if ref is None:
            row["reason"] = "no ancestor with counts on both sides: no conditional efficiency"
            continue
        row["reference_step"] = ref
        er, ep = side_efficiency(rec, ref, st), published_efficiency(pub, ref, st)
        row["recast"], row["published"] = er, ep
        if not rec.unweighted and er.get("n_eff") is not None:
            ess.append({"step": st, "reference_step": ref, "n_eff": er["n_eff"]})
        bad = [(n, e) for n, e in (("recast", er), ("published", ep)) if e.get("eps") is None or e.get("variance") is None]
        if bad:
            row["reason"] = "; ".join(f"{n}: {e.get('reason')}" for n, e in bad)
            if not all(str(e.get("reason", "")).startswith("undefined") for _, e in bad):
                incomplete.append(st)
            continue
        usable.append(row)
    m = len(usable)
    z = allowance_quantile(a.alpha, m) if m else None
    for row in usable:
        row.update(published_verdict(row["recast"], row["published"], tau, z))
    given = [r["published"].get("uncertainty_given") for r in usable]
    ctx.check("published-uncertainty-given", all(given) if given else None,
              evidence={"steps_without_uncertainty": [r["step"] for r in usable
                                                       if not r["published"].get("uncertainty_given")]})
    ctx.check("published-uncertainty-statistical")
    if ess:
        low = min(ess, key=lambda e: e["n_eff"])
        ctx.check("effective-sample-size", low["n_eff"], evidence={"lowest": low})
    cumul = []
    top = rec.order[0]
    for st in steps:
        yr, yp, r0, p0 = rec.yield_of(st), pub.yield_of(st), rec.yield_of(top), pub.yield_of(top)
        if None not in (yr, yp, r0, p0) and r0 and p0 and yp:
            cumul.append({"step": st, "ratio_of_cumulative_efficiencies": (yr / r0) / (yp / p0)})
    out = {"label": LABEL, "operation": "published", "method": "published-cutflow-comparison",
           "compared": "conditional efficiencies; allowance tau eps_pub + z_{1-alpha/(2m)} sigma",
           "tolerance_fraction": tau, "alpha": a.alpha, "m": m, "z": z, "sides": _sides_info(rec, pub, ("recast", "published")),
           "source": pub.sample.get("source"), "steps": rows,
           "agrees": all(r["agrees"] for r in usable) if usable else None,
           "disagreeing_steps": [r["step"] for r in usable if not r["agrees"]],
           "cumulative_for_reading": {"note": "not tested: cumulative efficiencies are correlated across steps",
                                      "rows": cumul}}
    reasons = [f"step {st!r} could not be compared" for st in incomplete]
    if not usable:   # nothing was compared: no verdict, never read as a disagreement
        reasons.append("no step could be compared (no step below the root with counts and uncertainties in both "
                       "cutflows): no agreement verdict")
    if reasons:
        out["status"] = "incomplete"
        out["incomplete_reasons"] = reasons
    return ctx.finish(out)


def _sides_info(sa: Side, sb: Side, roles=("a", "b")) -> dict:
    return {r: {"cutflow": s.path, "cutflow_id": s.view.document.get("cutflow_id"), "cutflow_status": s.report["status"],
                "sample": s.name, "kind": s.kind, "weights": s.weights, "status_label": s.sample.get("status_label")}
            for r, s in zip(roles, (sa, sb))}


def _merge(first, second: dict) -> dict:
    """A routed run: the origin's ledger (with its method-switched item) followed by the target's."""
    out = second
    out["assumption_ledger"] = first.ledger() + out.get("assumption_ledger", [])
    if first.warnings:
        out["warnings"] = first.warnings + [w for w in out.get("warnings", []) if w not in first.warnings]
    out["status"] = first.status(out.get("status", "ok"))
    return out


# ------------------------------------------------------------------------------------------------ CLI
def build_parser() -> argparse.ArgumentParser:
    p = _Parser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True, parser_class=_Parser)
    helps = {"stepwise": "conditional efficiencies of two independent samples, step by step (Fisher or delta method)",
             "cumulative": "a comparison of cumulative yields: routes to stepwise",
             "paired": "exact McNemar per step for two selections on the same events (event tables)",
             "sync": "framework synchronization: discordant events per step against a pre-registered tolerance",
             "sync-counts": "framework synchronization from counts only (no statistical errors)",
             "published": "a recast against a published cutflow, with a pre-registered relative tolerance"}
    for name in OPERATIONS:
        g = sub.add_parser(name, help=helps[name], description=helps[name])
        g.add_argument("--cutflow", required=True, help="cutflow/1 JSON document")
        g.add_argument("--other", default=None, help="a second cutflow/1 document holding side B (or the published one)")
        if name == "published":
            g.add_argument("--recast", default=None, help="the recast (mc) sample (default: the only mc sample)")
            g.add_argument("--published", default=None, help="the published sample (default: the only one)")
            g.add_argument("--tolerance-fraction", type=float, required=True,
                           help="pre-registered relative tolerance tau >= 0 on each conditional efficiency")
            g.add_argument("--alpha", type=float, default=0.05, help="level of the statistical allowance (default 0.05)")
        else:
            g.add_argument("--sample-a", default=None, help="sample of side A")
            g.add_argument("--sample-b", default=None, help="sample of side B")
        g.add_argument("--steps", default=None, help="comma-separated step names to compare (default: all shared)")
        if name in ("stepwise", "cumulative", "paired"):
            g.add_argument("--level", type=float, default=0.05, help="familywise level (default 0.05)")
            g.add_argument("--correction", choices=CORRECTIONS, default="holm", help="familywise correction")
        if name in ("sync", "sync-counts"):
            g.add_argument("--tolerance-count", type=int, default=None,
                           help="pre-registered tolerance on the discordant (sync) or count-difference (sync-counts) "
                                "number per step")
            g.add_argument("--tolerance-fraction", type=float, default=None,
                           help="pre-registered tolerance on its fraction per step, in [0, 1]")
            g.add_argument("--max-listed", type=int, default=1000, help="discordant events listed per step")
        _applicability().add_argument(g)
    return p


RUNNERS = {"stepwise": run_stepwise, "cumulative": run_cumulative, "paired": run_paired, "sync": run_sync,
           "sync-counts": run_sync_counts, "published": run_published}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if hasattr(a, "level") and not (math.isfinite(a.level) and 0 < a.level < 1):
        print(json.dumps({"status": "rejected", "error": f"--level must lie in (0, 1), got {a.level}"}))
        return 2
    try:
        ap = _applicability()
        opts = ap.read_options(a.applicability, CompareError)
        for o in opts["overrides"]:     # the pairing threshold is a fraction of events
            if o.get("condition") == "samples-unpaired" and "value" in o and not (
                    isinstance(o["value"], (int, float)) and 0 <= o["value"] <= 1):
                raise CompareError("override of 'samples-unpaired': the threshold is a fraction and must lie in [0, 1]")
        out = RUNNERS[a.command](a, opts)
    except (CompareError, ValueError, KeyError, ZeroDivisionError, OverflowError, OSError) as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    except RuntimeError as exc:  # DeclarationMissing is a RuntimeError
        print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                          "error": str(exc)}))
        return 3
    out.setdefault("status", "ok")
    print(json.dumps(out, indent=1))
    return EXIT.get(out["status"], 1)


if __name__ == "__main__":
    sys.exit(main())
