"""Time and peak memory of train_bdt.py against the commit of S2 (join JN-7), alternating on one node. SYNTHETIC data.

Usage: speed.py S2_TREE CHANGED_TREE REPORT.json gate | memory

  gate    200,000 events without domain models at depths 4 (at least 2 times faster), 3 and 6; and the time of the domain models
  memory  5,000,000 events with default settings: at most 8 GB
"""
import json
import os
import statistics
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "f2"))
import measure_runs as measure  # noqa: E402

LIMIT_MB = 8e9 / 2 ** 20  # 8 GB, in the MiB of measure_runs.py


def pairs(sides, n, repetitions):
    """sides: name -> (tree, additions to the configuration). The first pair fills the file caches and is not counted."""
    with tempfile.TemporaryDirectory() as top:
        folder = Path(top)
        table = folder / "events.npz"
        measure.write_events(n, table)
        runs = {name: [] for name in sides}
        for number in range(repetitions + (repetitions > 1)):
            for name in list(sides)[::1 if number % 2 == 0 else -1]:
                tree, config = sides[name]
                (folder / "bdt.json").write_text(json.dumps({**measure.COMMON, **config}))
                runs[name].append(measure.one_run(tree, folder, table))
    counted = {name: part[1:] if repetitions > 1 else part for name, part in runs.items()}
    files = [{k: v for k, v in r["files"].items() if not k.startswith("domain_model")} for part in runs.values() for r in part]
    first, second = sides
    ratios = [a["seconds"] / b["seconds"] for a, b in zip(counted[first], counted[second])]
    return {"events": n, "same_files": all(f == files[0] for f in files), "times_faster": statistics.median(r["seconds"] for r in counted[first])
            / statistics.median(r["seconds"] for r in counted[second]), "times_faster_of_pairs": [min(ratios), max(ratios)],
            **{name: {key: [round(r[key], 3) for r in part] for key in ("seconds", "memory_mb", "processor_seconds")} for name, part in counted.items()}}


def main():
    of_s2, changed, report, what = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]), sys.argv[4]
    out = {"node": os.uname().nodename}
    if what == "gate":
        for depth in (4, 3, 6):
            config = {**measure.points(max_depth=[depth]), "domain_events": 0}
            out[f"depth {depth}"] = pairs({"s2": (of_s2, config), "changed": (changed, config)}, 200_000, 5)
        out["domain models"] = pairs({"with": (changed, {}), "without": (changed, {"domain_events": 0})}, 200_000, 5)
        out["domain models"]["seconds_for_the_fit"] = statistics.median(out["domain models"]["with"]["seconds"]) - statistics.median(
            out["domain models"]["without"]["seconds"])
        out["ok"] = out["depth 4"]["times_faster"] >= 2 and all(v["same_files"] for v in out.values() if isinstance(v, dict))
    else:
        out["memory"] = pairs({"s2": (of_s2, {}), "changed": (changed, {})}, 5_000_000, 1)
        out["ok"] = max(out["memory"]["changed"]["memory_mb"]) <= LIMIT_MB and out["memory"]["same_files"]
    report.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return int(not out["ok"])


if __name__ == "__main__":
    sys.exit(main())
