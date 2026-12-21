"""FUP4-BENCH study c90_closure_fob: the frozen T2-4 closure of `modulation_series_fit.py c90-fit` (joint stage-1
form) rerun after the first-order bias correction of the reported Delta t (sci-fix C90-FIT-DT-FIRST-ORDER-BIAS), with
a new seed base. Development record (source repository only). The configuration and the verdict rule are in
c90_closure_fob.prereg.json; the procedure, truth, start, toy count and rule are those of criterion T2-4 and of the T2
study c90_closure (studies/T2), unchanged; this script is studies/T2/c90_closure.py with two additive sums of the
maximum-likelihood Delta t (supplementary, not in the verdict).

  run --prereg P --start A --stop B --out F   toys A <= i < B; additive sums only (batch_campaign merge sums keys)
  verdict --prereg P --merged M [--pilot C]   the preregistered T2-4 verdict from the merged sums
All inputs SYNTHETIC (the truth below on the grid and errors of the public AMS-02 positron-to-electron ratio table).
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "VECLIB_MAXIMUM_THREADS"):
    os.environ[_v] = "1"

import argparse  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))


def config(prereg: dict, start: int, n: int) -> dict:
    """The c90-closure configuration of toys [start, start + n): T2-4's, with the study seed."""
    d = prereg["design"]
    return {"status": "synthetic", "measurement": str(PLUGIN / d["record"]), "truth": dict(d["truth"]),
            "start": dict(d["start"]), "n": n, "first": start, "seed": prereg["seed"]}


def run(prereg: dict, start: int, stop: int) -> dict:
    """Additive sums of the toys [start, stop): counts, sums of the Delta t estimates and their squares, and per
    per-bin free parameter the sums of its pull and squared pull (keys pull_sum.<name>, pull_sq.<name>)."""
    import modulation_series_fit as tool
    doc = tool.run_c90_closure(config(prereg, start, stop - start), PLUGIN)
    out = {"toys": 0, "converged": 0, "failed": 0, "dt_sum": 0.0, "dt_sq": 0.0, "dt_pull_sum": 0.0, "dt_pull_sq": 0.0,
           "dt_mle_sum": 0.0, "dt_mle_sq": 0.0}
    names = doc["pull_names"]
    for k in names:
        out[f"pull_sum.{k}"] = 0.0
        out[f"pull_sq.{k}"] = 0.0
    for t in doc["toys"]:
        out["toys"] += 1
        if not t["converged"]:
            out["failed"] += 1
            continue
        out["converged"] += 1
        dt = t["transition_days"]
        out["dt_sum"] += dt
        out["dt_sq"] += dt * dt
        dm = t["transition_days_mle"]          # supplementary: the uncorrected estimate (KeyError if absent)
        out["dt_mle_sum"] += dm
        out["dt_mle_sq"] += dm * dm
        z = (dt - prereg["design"]["truth"]["transition_days"]) / t["transition_days_sigma"]
        out["dt_pull_sum"] += z
        out["dt_pull_sq"] += z * z
        for k, p in zip(names, t["pulls"]):
            out[f"pull_sum.{k}"] += p
            out[f"pull_sq.{k}"] += p * p
    return out


def verdict(prereg: dict, merged: dict, pilot: dict | None) -> dict:
    """T2-4 by its committed rule (prereg verdict_rule): n_converged >= 500; |bias| <= 0.1 with bias =
    mean(Delta t_hat - 830) / sd(Delta t_hat); sqrt(n) m_k of the 78 per-bin mean pulls against N(0, 1) by KS, p > 0.01.
    Failed toys: not judged above the 99.9% Poisson quantile of N (f + 1) / (n_pilot + 2), f the pilot chunk's
    failures. Pull widths are supplementary, as in T2-4."""
    from scipy import stats
    n_all, n = merged["toys"], merged["converged"]
    out = {"study": prereg["study"], "n_toys": n_all, "n_converged": n, "failures": merged["failed"]}
    if pilot is not None:
        f = pilot["failed"]
        mu = n_all * (f + 1) / (pilot["toys"] + 2)
        thr = int(stats.poisson.ppf(0.999, mu))
        out["failed_toy_rule"] = {"pilot_failures": f, "pilot_toys": pilot["toys"], "mu": mu, "threshold": thr,
                                  "judged": merged["failed"] <= thr}
        if merged["failed"] > thr:
            out["verdict"] = "not judged (failed-toy rule): escalate, never refit"
            return out
    if n < 2:
        out["verdict"] = "fail (fewer than 2 converged toys)"
        return out
    truth = prereg["design"]["truth"]["transition_days"]
    mean = merged["dt_sum"] / n
    sd = math.sqrt(max(merged["dt_sq"] - n * mean * mean, 0.0) / (n - 1))
    bias = (mean - truth) / sd
    names = sorted(k[len("pull_sum."):] for k in merged if k.startswith("pull_sum."))
    m = [merged[f"pull_sum.{k}"] / n for k in names]
    widths = [math.sqrt(max(merged[f"pull_sq.{k}"] - n * mk * mk, 0.0) / (n - 1)) for k, mk in zip(names, m)]
    ks_p = float(stats.kstest([math.sqrt(n) * x for x in m], "norm").pvalue)
    dz = merged["dt_pull_sum"] / n
    rules = {"n_converged_ge_500": n >= 500, "bias": abs(bias) <= 0.1, "ks": ks_p > 0.01}
    mle = merged["dt_mle_sum"] / n
    mle_sd = math.sqrt(max(merged["dt_mle_sq"] - n * mle * mle, 0.0) / (n - 1))
    out.update({"transition_days": {"truth": truth, "mean": mean, "sd": sd, "bias_sigma": bias,
                                    "pull_mean": dz,
                                    "pull_width": math.sqrt(max(merged["dt_pull_sq"] - n * dz * dz, 0.0) / (n - 1))},
                "per_bin_pulls": {"n_parameters": len(names), "ks_p": ks_p,
                                  "max_abs_sqrt_n_mean": max(abs(math.sqrt(n) * x) for x in m),
                                  "pull_width_range": [min(widths), max(widths)], "pull_widths": "supplementary"},
                "supplementary_mle": {"mean": mle, "sd": mle_sd, "bias_sigma": (mle - truth) / mle_sd,
                                      "note": "the maximum-likelihood Delta t (the output before the fix); not in the verdict"},
                "rules": rules, "verdict": "pass" if all(rules.values()) else "fail"})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    v.add_argument("--pilot", help="the pilot chunk's result (failed-toy rule)")
    args = ap.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    if args.command == "run":
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the sums
    pilot = json.loads(Path(args.pilot).read_text(encoding="utf-8")) if args.pilot else None
    print(json.dumps(verdict(prereg, merged, pilot), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
