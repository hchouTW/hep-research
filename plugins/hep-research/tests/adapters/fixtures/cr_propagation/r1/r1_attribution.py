#!/usr/bin/env python3
"""cr-flux-fits R1: attribution studies of rule R1-R1 (8) (VALIDATION.md CRFLUX-R1). Attribution only, no pass.

Usage: r1_attribution.py --out DIR [--plugin-root ROOT]
(a) force-field modulation of Eq. 12 at fixed phi; (b) uncorrelated part = f x acceptance with chi2 = 25.
Writes DIR/attribution.json; prints a JSON summary with a "status" key. Exit 0 ok, 1 a fit failed.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from scipy import optimize

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import r1_fit as base  # noqa: E402

NAMES6 = base.NAMES + ["phi_gv"]
PHIS = [0.0, 0.3, 0.4, 0.5, 0.55, 0.6, 0.62, 0.7, 0.8, 1.0]
B6 = base.BOUNDS + [[0.0, 2.0]]
S6 = base.SCALES + [0.1]


def doc6(d, sigma2, phi, start=None, fixed=None, multistart=None):
    ds = {"name": "proton-flux-2021-review", "y": d["y"].tolist(), "cov": np.diag(sigma2).tolist(),
          "bins": d["bins"].tolist()}
    fx = {5: float(phi), **(fixed or {})}
    st = list(start or (base.START + [phi]))
    for i, v in fx.items():
        st[i] = v
    return {"model": "plugin",
            "model_options": {"plugin": {"path": str(base.PLUGIN), "function": "bin_average_force_field",
                                         "n_params": 6}},
            "datasets": [ds], "start": st, "bounds": B6, "scales": S6,
            "fixed": [{"index": i, "value": v} for i, v in sorted(fx.items())],
            **({} if multistart is None else {"multistart": multistart})}


def fit6(cf, d, sigma2, phi, start=None, fixed=None, multistart=None):
    out = cf.fit_datasets(doc6(d, sigma2, phi, start, fixed, multistart), allow_plugin=True, base_dir=HERE)
    if out.get("at_bound"):
        raise RuntimeError(f"phi {phi}: parameters at a bound {out['at_bound']}")
    return out


def profile(cf, d, sigma2, phi, best, k):
    chi2_min = best["chi2"]
    cache = {}

    def prof(v):
        if v not in cache:
            # warm-started from the multistarted best fit: one start (the single-start warning is expected and not
            # read; only chi2 is used), as r1_fit.profile_interval (FIX-MULTISTART review r1)
            cache[v] = fit6(cf, d, sigma2, phi, start=best["theta"], fixed={k: float(v)},
                            multistart=False)["chi2"] - chi2_min - 1.0
        return cache[v]
    v0, step = best["theta"][k], best["theta_errors"][k]
    out = {}
    for sign, name in ((1, "plus"), (-1, "minus")):
        a, b, n = v0, v0 + sign * step, 0
        while prof(b) < 0.0:
            a, b, n = b, b + sign * step, n + 1
            if n > 30:
                raise RuntimeError("no crossing")
        out[name] = abs(optimize.brentq(prof, min(a, b), max(a, b), xtol=1e-12 * max(1.0, abs(v0))) - v0)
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
    c = d["comp"]
    stat2, acc2 = c["statistical"] ** 2, c["acceptance"] ** 2
    res = {"status": "ok", "rule": "R1-R1 (8), attribution only", "a_force_field": [], "b_error_split": []}
    for phi in PHIS:
        o = fit6(cf, d, stat2 + acc2, phi)
        res["a_force_field"].append({"phi_gv": phi, "theta": dict(zip(NAMES6, o["theta"])), "chi2": o["chi2"],
                                     "dof": o["dof"] , "edm": o["edm"],
                                     "hessian_errors": dict(zip(NAMES6, o["theta_errors"]))})
    for phi in (0.0, 0.5, 0.62):
        def g(f):
            return fit6(cf, d, stat2 + f * f * acc2, phi)["chi2"] - 25.0
        f = optimize.brentq(g, 0.05, 1.0, xtol=1e-6)
        sig = stat2 + f * f * acc2
        best = fit6(cf, d, sig, phi)
        prof = {base.NAMES[k]: profile(cf, d, sig, phi, best, k) for k in base.COMPARED}
        rows = {}
        for k in base.COMPARED:
            nm = base.NAMES[k]
            val, ep, em = base.PUBLISHED[nm]
            v = best["theta"][k]
            sg = ep if v > val else em
            rows[nm] = {"fitted": v, "deviation_in_sigma": abs(v - val) / sg, "error_plus": prof[nm]["plus"],
                        "error_minus": prof[nm]["minus"], "factor_plus": prof[nm]["plus"] / ep,
                        "factor_minus": prof[nm]["minus"] / em}
        res["b_error_split"].append({"phi_gv": phi, "f": f, "chi2": best["chi2"], "edm": best["edm"],
                                     "C": best["theta"][0], "rows": rows})
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "attribution.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({"status": "ok", "written": "attribution.json"}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
