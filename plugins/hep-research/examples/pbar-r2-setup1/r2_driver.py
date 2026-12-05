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
        fit = fit_case(lin, setup1, case, u0, prev)
        F = fisher_u(lin, setup1, case, fit["u"], fit["phi0"], fit["phi1"])
        try:
            sig = np.sqrt(np.diag(np.linalg.inv(F)))
            Lc = np.linalg.cholesky(F)
            wstep = float(np.linalg.norm(Lc.T @ (np.asarray(fit["u"]) - u0)))
        except np.linalg.LinAlgError:
            sig, wstep = None, None
        # direct chi2 at the centre (profiled over phi on the exact centre run)
        cfit = fit_case(lin, setup1, case, u0, [1e-9] * 5, trust=0.0)
        dchi = cfit["chi2"] - fit["chi2"]
        out["cases"][case] = {
            "centre": cl, "u_centre": u0.tolist(), "chi2_centre_profiled": cfit["chi2"],
            "phi_centre": [cfit["phi0"], cfit["phi1"]], "fit": fit, "predicted_decrease": dchi,
            "whitened_step": wstep, "sigma_u": None if sig is None else np.asarray(sig).tolist(),
            "sigma_cond": (1.0 / np.sqrt(np.clip(np.diag(F), 1e-300, None))).tolist(),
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
    p = sub.add_parser("next-stage")
    p.add_argument("--search", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--spec-out", required=True)
    p.add_argument("--stage-out", required=True)
    p = sub.add_parser("primaries")
    p.add_argument("--response", required=True)
    a = ap.parse_args(argv)
    return {"requests": cmd_requests, "search": cmd_search, "next-stage": cmd_next_stage,
            "primaries": cmd_primaries}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
