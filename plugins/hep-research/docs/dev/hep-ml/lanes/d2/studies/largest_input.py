"""Time and peak memory of inference.py on large samples (reported only). Usage: largest_input.py PLUGIN_ROOT WORK_FOLDER OUT.json"""
import json
import resource
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

root, work, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), Path(sys.argv[3])
sys.path[:0] = [str(root), str(root / "skills/hep-ml/assets"), str(root / "skills/hep-ml/scripts")]
import torch  # noqa: E402
import training_data  # noqa: E402
import training_models  # noqa: E402

rng, results = np.random.default_rng(1), []
features = [f"x{j}" for j in range(10)]


def measure(name, config, table, rows, meta):
    network = training_models.build_model(config)
    torch.save({"model_state_dict": network.state_dict(), "metadata": {**meta, "model": config, "labels": ["b", "s"]}}, work / "m.pt")
    start = time.time()
    done = subprocess.run([sys.executable, "-B", str(root / "skills/hep-ml/assets/inference.py"), str(work / "m.pt"), "--input",
                           str(table), "--device", "cpu", "--sample-kind", "simulation", "--scored-sample", str(work / "s.csv")], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout[-500:] + done.stderr[-500:]
    results.append({"input": name, "rows": rows, "megabytes": round(table.stat().st_size / 1e6), "seconds": round(time.time() - start, 1),
                    "largest_child_peak_mb_so_far": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024),
                    "out_of_domain": json.loads(done.stdout)["n_out_of_domain"]})
    print(results[-1], flush=True)


reference = rng.normal(size=(5000, 10))
step = training_data.fit_standardization(reference, features)
domain = training_data.domain_record(reference, None, 0.99, 0)
sizes = {"csv": 200_000, "npz": 1_000_000}
for kind, rows in sizes.items():
    x = rng.normal(size=(rows, 10))
    table = work / f"table.{kind}"
    if kind == "csv":
        np.savetxt(table, np.c_[np.arange(rows), x], delimiter=",", header=",".join(["id", *features]), comments="", fmt=["%d"] + ["%.17g"] * 10)
    else:
        np.savez(table, id=np.arange(rows), **{f: x[:, j] for j, f in enumerate(features)})
    measure(f"table of 10 features, {kind}", {"type": "MLPClassifier", "input_dim": 10, "hidden_dim": 128, "num_classes": 1, "dropout": 0.0},
            table, rows, {"features": features, "preprocessing": [step], "training_domain": domain})
rows, width = 200_000, 64
mask = np.arange(width) < rng.integers(0, width + 1, rows)[:, None]
particles = {f"p{j}": rng.normal(size=(rows, width)) for j in range(4)}
np.savez(work / "sets.npz", id=np.arange(rows), real=mask, **particles)
names = ["multiplicity", "sum:p0", "max:p1"]
summary = training_data.summary_features(names, np.stack([v[:5000] for v in particles.values()], 2), mask[:5000], list(particles))
measure("sets of up to 64 particles with 4 features, npz, PFN",
        {"type": "PFN", "n_feat": 4, "hidden": 64, "latent": 64, "pool": "sum", "n_out": 1}, work / "sets.npz", rows,
        {"features": [], "preprocessing": [], "training_domain": training_data.domain_record(summary, None, 0.99, 0), "domain_features": names,
         "inputs": {"kind": "sets", "particle_features": list(particles), "mask": "real", "event_features": [], "max_particles": 64,
                    "truncated_fraction": 0.0}})
report_file.write_text(json.dumps(results, indent=1))
