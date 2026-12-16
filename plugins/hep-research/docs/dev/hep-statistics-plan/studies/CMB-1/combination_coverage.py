"""CMB-1 study combination_coverage: coverage, bias and pulls of the likelihood-level combination of
skills/hep-statistics/scripts/combine_likelihoods.py (task spec Part B sections 6.7 CMB-1 and 7.1 part 2).
Development record (source repository only).

Configurations and rules are in combination_coverage.prereg.json: two Gaussian inputs with a fully shared systematic
(G-rho1) and two Poisson counting experiments published as tables in (POI, normalization nuisance) with rho = 1
(P-rho1) and rho = 0.5 (P-rho05) are tested (coverage >= 0.6827 - 0.03, 3 separate tests); the curve sum of two
inputs with a fully shared systematic declared independent (G-curve-sum) is recorded as the negative control.
Each toy draws from numpy.random.default_rng(toy_ensemble.toy_seed(seed + k, j)) (configuration k, toy j).

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts and sums only
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (the merge file
                                              of batch_campaign.py, or its "merged" counts alone; login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

import importlib.util  # noqa: E402

from core.stats import applicability  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "combine_likelihoods_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "combine_likelihoods.py")
cl = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl)

ASSUME = {"justification": "synthetic study: the generation shares the nuisance as declared", "scope": "CMB-1 study"}
INDEPENDENT = {"justification": "negative control: the sharing is hidden on purpose", "scope": "CMB-1 study"}
FIELDS = ("toys", "covered", "failed", "bias_sum", "bias_sq_sum", "pull_sum", "pull_sq_sum")


def configurations(prereg: dict) -> list:
    return prereg["tested"] + prereg["recorded"]


def _ds(i: str) -> dict:
    return {"id": i, "observable": {"quantity": "synthetic-poi"}, "auxiliary": [], "uncertainties": []}


def toy_document(conf: dict, rng) -> dict:
    import numpy as np
    mu = conf["mu_true"]
    if conf["kind"] in ("gaussian", "gaussian-curve-sum"):
        th = rng.normal()
        eps = rng.normal(size=2)
        x = [mu + conf["shift"][k] * th + conf["sigma"][k] * eps[k] for k in range(2)]
        if conf["kind"] == "gaussian":
            lik = {f"g:{k}": {"kind": "gaussian", "value": x[k], "sigma": conf["sigma"][k],
                              "shifts": {"norm": conf["shift"][k]}} for k in range(2)}
            cors = [{"between": ["g:0", "g:1"], "source": "norm", "assumption": ASSUME}]
            nuis = {"norm": {"rho": conf["rho"]}}
        else:
            lik = {f"g:{k}": {"kind": "gaussian", "value": x[k],
                              "sigma": math.hypot(conf["sigma"][k], conf["shift"][k])} for k in range(2)}
            cors = [{"between": ["g:0", "g:1"], "independent": True, "assumption": INDEPENDENT}]
            nuis = {}
        return {"poi": {"name": "mu", "low": mu - 12.0, "high": mu + 12.0}, "datasets": [_ds("g:0"), _ds("g:1")],
                "correlations": cors, "likelihoods": lik, "nuisances": nuis}
    rho = conf["rho"]
    th = rng.normal()
    eta = rng.normal(size=2)
    mus, nus = np.linspace(-0.6, 3.6, 169), np.linspace(-5.0, 5.0, 41)
    lik = {}
    for k in range(2):
        nu = math.sqrt(rho) * th + math.sqrt(1.0 - rho) * eta[k]
        s, b, d = conf["s"][k], conf["b"][k], conf["delta"][k]
        n = int(rng.poisson((mu * s + b) * (1.0 + d * nu)))
        lam = (mus[:, None] * s + b) * (1.0 + d * nus[None, :])
        lik[f"p:{k}"] = {"kind": "table", "poi": mus.tolist(), "nuisance": "norm", "nuisance_values": nus.tolist(),
                         "nll": (lam - n * np.log(lam)).tolist(), "constraint_removed": True}
    return {"poi": {"name": "mu", "low": -0.5, "high": 3.5}, "datasets": [_ds("p:0"), _ds("p:1")],
            "correlations": [{"between": ["p:0", "p:1"], "source": "norm", "assumption": ASSUME}],
            "likelihoods": lik, "nuisances": {"norm": {"rho": rho}}}


def run_items(prereg: dict, items) -> dict:
    import numpy as np
    confs, per = configurations(prereg), prereg["toys_per_configuration"]
    out = {f"{c['name']}_{f}": (0.0 if f.endswith("_sum") else 0) for c in confs for f in FIELDS}
    options = applicability.read_options(None)
    for i in items:
        k, j = divmod(i, per)
        conf = confs[k]
        rng = np.random.default_rng(toy_seed(prereg["seed"] + k, j))
        res = cl.run("combine", toy_document(conf, rng), options)
        key = conf["name"]
        out[f"{key}_toys"] += 1
        if res["status"] != "ok":
            out[f"{key}_failed"] += 1
            continue
        lo, hi = res["interval"]
        mu, val = conf["mu_true"], res["value"]
        out[f"{key}_covered"] += int(lo <= mu <= hi)
        bias = val - mu
        half = res["plus"] if val < mu else res["minus"]
        pull = bias / half
        out[f"{key}_bias_sum"] += bias
        out[f"{key}_bias_sq_sum"] += bias * bias
        out[f"{key}_pull_sum"] += pull
        out[f"{key}_pull_sq_sum"] += pull * pull
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    per, cl_, delta = prereg["toys_per_configuration"], prereg["cl"], prereg["delta"]
    tested = {c["name"] for c in prereg["tested"]}
    rows, ok, inconclusive = [], True, False
    for conf in configurations(prereg):
        key = conf["name"]
        n, failed = merged[f"{key}_toys"], merged[f"{key}_failed"]
        used = n - failed
        c_hat = merged[f"{key}_covered"] / n if n else float("nan")
        row = {"configuration": key, "role": "tested" if key in tested else "recorded", "toys": n, "failed": failed,
               "coverage": c_hat, "binomial_error": math.sqrt(c_hat * (1 - c_hat) / n) if n else float("nan")}
        if used:
            mb = merged[f"{key}_bias_sum"] / used
            mp = merged[f"{key}_pull_sum"] / used
            row.update(average_bias=mb, bias_rms=math.sqrt(max(merged[f"{key}_bias_sq_sum"] / used, 0.0)),
                       average_pull=mp, pull_width=math.sqrt(max(merged[f"{key}_pull_sq_sum"] / used - mp * mp, 0.0)))
        if n != per:
            inconclusive = True
        if key in tested:
            row["threshold"] = cl_ - delta
            row["pass"] = c_hat >= cl_ - delta
            ok &= row["pass"]
            if failed / max(n, 1) > prereg["max_failed_fraction"]:
                inconclusive = True
        rows.append(row)
    return {"study": prereg["study"], "rows": rows,
            "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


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
        counts = run_items(prereg, range(args.start, args.stop))
        Path(args.out).write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
