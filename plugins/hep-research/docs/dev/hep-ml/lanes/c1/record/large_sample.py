#!/usr/bin/env python3
"""Time and peak memory of apply_bdt.py on a large sample (lane C1). Run in plugins/hep-research:
python3 docs/dev/hep-ml/lanes/c1/record/large_sample.py FOLDER ROWS
A run of 10 folds on 50,000 events of 20 features is made in FOLDER; ROWS new events are scored in chunks of 100,000 and
20,000 rows. Prints JSON; exit 1 when the chunk size changes the scores or the peak memory does not stay below 2 GB."""
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))
from tests.skills.hep_ml.test_apply_bdt import make_run  # noqa: E402


def main():
    folder, rows = Path(sys.argv[1]), int(sys.argv[2])
    rng = np.random.default_rng(1)
    names = [f"f{j}" for j in range(20)]
    x = rng.normal(size=(50_000, 20))
    label = (rng.random(50_000) < 1 / (1 + np.exp(-x[:, 0] - 0.5 * x[:, 1]))).astype(int)
    summary, problems = make_run(folder / "run", x, label, [str(i) for i in range(50_000)], [i % 10 for i in range(50_000)],
                                 method="event number mod 10", key_columns=["event"], key_forms=["integer"], depth=6, trees=300,
                                 features=names)
    assert problems == []
    events = folder / "events.csv"
    with open(events, "w") as handle:
        handle.write(",".join(["event", *names, "mass"]) + "\n")
        for first in range(0, rows, 50_000):
            block = rng.normal(size=(min(50_000, rows - first), 21))
            handle.writelines(f"{10 ** 9 + first + i}," + ",".join(map(repr, row)) + "\n" for i, row in enumerate(block.tolist()))
    found = []
    for chunk in (20_000, 100_000):
        start = time.time()
        res = subprocess.run([sys.executable, "-B", "skills/hep-ml/scripts/apply_bdt.py", "--run-summary", summary, "--events", events,
                              "--sample-kind", "simulation", "--keep-columns", "mass", "--status", "synthetic", "--chunk-rows", str(chunk),
                              "--threads", "4", "--out", folder / f"by_{chunk}.csv"], capture_output=True, text=True)
        assert res.returncode == 0, res.stdout + res.stderr
        report = json.loads(res.stdout)
        # ru_maxrss of the children is their maximum so far, so the small chunks come first
        found.append({"rows": rows, "features": 20, "folds": 10, "chunk_rows": chunk, "seconds": round(time.time() - start, 1),
                      "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024),
                      "scores_sha256": report["scores_sha256"], "domain": report["domain"]})
    print(json.dumps(found, indent=1))
    return int(found[0]["scores_sha256"] != found[1]["scores_sha256"] or found[-1]["peak_rss_mb"] > 2048)


if __name__ == "__main__":
    sys.exit(main())
