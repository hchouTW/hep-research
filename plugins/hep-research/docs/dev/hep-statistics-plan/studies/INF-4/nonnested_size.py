"""INF-4 study nonnested_size: the size of the toy-calibrated non-nested comparison of
skills/hep-statistics/scripts/model_comparison.py non-nested (task spec Part B section 6.2 INF-4, coverage part of the
section 7.1 test set). Development record (source repository only).

Every item is one outer replicate j; each configuration c (preregistration order) draws one data set from its true
model (generator stream model.rng seeded toy_ensemble.toy_seed(seed + c, j)) and runs the tool's operation non-nested
end to end (model_comparison.execute) with toys {n: inner_toys, seed: toy_ensemble.toy_seed(inner_seed + c, j),
ensemble: plug-in}. Counted per level alpha: p under the true model <= alpha (size) and p under the other model <=
alpha (power, recorded); a run whose status is not ok is counted failed (and as a rejection).

  run --prereg P --start A --stop B --out F   items A <= i < B; writes additive counts only (every key in every chunk)
  verdict --prereg P --merged M               the preregistered verdict from the merged counts (login node)
All inputs SYNTHETIC.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

sys.dont_write_bytecode = True
for _var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):  # one CPU per job: no BLAS thread pool
    os.environ.setdefault(_var, "1")
PLUGIN = Path(__file__).resolve().parents[5]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(PLUGIN))
sys.path.insert(0, str(PLUGIN / "skills" / "hep-statistics" / "scripts"))

import model_comparison as mc  # noqa: E402
from core.stats import applicability as ap  # noqa: E402
from core.stats.toy_ensemble import rng_factory_for, toy_seed  # noqa: E402


def level_key(alpha: float) -> str:
    return f"a{round(alpha * 1000):03d}"


def run(prereg: dict, start: int, stop: int) -> dict:
    models, levels = prereg["models"], prereg["levels"]
    out = {}
    for conf in prereg["configurations"]:
        out[f"{conf['name']}_runs"] = 0
        out[f"{conf['name']}_failed"] = 0
        for a in levels:
            out[f"{conf['name']}_size_{level_key(a)}"] = 0
            out[f"{conf['name']}_power_{level_key(a)}"] = 0
    options = ap.read_options(None, mc.ComparisonError)
    args = SimpleNamespace(command="non-nested", allow_plugin=True, allow_outside_validated_range=False,
                           applicability=None)
    for j in range(start, stop):
        for c, conf in enumerate(prereg["configurations"]):
            true = models[conf["true_model"]]
            gen_model = mc.load_model({"model": true["model"], "data": prereg["data_template"],
                                       "generator": true["generator"]}, conf["true_model"], True, HERE)
            rng = rng_factory_for(gen_model.rng)(toy_seed(prereg["seed"] + c, j))
            sample = gen_model.toy_generator("plug-in", conf["theta_true"])(rng, j).main
            doc = {"models": {lab: {"model": models[lab]["model"], "data": sample, "generator": models[lab]["generator"]}
                              for lab in prereg["model_order"]},
                   "toys": {"n": prereg["inner_toys"], "seed": toy_seed(prereg["inner_seed"] + c, j),
                            "ensemble": "plug-in"}}
            res = mc.execute(args, doc, options, HERE)
            out[f"{conf['name']}_runs"] += 1
            ok = res.get("status") == "ok"
            if not ok:
                out[f"{conf['name']}_failed"] += 1
            other = [lab for lab in prereg["model_order"] if lab != conf["true_model"]][0]
            for a in levels:
                p_true = res["p_values"][conf["true_model"]] if ok else 0.0
                p_other = res["p_values"][other] if ok else 0.0
                out[f"{conf['name']}_size_{level_key(a)}"] += int(p_true <= a + 1e-12)
                out[f"{conf['name']}_power_{level_key(a)}"] += int(p_other <= a + 1e-12)
    return out


def verdict(prereg: dict, merged: dict) -> dict:
    """Section 7.1 coverage rule (CMB-2 pattern): per tested (configuration, level) the non-rejection rate under the
    true model is >= C - delta, C = 1 - alpha, delta = min(0.03, 0.3 (1 - C)); runs not ok count as rejections."""
    levels, n_req = prereg["levels"], prereg["runs_per_configuration"]
    rows, ok, inconclusive = [], True, False
    for conf in prereg["configurations"]:
        n = merged.get(f"{conf['name']}_runs", 0)
        f = merged.get(f"{conf['name']}_failed", 0)
        if n != n_req or f > prereg["max_failed_fraction"] * n:
            inconclusive = True
        for a in levels:
            k = merged.get(f"{conf['name']}_size_{level_key(a)}", 0)
            kp = merged.get(f"{conf['name']}_power_{level_key(a)}", 0)
            c_nom = 1.0 - a
            delta = min(0.03, 0.3 * (1.0 - c_nom))
            cov = 1.0 - k / n if n else float("nan")
            row = {"configuration": conf["name"], "level": a, "runs": n, "failed": f, "rejections_true_model": k,
                   "non_rejection_rate": cov, "nominal": c_nom, "delta": delta,
                   "binomial_error": math.sqrt(cov * (1 - cov) / n) if n else float("nan"),
                   "power_against_other_model": kp / n if n else float("nan"), "pass": cov >= c_nom - delta}
            ok &= row["pass"]
            rows.append(row)
    m = len(prereg["configurations"]) * len(levels)
    return {"study": prereg["study"], "m": m, "z": NormalDist().inv_cdf(1 - prereg["family_alpha"] / m), "rows": rows,
            "verdict": "inconclusive" if inconclusive else ("pass" if ok else "fail")}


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
