"""Outputs of split_test and generative_report.py that FIX-5 must not change. SYNTHETIC. Run in plugins/hep-research, once per version, then compare the files:
  same_defaults.py SCRIPTS_FOLDER OUT_FILE"""
import json, sys
from pathlib import Path
import numpy as np
sys.dont_write_bytecode = True
sys.path[:0] = [str(Path.cwd()), sys.argv[1]]
import domain_shift_report as shift  # noqa: E402
import generative_report as report  # noqa: E402

out = {}
for j in range(240):
    rng = np.random.default_rng([20262700, j])
    runs = [(10, 50), (20, 40), (25, 25), (40, 10), (6, 40), (8, 300)][j % 6]
    sides = []
    for side, n in enumerate(runs):
        k = np.repeat(np.arange(n), rng.integers(20, 60, n))
        x = rng.normal(size=(len(k), 2)) + 0.3 * rng.normal(size=(n, 2))[k] + side * (j % 4) * 0.3
        x[:, 1] = np.where(j % 5 == 0, (rng.random(n) < 0.1)[k], x[:, 1])
        sides += [x, rng.exponential(size=len(k)) if j % 3 == 0 else np.ones(len(k)), None if j % 7 == side else k]
    for kind in (True, False):
        out[f"split {j} {kind}"] = shift.split_test(*sides, alpha=[0.05, 0.01, 0.001][j % 3], seed=j, classifier="bdt" if j % 8 == 7 else "logistic", same_group_kind=kind)
for j in range(24):
    rng = np.random.default_rng([20262701, j])
    names = [("run", "run"), None, ("run", None), ("run", "file")][j % 4]
    pair = []
    for side, n in enumerate((20, 60) if j % 8 < 4 else (40, 40)):
        k = np.repeat(np.arange(n), 30)
        group = k if names and names[side] else None
        energy = rng.uniform(1, 100, len(k))
        pair.append({"X": np.c_[rng.normal(size=len(k)) + 0.4 * side * (j % 3), rng.gamma(4, 1, len(k))], "conditions": {"energy": energy}, "groups": group, "labels": group})
    given = {"features": ["a", "b"], "conditions": [{"column": "energy", "edges": [1, 50, 100]}], "distortions": [{"kind": "shift", "feature": "a", "strength": 0.3}], "power_repeats": 20,
             **({} if names is None else {"group_column": dict(zip(("reference", "generated"), names))}), **({"same_group_kind": bool(j // 4 % 2)} if names == ("run", "file") else {})}
    status, found = report.compare(report.checked_config(given), *pair)
    out[f"report {j} {names}"] = [status, {k: v for k, v in found.items() if k != "same_group_kind"}]  # the new field
Path(sys.argv[2]).write_text(json.dumps(out, indent=0, default=str).replace("same_group_kind: true", "same_group_kind: null") + "\n")
print(len(out), "outputs of", shift.__file__, report.__file__)
