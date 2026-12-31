"""Size of the per-event interval with 2 and 3 seeds. SYNTHETIC, reported only, asked for by review 1 (N3-R1-4).
Usage: few_seeds.py; reads HEPML_TASK, HEPML_NTASKS, HEPML_OUT; few_seeds.py add OUT sums. 2,000 toys per case, base seed 20261229."""
import glob, json, math, os, sys
if sys.argv[1:2] == ["add"]:
    tot = {}
    for f in glob.glob(sys.argv[2] + "/few.*.json"):
        for k, (n, h) in json.load(open(f)).items(): t = tot.setdefault(k, [0, 0]); t[0] += n; t[1] += h
    for k, (n, h) in sorted(tot.items()): print(f"{k:45s} {h:4d}/{n} {h/n:.4f} +- {math.sqrt(h/n*(1-h/n)/n):.4f}")
    sys.exit()
from pathlib import Path
import numpy as np
sys.path.insert(0, "skills/hep-ml/scripts")
import compare_model_runs as cmr
CASES = [(a, b, r) for a, b in ((2, 2), (3, 3), (2, 10)) for r in (3, 1, 0.5, 0.3, 0.15)]
SLOPE = math.exp(-0.25) / math.sqrt(2 * math.pi) / math.sqrt(2); STANDARD_ERROR = 0.01483; y = np.arange(2000) % 2; res = {}
jobs = [(c, i) for i in range(2000) for c in range(len(CASES))]
for c, i in jobs[int(os.environ["HEPML_TASK"])::int(os.environ["HEPML_NTASKS"])]:
    a, b, ratio = CASES[c]; rng = np.random.default_rng(np.random.SeedSequence([20261229, c, i]))
    tau = STANDARD_ERROR / ratio / math.sqrt(1 / a + 1 / b) / SLOPE; arms = []                                  # seed SE = SE / ratio
    for n in (a, b):
        z = rng.normal(size=2000); d = {"id": np.arange(2000), "label": y}
        d.update({f"score_{s}": z + y * (1 + rng.normal(0, tau)) for s in range(n)}); arms.append(d)
    r = cmr.compare_events(cmr.check_events(arms[0], "baseline", "auc"), cmr.check_events(arms[1], "variant", "auc"), "auc", resamples=500)
    t = res.setdefault(f"seeds {a} and {b}, {'paired' if a == b else 'unpaired'}, ratio {ratio}", [0, 0]); t[0] += 1; t[1] += bool(r["interval_excludes_zero"])
Path(os.environ["HEPML_OUT"], f"few.{os.environ['HEPML_TASK']}.json").write_text(json.dumps(res))
