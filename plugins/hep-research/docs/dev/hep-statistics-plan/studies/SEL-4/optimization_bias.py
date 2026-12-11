"""SEL-4 study optimization_bias: the bias of same-sample cut optimization, measured in toys, and the held-out and
K-fold evaluations of skills/hep-statistics/scripts/cutflow_optimize.py, which have none (task spec Part B section 6.6
SEL-4, acceptance). Development record (source repository only). The configuration is optimization_bias.prereg.json.

Each toy draws a signal MC sample (x ~ N(mu_s, sigma_s), weight S/N_s) and a background MC sample (x ~ Exp(1), weight
B/N_b) from numpy PCG64(toy_seed(seed, i)), forms the candidates x > c_j, and chooses the candidate with the largest
Asimov significance (cutflow_optimize._fom_vector, as the tool does). For the chosen candidate c it records the
relative differences r = estimate / truth(c) - 1 of the signal efficiency, the background yield and Z_A, where the
truth is computed exactly from the generating distributions:
  same_sample  chosen and evaluated on the whole sample (the biased procedure)
  held_out     cutflow_optimize.holdout_core with K = 2 and single_split (folds from cutflow_optimize.fold_ids)
  kfold        holdout_core with K = 5: the mean over the folds of r at each fold's own choice
  fixed_cut    Z_A of fold 0 (x 2) at the candidate with the largest true Z_A, fixed in advance (no choice: the plug-in
               bias of the non-linear Z_A alone, reported for comparison with held_out)

  run --prereg P --start A --stop B --out F   toys A <= i < B; additive sums only
  verdict --prereg P --merged M               the pre-registered tests (see the preregistration)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

import importlib.util  # noqa: E402
from statistics import NormalDist  # noqa: E402

import numpy as np  # noqa: E402

from core.stats.toy_ensemble import toy_seed  # noqa: E402

ESTIMATORS = ("same_sample", "held_out", "kfold", "fixed_cut")
QUANTITIES = ("eff", "b", "z")


def _tool():
    name = "sel4_study_cutflow_optimize"
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            name, ROOT / "skills" / "hep-statistics" / "scripts" / "cutflow_optimize.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
    return sys.modules[name]


def truths(prereg: dict) -> dict:
    m = prereg["model"]
    cuts = np.array(m["cuts"], dtype=float)
    nd = NormalDist(m["signal_mean"], m["signal_sigma"])
    eff = np.array([1.0 - nd.cdf(c) for c in cuts])
    b = m["background_yield"] * np.exp(-cuts)
    s = m["signal_yield"] * eff
    z = _tool()._fom_vector(s, b, None, "asimov-z", 0.0, 5.0)
    return {"eff": eff, "b": b, "z": z, "best": int(np.argmax(z))}


def _rel(est, truth):
    return est / truth - 1.0


def run(prereg: dict, start: int, stop: int) -> dict:
    C = _tool()
    m = prereg["model"]
    cuts = np.array(m["cuts"], dtype=float)
    tr = truths(prereg)
    S, B, ns, nb = m["signal_yield"], m["background_yield"], m["signal_mc_events"], m["background_mc_events"]
    ws, wb = S / ns, B / nb
    keys_s, keys_b = [f"s{i}" for i in range(ns)], [f"b{i}" for i in range(nb)]
    out = {"toys": 0, "z_undefined_held_out": 0, "z_undefined_kfold": 0, "z_undefined_fixed_cut": 0}
    for e in ESTIMATORS:
        for q in QUANTITIES:
            out[f"{e}_{q}_rel_sum"] = 0.0
            out[f"{e}_{q}_rel_sq_sum"] = 0.0
    out.update({f"same_sample_choice_{j}": 0 for j in range(len(cuts))})

    def add(e, q, r):
        out[f"{e}_{q}_rel_sum"] += r
        out[f"{e}_{q}_rel_sq_sum"] += r * r
    for i in range(start, stop):
        rng = np.random.Generator(np.random.PCG64(toy_seed(prereg["seed"], i)))
        xs = rng.normal(m["signal_mean"], m["signal_sigma"], ns)
        xb = rng.exponential(1.0, nb)
        split2, split5 = (int(x) for x in rng.integers(0, 2 ** 31, size=2))
        ps, pb = xs[:, None] > cuts, xb[:, None] > cuts
        sig = {"pass": ps, "w": np.full(ps.shape, ws)}
        bkg = {"pass": pb, "w": np.full(pb.shape, wb)}
        # same sample
        s_hat, b_hat = ps.sum(axis=0) * ws, pb.sum(axis=0) * wb
        z_hat = C._fom_vector(s_hat, b_hat, None, "asimov-z", 0.0, 5.0)
        c = int(np.nanargmax(z_hat))
        out[f"same_sample_choice_{c}"] += 1
        add("same_sample", "eff", _rel(s_hat[c] / S, tr["eff"][c]))
        add("same_sample", "b", _rel(b_hat[c], tr["b"][c]))
        add("same_sample", "z", _rel(z_hat[c], tr["z"][c]))
        # held out (K = 2, fold 0 evaluated)
        f2s, f2b = C.fold_ids(keys_s, 2, split2), C.fold_ids(keys_b, 2, split2)
        h = C.holdout_core([dict(sig, fold=f2s)], [dict(bkg, fold=f2b)], 2, "asimov-z", True, 0.0, 5.0, S)
        f = h["folds"][0]
        add("held_out", "eff", _rel(f["signal_efficiency"], tr["eff"][f["chosen"]]))
        add("held_out", "b", _rel(f["b"], tr["b"][f["chosen"]]))
        if f["fom"] is None:
            out["z_undefined_held_out"] += 1
        else:
            add("held_out", "z", _rel(f["fom"], tr["z"][f["chosen"]]))
        # K-fold (K = 5): mean over folds of r at each fold's choice
        f5s, f5b = C.fold_ids(keys_s, 5, split5), C.fold_ids(keys_b, 5, split5)
        k = C.holdout_core([dict(sig, fold=f5s)], [dict(bkg, fold=f5b)], 5, "asimov-z", False, 0.0, 5.0, S)
        folds = k["folds"]
        add("kfold", "eff", sum(_rel(g["signal_efficiency"], tr["eff"][g["chosen"]]) for g in folds) / len(folds))
        add("kfold", "b", sum(_rel(g["b"], tr["b"][g["chosen"]]) for g in folds) / len(folds))
        if any(g["fom"] is None for g in folds):
            out["z_undefined_kfold"] += 1
        else:
            add("kfold", "z", sum(_rel(g["fom"], tr["z"][g["chosen"]]) for g in folds) / len(folds))
        # fixed cut (the true optimum), fold 0 of the K = 2 split
        j = tr["best"]
        e_s = 2.0 * ws * float(np.sum(ps[:, j] & (f2s == 0)))
        e_b = 2.0 * wb * float(np.sum(pb[:, j] & (f2b == 0)))
        add("fixed_cut", "eff", _rel(e_s / S, tr["eff"][j]))
        add("fixed_cut", "b", _rel(e_b, tr["b"][j]))
        zf = float(C._fom_vector([e_s], [e_b], None, "asimov-z", 0.0, 5.0)[0])
        if math.isfinite(zf):
            add("fixed_cut", "z", _rel(zf, tr["z"][j]))
        else:
            out["z_undefined_fixed_cut"] += 1
        out["toys"] += 1
    return out


def _moments(merged: dict, e: str, q: str, n: int) -> tuple:
    s, ss = merged[f"{e}_{q}_rel_sum"], merged[f"{e}_{q}_rel_sq_sum"]
    avg = s / n
    var = max(ss / n - avg * avg, 0.0) * n / (n - 1)
    return avg, math.sqrt(var / n)


def verdict(prereg: dict, merged: dict) -> dict:
    n_req = prereg["items"]
    if merged.get("toys") != n_req:
        return {"verdict": "incomplete", "reason": f"{merged.get('toys')} toys merged, {n_req} pre-registered"}
    t = prereg["tests"]
    z = NormalDist().inv_cdf(1.0 - t["family_alpha"] / (2 * len(t["agreement"])))
    zb = NormalDist().inv_cdf(1.0 - t["beta"])
    res = {"z": z, "z_beta": zb, "agreement": [], "reported": [], "toys": n_req}
    ok, powered = True, True
    for name in t["agreement"]:
        e, q = name.split(":")
        n = n_req - (merged.get(f"z_undefined_{e}", 0) if q == "z" else 0)
        avg, sig = _moments(merged, e, q, n)
        passed = abs(avg) <= z * sig
        power_ok = (z + zb) * sig <= t["power_tolerance"]
        ok &= passed
        powered &= power_ok
        res["agreement"].append({"test": name, "mean_relative_difference": avg, "sigma_comb": sig,
                                 "bound": z * sig, "pass": passed, "power_condition": power_ok, "toys": n})
    for name in t["reported"]:
        e, q = name.split(":")
        n = n_req - (merged.get(f"z_undefined_{e}", 0) if q == "z" else 0)
        avg, sig = _moments(merged, e, q, n)
        res["reported"].append({"quantity": name, "mean_relative_difference": avg, "sigma": sig,
                                "differs_from_zero_at_z": abs(avg) > z * sig, "toys": n})
    res["same_sample_choices"] = [merged.get(f"same_sample_choice_{j}", 0) for j in range(len(prereg["model"]["cuts"]))]
    res["z_undefined"] = {e: merged.get(f"z_undefined_{e}", 0) for e in ("held_out", "kfold", "fixed_cut")}
    res["verdict"] = ("pass" if ok and powered else "fail" if not ok else "inconclusive")
    if not powered:
        res["reason"] = "the power condition (z + z_beta) sigma_comb <= tolerance does not hold for every test"
    return res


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
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
