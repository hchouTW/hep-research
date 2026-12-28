"""Every field that the parent's calibration.py writes for two classes must come back unchanged (card, row C1).
Usage: compare_with_parent.py PLUGIN_ROOT PARENT_COMMIT FOLDER OUT.json"""
import csv
import itertools
import json
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

root, parent, folder, report_file = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]).resolve(), Path(sys.argv[4])
script = "skills/hep-ml/assets/calibration.py"
old = folder / "parent" / script
old.parent.mkdir(parents=True, exist_ok=True)
old.write_text(subprocess.run(["git", "show", f"{parent}:./{script}"], cwd=root, capture_output=True, text=True, check=True).stdout)
if not (folder / "parent" / "core").exists():
    (folder / "parent" / "core").symlink_to(root / "core")


def write(name, seed, prior, signed, as_json, first):
    rng = np.random.default_rng(seed)
    y = (rng.random(6000) < 0.4).astype(int)
    z = 2.5 * (1.2 * (rng.normal(size=y.size) + 1.2 * y) - 0.72) + math.log(prior / (1 - prior))
    w = np.where(y == 1, prior / 0.4, (1 - prior) / 0.6) * (np.where(rng.random(y.size) < 0.1, -1, 1) if signed else rng.lognormal(0, 0.3, y.size))
    p = 1 / (1 + np.exp(-z))
    columns = {"id": [f"e{first + i}" for i in range(y.size)], "label": y.tolist(), "score": p.tolist(), "weight": w.tolist()}
    path = folder / f"{name}.{'json' if as_json else 'csv'}"
    if as_json:
        path.write_text(json.dumps(columns))
    else:
        with open(path, "w", newline="") as handle:
            csv.writer(handle).writerows([list(columns), *zip(*columns.values())])
    return path


def separated(name, seed, distance, events, kind, first):
    """Row S7: classes far apart, scores that are exactly 0 or 1, and few events; unit weights."""
    rng = np.random.default_rng([seed, events])
    y = np.repeat([0, 1], events)
    z = rng.normal(size=y.size) + distance * (y - 0.5)
    p = 1 / (1 + np.exp(-z)) if kind == "logistic" else np.clip(0.5 + z / 2, 0, 1) if kind == "saturated" else np.round(1 / (1 + np.exp(-3 * z)), 2)
    path = folder / f"{name}.csv"
    with open(path, "w", newline="") as handle:
        csv.writer(handle).writerows([["id", "label", "score"], *([f"e{first + i}", int(a), float(b)] for i, (a, b) in enumerate(zip(y, p)))])
    return path


def differences(before, now, where=""):
    if isinstance(before, dict) and isinstance(now, dict):
        return [d for k in before for d in (differences(before[k], now[k], f"{where}/{k}") if k in now else [f"{where}/{k} is gone"])]
    if isinstance(before, list) and isinstance(now, list) and len(before) == len(now):
        return [d for i, (a, b) in enumerate(zip(before, now)) for d in differences(a, b, f"{where}/{i}")]
    return [] if type(before) is type(now) and before == now else [f"{where}: {str(before)[:60]} -> {str(now)[:60]}"]


rows = []
for prior, signed, as_json in itertools.product((0.5, 0.05, 1e-3), (False, True), (False, True)):
    files = write("val", 1, prior, signed, as_json, 0), write("test", 2, prior, signed, as_json, 6000)
    for method, options in itertools.product(("temperature", "platt", "isotonic"), (
            [], ["--binning", "equal-mass", "--bins", "8"], ["--prior-ratio-change", "0.3"], ["--score-kind", "logit"],
            ["--binn", "equal-mass", "--iso", "merge", "--p", "2", "--mod", "sha256:1"])):
        answers = []
        for tool in (old, root / script):
            done = subprocess.run([sys.executable, "-B", str(tool), "--fit", str(files[0]), "--eval", str(files[1]), "--id", "id",
                                   "--method", method, *options], capture_output=True, text=True)
            answers.append((done.returncode, json.loads(done.stdout)))
        (code, before), (now_code, now) = answers
        found = differences(before, now)
        # below a prior of 1 % the outcome may rest on the log-odds
        expected = [d for d in found if prior < 0.01 and d.startswith(("/calibration/outcome", "/calibration/validation", "/calibration/warnings"))]
        rows.append({"prior": prior, "signed": signed, "json": as_json, "method": method, "options": options, "exit": [code, now_code],
                     "new_fields": sorted(set(now) - set(before)), "allowed_differences": expected,
                     "differences": [d for d in found if d not in expected], "ok": code == now_code and found == expected})
for kind, distance, events, seed in itertools.product(("logistic", "saturated", "rounded"), (0, 3, 6, 12, 60), (3, 40, 1000), (1, 2)):
    files = separated("val", 2 * seed, distance, events, kind, 0), separated("test", 2 * seed + 1, distance, events, kind, 2 * events)
    for method in ("temperature", "platt", "isotonic"):
        answers = [subprocess.run([sys.executable, "-B", str(tool), "--fit", str(files[0]), "--eval", str(files[1]), "--id-col", "id", "--method",
                                   method], capture_output=True, text=True) for tool in (old, root / script)]
        codes = [a.returncode for a in answers]
        found = differences(*(json.loads(a.stdout) for a in answers)) if codes == [0, 0] else []
        rows.append({"kind": kind, "distance": distance, "events": events, "seed": seed, "method": method, "exit": codes, "differences": found,
                     "ok": codes[0] == codes[1] and not found})
report_file.write_text(json.dumps({"parent": parent, "cases": len(rows), "ok": all(r["ok"] for r in rows), "rows": rows}, indent=1))
print(len(rows), "cases;", sum(r["exit"][0] == 0 for r in rows), "with exit 0; not ok:", [r for r in rows if not r["ok"]][:5])
sys.exit(not all(r["ok"] for r in rows))
