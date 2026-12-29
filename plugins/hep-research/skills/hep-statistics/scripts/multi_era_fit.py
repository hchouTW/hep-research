#!/usr/bin/env python3
"""Multi-era joint fit: one spectrum fitted to several detector eras with per-era responses, acceptances, collection
times and era nuisance parameters (hep-statistics DOM-2). A thin domain tool (Part B G4): it assembles a model-spec/1
card (core/stats/model_spec.py, builtin binned-poisson) and runs the general engines of core/stats/intervals.py on it;
the split-consistency test is split_consistency.py of this directory (run as a subprocess; NumPy and SciPy, without
them the run is incomplete, exit 3). The topic text is time-series-inference.md, "Multi-era joint fits".

Model. For era e and reconstructed bin i: mu^e_i = K_e(nu) (S_e Phi)_i + b^e_i, where S_e is era e's block of the
stacked response of hep-detector's mix_period_responses.py stack (rows (era, reco) in era order, columns truth;
S_e = R_e diag(A_e T_e) when the stack was built with --weights; without them the input's exposure supplies
A_e T_e here; the per-era responses are never rebuilt), Phi the common spectrum, b^e a fixed per-era background and
K_e(nu) the product of the era normalization factors. POI forms: bins (Phi_j free per truth bin, Phi_j >= 0; each
Phi_j in turn is the POI with the others profiled) or normalization (Phi = norm * shape, one POI norm >= 0).
Era nuisances follow the measurement spec's systematics[].era_correlation (hep-measurement M3; read from
--input's measurement_spec, or given per nuisance): correlated (one nuisance shared by the listed eras), uncorrelated
(one per era), partial (a declared correlation, scalar or matrix over the listed eras, decomposed by Cholesky into
independent components). A Gaussian era nuisance of relative width sigma_e enters era e as the HistFactory
normalization factor with hi = 1 + c, lo = 1 - c (code-4 interpolation, standard normal constraint; c = sigma_e, or
the Cholesky coefficient for partial), so K_e ~ 1 + sum_k c_ek nu_k near the nominal; constraint "free" makes it a
free normalization (no constraint) of each listed era. A width 0 or an era not listed leaves that era unaffected
(the reference-era parametrization: era 1 the reference, a nuisance only on era 2).

Order of the run (Part B section 6.8 DOM-2):
1. Split consistency first: the per-era estimates of Phi (each era alone, era nuisances at their nominal, the
   inverse Hessian as covariance) with the declared era-nuisance covariance (diagonal blocks for every component
   touching an era, cross blocks for components shared by two eras: rho_ab c_a c_b x_a x_b^T, first order) are
   tested with split_consistency.py (Gaussian mode), or the per-era event lists with its unbinned mode (TST-1:
   consistency.mode unbinned; a shape test of the event distributions). Eras with a free era nuisance have no
   normalization information and are left out of the Gaussian test (listed). The p-value goes to the ledger
   (split-consistency, warn below alpha = the condition's threshold, 0.01 [Proposal], overridable with a
   justification through --applicability). The joint fit never depends on it: there is no merge option (merging on
   the outcome of the test would be a pretest estimator).
2. The joint fit with the era nuisances (the default and only fit), the profile-likelihood interval of each POI at
   every --cl (-ln L_profile rises by z^2/2, z = Phi^-1((1 + cl)/2); intervals.profile_interval), the Hessian
   covariance of all free parameters (POIs and nuisances) and the post-fit era nuisances (value, sigma, pull).
In the linear-Gaussian limit an era-2 shift delta (era 1 the reference, an era-2 nuisance of width sigma_era) biases
the POI by w2 delta, w2 = (sigma_2^2 + sigma_era^2)^-1 / [sigma_1^-2 + (sigma_2^2 + sigma_era^2)^-1] (sigma_e the
era-alone relative errors); with every era carrying its own nuisance each weight uses sigma_e^2 + sigma_era^2.

Applicability (tool contract contracts/tool_contracts/multi_era_fit.json, operation fit; thresholds [Proposal]):
exposure-applied-once (reject: A_e T_e applied by the stack or by exposure, exactly once), era-correlation-declared
(reject), era-correlation-positive-definite (reject), truth-bins-identified (reject: every POI has an expected yield in
some era), era-normalization-identifiable (refuse: a free normalization on every era makes the common normalization
unidentifiable), no-era-nuisance (warn: an explicit empty era_nuisances makes the joint fit the merged fit),
free-era-nuisance (warn: a free era nuisance removes that era's normalization information),
split-consistency (warn: p < alpha, default 0.01), boundary-minimum (fail), fit-converged (fail), regular-mle
(refuse: a POI or a free era nuisance on a valid boundary minimum; run the Feldman-Cousins neyman construction of
core/stats/intervals.py on --model-out), asymptotic-counts (warn below 10 expected counts in a bin with a non-zero
expectation: calibrate with that construction), hessian-pd (fail), profile-bracketed (fail).

Input JSON (--input; paths relative to the input file):
  {"stack": PATH | {...mix_period_responses.py stack output...},
   "exposure": {"source": TEXT, "periods": {ERA: {"weight": [per truth bin]} | {"acceptance": X, "collection_time":
                Y}}}                                          (only for a stack built without --weights),
   "counts": {ERA: [per reco bin]}, "background": {ERA: [per reco bin]} (optional, fixed),
   "poi": {"kind": "bins"} | {"kind": "normalization", "shape": [per truth bin], "name": "norm"},
   "ensemble": "conditional-fluctuated-aux" | "conditional-fixed-aux" | "unconditional-prior" | "plug-in"
               (written into the model card for toys run on it; no default),
   "measurement_spec": PATH (optional: a measurement-spec artifact or its extension),
   "era_nuisances" (required; [] warned): [{"name", "systematic" (optional, a spec systematic), "era_correlation" (optional with
                      systematic), "constraint": "gaussian" (default) | "free", "eras": [ERA] (default all),
                      "width": NUMBER | {ERA: NUMBER} (Gaussian; relative, in [0, 1)), "correlation": RHO | [[...]]
                      (partial only)}],
   "consistency": {"mode": "gaussian" (default) | "unbinned", "events": {ERA: [x, ...]},
                   "weights": {ERA: [...]}, "statistic": "energy", "resamples": 999, "seed": INT}}
Usage: multi_era_fit.py fit --input SPEC.json [--cl 0.6827 [--cl 0.95]] [--model-out MODEL.json]
       [--applicability FILE] [--status LABEL]
Output JSON: status, status_label, operation, eras, poi, era_nuisances (the scheme: parameters and coefficients),
nuisances (the era nuisance parameter names), consistency (mode,
p_value, tested and excluded eras, the split_consistency.py result), joint_fit (theta, nll), fit_diagnostics,
results {POI: {estimate, sigma (half-width of the 68.27% profile interval), sigma_hessian, intervals {cl: {lower,
upper}}}}, era_nuisances_fitted (sigma from the Hessian), covariance (Hessian), model
(data_sha256, implementation), model_out, assumption_ledger, warnings, label.
Exit codes: 0 ok; 1 refused or failed (every era free, a fit on a bound, a fit that did not converge, a
non-positive-definite Hessian, an unbracketed profile end); 2 bad input (also a reject condition); 3 incomplete (the
split-consistency test could not run: NumPy or SciPy missing, incomplete_reasons split-consistency-not-run; or it
was attempted and gave no p-value: rejected input, a singular covariance or a timeout, split-consistency-failed; or
the applicability declaration is missing). With fewer than two testable eras the test is not attempted (a warning). Output
labelled [General method].
Standard library only (split_consistency.py, run as a subprocess, needs NumPy and SciPy).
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
import hashlib
import importlib
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

LABEL = "[General method]"
ENTRY = "skills/hep-statistics/scripts/multi_era_fit.py"  # key of the declarations in the applicability table
DEFAULT_CL = 0.682689492137086   # 1 sigma, two-sided
CORRELATIONS = ("correlated", "uncorrelated", "partial")
CONSTRAINTS = ("gaussian", "free")
ENSEMBLES = ("conditional-fluctuated-aux", "conditional-fixed-aux", "unconditional-prior", "plug-in")
INPUT_KEYS = {"stack", "exposure", "counts", "background", "poi", "ensemble", "measurement_spec", "era_nuisances",
              "consistency"}
NUISANCE_KEYS = {"name", "systematic", "era_correlation", "constraint", "eras", "width", "correlation"}
CONSISTENCY_KEYS = {"mode", "events", "weights", "statistic", "resamples", "seed"}
SPLIT_TIMEOUT_S = 600
INIT_ITERATIONS = 200            # multiplicative (EM) updates of the starting spectrum (a start, not an estimate)
NLL = {"family": "binned-poisson", "implementation": {"kind": "builtin", "ref": "binned-poisson"},
       "constants": "theta-free-dropped", "dropped_terms": ["ln n!"]}


class EraFitError(ValueError):
    """Malformed or inconsistent input (exit 2)."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # argparse errors are JSON on stdout, exit 2, like every other input error
        print(json.dumps({"status": "rejected", "error": message}))
        sys.exit(2)


def _plugin_root() -> str:
    return str(Path(__file__).resolve().parents[3])


def _import(name: str):
    """A plugin module (core.*), with the plugin root added only if the import needs it."""
    try:
        return importlib.import_module(name)
    except ImportError:
        if _plugin_root() not in sys.path:
            sys.path.insert(0, _plugin_root())
        return importlib.import_module(name)


def _no_duplicate_keys(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise EraFitError(f"duplicate JSON key {k!r}")
        out[k] = v
    return out


def read_json(path: Path, what: str):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh, object_pairs_hook=_no_duplicate_keys)
    except OSError as exc:
        raise EraFitError(f"cannot read the {what} {path}: {exc}") from None
    except EraFitError:
        raise
    except ValueError as exc:
        raise EraFitError(f"cannot parse the {what} {path}: {exc}") from None


def _num(v, what: str, *, lo: float | None = None, positive: bool = False) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise EraFitError(f"{what} must be a finite number")
    v = float(v)
    if lo is not None and v < lo:
        raise EraFitError(f"{what} must be >= {lo:g}")
    if positive and not v > 0:
        raise EraFitError(f"{what} must be > 0")
    return v


def _vector(v, n: int, what: str, *, lo: float | None = 0.0) -> list:
    if not isinstance(v, list) or len(v) != n:
        raise EraFitError(f"{what} must be a list of {n} numbers")
    return [_num(x, f"{what}[{i}]", lo=lo) for i, x in enumerate(v)]


def _sha(doc) -> str:
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


# ------------------------------------------------------------------------------------------------ inputs
def load_stack(raw, base: Path) -> dict:
    """The stacked response of mix_period_responses.py stack: eras, n_reco, n_truth, per-era blocks S_e, whether the
    weights (A_e T_e) were applied, and its sha256."""
    if isinstance(raw, str):
        path = (base / raw) if not Path(raw).is_absolute() else Path(raw)
        doc = read_json(path, "stack")
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
    elif isinstance(raw, dict):
        doc, sha = raw, _sha(raw)
    else:
        raise EraFitError("stack must be a path or the stack object of mix_period_responses.py stack")
    if not isinstance(doc, dict) or doc.get("kind") != "stacked-response":
        raise EraFitError("stack: not a stacked response (kind stacked-response, from mix_period_responses.py stack)")
    eras = doc.get("eras")
    if not isinstance(eras, list) or len(eras) < 2 or not all(isinstance(e, str) and e for e in eras) \
            or len(set(eras)) != len(eras):
        raise EraFitError("stack: eras must list at least two distinct era ids")
    nr, nt = doc.get("n_reco"), doc.get("n_truth")
    if not (isinstance(nr, int) and isinstance(nt, int) and nr >= 1 and nt >= 1) or isinstance(nr, bool):
        raise EraFitError("stack: n_reco and n_truth must be positive integers")
    mat = doc.get("matrix")
    if not isinstance(mat, list) or len(mat) != len(eras) * nr:
        raise EraFitError(f"stack: matrix must have {len(eras) * nr} rows (eras x n_reco)")
    rows = [_vector(r, nt, f"stack.matrix[{i}]") for i, r in enumerate(mat)]
    blocks = doc.get("row_blocks")
    if not isinstance(blocks, list) or len(blocks) != len(eras):
        raise EraFitError("stack: row_blocks must give one block per era")
    out = {}
    for k, (era, blk) in enumerate(zip(eras, blocks)):
        want = [k * nr, (k + 1) * nr]
        if not isinstance(blk, dict) or blk.get("era") != era or blk.get("rows") != want:
            raise EraFitError(f"stack: row block {k} must be era {era!r} rows {want} (era order)")
        out[era] = rows[want[0]:want[1]]
    applied = doc.get("weights_applied")
    if not isinstance(applied, bool):
        raise EraFitError("stack: weights_applied must be true or false")
    return {"eras": list(eras), "n_reco": nr, "n_truth": nt, "blocks": out, "weights_applied": applied,
            "sha256": sha}


def exposure_weights(raw, eras: list, nt: int) -> dict:
    """{era: [A_ej T_ej per truth bin]} from the input's exposure (the weights format of mix_period_responses.py)."""
    if not isinstance(raw, dict) or set(raw) - {"source", "periods"} or not isinstance(raw.get("source"), str) \
            or not raw["source"].strip() or not isinstance(raw.get("periods"), dict):
        raise EraFitError('exposure is {"source": TEXT, "periods": {ERA: {...}}}')
    per = raw["periods"]
    if set(per) != set(eras):
        raise EraFitError(f"exposure.periods must name exactly the stack's eras {eras}")
    out = {}
    for e in eras:
        w = per[e]
        if not isinstance(w, dict):
            raise EraFitError(f"exposure.periods.{e} must be an object")
        if set(w) == {"weight"}:
            out[e] = _vector(w["weight"], nt, f"exposure.periods.{e}.weight")
        elif set(w) == {"acceptance", "collection_time"}:
            parts = []
            for key in ("acceptance", "collection_time"):
                v = w[key]
                parts.append(_vector(v, nt, f"exposure.periods.{e}.{key}") if isinstance(v, list)
                             else [_num(v, f"exposure.periods.{e}.{key}", lo=0.0)] * nt)
            out[e] = [a * t for a, t in zip(*parts)]
        else:
            raise EraFitError(f"exposure.periods.{e} is {{weight}} or {{acceptance, collection_time}}")
    return out


def read_measurement_spec(raw, base: Path) -> dict:
    """{systematics: {name: entry}, eras: [ids] or None} of a measurement-spec artifact (or its extension)."""
    if not isinstance(raw, str) or not raw:
        raise EraFitError("measurement_spec must be a path")
    doc = read_json(base / raw if not Path(raw).is_absolute() else Path(raw), "measurement spec")
    ext = doc.get("extension", doc) if isinstance(doc, dict) else None
    if not isinstance(ext, dict) or not isinstance(ext.get("systematics"), list):
        raise EraFitError("measurement_spec: no systematics list (a measurement-spec artifact or its extension)")
    syst = {}
    for s in ext["systematics"]:
        if isinstance(s, dict) and isinstance(s.get("name"), str):
            syst[s["name"]] = s
    eras = [e.get("id") for e in ext.get("eras", []) if isinstance(e, dict)] if isinstance(ext.get("eras"), list) \
        else None
    return {"systematics": syst, "eras": eras}


def _correlation_matrix(raw, n: int, name: str) -> list:
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        rho = _num(raw, f"{name}.correlation")
        return [[1.0 if a == b else rho for b in range(n)] for a in range(n)]
    if not isinstance(raw, list) or len(raw) != n:
        raise EraFitError(f"{name}.correlation must be a number or an {n} x {n} matrix over its eras")
    m = [_vector(r, n, f"{name}.correlation[{i}]", lo=None) for i, r in enumerate(raw)]
    return m


def nuisance_scheme(items, eras: list, spec: dict | None) -> tuple[list, dict]:
    """The era nuisances as components: [{name, era_correlation, constraint, eras, widths, parameters: [{name,
    coefficients {era: c}} (Gaussian) or {name, eras} (free)]}], and the facts of the declaration conditions."""
    if items is None:
        items = []
    if not isinstance(items, list):
        raise EraFitError("era_nuisances must be a list")
    facts = {"declared": True, "undeclared": [], "positive_definite": True, "not_positive_definite": []}
    out, names = [], set()
    for k, it in enumerate(items):
        where = f"era_nuisances[{k}]"
        if not isinstance(it, dict) or set(it) - NUISANCE_KEYS:
            raise EraFitError(f"{where}: an object with keys from {sorted(NUISANCE_KEYS)}")
        name = it.get("name")
        if not isinstance(name, str) or not name or name in names or name.startswith("phi_") \
                or any(c in name for c in "@#"):
            raise EraFitError(f"{where}.name must be a unique non-empty string without @ or # and not starting phi_")
        names.add(name)
        corr = it.get("era_correlation")
        if "systematic" in it:
            if spec is None:
                raise EraFitError(f"{where}: systematic needs measurement_spec")
            s = spec["systematics"].get(it["systematic"])
            if s is None:
                raise EraFitError(f"{where}: systematic {it['systematic']!r} is not in the measurement spec")
            if s.get("effect") not in (None, "normalization"):
                raise EraFitError(f"{where}: systematic {it['systematic']!r} has effect {s.get('effect')!r}; this tool "
                                  "fits era normalization nuisances only (shape and migration effects belong in the "
                                  "per-era responses or templates)")
            sc = s.get("era_correlation")
            if corr is not None and sc is not None and corr != sc:
                raise EraFitError(f"{where}: era_correlation {corr!r} differs from the spec's {sc!r}")
            corr = corr if corr is not None else sc
        if corr is None:
            facts["declared"] = False
            facts["undeclared"].append(name)
            continue
        if corr not in CORRELATIONS:
            raise EraFitError(f"{where}.era_correlation must be one of {CORRELATIONS}")
        cons = it.get("constraint", "gaussian")
        if cons not in CONSTRAINTS:
            raise EraFitError(f"{where}.constraint must be one of {CONSTRAINTS}")
        listed = it.get("eras", list(eras))
        if not isinstance(listed, list) or not listed or len(set(listed)) != len(listed) or set(listed) - set(eras):
            raise EraFitError(f"{where}.eras must list distinct eras of the stack {eras}")
        listed = [e for e in eras if e in listed]   # stack order
        entry = {"name": name, "era_correlation": corr, "constraint": cons, "eras": listed, "parameters": []}
        if "systematic" in it:
            entry["systematic"] = it["systematic"]
        if cons == "free":
            if "width" in it or "correlation" in it:
                raise EraFitError(f"{where}: a free era nuisance has no width or correlation")
            if corr == "partial":
                raise EraFitError(f"{where}: a partially correlated free nuisance is not defined; declare the "
                                  "scheme as Gaussian components")
            if corr == "correlated":
                entry["parameters"].append({"name": name, "eras": listed})
            else:
                entry["parameters"] += [{"name": f"{name}@{e}", "eras": [e]} for e in listed]
            out.append(entry)
            continue
        w = it.get("width")
        if isinstance(w, dict):
            if set(w) - set(listed):
                raise EraFitError(f"{where}.width names eras that are not listed")
            widths = {e: _num(w.get(e, 0.0), f"{where}.width.{e}", lo=0.0) for e in listed}
        else:
            v = _num(w, f"{where}.width", lo=0.0)
            widths = {e: v for e in listed}
        if any(v >= 1.0 for v in widths.values()):
            raise EraFitError(f"{where}.width: relative widths must lie in [0, 1) (use a free nuisance otherwise)")
        entry["widths"] = widths
        active = [e for e in listed if widths[e] > 0]
        if corr != "partial" and "correlation" in it:
            raise EraFitError(f"{where}: correlation is given only with era_correlation partial")
        if corr == "correlated":
            if active:
                entry["parameters"].append({"name": name, "coefficients": {e: widths[e] for e in active}})
        elif corr == "uncorrelated":
            entry["parameters"] += [{"name": f"{name}@{e}", "coefficients": {e: widths[e]}} for e in active]
        else:
            if "correlation" not in it:
                facts["declared"] = False
                facts["undeclared"].append(name)
                continue
            rho = _correlation_matrix(it["correlation"], len(listed), where)
            entry["correlation"] = rho
            idx = [listed.index(e) for e in active]
            sub = [[rho[a][b] for b in idx] for a in idx]
            ok = all(abs(sub[a][b] - sub[b][a]) <= 1e-12 and abs(sub[a][b]) <= 1.0 for a in range(len(idx))
                     for b in range(len(idx))) and all(abs(sub[a][a] - 1.0) <= 1e-12 for a in range(len(idx)))
            lower = None
            if ok:
                lower = _cholesky_strict(sub)
            if lower is None:
                facts["positive_definite"] = False
                facts["not_positive_definite"].append(name)
                continue
            for kk in range(len(active)):
                coef = {active[a]: widths[active[a]] * lower[a][kk] for a in range(len(active))
                        if lower[a][kk] != 0.0}
                if coef:
                    entry["parameters"].append({"name": f"{name}#{kk}", "coefficients": coef})
        out.append(entry)
    return out, facts


def _cholesky_strict(m: list) -> list | None:
    """Lower Cholesky factor of a correlation matrix, None unless it is positive definite (rho = 1 between two eras
    is the correlated scheme, not a partial one)."""
    n = len(m)
    low = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1):
            s = m[i][j] - math.fsum(low[i][k] * low[j][k] for k in range(j))
            if i == j:
                if not s > 1e-12:
                    return None
                low[i][j] = math.sqrt(s)
            else:
                low[i][j] = s / low[j][j]
    return low


# ------------------------------------------------------------------------------------------------ model card
def poi_names(poi: dict, nt: int) -> list:
    return [poi["name"]] if poi["kind"] == "normalization" else [f"phi_{j}" for j in range(nt)]


def _start_spectrum(blocks: dict, counts: dict, background: dict, eras: list, nt: int) -> list:
    """Starting values of Phi: multiplicative (EM, Richardson-Lucy) updates of the stacked Poisson problem with the
    nuisances at their nominal. Only a start: the fit decides the estimate."""
    cols = [math.fsum(blocks[e][i][j] for e in eras for i in range(len(blocks[e]))) for j in range(nt)]
    tot_n = math.fsum(max(0.0, n - b) for e in eras for n, b in zip(counts[e], background[e]))
    tot_s = math.fsum(cols)
    phi = [max(tot_n / tot_s, 1e-6) if tot_s > 0 else 1.0] * nt
    for _ in range(INIT_ITERATIONS):
        num = [0.0] * nt
        for e in eras:
            for i, row in enumerate(blocks[e]):
                mu = math.fsum(r * p for r, p in zip(row, phi)) + background[e][i]
                if mu > 0:
                    ratio = counts[e][i] / mu
                    for j in range(nt):
                        num[j] += row[j] * ratio
        phi = [max(phi[j] * num[j] / cols[j], 1e-9 * max(phi)) if cols[j] > 0 else phi[j] for j in range(nt)]
    return phi


def build_card(stack: dict, weights: dict | None, counts: dict, background: dict, poi: dict, nuisances: list,
               ensemble: str, eras: list | None = None, with_nuisances: bool = True) -> dict:
    """The model-spec/1 card of the joint fit (or of the era subset `eras`, optionally without era nuisances)."""
    eras = list(eras or stack["eras"])
    nt = stack["n_truth"]
    blocks = {}
    for e in eras:
        w = weights[e] if weights else [1.0] * nt
        blocks[e] = [[r[j] * w[j] for j in range(nt)] for r in stack["blocks"][e]]
    names = poi_names(poi, nt)
    if poi["kind"] == "normalization":
        shape = poi["shape"]
        sig = {e: [[math.fsum(r[j] * shape[j] for j in range(nt))] for r in blocks[e]] for e in eras}
        start = _start_spectrum(sig, counts, background, eras, 1)
        columns = {names[0]: (0, sig)}
    else:
        start = _start_spectrum(blocks, counts, background, eras, nt)
        columns = {names[j]: (j, blocks) for j in range(nt)}
    era_mods: dict = {e: [] for e in eras}
    params = []
    constraints = []
    if with_nuisances:
        for nu in nuisances:
            for p in nu["parameters"]:
                if nu["constraint"] == "free":
                    touched = [e for e in p["eras"] if e in era_mods]
                    if not touched:
                        continue
                    params.append({"name": p["name"], "role": "nuisance", "init": 1.0, "lower": 0.0})
                    for e in touched:
                        era_mods[e].append({"type": "free-normalization", "parameter": p["name"]})
                else:
                    touched = [e for e in p["coefficients"] if e in era_mods]
                    if not touched:
                        continue
                    params.append({"name": p["name"], "role": "nuisance", "init": 0.0, "constraint": p["name"]})
                    constraints.append({"parameter": p["name"], "kind": "auxiliary-measurement", "aux_id": p["name"],
                                        "form": "gaussian"})
                    for e in touched:
                        c = p["coefficients"][e]
                        era_mods[e].append({"type": "constrained-normalization", "parameter": p["name"],
                                            "hi": 1.0 + c, "lo": 1.0 - c})
    poi_rows = []
    for k, n in enumerate(names):
        role = "poi" if k == 0 else "nuisance"
        poi_rows.append({"name": n, "role": role, "init": float(start[k]), "lower": 0.0})
    samples = []
    for e in eras:
        for k, n in enumerate(names):
            j, src = columns[n]
            ys = [row[j] for row in src[e]]
            if not any(y > 0 for y in ys):
                continue
            mod = {"type": "poi" if k == 0 else "free-normalization", "parameter": n}
            samples.append({"name": f"{e}/{n}", "channel": e, "yields": ys, "modifiers": [mod] + era_mods[e]})
        if any(b > 0 for b in background[e]):
            samples.append({"name": f"{e}/background", "channel": e, "yields": list(background[e]), "modifiers": []})
    used = {m["parameter"] for s in samples for m in s["modifiers"]}
    doc = {"schema": "model-spec/1", "poi": names[0], "ensemble": ensemble,
           "channels": [{"name": e, "role": "signal-region", "observed": list(counts[e])} for e in eras],
           "samples": samples, "constraints": [c for c in constraints if c["parameter"] in used],
           "parameters": [r for r in poi_rows + params if r["name"] in used or r["role"] == "poi"],
           "nll": dict(NLL), "metadata": {"tool": "multi_era_fit.py", "eras": eras, "label": LABEL}}
    ms = _import("core.stats.model_spec")
    model = ms.from_document(doc)
    doc["nll"]["data_sha256"] = model.data_sha256()
    return doc


# ------------------------------------------------------------------------------------------------ fits
def _bind(doc: dict):
    return _import("core.stats.model_spec").from_document(doc)


def _inverse(h: list):
    la = _import("core.stats._linalg")
    n = len(h)
    try:
        la.cholesky(h, "Hessian", error=EraFitError)
        return la.solve(h, [[1.0 if r == c else 0.0 for c in range(n)] for r in range(n)], error=EraFitError,
                        what="Hessian")
    except (EraFitError, la.LinAlgError):
        return None


def joint_fit(doc: dict, pois: list, cls: list, starts=(), restarts: int = 3) -> dict:
    """Global fit, the Hessian covariance of the free parameters and the profile interval of every POI at every cl
    (the intervals.py engines on the bound card). Returns the facts the conditions need and the results. When an interval
    scan finds a point below the best fit, everything is repeated from there."""
    iv = _import("core.stats.intervals")
    model = _bind(doc)
    prob = iv.Problem(model, pois[0])
    glob = prob.fit(None, None, starts)
    out: dict = {"model": model, "glob": glob, "names": list(model.names), "fit_log": prob.log}
    out["warnings"] = iv.minima_messages(True) if prob.several_minima() else prob.minima_warnings()    # also of a fit that is refused
    if not glob.ok:
        return out
    out["at_bound"] = {model.names[i]: s for i, s in glob.at_bound.items()}
    if glob.at_bound:
        return out
    nu = iv.expected_counts(model, glob.x)
    out["min_expected"] = min((v for v in nu if v > 0), default=None)
    hess, _ = iv.checked_hessian(prob.nll_fn(), glob.x, prob.free)
    inv = None if hess is None else _inverse(hess)
    out["no_covariance"] = iv.STEP_REFUSAL if hess is None else None
    out["hessian_pd"] = inv is not None
    if inv is None:
        return out
    free = [model.names[i] for i in prob.free]
    out["covariance"] = {"parameters": free, "matrix": inv,
                         "method": "inverse finite-difference Hessian of -ln L at the joint minimum (core/stats/"
                                   "intervals.py); near-degenerate directions (a POI and a shared era nuisance at high "
                                   "counts) make it less accurate than the profile intervals, which give sigma"}
    sig = {n: math.sqrt(inv[k][k]) for k, n in enumerate(free)}
    out["sigma"] = sig
    results, bracketed, searched = {}, True, [prob]
    for name in pois:
        p = iv.Problem(model, name, log=prob.log)
        searched.append(p)
        ivs = {}
        for cl in list(dict.fromkeys(list(cls) + [DEFAULT_CL])):
            r = iv.profile_interval(p, glob, cl, "unified", sig[name] if sig[name] > 0 else 0.1)
            ok = r.get("lower_bracketed", True) and r.get("upper_bracketed", True)
            if r.get("best_fit_replaced") and restarts:
                return joint_fit(doc, pois, cls, [glob.x], restarts - 1)
            bracketed = bracketed and ok and not r.get("best_fit_replaced")
            ivs[_cl_key(cl)] = {"lower": r.get("lower"), "upper": r.get("upper"),
                                "lower_at_bound": r.get("lower_at_bound", False)}
        one = ivs[_cl_key(DEFAULT_CL)]
        width = (one["upper"] - one["lower"]) / 2 if one["upper"] is not None and one["lower"] is not None else None
        results[name] = {"estimate": glob.x[model.index(name)], "sigma": width, "sigma_hessian": sig[name],
                         "intervals": {k: v for k, v in ivs.items() if k in {_cl_key(c) for c in cls}}}
    out["results"] = results
    out["bracketed"] = bracketed
    out["several_minima"] = {name: seen for name, seen in ((p.poi, p.several_minima()) for p in searched) if seen}
    out["warnings"] = list(dict.fromkeys(w for p in searched for w in p.minima_warnings()))
    if out["several_minima"]:
        out["warnings"] = iv.minima_messages(True)
    return out


def _cl_key(cl: float) -> str:
    return f"{cl:.6g}"


def era_estimates(stack, weights, counts, background, poi, ensemble, eras) -> dict:
    """Per-era estimates of the POIs (each era alone, no era nuisance) with their inverse-Hessian covariance; eras
    whose fit fails or whose block does not identify every POI are returned under excluded with the reason."""
    names = poi_names(poi, stack["n_truth"])
    est, excluded = {}, {}
    iv = _import("core.stats.intervals")
    for e in eras:
        doc = build_card(stack, weights, counts, background, poi, [], ensemble, eras=[e], with_nuisances=False)
        model = _bind(doc)
        if set(names) - set(model.names):
            excluded[e] = "the era's block does not identify every POI (a truth bin without expected yield)"
            continue
        prob = iv.Problem(model, names[0])
        glob = prob.fit()
        if not glob.ok or glob.at_bound:
            excluded[e] = "the era-alone fit did not converge to an interior minimum"
            continue
        hess, _ = iv.checked_hessian(prob.nll_fn(), glob.x, prob.free, [model.index(n) for n in names])
        inv = None if hess is None else _inverse(hess)
        if inv is None:
            excluded[e] = ("the era-alone Hessian is not positive definite" if hess is not None else
                           f"no covariance of the era alone: {iv.STEP_REFUSAL}")
            continue
        idx = [prob.free.index(model.index(n)) for n in names]
        est[e] = {"values": [glob.x[model.index(n)] for n in names],
                  "covariance": [[inv[a][b] for b in idx] for a in idx]}
    return {"estimates": est, "excluded": excluded}


def consistency_input(est: dict, nuisances: list) -> dict:
    """split_consistency.py input: per-era values with their statistical covariance plus the era-nuisance covariance
    (first order: Cov(x_a, x_b) += sum_k c_ka c_kb x_a x_b^T over the Gaussian components)."""
    eras = list(est)
    comps = [p["coefficients"] for nu in nuisances if nu["constraint"] == "gaussian" for p in nu["parameters"]]

    def syst(a, b):
        xa, xb = est[a]["values"], est[b]["values"]
        f = math.fsum(c.get(a, 0.0) * c.get(b, 0.0) for c in comps)
        return [[f * u * v for v in xb] for u in xa]
    splits = []
    for e in eras:
        s = syst(e, e)
        cov = [[est[e]["covariance"][i][j] + s[i][j] for j in range(len(s))] for i in range(len(s))]
        splits.append({"id": e, "values": est[e]["values"], "covariance": cov})
    cross = []
    for i, a in enumerate(eras):
        for b in eras[i + 1:]:
            blk = syst(a, b)
            if any(v != 0.0 for r in blk for v in r):
                cross.append({"a": a, "b": b, "block": blk})
    return {"splits": splits, "cross_covariance": cross}


def run_split(doc: dict, args: list) -> tuple[int, dict]:
    """split_consistency.py of this directory on doc (a temporary file under TMPDIR); (exit, JSON)."""
    script = Path(__file__).resolve().with_name("split_consistency.py")
    fd, name = tempfile.mkstemp(prefix="multi-era-split-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        try:
            p = subprocess.run([sys.executable, "-B", str(script), "--input", name, *args], capture_output=True,
                               text=True, timeout=SPLIT_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            return 3, {"status": "failed", "error": f"split_consistency.py did not finish in {SPLIT_TIMEOUT_S} s"}
    finally:
        os.unlink(name)
    try:
        return p.returncode, json.loads(p.stdout)
    except ValueError:
        return p.returncode, {"status": "failed", "error": (p.stderr or "")[-600:]}


def consistency(cfg: dict, stack, weights, counts, background, poi, nuisances, ensemble, alpha: float) -> dict:
    """The split-consistency step (run before the joint fit; its outcome never changes the fit)."""
    c = cfg.get("consistency") or {}
    if not isinstance(c, dict) or set(c) - CONSISTENCY_KEYS:
        raise EraFitError(f"consistency is an object with keys from {sorted(CONSISTENCY_KEYS)}")
    mode = c.get("mode", "gaussian")
    eras = stack["eras"]
    out: dict = {"mode": mode, "alpha": alpha}
    if mode == "gaussian":
        if set(c) - {"mode"}:
            raise EraFitError("the gaussian consistency mode takes only mode")
        free = sorted({e for nu in nuisances if nu["constraint"] == "free" for p in nu["parameters"]
                       for e in p["eras"]})
        tested = [e for e in eras if e not in free]
        excluded = {e: "a free era nuisance removes the era's normalization information" for e in free}
        res = era_estimates(stack, weights, counts, background, poi, ensemble, tested)
        excluded.update(res["excluded"])
        est = res["estimates"]
        out.update(tested_eras=list(est), excluded_eras=excluded)
        if len(est) < 2:
            out.update(p_value=None, reason="fewer than two eras can be tested", attempted=False)
            return out
        code, rep = run_split(consistency_input(est, nuisances), ["--alpha", repr(alpha)])
        out["split_consistency"] = rep
        overall = rep.get("overall") or {}
        out["p_value"] = overall.get("p_asymptotic") if code in (0, 1) else None
        out["statistic"] = {"chi2": overall.get("chi2"), "ndf": overall.get("ndf")} if code in (0, 1) else None
    elif mode == "unbinned":
        ev = c.get("events")
        wt = c.get("weights") or {}
        if not isinstance(ev, dict) or set(ev) != set(eras) or not isinstance(wt, dict) or set(wt) - set(eras):
            raise EraFitError("the unbinned consistency mode needs events for every era (and weights only for them)")
        seed = c.get("seed")
        if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
            raise EraFitError("the unbinned consistency mode needs a non-negative integer seed")
        splits = [{"id": e, "events": ev[e], **({"weights": wt[e]} if e in wt else {})} for e in eras]
        args = ["--mode", "unbinned", "--alpha", repr(alpha), "--seed", str(seed),
                "--statistic", str(c.get("statistic", "energy")), "--resamples", str(c.get("resamples", 999))]
        code, rep = run_split({"splits": splits}, args)
        out.update(tested_eras=list(eras), excluded_eras={}, split_consistency=rep)
        out["p_value"] = (rep.get("overall") or {}).get("p_value") if code in (0, 1) else None
    else:
        raise EraFitError("consistency.mode must be gaussian or unbinned")
    out["attempted"] = True
    out["exit_code"] = code
    if out.get("p_value") is None:
        rep = out.get("split_consistency") or {}
        out["reason"] = rep.get("error") or rep.get("status") or "the test gave no p-value"
        out["missing_dependency"] = rep.get("status") == "missing-dependency"
    return out


# ------------------------------------------------------------------------------------------------ run
def _context(options: dict):
    ap = _import("core.stats.applicability")
    return ap.Context(ap.load(ENTRY, "fit"), options, error=EraFitError)


def parse_input(cfg, base: Path) -> dict:
    if not isinstance(cfg, dict) or set(cfg) - INPUT_KEYS:
        raise EraFitError(f"the input is an object with keys from {sorted(INPUT_KEYS)}")
    for k in ("stack", "counts", "poi", "ensemble"):
        if k not in cfg:
            raise EraFitError(f"the input needs {k}")
    stack = load_stack(cfg["stack"], base)
    eras, nr, nt = stack["eras"], stack["n_reco"], stack["n_truth"]
    if cfg["ensemble"] not in ENSEMBLES:
        raise EraFitError(f"ensemble must be one of {ENSEMBLES} (it has no default)")
    counts = cfg["counts"]
    if not isinstance(counts, dict) or set(counts) != set(eras):
        raise EraFitError(f"counts must give every era of the stack {eras}")
    counts = {e: _vector(counts[e], nr, f"counts.{e}") for e in eras}
    bg = cfg.get("background", {})
    if not isinstance(bg, dict) or set(bg) - set(eras):
        raise EraFitError("background is {ERA: [per reco bin]} over the stack's eras")
    background = {e: _vector(bg[e], nr, f"background.{e}") if e in bg else [0.0] * nr for e in eras}
    poi = cfg["poi"]
    if not isinstance(poi, dict) or poi.get("kind") not in ("bins", "normalization"):
        raise EraFitError('poi is {"kind": "bins"} or {"kind": "normalization", "shape": [...], "name": ...}')
    if poi["kind"] == "bins":
        if set(poi) != {"kind"}:
            raise EraFitError("poi kind bins takes no other key")
        poi = {"kind": "bins"}
    else:
        if set(poi) - {"kind", "shape", "name"} or "shape" not in poi:
            raise EraFitError("poi kind normalization needs shape (and optionally name)")
        name = poi.get("name", "norm")
        if not isinstance(name, str) or not name or name.startswith("phi_") or any(c in name for c in "@#"):
            raise EraFitError("poi.name must be a non-empty string without @ or # and not starting phi_")
        shape = _vector(poi["shape"], nt, "poi.shape")
        if not any(s > 0 for s in shape):
            raise EraFitError("poi.shape must have a positive entry")
        poi = {"kind": "normalization", "shape": shape, "name": name}
    spec = read_measurement_spec(cfg["measurement_spec"], base) if "measurement_spec" in cfg else None
    return {"stack": stack, "counts": counts, "background": background, "poi": poi, "spec": spec,
            "ensemble": cfg["ensemble"]}


def run_fit(a, options: dict) -> dict:
    path = Path(a.input)
    cfg = read_json(path, "input")
    base = path.resolve().parent
    for cl in a.cl:
        if not (isinstance(cl, float) and 0.0 < cl < 1.0):
            raise EraFitError(f"--cl must lie in (0, 1), got {cl}")
    cls = list(dict.fromkeys(a.cl))
    ctx = _context(options)
    p = parse_input(cfg, base)
    stack, poi, spec = p["stack"], p["poi"], p["spec"]
    eras, nt = stack["eras"], stack["n_truth"]
    if spec is not None and spec["eras"] is not None and sorted(spec["eras"]) != sorted(eras):
        raise EraFitError(f"the measurement spec's eras {spec['eras']} differ from the stack's {eras}")
    has_exposure = "exposure" in cfg
    ctx.check("exposure-applied-once", stack["weights_applied"] != has_exposure,
              evidence={"stack_weights_applied": stack["weights_applied"], "input_exposure": has_exposure},
              message=("the stack already carries A_e T_e (--weights): an exposure here would apply it twice"
                       if has_exposure else "the stack was built without --weights: give exposure (A_e T_e per "
                       "era and truth bin)"))
    weights = exposure_weights(cfg["exposure"], eras, nt) if has_exposure else None
    if "era_nuisances" not in cfg:
        raise EraFitError("the input needs era_nuisances (a list; an explicit [] fits without era nuisances, which "
                          "is the merged fit, and is warned)")
    nuisances, facts = nuisance_scheme(cfg["era_nuisances"], eras, spec)
    ctx.check("era-correlation-declared", facts["declared"], evidence={"undeclared": facts["undeclared"]},
              message=f"era_correlation (or the partial scheme's correlation) is not declared for "
                      f"{facts['undeclared']}: give it per nuisance or in the measurement spec (systematics[]."
                      "era_correlation)")
    ctx.check("era-correlation-positive-definite", facts["positive_definite"],
              evidence={"not_positive_definite": facts["not_positive_definite"]},
              message=f"the partial correlation of {facts['not_positive_definite']} is not a positive-definite "
                      "correlation matrix (a correlation of 1 is the correlated scheme)")
    names = poi_names(poi, nt)
    full = build_card(stack, weights, p["counts"], p["background"], poi, nuisances, p["ensemble"])
    present = {r["name"] for r in full["parameters"]}
    missing = [n for n in names if n not in present]
    ctx.check("truth-bins-identified", not missing, evidence={"without_yield": missing},
              message=f"no era has an expected yield for {missing}: these POIs are not identified")
    free_eras = {e for nu in nuisances if nu["constraint"] == "free" for q in nu["parameters"] for e in q["eras"]}
    all_free = free_eras == set(eras)
    ctx.check("era-normalization-identifiable", not all_free, evidence={"free_eras": sorted(free_eras)},
              message="every era carries a free normalization nuisance: the common normalization (the POI) is not "
                      "identifiable; constrain at least one era (a reference era)")
    out: dict = {"label": LABEL, "operation": "fit", "status_label": a.status, "eras": eras,
                 "stack_sha256": stack["sha256"], "poi": {"kind": poi["kind"], "names": names},
                 "era_nuisances": [dict(nu) for nu in nuisances],
                 "nuisances": [q["name"] for nu in nuisances for q in nu["parameters"]],
                 "method": "joint Poisson likelihood over the eras with era nuisance parameters (model-spec/1 "
                           "binned-poisson card); profile-likelihood intervals (core/stats/intervals.py)"}
    if all_free:
        out["status"] = "ok"
        return ctx.finish(out)
    ctx.check("no-era-nuisance", bool(nuisances), evidence={"era_nuisances": len(nuisances)},
              message="era_nuisances is empty: the joint fit has no era nuisance parameters, so it is the merged fit "
                      "and nothing absorbs a difference between the eras")
    ctx.check("free-era-nuisance", not free_eras, evidence={"free_eras": sorted(free_eras)},
              message=f"era(s) {sorted(free_eras)} carry a free normalization nuisance: their normalization "
                      "information is removed (only their shape enters the POIs)")
    # 1. split consistency first
    cons = consistency(cfg, stack, weights, p["counts"], p["background"], poi, nuisances, p["ensemble"],
                       float(ctx.threshold("split-consistency")))
    ctx.check("split-consistency", cons.get("p_value"),
              evidence={"p_value": cons.get("p_value"), "mode": cons["mode"], "tested_eras": cons.get("tested_eras"),
                        "excluded_eras": sorted(cons.get("excluded_eras") or {})},
              message=f"the eras are inconsistent (split-consistency p = {cons.get('p_value')} < {cons['alpha']:g}): "
                      "a correction or response that differs between eras; "
                      + ("the joint fit with era nuisances is reported (the era nuisances partly absorb the "
                         "difference)" if nuisances else "the joint fit has no era nuisances (the merged fit), so "
                         "nothing absorbs the difference") + ", never a merge decided by the test")
    if cons.get("p_value") is None:
        out.setdefault("warnings", []).append(f"split-consistency: not tested ({cons.get('reason')})")
        if cons.get("missing_dependency"):
            out["status"] = "incomplete"
            out["incomplete_reasons"] = ["split-consistency-not-run"]
        elif cons.get("attempted"):
            out["status"] = "incomplete"
            out["incomplete_reasons"] = ["split-consistency-failed"]
    out["consistency"] = cons
    # 2. the joint fit with the era nuisances
    jf = joint_fit(full, names, cls)
    model, glob = jf["model"], jf["glob"]
    out["model"] = {"implementation": full["nll"]["implementation"], "data_sha256": full["nll"]["data_sha256"],
                    "parameters": jf["names"]}
    out["joint_fit"] = glob.as_dict(model.names)
    out["fit_diagnostics"] = jf["fit_log"].summary()
    if jf["warnings"]:
        out.setdefault("warnings", []).extend(jf["warnings"])
    if glob.at_bound or glob.reasons[:1] == ["boundary_not_a_minimum"]:
        ctx.check("boundary-minimum", glob.ok, evidence={"parameters": {model.names[i]: s for i, s in
                                                                        (glob.at_bound or {}).items()}})
    ctx.check("fit-converged", glob.ok, evidence={"reasons": glob.reasons} if not glob.ok else None)
    if a.model_out:
        Path(a.model_out).write_text(json.dumps(full, indent=1) + "\n", encoding="utf-8")
        out["model_out"] = str(a.model_out)
    if not glob.ok:
        return ctx.finish(out)
    regular = not jf["at_bound"]
    ctx.check("regular-mle", regular, evidence=None if regular else {"at_bound": jf["at_bound"]},
              message="the fit stops on a valid boundary minimum (a POI or a free era nuisance at 0): profile intervals "
                      "are not valid there; run the Feldman-Cousins neyman construction of core/stats/intervals.py on "
                      "--model-out")
    if not regular:
        return ctx.finish(out)
    low = jf["min_expected"]
    ctx.check("asymptotic-counts", low,
              message=f"a bin with a non-zero expectation has {low if low is None else format(low, '.3g')} expected "
                      "counts, below the asymptotic threshold: the coverage of the profile intervals is not assured; calibrate with the "
                      "Feldman-Cousins neyman construction of core/stats/intervals.py on --model-out")
    ctx.check("hessian-pd", jf["hessian_pd"], message=jf["no_covariance"])
    if not jf["hessian_pd"]:
        return ctx.finish(out)
    ctx.check("profile-bracketed", jf["bracketed"])
    cov = jf["covariance"]
    out["covariance"] = cov
    out["results"] = jf["results"]
    if jf["several_minima"]:
        out["several_minima"] = jf["several_minima"]
    fitted = {}
    for nu in nuisances:
        for q in nu["parameters"]:
            if q["name"] in model.names:
                v = glob.x[model.index(q["name"])]
                s = jf["sigma"].get(q["name"])
                row = {"value": v, "sigma": s, "nuisance": nu["name"], "constraint": nu["constraint"]}
                if nu["constraint"] == "gaussian":
                    row["pull"] = v       # standard-normal constraint at 0: the pull is the post-fit value
                fitted[q["name"]] = row
    out["era_nuisances_fitted"] = fitted
    return ctx.finish(out)


def build_parser() -> argparse.ArgumentParser:
    ap = _Parser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True, parser_class=_Parser)
    p = sub.add_parser("fit", help="split consistency, then the joint fit with era nuisances")
    p.add_argument("--input", required=True)
    p.add_argument("--cl", type=float, action="append", default=None,
                   help=f"confidence level of the profile intervals (repeatable; default {DEFAULT_CL:.6g})")
    p.add_argument("--model-out", default=None, help="write the model-spec/1 card of the joint fit here")
    _import("core.stats.applicability").add_argument(p)
    _import("core.status").add_status_argument(p)
    return ap


def main(argv=None) -> int:
    a = build_parser().parse_args(argv)
    a.cl = a.cl or [DEFAULT_CL]
    status = _import("core.status")
    ap = _import("core.stats.applicability")
    ms = _import("core.stats.model_spec")
    try:
        options = ap.read_options(a.applicability, EraFitError)
        out = run_fit(a, options)
    except ap.DeclarationMissing as exc:
        print(json.dumps({"label": LABEL, "status": "incomplete",
                          "incomplete_reasons": ["applicability-declaration-missing"], "error": str(exc)}))
        return 3
    except (EraFitError, ms.ModelSpecError, ValueError) as exc:
        print(json.dumps({"label": LABEL, "status": "rejected", "error": str(exc)}))
        return 2
    print(json.dumps(out, indent=1, default=_jsonable))
    return status.exit_code(out["status"])


def _jsonable(x):
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return str(x)


if __name__ == "__main__":
    sys.exit(main())
