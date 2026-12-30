"""Local z of weak_supervision_tests.py for the same toy histograms with the fit code of one tree.
python compare_fit.py PLUGIN_ROOT OUT.json   ; then  python compare_fit.py --compare A.json B.json"""
import json
import math
import sys
import time

if sys.argv[1] == "--compare":
    import numpy as np
    a, b = (json.load(open(p)) for p in sys.argv[2:4])
    for key in a["z"]:
        x, y = (np.array([math.nan if v is None else v for v in d["z"][key]]) for d in (a, b))
        both = np.isfinite(x) & np.isfinite(y)
        print(key, "toys", len(x), "no result", int((~np.isfinite(x)).sum()), int((~np.isfinite(y)).sum()), "largest |dz| %.2g" % np.abs(x - y)[both].max(),
              "mean %.4f %.4f" % (x[both].mean(), y[both].mean()), "sd %.4f %.4f" % (x[both].std(), y[both].std()), "seconds %.0f %.0f" % (a["s"][key], b["s"][key]))
    sys.exit()
sys.path.insert(0, sys.argv[1])
import numpy as np  # noqa: E402
from core.stats import background_families as bf  # noqa: E402
out = {"z": {}, "s": {}}
edges = [-1.0 + i / 10 for i in range(9)] + [0.2 + i / 10 for i in range(9)]
edges = [e + 2.0 for e in edges]
for family, total in ((f, n) for f in sys.argv[3].split(",") for n in (150, 2000)):
    name, order = family.split(":")
    model = bf.Model({"family": name, "order": int(order)}, edges, 13.0 if name == "dijet" else None)
    model.signal = np.zeros(len(edges) - 1)
    model.signal[8] = 1.0
    rng, zs, t = np.random.default_rng(20261231), [], time.time()
    for _ in range(150):
        x = 1.0 + rng.exponential(1.5, 20 * total)
        counts = np.histogram(x[x < edges[-1]][:total], edges)[0].astype(float)
        no = bf.fit(model, counts)
        z = None
        if no["converged"]:
            free = bf.fit(model, counts, "free", [[*no["theta"], float(counts[8] - no["means"][8])]])
            if free["converged"]:
                z = math.copysign(math.sqrt(max(0.0, 2 * (no["nll"] - free["nll"]))), free["mu"])
        zs.append(z)
    out["z"][f"{family} {total}"], out["s"][f"{family} {total}"] = zs, time.time() - t
json.dump(out, open(sys.argv[2], "w"))
