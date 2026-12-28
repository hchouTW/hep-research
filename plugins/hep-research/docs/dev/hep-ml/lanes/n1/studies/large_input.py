"""Time and peak memory of domain_shift_report.py for a large input (lane N1). SYNTHETIC. Run in plugins/hep-research.
1,000,000 ungrouped simulated rows and 100,000 data rows in 50 runs, 20 features; unit and spread weights, logistic and bdt."""
import json, os, resource, subprocess, sys, time
from pathlib import Path
import numpy as np
out, work = Path(sys.argv[1]), Path(os.environ["TMPDIR"])
rng, names, rows = np.random.default_rng(20261228), [f"x{i}" for i in range(20)], []
k = np.repeat(np.arange(50), 2000)
reference_rows, target_rows = rng.normal(0, np.sqrt(1.01), (1000000, 20)), rng.normal(size=(100000, 20)) + rng.normal(0, 0.1, (50, 20))[k]
reference_weights, target_weights = rng.lognormal(0, 0.5, len(reference_rows)), np.ones(len(target_rows))
np.savez(work / "r.npz", w=reference_weights, **dict(zip(names, reference_rows.T))); np.savez(work / "t.npz", run=k, w=target_weights, **dict(zip(names, target_rows.T)))
for label, extra in (("unit weights, logistic", []), ("spread weights, logistic", ["--weight-column", "w"]), ("unit weights, bdt", ["--classifier", "bdt"])):
    start = time.time()
    p = subprocess.Popen([sys.executable, "-B", "skills/hep-ml/scripts/domain_shift_report.py", "--reference", work / "r.npz",
                          "--target", work / "t.npz", "--target-group-column", "run", "--features", ",".join(names),
                          "--control-sample", "toy", "--status", "synthetic", *extra], stdout=subprocess.PIPE, text=True)
    text = p.stdout.read(); _, code, usage = os.wait4(p.pid, 0); r = json.loads(text)
    rows.append({"case": label, "wall_s": round(time.time() - start, 1), "cpu_s": round(usage.ru_utime + usage.ru_stime, 1),
                 "peak_mb": round(usage.ru_maxrss / 1024), "exit": os.waitstatus_to_exitcode(code), "status": r["status"],
                 "resamples": r["resamples"], "shift_detected": r["shift_detected"], "threads": os.environ.get("OMP_NUM_THREADS")})
    print(json.dumps(rows[-1]), flush=True)
(out / "large_input.json").write_text(json.dumps(rows, indent=1))
