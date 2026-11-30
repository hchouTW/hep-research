#!/usr/bin/env python3
"""cr-flux-fits R1 rework 1: attribution study of rule R1-R1 (9) (VALIDATION.md CRFLUX-R1). Attribution only, no pass.

Usage: r1_shape_study.py --out DIR [--plugin-root ROOT]
(a) the uncorrelated part = k x one error column (statistical alone: sigma = k sigma_stat; any other column:
    sigma^2 = sigma_stat^2 + k^2 sigma_col^2), k chosen for chi2 = 25, at fixed force-field phi (0, 0.50, 0.56,
    0.62 GV; 0.50-0.62 GV is the review's stated range, ref. [77] of ams02:S01): fitted values, pulls, Hessian error
    factors, and profile (Delta chi2 = 1) error factors for the stat, total-systematic and acceptance columns at
    phi = 0, 0.50 and 0.62 GV;
(b) chi2 of the published parameter set (C = 0.447) with stat (+) sigma_acc at the same phi, and the best C with
    the published shape held;
(c) the (sol) cross-check: half the change of each parameter between phi = 0.50 and 0.62 GV in the force-field
    study of attribution.json, against the printed (sol) errors.
Writes DIR/shape-study.json; prints a JSON summary with a "status" key. Exit 0 ok, 1 a fit failed.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import optimize

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r1_attribution as attr  # noqa: E402
import r1_fit as base  # noqa: E402
import review_smooth_break as model  # noqa: E402

PHIS = [0.0, 0.50, 0.56, 0.62]
COLUMNS = {"statistical": "statistical", "systematic_total": None, "acceptance": "acceptance",
           "unfolding": "unfolding", "rigidity_scale": "rigidity_scale"}
PROFILED_COLUMNS = ("statistical", "systematic_total", "acceptance")
PROFILED_PHIS = (0.0, 0.50, 0.62)
PUBLISHED_THETA = [base.PUBLISHED_C, -2.853, 0.22, 0.09, 331.0]
PUBLISHED_SOL = {"C": 0.003, "gamma": 0.007, "dgamma": 0.01, "s": 0.01, "R0_gv": 2.0}


def column(d, name):
    return d["sys_total"] if COLUMNS[name] is None else d["comp"][COLUMNS[name]]


def sigma2_for(d, name, k):
    stat = d["comp"]["statistical"]
    if name == "statistical":
        return (k * stat) ** 2
    return stat ** 2 + (k * column(d, name)) ** 2


def solve_k(cf, d, name, phi):
    g = lambda k: attr.fit6(cf, d, sigma2_for(d, name, k), phi)["chi2"] - 25.0
    lo, hi = (1.0, 50.0) if name == "statistical" else (1e-3, 3.0)
    if g(lo) < 0 or g(hi) > 0:
        return None
    return optimize.brentq(g, lo, hi, xtol=1e-6)


def pulls_and_factors(theta, errs):
    out = {}
    for k in base.COMPARED:
        nm = base.NAMES[k]
        val, ep, em = base.PUBLISHED[nm]
        v = theta[k]
        sg = ep if v > val else em
        e = errs[nm]
        out[nm] = {"fitted": v, "pull_sigma": abs(v - val) / sg,
                   **({"factor_plus": e["plus"] / ep, "factor_minus": e["minus"] / em,
                       "error_plus": e["plus"], "error_minus": e["minus"]} if isinstance(e, dict) else
                      {"factor_hessian_vs_mean": e / (0.5 * (ep + em)), "hessian_error": e})}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--plugin-root", default=str(HERE.parents[4]))
    a = ap.parse_args(argv)
    root = Path(a.plugin_root).resolve()
    sys.path.insert(0, str(root / "skills/hep-statistics/scripts"))
    import covariance_fit as cf
    d = base.load(root)
    res = {"status": "ok", "rule": "R1-R1 (9), committed after the fit of record; attribution only",
           "a_shape": [], "b_published_point": [], "c_sol_crosscheck": {}}
    for name in COLUMNS:
        for phi in PHIS:
            k = solve_k(cf, d, name, phi)
            if k is None:
                res["a_shape"].append({"column": name, "phi_gv": phi, "k": None, "note": "chi2 = 25 not bracketed"})
                continue
            sig = sigma2_for(d, name, k)
            best = attr.fit6(cf, d, sig, phi)
            herr = dict(zip(attr.NAMES6, best["theta_errors"]))
            row = {"column": name, "phi_gv": phi, "k": k, "chi2": best["chi2"], "edm": best["edm"],
                   "C": best["theta"][0], "hessian": pulls_and_factors(best["theta"], herr)}
            if name in PROFILED_COLUMNS and phi in PROFILED_PHIS:
                prof = {base.NAMES[j]: attr.profile(cf, d, sig, phi, best, j) for j in base.COMPARED}
                row["profile"] = pulls_and_factors(best["theta"], prof)
            res["a_shape"].append(row)
    c = d["comp"]
    sig_acc = c["statistical"] ** 2 + c["acceptance"] ** 2
    for phi in PHIS:
        th = PUBLISHED_THETA + [phi]
        m1 = model.bin_average_force_field([1.0] + th[1:], d["bins"])
        r = d["y"] - model.bin_average_force_field(th, d["bins"])
        c_best = float(np.sum(d["y"] * m1 / sig_acc) / np.sum(m1 * m1 / sig_acc))
        rb = d["y"] - c_best * m1
        res["b_published_point"].append({"phi_gv": phi, "chi2_published_C": float(np.sum(r * r / sig_acc)),
                                         "best_C_shape_held": c_best, "chi2_best_C": float(np.sum(rb * rb / sig_acc)),
                                         "n_points": len(d["y"]), "error_model": "stat (+) sigma_acc"})
    ff = json.loads((HERE / "attribution.json").read_text())["a_force_field"]
    at = {round(r["phi_gv"], 2): r["theta"] for r in ff}
    for nm in ("C", "gamma", "dgamma", "s", "R0_gv"):
        half = 0.5 * abs(at[0.62][nm] - at[0.5][nm])
        res["c_sol_crosscheck"][nm] = {"half_change_0.50_to_0.62": half, "printed_sol": PUBLISHED_SOL[nm]}
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "shape-study.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({"status": "ok", "written": "shape-study.json"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
