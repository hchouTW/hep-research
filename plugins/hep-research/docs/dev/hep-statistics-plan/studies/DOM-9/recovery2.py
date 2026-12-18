"""DOM-9 study recovery2: the follow-up of DOM-9-recovery (user decision A4 #5, 2026-12-17). Unbiased recovery, pull
widths and coverage of the four operations of amplitude_and_angular.py, and the size of the MC-integration term of
the amplitude fit (task spec Part B section 6.8 DOM-9 acceptance; coverage part of the section 7.1 test set).
Development record (source repository only).

The toys are those of recovery.py, unchanged: this script loads recovery.py from the same folder and calls its
run() (and through it one_toy()), so the generators, fits and counted fields are identical. Every item is one toy
index j and runs all six configurations: toy j of configuration c (preregistration order) is drawn with
numpy.random.default_rng(toy_ensemble.toy_seed(seed + c, j)). Only the preregistration (seed, items) and the
verdict differ.

Verdict (preregistration keys; differs from recovery.py only in the coverage rule and the sizing check):
  per configuration and parameter: failed fraction <= max_failed_fraction; bias |mean z| <= z_b SE and pull width
  |sd(z) - 1| <= z_b SE_w with z_b = z_(1 - alpha / (2 m_bw)), m_bw = 2 m; coverage: the point test
  covered / runs >= coverage_level - coverage_delta (failed runs in the denominator, not covering; 2026-12-14 ruling
  (a)). Precision and power, judged at the design values (never at an observed coverage): the toy count meets
  N >= z^2_(1 - alpha / m) C (1 - C) / delta^2 and sqrt(C (1 - C) / N) <= binomial_error_max at the nominal C, and the
  power conditions (z_b + z_(1-beta)) SE <= bias_tolerance, (z_b + z_(1-beta)) SE_w <= width_tolerance hold. MC
  effect as in recovery.py. A failed test gives fail; otherwise a precision or power shortfall gives inconclusive;
  otherwise pass. The binomial error at the observed coverage is reported for information only.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (recovery.py run)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
  sizing --prereg P                           the sizing at the nominal C (no toys)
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
_spec = importlib.util.spec_from_file_location("dom9_recovery", Path(__file__).resolve().with_name("recovery.py"))
rec = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rec)

EXTRA_KEYS = ("decision_rule", "follows")


def check_prereg(prereg: dict) -> None:
    rec.check_prereg(prereg)
    missing = [k for k in EXTRA_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"the preregistration lacks {missing}")


def sizing(prereg: dict) -> dict:
    """The toy-count requirements at the nominal coverage C (never at an observed one)."""
    m = sum(len(c["parameters"]) for c in prereg["configurations"])
    C, delta, a = prereg["coverage_level"], prereg["coverage_delta"], prereg["family_alpha"]
    z = NormalDist().inv_cdf(1 - a / m)
    n = prereg["items"]
    zb = NormalDist().inv_cdf(1 - a / (2 * 2 * m))
    zpow = NormalDist().inv_cdf(1 - prereg["beta"])
    out = {"m": m, "z_coverage": z, "n_min_coverage": z * z * C * (1 - C) / delta ** 2,
           "n_min_binomial": C * (1 - C) / prereg["binomial_error_max"] ** 2, "items": n,
           "binomial_error_at_nominal": math.sqrt(C * (1 - C) / n),
           "binomial_error_bound_any_p": math.sqrt(0.25 / n),
           "bias_power_design": (zb + zpow) / math.sqrt(n), "width_power_design": (zb + zpow) / math.sqrt(2 * (n - 1))}
    out["ok"] = (n >= out["n_min_coverage"] and out["binomial_error_at_nominal"] <= prereg["binomial_error_max"])
    return out


def verdict(prereg, merged) -> dict:
    counts = merged["counts"]
    pairs = [(c, k) for c in prereg["configurations"] for k in c["parameters"]]
    m = len(pairs)
    a, beta = prereg["family_alpha"], prereg["beta"]
    zb = NormalDist().inv_cdf(1 - a / (2 * 2 * m))
    zpow = NormalDist().inv_cdf(1 - beta)
    level, delta = prereg["coverage_level"], prereg["coverage_delta"]
    size = sizing(prereg)
    tests, failed_any, short_any = [], False, not size["ok"]
    for cfg, k in pairs:
        cnt = counts[cfg["name"]]
        runs, failed = cnt["runs"], cnt[f"{k}:failed"]
        n = runs - failed
        mean, sd = rec._mean_sd(n, cnt[f"{k}:sum_z"], cnt[f"{k}:sum_z2"])
        se, se_w = sd / math.sqrt(n), sd / math.sqrt(2 * (n - 1))
        cov = cnt[f"{k}:covered"] / runs
        row = {"configuration": cfg["name"], "parameter": k, "runs": runs, "failed": failed,
               "failed_fraction": failed / runs, "mean_pull": mean, "pull_width": sd, "coverage": cov,
               "binomial_error_observed_info_only": math.sqrt(cov * (1 - cov) / runs),
               "binomial_error_nominal": math.sqrt(level * (1 - level) / runs)}
        row["failed_ok"] = failed / runs <= prereg["max_failed_fraction"]
        row["bias_ok"] = abs(mean) <= zb * se
        row["width_ok"] = abs(sd - 1) <= zb * se_w
        row["coverage_ok"] = cov >= level - delta
        row["power_ok"] = ((zb + zpow) * se <= prereg["bias_tolerance"]
                           and (zb + zpow) * se_w <= prereg["width_tolerance"]
                           and row["binomial_error_nominal"] <= prereg["binomial_error_max"])
        passed = row["failed_ok"] and row["bias_ok"] and row["width_ok"] and row["coverage_ok"]
        row["verdict"] = "fail" if not passed else ("pass" if row["power_ok"] and size["ok"] else "inconclusive")
        failed_any |= not passed
        short_any |= not row["power_ok"]
        tests.append(row)
    mc = prereg["mc_effect"]
    mc_rows = []
    for name in mc["configurations"] + [mc["control"]]:
        cfg = next(c for c in prereg["configurations"] if c["name"] == name)
        cnt = counts[name]
        for k in cfg["parameters"]:
            n = cnt["runs"] - cnt[f"{k}:failed"]
            ratio = cnt[f"{k}:sum_mc_ratio"] / n
            _, sds = rec._mean_sd(n, cnt[f"{k}:sum_zs"], cnt[f"{k}:sum_zs2"])
            if name == mc["control"]:
                ok = ratio <= mc["control_max_ratio"]
            else:
                ok = ratio >= mc["min_ratio"] and sds >= 1 + mc["min_statonly_width_excess"]
            mc_rows.append({"configuration": name, "parameter": k, "mean_mc_over_stat": ratio,
                            "statonly_pull_width": sds, "statonly_coverage": cnt[f"{k}:covered_stat"] / cnt["runs"],
                            "ok": ok})
            failed_any |= not ok
    return {"study": prereg["study"], "m": m, "z_agreement": zb, "sizing": size, "tests": tests, "mc_effect": mc_rows,
            "verdict": "fail" if failed_any else ("inconclusive" if short_any else "pass")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    s = sub.add_parser("sizing")
    s.add_argument("--prereg", required=True)
    a = ap.parse_args(argv)
    prereg = json.loads(Path(a.prereg).read_text(encoding="utf-8"))
    check_prereg(prereg)
    if a.cmd == "run":
        if not 0 <= a.start < a.stop <= prereg["items"]:
            raise SystemExit("items outside the preregistered range")
        Path(a.out).write_text(json.dumps(rec.run(prereg, a.start, a.stop)) + "\n", encoding="utf-8")
        return 0
    if a.cmd == "sizing":
        print(json.dumps(sizing(prereg), indent=1))
        return 0
    merged = json.loads(Path(a.merged).read_text(encoding="utf-8"))
    print(json.dumps(verdict(prereg, merged), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
