"""Deliberate faults in the code of lane B2: each one must make a test of the lane fail.

Usage: broken_variants.py PLUGIN_ROOT REPORT.json [JOBS]    (the tree is copied for every variant, never changed)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODULE = "tests.skills.hep_ml.test_bdt_folds_and_weights"
WEIGHTS, FOLDS = "bdt_weights.py", "bdt_folds.py"
VARIANTS = {
    "cells over all folds": (WEIGHTS, "rows = np.flatnonzero(mask & (y == cls))", "rows = np.flatnonzero(y == cls)"),
    "cells over training and validation": (WEIGHTS, '(("training", train), ("validation", validation))',
                                           '(("training", train | validation), ("validation", validation))'),
    "cells over both classes": (WEIGHTS, "rows = np.flatnonzero(mask & (y == cls))", "rows = np.flatnonzero(mask)"),
    "validation part not resampled": (WEIGHTS, '(("training", train), ("validation", validation))', '(("training", train),)'),
    "count of the older report": (WEIGHTS, 'left = [c for c in cells if c["n_negative_after"]]', 'left = [c for c in cells if c["cells_still_negative"]]'),
    "standard deviation of all events": (WEIGHTS, "known = values[train & ~lacking]", "known = values[~lacking]"),
    "scale multiplied": (WEIGHTS, "columns.append(values / scale[name])", "columns.append(values * scale[name])"),
    "no indicator": (WEIGHTS, 'lacking * float(declared[name]["indicator_distance"])', "lacking * 0.0"),
    "weights changed for later folds": (WEIGHTS, 'state["y"], signed.copy(), []', 'state["y"], signed, []'),
    "rounding errors refused": (WEIGHTS, "ROUNDING = 1e-12", "ROUNDING = 0.0"),
    "small negative weights set to zero": (WEIGHTS, "ROUNDING = 1e-12", "ROUNDING = 1.0"),
    "regression accepted": (WEIGHTS, 'if state["regression"]:\n        raise', "if False:\n        raise"),
    "negative weights kept": (WEIGHTS, "changed[rows], found = cell_resample(", "_, found = cell_resample("),
    "missing values accepted": (WEIGHTS, "if name not in declared and np.isnan(x[:, j]).any():", "if False:"),
    "salt of the validation ignored": (FOLDS, 'salt = manifest.salt or "validation"', 'salt = "validation"'),
    "validation number cut": (FOLDS, "max(least, round(fraction * len(members)))", "max(least, int(fraction * len(members)))"),
    "one common draw": (FOLDS, "within = bool(classes) and not", "within = False and not"),
    "groups in order of their text": (FOLDS, "key=lambda i: (fold_rules.group_hash(names[i], salt), names[i])", "key=lambda i: names[i]"),
    "validation from the test fold": (FOLDS, "rest = order[fold_of[order] != k]", "rest = order"),
    "test fold in training only": (FOLDS, "training = (fold != k) & ~validation", "training = (fold != k)"),
    "one group is enough": (FOLDS, "if count < 2 or lacks:", "if count < 1 or lacks:"),
    "a class may lack": (FOLDS, "if count < 2 or lacks:", "if count < 2:"),
    "events left out are counted": (FOLDS, ' & ~validation & state["used_in_training"]', " & ~validation"),
    "gaps accepted": (FOLDS, "if absent := present - known.keys():", "if (absent := present - known.keys()) and len(absent) > 5:"),
    "foreign ids accepted": (FOLDS, "if left := known.keys() - present:", "if (left := known.keys() - present) and len(left) > 5:"),
    "other groups accepted": (FOLDS, "if manifest.group_of[i] != g]:", "if False]:"),
    "leaks accepted": (FOLDS, "check(payload, strict=True, case_sensitive=self.case_sensitive)",
                       '{**check(payload, strict=True, case_sensitive=self.case_sensitive), "passed": True}'),
    "gaps in the groups accepted": (FOLDS, "check(payload, strict=True,", "check(payload, strict=False,"),
    "event in two groups accepted": (FOLDS, "if first.setdefault(key, g) != g:", "if False:"),
    "groups not recorded": (FOLDS, 'state.update(split_groups=groups, fold=fold', 'state.update(split_groups=state["event_keys"], fold=fold'),
    "record not copied": (FOLDS, "assignment=manifest.record,", "assignment=None,"),
    "manifest called a hash": (FOLDS, 'if manifest.by_hash else "manifest"', 'if True else "manifest"'),
    "case always folded": (FOLDS, "self.case_sensitive = any(t != t.casefold() for t in texts)", "self.case_sensitive = False"),
    "check without the case rule": (FOLDS, "source is not None and source.case_sensitive", "False"),
    "large single precision accepted": (FOLDS, "if (np.abs(numbers) >= limit).any():", "if info.nmant > 30 and (np.abs(numbers) >= limit).any():"),
    "large double precision accepted": (FOLDS, "if (np.abs(numbers) >= limit).any():", "if info.nmant < 30 and (np.abs(numbers) >= limit).any():"),
    "fractions of any type accepted": (FOLDS, "if any(str(np.dtype(kind).type(v)) != repr(v) for v in fractions):", "if False:"),
    "null hides single precision": (FOLDS, 'return "float32" if all(', 'return "float64" if all('),
    "spellings by 17 digits": (FOLDS, 'else f"{number:.14g}"', 'else f"{number:.17g}"'),
    "no comparison in single precision": (FOLDS, "if single != number and not", "if False and not"),
    "whole numbers not compared": (FOLDS, "return int(exact)", "return None"),
    "leading zeros are integers": (FOLDS, 'r"-?[1-9][0-9]*|0"', 'r"-?[0-9]+"'),
    "other bytes of the hash": (FOLDS, ".digest()[:8])", ".digest()[8:16])"),
    "text not escaped": (FOLDS, "json.encoder.encode_basestring_ascii", "json.encoder.encode_basestring"),
    "validation hash without its prefix": (FOLDS, '_hash("validation:" + key)', "_hash(key)"),
    "empty group is one group": (FOLDS, 'f"<null>:{i}" if e else g', '"none" if e else g'),
    "row numbers accepted": (FOLDS, 'if not cfg.get("id"):', "if False:"),
    "order of the columns ignored": (FOLDS, "and columns != manifest.columns:", "and False:"),
}


def main():
    root, report, jobs = Path(sys.argv[1]).resolve(), Path(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 4
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1"}

    def failing(item):
        name, (file, text, other) = item
        with tempfile.TemporaryDirectory() as top:
            copy = Path(top, "plugin")
            shutil.copytree(root, copy, ignore=lambda d, names: [n for n in names if n in ("docs", "examples", "evals", "__pycache__", "profiles")])
            if file:
                path = copy / "skills/hep-ml/assets" / file
                source = path.read_text(encoding="utf-8")
                if source.count(text) != 1:
                    return name, [f"the text occurs {source.count(text)} times"], False
                path.write_text(source.replace(text, other), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=copy, env=env, capture_output=True, text=True, timeout=1800)
        return name, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M))), done.returncode != 0
    with ThreadPoolExecutor(jobs) as pool:
        rows = list(pool.map(failing, [("unchanged", (None, None, None)), *VARIANTS.items()]))
    unchanged, *variants = rows
    missed = [name for name, tests, found in variants if not found or not tests]
    out = {"ok": not unchanged[2] and not missed, "unchanged_fails": unchanged[1], "variants": len(variants), "missed": missed,
           "found_by": {name: tests for name, tests, _ in variants}}
    report.write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))
    return 0 if out["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
