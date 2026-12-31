"""Scatter of the hash split over many salts, and time and memory for a large table (acceptance row "Splits").

Run in the plugin root: python3 docs/dev/hep-ml/lanes/o2/studies/hash_scatter.py REPORT.json [--rows 1000000]
"""
import argparse
import json
import math
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd() / "skills/hep-ml/scripts"))
import make_grouped_splits  # noqa: E402

SALTS, GROUPS = 2000, 300
FRACTIONS = {"train": 0.6, "val": 0.2, "test": 0.2}


def pulls_of_fractions():
    """{split or fold: {"groups" or "rows": mean and rms of (achieved - requested) / expected standard deviation}}"""
    sizes = {f"run{g}": 1 + (g * g) % 37 for g in range(GROUPS)}
    rows, squares = sum(sizes.values()), sum(n * n for n in sizes.values())
    requests = [(None, FRACTIONS), (5, {f"fold{k}": 0.2 for k in range(5)})]
    found = {}
    for folds, wanted in requests:
        pulls = {(name, kind): [] for name in wanted for kind in ("groups", "rows")}
        for salt in range(SALTS):
            split = make_grouped_splits._by_hash(list(sizes), tuple(FRACTIONS.values()), folds, f"salt{salt}")
            for name, fraction in wanted.items():
                spread = math.sqrt(fraction * (1 - fraction))
                pulls[name, "groups"].append((len(split[name]) / GROUPS - fraction) / (spread / math.sqrt(GROUPS)))
                pulls[name, "rows"].append((sum(sizes[g] for g in split[name]) / rows - fraction) / (spread * math.sqrt(squares) / rows))
        for (name, kind), values in pulls.items():
            mean, rms = sum(values) / SALTS, math.sqrt(sum(v * v for v in values) / SALTS)
            found.setdefault(name, {})[kind] = {"mean": mean, "rms": rms}
    return found


def large_table(row_count):
    """Seconds and peak memory of the script for one CSV table; 20 rows per group."""
    with tempfile.TemporaryDirectory() as folder:
        table = Path(folder) / "rows.csv"
        with open(table, "w", encoding="utf-8") as handle:
            handle.write("event,run,label,pt,eta\n")
            handle.writelines(f"{k},{k // 20},{k % 2},{k * 0.25},{k * 0.5}\n" for k in range(row_count))
        call = [sys.executable, "-B", "skills/hep-ml/scripts/make_grouped_splits.py", str(table), "--id-column", "event",
                "--group-column", "run", "--label-column", "label", "--mode", "hash", "--out", str(Path(folder) / "splits.json")]
        start = time.perf_counter()
        code = subprocess.run(call, stdout=subprocess.DEVNULL).returncode
        return {"rows": row_count, "groups": row_count // 20, "exit_code": code, "seconds": round(time.perf_counter() - start, 1),
                "peak_memory_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report")
    parser.add_argument("--rows", type=int, default=1_000_000)
    args = parser.parse_args()
    pulls = pulls_of_fractions()
    worst_mean = max(abs(entry["mean"]) for kinds in pulls.values() for entry in kinds.values())
    worst_rms = max(abs(entry["rms"] - 1) for kinds in pulls.values() for entry in kinds.values())
    passed = worst_mean < 4 / math.sqrt(SALTS) and worst_rms < 0.06
    report = {"salts": SALTS, "groups": GROUPS, "pulls": pulls, "largest_mean": worst_mean, "limit_of_mean": 4 / math.sqrt(SALTS),
              "largest_rms_minus_1": worst_rms, "limit_of_rms": 0.06, "passed": passed, "large_table": large_table(args.rows)}
    Path(args.report).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0 if passed and report["large_table"]["exit_code"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
