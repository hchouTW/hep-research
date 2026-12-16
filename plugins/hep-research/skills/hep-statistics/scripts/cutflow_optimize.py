#!/usr/bin/env python3
"""Statistics of cut optimization on cutflow/1 documents (hep-statistics SEL-4): figures of merit of candidate
selections, the choice among them, and the control of the optimization bias. Needs NumPy. The search over cut values
itself may be run elsewhere (hep-computing, hep-ml); the candidates are steps of the cutflow (for a 1D scan a nested
chain x > c1 > c2 ..., in scan order), read through contracts/cutflow.py.

scan                figures of merit of every candidate from the weighted yields s (signal samples) and b (background
                    samples, plus --data-sample counts used as a data-driven background), each with its MC statistical
                    error (delta method from sumw2): s/sqrt(b), s/sqrt(s+b), the Asimov significance Z_A (Cowan et al.
                    2011, eq. 97; with --sigma-b-rel the background-uncertainty form of sensitivity_and_gof.py
                    asimov-z), the Punzi figure eps/(a/2 + sqrt(b)) (expected_bands.py punzi_fom; eps = s over the
                    signal yield at --efficiency-denominator, default the root step) and the median expected CLs upper
                    limit on the signal strength (exact enumeration of expected_bands.py for a known background,
                    poisson_diagnostics.py cls-limit with --sigma-b-rel). The best candidate by --fom (asimov-z
                    default, s-over-sqrt-s-plus-b, punzi, expected-limit), optionally after a running mean over
                    --smooth candidates (ordered scans), and the plateau: the contiguous candidates around the best whose
                    figure is within --plateau of it (--choose plateau takes its middle candidate). With two or more
                    candidates the choice is evaluated on the sample it was made on: biased upward (the figure and s
                    up, b down). The output then carries "optimization_label": "optimization-biased" (an artifact
                    label, unresolved at the publication gate) unless a completed holdout output of the same cutflow
                    document, candidates and choice procedure (raw JSON or the artifact result_artifact.py writes from
                    it; _verify_bias_evidence; a guard against mistakes, not forgery) is attached as
                    --applicability evidence {"for": "optimization-bias", "ref", "sha256"} (ref relative to the
                    --applicability file's folder, else to the working directory); other evidence for
                    optimization-bias (a calibrate output, another cutflow, other candidates, an unreadable file or a
                    hash mismatch) is rejected (exit 2). The scan's own chosen figure stays the same-sample number
                    (evaluation same-sample); the held-out value is in the evidence. --optimized-elsewhere marks a
                    single candidate that was chosen on the same sample by another tool; no evidence is accepted with
                    it (a holdout here repeats no choice), and a holdout of a single candidate is never evidence. So
                    these scans always keep optimization-biased: --optimized-elsewhere, --smooth, --choose plateau,
                    --fom expected-limit (holdout does not support it), and scan-s-over-sqrt-b when it is not routed
                    (holdout has no s/sqrt(b) figure). The MC error of the signal
                    efficiency and of the Punzi figure uses the binomial form (passing and failing events of the
                    denominator step, Var(eps) = [(1 - eps)^2 sumw2_pass + eps^2 sumw2_fail] / W^2, sumw2_fail taken
                    as sumw2(denominator) - sumw2(candidate)) where the denominator is an ancestor of the candidate and
                    no weight_change is declared on the path; otherwise, or when that difference is negative, the
                    denominator is treated as fixed (Var(eps) = sumw2_pass / W^2; signal_efficiency_error_form says
                    which, and why; it can understate the error when a few heavy failing events dominate the
                    denominator's variance).
scan-s-over-sqrt-b  the same choice by s/sqrt(b), valid only when s << b and b >> 1 (at b = 100, s = 100 it gives 10 where
                    Z_A is 8.8; at b = 1, s = 10 it gives 10 where Z_A is 5.7): when the smallest b over the candidates
                    is below 10 [Proposal] or the largest s/b above 0.1 [Proposal], the run is routed in-process to scan
                    with the Asimov significance (method switched).
holdout             the optimization repeated with events split into --folds K folds by a hash of the event keys and
                    --split-seed (needs the event tables): for each fold, the choice made on the other folds (yields
                    scaled by K/(K-1)) is evaluated on that fold (scaled by K). --single-split evaluates fold 0 only (a
                    classic held-out sample); otherwise K-fold cross-validation (the mean over folds). The held-out
                    estimate has no optimization bias; the same-sample value is printed beside it. It estimates the
                    performance of the procedure (a choice made on (K-1)/K of the events, or half of them), not the
                    value of the full-sample choice. The event key is the event table's key_columns; without them it
                    is the row index, and the folds then depend on the row order (fold_keys says which).
calibrate           full-procedure calibration (the selection-variant mechanism of global_significance.py, with the
                    overlap of the candidates kept by resampling events): --n-boot Poisson(1) bootstrap replicates of
                    every event table, the optimization repeated inside each; the bootstrap optimism of the figure and
                    of s and b, E[F_r(c_r) - F(c_r)], is subtracted from the same-sample value. This plain bootstrap
                    estimate is approximate and under-corrects (the replicates share the sample's noise: in the
                    SEL-4 review probe it removed about 55-60% of the bias of s and b and left Z_A +0.8% of a +2.7%
                    bias), and for Z_A it also contains the plug-in bias of the non-linear figure under resampling;
                    so the calibrate output is not evidence that lifts optimization-biased (attach holdout). The
                    bootstrap distribution of the chosen candidate gives the uncertainty of the location of the
                    optimum.

Blinding: by default only simulated samples (kind mc) are read. Data (--data-sample) are checked, advisory only, by
core/blinding/optimization.py against the steps the cutflow masks as blinded (a step-level declaration: the other
steps count as not blinded) and the "blinded" list of --project (the project config's blinding block; its observable
IDs are matched against step names, and IDs that name no step and its regions are not evaluated): reading data in a
blinded step is a policy violation and the run is refused (exit 1); data in a step that nothing judges is warned
(incomplete check). The samples read are recorded in the ledger
(optimization-samples). The policy itself is the collaboration's (hep-measurement gives design advice).

Every operation checks its declared applicability conditions (contracts/tool_contracts/cutflow_optimize.json, through
core/stats/applicability_table.json) and prints them as "assumption_ledger"; --applicability FILE gives overrides and
evidence.

Usage: cutflow_optimize.py scan --cutflow FILE --candidates S1,S2,... [--signal NAMES --background NAMES
                           --data-sample NAME --project FILE --fom asimov-z --sigma-b-rel 0 --punzi-a 5 --cl 0.95
                           --efficiency-denominator STEP --smooth W --plateau 0.95 --choose best|plateau
                           --optimized-elsewhere --status LABEL --applicability FILE]
       cutflow_optimize.py scan-s-over-sqrt-b (the options of scan without --fom)
       cutflow_optimize.py holdout (the options of scan) [--folds 2 --single-split --split-seed 1]
       cutflow_optimize.py calibrate (the options of scan) [--n-boot 2000 --seed 1]
Exit codes: 0 ok; 1 refused (data read in a blinded step); 2 bad input (also a rejected cutflow/1 document);
3 incomplete (missing yields, missing or unreadable event tables, an undefined signal efficiency for punzi, the
applicability declaration missing, or an unexpected internal error: incomplete_reasons internal-error). Output JSON labelled
[General method].
Importable: figures, choose, smoothed, plateau, fold_ids, holdout_core, calibrate_core.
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
import hashlib
import importlib.util
import io
import json
import math
import sys
from pathlib import Path

try:  # --help works without it; main() refuses to run without it
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/cutflow_optimize.py"  # key of the declarations in the applicability table
FOMS = ("asimov-z", "s-over-sqrt-s-plus-b", "punzi", "expected-limit")
FOM_KEYS = {"asimov-z": "asimov_z", "s-over-sqrt-s-plus-b": "s_over_sqrt_s_plus_b", "punzi": "punzi",
            "expected-limit": "expected_mu_limit", "s-over-sqrt-b": "s_over_sqrt_b"}
MAX_CANDIDATES = 1000      # candidates per run (input size; not overridable)
MAX_BOOT = 100_000         # bootstrap-replicate cap (partitioning; not overridable)
MAX_FOLDS = 20
BATCH = 200                # bootstrap replicates per vectorized batch (memory)
MAX_LIMIT_B = 200.0        # the counting CLs backends accept b <= 200


class EventsUnreadable(Exception):
    """An event table that cannot be read or parsed (incomplete, exit 3; the cutflow validator calls it unresolved)."""


class OptimizeError(ValueError):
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


def _sibling(stem: str):
    """A sibling script of this folder, loaded once under a private module name."""
    name = f"hep_statistics_{stem}"
    mod = sys.modules.get(name)
    if mod is None:
        _plugin_root()
        spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(f"{stem}.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return mod


def _applicability():
    _plugin_root()
    from core.stats import applicability
    return applicability


# ------------------------------------------------------------------------------------------------ figures of merit
def _asimov(s: float, b: float, sigma_b: float) -> float | None:
    if not (s >= 0 and b > 0):
        return None
    return _sibling("sensitivity_and_gof").z_asimov(s, b, sigma_b if sigma_b > 0 else None)


def _expected_limit(b: float, sigma_b: float, cl: float) -> tuple[float | None, str | None]:
    """Median expected CLs upper limit on the signal count for background b, or (None, reason)."""
    if not 0 < b <= MAX_LIMIT_B:
        return None, f"b = {b:g} outside (0, {MAX_LIMIT_B:g}] of the counting CLs backends"
    try:
        if sigma_b > 0:
            _plugin_root()
            from core.stats import poisson_diagnostics as pd
            return pd.cls_limit(int(round(b)), b, cl, sigma_b)["expected_under_background_only"]["median"], None
        return _sibling("expected_bands").exact_band(b, cl)["bands"]["median"], None
    except (ValueError, RuntimeError) as exc:
        return None, f"expected limit not computed: {exc}"


def _fom_values(s, b, eps, sigma_b_rel, punzi_a):
    """The continuous figures of merit at (s, b); None where undefined."""
    sb = sigma_b_rel * b if b > 0 else 0.0
    return {"s_over_sqrt_b": s / math.sqrt(b) if b > 0 else None,
            "s_over_sqrt_s_plus_b": s / math.sqrt(s + b) if s + b > 0 and s >= 0 else None,
            "asimov_z": _asimov(s, b, sb),
            "punzi": (_sibling("expected_bands").punzi_fom(eps, b, punzi_a)
                      if b >= 0 and eps is not None and math.isfinite(eps) else None)}


def efficiency_variance(s: float, var_s: float, s_total: float, var_total: float | None) -> tuple[float, str]:
    """MC variance of eps = s / s_total when the passing events are a subset of the denominator's: the binomial
    (pass/fail) form [(1 - eps)^2 sumw2_pass + eps^2 sumw2_fail] / W^2 with sumw2_fail = var_total - var_s; when that is
    negative or var_total is None (the caller passes None when the denominator is not an ancestor of the candidate or a
    weight_change is declared on the path: Problem.binomial_ok), the denominator is treated as fixed."""
    eps = s / s_total
    fail = None if var_total is None else var_total - var_s
    if fail is None or fail < -1e-12 * max(abs(var_total), 1.0):
        return max(var_s, 0.0) / s_total ** 2, "denominator-fixed"
    return ((1 - eps) ** 2 * max(var_s, 0.0) + eps ** 2 * max(fail, 0.0)) / s_total ** 2, "binomial"


def figures(s: float, var_s: float, b: float, var_b: float, s_total: float | None = None, sigma_b_rel: float = 0.0,
            punzi_a: float = 5.0, cl: float = 0.95, with_limit: bool = True, var_total: float | None = None) -> dict:
    """Every figure of merit of one candidate with its MC statistical error (delta method, central differences in s
    and b, s and b independent; the signal efficiency and the Punzi figure through efficiency_variance); the expected
    limit has no MC error (it is a step function of b)."""
    eps = s / s_total if s_total else None
    vals = _fom_values(s, b, eps, sigma_b_rel, punzi_a)
    out: dict = {"s": s, "b": b, "s_mc_error": math.sqrt(max(var_s, 0.0)), "b_mc_error": math.sqrt(max(var_b, 0.0)),
                 "signal_efficiency": eps}
    var_eps = 0.0
    if eps is not None:
        var_eps, form = efficiency_variance(s, var_s, s_total, var_total)
        out["signal_efficiency_mc_error"] = math.sqrt(var_eps)
        out["signal_efficiency_error_form"] = form
    hs, hb = 1e-6 * max(abs(s), 1e-9), 1e-6 * max(abs(b), 1e-9)
    up_s = _fom_values(s + hs, b, (s + hs) / s_total if s_total else None, sigma_b_rel, punzi_a)
    dn_s = _fom_values(s - hs, b, (s - hs) / s_total if s_total else None, sigma_b_rel, punzi_a)
    up_b = _fom_values(s, b + hb, eps, sigma_b_rel, punzi_a)
    dn_b = _fom_values(s, b - hb, eps, sigma_b_rel, punzi_a)
    for key, v in vals.items():
        out[key] = v
        parts = (up_s[key], dn_s[key], up_b[key], dn_b[key])
        if v is None or any(p is None for p in parts):
            out[f"{key}_mc_error"] = None
            continue
        ds, db = (parts[0] - parts[1]) / (2 * hs), (parts[2] - parts[3]) / (2 * hb)
        if key == "punzi":   # a function of eps: d/d eps = s_total d/ds, with the binomial variance of eps
            out[f"{key}_mc_error"] = math.sqrt((ds * s_total) ** 2 * var_eps + db * db * max(var_b, 0.0))
            continue
        out[f"{key}_mc_error"] = math.sqrt(ds * ds * max(var_s, 0.0) + db * db * max(var_b, 0.0))
    if with_limit:
        lim, why = _expected_limit(b, sigma_b_rel * b, cl)
        out["expected_signal_limit"] = lim
        out["expected_mu_limit"] = lim / s if lim is not None and s > 0 else None
        if out["expected_mu_limit"] is None:
            out["expected_mu_limit_reason"] = why or "s <= 0: no limit on the signal strength"
    return out


def choose(values: list, minimize: bool = False) -> int | None:
    """Index of the best defined value (the first one on a tie); None when none is defined."""
    best = None
    for i, v in enumerate(values):
        if v is None or not math.isfinite(v):
            continue
        if best is None or (v < values[best] if minimize else v > values[best]):
            best = i
    return best


def smoothed(values: list, window: int) -> list:
    """Centred running mean over `window` candidates (odd; shrinking at the ends); undefined values stay undefined and
    are left out of their neighbours' means."""
    if window < 3 or window % 2 == 0:
        raise OptimizeError("--smooth needs an odd window of at least 3 candidates")
    h, out = window // 2, []
    for i, v in enumerate(values):
        if v is None:
            out.append(None)
            continue
        part = [x for x in values[max(0, i - h):i + h + 1] if x is not None]
        out.append(math.fsum(part) / len(part))
    return out


def plateau(values: list, best: int, fraction: float, minimize: bool = False) -> list[int]:
    """[first, last] of the contiguous candidates around best whose value is within `fraction` of the best (at least
    fraction times it when maximizing a positive figure, at most best / fraction when minimizing)."""
    ref = values[best]

    def inside(v):
        if v is None:
            return False
        if minimize:
            return v <= ref / fraction
        return v >= ref * fraction if ref >= 0 else v >= ref / fraction
    lo = hi = best
    while lo > 0 and inside(values[lo - 1]):
        lo -= 1
    while hi < len(values) - 1 and inside(values[hi + 1]):
        hi += 1
    return [lo, hi]


# ------------------------------------------------------------------------------------------------ cutflow input
def _names(text):
    return [x for x in (text or "").split(",") if x]


def _blinded_steps(view) -> set:
    """Steps masked as blinded in any data sample, and every step below one."""
    marked = {st["name"] for s in view.samples if s["kind"] == "data" for st in view.steps
              if view.entry(s, st["name"]) == ("masked", "blinded")}
    out = set(marked)
    for st in view.steps:
        p = view.parent.get(st["name"])
        while p is not None:
            if p in marked:
                out.add(st["name"])
                break
            p = view.parent.get(p)
    return out


class Problem:
    """The candidates, the samples and their roles, read from a validated cutflow/1 document."""

    def __init__(self, path: str, a):
        _plugin_root()
        from contracts import cutflow as cf
        p = Path(path)
        try:
            raw = p.read_bytes()
            doc = json.loads(raw.decode("utf-8"))
        except (OSError, ValueError) as exc:
            raise OptimizeError(f"cannot read the cutflow {path}: {exc}") from None
        self.sha256 = hashlib.sha256(raw).hexdigest()
        report, view = cf.read_cutflow(doc, p.parent)
        if view is None:
            codes = sorted({f["code"] for f in report["findings"] if f.get("severity") == "error"})
            raise OptimizeError(f"the cutflow/1 document is rejected by contracts/cutflow.py: {', '.join(codes)}")
        self.view, self.base_dir, self.validator_status = view, p.parent, report["status"]
        self.cutflow_id = doc.get("cutflow_id")
        steps = {st["name"] for st in view.steps}
        self.candidates = _names(a.candidates)
        if not self.candidates:
            raise OptimizeError("--candidates needs at least one step name")
        if len(self.candidates) > MAX_CANDIDATES:
            raise OptimizeError(f"at most {MAX_CANDIDATES} candidates")
        unknown = [c for c in self.candidates if c not in steps]
        if unknown or len(set(self.candidates)) != len(self.candidates):
            raise OptimizeError(f"candidates must be distinct steps of the document; unknown: {unknown}")
        self.denominator = a.efficiency_denominator or view.steps[0]["name"]
        if self.denominator not in steps:
            raise OptimizeError(f"--efficiency-denominator {self.denominator!r} is not a step of the document")
        by = {s["name"]: s for s in view.samples}

        def pick(names, role):
            if names:
                bad = [n for n in names if n not in by]
                if bad:
                    raise OptimizeError(f"unknown sample(s) {bad}")
                chosen = [by[n] for n in names]
            else:
                chosen = [s for s in view.samples if s["kind"] == "mc" and s.get("process_role") == role]
            if any(s["kind"] == "data" for s in chosen):
                raise OptimizeError(f"data samples are given with --data-sample, not as {role}")
            return chosen
        self.signal = pick(_names(a.signal), "signal")
        self.background = pick(_names(a.background), "background")
        if not self.signal or not self.background:
            raise OptimizeError("need at least one signal and one background sample (process_role, or --signal and "
                                "--background)")
        if {s["name"] for s in self.signal} & {s["name"] for s in self.background}:
            raise OptimizeError("a sample cannot be both signal and background")
        self.data_samples = []
        for n in a.data_sample or []:
            if n not in by or by[n]["kind"] != "data":
                raise OptimizeError(f"--data-sample {n!r} is not a data sample of the document")
            self.data_samples.append(by[n])
        self.policy = None
        if a.project:
            from core.blinding.blinding import load_project_blinding
            try:
                self.policy = load_project_blinding(a.project)
            except (OSError, ValueError) as exc:
                raise OptimizeError(f"cannot read the blinding block of {a.project}: {exc}") from None

    def binomial_ok(self, step: str) -> tuple[bool, str]:
        """Whether the binomial (pass/fail) efficiency error applies at a candidate: the denominator is the candidate
        or one of its ancestors, and no signal sample declares a weight_change after the denominator on the path (a
        scale factor above 1 there makes the pass/fail split anti-conservative)."""
        path, st = [], step
        while st is not None:
            path.append(st)
            st = self.view.parent[st]
        path.reverse()
        if self.denominator not in path:
            return False, "denominator-not-ancestor"
        after = path[path.index(self.denominator) + 1:]
        for s in self.signal:
            if any(isinstance(s["yields"].get(x), dict) and "weight_change" in s["yields"][x] for x in after):
                return False, "weight-change-on-path"
        return True, "binomial"

    # -- yields from the aggregates
    def yields(self, samples, step) -> tuple[float | None, float | None, str | None]:
        """(sum of sumw, sum of sumw2, None) over the samples at a step, or (None, None, reason)."""
        w = w2 = 0.0
        for s in samples:
            form, _ = self.view.entry(s, step)
            if form == "masked":
                return None, None, f"{s['name']} at {step}: masked (blinded)"
            tot = self.view.totals(s, step)
            if tot is None or tot.get("sumw") is None:
                return None, None, f"{s['name']} at {step}: no counts entry"
            if tot.get("sumw2") is None:
                return None, None, f"{s['name']} at {step}: sumw2 not given"
            w += tot["sumw"]
            w2 += tot["sumw2"]
        return w, w2, None

    def blinding(self):
        from core.blinding.optimization import check_optimization_inputs
        read = [{"name": s["name"], "kind": s["kind"], "steps": list(self.candidates)}
                for s in self.signal + self.background]
        for s in self.data_samples:
            masked = [c for c in self.candidates if self.view.entry(s, c)[0] == "masked"]
            read.append({"name": s["name"], "kind": "data", "steps": list(self.candidates), "masked_steps": masked})
        return check_optimization_inputs(read, sorted(_blinded_steps(self.view)), self.policy)

    # -- event tables
    def events(self, sample) -> dict | None:
        """{"pass": (n_events, n_cand) bool, "w": (n_events, n_cand) weights at each candidate, "keys": [str]} from the
        sample's event table, or None when it has none."""
        ev = sample.get("events")
        if not isinstance(ev, dict):
            return None
        try:
            return self._events(sample, ev)
        except (OSError, EOFError, UnicodeDecodeError, ValueError, KeyError, csv.Error) as exc:
            raise EventsUnreadable(f"{sample['name']} ({type(exc).__name__}: {exc})") from None

    def _events(self, sample, ev) -> dict:
        raw = (self.base_dir / ev["path"]).read_bytes()
        text = (gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8")
        rows = list(csv.DictReader(io.StringIO(text, newline="")))
        flags, sw = ev["flag_columns"], ev.get("step_weight_columns", {})
        predicate = ev["flag_semantics"] == "predicate"
        wcol = ev.get("weight_column")
        const = sample.get("weight_value", 1.0) if sample["weights"] == "constant" else 1.0
        surv, wt = {}, {}
        for st in self.view.steps:
            name, par = st["name"], st["parent"]
            if par is None:
                surv[name] = np.ones(len(rows), dtype=bool)
                wt[name] = np.array([float(r[wcol]) for r in rows]) if wcol else np.full(len(rows), float(const))
                continue
            v = (np.array([(r.get(flags[name]) or "").strip() == "1" for r in rows], dtype=bool) if name in flags
                 else np.ones(len(rows), dtype=bool))   # a step without a flag column is transparent
            surv[name] = (surv[par] & v) if predicate else v
            wt[name] = np.array([float(r[sw[name]]) for r in rows]) if name in sw else wt[par]
        keys = [ev.get("key_columns") and "\x1f".join(r[k] for k in ev["key_columns"]) or str(i)
                for i, r in enumerate(rows)]
        return {"pass": np.stack([surv[c] for c in self.candidates], axis=1),
                "w": np.stack([wt[c] for c in self.candidates], axis=1), "keys": keys,
                "keyed": bool(ev.get("key_columns")),
                "total": float(np.sum(np.where(surv[self.denominator], wt[self.denominator], 0.0)))}


# ------------------------------------------------------------------------------------------------ array cores
def fold_ids(keys, k: int, split_seed: int) -> "np.ndarray":
    """Fold of each event: the first 8 bytes of sha256(split_seed, key) modulo k (independent of the event's other
    columns, and of the row order when the keys are the key_columns; a row-index key follows the row order)."""
    return np.array([int.from_bytes(hashlib.sha256(f"{split_seed}\x1f{key}".encode()).digest()[:8], "big") % k
                     for key in keys], dtype=np.int64)


def _fom_vector(s, b, s_total, fom, sigma_b_rel, punzi_a):
    """A figure of merit for arrays of candidates (NaN where undefined); asimov-z, s-over-sqrt-s-plus-b, punzi and
    s-over-sqrt-b only (the expected limit is a step function evaluated per candidate in scan)."""
    s, b = np.asarray(s, dtype=float), np.asarray(b, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        if fom == "s-over-sqrt-b":
            v = s / np.sqrt(b)
        elif fom == "s-over-sqrt-s-plus-b":
            v = s / np.sqrt(s + b)
        elif fom == "punzi":
            v = (s / s_total) / (punzi_a / 2.0 + np.sqrt(b))
        elif sigma_b_rel > 0:
            sb2 = (sigma_b_rel * b) ** 2
            t1 = (s + b) * np.log((s + b) * (b + sb2) / (b * b + (s + b) * sb2))
            t2 = (b * b / sb2) * np.log1p(sb2 * s / (b * (b + sb2)))
            v = np.sqrt(np.maximum(2.0 * (t1 - t2), 0.0))
        else:
            v = np.sqrt(np.maximum(2.0 * ((s + b) * np.log1p(s / b) - s), 0.0))
        ok = (b > 0) & (s >= 0) if fom != "punzi" else (b >= 0)
    return np.where(ok & np.isfinite(v), v, np.nan)


def _argbest(v) -> int | None:
    v = np.asarray(v, dtype=float)
    if not np.isfinite(v).any():
        return None
    return int(np.nanargmax(v))


def holdout_core(sig: list, bkg: list, k: int, fom: str, single_split: bool = False, sigma_b_rel: float = 0.0,
                 punzi_a: float = 5.0, s_total: float | None = None) -> dict:
    """sig, bkg: lists of {"pass", "w", "fold"} (fold: fold index of each event). For each evaluated fold j the
    candidate chosen on the other folds (yields x K/(K-1)) is evaluated on fold j (yields x K)."""
    def parts(samples, j, train):
        s = v = 0.0
        for e in samples:
            m = (e["fold"] != j) if train else (e["fold"] == j)
            x = np.where(e["pass"] & m[:, None], e["w"], 0.0)
            s = s + x.sum(axis=0)
            v = v + (x * x).sum(axis=0)
        f = k / (k - 1.0) if train else float(k)
        return s * f, v * f * f
    full_s = sum(np.where(e["pass"], e["w"], 0.0).sum(axis=0) for e in sig)
    full_b = sum(np.where(e["pass"], e["w"], 0.0).sum(axis=0) for e in bkg)
    tot = s_total if s_total else None
    full_f = _fom_vector(full_s, full_b, tot, fom, sigma_b_rel, punzi_a)
    c_full = _argbest(full_f)
    folds = []
    for j in ([0] if single_split else range(k)):
        ts, _ = parts(sig, j, True)
        tb, _ = parts(bkg, j, True)
        es, vs = parts(sig, j, False)
        eb, vb = parts(bkg, j, False)
        c = _argbest(_fom_vector(ts, tb, tot, fom, sigma_b_rel, punzi_a))
        if c is None:
            folds.append({"fold": j, "chosen": None})
            continue
        ef = float(_fom_vector(es[c:c + 1], eb[c:c + 1], tot, fom, sigma_b_rel, punzi_a)[0])
        nb_eff = float(eb[c] ** 2 / vb[c]) if vb[c] > 0 else 0.0
        folds.append({"fold": j, "chosen": int(c), "fom": ef if math.isfinite(ef) else None, "s": float(es[c]),
                      "b": float(eb[c]), "s_mc_error": float(math.sqrt(vs[c])), "b_mc_error": float(math.sqrt(vb[c])),
                      "background_effective_events": nb_eff,
                      "signal_efficiency": float(es[c] / tot) if tot else None})
    good = [f for f in folds if f.get("fom") is not None]
    mean = (lambda key: math.fsum(f[key] for f in good) / len(good)) if good else (lambda key: None)
    return {"folds": folds, "full_sample_choice": c_full,
            "full_sample_fom": float(full_f[c_full]) if c_full is not None else None,
            "held_out_fom": mean("fom"), "held_out_s": mean("s"), "held_out_b": mean("b"),
            "held_out_signal_efficiency": mean("signal_efficiency") if tot and good else None,
            "folds_evaluated": len(folds), "folds_defined": len(good),
            "same_choice_fraction": (sum(f["chosen"] == c_full for f in folds) / len(folds)) if folds else None}


def calibrate_core(sig: list, bkg: list, fom: str, n_boot: int, seed: int, sigma_b_rel: float = 0.0,
                   punzi_a: float = 5.0, s_total: float | None = None) -> dict:
    """Poisson(1) bootstrap of the events with the optimization inside every replicate (sig, bkg: lists of
    {"pass", "w"}). The optimization bias of a quantity Q is E[Q_r(c_r) - Q(c_r)], c_r the replicate's choice."""
    rng = np.random.Generator(np.random.PCG64(seed))
    cols = lambda samples: [np.where(e["pass"], e["w"], 0.0) for e in samples]  # noqa: E731
    xs, xb = cols(sig), cols(bkg)
    full_s, full_b = sum(x.sum(axis=0) for x in xs), sum(x.sum(axis=0) for x in xb)
    tot = s_total if s_total else None
    full_f = _fom_vector(full_s, full_b, tot, fom, sigma_b_rel, punzi_a)
    c_full = _argbest(full_f)
    n_cand = full_s.shape[0]
    counts = np.zeros(n_cand, dtype=np.int64)
    d_f, d_s, d_b, chosen = [], [], [], []
    undefined = 0
    done = 0
    while done < n_boot:
        r = min(BATCH, n_boot - done)
        rs = sum(rng.poisson(1.0, size=(r, x.shape[0])).astype(float) @ x for x in xs)
        rb = sum(rng.poisson(1.0, size=(r, x.shape[0])).astype(float) @ x for x in xb)
        for i in range(r):
            f = _fom_vector(rs[i], rb[i], tot, fom, sigma_b_rel, punzi_a)
            c = _argbest(f)
            if c is None or not math.isfinite(full_f[c]):
                undefined += 1
                continue
            counts[c] += 1
            chosen.append(c)
            d_f.append(f[c] - full_f[c])
            d_s.append(rs[i][c] - full_s[c])
            d_b.append(rb[i][c] - full_b[c])
        done += r

    def summary(d):
        if not d:
            return None, None
        a = np.asarray(d)
        return float(a.mean()), (float(a.std(ddof=1) / math.sqrt(len(a))) if len(a) > 1 else None)
    bf, ef = summary(d_f)
    bs, es = summary(d_s)
    bb, eb = summary(d_b)
    out = {"n_boot": n_boot, "seed": seed, "replicates_undefined": undefined, "full_sample_choice": c_full,
           "choice_counts": [int(x) for x in counts],
           "same_choice_fraction": float(counts[c_full] / max(1, n_boot - undefined)) if c_full is not None else None,
           "bias": {"fom": bf, "fom_mc_error": ef, "s": bs, "s_mc_error": es, "b": bb, "b_mc_error": eb}}
    if c_full is not None:
        out["same_sample"] = {"fom": float(full_f[c_full]), "s": float(full_s[c_full]), "b": float(full_b[c_full])}
        out["corrected"] = {"fom": out["same_sample"]["fom"] - bf if bf is not None else None,
                            "s": out["same_sample"]["s"] - bs if bs is not None else None,
                            "b": out["same_sample"]["b"] - bb if bb is not None else None}
    if chosen:
        q = np.quantile(np.asarray(chosen), [0.16, 0.5, 0.84], method="inverted_cdf")
        out["choice_quantiles_16_50_84"] = [int(x) for x in q]
    return out


# ------------------------------------------------------------------------------------------------ operations
def _context(operation: str, a):
    ap = _applicability()
    return ap.Context(ap.load(ENTRY, operation), ap.read_options(a.applicability, OptimizeError), error=OptimizeError)


def _procedure(a, pr: Problem, operation: str, fom: str) -> dict:
    """The choice procedure a run applies (compared when a holdout output is attached as optimization-bias evidence;
    holdout and calibrate choose the best candidate without smoothing)."""
    scan = operation in ("scan", "scan-s-over-sqrt-b")
    return {"fom": fom, "sigma_b_rel": a.sigma_b_rel, "punzi_a": a.punzi_a,
            "choice": (f"{a.choose}, smooth {a.smooth or 0}, plateau {a.plateau}"
                       if scan and (a.choose != "best" or a.smooth) else "best"),
            "efficiency_denominator": pr.denominator, "signal": [s["name"] for s in pr.signal],
            "background": [s["name"] for s in pr.background], "data": [s["name"] for s in pr.data_samples]}


def _blinding_out(bl: dict) -> dict:
    return {k: bl[k] for k in ("status", "findings", "policy_unmatched", "regions_not_evaluated", "not_checked")
            if k in bl}


def _samples_condition(ctx, pr: Problem, bl: dict, operation: str, a=None, fom: str | None = None) -> None:
    """optimization-samples: which samples were read, and whether only simulation or judged control-region data;
    the evidence also identifies the run (operation, cutflow, candidates, procedure)."""
    ev = {"simulation": [s["name"] for s in pr.signal + pr.background],
          "data": bl["data_used"], "blinding_check": bl["status"],
          "policy_unmatched": bl.get("policy_unmatched", []),
          "regions_not_evaluated": bl.get("regions_not_evaluated", 0),
          "not_checked": bl.get("not_checked", []), "operation": operation,
          "cutflow_id": pr.cutflow_id, "cutflow_sha256": pr.sha256, "candidates": list(pr.candidates)}
    if a is not None:
        ev["procedure"] = _procedure(a, pr, operation, fom)
    ctx.check("optimization-samples", bl["status"] == "pass", evidence=ev)


def _base(a, pr: Problem, operation: str, fom: str) -> dict:
    return {"label": LABEL, "status": "ok", "status_label": a.status, "operation": operation, "fom": fom,
            "cutflow_id": pr.cutflow_id, "cutflow_validator_status": pr.validator_status,
            "candidates": pr.candidates, "signal_samples": [s["name"] for s in pr.signal],
            "background_samples": [s["name"] for s in pr.background],
            "data_samples": [s["name"] for s in pr.data_samples], "efficiency_denominator": pr.denominator}


def _refused_blinding(out: dict, bl: dict, ctx) -> dict:
    out["blinding_check"] = bl
    out["error"] = ("data were read in a blinded step (core/blinding/optimization.py, advisory check honoured): the "
                    "optimization may use only simulation or control regions; the blinding policy is the "
                    "collaboration's")
    ctx.finish(out, base="refused")
    return out


def _table(a, pr: Problem, with_limit: bool) -> tuple[list, list]:
    s_tot, v_tot, why = pr.yields(pr.signal, pr.denominator)
    rows, reasons = [], []
    for c in pr.candidates:
        s, vs, r1 = pr.yields(pr.signal, c)
        b, vb, r2 = pr.yields(pr.background + pr.data_samples, c)
        if r1 or r2:
            rows.append({"candidate": c, "s": s, "b": b, "undefined": r1 or r2})
            reasons.append(r1 or r2)
            continue
        ok, form = pr.binomial_ok(c)
        row = {"candidate": c, **figures(s, vs, b, vb, s_tot if not why else None, a.sigma_b_rel, a.punzi_a, a.cl,
                                         with_limit, v_tot if not why and ok else None)}
        if not ok and "signal_efficiency_error_form" in row:
            row["signal_efficiency_error_form"] = f"denominator-fixed ({form})"
        row["background_effective_events"] = b * b / vb if vb > 0 else 0.0
        rows.append(row)
    if why:
        reasons.append(f"signal efficiency: {why}")
    return rows, reasons


def run_scan(a, fom: str | None = None, operation: str = "scan") -> dict:
    fom = fom or a.fom
    pr = Problem(a.cutflow, a)
    ctx = _context(operation, a)
    out = _base(a, pr, operation, fom)
    bl = pr.blinding()
    _samples_condition(ctx, pr, bl, operation, a, fom)
    out["blinding_check"] = _blinding_out(bl)
    if bl["status"] == "fail":
        return _refused_blinding(out, bl, ctx)
    rows, reasons = _table(a, pr, with_limit=True)
    out["table"] = rows
    if operation == "scan-s-over-sqrt-b":
        bs = [r["b"] for r in rows if r.get("b") is not None]
        fr = [r["s"] / r["b"] for r in rows if r.get("b") and r.get("s") is not None and r["b"] > 0]
        i1 = ctx.check("s-over-sqrt-b-background", min(bs) if bs else None)
        i2 = ctx.check("s-over-sqrt-b-signal-fraction", max(fr) if fr else None)
        if i1.get("action") == "method-switched" or i2.get("action") == "method-switched":
            routed = run_scan(a, "asimov-z", "scan")
            own = [i for i in ctx.ledger() if i["name"] in ("s-over-sqrt-b-background", "s-over-sqrt-b-signal-fraction")]
            routed["routed_from"] = {"operation": operation, "fom": "s-over-sqrt-b", "table": rows}
            routed["assumption_ledger"] = own + routed["assumption_ledger"]
            routed["method_switched"] = "s/sqrt(b) is outside its validity (s << b, b >> 1): chosen by the Asimov significance"
            return routed
    key = FOM_KEYS[fom]
    minimize = fom == "expected-limit"
    values = [r.get(key) for r in rows]
    used = smoothed(values, a.smooth) if a.smooth else values
    best = choose(used, minimize)
    if best is None:
        out["incomplete_reasons"] = list(dict.fromkeys(reasons + [f"no candidate has a defined {fom}"]))
        return ctx.finish(out, base="incomplete")
    pl = plateau(used, best, a.plateau, minimize)
    pick = (pl[0] + pl[1]) // 2 if a.choose == "plateau" else best
    row = rows[pick]
    out.update({"smoothing_window": a.smooth, "best": best, "plateau": pl, "plateau_fraction": a.plateau,
                "choice": pick, "choice_rule": a.choose, "chosen_candidate": row["candidate"],
                "chosen_fom": row.get(key), "chosen_fom_mc_error": row.get(f"{key}_mc_error"),
                "chosen_signal": row["s"], "chosen_background": row["b"],
                "evaluation": "same-sample"})
    if a.smooth:
        out["smoothed_fom"] = used
    err = row.get(f"{key}_mc_error")
    ctx.check("fom-mc-precision", err / abs(row[key]) if err is not None and row[key] else None)
    ctx.check("background-mc-events", row.get("background_effective_events"))
    optimized = len(pr.candidates) > 1 or a.optimized_elsewhere
    if optimized:
        refs = [i["evidence_ref"] for i in ctx.items if i["name"] == "optimization-bias" and i.get("evidence_ref")]
        for ref in refs:
            if a.optimized_elsewhere:
                raise OptimizeError("optimization-bias evidence cannot be attached with --optimized-elsewhere: the "
                                    "choice was made by another tool, and a holdout here repeats no choice (the label "
                                    "stays; evaluate that tool's procedure on held-out events)")
            _verify_bias_evidence(ref, a.applicability, pr, _procedure(a, pr, operation, fom))
        attached = bool(refs)
        ctx.check("optimization-bias-calibrated", attached)
        if not attached:
            out["optimization_label"] = "optimization-biased"
    if reasons:
        out["incomplete_reasons"] = list(dict.fromkeys(reasons))
        return ctx.finish(out, base="incomplete")
    return ctx.finish(out)


def _verify_bias_evidence(ref: dict, applicability: str | None, pr: Problem, procedure: dict) -> None:
    """The optimization-bias evidence must be a completed holdout output (raw JSON, or the artifact written from it:
    status ok and a held-out figure of merit) of the same cutflow document (sha256), the same candidates and the same
    choice procedure (figure of merit and its options, choice rule, efficiency denominator, samples), with the declared
    sha256; anything else is the user's input error (exit 2). This guards against mistakes, not against a hand-edited
    output (user-declared evidence is not signed)."""
    name = ref["ref"]
    where = [Path(applicability).parent / name] if applicability else []
    where.append(Path(name))
    path = next((p for p in where if p.is_file()), None)
    if path is None:
        raise OptimizeError(f"optimization-bias evidence {name!r} not found (relative to the --applicability file's "
                            "folder or the working directory)")
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ref["sha256"]:
        raise OptimizeError(f"optimization-bias evidence {name!r}: sha256 does not match the declared one")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        doc = None
    ext = doc.get("extension") if isinstance(doc, dict) else None
    ledger = (ext.get("assumption_ledger") if isinstance(ext, dict) else None) or (
        doc.get("assumption_ledger") if isinstance(doc, dict) else None)
    ids = [i.get("evidence") for i in ledger if isinstance(i, dict) and i.get("name") == "optimization-samples"
           and isinstance(i.get("evidence"), dict)] if isinstance(ledger, list) else []
    if not ids:
        raise OptimizeError(f"optimization-bias evidence {name!r} is not a cutflow_optimize.py output or an artifact "
                            "written from one")
    e = ids[0]
    if e.get("operation") != "holdout":
        raise OptimizeError(f"optimization-bias evidence {name!r} is a {e.get('operation')} output: only holdout "
                            "lifts optimization-biased (the calibrate bootstrap correction is approximate and "
                            "under-corrects)")
    if e.get("cutflow_id") != pr.cutflow_id or e.get("candidates") != list(pr.candidates):
        raise OptimizeError(f"optimization-bias evidence {name!r} is a holdout of another cutflow or other candidates "
                            f"({e.get('cutflow_id')!r}, {e.get('candidates')})")
    if len(e.get("candidates") or []) < 2:
        raise OptimizeError(f"optimization-bias evidence {name!r} is a holdout of a single candidate: it makes no "
                            "choice, so it removes no optimization bias")
    if e.get("cutflow_sha256") != pr.sha256:
        raise OptimizeError(f"optimization-bias evidence {name!r} is a holdout of another cutflow document (its sha256 "
                            "differs from this --cutflow's)")
    results = ext.get("results") if isinstance(ext, dict) else None
    status = results.get("cli_status") if isinstance(results, dict) else doc.get("status")
    held = (results if isinstance(results, dict) else doc).get("held_out_fom")
    if status != "ok" or not isinstance(held, (int, float)) or isinstance(held, bool):
        raise OptimizeError(f"optimization-bias evidence {name!r} is a holdout that did not complete (status "
                            f"{status!r}, held_out_fom {held!r}): it attaches no held-out evaluation")
    theirs = e.get("procedure")
    if theirs != procedure:
        diff = sorted(k for k in set(procedure) | set(theirs or {}) if (theirs or {}).get(k) != procedure.get(k))
        raise OptimizeError(f"optimization-bias evidence {name!r} is a holdout of another choice procedure (differs "
                            f"in {', '.join(diff)}): it does not evaluate this scan's choice")


def _event_inputs(pr: Problem, samples) -> tuple[list, list, list]:
    got, missing, unreadable = [], [], []
    for s in samples:
        try:
            e = pr.events(s)
        except EventsUnreadable as exc:
            unreadable.append(str(exc))
            continue
        if e is None:
            missing.append(s["name"])
        else:
            got.append(e)
    return got, missing, unreadable


def _resampling_setup(a, operation):
    pr = Problem(a.cutflow, a)
    ctx = _context(operation, a)
    out = _base(a, pr, operation, a.fom)
    if a.fom == "expected-limit":
        raise OptimizeError(f"{operation} supports asimov-z, s-over-sqrt-s-plus-b and punzi (the expected limit is a "
                            "step function of b; use scan)")
    if a.smooth or a.choose != "best":
        raise OptimizeError(f"{operation} repeats the best-candidate choice without smoothing: --smooth and --choose "
                            "plateau are scan options (a scan using them keeps optimization-biased)")
    bl = pr.blinding()
    _samples_condition(ctx, pr, bl, operation, a, a.fom)
    out["blinding_check"] = _blinding_out(bl)
    if bl["status"] == "fail":
        return pr, ctx, _refused_blinding(out, bl, ctx), None, None
    sig, ms, us = _event_inputs(pr, pr.signal)
    bkg, mb, ub = _event_inputs(pr, pr.background + pr.data_samples)
    reasons = ([f"event-table-missing: {', '.join(ms + mb)}"] if ms or mb else []) + \
        ([f"event-table-unreadable: {'; '.join(us + ub)}"] if us or ub else [])
    if not reasons and a.fom == "punzi" and not sum(e["total"] for e in sig) > 0:
        reasons = [f"signal-efficiency-undefined: the signal yield at {pr.denominator!r} is not positive (punzi "
                   "needs it)"]
    if reasons:
        out["incomplete_reasons"] = reasons
        return pr, ctx, ctx.finish(out, base="incomplete"), None, None
    out["fold_keys"] = "key_columns" if all(e["keyed"] for e in sig + bkg) else "row-index (folds follow the row order)"
    return pr, ctx, out, sig, bkg


def run_holdout(a) -> dict:
    if not 2 <= a.folds <= MAX_FOLDS:
        raise OptimizeError(f"--folds must be an integer in [2, {MAX_FOLDS}]")
    pr, ctx, out, sig, bkg = _resampling_setup(a, "holdout")
    if sig is None:
        return out
    for e in sig + bkg:
        e["fold"] = fold_ids(e["keys"], a.folds, a.split_seed)
    s_tot = sum(e["total"] for e in sig)
    res = holdout_core(sig, bkg, a.folds, a.fom, a.single_split, a.sigma_b_rel, a.punzi_a, s_tot)
    for f in res["folds"]:
        if f.get("chosen") is not None:
            f["chosen_candidate"] = pr.candidates[f["chosen"]]
    out.update(res)
    out.update({"folds_k": a.folds, "split_seed": a.split_seed,
                "evaluation": "held-out" if a.single_split else "k-fold",
                "split": "fold = first 8 bytes of sha256(split_seed, event key) mod K; independent of the selection"})
    if res["full_sample_choice"] is not None:
        out["full_sample_candidate"] = pr.candidates[res["full_sample_choice"]]
        if res["held_out_fom"] is not None:
            out["same_sample_minus_held_out"] = res["full_sample_fom"] - res["held_out_fom"]
    effs = [f["background_effective_events"] for f in res["folds"] if f.get("chosen") is not None]
    ctx.check("fold-background-mc-events", min(effs) if effs else None)
    if res["folds_defined"] == 0:
        out["incomplete_reasons"] = [f"no fold has a defined {a.fom}"]
        return ctx.finish(out, base="incomplete")
    return ctx.finish(out)


def run_calibrate(a) -> dict:
    if not 100 <= a.n_boot <= MAX_BOOT:
        raise OptimizeError(f"--n-boot must be an integer in [100, {MAX_BOOT}]")
    pr, ctx, out, sig, bkg = _resampling_setup(a, "calibrate")
    if sig is None:
        return out
    s_tot = sum(e["total"] for e in sig)
    res = calibrate_core(sig, bkg, a.fom, a.n_boot, a.seed, a.sigma_b_rel, a.punzi_a, s_tot)
    out.update(res)
    out["evaluation"] = "bootstrap-calibrated (approximate)"
    out["bias_estimator"] = ("plain bootstrap optimism E[F_r(c_r) - F(c_r)]: approximate, under-corrects the "
                             "optimization bias; for Z_A it includes the plug-in bias under resampling; not evidence "
                             "that lifts optimization-biased (use holdout)")
    if res["full_sample_choice"] is not None:
        out["full_sample_candidate"] = pr.candidates[res["full_sample_choice"]]
        out["corrected_fom"] = res["corrected"]["fom"]
        q = res.get("choice_quantiles_16_50_84")
        if q:
            out["choice_interval_68_candidates"] = [pr.candidates[q[0]], pr.candidates[q[2]]]
    ctx.check("bootstrap-replicates", a.n_boot)
    ctx.check("replicates-defined", res["replicates_undefined"] / a.n_boot)
    if res["full_sample_choice"] is None or res["bias"]["fom"] is None:
        out["incomplete_reasons"] = [f"no defined {a.fom} on the full sample or in the replicates"]
        return ctx.finish(out, base="incomplete")
    return ctx.finish(out)


# ------------------------------------------------------------------------------------------------ CLI
def build_parser() -> argparse.ArgumentParser:
    p = _Parser(description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=_Parser)

    def common(q, with_fom=True):
        q.add_argument("--cutflow", required=True, help="cutflow/1 JSON document (event tables relative to its folder)")
        q.add_argument("--candidates", required=True, help="comma-separated candidate steps, in scan order")
        q.add_argument("--signal", help="comma-separated signal samples (default: mc samples with process_role signal)")
        q.add_argument("--background", help="comma-separated background samples (default: mc, process_role background)")
        q.add_argument("--data-sample", action="append", help="data sample used as a data-driven background (checked "
                                                               "against the blinding policy); repeatable")
        q.add_argument("--project", help="project config (hep-research.project.json) whose blinding block is checked")
        if with_fom:
            q.add_argument("--fom", choices=FOMS, default="asimov-z", help="figure of merit of the choice")
        q.add_argument("--sigma-b-rel", type=float, default=0.0, help="relative background uncertainty for Z_A and the "
                                                                       "expected limit (default 0)")
        q.add_argument("--punzi-a", type=float, default=5.0, help="significance a of the Punzi figure (default 5)")
        q.add_argument("--cl", type=float, default=0.95, help="CL of the expected limit (default 0.95)")
        q.add_argument("--efficiency-denominator", help="step of the signal-efficiency denominator (default the root)")
        q.add_argument("--smooth", type=int, default=0, help="odd running-mean window over the candidates (0: none)")
        q.add_argument("--plateau", type=float, default=0.95, help="plateau: within this fraction of the best (0.95)")
        q.add_argument("--choose", choices=("best", "plateau"), default="best", help="best, or the plateau's middle")
        q.add_argument("--optimized-elsewhere", action="store_true", help="a single candidate chosen on this sample")
        _plugin_root()
        from core.status import add_status_argument
        add_status_argument(q)
        _applicability().add_argument(q)
    common(sub.add_parser("scan", help="figures of merit and the choice (same-sample)"))
    common(sub.add_parser("scan-s-over-sqrt-b", help="choice by s/sqrt(b); routed to scan outside its validity"),
           with_fom=False)
    h = sub.add_parser("holdout", help="held-out or K-fold evaluation of the choice (event tables)")
    common(h)
    h.add_argument("--folds", type=int, default=2, help="number of folds K (default 2)")
    h.add_argument("--single-split", action="store_true", help="evaluate fold 0 only (one held-out sample)")
    h.add_argument("--split-seed", type=int, default=1, help="seed of the fold hash (default 1)")
    c = sub.add_parser("calibrate", help="full-procedure bootstrap calibration of the optimization bias")
    common(c)
    c.add_argument("--n-boot", type=int, default=2000, help="bootstrap replicates (default 2000)")
    c.add_argument("--seed", type=int, default=1, help="seed of the bootstrap (default 1)")
    return p


def _check(a) -> None:
    for name, v in (("--sigma-b-rel", a.sigma_b_rel), ("--punzi-a", a.punzi_a)):
        if not math.isfinite(v) or v < 0:
            raise OptimizeError(f"{name} must be a finite number >= 0")
    if not 0 < a.cl < 1:
        raise OptimizeError("--cl must lie strictly between 0 and 1")
    if not 0 < a.plateau <= 1:
        raise OptimizeError("--plateau must lie in (0, 1]")
    if a.smooth and (a.smooth < 3 or a.smooth % 2 == 0):
        raise OptimizeError("--smooth needs an odd window of at least 3 candidates")


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    _plugin_root()
    from core.status import exit_code
    if np is None:
        print(json.dumps({"status": "incomplete", "error": "cutflow_optimize.py needs NumPy"}))
        return 3
    try:
        _check(a)
        if a.cmd == "scan":
            out = run_scan(a)
        elif a.cmd == "scan-s-over-sqrt-b":
            a.fom = "s-over-sqrt-b"
            out = run_scan(a, "s-over-sqrt-b", "scan-s-over-sqrt-b")
        elif a.cmd == "holdout":
            out = run_holdout(a)
        else:
            out = run_calibrate(a)
    except OptimizeError as exc:
        print(json.dumps({"status": "rejected", "error": str(exc)}))
        return 2
    except _applicability().DeclarationMissing as exc:
        print(json.dumps({"status": "incomplete", "error": str(exc), "incomplete_reasons": ["declaration-missing"]}))
        return 3
    except Exception as exc:  # noqa: BLE001 - an internal error is never exit 1 (refused) or 0
        import traceback
        traceback.print_exc(file=sys.stderr)
        print(json.dumps({"label": LABEL, "status": "incomplete", "operation": a.cmd,
                          "error": f"internal error {type(exc).__name__}: {exc}",
                          "incomplete_reasons": ["internal-error"]}))
        return 3
    print(json.dumps(out, indent=1))
    return exit_code(out["status"])


if __name__ == "__main__":
    sys.exit(main())
