"""Rows C1 to C3 of the card: inference.py of the parent commit against the one of the lane, on checkpoints of the present trainer.
Usage: compare_with_parent.py PLUGIN_ROOT PARENT_COMMIT WORK_FOLDER OUT.json"""
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

root, parent, work, report_file = Path(sys.argv[1]).resolve(), sys.argv[2], Path(sys.argv[3]), Path(sys.argv[4])
assets = root / "skills" / "hep-ml" / "assets"
old_script = work / "skills" / "hep-ml" / "assets" / "inference.py"


def call(script, *arguments):
    done = subprocess.run([sys.executable, "-B", str(script), *map(str, arguments)], capture_output=True, text=True)
    return done.returncode, done.stdout, done.stderr


def largest_difference(first, second, columns):
    pairs = [(a[c], b[c]) for a, b in zip(first, second, strict=True) for c in columns]
    if any((a is None) != (b is None) for a, b in pairs):
        return float("inf")
    return max(abs(a - b) for a, b in pairs if a is not None)


archive = subprocess.run(["git", "-C", str(root), "archive", parent, "skills/hep-ml", "core", "contracts"], capture_output=True, check=True)
subprocess.run(["tar", "-x", "-C", str(work)], input=archive.stdout, check=True)
cases = []
for classes in (2, 4):
    run = work / f"run{classes}"
    code, _, err = call(assets / "train_classifier.py", "--epochs", 3, "--num-classes", classes,
                        "--input-dim", 6, "--output-dir", run, "--seed", 5)
    assert code == 0, err
    checkpoint = next(run.rglob("best.pt"))
    for rows in (4000, 20000):
        rng = np.random.default_rng(rows + classes)
        x = rng.normal(0, 1.4, (rows, 6))
        x[rng.integers(0, rows, 40), rng.integers(0, 6, 40)] = np.nan
        table = work / f"in{classes}-{rows}.csv"
        with open(table, "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["id", *(f"x{j:02d}" for j in range(6))])
            writer.writerows([f"e{i}", *map(repr, row)] for i, row in enumerate(x.tolist()))
        maps = {None: None} if classes > 2 else {
            None: None, "temperature": {"temperature": 1.8}, "platt": {"a": 0.7, "b": -0.4},
            "isotonic": {"x": [0.0, 0.2, 0.5, 1.0], "y": [0.0, 0.1, 0.6, 1.0]}}
        for method, params in maps.items():
            options = []
            if method:
                (work / "cal.json").write_text(json.dumps({"calibration": {"method": method, "params": params},
                                                           "prior_shift": {"prior_ratio_change": 1.3}}))
                options = ["--calibration", work / "cal.json"]
            found = [call(s, checkpoint, "--input", table, "--device", "cpu", *options, *label)
                     for label in (("--status", "synthetic"), ()) for s in (old_script, assets / "inference.py")]
            assert [f[0] for f in found] == [0] * 4, found
            before, after, before_default, after_default = (json.loads(f[1]) for f in found)
            scores = [c for c in before["rows"][0] if c.startswith("score")]
            rest = [[{k: v for k, v in r.items() if k not in scores} for r in one["rows"]] for one in (before, after)]
            difference = largest_difference(before["rows"], after["rows"], scores)
            limit = 0.0 if rows <= 4096 and not method else 1e-6
            changed = [k for k in before if k not in ("rows", "calibration") and before[k] != after.get(k)]
            # without a label the rows count as data: one more warning (no region declared), nothing else may change
            added = [w for w in after_default["warnings"] if w not in before_default["warnings"]]
            default_ok = after_default["rows"] == after["rows"] and before_default["rows"] == before["rows"] and \
                len(added) == 1 and "--region" in added[0] and \
                [k for k in before if k not in ("rows", "calibration") and before_default[k] != after_default.get(k)] == ["warnings"] and \
                [w for w in after_default["warnings"] if w not in added] == before_default["warnings"]
            cases.append({"default_label_adds_only_the_region_warning": default_ok,
                          "classes": classes, "rows": rows, "calibration": method, "largest_difference": difference, "limit": limit,
                          "other_columns_equal": rest[0] == rest[1], "out_of_domain": before["n_out_of_domain"],
                          "changed_summary_fields": changed,
                          "ok": difference <= limit and rest[0] == rest[1] and not changed and default_ok and before["n_non_finite"] > 0})
report_file.write_text(json.dumps({"parent": parent, "cases": cases, "ok": all(c["ok"] for c in cases)}, indent=1))
print(report_file.read_text())
sys.exit(not all(c["ok"] for c in cases))
