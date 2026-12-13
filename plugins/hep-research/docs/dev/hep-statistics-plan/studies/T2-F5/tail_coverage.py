"""T2-F5 study tail_coverage: coverage of the signal-region envelope interval of `tail_extrapolation.py` at cl 0.6827
and 0.95, end to end through the tool (task spec Part B section 7.1 item 2; T2 follow-up plan, section T2-F5; rules
in tail_coverage.prereg.json, shared code in fit_coverage_common.py). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)

Toy j of configuration k: random.Random(toy_seed(seed + k, j)) draws every bin count from Poisson(mu_i), mu_i the
exact bin integral of the truth (exponential N exp(-lam (x - x0)) density normalized to N above x0, or power law
N (gamma - 1) / x0 (x / x0)^-gamma). The same counts are given to the tool twice, once per cl. A run is covered when
the tool exits 0 (status ok: the nominal model's fit converged and it passed its validation) and its envelope
interval holds the true signal-region expectation. The tool makes no background estimate on a failed run, so
coverage is counted over the ok runs; failed runs are counted (the validation size), and so is the coverage with
every run in the denominator (secondary, no verdict). All inputs SYNTHETIC.
"""
import json
import math
import os
import random
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fit_coverage_common import judge, load_tool, main_for, outcome, run_tool  # noqa: E402
from core.stats.model_spec import poisson_draw  # noqa: E402
from core.stats.toy_ensemble import toy_seed  # noqa: E402


def cl_tag(cl: float) -> str:
    return f"cl{round(cl * 10000)}"


def truth_integral(t: dict, x0: float, lo: float, hi: float) -> float:
    if t["family"] == "exponential":
        return t["norm"] * (math.exp(-t["lam"] * (lo - x0)) - math.exp(-t["lam"] * (hi - x0)))
    g = t["gamma"]
    return t["norm"] * ((lo / x0) ** (1.0 - g) - (hi / x0) ** (1.0 - g))


def expectations(prereg: dict, c: dict) -> tuple:
    e, x0 = prereg["edges"], prereg["control_region"][0]
    mus = [truth_integral(c["truth"], x0, a, b) for a, b in zip(e, e[1:])]
    sr = truth_integral(c["truth"], x0, *prereg["signal_region"])
    return mus, sr


def tool_input(prereg: dict, c: dict, counts: list, cl: float) -> dict:
    return {"variable": "SYNTHETIC mass", "edges": prereg["edges"], "counts": counts,
            "control_region": prereg["control_region"], "validation_region": prereg["validation_region"],
            "signal_region": prereg["signal_region"], "models": c["models"], "nominal": c["nominal"],
            "max_extrapolation": prereg["max_extrapolation"], "validation_alpha": prereg["validation_alpha"],
            "cl": cl}


def keys_for(prereg: dict) -> list:
    out = []
    for c in prereg["configurations"]:
        out.append(f"{c['name']}_toys")
        for cl in prereg["cls"]:
            t = f"{c['name']}_{cl_tag(cl)}"
            out += [f"{t}_{w}" for w in ("ok", "failed", "rejected", "incomplete", "covered", "covered_any_status",
                                         "interval_missing", "single_model")]
    return out


def run(prereg: dict, start: int, stop: int) -> dict:
    tool = load_tool("tail_extrapolation")
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    out = dict.fromkeys(keys_for(prereg), 0)
    exp = {}
    workdir = Path(tempfile.mkdtemp(prefix="t2f5-tail-", dir=os.environ.get("TMPDIR")))
    path = workdir / "in.json"
    try:
        for i in range(start, min(stop, per * len(confs))):
            k, j = divmod(i, per)
            c = confs[k]
            mus, sr = exp.setdefault(k, expectations(prereg, c))
            rng = random.Random(toy_seed(prereg["seed"] + k, j))
            counts = [poisson_draw(rng, mu) for mu in mus]
            out[f"{c['name']}_toys"] += 1
            for cl in prereg["cls"]:
                t = f"{c['name']}_{cl_tag(cl)}"
                path.write_text(json.dumps(tool_input(prereg, c, counts, cl)), encoding="utf-8")
                code, res = run_tool(tool, ["--input", path])
                out[f"{t}_{outcome(code)}"] += 1
                env = (res or {}).get("envelope") or {}
                iv = env.get("interval")
                if iv is None:
                    out[f"{t}_interval_missing"] += 1
                    continue
                hit = iv[0] <= sr <= iv[1]
                out[f"{t}_covered_any_status"] += int(hit)
                out[f"{t}_covered"] += int(code == 0 and hit)
                out[f"{t}_single_model"] += int(code == 0 and len(env.get("models") or []) == 1)
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out


def verdict(prereg: dict, counts: dict) -> dict:
    per = prereg["toys_per_configuration"]
    rows = []
    for c in prereg["configurations"]:
        n = counts.get(f"{c['name']}_toys", 0)
        for cl in prereg["cls"]:
            t = f"{c['name']}_{cl_tag(cl)}"
            ok = counts.get(f"{t}_ok", 0)
            failed = counts.get(f"{t}_failed", 0)
            rows.append({"configuration": c["name"], "test": cl_tag(cl), "cl": cl, "covered": counts.get(
                f"{t}_covered", 0), "denominator": ok, "required": prereg["required_toys"][str(cl)], "complete": n == per,
                "toys": n,
                "outcomes": {w: counts.get(f"{t}_{w}", 0) for w in ("ok", "failed", "rejected", "incomplete",
                                                                     "interval_missing", "single_model")},
                "validation_failed_share": failed / n if n else float("nan"),
                "coverage_all_runs": counts.get(f"{t}_covered", 0) / n if n else float("nan"),
                "coverage_any_status": counts.get(f"{t}_covered_any_status", 0) / n if n else float("nan")})
    return judge(prereg, rows)


main = main_for(run, verdict)

if __name__ == "__main__":
    sys.exit(main())
