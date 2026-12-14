"""FIX-SHAPE-LIMIT-INNERFIT study shape_limit_coverage_fixed: the T2-F2 shape_limit_coverage design (95% CL
upper-limit coverage of likelihood_limits.py shape-limit --cls-toys end to end through the tool; task spec Part B
section 7.1 item 2) rerun on the fixed tool with new seeds; rules in shape_limit_coverage_fixed.prereg.json.
toy_cls_coverage_common.py is a byte copy of the T2-F2 file (2a79d77b6). The run loop is T2-F2's run_shape_limit with
two secondary counts added (no verdict): inner_bound_minima (valid minima on a nuisance bound in the inner toys) and
observed_bound_runs (runs whose observed fits used one). Development record (source repository only).

  run --prereg P --start A --stop B --out F   items A <= i < B; additive counts only
  verdict --prereg P --merged M               the preregistered verdict (CMB-2 pattern; login node)
All inputs SYNTHETIC.
"""
import os
import random
import sys
import tempfile
import json
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from toy_cls_coverage_common import (SHAPE_TOY_CLS_KEYS, keys_for, main_for, poisson_draw, recentered,  # noqa: E402
                                     run_tool, tally, toy_seed, verdict)  # noqa: F401

BOUND_KEYS = ("inner_bound_minima", "observed_bound_runs")


def _bound_total(rec: dict) -> int:
    return sum(v for k, v in rec.items() if k != "parameters")


def run(prereg: dict, start: int, stop: int) -> dict:
    confs, per = prereg["configurations"], prereg["toys_per_configuration"]
    cards = {m["name"]: m["doc"] for m in prereg["models"]}
    out = dict.fromkeys(keys_for([c["name"] for c in confs], SHAPE_TOY_CLS_KEYS + BOUND_KEYS), 0)
    workdir = Path(tempfile.mkdtemp(prefix="fix-innerfit-", dir=os.environ.get("TMPDIR")))
    try:
        for i in range(start, min(stop, per * len(confs))):
            k, j = divmod(i, per)
            c = confs[k]
            doc = cards[c["model"]]
            rng = random.Random(toy_seed(prereg["seed"] + k, j))
            counts = [poisson_draw(rng, c["mu_true"] * x["s"] + x["b"]) for x in doc["bins"]]
            aux = [rng.gauss(0.0, 1.0) for _ in doc.get("nuisances", [])]
            tool_seed = rng.getrandbits(63)
            path = workdir / f"toy-{i}.json"
            try:
                path.write_text(json.dumps(recentered(doc, counts, aux)), encoding="utf-8")
            except ValueError:   # the truth draw left the card's domain: the run is counted as rejected
                tally(out, c["name"], 2, {}, None, None, c["mu_true"])
                continue
            code, res = run_tool(["shape-limit", "--input", path, "--seed", tool_seed, *prereg["tool_arguments"]])
            path.unlink()
            toy = res.get("toy_cls") or {}
            mc = toy.get("observed_limit_mc_range") or [None, None]
            tally(out, c["name"], code, res, toy.get("observed_upper_limit"), mc[1], c["mu_true"])
            name = c["name"]
            if toy:
                out[f"{name}_unresolved"] += int(not toy.get("observed_limit_resolved"))
                out[f"{name}_not_reached"] += int("not_reached" in toy)
                out[f"{name}_inner_failed_fit_toys"] += int(toy.get("toys_with_a_failed_fit", 0))
            item = next((x for x in res.get("assumption_ledger", []) if x.get("name") == "asymptotic-counts"), {})
            out[f"{name}_not_method_switched"] += int(item.get("method_switched_to") != "toy_cls")
            nb = (res.get("fit_diagnostics") or {}).get("nuisance_bound_minima") or {}
            out[f"{name}_inner_bound_minima"] += _bound_total(nb.get("toy", {}))
            out[f"{name}_observed_bound_runs"] += int(bool(nb.get("observed")))
    finally:
        for p in workdir.glob("*"):
            p.unlink()
        workdir.rmdir()
    return out


main = main_for(run)

if __name__ == "__main__":
    sys.exit(main())
