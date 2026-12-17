"""DOM-3 study state_space_calibration: coverage of the smoothed state interval of state_space.py with known and with
ML-estimated variances, the size of its toy-calibrated test of a zero state-noise variance, and the pile-up of the ML
variance estimate at zero, which shows that 1/2 chi2_0 + 1/2 chi2_1 does not describe a random-walk component (task
spec Part B section 6.8 DOM-3; coverage part of the section 7.1 test set). Development record (source repository
only).

Every item is one toy index i; its generator is random.Random(toy_ensemble.toy_seed(seed, i)), which draws, in the
order of the preregistration's "series" list, one series per configuration (unit time steps, unit measurement errors,
initial level 0; a level-only series is drawn by generate() itself so that its true level path is kept, any other by
state_space.simulate). Each series is analysed with the tool's own functions (state_space.fit, kalman, smooth,
lr_statistic, toy_pvalue), but not through the command line: in particular the size rows use the toy p-value alone
and do not apply the command line's toy-fits-converged condition (a run with more than 1% failed inner toy fits,
i.e. 2 or more of 199, would be failed there); failed inner toy fits count as exceeding, as in toy_pvalue, and are
counted in inner_failed. (Docstring corrected after the step-8 review of DOM-3, should-fix 1; the code is unchanged
since the preregistered code commit; recorded as a deviation in DOM-3.md.) The size test's inner toys use the seed
toy_seed(inner_seed, i) of item i (passed to toy_pvalue, which draws toy j from toy_seed(that seed, j)).

Counted (additive only):
  coverage rows (configuration, cl): runs, failed (a fit that did not converge or a smoother failure: not covering, the
    2026-12-14 denominator ruling (a)), covered (the true level at the preregistered index inside the smoothed
    interval);
  size rows (alpha): runs, failed (the observed fits failed: counted as a rejection, ruling (a)), rejected (toy
    p <= alpha; failed inner toy fits count as exceeding, as in the tool), inner_failed (failed inner toy fits);
  pile-up rows: runs, failed, at_zero (the variance estimate on its bound; a failed fit is not at zero);
  chibar row: runs, failed, rejected (the unused chi-bar-square reference p <= alpha of the stationary component).

Verdict families (each with its own Bonferroni m):
  coverage   known variances (the filter and smoother themselves), CMB-2 pattern: covered / runs >= C - delta,
             N >= z^2_(1 - alpha/m) C (1 - C) / delta^2, binomial error at the nominal level <= binomial_error_max;
  size       (rows with judged true) R1 agreement rule: |rejected / runs - alpha| <= z_(1 - alpha_fw / (2 m)) sigma, sigma = sqrt(alpha (1 -
             alpha) / N) (the toy-calibrated test is exact here: under H0 the restricted likelihood does not depend on
             the level and the null has no free parameter, so the plug-in null distribution is the null distribution;
             (inner_toys + 1) alpha is an integer), with the power condition (z + z_(1 - beta)) sigma <=
             size_power_tolerance;
  mixture    the random-walk pile-up at zero (diffuse) exceeds the chi-bar-square mass 1/2: at_zero / runs - 1/2 >=
             z_(1 - alpha_fw) sigma (one-sided; sigma = sqrt(p (1 - p) / N) at the estimate).
Reported, not judged: the size rows with judged false, the plug-in coverage with the variance estimated by ML (q = 1 and q = 0.1; the tool warns
hyperparameters-known and claims no coverage for it), the pile-up with the initial level fixed, the pile-up of a
stationary AR(1) component with fixed phi and the rejection rate of its chi-bar-square reference, each beside the
figure the task specification quotes.
More failed runs than max_failed_fraction in any judged row make the verdict inconclusive; every tolerance is read
from a key of the preregistration (REQUIRED_KEYS), and a missing key stops the script before any computation.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import os
import random
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats.statistical_toys import chi2_sf  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "state_space_study", PLUGIN / "skills" / "hep-statistics" / "scripts" / "state_space.py")
TOOL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(TOOL)

REQUIRED_KEYS = ("study", "items", "chunk_size", "chunks", "seed", "inner_seed", "inner_toys", "family_alpha", "beta",
                 "cl", "binomial_error_max", "max_failed_fraction", "size_power_tolerance", "length", "index",
                 "series", "coverage_tests", "coverage_reported", "size_tests", "mixture_test", "reported")


def check_prereg(prereg: dict) -> None:
    missing = [k for k in REQUIRED_KEYS if k not in prereg]
    if missing:
        raise SystemExit(f"preregistration lacks {missing}")


def _cl_key(cl: float) -> str:
    return f"{cl:.6g}"


def rows(prereg: dict) -> dict:
    """Every counted row name with its counters."""
    out = {}
    for t in prereg["coverage_tests"] + prereg["coverage_reported"]:
        out[t["name"]] = ("runs", "failed", "covered")
    for t in prereg["size_tests"]:
        out[t["name"]] = ("runs", "failed", "rejected", "inner_failed")
    for t in [prereg["mixture_test"]] + [r for r in prereg["reported"] if r["kind"] == "pile-up"]:
        out[t["name"]] = ("runs", "failed", "at_zero")
    for r in prereg["reported"]:
        if r["kind"] == "chibar-rejection":
            out[r["name"]] = ("runs", "failed", "rejected")
    return out


def empty(prereg: dict) -> dict:
    return {f"{name}_{c}": 0 for name, cs in rows(prereg).items() for c in cs}


def _times(n: int) -> list:
    return [float(i) for i in range(n)]


def generate(prereg: dict, rng) -> dict:
    """One series per entry of prereg["series"], in that order. A series whose model is a level alone is drawn here
    (level 0 at the first point, then a Gaussian random walk of the true variance per unit step, plus N(0, 1) errors)
    so that its true level path is kept; any other model is drawn by state_space.simulate."""
    n = prereg["length"]
    t, h = _times(n), [1.0] * n
    out = {}
    for s in prereg["series"]:
        model = TOOL.Model(s["model"])
        hp = dict(model.fixed)
        if set(s["model"]) == {"level"}:
            sd = math.sqrt(hp["level_variance"])
            level, ys, path = 0.0, [], []
            for i in range(n):
                if i > 0:
                    level += rng.gauss(0.0, sd)
                path.append(level)
                ys.append(level + rng.gauss(0.0, 1.0))
            out[s["name"]] = {"y": ys, "level": path}
        else:
            out[s["name"]] = {"y": TOOL.simulate(model, hp, t, h, rng), "level": None}
    return out


def _smoothed_level(model, hp, t, y, h, index):
    kf = TOOL.kalman(model, hp, t, y, h, keep=True)
    if kf is None:
        return None
    means, covs = TOOL.smooth(model, kf)
    var = covs[index][0][0]
    if not (math.isfinite(means[index][0]) and math.isfinite(var) and var >= 0.0):
        return None
    return means[index][0], math.sqrt(var)


def coverage_rows(prereg, draws, out):
    """Every coverage row; the smoothed level is computed once per (series, variances, initial) group and its
    interval taken at each row's cl."""
    n = prereg["length"]
    tt, h = _times(n), [1.0] * n
    series = {x["name"]: x for x in prereg["series"]}
    cache: dict = {}
    for t in prereg["coverage_tests"] + prereg["coverage_reported"]:
        key = (t["series"], t["variances"], t.get("initial", "diffuse"))
        if key not in cache:
            y = draws[t["series"]]["y"]
            if t["variances"] == "known":
                model = TOOL.Model(series[t["series"]]["model"], key[2])
                cache[key] = _smoothed_level(model, dict(model.fixed), tt, y, h, prereg["index"])
            else:
                model = TOOL.Model({"level": {"variance": "free"}}, key[2])
                fr = TOOL.fit(model, tt, y, h)
                cache[key] = _smoothed_level(model, fr["hp"], tt, y, h, prereg["index"]) if fr["ok"] else None
        name = t["name"]
        out[f"{name}_runs"] += 1
        res = cache[key]
        if res is None:
            out[f"{name}_failed"] += 1
            continue
        z = NormalDist().inv_cdf(0.5 + t["cl"] / 2.0)
        truth = draws[t["series"]]["level"][prereg["index"]]
        out[f"{name}_covered"] += int(abs(truth - res[0]) <= z * res[1])


def run(prereg: dict, start: int, stop: int) -> dict:
    check_prereg(prereg)
    out = empty(prereg)
    n = prereg["length"]
    tt, h = _times(n), [1.0] * n
    free_level = TOOL.Model({"level": {"variance": "free"}})
    for i in range(start, stop):
        rng = random.Random(toy_seed(prereg["seed"], i))
        draws = generate(prereg, rng)
        coverage_rows(prereg, draws, out)
        # size of the toy-calibrated zero-variance test and the pile-up (diffuse), on the H0 series
        ys = draws[prereg["size_tests"][0]["series"]]["y"]
        obs = TOOL.lr_statistic(free_level, tt, ys, h, "level")
        p = None
        inner_failed = 0
        if obs["ok"]:
            res = TOOL.toy_pvalue(free_level, tt, ys, h, obs["f0"], "level", obs["lr"], prereg["inner_toys"],
                                  toy_seed(prereg["inner_seed"], i))
            p, inner_failed = res["p_value"], res["failed_toys"]
        for t in prereg["size_tests"]:
            name = t["name"]
            out[f"{name}_runs"] += 1
            out[f"{name}_inner_failed"] += inner_failed
            if p is None:
                out[f"{name}_failed"] += 1
                out[f"{name}_rejected"] += 1
            else:
                out[f"{name}_rejected"] += int(p <= t["alpha"])
        mix = prereg["mixture_test"]["name"]
        out[f"{mix}_runs"] += 1
        if obs["ok"]:
            out[f"{mix}_at_zero"] += int(obs["at_zero"])
        else:
            out[f"{mix}_failed"] += 1
        for r in prereg["reported"]:
            name = r["name"]
            y = draws[r["series"]]["y"]
            out[f"{name}_runs"] += 1
            if r["kind"] == "pile-up" and r.get("initial") == "fixed":
                fr = TOOL.fit(TOOL.Model({"level": {"variance": "free"}}, "fixed"), tt, y, h)
                if not fr["ok"]:
                    out[f"{name}_failed"] += 1
                else:
                    out[f"{name}_at_zero"] += int("level_variance" in fr["zeros"])
                continue
            model = TOOL.Model(r["model"], r.get("initial", "diffuse"))
            res = TOOL.lr_statistic(model, tt, y, h, r["component"])
            if not res["ok"]:
                out[f"{name}_failed"] += 1
                continue
            if r["kind"] == "pile-up":
                out[f"{name}_at_zero"] += int(res["at_zero"])
            else:
                ref = 0.5 * chi2_sf(res["lr"], 1) if res["lr"] > 0 else 1.0
                out[f"{name}_rejected"] += int(ref <= r["alpha"])
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """The preregistered verdict (module docstring). Verdict pass when every judged row passes; inconclusive whenever
    an inconclusive reason exists (a run count other than the preregistered one, too many failed runs, a sample-size
    or power condition not met)."""
    check_prereg(prereg)
    a, beta, n_req = prereg["family_alpha"], prereg["beta"], prereg["items"]
    z_beta = NormalDist().inv_cdf(1 - beta)
    reasons, ok = [], True
    out_rows: dict = {"coverage": [], "size": [], "mixture": [], "reported": []}

    def counts(name, keys):
        return [merged.get(f"{name}_{k}", 0) for k in keys]

    def common(name, n, f, judged=True):
        if n != n_req:
            reasons.append(f"{name}: {n} runs, {n_req} preregistered")
        if judged and f > prereg["max_failed_fraction"] * n:
            reasons.append(f"{name}: {f} failed runs")

    m_cov = len(prereg["coverage_tests"])
    z_cov = NormalDist().inv_cdf(1 - a / m_cov)
    for t in prereg["coverage_tests"] + prereg["coverage_reported"]:
        judged = t in prereg["coverage_tests"]
        name, c, delta = t["name"], t["cl"], t["delta"]
        n, f, k = counts(name, ("runs", "failed", "covered"))
        common(name, n, f, judged)
        cov = k / n if n else float("nan")
        row = {"test": name, "judged": judged, "runs": n, "failed": f, "covered": k, "coverage": cov,
               "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"), "nominal": c, "delta": delta}
        if judged:
            if n_req < z_cov ** 2 * c * (1 - c) / delta ** 2:
                reasons.append(f"{name}: items below the section 7.1 minimum")
            if not (n and math.sqrt(c * (1 - c) / n) <= prereg["binomial_error_max"]):
                reasons.append(f"{name}: binomial error at the nominal level above the maximum")
            row["pass"] = bool(n and cov >= c - delta)
            ok &= row["pass"]
            out_rows["coverage"].append(row)
        else:
            out_rows["reported"].append(row)
    m_size = sum(1 for t in prereg["size_tests"] if t["judged"])
    z_size = NormalDist().inv_cdf(1 - a / (2 * m_size))
    for t in prereg["size_tests"]:
        name, alpha, judged = t["name"], t["alpha"], t["judged"]
        n, f, k, inner = counts(name, ("runs", "failed", "rejected", "inner_failed"))
        common(name, n, f, judged)
        sigma = math.sqrt(alpha * (1 - alpha) / n) if n else float("nan")
        if judged and not (z_size + z_beta) * sigma <= prereg["size_power_tolerance"]:
            reasons.append(f"{name}: power condition fails")
        rate = k / n if n else float("nan")
        row = {"test": name, "judged": judged, "runs": n, "failed": f, "rejected": k, "rate": rate, "alpha": alpha,
               "sigma": sigma, "z": z_size, "bound": z_size * sigma, "inner_failed": inner}
        if judged:
            row["pass"] = bool(n and abs(rate - alpha) <= z_size * sigma)
            ok &= row["pass"]
            out_rows["size"].append(row)
        else:
            out_rows["reported"].append(row)
    t = prereg["mixture_test"]
    name = t["name"]
    n, f, k = counts(name, ("runs", "failed", "at_zero"))
    common(name, n, f)
    frac = k / n if n else float("nan")
    sigma = math.sqrt(frac * (1 - frac) / n) if n else float("nan")
    z_mix = NormalDist().inv_cdf(1 - a)
    row = {"test": name, "runs": n, "failed": f, "at_zero": k, "fraction": frac, "sigma": sigma,
           "mixture_mass": t["mixture_mass"], "z": z_mix,
           "pass": bool(n and frac - t["mixture_mass"] >= z_mix * sigma)}
    ok &= row["pass"]
    out_rows["mixture"].append(row)
    for r in prereg["reported"]:
        name = r["name"]
        keys = ("runs", "failed", "at_zero") if r["kind"] == "pile-up" else ("runs", "failed", "rejected")
        n, f, k = counts(name, keys)
        common(name, n, f, judged=False)
        frac = k / n if n else float("nan")
        out_rows["reported"].append({"test": name, "kind": r["kind"], "runs": n, "failed": f, "count": k,
                                     "fraction": frac,
                                     "binomial_error": math.sqrt(frac * (1 - frac) / n) if n else float("nan"),
                                     "quoted": r.get("quoted")})
    return {"study": prereg["study"], "m": {"coverage": m_cov, "size": m_size, "mixture": 1},
            "z": {"coverage": z_cov, "size": z_size, "mixture": z_mix}, "rows": out_rows,
            "inconclusive_reasons": reasons, "verdict": "inconclusive" if reasons else ("pass" if ok else "fail")}


def main(argv=None) -> int:
    ap_ = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap_.add_subparsers(dest="command", required=True)
    r = sub.add_parser("run")
    r.add_argument("--prereg", required=True)
    r.add_argument("--start", type=int, required=True)
    r.add_argument("--stop", type=int, required=True)
    r.add_argument("--out", required=True)
    v = sub.add_parser("verdict")
    v.add_argument("--prereg", required=True)
    v.add_argument("--merged", required=True)
    args = ap_.parse_args(argv)
    prereg = json.loads(Path(args.prereg).read_text(encoding="utf-8"))
    check_prereg(prereg)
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
