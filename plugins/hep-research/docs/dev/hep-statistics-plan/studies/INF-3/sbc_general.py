"""INF-3 study sbc_general: simulation-based calibration of the general sampler core-metropolis (task spec Part B
section 6.2 INF-3, acceptance "SBC passes"). Development record (source repository only).

Models, seeds and rules are in sbc_general2.prereg.json (sbc_general.prereg.json is superseded and was never run: its
seed bases overlapped other studies). Item i: model i % 4, replication i // 4; theta and data from the prior and the
model (numpy default_rng(toy_seed(seed + k, j))), 4 chains x 4000 kept draws (draws_per_chain) of
core/stats/mcmc.py sample_chains (seed toy_seed(seed + 100 + k, j)), thinned to L = 99 draws; the rank of every
parameter goes into a 20-bin histogram. The fourth model is the negative control (NORMAL with its draws shrunk by
0.7); the verdict also simulates the test's power against that alternative.

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

import numpy as np  # noqa: E402

from core.stats import mcmc  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402

ORDER = ("NORMAL", "POISSON", "LINE", "NORMAL_NARROW")
PARAMS = {"NORMAL": ("mu",), "POISSON": ("s",), "LINE": ("a", "b"), "NORMAL_NARROW": ("mu",)}
X_LINE = np.array([1.0, 1.5, 2.0, 2.5, 3.0])


def problem(name: str, rng):
    """(true theta, log posterior up to a constant, start, scales)."""
    if name in ("NORMAL", "NORMAL_NARROW"):
        mu = rng.uniform(-5, 5)
        y = rng.normal(mu, 1.0, 5)
        return [mu], (lambda t: float(-0.5 * np.sum((y - t[0]) ** 2)) if -5 <= t[0] <= 5 else -math.inf), \
            [0.0], [0.5]
    if name == "POISSON":
        s = rng.uniform(0, 20)
        n = int(rng.poisson(s + 3.0))
        return [s], (lambda t: (n * math.log(t[0] + 3.0) - (t[0] + 3.0)) if 0.0 <= t[0] <= 20.0 else -math.inf), \
            [10.0], [3.0]
    a, b = rng.uniform(-3, 3, 2)
    y = rng.normal(a + b * X_LINE, 0.5)
    return [a, b], (lambda t: float(-0.5 * np.sum((y - t[0] - t[1] * X_LINE) ** 2) / 0.25)
                    if -3 <= t[0] <= 3 and -3 <= t[1] <= 3 else -math.inf), [0.0, 0.0], [1.0, 0.5]


def one_item(prereg: dict, i: int) -> dict:
    k, j = i % len(ORDER), i // len(ORDER)
    name = ORDER[k]
    rng = np.random.default_rng(toy_seed(prereg["seed"] + k, j))
    theta, logp, x0, scales = problem(name, rng)
    n, chains, L = prereg["draws_per_chain"], prereg["chains"], prereg["thinned_draws_L"]
    try:
        draws, _ = mcmc.sample_chains(logp, x0, n, chains=chains, seed=toy_seed(prereg["seed"] + 100 + k, j),
                                      scales=scales)
    except (mcmc.SamplerError, mcmc.BayesError):
        return {"model": name, "error": True}
    summ = mcmc.summarize(draws, list(PARAMS[name]), (0.5,))
    converged = all(r.get("rhat", math.inf) <= mcmc.RHAT_MAX and r.get("ess_bulk", 0) >= mcmc.ESS_MIN
                    and r.get("ess_tail", 0) >= mcmc.ESS_MIN for r in summ.values())
    pooled = draws.reshape(chains * n, len(theta))
    if name == "NORMAL_NARROW":                       # the negative control: a posterior too narrow by 0.7
        centre = pooled.mean(axis=0)
        pooled = centre + 0.7 * (pooled - centre)
    idx = [int(math.floor(q * chains * n / L)) for q in range(L)]
    thin = pooled[idx]
    ranks = [int(np.sum(thin[:, p] < theta[p])) for p in range(len(theta))]
    return {"model": name, "ranks": ranks, "converged": converged}


def keys(prereg: dict) -> list[str]:
    out = []
    for name in ORDER:
        out += [f"{name}_replications", f"{name}_unconverged", f"{name}_errors"]
        out += [f"{name}_{p}_bin{b:02d}" for p in PARAMS[name] for b in range(prereg["bins"])]
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    counts = {k: 0 for k in keys(prereg)}
    width = (prereg["thinned_draws_L"] + 1) // prereg["bins"]
    for i in range(start, stop):
        r = one_item(prereg, i)
        name = r["model"]
        counts[f"{name}_replications"] += 1
        if r.get("error"):
            counts[f"{name}_errors"] += 1
            continue
        counts[f"{name}_unconverged"] += int(not r["converged"])
        for p, rank in zip(PARAMS[name], r["ranks"]):
            counts[f"{name}_{p}_bin{rank // width:02d}"] += 1
    return counts


def chi2_test(hist: list[int]) -> tuple[float, float]:
    from scipy.stats import chi2
    total = sum(hist)
    exp = total / len(hist)
    stat = sum((h - exp) ** 2 / exp for h in hist)
    return stat, float(chi2.sf(stat, len(hist) - 1))


def power(prereg: dict) -> float:
    """Simulated power of the 20-bin test at alpha/m against a posterior too narrow by 0.7 (no sampler)."""
    pw, a = prereg["power"], prereg["per_test_alpha"]
    reps, L, bins = prereg["replications_per_model"], prereg["thinned_draws_L"], prereg["bins"]
    width = (L + 1) // bins
    rejections = 0
    for r in range(pw["runs"]):
        rng = np.random.default_rng(toy_seed(pw["seed"], r))
        theta = rng.normal(0.0, 1.0, reps)
        draws = rng.normal(0.0, 0.7, (reps, L))
        ranks = np.sum(draws < theta[:, None], axis=1)
        hist = np.bincount(ranks // width, minlength=bins).tolist()
        rejections += chi2_test(hist)[1] < a
    return rejections / pw["runs"]


def verdict(prereg: dict, merged: dict) -> dict:
    a = prereg["per_test_alpha"]
    rows, fail, inconclusive = [], False, False
    pw = power(prereg)
    if pw < prereg["power"]["minimum"]:
        inconclusive = True
    for name in ORDER:
        reps, errs = merged[f"{name}_replications"], merged[f"{name}_errors"]
        if reps != prereg["replications_per_model"] or errs:
            inconclusive = True
        for p in PARAMS[name]:
            hist = [merged[f"{name}_{p}_bin{b:02d}"] for b in range(prereg["bins"])]
            stat, pval = chi2_test(hist)
            role = "negative-control" if name == "NORMAL_NARROW" else "test"
            row = {"model": name, "parameter": p, "role": role, "replications": reps, "errors": errs,
                   "unconverged": merged[f"{name}_unconverged"], "chi2": stat, "p_value": pval,
                   "rejects": pval < a, "histogram": hist}
            if role == "test" and row["rejects"]:
                fail = True
            if role == "negative-control" and not row["rejects"]:
                inconclusive = True
            rows.append(row)
    v = "fail" if fail else ("inconclusive" if inconclusive else "pass")
    return {"study": prereg["study"], "per_test_alpha": a, "power_against_width_0.7": pw, "rows": rows, "verdict": v}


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
    merged = merged.get("results") or merged.get("merged") or merged
    res = verdict(prereg, merged)
    print(json.dumps(res, indent=1))
    return 0 if res["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
