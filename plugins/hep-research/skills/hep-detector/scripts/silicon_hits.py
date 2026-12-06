#!/usr/bin/env python3
"""Silicon strip and pixel clustering, hit position and cluster charge, the f(eta) closure, the Lorentz-angle and pull
checks, and the export of hits to the acts-tracking T07HITS1 data file.

Purpose: the Tool hooks of <plugin root>/skills/hep-detector/references/silicon-hit-reconstruction.md, with every
choice stated in the output. Thresholds are in noise units (signal > k N per channel; cluster: sum S / sqrt(sum N^2),
the quadrature cluster noise of frontend_response.py) or in electrons with the noise in electrons. Angles are from
the sensor normal, per view, in degrees. Lengths are in um; the T07 export is in mm.

Subcommands:
- reconstruct CHANNELS.json --config CONFIG.json: clusters and 1D/2D hits (format silicon-hits/1).
  Strips: contiguous channels above the neighbour cut holding a seed; optional valley split (a second seed maximum
  whose valley lies more than thresholds.split_valley below the lower peak; the valley channel goes to the side with
  the larger adjacent signal). Pixels: sides-and-corners connectivity; no splitting (trained splitters are hep-ml's).
  Masked (bad, dead, noisy) channels are excluded; a cluster touching one or the sensor edge gets status 'edge'.
  Estimator by the expected charge width W = D |tan(theta) + tan(theta_L)| (the page's alpha = 90 deg + theta), not
  the observed size: one channel -> channel centre, uncertainty pitch/sqrt(12) unless an uncertainty class covers
  it ('single-channel'); a saturated channel inside -> geometric centre of the saturated channels ('saturated');
  strips with W/p > estimator.wide_width_pitches -> head-tail ('wide'); otherwise eta with f(eta) when the config
  has f(eta) tables for the layout, else the centre of gravity (estimator.cog_weighting signal or noise). Without a
  track angle, strips are chosen by observed size (estimator.wide_size_without_angle), said in the reasons. Pixels:
  per projection, the end-pixel estimator, or a supplied template set (chi2 with N_j of the page's Relations), whose
  positions are quoted at mid-plane and get no Lorentz shift. The Lorentz shift D tan(theta_L)/2 (signed per view:
  positive tan_theta_L means the charge drifts toward +u or +v) is subtracted from multi-channel strip positions and
  from every pixel position, as the page says. Charge: sum of signals in electrons, times cos(theta) from both view
  angles, times a charge-table factor per eta bin (impact position). f(eta) and charge tables are chosen by layout,
  angle bin, the corrected charge (charge_e) and the sensor conditions; ranges are half-open [lo, hi). A table, theta_L
  or uncertainty class that does not cover the cluster gives status 'out-of-range' and a null value for what it
  would have given, never a silent estimate. Hits: two strip views of one plane and readout region give 2D hits
  ('ok', or 'ambiguous' for every combination when a view has more than one cluster); one view gives 1D hits;
  pixel clusters give 2D hits.
- build-feta SAMPLE.json --spec SPEC.json: f(eta) per charge range and angle bin as the empirical cumulative
  distribution of eta on a uniform-illumination sample, tabulated at spec.points nodes, with its provenance (sample
  sha256 and id, layout, ranges, entries) and the chi2 flatness test of dN/deta (spec.flatness bins and p_min).
- closure SAMPLE.json --feta TABLE.json --spec SPEC.json: the page's closure test with the uncorrected centre of
  gravity as negative control, per spec bin, on the full bin and its low- and high-edge sub-samples (spec.edge_axis,
  spec.edge_width); statistic max_b |mean residual_b - mean over intercept bins| against spec.fraction times the
  bin's expected_resolution_um. The sample must differ from the one that built the table (sha256 and sample_id).
- lorentz-check SCAN.json --spec SPEC.json: theta_L from the parabola minimum of the mean cluster size versus
  angle (field_on), with the field-off scan as control (spec.tolerance_deg, below half spec.expected_theta_L_deg).
- pull-check RESIDUALS.json --spec SPEC.json: pull widths per class on subsample A, rescaled there and re-checked
  on the disjoint subsample B (spec.tolerance, spec.min_count, spec.width rms or mad).
- example [--write-inputs DIR] [--out FILE]: reconstruct a built-in synthetic event (two strip views of plane 1,
  a pixel sensor on plane 2), status_label synthetic; --write-inputs writes its channels.json and config.json as
  templates of the input formats.
- export-acts HITS.json --out FILE --ambiguous keep|drop [--drop-1d]: the 2D hits of a silicon-hits/1 product as a
  T07HITS1 data file (plane 1..8, loc0_mm = u, loc1_mm = v on the 2^-30 mm grid, sorted by plane and position, one
  sigma per coordinate for the whole file). Differing sigmas, a plane outside 1..8, a null position or a 1D hit
  (without --drop-1d) are refused (rejected, exit 2).

Check statuses (closure, lorentz-check, pull-check): passed, failed, inconclusive, rescaled; the worst wins
(failed, inconclusive, rescaled, passed). The run status and exit code follow core/status.py: passed and rescaled 0,
failed 1, inconclusive 'incomplete' 3; bad input 'rejected' 2.
Labels (the Stage D input-label rule; lists imported from contracts/validate.py and core/status.py): every input the
run reads, including a file named by path inside another (config.feta, the closure --feta 'tables'; resolved
relative to the file that names it), contributes the tokens of its status, status_label and status_labels keys
(any case; split at commas, semicolons, whitespace). status_label(s) tokens must be artifact labels; a status token
is an artifact label or a run status, carried as core.status.artifact_labels(status, ()) (ok: nothing, fail: failed,
incomplete: unvalidated); a run status that allows no artifact (rejected, refused, error, ...), an unknown token or a
non-string value is rejected (exit 2, nothing written). The sticky ones (STICKY_STATUSES) are carried; an input's
non-sticky label is never adopted. --status (default None, then unvalidated) is added, never replaces them; an
upgrading --status (UPGRADED: observed, validated-in-scope) when a sticky label is carried is rejected (exit 2,
nothing written). stdout, every rejection and every file written (reconstruct and example --out, example
--write-inputs templates, build-feta --out) carry status_label (first of: failed, synthetic, asimov, preliminary,
user-supplied, unvalidated, then the --status value), status_labels (all), carried_labels (from the inputs) and
not_observed (synthetic or asimov carried). export-acts writes the binary T07HITS1 file, which holds no label, and
beside it the JSON sidecar <file>.labels.json with the same keys. The silicon-hits/1 'label' key is the method tag,
not a status. A run's files are written together or not at all: every destination is checked first, each file goes
to a temporary file in its own folder, and all are moved into place (the T07 binary before its sidecar) only after
every one is written; on any failure the run removes what it created and is rejected (exit 2). A destination that is
a symbolic link to a file is replaced by the new file (the link's target is not written through), and an older file
restored after a failure gets its content back, not its permissions or inode. example is synthetic. No qualifying
channel-level benchmark exists, so results are unvalidated, or synthetic in tests.
Charge from many layers: multisample_pid.py. Run:
  python3 <plugin root>/skills/hep-detector/scripts/silicon_hits.py reconstruct channels.json --config config.json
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
import hashlib
import json
import math
import os
import re
import struct
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, add_status_argument,  # noqa: E402
                         artifact_labels, exit_code)

LABEL = "[General method]"
SQRT12 = math.sqrt(12.0)
CHECK_ORDER = ("failed", "inconclusive", "rescaled", "passed")
RUN_STATUS = {"passed": "passed", "rescaled": "ok", "failed": "failed", "inconclusive": "incomplete"}
T07_MAGIC, T07_ROLE, T07_PLANES = b"T07HITS1", b"reconstruction-input", 8
T07_GRID = 2.0 ** 30
CONVENTIONS = {
    "thresholds": "noise units (signal > k N; cluster sum S / sqrt(sum N^2) > k) or electrons with the noise in electrons",
    "angle": "degrees from the sensor normal, per view; W = D |tan(theta) + tan(theta_L)|",
    "lorentz": "tan_theta_L > 0: charge drifts toward +u (+v); the shift D tan(theta_L)/2 is subtracted",
    "lengths": "um; the T07 export in mm",
    "ranges": "half-open [lo, hi); a string range is an exact tag",
}


class InputError(ValueError):
    pass


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "status_label": DEFAULT_LABEL, "status_labels": [DEFAULT_LABEL],
                          "carried_labels": [], "not_observed": False, "error": message}, indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


# ----------------------------------------------------------------------------------------------------------- inputs

def load_json(path, what):
    p = Path(path)
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise InputError(f"{what}: cannot read {path}: {exc.strerror or exc}") from None
    try:
        return json.loads(raw.decode("utf-8")), hashlib.sha256(raw).hexdigest()
    except (UnicodeDecodeError, ValueError) as exc:
        raise InputError(f"{what}: {path} is not JSON: {exc}") from None


def num(value, what, positive=False, nonneg=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{what}: {value!r} is not a number")
    v = float(value)
    if not math.isfinite(v):
        raise InputError(f"{what}: {value!r} is not finite")
    if positive and v <= 0:
        raise InputError(f"{what}: {value!r} must be positive")
    if nonneg and v < 0:
        raise InputError(f"{what}: {value!r} must not be negative")
    return v


def need(d, key, what):
    if not isinstance(d, dict) or key not in d:
        raise InputError(f"{what}: missing '{key}'")
    return d[key]


def check_range(rng, what):
    if isinstance(rng, str):
        return rng
    if not isinstance(rng, list) or len(rng) != 2:
        raise InputError(f"{what}: a range is [lo, hi] or a tag string")
    lo, hi = num(rng[0], what), num(rng[1], what)
    if not lo < hi:
        raise InputError(f"{what}: lo must be below hi")
    return [lo, hi]


def covers(valid, ctx):
    """None when every range of `valid` holds the context value, else the reason."""
    for key, rng in (valid or {}).items():
        value = ctx.get(key)
        if value is None:
            return f"{key} unknown"
        if isinstance(rng, str):
            if value != rng:
                return f"{key} {value!r} is not {rng!r}"
        elif not (rng[0] <= value < rng[1]):
            return f"{key} {value} outside [{rng[0]}, {rng[1]})"
    return None


def interp(xs, ys, x):
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x:
            lo = mid
        else:
            hi = mid
    t = (x - xs[lo]) / (xs[hi] - xs[lo])
    return ys[lo] + t * (ys[hi] - ys[lo])


def check_feta_table(t, what):
    eta = [num(x, f"{what}.eta") for x in need(t, "eta", what)]
    f = [num(x, f"{what}.f") for x in need(t, "f", what)]
    if len(eta) < 2 or len(eta) != len(f):
        raise InputError(f"{what}: eta and f need the same length, at least 2")
    if any(b <= a for a, b in zip(eta, eta[1:])) or any(b < a for a, b in zip(f, f[1:])):
        raise InputError(f"{what}: eta must increase and f must not decrease")
    if eta[0] > 0 or eta[-1] < 1 or f[0] < 0 or f[-1] > 1:
        raise InputError(f"{what}: f(eta) must span eta 0 to 1 with f in [0, 1]")
    valid = {k: check_range(v, f"{what}.valid.{k}") for k, v in (t.get("valid") or {}).items()}
    return {"layout": need(t, "layout", what), "valid": valid, "eta": eta, "f": f,
            "provenance": t.get("provenance"), "flat": t.get("flat")}


def tables_from(value, base, what, seen=None):
    if isinstance(value, str):
        path = (base / value) if not os.path.isabs(value) else Path(value)  # relative to the file naming it
        doc, _ = load_json(path, what)
        if seen is not None:
            seen.append((doc, f"{what} file {path}"))  # a file the run reads: its labels are carried (Labels)
        value = need(doc, "tables", what)
    if not isinstance(value, list):
        raise InputError(f"{what}: a list of tables, or the path of a JSON file with 'tables'")
    return value


# ------------------------------------------------------------------------------------------------------ the config

def read_config(cfg, base, seen=None):
    if not isinstance(cfg, dict):
        raise InputError("config: not a JSON object")
    sig_unit = need(cfg, "signal_unit", "config")
    noise_unit = need(cfg, "noise_unit", "config")
    for name, u in (("signal_unit", sig_unit), ("noise_unit", noise_unit)):
        if u not in ("ADC", "electrons"):
            raise InputError(f"config.{name}: ADC or electrons")
    th = need(cfg, "thresholds", "config")
    unit = need(th, "unit", "config.thresholds")
    if unit not in ("noise", "electrons"):
        raise InputError("config.thresholds.unit: noise or electrons")
    if unit == "electrons" and noise_unit != "electrons":
        raise InputError("config.thresholds: thresholds in electrons need the noise in electrons (noise_unit)")
    thr = {"unit": unit}
    for k in ("seed", "neighbour", "cluster"):
        thr[k] = num(need(th, k, "config.thresholds"), f"config.thresholds.{k}", nonneg=True)
    if thr["neighbour"] > thr["seed"]:
        raise InputError("config.thresholds: the neighbour cut must not exceed the seed cut")
    split = th.get("split_valley")
    thr["split_valley"] = None if split is None else num(split, "config.thresholds.split_valley", positive=True)
    est = need(cfg, "estimator", "config")
    estimator = {"wide_width_pitches": num(need(est, "wide_width_pitches", "config.estimator"),
                                           "config.estimator.wide_width_pitches", positive=True),
                 "wide_size_without_angle": int(num(need(est, "wide_size_without_angle", "config.estimator"),
                                                    "config.estimator.wide_size_without_angle", positive=True)),
                 "cog_weighting": est.get("cog_weighting", "signal")}
    if estimator["cog_weighting"] not in ("signal", "noise"):
        raise InputError("config.estimator.cog_weighting: signal or noise")
    layouts = {}
    for name, lay in need(cfg, "layouts", "config").items():
        w = f"config.layouts.{name}"
        kind = need(lay, "kind", w)
        if kind not in ("strip", "pixel"):
            raise InputError(f"{w}.kind: strip or pixel")
        dim = 1 if kind == "strip" else 2

        def vec(key, positive=False, integer=False, w=w, lay=lay, dim=dim):
            v = need(lay, key, w)
            v = [v] if dim == 1 and not isinstance(v, list) else v
            if not isinstance(v, list) or len(v) != dim:
                raise InputError(f"{w}.{key}: {dim} value(s)")
            out = [num(x, f"{w}.{key}", positive=positive) for x in v]
            if integer and any(x != int(x) for x in out):
                raise InputError(f"{w}.{key}: integers")
            return [int(x) for x in out] if integer else out
        L = {"kind": kind, "pitch_um": vec("pitch_um", True), "n_channels": vec("n_channels", True, True),
             "origin_um": vec("origin_um"),
             "thickness_um": num(need(lay, "thickness_um", w), f"{w}.thickness_um", positive=True),
             "gain_e_per_adc": num(lay.get("gain_e_per_adc", 1.0), f"{w}.gain_e_per_adc", positive=True),
             "saturation_adc": (None if lay.get("saturation_adc") is None
                                else num(lay["saturation_adc"], f"{w}.saturation_adc", positive=True)),
             "implant_pitch_um": lay.get("implant_pitch_um"),
             "valid": {k: check_range(v, f"{w}.valid.{k}") for k, v in (lay.get("valid") or {}).items()}}
        if (sig_unit == "ADC" or noise_unit == "ADC") and "gain_e_per_adc" not in lay:
            raise InputError(f"{w}: gain_e_per_adc is needed for signals or noise in ADC")
        noise = need(lay, "noise", w)
        n_total = L["n_channels"][0] * (L["n_channels"][1] if dim == 2 else 1)
        if kind == "strip" and isinstance(noise, list):
            if len(noise) != L["n_channels"][0]:
                raise InputError(f"{w}.noise: one value per channel")
            L["noise"] = [num(x, f"{w}.noise", positive=True) for x in noise]
        else:
            L["noise"] = num(noise, f"{w}.noise", positive=True)
        masked = set()
        for flag in ("bad", "dead", "noisy"):
            for ch in lay.get(flag, []):
                key = tuple(ch) if isinstance(ch, list) else (ch,)
                if len(key) != dim or any(isinstance(c, bool) or not isinstance(c, int) for c in key):
                    raise InputError(f"{w}.{flag}: channel indices ({'[col, row]' if dim == 2 else 'integers'})")
                masked.add(key)
        L["masked"] = masked
        L["n_total"] = n_total
        layouts[name] = L
    sensors = {}
    for name, s in need(cfg, "sensors", "config").items():
        w = f"config.sensors.{name}"
        lay = need(s, "layout", w)
        if lay not in layouts:
            raise InputError(f"{w}.layout: unknown layout {lay!r}")
        plane = need(s, "plane", w)
        if isinstance(plane, bool) or not isinstance(plane, int):
            raise InputError(f"{w}.plane: an integer")
        S = {"layout": lay, "plane": plane, "region": str(need(s, "region", w)),
             "field_T": num(s.get("field_T", 0.0), f"{w}.field_T"), "conditions": dict(s.get("conditions") or {})}
        if layouts[lay]["kind"] == "strip":
            S["view"] = need(s, "view", w)
            if S["view"] not in ("u", "v"):
                raise InputError(f"{w}.view: u or v")
        lor = s.get("lorentz")
        if lor is None and S["field_T"] != 0:
            raise InputError(f"{w}: a sensor in a field needs lorentz.tan_theta_L (signed per view)")
        if lor is not None:
            t = need(lor, "tan_theta_L", f"{w}.lorentz")
            views = ("u",) if layouts[lay]["kind"] == "strip" else ("u", "v")
            if not isinstance(t, dict):
                if len(views) == 2:
                    raise InputError(f"{w}.lorentz.tan_theta_L: {{u, v}} for a pixel sensor")
                t = {"u": t}
            S["lorentz"] = {"tan": {v: num(need(t, v, f"{w}.lorentz.tan_theta_L"), f"{w}.lorentz") for v in views},
                            "valid": {k: check_range(r, f"{w}.lorentz.valid.{k}")
                                      for k, r in (lor.get("valid") or {}).items()},
                            "provenance": lor.get("provenance")}
        sensors[name] = S
    feta = [check_feta_table(t, f"config.feta[{i}]")
            for i, t in enumerate(tables_from(cfg.get("feta", []), base, "config.feta", seen))]
    charge_tables = []
    for i, t in enumerate(cfg.get("charge_tables", [])):
        w = f"config.charge_tables[{i}]"
        edges = [num(x, f"{w}.eta_edges") for x in need(t, "eta_edges", w)]
        factor = [num(x, f"{w}.factor", positive=True) for x in need(t, "factor", w)]
        if len(edges) != len(factor) + 1 or any(b <= a for a, b in zip(edges, edges[1:])):
            raise InputError(f"{w}: increasing eta_edges, one more than factor")
        charge_tables.append({"layout": need(t, "layout", w), "edges": edges, "factor": factor,
                              "valid": {k: check_range(r, f"{w}.valid.{k}") for k, r in (t.get("valid") or {}).items()},
                              "provenance": t.get("provenance")})
    templates = []
    for i, t in enumerate(cfg.get("templates", [])):
        w = f"config.templates[{i}]"
        size = int(num(need(t, "size", w), f"{w}.size", positive=True))
        spread = [num(x, f"{w}.spread", positive=True) for x in need(t, "spread", w)]
        bins = []
        for j, b in enumerate(need(t, "bins", w)):
            prof = [num(x, f"{w}.bins[{j}].profile", nonneg=True) for x in need(b, "profile", f"{w}.bins[{j}]")]
            if len(prof) != size or sum(prof) <= 0:
                raise InputError(f"{w}.bins[{j}].profile: {size} values, not all zero")
            bins.append({"position_um": num(need(b, "position_um", f"{w}.bins[{j}]"), f"{w}.position_um"),
                         "profile": prof})
        if len(spread) != size or not bins:
            raise InputError(f"{w}: spread of {size} values and at least one bin")
        if need(t, "view", w) not in ("u", "v"):
            raise InputError(f"{w}.view: u or v")
        templates.append({"layout": need(t, "layout", w), "view": t["view"], "size": size, "spread": spread,
                          "bins": bins, "provenance": need(t, "provenance", w),
                          "valid": {k: check_range(r, f"{w}.valid.{k}") for k, r in (t.get("valid") or {}).items()}})
    classes = []
    for i, c in enumerate(need(cfg, "uncertainty", "config")):
        w = f"config.uncertainty[{i}]"
        size = need(c, "size", w)
        if not isinstance(size, list) or len(size) != 2:
            raise InputError(f"{w}.size: [lo, hi], inclusive")
        wp = c.get("width_pitches")
        classes.append({"kind": need(c, "kind", w), "layout": c.get("layout"), "estimator": c.get("estimator"),
                        "size": [num(size[0], w), num(size[1], w)],
                        "width_pitches": None if wp is None else check_range(wp, f"{w}.width_pitches"),
                        "sigma_um": num(need(c, "sigma_um", w), f"{w}.sigma_um", positive=True),
                        "scale": num(c.get("scale", 1.0), f"{w}.scale", positive=True),
                        "provenance": c.get("provenance")})
    return {"signal_unit": sig_unit, "noise_unit": noise_unit, "thresholds": thr, "estimator": estimator,
            "layouts": layouts, "sensors": sensors, "feta": feta, "charge_tables": charge_tables,
            "templates": templates, "uncertainty": classes}


# ------------------------------------------------------------------------------------------------------ clustering

def to_e(value, unit, gain):
    return value * gain if unit == "ADC" else value


def passes(signal, noise, cut, unit):
    return signal > (cut * noise if unit == "noise" else cut)


def cluster_cut(signals, noises, cut, unit):
    total = sum(signals)
    return total > (cut * math.sqrt(sum(n * n for n in noises)) if unit == "noise" else cut)


def strip_runs(sig, noise, masked, thr):
    """Contiguous runs above the neighbour cut that hold a seed, split at deep valleys. Returns (channels, split)."""
    n = len(sig)
    ok = [(i,) not in masked and passes(sig[i], noise[i], thr["neighbour"], thr["unit"]) for i in range(n)]
    runs, i = [], 0
    while i < n:
        if not ok[i]:
            i += 1
            continue
        j = i
        while j + 1 < n and ok[j + 1]:
            j += 1
        chans = list(range(i, j + 1))
        if any(passes(sig[k], noise[k], thr["seed"], thr["unit"]) for k in chans):
            runs.append(chans)
        i = j + 1
    out = []
    for chans in runs:
        pieces = split_run(chans, sig, noise, thr) if thr["split_valley"] is not None else [chans]
        out.extend((p, len(pieces) > 1) for p in pieces)
    return out


def split_run(chans, sig, noise, thr):
    s = [sig[k] for k in chans]
    peaks = [i for i in range(len(s)) if (i == 0 or s[i] > s[i - 1]) and (i == len(s) - 1 or s[i] >= s[i + 1])
             and passes(s[i], noise[chans[i]], thr["seed"], thr["unit"])]
    cuts = []
    for a, b in zip(peaks, peaks[1:]):
        m = min(range(a + 1, b), key=lambda k: s[k]) if b - a > 1 else None
        if m is None:
            continue
        depth = min(s[a], s[b]) - s[m]
        limit = thr["split_valley"] * (noise[chans[m]] if thr["unit"] == "noise" else 1.0)
        if depth > limit:
            cuts.append(m + 1 if s[m - 1] >= s[m + 1] else m)  # the valley channel joins the larger neighbour
    pieces, start = [], 0
    for c in cuts:
        pieces.append(chans[start:c])
        start = c
    pieces.append(chans[start:])
    return pieces


def pixel_clusters(pixels, noise, masked, thr, ncol, nrow):
    sig = {}
    for p in pixels:
        if not isinstance(p, list) or len(p) != 3:
            raise InputError("pixels: [col, row, signal] entries")
        c, r = p[0], p[1]
        if isinstance(c, bool) or isinstance(r, bool) or not isinstance(c, int) or not isinstance(r, int) \
                or not (0 <= c < ncol and 0 <= r < nrow):
            raise InputError(f"pixels: [{c}, {r}] is not a pixel of the layout")
        if (c, r) in sig:
            raise InputError(f"pixels: [{c}, {r}] given twice")
        sig[(c, r)] = p[2]
    keep = {k: v for k, v in sig.items() if k not in masked and passes(v, noise, thr["neighbour"], thr["unit"])}
    seen, out = set(), []
    for start in sorted(keep):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            c, r = stack.pop()
            comp.append((c, r))
            for dc in (-1, 0, 1):
                for dr in (-1, 0, 1):
                    q = (c + dc, r + dr)
                    if q in keep and q not in seen:
                        seen.add(q)
                        stack.append(q)
        if any(passes(keep[k], noise, thr["seed"], thr["unit"]) for k in comp):
            out.append(sorted(comp))
    return out, keep


# ------------------------------------------------------------------------------------------------------ positions

def expected_width(D, angle_deg, tan_l):
    if angle_deg is None:
        return None
    return D * abs(math.tan(math.radians(angle_deg)) + tan_l)


def find_class(classes, kind, layout, size, wp, estimator):
    for c in classes:
        if c["kind"] != kind or (c["layout"] is not None and c["layout"] != layout):
            continue
        if c["estimator"] is not None and c["estimator"] != estimator:
            continue
        if not (c["size"][0] <= size <= c["size"][1]):
            continue
        if c["width_pitches"] is not None and (wp is None or not (c["width_pitches"][0] <= wp < c["width_pitches"][1])):
            continue
        return c
    return None


def eta_of(positions_signals):
    """eta = S_R / (S_L + S_R) from the two highest adjacent channels; returns (eta, index of the left channel)."""
    s = [x[1] for x in positions_signals]
    if len(s) < 2:
        return None, None
    h = max(range(len(s)), key=lambda i: s[i])
    if h == 0:
        left = 0
    elif h == len(s) - 1:
        left = h - 1
    else:
        left = h if s[h + 1] > s[h - 1] else h - 1
    tot = s[left] + s[left + 1]
    return (s[left + 1] / tot if tot > 0 else None), left


def choose_table(tables, layout, ctx):
    reasons = []
    for t in tables:
        if t["layout"] != layout:
            continue
        why = covers(t["valid"], ctx)
        if why is None:
            return t, None
        reasons.append(why)
    return None, ("; ".join(sorted(set(reasons))) or "no table for the layout")


def strip_cluster(chans, split, sig_e, raw, noise_e, sensor, L, cfg, ctx):
    p, x0, D = L["pitch_um"][0], L["origin_um"][0], L["thickness_um"]
    est_cfg = cfg["estimator"]
    tan_l = sensor.get("lorentz", {"tan": {"u": 0.0}})["tan"]["u"]
    status, reasons = [], []
    if split:
        status.append("split")
    xs = [x0 + k * p for k in chans]
    s = [sig_e[k] for k in chans]
    n = len(chans)
    if chans[0] == 0 or chans[-1] == L["n_channels"][0] - 1 or (chans[0] - 1,) in L["masked"] \
            or (chans[-1] + 1,) in L["masked"]:
        status.append("edge")
    sat_thr = None if L["saturation_adc"] is None else L["saturation_adc"] * (
        1.0 if cfg["signal_unit"] == "ADC" else L["gain_e_per_adc"])
    sat = [k for k in chans if sat_thr is not None and raw[k] >= sat_thr]
    W = expected_width(D, ctx.get("angle_deg"), tan_l)
    wp = None if W is None else W / p
    eta, left = eta_of(list(zip(xs, s)))
    pos, estimator, table_used, lorentz_applies = None, None, None, True
    if sat:
        status.append("saturated")
        estimator, lorentz_applies = "saturated-geometric-centre", False
        pos = sum(x0 + k * p for k in sat) / len(sat)
        size_for_sigma = len(sat)
    elif n == 1:
        status.append("single-channel")
        estimator, lorentz_applies, pos, size_for_sigma = "channel-centre", False, xs[0], 1
    else:
        size_for_sigma = n
        wide = (wp > est_cfg["wide_width_pitches"]) if wp is not None else (n >= est_cfg["wide_size_without_angle"])
        if wp is None:
            reasons.append("track angle unknown: estimator chosen by observed size")
        if wide:
            status.append("wide")
            estimator = "head-tail"
            mean_s = sum(s) / n
            pos = 0.5 * (xs[0] + xs[-1]) + p * (s[-1] - s[0]) / (2.0 * mean_s)
        elif any(t["layout"] == sensor["layout"] for t in cfg["feta"]):
            estimator = "eta"
            table, why = choose_table(cfg["feta"], sensor["layout"], ctx)
            if table is None or eta is None:
                status.append("out-of-range")
                reasons.append(f"f(eta): {why or 'eta undefined'}")
            else:
                pos = xs[left] + p * interp(table["eta"], table["f"], eta)
                table_used = table["provenance"]
        else:
            estimator = "cog-" + est_cfg["cog_weighting"]
            w = s if est_cfg["cog_weighting"] == "signal" else [s[i] / noise_e[k] for i, k in enumerate(chans)]
            pos = sum(wi * xi for wi, xi in zip(w, xs)) / sum(w)
    shift = 0.0
    if lorentz_applies and "lorentz" in sensor:
        why = covers(sensor["lorentz"]["valid"], ctx)
        if why is not None:
            status.append("out-of-range")
            reasons.append(f"theta_L: {why}")
            pos = None
        shift = D * tan_l / 2.0
    if pos is not None:
        pos -= shift
    return {"channels": [chans[0], chans[-1]], "size": n, "eta": eta, "estimator": estimator,
            "position_um": pos, "lorentz_shift_um": shift if lorentz_applies else 0.0,
            "expected_width_um": W, "expected_width_pitches": wp, "feta": table_used,
            "status": status, "reasons": reasons, "size_for_sigma": size_for_sigma}


def pixel_projection(cells, view, sensor, L, cfg, ctx):
    """cells: {index: charge} along one view. Returns position, estimator, statuses and reasons."""
    i = 0 if view == "u" else 1
    p, x0, D = L["pitch_um"][i], L["origin_um"][i], L["thickness_um"]
    tan_l = sensor["lorentz"]["tan"][view] if "lorentz" in sensor else 0.0
    idx = sorted(cells)
    n = idx[-1] - idx[0] + 1
    first, last = x0 + idx[0] * p, x0 + idx[-1] * p
    angle = (ctx.get("angles") or {}).get(view)
    W = expected_width(D, angle, tan_l)
    status, reasons, chi2 = [], [], None
    shift = D * tan_l / 2.0
    vctx = dict(ctx, angle_deg=angle)
    tmpl = [t for t in cfg["templates"] if t["layout"] == sensor["layout"] and t["view"] == view and t["size"] == n]
    if n == 1:
        return {"position_um": first - shift, "estimator": "channel-centre", "size": 1, "expected_width_um": W,
                "lorentz_shift_um": shift, "status": status, "reasons": reasons, "chi2": None}
    if tmpl:
        t, why = choose_table(tmpl, sensor["layout"], vctx)
        if t is not None:
            P = [cells.get(k, 0.0) for k in range(idx[0], idx[-1] + 1)]
            best = None
            for b in t["bins"]:
                S = b["profile"]
                den = sum(Sj / (dp * dp) for Sj, dp in zip(S, t["spread"]))
                Nj = sum(Pi / (dp * dp) for Pi, dp in zip(P, t["spread"])) / den
                c2 = sum(((Pi - Nj * Sj) / dp) ** 2 for Pi, Sj, dp in zip(P, S, t["spread"]))
                if best is None or c2 < best[0]:
                    best = (c2, b["position_um"])
            return {"position_um": first + best[1], "estimator": "template", "size": n, "expected_width_um": W,
                    "lorentz_shift_um": 0.0, "status": status, "reasons": reasons, "chi2": best[0],
                    "template": t["provenance"]}
        reasons.append(f"templates ({view}): {why}; end-pixel used")
    if W is None:
        status.append("out-of-range")
        reasons.append(f"end-pixel ({view}): track angle unknown")
        return {"position_um": None, "estimator": "end-pixel", "size": n, "expected_width_um": None,
                "lorentz_shift_um": shift, "status": status, "reasons": reasons, "chi2": None}
    w_inner = (n - 2) * p if n >= 3 else 0.0
    if not (0.0 <= W - w_inner <= 2.0 * p):
        status.append("out-of-range")
        reasons.append(f"end-pixel ({view}): W - W_inner = {W - w_inner:.4g} um outside 0 to 2 pitches")
        return {"position_um": None, "estimator": "end-pixel", "size": n, "expected_width_um": W,
                "lorentz_shift_um": shift, "status": status, "reasons": reasons, "chi2": None}
    qf, ql = cells[idx[0]], cells[idx[-1]]
    pos = 0.5 * (first + last) + (ql - qf) / (2.0 * (ql + qf)) * abs(W - w_inner) - shift
    return {"position_um": pos, "estimator": "end-pixel", "size": n, "expected_width_um": W,
            "lorentz_shift_um": shift, "status": status, "reasons": reasons, "chi2": None}


def path_cos(angles):
    t2 = sum(math.tan(math.radians(a)) ** 2 for a in angles.values() if a is not None)
    return 1.0 / math.sqrt(1.0 + t2)


def angles_of(entry, what):
    a = entry.get("angle_deg") or {}
    if not isinstance(a, dict):
        raise InputError(f"{what}.angle_deg: {{u: deg, v: deg}} from the sensor normal")
    out = {}
    for k, v in a.items():
        if k not in ("u", "v"):
            raise InputError(f"{what}.angle_deg: keys u and v")
        out[k] = None if v is None else num(v, f"{what}.angle_deg.{k}")
        if out[k] is not None and abs(out[k]) >= 90:
            raise InputError(f"{what}.angle_deg.{k}: below 90 degrees from the normal")
    return out


def charge_correction(cfg, layout, eta, q_path, ctx, status, reasons):
    tables = [t for t in cfg["charge_tables"] if t["layout"] == layout]
    if not tables:
        return None
    if q_path is None:
        reasons.append("charge table: not applied, the view angle is unknown (no path-length corrected charge)")
        return None
    t, why = choose_table(tables, layout, dict(ctx, charge_e=q_path))
    if t is None or eta is None or not (t["edges"][0] <= eta <= t["edges"][-1]):
        if "out-of-range" not in status:
            status.append("out-of-range")
        reasons.append(f"charge table: {why or 'eta outside the table'}")
        return None
    k = min(len(t["factor"]) - 1, max(0, sum(1 for e in t["edges"][1:-1] if eta >= e)))
    return q_path * t["factor"][k]


def sigma_for(cfg, kind, layout, size, wp, estimator, pitch, status, reasons):
    c = find_class(cfg["uncertainty"], kind, layout, size, wp, estimator)
    if c is not None:
        return c["sigma_um"] * c["scale"], {"scale": c["scale"], "provenance": c["provenance"]}
    if estimator in ("channel-centre", "saturated-geometric-centre"):
        return size * pitch / SQRT12, {"scale": 1.0, "provenance": "binary: width/sqrt(12)"}
    if "out-of-range" not in status:
        status.append("out-of-range")
    reasons.append(f"uncertainty: no class for {kind} size {size}, width {wp}, estimator {estimator}")
    return None, None


def reconstruct(doc, cfg, warnings):
    events_out = []
    if not isinstance(doc, dict) or not isinstance(doc.get("events"), list):
        raise InputError("channels: an object with 'events'")
    th = cfg["thresholds"]
    counts = {"clusters": 0, "hits_2d": 0, "hits_1d": 0, "out_of_range": 0, "ambiguous": 0}
    for ie, ev in enumerate(doc["events"]):
        clusters = []
        for js, entry in enumerate(need(ev, "sensors", f"events[{ie}]")):
            w = f"events[{ie}].sensors[{js}]"
            name = need(entry, "sensor", w)
            if name not in cfg["sensors"]:
                raise InputError(f"{w}: unknown sensor {name!r}")
            S = cfg["sensors"][name]
            L = cfg["layouts"][S["layout"]]
            g = L["gain_e_per_adc"]
            angles = angles_of(entry, w)
            ctx = dict(S["conditions"])
            ok_layout = covers(L["valid"], dict(ctx, angle_deg=angles.get(S.get("view", "u"))))
            if L["kind"] == "strip":
                raw = [num(x, f"{w}.signals") for x in need(entry, "signals", w)]
                if len(raw) != L["n_channels"][0]:
                    raise InputError(f"{w}.signals: {L['n_channels'][0]} channels")
                sig_e = [to_e(x, cfg["signal_unit"], g) for x in raw]
                noise = L["noise"] if isinstance(L["noise"], list) else [L["noise"]] * len(raw)
                noise_e = [to_e(x, cfg["noise_unit"], g) for x in noise]
                for chans, split in strip_runs(sig_e, noise_e, L["masked"], th):
                    if not cluster_cut([sig_e[k] for k in chans], [noise_e[k] for k in chans], th["cluster"], th["unit"]):
                        continue
                    q = sum(sig_e[k] for k in chans)
                    own = angles.get(S["view"])
                    q_path = None if own is None else q * path_cos(angles)
                    status, reasons = [], []
                    if own is not None and angles.get("v" if S["view"] == "u" else "u") is None:
                        reasons.append("path length from this view's angle only")
                    eta, _ = eta_of([(k, sig_e[k]) for k in chans])
                    # the cluster's own view angle, so an angle-binned charge table applies (or is out of range)
                    q_corr = charge_correction(cfg, S["layout"], eta, q_path, dict(ctx, angle_deg=own), status,
                                               reasons)
                    cctx = dict(ctx, angle_deg=own, charge_e=q_corr if q_corr is not None else q_path)
                    c = strip_cluster(chans, split, sig_e, raw if cfg["signal_unit"] == "ADC" else sig_e,
                                      noise_e, S, L, cfg, cctx)
                    c["status"] = status + [x for x in c["status"] if x not in status]
                    c["reasons"] = reasons + c["reasons"]
                    if ok_layout is not None:
                        if "out-of-range" not in c["status"]:
                            c["status"].append("out-of-range")
                        c["reasons"].append(f"layout: {ok_layout}")
                        c["position_um"] = None
                    sig, unc = (None, None) if c["position_um"] is None else sigma_for(
                        cfg, "strip", S["layout"], c["size_for_sigma"], c["expected_width_pitches"], c["estimator"],
                        L["pitch_um"][0], c["status"], c["reasons"])
                    if sig is None:
                        c["position_um"] = None
                    c.update({"id": f"e{ie}-{name}-c{len(clusters)}", "sensor": name, "kind": "strip",
                              "plane": S["plane"], "region": S["region"], "view": S["view"],
                              "charge_e": q, "charge_path_corrected_e": q_path, "charge_corrected_e": q_corr,
                              "uncertainty_um": sig, "uncertainty_class": unc})
                    del c["size_for_sigma"]
                    clusters.append(c)
            else:
                ncol, nrow = L["n_channels"]
                g_sig = g if cfg["signal_unit"] == "ADC" else 1.0
                noise_e = to_e(L["noise"], cfg["noise_unit"], g)
                pixels = need(entry, "pixels", w)
                if not isinstance(pixels, list):
                    raise InputError(f"{w}.pixels: a list of [col, row, signal]")
                for pix in pixels:
                    if isinstance(pix, list) and len(pix) == 3:
                        pix[2] = num(pix[2], f"{w}.pixels") * g_sig
                comps, keep = pixel_clusters(pixels, noise_e, L["masked"], th, ncol, nrow)
                sat_e = None if L["saturation_adc"] is None else L["saturation_adc"] * g
                for comp in comps:
                    sig = [keep[k] for k in comp]
                    if not cluster_cut(sig, [noise_e] * len(sig), th["cluster"], th["unit"]):
                        continue
                    status, reasons = [], []
                    if any(c in (0, ncol - 1) or r in (0, nrow - 1) or any(
                            (c + dc, r + dr) in L["masked"] for dc in (-1, 0, 1) for dr in (-1, 0, 1))
                           for c, r in comp):
                        status.append("edge")
                    if len(comp) == 1:
                        status.append("single-channel")
                    q = sum(sig)
                    q_path = q * path_cos(angles) if angles.get("u") is not None and angles.get("v") is not None \
                        else None
                    if q_path is None:
                        reasons.append("path-length correction needs both view angles")
                    if any(t["layout"] == S["layout"] for t in cfg["charge_tables"]):
                        reasons.append("charge table: not applied to a pixel cluster (no eta)")
                    sat = [k for k in comp if sat_e is not None and keep[k] >= sat_e]
                    pctx = dict(ctx, charge_e=q_path, angles=angles)
                    pos, unc_all, est, proj = [None, None], [None, None], [None, None], {}
                    for i, view in enumerate(("u", "v")):
                        cells = {}
                        for k in comp:
                            cells[k[i]] = cells.get(k[i], 0.0) + keep[k]
                        if sat:
                            idx = sorted({k[i] for k in sat})
                            pr = {"position_um": L["origin_um"][i] + L["pitch_um"][i] * sum(idx) / len(idx)
                                  - (L["thickness_um"] * S["lorentz"]["tan"][view] / 2.0 if "lorentz" in S else 0.0),
                                  "estimator": "saturated-geometric-centre", "size": len(idx), "status": [],
                                  "reasons": [], "chi2": None, "lorentz_shift_um": None,
                                  "expected_width_um": None}
                        else:
                            pr = pixel_projection(cells, view, S, L, cfg, pctx)
                        if "lorentz" in S:
                            why = covers(S["lorentz"]["valid"], ctx)
                            if why is not None:
                                pr["status"].append("out-of-range")
                                pr["reasons"].append(f"theta_L: {why}")
                                pr["position_um"] = None
                        for x in pr["status"]:
                            if x not in status:
                                status.append(x)
                        reasons.extend(pr["reasons"])
                        wpv = None if pr["expected_width_um"] is None else pr["expected_width_um"] / L["pitch_um"][i]
                        s_um = None
                        if pr["position_um"] is not None:
                            s_um, uc = sigma_for(cfg, "pixel", S["layout"], pr["size"], wpv, pr["estimator"],
                                                 L["pitch_um"][i], status, reasons)
                            unc_all[i] = uc
                        pos[i] = pr["position_um"] if s_um is not None else None
                        est[i] = pr["estimator"]
                        proj[view] = {"size": pr["size"], "estimator": pr["estimator"], "uncertainty_um": s_um,
                                      "expected_width_um": pr["expected_width_um"], "chi2": pr["chi2"],
                                      "lorentz_shift_um": pr["lorentz_shift_um"], "template": pr.get("template")}
                    if sat:
                        status.append("saturated")
                    if ok_layout is not None:
                        if "out-of-range" not in status:
                            status.append("out-of-range")
                        reasons.append(f"layout: {ok_layout}")
                        pos = [None, None]
                    clusters.append({"id": f"e{ie}-{name}-c{len(clusters)}", "sensor": name, "kind": "pixel",
                                     "plane": S["plane"], "region": S["region"], "pixels": [list(k) for k in comp],
                                     "size": len(comp), "charge_e": q, "charge_path_corrected_e": q_path,
                                     "charge_corrected_e": None, "eta": None, "estimator": est,
                                     "position_um": pos, "uncertainty_um": [proj["u"]["uncertainty_um"],
                                                                            proj["v"]["uncertainty_um"]],
                                     "projections": proj, "status": status, "reasons": reasons})
        for c in clusters:
            if not c["status"]:
                c["status"] = ["ok"]
            counts["clusters"] += 1
            counts["out_of_range"] += "out-of-range" in c["status"]
        hits = make_hits(clusters)
        for h in hits:
            counts["hits_2d" if h["kind"] == "2D" else "hits_1d"] += 1
            counts["ambiguous"] += h["status"] == "ambiguous"
        events_out.append({"event": ie, "clusters": clusters, "hits": hits})
    return events_out, counts


def make_hits(clusters):
    hits = []
    groups = {}
    for c in clusters:
        if c["kind"] == "pixel":
            u, v = c["position_um"]
            su, sv = c["uncertainty_um"]
            hits.append(hit2d(c["plane"], c["region"], [c], u, v, su, sv, "ok"))
        else:
            groups.setdefault((c["plane"], c["region"]), {"u": [], "v": []})[c["view"]].append(c)
    for (plane, region), views in sorted(groups.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        us, vs = views["u"], views["v"]
        if us and vs:
            status = "ok" if len(us) == 1 and len(vs) == 1 else "ambiguous"
            for cu in us:
                for cv in vs:
                    hits.append(hit2d(plane, region, [cu, cv], cu["position_um"], cv["position_um"],
                                      cu["uncertainty_um"], cv["uncertainty_um"], status))
        else:
            for c in us + vs:
                hits.append({"kind": "1D", "plane": plane, "region": region, "view": c["view"], "clusters": [c["id"]],
                             "position_um": c["position_um"], "uncertainty_um": c["uncertainty_um"], "status": "ok",
                             "cluster_statuses": [c["status"]]})
    return hits


def hit2d(plane, region, cl, u, v, su, sv, status):
    mm = (lambda x: None if x is None else x / 1000.0)
    return {"kind": "2D", "plane": plane, "region": region, "clusters": [c["id"] for c in cl],
            "u_um": u, "v_um": v, "sigma_u_um": su, "sigma_v_um": sv, "loc0_mm": mm(u), "loc1_mm": mm(v),
            "sigma_loc0_mm": mm(su), "sigma_loc1_mm": mm(sv), "status": status,
            "cluster_statuses": [c["status"] for c in cl]}


# ------------------------------------------------------------------------------------------------- f(eta) and closure

def gammq(a, x):
    """Regularized upper incomplete gamma Q(a, x) (series below a + 1, continued fraction above)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(10000):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-15:
                break
        return max(0.0, 1.0 - s * math.exp(-x + a * math.log(x) - gln))
    b, c, d = x + 1 - a, 1.0 / 1e-300, 1.0 / (x + 1 - a)
    h = d
    for i in range(1, 10000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def flatness(etas, nbins):
    """chi2 of the eta histogram on [0, 1] against a flat dN/deta, and its p-value."""
    counts = [0] * nbins
    for e in etas:
        counts[min(nbins - 1, max(0, int(e * nbins)))] += 1
    expect = len(etas) / nbins
    chi2 = sum((c - expect) ** 2 / expect for c in counts)
    return chi2, gammq((nbins - 1) / 2.0, chi2 / 2.0)


def sample_clusters(doc, fields):
    if not isinstance(doc, dict) or not isinstance(doc.get("clusters"), list) or not doc["clusters"]:
        raise InputError("sample: an object with a non-empty 'clusters' list")
    out = []
    for i, c in enumerate(doc["clusters"]):
        row = {k: num(need(c, k, f"sample.clusters[{i}]"), f"sample.clusters[{i}].{k}") for k in fields}
        if "eta" in row and not (0.0 <= row["eta"] <= 1.0):
            raise InputError(f"sample.clusters[{i}].eta: in [0, 1]")
        out.append(row)
    return out


def read_bins(spec, what):
    bins = []
    for i, b in enumerate(need(spec, "bins", what)):
        bins.append({k: check_range(need(b, k, f"{what}.bins[{i}]"), f"{what}.bins[{i}].{k}")
                     for k in ("charge_e", "angle_deg")})
        if "expected_resolution_um" in b:
            bins[-1]["expected_resolution_um"] = num(b["expected_resolution_um"], f"{what}.bins[{i}]", positive=True)
    if not bins:
        raise InputError(f"{what}.bins: at least one bin")
    return bins


def in_bin(c, b):
    return covers(b, c) is None


def read_flatness(spec, what):
    fl = need(spec, "flatness", what)
    return int(num(need(fl, "bins", f"{what}.flatness"), f"{what}.flatness.bins", positive=True)), \
        num(need(fl, "p_min", f"{what}.flatness"), f"{what}.flatness.p_min", positive=True)


def build_feta(doc, sha, spec):
    layout = need(doc, "layout", "sample")
    rows = sample_clusters(doc, ("eta", "charge_e", "angle_deg"))
    bins = read_bins(spec, "spec")
    points = int(num(need(spec, "points", "spec"), "spec.points", positive=True))
    nmin = int(num(need(spec, "min_entries", "spec"), "spec.min_entries", positive=True))
    nb, pmin = read_flatness(spec, "spec")
    if points < 2:
        raise InputError("spec.points: at least 2")
    grid = [i / (points - 1) for i in range(points)]
    tables, warnings = [], []
    for b in bins:
        etas = sorted(r["eta"] for r in rows if in_bin(r, {"charge_e": b["charge_e"], "angle_deg": b["angle_deg"]}))
        if len(etas) < nmin:
            raise InputError(f"bin charge_e {b['charge_e']} angle_deg {b['angle_deg']}: {len(etas)} entries, "
                             f"below min_entries {nmin}")
        f, j = [], 0
        for g in grid:
            while j < len(etas) and etas[j] <= g:
                j += 1
            f.append(j / len(etas))
        chi2, p = flatness(etas, nb)
        tables.append({"layout": layout, "valid": {"charge_e": b["charge_e"], "angle_deg": b["angle_deg"]},
                       "eta": grid, "f": f, "entries": len(etas), "flat": p >= pmin,
                       "flatness": {"chi2": chi2, "ndf": nb - 1, "p": p, "p_min": pmin},
                       "provenance": {"built_by": "silicon_hits.py build-feta", "layout": layout,
                                      "sample_sha256": sha, "sample_id": doc.get("sample_id"),
                                      "charge_e": b["charge_e"], "angle_deg": b["angle_deg"],
                                      "fluence": doc.get("fluence"), "species": doc.get("species"),
                                      "entries": len(etas)}})
    return {"format": "silicon-feta/1", "tables": tables}, warnings


def closure_stat(rows, key, nib, nmin):
    sums, ns = [0.0] * nib, [0] * nib
    for r in rows:
        sums[r["ib"]] += r[key]
        ns[r["ib"]] += 1
    means = [s / n for s, n in zip(sums, ns) if n]
    if not means:
        return None, ns
    grand = sum(means) / len(means)
    return max(abs(m - grand) for m in means), ns


def worst(statuses):
    for s in CHECK_ORDER:
        if s in statuses:
            return s
    return "passed"


def closure(doc, sha, feta_doc, spec):
    layout = need(doc, "layout", "sample")
    p = num(need(doc, "pitch_um", "sample"), "sample.pitch_um", positive=True)
    pi = num(need(doc, "implant_pitch_um", "sample"), "sample.implant_pitch_um", positive=True)
    x0 = num(need(doc, "origin_um", "sample"), "sample.origin_um")
    rows = sample_clusters(doc, ("eta", "x_left_um", "cog_um", "true_um", "charge_e", "angle_deg"))
    bins = read_bins(spec, "spec")
    nib = int(num(need(spec, "intercept_bins", "spec"), "spec.intercept_bins", positive=True))
    if nib * pi < 2 * p - 1e-9:
        raise InputError(f"spec.intercept_bins: {nib} gives fewer than two bins per implant pitch "
                         f"(need at least {math.ceil(2 * p / pi - 1e-9)})")
    nmin = int(num(need(spec, "min_entries", "spec"), "spec.min_entries", positive=True))
    frac = num(need(spec, "fraction", "spec"), "spec.fraction", positive=True)
    axis = need(spec, "edge_axis", "spec")
    if axis not in ("charge_e", "angle_deg"):
        raise InputError("spec.edge_axis: charge_e or angle_deg")
    ew = num(need(spec, "edge_width", "spec"), "spec.edge_width", positive=True)
    nb, pmin = read_flatness(spec, "spec")
    prov = []
    tables = [check_feta_table(t, f"feta.tables[{i}]")
              for i, t in enumerate(tables_from(need(feta_doc, "tables", "feta"), Path("."), "feta"))]
    for t in tables:
        pv = t["provenance"] or {}
        if pv.get("sample_sha256") == sha or (doc.get("sample_id") is not None
                                             and pv.get("sample_id") == doc.get("sample_id")):
            raise InputError("closure: the sample is the one that built the f(eta) table; use a disjoint sample")
        prov.append(pv)
    for r in rows:
        phase = ((r["true_um"] - x0) / p) % 1.0
        r["ib"] = min(nib - 1, int(phase * nib))
    results, control_failed_nonflat = [], False
    for b in bins:
        if "expected_resolution_um" not in b:
            raise InputError("spec.bins: expected_resolution_um (from simulation) for every bin")
        lo, hi = b[axis]
        if isinstance(b[axis], str) or 2 * ew > hi - lo:
            raise InputError("spec.edge_width: at most half the bin width along edge_axis")
        rng = {"charge_e": b["charge_e"], "angle_deg": b["angle_deg"]}
        cand = [t for t in tables if t["layout"] == layout and all(
            not isinstance(t["valid"].get(k), str) and k in t["valid"]
            and t["valid"][k][0] <= rng[k][0] and rng[k][1] <= t["valid"][k][1] for k in rng)]
        if len(cand) != 1:
            raise InputError(f"closure bin {rng}: {len(cand)} f(eta) tables cover it, need exactly one")
        t = cand[0]
        full = [r for r in rows if in_bin(r, rng)]
        chi2, pflat = flatness([r["eta"] for r in full], nb) if full else (None, None)
        flat = pflat is not None and pflat >= pmin
        cut = frac * b["expected_resolution_um"]
        for r in full:
            r["res_corr"] = r["x_left_um"] + p * interp(t["eta"], t["f"], r["eta"]) - r["true_um"]
            r["res_cog"] = r["cog_um"] - r["true_um"]
        subs = {"full": full, "low-edge": [r for r in full if r[axis] < lo + ew],
                "high-edge": [r for r in full if r[axis] >= hi - ew]}
        samples = {}
        for name, sub in subs.items():
            est_key = "res_cog" if flat else "res_corr"
            s_est, ns = closure_stat(sub, est_key, nib, nmin)
            s_ctl, _ = closure_stat(sub, "res_cog", nib, nmin)
            short = min(ns) < nmin
            est_fail = s_est is None or s_est >= cut
            ctl_pass = s_ctl is not None and s_ctl < cut
            if s_est is not None and s_est >= cut:
                st = "failed"
            elif short or s_est is None:
                st = "inconclusive"
            elif flat:
                st = "passed-pending-control"
            elif ctl_pass:
                st = "inconclusive"
            else:
                st = "passed"
            samples[name] = {"status": st, "statistic_um": s_est, "control_statistic_um": s_ctl, "cut_um": cut,
                             "entries": len(sub), "min_intercept_bin_entries": min(ns), "estimator_failed": est_fail}
            if name == "full" and not flat and s_ctl is not None and s_ctl >= cut:
                control_failed_nonflat = True
        results.append({"bin": rng, "flat": flat, "flatness": {"chi2": chi2, "ndf": nb - 1, "p": pflat, "p_min": pmin},
                        "estimator": "cog" if flat else "eta-f(eta)", "samples": samples,
                        "feta_provenance": t["provenance"]})
    for res in results:
        for s in res["samples"].values():
            if s["status"] == "passed-pending-control":
                s["status"] = "passed" if control_failed_nonflat else "inconclusive"
                s["note"] = ("control replaced: the control failed in a non-flat bin of the layout"
                             if control_failed_nonflat else "control replaced, but no non-flat bin of the layout "
                             "made the control fail")
        res["status"] = worst([s["status"] for s in res["samples"].values()])
    return {"check": "feta-closure", "check_status": worst([r["status"] for r in results]), "bins": results,
            "layout": layout, "intercept_bins": nib, "min_entries": nmin, "fraction": frac,
            "edge_axis": axis, "edge_width": ew, "sample_sha256": sha, "sample_id": doc.get("sample_id")}


# ------------------------------------------------------------------------------------------------- Lorentz and pulls

def solve3(A, y):
    M = [row[:] + [v] for row, v in zip(A, y)]
    for i in range(3):
        piv = max(range(i, 3), key=lambda r: abs(M[r][i]))
        if abs(M[piv][i]) < 1e-300:
            raise InputError("lorentz-check: the scan does not determine a parabola")
        M[i], M[piv] = M[piv], M[i]
        for r in range(3):
            if r != i:
                f = M[r][i] / M[i][i]
                M[r] = [a - f * b for a, b in zip(M[r], M[i])]
    return [M[i][3] / M[i][i] for i in range(3)]


def parabola_minimum(points, what):
    if not isinstance(points, list) or len(points) < 3:
        raise InputError(f"{what}: at least three scan points")
    xs, ys, ws = [], [], []
    for i, pt in enumerate(points):
        xs.append(num(need(pt, "angle_deg", f"{what}[{i}]"), f"{what}[{i}].angle_deg"))
        ys.append(num(need(pt, "mean_size", f"{what}[{i}]"), f"{what}[{i}].mean_size"))
        e = pt.get("error")
        ws.append(1.0 if e is None else 1.0 / num(e, f"{what}[{i}].error", positive=True) ** 2)
    if len(set(xs)) < 3:
        raise InputError(f"{what}: three distinct angles")
    A = [[sum(w * x ** (i + j) for x, w in zip(xs, ws)) for j in range(3)] for i in range(3)]
    y = [sum(w * v * x ** i for x, v, w in zip(xs, ys, ws)) for i in range(3)]
    c0, c1, c2 = solve3(A, y)
    if c2 <= 0:
        return {"minimum_deg": None, "bracketed": False, "coefficients": [c0, c1, c2], "note": "no minimum (curvature <= 0)"}
    m = -c1 / (2 * c2)
    return {"minimum_deg": m, "bracketed": any(x < m for x in xs) and any(x > m for x in xs),
            "coefficients": [c0, c1, c2]}


def lorentz_check(scan, spec):
    tol = num(need(spec, "tolerance_deg", "spec"), "spec.tolerance_deg", positive=True)
    exp_l = num(need(spec, "expected_theta_L_deg", "spec"), "spec.expected_theta_L_deg", positive=True)
    if not tol < exp_l / 2:
        raise InputError("spec.tolerance_deg: must be below half the expected theta_L")
    on = parabola_minimum(need(scan, "field_on", "scan"), "scan.field_on")
    off = None if scan.get("field_off") is None else parabola_minimum(scan["field_off"], "scan.field_off")
    if off is not None:
        on_angles = sorted(num(p["angle_deg"], "angle") for p in scan["field_on"])
        off_angles = sorted(num(p["angle_deg"], "angle") for p in scan["field_off"])
        if on_angles != off_angles:
            raise InputError("scan: the field-off scan must use the same angles as the field-on scan")
    reasons = []
    if off is None:
        st = "inconclusive"
        reasons.append("no field-off scan at the same angles")
    elif off["bracketed"] and abs(off["minimum_deg"]) > tol:
        st = "failed"
        reasons.append(f"field-off minimum {off['minimum_deg']:.4g} deg incompatible with zero within {tol} deg")
    elif not off["bracketed"] or not on["bracketed"]:
        st = "inconclusive"
        reasons.append("a minimum is not bracketed by scan points on both sides")
    else:
        st = "passed"
    theta_l = None if on["minimum_deg"] is None else -on["minimum_deg"]
    return {"check": "lorentz-angle", "check_status": st, "theta_L_deg": theta_l,
            "convention": "W = D |tan(theta) + tan(theta_L)| is smallest at theta = -theta_L",
            "field_on": on, "field_off": off, "tolerance_deg": tol, "expected_theta_L_deg": exp_l, "reasons": reasons}


def width(values, kind):
    if kind == "rms":
        return math.sqrt(sum(v * v for v in values) / len(values))
    s = sorted(values)
    med = s[len(s) // 2] if len(s) % 2 else 0.5 * (s[len(s) // 2 - 1] + s[len(s) // 2])
    d = sorted(abs(v - med) for v in s)
    mad = d[len(d) // 2] if len(d) % 2 else 0.5 * (d[len(d) // 2 - 1] + d[len(d) // 2])
    return 1.482602218505602 * mad


def pull_check(doc, spec, defaults):
    tol = num(need(spec, "tolerance", "spec"), "spec.tolerance", positive=True)
    nmin = int(num(need(spec, "min_count", "spec"), "spec.min_count", positive=True))
    kind = need(spec, "width", "spec")
    if kind not in ("rms", "mad"):
        raise InputError("spec.width: rms or mad")
    entries = need(doc, "entries", "residuals")
    if not isinstance(entries, list) or not entries:
        raise InputError("residuals.entries: a non-empty list")
    classes, alternate = {}, False
    for i, e in enumerate(entries):
        w = f"residuals.entries[{i}]"
        r = num(need(e, "residual_um", w), f"{w}.residual_um")
        s = num(need(e, "sigma_um", w), f"{w}.sigma_um", positive=True)
        cls = str(need(e, "class", w))
        sub = e.get("subsample")
        if sub is None:
            alternate = True
        elif sub not in ("A", "B"):
            raise InputError(f"{w}.subsample: A or B")
        classes.setdefault(cls, []).append((r, s, sub))
    if alternate:
        defaults.append("subsample: alternate entries of each class (A, B, A, ...) where not given")
    out = {}
    for cls, rows in sorted(classes.items()):
        a, b, k = [], [], 0
        for r, s, sub in rows:
            if sub is None:
                sub = "A" if k % 2 == 0 else "B"
                k += 1
            (a if sub == "A" else b).append((r, s))
        res = {"count_A": len(a), "count_B": len(b)}
        if len(a) < nmin:
            res.update(status="inconclusive", note=f"subsample A below min_count {nmin}")
        else:
            wa = width([r / s for r, s in a], kind)
            res["pull_width_A"] = wa
            if abs(wa - 1) <= tol:
                res["status"] = "passed"
            elif len(b) < nmin:
                res.update(status="inconclusive", scale_factor=wa, note=f"subsample B below min_count {nmin}")
            else:
                wb = width([r / (s * wa) for r, s in b], kind)
                res.update(scale_factor=wa, pull_width_B_rescaled=wb,
                           status="rescaled" if abs(wb - 1) <= tol else "failed")
        out[cls] = res
    return {"check": "pull-width", "check_status": worst([r["status"] for r in out.values()]), "classes": out,
            "tolerance": tol, "min_count": nmin, "width": kind}


# ------------------------------------------------------------------------------------------------------- T07 export

def on_grid(x):
    return math.copysign(math.floor(abs(x) * T07_GRID + 0.5), x) / T07_GRID + 0.0


def export_acts(doc, out_path, ambiguous, drop_1d, labels=None, outputs=None):
    if not isinstance(doc, dict) or doc.get("format") != "silicon-hits/1":
        raise InputError("hits: not a silicon-hits/1 product (silicon_hits.py reconstruct)")
    events, sig0, sig1, dropped = [], set(), set(), {"ambiguous": 0, "1D": 0}
    for ev in need(doc, "events", "hits"):
        rows = []
        for h in need(ev, "hits", "hits.events"):
            if h.get("kind") == "1D":
                if not drop_1d:
                    raise InputError(f"event {ev.get('event')}: a 1D hit cannot be written as a T07 hit "
                                     f"(loc0 and loc1); pass --drop-1d to leave 1D hits out")
                dropped["1D"] += 1
                continue
            if h.get("status") == "ambiguous" and ambiguous == "drop":
                dropped["ambiguous"] += 1
                continue
            plane = h.get("plane")
            if isinstance(plane, bool) or not isinstance(plane, int) or not 1 <= plane <= T07_PLANES:
                raise InputError(f"event {ev.get('event')}: plane {plane!r} outside 1..{T07_PLANES}")
            vals = [h.get(k) for k in ("loc0_mm", "loc1_mm", "sigma_loc0_mm", "sigma_loc1_mm")]
            if any(v is None for v in vals):
                raise InputError(f"event {ev.get('event')}: a hit has no position or uncertainty "
                                 f"(out-of-range cluster); it cannot be exported")
            l0, l1, s0, s1 = [num(v, "hit") for v in vals]
            sig0.add(s0)
            sig1.add(s1)
            rows.append((plane, on_grid(l0), on_grid(l1)))
        rows.sort()
        events.append(rows)
    if len(sig0) > 1 or len(sig1) > 1:
        raise InputError(f"hits: T07HITS1 holds one sigma per coordinate for the whole file; found "
                         f"{len(sig0)} loc0 and {len(sig1)} loc1 values")
    if not sig0:
        raise InputError("hits: no 2D hit to export")
    s0, s1 = sig0.pop(), sig1.pop()
    if not (s0 > 0 and s1 > 0):
        raise InputError("hits: sigmas must be positive")
    parts = [struct.pack("<8s24sIdd", T07_MAGIC, T07_ROLE, len(events), s0, s1)]
    for rows in events:
        parts.append(struct.pack("<I", len(rows)))
        parts.extend(struct.pack("<IIdd", k, plane, l0, l1) for k, (plane, l0, l1) in enumerate(rows))
    out = Path(out_path)
    side = out.with_name(out.name + ".labels.json")  # T07HITS1 holds no label: the labels go in this sidecar
    record = {"describes": out.name, "format": "T07HITS1", "status_label": DEFAULT_LABEL,
              "status_labels": [DEFAULT_LABEL], "not_observed": False}
    if labels is not None:
        labels.stamp(record)
    own = outputs is None
    outputs = Outputs() if own else outputs
    outputs.add(out, b"".join(parts), "--out")  # the binary is placed before its sidecar
    outputs.add_json(side, record, "--out")
    if own:
        outputs.commit()
    return {"out": str(out), "labels_sidecar": str(side), "format": "T07HITS1", "role": T07_ROLE.decode(), "events": len(events),
            "hits": sum(len(r) for r in events), "sigma_loc0_mm": s0, "sigma_loc1_mm": s1, "dropped": dropped,
            "grid_mm": "2^-30", "order": "plane, loc0, loc1"}


# ---------------------------------------------------------------------------------------------- built-in example

def example_inputs():
    """A built-in SYNTHETIC event and its config: two strip views (u, v) of plane 1 and a pixel sensor on plane 2.
    The numbers are illustrative, not those of any detector; `example --write-inputs DIR` writes them as templates."""
    strip = {"kind": "strip", "pitch_um": 100.0, "implant_pitch_um": 50.0, "n_channels": 16, "origin_um": 0.0,
             "thickness_um": 300.0, "noise": 1000.0}
    pixel = {"kind": "pixel", "pitch_um": [50.0, 100.0], "n_channels": [20, 20], "origin_um": [0.0, 0.0],
             "thickness_um": 200.0, "noise": 150.0}
    config = {"status_label": "synthetic", "signal_unit": "electrons", "noise_unit": "electrons",
              "thresholds": {"unit": "noise", "seed": 4, "neighbour": 2, "cluster": 5, "split_valley": 3},
              "estimator": {"wide_width_pitches": 2.0, "wide_size_without_angle": 4, "cog_weighting": "signal"},
              "layouts": {"S": strip, "P": pixel},
              "sensors": {"su": {"layout": "S", "plane": 1, "region": "r1", "view": "u"},
                          "sv": {"layout": "S", "plane": 1, "region": "r1", "view": "v"},
                          "px": {"layout": "P", "plane": 2, "region": "r2"}},
              "uncertainty": [{"kind": "strip", "size": [1, 100], "sigma_um": 10.0, "provenance": "synthetic"},
                              {"kind": "pixel", "size": [1, 100], "sigma_um": 8.0, "provenance": "synthetic"}]}
    u = [0.0] * 16
    u[5:8] = [3000.0, 10000.0, 5000.0]
    v = [0.0] * 16
    v[9] = 6000.0
    channels = {"status_label": "synthetic", "events": [{"sensors": [
        {"sensor": "su", "signals": u, "angle_deg": {"u": 0.0, "v": 0.0}},
        {"sensor": "sv", "signals": v, "angle_deg": {"u": 0.0, "v": 0.0}},
        {"sensor": "px", "pixels": [[5, 5, 10000.0], [6, 5, 6000.0]], "angle_deg": {"u": 10.0, "v": 0.0}}]}]}
    return channels, config


# ------------------------------------------------------------------------------------------------------------- main

def label_precedence(label):
    """The documented order of status_label: failed, the not-observed labels (synthetic, asimov), the other sticky
    labels in contracts order with unvalidated last, then a non-sticky --status value."""
    if label in STICKY_STATUSES:
        rank = 0 if label == "failed" else 1 if label in NOT_OBSERVED_STATUSES else 3 if label == DEFAULT_LABEL else 2
        return rank, STICKY_STATUSES.index(label)
    return 4, ARTIFACT_LABELS.index(label)


def declared_labels(doc, what):
    """The labels one input document declares (Stage D input-label rule 1). Keys status, status_label and
    status_labels (any case) hold a string or a list of strings, split at commas, semicolons and whitespace, any
    case. A status_label(s) token must be a core artifact label. A status token is an artifact label, or a run status
    carried as core.status.artifact_labels(status, ()) (nothing for ok, failed for fail, unvalidated for
    incomplete); a run status after which no artifact may exist (rejected, refused, ...) is refused. An unknown
    token or a non-string value is refused, never dropped. The silicon-hits/1 'label' key is the method tag
    ([General method]), not a status label."""
    out = []
    if not isinstance(doc, dict):
        return out
    for key, value in doc.items():
        k = key.lower() if isinstance(key, str) else key
        if k not in ("status", "status_label", "status_labels"):
            continue
        for item in (value if isinstance(value, list) else [value]):
            if not isinstance(item, str):
                raise InputError(f"{what}.{key}: {item!r} is not a status label (a string)")
            for tok in re.split(r"[,;\s]+", item.lower()):
                if not tok:
                    continue
                if tok in ARTIFACT_LABELS:
                    out.append(tok)
                elif k == "status" and tok in RUN_STATUSES:
                    added = artifact_labels(tok, ())
                    if added is None:
                        raise InputError(f"{what}.{key}: '{tok}' is a run status after which no artifact may exist; "
                                         f"this input cannot be used")
                    out.extend(added)
                else:
                    raise InputError(f"{what}.{key}: '{tok}' is not a known status label "
                                     f"({', '.join(ARTIFACT_LABELS)})"
                                     + (" or run status" if k == "status" else ""))
    return out


class Outputs:
    """The files of one run, written together or not at all (input-label rule item 5). add() only queues; commit()
    checks every destination, writes each file to a temporary file in its own folder, then moves them into place in
    the order queued. On any failure it removes the temporary files, restores or removes what it already placed,
    removes the folders it created, and raises InputError (the run is rejected, exit 2). os.replace moves each file
    into place: a destination that is a symbolic link to a file is replaced by the new regular file (the link's
    target is left unchanged, not written through), and every placed file has a new inode with the umask's
    permissions. A restored older file gets its bytes back (written into the placed file), not its permissions,
    owner or inode."""

    def __init__(self):
        self.items = []

    def add(self, path, content, what):
        self.items.append((Path(path), content, what))

    def add_json(self, path, record, what):
        try:
            text = json.dumps(record, indent=1, allow_nan=False) + "\n"
        except ValueError:
            raise InputError("a result is not finite") from None
        self.add(path, text.encode("utf-8"), what)

    def commit(self):
        seen = set()
        for path, _, what in self.items:
            key = os.path.normcase(os.path.abspath(str(path)))
            if key in seen:
                raise InputError(f"{what}: {path} is named twice; nothing was written")
            seen.add(key)
            if os.path.isdir(str(path)) or (os.path.lexists(str(path)) and not os.path.isfile(str(path))):
                raise InputError(f"{what}: cannot write {path}: not a regular file; nothing was written")
        umask = os.umask(0)
        os.umask(umask)
        made, staged_files, placed = [], [], []
        current = None
        try:
            for path, content, what in self.items:
                current = (path, what)
                made.extend(make_parents(path.parent))
                fd, staged = tempfile.mkstemp(prefix="." + path.name + ".", suffix=".tmp", dir=str(path.parent))
                staged_files.append(staged)
                with os.fdopen(fd, "wb") as fh:
                    fh.write(content)
                os.chmod(staged, 0o666 & ~umask)
            for (path, _, what), staged in zip(self.items, staged_files):
                current = (path, what)
                old = path.read_bytes() if path.is_file() else None
                os.replace(staged, str(path))
                placed.append((path, old))
        except OSError as exc:
            for staged in staged_files:
                try:
                    os.unlink(staged)
                except OSError:
                    pass
            for path, old in reversed(placed):
                try:
                    if old is None:
                        path.unlink()
                    else:
                        path.write_bytes(old)
                except OSError:
                    pass
            for d in reversed(made):
                try:
                    d.rmdir()
                except OSError:
                    pass
            path, what = current
            raise InputError(f"{what}: cannot write {path}: {exc.strerror or exc}; nothing was written") from None


def make_parents(folder):
    """Create folder and its missing parents; return the folders created, outermost first."""
    missing = []
    while not folder.exists():
        missing.append(folder)
        if folder.parent == folder:
            break
        folder = folder.parent
    made = []
    for d in reversed(missing):
        d.mkdir()
        made.append(d)
    return made


class Labels:
    """The sticky labels (contracts/validate.py STICKY_STATUSES) carried by every input the run reads, plus --status.
    --status is added, never replaces a carried label; an upgrading --status (UPGRADED) is refused once any sticky
    label is carried; an input's non-sticky label is never carried."""

    def __init__(self, given):
        self.given = given
        self.carried = []

    def add(self, doc, what):
        for x in declared_labels(doc, what):
            if x in STICKY_STATUSES and x not in self.carried:
                self.carried.append(x)
        self.carried.sort(key=label_precedence)
        if self.carried and self.given in UPGRADED:
            raise InputError(f"--status {self.given}: an input carries the sticky label(s) {', '.join(self.carried)}; "
                             f"a run cannot upgrade them (contracts/validate.py STICKY_STATUSES); nothing was written")

    def labels(self):
        if self.carried and self.given in UPGRADED:
            return list(self.carried)  # the upgrade was refused: what was carried
        return sorted(set(self.carried) | {self.given or DEFAULT_LABEL}, key=label_precedence)

    def stamp(self, record):
        labels = self.labels()
        record.update(status_label=labels[0], status_labels=labels, carried_labels=list(self.carried),
                      not_observed=any(x in NOT_OBSERVED_STATUSES for x in labels))
        return record


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    rc = sub.add_parser("reconstruct", help="clusters and hits from channel signals")
    rc.add_argument("channels")
    rc.add_argument("--config", required=True)
    rc.add_argument("--out", help="also write the silicon-hits/1 product to this file")
    bf = sub.add_parser("build-feta", help="f(eta) tables from a uniform-illumination sample")
    bf.add_argument("sample")
    bf.add_argument("--spec", required=True)
    bf.add_argument("--out", help="also write the silicon-feta/1 tables to this file")
    cl = sub.add_parser("closure", help="f(eta) closure test with the centre-of-gravity negative control")
    cl.add_argument("sample")
    cl.add_argument("--feta", required=True)
    cl.add_argument("--spec", required=True)
    lc = sub.add_parser("lorentz-check", help="theta_L from the cluster-size minimum, with the field-off control")
    lc.add_argument("scan")
    lc.add_argument("--spec", required=True)
    pc = sub.add_parser("pull-check", help="pull widths per class, rescaled and re-checked on a disjoint subsample")
    pc.add_argument("residuals")
    pc.add_argument("--spec", required=True)
    ex = sub.add_parser("export-acts", help="2D hits to an acts-tracking T07HITS1 data file")
    ex.add_argument("hits")
    ex.add_argument("--out", required=True)
    ex.add_argument("--ambiguous", required=True, choices=("keep", "drop"))
    ex.add_argument("--drop-1d", action="store_true")
    eg = sub.add_parser("example", help="reconstruct a built-in synthetic event (status_label synthetic)")
    eg.add_argument("--write-inputs", metavar="DIR", help="also write its channels.json and config.json to DIR")
    eg.add_argument("--out", help="also write the silicon-hits/1 product to this file")
    for sp in (rc, bf, cl, lc, pc, ex):
        add_status_argument(sp, default=None, help_text="status label of the inputs (default unvalidated); an "
                            "input's sticky label is kept, and an upgrading label on such an input is refused")
    args = parser.parse_args(argv)
    example = args.command == "example"
    lab = Labels(getattr(args, "status", None))
    defaults = ["--status"] if getattr(args, "status", None) is None and not example else []
    warnings = []
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    head = lab.stamp({"label": LABEL, "inputs": inputs, "defaults_used": defaults})
    outputs = Outputs()
    try:
        if args.command in ("reconstruct", "example"):
            seen = []
            if example:
                doc, raw = example_inputs()
                csha = hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()
                base = Path(".")
                lab.add(doc, "example channels")
                lab.add(raw, "example config")
            else:
                doc, _ = load_json(args.channels, "channels")
                lab.add(doc, "channels")
                raw, csha = load_json(args.config, "config")
                lab.add(raw, "config")
                base = Path(args.config).resolve().parent
            cfg = read_config(raw, base, seen)
            for d, what in seen:
                lab.add(d, what)
            if example and args.write_inputs:  # templates of the input formats, with the run's labels
                outputs.add_json(Path(args.write_inputs) / "channels.json", lab.stamp(dict(doc)), "--write-inputs")
                outputs.add_json(Path(args.write_inputs) / "config.json", lab.stamp(dict(raw)), "--write-inputs")
            events, counts = reconstruct(doc, cfg, warnings)
            out = {"format": "silicon-hits/1", "status": "ok", **head, "conventions": CONVENTIONS,
                   "thresholds": cfg["thresholds"], "estimator": cfg["estimator"], "config_sha256": csha,
                   "summary": counts, "events": events, "warnings": warnings}
            if args.out:
                outputs.add_json(args.out, lab.stamp(out), "--out")
        elif args.command == "build-feta":
            doc, sha = load_json(args.sample, "sample")
            lab.add(doc, "sample")
            spec, _ = load_json(args.spec, "spec")
            lab.add(spec, "spec")
            res, warnings = build_feta(doc, sha, spec)
            out = {"status": "ok", **head, **res, "warnings": warnings}
            if args.out:
                outputs.add_json(args.out, lab.stamp({"format": res["format"], "tables": res["tables"]}), "--out")
        elif args.command == "export-acts":
            doc, _ = load_json(args.hits, "hits")
            lab.add(doc, "hits")
            res = export_acts(doc, args.out, args.ambiguous, args.drop_1d, lab, outputs)
            out = {"status": "written", **head, **res, "warnings": warnings}
        else:
            what = {"closure": "sample", "lorentz-check": "scan", "pull-check": "residuals"}[args.command]
            doc, sha = load_json(getattr(args, what), what)
            lab.add(doc, what)
            spec, _ = load_json(args.spec, "spec")
            lab.add(spec, "spec")
            if args.command == "closure":
                feta, _ = load_json(args.feta, "feta")
                lab.add(feta, "feta")
                seen = []
                tables = tables_from(need(feta, "tables", "feta"), Path(args.feta).resolve().parent, "feta.tables",
                                     seen)
                for d, w in seen:
                    lab.add(d, w)
                res = closure(doc, sha, {"tables": tables}, spec)
            elif args.command == "lorentz-check":
                res = lorentz_check(doc, spec)
            else:
                res = pull_check(doc, spec, defaults)
            out = {"status": RUN_STATUS[res["check_status"]], **head, **res, "warnings": warnings}
        outputs.commit()  # every file of the run, or none
    except InputError as exc:
        out = {"status": "rejected", **head, "error": str(exc)}
    except (OverflowError, ZeroDivisionError) as exc:
        out = {"status": "rejected", **head, "error": f"numerical range: {exc}"}
    lab.stamp(out)
    try:
        text = json.dumps(out, indent=1, allow_nan=False)
    except ValueError:
        out = lab.stamp({"status": "rejected", "error": "a result is not finite"})
        text = json.dumps(out, indent=1)
    print(text)
    return exit_code(out["status"])


if __name__ == "__main__":
    raise SystemExit(main())
