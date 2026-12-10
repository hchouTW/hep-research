"""UNC-5 study fisher_toys: the Fisher forecast of fisher_forecast.py against the toy spread of the maximum-likelihood
estimates for nonlinear models (task spec Part B section 6.5 UNC-5, correctness condition). Development record
(source repository only).

Every item is one toy index i. For each setting c of the preregistration (binned-poisson model-spec/1 cards, nonlinear
through the Poisson likelihood and the constraint terms) the toy is generated and fitted with the tool's own code
(fisher_forecast.run_toys: the model's generator at theta0, conditional-fluctuated-aux on the Asimov data, generator
stream model.rng seeded toy_ensemble.toy_seed(seed_c, i); damped Newton fits in error units u = x / sigma started at
theta0, or one error inside a bound theta0 is on or near, refitted in parameter units if that stalls; a valid boundary
minimum accepted by KKT in error units). The counts are additive: per setting the toys and failed fits, per free parameter the number of
converged estimates and the sums of (estimate - theta0)^k, k = 1..4.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk);
                                              prints ru_maxrss (self, children) to stderr for the job log
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import os
import resource
import sys
from pathlib import Path

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats import fisher as FI  # noqa: E402

_spec = importlib.util.spec_from_file_location("unc5_fisher_forecast",
                                               PLUGIN / "skills" / "hep-statistics" / "scripts" / "fisher_forecast.py")
forecast_tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(forecast_tool)


def problem(setting: dict):
    prob, _ = forecast_tool.build({"form": "model-spec", "model": setting["model"]})
    return prob


def run(prereg: dict, start: int, stop: int) -> dict:
    out = {}
    for setting in prereg["settings"]:
        name = setting["name"]
        prob = problem(setting)
        est, fails, kind, _, _ = forecast_tool.run_toys(prob, stop - start, setting["seed"], [None] * len(prob.names),
                                                        start=start)
        if kind != prereg["ensemble_kind"]:
            raise SystemExit(f"{name}: generated as {kind}, preregistered {prereg['ensemble_kind']}")
        out[f"{name}_toys"] = stop - start
        out[f"{name}_failed"] = fails
        for a, par in enumerate(prob.names):
            sums = FI.moment_sums([x[a] - float(prob.theta0[a]) for x in est])
            for key, value in sums.items():
                out[f"{name}_{par}_{key}"] = value
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """R1 approximation rule per tested parameter (|sigma_F / sigma_toys - 1| <= tau + z sigma_comb, power check);
    every negative control (conditional error) must be rejected and meet |delta_nc| >= tau + (z + 3.1) sigma_comb."""
    tau, m, alpha = prereg["tau_approx"], prereg["m"], prereg["family_alpha"]
    z = FI.z_bonferroni(alpha, m)
    rows, ok, inconclusive, notes = [], True, False, []
    for setting in prereg["settings"]:
        name = setting["name"]
        prob = problem(setting)
        fc = forecast_tool.forecast({"form": "model-spec", "model": setting["model"]})
        n = merged.get(f"{name}_toys", 0)
        failed = merged.get(f"{name}_failed", 0)
        if n != prereg["toys_per_setting"]:
            inconclusive = True
            notes.append(f"{name}: {n} toys, preregistered {prereg['toys_per_setting']}")
        if failed > prereg["max_failed_fraction"] * max(n, 1):
            inconclusive = True
            notes.append(f"{name}: {failed} failed fits of {n}")
        for par in prob.names:
            sums = {k: merged.get(f"{name}_{par}_{k}", 0) for k in ("n", "s1", "s2", "s3", "s4")}
            try:
                spread = FI.spread_from_sums(sums)
            except FI.FisherError as exc:
                inconclusive = True
                notes.append(f"{name} {par}: {exc}")
                continue
            for role, value in (("tested", fc["marginal_errors"][par]),
                                ("negative-control", fc["conditional_errors"][par])):
                if role == "negative-control" and par not in setting["controls"]:
                    continue
                rule = FI.approximation_rule(value, spread, tau, alpha=alpha, m=m)
                row = {"setting": name, "parameter": par, "role": role, "forecast": value, "toy_sd": spread["sd"],
                       "converged_estimates": spread["n"], "kurtosis": spread["kurtosis"], **rule}
                if role == "tested":
                    row["pass"] = rule["verdict"] == "holds"
                    if rule["verdict"] == "undecided":
                        inconclusive = True
                        notes.append(f"{name} {par}: underpowered ((z + z_beta) sigma_comb > tau)")
                else:
                    row["pass"] = rule["verdict"] == "fails"
                    row["control_requirement"] = tau + (z + 3.1) * rule["sigma_comb"]
                    row["design_valid"] = abs(rule["delta"]) >= row["control_requirement"]
                    if not row["design_valid"]:
                        inconclusive = True
                        notes.append(f"{name} {par}: control error below tau + (z + 3.1) sigma_comb")
                ok &= row["pass"]
                rows.append(row)
    return {"study": prereg["study"], "m": m, "z": z, "tau_approx": tau, "rows": rows, "notes": notes,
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
        Path(args.out).write_text(json.dumps(run(prereg, args.start, args.stop), indent=1) + "\n", encoding="utf-8")
        # memory self-measure for the job log (stderr, never the counts): ru_maxrss in KiB on Linux
        print(f"ru_maxrss_kib self {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} "
              f"children {resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss}", file=sys.stderr)
        return 0
    merged = json.loads(Path(args.merged).read_text(encoding="utf-8"))
    merged = merged.get("results") or merged.get("merged") or merged  # batch_campaign merge nests the counts
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
