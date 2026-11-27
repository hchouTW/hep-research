#!/usr/bin/env python3
"""Track-based alignment solver with a tolerance-scaled eigenvalue spectrum, unconstrained-mode flags and weak-mode
injection (the Tool hooks of <plugin root>/skills/hep-detector/references/in-situ-alignment-and-momentum-scale.md).

Purpose: solve per-element alignment corrections from track residuals with all track (local) parameters eliminated,
Millepede-style (relation 1 of that page: chi2 over tracks and measurements, then the reduced system C' dp = b'), and
say which coherent deformations the data leave free instead of returning corrections that absorb them. The input is
geometry-free: any tracker, muon-chamber system or telescope whose residuals and derivatives can be written as below
(for example the unbiased residuals and alignment derivatives an ACTS-based refit writes).

Subcommands:
  solve   --input FILE   solve one input.
  inject  --input FILE --mode NAME --amplitude A [--noise-seed S]
          weak-mode injection test on the same derivatives: adds the residual shift G.(A m) of a declared mode m to
          every measurement (with --noise-seed the residuals are first replaced by Gaussian noise of each sigma, so
          the input becomes synthetic), solves the input with and without the shift, and reports the recovered
          amplitude, its uncertainty, the pull and whether the mode is flagged. Its output is labelled synthetic
          (the corrections include the injected deformation) unless --amplitude is 0 and --noise-seed is absent.
  example --out FILE [--seed S]
          write a small seeded synthetic input (a straight-track telescope of six planes, dx shifts, the first and
          last plane fixed as references, known shifts injected and kept under "example_truth"; labelled
          synthetic: status_label, status_labels and not_observed true) to start from; status "written". Solving
          it returns converged with no flag.

Input JSON (units: shifts um, rotations urad; residuals and sigmas in any unit, consistent with the derivatives):
  parameters        [{"name", "element", "dof", "type", "fixed": false}]; "type" names a key of "tolerances"
  tolerances        {type: alignment tolerance > 0, in the parameter's unit}; required, no default
  threshold_fraction  0 < f < 1; required, no default
  overlap_cut       0 < c <= 1; required, no default: a flagged eigenvector whose projection on the span of the
                    declared modes is below c is "undeclared"; the others are written in the declared-mode basis, and a
                    declared mode is flagged when its unit amplitude projects on the span of those free combinations
                    by at least c (declared modes that overlap are judged jointly; an eigenvector's "name" is only
                    its largest declared component, as degenerate eigenvectors mix modes)
  declared_modes    [{"name", "vector": {parameter: coefficient}}] (may be empty): the modes expected below the
                    threshold for this geometry and sample, listed before the run
  constraints       [{"name", "coefficients": {parameter: coefficient}, "value": 0.0}] (may be empty): linear
                    equality constraints (gauge fixing: reference elements, zero-mean shift, rotation, shear, z scale)
  groups            [{"id", "kind", "n_local", "measurements": [{"residual", "sigma", "local": [n_local numbers],
                    "global": {parameter: derivative}}]}]. One group is one track, or several tracks fitted together
                    (a resonance pair with a common vertex: shared local parameters, plus a mass pseudo-measurement
                    whose residual is the reconstructed minus the known mass); a prior on a local parameter (an
                    extrapolated inner-detector track for muon chambers) is a measurement with no global derivative.
                    "kind" is free text ("track", "cosmic", "field-off", "resonance-pair", "vertex", ...); every
                    kind other than "track" and every constraint name is reported under constraints_used.
  linear_range      optional {type: largest correction for which the linearised residuals hold}; a larger correction
                    gives not-converged (re-evaluate the residuals at the corrected geometry and iterate)
Conventions: residual = measured - predicted; a derivative is d(predicted)/d(parameter), so a correction p is the
displacement of the element and the fitted residual model is local.q + global.p.

Method: per group, local parameters are eliminated (Schur complement) into the reduced matrix C and vector b.
Fixed parameters are dropped; constraints restrict the solution to x = x0 + Z w (Z an orthonormal basis of the
constraint null space). Every parameter is divided by its tolerance (u = x / tol) so that units cannot move the
spectrum; the eigenvalues of H = Z^T (D C D) Z are the spectrum. A mode is unconstrained when its eigenvalue is
below threshold_fraction times the largest; flagged modes are projected out of the solution (the corrections do not
absorb them) and out of the covariance. Uncertainties are the square roots of the projected covariance diagonal.

Statuses: "converged" or "not-converged" (a group's local matrix singular, a non-finite or inaccurate linear solve,
a correction beyond linear_range, or no information), with the flag "unconstrained-mode" on either whenever a mode
is free: "converged" alone is never reported while a mode is free. "rejected": unusable input (exit 2).
Exit codes: 0 converged (or written), 1 not-converged, 2 rejected, 3 numpy missing (status missing-dependency);
every report with a non-zero exit code also carries "error" (for not-converged: its reasons).
Labels (contracts/validate.py STICKY_STATUSES, NOT_OBSERVED_STATUSES, UPGRADED; core/status.py, imported): the
input's "status_label" and "status_labels" tokens (strings or lists, split on commas, semicolons and whitespace,
case-insensitive) must be core.status artifact labels; a "status" token is an artifact label or a core run status,
which carries core.status.artifact_labels(status, ()) (nothing for ok/written/converged, failed for
fail/not-converged/invalid/rerun-required, unvalidated for incomplete) and is rejected when that is None (rejected,
error, refused, missing-dependency, not-run); any other token, or a non-string value, is rejected (exit 2, JSON
with status rejected, status_label, status_labels carried so far, error; nothing written). The sticky labels
(failed, unvalidated, preliminary, synthetic, asimov, user-supplied; inject adds synthetic unless --amplitude is 0
and --noise-seed is absent) survive into the report and --out; the label keys are matched case-insensitively;
--status (default None, any artifact label) is added, never replaces them, and an upgrading --status (observed,
validated-in-scope) on such an input is rejected; projection or outside-validated-range is added and kept. An
input's own non-sticky label is never adopted. "status_labels" lists every carried label, "not_observed" is true
for synthetic or asimov; "status_label" is the first of failed, synthetic, asimov, preliminary, user-supplied,
unvalidated among them (else --status; else unvalidated). The run's own status is then mapped through
core.status.artifact_labels: not-converged adds failed (also after --status observed). The input's "description"
is echoed as input_description. No output of this tool has been compared with a qualifying alignment dataset. A momentum-scale or curvature-offset residual goes to
propagate_scale_distortion.py; generic Fisher-matrix degeneracy screens of model parameters are in hep-statistics.

Run: python3 <plugin root>/skills/hep-detector/scripts/alignment_solver.py solve --input align.json --status unvalidated
     python3 <plugin root>/skills/hep-detector/scripts/alignment_solver.py inject --input align.json --mode twist \\
         --amplitude 5 --noise-seed 1
     python3 <plugin root>/skills/hep-detector/scripts/alignment_solver.py example --out align.json
Requires numpy.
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
                         RUN_STATUSES, add_status_argument, artifact_labels, exit_code)

LABEL = "[General method]"
LOCAL_SINGULAR_RCOND = 1e-12   # a group's local matrix with min/max eigenvalue below this cannot be eliminated
SOLVE_RTOL = 1e-8              # relative residual of the reduced linear solve above this: not-converged
NUMERICAL_FLOOR = 1e-14        # eigenvalues below this fraction of the largest count as exact zeros
CONVENTIONS = {"shift": "um", "rotation": "urad", "residual": "measured - predicted",
               "derivative": "d(predicted)/d(parameter)", "correction": "element displacement to apply"}


class InputError(Exception):
    pass


def _num(x, what):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(float(x)):
        raise InputError(f"{what} must be a finite number, got {x!r}")
    return float(x)


def parse_input(doc):
    """Validated input: parameter index, tolerances, groups and declarations. Raises InputError."""
    if not isinstance(doc, dict):
        raise InputError("input must be a JSON object")
    for key in ("parameters", "tolerances", "threshold_fraction", "overlap_cut", "groups"):
        if key not in doc:
            raise InputError(f"missing required key {key!r} (declared before the run; no default)")
    tol = doc["tolerances"]
    if not isinstance(tol, dict) or not tol:
        raise InputError("tolerances must be a non-empty object {type: tolerance}")
    tol = {k: _num(v, f"tolerances[{k!r}]") for k, v in tol.items()}
    if any(v <= 0 for v in tol.values()):
        raise InputError("every tolerance must be > 0")
    frac = _num(doc["threshold_fraction"], "threshold_fraction")
    if not 0 < frac < 1:
        raise InputError("threshold_fraction must be in (0, 1)")
    cut = _num(doc["overlap_cut"], "overlap_cut")
    if not 0 < cut <= 1:
        raise InputError("overlap_cut must be in (0, 1]")
    params = doc["parameters"]
    if not isinstance(params, list) or not params:
        raise InputError("parameters must be a non-empty list")
    names, info, fixed = [], {}, set()
    for p in params:
        if not isinstance(p, dict) or not isinstance(p.get("name"), str):
            raise InputError("each parameter needs a string 'name'")
        n = p["name"]
        if n in info:
            raise InputError(f"duplicate parameter {n!r}")
        if p.get("type") not in tol:
            raise InputError(f"parameter {n!r}: type {p.get('type')!r} has no tolerance")
        info[n] = {"element": str(p.get("element", n)), "dof": str(p.get("dof", n)), "type": p["type"]}
        if p.get("fixed", False):
            fixed.add(n)
        else:
            names.append(n)
    if not names:
        raise InputError("every parameter is fixed")
    index = {n: i for i, n in enumerate(names)}

    def vec(coeffs, what):
        if not isinstance(coeffs, dict) or not coeffs:
            raise InputError(f"{what} must be a non-empty object {{parameter: coefficient}}")
        out = {}
        for k, v in coeffs.items():
            if k not in info:
                raise InputError(f"{what}: unknown parameter {k!r}")
            if k in index:
                out[index[k]] = _num(v, f"{what}[{k!r}]")
        return out

    modes = []
    for m in doc.get("declared_modes", []) or []:
        if not isinstance(m, dict) or not isinstance(m.get("name"), str) or m["name"] == "undeclared":
            raise InputError("each declared mode needs a string 'name' (not 'undeclared') and a 'vector'")
        modes.append({"name": m["name"], "vector": vec(m.get("vector"), f"declared mode {m['name']!r}")})
    if len({m["name"] for m in modes}) != len(modes):
        raise InputError("declared mode names must be unique")
    cons = []
    for c in doc.get("constraints", []) or []:
        if not isinstance(c, dict) or not isinstance(c.get("name"), str):
            raise InputError("each constraint needs a string 'name' and 'coefficients'")
        cons.append({"name": c["name"], "coefficients": vec(c.get("coefficients"), f"constraint {c['name']!r}"),
                     "value": _num(c.get("value", 0.0), f"constraint {c['name']!r} value")})
    groups = doc["groups"]
    if not isinstance(groups, list) or not groups:
        raise InputError("groups must be a non-empty list")
    parsed = []
    for g in groups:
        if not isinstance(g, dict):
            raise InputError("each group must be an object")
        gid = str(g.get("id", len(parsed)))
        nl = g.get("n_local")
        if isinstance(nl, bool) or not isinstance(nl, int) or nl < 0:
            raise InputError(f"group {gid}: n_local must be an integer >= 0")
        meas = g.get("measurements")
        if not isinstance(meas, list) or not meas:
            raise InputError(f"group {gid}: measurements must be a non-empty list")
        rows = []
        for k, m in enumerate(meas):
            if not isinstance(m, dict):
                raise InputError(f"group {gid} measurement {k}: must be an object")
            s = _num(m.get("sigma"), f"group {gid} measurement {k} sigma")
            if s <= 0 or s * s == 0 or not math.isfinite(1.0 / (s * s)):
                raise InputError(f"group {gid} measurement {k}: sigma must be > 0 with a finite 1/sigma^2")
            loc = m.get("local", [])
            if not isinstance(loc, list) or len(loc) != nl:
                raise InputError(f"group {gid} measurement {k}: 'local' must have n_local={nl} numbers")
            glob = m.get("global", {}) or {}
            if not isinstance(glob, dict):
                raise InputError(f"group {gid} measurement {k}: 'global' must be an object")
            gl = {}
            for pn, d in glob.items():
                if pn not in info:
                    raise InputError(f"group {gid} measurement {k}: unknown parameter {pn!r}")
                if pn in index:
                    gl[index[pn]] = _num(d, f"group {gid} measurement {k} derivative {pn!r}")
            rows.append((_num(m.get("residual"), f"group {gid} measurement {k} residual"), s,
                         [_num(x, f"group {gid} measurement {k} local") for x in loc], gl))
        parsed.append({"id": gid, "kind": str(g.get("kind", "track")), "n_local": nl, "rows": rows})
    lin = doc.get("linear_range")
    if lin is not None:
        if not isinstance(lin, dict):
            raise InputError("linear_range must be an object {type: value}")
        lin = {k: _num(v, f"linear_range[{k!r}]") for k, v in lin.items()}
        if any(k not in tol for k in lin) or any(v <= 0 for v in lin.values()):
            raise InputError("linear_range keys must be parameter types with values > 0")
    return {"names": names, "index": index, "info": info, "fixed": sorted(fixed), "tol": tol, "frac": frac,
            "cut": cut, "modes": modes, "constraints": cons, "groups": parsed, "linear_range": lin}


def reduce_groups(np, inp):
    """Reduced matrix C, vector b, chi2 at zero correction (locals fitted), measurement and local counts, and the
    ids of groups whose local matrix is singular."""
    n = len(inp["names"])
    C = np.zeros((n, n))
    b = np.zeros(n)
    chi2 = 0.0
    nmeas = nloc = 0
    singular = []
    for g in inp["groups"]:
        touched = sorted({i for row in g["rows"] for i in row[3]})
        pos = {i: k for k, i in enumerate(touched)}
        nl, nt = g["n_local"], len(touched)
        L = np.zeros((len(g["rows"]), nl))
        G = np.zeros((len(g["rows"]), nt))
        r = np.zeros(len(g["rows"]))
        w = np.zeros(len(g["rows"]))
        for k, (res, s, loc, gl) in enumerate(g["rows"]):
            r[k], w[k] = res, 1.0 / (s * s)
            if nl:
                L[k] = loc
            for i, d in gl.items():
                G[k, pos[i]] = d
        nmeas += len(r)
        nloc += nl
        Cgg = G.T @ (w[:, None] * G)
        bg = G.T @ (w * r)
        chi2_g = float(r @ (w * r))
        if nl:
            Gam = L.T @ (w[:, None] * L)
            ev = np.linalg.eigvalsh(Gam)
            if ev[-1] <= 0 or ev[0] < LOCAL_SINGULAR_RCOND * ev[-1]:
                singular.append(g["id"])
                continue
            Glg = L.T @ (w[:, None] * G)
            beta = L.T @ (w * r)
            gam_inv_glg = np.linalg.solve(Gam, Glg)
            gam_inv_beta = np.linalg.solve(Gam, beta)
            Cgg = Cgg - Glg.T @ gam_inv_glg
            bg = bg - Glg.T @ gam_inv_beta
            chi2_g -= float(beta @ gam_inv_beta)
        chi2 += chi2_g
        if nt:
            idx = np.array(touched)
            C[np.ix_(idx, idx)] += Cgg
            b[idx] += bg
    return C, b, chi2, nmeas, nloc, singular


def constraint_basis(np, inp, D):
    """Particular solution u0 (scaled) and an orthonormal basis Z of the constraint null space (scaled coordinates)."""
    n = len(inp["names"])
    if not inp["constraints"]:
        return np.zeros(n), np.eye(n), 0
    A = np.zeros((len(inp["constraints"]), n))
    c = np.zeros(len(inp["constraints"]))
    for k, con in enumerate(inp["constraints"]):
        for i, v in con["coefficients"].items():
            A[k, i] = v
        c[k] = con["value"]
    As = A * D[None, :]
    U, s, Vt = np.linalg.svd(As)
    rank = int(np.sum(s > 1e-12 * (s[0] if len(s) else 1.0)))
    if rank < len(c):
        u0 = np.linalg.lstsq(As, c, rcond=None)[0]
        if np.linalg.norm(As @ u0 - c) > 1e-9 * max(1.0, np.linalg.norm(c)):
            raise InputError("constraints are inconsistent")
    u0 = np.linalg.pinv(As, rcond=1e-12) @ c
    Z = Vt[rank:].T
    if Z.shape[1] == 0:
        raise InputError("the constraints fix every free parameter")
    return u0, Z, rank


def solve(np, inp):
    names, info, tol = inp["names"], inp["info"], inp["tol"]
    n = len(names)
    D = np.array([tol[info[nm]["type"]] for nm in names])
    C, b, chi2_0, nmeas, nloc, singular = reduce_groups(np, inp)
    if not (np.all(np.isfinite(C)) and np.all(np.isfinite(b)) and math.isfinite(chi2_0)):
        raise InputError("numerical range: the reduced matrix or vector is not finite; the residuals, sigmas or "
                         "derivatives are outside the representable range")
    u0, Z, rank = constraint_basis(np, inp, D)
    Cs = D[:, None] * C * D[None, :]
    bs = D * b
    H = Z.T @ Cs @ Z
    H = 0.5 * (H + H.T)
    rhs = Z.T @ (bs - Cs @ u0)
    reasons, warnings = [], []
    if singular:
        reasons.append(f"local matrix singular in {len(singular)} group(s) (first: {singular[0]}): their local "
                       "parameters are not determined by their measurements; those groups were left out")
    lam, V = np.linalg.eigh(H)
    lam_max = float(lam[-1]) if len(lam) else 0.0
    out = {"conventions": CONVENTIONS}
    if not math.isfinite(lam_max) or lam_max <= 0:
        reasons.append("the reduced matrix carries no information (largest eigenvalue <= 0)")
        out.update({"status": "not-converged", "flags": [], "reasons": reasons, "warnings": warnings})
        return out, None
    thr = inp["frac"] * lam_max
    flagged = lam < thr
    ok = ~flagged
    Vok, lok = V[:, ok], lam[ok]
    proj_rhs = Vok @ (Vok.T @ rhs)
    w = Vok @ ((Vok.T @ rhs) / lok)
    resid = H @ w - proj_rhs
    rel = float(np.linalg.norm(resid) / max(np.linalg.norm(proj_rhs), 1e-300)) if np.linalg.norm(proj_rhs) > 0 \
        else float(np.linalg.norm(resid))
    u = u0 + Z @ w
    x = D * u
    cov_u = (Z @ Vok) @ np.diag(1.0 / lok) @ (Z @ Vok).T
    sig = D * np.sqrt(np.clip(np.diag(cov_u), 0, None))
    if not (np.all(np.isfinite(x)) and np.all(np.isfinite(sig))):
        reasons.append("non-finite solution")
    if rel > SOLVE_RTOL:
        reasons.append(f"relative residual of the reduced linear solve {rel:.2e} > {SOLVE_RTOL:g}")
    lin = inp["linear_range"]
    beyond = []
    if lin:
        for i, nm in enumerate(names):
            t = info[nm]["type"]
            if t in lin and abs(x[i]) > lin[t]:
                beyond.append(nm)
        if beyond:
            reasons.append(f"{len(beyond)} correction(s) beyond linear_range (first: {beyond[0]}): re-evaluate the "
                           "residuals at the corrected geometry and iterate")
    else:
        warnings.append("linear_range not given: the size of the corrections against the linearisation was not "
                        "checked")
    chi2_1 = float(chi2_0 - 2 * b @ x + x @ C @ x)
    ndof = nmeas - nloc - int(np.sum(ok))

    # declared modes, in scaled coordinates restricted to the constraint null space (Z basis)
    F = V[:, flagged]
    cov_w = Vok @ np.diag(1.0 / lok) @ Vok.T
    decl = []
    modes_rep = []
    for m in inp["modes"]:
        ms = np.zeros(n)
        for i, v in m["vector"].items():
            ms[i] = v / D[i]
        mz = Z.T @ ms
        inside = float(np.linalg.norm(mz) / np.linalg.norm(ms)) if np.linalg.norm(ms) > 0 else 0.0
        rep = {"name": m["name"], "fraction_outside_constraints": inside}
        modes_rep.append(rep)
        if inside < 1e-6:
            rep.update({"flagged": False, "note": "fixed by the constraints"})
            continue
        decl.append((m["name"], mz, rep))
    # flagged eigenvectors in the declared-mode basis: F ~ M A. An eigenvector is named after a declared mode when
    # its projection on the declared span reaches the overlap cut; a declared mode is flagged when its unit
    # amplitude vector projects on the free amplitude subspace (the span of the explained columns of A) by at least
    # the cut. Non-orthogonal declared modes are thus judged jointly: a mode that overlaps a free one is not called
    # free when its own amplitude is determined.
    flagged_rep, free_cols = [], []
    if decl:
        M = np.array([mz / np.linalg.norm(mz) for _, mz, _ in decl]).T
        A = np.linalg.pinv(M, rcond=1e-10) @ F if F.shape[1] else np.zeros((len(decl), 0))
    for j, k in enumerate(np.nonzero(flagged)[0]):
        v = V[:, k]
        rep = {"index": int(k), "eigenvalue_relative": float(lam[k] / lam_max)}
        if decl:
            span = float(np.linalg.norm(M @ A[:, j]))
            coeff = A[:, j]
            rep["projection_on_declared"] = span
            rep["declared_coefficients"] = {nm: float(c) for (nm, _, _), c in zip(decl, coeff)}
            if span >= inp["cut"]:
                rep["name"] = decl[int(np.argmax(np.abs(coeff)))][0]
                free_cols.append(coeff)
            else:
                rep["name"] = "undeclared"
        else:
            rep.update({"projection_on_declared": 0.0, "name": "undeclared"})
        flagged_rep.append(rep)
    S = None
    if free_cols:
        Us, ss, _ = np.linalg.svd(np.array(free_cols).T, full_matrices=False)
        S = Us[:, ss > 1e-10 * ss[0]]
    for j, (name, mz, rep) in enumerate(decl):
        free = float(np.linalg.norm(S[j])) if S is not None else 0.0
        mh = mz / np.linalg.norm(mz)
        rep.update({"projection_on_free_amplitudes": free, "flagged": free >= inp["cut"],
                    "rayleigh_eigenvalue_relative": float(mh @ H @ mh) / lam_max})
        a, s_a = mode_amplitude(np, mz, F, w, cov_w)
        rep.update({"amplitude": a, "amplitude_unit": "multiples of the declared vector"})
        if free >= inp["cut"]:
            rep.update({"amplitude_sigma": None,
                        "note": "free: projected out of the solution; amplitude not determined by this input"})
        else:
            rep["amplitude_sigma"] = s_a
    flags = ["unconstrained-mode"] if flagged_rep else []
    status = "not-converged" if reasons else "converged"
    corrections = {}
    for i, nm in enumerate(names):
        el = info[nm]["element"]
        corrections.setdefault(el, {})[info[nm]["dof"]] = {
            "value": float(x[i]), "sigma": float(sig[i]), "unit": "urad" if info[nm]["type"] == "rotation" else "um",
            "type": info[nm]["type"], "parameter": nm}
    kinds = sorted({g["kind"] for g in inp["groups"] if g["kind"] != "track"})
    out.update({
        "status": status, "flags": flags, "reasons": reasons, "warnings": warnings,
        "unconstrained_modes": sorted(r["name"] for r in modes_rep if r.get("flagged"))
        + (["undeclared"] if any(f["name"] == "undeclared" for f in flagged_rep) else []),
        "undeclared_flagged": sum(1 for f in flagged_rep if f["name"] == "undeclared"),
        "corrections": corrections,
        "spectrum": {"scaling": "each parameter divided by its tolerance (um by um, urad by urad)",
                     "eigenvalues_relative": [float(v / lam_max) for v in lam], "largest": lam_max,
                     "threshold_fraction": inp["frac"], "n_flagged": int(np.sum(flagged)),
                     "numerical_zeros": int(np.sum(lam < NUMERICAL_FLOOR * lam_max))},
        "flagged_eigenvectors": flagged_rep, "declared_modes": modes_rep,
        "constraints_used": {"group_kinds": kinds, "constraints": [c["name"] for c in inp["constraints"]],
                             "fixed_parameters": inp["fixed"]},
        "fit": {"chi2_at_zero_correction": chi2_0, "chi2_after": chi2_1, "ndof": ndof, "n_measurements": nmeas,
                "n_local": nloc, "n_free_parameters": n, "n_constraints": rank,
                "solve_relative_residual": rel, "beyond_linear_range": beyond},
    })
    out["_cov_x"] = (D[:, None] * cov_u * D[None, :]).tolist()
    return out, {"x": x, "w": w, "Z": Z, "F": F, "cov_w": cov_w, "D": D}


def mode_amplitude(np, mz, F, w, cov_w):
    """Amplitude of a declared vector mz (Z coordinates) in the solution w, from its component outside the flagged
    subspace (flagged directions are projected out of w), and its uncertainty; (None, None) if fully flagged."""
    t = mz - F @ (F.T @ mz) if F.shape[1] else mz
    den = float(t @ mz)
    if np.linalg.norm(t) < 1e-9 * np.linalg.norm(mz) or den <= 0:
        return None, None
    return float(t @ w / den), float(math.sqrt(max(t @ cov_w @ t, 0.0)) / den)


def load(path):
    p = Path(path)
    if not p.is_file():
        raise InputError(f"input file not found: {path}")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as e:
        raise InputError(f"cannot read {path}: {e}")


def inject(np, doc, mode, amplitude, seed):
    """The injection test: base and injected solves on the same derivatives, and the recovered amplitude."""
    inp = parse_input(doc)
    vec = None
    for m in inp["modes"]:
        if m["name"] == mode:
            vec = m["vector"]
    if vec is None:
        raise InputError(f"--mode {mode!r} is not a declared mode")
    rng = np.random.default_rng(seed) if seed is not None else None
    for g in inp["groups"]:
        rows = []
        for res, s, loc, gl in g["rows"]:
            base = float(rng.normal(0.0, s)) if rng is not None else res
            rows.append((base, s, loc, gl))
        g["rows"] = rows
    base_out, base_sol = solve(np, inp)
    for g in inp["groups"]:
        g["rows"] = [(res + amplitude * sum(d * vec.get(i, 0.0) for i, d in gl.items()), s, loc, gl)
                     for res, s, loc, gl in g["rows"]]
    inj_out, inj_sol = solve(np, inp)
    rec = {"mode": mode, "injected_amplitude": amplitude, "noise_seed": seed}
    if base_sol is None or inj_sol is None:
        rec["note"] = "a solve did not converge; no recovery computed"
        return inj_out, rec
    D, Z = inj_sol["D"], inj_sol["Z"]
    ms = np.zeros(len(D))
    for i, v in vec.items():
        ms[i] = v / D[i]
    flagged = next((m["flagged"] for m in inj_out["declared_modes"] if m["name"] == mode), None)
    a, s = mode_amplitude(np, Z.T @ ms, inj_sol["F"], inj_sol["w"] - base_sol["w"], inj_sol["cov_w"])
    rec.update({"recovered_amplitude": a, "flagged": flagged})
    if flagged or a is None:
        rec.update({"amplitude_sigma": None, "pull": None,
                    "note": "mode flagged unconstrained: projected out, so the injection is not recovered (by design)"})
    else:
        rec.update({"amplitude_sigma": s, "pull": (a - amplitude) / s if s > 0 else None,
                    "injected_over_sigma": amplitude / s if s > 0 else None})
    return inj_out, rec


EXAMPLE_PLANES_MM = (0.0, 150.0, 300.0, 450.0, 600.0, 750.0)
EXAMPLE_SHIFTS_UM = (0.0, 12.0, -8.0, 5.0, 20.0, 0.0)
EXAMPLE_SIGMA_UM = 5.0


def example_input(seed):
    """A seeded synthetic telescope input (standard library only): straight tracks x = a + b z, residual = dx of the
    plane + Gaussian noise (local parameters a, b in um and um per 1000 mm), the first and last plane fixed."""
    import random
    rng = random.Random(seed)
    params = [{"name": f"P{k}.dx", "element": f"P{k}", "dof": "dx", "type": "shift",
               "fixed": k in (0, len(EXAMPLE_PLANES_MM) - 1)} for k in range(len(EXAMPLE_PLANES_MM))]
    groups = []
    for t in range(200):
        meas = [{"residual": EXAMPLE_SHIFTS_UM[k] + rng.gauss(0.0, EXAMPLE_SIGMA_UM), "sigma": EXAMPLE_SIGMA_UM,
                 "local": [1.0, z / 1000.0], "global": {f"P{k}.dx": 1.0}} for k, z in enumerate(EXAMPLE_PLANES_MM)]
        groups.append({"id": f"b{t}", "kind": "track", "n_local": 2, "measurements": meas})
    zbar = sum(EXAMPLE_PLANES_MM) / len(EXAMPLE_PLANES_MM)
    return {"status_label": "synthetic", "status_labels": ["synthetic"], "not_observed": True,
            "description": "synthetic straight-track telescope written by alignment_solver.py example; the two "
            "fixed planes fix the shift and shear gauges",
            "parameters": params, "tolerances": {"shift": 10.0}, "threshold_fraction": 1e-8, "overlap_cut": 0.9,
            "declared_modes": [{"name": "shear", "vector": {f"P{k}.dx": z - zbar
                                                            for k, z in enumerate(EXAMPLE_PLANES_MM)}}],
            "constraints": [], "linear_range": {"shift": 100.0}, "groups": groups,
            "example_truth": {f"P{k}.dx": v for k, v in enumerate(EXAMPLE_SHIFTS_UM)
                              if k not in (0, len(EXAMPLE_PLANES_MM) - 1)}}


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
    """Map the run's own status through core.status.artifact_labels: a not-converged (negative) run adds failed and
    an incomplete one unvalidated to the labels already resolved, so a failed run is never labelled observed alone."""
    labels = artifact_labels(report["status"], report["status_labels"])
    if labels is None:  # no artifact may exist from this run; the caller reports it as rejected
        return
    report["status_labels"] = labels
    report["status_label"] = next((x for x in STICKY_LABELS if x in labels), labels[0])
    report["not_observed"] = any(x in NOT_OBSERVED_STATUSES for x in labels)


def np_errors():
    """numpy's linear-algebra error class when numpy is importable (an empty tuple otherwise)."""
    try:
        import numpy as np
    except ImportError:
        return ()
    return np.linalg.LinAlgError


def main(argv=None):
    ap = argparse.ArgumentParser(description="Track-based alignment solver with unconstrained-mode flags and "
                                 "weak-mode injection tests.")
    sub = ap.add_subparsers(dest="cmd")
    for name in ("solve", "inject"):
        sp = sub.add_parser(name)
        sp.add_argument("--input", required=True, help="alignment input JSON (see the module docstring)")
        sp.add_argument("--out", help="write the JSON report here as well as to stdout")
        sp.add_argument("--covariance", action="store_true",
                        help="include the covariance of the free parameters (projected, param units)")
        add_status_argument(sp, default=None, help_text="status label of the inputs, added to the sticky labels the "
                            "input carries (never replacing them; an upgrading label on such an input is rejected)")
        if name == "inject":
            sp.add_argument("--mode", required=True, help="name of the declared mode to inject")
            sp.add_argument("--amplitude", type=float, required=True, help="multiples of the declared vector")
            sp.add_argument("--noise-seed", type=int, help="replace the residuals by Gaussian noise (synthetic)")
    ex = sub.add_parser("example")
    ex.add_argument("--out", required=True, help="where to write the synthetic example input")
    ex.add_argument("--seed", type=int, default=1, help="random seed of the example (default 1)")
    args = ap.parse_args(argv)
    if args.cmd == "example":
        report = {"tool": "alignment_solver", "label": LABEL, "command": "example", "status_label": "synthetic",
                  "status_labels": ["synthetic"], "not_observed": True}
        try:
            Path(args.out).write_text(json.dumps(example_input(args.seed)) + "\n", encoding="utf-8")
        except OSError as e:
            report.update({"status": "rejected", "error": f"cannot write --out: {e}"})
            print(json.dumps(report, indent=1))
            return EXIT_BAD_INPUT
        report.update({"status": "written", "out": str(args.out), "seed": args.seed,
                       "next": f"alignment_solver.py solve --input {args.out}"})
        print(json.dumps(report, indent=1))
        return exit_code("written")
    if not args.cmd:
        ap.print_help()
        return EXIT_BAD_INPUT
    # inject: Gaussian noise, or an injected deformation inside the corrections, makes the output synthetic
    seeded = ["synthetic"] if args.cmd == "inject" and (args.noise_seed is not None or args.amplitude != 0) else []
    report = {"tool": "alignment_solver", "label": LABEL, "command": args.cmd}
    set_labels(report, None if seeded else args.status, seeded)
    try:
        doc = load(args.input)
        carried = [x for x in STICKY_LABELS if x in carried_labels(doc) + seeded]
        set_labels(report, None, carried)  # kept if --status upgrades
        set_labels(report, args.status, carried)
        if isinstance(doc, dict) and isinstance(doc.get("description"), str):
            report["input_description"] = doc["description"]
        try:
            import numpy as np
        except ImportError:
            report.update({"status": "missing-dependency", "reasons": ["numpy is required"],
                           "error": "numpy is required"})
            print(json.dumps(report, indent=1))
            return EXIT_INCOMPLETE
        np.seterr(all="ignore")  # overflow is caught below as a non-finite reduced system or result
        if args.cmd == "solve":
            out, _ = solve(np, parse_input(doc))
        else:
            if not math.isfinite(args.amplitude):
                raise InputError("--amplitude must be finite")
            out, rec = inject(np, doc, args.mode, args.amplitude, args.noise_seed)
            out["injection"] = rec
    except (InputError, ArithmeticError, ValueError, np_errors()) as e:
        msg = str(e) if isinstance(e, InputError) else f"numerical range: {type(e).__name__}: {e}"
        if getattr(e, "carried", None) is not None:  # rejected while reading the labels: what was carried so far
            set_labels(report, None, [x for x in STICKY_LABELS if x in e.carried + seeded])
        report.update({"status": "rejected", "reasons": [msg], "error": msg})
        print(json.dumps(report, indent=1))
        return EXIT_BAD_INPUT
    cov = out.pop("_cov_x", None)
    if getattr(args, "covariance", False) and cov is not None:
        out["covariance"] = {"parameters": parse_input(doc)["names"], "unit": "um and urad products",
                             "matrix": cov}
    report.update(out)
    add_run_status(report)
    if report.get("status") == "not-converged":
        report["error"] = "not converged: " + "; ".join(report.get("reasons") or ["see reasons"])
    try:
        text = json.dumps(report, indent=1, allow_nan=False)
    except ValueError:
        msg = "numerical range: a result is not finite; the inputs are outside the representable range"
        report = {"tool": "alignment_solver", "label": LABEL, "command": args.cmd,
                  "status_label": report["status_label"], "status_labels": report["status_labels"],
                  "not_observed": report["not_observed"],
                  "status": "rejected", "reasons": [msg], "error": msg}
        print(json.dumps(report, indent=1))
        return EXIT_BAD_INPUT
    if args.out:
        try:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
        except OSError as e:
            report = {"tool": "alignment_solver", "status": "rejected", "reasons": [f"cannot write --out: {e}"],
                      "error": f"cannot write --out: {e}", "status_label": report["status_label"],
                      "status_labels": report["status_labels"], "not_observed": report["not_observed"]}
            print(json.dumps(report, indent=1))
            return EXIT_BAD_INPUT
    print(text)
    return exit_code(report["status"])


if __name__ == "__main__":
    sys.exit(main())
