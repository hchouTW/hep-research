#!/usr/bin/env python3
"""Position corrections, shower-shape variables and the closure and noise checks of calorimeter clusters, per the Tool
hooks of <plugin root>/skills/hep-detector/references/calorimeter-cluster-reconstruction.md (Relations and Methods there).

Subcommands (energies in GeV, lengths in mm, moments in cell units). Every output carries the run status as
"status" (core/status.py: ok, written, passed, failed, rejected) and the artifact label as "status_label", with every
label carried in "status_labels" (see Labels below):
  shapes         per-cluster variables on a cluster-cells JSON (--clusters, format calo-cluster-cells/1) or on a
                 calo-cluster-product/1, /2 or /3 of the calo-cluster adapter (--product, with --cell-size-mm and the noise
                 from --noise-mev or the adapter's --configuration; MeV and cell units converted, members and sharing
                 fractions carried, kind two-peak read as split).
  derive-scurve  an S-curve table (calo-scurve-table/1) from a scan with independently known impact points
                 (calo-position-scan/1): per (energy, angle) group and bin of the measured in-cell position, the mean of
                 impact minus linear centroid. Its domain in energy and angle is written into the table.
  closure        the closure test on a scan independent of the tuning: linear, log (W0 with its tuning sample id) or
                 scurve (a table derived on another scan); passed, failed or inconclusive, per (energy, angle) group.
  noise-check    random-trigger events against the conditions sigma_noise (per-region RMS) and the rates of |zeta| above
                 S, N and P against a disjoint random-trigger sample (exact Clopper-Pearson interval).
  example        a synthetic calo-cluster-cells/1 document (a template for --clusters), labelled synthetic.

Relations used (sources as cited on the page):
  zeta_i = E_i / sigma_noise,i; seed |zeta| > S, growth > N, boundary > P, S > N >= P   (arXiv:1603.02934 sec. 3.1)
  linear centroid x_c = sum w_i x_i / sum w_i with w_i = E_i                              (arXiv:hep-ex/0209055 sec. 8)
  log weights w_i = max(0, W0 + ln(E_i / E)), E the stated normalising energy: cluster, layer or a fixed NxN array
                                                                     (arXiv:physics/0505127 sec. 3.1; arXiv:1812.11426)
  sigma_uu = sqrt(sum w_i (u_i - u_bar)^2 / sum w_i) over a fixed NxN array, log weights, cell units (arXiv:2012.06888
  sec. 7.1); per-layer linear RMS in mm (arXiv:1711.10981 Methods)
  Z_vertex = (Z1 R2 - Z2 R1) / (R2 - R1) from the barycentres of the first and last layers, z the axis of the frame and
  R = sqrt(x^2 + y^2)                                                                     (arXiv:physics/0505127 sec. 3.2)

Conventions: E_i is the cell energy times its sharing fraction; a cell with E_i <= 0 gets weight 0 (linear and log; counted in
negative_cells). energy_deposited is the sum of E_i; energy_corrected is only what the input states (null otherwise): the
tool applies no energy correction. The position is quoted at a stated layer (--depth-layer, default the layer with the
largest energy) at that layer's energy-weighted depth. Local maxima: cells with zeta > S larger than each of their 8 neighbours
in the same layer. Edge: the seed (largest-E_i cell of the depth layer) within --edge-cells of the grid border or of a crack
(a crack at k lies between indices k-1 and k), when the grid is given; a border counts only along an axis with more than
one cell (a grid without ny, a strip layer or 1D scan, has no y border). Ambiguous: the input associates both a track and a
conversion vertex with the cluster (both objects kept; an analysis picks one). Per-cluster statuses: ok, split, ambiguous,
edge, saturated, insufficient-cells (fewer than --min-cells cells with E_i > 0: moments and log position null),
out-of-range (S-curve asked outside its energy or angle domain: no corrected position).

Closure rule (fixed before the scan is read): at each (energy, angle) group the largest |mean residual| over impact-point
bins (bins of the true in-cell position with at least --min-events-per-bin events) must be below
--max-fraction x --resolution-mm. The uncorrected linear centroid is the negative control, evaluated on the same scan: a group
where the method passes and the control fails is passed; where both pass, inconclusive; where the method fails, failed.
Overall: failed if any group failed, passed if every group passed, inconclusive otherwise. A scan whose sample_id equals the
W0 tuning sample's, or the S-curve table's derivation sample's, is refused (exit 2).

Noise rule: per region, every cell's RMS about its sample mean within --rms-tolerance (relative) of its sigma_noise; per region
and threshold T in (S, N, P), the counts above T in the tested sample (k_rt of n_rt cell readings) and in the disjoint
reference sample (k_ref of n_ref), both with the conditions sigma_noise of the tested file, are compared through the exact
conditional binomial: given k = k_rt + k_ref, the central Clopper-Pearson interval (--cl) of k_rt / k must contain
n_rt / (n_rt + n_ref), the share for equal rates (conservative when the rate is not small); reported also as the interval of the
rate ratio. A rate check needs the expected counts at the pooled rate, n_rt p and n_ref p, each at least --min-expected
(else inconclusive). --gaussian-reference adds 2 [1 - Phi(T)], labelled as a Gaussian assumption and never used for the
status (overlap noise is not Gaussian). Failed if any region fails; inconclusive if none fails and a rate had too few expected
counts; passed otherwise. Equal sample ids are refused (exit 2).

Labels (the Stage D input-label rule; the lists are imported from contracts/validate.py, STICKY_STATUSES,
NOT_OBSERVED_STATUSES and UPGRADED, and core/status.py, ARTIFACT_LABELS, RUN_STATUSES and artifact_labels). Every JSON the run
reads (clusters, product header, configuration, scan, S-curve table, random-trigger files; none names another file)
contributes labels from its "status_label" and "status_labels" (every token an artifact label, else exit 2) and its
"status" (each token an artifact label, or a run status s of the tool that wrote it, which contributes
artifact_labels(s, ()): nothing for ok, passed, written or converged, failed for fail or invalid, unvalidated for
incomplete; a run status after which no artifact may exist, such as rejected or refused, and a token in neither vocabulary
give exit 2). The `label` of a calo-cluster-product/3 header or a calo-cluster-configuration/2 (simulated-unvalidated)
gives unvalidated (and synthetic when it says synthetic, toy or example), and so does the product header's
provenance.producer.label (user-supplied, sticky, is carried as such); the configuration is read for its labels even with
--noise-mev. Key names are case-insensitive; values are a string or a list of strings, split at commas, semicolons and
whitespace, case-insensitive; any other value gives exit 2. The sticky labels among them (failed, unvalidated,
preliminary, synthetic, asimov, user-supplied) are carried into stdout and into every file written (the S-curve table, the
example document): "status_label" is the leading label in the order failed, synthetic, asimov, user-supplied,
preliminary, unvalidated, then the given one; "status_labels" lists them all; "not_observed" is true when synthetic or
asimov is among them. --status (default none; any artifact label) adds a label and never removes one; an upgrading
--status (observed, validated-in-scope) when a sticky label is carried gives exit 2 with nothing written. A non-sticky
input label (observed, validated-in-scope, projection, ...) is never adopted. Without carried labels and --status the label
is unvalidated. A rejection prints status rejected with the labels carried so far (status_label, status_labels,
not_observed) and the error.

Numbers: every float option must be finite (NaN, inf and 1e309 are refused at parsing, exit 2, before any read or write),
and so must every number in an input JSON (NaN, Infinity, overflowing literals: exit 2). Output is strict JSON; a result
or an intermediate (a sum, a squared deviation, a ratio) that is not finite is invalid input (exit 2, nothing written),
never a traceback. --bins (closure, derive-scurve) and an S-curve table's bins are at most MAX_BINS (10000): a larger
value is refused as an option too large (exit 2). A per-cell noise that is not positive after the MeV to GeV conversion
(--noise-mev or noise_sigma_mev below about 2.5e-321 MeV) and a grid with nx or ny below 1 are refused (exit 2); so is a
product whose grid is not an object, whose cells, objects or members are not lists, whose objects are not objects, whose
members are not [channel, fraction] pairs with a fraction in [0, 1], whose channels are not integers in [0, nx ny), or
whose event ids are not the integers 0, 1, ...; and a grid whose cracks_ix or cracks_iy is not a list of integers in
[0, nx] or [0, ny]. So is a product event with two cell rows for one channel, or an object that lists one member channel
twice (refused, exit 2, with the labels read so far; a channel shared by two objects is allowed). Files (--out) are
serialised first, then written to a temporary file in the same folder and moved into place, so a failed run leaves no
file at --out.

Exit codes: 0 done (status ok or written; a check passed, status passed, or was inconclusive, status ok); 1 a check failed
(status failed; or derive-scurve found a bin with too few events: no table written); 2 invalid input (JSON with status
rejected and error_kind invalid-input on stdout).
Run: python3 <plugin root>/skills/hep-detector/scripts/calorimeter_cluster_shapes.py shapes --clusters c.json \
         --seed-threshold 4 --w0 4 --log-norm cluster
     python3 <plugin root>/skills/hep-detector/scripts/calorimeter_cluster_shapes.py closure --scan scan.json --method log \
         --w0 4 --w0-sample tune-1 --resolution-mm 1 --max-fraction 0.2
Standard library plus <plugin root>/core/stats/tail_estimation.py, core/status.py and contracts/validate.py.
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
import os
import re
import stat
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True  # importing core leaves no __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from contracts.validate import NOT_OBSERVED_STATUSES, STICKY_STATUSES, UPGRADED  # noqa: E402
from core.stats.tail_estimation import clopper_pearson  # noqa: E402
from core.status import ARTIFACT_LABELS, RUN_STATUSES, artifact_labels  # noqa: E402

CLUSTERS_FORMAT = "calo-cluster-cells/1"
SCAN_FORMAT = "calo-position-scan/1"
SCURVE_FORMAT = "calo-scurve-table/1"
NOISE_FORMAT = "calo-random-trigger/1"
PRODUCT_FORMATS = ("calo-cluster-product/1", "calo-cluster-product/2", "calo-cluster-product/3")
CLUSTER_FLAGS = ("split", "ambiguous", "edge", "saturated", "insufficient-cells", "out-of-range")
EXIT_FAILED, EXIT_INVALID = 1, 2
MAX_BINS = 10000  # the stated maximum of --bins (closure, derive-scurve) and of an S-curve table's bins
LEAD_ORDER = ("failed", "synthetic", "asimov", "user-supplied", "preliminary", "unvalidated")  # status_label precedence
DECLARED_KEYS = ("status", "status_label", "status_labels")
_TOKEN_SPLIT = re.compile(r"[,;\s]+")
_SYNTHETIC_WORDS = re.compile(r"synthetic|toy|example")
# the messages of an overflow or a NaN conversion (newer Pythons word some math errors "expected a positive input")
_NUMERIC_ERROR = re.compile(r"math domain error|math range error|cannot convert float|out of range"
                            r"|expected a (?:positive|nonnegative|finite)")
_CARRIED = []  # (input, sticky label) pairs met by this run; reset in main()


def _tokens(value, where):
    """A label value: a string or a list of strings, split at commas, semicolons and whitespace, lower-cased."""
    items = [value] if isinstance(value, str) else value if isinstance(value, list) else None
    if items is None or not all(isinstance(x, str) for x in items):
        raise InputError(f"{where}: a label must be a string or a list of strings")
    return [tok.lower() for x in items for tok in _TOKEN_SPLIT.split(x) if tok]


def declared_labels(key, value, where):
    """The labels of a status, status_label or status_labels value. In status_label(s) every token must be an artifact
    label (core.status ARTIFACT_LABELS). In status a token is an artifact label or a run status s (core.status
    RUN_STATUSES) of the tool that wrote the file, which contributes artifact_labels(s, ()): nothing for ok or written,
    failed for fail, unvalidated for incomplete; a run status after which no artifact may exist (rejected, refused, ...)
    is invalid input. A token in neither vocabulary is invalid input, never dropped."""
    out = []
    for tok in _tokens(value, where):
        if tok in ARTIFACT_LABELS:
            out.append(tok)
        elif key == "status" and tok in RUN_STATUSES:
            added = artifact_labels(tok, ())
            if added is None:
                raise InputError(f"{where}: run status {tok!r}: no artifact may exist from such a run")
            out.extend(added)
        else:
            known = list(ARTIFACT_LABELS) + (list(RUN_STATUSES) if key == "status" else [])
            raise InputError(f"{where}: unknown status token {tok!r}; known: {known}")
    return out


def format_labels(value, where):
    """The labels of a format's own label field (the `label` of a calo-cluster-product/3 header or a
    calo-cluster-configuration/2, e.g. simulated-unvalidated): a sticky artifact label is carried as such, an upgrading
    one (observed, validated-in-scope) is never adopted, and any other value gives unvalidated, plus synthetic when it says
    synthetic, toy or example."""
    out = []
    for tok in _tokens(value, where):
        if tok in STICKY_STATUSES:
            out.append(tok)
        elif tok not in UPGRADED:
            out.extend((["synthetic"] if _SYNTHETIC_WORDS.search(tok) else []) + ["unvalidated"])
    return out


def carry_labels(doc, what, format_label=False):
    """Record the sticky labels of an input document: its status, status_label and status_labels (key names
    case-insensitive) and, with format_label, its format's own label field."""
    if not isinstance(doc, dict):
        return
    for raw_key, value in doc.items():
        key = raw_key.lower() if isinstance(raw_key, str) else None
        if key in DECLARED_KEYS:
            labels = declared_labels(key, value, f"{what}.{raw_key}")
        elif key == "label" and format_label:
            labels = format_labels(value, f"{what}.{raw_key}")
        else:
            continue
        for label in labels:
            if label in STICKY_STATUSES and (what, label) not in _CARRIED:
                _CARRIED.append((what, label))


def _ordered(labels):
    labels = list(dict.fromkeys(labels)) or ["unvalidated"]
    lead = [x for x in LEAD_ORDER if x in labels] or labels
    return lead[0], [lead[0]] + [x for x in labels if x != lead[0]]


def output_labels(given):
    """(status_label, status_labels) of this run's output from the carried input labels and --status (None if not given).
    An upgrading --status on an input with a sticky label is invalid input."""
    carried = list(dict.fromkeys(label for _, label in _CARRIED))
    if given in UPGRADED and carried:
        raise InputError(f"--status {given} would upgrade inputs labelled {carried} "
                         f"({', '.join(sorted({w for w, _ in _CARRIED}))}): a sticky label is never removed")
    return _ordered(carried + ([given] if given else []))


def label_fields(labels):
    """status_label, status_labels and not_observed for a list of labels already ordered by _ordered."""
    return {"status_label": labels[0], "status_labels": list(labels),
            "not_observed": any(x in NOT_OBSERVED_STATUSES for x in labels)}


def labelled(out, given):
    """out with status_label, status_labels and not_observed set by output_labels."""
    _, labels = output_labels(given)
    result = dict(out)
    result.update(label_fields(labels))
    return result


def rejection(message):
    """The JSON of a rejected run: status rejected, the labels carried so far, the error."""
    _, labels = _ordered([label for _, label in _CARRIED])
    return dict({"status": "rejected", "ok": False, "error_kind": "invalid-input", "error": message}, **label_fields(labels))


def run_status(check_status):
    """The run status (core/status.py RUN_STATUSES) of a check: passed -> passed (exit 0), failed -> failed (exit 1),
    inconclusive -> ok (exit 0; the verdict stays in check_status)."""
    return {"passed": "passed", "failed": "failed"}.get(check_status, "ok")


class InputError(ValueError):
    """Invalid input: reported as JSON with exit 2."""


def finite_float(text):
    """argparse type: a finite float. NaN, inf and literals that overflow to inf (1e309) are refused at parsing, before any
    input is read or any file written (exit 2, JSON)."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {text!r}")
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError(f"not a finite number: {text!r}")
    return value


class _NonFinite(ValueError):
    """A NaN, Infinity or overflowing number literal in an input JSON."""


def _refuse_constant(name):
    raise _NonFinite(f"non-finite number {name} refused")


def _finite_literal(text):
    value = float(text)
    if not math.isfinite(value):
        raise _NonFinite(f"number {text} is not finite")
    return value


def _finite_int_literal(text):
    value = int(text)
    if abs(value) > sys.float_info.max:  # an integer literal no float can hold (1 followed by 400 zeros)
        raise _NonFinite(f"integer {text[:20]}... is not a finite float (more than the float maximum)")
    return value


def strict_loads(text):
    """json.loads refusing NaN, Infinity and number literals that overflow to inf (Python's json accepts them), float
    and integer alike."""
    return json.loads(text, parse_constant=_refuse_constant, parse_float=_finite_literal, parse_int=_finite_int_literal)


def strict_dumps(doc):
    """Strict JSON text of doc; a non-finite number in it is invalid input (an option or input value out of range)."""
    try:
        return json.dumps(doc, indent=1, allow_nan=False)
    except ValueError:
        raise InputError("a result is not a finite number (an option or input value outside the range this tool can "
                         "represent): nothing written")


def _file_mode(target):
    """The mode a written file gets: the replaced file's, else the umask default of a new file (mkstemp gives 0600)."""
    try:
        return stat.S_IMODE(os.stat(str(target)).st_mode)
    except OSError:
        mask = os.umask(0)
        os.umask(mask)
        return 0o666 & ~mask


def write_atomic(path, doc):
    """Serialise doc strictly first, then write it to a temporary file in the same folder and os.replace it onto path:
    a failed run leaves no partial or new file at path. The file keeps the replaced file's mode (else the umask default)."""
    text = strict_dumps(doc) + "\n"
    target = Path(path)
    mode = _file_mode(target)
    try:
        fd, staging = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".staging")
    except OSError as exc:
        raise InputError(f"{path}: cannot be written ({exc.strerror or exc})")
    try:
        os.chmod(staging, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(staging, str(target))
    except OSError as exc:
        raise InputError(f"{path}: cannot be written ({exc.strerror or exc})")
    finally:
        if os.path.exists(staging):
            os.unlink(staging)


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input. Subparsers inherit it."""

    def error(self, message):
        print(json.dumps(rejection(message), indent=2))
        self.print_usage(sys.stderr)
        self.exit(2, f'{self.prog}: error: {message}\n')


# --- small helpers ------------------------------------------------------------------------------------------------------

def _num(value, where, positive=False, allow_none=False):
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise InputError(f"{where}: not a finite number")
    if positive and value <= 0:
        raise InputError(f"{where}: must be positive")
    return float(value)


def _finite(value, where):
    """An intermediate of the computation (a sum, a squared deviation, a ratio): one that overflows to inf or becomes NaN
    on finite inputs is invalid input (exit 2, nothing written), never a traceback."""
    if value is not None and not math.isfinite(value):
        raise InputError(f"{where} is not a finite number (input values too large for this tool to represent): "
                         "nothing written")
    return value


def _bins_bound(bins):
    """--bins above the stated maximum MAX_BINS is an option too large (exit 2), never a MemoryError."""
    if bins > MAX_BINS:
        raise InputError(f"--bins {bins}: option too large (at most {MAX_BINS})")


def _int(value, where):
    if isinstance(value, bool) or not isinstance(value, int):
        raise InputError(f"{where}: not an integer")
    return value


def _load_json(path, what, format_label=False):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise InputError(f"{what} {path}: cannot be read ({exc.strerror or exc})")
    try:
        doc = strict_loads(text)
    except _NonFinite as exc:
        raise InputError(f"{what} {path}: {exc}")
    except ValueError as exc:
        raise InputError(f"{what} {path}: not JSON ({exc})")
    carry_labels(doc, what, format_label)
    return doc


def _format(doc, expected, what):
    if not isinstance(doc, dict) or doc.get("format") != expected:
        got = doc.get("format") if isinstance(doc, dict) else None
        raise InputError(f"{what}: format {got!r} is not {expected}")


def weighted_mean(values, weights):
    total = _finite(sum(weights), "a sum of weights")
    if total <= 0:
        return None
    return _finite(sum(v * w for v, w in zip(values, weights)) / total, "a weighted mean")


def _log_weight(e, norm, w0):
    ratio = e / norm
    if ratio <= 0:  # E_i / E below the smallest float: ln is far below -W0, the weight is 0
        return 0.0
    return _finite(max(0.0, w0 + math.log(ratio)), "a log weight")


def log_weights(energies, norm, w0):
    """w_i = max(0, W0 + ln(E_i / E)); 0 for E_i <= 0 (arXiv:physics/0505127 eqs. 2-3)."""
    if norm is None or norm <= 0:
        return [0.0 for _ in energies]
    _finite(norm, "the log-weight normalising energy")
    return [_log_weight(e, norm, w0) if e > 0 else 0.0 for e in energies]


def _sq(d):
    """d squared by multiplication (float ** raises OverflowError); an overflow is caught by the finite checks."""
    return d * d


def linear_weights(energies):
    return [e if e > 0 else 0.0 for e in energies]


# --- shapes -------------------------------------------------------------------------------------------------------------

def read_clusters(doc):
    """The calo-cluster-cells/1 input: {format, energy_unit GeV, length_unit mm, grid?, clusters: [...]}."""
    _format(doc, CLUSTERS_FORMAT, "clusters")
    if doc.get("energy_unit") != "GeV" or doc.get("length_unit") != "mm":
        raise InputError("clusters: energy_unit must be GeV and length_unit mm")
    grid = doc.get("grid")
    if grid is not None and not isinstance(grid, dict):
        raise InputError("clusters.grid: an object keyed by layer index")
    clusters = doc.get("clusters")
    if not isinstance(clusters, list):
        raise InputError("clusters.clusters: not a list")
    out = []
    for k, c in enumerate(clusters):
        where = f"clusters[{k}]"
        if not isinstance(c, dict) or not isinstance(c.get("cells"), list) or not c["cells"]:
            raise InputError(f"{where}: needs a non-empty cells list")
        cells = []
        for j, cell in enumerate(c["cells"]):
            at = f"{where}.cells[{j}]"
            if not isinstance(cell, dict):
                raise InputError(f"{at}: not an object")
            fraction = _num(cell.get("fraction", 1.0), f"{at}.fraction")
            if not 0.0 <= fraction <= 1.0:
                raise InputError(f"{at}.fraction: outside [0, 1]")
            cells.append({"id": cell.get("id", j), "layer": _int(cell.get("layer", 0), f"{at}.layer"),
                          "ix": _int(cell.get("ix"), f"{at}.ix"), "iy": _int(cell.get("iy", 0), f"{at}.iy"),
                          "x": _num(cell.get("x"), f"{at}.x"), "y": _num(cell.get("y", 0.0), f"{at}.y"),
                          "z": _num(cell.get("z", 0.0), f"{at}.z"), "energy": _num(cell.get("energy"), f"{at}.energy"),
                          "noise": _num(cell.get("noise"), f"{at}.noise", positive=True),
                          "saturated": bool(cell.get("saturated", False)), "fraction": fraction})
        assoc = c.get("associations") or {}
        if not isinstance(assoc, dict):
            raise InputError(f"{where}.associations: not an object")
        out.append({"id": c.get("id", k), "cells": cells,
                    "energy_corrected": _num(c.get("energy_corrected"), f"{where}.energy_corrected", allow_none=True),
                    "angle_deg": _num(c.get("angle_deg"), f"{where}.angle_deg", allow_none=True),
                    "associations": {"track": bool(assoc.get("track", False)), "conversion": bool(assoc.get("conversion", False))},
                    "forced_split": False, "carried": {}})
    return out, _grid(grid)


def _grid(grid):
    if not grid:
        return None
    out = {}
    for key, g in grid.items():
        try:
            layer = int(key)
        except ValueError:
            raise InputError(f"grid: key {key!r} is not a layer index")
        if not isinstance(g, dict):
            raise InputError(f"grid[{key}]: not an object")
        nx, ny = _int(g.get("nx"), f"grid[{key}].nx"), _int(g.get("ny", 1), f"grid[{key}].ny")
        if nx < 1 or ny < 1:
            raise InputError(f"grid[{key}]: nx and ny must be at least 1 (got nx {nx}, ny {ny})")
        out[layer] = {"nx": nx, "ny": ny, "cracks_ix": _cracks(g, "cracks_ix", nx, f"grid[{key}]"),
                      "cracks_iy": _cracks(g, "cracks_iy", ny, f"grid[{key}]")}
    return out


def _cracks(g, name, n, where):
    """A crack list: integers k in [0, n] (a crack at k lies between indices k-1 and k)."""
    out = []
    for v in _list(g.get(name, []), f"{where}.{name}"):
        k = _int(v, f"{where}.{name}")
        if not 0 <= k <= n:
            raise InputError(f"{where}.{name}: crack {k} is outside [0, {n}]")
        out.append(k)
    return out


def read_product(path, cell_size_mm, noise_mev):
    """A calo-cluster-product/1-3 (JSON Lines: header, events, end line) as clusters; refuses an incomplete product."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise InputError(f"product {path}: cannot be read ({exc.strerror or exc})")
    lines = [line for line in lines if line.strip()]
    docs = []
    for n, line in enumerate(lines):
        try:
            docs.append(strict_loads(line))
        except _NonFinite as exc:
            raise InputError(f"product {path}: {exc}")
        except ValueError as exc:
            raise InputError(f"product {path}: a line is not JSON ({exc})")
        if n == 0 and isinstance(docs[0], dict):  # the header's labels are carried before any later line is parsed
            header = docs[0]
            carry_labels(header, "product", format_label=True)
            producer = header.get("provenance", {}).get("producer") if isinstance(header.get("provenance"), dict) else None
            if isinstance(producer, dict):  # e.g. the user-supplied of a fixture tool's provenance.producer.label
                carry_labels({k: v for k, v in producer.items() if isinstance(k, str) and k.lower() == "label"},
                             "product.provenance.producer", format_label=True)
    if not docs or not isinstance(docs[0], dict):
        raise InputError("product: empty")
    header = docs[0]
    if header.get("format") not in PRODUCT_FORMATS:
        raise InputError(f"product: format {header.get('format')!r} is not one of {PRODUCT_FORMATS}")
    if header.get("energy_unit") != "MeV" or header.get("position_unit") != "cell":
        raise InputError("product: units are not MeV and cell")
    end = docs[-1]
    if not (isinstance(end, dict) and set(end) == {"end", "events"} and end["end"] == header["format"]):
        raise InputError("product: no end line (incomplete product)")
    events = docs[1:-1]
    if end["events"] != len(events) or header.get("events") != len(events):
        raise InputError("product: the event count differs from the header or the end line")
    grid = header.get("grid")
    if not isinstance(grid, dict):
        raise InputError("product.grid: not an object with nx and ny")
    nx, ny = _int(grid.get("nx"), "product.grid.nx"), _int(grid.get("ny"), "product.grid.ny")
    if nx < 1 or ny < 1:
        raise InputError(f"product.grid: nx and ny must be at least 1 (got nx {nx}, ny {ny})")
    noise_gev = noise_mev / 1000.0
    if not noise_gev > 0:
        raise InputError(f"noise {noise_mev!r} MeV is zero after the conversion to GeV (below the smallest float): "
                         "the noise must be positive")
    clusters = []
    for i, ev in enumerate(events):
        if not isinstance(ev, dict) or isinstance(ev.get("event"), bool) or not isinstance(ev.get("event"), int) \
                or ev.get("event") != i:
            raise InputError(f"product: event {i} missing or out of order")
        rows = {}
        for row in _list(ev.get("cells", []), f"product: event {i}: cells"):
            if not isinstance(row, list) or len(row) != 8:
                raise InputError(f"product: event {i}: a cell row does not hold the eight cell fields")
            channel = _channel(row[0], nx * ny, f"product: event {i}: a cell row")
            if channel in rows:
                raise InputError(f"product: event {i}: channel {channel} has more than one cell row")
            rows[channel] = row
        for record in _list(ev.get("objects", []), f"product: event {i}: objects"):
            if not isinstance(record, dict):
                raise InputError(f"product: event {i}: an object is not a JSON object")
            cells, seen = [], set()
            for member in _list(record.get("members", []), f"product: event {i} object {record.get('object')}: members"):
                if not isinstance(member, list) or len(member) != 2:
                    raise InputError(f"product: event {i} object {record.get('object')}: a member is not [channel, fraction]")
                channel, fraction = member
                channel = _channel(channel, nx * ny, f"product: event {i} object {record.get('object')}: a member")
                if channel not in rows:
                    raise InputError(f"product: event {i} object {record.get('object')}: member {channel} has no cell row")
                if channel in seen:
                    raise InputError(f"product: event {i} object {record.get('object')}: member {channel} is listed more "
                                     "than once")
                seen.add(channel)
                row = rows[channel]
                ix, iy = divmod(channel, ny)
                cells.append({"id": channel, "layer": 0, "ix": ix, "iy": iy, "x": (ix + 0.5) * cell_size_mm,
                              "y": (iy + 0.5) * cell_size_mm, "z": 0.0, "energy": _num(row[5], "product cell energy") / 1000.0,
                              "noise": noise_gev, "saturated": row[6] == 1, "fraction": _fraction(fraction, f"product: event {i} member {channel}")})
            if not cells:
                raise InputError(f"product: event {i} object {record.get('object')}: no members")
            clusters.append({"id": f"event-{i}-object-{record.get('object')}", "cells": cells, "energy_corrected": None,
                             "angle_deg": None, "associations": {"track": False, "conversion": False},
                             "forced_split": record.get("kind") == "two-peak",
                             "carried": {"product_kind": record.get("kind"), "product_energy_gev": _num(record.get("energy"), "energy") / 1000.0,
                                         "product_position_cells": [record.get("x"), record.get("y")],
                                         "product_uncertainty_status": record.get("uncertainty_status")}})
    return clusters, {0: {"nx": nx, "ny": ny, "cracks_ix": [], "cracks_iy": []}}, header


def _fraction(value, where):
    fraction = _num(value, f"{where}: fraction")
    if not 0.0 <= fraction <= 1.0:
        raise InputError(f"{where}: fraction {fraction!r} outside [0, 1]")
    return fraction


def _list(value, where):
    if not isinstance(value, list):
        raise InputError(f"{where}: not a list")
    return value


def _channel(value, size, where):
    """A product channel: an integer (not a bool or float) in [0, nx ny)."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value < size:
        raise InputError(f"{where}: channel {value!r} is not an integer in [0, {size}) (nx ny of the grid)")
    return value


def read_scurve(doc):
    _format(doc, SCURVE_FORMAT, "S-curve table")
    for key in ("sample_id", "coordinate", "cell_size_mm", "cell_origin_mm", "bins", "entries"):
        if key not in doc:
            raise InputError(f"S-curve table: no {key}")
    if doc["coordinate"] not in ("x", "y"):
        raise InputError("S-curve table: coordinate must be x or y")
    _num(doc["cell_size_mm"], "S-curve table.cell_size_mm", positive=True)
    _num(doc["cell_origin_mm"], "S-curve table.cell_origin_mm")
    bins = _int(doc["bins"], "S-curve table.bins")
    if not 1 <= bins <= MAX_BINS:
        raise InputError(f"S-curve table.bins: {bins} is outside [1, {MAX_BINS}]")
    if not isinstance(doc["entries"], list):
        raise InputError("S-curve table.entries: not a list")
    for j, e in enumerate(doc["entries"]):
        where = f"S-curve table.entries[{j}]"
        if not isinstance(e, dict):
            raise InputError(f"{where}: not an object")
        for key in ("energy_range", "angle_range_deg"):
            pair = e.get(key)
            if not isinstance(pair, list) or len(pair) != 2:
                raise InputError(f"{where}.{key}: needs [low, high]")
            for v in pair:
                _num(v, f"{where}.{key}")
        corr = e.get("correction_mm")
        if not isinstance(corr, list) or len(corr) != bins:
            raise InputError("S-curve table: an entry does not hold one correction per bin")
        for v in corr:
            _num(v, f"{where}.correction_mm")
    return doc


def in_cell(x, origin, size):
    u = _finite((x - origin) / size, "an in-cell position")
    return u - math.floor(u)


def scurve_entry(table, energy, angle):
    if energy is None or angle is None:
        return None
    for e in table["entries"]:
        (elo, ehi), (alo, ahi) = e["energy_range"], e["angle_range_deg"]
        if elo <= energy <= ehi and alo <= angle <= ahi:
            return e
    return None


def scurve_correct(table, entry, x):
    """x plus the table's correction, interpolated linearly between bin centres of the measured in-cell position."""
    bins, corr = table["bins"], entry["correction_mm"]
    t = in_cell(x, table["cell_origin_mm"], table["cell_size_mm"]) * bins - 0.5
    if t <= 0:
        return x + corr[0]
    if t >= bins - 1:
        return x + corr[-1]
    k = int(math.floor(t))
    f = t - k
    return x + corr[k] * (1 - f) + corr[k + 1] * f


def _around(cells, seed, half):
    return [c for c in cells if abs(c["ix"] - seed["ix"]) <= half and abs(c["iy"] - seed["iy"]) <= half]


def _layer_position(cells, energies, weights):
    if sum(weights) <= 0:
        return None
    return {"x": weighted_mean([c["x"] for c in cells], weights), "y": weighted_mean([c["y"] for c in cells], weights),
            "z": weighted_mean([c["z"] for c in cells], weights)}


def cluster_shapes(cl, grid, opts, table):
    cells = cl["cells"]
    e_of = {id(c): c["energy"] * c["fraction"] for c in cells}
    layers = sorted({c["layer"] for c in cells})
    by_layer = {k: [c for c in cells if c["layer"] == k] for k in layers}
    layer_energy = {k: _finite(sum(e_of[id(c)] for c in by_layer[k]), f"cluster {cl['id']}: the energy of layer {k}")
                    for k in layers}
    deposited = _finite(sum(e_of.values()), f"cluster {cl['id']}: the deposited energy")
    flags = []
    positive = [c for c in cells if e_of[id(c)] > 0]
    insufficient = len(positive) < opts.min_cells
    depth = opts.depth_layer if opts.depth_layer is not None else max(layers, key=lambda k: (layer_energy[k], -k))
    if depth not in by_layer:
        raise InputError(f"cluster {cl['id']}: no cell in the stated depth layer {depth}")
    dcells = by_layer[depth]
    seed = max(dcells, key=lambda c: (e_of[id(c)], -c["ix"], -c["iy"]))
    half = opts.array_size // 2
    array_cells = _around(dcells, seed, half)
    array_energy = sum(e_of[id(c)] for c in array_cells)

    def norm_for(layer):
        if opts.log_norm == "cluster":
            return deposited
        if opts.log_norm == "layer":
            return layer_energy[layer]
        return sum(e_of[id(c)] for c in _around(by_layer[layer], max(by_layer[layer], key=lambda c: e_of[id(c)]), half))

    per_layer = []
    log_positions = {}
    for k in layers:
        lc = by_layer[k]
        if opts.log_norm == "array":
            lseed = max(lc, key=lambda c: (e_of[id(c)], -c["ix"], -c["iy"]))
            lc_log = _around(lc, lseed, half)
        else:
            lc_log = lc
        en = [e_of[id(c)] for c in lc]
        lin = _layer_position(lc, en, linear_weights(en))
        lw = log_weights([e_of[id(c)] for c in lc_log], norm_for(k), opts.w0)
        logp = None if insufficient else _layer_position(lc_log, None, lw)
        log_positions[k] = logp
        lw_lin = linear_weights(en)
        rms = None
        if lin is not None and not insufficient:
            rms = {"x": math.sqrt(weighted_mean([_sq(c["x"] - lin["x"]) for c in lc], lw_lin)),
                   "y": math.sqrt(weighted_mean([_sq(c["y"] - lin["y"]) for c in lc], lw_lin))}
        maxima = 0
        index = {(c["ix"], c["iy"]): e_of[id(c)] for c in lc}
        for c in lc:
            e = e_of[id(c)]
            if e / c["noise"] <= opts.seed_threshold:
                continue
            neighbours = [index.get((c["ix"] + a, c["iy"] + b)) for a in (-1, 0, 1) for b in (-1, 0, 1) if (a, b) != (0, 0)]
            if all(n is None or e > n for n in neighbours):
                maxima += 1
        per_layer.append({"layer": k, "energy_deposited": layer_energy[k], "cells": len(lc), "linear": lin, "log": logp,
                          "rms_mm": rms, "local_maxima": maxima})
    local_maxima = max(p["local_maxima"] for p in per_layer)
    if local_maxima > 1 or cl["forced_split"]:
        flags.append("split")
    if cl["associations"]["track"] and cl["associations"]["conversion"]:
        flags.append("ambiguous")
    edge_checked = grid is not None and depth in grid
    if edge_checked:
        g = grid[depth]
        terms = []  # a border counts only along an axis with more than one cell (a strip layer or 1D scan has ny = 1)
        if g["nx"] > 1:
            terms += [seed["ix"], g["nx"] - 1 - seed["ix"]]
        if g["ny"] > 1:
            terms += [seed["iy"], g["ny"] - 1 - seed["iy"]]
        for k in g["cracks_ix"]:
            terms += [abs(seed["ix"] - (k - 1)), abs(seed["ix"] - k)]
        for k in g["cracks_iy"]:
            terms += [abs(seed["iy"] - (k - 1)), abs(seed["iy"] - k)]
        if terms and min(terms) < opts.edge_cells:
            flags.append("edge")
    if any(c["saturated"] and c["fraction"] > 0 for c in cells):
        flags.append("saturated")
    if insufficient:
        flags.append("insufficient-cells")

    moments = None
    if not insufficient:
        mw = log_weights([e_of[id(c)] for c in array_cells], array_energy,
                         opts.moment_w0 if opts.moment_w0 is not None else opts.w0)
        if sum(mw) > 0:
            ubar = weighted_mean([c["ix"] for c in array_cells], mw)
            vbar = weighted_mean([c["iy"] for c in array_cells], mw)
            moments = {"sigma_uu": math.sqrt(weighted_mean([_sq(c["ix"] - ubar) for c in array_cells], mw)),
                       "sigma_vv": math.sqrt(weighted_mean([_sq(c["iy"] - vbar) for c in array_cells], mw)),
                       "array": f"{opts.array_size}x{opts.array_size}", "layer": depth, "unit": "cell"}
    e_layer = layer_energy[depth]
    core = None
    if e_layer > 0:
        core = {"1x1": e_of[id(seed)] / e_layer, "3x3": sum(e_of[id(c)] for c in _around(dcells, seed, 1)) / e_layer,
                f"{opts.array_size}x{opts.array_size}": array_energy / e_layer, "layer": depth, "of": "depth-layer energy"}
    lin_d = next(p["linear"] for p in per_layer if p["layer"] == depth)
    position = {"depth_layer": depth, "depth_z_mm": lin_d["z"] if lin_d else None,
                "linear": {"x": lin_d["x"], "y": lin_d["y"]} if lin_d else None,
                "log": ({"x": log_positions[depth]["x"], "y": log_positions[depth]["y"]} if log_positions.get(depth) else None),
                "corrected": None}
    if table is not None and lin_d is not None:
        lookup = cl["energy_corrected"] if cl["energy_corrected"] is not None else deposited
        entry = scurve_entry(table, lookup, cl["angle_deg"])
        if entry is None:
            flags.append("out-of-range")
            position["corrected_reason"] = (f"no S-curve entry covers energy {lookup!r} GeV and angle {cl['angle_deg']!r} deg "
                                            "(table domain; a missing angle is outside it)")
        else:
            coord = table["coordinate"]
            corr = dict(position["linear"])
            corr[coord] = scurve_correct(table, entry, lin_d[coord])
            corr.update(method="linear centroid plus S-curve", coordinate=coord, table_sample=table["sample_id"],
                        lookup_energy="energy_corrected" if cl["energy_corrected"] is not None else "energy_deposited")
            position["corrected"] = corr
    pointing = None
    reached = [k for k in layers if log_positions.get(k) is not None]
    if len(reached) >= 2:
        b1, b2 = log_positions[reached[0]], log_positions[reached[-1]]
        d = [b2["x"] - b1["x"], b2["y"] - b1["y"], b2["z"] - b1["z"]]
        length = _finite(math.sqrt(sum(_sq(v) for v in d)), f"cluster {cl['id']}: the pointing length")
        r1 = _finite(math.hypot(b1["x"], b1["y"]), f"cluster {cl['id']}: R of the first barycentre")
        r2 = _finite(math.hypot(b2["x"], b2["y"]), f"cluster {cl['id']}: R of the last barycentre")
        pointing = {"layers": [reached[0], reached[-1]], "barycentres": [b1, b2],
                    "direction": [v / length for v in d] if length > 0 else None,
                    "z_vertex_mm": (b1["z"] * r2 - b2["z"] * r1) / (r2 - r1) if r2 != r1 else None}
    return {"id": cl["id"], "statuses": flags or ["ok"], "energy_deposited": deposited,
            "energy_corrected": cl["energy_corrected"], "cells": len(cells), "negative_cells": sum(1 for v in e_of.values() if v <= 0),
            "position": position, "per_layer": per_layer, "moments": moments, "core_fractions": core,
            "local_maxima": local_maxima, "pointing": pointing, "edge_checked": edge_checked,
            "sharing_fractions": [[c["id"], c["fraction"]] for c in cells], **cl["carried"]}


def cmd_shapes(a):
    if a.array_size < 1 or a.array_size % 2 == 0:
        raise InputError("--array-size must be a positive odd number")
    if a.min_cells < 1 or a.edge_cells < 0:
        raise InputError("--min-cells must be at least 1 and --edge-cells non-negative")
    header = None
    conf = _load_json(a.configuration, "configuration", format_label=True) if a.configuration else None  # read for labels
    if a.clusters:
        clusters, grid = read_clusters(_load_json(a.clusters, "clusters"))
        source = {"format": CLUSTERS_FORMAT, "path": str(a.clusters)}
    else:
        if a.cell_size_mm is None or a.cell_size_mm <= 0:
            raise InputError("--product needs --cell-size-mm (positive): the product's positions are in cell units")
        noise = a.noise_mev
        if noise is None and conf is not None:
            noise = conf.get("noise_sigma_mev") if isinstance(conf, dict) else None
        noise = _num(noise, "noise (--noise-mev or the configuration's noise_sigma_mev)", positive=True)
        clusters, grid, header = read_product(a.product, a.cell_size_mm, noise)
        source = {"format": header["format"], "path": str(a.product), "product_id": header.get("product_id"),
                  "energy_kind": header.get("energy_kind"), "converted": "MeV to GeV; cell units to mm with --cell-size-mm"}
    table = read_scurve(_load_json(a.scurve, "S-curve table")) if a.scurve else None
    results = [cluster_shapes(c, grid, a, table) for c in clusters]
    return 0, labelled({"status": "ok", "status_label": None, "subcommand": "shapes", "input": source, "energy_unit": "GeV", "length_unit": "mm",
               "moment_unit": "cell", "log_weights": {"w0": a.w0, "normalising_energy": a.log_norm,
                                                      "array": f"{a.array_size}x{a.array_size}"},
               "thresholds_noise_units": {"seed": a.seed_threshold}, "s_curve": a.scurve,
               "energy_note": "energy_deposited is the sum of cell energy x sharing fraction; energy_corrected is the input's own "
                              "(this tool applies no energy correction)",
               "clusters": results}, a.status)


# --- scans: derive-scurve and closure -------------------------------------------------------------------------------------

def read_scan(doc):
    _format(doc, SCAN_FORMAT, "scan")
    sid = doc.get("sample_id")
    if not isinstance(sid, str) or not sid:
        raise InputError("scan: needs a sample_id")
    if doc.get("coordinate", "x") not in ("x", "y"):
        raise InputError("scan: coordinate must be x or y")
    size = _num(doc.get("cell_size_mm"), "scan.cell_size_mm", positive=True)
    origin = _num(doc.get("cell_origin_mm", 0.0), "scan.cell_origin_mm")
    events = doc.get("events")
    if not isinstance(events, list) or not events:
        raise InputError("scan: needs events")
    out = []
    for i, ev in enumerate(events):
        if not isinstance(ev, dict) or not isinstance(ev.get("cells"), list) or not ev["cells"]:
            raise InputError(f"scan.events[{i}]: needs cells [[position_mm, energy_GeV], ...]")
        cells = []
        for c in ev["cells"]:
            if not isinstance(c, list) or len(c) != 2:
                raise InputError(f"scan.events[{i}]: a cell is [position_mm, energy_GeV]")
            cells.append((_num(c[0], f"scan.events[{i}] position"), _num(c[1], f"scan.events[{i}] energy")))
        out.append({"energy": _num(ev.get("energy"), f"scan.events[{i}].energy", positive=True),
                    "angle": _num(ev.get("angle_deg", 0.0), f"scan.events[{i}].angle_deg"),
                    "impact": _num(ev.get("impact_mm"), f"scan.events[{i}].impact_mm"), "cells": cells})
    return {"sample_id": sid, "coordinate": doc.get("coordinate", "x"), "size": size, "origin": origin, "events": out}


def scan_linear(cells):
    return weighted_mean([x for x, _ in cells], linear_weights([e for _, e in cells]))


def scan_log(cells, w0):
    en = [e for _, e in cells]
    return weighted_mean([x for x, _ in cells], log_weights(en, sum(linear_weights(en)), w0))


def groups_of(events):
    keys = sorted({(e["energy"], e["angle"]) for e in events})
    return [(k, [e for e in events if (e["energy"], e["angle"]) == k]) for k in keys]


def cmd_derive(a):
    scan = read_scan(_load_json(a.scan, "scan"))
    if a.bins < 2 or a.min_events_per_bin < 1:
        raise InputError("--bins must be at least 2 and --min-events-per-bin at least 1")
    _bins_bound(a.bins)
    if a.energy_tolerance < 0 or a.angle_tolerance_deg < 0:
        raise InputError("--energy-tolerance and --angle-tolerance-deg must be non-negative")
    entries, short = [], []
    for (energy, angle), evs in groups_of(scan["events"]):
        sums, counts = [0.0] * a.bins, [0] * a.bins
        for ev in evs:
            xc = scan_linear(ev["cells"])
            if xc is None:
                raise InputError("scan: an event has no positive energy")
            b = min(int(in_cell(xc, scan["origin"], scan["size"]) * a.bins), a.bins - 1)
            sums[b] += ev["impact"] - xc
            counts[b] += 1
        if min(counts) < a.min_events_per_bin:
            short.append({"energy": energy, "angle_deg": angle, "events_per_bin": counts})
        entries.append({"energy": energy, "angle_deg": angle,
                        "energy_range": [energy * (1 - a.energy_tolerance), energy * (1 + a.energy_tolerance)],
                        "angle_range_deg": [angle - a.angle_tolerance_deg, angle + a.angle_tolerance_deg],
                        "correction_mm": [s / n if n else None for s, n in zip(sums, counts)], "events_per_bin": counts})
    if short:
        return EXIT_FAILED, labelled({"status": "failed", "status_label": None, "subcommand": "derive-scurve", "ok": False,
                                      "reason": f"bins with fewer than {a.min_events_per_bin} events: no table written",
                                      "groups": short}, a.status)
    label, labels = output_labels(a.status)  # before anything is written
    table = {"format": SCURVE_FORMAT, "status": label, **label_fields(labels), "sample_id": scan["sample_id"], "coordinate": scan["coordinate"],
             "cell_size_mm": scan["size"], "cell_origin_mm": scan["origin"], "bins": a.bins,
             "binned_in": "measured in-cell position of the linear centroid", "correction": "impact minus linear centroid, mm",
             "domain": "each entry applies inside its energy_range and angle_range_deg only", "entries": entries}
    result = labelled({"status": "written" if a.out else "ok", "status_label": None, "subcommand": "derive-scurve", "ok": True,
                       "out": a.out, "table": table}, a.status)
    strict_dumps(result)  # the printed result serialises before the table is written
    if a.out:
        write_atomic(a.out, table)
    return 0, result


def max_mean_residual(evs, positions, scan, bins, min_events):
    sums, counts = [0.0] * bins, [0] * bins
    for ev, x in zip(evs, positions):
        b = min(int(in_cell(ev["impact"], scan["origin"], scan["size"]) * bins), bins - 1)
        sums[b] += x - ev["impact"]
        counts[b] += 1
    means = [s / n if n >= min_events else None for s, n in zip(sums, counts)]
    used = [abs(m) for m in means if m is not None]
    return (max(used) if used else None), means, counts


def cmd_closure(a):
    if a.resolution_mm <= 0 or not 0 < a.max_fraction:
        raise InputError("--resolution-mm and --max-fraction must be positive")
    if a.bins < 1 or a.min_events_per_bin < 1:
        raise InputError("--bins and --min-events-per-bin must be at least 1")
    _bins_bound(a.bins)
    scan = read_scan(_load_json(a.scan, "scan"))
    table = None
    if a.method == "log":
        if a.w0 is None or not a.w0_sample:
            raise InputError("--method log needs --w0 and --w0-sample (the id of the sample W0 was tuned on)")
        if a.w0_sample == scan["sample_id"]:
            raise InputError(f"the scan {scan['sample_id']!r} is the W0 tuning sample: the closure needs a separate scan")
    if a.method == "scurve":
        if not a.scurve:
            raise InputError("--method scurve needs --scurve (a table derived on another scan)")
        table = read_scurve(_load_json(a.scurve, "S-curve table"))
        if table["sample_id"] == scan["sample_id"]:
            raise InputError(f"the scan {scan['sample_id']!r} is the S-curve's derivation sample: the closure needs an "
                             "independent scan")
        if table["coordinate"] != scan["coordinate"]:
            raise InputError("the S-curve table and the scan are for different coordinates")
    limit = a.max_fraction * a.resolution_mm
    groups = []
    for (energy, angle), evs in groups_of(scan["events"]):
        control = [scan_linear(ev["cells"]) for ev in evs]
        if any(x is None for x in control):
            raise InputError("scan: an event has no positive energy")
        reason = None
        if a.method == "linear":
            method = control
        elif a.method == "log":
            method = [scan_log(ev["cells"], a.w0) for ev in evs]
        else:
            entry = scurve_entry(table, energy, angle)
            method = None if entry is None else [scurve_correct(table, entry, x) for x in control]
            if entry is None:
                reason = "the S-curve table has no entry for this energy and angle (out-of-range)"
        c_max, c_means, counts = max_mean_residual(evs, control, scan, a.bins, a.min_events_per_bin)
        m_max, m_means = None, None
        if method is not None and all(x is not None for x in method):
            m_max, m_means, _ = max_mean_residual(evs, method, scan, a.bins, a.min_events_per_bin)
        elif method is not None:
            reason = "the method gave no position for an event (every log weight zero)"
        if reason is None and min(counts) < a.min_events_per_bin:
            reason = f"a bin has fewer than {a.min_events_per_bin} events"
        if reason is not None or m_max is None:
            status = "inconclusive"
        elif m_max >= limit:
            status = "failed"
        elif c_max is not None and c_max >= limit:
            status = "passed"
        else:
            status = "inconclusive"
            reason = "the uncorrected linear centroid (the negative control) also passes here"
        groups.append({"energy": energy, "angle_deg": angle, "events": len(evs), "check_status": status, "reason": reason,
                       "max_abs_mean_residual_mm": m_max, "control_max_abs_mean_residual_mm": c_max,
                       "mean_residual_mm": m_means, "control_mean_residual_mm": c_means, "events_per_bin": counts})
    statuses = [g["check_status"] for g in groups]
    overall = "failed" if "failed" in statuses else "passed" if all(s == "passed" for s in statuses) else "inconclusive"
    control_failed = any(g["control_max_abs_mean_residual_mm"] is not None and g["control_max_abs_mean_residual_mm"] >= limit
                         for g in groups)
    return (EXIT_FAILED if overall == "failed" else 0), labelled({
        "status": run_status(overall), "status_label": None, "subcommand": "closure", "check_status": overall, "method": a.method,
        "scan_sample": scan["sample_id"], "w0": a.w0 if a.method == "log" else None,
        "w0_sample": a.w0_sample if a.method == "log" else None, "log_normalising_energy": "cluster (all scan cells)",
        "scurve_sample": table["sample_id"] if table else None, "limit_mm": limit, "resolution_mm": a.resolution_mm,
        "max_fraction": a.max_fraction, "bins": a.bins, "binned_in": "true in-cell impact position",
        "negative_control": {"method": "uncorrected linear centroid", "failed_somewhere": control_failed}, "groups": groups},
        a.status)


# --- noise-check ----------------------------------------------------------------------------------------------------------

def read_noise(doc, what):
    _format(doc, NOISE_FORMAT, what)
    if doc.get("energy_unit") != "GeV":
        raise InputError(f"{what}: energy_unit must be GeV")
    sid = doc.get("sample_id")
    if not isinstance(sid, str) or not sid:
        raise InputError(f"{what}: needs a sample_id")
    cells = doc.get("cells")
    events = doc.get("events")
    if not isinstance(cells, list) or not cells or not isinstance(events, list) or len(events) < 2:
        raise InputError(f"{what}: needs cells and at least two events")
    ids, regions, sigmas = [], [], []
    for j, c in enumerate(cells):
        if not isinstance(c, dict):
            raise InputError(f"{what}.cells[{j}]: not an object")
        ids.append(c.get("id", j))
        regions.append(str(c.get("region", "all")))
        sigmas.append(_num(c.get("sigma_noise"), f"{what}.cells[{j}].sigma_noise", positive=True))
    rows = []
    for i, ev in enumerate(events):
        if not isinstance(ev, list) or len(ev) != len(cells):
            raise InputError(f"{what}.events[{i}]: needs one energy per cell")
        rows.append([_num(v, f"{what}.events[{i}]") for v in ev])
    return {"sample_id": sid, "ids": ids, "regions": regions, "sigmas": sigmas, "events": rows}


def cmd_noise(a):
    s, n, p = a.seed_threshold, a.growth_threshold, a.boundary_threshold
    if not (s > n >= p >= 0):
        raise InputError("thresholds must satisfy S > N >= P >= 0 (noise units)")
    if a.rms_tolerance <= 0 or not 0 < a.cl < 1 or a.min_expected <= 0:
        raise InputError("--rms-tolerance and --min-expected must be positive and --cl in (0, 1)")
    rt = read_noise(_load_json(a.random_trigger, "random-trigger"), "random-trigger")
    ref = read_noise(_load_json(a.reference, "reference"), "reference")
    if rt["sample_id"] == ref["sample_id"]:
        raise InputError("the reference must be a disjoint random-trigger sample: its sample_id equals the tested one's")
    if rt["ids"] != ref["ids"] or rt["regions"] != ref["regions"]:
        raise InputError("the reference must list the same cells, in the same order and regions")
    regions = []
    for region in sorted(set(rt["regions"])):
        idx = [j for j, r in enumerate(rt["regions"]) if r == region]
        ratios = []
        for j in idx:
            vals = [ev[j] for ev in rt["events"]]
            mean = _finite(sum(vals) / len(vals), f"random-trigger: the mean of cell {rt['ids'][j]!r}")
            var = _finite(sum(_sq(v - mean) for v in vals) / len(vals), f"random-trigger: the variance of cell {rt['ids'][j]!r}")
            ratios.append(_finite(math.sqrt(var) / rt["sigmas"][j], f"random-trigger: RMS / sigma_noise of cell {rt['ids'][j]!r}"))
        worst = max(abs(r - 1.0) for r in ratios)
        rms_status = "passed" if worst <= a.rms_tolerance else "failed"
        rates = []
        for name, t in (("S", s), ("N", n), ("P", p)):
            k_rt = sum(1 for ev in rt["events"] for j in idx if abs(ev[j]) / rt["sigmas"][j] > t)
            k_ref = sum(1 for ev in ref["events"] for j in idx if abs(ev[j]) / rt["sigmas"][j] > t)
            n_rt, n_ref = len(rt["events"]) * len(idx), len(ref["events"]) * len(idx)
            k = k_rt + k_ref
            pooled = k / (n_rt + n_ref)
            share = n_rt / (n_rt + n_ref)
            ratio = None
            if min(n_rt, n_ref) * pooled < a.min_expected:
                status = "inconclusive"
            else:
                lo, hi = clopper_pearson(k_rt, k, a.cl)
                status = "passed" if lo <= share <= hi else "failed"
                scale = n_ref / n_rt
                ratio = [lo / (1 - lo) * scale if lo < 1 else None, hi / (1 - hi) * scale if hi < 1 else None]
            row = {"threshold": name, "value": t, "count": k_rt, "trials": n_rt, "rate": k_rt / n_rt, "reference_count": k_ref,
                   "reference_trials": n_ref, "reference_rate": k_ref / n_ref, "expected_count": min(n_rt, n_ref) * pooled,
                   "rate_ratio_interval": ratio, "check_status": status}
            if a.gaussian_reference:
                g = math.erfc(t / math.sqrt(2.0))
                row["gaussian_rate"] = {"value": g, "label": "2 [1 - Phi(T)]: assumes Gaussian noise; not used for the status"}
            rates.append(row)
        statuses = [rms_status] + [r["check_status"] for r in rates]
        status = "failed" if "failed" in statuses else "inconclusive" if "inconclusive" in statuses else "passed"
        regions.append({"region": region, "cells": len(idx), "rms_over_sigma_noise": {"min": min(ratios), "max": max(ratios)},
                        "worst_relative_deviation": worst, "rms_check": rms_status, "rates": rates, "check_status": status})
    statuses = [r["check_status"] for r in regions]
    overall = "failed" if "failed" in statuses else "inconclusive" if "inconclusive" in statuses else "passed"
    return (EXIT_FAILED if overall == "failed" else 0), labelled({
        "status": run_status(overall), "status_label": None, "subcommand": "noise-check", "check_status": overall, "sample": rt["sample_id"],
        "reference_sample": ref["sample_id"], "thresholds_noise_units": {"S": s, "N": n, "P": p}, "cl": a.cl,
        "interval": "central Clopper-Pearson of k_rt given k_rt + k_ref (conditional binomial)", "rms_tolerance": a.rms_tolerance,
        "min_expected": a.min_expected, "rms": "about the sample mean, over events, per cell", "regions": regions}, a.status)


# --- example ----------------------------------------------------------------------------------------------------------

def cmd_example(a):
    """A synthetic calo-cluster-cells/1 document: one 5x5 cluster in layer 0 of an 11x11 grid, 10 mm cells, Gaussian-like
    profile of 1 GeV around (x, y) = (52, 57) mm, noise 0.005 GeV. A template for --clusters; never a detector result."""
    size, cx, cy, width = 10.0, 52.0, 57.0, 8.0
    cells = []
    for ix in range(3, 8):
        for iy in range(3, 8):
            x, y = (ix + 0.5) * size, (iy + 0.5) * size
            e = math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * width ** 2))
            cells.append({"id": f"0-{ix}-{iy}", "layer": 0, "ix": ix, "iy": iy, "x": x, "y": y, "z": 0.0,
                          "energy": round(e, 6), "noise": 0.005})
    total = sum(c["energy"] for c in cells)
    for c in cells:
        c["energy"] = round(c["energy"] / total, 6)
    doc = {"format": CLUSTERS_FORMAT, "status": "synthetic", **label_fields(["synthetic"]), "energy_unit": "GeV", "length_unit": "mm",
           "grid": {"0": {"nx": 11, "ny": 11}}, "clusters": [{"id": "example-1", "cells": cells}]}
    if a.out:
        write_atomic(a.out, doc)
    return 0, {"status": "written" if a.out else "ok", **label_fields(["synthetic"]), "subcommand": "example",
               "out": a.out, "document": doc}


# --- CLI ------------------------------------------------------------------------------------------------------------------

STATUS_HELP = ("artifact label added to the labels carried by the inputs (default: the carried labels, else unvalidated); "
               "observed or validated-in-scope on an input with a sticky label is refused")


def parser():
    ap = JsonArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sh = sub.add_parser("shapes", help="per-cluster position, moments, core fractions, maxima, pointing and statuses")
    src = sh.add_mutually_exclusive_group(required=True)
    src.add_argument("--clusters", help="calo-cluster-cells/1 JSON (GeV, mm)")
    src.add_argument("--product", help="calo-cluster-product/1, /2 or /3 of the calo-cluster adapter")
    sh.add_argument("--cell-size-mm", type=finite_float, help="with --product: the cell width in mm")
    sh.add_argument("--noise-mev", type=finite_float, help="with --product: the per-cell noise in MeV")
    sh.add_argument("--configuration", help="the adapter configuration: with --product its noise_sigma_mev unless --noise-mev; always read for its labels")
    sh.add_argument("--seed-threshold", type=finite_float, required=True, help="S in noise units, for local maxima")
    sh.add_argument("--w0", type=finite_float, required=True, help="W0 of the log weights (tuned for this geometry and layer)")
    sh.add_argument("--log-norm", choices=("cluster", "layer", "array"), required=True,
                    help="the log-weight normalising energy")
    sh.add_argument("--array-size", type=int, default=5, help="fixed NxN array for moments, core and --log-norm array (5)")
    sh.add_argument("--moment-w0", type=finite_float, help="W0 for sigma_uu (default --w0)")
    sh.add_argument("--depth-layer", type=int, help="layer the position is quoted at (default the largest-energy layer)")
    sh.add_argument("--min-cells", type=int, default=2, help="fewer cells with E > 0 is insufficient-cells (2)")
    sh.add_argument("--edge-cells", type=int, default=1, help="seed closer than this to a border or crack is edge (1)")
    sh.add_argument("--scurve", help="calo-scurve-table/1 to correct the linear centroid")
    sh.add_argument("--status", choices=ARTIFACT_LABELS, default=None, help=STATUS_HELP)
    dv = sub.add_parser("derive-scurve", help="S-curve table from a scan with independent impact points")
    dv.add_argument("--scan", required=True, help="calo-position-scan/1")
    dv.add_argument("--bins", type=int, default=20, help="bins of the measured in-cell position (20; at most 10000)")
    dv.add_argument("--min-events-per-bin", type=int, default=10)
    dv.add_argument("--energy-tolerance", type=finite_float, default=0.1, help="relative half-width of an entry's energy domain")
    dv.add_argument("--angle-tolerance-deg", type=finite_float, default=0.5, help="half-width of an entry's angle domain")
    dv.add_argument("--out", help="write the table here")
    dv.add_argument("--status", choices=ARTIFACT_LABELS, default=None, help=STATUS_HELP)
    cl = sub.add_parser("closure", help="closure test with the linear centroid as the negative control")
    cl.add_argument("--scan", required=True, help="calo-position-scan/1, independent of the tuning")
    cl.add_argument("--method", choices=("linear", "log", "scurve"), required=True)
    cl.add_argument("--w0", type=finite_float)
    cl.add_argument("--w0-sample", help="sample_id of the sample W0 was tuned on (must differ from the scan's)")
    cl.add_argument("--scurve", help="calo-scurve-table/1 derived on another scan")
    cl.add_argument("--resolution-mm", type=finite_float, required=True, help="resolution fixed in advance")
    cl.add_argument("--max-fraction", type=finite_float, required=True, help="largest |mean residual| allowed, as a fraction of it")
    cl.add_argument("--bins", type=int, default=10, help="bins of the true in-cell position (10; at most 10000)")
    cl.add_argument("--min-events-per-bin", type=int, default=10)
    cl.add_argument("--status", choices=ARTIFACT_LABELS, default=None, help=STATUS_HELP)
    nc = sub.add_parser("noise-check", help="random-trigger RMS and threshold rates against a disjoint sample")
    nc.add_argument("--random-trigger", required=True, help="calo-random-trigger/1 at the run conditions")
    nc.add_argument("--reference", required=True, help="calo-random-trigger/1, a disjoint sample")
    nc.add_argument("--seed-threshold", type=finite_float, required=True, help="S (noise units)")
    nc.add_argument("--growth-threshold", type=finite_float, required=True, help="N (noise units)")
    nc.add_argument("--boundary-threshold", type=finite_float, required=True, help="P (noise units)")
    nc.add_argument("--rms-tolerance", type=finite_float, required=True, help="relative tolerance of RMS / sigma_noise - 1")
    nc.add_argument("--cl", type=finite_float, default=0.95, help="confidence level of the binomial interval (0.95)")
    nc.add_argument("--min-expected", type=finite_float, default=10.0, help="minimum expected count for a rate check (10)")
    nc.add_argument("--gaussian-reference", action="store_true", help="also report 2 [1 - Phi(T)], labelled")
    nc.add_argument("--status", choices=ARTIFACT_LABELS, default=None, help=STATUS_HELP)
    ex = sub.add_parser("example", help="print (or --out) a synthetic calo-cluster-cells/1 document, a template")
    ex.add_argument("--out", help="also write the document here")
    return ap


def main(argv=None):
    del _CARRIED[:]
    ap = parser()
    a = ap.parse_args(argv)
    handlers = {"shapes": cmd_shapes, "derive-scurve": cmd_derive, "closure": cmd_closure, "noise-check": cmd_noise, "example": cmd_example}
    try:
        code, out = handlers[a.cmd](a)
        text = strict_dumps(out)
    except InputError as exc:
        print(json.dumps(rejection(str(exc)), indent=2))
        return EXIT_INVALID
    except (OverflowError, ValueError) as exc:  # backstop: an overflow or NaN not caught where it was computed
        if not isinstance(exc, OverflowError) and not _NUMERIC_ERROR.search(str(exc)):
            raise
        print(json.dumps(rejection(f"a computed value is not a finite number (input values too large for this tool to represent: "
                                   f"{exc}): nothing written"), indent=2))
        return EXIT_INVALID
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main())
