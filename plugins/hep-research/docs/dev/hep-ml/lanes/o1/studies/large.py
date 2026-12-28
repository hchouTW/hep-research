"""Time and peak memory of the checks and of the reader for 1,000,000 rows (card row C2). Usage: large.py OUT_DIR
Each measurement runs in a process of its own, so that the peak memory belongs to it."""
import json
import os
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

STUDIES = Path(__file__).resolve().parent
sys.path.insert(0, str(STUDIES))
import toys  # noqa: E402

ROWS, FEATURES = 1_000_000, 20
ONLY = {"check-features": ("--skip", "sentinels,constant,keys,duplicates,permuted,split")}
OPTIONS = (*toys.BASE, "--split-column", "part", "--status", "synthetic")


def write_tables(folder):
    import pyarrow as pa
    import pyarrow.parquet as pq
    import uproot
    rng = np.random.default_rng(toys.BASE_SEED)
    columns = toys.runs_table(rng, 1000, ROWS // 1000, 0.3, np.full(1000, -1), n_features=FEATURES)
    columns["part"] = toys.split_by_run(rng, columns)
    np.savez(folder / "large.npz", **columns)
    narrow = {k: columns[k] for k in ("id", "run", "label", "x0", "x1")}
    np.savez(folder / "narrow.npz", **narrow)
    pq.write_table(pa.table(narrow), folder / "narrow.parquet")
    with uproot.recreate(folder / "narrow.root") as file:
        file.mktree("events", {k: v.dtype for k, v in narrow.items()}).extend(narrow)
    with open(folder / "narrow.csv", "w") as handle:
        handle.write(",".join(narrow) + "\n")
        handle.writelines(",".join(map(repr, row)) + "\n" for row in zip(*(v.tolist() for v in narrow.values())))


def measure(kind, path):
    start = time.perf_counter()
    if kind.startswith("check"):
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            toys.load_split_test(folder)
            sys.stdout = open(os.devnull, "w")
            start, code = time.perf_counter(), toys.tool.main(["--events", path, *OPTIONS, *ONLY.get(kind, ())])
            sys.stdout = sys.__stdout__
        found = {"exit_code": code}
    else:
        rows = 0
        for chunk in toys.tool.table_reader.iter_table(path, as_stored=("id", "run"), chunk_rows={"whole": None, "chunks": 100_000, "small-chunks": 1000}[kind]):
            rows += len(chunk["x0"])
        found = {"rows": rows}
    print(json.dumps({"kind": kind, "file": Path(path).name, **found, "seconds": round(time.perf_counter() - start, 1),
                      "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024}))


if __name__ == "__main__":
    if len(sys.argv) == 3:
        measure(*sys.argv[1:])
    else:
        with tempfile.TemporaryDirectory(dir=os.environ.get("TMPDIR")) as folder:
            subprocess.run([sys.executable, "-c", "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import large; "
                            "large.write_tables(pathlib.Path(sys.argv[2]))", str(STUDIES), folder], check=True)
            wanted = [("check", "large.npz"), ("check-features", "large.npz"), ("small-chunks", "narrow.root")] + [(k, f"narrow.{s}") for s in ("csv", "npz", "parquet", "root") for k in ("whole", "chunks")]
            lines = [subprocess.run([sys.executable, __file__, kind, str(Path(folder) / name)], capture_output=True, text=True, check=True).stdout
                     for kind, name in wanted]
        (Path(sys.argv[1]) / "large.json").write_text(json.dumps([json.loads(line) for line in lines], indent=1))
        print("".join(lines))
