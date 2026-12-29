#!/usr/bin/env python3
"""How often honest new time stamps are refused as noisy training names, and whether noisy training names are (card rows R5, R6).

Run in plugins/hep-research: python3 docs/dev/hep-ml/lanes/jn-1/studies/near_names.py REPORT.json [SEEDS] [PROCESSES]
Uses the classes of apply_bdt.py directly, in chunks as the tool does. All stamps are SYNTHETIC."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path("skills/hep-ml") / part) for part in ("scripts", "assets")]
import apply_bdt  # noqa: E402

PERIOD = 1e6
CASES = {  # name: (training stamps, stamps of the sample, structure, decimals)
    "uniform 1000/100000": (1000, 100_000, "uniform", 6), "uniform 1000/400000": (1000, 400_000, "uniform", 6),
    "uniform 5000/400000": (5000, 400_000, "uniform", 6), "milliseconds 1000/100000": (1000, 100_000, "uniform", 3),
    "spills 1000/400000": (1000, 400_000, "spills", 6), "bursts 100/100000": (100, 100_000, "bursts", 6),
    "bursts 300/300000": (300, 300_000, "bursts", 6)}  # few enough that the training rarely holds two events of one burst


def stamps(rng, count, structure, decimals):
    if structure == "bursts":  # each trigger is followed by further events, 0.1 ms apart on average
        starts = rng.uniform(0, PERIOD, count)
        sizes = rng.geometric(1 / 3, count)
        times = (np.repeat(starts, sizes) + rng.exponential(1e-4, sizes.sum()) * (rng.random(sizes.sum()) > 0.3))
        times = rng.permutation(times)[:count]
    else:
        times = rng.uniform(0, PERIOD, count)
        if structure == "spills":
            times = np.floor(times / 100) * 100 + (times % 100) / 20
    return np.round(1.7e9 + times, decimals)


def judge(training, sample):
    """(refused, near misses, expected by chance)"""
    known = apply_bdt.KnownTexts([apply_bdt.canonical_key(v) for v in training.tolist()], events=True)
    column = apply_bdt.NameColumn("stamp", apply_bdt.canonical_key, known)
    for first in range(0, len(sample), 100_000):
        column.check("events", sample[first:first + 100_000])
    near = known.near_misses()
    return (False, 0, 0.0) if near is None else (near["clear"], near["names"], near["by_chance"])


def one(job):
    name, seed = job
    count, size, structure, decimals = CASES[name]
    rng = np.random.default_rng([list(CASES).index(name), seed])
    both = np.unique(stamps(rng, count + size, structure, decimals))  # one process, divided at random
    order = rng.permutation(len(both))
    training, fresh = both[order[:count]], both[order[count:]]
    honest = judge(training, fresh)
    seconds = judge(training, np.floor(fresh))  # events of one second keep their rows
    step = np.diff(np.sort(training)).min()
    noisy = training + rng.uniform(0.3, 0.9, count) * 1e-3 * step * rng.choice([-1, 1], count)
    changed = noisy[noisy != training]
    record = {"case": name, "seed": seed, "step": float(step), "honest": honest, "seconds": seconds, "changed": len(changed)}
    if len(changed) == count:  # else the noise is below the resolution of the numbers
        record |= {"alone": judge(training, changed)[0], "among": judge(training, np.concatenate([fresh, changed]))[0],
                   "fifty": judge(training, changed[:50])[0]}
    return record


def main():
    seeds, processes = int(sys.argv[2]) if len(sys.argv) > 2 else 100, int(sys.argv[3]) if len(sys.argv) > 3 else 2
    with ProcessPoolExecutor(processes) as pool:
        records = list(pool.map(one, [(name, seed) for name in CASES for seed in range(seeds)]))
    summary, good = {}, True
    for name in CASES:
        rows = [r for r in records if r["case"] == name]
        judged = [r for r in rows if "alone" in r]
        summary[name] = {"samples": len(rows), "honest_refused": sum(r["honest"][0] for r in rows),
                         "seconds_refused": sum(r["seconds"][0] for r in rows),
                         "seconds_with_near_misses": sum(r["seconds"][1] > 0 for r in rows),
                         "honest_with_near_misses": sum(r["honest"][1] > 0 for r in rows),
                         "near_misses": sum(r["honest"][1] for r in rows), "expected": round(sum(r["honest"][2] for r in rows), 1),
                         "noise_above_resolution": len(judged), **{f"noisy_{k}_refused": sum(r[k] for r in judged) for k in ("alone", "among", "fifty")}}
        good &= max(summary[name]["honest_refused"], summary[name]["seconds_refused"]) <= seeds / 100 and all(r["alone"] and r["fifty"] and (r["among"] or name.startswith("bursts")) for r in judged)
        good &= not name.startswith("uniform") or summary[name]["honest_with_near_misses"] >= seeds / 20
        print(name, json.dumps(summary[name]), flush=True)
    Path(sys.argv[1]).write_text(json.dumps({"seeds": seeds, "summary": summary, "ok": bool(good), "records": records}, indent=1, default=float))
    return int(not good)


if __name__ == "__main__":
    sys.exit(main())
