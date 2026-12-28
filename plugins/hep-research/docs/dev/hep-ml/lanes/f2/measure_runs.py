"""Time and peak memory of a training, parent against changed code, alternating on one node. SYNTHETIC data.

Usage: measure_runs.py PARENT CHANGED REPORT.json EVENTS REPETITIONS [CASE ...]   (cases: see CASES; default all but the slow ones)

Both trees must lie on the same local disk. The first pair of each case fills the file caches and is not counted. Memory is the largest sum of
the resident memory of the process and its children, read every 20 ms, and not less than the peak that the kernel reports for the
process. The fold manifest, scores and models of both must be byte-identical.
"""
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import numpy as np

NAMES = [f"f{i}" for i in range(20)]
COMMON = {"features": NAMES, "label": "label", "weight": "w", "event_number": "event", "folds": 2, "backend": "xgboost", "objective": "auc",
          "n_threads": 2, "hyperparameters": {"max_depth": [4], "learning_rate": [0.1], "n_estimators": [100]}}


def points(**grid):
    return {"hyperparameters": {**COMMON["hyperparameters"], **grid}}


CASES = {"profile": (".npz", {}), "parquet": (".parquet", {}), "csv": (".csv", {}), "depth 3": (".npz", points(max_depth=[3])),
         "depth 6": (".npz", points(max_depth=[6])), "grid of 4": (".npz", points(max_depth=[3, 4], learning_rate=[0.05, 0.1])),
         "five folds": (".npz", {"folds": 5}), "five folds, grid of 4": (".npz", {"folds": 5, **points(max_depth=[3, 4], learning_rate=[0.05, 0.1])}),
         "all explained": (".npz", {"importance_events": "all"}), "sklearn": (".npz", {"backend": "sklearn"})}


def write_events(n, path):
    rng = np.random.default_rng(0)
    label = rng.integers(0, 2, n)
    table = {name: rng.normal(0.1 * label, 1) for name in NAMES}
    table.update(label=label, w=rng.uniform(0.5, 1.5, n), event=np.arange(n))
    if path.suffix == ".npz":
        np.savez(path, **table)
        return
    import pyarrow as pa
    if path.suffix == ".parquet":
        import pyarrow.parquet as parquet
        parquet.write_table(pa.table(table), path)
    else:
        import pyarrow.csv as csv
        csv.write_csv(pa.table(table), path)


def tree_memory(pid):
    """Resident memory of a process and its descendants, in MB."""
    total, waiting = 0, [pid]
    while waiting:
        p = waiting.pop()
        try:
            total += int(Path(f"/proc/{p}/statm").read_text().split()[1])
            for task in Path(f"/proc/{p}/task").iterdir():
                waiting += map(int, (task / "children").read_text().split())
        except (OSError, IndexError):
            continue
    return total * os.sysconf("SC_PAGE_SIZE") / 2 ** 20


def one_run(root, folder, table):
    shutil.rmtree(folder / "out", ignore_errors=True)
    start = time.perf_counter()
    with open(folder / "stdout", "w") as out, open(folder / "stderr", "w") as err:
        child = subprocess.Popen([sys.executable, "-B", str(root / "skills/hep-ml/scripts/train_bdt.py"), "--data", str(table), "--config",
                                  str(folder / "bdt.json"), "--negative-weights", "reject", "--out-dir", str(folder / "out")], stdout=out, stderr=err)
    peak, stop = [0.0], threading.Event()

    def watch():
        while not stop.wait(0.02):
            peak[0] = max(peak[0], tree_memory(child.pid))
    watcher = threading.Thread(target=watch)
    watcher.start()
    _, status, usage = os.wait4(child.pid, 0)
    seconds = time.perf_counter() - start
    child.returncode = status
    stop.set()
    watcher.join()
    if status:
        raise SystemExit(f"{root}: status {status}\n{(folder / 'stderr').read_text()[-2000:]}")
    files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((folder / "out").iterdir()) if p.name != "run_summary.json"}
    return {"seconds": seconds, "memory_mb": max(peak[0], usage.ru_maxrss / 1024), "processor_seconds": usage.ru_utime + usage.ru_stime,
            "files": files}


def main():
    roots = {"parent": Path(sys.argv[1]).resolve(), "changed": Path(sys.argv[2]).resolve()}
    n, repetitions, report = int(sys.argv[4]), int(sys.argv[5]), {"node": os.uname().nodename}
    for case in sys.argv[6:] or CASES:
        suffix, config = CASES[case]
        with tempfile.TemporaryDirectory() as top:
            folder, table = Path(top), Path(top) / f"events{suffix}"
            write_events(n, table)
            runs = {name: [] for name in roots}
            for number in range(repetitions + 1):
                for name in (("parent", "changed") if number % 2 == 0 else ("changed", "parent")):
                    known = "importance_events" not in config or name == "changed"
                    (folder / "bdt.json").write_text(json.dumps({**COMMON, **({k: v for k, v in config.items() if known or k != "importance_events"})}))
                    runs[name].append(one_run(roots[name], folder, table))
        same = all(r["files"] == runs["parent"][0]["files"] for part in runs.values() for r in part)
        rows = {name: {key: [round(r[key], 3) for r in part[1:]] for key in ("seconds", "memory_mb", "processor_seconds")} for name, part in runs.items()}
        pairs = [c / p for p, c in zip(rows["parent"]["seconds"], rows["changed"]["seconds"])]
        middle = {name: {key: statistics.median(values) for key, values in part.items()} for name, part in rows.items()}
        report[case] = {"events": n, "same_files": same, "time_ratio": middle["changed"]["seconds"] / middle["parent"]["seconds"],
                        "time_ratio_range_of_pairs": [min(pairs), max(pairs)],
                        "memory_ratio": middle["changed"]["memory_mb"] / middle["parent"]["memory_mb"], "medians": middle, "runs": rows}
        Path(sys.argv[3]).write_text(json.dumps(report, indent=1))
        print(json.dumps({case: {k: v for k, v in report[case].items() if k != "runs"}}), flush=True)
    return int(not all(r["same_files"] for r in report.values() if isinstance(r, dict)))


if __name__ == "__main__":
    sys.exit(main())
