#!/usr/bin/env python3
"""The emulator-pbar model (cr-flux-fits P2, escalation 74 (3), plan of escalation 76 (d)): training, held-out
validation against the declared accuracy, the model file, and the evaluation the provider uses.

Model (per family BIG/SLIM and cross-section set; one model file each):
  background, per observable and data bin, on ln of the prediction:
      ln y(z_S, z_T) = Q(z_S) + J . (z_T - z_T0)
    Q a full quadratic in the source coordinates z_S (whitened gamma_inj_H, gamma_inj_He, delta_gamma_inj, ln abund_H,
    ln abund_He), fitted by least squares on the training design points and the stencil centre; J the transport
    Jacobian from the transport stencil (three-point derivative at the centre for unequal steps +h_plus, -h_minus
    along each transport coordinate; the diagonal curvature is computed and reported as a diagnostic only, the model
    stays linear in transport). ln is used because the predictions are positive and span decades, the source
    parameters are spectral indices and log-abundances (a primary flux is exactly linear in ln abund and in the index
    at fixed energy, a secondary nearly so), so ln y is much closer to the quadratic+linear form than y.
  dark matter, per template (halo, channel, mass), per observable and bin, on the excess itself (DM on minus DM off at
    the same transport point):
      excess(z_T, sigmav) = (sigmav / sigmav_ref) * (E0 + J_DM . (z_T - z_T0))
    linear in the transport coordinates (the same stencil construction) and exactly linear in <sigma v>.
  options (rule P2-R6 and its addendum, escalation 81; absent in a P2-R5 model): spec transport_curvature adds the
    stencil's diagonal second derivative 0.5 c_kk dz_k^2 along the named transport coordinates (background and DM);
    spec transport_cross: true (needs transport_curvature on every transport coordinate) makes the background's
    transport part a full quadratic, adding c_ij dz_i dz_j over every pair, fitted per pair from points of role
    train-transport-cross that move exactly two transport coordinates (background designs only). A design record's
    family may declare transport_curvature ('all' or eigen-direction indices) and transport_cross for convert-design.

Declared accuracy (ACCURACY_RULE, fixed in this file before any training; a model trained under another rule is
refused by the provider):
  background: |emulator - direct| <= 0.1 sigma_data in every data bin at every held-out point (sigma_data from the
    fit-ready record's total covariance; an observable given sigma_data null, the pbar flux of P2-R5, is reported);
  dark matter: |emulator - direct| / direct <= 0.05 in every bin where the direct excess is >= 0.01 of the direct
    DM-off background at that point; a template with no such bin at any held-out point has not been tested and fails;
  at least 20% held out (P2-R5): n_heldout >= 0.2 x n_total over the whole design (P2-R4: BIG 16/70, SLIM 15/65).
  Fail: the model is written with accuracy.passed false and the provider refuses it; nothing is retrained on held-out
  points (no loop).

Design and split (P2-R4): each point has a role declared before any output existed: train-transport (the centre,
flagged centre: true, and the +h_plus/-h_minus points along each transport coordinate), train-source (the quadratic
design), heldout-transport (TH), heldout-source (SH), heldout-joint (J: transport and sources both off centre, checking
the additive form). declare-split holds out every point whose role starts with 'heldout' and records the design's
canonical sha256; train recomputes the split from the design and refuses any other split or a changed design. The
background fit uses the centre and the train-source points (Q) and the train-transport points (J); a dark-matter
design has train-transport and held-out points only. convert-design turns one family of a P2-R4 design record
(p2-bg-design-1 style: A_T, t0, A_S, s0, points with label, role, z_T, dV_A_kms, z_S) into this format, ids equal
to the record's labels.

Domain (DOMAIN rule): the box-only rule of skills/hep-ml/scripts/check_surrogate_domain.py (a query is inside when
lo <= value <= hi for every feature of its training_domain) applied to the augmented features: every coordinate
(|z| <= 3 for the source coordinates and the declared bounds of the others), the norm of each declared ball (the
whitened transport block: ||z_T|| <= 2), and the physical parameters' declared bounds (for example delta_gamma_inj >=
0 and the provider's declared domain). domain_payload() gives check_surrogate_domain.py's input for any points.
Every design point must lie inside the declared domain (a design pulled toward the centre along its ray does).

Usage:
  python3 emulator_pbar_model.py convert-design --record DESIGN_RECORD.json --family BIG --fixed FIXED.json \
      --out-coordinates COORDS.json --out-design DESIGN.json
  python3 emulator_pbar_model.py declare-split --design DESIGN.json --kind background|dm --out SPLIT.json
  python3 emulator_pbar_model.py train --coordinates COORDS.json --targets TARGETS.json \
      --background-design D.json --background-split S.json --background-runs R.json \
      [--dm-design D.json --dm-split S.json --dm-runs R.json --dm-templates T.json] \
      --out-model MODEL.json --out-summary RUN_SUMMARY.json [--status synthetic ...]
  (then skills/hep-ml/scripts/write_ml_artifact.py --run-summary RUN_SUMMARY.json --output-semantics regression-value
   writes the ml-artifact the provider emulator_pbar_provider.py reads; the model file must sit beside it)
Exit codes: 0 written and the declared accuracy passed (declare-split: written), 1 written but the declared accuracy
failed, 2 bad input, 3 NumPy missing. One JSON object with "status" on stdout.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parents[2]
sys.dont_write_bytecode = True
if str(PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(PLUGIN_ROOT))
from core.provider.hashing import canonical_sha256  # noqa: E402

FORMAT = "emulator-pbar/1"
SPLIT_FORMAT = "emulator-pbar-split/1"
ROLES = ("train-transport", "train-source", "heldout-transport", "heldout-source", "heldout-joint",  # P2-R4
         "train-transport-cross")                                                                    # P2-R6 addendum
CROSS_ROLE = "train-transport-cross"
KINDS = ("background", "dm")
BLOCK_KINDS = ("source", "transport")
TRANSFORMS = ("linear", "log")
STEP_ATOL = 1e-9          # a stencil point differs from the centre along one coordinate only (others within this)
FIXED_RTOL = 1e-12        # a fixed parameter given in a point equals its value
MASS_RTOL = 1e-9          # a requested dm_mass_gev equals a template mass
DOMAIN_RTOL = 1e-9        # declared domain bounds widened by this x max(1, |bound|) (floating-point round trips)

# The declared accuracy (VALIDATION CRFLUX-P2, escalation 76 (d)); committed before any training.
ACCURACY_RULE = {
    "background": {"space": "linear (exp of the emulated ln prediction)", "statistic": "|emulator - direct| / sigma_data",
                   "max": 0.1, "where": "every data bin of every observable with a sigma_data at every held-out point; "
                                        "an observable whose sigma_data is null (the pbar flux, P2-R5) is reported, "
                                        "not judged"},
    "dm": {"statistic": "|emulator - direct| / direct (excess = DM on - DM off, at sigmav_ref)", "max": 0.05,
           "where": "every bin where the direct excess >= 0.01 x the direct DM-off background, at every held-out "
                    "point; a template with no such bin is untested and fails",
           "excess_min_fraction": 0.01},
    "held_out": {"min_fraction_of_total": 0.2,
                 "rule": "held out = every design point whose declared role starts with 'heldout' (P2-R4: TH, SH and "
                         "J), fixed in the design before any output; n_heldout >= 0.2 x n_total"},
    "on_failure": "the emulator is not usable; no retraining on held-out points",
}
BACKGROUND_MAX_SIGMA = ACCURACY_RULE["background"]["max"]
DM_MAX_RELATIVE = ACCURACY_RULE["dm"]["max"]
DM_EXCESS_MIN_FRACTION = ACCURACY_RULE["dm"]["excess_min_fraction"]
HELD_OUT_MIN_FRACTION = ACCURACY_RULE["held_out"]["min_fraction_of_total"]
DOMAIN_RULE = ("box-only rule of skills/hep-ml/scripts/check_surrogate_domain.py (inside iff lo <= value <= hi for "
               "every feature) on the coordinates, the norms of the declared balls and the physical parameters, "
               "bounds widened by 1e-9 x max(1, |bound|)")


class InputError(ValueError):
    """Unusable input (exit 2)."""


def rule_sha256() -> str:
    return canonical_sha256(ACCURACY_RULE)


# ------------------------------------------------------------------------------------------ coordinates (stdlib)
def check_coordinates(spec) -> list[str]:
    """Problems of a coordinates spec: {"blocks": [{"name", "kind" source|transport, "parameters", "transforms",
    "centre" (physical values), "whitening" (square matrix W: z = W (u - u0), u = ln x for transform log),
    "coordinates" (names)}], "fixed": {param: value}, "domain": {"box": {coordinate: [lo, hi]}, "balls": [{"name",
    "coordinates", "radius"}], "parameters": {param: [lo, hi]}}}."""
    if not isinstance(spec, dict) or not isinstance(spec.get("blocks"), list) or not spec["blocks"]:
        return ["coordinates: an object with a non-empty 'blocks' list"]
    problems, coords, params = [], [], []
    for i, b in enumerate(spec["blocks"]):
        w = f"blocks[{i}]"
        if not isinstance(b, dict):
            problems.append(f"{w}: an object")
            continue
        if b.get("kind") not in BLOCK_KINDS:
            problems.append(f"{w}.kind: one of {list(BLOCK_KINDS)}")
        n = len(b.get("parameters") or [])
        if not n or len(b.get("transforms") or []) != n or len(b.get("centre") or []) != n \
                or len(b.get("coordinates") or []) != n:
            problems.append(f"{w}: parameters, transforms, centre and coordinates of one length")
            continue
        if any(t not in TRANSFORMS for t in b["transforms"]):
            problems.append(f"{w}.transforms: each one of {list(TRANSFORMS)}")
        m = b.get("whitening")
        if not (isinstance(m, list) and len(m) == n and all(isinstance(r, list) and len(r) == n for r in m)
                and all(_finite(v) for r in m for v in r)):
            problems.append(f"{w}.whitening: an {n}x{n} matrix of finite numbers")
        if not all(_finite(v) for v in b["centre"]) or any(
                t == "log" and not (_finite(v) and v > 0) for t, v in zip(b["transforms"], b["centre"])):
            problems.append(f"{w}.centre: finite numbers (positive for transform log)")
        coords += list(b["coordinates"])
        params += list(b["parameters"])
    fixed = spec.get("fixed") or {}
    if not isinstance(fixed, dict) or not all(_finite(v) for v in fixed.values()):
        problems.append("fixed: parameter -> finite number")
        fixed = {}
    for name, n in (("coordinate", coords), ("parameter", params + list(fixed))):
        if len(set(n)) != len(n):
            problems.append(f"a {name} name is used twice")
    if set(coords) & set(params + list(fixed)):
        problems.append("coordinate and parameter names must differ")
    dom = spec.get("domain")
    if not isinstance(dom, dict) or not isinstance(dom.get("box"), dict):
        return problems + ["domain: {'box': {coordinate: [lo, hi]}, 'balls': [...], 'parameters': {...}}"]
    if set(dom["box"]) != set(coords):
        problems.append("domain.box: one [lo, hi] for every coordinate")
    for key, rng in list(dom["box"].items()) + list((dom.get("parameters") or {}).items()):
        if not (isinstance(rng, list) and len(rng) == 2 and all(_finite(v) for v in rng) and rng[0] <= rng[1]):
            problems.append(f"domain: {key}: [lo, hi] with lo <= hi")
    for key in dom.get("parameters") or {}:
        if key not in params:
            problems.append(f"domain.parameters: {key} is not a coordinate parameter")
    curv = spec.get("transport_curvature", [])
    tcoords = [c for b in spec["blocks"] if isinstance(b, dict) and b.get("kind") == "transport"
               for c in b.get("coordinates") or []]
    if not (isinstance(curv, list) and all(isinstance(c, str) for c in curv) and len(set(curv)) == len(curv)
            and set(curv) <= set(tcoords)):
        problems.append("transport_curvature: distinct transport coordinate names (rule P2-R6)")
    cross = spec.get("transport_cross", False)
    if cross not in (True, False):
        problems.append("transport_cross: true or false (rule P2-R6 addendum)")
    elif cross and not (isinstance(curv, list) and set(curv) == set(tcoords)):
        problems.append("transport_cross: true needs transport_curvature on every transport coordinate (the full "
                        "transport quadratic, rule P2-R6 addendum)")
    for j, ball in enumerate(dom.get("balls") or []):
        if not (isinstance(ball, dict) and isinstance(ball.get("name"), str) and ball.get("coordinates")
                and set(ball["coordinates"]) <= set(coords) and _finite(ball.get("radius")) and ball["radius"] > 0):
            problems.append(f"domain.balls[{j}]: name, coordinates (declared) and radius > 0")
    return problems


def _finite(v) -> bool:
    return not isinstance(v, bool) and isinstance(v, (int, float)) and math.isfinite(float(v))


def coordinate_names(spec, kind: str | None = None) -> list[str]:
    return [c for b in spec["blocks"] if kind is None or b["kind"] == kind for c in b["coordinates"]]


def coordinate_parameters(spec, kinds=BLOCK_KINDS) -> list[str]:
    return [p for b in spec["blocks"] if b["kind"] in kinds for p in b["parameters"]]


def to_coordinates(spec, params: dict, kinds=BLOCK_KINDS) -> dict:
    """{coordinate: z} for the blocks of the given kinds. Raises KeyError for a missing parameter, ValueError for a
    non-positive value of a log parameter."""
    out = {}
    for b in spec["blocks"]:
        if b["kind"] not in kinds:
            continue
        du = []
        for p, t, c in zip(b["parameters"], b["transforms"], b["centre"]):
            x = float(params[p])
            if t == "log":
                if not x > 0:
                    raise ValueError(f"{p} must be positive (log coordinate), got {x!r}")
                du.append(math.log(x) - math.log(c))
            else:
                du.append(x - c)
        for name, row in zip(b["coordinates"], b["whitening"]):
            out[name] = sum(w * d for w, d in zip(row, du))
    return out


def domain_features(spec) -> list[str]:
    dom = spec["domain"]
    return (coordinate_names(spec) + [f"norm_{b['name']}" for b in dom.get("balls") or []]
            + sorted(dom.get("parameters") or {}))


def _widened(lo: float, hi: float) -> list[float]:
    return [lo - DOMAIN_RTOL * max(1.0, abs(lo)), hi + DOMAIN_RTOL * max(1.0, abs(hi))]


def training_domain(spec) -> dict:
    """{feature: [lo, hi]}: check_surrogate_domain.py's training_domain of the augmented features, each declared bound
    widened by DOMAIN_RTOL x max(1, |bound|) (a design point on the boundary, e.g. an axial point at |z| = 3, must
    not fall outside by the rounding of its whitening round trip)."""
    dom = spec["domain"]
    out = {c: _widened(*map(float, dom["box"][c])) for c in coordinate_names(spec)}
    for b in dom.get("balls") or []:
        out[f"norm_{b['name']}"] = _widened(0.0, float(b["radius"]))
    for p in sorted(dom.get("parameters") or {}):
        out[p] = _widened(*map(float, dom["parameters"][p]))
    return out


def feature_values(spec, params: dict, z: dict | None = None) -> list[float]:
    """The augmented feature vector of one point (domain_features order)."""
    z = z if z is not None else to_coordinates(spec, params)
    dom = spec["domain"]
    row = [z[c] for c in coordinate_names(spec)]
    row += [math.sqrt(sum(z[c] ** 2 for c in b["coordinates"])) for b in dom.get("balls") or []]
    row += [float(params[p]) for p in sorted(dom.get("parameters") or {})]
    return row


def domain_status(spec, params: dict, kinds=BLOCK_KINDS) -> tuple[str, list[str]]:
    """('inside' | 'outside', the features outside): the box-only rule of check_surrogate_domain.py on the augmented
    features. With kinds ('transport',) only the transport coordinates, the balls on them and their parameters."""
    z = to_coordinates(spec, params, kinds)
    feats, box = domain_features(spec), training_domain(spec)
    full = {}
    dom = spec["domain"]
    for c in coordinate_names(spec):
        if c in z:
            full[c] = z[c]
    for b in dom.get("balls") or []:
        if all(c in z for c in b["coordinates"]):
            full[f"norm_{b['name']}"] = math.sqrt(sum(z[c] ** 2 for c in b["coordinates"]))
    wanted = set(coordinate_parameters(spec, kinds))
    for p in dom.get("parameters") or {}:
        if p in wanted:
            full[p] = float(params[p])
    out = [f for f in feats if f in full and not (math.isfinite(full[f]) and box[f][0] <= full[f] <= box[f][1])]
    return ("outside" if out else "inside"), out


def domain_payload(spec, points: list[dict]) -> dict:
    """check_surrogate_domain.py's input for these points (method box-only): the same verdicts as domain_status."""
    return {"features": domain_features(spec), "training_domain": training_domain(spec),
            "queries": [feature_values(spec, p) for p in points]}


# ------------------------------------------------------------------------------------------ evaluation (stdlib)
def quadratic_terms(d: int) -> list[list[int]]:
    """[] for the constant, [i] linear, [i, j] (i <= j) quadratic: the order of the coefficients."""
    return [[]] + [[i] for i in range(d)] + [[i, j] for i in range(d) for j in range(i, d)]


def quadratic_features(zs: list[float], terms) -> list[float]:
    return [math.prod(zs[i] for i in t) if t else 1.0 for t in terms]


def background_ln(model: dict, z: dict) -> dict:
    """{observable: [ln y per bin]} of the background model at coordinates z."""
    bg = model["background"]
    phi = quadratic_features([z[c] for c in bg["source_coordinates"]], bg["quadratic_terms"])
    dt = [z[c] - c0 for c, c0 in zip(bg["transport_coordinates"], bg["centre_transport"])]
    out = {}
    for obs in bg["observables"]:
        oid = obs["id"]
        out[oid] = [sum(a * f for a, f in zip(coef, phi)) + sum(j * d for j, d in zip(jac, dt))
                    for coef, jac in zip(bg["coefficients"][oid], bg["jacobian"][oid])]
        _add_curvature(out[oid], bg, oid, dt)
        _add_cross(out[oid], bg, oid, dt)
    return out


def _add_curvature(values: list, block: dict, oid: str, dt: list[float]) -> None:
    """Add 0.5 c (dz)^2 along the block's declared curvature coordinates (rule P2-R6; none in a P2-R5 model)."""
    curv = block.get("curvature") or {}
    if not curv.get("coordinates"):
        return
    idx = [block["transport_coordinates"].index(c) for c in curv["coordinates"]]
    for k, row in enumerate(curv["values"][oid]):
        values[k] += 0.5 * sum(c * dt[i] * dt[i] for c, i in zip(row, idx))


def _add_cross(values: list, block: dict, oid: str, dt: list[float]) -> None:
    """Add c_ij dz_i dz_j over the block's transport pairs (rule P2-R6 addendum; none in other models)."""
    cross = block.get("cross") or {}
    if not cross.get("pairs"):
        return
    idx = [(block["transport_coordinates"].index(a), block["transport_coordinates"].index(b)) for a, b in cross["pairs"]]
    for k, row in enumerate(cross["values"][oid]):
        values[k] += sum(c * dt[i] * dt[j] for c, (i, j) in zip(row, idx))


def background(model: dict, z: dict) -> dict:
    return {k: [math.exp(v) for v in vals] for k, vals in background_ln(model, z).items()}


def dm_template(model: dict, mass_gev: float) -> dict | None:
    for t in (model.get("dm") or {}).get("templates") or []:
        if abs(t["mass_gev"] - mass_gev) <= MASS_RTOL * abs(t["mass_gev"]):
            return t
    return None


def dm_excess(model: dict, template: dict, z: dict, sigmav: float) -> dict:
    """{observable: [excess per bin]} of one template at transport coordinates z and <sigma v>: exactly linear in
    sigmav."""
    dm = model["dm"]
    dt = [z[c] - c0 for c, c0 in zip(dm["transport_coordinates"], dm["centre_transport"])]
    scale = float(sigmav) / template["sigmav_ref_cm3_s"]
    out = {}
    for oid in template["centre"]:
        vals = [e0 + sum(j * d for j, d in zip(jac, dt)) for e0, jac in zip(template["centre"][oid],
                                                                           template["jacobian"][oid])]
        _add_curvature(vals, {"transport_coordinates": dm["transport_coordinates"],
                              "curvature": template.get("curvature")}, oid, dt)
        out[oid] = [scale * v for v in vals]
    return out


# ------------------------------------------------------------------------------------------ accuracy (stdlib)
def background_accuracy(model: dict, spec, held_out: list[dict], sigma_data: dict) -> dict:
    """The background rule at the held-out points [{id, params, observables}]."""
    rows, worst = [], {"value": 0.0}
    for rec in held_out:
        pred = background(model, to_coordinates(spec, rec["params"]))
        point_max = 0.0
        for oid, direct in rec["observables"].items():
            if sigma_data.get(oid) is None:
                continue        # reported only (max_relative_error below)
            for k, (e, d, s) in enumerate(zip(pred[oid], direct, sigma_data[oid])):
                dev = abs(e - d) / s
                if not dev <= point_max:   # NaN propagates as a failure
                    point_max = dev
                if not dev <= worst["value"]:
                    worst = {"value": dev, "point": rec["id"], "observable": oid, "bin": k}
        rows.append({"id": rec["id"], "max_dev_over_sigma": point_max,
                     "max_relative_error": max(abs(e - d) / abs(d) for oid, direct in rec["observables"].items()
                                               for e, d in zip(pred[oid], direct)),
                     "passed": point_max <= BACKGROUND_MAX_SIGMA})
    return {"points": rows, "worst": worst, "n_held_out": len(rows),
            "passed": bool(rows) and all(r["passed"] for r in rows)}


def dm_accuracy(model: dict, spec, held_out: list[dict]) -> dict:
    """The dark-matter rule at the held-out points [{id, params, dm_off, dm_on: {key: {obs: [...]}}}]."""
    per_template = {}
    for t in model["dm"]["templates"]:
        rows, tested, worst = [], 0, {"value": 0.0}
        for rec in held_out:
            z = to_coordinates(spec, rec["params"], ("transport",))
            emu = dm_excess(model, t, z, t["sigmav_ref_cm3_s"])
            point_max, point_tested = 0.0, 0
            for oid, on in rec["dm_on"][t["key"]].items():
                off = rec["dm_off"][oid]
                for k, (e, a, b) in enumerate(zip(emu[oid], on, off)):
                    direct = a - b
                    if not direct >= DM_EXCESS_MIN_FRACTION * b:
                        continue
                    point_tested += 1
                    rel = abs(e - direct) / direct
                    if not rel <= point_max:
                        point_max = rel
                    if not rel <= worst["value"]:
                        worst = {"value": rel, "point": rec["id"], "observable": oid, "bin": k}
            tested += point_tested
            rows.append({"id": rec["id"], "bins_tested": point_tested, "max_relative_error": point_max,
                         "passed": point_max <= DM_MAX_RELATIVE})
        per_template[t["key"]] = {"points": rows, "bins_tested": tested, "worst": worst,
                                  "passed": bool(rows) and tested > 0 and all(r["passed"] for r in rows)}
    return {"templates": per_template, "n_held_out": len(held_out),
            "passed": bool(per_template) and all(v["passed"] for v in per_template.values())}


# ------------------------------------------------------------------------------------------ design and split
def check_design(design, kind: str) -> list[str]:
    """Problems of a design {"points": [{"id", "role" (ROLES), "params", "centre": true on exactly one
    train-transport point}]}. A dark-matter design has no train-source points (its model is the transport stencil)."""
    if not isinstance(design, dict) or not isinstance(design.get("points"), list) or not design["points"]:
        return ["design: {'points': [{'id', 'role', 'params', 'centre'?}, ...]}"]
    problems, ids = [], []
    for i, p in enumerate(design["points"]):
        if not (isinstance(p, dict) and isinstance(p.get("id"), str) and p["id"] and p.get("role") in ROLES
                and isinstance(p.get("params"), dict) and all(_finite(v) for v in p["params"].values())
                and p.get("centre", False) in (True, False)):
            problems.append(f"points[{i}]: id (string), role ({'/'.join(ROLES)}), params (finite numbers) and an "
                            "optional boolean centre")
            continue
        ids.append(p["id"])
    if len(set(ids)) != len(ids):
        problems.append("a design id is used twice")
    if kind not in KINDS:
        problems.append(f"kind: one of {list(KINDS)}")
    centres = [p for p in design["points"] if isinstance(p, dict) and p.get("centre") is True]
    if len(centres) != 1 or centres[0].get("role") != "train-transport":
        problems.append("exactly one point carries centre: true, and its role is train-transport")
    if kind == "dm" and any(isinstance(p, dict) and p.get("role") == "train-source" for p in design["points"]):
        problems.append("a dark-matter design has no train-source points")
    if kind == "dm" and any(isinstance(p, dict) and p.get("role") == CROSS_ROLE for p in design["points"]):
        problems.append("a dark-matter design has no train-transport-cross points (background only)")
    return problems


def declare_split(design: dict, kind: str) -> dict:
    """The held-out split of a design, from its declared roles alone (no output): every point whose role starts with
    'heldout' is held out; n_heldout >= HELD_OUT_MIN_FRACTION x n_total is required."""
    problems = check_design(design, kind)
    if problems:
        raise InputError("; ".join(problems))
    pts = design["points"]
    held = sorted(p["id"] for p in pts if p["role"].startswith("heldout"))
    n_total = len(pts)
    if not held or len(held) < HELD_OUT_MIN_FRACTION * n_total:
        raise InputError(f"{len(held)} held-out points of {n_total}: the declared rule needs n_heldout >= "
                         f"{HELD_OUT_MIN_FRACTION:g} x n_total")
    roles = {r: sum(p["role"] == r for p in pts) for r in ROLES
             if r != CROSS_ROLE or any(p["role"] == CROSS_ROLE for p in pts)}
    return {"format": SPLIT_FORMAT, "kind": kind, "design_sha256": canonical_sha256(design),
            "rule": ACCURACY_RULE["held_out"]["rule"], "held_out": held,
            "training": sorted(p["id"] for p in pts if not p["role"].startswith("heldout")),
            "n_total": n_total, "n_held_out": len(held), "roles": roles}


def verify_split(design: dict, split: dict, kind: str) -> None:
    if not isinstance(split, dict) or split.get("format") != SPLIT_FORMAT or split.get("kind") != kind:
        raise InputError(f"the {kind} split is not an {SPLIT_FORMAT} split of kind {kind}")
    if split.get("design_sha256") != canonical_sha256(design):
        raise InputError(f"the {kind} split was declared for another design (design sha256 differs)")
    if declare_split(design, kind) != split:
        raise InputError(f"the {kind} split is not the split the design's declared roles give")
    if set(split["held_out"]) & set(split["training"]):
        raise InputError(f"the {kind} split's held-out and training ids overlap")


def _stencil(spec, design: dict, coords: list[str], kinds) -> tuple[dict, dict, dict]:
    """(centre point, {coordinate: (plus point, h_plus, minus point, h_minus)}, z of every point): the train-transport
    points, each differing from the centre along exactly one transport coordinate."""
    z = {p["id"]: to_coordinates(spec, p["params"], kinds) for p in design["points"]}
    centre = next(p for p in design["points"] if p.get("centre") is True)
    zc = z[centre["id"]]
    steps: dict = {c: {} for c in coords}
    for p in design["points"]:
        if p["role"] != "train-transport" or p is centre:
            continue
        moved = [c for c in zc if abs(z[p["id"]][c] - zc[c]) > STEP_ATOL]
        if len(moved) != 1 or moved[0] not in coords:
            raise InputError(f"train-transport point {p['id']} must differ from the centre along exactly one "
                             f"transport coordinate (moved: {moved})")
        c = moved[0]
        h = z[p["id"]][c] - zc[c]
        side = "plus" if h > 0 else "minus"
        if side in steps[c]:
            raise InputError(f"two train-transport points on the {side} side of {c}")
        steps[c][side] = (p, abs(h))
    missing = [c for c in coords if set(steps[c]) != {"plus", "minus"}]
    if missing:
        raise InputError(f"the transport stencil lacks a plus and a minus point along {missing}")
    return centre, {c: (s["plus"][0], s["plus"][1], s["minus"][0], s["minus"][1]) for c, s in steps.items()}, z


def three_point(f0: float, fp: float, fm: float, hp: float, hm: float) -> tuple[float, float]:
    """(first derivative, second derivative) at 0 from f(0), f(+hp), f(-hm): exact for a quadratic."""
    den = hp * hm * (hp + hm)
    return ((hm * hm * (fp - f0) + hp * hp * (f0 - fm)) / den, 2.0 * (hm * (fp - f0) + hp * (fm - f0)) / den)


# ------------------------------------------------------------------------------------------ training (numpy)
def _vector(runs: dict, pid: str, oid: str, n: int, where: str) -> list[float]:
    try:
        v = runs[pid][oid] if where == "" else runs[pid][where][oid]
    except (KeyError, TypeError):
        raise InputError(f"run {pid} has no {where + ' ' if where else ''}{oid} values") from None
    if not (isinstance(v, list) and len(v) == n and all(_finite(x) for x in v)):
        raise InputError(f"run {pid} {where} {oid}: {n} finite values")
    return [float(x) for x in v]


def train_background(spec, targets: dict, design: dict, split: dict, runs: dict) -> tuple[dict, list[dict]]:
    """(background block, held-out records). Uses only the training ids of the split."""
    import numpy as np

    verify_split(design, split, "background")
    observables = targets["observables"]
    sources, transports = coordinate_names(spec, "source"), coordinate_names(spec, "transport")
    centre, steps, z = _stencil(spec, design, transports, BLOCK_KINDS)
    held = set(split["held_out"])
    out_runs = {}
    for p in design["points"]:
        status, why = domain_status(spec, p["params"])
        if status != "inside":
            raise InputError(f"design point {p['id']} is outside the declared domain ({why})")
        if p["id"] in held:
            continue
        out_runs[p["id"]] = {o["id"]: _vector(runs, p["id"], o["id"], len(o["edges"]) - 1, "observables")
                             for o in observables}
        if any(v <= 0 for vals in out_runs[p["id"]].values() for v in vals):
            raise InputError(f"run {p['id']}: background predictions must be positive (modelled in ln)")
    zc = z[centre["id"]]
    terms = quadratic_terms(len(sources))
    fit_ids = [centre["id"]] + sorted(p["id"] for p in design["points"] if p["role"] == "train-source")
    if len(fit_ids) < len(terms):
        raise InputError(f"{len(fit_ids)} points for {len(terms)} quadratic coefficients")
    a = np.array([quadratic_features([z[i][c] for c in sources], terms) for i in fit_ids])
    if np.linalg.matrix_rank(a) < len(terms):
        raise InputError("the quadratic design matrix is rank deficient")
    dt = np.array([[z[i][c] - zc[c] for c in transports] for i in fit_ids])
    coefficients, jacobian, curvature = {}, {}, {}
    for o in observables:
        oid = o["id"]
        ln = {i: np.log(out_runs[i][oid]) for i in out_runs}
        jac, curv = [], []
        for c in transports:
            pp, hp, pm, hm = steps[c]
            d1, d2 = three_point(ln[centre["id"]], ln[pp["id"]], ln[pm["id"]], hp, hm)
            jac.append(d1)
            curv.append(d2)
        jac = np.array(jac).T                                      # bins x transport
        y = np.array([ln[i] for i in fit_ids]) - dt @ jac.T         # points x bins
        for jx, c in enumerate(transports):
            if c in (spec.get("transport_curvature") or []):
                y = y - 0.5 * np.outer(dt[:, jx] ** 2, np.array(curv[jx]))
        coef, *_ = np.linalg.lstsq(a, y, rcond=None)                # terms x bins
        coefficients[oid] = coef.T.tolist()
        jacobian[oid] = jac.tolist()
        curvature[oid] = np.array(curv).T.tolist()
    block = {"space": "ln", "observables": observables, "source_coordinates": sources,
             "transport_coordinates": transports, "centre_transport": [zc[c] for c in transports],
             "quadratic_terms": terms, "coefficients": coefficients, "jacobian": jacobian,
             "steps": {c: {"h_plus": steps[c][1], "h_minus": steps[c][3]} for c in transports},
             "curvature_diagnostic": {"note": "second derivative of ln y along each transport coordinate from the "
                                              "same three points; reported only, the model is linear in transport",
                                      "max_abs": {c: float(np.max(np.abs([curvature[o["id"]][k][j] for o in observables
                                                                          for k in range(len(o["edges"]) - 1)])))
                                                  for j, c in enumerate(transports)},
                                      "values": curvature},
             "training_ids": fit_ids + sorted(steps[c][s]["id"] for c in transports for s in (0, 2))}
    curv_coords = list(spec.get("transport_curvature") or [])
    if curv_coords:
        ix = [transports.index(c) for c in curv_coords]
        block["curvature"] = {"rule": "P2-R6: diagonal second derivative along these transport coordinates, from the "
                                      "same three stencil points, added as 0.5 c (dz)^2",
                              "coordinates": curv_coords,
                              "values": {o["id"]: [[row[i] for i in ix] for row in curvature[o["id"]]]
                                         for o in observables}}
    cross_ids = sorted(p["id"] for p in design["points"] if p["role"] == CROSS_ROLE)
    if cross_ids and not spec.get("transport_cross"):
        raise InputError("train-transport-cross points need transport_cross: true in the coordinates spec")
    if spec.get("transport_cross"):
        block["cross"] = _train_cross(design, z, zc, transports, cross_ids, centre["id"], out_runs, observables,
                                      jacobian, curvature)
        block["training_ids"] = block["training_ids"] + cross_ids
        block["curvature_diagnostic"]["note"] = ("second derivative of ln y along each transport coordinate from the "
                                                 "same three points; with transport_cross the model uses all of them")
    held_records = [{"id": p["id"], "params": p["params"],
                     "observables": {o["id"]: _vector(runs, p["id"], o["id"], len(o["edges"]) - 1, "observables")
                                     for o in observables}}
                    for p in design["points"] if p["id"] in held]
    return block, held_records


def _train_cross(design, z, zc, transports, cross_ids, centre_id, out_runs, observables, jacobian, curvature):
    """Rule P2-R6 addendum: the transport cross terms c_ij of ln y. Each train-transport-cross point moves exactly two
    transport coordinates (i, j) from the centre; its residual r = ln y - ln y(centre) - J.dz - 0.5 sum_k c_kk dz_k^2
    (J and c_kk from the stencil) gives c_ij by least squares over the pair's points: c_ij = sum r dz_i dz_j / sum
    (dz_i dz_j)^2 (with a symmetric pair +(a, b), -(a, b) the mixed third-order terms cancel). Every pair of transport
    coordinates needs at least one point."""
    import numpy as np

    pairs = [(a, b) for i, a in enumerate(transports) for b in transports[i + 1:]]
    by_pair: dict = {pr: [] for pr in pairs}
    for pid in cross_ids:
        moved = [c for c in zc if abs(z[pid][c] - zc[c]) > STEP_ATOL]
        if len(moved) != 2 or not set(moved) <= set(transports):
            raise InputError(f"train-transport-cross point {pid} must differ from the centre along exactly two "
                             f"transport coordinates (moved: {moved})")
        by_pair[tuple(c for c in transports if c in moved)].append(pid)
    missing = [list(pr) for pr in pairs if not by_pair[pr]]
    if missing:
        raise InputError(f"no train-transport-cross point for the transport pairs {missing}")
    values = {}
    for o in observables:
        oid = o["id"]
        jac, curv = np.array(jacobian[oid]), np.array(curvature[oid])       # bins x transport
        ln0 = np.log(out_runs[centre_id][oid])
        cols = []
        for a, b in pairs:
            num, den = 0.0, 0.0
            for pid in by_pair[(a, b)]:
                dz = np.array([z[pid][c] - zc[c] for c in transports])
                r = np.log(out_runs[pid][oid]) - ln0 - jac @ dz - 0.5 * curv @ (dz * dz)
                w = dz[transports.index(a)] * dz[transports.index(b)]
                num, den = num + r * w, den + w * w
            cols.append(num / den)
        values[oid] = np.array(cols).T.tolist()                            # bins x pairs
    return {"rule": "P2-R6 addendum (escalation 81): full transport quadratic; c_ij dz_i dz_j over every pair, from "
                    "the train-transport-cross points (least squares per pair) after the stencil's linear and "
                    "diagonal terms", "pairs": [list(pr) for pr in pairs],
            "points": {f"{a}|{b}": by_pair[(a, b)] for a, b in pairs}, "values": values}


def train_dm(spec, design: dict, split: dict, runs: dict, templates_doc: dict, observables: list[dict]):
    """(dm block, held-out records): per template the excess at the centre and its transport Jacobian.
    templates_doc = {"observables": [ids with a dark-matter excess, e.g. pbar and pbar/p], "templates": [{"key",
    "halo", "channel", "mass_gev", "sigmav_ref_cm3_s"}]}; the other observables get no excess."""
    verify_split(design, split, "dm")
    if not isinstance(templates_doc, dict) or not isinstance(templates_doc.get("templates"), list) \
            or not templates_doc["templates"] or not isinstance(templates_doc.get("observables"), list):
        raise InputError("dm templates: {'observables': [ids], 'templates': [{key, halo, channel, mass_gev, "
                         "sigmav_ref_cm3_s}]}")
    templates = templates_doc["templates"]
    unknown = set(templates_doc["observables"]) - {o["id"] for o in observables}
    if unknown or not templates_doc["observables"]:
        raise InputError(f"dm templates: observables must be among the targets' (unknown {sorted(unknown)})")
    observables = [o for o in observables if o["id"] in templates_doc["observables"]]
    transports = coordinate_names(spec, "transport")
    centre, steps, z = _stencil(spec, design, transports, ("transport",))
    held = set(split["held_out"])
    keys = [t["key"] for t in templates]
    if len(set(keys)) != len(keys) or not all(isinstance(t, dict) and _finite(t.get("mass_gev")) and _finite(t.get("sigmav_ref_cm3_s"))
                                              and t["sigmav_ref_cm3_s"] > 0 for t in templates):
        raise InputError("dm templates: distinct keys, finite mass_gev, sigmav_ref_cm3_s > 0")
    masses = [t["mass_gev"] for t in templates]
    if len(set(masses)) != len(masses):
        raise InputError("dm templates: one template per mass (one halo and channel per model)")
    nb = {o["id"]: len(o["edges"]) - 1 for o in observables}

    def excess(pid, key):
        return {oid: [a - b for a, b in zip(_vector(runs[pid]["dm_on"], key, oid, n, ""),
                                            _vector(runs, pid, oid, n, "dm_off"))] for oid, n in nb.items()}

    for p in design["points"]:
        status, why = domain_status(spec, p["params"], ("transport",))
        if status != "inside":
            raise InputError(f"dm design point {p['id']} is outside the declared domain ({why})")
        if not isinstance(runs.get(p["id"]), dict) or not isinstance(runs[p["id"]].get("dm_on"), dict):
            raise InputError(f"dm run {p['id']} is missing (dm_off and dm_on)")
    zc = z[centre["id"]]
    out = []
    for t in templates:
        ex = {pid: excess(pid, t["key"]) for pid in [centre["id"]] + [steps[c][i]["id"] for c in transports
                                                                      for i in (0, 2)]}
        d12 = {oid: [[three_point(ex[centre["id"]][oid][k], ex[steps[c][0]["id"]][oid][k],
                                  ex[steps[c][2]["id"]][oid][k], steps[c][1], steps[c][3]) for c in transports]
                     for k in range(n)] for oid, n in nb.items()}
        jac = {oid: [[d[0] for d in row] for row in rows] for oid, rows in d12.items()}
        entry = {"key": t["key"], "halo": t.get("halo"), "channel": t.get("channel"),
                 "mass_gev": float(t["mass_gev"]), "sigmav_ref_cm3_s": float(t["sigmav_ref_cm3_s"]),
                 "centre": ex[centre["id"]], "jacobian": jac}
        curv_coords = list(spec.get("transport_curvature") or [])
        if curv_coords:
            ix = [transports.index(c) for c in curv_coords]
            entry["curvature"] = {"coordinates": curv_coords,
                                  "values": {oid: [[row[i][1] for i in ix] for row in rows]
                                             for oid, rows in d12.items()}}
        out.append(entry)
    block = {"space": "linear (excess)", "transport_coordinates": transports,
             "centre_transport": [zc[c] for c in transports],
             "steps": {c: {"h_plus": steps[c][1], "h_minus": steps[c][3]} for c in transports},
             "templates": out, "training_ids": sorted(set(split["training"]) - held)}
    held_records = [{"id": p["id"], "params": p["params"],
                     "dm_off": {oid: _vector(runs, p["id"], oid, n, "dm_off") for oid, n in nb.items()},
                     "dm_on": {t["key"]: {oid: _vector(runs[p["id"]]["dm_on"], t["key"], oid, n, "")
                                          for oid, n in nb.items()} for t in templates}}
                    for p in design["points"] if p["id"] in held]
    return block, held_records


def check_targets(targets) -> None:
    if not isinstance(targets, dict) or not isinstance(targets.get("observables"), list) or not targets["observables"]:
        raise InputError("targets: {'observables': [{id, axis, unit, edges, observable?}], 'sigma_data': {...}}")
    for o in targets["observables"]:
        e = o.get("edges") if isinstance(o, dict) else None
        if not (isinstance(o.get("id"), str) and o.get("axis") in ("rigidity", "ekn", "energy")
                and isinstance(e, list) and len(e) >= 2 and all(_finite(x) for x in e)
                and all(b > a for a, b in zip(e, e[1:]))):
            raise InputError(f"targets observable {o!r}: id, axis, unit and increasing edges")
        if o["id"] not in (targets.get("sigma_data") or {}):
            raise InputError(f"sigma_data[{o['id']}]: give one sigma per data bin, or null (reported, not judged)")
        s = targets["sigma_data"][o["id"]]
        if s is not None and not (isinstance(s, list) and len(s) == len(e) - 1 and all(_finite(x) and x > 0 for x in s)):
            raise InputError(f"sigma_data[{o['id']}]: one positive sigma per data bin, or null")
    if all(targets["sigma_data"][o["id"]] is None for o in targets["observables"]):
        raise InputError("sigma_data: at least one observable is judged")


def train(spec, targets, bg_design, bg_split, bg_runs, dm=None, transport=None, labels=("synthetic",)) -> dict:
    """The model (format emulator-pbar/1): background (and dark-matter) blocks, the held-out records and the result of
    the declared accuracy rule. dm = (design, split, runs, templates) or None."""
    problems = check_coordinates(spec)
    if problems:
        raise InputError("; ".join(problems))
    check_targets(targets)
    model: dict = {"format": FORMAT, "coordinates": spec, "transport": transport, "labels": sorted(set(labels)),
                   "domain": {"rule": DOMAIN_RULE, "features": domain_features(spec),
                              "training_domain": training_domain(spec)},
                   "accuracy_rule": ACCURACY_RULE, "accuracy_rule_sha256": rule_sha256(),
                   "splits": {"background": bg_split},
                   "digests": {"coordinates": canonical_sha256(spec), "targets": canonical_sha256(targets),
                               "background_design": canonical_sha256(bg_design),
                               "background_runs": canonical_sha256(bg_runs)}}
    model["background"], bg_held = train_background(spec, targets, bg_design, bg_split, bg_runs)
    model["held_out"] = {"background": bg_held}
    model["sigma_data"] = targets["sigma_data"]
    acc = {"background": background_accuracy(model, spec, bg_held, targets["sigma_data"])}
    if dm is not None:
        d_design, d_split, d_runs, d_templates = dm
        model["splits"]["dm"] = d_split
        model["digests"].update(dm_design=canonical_sha256(d_design), dm_runs=canonical_sha256(d_runs),
                                dm_templates=canonical_sha256(d_templates))
        model["dm"], dm_held = train_dm(spec, d_design, d_split, d_runs, d_templates, targets["observables"])
        model["held_out"]["dm"] = dm_held
        acc["dm"] = dm_accuracy(model, spec, dm_held)
    acc["passed"] = all(v["passed"] for v in acc.values())
    model["accuracy"] = acc
    model["parameter_box"] = parameter_box(spec)
    return model


def parameter_box(spec) -> dict:
    """A box in the physical parameters that contains the coordinate box (a superset of the domain, for the protocol's
    declared domain), intersected with the declared parameter bounds; fixed parameters at their value."""
    import numpy as np

    out = {}
    lim = spec["domain"]["box"]
    for b in spec["blocks"]:
        inv = np.linalg.inv(np.array(b["whitening"], float))
        lo = np.array([lim[c][0] for c in b["coordinates"]])
        hi = np.array([lim[c][1] for c in b["coordinates"]])
        for i, (p, t, c) in enumerate(zip(b["parameters"], b["transforms"], b["centre"])):
            row = inv[i]
            u_lo = float(np.sum(np.where(row > 0, row * lo, row * hi)))
            u_hi = float(np.sum(np.where(row > 0, row * hi, row * lo)))
            x_lo, x_hi = ((c * math.exp(u_lo), c * math.exp(u_hi)) if t == "log" else (c + u_lo, c + u_hi))
            bound = (spec["domain"].get("parameters") or {}).get(p)
            if bound:
                x_lo, x_hi = max(x_lo, bound[0]), min(x_hi, bound[1])
            out[p] = {"min": x_lo, "max": x_hi}
    for p, v in (spec.get("fixed") or {}).items():
        out[p] = {"min": float(v), "max": float(v)}
    return out


def run_summary(model: dict, model_ref: str, model_bytes: bytes) -> dict:
    """The run summary write_ml_artifact.py turns into the ml-artifact (task surrogate)."""
    acc = model["accuracy"]
    bg = acc["background"]
    labels = [f"{o['id']} {o['axis']} bin {k} [{lo:g}, {hi:g}] {o.get('unit', '')}".rstrip()
              for o in model["background"]["observables"] for k, (lo, hi) in enumerate(zip(o["edges"], o["edges"][1:]))]
    rel = max([r["max_relative_error"] for r in bg["points"]] or [0.0])
    summary = {
        "task": "surrogate", "features": model["domain"]["features"], "labels": labels,
        "grouping_key": "design point (one direct run per point)",
        "split_check": {"tool": "emulator_pbar_model.py declare-split (the design's declared roles)",
                        "result": "pass" if all(not set(s["held_out"]) & set(s["training"])
                                                for s in model["splits"].values()) else "fail"},
        "training_domain": model["domain"]["training_domain"],
        "preprocessing": [{"step": "whitening of each coordinate block (z = W (u - u0), u = ln x for log "
                                   "parameters)", "fixed_from": "the declared coordinates spec (N2's Fisher matrix and point), "
                                   "not fitted on these runs"},
                          {"step": "background modelled on ln of the prediction", "fit_on": "training"}],
        "model_hash": "sha256:" + hashlib.sha256(model_bytes).hexdigest(), "checkpoint": model_ref,
        "environment": {"framework": "numpy (least squares); evaluation in pure Python", "device": "cpu",
                        "precision": "fp64", "seeds": {"split": "none: the held-out set is the design's declared "
                                                                "roles"}},
        "metrics": {"background_max_dev_over_sigma": bg["worst"]["value"],
                    "background_held_out_points": bg["n_held_out"],
                    "dm_held_out_points": (acc.get("dm") or {}).get("n_held_out")},
        "regression_validation": {"criteria": ACCURACY_RULE, "passed": acc["passed"],
                                  "max_relative_error": rel, "background": {"worst": bg["worst"]},
                                  "dm": {k: {"worst": v["worst"], "bins_tested": v["bins_tested"],
                                             "passed": v["passed"]}
                                         for k, v in ((acc.get("dm") or {}).get("templates") or {}).items()}},
        "extrapolation_policy": {"action": "reject",
                                 "consumer": "adapters/cr-propagation/assets/emulator_pbar_provider.py: a point "
                                             "outside the domain fails with out-of-domain",
                                 "method": DOMAIN_RULE},
        "output_semantics": "regression-value", "status": model["labels"],
    }
    return summary


# ------------------------------------------------------------------------------------------ P2-R4 design records
HELD_AXIS_PATTERN = re.compile(r"^V_A_kms \(held, \+-([0-9.eE+-]+)\)$")
LOG_NAME = re.compile(r"^ln\(([A-Za-z][A-Za-z0-9_]*)\)$")
# P2-R4: delta_gamma_inj in [0, 1] (the usine injection break only hardens); with the provider's declared domain
RECORD_PARAMETER_BOUNDS = {"delta_gamma_inj": [0.0, 1.0]}


def _record_names(names: list[str]) -> list[tuple[str, str]]:
    out = []
    for n in names:
        m = LOG_NAME.match(n)
        out.append((m.group(1), "log") if m else (n, "linear"))
    return out


def convert_design_record(record: dict, family: str, fixed: dict | None = None,
                          provider_domain: dict | None = None) -> tuple[dict, dict]:
    """(coordinates spec, design) for one family of a P2-R4 design record. The record's whitening is Delta u = A z
    (A A^T = Sigma) around t0 / s0 (u = ln x for 'ln(x)' coordinates); the spec stores W = A^-1. A transport name
    'V_A_kms (held, +-s)' is its own transport block with W = 1/s around fixed['V_A_kms'] (removed from fixed) and box
    |z| <= 2 (|Delta V_A| <= 2 s); the eigen-coordinates of the transport block have box |z| <= 3 and the ball ||z_T|| <=
    2; the source coordinates |z| <= 3, or |z| <= the family's 'source_box' when the record declares one (P2-R6: a
    local design's box, 2.5); the coordinate parameters are bounded by the provider's declared domain
    (emulator-pbar in adapter.json unless given) and RECORD_PARAMETER_BOUNDS. Ids are the record's labels, roles its
    roles; the point with every z zero and role train-transport is the centre."""
    import numpy as np

    fam = (record.get("families") or {}).get(family) if isinstance(record, dict) else None
    if not isinstance(fam, dict):
        raise InputError(f"the record has no family {family!r}")
    fixed = dict(fixed or {})
    if provider_domain is None:
        adapter = json.loads((HERE.parent / "adapter.json").read_text(encoding="utf-8"))
        decl = next(d for d in adapter["provider"] if d["id"] == "emulator-pbar")
        provider_domain = decl["domain"]
    t_names = list(fam["transport_coordinates"])
    va = [n for n in t_names if HELD_AXIS_PATTERN.match(n)]
    t_names = [n for n in t_names if not HELD_AXIS_PATTERN.match(n)]
    t_par, s_par = _record_names(t_names), _record_names(list(fam["source_coordinates"]))
    a_t, a_s = np.array(fam["A_T"], float), np.array(fam["A_S"], float)
    if a_t.shape != (len(t_par),) * 2 or a_s.shape != (len(s_par),) * 2:
        raise InputError("A_T and A_S must be square over the record's transport and source coordinates")

    def physical(names, u):
        return [float(math.exp(x)) if t == "log" else float(x) for (_, t), x in zip(names, u)]

    t_coords = [f"zT_e{k}" for k in range(len(t_par))]
    s_coords = [f"zS_{'ln_' if t == 'log' else ''}{n}" for n, t in s_par]
    blocks = [
        {"name": "source", "kind": "source", "parameters": [n for n, _ in s_par], "transforms": [t for _, t in s_par],
         "centre": physical(s_par, fam["s0"]), "whitening": np.linalg.inv(a_s).tolist(), "coordinates": s_coords},
        {"name": "transport", "kind": "transport", "parameters": [n for n, _ in t_par],
         "transforms": [t for _, t in t_par], "centre": physical(t_par, fam["t0"]),
         "whitening": np.linalg.inv(a_t).tolist(), "coordinates": t_coords}]
    s_box = fam.get("source_box", 3.0)
    if isinstance(s_box, bool) or not isinstance(s_box, (int, float)) or not 0.0 < s_box <= 3.0:
        raise InputError("source_box must be a number in (0, 3] (the source coordinates' box |z| <= source_box)")
    box = {**{c: [-float(s_box), float(s_box)] for c in s_coords}, **{c: [-3.0, 3.0] for c in t_coords}}
    va_centre = None
    if va:
        step = float(HELD_AXIS_PATTERN.match(va[0]).group(1))
        if "V_A_kms" not in fixed:
            raise InputError("the record has a V_A axis: give its centre as fixed V_A_kms")
        va_centre = float(fixed.pop("V_A_kms"))
        blocks.append({"name": "alfven", "kind": "transport", "parameters": ["V_A_kms"], "transforms": ["linear"],
                       "centre": [va_centre], "whitening": [[1.0 / step]], "coordinates": ["zT_V_A"]})
        box["zT_V_A"] = [-2.0, 2.0]
    bounds = {}
    for b in blocks:
        for name in b["parameters"]:
            rng = provider_domain.get(name)
            lo, hi = (rng["min"], rng["max"]) if rng else (-math.inf, math.inf)
            if name in RECORD_PARAMETER_BOUNDS:
                lo, hi = max(lo, RECORD_PARAMETER_BOUNDS[name][0]), min(hi, RECORD_PARAMETER_BOUNDS[name][1])
            if rng or name in RECORD_PARAMETER_BOUNDS:
                bounds[name] = [float(lo), float(hi)]
    spec = {"source_record": {"rule": record.get("rule"), "family": family, "record": fam.get("record"),
                              "sha256": canonical_sha256(record)},
            "blocks": blocks, "fixed": fixed,
            "domain": {"box": box, "balls": [{"name": "transport", "coordinates": t_coords, "radius": 2.0}],
                       "parameters": bounds}}
    all_t = t_coords + (["zT_V_A"] if va else [])
    curv = fam.get("transport_curvature")
    if curv == "all":
        spec["transport_curvature"] = all_t
    elif curv is not None:
        if not (isinstance(curv, list) and all(isinstance(k, int) and not isinstance(k, bool)
                                               and 0 <= k < len(t_coords) for k in curv)):
            raise InputError("transport_curvature in a record: 'all' or a list of transport eigen-direction indices")
        spec["transport_curvature"] = [t_coords[k] for k in curv]
    if fam.get("transport_cross") is not None:
        spec["transport_cross"] = fam["transport_cross"]
    problems = check_coordinates(spec)
    if problems:
        raise InputError("; ".join(problems))
    points = []
    t0, s0 = np.array(fam["t0"], float), np.array(fam["s0"], float)
    for p in fam["points"]:
        zt, zs, dva = np.array(p["z_T"], float), np.array(p["z_S"], float), float(p.get("dV_A_kms", 0.0))
        params = dict(fixed)
        params.update(zip([n for n, _ in t_par], physical(t_par, t0 + a_t @ zt)))
        params.update(zip([n for n, _ in s_par], physical(s_par, s0 + a_s @ zs)))
        if va:
            params["V_A_kms"] = va_centre + dva
        elif dva != 0.0:
            raise InputError(f"{p['label']}: dV_A_kms {dva} but the family has no V_A axis")
        point = {"id": p["label"], "role": p["role"], "params": params}
        if p["role"] == "train-transport" and not zt.any() and not zs.any() and dva == 0.0:
            point["centre"] = True
        points.append(point)
    return spec, {"source_record_sha256": canonical_sha256(record), "family": family, "points": points}


# ------------------------------------------------------------------------------------------ command line
def _load(path) -> object:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise InputError(f"cannot read {Path(path).name}: {exc}") from None


def _write(path: Path, doc) -> bytes:
    encoded = (json.dumps(doc, indent=1, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    Path(path).write_bytes(encoded)
    return encoded


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("declare-split", help="declare the held-out split of a design (before any output)")
    s.add_argument("--design", required=True)
    s.add_argument("--kind", required=True, choices=KINDS)
    s.add_argument("--out", required=True)
    c = sub.add_parser("convert-design", help="one family of a P2-R4 design record to the design format")
    c.add_argument("--record", required=True)
    c.add_argument("--family", required=True)
    c.add_argument("--fixed", help="JSON {parameter: value}: held parameters (V_A_kms: the centre of BIG's V_A axis)")
    c.add_argument("--out-coordinates", required=True)
    c.add_argument("--out-design", required=True)
    t = sub.add_parser("train", help="train, validate on the held-out points, write the model and run summary")
    for name in ("coordinates", "targets", "background-design", "background-split", "background-runs",
                 "out-model", "out-summary"):
        t.add_argument(f"--{name}", required=True)
    for name in ("dm-design", "dm-split", "dm-runs", "dm-templates", "transport"):
        t.add_argument(f"--{name}")
    t.add_argument("--status", action="append", default=None,
                   help="status label of the training runs (repeatable; default synthetic)")
    args = parser.parse_args(argv)
    try:
        if args.cmd == "declare-split":
            split = declare_split(_load(args.design), args.kind)
            _write(Path(args.out), split)
            print(json.dumps({"status": "written", "out": args.out, "n_held_out": split["n_held_out"]}))
            return 0
        try:
            import numpy  # noqa: F401
        except ImportError as exc:
            print(json.dumps({"status": "missing-dependency", "error": f"NumPy is needed: {exc}"}))
            return 3
        if args.cmd == "convert-design":
            spec, design = convert_design_record(_load(args.record), args.family,
                                                 _load(args.fixed) if args.fixed else {})
            _write(Path(args.out_coordinates), spec)
            _write(Path(args.out_design), design)
            print(json.dumps({"status": "written", "coordinates": args.out_coordinates, "design": args.out_design,
                              "points": len(design["points"])}))
            return 0
        dm_args = [args.dm_design, args.dm_split, args.dm_runs, args.dm_templates]
        if any(dm_args) and not all(dm_args):
            raise InputError("give all of --dm-design, --dm-split, --dm-runs and --dm-templates, or none")
        dm = tuple(_load(p) for p in dm_args) if all(dm_args) else None
        model = train(_load(args.coordinates), _load(args.targets), _load(args.background_design),
                      _load(args.background_split), _load(args.background_runs), dm,
                      _load(args.transport) if args.transport else None, args.status or ["synthetic"])
        out_model = Path(args.out_model)
        model_bytes = _write(out_model, model)
        summary = run_summary(model, out_model.name, model_bytes)
        _write(Path(args.out_summary), summary)
    except (InputError, KeyError, TypeError, ValueError) as exc:
        print(json.dumps({"status": "rejected", "error": f"{type(exc).__name__}: {exc}"}))
        return 2
    passed = model["accuracy"]["passed"]
    print(json.dumps({"status": "passed" if passed else "failed", "model": str(out_model),
                      "summary": args.out_summary, "accuracy_passed": passed}))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
