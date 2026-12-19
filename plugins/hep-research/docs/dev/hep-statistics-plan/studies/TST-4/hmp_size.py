"""TST-4 study hmp_size: null size of the Landau-corrected harmonic mean p-value (Wilson 2019) of
skills/hep-statistics/scripts/combine_pvalues.py hmp, and the anti-conservativeness of the uncorrected harmonic mean
(task spec Part B section 6.3 TST-4, acceptance). Development record (source repository only).

Every item is one toy index i. Toy i uses one generator numpy.random.default_rng(toy_ensemble.toy_seed(seed, i)) and
draws, in the order of the preregistration's "numbers_of_tests" (L), L independent uniform p-values U(0, 1) for each L
(1 - random(), so every p-value lies in (0, 1]). For each L it computes y = (1/L) sum 1/p_i, the corrected p-value
P(Landau >= y) with the location and scale of combine_pvalues.py (landau_location, LANDAU_SCALE) and the uncorrected
harmonic mean 1/y, and counts per level alpha the toys with corrected p <= alpha and with 1/y <= alpha. A toy whose
corrected p-value is not a finite number in [0, 1] counts as a rejection (2026-12-14 denominator ruling (a)) and is
also counted under "no_estimate". The first toy of every chunk is also run through
combine_pvalues.harmonic_mean_pvalue() itself (the scalar code of the tool); a difference above 1e-12 relative stops
the chunk.

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import importlib.util
import json
import math
import os
import sys
from pathlib import Path
from statistics import NormalDist

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN))

from core.stats.toy_ensemble import toy_seed  # noqa: E402

_SPEC = importlib.util.spec_from_file_location(
    "combine_pvalues", PLUGIN / "skills" / "hep-statistics" / "scripts" / "combine_pvalues.py")
cp = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(cp)


def level_key(a: float) -> str:
    return f"{a:g}".replace(".", "p").replace("-", "m")


def keys(prereg: dict) -> list[str]:
    out = []
    for n in prereg["numbers_of_tests"]:
        out += [f"L{n}_toys", f"L{n}_no_estimate"]
        for a in prereg["levels"]:
            out += [f"L{n}_corrected_{level_key(a)}", f"L{n}_uncorrected_{level_key(a)}"]
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    import numpy as np
    from scipy import stats
    out = {k: 0 for k in keys(prereg)}
    sizes, levels = prereg["numbers_of_tests"], prereg["levels"]
    ys = {n: np.empty(stop - start) for n in sizes}
    for row, i in enumerate(range(start, stop)):
        rng = np.random.default_rng(toy_seed(prereg["seed"], i))
        for n in sizes:
            ps = 1.0 - rng.random(n)
            ys[n][row] = float(np.mean(1.0 / ps))
            if row == 0:  # the tool's own scalar code on the first toy of the chunk
                tool = cp.harmonic_mean_pvalue([float(p) for p in ps])
                ys0 = ys[n][0]
                vec = float(stats.landau.sf((ys0 - cp.landau_location(n)) / cp.LANDAU_SCALE))
                if not math.isclose(tool["combined_p"], min(1.0, vec), rel_tol=1e-12, abs_tol=0.0):
                    raise RuntimeError(f"toy {i}, L {n}: tool p {tool['combined_p']} differs from the vectorized {vec}")
    for n in sizes:
        y = ys[n]
        corrected = np.minimum(1.0, stats.landau.sf((y - cp.landau_location(n)) / cp.LANDAU_SCALE))
        bad = ~(np.isfinite(corrected) & (corrected >= 0.0))
        out[f"L{n}_toys"] += int(y.size)
        out[f"L{n}_no_estimate"] += int(np.count_nonzero(bad))
        harmonic = 1.0 / y
        for a in levels:
            out[f"L{n}_corrected_{level_key(a)}"] += int(np.count_nonzero(bad | (corrected <= a)))
            out[f"L{n}_uncorrected_{level_key(a)}"] += int(np.count_nonzero(harmonic <= a))
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    n_req, tau, fam = prereg["toys"], prereg["tolerance_relative"], prereg["family_alpha"]
    tested = [(n, a) for n in prereg["numbers_of_tests"] for a in prereg["levels"]]
    controls = [(c["numbers_of_tests"], c["level"]) for c in prereg["negative_controls"]]
    m = len(tested) + len(controls)
    z_two = NormalDist().inv_cdf(1.0 - fam / (2 * m))
    z_one = NormalDist().inv_cdf(1.0 - fam / m)
    rows, ok, inconclusive = [], True, False
    for n in prereg["numbers_of_tests"]:
        if merged.get(f"L{n}_toys", 0) != n_req:
            inconclusive = True
    for n, a in tested:
        toys = merged.get(f"L{n}_toys", 0)
        k = merged.get(f"L{n}_corrected_{level_key(a)}", 0)
        rate = k / toys if toys else float("nan")
        sigma = math.sqrt(a * (1.0 - a) / toys) if toys else float("nan")
        bound = tau * a + z_two * sigma
        row = {"role": "tested", "statistic": "corrected HMP (combine_pvalues.py hmp)", "numbers_of_tests": n,
               "level": a, "toys": toys, "rejections": k, "no_estimate": merged.get(f"L{n}_no_estimate", 0),
               "rate": rate, "ratio_to_level": rate / a, "bound": bound,
               "rule": "|rate - alpha| <= tau alpha + z_{1-fam/(2m)} sqrt(alpha (1 - alpha) / N)",
               "pass": abs(rate - a) <= bound}
        ok &= row["pass"]
        rows.append(row)
    for n, a in controls:
        toys = merged.get(f"L{n}_toys", 0)
        k = merged.get(f"L{n}_uncorrected_{level_key(a)}", 0)
        rate = k / toys if toys else float("nan")
        sigma = math.sqrt(a * (1.0 - a) / toys) if toys else float("nan")
        row = {"role": "negative-control", "statistic": "uncorrected harmonic mean read as a p-value",
               "numbers_of_tests": n, "level": a, "toys": toys, "rejections": k, "rate": rate,
               "ratio_to_level": rate / a, "bound": z_one * sigma,
               "rule": "rate - alpha > z_{1-fam/m} sqrt(alpha (1 - alpha) / N): the uncorrected HMP is "
                       "anti-conservative",
               "pass": rate - a > z_one * sigma}
        ok &= row["pass"]
        rows.append(row)
    recorded = []
    for n in prereg["numbers_of_tests"]:
        for a in prereg["levels"]:
            toys = merged.get(f"L{n}_toys", 0)
            k = merged.get(f"L{n}_uncorrected_{level_key(a)}", 0)
            recorded.append({"numbers_of_tests": n, "level": a, "uncorrected_rate": k / toys if toys else None})
    res = {"study": prereg["study"], "m": m, "z_two_sided": z_two, "z_one_sided": z_one, "rows": rows,
           "recorded_uncorrected": recorded}
    res["verdict"] = "inconclusive" if inconclusive else ("pass" if ok else "fail")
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
