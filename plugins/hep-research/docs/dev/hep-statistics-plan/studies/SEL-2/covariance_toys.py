"""SEL-2 study covariance_toys: the covariance of the cumulative cutflow efficiencies of cutflow_stats.py efficiency
against the empirical covariance in toys (task spec Part B section 6.6 SEL-2, acceptance). Development record (source
repository only).

Settings (preregistration): unit-weight chains with a fixed top count (the multinomial formula is exact: R1 agreement
rule) and weighted chains with a Poisson number of events, log-normal weights (signed or not) and, in one setting, a
per-event scale factor from one step on (the delta-method formula: R1 approximation rule with a negative control, the
covariance with n_k and n_0 treated as independent). Every item is one toy index i; toy i of setting s draws from
numpy default_rng(toy_ensemble.toy_seed(seed_s, i)). The counts are additive: per setting the toys and failed toys
(total weight of the top step <= 0), and per group g = i mod groups the toy count and the sums of x_k and x_j x_k,
x_k = E_k - E_k^0 (E_k^0 the population ratio), so the verdict can bootstrap the groups.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk);
                                              prints ru_maxrss (KiB) to stderr for the job log
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
The formula values come from cutflow_stats.efficiency_table on a cutflow/1 document holding the population inputs
(expected sumw, sumw2 and weight products). All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import os
import resource
import sys
from pathlib import Path

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

import numpy as np  # noqa: E402

from contracts import cutflow as CF  # noqa: E402
from core.stats import toy_ensemble  # noqa: E402

_spec = importlib.util.spec_from_file_location("sel2_cutflow_stats",
                                               PLUGIN / "skills" / "hep-statistics" / "scripts" / "cutflow_stats.py")
cutflow_stats = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cutflow_stats)
STEPS = ("all", "c1", "c2", "c3")


def population(setting: dict) -> dict:
    """Expected W_a, C_ab (a <= b) and E_k of a setting, in closed form."""
    p = setting["pass_probabilities"]
    big_p = [1.0]
    for x in p:
        big_p.append(big_p[-1] * x)
    if setting["weights"] == "unit":
        n0 = setting["top_count"]
        w = [n0 * big_p[a] for a in range(4)]
        c = [[n0 * big_p[max(a, b)] for b in range(4)] for a in range(4)]
    else:
        lam, q, sl = setting["poisson_mean"], setting["negative_fraction"], setting["lognormal_sigma"]
        ew, ew2 = (1 - 2 * q) * math.exp(sl * sl / 2), math.exp(2 * sl * sl)
        ch = setting.get("change_step")
        fa, fb = setting.get("scale_factor_range", [1.0, 1.0])
        f1, f2 = (fa + fb) / 2, (fa * fa + fa * fb + fb * fb) / 3
        w = [lam * big_p[a] * ew * (f1 if ch is not None and a >= ch else 1.0) for a in range(4)]

        def g(a, b):
            if ch is None or b < ch:
                return 1.0
            return f1 if a < ch else f2
        c = [[lam * big_p[max(a, b)] * ew2 * g(min(a, b), max(a, b)) for b in range(4)] for a in range(4)]
    return {"W": w, "C": c, "E": [w[k] / w[0] for k in range(4)], "P": big_p}


def population_document(setting: dict) -> dict:
    """A cutflow/1 document with the population inputs (n rounded; it enters no covariance)."""
    pop = population(setting)
    ch = setting.get("change_step")
    steps = [{"name": STEPS[0], "kind": "initial", "parent": None, "definition": "all events"}]
    steps += [{"name": STEPS[k], "kind": "selection", "parent": STEPS[k - 1], "definition": f"cut {k}"} for k in (1, 2, 3)]
    yields = {}
    for a in range(4):
        n = setting["top_count"] * pop["P"][a] if setting["weights"] == "unit" else setting["poisson_mean"] * pop["P"][a]
        e = {"n": int(round(n))}
        if setting["weights"] != "unit":
            e["sumw"] = pop["W"][a]
            e["sumw2"] = pop["C"][a][a]
            if ch is not None and a == ch:
                e["weight_change"] = {"kind": "scale-factor", "description": "per-event scale factor"}
        yields[STEPS[a]] = e
    sample = {"name": "toys", "kind": "mc", "status_label": "synthetic", "weights": setting["weights"],
              "generator": "synthetic", "normalization": {"applied": False}, "yields": yields}
    if ch is not None:
        sample["weight_products"] = [{"ancestor": STEPS[a], "descendant": STEPS[b], "value": pop["C"][a][b]}
                                     for b in range(ch, 4) for a in range(0, ch)]
    return {"schema": "cutflow/1", "cutflow_id": f"sel2_{setting['name']}", "required_extensions": [],
            "steps": steps, "samples": [sample]}


def formula(setting: dict) -> list:
    """The tool's covariance matrix of (E_1, E_2, E_3) at the population inputs."""
    report, view = CF.read_cutflow(population_document(setting))
    if report["status"] != "ok":
        raise SystemExit(f"{setting['name']}: population document {report['status']}: {report['findings']}")
    m = cutflow_stats.SampleModel(view, view.samples[0], None)
    table = cutflow_stats.efficiency_table(m)
    cov = table["cumulative_covariance"]
    if cov["steps"] != list(STEPS[1:]) or any(v is None for row in cov["matrix"] for v in row):
        raise SystemExit(f"{setting['name']}: incomplete formula covariance {cov}")
    return cov["matrix"]


def control(setting: dict, k: int) -> float:
    """Var(E_k) with W_k and W_0 treated as independent Poisson sums: (C_kk + E_k^2 C_00) / W_0^2."""
    pop = population(setting)
    return (pop["C"][k][k] + pop["E"][k] ** 2 * pop["C"][0][0]) / pop["W"][0] ** 2


def toy(setting: dict, rng) -> list | None:
    """(W_0, W_1, W_2, W_3) of one toy, None when W_0 <= 0."""
    p = setting["pass_probabilities"]
    if setting["weights"] == "unit":
        n = [setting["top_count"]]
        for x in p:
            n.append(int(rng.binomial(n[-1], x)))
        w = [float(v) for v in n]
    else:
        count = int(rng.poisson(setting["poisson_mean"]))
        lw = rng.lognormal(0.0, setting["lognormal_sigma"], count)
        sign = np.where(rng.random(count) < setting["negative_fraction"], -1.0, 1.0)
        base = sign * lw
        keep = np.ones(count, dtype=bool)
        ch = setting.get("change_step")
        if ch is not None:
            fa, fb = setting["scale_factor_range"]
            sf = rng.uniform(fa, fb, count)
        w = [float(base.sum())]
        for k, x in enumerate(p, start=1):
            keep = keep & (rng.random(count) < x)
            wk = base * sf if ch is not None and k >= ch else base
            w.append(float(wk[keep].sum()))
    return None if w[0] <= 0 else w


def run(prereg: dict, start: int, stop: int) -> dict:
    groups = prereg["groups"]
    out = {}
    for setting in prereg["settings"]:
        name = setting["name"]
        e0 = population(setting)["E"]
        out[f"{name}_toys"] = 0
        out[f"{name}_failed"] = 0
        for g in range(groups):
            out[f"{name}_g{g:03d}_n"] = 0
            for a in (1, 2, 3):
                out[f"{name}_g{g:03d}_s{a}"] = 0.0
                for b in range(a, 4):
                    out[f"{name}_g{g:03d}_s{a}{b}"] = 0.0
        for i in range(start, stop):
            rng = np.random.default_rng(toy_ensemble.toy_seed(setting["seed"], i))
            out[f"{name}_toys"] += 1
            w = toy(setting, rng)
            if w is None:
                out[f"{name}_failed"] += 1
                continue
            x = [None] + [w[k] / w[0] - e0[k] for k in (1, 2, 3)]
            g = i % groups
            out[f"{name}_g{g:03d}_n"] += 1
            for a in (1, 2, 3):
                out[f"{name}_g{g:03d}_s{a}"] += x[a]
                for b in range(a, 4):
                    out[f"{name}_g{g:03d}_s{a}{b}"] += x[a] * x[b]
    return out


def _cov(n, s, ss):
    """Sample covariance matrix (n - 1) from pooled sums (arrays: n scalar, s[3], ss[3][3])."""
    mu = s / n
    return (ss - n * np.outer(mu, mu)) / (n - 1)


def _pooled(merged: dict, name: str, groups: int):
    n = np.array([merged.get(f"{name}_g{g:03d}_n", 0) for g in range(groups)], dtype=float)
    s = np.array([[merged.get(f"{name}_g{g:03d}_s{a}", 0.0) for a in (1, 2, 3)] for g in range(groups)])
    ss = np.zeros((groups, 3, 3))
    for a in (1, 2, 3):
        for b in range(a, 4):
            v = np.array([merged.get(f"{name}_g{g:03d}_s{a}{b}", 0.0) for g in range(groups)])
            ss[:, a - 1, b - 1] = v
            ss[:, b - 1, a - 1] = v
    return n, s, ss


def verdict(prereg: dict, merged: dict) -> dict:
    """Per setting and entry (j <= k) delta = (V - T)/T, V the tool's formula, T the toy covariance; sigma_comb from a
    bootstrap of the groups. Unit weights: R1 agreement rule (|delta| <= z sigma_comb, power (z + z_beta) sigma_comb <=
    power_tolerance). Weights: R1 approximation rule (|delta| <= tau + z sigma_comb, power (z + z_beta) sigma_comb <=
    tau); every control must be rejected and meet |delta_nc| >= tau + (z + 3.1) sigma_comb."""
    from statistics import NormalDist
    alpha, beta, m = prereg["family_alpha"], prereg["beta"], prereg["m"]
    z = NormalDist().inv_cdf(1 - alpha / (2 * m))
    zb = NormalDist().inv_cdf(1 - beta)
    groups, n_boot = prereg["groups"], prereg["bootstrap_resamples"]
    rng = np.random.default_rng(prereg["verdict_bootstrap_seed"])
    picks = rng.integers(0, groups, size=(n_boot, groups))
    rows, ok, inconclusive, notes = [], True, False, []
    for setting in prereg["settings"]:
        name = setting["name"]
        toys, failed = merged.get(f"{name}_toys", 0), merged.get(f"{name}_failed", 0)
        if toys != prereg["toys_per_setting"]:
            inconclusive = True
            notes.append(f"{name}: {toys} toys, preregistered {prereg['toys_per_setting']}")
        if failed > prereg["max_failed_fraction"] * max(toys, 1):
            inconclusive = True
            notes.append(f"{name}: {failed} failed toys of {toys}")
        n, s, ss = _pooled(merged, name, groups)
        cov_t = _cov(n.sum(), s.sum(axis=0), ss.sum(axis=0))
        boot = np.array([_cov(n[k].sum(), s[k].sum(axis=0), ss[k].sum(axis=0)) for k in picks])
        approx = setting["weights"] != "unit"
        tol = prereg["tau_approx"] if approx else prereg["power_tolerance"]
        fv = np.array(formula(setting))
        for j in range(3):
            for k in range(j, 3):
                t, v = cov_t[j, k], fv[j, k]
                delta = (v - t) / t
                sig = float(np.std((v - boot[:, j, k]) / boot[:, j, k], ddof=1))
                bound = (tol if approx else 0.0) + z * sig
                row = {"setting": name, "entry": f"E{j + 1},E{k + 1}", "role": "tested",
                       "rule": "approximation" if approx else "agreement", "formula": float(v), "toy": float(t),
                       "delta": float(delta), "sigma_comb": sig, "bound": bound,
                       "power": (z + zb) * sig, "power_tolerance": tol, "pass": abs(delta) <= bound}
                if (z + zb) * sig > tol:
                    inconclusive = True
                    notes.append(f"{name} {row['entry']}: underpowered ((z + z_beta) sigma_comb > {tol})")
                ok &= row["pass"]
                rows.append(row)
        for k in setting.get("controls", []):
            t = cov_t[k - 1, k - 1]
            v = control(setting, k)
            delta = (v - t) / t
            sig = float(np.std((v - boot[:, k - 1, k - 1]) / boot[:, k - 1, k - 1], ddof=1))
            tau = prereg["tau_approx"]
            row = {"setting": name, "entry": f"Var(E{k})", "role": "negative-control", "formula": v, "toy": float(t),
                   "delta": float(delta), "sigma_comb": sig, "bound": tau + z * sig,
                   "control_requirement": tau + (z + 3.1) * sig}
            row["pass"] = abs(delta) > row["bound"]
            row["design_valid"] = abs(delta) >= row["control_requirement"]
            if not row["design_valid"]:
                inconclusive = True
                notes.append(f"{name} Var(E{k}): control error below tau + (z + 3.1) sigma_comb")
            ok &= row["pass"]
            rows.append(row)
    return {"study": prereg["study"], "m": m, "z": z, "tau_approx": prereg["tau_approx"],
            "power_tolerance": prereg["power_tolerance"], "rows": rows, "notes": notes,
            "verdict": "fail" if not ok else ("inconclusive" if inconclusive else "pass")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        if not 0 <= args.start < args.stop <= prereg["items"]:
            print(f"range [{args.start}, {args.stop}) outside the {prereg['items']} items", file=sys.stderr)
            return 2
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        print(f"ru_maxrss_kib self {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}", file=sys.stderr)
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
