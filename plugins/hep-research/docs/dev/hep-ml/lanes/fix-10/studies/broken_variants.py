"""Breaks each repair of FIX-10 on purpose, in a copy of the plugin, and runs the tests that must notice it.

python3 broken_variants.py PLUGIN_ROOT [--part K/N]    one line of JSON per variant; exit 1 when one is not noticed or a copy
without a change fails. All events are synthetic. Standard library only; the tests need PyTorch, XGBoost and SciPy.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DOMAIN, RECORDS = "skills/hep-ml/scripts/check_surrogate_domain.py", "skills/hep-ml/assets/training_data.py"
ROUNDING, GROUPS, UNITS = (f"test_check_surrogate_domain.{name}" for name in ("RoundingOfTheQueries", "FewGroups", "UnitsOfTheFeatures"))
CHAIN, TABLES = "test_train_classifier_tasks.DomainUnitsTests", "test_table_reader.TableReaderTests"
RELATION, DISTANCE = "above[above] = left > t[name] + double", "above[above] = values[above] > t[name] + np.minimum(single.sum(axis=1) + double, LARGEST_SHIFT)"
READER, SCORER = "skills/hep-ml/assets/table_reader.py", "skills/hep-ml/assets/inference.py"
# name, tests, changes: file, text, text of the variant
VARIANTS = [
    ("revert: no allowance for rounding", f"{ROUNDING} {CHAIN}", (DOMAIN, RELATION, "pass"), (DOMAIN, DISTANCE, "pass")),
    ("no allowance for single precision", f"{ROUNDING} {CHAIN}", (DOMAIN, "SINGLE = 2.0 ** -24", "SINGLE = 0.0")),
    ("no allowance for the sums in double precision", ROUNDING, (DOMAIN, "DOUBLE = 1e-14", "DOUBLE = 0.0")),
    ("every number counts as single precision", ROUNDING, (DOMAIN, "single = known[self.active] | (doubles @ self._members.T == 0)", "single = np.ones(doubles.shape[:1] + (len(parts),), dtype=bool)")),
    ("a number counts by itself, not with its relation", ROUNDING, (DOMAIN, "single = known[self.active] | (doubles @ self._members.T == 0)", "single = (known | seems)[:, self.active]")),
    ("all relations are one", ROUNDING, (DOMAIN, "relation = connected_components(np.abs(parts @ parts.T) > LINKED)[1]", "relation = connected_components(np.ones((len(parts), len(parts))))[1]")),
    ("the types of the columns are not used", f"{ROUNDING} {CHAIN}", (DOMAIN, "        elif len(stored) != self.d:", "        elif not (stored := [None] * self.d):")),
    ("whole-number types count as single precision", ROUNDING, (DOMAIN, " & ~whole)", ")")),
    ("inference.py does not pass the types on", CHAIN, (SCORER, 'DomainModel.from_dict(domain["model"]).classify(x, [(types or {}).get(name) for name in features])', 'DomainModel.from_dict(domain["model"]).classify(x)')),
    ("the reader names the type after the conversion", TABLES, (READER, "types.update({name: a.dtype for name, a in arrays.items()})", "types.update({name: dtype for name, a in arrays.items()})")),
    ("the text of a single-precision number is not recognized", f"{ROUNDING} {CHAIN}", (DOMAIN, 'single[rest].astype("U32").astype(float) == x[rest]', "False")),
    ("half of the rounding", ROUNDING, (DOMAIN, "SINGLE = 2.0 ** -24", "SINGLE = 2.0 ** -25")),
    ("twice the rounding", ROUNDING, (DOMAIN, "SINGLE = 2.0 ** -24", "SINGLE = 2.0 ** -23")),
    ("the rounding of a whitened distance is not limited", ROUNDING, (DOMAIN, DISTANCE, "above[above] = values[above] > t[name] + single.sum(axis=1) + double")),
    ("only the single part of a whitened distance is limited", ROUNDING, (DOMAIN, DISTANCE, "above[above] = values[above] > t[name] + np.minimum(single.sum(axis=1), LARGEST_SHIFT) + double")),
    ("the limits of train_bdt.py are raised twice", ROUNDING, (DOMAIN, "t[name] + (double if name == \"residual\" else np.minimum(double, LARGEST_SHIFT))", "t[name] + single.sum(axis=1) + double")),
    ("the squares of the axes overflow", UNITS, (DOMAIN, "np.where(largest > 0, largest, 1.0), axis=1)", "1.0, axis=1) / np.where(largest[:, 0] > 0, largest[:, 0], 1.0)")),
    ("revert: one held-out group is taken", f"{GROUPS} {CHAIN}", (DOMAIN, "if n_groups < 2 or n_groups == len(unique):", "if False:")),
    ("no group left for the fit", GROUPS, (DOMAIN, "if n_groups < 2 or n_groups == len(unique):", "if n_groups < 2:")),
    ("the checkpoint names rows only", CHAIN, (RECORDS, "too few training rows or groups to calibrate", "too few training rows to calibrate")),
    ("no warning for a record with ranges only", CHAIN, (RECORDS, '        return [f"the training domain is only the range', '        return [] and [f"the training domain is only the range')),
]


def failed_tests(plugin: Path, changes, tests: str) -> list[str]:
    """Names of the tests that fail in a copy with these changes."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugins" / "hep-research"
        copy.mkdir(parents=True)
        for part in (".claude-plugin", "skills/hep-ml", "core", "contracts", "adapters/cr-propagation", "tests/skills/hep_ml"):
            shutil.copytree(plugin / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("tests/__init__.py", "tests/skills/__init__.py", "tests/skills/base.py"):
            if (plugin / name).exists():
                shutil.copy(plugin / name, copy / name)
        for file, old, broken in changes:
            text = (copy / file).read_text(encoding="utf-8")
            if text.count(old) != 1:
                raise SystemExit(f"{file} has {text.count(old)} times {old!r}")
            (copy / file).write_text(text.replace(old, broken), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"tests.skills.hep_ml.{t}" for t in tests.split())], cwd=copy,
                              capture_output=True, text=True, timeout=1800)
        names = sorted({line.split()[1] for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
        return names or (["(no result)"] if done.returncode else [])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--part", default="0/1", help="K/N: every Nth variant from K on; part 0 also runs the copy without a change")
    args = parser.parse_args()
    part, parts = map(int, args.part.split("/"))
    good = True
    if part == 0:
        every = " ".join(dict.fromkeys(word for v in VARIANTS for word in v[1].split()))
        found = failed_tests(args.plugin, (), every)
        good &= not found
        print(json.dumps({"variant": "none", "failed": found}), flush=True)
    for name, tests, *changes in VARIANTS[part::parts]:
        found = failed_tests(args.plugin, changes, tests)
        good &= bool(found) and found != ["(no result)"]
        print(json.dumps({"variant": name, "file": changes[0][0], "failed": found}), flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
