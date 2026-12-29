"""Truth ensembles behind the closure gates of examples/trigger-collider-two-level: width and correlation of the pulls, coverage, the bias check, and
what the gate says of blocks of 200 replicas. No gate seed is used.

Usage: python3 trigger-collider-two-level_closure_ensembles.py [--parts N] [--processes 8]     all parts: about 3 minutes with 8 processes
Writes trigger-collider-two-level_closure_ensembles.json beside this file, or the numbers to the terminal with --parts (the first N parts of each kind)."""
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[5]
sys.path[:0] = [str(PLUGIN), str(PLUGIN / "examples" / "trigger-collider-two-level")]
import run  # noqa: E402
from tests.examples.trigger_closure import closure_gate  # noqa: E402

KINDS = {"nominal": (7_100_000, 1000, 50), "weak": (7_200_000, 80, 50), "strong": (7_300_000, 80, 25)}      # seed, parts, replicas in a part
BLOCK, DETAILED = 200, 10_000                       # replicas of a gate; first replicas that give widths and correlations


def part(task):
    kind, number = task
    seed, _, replicas = KINDS[kind]
    model = run.closure_model()
    coupling = 0.0 if kind == "nominal" else run.injection_strengths(model)[kind]["coupling"]
    found = run.estimate(run.closure_counts(np.random.default_rng([seed, number]), model, replicas, coupling))
    check = run.bias_check(model, found)
    return {**{k: found[k] for k in ("value", "low", "high")}, "flagged": check["flagged"], "z": check["relative_shift"] / check["uncertainty"]}


def summary(kind, rows, model):
    truth, sigma = model["truth"], model["sigma"]
    pulls = (rows["value"] - truth) / sigma
    blocks = [slice(i, i + BLOCK) for i in range(0, len(pulls) - BLOCK + 1, BLOCK)]
    gates = [closure_gate(rows["value"][b], truth, sigma, rows["low"][b], rows["high"][b]) for b in blocks]
    flags = [int(rows["flagged"][b].sum()) for b in blocks]
    first, bins = pulls[:DETAILED], len(truth)
    correlation = np.corrcoef(first.T)
    return {"seed": KINDS[kind][0], "replicas": len(pulls), "blocks": len(blocks), "blocks_that_pass_c5": sum(g["passed"] for g in gates),
            "blocks_that_fail_a_clause": {c: sum(not g["clauses"][c] for g in gates) for c in ("bias", "shape", "coverage")},
            "mean_pull_in_its_standard_deviations": float(np.mean([g["mean_pull"] for g in gates]) * np.sqrt(BLOCK * bins)),
            "coverage": float(((rows["low"] <= truth) & (truth <= rows["high"])).mean()),
            "flagged_share": float(rows["flagged"].mean()), "flagged_share_first_replicas": float(rows["flagged"][:DETAILED].mean()),
            "flags_in_a_block": {"smallest": min(flags, default=None), "largest": max(flags, default=None), "blocks_above_6": sum(f > 6 for f in flags)},
            "bias_check": {"mean": float(rows["z"].mean()), "width": float(rows["z"].std())},
            "first_replicas": {"replicas": len(first), "pull_mean": first.mean(axis=0).tolist(), "pull_width": first.std(axis=0, ddof=1).tolist(),
                               "width_of_mean_pull_times_sqrt_bins": float(first.mean(axis=1).std(ddof=1) * np.sqrt(bins)),
                               "largest_correlation": float(np.abs(correlation[np.triu_indices(bins, 1)]).max()),
                               "mean_correlation_of_a_bin_in_both_methods": float(np.diag(correlation, bins // 2).mean())}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--parts", type=int)
    parser.add_argument("--processes", type=int, default=8)
    args = parser.parse_args(argv)
    model, out = run.closure_model(), {}
    with ProcessPoolExecutor(args.processes) as pool:
        for kind, (_, parts, _) in KINDS.items():
            rows = list(pool.map(part, [(kind, i) for i in range(min(parts, args.parts or parts))]))
            out[kind] = summary(kind, {k: np.concatenate([r[k] for r in rows]) for k in rows[0]}, model)
    text = json.dumps(run.plain({"status": ["synthetic"], "strengths": run.injection_strengths(model), **out}, 6), indent=1) + "\n"
    if args.parts:
        print(text)
    else:
        Path(__file__).with_suffix(".json").write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
