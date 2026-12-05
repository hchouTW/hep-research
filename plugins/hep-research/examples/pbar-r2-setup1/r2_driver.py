#!/usr/bin/env python3
"""Driver of R2's Setup 1 fits (cr-flux-fits R2, rules R2-R2 to R2-R6, VALIDATION.md CRFLUX-R2). The physics is in
r2_model.py; every USINE run is a provider-batch chunk of an approved campaign (§0.13), never run here.

Provider coordinates u = (ln D0_cm2_s, delta, eta, V_A_kms, V_c_kms) (L 4 kpc fixed). The point of u carries the
Setup 1 primaries rule (R2-R2 "Primaries"): the calibrated source parameters with each injection slope tied to delta,
gamma_X(u) = gamma_X,cal - (delta - DELTA_CAL), so the propagated LIS slope above the low-energy region stays fixed as
Reinert and Winkler's input fluxes are; delta_gamma_inj = 0 (the LIS break is the diffusion break's, 275 GV, 0.157,
0.074, as their primaries' fit).

Subcommands:
  requests --spec SPEC.json --out requests.json
      SPEC {"items": [{"label", "u": [5 numbers], "kind": "1d" | "2d-off" | "2d-dm", "mass_gev"?}, ...]}; writes
      a provider-batch request list (format f1c-provider-requests/1), every item offline-checked by the caller.
  search --campaign DIR --stage STAGE.json --out NEXT.json [--cases with,without]
      STAGE {"centres": {case: label}, "steps": {case: [labels]}, "u": {label: u}}: reads the responses, builds the
      linear LIS model of each case at its centre and minimises chi2 over u (trust box), phi0 and phi1 (R2-R3); writes
      the proposed next centre of each case, the predicted chi2, the whitened step and whether the search is done.
  next-stage --search NEXT.json --name S1 --spec-out SPEC.json --stage-out STAGE.json
      the next search stage (R2-R3): for every case not done, a centre at its minimiser and five forward steps
      h_k = clip(1/sqrt(F_kk), h0/4, 4 h0).
  stencil --search NEXT.json --case CASE --name V1 [--step 0.1] [--centre-u JSON] --spec-out --stage-out
      the R2-R4 whitened stencil (2n^2+1 over the interior coordinates, basis (L^T)^-1 of the search's Fisher matrix)
      plus one outward point per coordinate on a bound (boundary KKT).
  verdict --campaign DIR --stage STAGE.json --out VERDICT.json [--phi1-fixed X]
      chi2 profiled over phi0, phi1 at every stencil run (exact LIS), the verdict of judge_stencil, a damped Newton
      trial when not accepted.
  dm-scan --case C --null-stage --null-campaign --null-verdict --design-stage --design-campaign --out SCAN.json
      R2-R5: the null refit and one DM fit per mass on the linear LIS model of the accepted null stencil and the
      linear templates of the design; Delta chi2(m), best mass, Z_local = sqrt(Delta chi2).
  toys --null-stage ... --design-campaign (--n N | --first A --stop B) --seed S --r-acc R [--result F]
      R2-R6: background-only toys of the scan on the model linearised at the null fit (bounded linear least squares
      for the null and each mass, s >= 0); per toy the largest Delta chi2 and the whitened radii (face toys beyond
      r_acc); the observed q of the same linearised model. Toy i uses default_rng([seed, i]).
  linear-check --case C --null-stage --null-campaign --design-stage --design-campaign --points P.json --out
      R2-R5 anchors and R2-R6 radius checks: null and DM model at direct runs against the linear models.
  attribute --stage STAGE.json --campaign DIR [--bench-campaign DIR] [--mass M --design-stage --design-campaign]
      the attribution rows of r2_attribution.py at a converged fit (no runs).
  primaries --response RESPONSE.json
      the calibration check of R2-R2 (p, He, C, O against Reinert and Winkler's eq:primariesFit in 10-200 GV).
"""
from __future__ import annotations

import argparse
import copy
import glob
import json
import math
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
# R2: numerical libraries use at most 2 threads unless the caller sets more (login-node rule, R2-r14 approver)
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "2")
import numpy as np  # noqa: E402
import r2_model as m  # noqa: E402

BASE = HERE / "setup1-base.json"
DELTA_CAL = 0.464
# R2-R2 calibration, slopes at delta = DELTA_CAL (VALIDATION CRFLUX-R2): first order from r2-bench c0000, then the
# rule's one further correction of p and He from the r2-s0 centre (minimax line in ln ratio over 10-200 GV, pivot 1 GV)
GAMMA_CAL = {"gamma_inj": 2.360155, "gamma_inj_H": 2.396144, "gamma_inj_He": 2.349784}
ABUND_CAL = {"abund_H": 55.5028, "abund_He": 20.8003, "abund_C": 0.807818, "abund_N": 0.06225364095259879}
SIGMAV_REF = 3e-26
U_NAMES = ("ln_D0_cm2_s", "delta", "eta", "V_A_kms", "V_c_kms")
U_BOUNDS = ((math.log(1e27), math.log(1e30)), (0.2, 0.9), (-2.0, 2.0), (0.0, 150.0), (0.0, 100.0))
PHI0_BOUNDS = (0.6, 0.72)      # Reinert and Winkler: phi0 floats in 0.6-0.72 GV (Voyager)
PHI1_BOUNDS = (0.0, 2.0)
TRUST_SIGMA = 2.0              # R2-R3: a search step stays within +-2 conditional sigma per coordinate
DONE_STEP = 0.3                # R2-R3: search done when the whitened step <= 0.3 ...
DONE_DCHI2 = 0.05              # ... and the predicted chi2 decrease <= 0.05
REINERT_WINKLER_PRIMARIES = {"p": (2.79e4, 2.74, 2.889, ["1H"]), "He": (4.01e3, 2.97, 2.795, ["3He", "4He"]),
      "C": (123.0, 3.91, 2.765, ["12C", "13C", "14C"]), "O": (119.0, 4.19, 2.743, ["16O", "17O", "18O"])}


def crflux_out() -> str:
    v = os.environ.get("CRFLUX_OUT")
    if not v:
        raise SystemExit("CRFLUX_OUT must be set (campaign output root)")
    return v


def base() -> dict:
    text = BASE.read_text(encoding="utf-8").replace("${CRFLUX_OUT}", crflux_out())
    return json.loads(text)


def point_of(u) -> dict:
    u = [float(x) for x in u]
    b = base()
    pt = dict(b["point_fixed"])
    pt.update(ABUND_CAL)
    pt.update({k: v - (u[1] - DELTA_CAL) for k, v in GAMMA_CAL.items()})
    pt.update({"delta_gamma_inj": 0.0, "L_kpc": 4.0, "D0_cm2_s": math.exp(u[0]), "delta": u[1], "eta": u[2],
               "V_A_kms": u[3], "V_c_kms": u[4]})
    return pt


def observables() -> list:
    def edges(rec):
        e = m.load_record(rec)["edges"]
        return [[e[i], e[i + 1]] for i in range(len(e) - 1)]
    eb = edges(m.DATASETS["B/C"])
    return [{"id": "B/C", "axis": "rigidity", "unit": "GV", "bins": eb},
            {"id": "pbar", "axis": "rigidity", "unit": "GV", "bins": edges(m.DATASETS["pbar"])},
            {"id": "p", "axis": "rigidity", "unit": "GV", "bins": eb},
            {"id": "He", "axis": "rigidity", "unit": "GV", "bins": eb},
            {"id": "O", "axis": "rigidity", "unit": "GV", "bins": eb}]


def transport_of(u, kind: str, mass_gev=None) -> dict:
    b = base()
    t = copy.deepcopy(b["transport_1d"])
    t["diffusion"]["delta"] = float(u[1])
    t["diffusion"]["breaks"][0]["delta_above"] = float(u[1]) - 0.157
    if kind == "1d":
        return t
    t["geometry"] = copy.deepcopy(b["geometry_2d"])
    t["sources"]["spatial"] = b["spatial_2d"]
    if kind == "2d-off":
        return t
    if kind != "2d-dm" or mass_gev is None:
        raise ValueError(f"kind {kind!r} (mass {mass_gev})")
    t["dark_matter"] = dict(b["dark_matter"], mass_gev=float(mass_gev), sigmav_cm3_s=SIGMAV_REF)
    return t


def build_items(spec: dict) -> dict:
    b = base()
    obs = observables()
    items, labels = [], []
    for it in spec["items"]:
        u = it["u"]
        if len(u) != 5:
            raise ValueError(f"{it['label']}: u has {len(u)} coordinates")
        items.append({"protocol": "cr-provider/1", "provider": b["provider"], "provider_version": b["provider_version"],
                      "observables": obs, "want": ["lis", "isotopic-lis"], "seed": None,
                      "transport": transport_of(u, it["kind"], it.get("mass_gev")), "points": [point_of(u)]})
        labels.append(it["label"])
    if len(set(labels)) != len(labels):
        raise ValueError("labels must be unique")
    return {"format": "f1c-provider-requests/1", "items": items, "labels": labels,
            "sources": {"r2": f"r2_driver.py requests ({spec.get('stage', 'stage')}); rules R2-R2/R2-R3"}}


# ------------------------------------------------------------------------------------------------ responses
def responses(campaign: str) -> dict:
    """{label: provider result} of a provider-batch campaign (chunk size 1, label order = item order)."""
    req = json.loads(Path(campaign, "requests.json").read_text(encoding="utf-8"))
    out = {}
    for k, label in enumerate(req["labels"]):
        hits = sorted(glob.glob(f"{campaign}/outputs/c{k:04d}/crflux-*/response-00.json"))
        if not hits:
            continue
        res = json.loads(Path(hits[-1]).read_text(encoding="utf-8"))["results"][0]
        if res.get("status") == "ok":
            out[label] = res
    return out


# ------------------------------------------------------------------------------------------------ search
def _minimise(fun, x0, bounds):
    from scipy.optimize import minimize
    best = minimize(fun, x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 300, "ftol": 1e-12, "gtol": 1e-8,
                                                                         "eps": 1e-6})
    return best


def fit_case(lin: m.LinearLIS, setup1: m.Setup1Data, case: str, u_c, fisher_sigma=None, phi1_fixed=None,
             trust=TRUST_SIGMA):
    """Minimise chi2 over (u, phi0, phi1) on the linear model, u inside the trust box around u_c."""
    u_c = np.asarray(u_c, dtype=float)
    sig = np.asarray(fisher_sigma if fisher_sigma is not None else [0.05, 0.02, 0.2, 4.0, 2.0])
    ub = [(max(lo, c - trust * s), min(hi, c + trust * s)) for (lo, hi), c, s in zip(U_BOUNDS, u_c, sig)]
    scale = np.concatenate([sig, [0.05, 0.2]])

    def unpack(x):
        x = np.asarray(x) * scale
        return x[:5], x[5], (phi1_fixed if phi1_fixed is not None else x[6])

    def f(x):
        u, p0, p1 = unpack(x)
        mu, bg = m.predict(lin.at(u), setup1, p0, p1)
        return setup1.chi2(mu, case, bg)
    x0 = np.concatenate([u_c, [0.72, 0.75 if phi1_fixed is None else phi1_fixed]]) / scale
    bnds = [(lo / s, hi / s) for (lo, hi), s in zip(ub + [PHI0_BOUNDS, PHI1_BOUNDS], scale)]
    if phi1_fixed is not None:
        bnds[6] = (phi1_fixed / scale[6],) * 2
    r = _minimise(f, x0, bnds)
    u, p0, p1 = unpack(r.x)
    return {"u": u.tolist(), "phi0": float(p0), "phi1": float(p1), "chi2": float(r.fun), "success": bool(r.success),
            "message": str(r.message), "trust_box": ub}


def fisher_u(lin, setup1, case, u, phi0, phi1, h=None):
    """Conditional Fisher matrix of chi2/2 in u at fixed (phi0, phi1), Gauss-Newton J^T C^-1 J of the linear model."""
    h = np.asarray(h if h is not None else [0.01, 0.005, 0.05, 1.0, 0.5])
    mu0, bg0 = m.predict(lin.at(u), setup1, phi0, phi1)
    c = setup1.covariance(case, bg0)
    J = []
    for k in range(5):
        uu = np.array(u, dtype=float)
        uu[k] += h[k]
        mu, _ = m.predict(lin.at(uu), setup1, phi0, phi1)
        J.append((mu - mu0) / h[k])
    J = np.array(J).T
    return J.T @ np.linalg.solve(c, J)


def cmd_search(a) -> int:
    stage = json.loads(Path(a.stage).read_text(encoding="utf-8"))
    res = responses(a.campaign)
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    out = {"format": "r2-search/1", "campaign": a.campaign, "cases": {}}
    for case in a.cases.split(","):
        cl, sl = stage["centres"][case], stage["steps"][case]
        missing = [x for x in [cl] + sl if x not in res]
        if missing:
            out["cases"][case] = {"status": "incomplete", "missing": missing}
            continue
        u0 = np.asarray(stage["u"][cl], dtype=float)
        du = np.array([np.asarray(stage["u"][x], dtype=float) - u0 for x in sl])
        lin = m.LinearLIS(m.lis_tables(res[cl]["isotopic_lis"]), [m.lis_tables(res[x]["isotopic_lis"]) for x in sl],
                          u0, du)
        prev = stage.get("sigma", {}).get(case)
        fit = fit_case(lin, setup1, case, u0, prev, phi1_fixed=a.phi1_fixed)
        F = fisher_u(lin, setup1, case, fit["u"], fit["phi0"], fit["phi1"])
        try:
            sig = np.sqrt(np.diag(np.linalg.inv(F)))
            Lc = np.linalg.cholesky(F)
            wstep = float(np.linalg.norm(Lc.T @ (np.asarray(fit["u"]) - u0)))
        except np.linalg.LinAlgError:
            sig, wstep = None, None
        # direct chi2 at the centre (profiled over phi on the exact centre run)
        cfit = fit_case(lin, setup1, case, u0, [1e-9] * 5, phi1_fixed=a.phi1_fixed, trust=0.0)
        dchi = cfit["chi2"] - fit["chi2"]
        out["cases"][case] = {
            "centre": cl, "u_centre": u0.tolist(), "chi2_centre_profiled": cfit["chi2"],
            "phi_centre": [cfit["phi0"], cfit["phi1"]], "fit": fit, "predicted_decrease": dchi,
            "whitened_step": wstep, "sigma_u": None if sig is None else np.asarray(sig).tolist(),
            "sigma_cond": (1.0 / np.sqrt(np.clip(np.diag(F), 1e-300, None))).tolist(),
            "fisher": np.asarray(F).tolist(),
            "done": bool(wstep is not None and wstep <= DONE_STEP and dchi <= DONE_DCHI2)}
        mu, bg = m.predict(lin.at(u0), setup1, cfit["phi0"], cfit["phi1"])
        out["cases"][case]["chi2_split_centre"] = setup1.chi2(mu, case, bg, split=True)
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({c: {k: v.get(k) for k in ("chi2_centre_profiled", "predicted_decrease", "whitened_step", "done")}
                      for c, v in out["cases"].items()}, indent=1))
    return 0


H0 = (0.02, 0.01, 0.1, 2.0, 1.0)


def cmd_next_stage(a) -> int:
    """From a search output, the next stage's spec (centre + 5 forward steps per case not yet done) and stage files
    (R2-R3: h_k = clip(sigma_cond_k, h0/4, 4 h0), sigma_cond_k = 1/sqrt(F_kk) of the search's Fisher matrix)."""
    s = json.loads(Path(a.search).read_text(encoding="utf-8"))
    items, stage = [], {"centres": {}, "steps": {}, "u": {}, "sigma": {}}
    for case, v in s["cases"].items():
        if v.get("done"):
            continue
        u = np.asarray(v["fit"]["u"], dtype=float)
        u[4] = max(u[4], 0.0)
        cond = np.asarray(v.get("sigma_cond") or H0, dtype=float)
        h = np.clip(cond, np.asarray(H0) / 4, np.asarray(H0) * 4)
        cl = f"{a.name}-{case}-c"
        items.append({"label": cl, "u": u.tolist(), "kind": "1d"})
        stage["centres"][case], stage["steps"][case], stage["u"][cl] = cl, [], u.tolist()
        stage["sigma"][case] = v.get("sigma_u")
        for k in range(5):
            uu = u.copy()
            uu[k] += h[k]
            lab = f"{a.name}-{case}-s{k}"
            items.append({"label": lab, "u": uu.tolist(), "kind": "1d"})
            stage["steps"][case].append(lab)
            stage["u"][lab] = uu.tolist()
    Path(a.spec_out).write_text(json.dumps({"stage": a.name, "items": items}, indent=1), encoding="utf-8")
    Path(a.stage_out).write_text(json.dumps(stage, indent=1), encoding="utf-8")
    print(len(items))
    return 0


# ------------------------------------------------------------------------------------------------ verdict (R2-R4)
def _pf():
    """propagation_fit's stencil helpers and constants (called, not copied)."""
    sys.path.insert(0, str(HERE.parents[1] / "skills" / "hep-statistics" / "scripts"))
    import propagation_fit as pf
    return pf


def interior(u, tol=1e-9) -> list:
    return [k for k, (lo, hi) in enumerate(U_BOUNDS) if lo + tol < float(u[k]) < hi - tol]


def stencil_points(u_c, fisher, step: float):
    """(judged, at_bound, basis B, offsets, points): whitened stencil 2n^2+1 over the interior coordinates,
    B = (L^T)^-1 with F_JJ = L L^T; one outward point +step sigma_cond per coordinate on a bound (KKT)."""
    pf = _pf()
    u_c = np.asarray(u_c, dtype=float)
    F = np.asarray(fisher, dtype=float)
    judged = interior(u_c)
    at_bound = [k for k in range(5) if k not in judged]
    L = np.linalg.cholesky(F[np.ix_(judged, judged)])
    B = np.linalg.inv(L.T)
    n = len(judged)
    offs = pf._stencil_offsets(n, np.full(n, float(step)))
    pts = []
    for d in offs:
        u = u_c.copy()
        u[judged] = u_c[judged] + B @ d
        pts.append(u)
    kkt = {}
    for k in at_bound:
        lo, hi = U_BOUNDS[k]
        sgn = 1.0 if abs(u_c[k] - lo) <= abs(u_c[k] - hi) else -1.0
        u = u_c.copy()
        u[k] += sgn * step / math.sqrt(F[k, k])
        kkt[k] = u
    return judged, at_bound, B, offs, pts, kkt


def quadratic_noise(values, offsets) -> float:
    """sigma_noise of chi2 (= -2 ln L): RMS residual of the full quadratic fitted to the stencil values, scaled by
    sqrt(N / (N - terms)) (R2-R4: conservative, cubic terms included)."""
    X = []
    for d in offsets:
        d = np.asarray(d, dtype=float)
        n = d.size
        row = [1.0] + list(d) + [d[i] * d[j] for i in range(n) for j in range(i, n)]
        X.append(row)
    X, y = np.asarray(X), np.asarray(values, dtype=float)
    coef, *_ = np.linalg.lstsq(X, y, rcond=None)
    r = y - X @ coef
    dof = len(y) - X.shape[1]
    return float(math.sqrt(float(r @ r) / dof)) if dof > 0 else float("nan")


def judge_stencil(chi2_values, offsets, step: float, kkt_deltas=None) -> dict:
    """The R2-R4 verdict on one stencil (f = chi2 / 2 = -ln L): central-difference gradient and Hessian in whitened
    offsets; accepted when the Hessian is positive definite, EDM = g^T H^-1 g / 2 <= max(1e-5, 0.5 sigma_noise), every
    bound coordinate's outward difference >= 0 (boundary KKT), and the noise-sized step a = clip(2 sqrt(sigma_noise n
    / 2), 0.1, 1) is not larger than the step used. Otherwise a damped Newton trial (lambda 1e-3 x 10^k, k < 12) with a
    predicted decrease, kept within 3 whitened units."""
    pf = _pf()
    vals = 0.5 * np.asarray(chi2_values, dtype=float)
    n = len(offsets[0])
    h = np.full(n, float(step))
    g, H = pf._stencil_derivatives(list(vals), h)
    edm, pd, eig = pf._edm(g, H)
    noise = quadratic_noise(chi2_values, offsets)
    thr = max(pf.EDM_TOL_BASE, pf.NOISE_EDM_FACTOR * noise)
    lo_a, hi_a = pf.NOISE_STEP_RANGE
    a_need = float(f"{min(max(2.0 * math.sqrt(0.5 * noise * n), lo_a), hi_a):.3g}")
    kkt = {str(k): {"delta_chi2": float(v), "pass": bool(v >= 0)} for k, v in (kkt_deltas or {}).items()}
    reasons = []
    if not pd:
        reasons.append("hessian_not_positive_definite")
    if edm is None or edm > thr:
        reasons.append("edm_above_threshold")
    if any(not x["pass"] for x in kkt.values()):
        reasons.append("boundary_kkt_failed")
    if a_need > step * (1 + 1e-9):
        reasons.append("step_smaller_than_noise_rule")
    out = {"gradient": g.tolist(), "hessian": H.tolist(), "edm": edm, "positive_definite": bool(pd),
           "eigenvalues": None if eig is None else np.asarray(eig).tolist(), "sigma_noise_chi2": noise,
           "edm_threshold": thr, "step": step, "step_needed": a_need, "kkt": kkt, "accepted": not reasons,
           "reasons": reasons}
    if reasons and "step_smaller_than_noise_rule" not in reasons:
        for k in range(12):
            lam = 1e-3 * 10 ** k
            try:
                d = -np.linalg.solve(H + lam * np.eye(n), g)
            except np.linalg.LinAlgError:
                continue
            pred = float(g @ d + 0.5 * d @ H @ d)
            if pred < 0 and float(np.linalg.norm(d)) <= 3.0:
                out["trial"] = {"offset": d.tolist(), "lambda": lam, "predicted_df": pred}
                break
    return out


def profiled_chi2(lis, setup1, case, phi1_fixed=None, dm=None):
    """chi2 at fixed transport (a run's exact LIS), minimised over phi0, phi1 (and s >= 0 for a template)."""
    from scipy.optimize import minimize
    x0 = [0.66, 1.0 if phi1_fixed is None else phi1_fixed] + ([0.1] if dm is not None else [])
    bnds = [PHI0_BOUNDS, PHI1_BOUNDS if phi1_fixed is None else (phi1_fixed, phi1_fixed)] + \
        ([(0.0, 1e3)] if dm is not None else [])

    def f(x):
        mu, bg = m.predict(lis, setup1, x[0], x[1], dm, x[2] if dm is not None else 0.0)
        return setup1.chi2(mu, case, bg)
    best = None
    for start in (x0, [0.6, 0.6] + x0[2:], [0.72, 1.4] + x0[2:]):
        r = minimize(f, start, method="L-BFGS-B", bounds=bnds, options={"ftol": 1e-14, "gtol": 1e-9, "eps": 1e-7})
        if best is None or r.fun < best.fun:
            best = r
    return float(best.fun), [float(x) for x in best.x]


def fisher_of(doc: dict):
    """The 5 x 5 Fisher matrix in u of a verdict (or search) JSON: its "fisher" if present, else "fisher_u_judged"
    when every coordinate was judged (verdicts written before the full matrix was added)."""
    if "fisher" in doc:
        return np.asarray(doc["fisher"], dtype=float).tolist()
    if "fisher_u_judged" in doc and list(doc.get("judged", [])) == list(range(5)):
        return np.asarray(doc["fisher_u_judged"], dtype=float).tolist()
    raise SystemExit("no 5 x 5 Fisher matrix in the given JSON (fisher, or fisher_u_judged with all five judged)")


def full_fisher(stage_fisher, judged, judged_block):
    """The stage's Fisher matrix with the judged block replaced by the verdict's Hessian in u."""
    F = np.array(stage_fisher, dtype=float)
    F[np.ix_(judged, judged)] = np.asarray(judged_block, dtype=float)
    return F.tolist()


def cmd_stencil(a) -> int:
    """Write the stencil stage of one case at its done search point (or a trial point)."""
    s = json.loads(Path(a.search).read_text(encoding="utf-8"))
    v = s["cases"][a.case]
    u_c = json.loads(a.centre_u) if a.centre_u else v["fit"]["u"]
    u_c = np.asarray(u_c, dtype=float)
    u_c[4] = max(u_c[4], 0.0)
    fisher = fisher_of(json.loads(Path(a.fisher).read_text(encoding="utf-8"))) if a.fisher else v["fisher"]
    judged, at_bound, B, offs, pts, kkt = stencil_points(u_c, fisher, a.step)
    items, labels = [], []
    for i, u in enumerate(pts):
        labels.append(f"{a.name}-{a.case}-p{i:02d}")
        items.append({"label": labels[-1], "u": u.tolist(), "kind": "1d"})
    kl = {}
    for k, u in kkt.items():
        kl[str(k)] = f"{a.name}-{a.case}-kkt{k}"
        items.append({"label": kl[str(k)], "u": u.tolist(), "kind": "1d"})
    stage = {"case": a.case, "centre_u": u_c.tolist(), "judged": judged, "at_bound": at_bound, "basis": B.tolist(),
             "step": a.step, "offsets": [np.asarray(d).tolist() for d in offs], "labels": labels, "kkt": kl,
             "fisher": np.asarray(fisher).tolist()}
    Path(a.spec_out).write_text(json.dumps({"stage": a.name, "items": items}, indent=1), encoding="utf-8")
    Path(a.stage_out).write_text(json.dumps(stage, indent=1), encoding="utf-8")
    print(len(items))
    return 0


def dm_template_source(a):
    """u -> the DM excess table at u (R2-R5's linear template of the given mass), or u -> None for a null verdict."""
    if getattr(a, "mass", None) is None:
        return lambda u: None
    dst = json.loads(Path(a.design_stage).read_text(encoding="utf-8"))
    dst.setdefault("name", a.design_name)
    tpl = templates(dst, responses(a.design_campaign))[float(a.mass)]
    return lambda u: tpl.at(u)


def cmd_verdict(a) -> int:
    st = json.loads(Path(a.stage).read_text(encoding="utf-8"))
    res = responses(a.campaign)
    missing = [x for x in st["labels"] + list(st["kkt"].values()) if x not in res]
    if missing:
        raise SystemExit(f"stencil incomplete: {missing}")
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    pf1 = a.phi1_fixed
    dm_at = dm_template_source(a)
    vals, phis = [], []
    for lab in st["labels"]:
        c2, ph = profiled_chi2(m.lis_tables(res[lab]["isotopic_lis"]), setup1, st["case"], pf1,
                               dm_at(stage_point_u(st, lab, res)))
        vals.append(c2)
        phis.append(ph)
    kd = {}
    for k, lab in st["kkt"].items():
        c2, _ = profiled_chi2(m.lis_tables(res[lab]["isotopic_lis"]), setup1, st["case"], pf1,
                              dm_at(stage_point_u(st, lab, res)))
        kd[k] = c2 - vals[0]
    out = judge_stencil(vals, st["offsets"], st["step"], kd)
    B = np.asarray(st["basis"])
    whitening_transpose = np.linalg.inv(B)                  # L^T
    Hd = np.asarray(out["hessian"])
    out.update({"case": st["case"], "phi1_fixed": pf1, "centre_u": st["centre_u"], "chi2_centre": vals[0],
                "phi_centre": phis[0], "chi2_values": vals, "judged": st["judged"], "at_bound": st["at_bound"],
                "fisher_u_judged": (whitening_transpose.T @ Hd @ whitening_transpose).tolist()})
    out["fisher"] = full_fisher(st["fisher"], st["judged"], out["fisher_u_judged"])
    dm0 = dm_at(stage_point_u(st, st["labels"][0], res))
    mu, bg = m.predict(m.lis_tables(res[st["labels"][0]]["isotopic_lis"]), setup1, phis[0][0], phis[0][1], dm0,
                       phis[0][2] if dm0 is not None else 0.0)
    out["chi2_split_centre"] = setup1.chi2(mu, st["case"], bg, split=True)
    out["dark_matter"] = None if dm0 is None else {"mass_gev": a.mass, "s_centre": phis[0][2],
                                                   "sigmav_centre_cm3_s": phis[0][2] * SIGMAV_REF}
    if "trial" in out:
        u = np.asarray(st["centre_u"], dtype=float)
        u[st["judged"]] = u[st["judged"]] + B @ np.asarray(out["trial"]["offset"])
        out["trial"]["u"] = u.tolist()
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: out.get(k) for k in ("accepted", "reasons", "edm", "edm_threshold", "chi2_centre",
                                                "sigma_noise_chi2", "step_needed")}, indent=1))
    return 0


# ------------------------------------------------------------------------------------------------ DM scan (R2-R5)
def bounded_gauss_newton(resid_fn, p0, lo, hi, steps, max_iter: int = 40, tol: float = 1e-6) -> dict:
    """Bounded Levenberg-Marquardt on a whitened residual vector: forward-difference Jacobian (steps), each step a
    bounded linear least-squares problem (scipy lsq_linear) with damping; a step is kept when chi2 = |r|^2 falls.
    Stops when the kept decrease is below tol or after max_iter Jacobians."""
    from scipy.optimize import lsq_linear
    p = np.clip(np.asarray(p0, dtype=float), lo, hi)
    lo, hi, steps = np.asarray(lo, dtype=float), np.asarray(hi, dtype=float), np.asarray(steps, dtype=float)
    free = np.nonzero(hi > lo)[0]            # a parameter with lo == hi is held (for example a fixed phi1)
    r = resid_fn(p)
    chi2 = float(r @ r)
    lam, it, evals = 1e-3, 0, 1
    for it in range(1, max_iter + 1):
        J = np.empty((r.size, free.size))
        for j, k in enumerate(free):
            h = steps[k] if p[k] + steps[k] <= hi[k] else -steps[k]
            q = p.copy()
            q[k] += h
            J[:, j] = (resid_fn(q) - r) / h
            evals += 1
        scale = np.sqrt(np.sum(J * J, axis=0)) + 1e-300
        kept = False
        for _ in range(12):
            A = np.vstack([J, np.diag(np.sqrt(lam) * scale)])
            b = np.concatenate([-r, np.zeros(free.size)])
            sol = lsq_linear(A, b, bounds=(lo[free] - p[free], hi[free] - p[free]), method="bvls")
            q = p.copy()
            q[free] = np.clip(p[free] + sol.x, lo[free], hi[free])
            rq = resid_fn(q)
            evals += 1
            cq = float(rq @ rq)
            if cq < chi2:
                dec = chi2 - cq
                p, r, chi2, kept = q, rq, cq, True
                lam = max(lam / 10, 1e-9)
                break
            lam *= 10
        if not kept or dec < tol:
            break
    return {"p": p.tolist(), "chi2": chi2, "iterations": it, "evaluations": evals}


def null_linear_model(stage: dict, res: dict) -> m.LinearLIS:
    """The null's LinearLIS from its accepted stencil: centre (offset 0), the + axis points of the judged
    coordinates (whitened step along each basis column) and the outward KKT point of each bound coordinate."""
    u0 = np.asarray(stage["centre_u"], dtype=float)
    n = len(stage["judged"])
    labels, du = [], []
    for i in range(n):                      # _stencil_offsets order: centre, (+e_0, -e_0), (+e_1, -e_1), ...
        lab = stage["labels"][1 + 2 * i]
        labels.append(lab)
        d = np.zeros(5)
        d[stage["judged"]] = np.asarray(stage["basis"]) @ (np.eye(n)[i] * stage["step"])
        du.append(d)
    for k, lab in stage["kkt"].items():
        labels.append(lab)
        du.append(np.asarray(stage_point_u(stage, lab, res), dtype=float) - u0)
    return m.LinearLIS(m.lis_tables(res[stage["labels"][0]]["isotopic_lis"]),
                       [m.lis_tables(res[x]["isotopic_lis"]) for x in labels], u0, np.array(du))


def stage_point_u(stage, label, res):
    """u of a run, read back from its point (ln D0, delta, eta, V_A, V_c)."""
    pt = res[label]["point"] if "point" in res[label] else res[label]["predictions"][0]["parameter_point"]
    return [math.log(pt["D0_cm2_s"]), pt["delta"], pt["eta"], pt["V_A_kms"], pt["V_c_kms"]]


def templates(design_stage: dict, res: dict) -> dict:
    """{mass: LinearTemplate} from the design campaign (DM on - DM off at each transport point)."""
    pts = design_stage["points"]
    order = ["c"] + [f"s{k}" for k in range(5)]
    u0 = np.asarray(pts["c"], dtype=float)
    du = np.array([np.asarray(pts[t], dtype=float) - u0 for t in order[1:]])
    name = design_stage.get("name") or next(iter(res)).split("-")[0]
    out = {}
    offs = {t: m.lis_tables(res[f"{name}-{t}-off"]["isotopic_lis"]) for t in order}
    for mass in design_stage["masses_gev"]:
        ex = [m.excess_table(m.lis_tables(res[f"{name}-{t}-m{mass:g}"]["isotopic_lis"]), offs[t]) for t in order]
        out[mass] = m.LinearTemplate(ex[0][0], ex[0][1], [e[1] for e in ex[1:]], u0, du)
    return out


def trust_sigma(F, judged):
    """Per-coordinate scale of the trust box: marginal sigma from the judged block of the verdict's Fisher matrix,
    conditional 1/sqrt(F_kk) for a coordinate on a bound (its row is the search's, not the stencil's)."""
    F = np.asarray(F, dtype=float)
    sig = 1.0 / np.sqrt(np.diag(F))
    J = list(judged)
    sig[J] = np.sqrt(np.diag(np.linalg.inv(F[np.ix_(J, J)])))
    return sig


def fit_point(lin, setup1, case, u_c, sigma_u, tpl=None, phi1_fixed=None, trust=3.0, start=None):
    """chi2 minimised over (u, phi0, phi1[, s >= 0]) on the linear models; u within +-trust sigma_u of u_c."""
    u_c = np.asarray(u_c, dtype=float)
    sig = np.asarray(sigma_u, dtype=float)
    lo = [max(a, c - trust * s) for (a, _), c, s in zip(U_BOUNDS, u_c, sig)] + [PHI0_BOUNDS[0], PHI1_BOUNDS[0]]
    hi = [min(b, c + trust * s) for (_, b), c, s in zip(U_BOUNDS, u_c, sig)] + [PHI0_BOUNDS[1], PHI1_BOUNDS[1]]
    if phi1_fixed is not None:
        lo[6] = hi[6] = phi1_fixed
    steps = list(0.05 * sig) + [1e-3, 1e-3]
    if tpl is not None:
        lo, hi, steps = lo + [0.0], hi + [1e3], steps + [1e-3]

    def resid(p):
        u = p[:5]
        dm = tpl.at(u) if tpl is not None else None
        mu, bg = m.predict(lin.at(u), setup1, p[5], p[6], dm, p[7] if tpl is not None else 0.0)
        c = setup1.covariance(case, bg)
        return np.linalg.solve(np.linalg.cholesky(c), setup1.y - mu)
    p0 = start if start is not None else list(u_c) + [0.66, 1.0 if phi1_fixed is None else phi1_fixed] + \
        ([0.05] if tpl is not None else [])
    best = None
    for s0 in ([p0] if tpl is None else [p0, p0[:7] + [0.0], p0[:7] + [0.5]]):
        if phi1_fixed is not None:
            s0 = list(s0)
            s0[6] = phi1_fixed
        r = bounded_gauss_newton(resid, s0, lo, hi, steps)
        if best is None or r["chi2"] < best["chi2"]:
            best = r
    p = best["p"]
    out = {"u": p[:5], "phi0": p[5], "phi1": p[6], "chi2": best["chi2"], "iterations": best["iterations"],
           "at_trust_edge": [k for k in range(5) if (abs(p[k] - lo[k]) < 1e-9 and lo[k] > U_BOUNDS[k][0])
                             or (abs(p[k] - hi[k]) < 1e-9 and hi[k] < U_BOUNDS[k][1])]}
    if tpl is not None:
        out["s"] = p[7]
        out["sigmav_cm3_s"] = p[7] * SIGMAV_REF
    return out


def cmd_dm_scan(a) -> int:
    if a.crflux_out:
        os.environ["CRFLUX_OUT"] = a.crflux_out
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    nst = json.loads(Path(a.null_stage).read_text(encoding="utf-8"))
    nres = responses(a.null_campaign)
    lin = null_linear_model(nst, nres)
    F = np.asarray(fisher_of(json.loads(Path(a.null_verdict).read_text(encoding="utf-8"))))
    sig = trust_sigma(F, nst["judged"])
    dst = json.loads(Path(a.design_stage).read_text(encoding="utf-8"))
    dst.setdefault("name", a.design_name)
    tpls = templates(dst, responses(a.design_campaign))
    null = fit_point(lin, setup1, a.case, nst["centre_u"], sig, phi1_fixed=a.phi1_fixed)
    rows = []
    masses = [float(x) for x in (a.masses.split(",") if a.masses else dst["masses_gev"])]
    for mass in masses:
        f = fit_point(lin, setup1, a.case, null["u"], sig, tpls[mass], a.phi1_fixed,
                      start=list(null["u"]) + [null["phi0"], null["phi1"], 0.05])
        rows.append(dict(f, mass_gev=mass, delta_chi2=null["chi2"] - f["chi2"]))
    best = max(rows, key=lambda r: r["delta_chi2"])
    out = {"format": "r2-dm-scan/1", "case": a.case, "phi1_fixed": a.phi1_fixed, "null": null, "rows": rows,
           "best": {"mass_gev": best["mass_gev"], "delta_chi2": best["delta_chi2"], "s": best["s"],
                    "sigmav_cm3_s": best["sigmav_cm3_s"], "z_local": m.z_local(best["delta_chi2"])},
           "inputs": {"null_stage": a.null_stage, "null_campaign": a.null_campaign, "design": a.design_campaign}}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({"null_chi2": null["chi2"], "best": out["best"]}))
    return 0


# ------------------------------------------------------------------------------------------------ toys (R2-R6)
def toy_scan(mu0, G, T, L, lo, hi, y) -> dict:
    """One linearised scan (R2-R6): mu = mu0 + G dp (+ s T_m), whitening L (C = L L^T fixed), dp in [lo, hi], s >= 0;
    bounded linear least squares (bvls) for the null and for each template. Returns the null chi2 and dp, per-template
    chi2 differences and the best template's index, dp and s."""
    from scipy.optimize import lsq_linear
    b = np.linalg.solve(L, np.asarray(y, dtype=float) - mu0)
    A0 = np.linalg.solve(L, G)
    r0 = lsq_linear(A0, b, bounds=(lo, hi), method="bvls")
    c0 = float(np.sum((A0 @ r0.x - b) ** 2))
    dchi, fits = [], []
    for t in T:
        A = np.column_stack([A0, np.linalg.solve(L, t)])
        r = lsq_linear(A, b, bounds=(np.append(lo, 0.0), np.append(hi, np.inf)), method="bvls")
        c = float(np.sum((A @ r.x - b) ** 2))
        dchi.append(c0 - c)
        fits.append(r.x)
    k = int(np.argmax(dchi))
    return {"chi2_null": c0, "dp_null": r0.x, "delta_chi2": np.asarray(dchi), "best": k, "dp_best": fits[k][:-1],
            "s_best": float(fits[k][-1])}


def linearised_inputs(lin, tpls, masses, setup1, case, null_fit, h=None):
    """(mu0, G, T, L, lo, hi, p0) at the null fit: p = (u, phi0, phi1); G by forward differences of the exact forward
    model on the linear LIS (backward where a bound blocks); T_m the modulated template (s = 1) at the null point;
    C from the null's background prediction."""
    p0 = np.array(list(null_fit["u"]) + [null_fit["phi0"], null_fit["phi1"]], dtype=float)
    h = np.asarray(h if h is not None else [2e-3, 5e-4, 5e-3, 0.05, 0.05, 1e-3, 1e-3])
    plo = np.array([b[0] for b in U_BOUNDS] + [PHI0_BOUNDS[0], PHI1_BOUNDS[0]])
    phi = np.array([b[1] for b in U_BOUNDS] + [PHI0_BOUNDS[1], PHI1_BOUNDS[1]])

    def mu_of(p):
        return m.predict(lin.at(p[:5]), setup1, p[5], p[6])

    mu0, bg0 = mu_of(p0)
    G = np.empty((mu0.size, p0.size))
    for k in range(p0.size):
        step = h[k] if p0[k] + h[k] <= phi[k] else -h[k]
        q = p0.copy()
        q[k] += step
        G[:, k] = (mu_of(q)[0] - mu0) / step
    T = []
    for mass in masses:
        mu1, _ = m.predict(lin.at(p0[:5]), setup1, p0[5], p0[6], tpls[mass].at(p0[:5]), 1.0)
        T.append(mu1 - mu0)
    L = np.linalg.cholesky(setup1.covariance(case, bg0))
    return mu0, G, T, L, plo - p0, phi - p0, p0


def whitened_radius(du, F, judged) -> float:
    J = list(judged)
    d = np.asarray(du, dtype=float)[J]
    return float(math.sqrt(d @ np.asarray(F, dtype=float)[np.ix_(J, J)] @ d))


TOY_INPUTS = "toy-inputs.json"
TOY_INPUT_FILES = ("null_stage", "null_verdict", "design_stage")
TOY_INPUT_CAMPAIGNS = ("null_campaign", "design_campaign")


def toy_inputs_from_campaign(start: Path, inputs_sha256: str) -> tuple[dict, Path]:
    """(inputs, CRFLUX_OUT) of a toy chunk run inside a campaign's outputs tree: the nearest parent holding
    manifest.json and toy-inputs.json, the latter's sha256 pinned; every listed file (paths relative to CRFLUX_OUT =
    the campaign's parents[2]) and each campaign's requests.json checked against the sha256 it records."""
    for d in [start, *start.parents]:
        if (d / "manifest.json").is_file() and (d / TOY_INPUTS).is_file():
            break
    else:
        raise SystemExit(f"no campaign folder with {TOY_INPUTS} above {start}")
    if m.sha256(d / TOY_INPUTS) != inputs_sha256:
        raise SystemExit(f"{d / TOY_INPUTS}: sha256 is not the pinned {inputs_sha256}")
    inp = json.loads((d / TOY_INPUTS).read_text(encoding="utf-8"))
    root = d.parents[2]
    for key in TOY_INPUT_FILES:
        if m.sha256(root / inp[key]) != inp["sha256"][key]:
            raise SystemExit(f"{inp[key]}: sha256 changed since the inputs were pinned")
    for key in TOY_INPUT_CAMPAIGNS:
        if m.sha256(root / inp[key] / "requests.json") != inp["sha256"][key]:
            raise SystemExit(f"{inp[key]}/requests.json: sha256 changed since the inputs were pinned")
    return inp, root


def cmd_toy_inputs(a) -> int:
    """Write <campaign>/toy-inputs.json: paths relative to CRFLUX_OUT and their sha256 (requests.json for campaigns)."""
    root = Path(crflux_out())
    inp = {"format": "r2-toy-inputs/1", "case": a.case, "design_name": a.design_name, "sha256": {}}
    for key in TOY_INPUT_FILES + TOY_INPUT_CAMPAIGNS:
        path = Path(getattr(a, key)).resolve()
        inp[key] = str(path.relative_to(root.resolve()))
        target = path / "requests.json" if key in TOY_INPUT_CAMPAIGNS else path
        inp["sha256"][key] = m.sha256(target)
    Path(a.out).write_text(json.dumps(inp, indent=1), encoding="utf-8")
    print(m.sha256(a.out))
    return 0


def cmd_toys(a) -> int:
    if a.from_campaign:
        if not a.inputs_sha256:
            raise SystemExit("--from-campaign needs --inputs-sha256")
        inp, root = toy_inputs_from_campaign(Path.cwd(), a.inputs_sha256)
        a.crflux_out = str(root)
        a.case, a.design_name = inp["case"], inp["design_name"]
        for key in TOY_INPUT_FILES + TOY_INPUT_CAMPAIGNS:
            setattr(a, key, str(root / inp[key]))
    if a.crflux_out:
        os.environ["CRFLUX_OUT"] = a.crflux_out
    missing = [k for k in TOY_INPUT_FILES + TOY_INPUT_CAMPAIGNS if not getattr(a, k)]
    if missing:
        raise SystemExit(f"toys: missing {missing} (or use --from-campaign)")
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    nst = json.loads(Path(a.null_stage).read_text(encoding="utf-8"))
    lin = null_linear_model(nst, responses(a.null_campaign))
    F = np.asarray(fisher_of(json.loads(Path(a.null_verdict).read_text(encoding="utf-8"))))
    dst = json.loads(Path(a.design_stage).read_text(encoding="utf-8"))
    dst.setdefault("name", a.design_name)
    masses = [float(x) for x in dst["masses_gev"]]
    tpls = templates(dst, responses(a.design_campaign))
    null = fit_point(lin, setup1, a.case, nst["centre_u"], trust_sigma(F, nst["judged"]))
    mu0, G, T, L, lo, hi, p0 = linearised_inputs(lin, tpls, masses, setup1, a.case, null)
    obs = toy_scan(mu0, G, T, L, lo, hi, setup1.y)
    n = (a.stop - a.first) if a.stop is not None else a.n
    if n is None or n <= 0:
        raise SystemExit("toys: give --n, or --stop above --first")
    rows = []
    for i in range(a.first, a.first + n):
        rng = np.random.default_rng([a.seed, i])
        y = mu0 + L @ rng.standard_normal(mu0.size)
        t = toy_scan(mu0, G, T, L, lo, hi, y)
        rn = whitened_radius(t["dp_null"][:5], F, nst["judged"])
        rb = whitened_radius(t["dp_best"][:5], F, nst["judged"])
        rows.append({"toy": i, "q": float(t["delta_chi2"][t["best"]]), "best_mass_gev": masses[t["best"]],
                     "r_null": rn, "r_best": rb, "face": bool(max(rn, rb) > a.r_acc)})
    q_obs = float(obs["delta_chi2"][obs["best"]])
    out = {"format": "r2-toys/1", "case": a.case, "seed": a.seed, "first": a.first, "n": n, "r_acc": a.r_acc,
           "q_obs_linearised": q_obs, "best_mass_obs_gev": masses[obs["best"]],
           "n_ge_obs": sum(r["q"] >= q_obs for r in rows), "n_face": sum(r["face"] for r in rows), "rows": rows}
    if a.result:
        Path(a.result).write_text(json.dumps(out, indent=1), encoding="utf-8")
        print(json.dumps({k: out[k] for k in ("q_obs_linearised", "best_mass_obs_gev", "n", "n_ge_obs", "n_face")}))
    else:                                     # a crflux_job tool chunk keeps the stdout JSON in its result
        print(json.dumps(out))
    return 0


# ------------------------------------------------------------------------------------------------ linear checks
CHECK_DCHI2 = 0.1     # R2-R5 anchors and R2-R6 checks (P2-R10's): |chi2_lin - chi2_direct| <= 0.1 ...
CHECK_BIN_SIGMA = 0.1  # ... and every bin within 0.1 sigma_data


def compare_point(lis_direct, excess_direct, lis_linear, excess_linear, setup1, case, phi1_fixed=None):
    """Null and DM model at one point, direct runs against the linear models: chi2 profiled over phi (and s) for
    each, and the largest bin deviation |mu_lin - mu_dir| / sigma_data at the direct fit's parameters."""
    out = {}
    sig = np.sqrt(np.diag(setup1.covariance(case, np.asarray(setup1.antiproton["values"]))))
    for model, (ld, ed, ll, el) in {"null": (lis_direct, None, lis_linear, None),
                                    "dm": (lis_direct, excess_direct, lis_linear, excess_linear)}.items():
        cd, xd = profiled_chi2(ld, setup1, case, phi1_fixed, ed)
        cl, _ = profiled_chi2(ll, setup1, case, phi1_fixed, el)
        s_val = xd[2] if ed is not None else 0.0
        mud, _ = m.predict(ld, setup1, xd[0], xd[1], ed, s_val)
        mul, _ = m.predict(ll, setup1, xd[0], xd[1], el, s_val)
        dev = float(np.max(np.abs(mul - mud) / sig))
        out[model] = {"chi2_direct": cd, "chi2_linear": cl, "delta": cl - cd, "max_bin_dev_sigma": dev,
                      "pass": bool(abs(cl - cd) <= CHECK_DCHI2 and dev <= CHECK_BIN_SIGMA)}
    out["pass"] = out["null"]["pass"] and out["dm"]["pass"]
    return out


def cmd_linear_check(a) -> int:
    """Points file {"points": [{"name", "u", "mass_gev", "oned": [campaign, label], "off": [...], "on": [...]}]}."""
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    nst = json.loads(Path(a.null_stage).read_text(encoding="utf-8"))
    lin = null_linear_model(nst, responses(a.null_campaign))
    dst = json.loads(Path(a.design_stage).read_text(encoding="utf-8"))
    dst.setdefault("name", a.design_name)
    tpls = templates(dst, responses(a.design_campaign))
    pts = json.loads(Path(a.points).read_text(encoding="utf-8"))["points"]
    cache = {}

    def run(ref):
        if ref[0] not in cache:
            cache[ref[0]] = responses(ref[0])
        return m.lis_tables(cache[ref[0]][ref[1]]["isotopic_lis"])
    rows = []
    for p in pts:
        u = np.asarray(p["u"], dtype=float)
        exd = m.excess_table(run(p["on"]), run(p["off"]))
        r = compare_point(run(p["oned"]), exd, lin.at(u), tpls[float(p["mass_gev"])].at(u), setup1, a.case,
                          a.phi1_fixed)
        rows.append(dict(r, name=p["name"]))
    out = {"format": "r2-linear-check/1", "case": a.case, "rows": rows, "all_pass": all(r["pass"] for r in rows)}
    Path(a.out).write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps([{k: r[k] for k in ("name", "pass")} for r in rows]))
    return 0


# ------------------------------------------------------------------------------------------------ attribution
def production_table_path() -> Path:
    """The declared antiproton production table of the Setup 1 base block (declared:<sha256>:<path>), sha checked."""
    ref = base()["transport_1d"]["cross_sections"]["antiproton_production_set"]
    kind, sha, path = ref.split(":", 2)
    if kind != "declared" or m.sha256(path) != sha:
        raise SystemExit(f"production table {path}: not the declared sha256 {sha}")
    return Path(path)


def cmd_attribute(a) -> int:
    import r2_attribution as att
    sys.path.insert(0, str(HERE.parents[1] / "profiles" / "theory" / "cr-secondary-antiprotons" / "scripts"))
    import published_sets
    setup1 = m.Setup1Data(str(Path(crflux_out()) / m.W17_DIR_DEFAULT))
    st = json.loads(Path(a.stage).read_text(encoding="utf-8"))
    res = responses(a.campaign)
    centre = st["labels"][0]
    iso = m.lis_tables(res[centre]["isotopic_lis"])
    dm = dm_template_source(a)(stage_point_u(st, centre, res))
    table = published_sets.read_usine_table(production_table_path())
    geo = att.geometry_ratio_from_bench(a.bench_campaign, setup1) if a.bench_campaign else None
    rows = att.attribute(iso, setup1, st["case"], table, geo, dm)
    out = {"format": "r2-attribution/1", "case": st["case"], "stage": a.stage, "centre": centre, "mass_gev": a.mass,
           "rows": rows}
    Path(a.out).write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    print(json.dumps({k: (v.get("delta") if isinstance(v, dict) else v) for k, v in rows.items()}, default=float))
    return 0


# ------------------------------------------------------------------------------------------------ primaries
def reinert_winkler_lis(R, a, rl, g):
    return R / math.sqrt(R * R + rl * rl) * a * R ** (-g) * (1 + (R / 275.0) ** (0.157 / 0.074)) ** 0.074


def primaries_check(isotopic_lis: dict) -> dict:
    lis = m.lis_tables(isotopic_lis)
    out = {}
    Rs = np.geomspace(3, 1000, 30)
    for name, (a, rl, g, isos) in REINERT_WINKLER_PRIMARIES.items():
        tot = np.zeros_like(Rs)
        have = [i for i in isos if i in lis]
        if not have:
            out[name] = {"status": "not in the run"}
            continue
        for i in have:
            t = lis[i]
            T = m.ekn_of_rigidity(Rs, t.z, t.a, t.m)
            tot += t(T) * (t.z / t.a) ** 2 * Rs / (T + t.m)
        ratio = tot / np.array([reinert_winkler_lis(R, a, rl, g) for R in Rs])
        sel = (Rs >= 10) & (Rs <= 200)
        out[name] = {"max_abs_dev_10_200": float(np.max(np.abs(ratio[sel] - 1))),
                     "pass_3pct": bool(np.max(np.abs(ratio[sel] - 1)) <= 0.03),
                     "ratio": {f"{R:.3g}": round(float(x), 4) for R, x in zip(Rs[::3], ratio[::3])}}
    return out


def cmd_primaries(a) -> int:
    r = json.loads(Path(a.response).read_text(encoding="utf-8"))["results"][0]
    print(json.dumps(primaries_check(r["isotopic_lis"]), indent=1))
    return 0


def cmd_requests(a) -> int:
    spec = json.loads(Path(a.spec).read_text(encoding="utf-8"))
    doc = build_items(spec)
    Path(a.out).write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(len(doc["items"]))
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("requests")
    p.add_argument("--spec", required=True)
    p.add_argument("--out", required=True)
    p = sub.add_parser("search")
    p.add_argument("--campaign", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--cases", default="with,without")
    p.add_argument("--phi1-fixed", type=float, default=None, help="the stated variant: phi1 held at this value")
    p = sub.add_parser("next-stage")
    p.add_argument("--search", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--spec-out", required=True)
    p.add_argument("--stage-out", required=True)
    p = sub.add_parser("stencil")
    p.add_argument("--search", required=True)
    p.add_argument("--case", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--step", type=float, default=0.1)
    p.add_argument("--centre-u", default=None, help="JSON list: a trial point instead of the search minimiser")
    p.add_argument("--fisher", default=None,
                   help="a verdict JSON with its Fisher matrix (key fisher or fisher_u_judged)")
    p.add_argument("--spec-out", required=True)
    p.add_argument("--stage-out", required=True)
    p = sub.add_parser("verdict")
    p.add_argument("--campaign", required=True)
    p.add_argument("--stage", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--phi1-fixed", type=float, default=None)
    p.add_argument("--mass", type=float, default=None, help="a DM fit's verdict: profile s with this mass's template")
    p.add_argument("--design-stage", default=None)
    p.add_argument("--design-campaign", default=None)
    p.add_argument("--design-name", default="dmw")
    p = sub.add_parser("dm-scan")
    p.add_argument("--case", required=True)
    p.add_argument("--null-stage", required=True)
    p.add_argument("--null-campaign", required=True)
    p.add_argument("--null-verdict", required=True)
    p.add_argument("--design-stage", required=True)
    p.add_argument("--design-campaign", required=True)
    p.add_argument("--design-name", default="dmw")
    p.add_argument("--masses", default=None)
    p.add_argument("--phi1-fixed", type=float, default=None)
    p.add_argument("--crflux-out", default=None)
    p.add_argument("--out", required=True)
    p = sub.add_parser("toys")
    p.add_argument("--case", default="without")
    p.add_argument("--null-stage")
    p.add_argument("--null-campaign")
    p.add_argument("--null-verdict")
    p.add_argument("--design-stage")
    p.add_argument("--design-campaign")
    p.add_argument("--from-campaign", action="store_true",
                   help="inputs from <campaign>/toy-inputs.json above the working directory (a tool chunk)")
    p.add_argument("--inputs-sha256", default=None)
    p.add_argument("--design-name", default="dmw")
    p.add_argument("--n", type=int, default=None)
    p.add_argument("--first", type=int, default=0)
    p.add_argument("--stop", type=int, default=None, help="toys first .. stop-1 (a campaign chunk's item range)")
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--r-acc", type=float, required=True)
    p.add_argument("--crflux-out", default=None)
    p.add_argument("--result", default=None, help="write the full JSON here (else it goes to stdout)")
    p = sub.add_parser("toy-inputs")
    p.add_argument("--case", default="without")
    p.add_argument("--null-stage", required=True)
    p.add_argument("--null-campaign", required=True)
    p.add_argument("--null-verdict", required=True)
    p.add_argument("--design-stage", required=True)
    p.add_argument("--design-campaign", required=True)
    p.add_argument("--design-name", default="dmw")
    p.add_argument("--out", required=True)
    p = sub.add_parser("linear-check")
    p.add_argument("--case", required=True)
    p.add_argument("--null-stage", required=True)
    p.add_argument("--null-campaign", required=True)
    p.add_argument("--design-stage", required=True)
    p.add_argument("--design-campaign", required=True)
    p.add_argument("--design-name", default="dmw")
    p.add_argument("--points", required=True)
    p.add_argument("--phi1-fixed", type=float, default=None)
    p.add_argument("--out", required=True)
    p = sub.add_parser("attribute")
    p.add_argument("--stage", required=True, help="the accepted stencil stage of the fit (its centre run is used)")
    p.add_argument("--campaign", required=True)
    p.add_argument("--bench-campaign", default=None)
    p.add_argument("--mass", type=float, default=None)
    p.add_argument("--design-stage", default=None)
    p.add_argument("--design-campaign", default=None)
    p.add_argument("--design-name", default="dmw")
    p.add_argument("--out", required=True)
    p = sub.add_parser("primaries")
    p.add_argument("--response", required=True)
    a = ap.parse_args(argv)
    return {"requests": cmd_requests, "search": cmd_search, "next-stage": cmd_next_stage,
            "stencil": cmd_stencil, "verdict": cmd_verdict, "dm-scan": cmd_dm_scan,
            "toys": cmd_toys, "toy-inputs": cmd_toy_inputs, "linear-check": cmd_linear_check,
            "attribute": cmd_attribute,
            "primaries": cmd_primaries}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
