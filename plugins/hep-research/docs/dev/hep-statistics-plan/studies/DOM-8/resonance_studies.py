"""DOM-8 studies of skills/hep-statistics/scripts/resonance_search.py (task spec Part B section 6.8 DOM-8 acceptance;
the coverage part of the section 7.1 test set). Development record (source repository only). Two studies, chosen by the
preregistration's "study" key:

null_interference  The local null distribution of the interference test of g = 0 (nu = b + g^2 S + g I, I = r S
                   in every bin, no nuisance): brute-force background-only Poisson toys drawn here (numpy
                   default_rng(toy_seed(seed, i)); toy i draws one data set of each setting, in the preregistered
                   order), each analysed by the tool's own statistic (resonance_search.q_at_zero on the tool's
                   model-spec card, the fits started on both signs of g). Compared: P(q >= u | g = 0) from the toys
                   with the tool's closed form (resonance_search.closed_form_p at the setting's d) at the
                   preregistered u, by the R1 approximation rule; negative control: chi2_1 in the weak-interference
                   setting (d <= 0.5, u >= 4), which must be rejected. A toy whose fit fails counts as exceeding
                   every u (2026-12-14 denominator ruling (a)).
bump_global        The global p-value of the mass x width template scan (resonance_search.scan_fields: q0 at every
                   Gaussian template over a known flat background): background-only toys (numpy
                   default_rng(toy_seed(seed, i))) give the maximum of the q0 field and its Euler characteristic at
                   the fitting levels; N1 and N2 are fitted from the merged Euler characteristics
                   (euler_characteristic.fit_coefficients, with their covariance), and the expansion's global p at
                   each preregistered level is compared with the toy fraction of maxima at or above it, by the R1
                   approximation rule (sigma_rel combines the binomial error and the error of N1 and N2, as
                   euler_characteristic.toy_check); negative control: the local p (half chi2_1 tail) at the middle
                   level, which needs an effective trials factor of at least 3 there and must be rejected.

Every tolerance and setting is read from a machine-readable key of the preregistration; `derive` recomputes the
deterministic quantities (the bins, templates, d, the closed-form and control values), and `run` and `verdict` stop
unless the preregistered values equal them (relative 1e-9).

  derive --prereg P                          the deterministic quantities of P (no random numbers)
  run --prereg P --start A --stop B --out F  items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M              the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
if str(PLUGIN) not in sys.path:
    sys.path.insert(0, str(PLUGIN))

REL_TOL = 1e-9


def _tool():
    spec = importlib.util.spec_from_file_location(
        "resonance_search", PLUGIN / "skills" / "hep-statistics" / "scripts" / "resonance_search.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _z(alpha: float, m: int) -> float:
    return NormalDist().inv_cdf(1.0 - alpha / (2.0 * m))


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= REL_TOL * max(1.0, abs(a), abs(b))


# ------------------------------------------------------------------------------------------------ settings
def interference_setting(cfg: dict) -> dict:
    """b, S, I = r S and the tool's regime of one null_interference setting (r from the declared d)."""
    tool = _tool()
    nb = cfg["bins"]
    centre = (nb - 1) / 2.0
    s = [cfg["signal_peak"] * math.exp(-0.5 * ((k - centre) / cfg["signal_width_bins"]) ** 2) for k in range(nb)]
    b = [float(cfg["background"])] * nb
    sigma_h = math.fsum(x * x / y for x, y in zip(s, b)) ** -0.5
    r = cfg["sign"] * 2.0 * math.sqrt(cfg["d"] * sigma_h)
    doc = {"background": b, "observed": [int(round(x)) for x in b], "signal": s, "interference": [r * x for x in s],
           "g_range": list(cfg["g_range"])}
    spec = tool.load_interference(doc, True)
    model, reg, _prob = tool._bind(spec, spec["points"][0], None)
    return {"doc": doc, "spec": spec, "regime": reg, "r": r, "sigma_h": sigma_h}


def derive_null(prereg: dict) -> dict:
    tool = _tool()
    out = {}
    for cfg in prereg["settings"]:
        st = interference_setting(cfg)
        reg = st["regime"]
        rows = []
        for u in cfg["levels"]:
            rows.append({"u": u, "closed_form_p": tool.closed_form_p(u, reg["d"]),
                         "chi2_1_p": 2.0 * (1.0 - NormalDist().cdf(math.sqrt(u)))})
        out[cfg["name"]] = {"r": st["r"], "sigma_h": st["sigma_h"], "d": reg["d"], "h_min": reg["h_min"],
                            "constant_ratio": reg["constant_ratio"], "closed_form": reg["closed_form"], "levels": rows}
    return out


def bump_setting(prereg: dict) -> dict:
    tool = _tool()
    g = prereg["geometry"]
    nb = g["bins"]
    edges = [g["range"][0] + (g["range"][1] - g["range"][0]) * k / nb for k in range(nb + 1)]
    masses = [g["mass_first"] + g["mass_step"] * k for k in range(g["mass_points"])]
    doc = {"background": [float(g["background"])] * nb, "observed": [0] * nb, "bin_edges": edges,
           "signal": {"kind": "gaussian", "masses": masses, "widths": list(g["widths"])}}
    tp = tool.templates_for(doc, nb)
    return {"doc": doc, "templates": tp["templates"], "background": doc["background"]}


def derive_bump(prereg: dict) -> dict:
    st = bump_setting(prereg)
    rows = []
    for lv in prereg["levels"]:
        u = lv["u"]
        rows.append({"label": lv["label"], "u": u, "local_p": 0.5 * math.erfc(math.sqrt(u / 2.0))})
    return {"templates": [len(st["templates"]), len(st["templates"][0])], "levels": rows}


def derive(prereg: dict) -> dict:
    return derive_null(prereg) if prereg["study"] == "null_interference" else derive_bump(prereg)


def _check_prereg(prereg: dict) -> None:
    """Stop unless the preregistered deterministic values equal derive()."""
    got = derive(prereg)
    if prereg["study"] == "null_interference":
        for cfg in prereg["settings"]:
            g = got[cfg["name"]]
            exp = cfg["derived"]
            for key in ("r", "d"):
                if not _same(g[key], exp[key]):
                    sys.exit(f"preregistered {cfg['name']}.{key} = {exp[key]} differs from derive(): {g[key]}")
            for row, pre in zip(g["levels"], exp["closed_form_p"]):
                if not _same(row["closed_form_p"], pre):
                    sys.exit(f"preregistered closed-form p {pre} differs from derive(): {row['closed_form_p']}")
    else:
        for row, lv in zip(got["levels"], prereg["levels"]):
            if not _same(row["local_p"], lv["local_p"]):
                sys.exit(f"preregistered local p {lv['local_p']} differs from derive(): {row['local_p']}")


# ------------------------------------------------------------------------------------------------- run
def run_null(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    from core.stats.toy_ensemble import toy_seed
    tool = _tool()
    settings = []
    for cfg in prereg["settings"]:
        st = interference_setting(cfg)
        model, reg, prob = tool._bind(st["spec"], st["spec"]["points"][0], None)
        settings.append((cfg, np.asarray(st["doc"]["background"], float), prob))
    counts = {}
    for cfg, _b, _p in settings:
        counts[f"{cfg['name']}_toys"] = 0
        counts[f"{cfg['name']}_failed"] = 0
        for k in range(len(cfg["levels"])):
            counts[f"{cfg['name']}_exceed_{k}"] = 0
    for i in range(start, stop):
        rng = np.random.default_rng(toy_seed(prereg["seed"], i))
        for cfg, b, prob in settings:
            n = rng.poisson(b)
            q, _glob = tool.q_at_zero(prob, {"observed": [int(v) for v in n]})
            name = cfg["name"]
            counts[f"{name}_toys"] += 1
            if not math.isfinite(q):
                counts[f"{name}_failed"] += 1
            for k, u in enumerate(cfg["levels"]):
                if not math.isfinite(q) or q >= u:
                    counts[f"{name}_exceed_{k}"] += 1
    return counts


def run_bump(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    from core.stats import euler_characteristic as ec
    from core.stats.toy_ensemble import toy_seed
    tool = _tool()
    st = bump_setting(prereg)
    b = np.asarray(st["background"], float)
    tmpl = np.asarray(st["templates"], float)
    fit = [float(u) for u in prereg["fitting_levels"]]
    levels = [float(lv["u"]) for lv in prereg["levels"]]
    counts = {"toys": 0, "nonfinite": 0}
    for j in range(len(fit)):
        counts[f"ec_sum_{j}"] = 0
        for k in range(j, len(fit)):
            counts[f"ec_prod_{j}_{k}"] = 0
    for k in range(len(levels)):
        counts[f"exceed_{k}"] = 0
    block = prereg["vector_block"]
    for a in range(start, stop, block):
        idx = range(a, min(stop, a + block))
        n = np.stack([np.random.default_rng(toy_seed(prereg["seed"], i)).poisson(b) for i in idx])
        f = tool.scan_fields(n, b, tmpl)
        bad = ~np.all(np.isfinite(f.reshape(f.shape[0], -1)), axis=1)
        mx = np.where(bad, np.inf, f.reshape(f.shape[0], -1).max(axis=1))
        e = ec.euler_samples(np.where(np.isfinite(f), f, 0.0), fit).astype(np.int64)
        counts["toys"] += int(f.shape[0])
        counts["nonfinite"] += int(np.sum(bad))
        for j in range(len(fit)):
            counts[f"ec_sum_{j}"] += int(e[:, j].sum())
            for k in range(j, len(fit)):
                counts[f"ec_prod_{j}_{k}"] += int((e[:, j] * e[:, k]).sum())
        for k, u in enumerate(levels):
            counts[f"exceed_{k}"] += int(np.sum(mx >= u))
    return counts


def run(prereg: dict, start: int, stop: int) -> dict:
    _check_prereg(prereg)
    if not 0 <= start < stop <= prereg["items"]:
        sys.exit(f"items must satisfy 0 <= start < stop <= {prereg['items']}")
    return run_null(prereg, start, stop) if prereg["study"] == "null_interference" else run_bump(prereg, start, stop)


# --------------------------------------------------------------------------------------------- verdict
def _approx(p_approx: float, k: int, n: int, tau: float, z: float, extra_var: float = 0.0) -> dict:
    p_toy = k / n
    if p_toy <= 0:
        return {"outcome": "undecided", "toy_p": 0.0, "note": "no toy exceedance"}
    s_toy = math.sqrt(p_toy * (1.0 - p_toy) / n)
    rel = p_approx / p_toy - 1.0
    s_rel = math.sqrt(extra_var / p_toy ** 2 + (p_approx * s_toy / p_toy ** 2) ** 2)
    return {"toy_p": p_toy, "approx_p": p_approx, "relative_difference": rel, "sigma_relative": s_rel,
            "tolerance": tau, "z": z, "holds": abs(rel) <= tau + z * s_rel,
            "control_requirement": tau + (z + 3.1) * s_rel}


def verdict_null(prereg: dict, merged: dict) -> dict:
    z = _z(prereg["family_alpha"], prereg["m"])
    rows, ok = [], True
    for cfg in prereg["settings"]:
        name = cfg["name"]
        n = merged[f"{name}_toys"]
        if n != prereg["items"]:
            ok = False
        for k, u in enumerate(cfg["levels"]):
            p_cf = cfg["derived"]["closed_form_p"][k]
            res = _approx(p_cf, merged[f"{name}_exceed_{k}"], n, cfg["tau"][k], z)
            res.update(setting=name, u=u, role="tested")
            ok = ok and res.get("holds") is True
            rows.append(res)
    c = prereg["negative_control"]
    cfg = next(s for s in prereg["settings"] if s["name"] == c["setting"])
    k = cfg["levels"].index(c["u"])
    ctl = _approx(c["chi2_1_p"], merged[f"{c['setting']}_exceed_{k}"], merged[f"{c['setting']}_toys"],
                  cfg["tau"][k], z)
    ctl.update(setting=c["setting"], u=c["u"], role="negative-control")
    ctl_rejected = ctl.get("holds") is False
    ctl_informative = ctl_rejected and abs(ctl["relative_difference"]) >= ctl["control_requirement"]
    failed = {s["name"]: merged[f"{s['name']}_failed"] for s in prereg["settings"]}
    fail_ok = all(v <= prereg["max_failed_fraction"] * prereg["items"] for v in failed.values())
    passed = ok and ctl_rejected and ctl_informative and fail_ok
    return {"study": "null_interference", "z": z, "comparisons": rows, "negative_control": ctl,
            "control_rejected": ctl_rejected, "control_meets_requirement": ctl_informative, "failed_toys": failed,
            "failures_within_limit": fail_ok, "verdict": "PASS" if passed else "FAIL"}


def verdict_bump(prereg: dict, merged: dict) -> dict:
    import numpy as np
    from core.stats import euler_characteristic as ec
    z = _z(prereg["family_alpha"], prereg["m"])
    n = merged["toys"]
    fit = [float(u) for u in prereg["fitting_levels"]]
    kf = len(fit)
    mean = np.array([merged[f"ec_sum_{j}"] / n for j in range(kf)])
    cov = np.zeros((kf, kf))
    for j in range(kf):
        for k in range(j, kf):
            cov[j, k] = cov[k, j] = (merged[f"ec_prod_{j}_{k}"] - n * mean[j] * mean[k]) / (n - 1)
    null = ec.local_null({"kind": "q0"})
    terms = [ec.euler_terms(u, null) for u in fit]
    design = np.array([[t[1], t[2]] for t in terms])
    rho0 = np.array([t[0] for t in terms])
    lin = np.linalg.inv(design) if kf == 2 else np.linalg.solve(
        design.T @ np.linalg.inv(cov / n) @ design, design.T @ np.linalg.inv(cov / n))
    coef_v = lin @ (mean - rho0)
    ccov = lin @ (cov / n) @ lin.T
    coef = {"n1": float(coef_v[0]), "n2": float(coef_v[1]), "covariance": ccov.tolist(), "local_null": null}
    rows, ok = [], n == prereg["items"]
    for k, lv in enumerate(prereg["levels"]):
        p_ec, s_ec = ec.global_p(lv["u"], coef, null)
        res = _approx(p_ec, merged[f"exceed_{k}"], n, lv["tau"], z, s_ec ** 2)
        res.update(label=lv["label"], u=lv["u"], role="tested")
        ok = ok and res.get("holds") is True
        rows.append(res)
    c = prereg["negative_control"]
    k = [lv["label"] for lv in prereg["levels"]].index(c["level"])
    lv = prereg["levels"][k]
    ctl = _approx(lv["local_p"], merged[f"exceed_{k}"], n, lv["tau"], z)
    ctl.update(level=c["level"], u=lv["u"], role="negative-control")
    tf = ctl["toy_p"] / lv["local_p"] if ctl.get("toy_p") else None
    ctl["trials_factor"] = tf
    ctl_rejected = ctl.get("holds") is False
    ctl_valid = tf is not None and tf >= c["min_trials_factor"] and ctl_rejected and \
        abs(ctl["relative_difference"]) >= ctl["control_requirement"]
    fail_ok = merged["nonfinite"] <= prereg["max_failed_fraction"] * n
    passed = ok and ctl_rejected and ctl_valid and fail_ok
    return {"study": "bump_global", "z": z, "n1": coef["n1"], "n2": coef["n2"], "coefficient_covariance": coef["covariance"],
            "comparisons": rows, "negative_control": ctl, "control_rejected": ctl_rejected,
            "control_meets_requirement": ctl_valid, "nonfinite_fields": merged["nonfinite"],
            "failures_within_limit": fail_ok, "verdict": "PASS" if passed else "FAIL"}


def verdict(prereg: dict, merged: dict) -> dict:
    _check_prereg(prereg)
    counts = merged.get("counts", merged)
    return verdict_null(prereg, counts) if prereg["study"] == "null_interference" else verdict_bump(prereg, counts)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("derive")
    d.add_argument("--prereg", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = parser.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.cmd == "derive":
        print(json.dumps(derive(prereg), indent=1))
        return 0
    if args.cmd == "run":
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    res = verdict(prereg, json.loads(Path(args.merged).read_text(encoding="utf-8")))
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
