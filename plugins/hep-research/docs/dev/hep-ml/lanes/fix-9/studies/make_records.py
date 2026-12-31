"""Domain models stored by the released 0.99.1 (commit 540a00a28), with its statuses and distances for some queries. SYNTHETIC.
usage: make_records.py PLUGIN_ROOT_OF_THE_RELEASE OUT"""
import json, sys
import numpy as np
sys.path.insert(0, sys.argv[1] + "/skills/hep-ml/scripts")
from check_surrogate_domain import DomainModel
rng = np.random.default_rng(20261230)
n, m = 80, 12
def shapes(n):
    a = rng.normal(0.3, 0.1, n)
    return a, a + rng.normal(0, 0.01, n)
a, b = shapes(n); c, d = shapes(m)
energy, more = rng.exponential(1.0, n) + 0.1, rng.exponential(1.0, m) + 0.1
half = m // 2
d[half:] = 0.6 - c[half:]                      # the relation of the shapes is broken in the second half
cases = {}
for name, unit in (("similar-spreads", 1.0), ("energy-in-small-units", 2e6)):
    cases[name] = (["energy", "a", "b"], np.c_[energy * unit, a, b], np.c_[more * unit, c, d])
cases["length-in-large-units"] = (["energy", "length"], np.c_[energy, 1e-15 * a], np.c_[more, np.where(np.arange(m) < half, 1e-15, 5e-13) * c])
out = {}
for name, (features, train, queries) in cases.items():
    model = DomainModel.fit(train, quantile=0.9, k=3, seed=1)
    rows = model.details(queries)
    stats = rows[0][2]
    out[name] = {"features": features, "training": train.tolist(), "fit": {"quantile": 0.9, "k": 3, "seed": 1}, "record": model.to_dict(), "queries": queries.tolist(), "statuses": [r[0] for r in rows],
                 **{k: stats[k].tolist() for k in ("mahalanobis", "knn", "residual")}}
    print(name, model.white.dropped, model.white.constant, [r[0] for r in rows])
json.dump({"made_with": "check_surrogate_domain.py of release 0.99.1; synthetic", "cases": out}, open(sys.argv[2], "w"), separators=(",", ":"))
