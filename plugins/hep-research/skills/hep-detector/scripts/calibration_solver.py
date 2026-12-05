#!/usr/bin/env python3
"""In-situ calibration solvers for detector constants: per-channel scales and gains, timing offsets, walk and
effective light speed, with the statuses of the Tool hooks in
<plugin root>/skills/hep-detector/references/in-situ-calibration-methods.md.

Detector constants only. Fitting simulator parameters to data is simcal (hep-statistics); this tool never writes a
simcal-*/1 record or the condition-snapshot/1 export key calibration_result.

Subcommands
- scale: multiplicative constants c_k (resonance peaks, E/p, MIP most probable values, gain equalization).
  --peaks CSV (channel, class, peak, peak_err, entries): peaks fitted upstream (hep-statistics fits,
  calorimeter_resolution.py), one step of relation 2, c_k = x_ref / x_k; or
  --entries CSV (candidate, cluster, channel, class, energy, ref): coupled candidates, relation 2 iterated,
  c_k <- c_k * x_ref / x_fit,k, with x_fit,k the mean of the candidate observable inside a declared window around
  x_ref over the candidates seeded in channel k (the channel of the cluster's largest raw energy). --observable eop:
  x = sum_k c_k e_k / ref (ref the track momentum, x_ref the expected E/p); --observable diphoton: x = m =
  sqrt(ref * E_1 * E_2) (ref = 2 (1 - cos theta), two clusters, x_ref the resonance mass; a candidate enters the
  seed channels of both photons, and relation 2 acts on the mass, which scales as the square root of each seed
  constant, so the step is damped and does not oscillate). Energies of the other channels of a cluster and the other
  photon couple the channels: this is what the iteration resolves.
  --example (instead of --peaks): a built-in SYNTHETIC peaks table (two classes of four channels, peaks near 135,
  peak_err 0.3, 500 entries; invented numbers, no detector) solved as --peaks; status_label is forced to synthetic
  and every writer (--write-snapshot) is refused (exit 2): invented numbers never leave as detector constants.
- timing: per channel, by weighted linear least squares (time_chain convention of adapters/timing-pid:
  t1 = t_raw - o_c, t2 = t1 - a_c / sqrt(A), then propagation):
  single-ended (--ends 1; hits: counter, class, time_ns, t_ref_ns, amplitude, position_cm from the read-out end):
    t - t_ref = o_c + a_c / sqrt(A) + d / v_c   (1/v_c fitted, or --fixed-speed);
  two-ended (--ends 2; hits: counter, class, time_e0_ns, time_e1_ns, amplitude_e0, amplitude_e1, position_cm with
  end 0 at -L/2, length_cm, t_ref_ns unless --reference difference):
    t_e0 - t_ref = o_0 + a_0 / sqrt(A_0) + (x + L/2) / v,  t_e1 - t_ref = o_1 + a_1 / sqrt(A_1) + (L/2 - x) / v;
  with --reference difference only t_e0 - t_e1 = (o_0 - o_1) + a_0 / sqrt(A_0) - a_1 / sqrt(A_1) + 2 x / v is used:
  the counter's common offset is an unconstrained mode, and o_0 = -o_1 = (o_0 - o_1) / 2 is the convention.
  Per-hit uncertainty: a sigma_ns column or --time-sigma.

References (--reference): absolute (a known x_ref, --reference-value; an external t_ref): the per-class scale factor
is fitted. relative (a symmetry class; t_ref from the same system): constants are fixed to mean one (gains) or mean
zero (offsets) per class and each class mode is reported as unconstrained-mode, never fitted.

Conventions: c_k is the multiplicative correction (Q_corr = Q_raw * S_class * c_k), dimensionless, mean one per class;
S_class is the per-class scale factor (absolute reference only, else null). Offsets in ns, walk coefficients in ns
(times sqrt(amplitude unit)), speeds in cm/ns.

Fixed before solving, never defaulted (exit 2 when missing): --min-entries (channels below it are left out of c_k,
listed under insufficient-entries and counted per class), --tolerance (the largest parameter change between
successive iterations, in units of the parameter's statistical uncertainty), --offset-threshold (the largest
remaining offset over its uncertainty, relation 2; for the linear fits the largest gradient component times the
parameter's uncertainty), --target-precision (per class: relative for scales, ns for offsets), --max-iterations
(entries mode). --floor gives the systematic floor per class (without it: floor-not-estimated).

Statuses form a set (status_set): converged or not-converged, plus unconstrained-mode (status_detail names each mode),
insufficient-entries (channels and per-class counts), floor-not-estimated (classes), target-not-met (classes whose
largest per-channel uncertainty, statistical with the floor, or whose scale uncertainty exceeds the target).
converged is reported only after the stopping check passed; never alone while a mode is free.

Writers (only when converged, every channel solved, and no refusal): --write-snapshot (condition-snapshot/1 of g4sim,
rows {cell, gain_factor}, gain_factor = the measured relative response = 1 / (S_class c_k), or 1 / c_k under a
relative reference; checked with core/simulation/conditions.py and contracts/schemas/condition_snapshot.json) and
--write-payloads DIR (timing-payload/1 offset.json, walk.json, propagation.json: origin measured, producer external,
derived_against in chain order). A walk coefficient or a speed that is not positive is refused (exit 1): the payload
format requires both positive.

Input labels (the sticky ones of contracts/validate.py STICKY_STATUSES are carried): a CSV input may declare its
own label in a `status_label`, `status_labels` or `status` column, or a comment `# status_label: X` (`:` or `=`; key
names in any case, `status label` and `status-label` too), or a comment header whose first word is SYNTHETIC or
ASIMOV. A value is split into tokens on commas, semicolons and spaces, any case. Under status_label(s) every token
must be a core.status ARTIFACT_LABELS value. Under `status` a token is a label or a core run status s, which carries
core.status.artifact_labels(s, ()): nothing for ok/passed/converged, failed for fail/not-converged/..., unvalidated
for incomplete, and a rejection (exit 2) for rejected/refused/error/not-run. Any other token is a rejection (exit 2,
nothing written). A sticky input label (failed, unvalidated, preliminary, synthetic, asimov, user-supplied) is
carried; a non-sticky one (observed, ...) is never adopted. --status (default none) is added to the carried labels;
an upgrading one (contracts/validate.py UPGRADED: observed, validated-in-scope) is rejected (exit 2) when a sticky
label is carried. status_label is the first of synthetic, asimov, failed, preliminary, user-supplied, unvalidated;
status_labels lists them all, and not_observed is true when synthetic or asimov is among them. Every written file
carries all of status_labels: the snapshot in its description and source_of_facts (with not_observed), the payloads
(whose keys are fixed) in producer source, prefixed SYNTHETIC, ASIMOV or SYNTHETIC/ASIMOV when not observed.

Output: JSON on stdout (and --out): status, status_set, status_detail, status_label (--status, default unvalidated;
see Input labels), status_labels, not_observed, constants, class_scale, classes, period, chain_position, iterations,
stopping_check, unconstrained_modes, insufficient_entries, conventions, written (path, format, sha256), refusals,
warnings. Exit 0 converged, 1 not-converged or refused, 2 rejected input (core/status.py).
Run: python3 <plugin root>/skills/hep-detector/scripts/calibration_solver.py scale --peaks peaks.csv \\
         --reference absolute --reference-value 135.0 --chain-position "after linearity" --period P1 \\
         --min-entries 100 --tolerance 0.01 --offset-threshold 0.1 --target-precision 0.01 --floor 0.003
Standard library plus core and contracts.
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
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root, also under python3 -I
from contracts.schema import validate as validate_schema  # noqa: E402
from core.simulation import conditions  # noqa: E402
from core.stats._linalg import LinAlgError, jacobi_eigh, solve  # noqa: E402
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.status import (ARTIFACT_LABELS, DEFAULT_LABEL, RUN_STATUSES, add_status_argument,  # noqa: E402
                         artifact_labels, exit_code)

TOOL = "calibration_solver.py"
PAYLOAD_FORMAT = "timing-payload/1"
CHANNEL_MAP_FORMAT = "timing-channel-map/1"
PAYLOAD_UNITS = {"offset": "ns", "walk": "ns", "propagation": "cm/ns"}
# --example: SYNTHETIC peaks (channel, class, peak, peak_err, entries); invented numbers, not a detector's
EXAMPLE_PEAKS = tuple({"channel": str(ch), "class": cls, "peak": str(peak), "peak_err": "0.3", "entries": "500"}
                      for ch, cls, peak in ((0, "A", 133.1), (1, "A", 136.4), (2, "A", 134.8), (3, "A", 135.9),
                                            (4, "B", 139.2), (5, "B", 141.0), (6, "B", 138.5), (7, "B", 140.3)))
NULL_MODE_RATIO = 1e-10  # smallest over largest eigenvalue of a unit-diagonal normal matrix: a null mode below it


class InputError(ValueError):
    """Input the tool cannot use (status rejected, exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "status_label": None, "status_labels": [], "error": message},
                         indent=2))
        self.print_usage(sys.stderr)
        self.exit(exit_code("rejected"), f"{self.prog}: error: {message}\n")


# ---------------------------------------------------------------- input


def _num(text, what: str) -> float:
    try:
        value = float(text)
    except (TypeError, ValueError):
        raise InputError(f"{what}: {text!r} is not a number") from None
    if not math.isfinite(value):
        raise InputError(f"{what}: {text!r} is not finite")
    return value


def _int(text, what: str) -> int:
    try:
        value = int(str(text).strip())
    except (TypeError, ValueError):
        raise InputError(f"{what}: {text!r} is not an integer") from None
    if value < 0:
        raise InputError(f"{what}: {value} is negative")
    return value


LABEL_KEYS = ("status_label", "status_labels", "status")  # an input's own label: a column, or "# status_label: X"
RUN_STATUS_KEY = "status"  # may hold a core run status (ok, fail, ...) as well as a label
HEADER_LABELS = ("synthetic", "asimov")  # a comment header whose first word is one of these carries it
LABEL_PRIORITY = ("synthetic", "asimov", "failed", "preliminary", "user-supplied", "unvalidated")  # status_label


def label_key(name) -> str:
    """A key or column name in canonical form: any case, spaces or hyphens for underscores."""
    return re.sub(r"[\s-]+", "_", str(name).strip().lower())


def label_tokens(value, what: str, key: str = "status_label") -> set:
    """A declared label value split into tokens (commas, semicolons, spaces; any case). Under status_label(s) every
    token must be in core.status ARTIFACT_LABELS. Under `status` a token is a label or a core run status s, which
    carries core.status.artifact_labels(s, ()) and is rejected when that is None (no artifact may exist from such a
    run). Any other token, and a non-string value, is a rejection, never dropped."""
    if not isinstance(value, str):
        raise InputError(f"{what}: declared label {value!r} is not a string")
    labels, unknown, no_artifact = set(), [], []
    for token in (t for t in re.split(r"[,;\s]+", value.lower()) if t):
        if token in ARTIFACT_LABELS:
            labels.add(token)
        elif key == RUN_STATUS_KEY and token in RUN_STATUSES:
            carried = artifact_labels(token, ())
            if carried is None:
                no_artifact.append(token)
            else:
                labels.update(carried)
        else:
            unknown.append(token)
    if unknown:
        raise InputError(f"{what}: declared label {value.strip()!r} has unknown token(s) {unknown}; known labels "
                         f"{list(ARTIFACT_LABELS)}" + (f", or under status a run status {list(RUN_STATUSES)}"
                                                       if key == RUN_STATUS_KEY else ""))
    if no_artifact:
        raise InputError(f"{what}: run status {no_artifact} means no artifact may exist from that run; input refused")
    return labels


def not_observed_marker(labels) -> str:
    """'SYNTHETIC', 'ASIMOV' or 'SYNTHETIC/ASIMOV' when the labels hold a not-observed label, else ''."""
    return "/".join(x.upper() for x in NOT_OBSERVED_STATUSES if x in labels)


def input_labels(comments: list, rows: list, what: str = "input") -> set:
    """Labels an input declares: a status_label/status_labels/status column (any case), a comment `# KEY: X` or
    `# KEY = X`, or a comment header whose first word is SYNTHETIC or ASIMOV (`# SYNTHETIC ...`, `# synthetic: ...`,
    as the hep-detector example CSVs). Each token must be known (label_tokens)."""
    labels = set()
    for line in comments:
        text = line.strip().lstrip("#").strip()
        found = re.match(r"([^:=]*)[:=](.*)$", text)
        if found and label_key(found.group(1)) in LABEL_KEYS:
            labels |= label_tokens(found.group(2), f"{what} comment '{line.strip()}'", label_key(found.group(1)))
        elif text.split(None, 1)[:1] and text.split(None, 1)[0].rstrip(":,;.=").lower() in HEADER_LABELS:
            labels.add(text.split(None, 1)[0].rstrip(":,;.=").lower())
    columns = [c for c in (rows[0] if rows else {}) if c is not None and label_key(c) in LABEL_KEYS]
    for column in columns:
        for i, r in enumerate(rows, start=2):
            labels |= label_tokens(r.get(column) or "", f"{what} row {i} column {column}", label_key(column))
    return labels


def read_csv(path: str, required: tuple, what: str, res=None) -> list:
    try:
        with open(path, newline="", encoding="utf-8") as fh:
            raw = [line for line in fh if line.strip()]
        lines = [line for line in raw if not line.lstrip().startswith("#")]
    except OSError as exc:
        raise InputError(f"{what}: cannot read {path}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise InputError(f"{what}: {path} is not UTF-8 text") from None
    rows = list(csv.DictReader(lines))
    if not rows:
        raise InputError(f"{what}: {path} has no data rows")
    missing = [c for c in required if c not in rows[0]]
    if missing:
        raise InputError(f"{what}: {path} lacks column(s) {missing}; required {list(required)}")
    if res is not None:
        res.input_label(what, input_labels([x for x in raw if x.lstrip().startswith("#")], rows, what))
    return rows


def parse_per_class(specs, what: str, positive: bool = True) -> dict:
    """CLASS=V or V (every class) -> {class or '*': V}."""
    out = {}
    for spec in specs or ():
        key, sep, value = spec.rpartition("=")
        key = key.strip() if sep else "*"
        number = _num(value, what)
        if positive and number <= 0:
            raise InputError(f"{what}: {spec!r} must be positive")
        if number < 0:
            raise InputError(f"{what}: {spec!r} must not be negative")
        if key in out:
            raise InputError(f"{what}: class {key!r} given twice")
        out[key] = number
    return out


def per_class(table: dict, cls: str):
    return table.get(cls, table.get("*"))


def _class_of(classes: dict, channel: int, cls: str) -> None:
    if classes.setdefault(channel, cls) != cls:
        raise InputError(f"channel {channel} is listed in classes {classes[channel]!r} and {cls!r}")


# ---------------------------------------------------------------- linear algebra helpers


def _inverse(matrix, what: str):
    n = len(matrix)
    identity = [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]
    return solve(matrix, identity, error=InputError, what=what)


def null_modes(normal, names) -> list:
    """Directions the residual does not change: eigenvectors of the unit-diagonal normal matrix with eigenvalue below
    NULL_MODE_RATIO times the largest. Each is named by its components over the parameter names."""
    n = len(normal)
    diag = [normal[i][i] for i in range(n)]
    if any(d <= 0 for d in diag):
        return [{"parameters": {names[i]: 1.0}, "eigenvalue_ratio": 0.0} for i in range(n) if diag[i] <= 0]
    s = [math.sqrt(d) for d in diag]
    scaled = [[normal[i][j] / (s[i] * s[j]) for j in range(n)] for i in range(n)]
    values, vectors = jacobi_eigh(scaled)
    top = max(values)
    modes = []
    for k, value in enumerate(values):
        if value < NULL_MODE_RATIO * top:
            comp = {names[i]: round(vectors[i][k], 6) for i in range(n) if abs(vectors[i][k]) > 1e-6}
            modes.append({"parameters": comp, "eigenvalue_ratio": value / top})
    return modes


def linear_fit(rows, names, what: str) -> dict:
    """Weighted least squares over rows (y, design, sigma). Returns theta, covariance, chi2, ndf and the stopping
    check of one more refinement step; or {"null_modes": [...]} when the design leaves a mode free."""
    n = len(names)
    normal = [[0.0] * n for _ in range(n)]
    rhs = [0.0] * n
    for y, design, sigma in rows:
        w = 1.0 / (sigma * sigma)
        for i in range(n):
            rhs[i] += w * design[i] * y
            for j in range(n):
                normal[i][j] += w * design[i] * design[j]
    modes = null_modes(normal, names)
    if modes:
        return {"null_modes": modes}
    cov = _inverse(normal, what)
    theta = [sum(cov[i][j] * rhs[j] for j in range(n)) for i in range(n)]
    sig = [math.sqrt(max(cov[i][i], 0.0)) for i in range(n)]
    grad = [0.0] * n
    chi2 = 0.0
    for y, design, sigma in rows:
        r = y - sum(d * t for d, t in zip(design, theta))
        chi2 += (r / sigma) ** 2
        for i in range(n):
            grad[i] += design[i] * r / (sigma * sigma)
    step = [sum(cov[i][j] * grad[j] for j in range(n)) for i in range(n)]
    return {"theta": theta, "cov": cov, "sigma": sig, "chi2": chi2, "ndf": len(rows) - n,
            "max_change": max(abs(step[i]) / sig[i] for i in range(n)),
            "max_gradient": max(abs(grad[i]) * sig[i] for i in range(n))}


def gauge_mean(values: list, covariance: list):
    """v' = v - mean(v) and its covariance M C M^T, M = I - J/n (the class mode removed)."""
    n = len(values)
    mean = sum(values) / n
    row_mean = [sum(covariance[i][j] for j in range(n)) / n for i in range(n)]
    total = sum(row_mean) / n
    cov = [[covariance[i][j] - row_mean[i] - row_mean[j] + total for j in range(n)] for i in range(n)]
    return [v - mean for v in values], cov


def ratio_normalise(values: list, variances: list):
    """c_k = v_k / mean(v) for independent v_k, with Var(c_k) by linear propagation."""
    n = len(values)
    m = sum(values) / n
    out, var = [], []
    for k in range(n):
        out.append(values[k] / m)
        total = 0.0
        for j in range(n):
            deriv = ((1.0 if j == k else 0.0) / m) - values[k] / (n * m * m)
            total += deriv * deriv * variances[j]
        var.append(total)
    return m, out, var


# ---------------------------------------------------------------- statuses and precision


def resolve_label(args) -> None:
    """The effective label: the sticky labels carried by the inputs (args.carried) with an explicit --status that does
    not upgrade them; the default (unvalidated) only when nothing else applies. Writers follow args.status."""
    labels = set(args.carried)
    if args.status_requested is not None and args.status_requested not in UPGRADED or not labels:
        labels.add(args.status_requested or DEFAULT_LABEL)
    ranked = [x for x in LABEL_PRIORITY if x in labels] + sorted(x for x in labels if x not in LABEL_PRIORITY)
    args.status, args.status_labels = ranked[0], ranked
    args.not_observed = any(x in ranked for x in NOT_OBSERVED_STATUSES)


class Result:
    def __init__(self, args, mode: str):
        self.args = args
        self.doc = {"tool": TOOL, "mode": mode, "status": None, "status_set": [], "status_detail": {},
                    "status_label": args.status,
                    "status_labels": list(args.status_labels), "not_observed": args.not_observed,
                    "period": args.period, "label": "[General method]",
                    "constants": [], "class_scale": {}, "classes": {}, "iterations": 0, "stopping_check": {},
                    "unconstrained_modes": [], "insufficient_entries": {"min_entries": args.min_entries,
                                                                          "channels": [], "per_class": {}},
                    "written": [], "refusals": [], "warnings": []}

    def input_label(self, what: str, labels: set) -> None:
        """Sticky labels of an input survive (finding D5/1): status_label becomes the first of LABEL_PRIORITY among
        them and an explicit --status, status_labels lists them all, and a --status that would upgrade them (observed,
        validated-in-scope) is rejected (exit 2). A non-sticky input label (observed, ...) is never adopted."""
        sticky = {x for x in labels if x in STICKY_STATUSES}
        ignored = sorted(labels - sticky)
        if ignored:
            self.doc["warnings"].append(f"{what}: input label(s) {ignored} not adopted (only the sticky labels "
                                        f"{list(STICKY_STATUSES)} carry over from an input)")
        if not sticky:
            return
        added_labels = sorted(sticky - self.args.carried)
        self.args.carried |= sticky
        resolve_label(self.args)
        self.doc["status_label"], self.doc["status_labels"] = self.args.status, list(self.args.status_labels)
        self.doc["not_observed"] = self.args.not_observed
        if added_labels:
            self.doc["warnings"].append(f"{what}: the input is labelled {added_labels}; status_label {self.args.status}")
        if self.args.status_requested in UPGRADED:
            raise InputError(f"{what}: the input is labelled {sorted(sticky)}; --status {self.args.status_requested} "
                             "would upgrade it (a sticky label survives every handoff)")

    def mode(self, name: str, constraint: str, cls=None) -> None:
        self.doc["unconstrained_modes"].append({"mode": name, "class": cls, "constraint": constraint})

    def finish(self, converged: bool) -> dict:
        d = self.doc
        statuses = ["converged" if converged else "not-converged"]
        detail = {}
        if d["unconstrained_modes"]:
            statuses.append("unconstrained-mode")
            detail["unconstrained-mode"] = [m["mode"] for m in d["unconstrained_modes"]]
        if d["insufficient_entries"]["channels"]:
            statuses.append("insufficient-entries")
            detail["insufficient-entries"] = {"channels": d["insufficient_entries"]["channels"],
                                              "per_class": d["insufficient_entries"]["per_class"]}
        no_floor = sorted(c for c, v in d["classes"].items() if v.get("floor") is None)
        if no_floor:
            statuses.append("floor-not-estimated")
            detail["floor-not-estimated"] = no_floor
        missed = sorted(c for c, v in d["classes"].items() if v.get("target_met") is False)
        if missed:
            statuses.append("target-not-met")
            detail["target-not-met"] = missed
        d["status_set"], d["status_detail"] = statuses, detail
        d["status"] = "converged" if converged else "not-converged"
        if converged and d["refusals"]:
            d["status"] = "refused"
        return d


def class_precision(res: Result, values_by_class: dict, scale_unc: dict, unit: str) -> None:
    """values_by_class: {class: [stat uncertainties per solved channel]}; the per-class summary with the target."""
    for cls in sorted(values_by_class):
        stats = values_by_class[cls]
        target = per_class(res.targets, cls)
        floor = per_class(res.floors, cls)
        stat_max = max(stats) if stats else None
        total_max = None if stat_max is None or floor is None else math.hypot(stat_max, floor)
        worst = [v for v in (total_max if floor is not None else stat_max, scale_unc.get(cls)) if v is not None]
        met = None
        if worst:
            met = (max(worst) <= target) if floor is not None else (False if max(worst) > target else None)
        res.doc["classes"][cls] = {"channels_solved": len(stats), "unit": unit, "target": target, "floor": floor,
                                   "stat_max": stat_max, "total_max": total_max,
                                   "scale_uncertainty": scale_unc.get(cls), "target_met": met}


def check_targets(res: Result, classes: set) -> None:
    missing = sorted(c for c in classes if per_class(res.targets, c) is None)
    if missing:
        raise InputError(f"--target-precision: no target for class(es) {missing} (give CLASS=V or V for all)")
    unknown = sorted(k for k in list(res.targets) + list(res.floors) if k != "*" and k not in classes)
    if unknown:
        raise InputError(f"--target-precision/--floor name unknown class(es) {unknown}")


def insufficient(res: Result, counts: dict, classes: dict) -> set:
    low = sorted(ch for ch, n in counts.items() if n < res.args.min_entries)
    per = {}
    for ch in low:
        per[classes[ch]] = per.get(classes[ch], 0) + 1
    res.doc["insufficient_entries"]["channels"] = low
    res.doc["insufficient_entries"]["per_class"] = per
    return set(low)


# ---------------------------------------------------------------- scale: peaks


def scale_peaks(args, res: Result) -> bool:
    if getattr(args, "example", False):
        rows = [dict(r) for r in EXAMPLE_PEAKS]
        res.doc["warnings"].append("--example: built-in synthetic peaks, not a measurement")
    else:
        rows = read_csv(args.peaks, ("channel", "class", "peak", "peak_err", "entries"), "--peaks", res)
    classes, fitted, counts = {}, {}, {}
    for i, row in enumerate(rows, start=2):
        ch = _int(row["channel"], f"--peaks row {i} channel")
        cls = (row["class"] or "").strip()
        if not cls:
            raise InputError(f"--peaks row {i}: empty class")
        if ch in fitted:
            raise InputError(f"--peaks: channel {ch} listed twice")
        _class_of(classes, ch, cls)
        peak, err = _num(row["peak"], f"--peaks row {i} peak"), _num(row["peak_err"], f"--peaks row {i} peak_err")
        if peak <= 0 or err <= 0:
            raise InputError(f"--peaks row {i}: peak and peak_err must be positive")
        fitted[ch] = (peak, err)
        counts[ch] = _int(row["entries"], f"--peaks row {i} entries")
    check_targets(res, set(classes.values()))
    low = insufficient(res, counts, classes)
    absolute = args.reference == "absolute"
    x_ref = args.reference_value
    stats, scale_unc = {}, {}
    max_change = max_offset = 0.0
    for cls in sorted(set(classes.values())):
        chans = sorted(ch for ch in fitted if classes[ch] == cls and ch not in low)
        stats[cls] = []
        if not chans:
            res.doc["class_scale"][cls] = None
            res.doc["warnings"].append(f"class {cls}: no channel with at least --min-entries entries")
            continue
        inv = [1.0 / fitted[ch][0] for ch in chans]
        inv_var = [(fitted[ch][1] / fitted[ch][0] ** 2) ** 2 for ch in chans]
        mean_inv, c, var = ratio_normalise(inv, inv_var)
        if absolute:
            scale = x_ref * mean_inv
            s_var = (x_ref / len(chans)) ** 2 * sum(inv_var)
            if args.reference_value_err:
                s_var += (scale * args.reference_value_err / x_ref) ** 2
            res.doc["class_scale"][cls] = {"value": scale, "uncertainty": math.sqrt(s_var)}
            scale_unc[cls] = math.sqrt(s_var) / scale
        else:
            scale = None
            res.doc["class_scale"][cls] = None
            res.mode(f"scale of class {cls}", "not fitted: a relative reference fixes constants within the class "
                     "only (mean one); the class scale needs another reference", cls)
        # closure: the corrected peaks against the reference (x_ref, or the common class value 1 / mean(1 / x))
        target_value = x_ref if absolute else 1.0 / mean_inv
        for ch, ck, vk in zip(chans, c, var):
            peak, err = fitted[ch]
            corrected = (scale if absolute else 1.0) * ck * peak
            max_offset = max(max_offset, abs(corrected - target_value) / (corrected * err / peak))
            unc = math.sqrt(vk)
            if unc > 0:  # one more step of relation 2 on the corrected peaks, over the constant's uncertainty
                max_change = max(max_change, abs(ck * (target_value / corrected - 1.0)) / unc)
            stats[cls].append(unc / ck)
            res.doc["constants"].append({"channel": ch, "class": cls, "c": ck, "stat_unc": unc,
                                         "floor": per_class(res.floors, cls), "entries": counts[ch]})
    class_precision(res, stats, scale_unc, "relative")
    res.doc["iterations"] = 1
    passed = max_change < args.tolerance and max_offset < args.offset_threshold
    res.doc["stopping_check"] = {"kind": "closed form (relation 2 applied once to independent fitted peaks)",
                                 "max_change_per_sigma": max_change, "tolerance": args.tolerance,
                                 "max_offset_per_sigma": max_offset, "offset_threshold": args.offset_threshold,
                                 "passed": passed}
    return passed


# ---------------------------------------------------------------- scale: coupled entries


def scale_entries(args, res: Result) -> bool:
    if args.reference != "absolute":
        raise InputError("--entries needs --reference absolute (an expected E/p or a resonance mass)")
    if args.observable is None or args.window is None or args.max_iterations is None:
        raise InputError("--entries needs --observable, --window and --max-iterations (fixed before solving)")
    rows = read_csv(args.entries, ("candidate", "cluster", "channel", "class", "energy", "ref"), "--entries", res)
    classes, cands = {}, {}
    for i, row in enumerate(rows, start=2):
        ch = _int(row["channel"], f"--entries row {i} channel")
        cls = (row["class"] or "").strip()
        if not cls:
            raise InputError(f"--entries row {i}: empty class")
        _class_of(classes, ch, cls)
        energy = _num(row["energy"], f"--entries row {i} energy")
        ref = _num(row["ref"], f"--entries row {i} ref")
        if energy < 0 or ref <= 0:
            raise InputError(f"--entries row {i}: energy must be non-negative and ref positive")
        cand = cands.setdefault(row["candidate"], {"ref": ref, "clusters": {}})
        if cand["ref"] != ref:
            raise InputError(f"--entries: candidate {row['candidate']} has two ref values")
        cluster = cand["clusters"].setdefault(row["cluster"], {})
        if ch in cluster:
            raise InputError(f"--entries: candidate {row['candidate']} cluster {row['cluster']} lists channel {ch} twice")
        cluster[ch] = energy
    want = 1 if args.observable == "eop" else 2
    cand_list = []
    for name, cand in cands.items():
        if len(cand["clusters"]) != want:
            raise InputError(f"--entries: candidate {name} has {len(cand['clusters'])} cluster(s); "
                             f"--observable {args.observable} needs {want}")
        clusters = [sorted(cl.items()) for _, cl in sorted(cand["clusters"].items())]
        if any(sum(e for _, e in cl) <= 0 for cl in clusters):
            raise InputError(f"--entries: candidate {name} has a cluster with no energy")
        seeds = sorted({max(cl, key=lambda p: (p[1], -p[0]))[0] for cl in clusters})
        cand_list.append((cand["ref"], clusters, seeds))
    x_ref = args.reference_value
    channels = sorted(classes)
    counts = {ch: 0 for ch in channels}
    by_seed = {ch: [] for ch in channels}
    for idx, (_, _, seeds) in enumerate(cand_list):
        for s in seeds:
            counts[s] += 1
            by_seed[s].append(idx)
    check_targets(res, set(classes.values()))
    low = insufficient(res, counts, classes)
    solved = [ch for ch in channels if ch not in low]
    c = {ch: 1.0 for ch in channels}

    def observe():
        values = []
        for ref, clusters, _ in cand_list:
            energies = [sum(c[ch] * e for ch, e in cl) for cl in clusters]
            values.append(energies[0] / ref if want == 1 else math.sqrt(ref * energies[0] * energies[1]))
        fits = {}
        for ch in solved:
            inside = [values[i] for i in by_seed[ch] if abs(values[i] - x_ref) < args.window * x_ref]
            if len(inside) < 2:
                return None, ch
            mean = sum(inside) / len(inside)
            sd = math.sqrt(sum((v - mean) ** 2 for v in inside) / (len(inside) - 1))
            fits[ch] = (mean, max(sd, 1e-300) / math.sqrt(len(inside)), len(inside))
        return fits, None

    iterations, converged, max_change, max_offset, prev = 0, False, math.inf, math.inf, None
    fits = None
    while True:
        fits, empty = observe()
        if fits is None:
            res.doc["warnings"].append(f"channel {empty}: fewer than 2 candidates inside the window; stopped")
            break
        max_offset = max(abs(m - x_ref) / s for m, s, _ in fits.values()) if fits else 0.0
        if prev is not None:
            max_change = max(abs(c[ch] - prev[ch]) / (c[ch] * fits[ch][1] / fits[ch][0]) for ch in solved) if solved else 0.0
            if max_change < args.tolerance and max_offset < args.offset_threshold:
                converged = True
                break
        if iterations >= args.max_iterations:
            break
        prev = dict(c)
        for ch in solved:
            c[ch] *= x_ref / fits[ch][0]
        iterations += 1
    res.doc["iterations"] = iterations
    res.doc["stopping_check"] = {"kind": "relation 2 iterated: largest change between successive iterations and "
                                         "largest remaining offset, each over its uncertainty",
                                 "max_change_per_sigma": None if math.isinf(max_change) else max_change,
                                 "tolerance": args.tolerance,
                                 "max_offset_per_sigma": None if math.isinf(max_offset) else max_offset,
                                 "offset_threshold": args.offset_threshold, "max_iterations": args.max_iterations,
                                 "passed": converged}
    stats, scale_unc = {}, {}
    for cls in sorted(set(classes.values())):
        chans = [ch for ch in solved if classes[ch] == cls]
        stats[cls] = []
        if not chans or fits is None:
            res.doc["class_scale"][cls] = None
            continue
        total = [c[ch] for ch in chans]
        rel = [fits[ch][1] / fits[ch][0] for ch in chans]
        scale = sum(total) / len(total)
        s_unc = math.sqrt(sum((t * r) ** 2 for t, r in zip(total, rel))) / len(total)
        if args.reference_value_err:
            s_unc = math.hypot(s_unc, scale * args.reference_value_err / args.reference_value)
        res.doc["class_scale"][cls] = {"value": scale, "uncertainty": s_unc}
        scale_unc[cls] = s_unc / scale
        for ch, t, r in zip(chans, total, rel):
            ck = t / scale
            stats[cls].append(r)
            res.doc["constants"].append({"channel": ch, "class": cls, "c": ck, "stat_unc": ck * r,
                                         "floor": per_class(res.floors, cls), "entries": counts[ch],
                                         "entries_in_window": fits[ch][2]})
    res.doc["warnings"].append("entries mode: per-channel uncertainties from the windowed mean, neighbour coupling "
                               "not propagated (approximate); insufficient channels are held at c = 1")
    class_precision(res, stats, scale_unc, "relative")
    return converged


# ---------------------------------------------------------------- timing


def timing(args, res: Result) -> bool:
    ends = args.ends
    if ends == 1:
        cols = ("counter", "class", "time_ns", "t_ref_ns", "amplitude", "position_cm")
        if args.reference == "difference":
            raise InputError("--reference difference needs two-ended counters (--ends 2)")
    else:
        cols = ("counter", "class", "time_e0_ns", "time_e1_ns", "amplitude_e0", "amplitude_e1", "position_cm",
                "length_cm") + (() if args.reference == "difference" else ("t_ref_ns",))
        if args.fixed_speed is not None:
            raise InputError("--fixed-speed is for single-ended counters")
    rows = read_csv(args.hits, cols, "--hits", res)
    if args.time_sigma is None and "sigma_ns" not in rows[0]:
        raise InputError("--hits: give a sigma_ns column or --time-sigma")
    classes, hits = {}, {}
    for i, row in enumerate(rows, start=2):
        counter = _int(row["counter"], f"--hits row {i} counter")
        cls = (row["class"] or "").strip()
        if not cls:
            raise InputError(f"--hits row {i}: empty class")
        _class_of(classes, counter, cls)
        sigma = args.time_sigma if args.time_sigma is not None else _num(row["sigma_ns"], f"--hits row {i} sigma_ns")
        if sigma <= 0:
            raise InputError(f"--hits row {i}: the time uncertainty must be positive")
        if ends == 1:
            amp = _num(row["amplitude"], f"--hits row {i} amplitude")
            pos = _num(row["position_cm"], f"--hits row {i} position_cm")
            if amp <= 0 or pos < 0:
                raise InputError(f"--hits row {i}: amplitude must be positive and position_cm non-negative")
            dt = _num(row["time_ns"], f"--hits row {i} time_ns") - _num(row["t_ref_ns"], f"--hits row {i} t_ref_ns")
            hits.setdefault(counter, []).append((dt, amp, pos, sigma))
        else:
            a0 = _num(row["amplitude_e0"], f"--hits row {i} amplitude_e0")
            a1 = _num(row["amplitude_e1"], f"--hits row {i} amplitude_e1")
            x = _num(row["position_cm"], f"--hits row {i} position_cm")
            length = _num(row["length_cm"], f"--hits row {i} length_cm")
            if a0 <= 0 or a1 <= 0 or length <= 0 or abs(x) > length / 2:
                raise InputError(f"--hits row {i}: amplitudes and length must be positive, |x| <= L/2")
            t0 = _num(row["time_e0_ns"], f"--hits row {i} time_e0_ns")
            t1 = _num(row["time_e1_ns"], f"--hits row {i} time_e1_ns")
            tref = None if args.reference == "difference" else _num(row["t_ref_ns"], f"--hits row {i} t_ref_ns")
            hits.setdefault(counter, []).append((t0, t1, tref, a0, a1, x, length, sigma))
    check_targets(res, set(classes.values()))
    low = insufficient(res, {k: len(v) for k, v in hits.items()}, classes)
    if ends == 2 and low:  # both channels of a counter are left out
        res.doc["insufficient_entries"]["channels"] = sorted(2 * k + e for k in low for e in (0, 1))
        per = {}
        for k in low:
            per[classes[k]] = per.get(classes[k], 0) + 2
        res.doc["insufficient_entries"]["per_class"] = per
    fits, max_change, max_grad, ok = {}, 0.0, 0.0, True
    for counter in sorted(hits):
        if counter in low:
            continue
        if ends == 1:
            names = ["offset", "walk"] + ([] if args.fixed_speed is not None else ["inv_speed"])
            design_rows = []
            for dt, amp, pos, sigma in hits[counter]:
                y = dt - (pos / args.fixed_speed if args.fixed_speed is not None else 0.0)
                design = [1.0, 1.0 / math.sqrt(amp)] + ([] if args.fixed_speed is not None else [pos])
                design_rows.append((y, design, sigma))
        elif args.reference == "difference":
            names = ["offset_difference", "walk_e0", "walk_e1", "inv_speed"]
            design_rows = [(t0 - t1, [1.0, 1.0 / math.sqrt(a0), -1.0 / math.sqrt(a1), 2.0 * x], math.sqrt(2.0) * s)
                           for t0, t1, _, a0, a1, x, _, s in hits[counter]]
        else:
            names = ["offset_e0", "walk_e0", "offset_e1", "walk_e1", "inv_speed"]
            design_rows = []
            for t0, t1, tref, a0, a1, x, length, s in hits[counter]:
                design_rows.append((t0 - tref, [1.0, 1.0 / math.sqrt(a0), 0.0, 0.0, x + length / 2], s))
                design_rows.append((t1 - tref, [0.0, 0.0, 1.0, 1.0 / math.sqrt(a1), length / 2 - x], s))
        fit = linear_fit(design_rows, names, f"counter {counter} normal matrix")
        if "null_modes" in fit:
            for m in fit["null_modes"]:
                res.mode(f"counter {counter}: " + " + ".join(f"{v:g} {k}" for k, v in m["parameters"].items()),
                         "not determined by these hits (vary amplitude and position, or fix the speed)",
                         classes[counter])
            continue  # the counter's constants stay unsolved; a payload needing them is refused
        fits[counter] = (names, fit)
        max_change, max_grad = max(max_change, fit["max_change"]), max(max_grad, fit["max_gradient"])
    # per channel: offset, walk, speed with uncertainties; offsets in a covariance for the class gauge
    offsets = {}
    for counter, (names, fit) in fits.items():
        th, cov, sg = fit["theta"], fit["cov"], fit["sigma"]
        idx = {n: i for i, n in enumerate(names)}
        if "inv_speed" in idx:
            w, w_err = th[idx["inv_speed"]], sg[idx["inv_speed"]]
            speed = 1.0 / w if w > 0 else None
            speed_err = w_err / (w * w) if w > 0 else None
        else:
            speed, speed_err = args.fixed_speed, 0.0
        per_end = []
        if ends == 1:
            per_end.append((counter, 0, idx["offset"], idx["walk"]))
        elif args.reference == "difference":
            per_end.extend([(2 * counter, 0, None, idx["walk_e0"]), (2 * counter + 1, 1, None, idx["walk_e1"])])
        else:
            per_end.extend([(2 * counter, 0, idx["offset_e0"], idx["walk_e0"]),
                            (2 * counter + 1, 1, idx["offset_e1"], idx["walk_e1"])])
        for channel, end, io, iw in per_end:
            if io is None:  # difference: o_0 = -o_1 = d / 2
                d = th[idx["offset_difference"]]
                offsets[channel] = ((0.5 if end == 0 else -0.5) * d, idx["offset_difference"], counter,
                                    0.5 if end == 0 else -0.5)
            else:
                offsets[channel] = (th[io], io, counter, 1.0)
            res.doc["constants"].append({"channel": channel, "counter": counter, "end": end,
                                         "class": classes[counter], "offset_ns": None, "offset_stat_ns": None,
                                         "walk_ns": th[iw], "walk_stat_ns": sg[iw], "speed_cm_per_ns": speed,
                                         "speed_stat_cm_per_ns": speed_err, "entries": len(hits[counter]),
                                         "chi2": fit["chi2"], "ndf": fit["ndf"]})
        if args.reference == "difference":
            res.mode(f"common offset of counter {counter}", "end-time differences fix o_0 - o_1 only; "
                     "convention o_0 = -o_1; an external t_ref fixes it", classes[counter])
    chans = sorted(offsets)

    def cov_of(a, b):
        _, ia, ca, fa = offsets[a]
        _, ib, cb, fb = offsets[b]
        return fa * fb * fits[ca][1]["cov"][ia][ib] if ca == cb else 0.0

    gauged = {}
    for cls in sorted(set(classes.values())):
        members = [ch for ch in chans if classes[offsets[ch][2]] == cls]
        if not members:
            continue
        values = [offsets[ch][0] for ch in members]
        cov = [[cov_of(a, b) for b in members] for a in members]
        if args.reference == "relative":
            values, cov = gauge_mean(values, cov)
            res.mode(f"common offset of class {cls}", "not fitted: t_ref from the same system fixes offsets within "
                     "the class only (mean zero); an external time reference fixes it", cls)
        for k, ch in enumerate(members):
            gauged[ch] = (values[k], math.sqrt(max(cov[k][k], 0.0)))
    stats = {cls: [] for cls in set(classes.values())}
    for entry in res.doc["constants"]:
        value, err = gauged[entry["channel"]]
        entry["offset_ns"], entry["offset_stat_ns"] = value, err
        entry["floor_ns"] = per_class(res.floors, entry["class"])
        stats[entry["class"]].append(err)
    for cls in stats:
        res.doc["class_scale"][cls] = None
    class_precision(res, stats, {}, "ns")
    res.doc["iterations"] = 1
    passed = ok and max_change < args.tolerance and max_grad < args.offset_threshold
    res.doc["stopping_check"] = {"kind": "linear least squares: one more Gauss-Newton step (change over sigma) and "
                                         "the gradient (component times sigma) at the solution",
                                 "max_change_per_sigma": max_change, "tolerance": args.tolerance,
                                 "max_offset_per_sigma": max_grad, "offset_threshold": args.offset_threshold,
                                 "passed": passed}
    res.counters = sorted(classes)
    return passed


# ---------------------------------------------------------------- writers


def _sha(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def channel_map_identity(counters: int, ends: int) -> str:
    text = (f"{CHANNEL_MAP_FORMAT}\ncounters {counters}\nends {ends}\n"
            "channel = counter * E + end, counter in [0, N), end in [0, E)\n")
    return _sha(text.encode("utf-8"))


def payload_bytes(step: str, values: list, counters: int, ends: int, source: str, against: list, round_) -> bytes:
    doc = {"format": PAYLOAD_FORMAT, "role": "conditions", "step": step, "unit": PAYLOAD_UNITS[step],
           "grid": {"counters": counters, "ends": ends}, "channel_map": channel_map_identity(counters, ends),
           "values": [[c, float(v)] for c, v in enumerate(values)], "origin": "measured",
           "producer": {"kind": "external", "source": source}, "derived_against": list(against),
           "derived_from": None, "round": round_}
    return (json.dumps(doc, sort_keys=True, indent=1, allow_nan=False) + "\n").encode("utf-8")


def write_payloads(args, res: Result) -> None:
    by_channel = {e["channel"]: e for e in res.doc["constants"]}
    counters = (max(res.counters) + 1) if res.counters else 0
    expected = list(range(counters * args.ends))
    if sorted(by_channel) != expected:
        res.doc["refusals"].append(f"--write-payloads: timing-payload/1 needs every channel 0..{len(expected) - 1}; "
                                   f"solved {len(by_channel)}")
        return
    bad = [ch for ch in expected if not (by_channel[ch]["walk_ns"] > 0)]
    bad_v = [ch for ch in expected if not (by_channel[ch]["speed_cm_per_ns"] or 0) > 0]
    if bad or bad_v:
        res.doc["refusals"].append(f"--write-payloads: timing-payload/1 needs positive walk and speed; walk <= 0 for "
                                   f"channels {bad}, speed <= 0 for channels {bad_v}")
        return
    marker = not_observed_marker(args.status_labels)
    source = (f"{marker} input, not observed, not a detector measurement; " if marker else "") + \
        f"{args.source}; {TOOL} reference {args.reference}, period {args.period}, " \
        f"labels {', '.join(args.status_labels)}"
    out = Path(args.write_payloads)
    out.mkdir(parents=True, exist_ok=True)
    against = []
    for step, key in (("offset", "offset_ns"), ("walk", "walk_ns"), ("propagation", "speed_cm_per_ns")):
        content = payload_bytes(step, [by_channel[ch][key] for ch in expected], counters, args.ends, source, against,
                                args.round)
        path = out / f"{step}.json"
        path.write_bytes(content)
        res.doc["written"].append({"path": str(path), "format": PAYLOAD_FORMAT, "step": step, "sha256": _sha(content)})
        against.append(_sha(content))


def write_snapshot(args, res: Result) -> None:
    if res.doc["insufficient_entries"]["channels"]:
        res.doc["refusals"].append("--write-snapshot: channels below --min-entries would take the default gain; "
                                   "no snapshot written")
        return
    fixed = {}
    for spec in args.cell_fixed or ():
        key, sep, value = spec.partition("=")
        if not sep or not key:
            raise InputError(f"--cell-fixed {spec!r}: FIELD=INTEGER")
        fixed[key] = _int(value, f"--cell-fixed {key}")
    if args.cell_field in fixed:
        raise InputError("--cell-fixed repeats --cell-field")
    rows = []
    for e in sorted(res.doc["constants"], key=lambda e: e["channel"]):
        scale = res.doc["class_scale"].get(e["class"])
        total = e["c"] * (scale["value"] if scale else 1.0)
        rows.append({"cell": dict(fixed, **{args.cell_field: e["channel"]}), "gain_factor": 1.0 / total})
    marker = not_observed_marker(args.status_labels)
    kind = f"{marker} test constants (not observed, not a detector measurement)" if marker else \
        "detector gain constants"
    snapshot = {"schema": conditions.SCHEMA, "readout": args.readout, "version": args.snapshot_version,
                "description": f"{kind} from {TOOL} ({res.doc['mode']}), period {args.period}, "
                               f"labels {', '.join(args.status_labels)}",
                "source_of_facts": {"producer": TOOL, "status_label": args.status,
                    "status_labels": list(args.status_labels), "not_observed": args.not_observed,
                                    "period": args.period,
                                    "reference": args.reference, "chain_position": args.chain_position,
                                    "gain_factor": "measured relative response = 1 / (S_class c_k)"
                                    if args.reference == "absolute" else
                                    "relative response within a class = 1 / c_k; class scale not fitted"},
                "time_unit": "ns", "iovs": [{"start_ns": args.iov[0], "end_ns": args.iov[1], "rows": rows}]}
    try:
        conditions.check_snapshot(snapshot, fields=sorted(set(fixed) | {args.cell_field}))
    except conditions.ConditionError as err:
        raise InputError(f"--write-snapshot: {err}") from None
    errors = validate_schema(snapshot, "condition_snapshot.json").errors
    if errors:
        res.doc["refusals"].append(f"--write-snapshot: schema check failed: {[str(e) for e in errors][:3]}")
        return
    content = (json.dumps(snapshot, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    path = Path(args.write_snapshot)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    res.doc["written"].append({"path": str(path), "format": conditions.SCHEMA, "sha256": _sha(content)})


# ---------------------------------------------------------------- CLI


def build_parser() -> argparse.ArgumentParser:
    parser = JsonArgumentParser(prog=TOOL, description=__doc__.split("\n\n")[0],
                                formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p):
        p.add_argument("--period", required=True, help="period label of the constants (echoed)")
        p.add_argument("--min-entries", type=int, required=True, help="minimum entries per channel, fixed before solving")
        p.add_argument("--tolerance", type=float, required=True,
                       help="largest parameter change between successive iterations, over its uncertainty")
        p.add_argument("--offset-threshold", type=float, required=True,
                       help="largest remaining offset (or gradient component) over its uncertainty")
        p.add_argument("--target-precision", action="append", required=True, metavar="[CLASS=]V",
                       help="target per-channel precision per class (relative for scales, ns for offsets)")
        p.add_argument("--floor", action="append", metavar="[CLASS=]V",
                       help="systematic floor per class (same unit); without it: floor-not-estimated")
        p.add_argument("--out", help="also write the JSON report here")
        add_status_argument(p)
        p.set_defaults(status=None)  # None: left at its default (DEFAULT_LABEL), an input's own label may apply

    s = sub.add_parser("scale", help="multiplicative constants c_k (peaks, E/p, MIP MPV, gain equalization)")
    src = s.add_mutually_exclusive_group(required=True)
    src.add_argument("--peaks", help="CSV channel,class,peak,peak_err,entries")
    src.add_argument("--entries", help="CSV candidate,cluster,channel,class,energy,ref")
    src.add_argument("--example", action="store_true", help="built-in synthetic peaks table (label synthetic)")
    s.add_argument("--reference", choices=("absolute", "relative"), required=True)
    s.add_argument("--reference-value", type=float, help="x_ref (absolute): expected peak, E/p or resonance mass")
    s.add_argument("--reference-value-err", type=float, default=0.0, help="uncertainty of x_ref")
    s.add_argument("--chain-position", required=True, help="the constant's position in the correction chain")
    s.add_argument("--observable", choices=("eop", "diphoton"), help="entries mode observable")
    s.add_argument("--window", type=float, help="entries mode: relative half-width of the window around x_ref")
    s.add_argument("--max-iterations", type=int, help="entries mode: iteration limit")
    s.add_argument("--write-snapshot", help="write a g4sim condition-snapshot/1 (gain_factor rows)")
    s.add_argument("--readout", help="snapshot readout name")
    s.add_argument("--cell-field", help="snapshot cell field that holds the channel")
    s.add_argument("--cell-fixed", action="append", metavar="FIELD=INT", help="other cell fields, fixed values")
    s.add_argument("--iov", type=int, nargs=2, metavar=("START_NS", "END_NS"), help="snapshot interval [start, end)")
    s.add_argument("--snapshot-version", default="1", help="snapshot version string")
    common(s)

    t = sub.add_parser("timing", help="per-channel t0, walk and effective speed (timing-payload/1)")
    t.add_argument("--hits", required=True, help="CSV of hits (columns in the module help)")
    t.add_argument("--ends", type=int, choices=(1, 2), required=True, help="1 single-ended, 2 two-ended counters")
    t.add_argument("--reference", choices=("absolute", "relative", "difference"), required=True)
    t.add_argument("--time-sigma", type=float, help="per-hit time uncertainty in ns (else a sigma_ns column)")
    t.add_argument("--fixed-speed", type=float, help="single-ended: a known effective speed in cm/ns, not fitted")
    t.add_argument("--write-payloads", help="folder for offset.json, walk.json, propagation.json (timing-payload/1)")
    t.add_argument("--source", help="producer source text of the payloads (required with --write-payloads)")
    t.add_argument("--round", type=int, help="payload round (default null)")
    common(t)
    return parser


def validate_args(args) -> None:
    if args.min_entries < 1:
        raise InputError("--min-entries must be at least 1")
    for name in ("tolerance", "offset_threshold"):
        v = getattr(args, name)
        if not (math.isfinite(v) and v > 0):
            raise InputError(f"--{name.replace('_', '-')} must be a positive number")
    if args.command == "scale":
        if args.reference == "absolute":
            if args.reference_value is None or not (math.isfinite(args.reference_value) and args.reference_value > 0):
                raise InputError("--reference absolute needs a positive --reference-value")
        elif args.reference_value is not None:
            raise InputError("--reference relative takes no --reference-value (the class mean is the reference)")
        if not (math.isfinite(args.reference_value_err) and args.reference_value_err >= 0):
            raise InputError("--reference-value-err must be non-negative")
        if not args.entries and (args.max_iterations is not None or args.window is not None or args.observable):
            raise InputError("--max-iterations, --window and --observable are for --entries (peaks: one closed step)")
        if args.max_iterations is not None and args.max_iterations < 1:
            raise InputError("--max-iterations must be at least 1")
        if args.window is not None and not (math.isfinite(args.window) and 0 < args.window < 1):
            raise InputError("--window must be in (0, 1)")
        if args.example and args.write_snapshot:
            raise InputError("--example is a built-in synthetic table: --write-snapshot is refused (the snapshot "
                             "would read as detector gain constants)")
        if args.write_snapshot and not (args.readout and args.cell_field and args.iov):
            raise InputError("--write-snapshot needs --readout, --cell-field and --iov")
        if args.iov and args.iov[1] <= args.iov[0]:
            raise InputError("--iov: END_NS must exceed START_NS")
    else:
        if args.write_payloads and not args.source:
            raise InputError("--write-payloads needs --source (the payload producer's source text)")
        if args.round is not None and args.round < 0:
            raise InputError("--round must be a count")
        for name in ("time_sigma", "fixed_speed"):
            v = getattr(args, name)
            if v is not None and not (math.isfinite(v) and v > 0):
                raise InputError(f"--{name.replace('_', '-')} must be positive")


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    args.status_requested, args.carried = args.status, set()
    if getattr(args, "example", False):
        args.carried.add("synthetic")  # invented input: never unvalidated or any stronger label
    resolve_label(args)
    mode = {"scale": "scale-entries" if getattr(args, "entries", None) else "scale-peaks",
            "timing": "timing-single-ended" if getattr(args, "ends", 1) == 1 else "timing-two-ended"}[args.command]
    try:
        if args.carried and args.status_requested in UPGRADED:
            raise InputError(f"--example is synthetic; --status {args.status_requested} would upgrade it")
        validate_args(args)
        res = Result(args, mode)
        res.targets = parse_per_class(args.target_precision, "--target-precision")
        res.floors = parse_per_class(args.floor, "--floor", positive=False)
        res.doc["reference"] = {"kind": args.reference, "value": getattr(args, "reference_value", None),
                                "uncertainty": getattr(args, "reference_value_err", None)}
        res.doc["chain_position"] = getattr(args, "chain_position", None) or "timing chain: offset, walk, propagation"
        if args.command == "scale":
            res.doc["conventions"] = {"c": "multiplicative correction, Q_corr = Q_raw * S_class * c_k; "
                                           "dimensionless, mean one per class",
                                      "class_scale": "S_class, absolute reference only (else null)",
                                      "stat_unc": "absolute uncertainty of c_k; classes[].stat_max relative"}
            converged = (scale_entries if args.entries else scale_peaks)(args, res)
        else:
            res.doc["conventions"] = {"offset_ns": "o_c, t1 = t_raw - o_c; mean zero per class under a relative "
                                                   "reference", "walk_ns": "a_c, t2 = t1 - a_c / sqrt(A)",
                                      "speed_cm_per_ns": "effective speed v; channel = counter * ends + end; "
                                                         "two-ended end 0 at -L/2"}
            converged = timing(args, res)
        wants_write = bool(getattr(args, "write_snapshot", None) or getattr(args, "write_payloads", None))
        if wants_write and not converged:
            res.doc["warnings"].append("not converged: nothing written")
        elif args.command == "scale" and args.write_snapshot:
            write_snapshot(args, res)
        elif args.command == "timing" and args.write_payloads:
            write_payloads(args, res)
        doc = res.finish(converged)
        try:
            text = json.dumps(doc, indent=1, allow_nan=False)
        except ValueError as err:  # a non-finite number in the report
            raise OverflowError(str(err)) from None
    except (InputError, LinAlgError) as err:
        print(json.dumps({"status": "rejected", "status_label": args.status, "status_labels": list(args.status_labels),
                          "error": str(err)}, indent=2))
        return exit_code("rejected")
    except (OverflowError, ZeroDivisionError) as err:  # magnitudes outside double range: no finite result
        print(json.dumps({"status": "rejected", "status_label": args.status, "status_labels": list(args.status_labels),
                          "error": f"input magnitudes give a non-finite result ({err})"}, indent=2))
        return exit_code("rejected")
    if args.out:
        try:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        except OSError as exc:
            print(json.dumps({"status": "rejected", "status_label": args.status,
                              "status_labels": list(args.status_labels), "error": f"--out: {exc.strerror or exc}"},
                             indent=2))
            return exit_code("rejected")
    print(text)
    return exit_code(doc["status"])


if __name__ == "__main__":
    sys.exit(main())
