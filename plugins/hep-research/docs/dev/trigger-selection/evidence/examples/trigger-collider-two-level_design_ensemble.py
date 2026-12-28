"""Ensemble of whole design studies behind E2 and E3 of examples/trigger-collider-two-level: the gain of the joint over the sequential design, the use of
the budgets, the optimism and the added path, for the seeds 7000000 to 7001999. No gate seed is used.

Usage, in steps of about 130 studies in 90 s with 8 processes:
  python3 trigger-collider-two-level_design_ensemble.py studies FILE --first 0 --count 130     one JSON line for each study, appended to FILE
  python3 trigger-collider-two-level_design_ensemble.py summary FILE                           writes the .json file beside this script

The optimizer's search for events that two samples share is left out here: it takes half of the time, and the samples are drawn independently."""
import argparse
import collections
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

PLUGIN = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(PLUGIN / "examples" / "trigger-collider-two-level"))
import run  # noqa: E402

SEED = 7_000_000
QUANTITIES = ("hlt bandwidth_Bps", "l1 rate_hz", "hlt rate_hz")


def largest_use(report):
    """Largest use of each allowed value (limit without headroom) over the pileup columns."""
    columns = run.budgets(report).values()
    return {q: max(c[q]["used"] / (c[q]["limit"] * (1.0 - c[q]["headroom"])) for c in columns) for q in QUANTITIES}


def study(number):
    run.optimizer.identify_events = lambda samples: []
    try:
        found = run.design_study(SEED + number)
    except RuntimeError as error:
        return {"study": number, "error": str(error)}
    joint, comparison, optimism = found["joint"], found["comparison"], found["report"]["optimism"]
    events, hlt = run.rate_events_of(found["samples"], "evaluation"), run.software_logic(joint["hlt_lepton"], joint["hlt_met"])
    reports = {"nominal": run.menu_rates(events, found["l1"], hlt)}
    reports |= {name: run.menu_rates({c: change(e) for c, e in events.items()}, found["l1"], hlt) for name, (_, change, _, _) in run.VARIATIONS.items()}
    out = {"study": number, "joint": list(joint.values()), "sequential": list(found["sequential"]["design"].values()), "gain": comparison["gain"],
           "paired_uncertainty": comparison["paired_uncertainty"], "sequential_significance": comparison["sequential"]["mean_significance"],
           "optimism": optimism["value"], "optimism_uncertainty": optimism["uncertainty"],
           "use": {name: {"holds": run.all_hold(r), **largest_use(r)} for name, r in reports.items()}}
    if number % 4 == 0:
        added = run.add_path(found)
        out["added_path_holds"] = added["added"] and added["budgets_hold"]
        out["smallest_relative_figure"] = min(v["relative_figure"] for v in run.vary(found))
    return out


def summary(rows):
    failed = [r for r in rows if "error" in r]
    rows = [r for r in rows if "error" not in r]
    column = {k: np.array([r[k] for r in rows]) for k in ("gain", "paired_uncertainty", "sequential_significance", "optimism", "optimism_uncertainty")}
    gain, paired = column["gain"], column["paired_uncertainty"]
    equal = paired == 0.0
    pairs = collections.defaultdict(list)
    for r in rows:
        pairs[str(r["joint"]) + " against " + str(r["sequential"])].append((r["gain"], r["paired_uncertainty"]))
    frequent = max(pairs, key=lambda k: len(pairs[k]))
    chosen = np.array(pairs[frequent])
    added = [r for r in rows if "added_path_holds" in r]
    return {"status": ["synthetic"], "seeds": [SEED, SEED + len(rows) + len(failed) - 1], "studies": len(rows), "studies_without_result": failed,
            "gain": {"mean": gain.mean(), "spread": gain.std(), "relative_mean": (gain / column["sequential_significance"]).mean(),
                     "quantiles": dict(zip(("0.025", "0.16", "0.5", "0.84", "0.975"), np.quantile(gain, [0.025, 0.16, 0.5, 0.84, 0.975]))),
                     "share_of_same_design": np.mean([r["joint"] == r["sequential"] for r in rows]),
                     "share_with_gain_and_uncertainty_zero": (equal & (gain == 0.0)).mean(),
                     "others": {"mean": gain[~equal].mean(), "spread": gain[~equal].std(), "mean_paired_uncertainty": paired[~equal].mean(),
                                "smallest_in_paired_uncertainties": (gain[~equal] / paired[~equal]).min()},
                     "studies_that_fail_e2": int((gain < -2.6 * paired - 1e-9).sum())},
            "most_frequent_pair": {"designs": frequent, "studies": len(chosen), "spread_of_gain": chosen[:, 0].std(ddof=1),
                                   "mean_paired_uncertainty": chosen[:, 1].mean()},
            "optimism": {"mean": column["optimism"].mean(), "spread": column["optimism"].std(), "mean_uncertainty": column["optimism_uncertainty"].mean()},
            "budgets": {name: {"share_that_holds": np.mean([r["use"][name]["holds"] for r in rows]),
                               **{f"largest use of {q}": max(r["use"][name][q] for r in rows) for q in QUANTITIES}} for name in rows[0]["use"]},
            "added_path": {"studies": len(added), "holds": sum(r["added_path_holds"] for r in added),
                           "smallest_relative_figure_in_a_variation": min(r["smallest_relative_figure"] for r in added)}}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("studies", "summary"))
    parser.add_argument("file", type=Path)
    parser.add_argument("--first", type=int, default=0)
    parser.add_argument("--count", type=int, default=130)
    parser.add_argument("--processes", type=int, default=8)
    args = parser.parse_args(argv)
    if args.step == "studies":
        with ProcessPoolExecutor(args.processes) as pool, args.file.open("a", encoding="utf-8") as lines:
            for row in pool.map(study, range(args.first, args.first + args.count)):
                lines.write(json.dumps(run.plain(row, 12)) + "\n")
        return 0
    rows = [json.loads(line) for line in args.file.read_text(encoding="utf-8").splitlines()]
    Path(__file__).with_suffix(".json").write_text(json.dumps(run.plain(summary(rows), 6), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
