#!/usr/bin/env python3
"""Correlations between cuts and factorization, from the event table of a cutflow/1 document (hep-statistics SEL-3).
Needs NumPy and SciPy. Reads the document through contracts/cutflow.py (rules CF-01 to CF-15; the event table is
checked there against its sha256 and the stored counts) and builds on efficiency.py (the SEL-1 intervals) and
core/stats/multiplicity.py (the TST-2 corrections). The topic text is hep-measurement's correction-chain.md
("Factorized efficiency"); the command reference is core-stats-commands.md, section "Cut correlations and
factorization".

The cuts are steps of the cutflow (--cuts A,B,... or --step S for every step on the path from the base to S); the base
population is the events passing --base (default the root). Every step between the base and a cut must itself be one
of the cuts, and the event table must give each cut's predicate on every event of the base population (flag_semantics
predicate, no empty flag there): otherwise the run is incomplete (exit 3). Efficiencies use the event weights at the
base step. Unit and constant weights are counted; non-negative and signed weights use weight sums.

n-minus-one   the efficiency of each cut on the events passing all the other cuts, eps_k = W(all) / W(all but k), with
              an interval as in efficiency.py: Wilson (default) or Jeffreys with the Brown-Cai-DasGupta boundary
              modification, Clopper-Pearson, or Wald (only on request, warned); weighted events by the effective-sample-
              size method (signed weights or n_eff below 10 [Proposal] route to bootstrap). A cut whose other cuts pass
              no event has no N-1 efficiency (null, with the reason).
factorization for each pair of cuts A, B (all pairs, or --pairs A:B,...) the 2x2 table in the population (--population
              base, or others: the events passing every other cut): eps_A, eps_B, eps_AB, the correction factor
              C = eps_AB / (eps_A eps_B) = W11 W / (WA WB) with its uncertainty (delta method on log C over the four
              cells, Var(log C) = sum_c g_c^2 S_c with S_c the cell sum of squared weights, independent Poisson cells;
              the interval C exp(+-z sigma)), the odds ratio (unweighted: conditional maximum likelihood with its exact
              interval, and the sample odds ratio; weighted: the sample odds ratio with its delta-method interval) and
              a test of factorization (unweighted: two-sided Fisher exact test; weighted: Wald test of log C = 0).
              Several pairs are corrected for multiple testing (--correction holm by default, at --level 0.05). The
              correction factor and its uncertainty are always reported and are to be included whenever the product
              eps_A eps_B is used; the test only decides whether an extra systematic uncertainty is indicated, and a
              test that does not reject does not show independence.
bootstrap     both of the above from an event-level Poisson(1) bootstrap of the base population (percentile intervals;
              the factorization p-value from the bootstrap distribution of log C around 0); the route target for
              signed weights or a small effective sample size.
overlap       the covariance and correlation matrix of the yields of several regions (--regions, default the region
              steps) from the event flags: Cov(W_r, W_s) = C_rs = sum over events in both of w_r w_s for Poisson event
              counts (data, or initial_count poisson), C_rs - W_r W_s / N for a fixed number N of initial events
              (initial_count fixed). Without an event table this tool cannot run: the Poisson bootstrap of the yields
              (UNC-2) covers that case.

Every operation checks its declared applicability conditions (contracts/tool_contracts/cutflow_factorization.json,
through core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives
overrides and declarations.

Usage: cutflow_factorization.py n-minus-one --cutflow FILE (--cuts A,B,... | --step S) [--sample NAME --base STEP
                                 --cl 0.6827 --method wilson|jeffreys|clopper-pearson|wald --no-boundary-modification
                                 --n-boot 2000 --seed 1]
       cutflow_factorization.py factorization --cutflow FILE (--cuts | --step) [--sample --base --pairs A:B,...
                                 --population base|others --correction holm|bonferroni|sidak|bh|by --level 0.05 --cl
                                 --n-boot 2000 --seed 1]
       cutflow_factorization.py bootstrap --cutflow FILE (--cuts | --step) [--sample --base --pairs --population
                                 --correction --level --cl --n-boot 2000 --seed 1]
       cutflow_factorization.py overlap --cutflow FILE [--sample NAME --regions R1,R2,...]
Exit codes: 0 ok; 1 failed (an applicability condition: the correction factor is not defined); 2 bad input (also a
rejected cutflow/1 document); 3 incomplete (no event table, cumulative flags, predicates not evaluated, or the
applicability declaration missing). Output JSON labelled [General method].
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
import itertools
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
ENTRY = "skills/hep-statistics/scripts/cutflow_factorization.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.6827
FISHER_RTOL = 1e-7   # tables as probable as the observed one within this relative tolerance count (scipy's choice)
CORRECTIONS = ("holm", "bonferroni", "sidak", "bh", "by")
METHODS = ("wilson", "jeffreys", "clopper-pearson", "wald")
WEIGHTED_METHOD = {"wilson": "ess-wilson", "jeffreys": "ess-jeffreys", "wald": "normal"}
CELLS = ("11", "10", "01", "00")


class FactorizationError(ValueError):
    """Malformed or out-of-range input (exit 2)."""


class Incomplete(Exception):
    """The input lacks what the operation needs (exit 3, status incomplete)."""

    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason = reason


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _plugin_root() -> str:
    return str(Path(__file__).resolve().parents[3])


def _import(name: str):
    """A plugin module (core.stats.*, contracts.*), with the plugin root added only if the import needs it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        if _plugin_root() not in sys.path:
            sys.path.insert(0, _plugin_root())
        return importlib.import_module(name)


def _efficiency():
    """The sibling efficiency.py (SEL-1 intervals), loaded from this folder."""
    mod = sys.modules.get("efficiency")
    if mod is None:
        spec = importlib.util.spec_from_file_location("efficiency", Path(__file__).with_name("efficiency.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["efficiency"] = mod
        spec.loader.exec_module(mod)
    return mod


def _applicability():
    return _import("core.stats.applicability")


def _context(operation: str, options: dict):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), options, error=FactorizationError)


def _finite(x):
    """A float for JSON, or None when it is not finite (an unbounded end is null and flagged by the caller)."""
    return float(x) if x is not None and math.isfinite(x) else None


# ------------------------------------------------------------------------------------------------- statistics
def fisher_pvalues(r1: int, c1: int, total: int) -> tuple[int, "np.ndarray"]:
    """Two-sided Fisher exact p-values of every 2x2 table with row sum r1, column sum c1 and total `total`, indexed
    by n11 - lo: (lo, p). A table's p-value is the hypergeometric probability of the tables at most as probable as it
    (within the relative tolerance FISHER_RTOL)."""
    lo, hi = max(0, r1 + c1 - total), min(r1, c1)
    x = np.arange(lo, hi + 1)
    pmf = np.exp(stats.hypergeom.logpmf(x, total, r1, c1))
    order = np.sort(pmf)
    csum = np.cumsum(order)
    idx = np.searchsorted(order, pmf * (1 + FISHER_RTOL), side="right") - 1
    return lo, np.minimum(1.0, csum[idx])


def fisher_pvalue(n11: int, n10: int, n01: int, n00: int) -> float:
    lo, p = fisher_pvalues(n11 + n10, n11 + n01, n11 + n10 + n01 + n00)
    return float(p[n11 - lo])


def correction_factor(w: dict, s: dict, cl: float) -> dict:
    """C = W11 W / (WA WB) and its log-scale delta-method interval from the cell sums w and cell sums of squared
    weights s (independent Poisson cells: Var(W_c) = S_c). For unit weights Var(log C) = 1/n11 - 1/nA - 1/nB +
    2 n11/(nA nB) - 1/N, the same as for a multinomial with N fixed (C is invariant under a common scale)."""
    tot = sum(w[c] for c in CELLS)
    wa, wb = w["11"] + w["10"], w["11"] + w["01"]
    if not (w["11"] > 0 and wa > 0 and wb > 0 and tot > 0):
        return {"value": None, "sigma_log": None, "interval": [None, None],
                "reason": "undefined: W11, WA or WB is not positive"}
    c = w["11"] * tot / (wa * wb)
    g = {"11": 1 / w["11"] + 1 / tot - 1 / wa - 1 / wb, "10": 1 / tot - 1 / wa, "01": 1 / tot - 1 / wb, "00": 1 / tot}
    var = sum(g[k] ** 2 * s[k] for k in CELLS)
    z = float(stats.norm.ppf(0.5 + cl / 2))
    sig = math.sqrt(var) if var > 0 else 0.0
    return {"value": c, "sigma_log": sig, "interval": [c * math.exp(-z * sig), c * math.exp(z * sig)],
            "method": "delta method on log C over the four cells (independent Poisson cells, Var W_c = S_c)"}


def odds_ratio(w: dict, s: dict, counts: dict | None, cl: float) -> dict:
    """Unweighted (counts given): conditional maximum-likelihood odds ratio with its exact (Cornfield) interval, and
    the sample odds ratio. Weighted: the sample odds ratio W11 W00 / (W10 W01) with the delta-method interval on
    its logarithm (Var = sum_c S_c / W_c^2)."""
    num, den = w["11"] * w["00"], w["10"] * w["01"]
    sample = (num / den if den > 0 else (math.inf if num > 0 else None))
    out = {"sample": _finite(sample) if sample is not None else None, "sample_unbounded": sample == math.inf}
    if counts is not None:
        res = stats.contingency.odds_ratio([[counts["11"], counts["10"]], [counts["01"], counts["00"]]],
                                           kind="conditional")
        ci = res.confidence_interval(confidence_level=cl)
        est = float(res.statistic)
        out.update(conditional_mle=(None if math.isnan(est) else _finite(est)), conditional_mle_unbounded=est == math.inf,
                   interval=[_finite(ci.low), _finite(ci.high)], upper_unbounded=ci.high == math.inf,
                   method="conditional maximum likelihood, exact interval (scipy.stats.contingency.odds_ratio)")
        return out
    if all(w[c] > 0 for c in CELLS):
        sig = math.sqrt(sum(s[c] / w[c] ** 2 for c in CELLS))
        z = float(stats.norm.ppf(0.5 + cl / 2))
        out.update(sigma_log=sig, interval=[sample * math.exp(-z * sig), sample * math.exp(z * sig)],
                   method="sample odds ratio of weight sums, delta method on its logarithm")
    else:
        out.update(sigma_log=None, interval=[None, None], method="sample odds ratio of weight sums",
                   reason="undefined interval: a cell weight sum is not positive")
    return out


def table_of(pa, pb, w):
    """Cell sums, cell sums of squared weights and counts of the 2x2 table of boolean arrays pa, pb with weights w."""
    masks = {"11": pa & pb, "10": pa & ~pb, "01": ~pa & pb, "00": ~pa & ~pb}
    return ({k: float(w[m].sum()) for k, m in masks.items()}, {k: float((w[m] ** 2).sum()) for k, m in masks.items()},
            {k: int(m.sum()) for k, m in masks.items()})


def kish(wsum: float, w2sum: float) -> float:
    return wsum ** 2 / w2sum if w2sum > 0 else 0.0


# ------------------------------------------------------------------------------------------------- input
class Selection:
    """The cuts, the base population and the event arrays of one sample of a cutflow/1 document."""

    def __init__(self, doc: dict, view, sample: dict, base_dir: Path):
        self.doc, self.view, self.sample = doc, view, sample
        ev = sample["events"]
        self.events = ev
        self.steps = [st["name"] for st in view.steps]
        self.root = self.steps[0]
        self.parent = dict(view.parent)
        self.predicate = ev["flag_semantics"] == "predicate"
        raw = (base_dir / ev["path"]).read_bytes()
        text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
        if not rows:
            raise Incomplete("event-table-empty", "the event table holds no events")
        flags, sw_cols = ev["flag_columns"], ev.get("step_weight_columns", {})
        self.flagged = set(flags)
        code = {"1": 1, "0": 0, "": -1}
        self.flag = {st: np.array([code[(r.get(flags[st]) or "").strip()] for r in rows], dtype=np.int8)
                     if st in flags else np.ones(len(rows), dtype=np.int8) for st in self.steps[1:]}
        if "weight_column" in ev:
            w0 = np.array([float(r[ev["weight_column"]]) for r in rows])
        else:
            w0 = np.full(len(rows), float(sample.get("weight_value", 1.0)) if sample["weights"] == "constant" else 1.0)
        self.weight = {self.root: w0}
        self.surv = {self.root: np.ones(len(rows), dtype=bool)}
        for st in self.steps[1:]:
            par = self.parent[st]
            self.weight[st] = (np.array([float(r[sw_cols[st]]) for r in rows]) if st in sw_cols else self.weight[par])
            self.surv[st] = (self.surv[par] & (self.flag[st] == 1)) if self.predicate else (self.flag[st] == 1)
        self.unweighted = sample["weights"] in ("unit", "constant")

    def path(self, st: str) -> list:
        out = [st]
        while self.parent[out[-1]] is not None:
            out.append(self.parent[out[-1]])
        return out[::-1]

    def resolve(self, cuts_arg: str | None, step: str | None, base: str | None, minimum: int) -> tuple[str, list]:
        base = base or self.root
        if base not in self.steps:
            raise FactorizationError(f"--base {base!r} is not a step of the cutflow")
        if (cuts_arg is None) == (step is None):
            raise FactorizationError("give exactly one of --cuts and --step")
        if step is not None:
            if step not in self.steps:
                raise FactorizationError(f"--step {step!r} is not a step of the cutflow")
            p = self.path(step)
            if base not in p or base == step:
                raise FactorizationError(f"--step {step!r} is not below --base {base!r}")
            cuts = p[p.index(base) + 1:]
        else:
            cuts = [c.strip() for c in cuts_arg.split(",") if c.strip()]
            if len(set(cuts)) != len(cuts):
                raise FactorizationError("--cuts names a step twice")
        for c in cuts:
            if c not in self.steps:
                raise FactorizationError(f"cut {c!r} is not a step of the cutflow")
            p = self.path(c)
            if base not in p or c == base:
                raise FactorizationError(f"cut {c!r} is not below the base step {base!r}")
            between = p[p.index(base) + 1:-1]
            missing = [b for b in between if b not in cuts]
            if missing:
                raise FactorizationError(f"cut {c!r} lies below {', '.join(missing)}, which must be cuts too (every "
                                         "step between the base and a cut is a cut of the set)")
        unflagged = [c for c in cuts if c not in self.flagged]
        if unflagged:
            raise FactorizationError(f"step(s) {', '.join(unflagged)} have no flag column in the event table (not "
                                     "applicable): they cannot be cuts")
        if len(cuts) < minimum:
            raise FactorizationError(f"this operation needs at least {minimum} cut(s), got {len(cuts)}")
        return base, cuts

    def predicates(self, base: str, cuts: list) -> tuple["np.ndarray", "np.ndarray"]:
        """(P, w): P[k] the predicate of cut k on the events of the base population, w their weights at the base."""
        if not self.predicate:
            raise Incomplete("cumulative-flags", "the event table has cumulative flags: the predicate of a cut is "
                                                 "unknown for events that failed an earlier cut; give predicate flags")
        sel = self.surv[base]
        unknown = {c: int(np.count_nonzero(self.flag[c][sel] < 0)) for c in cuts}
        bad = {c: n for c, n in unknown.items() if n}
        if bad:
            raise Incomplete("predicates-not-evaluated",
                             "predicates are empty for events of the base population (" +
                             ", ".join(f"{c}: {n}" for c, n in bad.items()) + "); every cut's predicate must be "
                             "evaluated on every event of the base population")
        return np.array([self.flag[c][sel] == 1 for c in cuts]), self.weight[base][sel]

    def weight_changes(self, cuts: list) -> list:
        return [c for c in cuts if isinstance(self.sample["yields"].get(c), dict)
                and "weight_change" in self.sample["yields"][c]]


def load(path: str, sample_name: str | None):
    """(document, view, sample, selection) of a cutflow/1 file; rejected documents raise FactorizationError."""
    cutflow = _import("contracts.cutflow")
    p = Path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"), parse_constant=_no_constant)
    except OSError as exc:
        raise FactorizationError(f"cannot read {path}: {exc}") from None
    except (UnicodeDecodeError, ValueError) as exc:
        raise FactorizationError(f"{path} is not JSON: {exc}") from None
    report, view = cutflow.read_cutflow(doc, p.resolve().parent)
    if view is None:
        first = next((f for f in report["findings"] if f["severity"] == "error"), {"code": "?", "message": "rejected"})
        raise FactorizationError(f"the cutflow/1 document is rejected ({first['code']}: {first['message']})")
    if sample_name is None:
        with_events = [s for s in view.samples if s.get("events")]
        if len(view.samples) == 1:
            sample = view.samples[0]
        elif len(with_events) == 1:
            sample = with_events[0]
        else:
            raise FactorizationError("the document has several samples: name one with --sample")
    else:
        found = [s for s in view.samples if s["name"] == sample_name]
        if not found:
            raise FactorizationError(f"--sample {sample_name!r} is not a sample of the document")
        sample = found[0]
    if not sample.get("events"):
        raise Incomplete("no-event-table", f"sample {sample['name']!r} has no event table: correlations between cuts "
                                           "need event-level pass flags (without them, or across analyses, use the "
                                           "Poisson bootstrap of the yields, UNC-2)")
    if not report["derived"].get(sample["name"], {}).get("event_table_checked"):
        reasons = [f["message"] for f in report["findings"] if f["severity"] == "unresolved"]
        raise Incomplete("event-table-not-read", "the event table was not read by the cutflow/1 validator: " +
                         ("; ".join(reasons) or "unknown reason"))
    return doc, view, sample, Selection(doc, view, sample, p.resolve().parent), report


def _no_constant(name):
    raise FactorizationError(f"{name} is not allowed in the input")


# ------------------------------------------------------------------------------------------------- computations
def n_minus_one(cuts: list, pred, w, unweighted: bool, cl: float, method: str, modified: bool) -> list:
    eff = _efficiency()
    allp = pred.all(axis=0)
    rows = []
    for k, cut in enumerate(cuts):
        others = np.delete(pred, k, axis=0).all(axis=0) if len(cuts) > 1 else np.ones(pred.shape[1], dtype=bool)
        row = {"cut": cut, "events_passing_others": int(others.sum()), "events_passing_all": int(allp.sum())}
        if unweighted:
            n_den, n_num = int(others.sum()), int(allp.sum())
            if n_den == 0:
                row.update(estimate=None, interval=[None, None], reason="undefined: no event passes the other cuts")
            else:
                iv = eff.interval(n_num, n_den, cl, method, modified)
                row.update(estimate=iv["estimate"], interval=iv["interval"], method=method,
                           boundary_modification=iv["boundary_modification"])
                if "one_sided" in iv:
                    row["one_sided"] = iv["one_sided"]
        else:
            wd = w[others]
            row.update(sum_w_others=float(wd.sum()), sum_w_all=float(w[allp].sum()))
            if wd.size == 0 or not wd.sum() > 0:
                row.update(estimate=None, interval=[None, None], n_eff=0.0,
                           reason="undefined: the events passing the other cuts have no positive total weight")
            else:
                r = eff.weighted(allp[others], wd, cl, WEIGHTED_METHOD[method])
                row.update(estimate=r["estimate"], interval=r["interval"], n_eff=r["n_eff"], method=r["method"],
                           method_note=r["method_note"], all_weights_positive=r["all_weights_positive"])
        rows.append(row)
    return rows


def pair_list(cuts: list, pairs_arg: str | None) -> list:
    if not pairs_arg:
        return list(itertools.combinations(cuts, 2))
    out = []
    for item in pairs_arg.split(","):
        a, sep, b = item.strip().partition(":")
        if not sep or a not in cuts or b not in cuts or a == b:
            raise FactorizationError(f"--pairs item {item!r}: give A:B with two different cuts of the set")
        if (a, b) in out or (b, a) in out:
            raise FactorizationError(f"--pairs names the pair {a}:{b} twice")
        out.append((a, b))
    return out


def population(cuts, pred, a, b, mode):
    if mode == "base" or len(cuts) == 2:
        return np.ones(pred.shape[1], dtype=bool)
    rest = [k for k, c in enumerate(cuts) if c not in (a, b)]
    return pred[rest].all(axis=0)


def factorization_pairs(cuts, pred, w, pairs, unweighted, cl, mode) -> list:
    rows = []
    for a, b in pairs:
        pop = population(cuts, pred, a, b, mode)
        pa, pb, wp = pred[cuts.index(a)][pop], pred[cuts.index(b)][pop], w[pop]
        cw, cs, cn = table_of(pa, pb, wp)
        tot = sum(cw.values())
        wa, wb = cw["11"] + cw["10"], cw["11"] + cw["01"]
        cf = correction_factor(cw, cs, cl)
        row = {"pair": [a, b], "population": mode, "counts": cn,
               "eps_A": wa / tot if tot > 0 else None, "eps_B": wb / tot if tot > 0 else None,
               "eps_AB": cw["11"] / tot if tot > 0 else None,
               "correction_factor": cf, "odds_ratio": odds_ratio(cw, cs, cn if unweighted else None, cl)}
        row["product_eps_A_eps_B"] = (row["eps_A"] * row["eps_B"] if tot > 0 else None)
        if not unweighted:
            row["weight_sums"], row["weight_squares"] = cw, cs
            row["cell_n_eff_kish"] = {k: kish(cw[k], cs[k]) for k in CELLS}
        if cf["value"] is None:
            row["test"] = {"method": ("two-sided Fisher exact test (conditional on the margins)" if unweighted else
                                      "Wald test of log C = 0 (weighted events)"), "p_value": None,
                           "reason": "undefined: the correction factor is not defined, so no decision is reported"}
        elif unweighted:
            row["test"] = {"method": "two-sided Fisher exact test (conditional on the margins)",
                           "p_value": fisher_pvalue(cn["11"], cn["10"], cn["01"], cn["00"])}
        elif cf["value"] is not None and cf["sigma_log"] > 0:
            zval = math.log(cf["value"]) / cf["sigma_log"]
            row["test"] = {"method": "Wald test of log C = 0 (delta-method sigma; weighted events)", "z": zval,
                           "p_value": float(2 * stats.norm.sf(abs(zval)))}
        else:
            row["test"] = {"method": "Wald test of log C = 0 (weighted events)", "p_value": None,
                           "reason": "undefined: the correction factor or its uncertainty is not defined"}
        rows.append(row)
    return rows


def apply_family(rows: list, correction: str, level: float) -> dict:
    mult = _import("core.stats.multiplicity")
    tested = [i for i, r in enumerate(rows) if r["test"].get("p_value") is not None]
    ps = [rows[i]["test"]["p_value"] for i in tested]
    m = len(ps)
    adj = mult.adjust(ps, correction) if m else []
    rej = mult.reject(ps, correction, level) if m else []
    for j, i in enumerate(tested):
        rows[i]["test"].update(adjusted_p_value=adj[j], rejects_factorization=bool(rej[j]))
    for r in rows:
        t = r["test"]
        rejected = t.get("rejects_factorization")
        r["extra_systematic_indicated"] = rejected
        r["interpretation"] = (
            "factorization rejected: include the correction factor with its uncertainty, and an extra systematic "
            "uncertainty for the non-factorization (its size is the analysis' choice, hep-measurement)" if rejected else
            "not rejected: include the correction factor with its uncertainty; this does not show that the cuts are "
            "independent (low power at small counts)" if rejected is False else
            "no test: the correction factor is not defined")
    return {"pairs_tested": m, "correction": correction if m > 1 else "none (one pair)", "level": level,
            "error_rate": mult.ERROR_RATE[correction] if m > 1 else "per-test",
            "note": "several pairs at once are corrected for multiple testing; a single pair is tested at the level"}


def bootstrap(cuts, pred, w, pairs, cl, mode, n_boot: int, seed: int) -> dict:
    _check_n_boot(n_boot)
    rng = np.random.default_rng(seed)
    allp = pred.all(axis=0)
    others = [np.delete(pred, k, axis=0).all(axis=0) if len(cuts) > 1 else np.ones(pred.shape[1], dtype=bool)
              for k in range(len(cuts))]
    nm1 = [[] for _ in cuts]
    pops = [population(cuts, pred, a, b, mode) for a, b in pairs]
    logc = [[] for _ in pairs]
    lor = [[] for _ in pairs]
    undefined = [0] * len(pairs)
    for start in range(0, n_boot, 100):
        reps = rng.poisson(1.0, size=(min(100, n_boot - start), pred.shape[1])) * w
        for k in range(len(cuts)):
            den = reps @ others[k]
            num = reps @ (others[k] & allp)
            ok = den > 0
            nm1[k].extend((num[ok] / den[ok]).tolist())
        for j, (a, b) in enumerate(pairs):
            pa, pb, pop = pred[cuts.index(a)], pred[cuts.index(b)], pops[j]
            cell = {"11": pop & pa & pb, "10": pop & pa & ~pb, "01": pop & ~pa & pb, "00": pop & ~pa & ~pb}
            sums = {k: reps @ m for k, m in cell.items()}
            tot = sums["11"] + sums["10"] + sums["01"] + sums["00"]
            wa, wb = sums["11"] + sums["10"], sums["11"] + sums["01"]
            ok = (sums["11"] > 0) & (wa > 0) & (wb > 0) & (tot > 0)
            undefined[j] += int(np.count_nonzero(~ok))
            logc[j].extend(np.log(sums["11"][ok] * tot[ok] / (wa[ok] * wb[ok])).tolist())
            okr = ok & (sums["10"] > 0) & (sums["01"] > 0) & (sums["00"] > 0)
            lor[j].extend(np.log(sums["11"][okr] * sums["00"][okr] / (sums["10"][okr] * sums["01"][okr])).tolist())
    a_ = 1 - cl

    def pct(vals, log=False):
        if len(vals) < 2:
            return [None, None]
        lo, hi = np.quantile(vals, a_ / 2), np.quantile(vals, 1 - a_ / 2)
        return [float(np.exp(lo)), float(np.exp(hi))] if log else [float(lo), float(hi)]

    nrows = [{"cut": c, "interval": pct(v), "replicates_used": len(v),
              "standard_error": float(np.std(v, ddof=1)) if len(v) > 1 else None} for c, v in zip(cuts, nm1)]
    prow = []
    for j, (a, b) in enumerate(pairs):
        v = np.asarray(logc[j])
        if v.size:
            k = int(min(np.count_nonzero(v <= 0), np.count_nonzero(v >= 0)))
            p = min(1.0, 2 * (k + 1) / (v.size + 1))
        else:
            p = None
        prow.append({"pair": [a, b], "correction_factor_interval": pct(v, log=True),
                     "odds_ratio_interval": pct(lor[j], log=True), "replicates_undefined": undefined[j],
                     "test": {"method": "bootstrap test of log C = 0: p = min(1, 2 (k + 1) / (B + 1)), k the replicates "
                                        "on the smaller side of 0", "p_value": p}})
    return {"n_minus_one": nrows, "pairs": prow,
            "bootstrap": {"replicates": n_boot, "seed": seed, "kind": "event-level Poisson(1), percentile intervals",
                          "undefined_fraction": (max(undefined) / n_boot) if pairs else 0.0}}


def overlap_covariance(sel: Selection, regions: list) -> dict:
    surv = [sel.surv[r] for r in regions]
    wts = [np.where(s, sel.weight[r], 0.0) for s, r in zip(surv, regions)]
    k = len(regions)
    yields = [float(x.sum()) for x in wts]
    counts = [int(s.sum()) for s in surv]
    prod = [[float(np.dot(wts[i], wts[j])) for j in range(k)] for i in range(k)]
    shared = [[int(np.count_nonzero(surv[i] & surv[j])) for j in range(k)] for i in range(k)]
    fixed = sel.sample.get("initial_count") == "fixed" and sel.sample["kind"] != "data"
    n0 = int(sel.surv[sel.root].sum())
    cov = [[prod[i][j] - (yields[i] * yields[j] / n0 if fixed else 0.0) for j in range(k)] for i in range(k)]
    corr = [[(cov[i][j] / math.sqrt(cov[i][i] * cov[j][j]) if cov[i][i] > 0 and cov[j][j] > 0 else None)
             for j in range(k)] for i in range(k)]
    return {"regions": regions, "yields": yields, "events": counts, "shared_events": shared, "weight_products": prod,
            "covariance": cov, "correlation": corr, "initial_events": n0,
            "count_model": "fixed" if fixed else "poisson",
            "formula": ("Cov(W_r, W_s) = C_rs - W_r W_s / N (fixed number N of initial events)" if fixed else
                        "Cov(W_r, W_s) = C_rs = sum over events in both of w_r w_s (Poisson event counts)"),
            "variances_positive": all(cov[i][i] > 0 for i in range(k))}


# ------------------------------------------------------------------------------------------------- driver
def _base_out(op, doc, sample, sel, base=None, cuts=None):
    out = {"label": LABEL, "operation": op, "cutflow_id": doc.get("cutflow_id"), "sample": sample["name"],
           "weights": sample["weights"], "flag_semantics": sel.events["flag_semantics"]}
    if base is not None:
        out.update(base=base, cuts=cuts, events_in_base=int(sel.surv[base].sum()))
    return out


def _merge(first, second):
    """A routed run: the origin's ledger (with its method-switched item) followed by the target's."""
    out = second
    out["assumption_ledger"] = first.ledger() + out.get("assumption_ledger", [])
    if first.warnings:
        out["warnings"] = first.warnings + [w for w in out.get("warnings", []) if w not in first.warnings]
    out["status"] = first.status(out.get("status", "ok"))
    return out


def _weight_conditions(ctx, sel, cuts, w, n_eff_min):
    changed = sel.weight_changes(cuts)
    ctx.check("weights-at-base", not changed, evidence={"cuts_with_weight_change": changed},
              message=(f"the efficiencies use the event weights at the base step; the weight change declared at "
                       f"{', '.join(changed)} is not applied" if changed else None))
    if sel.unweighted:
        return False
    ctx.check("event-weights-positive", bool(np.all(w > 0)))
    if "event-weights-positive" not in ctx.fired:
        ctx.check("effective-sample-size", n_eff_min)
    return ctx.fired.get("event-weights-positive") == "route" or ctx.fired.get("effective-sample-size") == "route"


def _check_n_boot(n_boot) -> None:
    if isinstance(n_boot, bool) or not isinstance(n_boot, int) or n_boot < 100:
        raise FactorizationError(f"--n-boot must be an integer >= 100, got {n_boot}")


def run_n_minus_one(a, opts, loaded=None):
    _check_n_boot(a.n_boot)
    ctx = _context("n-minus-one", opts)
    doc, view, sample, sel, _ = loaded or load(a.cutflow, a.sample)
    base, cuts = sel.resolve(a.cuts, a.step, a.base, 1)
    pred, w = sel.predicates(base, cuts)
    if not sel.unweighted and a.method == "clopper-pearson":
        raise FactorizationError("clopper-pearson needs unweighted counts; weighted events use wilson, jeffreys or wald")
    ctx.check("wald-requested", a.method == "wald")
    rows = n_minus_one(cuts, pred, w, sel.unweighted, a.cl, a.method, not a.no_boundary_modification)
    n_eff = min([r.get("n_eff", math.inf) for r in rows] or [math.inf])
    if _weight_conditions(ctx, sel, cuts, w, n_eff):
        return _merge(ctx, run_bootstrap(a, opts, (doc, view, sample, sel, None)))
    undefined = [r["cut"] for r in rows if r["estimate"] is None]
    ctx.check("denominators-nonempty", not undefined, evidence={"undefined": undefined})
    out = _base_out("n-minus-one", doc, sample, sel, base, cuts)
    out.update(cl=a.cl, n_minus_one=rows,
               definition="eps_k = W(events passing every cut) / W(events passing every cut except k), in the base "
                          "population")
    return ctx.finish(out)


def run_factorization(a, opts, loaded=None):
    _check_n_boot(a.n_boot)
    ctx = _context("factorization", opts)
    doc, view, sample, sel, _ = loaded or load(a.cutflow, a.sample)
    base, cuts = sel.resolve(a.cuts, a.step, a.base, 2)
    pred, w = sel.predicates(base, cuts)
    pairs = pair_list(cuts, a.pairs)
    rows = factorization_pairs(cuts, pred, w, pairs, sel.unweighted, a.cl, a.population)
    n_eff = min([min(r["cell_n_eff_kish"].values()) for r in rows if "cell_n_eff_kish" in r] or [math.inf])
    if _weight_conditions(ctx, sel, cuts, w, n_eff):
        return _merge(ctx, run_bootstrap(a, opts, (doc, view, sample, sel, None)))
    if sel.unweighted:
        ctx.check("delta-interval-counts", min(min(r["counts"].values()) for r in rows))
    undefined = [r["pair"] for r in rows if r["correction_factor"]["value"] is None]
    family = apply_family(rows, a.correction, a.level)
    out = _base_out("factorization", doc, sample, sel, base, cuts)
    out.update(cl=a.cl, pairs=rows, family=family,
               definition="C = eps_AB / (eps_A eps_B) = W11 W / (WA WB) in the population; eps_AB = C eps_A eps_B",
               statement="the correction factor and its uncertainty are always included when the product is used; "
                         "the test decides only whether an extra systematic uncertainty is needed")
    ctx.check("correction-factor-defined", not undefined, evidence={"undefined_pairs": undefined})
    return ctx.finish(out)


def run_bootstrap(a, opts, loaded=None):
    ctx = _context("bootstrap", opts)
    doc, view, sample, sel, _ = loaded or load(a.cutflow, a.sample)
    with_pairs = getattr(a, "command", "") in ("factorization", "bootstrap")  # routed from n-minus-one: no pairs
    base, cuts = sel.resolve(a.cuts, a.step, a.base, 2 if with_pairs else 1)
    pred, w = sel.predicates(base, cuts)
    pairs = pair_list(cuts, a.pairs) if with_pairs else []
    mode = getattr(a, "population", "base")
    res = bootstrap(cuts, pred, w, pairs, a.cl, mode, a.n_boot, a.seed)
    allp = pred.all(axis=0)
    for k, row in enumerate(res["n_minus_one"]):
        others = np.delete(pred, k, axis=0).all(axis=0) if len(cuts) > 1 else np.ones(pred.shape[1], dtype=bool)
        den = float(w[others].sum())
        row["estimate"] = float(w[others & allp].sum()) / den if den != 0 else None
    outside = [row["cut"] for row in res["n_minus_one"] if not _inside(row["estimate"], row["interval"])]
    undefined = []
    for j, (pa_, pb_) in enumerate(pairs):
        pop = population(cuts, pred, pa_, pb_, mode)
        cw, cs, cn = table_of(pred[cuts.index(pa_)][pop], pred[cuts.index(pb_)][pop], w[pop])
        prow = res["pairs"][j]
        prow["correction_factor"] = correction_factor(cw, cs, a.cl)["value"]
        prow["counts"] = cn
        if prow["correction_factor"] is None:
            undefined.append([pa_, pb_])
            prow["test"] = {"method": prow["test"]["method"], "p_value": None,
                            "reason": "undefined: the correction factor of the observed events is not defined"}
    if pairs:
        family = apply_family(res["pairs"], getattr(a, "correction", "holm"), getattr(a, "level", 0.05))
        res["family"] = family
    ctx.check("bootstrap-replicates", a.n_boot)
    ctx.check("bootstrap-defined-fraction", res["bootstrap"]["undefined_fraction"])
    ctx.check("estimates-inside-intervals", not outside, evidence={"cuts": outside},
              message=(f"the N-1 estimate of {', '.join(outside)} lies outside [0, 1] or outside its percentile "
                       "interval (signed weights): not a usable efficiency" if outside else None))
    out = _base_out("bootstrap", doc, sample, sel, base, cuts)
    out.update(cl=a.cl, **res)
    if pairs:
        ctx.check("correction-factor-defined", not undefined, evidence={"undefined_pairs": undefined})
    return ctx.finish(out)


def _inside(estimate, interval) -> bool:
    """An N-1 estimate is usable when it is in [0, 1] and inside its percentile interval."""
    if estimate is None:
        return True  # reported as null; no value to judge
    lo, hi = interval
    return 0.0 <= estimate <= 1.0 and (lo is None or lo <= estimate <= hi)


def run_overlap(a, opts, loaded=None):
    ctx = _context("overlap", opts)
    doc, view, sample, sel, _ = loaded or load(a.cutflow, a.sample)
    regions = ([r.strip() for r in a.regions.split(",") if r.strip()] if a.regions else view.regions())
    for r in regions:
        if r not in sel.steps or r == sel.root:
            raise FactorizationError(f"region {r!r} is not a non-root step of the cutflow")
        if r not in sel.flagged:
            raise FactorizationError(f"region {r!r} has no flag column in the event table (not applicable): it "
                                     "cannot be a region")
    if len(set(regions)) != len(regions) or len(regions) < 2:
        raise FactorizationError("give at least two different regions")
    res = overlap_covariance(sel, regions)
    declared = sample["kind"] == "data" or sample.get("initial_count") in ("fixed", "poisson")
    ctx.check("count-model-declared", declared, evidence={"initial_count": sample.get("initial_count"),
                                                         "kind": sample["kind"], "used": res["count_model"]})
    ctx.check("variances-positive", res["variances_positive"])
    out = _base_out("overlap", doc, sample, sel)
    out.update(res)
    return ctx.finish(out)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    for name in ("n-minus-one", "factorization", "bootstrap", "overlap"):
        p = sub.add_parser(name)
        p.add_argument("--cutflow", required=True)
        p.add_argument("--sample", default=None)
        if name == "overlap":
            p.add_argument("--regions", default=None)
        else:
            p.add_argument("--cuts", default=None)
            p.add_argument("--step", default=None)
            p.add_argument("--base", default=None)
            p.add_argument("--cl", type=float, default=DEFAULT_CL)
            p.add_argument("--n-boot", type=int, default=2000)
            p.add_argument("--seed", type=int, default=1)
        if name == "n-minus-one":
            p.add_argument("--method", choices=METHODS, default="wilson")
            p.add_argument("--no-boundary-modification", action="store_true")
        if name in ("factorization", "bootstrap"):
            p.add_argument("--pairs", default=None)
            p.add_argument("--population", choices=("base", "others"), default="base")
            p.add_argument("--correction", choices=CORRECTIONS, default="holm")
            p.add_argument("--level", type=float, default=0.05)
        _applicability().add_argument(p)
    return ap


RUNNERS = {"n-minus-one": run_n_minus_one, "factorization": run_factorization, "bootstrap": run_bootstrap,
           "overlap": run_overlap}
EXIT = {"ok": 0, "refused": 1, "failed": 1, "incomplete": 3}


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    if np is None:
        print(json.dumps({"status": "rejected", "error": "NumPy and SciPy are required"}))
        return 2
    for name in ("cl", "level"):
        v = getattr(a, name, None)
        if v is not None and not (0 < v < 1):  # also refuses NaN
            print(json.dumps({"status": "rejected", "error": f"--{name} must lie in (0, 1), got {v}"}))
            return 2
    try:
        opts = _applicability().read_options(a.applicability, FactorizationError)
        out = RUNNERS[a.command](a, opts)
    except ImportError as exc:  # pragma: no cover
        print(json.dumps({"status": "rejected", "error": f"cannot import a plugin module: {exc}"}))
        return 2
    except Incomplete as exc:
        print(json.dumps({"status": "incomplete", "incomplete_reasons": [exc.reason], "error": str(exc)}))
        return 3
    except (FactorizationError, ValueError, KeyError, ZeroDivisionError, OverflowError) as exc:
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
