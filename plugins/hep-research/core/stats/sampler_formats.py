"""Readers of saved outputs of external samplers (hep-statistics INF-3). Needs NumPy. No CLI.

The plugin does not run emcee, PyMC, dynesty or UltraNest; it reads what they saved, in the layouts below, and hands
the chains to the convergence diagnostics (bayes_diagnostics.py diagnose and import) or the evidence to the user.
The layouts were written from the packages' documentation; the tests run them on synthetic files in these layouts,
and a test that runs the real package skips when the package is not installed (it was not installed in the
plugin's test environment, so the readers are not yet checked against the packages themselves). Every file is read
with numpy.load(allow_pickle=False) or as text: no pickle is ever loaded.

  emcee         .npy of sampler.get_chain() (numpy.save): shape (steps, walkers, d). The walkers become the chains.
                Ensemble walkers are not independent chains: R-hat and ESS over walkers are a heuristic for an
                affine-invariant ensemble, and the package's integrated autocorrelation time
                (sampler.get_autocorr_time()) is its own check; the output flags this.
  arviz-npz     .npz written with numpy.savez(path, **{v: idata.posterior[v].values for v in names},
                diverging=idata.sample_stats.diverging.values) for a PyMC (or any ArviZ) InferenceData: every array
                has shape (chain, draw, ...); extra dimensions become parameters name[i,j]. diverging (optional,
                boolean (chain, draw)) gives the divergence count; divergences > 0 forbid fit_status converged
                (contracts/validate.py stats.divergences_unreported).
  dynesty-npz   .npz written with numpy.savez(path, logz=res.logz, logzerr=res.logzerr, samples=res.samples,
                logwt=res.logwt) from a dynesty Results object: ln Z and its error are the last entries of logz and
                logzerr; the posterior weights are exp(logwt - logz[-1]).
  ultranest-dir the log_dir of an UltraNest ReactiveNestedSampler: info/results.json (logz, logzerr, optional
                paramnames) and chains/equal_weighted_post.txt (a header line of parameter names, then one
                equally weighted posterior sample per line).
Errors: FormatError (unusable file or layout: reject, exit 2).
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

try:
    import numpy as np
except ImportError:  # pragma: no cover
    np = None  # type: ignore[assignment]  # optional dependency: None marks it absent

__all__ = ["FORMATS", "CHAIN_FORMATS", "EVIDENCE_FORMATS", "FormatError", "read_emcee", "read_arviz_arrays",
           "read_dynesty_results", "read_ultranest_dir", "weighted_summary"]

CHAIN_FORMATS = ("emcee", "arviz-npz")
EVIDENCE_FORMATS = ("dynesty-npz", "ultranest-dir")
FORMATS = CHAIN_FORMATS + EVIDENCE_FORMATS
WALKER_FLAG = ("emcee walkers are not independent chains: R-hat and ESS over the walkers of an affine-invariant "
               "ensemble are a heuristic; check the integrated autocorrelation time (sampler.get_autocorr_time()) too")


class FormatError(ValueError):
    """An unusable external-sampler file (reject, exit 2)."""


def _need_numpy() -> None:
    if np is None:
        raise FormatError("NumPy is required to read sampler outputs")


def _load(path, suffix: str):
    _need_numpy()
    p = Path(path)
    if p.suffix != suffix or not p.is_file():
        raise FormatError(f"{p}: expected an existing {suffix} file")
    try:
        return np.load(p, allow_pickle=False)
    except (OSError, ValueError) as exc:
        raise FormatError(f"{p}: cannot be read without pickle ({exc})") from None


def _finite(a, what: str):
    a = np.asarray(a, float)
    if not np.all(np.isfinite(a)):
        raise FormatError(f"{what}: non-finite values")
    return a


def _names(names, d: int) -> list[str]:
    if names is None:
        return [f"x{k}" for k in range(d)]
    names = list(names)
    if len(names) != d or len(set(names)) != d or not all(isinstance(n, str) and n for n in names):
        raise FormatError(f"give {d} distinct parameter names")
    return names


def read_emcee(path, names=None, discard: int = 0) -> tuple[dict, list]:
    """{name: (walkers, steps) array}, flags."""
    arr = _load(path, ".npy")
    if arr.ndim != 3:
        raise FormatError("an emcee chain is the array of get_chain(): shape (steps, walkers, d)")
    if not 0 <= discard < arr.shape[0]:
        raise FormatError(f"discard must be in [0, {arr.shape[0]})")
    arr = _finite(arr[discard:], "emcee chain")
    nm = _names(names, arr.shape[2])
    return {n: arr[:, :, k].T.copy() for k, n in enumerate(nm)}, [WALKER_FLAG]


def read_arviz_arrays(path, discard: int = 0) -> tuple[dict, int | None, list]:
    """{name: (chains, draws) array}, divergence count (None when not saved), flags."""
    z = _load(path, ".npz")
    chains, div = {}, None
    keys = sorted(z.files)
    if not keys:
        raise FormatError("the .npz holds no arrays")
    for k in keys:
        a = z[k]
        if k == "diverging":
            if a.ndim != 2:
                raise FormatError("diverging has shape (chain, draw)")
            div = int(np.count_nonzero(a[:, discard:]))
            continue
        if a.ndim < 2:
            raise FormatError(f"{k}: posterior arrays have shape (chain, draw, ...)")
        if not 0 <= discard < a.shape[1]:
            raise FormatError(f"discard must be in [0, {a.shape[1]})")
        a = _finite(a[:, discard:], k)
        if a.ndim == 2:
            chains[k] = a
        else:
            flat = a.reshape(a.shape[0], a.shape[1], -1)
            for j, idx in enumerate(np.ndindex(*a.shape[2:])):
                chains[f"{k}[{','.join(str(i) for i in idx)}]"] = flat[:, :, j]
    if not chains:
        raise FormatError("the .npz holds no posterior arrays")
    shapes = {v.shape for v in chains.values()}
    if len(shapes) != 1:
        raise FormatError(f"posterior arrays differ in (chain, draw) shape: {sorted(shapes)}")
    flags = [] if div is not None else ["no diverging array saved: divergences are unknown (gradient samplers must "
                                        "report them)"]
    return chains, div, flags


def read_dynesty_results(path, names=None) -> dict:
    z = _load(path, ".npz")
    missing = [k for k in ("logz", "logzerr", "samples", "logwt") if k not in z.files]
    if missing:
        raise FormatError(f"a dynesty export needs logz, logzerr, samples, logwt; missing {missing}")
    logz, logzerr = _finite(z["logz"], "logz").ravel(), _finite(z["logzerr"], "logzerr").ravel()
    samples, logwt = _finite(z["samples"], "samples"), np.asarray(z["logwt"], float).ravel()
    if samples.ndim != 2 or samples.shape[0] != logwt.size or logz.size == 0 or logzerr.size == 0:
        raise FormatError("samples (N, d) and logwt (N) must match, logz and logzerr non-empty")
    if np.any(np.isnan(logwt)) or logzerr[-1] < 0:
        raise FormatError("logwt has NaN or logzerr is negative")
    w = np.exp(logwt - logz[-1])
    if not w.sum() > 0:
        raise FormatError("the weights are all zero")
    return {"ln_z": float(logz[-1]), "ln_z_error": float(logzerr[-1]), "names": _names(names, samples.shape[1]),
            "samples": samples, "weights": w / w.sum()}


def read_ultranest_dir(path) -> dict:
    _need_numpy()
    d = Path(path)
    res, post = d / "info" / "results.json", d / "chains" / "equal_weighted_post.txt"
    if not res.is_file() or not post.is_file():
        raise FormatError(f"{d}: an UltraNest log_dir has info/results.json and chains/equal_weighted_post.txt")
    try:
        info = json.loads(res.read_text(encoding="utf-8"))
        lines = post.read_text(encoding="utf-8").splitlines()
    except (OSError, ValueError) as exc:
        raise FormatError(f"{d}: {exc}") from None
    if not isinstance(info, dict) or not all(isinstance(info.get(k), (int, float)) for k in ("logz", "logzerr")):
        raise FormatError("info/results.json needs numbers logz and logzerr")
    if not (math.isfinite(info["logz"]) and math.isfinite(info["logzerr"]) and info["logzerr"] >= 0):
        raise FormatError("logz and logzerr must be finite, logzerr >= 0")
    if len(lines) < 2:
        raise FormatError("equal_weighted_post.txt has a header and at least one sample")
    header = lines[0].lstrip("#").split()
    try:
        samples = np.array([[float(v) for v in ln.split()] for ln in lines[1:] if ln.strip()])
    except ValueError as exc:
        raise FormatError(f"equal_weighted_post.txt: {exc}") from None
    if samples.ndim != 2 or samples.shape[1] != len(header):
        raise FormatError("equal_weighted_post.txt: every row has one value per header name")
    _finite(samples, "equal_weighted_post.txt")
    names = info.get("paramnames") if isinstance(info.get("paramnames"), list) else header
    return {"ln_z": float(info["logz"]), "ln_z_error": float(info["logzerr"]), "names": _names(names, samples.shape[1]),
            "samples": samples, "weights": np.full(samples.shape[0], 1.0 / samples.shape[0])}


def weighted_summary(ev: dict, quantiles) -> dict:
    """Weighted posterior quantiles per parameter and the Kish effective sample size of the weights."""
    w = ev["weights"]
    out: dict[str, Any] = {"effective_samples": float(1.0 / np.sum(w * w)), "parameters": {}}
    for k, n in enumerate(ev["names"]):
        x = ev["samples"][:, k]
        o = np.argsort(x)
        cw = np.cumsum(w[o])
        out["parameters"][n] = {str(p): float(np.interp(p, cw / cw[-1], x[o])) for p in quantiles}
    return out
