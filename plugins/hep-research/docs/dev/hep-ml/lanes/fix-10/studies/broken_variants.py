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
CHAIN = "test_train_classifier_tasks.DomainUnitsTests"
COMPARISON = "above[above] = values[above] > t[name] + single + double"
# name, file, text, text of the variant, tests
VARIANTS = [
    ("revert: no allowance for rounding", DOMAIN, COMPARISON, "pass", f"{ROUNDING} {CHAIN}"),
    ("no allowance for single precision", DOMAIN, COMPARISON, "above[above] = values[above] > t[name] + double", f"{ROUNDING} {CHAIN}"),
    ("no allowance for the sums in double precision", DOMAIN, COMPARISON, "above[above] = values[above] > t[name] + single", ROUNDING),
    ("every number counts as single precision", DOMAIN, "self.white.rounding(x, axes, _in_single(x))", "self.white.rounding(x, axes, np.ones(x.shape, dtype=bool))", ROUNDING),
    ("the text of a single-precision number is not recognized", DOMAIN, 'single[rest].astype("U32").astype(float) == x[rest]', "False", f"{ROUNDING} {CHAIN}"),
    ("half of the rounding", DOMAIN, "SINGLE = 2.0 ** -24", "SINGLE = 2.0 ** -25", ROUNDING),
    ("twice the rounding", DOMAIN, "SINGLE = 2.0 ** -24", "SINGLE = 2.0 ** -23", ROUNDING),
    ("the rounding of a whitened distance is not limited", DOMAIN, "single = np.minimum(single, LARGEST_SHIFT)", "pass", ROUNDING),
    ("the limits of train_bdt.py are raised twice", DOMAIN, "if not self.residual_floor:  # train_bdt.py raised", "if False:  # train_bdt.py raised", ROUNDING),
    ("the squares of the axes overflow", DOMAIN, "np.where(largest > 0, largest, 1.0), axis=1)", "1.0, axis=1) / np.where(largest[:, 0] > 0, largest[:, 0], 1.0)", UNITS),
    ("revert: one held-out group is taken", DOMAIN, "if n_groups < 2 or n_groups == len(unique):", "if False:", f"{GROUPS} {CHAIN}"),
    ("no group left for the fit", DOMAIN, "if n_groups < 2 or n_groups == len(unique):", "if n_groups < 2:", GROUPS),
    ("the checkpoint names rows only", RECORDS, "too few training rows or groups to calibrate", "too few training rows to calibrate", CHAIN),
]


def failed_tests(plugin: Path, change, tests: str) -> list[str]:
    """Names of the tests that fail in a copy with this change."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugins" / "hep-research"
        copy.mkdir(parents=True)
        for part in (".claude-plugin", "skills/hep-ml", "core", "contracts", "adapters/cr-propagation", "tests/skills/hep_ml"):
            shutil.copytree(plugin / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("tests/__init__.py", "tests/skills/__init__.py", "tests/skills/base.py"):
            if (plugin / name).exists():
                shutil.copy(plugin / name, copy / name)
        if change:
            path, old, broken = copy / change[0], change[1], change[2]
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise SystemExit(f"{change[0]} has no {old!r}")
            path.write_text(text.replace(old, broken), encoding="utf-8")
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
        every = " ".join(dict.fromkeys(word for v in VARIANTS for word in v[4].split()))
        found = failed_tests(args.plugin, None, every)
        good &= not found
        print(json.dumps({"variant": "none", "failed": found}), flush=True)
    for name, path, old, broken, tests in VARIANTS[part::parts]:
        found = failed_tests(args.plugin, (path, old, broken), tests)
        good &= bool(found) and found != ["(no result)"]
        print(json.dumps({"variant": name, "file": path, "failed": found}), flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
