#!/usr/bin/env python3
"""Track resolution in data from two independent halves (split cosmic tracks, two turns of a looping track, split
vertices), with the simulation correction for unequal halves and a status that says when the split width is not a
resolution (the Tool hooks of <plugin root>/skills/hep-detector/references/track-fit-extensions-and-material-mapping.md,
relations 6 to 8 there).

Input JSON (one quantity, "unit" echoed: q/p in c/GeV, or positions in mm):
  variable, unit, binning_variable    names, echoed
  config (all required, fixed before the fit; the bounds are this tool's conventions):
    core_range_sigma        core fit window, +- k core widths (k > 0)
    truncation_fraction     fraction kept for the truncated RMS (0.5 < f < 1)
    declared_fraction       relative difference of the simulated half widths above which halves are unequal (> 0)
    split_width_tolerance   {"split_width": <= 0.1, "fit_error_ratio": <= 0.2}: data versus simulation, relative to
                            the smaller
    correlation_bound       <= 0.1, on the correlation of the simulated half errors v_i - v_true
    pull_band               <= 0.1: the pull width must lie within 1 +- band
    tails_ratio             1 < r <= 1.5: truncated RMS over the core width (Gaussian-normalised, 1 for a Gaussian)
    min_data_pairs, min_sim_pairs   >= 200 each (a 5% error on a width)
  bins: [{"label", "data": SAMPLE, "sim": SAMPLE (optional), "physics_sim": {"reco": [...], "true": [...]}
          (optional: simulated physics-sample tracks)}]
  SAMPLE: {"v1", "v2", "e1", "e2": [...] (values and fit errors of the halves), "shared_hits": [...] (ints),
           "shared_seed", "common_constraint": [...] (booleans), "halves": {"1": {"hits", "lever_arm",
           "field_region", "material"}, "2": {...}}; a simulation sample adds "true" (generated value) and "full"
           (reconstructed value of the full track)}

Per bin with at least 10 pairs (a bin with fewer reports only its pair counts), under every verdict, as
diagnostics: sigma_diff/sqrt(2) (core fit of v1 - v2), the pull width of (v1 - v2)/sqrt(e1^2 + e2^2) with its
uncertainty, the truncated RMS and the tails ratio; given simulation pairs, both
simulated split widths (core widths of v_i - v_true), the half-error correlation, sigma_truth (core width of full -
true), the factor sigma_truth/sigma_split(sim) with its error, the corrected resolution factor * sigma_split(data);
given physics-sample tracks, the ratio of their width to sigma_truth.
Core fit: an iterated Gaussian width inside +- k widths, corrected for the truncation of a Gaussian at k; its error
is the Gaussian-parent asymptotic error of that iterated estimator (core_rel_error; about 1.5 sigma/sqrt(2 N) at
k = 2), N the pairs in the window.

Verdicts (the page's statuses; key "verdict", per bin and overall), first match wins: insufficient-pairs,
correlated-halves, unequal-halves-untested, unequal-halves,
sim-data-mismatch, pull-width-off, tails-dominate, ok-corrected, ok. Only ok and ok-corrected deliver a resolution
(the corrected one); under the others "resolution" is null and the numbers are diagnostics, marked not a
resolution. ok-corrected: the halves differ in their attributes, the simulated half widths differ beyond
declared_fraction, or the factor differs from 1 by more than two standard errors (this tool's convention for
"beyond its error"). The overall verdict is the first verdict, in that order, met by any bin.
The run status (key "status", core.status vocabulary) follows the overall verdict: "ok" for ok or ok-corrected,
"incomplete" for insufficient-pairs, "failed" for any other verdict, "rejected" for unusable input; every
report with a non-zero exit code carries "error".
Exit codes: 0 ok or ok-corrected (every bin), 1 any other verdict, 2 rejected input, 3 insufficient-pairs (incomplete).
--example-out FILE writes a seeded synthetic input instead (equal halves with simulation pairs and the full
track the mean of its halves, so its verdict is ok-corrected: the factor is 1/sqrt(2); labelled synthetic:
status_label, status_labels and not_observed true), status "written", exit 0.
Labels (contracts/validate.py STICKY_STATUSES, NOT_OBSERVED_STATUSES, UPGRADED; core/status.py, imported): the
input's "status_label" and "status_labels" tokens (strings or lists, split on commas, semicolons and whitespace,
case-insensitive) must be core.status artifact labels; a "status" token is an artifact label or a core run status,
which carries core.status.artifact_labels(status, ()) (nothing for ok/written/converged, failed for
fail/not-converged/invalid/rerun-required, unvalidated for incomplete) and is rejected when that is None (rejected,
error, refused, missing-dependency, not-run); any other token, or a non-string value, is rejected (exit 2, JSON
with status rejected, status_label, status_labels carried so far, error; nothing written). The sticky labels
(failed, unvalidated, preliminary, synthetic, asimov, user-supplied) survive into the report and --out; the label
keys are matched case-insensitively;
--status (default None, any artifact label) is added, never replaces them, and an upgrading --status (observed,
validated-in-scope) on such an input is rejected; projection or outside-validated-range is added and kept. An
input's own non-sticky label is never adopted. "status_labels" lists every carried label, "not_observed" is true
for synthetic or asimov; "status_label" is the first of failed, synthetic, asimov, preliminary, user-supplied,
unvalidated among them (else --status; else unvalidated). The run's own status is then mapped through
core.status.artifact_labels: failed adds failed, incomplete adds unvalidated (also after --status observed). The
input's "description" is
echoed as input_description. This tool's outputs have not been compared with a qualifying dataset. An agreement test
between two split measurements (chi2 of the difference) is hep-statistics split_consistency.py.

Run: python3 <plugin root>/skills/hep-detector/scripts/split_track_resolution.py --input split.json --status unvalidated
     python3 <plugin root>/skills/hep-detector/scripts/split_track_resolution.py --example-out split.json
Standard library only.
"""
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
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, EXIT_BAD_INPUT, EXIT_INCOMPLETE,  # noqa: E402
                         EXIT_NEGATIVE, EXIT_OK, RUN_STATUSES, add_status_argument, artifact_labels)

LABEL = "[General method]"
ORDER = ("insufficient-pairs", "correlated-halves", "unequal-halves-untested", "unequal-halves", "sim-data-mismatch",
         "pull-width-off", "tails-dominate", "ok-corrected", "ok")
DELIVERS = ("ok", "ok-corrected")
BOUNDS = {"split_width": 0.1, "fit_error_ratio": 0.2, "correlation_bound": 0.1, "pull_band": 0.1, "tails_ratio": 1.5,
          "min_pairs": 200}
ATTRS = ("hits", "lever_arm", "field_region", "material")
FACTOR_NSIGMA = 2.0


class InputError(Exception):
    pass


def _num(x, what):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise InputError(f"{what} must be a finite number, got {x!r}")
    return float(x)


def parse_config(cfg):
    if not isinstance(cfg, dict):
        raise InputError("config must be an object")
    need = ("core_range_sigma", "truncation_fraction", "declared_fraction", "split_width_tolerance",
            "correlation_bound", "pull_band", "tails_ratio", "min_data_pairs", "min_sim_pairs")
    for k in need:
        if k not in cfg:
            raise InputError(f"config: missing {k!r} (fixed before the fit; no default)")
    out = {k: _num(cfg[k], f"config {k}") for k in need if k != "split_width_tolerance"}
    swt = cfg["split_width_tolerance"]
    if not isinstance(swt, dict) or set(swt) != {"split_width", "fit_error_ratio"}:
        raise InputError("config split_width_tolerance must be {\"split_width\": .., \"fit_error_ratio\": ..}")
    out["tol_split"] = _num(swt["split_width"], "split_width_tolerance split_width")
    out["tol_ratio"] = _num(swt["fit_error_ratio"], "split_width_tolerance fit_error_ratio")
    checks = [(out["core_range_sigma"] > 0, "core_range_sigma must be > 0"),
              (0.5 < out["truncation_fraction"] < 1, "truncation_fraction must be in (0.5, 1)"),
              (out["declared_fraction"] > 0, "declared_fraction must be > 0"),
              (0 < out["tol_split"] <= BOUNDS["split_width"], "split_width tolerance must be in (0, 0.1]"),
              (0 < out["tol_ratio"] <= BOUNDS["fit_error_ratio"], "fit_error_ratio tolerance must be in (0, 0.2]"),
              (0 < out["correlation_bound"] <= BOUNDS["correlation_bound"], "correlation_bound must be in (0, 0.1]"),
              (0 < out["pull_band"] <= BOUNDS["pull_band"], "pull_band must be in (0, 0.1]"),
              (1 < out["tails_ratio"] <= BOUNDS["tails_ratio"], "tails_ratio must be in (1, 1.5]"),
              (out["min_data_pairs"] >= BOUNDS["min_pairs"], "min_data_pairs must be >= 200"),
              (out["min_sim_pairs"] >= BOUNDS["min_pairs"], "min_sim_pairs must be >= 200")]
    for ok, msg in checks:
        if not ok:
            raise InputError(f"config: {msg} (tool convention)")
    return out


def parse_sample(s, what, sim):
    if not isinstance(s, dict):
        raise InputError(f"{what} must be an object")
    keys = ["v1", "v2", "e1", "e2"] + (["true", "full"] if sim else [])
    cols = {}
    for k in keys:
        col = s.get(k)
        if not isinstance(col, list):
            raise InputError(f"{what}: {k!r} must be a list")
        cols[k] = [_num(x, f"{what} {k}") for x in col]
    n = len(cols["v1"])
    if any(len(c) != n for c in cols.values()):
        raise InputError(f"{what}: columns differ in length")
    if any(e <= 0 for e in cols["e1"] + cols["e2"]):
        raise InputError(f"{what}: fit errors must be > 0")
    for k in ("shared_hits", "shared_seed", "common_constraint"):
        col = s.get(k, [0] * n)
        if not isinstance(col, list) or len(col) != n:
            raise InputError(f"{what}: {k!r} must be a list of length {n}")
        cols[k] = col
    halves = s.get("halves")
    if not isinstance(halves, dict) or set(halves) != {"1", "2"}:
        raise InputError(f"{what}: 'halves' must give attributes for halves '1' and '2'")
    for h in ("1", "2"):
        if not isinstance(halves[h], dict) or any(a not in halves[h] for a in ATTRS):
            raise InputError(f"{what}: half {h} needs {', '.join(ATTRS)}")
    cols["halves"] = {h: {a: halves[h][a] for a in ATTRS} for h in ("1", "2")}
    cols["n"] = n
    return cols


def _phi(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)


def _Phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def core_width(xs, k):
    """Iterated Gaussian core: mean and width inside +- k widths, corrected for the truncation at k; (mu, sigma,
    n_window, sigma_error)."""
    if len(xs) < 3:
        return None
    s = sorted(xs)
    med = s[len(s) // 2]
    mad = sorted(abs(x - med) for x in s)[len(s) // 2]
    mu, sig = med, 1.4826 * mad if mad > 0 else (max(s) - min(s)) / 4 or 1.0
    corr = 1 - 2 * k * _phi(k) / (2 * _Phi(k) - 1)
    win = xs
    for _ in range(100):
        win = [x for x in xs if abs(x - mu) <= k * sig]
        if len(win) < 3:
            return None
        m = sum(win) / len(win)
        v = sum((x - m) ** 2 for x in win) / (len(win) - 1)
        width_next = math.sqrt(v / corr)
        done = abs(width_next - sig) < 1e-10 * sig and abs(m - mu) < 1e-10 * sig
        mu, sig = m, width_next
        if done:
            break
    return mu, sig, len(win), sig * core_rel_error(k) / math.sqrt(len(win))


def _m2(k):
    return 1 - 2 * k * _phi(k) / (2 * _Phi(k) - 1)


def core_rel_error(k):
    """sqrt(n) times the relative error of the iterated core width (Gaussian parent): the truncated-variance error
    0.5 sqrt(m4 - m2^2) / m2 of a window at +- k, amplified by 1 / (1 - g'), g' = (k / 2) m2'(k) / m2(k) the slope of
    the window iteration at its fixed point."""
    P = 2 * _Phi(k) - 1
    m2 = _m2(k)
    m4 = 3 - 2 * _phi(k) * (k ** 3 + 3 * k) / P
    h = 1e-5
    slope = (k / 2) * (_m2(k + h) - _m2(k - h)) / (2 * h) / m2
    return 0.5 * math.sqrt(m4 - m2 * m2) / m2 / (1 - slope)


def truncated_rms(xs, frac):
    s = sorted(xs)
    cut = int(round(len(s) * (1 - frac) / 2))
    t = s[cut:len(s) - cut] if cut else s
    m = sum(t) / len(t)
    return math.sqrt(sum((x - m) ** 2 for x in t) / len(t))


def gaussian_trunc_factor(frac):
    """Truncated RMS of a unit Gaussian keeping the central fraction frac."""
    lo, hi = 0.0, 10.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if 2 * _Phi(mid) - 1 < frac:
            lo = mid
        else:
            hi = mid
    k = 0.5 * (lo + hi)
    return math.sqrt(1 - 2 * k * _phi(k) / (2 * _Phi(k) - 1))


def correlation(a, b):
    n = len(a)
    ma, mb = sum(a) / n, sum(b) / n
    sab = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    saa = sum((x - ma) ** 2 for x in a)
    sbb = sum((y - mb) ** 2 for y in b)
    return sab / math.sqrt(saa * sbb) if saa > 0 and sbb > 0 else 0.0


def rel_diff(a, b):
    return abs(a - b) / min(abs(a), abs(b)) if min(abs(a), abs(b)) > 0 else math.inf


def split_stats(smp, cfg):
    k = cfg["core_range_sigma"]
    d = [a - b for a, b in zip(smp["v1"], smp["v2"])]
    core = core_width(d, k)
    pulls = [x / math.sqrt(e1 * e1 + e2 * e2) for x, e1, e2 in zip(d, smp["e1"], smp["e2"])]
    pc = core_width(pulls, k)
    if core is None or pc is None:
        raise InputError("too few pairs for a core fit")
    trms = truncated_rms(d, cfg["truncation_fraction"])
    flags = sum(1 for x in smp["shared_hits"] if x) + sum(1 for x in smp["shared_seed"] if x) \
        + sum(1 for x in smp["common_constraint"] if x)
    return {"n_pairs": smp["n"], "sigma_diff": core[1], "sigma_split": core[1] / math.sqrt(2),
            "sigma_split_error": core[3] / math.sqrt(2), "mean_diff": core[0],
            "pull_width": pc[1], "pull_width_error": pc[3], "truncated_rms": trms,
            "tails_ratio": trms / (core[1] * gaussian_trunc_factor(cfg["truncation_fraction"])),
            "fit_error_ratio": (sum(smp["e2"]) / len(smp["e2"])) / (sum(smp["e1"]) / len(smp["e1"])),
            "pairs_with_shared_hits_seed_or_constraint": flags}


def analyse_bin(b, cfg):
    label = b.get("label")
    data_sample = parse_sample(b.get("data"), f"bin {label!r} data", False)
    sim = parse_sample(b["sim"], f"bin {label!r} sim", True) if b.get("sim") is not None else None
    k = cfg["core_range_sigma"]
    st = None
    if data_sample["n"] < cfg["min_data_pairs"] or (sim is not None and sim["n"] < cfg["min_sim_pairs"]):
        st = "insufficient-pairs"
        if data_sample["n"] < 10 or (sim is not None and sim["n"] < 10):
            return {"label": label, "verdict": st, "n_data_pairs": data_sample["n"],
                    "n_sim_pairs": sim["n"] if sim is not None else None, "resolution": None,
                    "note": "diagnostics only: not a resolution (too few pairs for any width)"}
    rep = {"label": label, "data": split_stats(data_sample, cfg)}
    if sim is not None:
        s = split_stats(sim, cfg)
        r1 = [v - t for v, t in zip(sim["v1"], sim["true"])]
        r2 = [v - t for v, t in zip(sim["v2"], sim["true"])]
        c1, c2 = core_width(r1, k), core_width(r2, k)
        tr = core_width([f - t for f, t in zip(sim["full"], sim["true"])], k)
        if c1 is None or c2 is None or tr is None:
            raise InputError(f"bin {label!r}: too few simulation pairs for a core fit")
        inside = [(a, c) for a, c in zip(r1, r2) if abs(a - c1[0]) <= k * c1[1] and abs(c - c2[0]) <= k * c2[1]]
        rho = correlation([a for a, _ in inside], [c for _, c in inside]) if len(inside) > 2 else 0.0
        factor = tr[1] / s["sigma_split"]
        f_err = factor * math.sqrt((tr[3] / tr[1]) ** 2 + (s["sigma_split_error"] / s["sigma_split"]) ** 2)
        s.update({"half_width_1": c1[1], "half_width_2": c2[1], "half_error_correlation": rho,
                  "sigma_truth": tr[1], "sigma_truth_error": tr[3]})
        rep["sim"] = s
        rep["factor"] = {"value": factor, "error": f_err, "definition": "sigma_truth / sigma_split(sim)"}
        rep["corrected_resolution"] = factor * rep["data"]["sigma_split"]
        rep["corrected_resolution_error"] = rep["corrected_resolution"] * math.sqrt(
            (f_err / factor) ** 2 + (rep["data"]["sigma_split_error"] / rep["data"]["sigma_split"]) ** 2)
        ph = b.get("physics_sim")
        if ph is not None:
            if not isinstance(ph, dict) or not isinstance(ph.get("reco"), list) or not isinstance(ph.get("true"), list) \
                    or len(ph["reco"]) != len(ph["true"]):
                raise InputError(f"bin {label!r}: physics_sim needs equal-length 'reco' and 'true' lists")
            pw = core_width([_num(a, "physics_sim reco") - _num(t, "physics_sim true")
                             for a, t in zip(ph["reco"], ph["true"])], k)
            if pw is None:
                raise InputError(f"bin {label!r}: too few physics_sim tracks")
            rep["physics_sample_ratio"] = pw[1] / tr[1]
            rep["corrected_resolution_physics_sample"] = rep["corrected_resolution"] * rep["physics_sample_ratio"]
    d = rep["data"]
    if st is None and (d["pairs_with_shared_hits_seed_or_constraint"] or (
            sim is not None and (rep["sim"]["pairs_with_shared_hits_seed_or_constraint"]
                                 or abs(rep["sim"]["half_error_correlation"]) > cfg["correlation_bound"]))):
        st = "correlated-halves"
    if st is None and sim is None:
        st = "unequal-halves-untested"
    if st is None and sim["halves"] != data_sample["halves"]:
        st = "unequal-halves"
    if st is None and (rel_diff(d["sigma_split"], rep["sim"]["sigma_split"]) > cfg["tol_split"]
                       or rel_diff(d["fit_error_ratio"], rep["sim"]["fit_error_ratio"]) > cfg["tol_ratio"]):
        st = "sim-data-mismatch"
    if st is None and abs(d["pull_width"] - 1) > cfg["pull_band"]:
        st = "pull-width-off"
    if st is None and d["tails_ratio"] > cfg["tails_ratio"]:
        st = "tails-dominate"
    if st is None:
        unequal_attr = data_sample["halves"]["1"] != data_sample["halves"]["2"]
        unequal_width = rel_diff(rep["sim"]["half_width_1"], rep["sim"]["half_width_2"]) > cfg["declared_fraction"]
        factor_off = abs(rep["factor"]["value"] - 1) > FACTOR_NSIGMA * rep["factor"]["error"]
        rep["correction_reasons"] = [r for r, on in (("half attributes differ", unequal_attr),
                                                     ("simulated half widths differ", unequal_width),
                                                     ("factor differs from 1", factor_off)) if on]
        st = "ok-corrected" if rep["correction_reasons"] else "ok"
    rep["verdict"] = st
    if st in DELIVERS:
        rep["resolution"] = rep["corrected_resolution"]
        rep["resolution_error"] = rep["corrected_resolution_error"]
    else:
        rep["resolution"] = None
        rep["note"] = "diagnostics only: not a resolution"
    return rep


EXAMPLE_CONFIG = {"core_range_sigma": 2.0, "truncation_fraction": 0.98, "declared_fraction": 0.1,
                  "split_width_tolerance": {"split_width": 0.1, "fit_error_ratio": 0.2}, "correlation_bound": 0.1,
                  "pull_band": 0.1, "tails_ratio": 1.5, "min_data_pairs": 200, "min_sim_pairs": 200}


def example_input(seed, n=1000, sigma=0.01):
    """A seeded synthetic input: one bin, equal independent Gaussian halves of width sigma (c/GeV) in data and in
    simulation; the simulated full track is the error-weighted mean of its halves."""
    import random
    rng = random.Random(seed)
    halves = {h: {"hits": 20, "lever_arm": 400.0, "field_region": "uniform", "material": "nominal"} for h in "12"}

    def smp(sim):
        out = {k: [] for k in ("v1", "v2", "e1", "e2", "true", "full")}
        for _ in range(n):
            t = rng.uniform(-1, 1)
            v1, v2 = t + rng.gauss(0, sigma), t + rng.gauss(0, sigma)
            for k, v in (("v1", v1), ("v2", v2), ("e1", sigma), ("e2", sigma), ("true", t), ("full", 0.5 * (v1 + v2))):
                out[k].append(v)
        if not sim:
            del out["true"], out["full"]
        out.update({"shared_hits": [0] * n, "shared_seed": [False] * n, "common_constraint": [False] * n,
                    "halves": halves})
        return out
    return {"status_label": "synthetic", "status_labels": ["synthetic"], "not_observed": True,
            "description": "synthetic split-track input written by "
            "split_track_resolution.py --example-out", "variable": "q/p", "unit": "c/GeV", "binning_variable": "p",
            "config": EXAMPLE_CONFIG, "bins": [{"label": "example", "data": smp(False), "sim": smp(True)}]}


# The label vocabularies are the repository's own (contracts/validate.py STICKY_STATUSES, NOT_OBSERVED_STATUSES,
# UPGRADED; core/status.py ARTIFACT_LABELS, RUN_STATUSES, artifact_labels), imported, not copied. A sticky label an
# input carries survives into the report and every file the run writes; --status adds to it, never removes. The
# reported status_label is the first carried label in this tool's precedence: failed, then the not-observed labels
# (synthetic, asimov), then the other sticky labels in STICKY_STATUSES order with unvalidated last.
_FIRST = ["failed"] + [x for x in NOT_OBSERVED_STATUSES if x != "failed"]
STICKY_LABELS = tuple(_FIRST + [x for x in STICKY_STATUSES if x not in _FIRST and x != DEFAULT_LABEL]
                      + [DEFAULT_LABEL])
TOKEN_SPLIT = re.compile(r"[,;\s]+")


def carried_labels(doc):
    """The sticky labels an input declares (rule: case-insensitive tokens split on commas, semicolons and whitespace;
    a non-string value is rejected). In "status_label" and "status_labels" every token must be a core.status
    ARTIFACT_LABELS label. In "status" a token is either an artifact label or a core run status s, which carries
    exactly core.status.artifact_labels(s, ()): nothing for ok/written/converged, failed for fail/not-converged/...,
    unvalidated for incomplete; a run status that allows no artifact (rejected, error, refused, missing-dependency,
    not-run) rejects the input. Any other token is rejected. A rejection is an InputError whose .carried lists the
    sticky labels found so far. A non-sticky label (observed, validated-in-scope, projection, ...) is never carried."""
    found = []

    def fail(msg):
        err = InputError(msg)
        err.carried = [x for x in STICKY_LABELS if x in found]
        raise err

    if not isinstance(doc, dict):
        return []
    for raw_key, v in doc.items():  # key names are case-insensitive, as in the CSV rule
        key = raw_key.lower() if isinstance(raw_key, str) else None
        if key not in ("status", "status_label", "status_labels"):
            continue
        items = [v] if isinstance(v, str) else v if isinstance(v, list) else None
        if items is None or not all(isinstance(x, str) for x in items):
            fail(f"input {key!r} must be a label string or a list of label strings")
        for token in (t for t in TOKEN_SPLIT.split(" ".join(items).lower()) if t):
            if token in ARTIFACT_LABELS:
                labels = [token]
            elif key == "status" and token in RUN_STATUSES:
                labels = artifact_labels(token, ())
                if labels is None:
                    fail(f"input 'status' {token!r}: a run with this status leaves no artifact to read")
            else:
                fail(f"input {key!r}: unknown {'status' if key == 'status' else 'status label'} {token!r}; known "
                     f"labels: {', '.join(ARTIFACT_LABELS)}" + (f"; run statuses: {', '.join(RUN_STATUSES)}"
                                                               if key == "status" else ""))
            found.extend(x for x in labels if x in STICKY_STATUSES)
    return [x for x in STICKY_LABELS if x in found]


def resolve_labels(given, carried):
    """(status_label, status_labels): the carried sticky labels plus --status (any ARTIFACT_LABELS value; a non-sticky
    one such as projection is added and kept); unvalidated when neither is given. An upgrading --status (UPGRADED)
    on an input that carries a sticky label is an InputError (rejected, exit 2)."""
    if given in UPGRADED and carried:
        raise InputError(f"--status {given} would remove the input's sticky label(s) {', '.join(carried)}; a run "
                         "never upgrades an input's label")
    labels = list(carried) + ([given] if given is not None and given not in carried else [])
    labels = labels or [DEFAULT_LABEL]
    return next((x for x in STICKY_LABELS if x in labels), labels[0]), labels


def set_labels(report, given, carried):
    """status_label, every carried label (status_labels) and not_observed (NOT_OBSERVED_STATUSES) on a report."""
    report["status_label"], report["status_labels"] = resolve_labels(given, carried)
    report["not_observed"] = any(x in NOT_OBSERVED_STATUSES for x in report["status_labels"])


def add_run_status(report):
    """Map the run's own status through core.status.artifact_labels: a failed run adds failed and an incomplete one
    (insufficient-pairs) unvalidated to the labels already resolved, so such a run is never labelled observed alone."""
    labels = artifact_labels(report["status"], report["status_labels"])
    if labels is None:  # no artifact may exist from this run
        return
    report["status_labels"] = labels
    report["status_label"] = next((x for x in STICKY_LABELS if x in labels), labels[0])
    report["not_observed"] = any(x in NOT_OBSERVED_STATUSES for x in labels)


def run_status(verdict):
    if verdict in DELIVERS:
        return "ok"
    return "incomplete" if verdict == "insufficient-pairs" else "failed"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Resolution from two independent track halves, with the simulation "
                                 "correction for unequal halves.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--input", help="split-track input JSON (see the module docstring)")
    src.add_argument("--example-out", help="write a seeded synthetic example input here and stop")
    ap.add_argument("--seed", type=int, default=1, help="random seed of --example-out (default 1)")
    ap.add_argument("--out", help="write the JSON report here as well as to stdout")
    add_status_argument(ap, default=None, help_text="status label of the inputs, added to the sticky labels the "
                        "input carries (never replacing them; an upgrading label on such an input is rejected)")
    args = ap.parse_args(argv)
    if args.example_out:
        report = {"tool": "split_track_resolution", "label": LABEL, "status_label": "synthetic",
                  "status_labels": ["synthetic"], "not_observed": True}
        try:
            Path(args.example_out).write_text(json.dumps(example_input(args.seed)) + "\n", encoding="utf-8")
        except OSError as e:
            report.update({"status": "rejected", "error": f"cannot write --example-out: {e}"})
            print(json.dumps(report, indent=1))
            return EXIT_BAD_INPUT
        report.update({"status": "written", "out": str(args.example_out), "seed": args.seed,
                       "next": f"split_track_resolution.py --input {args.example_out}"})
        print(json.dumps(report, indent=1))
        return EXIT_OK
    report = {"tool": "split_track_resolution", "label": LABEL}
    set_labels(report, args.status, [])
    try:
        p = Path(args.input)
        if not p.is_file():
            raise InputError(f"input file not found: {args.input}")
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
            raise InputError(f"cannot read {args.input}: {e}")
        if not isinstance(doc, dict):
            raise InputError("input must be a JSON object")
        carried = carried_labels(doc)
        set_labels(report, None, carried)  # kept if --status upgrades
        set_labels(report, args.status, carried)
        if isinstance(doc.get("description"), str):
            report["input_description"] = doc["description"]
        cfg = parse_config(doc.get("config"))
        bins = doc.get("bins")
        if not isinstance(bins, list) or not bins:
            raise InputError("bins must be a non-empty list")
        reps = [analyse_bin(b if isinstance(b, dict) else {}, cfg) for b in bins]
    except (InputError, ArithmeticError, ValueError) as e:
        msg = str(e) if isinstance(e, InputError) else f"numerical range: {type(e).__name__}: {e}"
        if getattr(e, "carried", None) is not None:  # rejected while reading the labels: what was carried so far
            set_labels(report, None, e.carried)
        report.update({"status": "rejected", "reasons": [msg], "error": msg})
        print(json.dumps(report, indent=1))
        return EXIT_BAD_INPUT
    overall = min((r["verdict"] for r in reps), key=ORDER.index)
    report.update({"status": run_status(overall), "verdict": overall, "variable": doc.get("variable"),
                   "unit": doc.get("unit"),
                   "binning_variable": doc.get("binning_variable"), "config": doc.get("config"),
                   "conventions": {"verdict_order": list(ORDER), "delivers_resolution": list(DELIVERS),
                                   "factor_beyond_error": f"{FACTOR_NSIGMA:g} standard errors",
                                   "bounds": BOUNDS},
                   "bins": reps})
    add_run_status(report)
    if overall not in DELIVERS:
        report["error"] = f"verdict {overall}: no resolution delivered (the numbers are diagnostics)"
    try:
        text = json.dumps(report, indent=1, allow_nan=False)
    except ValueError:
        msg = "numerical range: a result is not finite; the inputs are outside the representable range"
        print(json.dumps({"tool": "split_track_resolution", "label": LABEL, "status_label": report["status_label"],
                          "status_labels": report["status_labels"], "not_observed": report["not_observed"],
                          "status": "rejected", "reasons": [msg],
                          "error": msg}, indent=1))
        return EXIT_BAD_INPUT
    if args.out:
        try:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        except OSError as e:
            print(json.dumps({"tool": "split_track_resolution", "status": "rejected",
                              "reasons": [f"cannot write --out: {e}"], "error": f"cannot write --out: {e}",
                              "status_label": report["status_label"],
                              "status_labels": report["status_labels"],
                              "not_observed": report["not_observed"]}, indent=1))
            return EXIT_BAD_INPUT
    print(text)
    if overall in DELIVERS:
        return EXIT_OK
    return EXIT_INCOMPLETE if overall == "insufficient-pairs" else EXIT_NEGATIVE


if __name__ == "__main__":
    sys.exit(main())
