"""Break make_grouped_splits.py and check_split_integrity.py in one place each and list the tests that notice (W3).

Run in the plugin root: python3 docs/dev/hep-ml/lanes/o2/studies/broken_variants.py REPORT.json
Each variant is a copy of the scripts and assets in a temporary folder; the worktree is not changed.
"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path.cwd()
SPLIT, CHECK = "skills/hep-ml/scripts/make_grouped_splits.py", "skills/hep-ml/scripts/check_split_integrity.py"
RULES = "skills/hep-ml/assets/fold_rules.py"
MODULE = "tests.skills.hep_ml.test_make_grouped_splits_hash"
VARIANTS = {  # name: (file, text, replacement)
    "salt left out of the hash": (RULES, 'json.dumps(["group", salt, group])', 'json.dumps(["group", "", group])'),
    "cut at quantiles of the hash order": (
        SPLIT, "    for group in ordered:\n        out[split_by_hash(",
        "    ranked = sorted(ordered, key=lambda g: rules.group_fraction(g, salt))\n"
        "    place_of = {g: k / len(ranked) for k, g in enumerate(ranked)}\n"
        "    rules = type('Ranks', (), {'group_fraction': staticmethod(lambda g, s: place_of[g])}) if folds is None else rules\n"
        "    for group in ordered:\n        out[split_by_hash("),
    "extension splits all groups anew": (SPLIT, "        keys = [g for g in keys if g not in settled]",
                                         "        placed = {name: [] for name in placed}"),
    "group hashed before normalization": (SPLIT, "            group = normalize_key(row[columns[0]], case_sensitive)",
                                          "            group = str(row[columns[0]])"),
    "temporal extension by the last boundary only": (SPLIT, "out[begun[-1] if begun else next(iter(starts))]", "out[list(starts)[-1]]"),
    "changed group of an old row accepted": (SPLIT, "    if changed:\n", "    if False:\n"),
    "removed rows dropped silently": (SPLIT, "if removed and not drop_removed:", "if False:"),
    "default mode writes the record": (SPLIT, 'if mode == "hash" or old is not None:\n        manifest', 'if True:\n        manifest'),
    "refused CSV read without a warning": (SPLIT, "        warnings.append(f\"read with", "        print(f\"read with"),
    "scatter without the group sizes": (SPLIT, "sum(len(ids) ** 2 for ids in groups.values())", "total"),
    "empty record accepted": (CHECK, 'isinstance(payload.get("assignment", {}), (dict, type(None)))',
                              'isinstance(payload.get("assignment") or {}, dict)'),
    "folds extension ignores the rows already in each fold": (
        SPLIT, "    rows = [sum(len(groups[g]) for g in fold) for fold in folds]", "    rows = [0 for fold in folds]"),
    "strata extension splits the new groups by the fractions alone": (
        SPLIT, "        return _fill_up(order, groups, list(fractions), there)",
        "        if stratify_col and order:\n            part = _fill(order, groups, list(fractions))\n"
        "            return {n: [*there.get(n, ()), *part.get(n, ())] for n in there}\n"
        "        return _fill_up(order, groups, list(fractions), there)"),
    "fractions of the old record ignored": (SPLIT, "        if recorded != (None, None):\n            return", "        if False:\n            return"),
    "groups in a wrong split accepted": (CHECK, "        if by_rule != name:", "        if False:"),
    "unknown mode accepted": (CHECK, "    if mode not in ASSIGNMENT_MODES:", "    if False:"),
    "record checked with the case rule of the check": (CHECK, 'load_asset("fold_rules"), record["case_sensitive"]', 'load_asset("fold_rules"), False'),
    "abbreviation of --time-column lost": (SPLIT, '"--time-column", "--t", ', '"--time-column", '),
    "scatter warning at the wrong size": (SPLIT, "LARGE_SCATTER = 0.25", "LARGE_SCATTER = 0.5"),
}


def failing_tests(name, file, text, replacement):
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugin"
        for part in ("core", ".claude-plugin", "skills/hep-ml/scripts", "skills/hep-ml/assets", "tests/skills/hep_ml/fixtures/interfaces"):
            shutil.copytree(ROOT / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for path in (*ROOT.glob("tests/__init__.py"), *ROOT.glob("tests/skills/__init__.py"),
                     *ROOT.glob("tests/skills/hep_ml/__init__.py"), ROOT / "tests/skills/hep_ml/interface_checks.py",
                     ROOT / (MODULE.replace(".", "/") + ".py")):
            shutil.copy(path, copy / path.relative_to(ROOT))
        content = (copy / file).read_text(encoding="utf-8")
        if text and content.count(text) != 1:
            raise SystemExit(f"{name}: the text to replace occurs {content.count(text)} times")
        (copy / file).write_text(content.replace(text, replacement) if text else content, encoding="utf-8")
        run = subprocess.run([sys.executable, "-B", "-m", "unittest", MODULE], cwd=copy, capture_output=True, text=True)
    return sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", run.stderr, re.M))) or ([] if run.returncode == 0 else ["no result"])


def main():
    report = {"unbroken": failing_tests("unbroken", SPLIT, "", "")}
    report.update({name: failing_tests(name, *change) for name, change in VARIANTS.items()})
    Path(sys.argv[1]).write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0 if not report.pop("unbroken") and all(report.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
