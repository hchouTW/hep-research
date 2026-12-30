#!/usr/bin/env python3
"""A covariance proposal from declared correlation models, one block per uncertainty source, and a scan of a
correlation length (S3); record-driven builds of a committed covariance set from dataset records.

Purpose: when a source's correlation between bins is not published, its structure is a modelling choice. This tool
builds the matrix from the choice the user states, checks it, and shows how much a fit depends on it; it never
invents a correlation. Every output is labeled [Proposal]; record-driven outputs are also labeled model-supplied.

Method: block_k = D_k R_k D_k with D_k = diag(sigma_k) (absolute, or "relative" x values) and R_k from the model:
  none           R = I (uncorrelated)
  full           R = 1 (fully correlated; the block is the outer product a a^T)
  length         R_ij = exp(-|ln x_i - ln x_j| / length) (correlation decreasing with the log distance; x > 0)
  log10-gauss    R_ij = exp(-0.5 (log10(x_i / x_j) / length)^2), length in decades of x (x > 0); length 0 gives
                 R = I and length "inf" gives R = 1 (the Gaussian kernel of Derome et al. 2019, A&A 627, A158, Eq. 15)
  antisymmetric  R_ij = s_i s_j, s = +1 below the pivot and -1 at or above it (a tilt about a pivot)
  ar1            R_ij = rho^|i - j| (equally spaced bins; |rho| < 1)
  exp-time       R_ij = exp(-|t_i - t_j| / tau) (tau > 0; the time-bin recipe of time-series-inference.md)
  matrix         R given by the user (a correlation matrix, unit diagonal)
The total is the sum of the blocks. Each block and the total are checked for symmetry and positive
semi-definiteness (smallest eigenvalue >= -1e-10 for the matrix scaled to unit diagonal, in any unit); a block that
is not PSD is reported and the run fails (exit 1): nothing is repaired or clipped.
scan: the same build with one source's length (length, log10-gauss or exp-time tau, or ar1 rho) set to each value of
--lengths; with "residuals" in the input, chi2 = r^T C^-1 r is reported per value, so the dependence is seen.

Record-driven builds (dataset, series, set, import-matrix). A dataset record (contracts dataset-record) gives bin
edges, values and one uncertainty column per source, each tagged with a time class under a key ending in
":time_class"; a lengths file gives one log10-gauss length per source name, each with its basis (a source without an
entry is refused, never defaulted). x is the geometric bin centre sqrt(lo hi). Every length is multiplied by one
common scale factor (--scale; 0 and "inf" stay as they are): that factor is the scanned object.
  dataset  one time-integrated table: C = sum over its sources of D R(length x scale) D. A source's length may be a
           split: variance fractions f_k with their own lengths, R = sum_k f_k R(l_k) (Derome's split of the
           acceptance error into a long-range normalisation and a short-range residual; the fractions are a stated
           assumption). --lengths-variant applies a named variant of the lengths file. --exclude leaves sources out of
           C that the fit carries as nuisances: the nominal members keep rigidity_scale in C (length inf), so a fit with
           a rigidity_scale nuisance must use members built without it, or it counts the scale uncertainty twice.
  series   a per-period table (periods under a key ending in ":periods", each with a Bartels rotation number; time
           t = 27 days x rotation, the Bartels definition): bins are (period, bin) pairs, period-major. Sources of
           class statistical enter diagonally; time-dependent sources enter as D (R_T kron R_E) D with
           R_T = exp(-|t - t'| / tau) (tau = --tau-days; 0 gives no cross-period correlation) and R_E their
           log10-gauss length; time-independent sources never enter C: they are returned as nuisances (one shared
           set for all periods, with their energy correlation), to avoid the Peelle bias of a normalization in C.
           With --derive-time-independent a missing time-independent part is derived per bin as
           sqrt(total^2 - sum of time-dependent systematics^2) from the tabulated total (a key ending in
           ":systematic_total"), only where the source states that quadrature rule; a negative difference is refused.
           A source whose time class is not stated is refused. Each nuisance prior is judged like C (H2-1: the
           validator with default tolerances, no warning, and Cholesky), on its energy correlation R_E; with
           --nuisance-basis eigenmodes the prior is the eigenmodes of R_E with eigenvalue >= eigen_fraction_min x the
           largest (the lengths file's nuisance_prior_rule), i.e. diag(kept eigenvalues) on the mode amplitudes.
  set      every member of a manifest (time-integrated tables x scale factors, series x scale factors x tau values,
           third-party matrices committed as validator documents): each is built, checked by
           core/stats/validate_covariance.py with its default tolerances (pass = no error and no warning) and by a
           Cholesky factorization; a fingerprint (n, trace, log det, scaled eigenvalues, condition number) is written
           and, with --fingerprints, compared with a committed one (relative 1e-9). Manifest "variants" add members
           "<record>@<variant>@scale<f>" (a lengths variant and/or excluded sources) and, for series,
           "<record>@<variant>@scale<f>@nuisances", which hold only the time-independent nuisances (C would be the
           base member's): their energy correlation must be a valid correlation matrix. --add-fingerprints adds new
           members to a committed fingerprints file and refuses to change an existing entry. Manifest
           "eigenmode_nuisances" adds "<record>[@<variant>]@scale<f>@nuisances-eigenmodes" members; "superseded" lists
           members (or a part of them, such as the nuisance prior) that fail and are replaced: they stay in the
           fingerprints, are marked, and are reported as excluded instead of failed.
  import-matrix  converts a whitespace-separated n x n matrix file ('#' comments) to a validator document with
           labels from a record's bin edges and the file's sha256; the numbers are not changed.

Assumptions and validity: Gaussian uncertainties; the models are proposals, not measurements of a correlation; the
length or rho comes from the user's argument (detector granularity, run length), and the scan shows its effect.
Lengths taken from one analysis and applied to other tables are an assumption that every record-driven output lists.
dataset and series refuse (exit 2) an asymmetric uncertainty in C: a "<name> (+)" / "<name> (-)" pair, or one
side alone marked "gaussian": false, is never entered as independent symmetric sources. dataset: exclude both sides
(--exclude) and carry the error in the fit; series has no --exclude: give a record without those columns.

Input JSON (build, scan): {"values": [...] (central values, length n; needed for "relative"), "x": [...] (bin
centres, x > 0, for length, log10-gauss and antisymmetric), "times": [...] (for exp-time), "sources": [{"name",
"model", "sigma": number or [n] | "relative": number or [n], "length" | "pivot" | "rho" | "tau" | "correlation":
[[n x n]]}, ...], "residuals": [...] (optional, for scan), "units": "..." (optional)}
Lengths file (dataset, series, set): {"kernel": "log10-gauss", "components": {name: {"length": number or "inf",
"basis": "..."}}, "aliases": {record name: components name}, "assumptions": [...]}
Manifest (set): {"lengths": file, "scale_factors": [...], "tau_corr_days": [...], "time_integrated": [record stem],
"series": [{"record", "derive_time_independent"}], "third_party": [{"id", "file", "dataset_record"}], "variants":
[{"id", "lengths_variant", "exclude", "time_integrated", "series_nuisances"}]}; paths relative to the manifest.
Lengths variants: {"variants": {name: {"components": {source: {"length" | "split": [{"fraction", "length"}],
"basis"}}, "assumptions": [...]}}}.
Output JSON: "status" (ok, failed, rejected, missing-dependency), "status_label", "inputs", "defaults_used", "label"
([Proposal]), "blocks" {name: matrix}, "total", "checks" {name: {min_eigenvalue, psd}}, "total_check"; scan: "scan"
[{length, chi2, min_eigenvalue, logdet}]. --out writes {"labels", "matrix", "kind": "absolute", "units", "blocks"}
for core/stats/validate_covariance.py. dataset and series --out write {"labels", "matrix", "kind", "units",
"covariance_label": "model-supplied", "components" (name, time class, length, in_matrix), "nuisances", "assumptions"}
without blocks (a fully correlated block is rank one on its own); set writes one such file per member and summary.json.
Applicability of dataset (hep-statistics T3; operation dataset of contracts/tool_contracts/build_covariance.json
through core/stats/applicability_table.json; --applicability FILE): "assumption_ledger" lists
components-unique (a source listed twice is refused in dataset only: before T3 it entered C twice; series keeps
summing such a record), time-integrated-components,
components-symmetric, lengths-declared and uncertainties-finite-nonnegative (reject: the refusals above, exit 2) and covariance-valid (fail: validator or Cholesky, exit 1).
Exit codes: 0 ok; 1 a block or the total is not positive semi-definite, or a set member fails validation, Cholesky or
its fingerprint; 2 bad input; 3 NumPy missing, or the applicability declaration of dataset is missing.
Run: python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py build --input sources.json [--out cov.json]
     python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py scan --input sources.json --source NAME
         --lengths 0.1,0.3,1,3
     python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py dataset --record REC.json
         --lengths lengths.json [--scale 1] [--exclude NAME,...] [--lengths-variant NAME] [--out cov.json]
     python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py series --record REC.json
         --lengths lengths.json --tau-days 27 [--scale 1] [--periods br2426,br2427] [--derive-time-independent]
         [--out cov.json]
     python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py set --manifest manifest.json
         --records-dir DIR --out OUTDIR [--members GLOB] [--fingerprints FILE | --write-fingerprints FILE |
         --add-fingerprints FILE]
     python3 <plugin root>/skills/hep-statistics/scripts/build_covariance.py import-matrix --matrix FILE.dat
         --record REC.json --out doc.json [--source-url URL] [--citation TEXT]
Requires NumPy (not needed for --help).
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
import fnmatch
import hashlib
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing plugin packages leaves no __pycache__ (F-10)
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))  # the plugin root
from core.status import add_status_argument, exit_code  # noqa: E402

LABEL = "[Proposal]"
COVARIANCE_LABEL = "model-supplied"
MODELS = ("none", "full", "length", "log10-gauss", "antisymmetric", "ar1", "exp-time", "matrix")
PARAM = {"length": "length", "log10-gauss": "length", "exp-time": "tau", "ar1": "rho", "antisymmetric": "pivot",
         "matrix": "correlation"}
SCANNABLE = ("length", "log10-gauss", "exp-time", "ar1")
NOTE = ("a proposal: the correlation models are stated assumptions, not measured correlations; show the scan or an "
        "alternative model before relying on a fit that uses them")
BARTELS_DAYS = 27.0  # a Bartels rotation is a 27-day interval by definition (hep-theory bartels_rotation.py)
FINGERPRINT_RTOL = 1e-9
ENTRY = "skills/hep-statistics/scripts/build_covariance.py"  # key of the declarations in the applicability table
# time classes of a record's uncertainty columns, by the first words of the tag
TIME_CLASSES = (("statistical", "statistical"), ("time-dependent", "time-dependent"),
                ("time-independent", "time-independent"), ("not-applicable", "time-integrated"))


class InputError(ValueError):
    """A refused input (exit 2)."""


class JsonArgumentParser(argparse.ArgumentParser):
    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


def _vector(np, v, n, name):
    a = np.asarray(v, dtype=float)
    if a.ndim == 0:
        a = np.full(n, float(a))
    if a.shape != (n,) or not np.all(np.isfinite(a)):
        raise InputError(f"{name} must be a finite number or a list of {n} numbers")
    return a


def _scale(np, src, values, n):
    if ("sigma" in src) == ("relative" in src):
        raise InputError(f"source {src.get('name')!r}: give exactly one of sigma (absolute) or relative")
    if "sigma" in src:
        s = _vector(np, src["sigma"], n, f"{src['name']}.sigma")
    else:
        if values is None:
            raise InputError(f"source {src['name']!r}: relative needs values")
        s = _vector(np, src["relative"], n, f"{src['name']}.relative") * values
    if np.any(s < 0):
        raise InputError(f"source {src['name']!r}: uncertainties must be >= 0")
    return s


def _need(np, doc, key, n, src):
    if doc.get(key) is None:
        raise InputError(f"source {src['name']!r} (model {src['model']}) needs {key!r}")
    return _vector(np, doc[key], n, key)


def length_value(v, what="length") -> float:
    """A correlation length: a number >= 0 or the string "inf"."""
    if isinstance(v, str) and v.strip().lower() in ("inf", "infinity"):
        return math.inf
    if isinstance(v, bool) or not isinstance(v, (int, float)) or math.isnan(v) or v < 0:
        raise InputError(f"{what} must be a number >= 0 or \"inf\", got {v!r}")
    return float(v)


def length_json(v: float):
    return "inf" if math.isinf(v) else v


def log10_gauss(np, x, length: float):
    """R_ij = exp(-0.5 (log10(x_i/x_j)/length)^2); length 0: identity, inf: all ones."""
    n = len(x)
    if length == 0:
        return np.eye(n)
    if math.isinf(length):
        return np.ones((n, n))
    lx = np.log10(np.asarray(x, dtype=float))
    d = np.subtract.outer(lx, lx) / length
    return np.exp(-0.5 * d * d)


def time_correlation(np, t, tau: float):
    n = len(t)
    if tau == 0:
        return np.eye(n)
    if math.isinf(tau):
        return np.ones((n, n))
    t = np.asarray(t, dtype=float)
    return np.exp(-np.abs(np.subtract.outer(t, t)) / tau)


PSD_TOL = -1e-10   # smallest eigenvalue accepted for a matrix scaled to unit diagonal (rounding)


def correlation(np, src, doc, n):
    model = src["model"]
    if model == "none":
        return np.eye(n)
    if model == "full":
        return np.ones((n, n))
    p = src.get(PARAM[model])
    if p is None:
        raise InputError(f"source {src['name']!r} (model {model}) needs {PARAM[model]!r}")
    if model == "matrix":
        r = np.asarray(p, dtype=float)
        if r.shape != (n, n) or not np.all(np.isfinite(r)):
            raise InputError(f"source {src['name']!r}: correlation must be a finite {n} x {n} matrix")
        if not np.allclose(np.diag(r), 1.0) or not np.allclose(r, r.T) or np.any(np.abs(r) > 1 + 1e-12):
            raise InputError(f"source {src['name']!r}: correlation must be symmetric, unit-diagonal, |r| <= 1")
        return r
    if model == "log10-gauss":
        x = _need(np, doc, "x", n, src)
        if np.any(x <= 0):
            raise InputError(f"source {src['name']!r}: log10-gauss needs x > 0")
        return log10_gauss(np, x, length_value(p, f"source {src['name']!r} length"))
    p = float(p)
    if not math.isfinite(p):
        raise InputError(f"source {src['name']!r}: {PARAM[model]} must be finite")
    if model == "length":
        x = _need(np, doc, "x", n, src)
        if np.any(x <= 0) or p <= 0:
            raise InputError(f"source {src['name']!r}: length needs x > 0 and length > 0")
        lx = np.log(x)
        return np.exp(-np.abs(np.subtract.outer(lx, lx)) / p)
    if model == "antisymmetric":
        x = _need(np, doc, "x", n, src)
        s = np.where(x < p, 1.0, -1.0)
        return np.outer(s, s)
    if model == "ar1":
        if not -1.0 < p < 1.0:
            raise InputError(f"source {src['name']!r}: rho must lie in (-1, 1)")
        i = np.arange(n)
        return p ** np.abs(np.subtract.outer(i, i))
    t = _need(np, doc, "times", n, src)  # exp-time
    if p <= 0:
        raise InputError(f"source {src['name']!r}: tau must be > 0")
    return np.exp(-np.abs(np.subtract.outer(t, t)) / p)


def _check(np, m, scaled=None):
    """Symmetry and positive semidefiniteness, judged on the matrix scaled to unit diagonal: the size and unit of the
    values do not matter, and a small block (a falling flux) is not hidden behind large entries elsewhere. A point
    without variance must have no covariance either. scaled: m divided by its errors before they are multiplied (the square
    of an error below 1e-162 is 0 in m). min_eigenvalue is that of m itself."""
    if not m.size:
        return {"min_eigenvalue": 0.0, "symmetric": True, "psd": True}
    sym = 0.5 * (m + m.T)
    given, m = m, m if scaled is None else scaled
    d = np.diag(m)
    on = d > 0
    root = np.sqrt(d[on])
    r = m[np.ix_(on, on)] / root[:, None] / root
    symmetric = bool(np.allclose(r, r.T, rtol=0, atol=1e-12))
    low = float(np.linalg.eigvalsh(0.5 * (r + r.T)).min()) if r.size else 0.0
    if not np.all(np.isfinite(given)):
        symmetric = False
    return {"min_eigenvalue": float(np.linalg.eigvalsh(sym).min()), "symmetric": symmetric,
            "psd": bool(symmetric and np.all(d >= 0) and low >= PSD_TOL and not np.any(m[~on]) and not np.any(m[:, ~on]))}


def build(doc: dict, override: dict | None = None) -> dict:
    import numpy as np
    sources = doc.get("sources")
    if not isinstance(sources, list) or not sources:
        raise InputError("give at least one source")
    values = doc.get("values")
    if values is not None:
        values = _vector(np, values, len(values), "values")
    n = len(values) if values is not None else None
    for key in ("x", "times"):
        if n is None and doc.get(key) is not None:
            n = len(doc[key])
    if n is None:
        first = sources[0]
        n = len(first.get("sigma")) if isinstance(first.get("sigma"), list) else None
    if not n:
        raise InputError("cannot tell the number of bins: give values, x or times")
    blocks, checks, names, parts = {}, {}, [], []
    for src in sources:
        if not isinstance(src, dict) or not src.get("name") or src.get("model") not in MODELS:
            raise InputError(f"every source needs a name and a model in {list(MODELS)}")
        if src["name"] in names:
            raise InputError(f"duplicate source name {src['name']!r}")
        names.append(src["name"])
        if override and src["name"] == override["name"]:
            src = dict(src, **{PARAM[src["model"]]: override["value"]})
        s = _scale(np, src, values, n)
        c = correlation(np, src, doc, n)
        b = np.outer(s, s) * c
        parts.append((s, c))
        blocks[src["name"]] = b
        checks[src["name"]] = _check(np, b, c * np.outer(s != 0, s != 0))
    total = sum(blocks.values())
    size = np.hypot.reduce([s for s, _ in parts])
    size = np.where(size > 0, size, 1.0)
    scaled = sum(np.outer(s / size, s / size) * c for s, c in parts)
    return {"n": n, "names": names, "blocks": blocks, "checks": checks, "total": total, "total_check": _check(np, total, scaled)}


def _ok(res) -> bool:
    return all(c["psd"] for c in res["checks"].values()) and res["total_check"]["psd"]


# ----------------------------------------------------------------------------------------------------------------------
# Record-driven builds
# ----------------------------------------------------------------------------------------------------------------------

def ext_get(d: dict, name: str):
    """The value of key `name`, or of a namespaced key '<ns>:name' (a profile's extension field)."""
    hits = [k for k in d if k == name or (":" in k and k.split(":", 1)[1] == name)]
    if len(hits) > 1:
        raise InputError(f"more than one key for {name!r}: {hits}")
    return d[hits[0]] if hits else None


def time_class(tag) -> str:
    if isinstance(tag, str):
        for prefix, cls in TIME_CLASSES:
            if tag.strip().startswith(prefix):
                return cls
    return "not-stated"


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    except ValueError as exc:
        raise InputError(f"{path} is not JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise InputError(f"{path} must hold a JSON object")
    return doc


class Lengths:
    """The lengths file: one log10-gauss length per source name, each with its basis."""

    def __init__(self, doc: dict, origin: str = "", variant: str | None = None):
        if doc.get("kernel") != "log10-gauss":
            raise InputError("the lengths file must declare kernel 'log10-gauss'")
        comps = doc.get("components")
        if not isinstance(comps, dict) or not comps:
            raise InputError("the lengths file needs a 'components' object")
        self.components = {name: self._spec(name, entry) for name, entry in comps.items()}
        self.assumptions = list(doc.get("assumptions") or [])
        self.variant = variant
        if variant:
            v = (doc.get("variants") or {}).get(variant)
            if not isinstance(v, dict) or not isinstance(v.get("components"), dict) or not v["components"]:
                raise InputError(f"the lengths file has no variant {variant!r} with components")
            for name, entry in v["components"].items():
                if name not in self.components:
                    raise InputError(f"variant {variant!r} overrides {name!r}, which has no nominal length")
                self.components[name] = self._spec(f"{variant}/{name}", entry)
            self.assumptions += list(v.get("assumptions") or [])
        self.aliases = dict(doc.get("aliases") or {})
        self.origin = origin

    @staticmethod
    def _spec(name, entry):
        """A length (number or "inf"), or a split: [(variance fraction, length), ...] with fractions summing to 1."""
        if not isinstance(entry, dict) or not entry.get("basis") or ("length" in entry) == ("split" in entry):
            raise InputError(f"lengths entry {name!r} needs its basis and exactly one of length or split")
        if "length" in entry:
            return length_value(entry["length"], f"lengths entry {name!r}")
        parts = entry["split"]
        if not isinstance(parts, list) or len(parts) < 2:
            raise InputError(f"lengths entry {name!r}: split needs at least two parts")
        out = []
        for part in parts:
            fr = part.get("fraction") if isinstance(part, dict) else None
            if isinstance(fr, bool) or not isinstance(fr, (int, float)) or not 0 < fr < 1:
                raise InputError(f"lengths entry {name!r}: every split fraction must lie in (0, 1)")
            out.append((float(fr), length_value(part.get("length"), f"lengths entry {name!r} split length")))
        if abs(sum(fr for fr, _ in out) - 1.0) > 1e-12:
            raise InputError(f"lengths entry {name!r}: split fractions must sum to 1")
        return out

    def key(self, name: str) -> str:
        key = self.aliases.get(name, name)
        if key not in self.components:
            raise InputError(f"no length for source {name!r} in the lengths file {self.origin}; add it with its "
                             "basis (a length is never defaulted)")
        return key

    def nominal(self, name: str):
        return self.components[self.key(name)]


def scaled(length: float, factor: float) -> float:
    return length if length == 0 or math.isinf(length) else length * factor


def scaled_spec(spec, factor: float):
    if isinstance(spec, list):
        return [(fr, scaled(ell, factor)) for fr, ell in spec]
    return scaled(spec, factor)


def spec_json(spec):
    if isinstance(spec, list):
        return [{"fraction": fr, "length": length_json(ell)} for fr, ell in spec]
    return length_json(spec)


def energy_corr(np, x, spec):
    """R_E of a length, or the variance-weighted sum sum_k f_k R(l_k) of a split (each part a Gaussian kernel)."""
    if isinstance(spec, list):
        return sum(fr * log10_gauss(np, x, ell) for fr, ell in spec)
    return log10_gauss(np, x, spec)


def _centres(np, edges, n):
    e = np.asarray(edges, dtype=float)
    if e.shape != (n + 1,) or np.any(e <= 0) or np.any(np.diff(e) <= 0):
        raise InputError(f"bin edges must be {n + 1} increasing positive numbers")
    return np.sqrt(e[:-1] * e[1:])


def _payload(binned: dict, where: str, unique_names: bool = False):
    if not isinstance(binned, dict) or not isinstance(binned.get("values"), list) or not binned["values"]:
        raise InputError(f"{where}: no binned values (a metadata-only record has no covariance to build)")
    n = len(binned["values"])
    comps = []
    for u in binned.get("uncertainties") or []:
        if not isinstance(u, dict) or not u.get("name") or not isinstance(u.get("values"), list):
            raise InputError(f"{where}: every uncertainty needs a name and values")
        if len(u["values"]) != n:
            raise InputError(f"{where}: uncertainty {u['name']!r} has {len(u['values'])} values for {n} bins")
        # dataset only (user decision 2026-12-18, A4 #8): series and modulation_series_fit keep their behaviour
        if unique_names and any(c["name"] == u["name"] for c in comps):
            raise InputError(f"{where}: uncertainty {u['name']!r} is listed twice: C would count it twice (a fully "
                             "correlated copy); give each source once (hep-statistics T3, components-unique)")
        comps.append({"name": u["name"], "kind": u.get("kind"), "values": [float(v) for v in u["values"]],
                      "time_class": time_class(ext_get(u, "time_class")),
                      "time_class_tag": ext_get(u, "time_class"), "gaussian": u.get("gaussian")})
    if not comps:
        raise InputError(f"{where}: no uncertainty columns")
    return n, comps


def _refuse_asymmetric_sides(comps, exclude=(), remedy="exclude both sides (--exclude) and carry the asymmetric "
                             "error in the fit"):
    """An asymmetric error is one source: a "<name> (+)" / "<name> (-)" pair (whatever its gaussian flag), or one side
    alone marked gaussian false, is never entered in C as independent symmetric sources. A pair passes only when both
    sides are excluded (excluding one would let the other enter C as a symmetric source); a lone side when excluded.
    The rule is hep_statistics.formats.asymmetric_pairs'."""
    sides = {}
    for c in comps:
        m = re.fullmatch(r"(.*) \(([+-])\)", c["name"])
        if m:
            sides.setdefault(m.group(1), {})[m.group(2)] = c
    for base, pair in sides.items():
        if all(c["name"] in exclude for c in pair.values()):
            continue
        if len(pair) == 2:
            raise InputError(f"components {base + ' (+)'!r} and {base + ' (-)'!r} are the two sides of one asymmetric "
                             "uncertainty: C would count them as two independent symmetric sources; nothing is "
                             f"symmetrized here: {remedy}")
        (c,) = pair.values()
        if c.get("gaussian") is False:
            raise InputError(f"component {c['name']!r} is one side of a non-Gaussian asymmetric uncertainty: C would "
                             f"treat it as a symmetric source; nothing is symmetrized here: {remedy}")


def _labels(edges, prefix=""):
    return [f"{prefix}{lo:g}-{hi:g}" for lo, hi in zip(edges[:-1], edges[1:])]


def _units(unit) -> str:
    return f"({unit})^2" if unit and unit != "1" else "1"


def build_dataset(record: dict, lengths: Lengths, factor: float = 1.0, exclude=()) -> dict:
    """C for one time-integrated table (the record's top-level binned payload)."""
    import numpy as np
    ext = record.get("extension") or {}
    binned = ext.get("data")
    n, comps = _payload(binned, "record", unique_names=True)
    if not isinstance(binned.get("edges"), list):
        raise InputError("record: the binned payload needs bin edges")
    x = _centres(np, binned["edges"], n)
    edges = [float(v) for v in binned["edges"]]
    total = np.zeros((n, n))
    tags, excluded = [], []
    _refuse_asymmetric_sides(comps, exclude)
    for c in comps:
        if c["time_class"] not in ("statistical", "time-integrated"):
            raise InputError(f"component {c['name']!r} has time class {c['time_class_tag']!r}: a time-integrated "
                             "build takes statistical and one-period components only (use series)")
        ell0 = lengths.nominal(c["name"])
        ell = scaled_spec(ell0, factor)
        if c["name"] in exclude:
            excluded.append({"name": c["name"], "time_class": c["time_class"], "in_matrix": False,
                             "reason": "excluded by the caller (carried as a nuisance in the fit)"})
            continue
        s = np.asarray(c["values"])
        if np.any(s < 0) or not np.all(np.isfinite(s)):
            raise InputError(f"component {c['name']!r}: uncertainties must be finite and >= 0")
        total += np.outer(s, s) * energy_corr(np, x, ell)
        tags.append({"name": c["name"], "kind": c["kind"], "time_class": c["time_class"],
                     "lengths_key": lengths.key(c["name"]), "length_nominal": spec_json(ell0),
                     "length": spec_json(ell), "in_matrix": True})
    unknown = set(exclude) - {c["name"] for c in comps}
    if unknown:
        raise InputError(f"--exclude names no component of this record: {sorted(unknown)}")
    return {"labels": _labels(edges), "matrix": total, "kind": "absolute", "units": _units(binned.get("unit")),
            "components": tags + excluded, "nuisances": [], "scale_factor": factor, "tau_corr_days": None}


def build_series(record: dict, lengths: Lengths, tau_days: float, factor: float = 1.0, periods=None,
                 derive_time_independent: bool = False, nuisances_only: bool = False) -> dict:
    """C_stat + C_tdep(tau) over (period, bin) pairs of a per-period table; time-independent parts as nuisances.
    nuisances_only: the nuisances alone (matrix None), for members that change only a nuisance's energy length."""
    import numpy as np
    ext = record.get("extension") or {}
    plist = ext_get(ext, "periods")
    if not isinstance(plist, list) or not plist:
        raise InputError("the record has no per-period payload (a key ending in ':periods')")
    if periods:
        want = list(periods)
        plist = [p for p in plist if p.get("period") in want]
        missing = sorted(set(want) - {p.get("period") for p in plist})
        if missing:
            raise InputError(f"--periods names periods not in the record: {missing}")
    n, ref_comps = _payload(plist[0].get("data"), f"period {plist[0].get('period')}")
    edges = [float(v) for v in plist[0]["data"]["edges"]]
    x = _centres(np, edges, n)
    names = [c["name"] for c in ref_comps]
    times, labels, sig = [], [], {name: [] for name in names}
    total_sys, unit = [], plist[0]["data"].get("unit")
    for p in plist:
        where = f"period {p.get('period')}"
        pn, comps = _payload(p.get("data"), where)
        if pn != n or [float(v) for v in p["data"]["edges"]] != edges or [c["name"] for c in comps] != names:
            raise InputError(f"{where}: the binning or the uncertainty columns differ from the first period")
        if [c["time_class"] for c in comps] != [c["time_class"] for c in ref_comps]:
            raise InputError(f"{where}: time classes differ from the first period")
        br = p.get("bartels_rotation")
        if isinstance(br, bool) or not isinstance(br, int):
            raise InputError(f"{where}: needs an integer bartels_rotation for its time")
        times.append(BARTELS_DAYS * br)
        labels += _labels(edges, f"{p.get('period')}:")
        for c in comps:
            sig[c["name"]].append(c["values"])
        total_sys.append(ext_get(p, "systematic_total"))
    _refuse_asymmetric_sides(ref_comps, remedy="series has no --exclude, so give the record without those columns "
                             "(or with a symmetric component) and carry the asymmetric error in the fit")
    for c in ref_comps:
        if c["time_class"] not in ("statistical", "time-dependent", "time-independent"):
            raise InputError(f"component {c['name']!r} has time class {c['time_class_tag']!r}: a series build needs "
                             "each source tagged statistical, time-dependent or time-independent (P23); nothing is "
                             "split or assumed")
    P = len(plist)
    t_corr = time_correlation(np, times, tau_days)
    total = None if nuisances_only else np.zeros((P * n, P * n))
    tags, nuisances = [], []
    for c in ref_comps:
        ell0 = lengths.nominal(c["name"])
        ell = scaled_spec(ell0, factor)
        s = np.asarray(sig[c["name"]], dtype=float)  # P x n
        if np.any(s < 0) or not np.all(np.isfinite(s)):
            raise InputError(f"component {c['name']!r}: uncertainties must be finite and >= 0")
        tag = {"name": c["name"], "kind": c["kind"], "time_class": c["time_class"], "lengths_key": lengths.key(c["name"]),
               "length_nominal": spec_json(ell0), "length": spec_json(ell)}
        if c["time_class"] == "time-independent":
            nuisances.append(_nuisance(np, c["name"], s, x, ell, plist, derived=False))
            tags.append(dict(tag, in_matrix=False, treatment="nuisance (P23)"))
            continue
        if nuisances_only:
            tags.append(dict(tag, in_matrix=None, note="matrix not built (nuisances only)"))
            continue
        flat = s.reshape(-1)
        if c["time_class"] == "statistical":
            total += np.diag(flat * flat)
            tags.append(dict(tag, in_matrix=True, time_correlation="none (disjoint periods)"))
        else:
            r = np.kron(t_corr, energy_corr(np, x, ell))
            total += np.outer(flat, flat) * r
            tags.append(dict(tag, in_matrix=True, time_correlation=f"exp(-|dt|/tau), tau = {tau_days:g} d"))
    if derive_time_independent and not any(c["time_class"] == "time-independent" for c in ref_comps):
        if any(t is None for t in total_sys):
            raise InputError("--derive-time-independent needs the tabulated total systematic in every period")
        tot = np.asarray(total_sys, dtype=float)
        tdep = [np.asarray(sig[c["name"]]) for c in ref_comps if c["time_class"] == "time-dependent"
                and c["kind"] == "systematic"]
        diff = tot ** 2 - sum(t ** 2 for t in tdep)
        scale = max(float(np.abs(tot).max()) ** 2, 1e-300)
        if np.any(diff < -1e-12 * scale):
            raise InputError("total systematic below the time-dependent part in some bin: the time-independent part "
                             "cannot be derived")
        ti = np.sqrt(np.clip(diff, 0.0, None))
        ell0 = lengths.nominal("time_independent")
        nuisances.append(_nuisance(np, "time_independent", ti, x, scaled_spec(ell0, factor), plist, derived=True))
        tags.append({"name": "time_independent", "kind": "systematic", "time_class": "time-independent",
                     "lengths_key": lengths.key("time_independent"), "length_nominal": spec_json(ell0),
                     "length": spec_json(scaled_spec(ell0, factor)), "in_matrix": False, "treatment": "nuisance (P23)",
                     "derived": "sqrt(total^2 - time-dependent^2) per bin from the tabulated total"})
    return {"labels": labels, "matrix": total, "kind": "absolute", "units": _units(unit), "components": tags,
            "nuisances": nuisances, "scale_factor": factor, "tau_corr_days": tau_days,
            "periods": [p.get("period") for p in plist]}


def _nuisance(np, name, s, x, ell, plist, derived):
    return {"name": name, "time_class": "time-independent", "derived": derived,
            "treatment": "one nuisance set shared by every period (correlated across all periods), entered "
                         "explicitly in the fit and never in C (P23; Peelle bias)",
            "energy_length": spec_json(ell), "energy_correlation": energy_corr(np, x, ell).tolist(),
            "sigma_per_period": {p.get("period"): [float(v) for v in row] for p, row in zip(plist, s)}}


def judge(np, matrix, labels, units, kind="absolute") -> dict:
    """core/stats/validate_covariance.py with its default tolerances, plus a Cholesky factorization."""
    from core.stats.validate_covariance import validate_covariance
    m = np.asarray(matrix, dtype=float)
    rep = validate_covariance({"labels": list(labels), "matrix": m.tolist(), "kind": kind, "units": units})
    try:
        np.linalg.cholesky(m)
        chol = True
    except np.linalg.LinAlgError:
        chol = False
    met = rep["metrics"].get("total", {})
    sign, logdet = np.linalg.slogdet(m)
    return {"validator_status": rep["status"], "errors": [e["code"] for e in rep["errors"]],
            "warnings": [w["code"] for w in rep["warnings"]], "cholesky": chol,
            "passed": rep["status"] == "pass" and chol,
            "fingerprint": {"n": int(m.shape[0]), "trace": float(np.trace(m)),
                            "logdet": float(logdet) if sign > 0 else None,
                            "scaled_eigenvalue_min": met.get("scaled_eigenvalue_min"),
                            "scaled_eigenvalue_max": met.get("scaled_eigenvalue_max"),
                            "condition_number": met.get("condition_number"),
                            "max_abs_correlation": met.get("max_abs_correlation")}}


def judge_nuisances(np, nuisances, basis: str = "full", eigen_fraction_min: float | None = None) -> dict:
    """The prior of each time-independent nuisance (H2-1, as for C): the fit's constraint term inverts it, so it must
    pass core/stats/validate_covariance.py with its default tolerances (no error, no warning) and a Cholesky
    factorization. The prior is on the dimensionless nuisance vector theta (effect sigma_{p,i} theta_i in period p,
    bin i), so the matrix judged is its energy correlation R_E; the validator's checks are scale invariant.
    basis "full": R_E itself. basis "eigenmodes": R_E = V L V^T is truncated to the modes with eigenvalue
    >= eigen_fraction_min x the largest (a rule committed in the lengths file); the prior is then diag(L_kept) on the
    mode amplitudes a = V_kept^T theta, and the dropped variance fraction is recorded."""
    rows, ok = [], bool(nuisances)
    for nu in nuisances:
        r = np.asarray(nu["energy_correlation"], dtype=float)
        widths = np.asarray(list(nu["sigma_per_period"].values()), dtype=float)
        chk = _check(np, r)
        good_widths = bool(np.all(np.isfinite(widths))) and bool(np.all(widths >= 0))
        row = {"name": nu["name"], "n_energy": int(r.shape[0]), "n_periods": int(widths.shape[0]),
               "width_sum": float(widths.sum()), "correlation_sum": float(r.sum()),
               "correlation_min_eigenvalue": chk["min_eigenvalue"]}
        labels = [f"e{i}" for i in range(r.shape[0])]
        if basis == "full":
            prior, plabels = r, labels
        elif basis == "eigenmodes":
            if eigen_fraction_min is None or not 0 < eigen_fraction_min < 1:
                raise InputError("the eigenmode basis needs the committed nuisance_prior_rule eigen_fraction_min")
            w, v = np.linalg.eigh(0.5 * (r + r.T))
            order = np.argsort(w)[::-1]
            w, v = w[order], v[:, order]
            keep = w >= eigen_fraction_min * w[0]
            prior, plabels = np.diag(w[keep]), [f"mode{k}" for k in range(int(keep.sum()))]
            dropped = float(np.clip(w[~keep], 0.0, None).sum() / w.sum())
            nu.update({"prior_basis": "eigenmodes", "mode_vectors": v[:, keep].tolist(),
                       "mode_variances": w[keep].tolist(), "dropped_variance_fraction": dropped,
                       "eigen_fraction_min": eigen_fraction_min})
            row.update({"n_modes": int(keep.sum()), "kept_variance_sum": float(w[keep].sum()),
                        "dropped_variance_fraction": dropped})
        else:
            raise InputError(f"unknown nuisance basis {basis!r}")
        j = judge(np, prior, plabels, "1", "relative")
        row["h2_1"] = {k: j[k] for k in ("validator_status", "errors", "warnings", "cholesky")}
        row["prior_basis"] = basis
        good = j["passed"] and good_widths and bool(np.allclose(np.diag(r), 1.0, rtol=0, atol=1e-12))
        row["valid_prior"] = good
        nu["prior_validation"] = row["h2_1"]
        ok = ok and good
        rows.append(row)
    return {"validator_status": "pass" if ok else "fail", "errors": [] if ok else ["nuisance.prior_fails_h2_1"],
            "warnings": sorted({w for x in rows for w in x["h2_1"]["warnings"]}),
            "cholesky": all(x["h2_1"]["cholesky"] for x in rows) if rows else None, "passed": ok,
            "judged": "nuisance priors (H2-1: validator defaults, no warning, Cholesky)", "fingerprint": {"nuisances": rows}}


def _close(a, b, rtol=FINGERPRINT_RTOL) -> bool:
    if a is None or b is None:
        return a is b
    return abs(a - b) <= rtol * max(abs(a), abs(b), 1e-300)


def compare_fingerprint(got: dict, ref: dict) -> list[str]:
    if "nuisances" in got or "nuisances" in ref:
        a, b = got.get("nuisances") or [], ref.get("nuisances") or []
        if [x["name"] for x in a] != [x["name"] for x in b]:
            return ["nuisances"]
        bad = []
        for x, y in zip(a, b):
            for key in ("width_sum", "correlation_sum"):
                if not _close(x[key], y[key]):
                    bad.append(f"{x['name']}.{key}")
            if not _close(x["correlation_min_eigenvalue"], y["correlation_min_eigenvalue"], 1e-6) and \
                    abs(x["correlation_min_eigenvalue"] - y["correlation_min_eigenvalue"]) > 1e-12:
                bad.append(f"{x['name']}.correlation_min_eigenvalue")
        return bad
    bad = []
    if got.get("n") != ref.get("n"):
        bad.append("n")
    for key in ("trace", "logdet"):
        if not _close(got.get(key), ref.get(key)):
            bad.append(key)
    for key in ("scaled_eigenvalue_min", "condition_number"):  # eigen solvers differ in the last digits
        if not _close(got.get(key), ref.get(key), 1e-6):
            bad.append(key)
    return bad


def _doc(res: dict, meta: dict) -> dict:
    out = {"labels": res["labels"], "matrix": res["matrix"].tolist(), "kind": res["kind"], "units": res["units"],
           "label": LABEL, "covariance_label": COVARIANCE_LABEL}
    out.update(meta)
    out.update({k: res[k] for k in ("components", "nuisances", "scale_factor", "tau_corr_days") if k in res})
    if "periods" in res:
        out["periods"] = res["periods"]
    return out


def expand_manifest(manifest: dict) -> list[dict]:
    """Every member of the set, in a fixed order."""
    scales = manifest.get("scale_factors")
    taus = manifest.get("tau_corr_days")
    if not isinstance(scales, list) or not scales or not isinstance(taus, list) or not taus:
        raise InputError("the manifest needs scale_factors and tau_corr_days lists")
    members = []
    for stem in manifest.get("time_integrated") or []:
        for f in scales:
            members.append({"id": f"{stem}@scale{f:g}", "kind": "dataset", "record": stem, "scale": float(f)})
    for entry in manifest.get("series") or []:
        for f in scales:
            for tau in taus:
                members.append({"id": f"{entry['record']}@scale{f:g}@tau{tau:g}d", "kind": "series",
                                "record": entry["record"], "scale": float(f), "tau": float(tau),
                                "derive": bool(entry.get("derive_time_independent"))})
    for entry in manifest.get("third_party") or []:
        members.append({"id": entry["id"], "kind": "third-party", "file": entry["file"],
                        "record": entry.get("dataset_record")})
    for v in manifest.get("variants") or []:  # alternatives added after the base set; their ids carry the variant
        vid, lv, exclude = v.get("id"), v.get("lengths_variant"), list(v.get("exclude") or [])
        if not vid or "@" in vid:
            raise InputError("every variant needs an id without '@'")
        for stem in v.get("time_integrated") or []:
            for f in scales:
                members.append({"id": f"{stem}@{vid}@scale{f:g}", "kind": "dataset", "record": stem,
                                "scale": float(f), "lengths_variant": lv, "exclude": exclude, "variant": vid})
        for entry in v.get("series_nuisances") or []:
            for f in scales:
                members.append({"id": f"{entry['record']}@{vid}@scale{f:g}@nuisances", "kind": "series-nuisances",
                                "record": entry["record"], "scale": float(f), "lengths_variant": lv,
                                "derive": bool(entry.get("derive_time_independent")), "variant": vid})
    for entry in manifest.get("eigenmode_nuisances") or []:
        lv = entry.get("lengths_variant")
        for f in entry.get("scales") or []:
            mid = (f"{entry['record']}@{lv}@scale{f:g}@nuisances-eigenmodes" if lv
                   else f"{entry['record']}@scale{f:g}@nuisances-eigenmodes")
            members.append({"id": mid, "kind": "series-nuisances", "record": entry["record"], "scale": float(f),
                            "lengths_variant": lv, "derive": bool(entry.get("derive_time_independent")),
                            "nuisance_basis": "eigenmodes", "variant": lv})
    ids = [m["id"] for m in members]
    if len(set(ids)) != len(ids):
        raise InputError("duplicate member ids in the manifest")
    return members


def run_set(args, np) -> tuple[str, dict]:
    mpath = Path(args.manifest)
    manifest = load_json(mpath)
    base = mpath.parent
    lpath = base / manifest.get("lengths", "lengths.json")
    ldoc = load_json(lpath)
    lengths = Lengths(ldoc, str(lpath.name))
    variant_lengths = {}
    rule = (ldoc.get("nuisance_prior_rule") or {}).get("eigen_fraction_min")
    all_ids = {m["id"] for m in expand_manifest(manifest)}
    superseded = {}
    for entry in manifest.get("superseded") or []:
        if entry.get("by") not in all_ids:
            raise InputError(f"superseded entry names an unknown replacement {entry.get('by')!r}")
        for mid in entry.get("members") or []:
            if mid not in all_ids:
                raise InputError(f"superseded entry names an unknown member {mid!r}")
            superseded[mid] = entry
    members = expand_manifest(manifest)
    if args.members:
        pats = [p for p in args.members.split(",") if p]
        members = [m for m in members if any(fnmatch.fnmatch(m["id"], p) for p in pats)]
        if not members:
            raise InputError("--members selects no member")
    ref = None
    if args.fingerprints:
        ref = load_json(Path(args.fingerprints)).get("members") or {}
    rdir = Path(args.records_dir)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rows, failed = {}, []
    for m in members:
        if m["kind"] == "third-party":
            doc = load_json(base / m["file"])
            res = judge(np, doc["matrix"], doc["labels"], doc.get("units", ""), doc.get("kind", "absolute"))
            if m.get("record") and (rdir / f"{m['record']}.json").is_file():
                rec = load_json(rdir / f"{m['record']}.json")
                vals = ((rec.get("extension") or {}).get("data") or {}).get("values")
                if vals is not None and len(vals) != res["fingerprint"]["n"]:
                    res["passed"] = False
                    res["errors"].append("bins.mismatch_with_record")
            row = {"kind": m["kind"], "file": m["file"], "covariance_label": doc.get("covariance_label"), **res}
        else:
            rpath = rdir / f"{m['record']}.json"
            record = load_json(rpath)
            lv = m.get("lengths_variant")
            if lv and lv not in variant_lengths:
                variant_lengths[lv] = Lengths(ldoc, str(lpath.name), lv)
            lens = variant_lengths[lv] if lv else lengths
            if m["kind"] == "dataset":
                built = build_dataset(record, lens, m["scale"], m.get("exclude") or ())
            else:
                built = build_series(record, lens, m.get("tau", 0.0), m["scale"], derive_time_independent=m["derive"],
                                     nuisances_only=m["kind"] == "series-nuisances")
            if m["kind"] == "series-nuisances":
                res = judge_nuisances(np, built["nuisances"], m.get("nuisance_basis", "full"), rule)
            else:
                res = judge(np, built["matrix"], built["labels"], built["units"])
                if built["nuisances"]:  # a series member: its nuisance priors are judged by H2-1 too
                    nres = judge_nuisances(np, built["nuisances"])
                    res["nuisance_validation"] = {k: nres[k] for k in ("validator_status", "errors", "warnings",
                                                                       "cholesky", "passed")}
                    res["nuisance_validation"]["nuisances"] = nres["fingerprint"]["nuisances"]
                    res["passed"] = res["passed"] and nres["passed"]
            meta = {"member": m["id"], "dataset_record": m["record"], "record_sha256": file_sha256(rpath),
                    "lengths_sha256": file_sha256(lpath), "lengths_variant": lv, "assumptions": lens.assumptions,
                    "validation": {k: res[k] for k in ("validator_status", "errors", "warnings", "cholesky")}}
            if m.get("exclude"):
                meta["excluded_from_c"] = m["exclude"]
            target = out / f"{m['id']}.json"
            if m["kind"] == "series-nuisances":
                small = _doc(dict(built, matrix=np.zeros((0, 0))), meta)
                for key in ("matrix", "labels"):
                    small.pop(key)
                small["covariance_label"] = "nuisance-definition"
                target.write_text(json.dumps(small) + "\n", encoding="utf-8")
            elif res["fingerprint"]["n"] <= args.json_max_bins:
                target.write_text(json.dumps(_doc(built, meta)) + "\n", encoding="utf-8")
            else:  # too large for a JSON matrix: the matrix as .npy, everything else as JSON
                target = out / f"{m['id']}.npy"
                np.save(target, built["matrix"])
                small = _doc(dict(built, matrix=np.zeros((0, 0))), meta)
                small.pop("matrix")
                small["matrix_file"] = target.name
                (out / f"{m['id']}.meta.json").write_text(json.dumps(small) + "\n", encoding="utf-8")
            row = {"kind": m["kind"], "file": target.name,
                   "covariance_label": "nuisance-definition" if m["kind"] == "series-nuisances" else COVARIANCE_LABEL,
                   "in_matrix": [c["name"] for c in built["components"] if c["in_matrix"]],
                   "not_in_matrix": [c["name"] for c in built["components"] if c["in_matrix"] is False], **res}
            if lv:
                row["lengths_variant"] = lv
        if ref is not None:
            if m["id"] not in ref:
                row["fingerprint_mismatch"] = ["missing in the committed fingerprints"]
            else:
                bad = compare_fingerprint(row["fingerprint"], ref[m["id"]])
                if bad:
                    row["fingerprint_mismatch"] = bad
            if row.get("fingerprint_mismatch"):
                row["passed"] = False
        if m["id"] in superseded:
            row["superseded"] = {k: superseded[m["id"]][k] for k in ("part", "by", "reason")}
        if not row["passed"]:
            if m["id"] in superseded and not row.get("fingerprint_mismatch"):
                row["excluded"] = "fails H2-1 and is superseded, as the manifest records; no fit may use the failing part"
            else:
                failed.append(m["id"])
        rows[m["id"]] = row
    summary = {"manifest_sha256": file_sha256(mpath), "lengths_sha256": file_sha256(lpath), "members": rows,
               "n_members": len(rows), "failed": failed,
               "superseded_and_failing": [k for k, v in rows.items() if v.get("excluded")]}
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    if args.write_fingerprints and not failed:
        fp = {"schema": "covariance-set-fingerprints/1", "manifest_sha256": summary["manifest_sha256"],
              "lengths_sha256": summary["lengths_sha256"],
              "note": "fingerprints of every member as built and validated; set --fingerprints compares a rebuild",
              "members": {k: v["fingerprint"] for k, v in rows.items()}}
        Path(args.write_fingerprints).write_text(json.dumps(fp, indent=1) + "\n", encoding="utf-8")
    if args.add_fingerprints and not failed:  # add new members to a committed file; an existing entry never changes
        path = Path(args.add_fingerprints)
        fp = load_json(path)
        have = fp.setdefault("members", {})
        changed = [k for k, v in rows.items() if k in have and compare_fingerprint(v["fingerprint"], have[k])]
        if changed:
            failed += changed
            body_note = f"existing fingerprints differ for {changed}; nothing written"
        else:
            added = [k for k in rows if k not in have]
            for k in added:
                have[k] = rows[k]["fingerprint"]
            fp["manifest_sha256"], fp["lengths_sha256"] = summary["manifest_sha256"], summary["lengths_sha256"]
            if manifest.get("superseded"):  # entries stay as they were; the supersession is recorded beside them
                fp["superseded"] = {mid: {k: e[k] for k in ("part", "by")} for e in manifest["superseded"]
                                    for mid in e["members"]}
            ids = [m["id"] for m in expand_manifest(manifest)]
            missing = [i for i in ids if i not in have]
            fp["members"] = {i: have[i] for i in ids if i in have}
            path.write_text(json.dumps(fp, indent=1) + "\n", encoding="utf-8")
            body_note = (f"added {len(added)} new members ({len(rows) - len(added)} matched their existing entries); "
                         f"members of the manifest still without a fingerprint: {len(missing)}")
        summary["add_fingerprints"] = body_note
        (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    body = {"label": LABEL, "covariance_label": COVARIANCE_LABEL, "n_members": len(rows), "failed": failed,
            "out": str(out), "summary": "summary.json"}
    return ("failed" if failed else "ok"), body


def import_matrix(args, np) -> dict:
    path = Path(args.matrix)
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise InputError(f"cannot read {path}: {exc}") from exc
    rows = [[float(v) for v in ln.split()] for ln in lines if ln.strip() and not ln.lstrip().startswith("#")]
    m = np.asarray(rows, dtype=float)
    if m.ndim != 2 or m.shape[0] != m.shape[1] or not np.all(np.isfinite(m)):
        raise InputError("the matrix file must hold n rows of n finite numbers")
    record = load_json(Path(args.record))
    binned = (record.get("extension") or {}).get("data") or {}
    edges = binned.get("edges")
    if not isinstance(edges, list) or len(edges) != m.shape[0] + 1:
        raise InputError(f"the record's edges ({len(edges) if isinstance(edges, list) else None}) do not match the "
                         f"{m.shape[0]} x {m.shape[0]} matrix")
    return {"labels": _labels([float(v) for v in edges]), "matrix": rows, "kind": "absolute",
            "units": _units(binned.get("unit")), "covariance_label": "third-party",
            "source": {"url": args.source_url, "citation": args.citation, "file": path.name,
                       "sha256": file_sha256(path)},
            "dataset_record": Path(args.record).stem,
            "use": "a model alternative labelled third-party; never the main result of a fit, except in a "
                   "reproduction of the paper that made it, where it is that paper's own input",
            "conversion": "rows read as written ('#' comment lines dropped), numbers parsed with float(), no change"}


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the blocks and the total")
    b.add_argument("--input", required=True, help="JSON with values, x or times, and sources")
    b.add_argument("--out", help="write {labels, matrix, kind, units, blocks} for validate_covariance.py")
    s = sub.add_parser("scan", help="scan one source's length (length, log10-gauss, tau or rho)")
    s.add_argument("--input", required=True)
    s.add_argument("--source", required=True, help="name of a length, log10-gauss, exp-time or ar1 source")
    s.add_argument("--lengths", required=True, help="comma-separated values to scan")
    d = sub.add_parser("dataset", help="C of one time-integrated dataset record from its uncertainty columns")
    d.add_argument("--record", required=True, help="dataset-record JSON with binned values")
    d.add_argument("--lengths", required=True, help="lengths file (one length per source, with its basis)")
    d.add_argument("--scale", type=float, default=1.0, help="common scale factor of every length (default 1)")
    d.add_argument("--exclude", default="", help="comma-separated components to leave out of C because the fit carries "
                   "them as nuisances; a fit with a rigidity_scale nuisance must exclude rigidity_scale, or the scale "
                   "uncertainty is counted twice")
    d.add_argument("--lengths-variant", default="", help="apply this variant of the lengths file")
    d.add_argument("--out", help="write the validator document")
    d.add_argument("--applicability", default=None, metavar="FILE",
                   help="overrides, declarations and evidence for the applicability conditions of the dataset operation "
                        "(hep-statistics reference applicability.md); every outcome is written to assumption_ledger")
    r = sub.add_parser("series", help="C_stat + C_tdep(tau) of a per-period record; time-independent as nuisances")
    r.add_argument("--record", required=True)
    r.add_argument("--lengths", required=True)
    r.add_argument("--tau-days", type=float, required=True, help="cross-period correlation time in days (0: none)")
    r.add_argument("--scale", type=float, default=1.0)
    r.add_argument("--periods", default="", help="comma-separated period labels to keep (default all)")
    r.add_argument("--derive-time-independent", action="store_true",
                   help="derive a missing time-independent part from the tabulated total (quadrature rule)")
    r.add_argument("--nuisance-basis", choices=("full", "eigenmodes"), default="full",
                   help="prior of the time-independent nuisances: full R_E, or its eigenmodes truncated by the lengths "
                        "file's nuisance_prior_rule")
    r.add_argument("--out")
    t = sub.add_parser("set", help="build, validate and fingerprint every member of a covariance-set manifest; nominal "
                       "members keep rigidity_scale in C: a fit with a rigidity_scale nuisance uses the "
                       "@no-rigidity-scale members, or counts the scale uncertainty twice")
    t.add_argument("--manifest", required=True)
    t.add_argument("--records-dir", required=True, help="folder holding <record>.json for every manifest record")
    t.add_argument("--out", required=True, help="output folder (members and summary.json)")
    t.add_argument("--members", default="", help="comma-separated glob patterns of member ids (default all)")
    t.add_argument("--fingerprints", help="committed fingerprints to compare with")
    t.add_argument("--write-fingerprints", help="write the fingerprints of this build here")
    t.add_argument("--add-fingerprints", help="add this build's members to a committed fingerprints file (an existing "
                   "entry must match, or nothing is written)")
    t.add_argument("--json-max-bins", type=int, default=2000, help="larger matrices are written as .npy")
    i = sub.add_parser("import-matrix", help="convert a published matrix file to a validator document")
    i.add_argument("--matrix", required=True)
    i.add_argument("--record", required=True, help="the dataset record whose bins the matrix uses")
    i.add_argument("--out", required=True)
    i.add_argument("--source-url", default="")
    i.add_argument("--citation", default="")
    for p in (b, s, d, r, t, i):
        add_status_argument(p)
    args = ap.parse_args(argv)
    given = {tok.split("=")[0] for tok in (sys.argv[1:] if argv is None else argv) if tok.startswith("--")}
    inputs = {k: v for k, v in vars(args).items() if k != "status"}
    defaults = [k for k in ("status", "scale") if f"--{k}" not in given and k in inputs]
    status, body, ctx = "ok", {}, None
    try:
        if args.command == "dataset":
            from core.stats import applicability
            try:
                ctx = applicability.Context(applicability.load(ENTRY, "dataset"),
                                            applicability.read_options(args.applicability, InputError),
                                            error=InputError)
            except applicability.DeclarationMissing as exc:
                print(json.dumps({"status": "incomplete", "incomplete_reasons": ["applicability-declaration-missing"],
                                  "error": str(exc)}, indent=1))
                return 3
        try:
            import numpy as np
        except ImportError:
            status, body = "missing-dependency", {"error": "NumPy is required: pip install numpy"}
        else:
            if args.command in ("build", "scan"):
                doc = load_json(Path(args.input))
            if args.command == "build":
                res = build(doc)
                body = {"label": LABEL, "blocks": {k: v.tolist() for k, v in res["blocks"].items()},
                        "total": res["total"].tolist(), "checks": res["checks"], "total_check": res["total_check"],
                        "note": NOTE}
                if not _ok(res):
                    status = "failed"
                    body["reason"] = "a block or the total is not positive semi-definite; nothing was repaired"
                elif args.out:
                    Path(args.out).write_text(json.dumps({
                        "labels": [f"bin{i}" for i in range(res["n"])], "matrix": res["total"].tolist(),
                        "kind": "absolute", "units": doc.get("units", "value^2"),
                        "blocks": {k: v.tolist() for k, v in res["blocks"].items()}, "label": LABEL}, indent=1) + "\n",
                        encoding="utf-8")
            elif args.command == "scan":
                src = next((x for x in doc.get("sources") or [] if isinstance(x, dict) and x.get("name") == args.source),
                           None)
                if src is None or src.get("model") not in SCANNABLE:
                    raise InputError("--source must name a length, log10-gauss, exp-time or ar1 source")
                try:
                    grid = [float(v) for v in args.lengths.split(",") if v.strip()]
                except ValueError as exc:
                    raise InputError("--lengths must be comma-separated numbers") from exc
                if not grid or not all(math.isfinite(v) for v in grid):
                    raise InputError("--lengths must be finite numbers")
                r = doc.get("residuals")
                rows = []
                for v in grid:
                    res = build(doc, {"name": args.source, "value": v})
                    row = {"length": v, "parameter": PARAM[src["model"]], "min_eigenvalue": res["total_check"]["min_eigenvalue"],
                           "psd": _ok(res)}
                    sign, logdet = np.linalg.slogdet(res["total"])
                    row["logdet"] = float(logdet) if sign > 0 else None
                    if r is not None:
                        rv = _vector(np, r, res["n"], "residuals")
                        row["chi2"] = float(rv @ np.linalg.solve(res["total"], rv)) if sign > 0 else None
                    rows.append(row)
                body = {"label": LABEL, "source": args.source, "scan": rows, "note": NOTE}
                if not all(row["psd"] for row in rows):
                    status, body["reason"] = "failed", "the total is not positive semi-definite at some scanned value"
            elif args.command in ("dataset", "series"):
                if not math.isfinite(args.scale) or args.scale <= 0:
                    raise InputError("--scale must be a positive number")
                lpath = Path(args.lengths)
                lengths = Lengths(load_json(lpath), lpath.name,
                                  (args.lengths_variant or None) if args.command == "dataset" else None)
                record = load_json(Path(args.record))
                if args.command == "dataset":
                    built = build_dataset(record, lengths, args.scale, [e for e in args.exclude.split(",") if e])
                else:
                    if not args.tau_days >= 0 or math.isinf(args.tau_days):
                        raise InputError("--tau-days must be a finite number >= 0")
                    built = build_series(record, lengths, args.tau_days, args.scale,
                                         [p for p in args.periods.split(",") if p] or None,
                                         args.derive_time_independent)
                res = judge(np, built["matrix"], built["labels"], built["units"])
                nres = None
                if built["nuisances"]:
                    ldoc = load_json(lpath)
                    nres = judge_nuisances(np, built["nuisances"], args.nuisance_basis,
                                           (ldoc.get("nuisance_prior_rule") or {}).get("eigen_fraction_min"))
                meta = {"dataset_record": Path(args.record).stem, "record_sha256": file_sha256(Path(args.record)),
                        "lengths_sha256": file_sha256(lpath), "assumptions": lengths.assumptions,
                        "validation": {k: res[k] for k in ("validator_status", "errors", "warnings", "cholesky")}}
                body = {"label": LABEL, "covariance_label": COVARIANCE_LABEL, "n": res["fingerprint"]["n"],
                        "components": built["components"],
                        "nuisances": [{k: v for k, v in nu.items() if k not in ("energy_correlation", "sigma_per_period")}
                                      for nu in built["nuisances"]],
                        "validation": meta["validation"], "fingerprint": res["fingerprint"], "note": NOTE}
                if nres is not None:
                    body["nuisance_validation"] = {k: nres[k] for k in ("validator_status", "errors", "warnings",
                                                                        "cholesky", "passed")}
                if not res["passed"]:
                    status, body["reason"] = "failed", "the assembled C fails the validator or the Cholesky factorization"
                elif nres is not None and not nres["passed"]:
                    status, body["reason"] = "failed", ("a nuisance prior fails H2-1 (validator or Cholesky); "
                                                        "--nuisance-basis eigenmodes applies the committed truncation")
                if ctx is not None:
                    # the reject conditions are the refusals of build_dataset (exit 2): reaching here, they held
                    for cond in ("components-unique", "time-integrated-components", "components-symmetric",
                                 "lengths-declared", "uncertainties-finite-nonnegative"):
                        ctx.check(cond, True)
                    ctx.check("covariance-valid", bool(res["passed"]),
                              evidence={k: res[k] for k in ("validator_status", "cholesky")},
                              message="the assembled C fails the covariance validator or the Cholesky factorization; "
                                      "nothing is repaired")
                if args.out:
                    Path(args.out).write_text(json.dumps(_doc(built, meta)) + "\n", encoding="utf-8")
            elif args.command == "set":
                status, body = run_set(args, np)
            else:  # import-matrix
                doc = import_matrix(args, np)
                res = judge(np, doc["matrix"], doc["labels"], doc["units"])
                Path(args.out).write_text(json.dumps(doc, indent=0) + "\n", encoding="utf-8")
                body = {"label": LABEL, "covariance_label": "third-party", "out": args.out,
                        "validation": {k: res[k] for k in ("validator_status", "errors", "warnings", "cholesky")},
                        "fingerprint": res["fingerprint"]}
                if not res["passed"]:
                    status, body["reason"] = "failed", "the imported matrix fails the validator or Cholesky"
    except OSError as exc:
        status, body = "rejected", {"error": f"cannot read or write a file: {exc}"}
    except (InputError, ValueError, TypeError, KeyError) as exc:
        status, body = "rejected", {"error": str(exc)}
    result = {"status": status, "status_label": args.status, "inputs": inputs, "defaults_used": defaults, **body}
    if ctx is not None and status in ("ok", "failed"):
        result = ctx.finish(result)
    print(json.dumps(result, indent=1))
    return exit_code(result["status"])


if __name__ == "__main__":
    sys.exit(main())
