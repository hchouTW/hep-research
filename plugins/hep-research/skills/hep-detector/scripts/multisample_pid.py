#!/usr/bin/env python3
"""Combine many samples of one particle: a charge estimate from many dE/dx layers, or a log-likelihood ratio from
per-layer PDFs (D10).

Purpose: the two standard ways a detector with many samples (silicon or tracker layers, TRD layers, calorimeter
samplings) identifies a particle, with the choices stated. See "Combining many samples" in
<plugin root>/skills/hep-detector/references/particle-identification.md.

Subcommands:
- charge EVENTS.csv: per layer, the signal is corrected for the path length (signal x cos(theta) from --path-column;
  or --no-path-correction, which must be said explicitly) and inverted through a user response curve
  (--response JSON {"z2": [...], "signal": [...]}, increasing; saturation is allowed; linear interpolation; with
  truncated-mean and weighted-mean an event with any layer signal outside the table is counted as out of range and
  left out; with likelihood the curve is extrapolated linearly beyond its ends and nothing is counted) to a per-layer
  estimate of |Z|. The layers are combined
  by --method:
    truncated-mean  mean after dropping the floor(f N) highest (--truncate-high f) and floor(f_low N) lowest
                    (--truncate-low f_low, default 0) of the N per-layer estimates (robust against the Landau tail);
                    with f N < 1 no sample is dropped (a warning); samples_dropped_high and samples_dropped_low
                    give the numbers dropped;
    weighted-mean   weights 1/sigma^2 (--layer-sigma, one value or one per layer); --correlation rho (a common
                    correlation between layers) uses the generalized least-squares weights C^-1 1;
    likelihood      the |Z| that maximizes the product of per-layer Moyal densities (a Landau approximation) located
                    at the response R(Z^2) with relative width --moyal-rel-width, scanned over --z-range. An
                    estimate on the first or last scanned point is not a maximum (it lies outside --z-range): such
                    events are counted (at_z_range_edge) and reported in a warning, not returned.
  With --true-z-column: per true Z the peak (median), mean, core width sigma68 (half the central 68.27% range) and tail
  fraction (beyond 3 sigma68 from the median), and the leakage matrix P(reco | true) between neighbouring charges
  (reco = nearest integer, a stated convention) with Clopper-Pearson central 68.27% intervals, as a species-migration
  block. --toys N --toy-z Z --toy-moyal-rel-width w --seed S predicts the core width at Z from the per-layer Moyal
  model, for comparison with the data. Toy events with a sample outside the response table are left out, counted
  (toys_requested, toys_used) and reported in a warning: the table must cover the per-layer tail at --toy-z for the
  prediction to hold, else the predicted width is biased low.
- likelihood EVENTS.csv: LLR = sum over layers of log(p_sig/p_bkg) from binned per-layer PDFs (--pdfs JSON
  {"edges", "signal", "background"} for every layer, or {"layers": {name: {...}}}); empty bins get a floor of 1e-12
  times the largest bin density of the layer's signal and background PDFs, and are counted. A layer value outside
  the PDF edges contributes no term (it is skipped and counted in a warning), so the edges must cover the full range
  of the layer signal, including its high amplitudes. With --label-column (1 signal, 0 background): the efficiency -
  mis-identification curve over LLR thresholds with Clopper-Pearson intervals, and the rejection 1/misid.
- build-pdfs CONTROL.csv: the --pdfs file likelihood reads, from a control sample whose species is known without the
  variable (--label-column 0/1; --signal-value names the signal label, default 1), binned in the user's --edges (JSON
  {"edges": [...]} or {"layers": {column: {"edges": [...]}}}; bins [e_i, e_i+1), no automatic binning). Every
  --layers column gets its own entry in the written file; --pooled writes one layer-averaged PDF (a stated
  simplification) under every column. Contents are summed --weight-column weights (sWeights allowed) or counts;
  reported per layer and species: entries per bin, n_eff = (sum w)^2 / sum w^2, empty bins (which likelihood floors)
  and bins under --min-entries (default 10; thin tails). Status failed (exit 1, no file written): a value outside the
  edges in any track, held out or not (they must cover the high-amplitude tail), a negative summed bin, or a species sum <= 0.
  --independence-check --holdout-fraction f --seed S builds from the tracks not held out and compares, on the
  held-out ones at signal efficiency --efficiency (default 0.9), the measured n-layer mis-identification with the one
  predicted from the single-layer distributions (each layer column shuffled within a species; arXiv:physics/0402131
  sec. 4); the ROC is interpolated between thresholds, the intervals are Clopper-Pearson, and intervals at
  --verdict-cl (default 0.9545) that do not overlap give verdict inconsistent and status failed. Agreement shows
  independence only to the precision of the comparison.
A layer correlation can be declared only for charge --method weighted-mean (--correlation); otherwise the output
says "independence assumed".

Input CSV: one row per particle, one column per layer (--layers a,b,c); lines starting with # are skipped.
Output: JSON with status, status_label, status_labels, not_observed, inputs, defaults_used, warnings, the results
and "label": "[General method]". Exit codes: 0 ok; 1 failed (build-pdfs only); 2 invalid input or arguments
(status rejected).
Input labels (the Stage D input-label rule): every input file (events CSV, --response, --pdfs, --edges) gives labels
from its JSON keys status_label, status_labels and status (an artifact label, or a run status mapped by
core.status.artifact_labels; a run status that allows no artifact, an unknown token or a non-string value is
rejected), or, in a CSV, from a status_label/status_labels/status column, a "# status_label: ..." or "# status: ..."
comment, or a comment whose first word is SYNTHETIC or ASIMOV. Only the sticky labels (contracts.validate
STICKY_STATUSES) are carried; an input's observed or validated-in-scope is never adopted. --status (default none:
unvalidated when nothing is carried) is added to them; observed or validated-in-scope with a carried label is
rejected (exit 2, nothing written). status_labels is ordered failed, synthetic, asimov, user-supplied, preliminary,
unvalidated, then the --status value; status_label is its first entry; not_observed is true when synthetic or asimov
is among them. The build-pdfs file carries the same three keys.
Run: python3 <plugin root>/skills/hep-detector/scripts/multisample_pid.py charge events.csv --layers l1,l2,l3,l4 \\
         --response response.json --method truncated-mean --truncate-high 0.25 --no-path-correction --true-z-column z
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
import bisect
import csv
import hashlib
import json
import math
import random
import re
import statistics
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, add_status_argument,  # noqa: E402
                         artifact_labels, exit_code)

LABEL = "[General method]"
CL = 0.6827
PDF_FLOOR = 1e-12
TAIL_SIGMAS = 3.0
ND = statistics.NormalDist()


class InputError(ValueError):
    """Invalid input or arguments (status rejected, exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", **label_block([], None), "error": message}, indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


def _num(text, what):
    try:
        v = float(text)
    except (TypeError, ValueError):
        raise InputError(f"{what}: {text!r} is not a number") from None
    if not math.isfinite(v):
        raise InputError(f"{what}: {text!r} is not finite")
    return v


def read_rows(path, columns):
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            lines = [ln for ln in fh if not ln.startswith("#")]
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from None
    reader = csv.DictReader(lines)
    missing = [c for c in columns if c not in (reader.fieldnames or [])]
    if missing:
        raise InputError(f"{path}: missing column(s) {missing}; found {reader.fieldnames}")
    rows = list(reader)
    if not rows:
        raise InputError(f"{path}: no rows")
    return rows


def load_json(path, what):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {what} {path}: {exc}") from None


# ---------------------------------------------------------------- input labels

# status_labels order (the documented precedence): status_label is the first entry
PRECEDENCE = ("failed", "synthetic", "asimov", "user-supplied", "preliminary", "unvalidated")
LABEL_KEYS = ("status_label", "status_labels")
COMMENT_KEY = re.compile(r"^\s*(status_labels?|status)\s*[:=]\s*(.*)$", re.I)


class LabelError(InputError):
    """An input label that cannot be read or would be upgraded (status rejected, exit 2)."""


def _tokens(value, where):
    values = value if isinstance(value, list) else [value]
    out = []
    for v in values:
        if not isinstance(v, str):
            raise LabelError(f"{where}: label value {v!r} is not a string")
        out += [t for t in re.split(r"[,;\s]+", v.strip().lower()) if t]
    return out


def _carry(carried, tokens, where, run_status_allowed):
    for t in tokens:
        if t in ARTIFACT_LABELS:
            found = [t]
        elif run_status_allowed and t in RUN_STATUSES:
            found = artifact_labels(t, ())
            if found is None:
                raise LabelError(f"{where}: run status {t!r} allows no artifact; the input cannot be used")
        else:
            raise LabelError(f"{where}: {t!r} is not an artifact status label"
                             + (" or a run status" if run_status_allowed else ""))
        for x in found:
            if x in STICKY_STATUSES and x not in carried:
                carried.append(x)


def _carry_keyed(carried, key, value, where):
    key = key.strip().lower()
    if key in LABEL_KEYS:
        _carry(carried, _tokens(value, f"{where} {key}"), f"{where} {key}", False)
    elif key == "status":
        _carry(carried, _tokens(value, f"{where} status"), f"{where} status", True)


def json_labels(path, carried):
    """Labels of a JSON input (its top-level status_label, status_labels, status). An unreadable file is left to the
    subcommand, which rejects it with its own message."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if isinstance(doc, dict):
        for k, v in doc.items():
            if isinstance(k, str):
                _carry_keyed(carried, k, v, str(path))


def csv_labels(path, carried, used_columns):
    """Labels of a CSV input: '# status_label: ...' / '# status: ...' comments, a comment whose first word is
    SYNTHETIC or ASIMOV, and a status_label, status_labels or status column the run does not use otherwise."""
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError):
        return
    table_lines = []
    for ln in text.splitlines(True):
        if not ln.startswith("#"):
            table_lines.append(ln)
            continue
        body = ln.lstrip("#").strip()
        m = COMMENT_KEY.match(body)
        if m:
            _carry_keyed(carried, m.group(1), m.group(2), f"{path} comment")
            continue
        first = re.split(r"[\s:,;=]+", body, maxsplit=1)[0].upper() if body else ""
        if first in ("SYNTHETIC", "ASIMOV"):
            _carry(carried, [first.lower()], f"{path} header", False)
    try:
        reader = csv.DictReader(table_lines)
        cols = [c for c in (reader.fieldnames or []) if isinstance(c, str) and c not in used_columns
                and c.strip().lower() in LABEL_KEYS + ("status",)]
        rows = list(reader) if cols else []
    except csv.Error:  # left to the subcommand's reader
        return
    for row in rows:
        for c in cols:
            if isinstance(row.get(c), str) and row[c]:
                _carry_keyed(carried, c, row[c], f"{path} column {c}")


def resolve_labels(carried, status):
    """status_labels: the carried sticky labels in PRECEDENCE order, then --status; unvalidated when both are empty."""
    out = [x for x in PRECEDENCE if x in carried] + [x for x in carried if x not in PRECEDENCE]
    if status is not None and status not in out:
        out.append(status)
    return out or [DEFAULT_LABEL]


def label_block(carried, status):
    labels = resolve_labels(carried, status)
    return {"status_label": labels[0], "status_labels": labels,
            "not_observed": any(x in NOT_OBSERVED_STATUSES for x in labels)}


def collect_labels(args, carried):
    """Read the labels of every input of the run into carried (in place, so a rejection reports what was found)."""
    used = set(c for c in (getattr(args, "layers", "") or "").split(",") if c)
    used |= {getattr(args, k, None) for k in ("label_column", "weight_column", "path_column", "true_z_column")}
    csv_labels(args.events, carried, used)
    for key in ("response", "pdfs", "edges"):
        if getattr(args, key, None) is not None:
            json_labels(getattr(args, key), carried)
    if args.status in UPGRADED and carried:
        raise LabelError(f"--status {args.status} would upgrade inputs labelled {resolve_labels(carried, None)}; "
                         "an input's sticky label is carried, never replaced")


# ---------------------------------------------------------------- response curve

class Response:
    def __init__(self, doc):
        z2, sig = doc.get("z2"), doc.get("signal")
        if not isinstance(z2, list) or not isinstance(sig, list) or len(z2) != len(sig) or len(z2) < 2:
            raise InputError("response needs lists 'z2' and 'signal' of equal length >= 2")
        self.z2 = [_num(v, "response z2") for v in z2]
        self.sig = [_num(v, "response signal") for v in sig]
        if any(b <= a for a, b in zip(self.z2, self.z2[1:])) or any(b <= a for a, b in zip(self.sig, self.sig[1:])):
            raise InputError("the response curve must increase strictly in both z2 and signal (invertible)")
        if self.z2[0] < 0:
            raise InputError("response z2 must be >= 0")

    def signal(self, z2):
        i = min(max(bisect.bisect_right(self.z2, z2) - 1, 0), len(self.z2) - 2)
        f = (z2 - self.z2[i]) / (self.z2[i + 1] - self.z2[i])
        return self.sig[i] + f * (self.sig[i + 1] - self.sig[i])

    def z(self, signal):
        """|Z| for a signal, or None outside the table."""
        if signal < self.sig[0] or signal > self.sig[-1]:
            return None
        i = min(max(bisect.bisect_right(self.sig, signal) - 1, 0), len(self.sig) - 2)
        f = (signal - self.sig[i]) / (self.sig[i + 1] - self.sig[i])
        return math.sqrt(max(self.z2[i] + f * (self.z2[i + 1] - self.z2[i]), 0.0))


# ---------------------------------------------------------------- combinations

def truncated_mean(values, low, high):
    v = sorted(values)
    n = len(v)
    k_lo, k_hi = int(math.floor(low * n)), int(math.floor(high * n))
    kept = v[k_lo:n - k_hi]
    if not kept:
        raise InputError("the truncation removes every layer")
    return sum(kept) / len(kept)


def gls_weights(sigmas, rho):
    """Weights C^-1 1 / (1^T C^-1 1) for C_ij = rho s_i s_j (i != j), s_i^2 on the diagonal."""
    n = len(sigmas)
    c = [[sigmas[i] * sigmas[j] * (1.0 if i == j else rho) for j in range(n)] for i in range(n)]
    # solve C w = 1 by Gaussian elimination with partial pivoting
    a = [row[:] + [1.0] for row in c]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(a[r][col]))
        if abs(a[piv][col]) < 1e-300:
            raise InputError("the layer covariance is singular")
        a[col], a[piv] = a[piv], a[col]
        for r in range(n):
            if r != col:
                f = a[r][col] / a[col][col]
                a[r] = [x - f * y for x, y in zip(a[r], a[col])]
    w = [a[i][n] / a[i][i] for i in range(n)]
    s = sum(w)
    if s <= 0:
        raise InputError("the layer covariance is not positive definite")
    return [x / s for x in w]


def moyal_logpdf(x, loc, scale):
    lam = (x - loc) / scale
    return -0.5 * (lam + math.exp(-lam)) - math.log(scale * math.sqrt(2 * math.pi))


def moyal_sample(rng, loc, scale):
    u = rng.uniform(1e-12, 1 - 1e-12)
    return loc + scale * (-2.0 * math.log(ND.inv_cdf(1.0 - u / 2.0)))


def likelihood_z(signals, response, rel, zmin, zmax, step=0.002):
    """(|Z| of the largest likelihood on the scan, whether it is on the first or last scanned point)."""
    best, best_ll, best_k, scanned = None, -math.inf, None, []
    n = int(round((zmax - zmin) / step))
    for k in range(n + 1):
        z = zmin + k * step
        mu = response.signal(z * z)
        if mu <= 0:
            continue
        scanned.append(k)
        ll = sum(moyal_logpdf(s, mu, rel * mu) for s in signals)
        if ll > best_ll:
            best, best_ll, best_k = z, ll, k
    if not scanned:
        raise InputError("the response R(Z^2) is not positive anywhere in --z-range; the Moyal likelihood needs a "
                         "positive signal")
    return best, best_k in (scanned[0], scanned[-1])


def summarize(values):
    v = sorted(values)
    med = statistics.median(v)
    lo = v[int(math.floor((1 - CL) / 2 * (len(v) - 1)))]
    hi = v[int(math.ceil((1 + CL) / 2 * (len(v) - 1)))]
    s68 = (hi - lo) / 2
    tail = sum(1 for x in v if s68 > 0 and abs(x - med) > TAIL_SIGMAS * s68) / len(v)
    return {"n": len(v), "median": med, "mean": sum(v) / len(v), "sigma68": s68, "tail_fraction": tail}


# ---------------------------------------------------------------- subcommands

def run_charge(args, warnings, defaults):
    layers = [c for c in args.layers.split(",") if c]
    if not layers:
        raise InputError("--layers names no column")
    if args.path_column is None and not args.no_path_correction:
        raise InputError("give --path-column (cos(theta) of the track) or --no-path-correction explicitly")
    if args.response is None:
        raise InputError("--response is required (the curve that turns a signal into Z^2)")
    response = Response(load_json(args.response, "response"))
    method = args.method
    dropped = {}
    if method == "truncated-mean":
        if args.truncate_high is None:
            raise InputError("truncated-mean needs --truncate-high (the fraction of highest samples dropped)")
        for name, f in (("--truncate-high", args.truncate_high), ("--truncate-low", args.truncate_low)):
            if not 0.0 <= f < 1.0:
                raise InputError(f"{name} must be in [0, 1)")
        if args.truncate_low + args.truncate_high >= 1.0:
            raise InputError("--truncate-low + --truncate-high must be < 1")
        dropped = {"samples_dropped_high": int(math.floor(args.truncate_high * len(layers))),
                   "samples_dropped_low": int(math.floor(args.truncate_low * len(layers)))}
        for name, f, key in (("--truncate-high", args.truncate_high, "samples_dropped_high"),
                             ("--truncate-low", args.truncate_low, "samples_dropped_low")):
            if f > 0 and dropped[key] == 0:
                warnings.append(f"{name} {f:g} drops no sample of {len(layers)} layers (floor(f N) = 0)")
    sigmas = None
    if method == "weighted-mean":
        if not args.layer_sigma:
            raise InputError("weighted-mean needs --layer-sigma (one value or one per layer)")
        sigmas = [_num(s, "--layer-sigma") for s in args.layer_sigma.split(",")]
        if len(sigmas) == 1:
            sigmas = sigmas * len(layers)
        if len(sigmas) != len(layers) or min(sigmas) <= 0:
            raise InputError("--layer-sigma needs one positive value or one per layer")
    if args.correlation is not None:
        if method != "weighted-mean":
            raise InputError("--correlation applies to weighted-mean only")
        if not -1.0 / max(len(layers) - 1, 1) < args.correlation < 1.0:
            raise InputError("--correlation must give a positive-definite covariance")
    if method == "likelihood":
        if args.moyal_rel_width is None or args.moyal_rel_width <= 0 or not args.z_range:
            raise InputError("likelihood needs --moyal-rel-width > 0 and --z-range ZMIN ZMAX")
        if not 0 < args.z_range[0] < args.z_range[1]:
            raise InputError("--z-range needs 0 < ZMIN < ZMAX")
    weights = gls_weights(sigmas, args.correlation or 0.0) if sigmas else None
    cols = layers + ([args.path_column] if args.path_column else []) + ([args.true_z_column] if args.true_z_column else [])
    rows = read_rows(args.events, cols)
    estimates, out_of_range, at_edge = [], 0, 0
    for r in rows:
        cosine = 1.0
        if args.path_column:
            cosine = _num(r[args.path_column], args.path_column)
            if not 0 < cosine <= 1:
                raise InputError(f"{args.path_column} must be in (0, 1], got {cosine}")
        signals = [_num(r[c], c) * cosine for c in layers]
        if method == "likelihood":
            z, edge = likelihood_z(signals, response, args.moyal_rel_width, *args.z_range)
            if edge:
                at_edge += 1
                continue
        else:
            per = [response.z(s) for s in signals]
            if any(p is None for p in per):
                out_of_range += 1
                continue
            z = truncated_mean(per, args.truncate_low, args.truncate_high) if method == "truncated-mean" \
                else sum(w * p for w, p in zip(weights, per))
        true_z = int(round(_num(r[args.true_z_column], args.true_z_column))) if args.true_z_column else None
        estimates.append((true_z, z))
    if not estimates:
        raise InputError("no event could be estimated (every event has a signal outside the response table or its "
                         "likelihood maximum at the edge of --z-range)")
    if out_of_range:
        warnings.append(f"{out_of_range} events had a signal outside the response table and were left out")
    if at_edge:
        warnings.append(f"{at_edge} events had their likelihood maximum at the edge of --z-range and were left out "
                        "(an estimate at the edge is not a maximum; widen --z-range)")
    corr = (f"common layer correlation rho = {args.correlation} declared (generalized least-squares weights)"
            if args.correlation is not None else "independence assumed (no layer correlations declared)")
    result = {"method": method, "layers": layers, "events_used": len(estimates), "out_of_range": out_of_range,
              **({"at_z_range_edge": at_edge} if method == "likelihood" else {}),
              **dropped,
              "correlations": corr, "summary": summarize([z for _, z in estimates]),
              "path_correction": "signal x cos(theta) from " + args.path_column if args.path_column else "none (waived)"}
    if weights:
        result["weights"] = weights
    if args.true_z_column:
        by = {}
        for t, z in estimates:
            by.setdefault(t, []).append(z)
        result["per_true_z"] = {str(t): summarize(v) for t, v in sorted(by.items())}
        defaults.append("reco charge = nearest integer to the estimate")
        trues = sorted(by)
        prob, counts, intervals = {}, {}, {}
        for t in trues:
            n = len(by[t])
            reco = [int(math.floor(z + 0.5)) for z in by[t] if z is not None]
            row_c = {str(k): reco.count(k) for k in (t - 1, t, t + 1)}
            row_c["other"] = n - sum(row_c.values())
            counts[str(t)] = row_c
            prob[str(t)] = {k: c / n for k, c in row_c.items()}
            intervals[str(t)] = {k: list(clopper_pearson(c, n, CL)) for k, c in row_c.items()}
        result["leakage"] = {"block": "species migration P(reco | true) between neighbouring charges",
                             "true": trues, "counts": counts, "probabilities": prob, "intervals": intervals,
                             "interval": "Clopper-Pearson, central 68.27%"}
    if args.toys:
        if args.toy_z is None or args.toy_moyal_rel_width is None or args.seed is None:
            raise InputError("--toys needs --toy-z, --toy-moyal-rel-width and --seed")
        rng = random.Random(args.seed)
        mu = response.signal(args.toy_z ** 2)
        toy, toy_out_of_range, toy_at_edge = [], 0, 0
        for _ in range(args.toys):
            sig = [moyal_sample(rng, mu, args.toy_moyal_rel_width * mu) for _ in layers]
            if method == "likelihood":
                z, edge = likelihood_z(sig, response, args.moyal_rel_width, *args.z_range)
                if edge:
                    toy_at_edge += 1
                else:
                    toy.append(z)
                continue
            per = [response.z(s) for s in sig]
            if any(p is None for p in per):
                toy_out_of_range += 1
                continue
            toy.append(truncated_mean(per, args.truncate_low, args.truncate_high) if method == "truncated-mean"
                       else sum(w * p for w, p in zip(weights, per)))
        if toy_out_of_range:
            warnings.append(f"{toy_out_of_range} of {args.toys} toy events had a sample outside the response table "
                            "and were left out; the predicted width is biased low when the table ends inside the "
                            "per-layer tail at --toy-z")
        if toy_at_edge:
            warnings.append(f"{toy_at_edge} of {args.toys} toy events had their likelihood maximum at the edge of "
                            "--z-range and were left out; the predicted width is biased low unless --z-range holds "
                            "the toys' maxima")
        if not toy:
            raise InputError("no toy event could be estimated (every toy event has a sample outside the response "
                             "table or its likelihood maximum at the edge of --z-range)")
        result["toy_prediction"] = dict(summarize(toy), z=args.toy_z,
                                        model=f"per-layer Moyal at R(Z^2), relative width {args.toy_moyal_rel_width}",
                                        seed=args.seed, toys_requested=args.toys, toys_used=len(toy))
    return result


def _pdf(doc, what):
    edges = [_num(x, f"{what} edges") for x in doc.get("edges", [])]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError(f"{what}: 'edges' must increase strictly")
    out = {}
    for key in ("signal", "background"):
        vals = [_num(x, f"{what} {key}") for x in doc.get(key, [])]
        if len(vals) != len(edges) - 1 or min(vals) < 0 or sum(vals) <= 0:
            raise InputError(f"{what}: '{key}' needs {len(edges) - 1} non-negative bin contents with a positive sum")
        tot = sum(vals)
        out[key] = [v / tot / (b - a) for v, a, b in zip(vals, edges, edges[1:])]
    return edges, out["signal"], out["background"]


def event_log_ratio(values, pdfs, tally):
    """sum_l ln(p_s,l / p_b,l) over the layers; pdfs[l] = (edges, signal densities, background densities). A value
    outside the edges adds no term (tally["outside"]); an empty bin takes the floor (tally["floored"])."""
    llr = 0.0
    for x, (edges, ps, pb) in zip(values, pdfs):
        i = bisect.bisect_right(edges, x) - 1
        if i < 0 or i >= len(ps):
            tally["outside"] += 1
            continue
        s, b = ps[i], pb[i]
        if s <= 0 or b <= 0:
            tally["floored"] += 1
        floor = PDF_FLOOR * max(max(ps), max(pb))
        llr += math.log(max(s, floor)) - math.log(max(b, floor))
    return llr


def run_likelihood(args, warnings, defaults):
    layers = [c for c in args.layers.split(",") if c]
    if not layers:
        raise InputError("--layers names no column")
    doc = load_json(args.pdfs, "PDF file")
    per_layer = {}
    for c in layers:
        spec = doc.get("layers", {}).get(c, doc) if isinstance(doc.get("layers"), dict) else doc
        per_layer[c] = _pdf(spec, f"PDF of layer {c}")
    rows = read_rows(args.events, layers + ([args.label_column] if args.label_column else []))
    tally = {"floored": 0, "outside": 0}
    llrs = []
    for r in rows:
        llr = event_log_ratio([_num(r[c], c) for c in layers], [per_layer[c] for c in layers], tally)
        lab = None
        if args.label_column:
            v = _num(r[args.label_column], args.label_column)
            if v not in (0.0, 1.0):
                raise InputError(f"{args.label_column} must be 0 or 1, got {v:g}")
            lab = int(v)
        llrs.append((lab, llr))
    if tally["floored"]:
        warnings.append(f"{tally['floored']} layer values fell in an empty PDF bin (floor {PDF_FLOOR:g} of the PDF "
                        "maximum)")
    if tally["outside"]:
        warnings.append(f"{tally['outside']} layer values fell outside the PDF edges and were skipped")
    result = {"layers": layers, "events": len(llrs),
              "correlations": "independence assumed (the LLR sums per-layer terms; no layer correlations declared)",
              "llr_summary": summarize([v for _, v in llrs])}
    if args.label_column:
        sig = sorted(v for lab, v in llrs if lab == 1)
        bkg = sorted(v for lab, v in llrs if lab == 0)
        if not sig or not bkg:
            raise InputError("the curve needs both signal (1) and background (0) events")
        ns, nb = len(sig), len(bkg)
        thresholds = sorted(set(sig[int(k * (ns - 1) / (args.points - 1))] for k in range(args.points)))
        curve = []
        for t in thresholds:
            ks = ns - bisect.bisect_left(sig, t)
            kb = nb - bisect.bisect_left(bkg, t)
            curve.append({"threshold": t, "efficiency": ks / ns, "misid": kb / nb,
                          "rejection": (nb / kb) if kb else None,
                          "efficiency_interval": list(clopper_pearson(ks, ns, CL)),
                          "misid_interval": list(clopper_pearson(kb, nb, CL))})
        result["curve"] = curve
        result["interval"] = "Clopper-Pearson, central 68.27%"
        defaults.append(f"{args.points} thresholds at signal LLR quantiles")
    return result


# ---------------------------------------------------------------- build-pdfs

POOLED_NOTE = "layer-averaged PDF (a stated simplification): one PDF from every layer's values, shared by all layers"


class RunFailed(Exception):
    """A negative verdict (status failed, exit 1): the result block is still reported, no PDF file is written."""

    def __init__(self, message, result):
        super().__init__(message)
        self.result = result


def _edges(values, what):
    if not isinstance(values, list):
        raise InputError(f"{what}: 'edges' must be a list")
    edges = [_num(x, f"{what} edges") for x in values]
    if len(edges) < 2 or any(b <= a for a, b in zip(edges, edges[1:])):
        raise InputError(f"{what}: 'edges' must hold at least two strictly increasing values")
    return edges


def read_edges(doc, layers, pooled):
    """Per-layer edges from {"edges": [...]} (every layer) or {"layers": {column: {"edges": [...]}}} (no fallback)."""
    if not isinstance(doc, dict):
        raise InputError("the edges file must be a JSON object")
    if isinstance(doc.get("layers"), dict):
        out = {}
        for c in layers:
            spec = doc["layers"].get(c)
            if not isinstance(spec, dict):
                raise InputError(f"the edges file has no entry for layer {c!r} under 'layers'")
            out[c] = _edges(spec.get("edges"), f"edges of layer {c}")
        if pooled and any(out[c] != out[layers[0]] for c in layers):
            raise InputError("--pooled needs the same edges for every layer")
        return out
    if "edges" not in doc:
        raise InputError("the edges file needs 'edges' or 'layers'")
    edges = _edges(doc["edges"], "edges")
    return {c: edges for c in layers}


def _histogram(values, weights, edges):
    """Weighted contents, entries per bin, and the values below the first edge and at or above the last one. Bins are
    [e_i, e_i+1), the lookup likelihood uses, so a value on the last edge is outside."""
    nb = len(edges) - 1
    contents, entries, below, above = [0.0] * nb, [0] * nb, 0, 0
    for x, w in zip(values, weights):
        if x < edges[0]:
            below += 1
            continue
        if x >= edges[-1]:
            above += 1
            continue
        i = bisect.bisect_right(edges, x) - 1
        contents[i] += w
        entries[i] += 1
    return contents, entries, below, above


def _misid_at(sig, bkg, efficiency):
    """Mis-identification at the stated signal efficiency on the ROC of LLR thresholds, linearly interpolated between
    adjacent thresholds (a randomized threshold, so tied LLR values from binned PDFs do not move the working point).
    Returns (misid, its value in background counts, threshold, the two bracketing points)."""
    ns, nb = len(sig), len(bkg)
    s_sorted, b_sorted = sorted(sig), sorted(bkg)
    points = [(0.0, 0.0, math.inf)]
    for t in sorted(set(sig) | set(bkg), reverse=True):
        ks = ns - bisect.bisect_left(s_sorted, t)
        kb = nb - bisect.bisect_left(b_sorted, t)
        points.append((ks / ns, kb, t))
    for (e0, k0, t0), (e1, k1, t1) in zip(points, points[1:]):
        if e1 >= efficiency:
            f = 0.0 if e1 == e0 else (efficiency - e0) / (e1 - e0)
            k = k0 + f * (k1 - k0)
            return k / nb, k, t1, (k0, k1)
    raise InputError("the stated signal efficiency is not reached")  # unreachable: the last point has efficiency 1


def independence_check(holdout, layers, pdfs, efficiency, check_cl, rng):
    """arXiv:physics/0402131 sec. 4: the measured n-layer mis-identification at the stated signal efficiency against
    the one predicted from the single-layer distributions (the held-out tracks with each layer column shuffled
    independently within each species, which keeps every per-layer marginal and removes correlations)."""
    tally = {"floored": 0, "outside": 0}
    block = {"method": "measured n-layer LLR against the shuffled-layer prediction (arXiv:physics/0402131 sec. 4)",
             "n_layers": len(layers), "signal_efficiency": efficiency, "verdict_cl": check_cl,
             "interval": "Clopper-Pearson, central; an interpolated count k uses floor(k) for the lower and ceil(k) "
                         "for the upper limit. Binomial on the held-out background count only: the prediction also "
                         "carries the sampling fluctuation of the held-out marginals, which it shares across layers, "
                         "so the intervals understate its uncertainty for small held-out samples"}
    llr = {}
    for species in ("signal", "background"):
        rows = holdout[species]
        measured = [event_log_ratio(r, pdfs, tally) for r in rows]
        cols = [[r[j] for r in rows] for j in range(len(layers))]
        for col in cols:
            rng.shuffle(col)
        shuffled = [event_log_ratio([col[i] for col in cols], pdfs, tally) for i in range(len(rows))]
        llr[species] = (measured, shuffled)
        block[f"holdout_{species}"] = len(rows)
    nb = len(holdout["background"])
    ranges = {}
    for key, idx in (("measured", 0), ("predicted", 1)):
        misid, k, threshold, _ = _misid_at(llr["signal"][idx], llr["background"][idx], efficiency)
        lo68 = clopper_pearson(int(math.floor(k)), nb, CL)[0]
        hi68 = clopper_pearson(int(math.ceil(k)), nb, CL)[1]
        lo = clopper_pearson(int(math.floor(k)), nb, check_cl)[0]
        hi = clopper_pearson(int(math.ceil(k)), nb, check_cl)[1]
        ranges[key] = (lo, hi)
        block[key] = {"misid": misid, "background_count": k, "threshold": threshold,
                      "misid_interval_68": [lo68, hi68], "misid_interval_verdict_cl": [lo, hi]}
    (m_lo, m_hi), (p_lo, p_hi) = ranges["measured"], ranges["predicted"]
    consistent = m_lo <= p_hi and p_lo <= m_hi
    block["difference"] = block["measured"]["misid"] - block["predicted"]["misid"]
    block["verdict"] = "consistent" if consistent else "inconsistent"
    block["meaning"] = ("agreement shows layer independence only to the precision of this comparison (the interval "
                        "widths); quote it in the uncertainty of the rejection" if consistent else
                        "the n-layer performance differs from the single-layer prediction: layer correlations or "
                        "mis-modelled single-layer PDFs; the LLR sum is not the likelihood ratio")
    return block, tally


def run_build_pdfs(args, warnings, defaults):
    layers = [c for c in args.layers.split(",") if c]
    if not layers or len(set(layers)) != len(layers):
        raise InputError("--layers must name distinct columns")
    if args.signal_value not in (0, 1):
        raise InputError("--signal-value must be 0 or 1")
    if args.min_entries < 0:
        raise InputError("--min-entries must be >= 0")
    if args.independence_check:
        if args.holdout_fraction is None or args.seed is None:
            raise InputError("--independence-check needs --holdout-fraction and --seed")
        if not 0.0 < args.holdout_fraction < 1.0:
            raise InputError("--holdout-fraction must be in (0, 1)")
        if not 0.0 < args.efficiency < 1.0:
            raise InputError("--efficiency must be in (0, 1)")
        if not 0.0 < args.verdict_cl < 1.0:
            raise InputError("--verdict-cl must be in (0, 1)")
        if args.weight_column:
            raise InputError("--independence-check counts tracks; it does not take --weight-column")
        if args.pooled:
            raise InputError("--independence-check tests per-layer PDFs; it does not take --pooled")
    elif args.holdout_fraction is not None:
        raise InputError("--holdout-fraction applies to --independence-check only")
    if Path(args.out).resolve() in (Path(args.events).resolve(), Path(args.edges).resolve()):
        raise InputError("--out must not be the control sample or the edges file")
    edges = read_edges(load_json(args.edges, "edges file"), layers, args.pooled)
    cols = layers + [args.label_column] + ([args.weight_column] if args.weight_column else [])
    rows = read_rows(args.events, cols)
    tracks = {"signal": [], "background": []}
    for r in rows:
        v = _num(r[args.label_column], args.label_column)
        if v not in (0.0, 1.0):
            raise InputError(f"{args.label_column} must be 0 or 1, got {v:g}")
        w = _num(r[args.weight_column], args.weight_column) if args.weight_column else 1.0
        species = "signal" if int(v) == args.signal_value else "background"
        tracks[species].append(([_num(r[c], c) for c in layers], w))
    for species, got in tracks.items():
        if not got:
            raise InputError(f"the control sample has no {species} track (label "
                             f"{args.signal_value if species == 'signal' else 1 - args.signal_value})")
    holdout = None
    if args.independence_check:
        # string seeds (hashed): the split does not follow a generator seeded with the same integer
        rng = random.Random(f"build-pdfs holdout {args.seed}")
        build, holdout = {}, {}
        for species, got in tracks.items():
            build[species], holdout[species] = [], []
            for t in got:
                (holdout if rng.random() < args.holdout_fraction else build)[species].append(t)
            if not build[species] or not holdout[species]:
                raise InputError(f"--holdout-fraction leaves no {species} track to build or to check")
        tracks = build
    report, failures, pdf_layers, densities = {}, [], {}, {}
    for j, c in enumerate(layers):
        report[c] = {"edges": edges[c]}
        for species, got in tracks.items():
            if args.pooled:
                vals = [x[k] for x, _ in got for k in range(len(layers))]
                wts = [w for _, w in got for _ in layers]
            else:
                vals, wts = [x[j] for x, _ in got], [w for _, w in got]
            contents, entries, below, above = _histogram(vals, wts, edges[c])
            sw, sw2 = sum(contents), sum(w * w for w, x in zip(wts, vals) if edges[c][0] <= x < edges[c][-1])
            negative = [i for i, v in enumerate(contents) if v < 0]
            report[c][species] = {
                "entries_total": sum(entries), "sum_weights": sw, "n_eff": (sw * sw / sw2) if sw2 > 0 else 0.0,
                "entries_per_bin": entries, "contents": contents,
                "empty_bins": [i for i, v in enumerate(contents) if v == 0],
                "thin_bins": [i for i, n in enumerate(entries) if 0 < n < args.min_entries],
                "out_of_edges": {"below": below, "above": above}}
            if below or above:
                failures.append(f"layer {c} {species}: {below} values below the first edge, {above} at or above the last "
                                "(the edges must cover the full range, including the high-amplitude tail)")
            if holdout is not None:  # the coverage check runs on every control track, held out or not
                hvals = [x[j] for x, _ in holdout[species]]
                _, _, hbelow, habove = _histogram(hvals, [1.0] * len(hvals), edges[c])
                report[c][species]["out_of_edges_holdout"] = {"below": hbelow, "above": habove}
                if hbelow or habove:
                    failures.append(f"layer {c} {species} (held out): {hbelow} values below the first edge, {habove} "
                                    "at or above the last (the edges must cover the full range, including the "
                                    "high-amplitude tail)")
            if negative:
                failures.append(f"layer {c} {species}: negative summed weight in bin(s) {negative}")
            elif sw <= 0:
                failures.append(f"layer {c} {species}: the summed weight is not positive")
            pdf_layers.setdefault(c, {"edges": edges[c]})[species] = contents
        if args.pooled:  # the pooled histogram is the same for every layer: count its values once
            break
    if args.pooled:
        for c in layers[1:]:
            report[c] = report[layers[0]]
            pdf_layers[c] = pdf_layers[layers[0]]
    for c, rep in report.items():
        for species in ("signal", "background"):
            r = rep[species]
            if r["empty_bins"] and not failures:
                warnings.append(f"layer {c} {species}: {len(r['empty_bins'])} empty bin(s) {r['empty_bins']}; "
                                f"likelihood floors them at {PDF_FLOOR:g} of the PDF maximum")
            if r["thin_bins"]:
                warnings.append(f"layer {c} {species}: bin(s) {r['thin_bins']} hold fewer than {args.min_entries} "
                                "entries (thin tails: smooth, merge bins or quote the binning systematic)")
        if args.pooled:
            break
    result = {"layers": layers, "signal_value": args.signal_value,
              "pdf_mode": POOLED_NOTE if args.pooled else "per-layer PDFs (one per --layers column)",
              "binning": "the user's edges (no automatic binning); vary them and rerun likelihood for the binning "
                         "systematic",
              "pdf_layers": report if not args.pooled else {"pooled": report[layers[0]]},
              "correlations": "independence assumed (no layer correlations tested)", "pdf_file": None}
    if args.weight_column:
        defaults.append("weights summed per bin; signed weights (sWeights) allowed while every bin sum is >= 0")
    if failures:
        raise RunFailed("; ".join(failures), result)
    if args.independence_check:
        for c in layers:
            densities[c] = _pdf(pdf_layers[c], f"built PDF of layer {c}")
        block, tally = independence_check({s: [x for x, _ in got] for s, got in holdout.items()}, layers,
                                          [densities[c] for c in layers], args.efficiency, args.verdict_cl,
                                          random.Random(f"build-pdfs shuffle {args.seed}"))
        if tally["outside"]:
            raise RunFailed(f"{tally['outside']} held-out values fell outside the PDF edges", result)
        result["independence_check"] = block
        result["pdfs_built_from"] = "the tracks not held out (the held-out tracks only check)"
        if block["verdict"] == "inconsistent":
            result["correlations"] = "independence rejected by the n-layer test"
            raise RunFailed("the n-layer test rejects layer independence at the stated signal efficiency", result)
        result["correlations"] = "independence consistent with the n-layer test, to its stated precision"
    payload = {"built_by": "multisample_pid.py build-pdfs", **args.labels,
               "pdf_mode": result["pdf_mode"], "layers": pdf_layers}
    text = json.dumps(payload, indent=1, allow_nan=False) + "\n"
    out_path = Path(args.out)
    try:
        out_path.write_text(text, encoding="utf-8")
    except OSError as exc:
        raise InputError(f"cannot write {out_path}: {exc}") from None
    result["pdf_file"] = str(out_path)
    result["pdf_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return result


def rejected_labels(carried, status):
    """Labels of a rejected run: what was carried so far, plus --status unless it is the refused upgrade."""
    return label_block(carried, None if status in UPGRADED and carried else status)


def main(argv=None):
    parser = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    ch = sub.add_parser("charge", help="charge from many dE/dx samples")
    ch.add_argument("events")
    ch.add_argument("--layers", required=True, help="comma-separated layer columns")
    ch.add_argument("--response", help="JSON {z2: [...], signal: [...]}, increasing")
    ch.add_argument("--method", required=True, choices=("truncated-mean", "weighted-mean", "likelihood"))
    ch.add_argument("--truncate-high", type=float, help="fraction of the highest samples dropped (truncated-mean)")
    ch.add_argument("--truncate-low", type=float, default=0.0, help="fraction of the lowest samples dropped")
    ch.add_argument("--layer-sigma", help="per-layer resolution in Z, one value or comma list (weighted-mean)")
    ch.add_argument("--correlation", type=float, help="common correlation between layers (weighted-mean)")
    ch.add_argument("--moyal-rel-width", type=float, help="relative Moyal width per layer (likelihood)")
    ch.add_argument("--z-range", type=float, nargs=2, help="ZMIN ZMAX scanned by the likelihood")
    ch.add_argument("--path-column", help="column of cos(theta) for the path-length correction")
    ch.add_argument("--no-path-correction", action="store_true", help="waive the path-length correction")
    ch.add_argument("--true-z-column", help="true |Z| (simulation): per-Z widths and the leakage matrix")
    ch.add_argument("--toys", type=int, help="toy events for the predicted core width")
    ch.add_argument("--toy-z", type=float)
    ch.add_argument("--toy-moyal-rel-width", type=float)
    ch.add_argument("--seed", type=int)
    lk = sub.add_parser("likelihood", help="log-likelihood ratio from per-layer PDFs")
    lk.add_argument("events")
    lk.add_argument("--layers", required=True)
    lk.add_argument("--pdfs", required=True, help="JSON with edges, signal, background (or per-layer under 'layers')")
    lk.add_argument("--label-column", help="1 signal, 0 background: efficiency - mis-identification curve")
    lk.add_argument("--points", type=int, default=200, help="number of thresholds on the curve (default 200)")
    bp = sub.add_parser("build-pdfs", help="per-layer reference PDFs from a labelled control sample")
    bp.add_argument("events", help="control-sample CSV: one row per track, one column per layer, a label column")
    bp.add_argument("--layers", required=True)
    bp.add_argument("--label-column", required=True, help="species label, 0 or 1")
    bp.add_argument("--signal-value", type=int, default=1, help="label of the signal species (default 1)")
    bp.add_argument("--edges", required=True, help="JSON {edges: [...]} or {layers: {column: {edges: [...]}}}")
    bp.add_argument("--out", required=True, help="PDF file written for likelihood --pdfs (only on status ok)")
    bp.add_argument("--weight-column", help="per-track weight (sWeights allowed; a negative bin sum fails)")
    bp.add_argument("--pooled", action="store_true", help="one layer-averaged PDF for all layers")
    bp.add_argument("--min-entries", type=int, default=10, help="warn on bins with fewer entries (default 10)")
    bp.add_argument("--independence-check", action="store_true", help="n-layer test on held-out tracks")
    bp.add_argument("--holdout-fraction", type=float, help="fraction of tracks held out for the n-layer test")
    bp.add_argument("--efficiency", type=float, default=0.9, help="signal efficiency of the test (default 0.9)")
    bp.add_argument("--verdict-cl", type=float, default=0.9545,
                    help="CL of the intervals whose overlap decides the test (default 0.9545)")
    bp.add_argument("--seed", type=int)
    for sp in (ch, lk, bp):
        add_status_argument(sp, default=None, help_text="artifact status label added to the labels carried from the "
                            "inputs (default: none; unvalidated when nothing is carried)")
    args = parser.parse_args(argv)
    given = {t.split("=")[0] for t in (sys.argv[1:] if argv is None else argv) if t.startswith("--")}
    defaults = (["--status"] if args.status is None else []) + [k for k in (
        "--truncate-low", "--points", "--signal-value", "--min-entries") +
                (("--efficiency", "--verdict-cl") if getattr(args, "independence_check", False) else ()) if k in
                {f"--{a.replace('_', '-')}" for a in vars(args)} and k not in given]
    warnings = []
    inputs = {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items() if k != "status"}
    carried = []
    try:
        collect_labels(args, carried)
        args.labels = label_block(carried, args.status)
        runner = {"charge": run_charge, "likelihood": run_likelihood, "build-pdfs": run_build_pdfs}[args.command]
        result = runner(args, warnings, defaults)
        out = {"status": "ok", **args.labels, "label": LABEL, "inputs": inputs,
               "defaults_used": defaults, "warnings": warnings, **result}
    except RunFailed as exc:
        out = {"status": "failed", **args.labels, "label": LABEL, "inputs": inputs,
               "defaults_used": defaults, "warnings": warnings, "error": str(exc), **exc.result}
    except InputError as exc:
        out = {"status": "rejected", **rejected_labels(carried, args.status), "inputs": inputs, "error": str(exc)}
    except (OverflowError, ZeroDivisionError, ValueError) as exc:
        out = {"status": "rejected", **rejected_labels(carried, args.status), "inputs": inputs,
               "error": f"numerical range: {exc}"}
    try:
        text = json.dumps(out, indent=2, allow_nan=False)
    except ValueError:
        out = {"status": "rejected", **rejected_labels(carried, args.status), "error": "a result is not finite"}
        text = json.dumps(out, indent=2)
    print(text)
    return exit_code(out["status"])


if __name__ == "__main__":
    raise SystemExit(main())
