"""Broken variants of the lines of hidden_groups_test and its use (unit FIX-2), and the tests that catch them. Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [THREADS]
The quick test class runs first; the class with the toys only for a variant that it does not catch."""
import re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root, work = Path(sys.argv[1]), Path(sys.argv[2])
VARIANTS = {
 "unchanged": ("MAX_PAIR_DRIVERS = 10", "MAX_PAIR_DRIVERS = 10"),
 "revert, distances": ("    if side:  # the draws know only", "    if False:  # the draws know only"),
 "revert, classifier": ("    if side:\n        # a higher score", "    if False:\n        # a higher score"),
 "only for a grouped target": ('None if several[0] == several[1] else "reference" if several[0] else "target"', '"target" if several[1] and not several[0] else None'),
 "also for two grouped samples": ("None if several[0] == several[1] else", "None if not any(several) else"),
 "a column of single rows counts as groups": ("k is not None and np.bincount(k).max() > 1", "k is not None"),
 "undecided distance counts as no shift": ("    elif missed:\n", "    elif False:\n"),
 "undecided classifier counts as no shift": ("    if missed:\n        return {**out, **result", "    if False:\n        return {**out, **result"),
 "p-value of the distance not raised": ('out["ks"], out["chi2"] = max(out["ks"], out["hidden"]), max(chi2_p, out["hidden"])', "pass"),
 "p-value of chi2 not raised": ('max(chi2_p, out["hidden"])', "chi2_p"),
 "p-value of the classifier raised only at its level": ('        result["p"] = max(result["p"], p_hidden)  #', '        result["p"] = max(result["p"], p_hidden if missed else 0.0)  #'),
 "period not checked": ("[max(p, hidden(rows)[0]) if p < level else p for", "[p for"),
 "directions of the score exchanged": ('1 if side == "reference" else -1)', '-1 if side == "reference" else 1)'),
 "no Bonferroni factor": ("len(sides) * len(cuts) * math.exp(-best)", "math.exp(-best)"),
 "rows count instead of groups": ("    n = int(codes.max()) + 1\n    size", "    codes = np.arange(len(x))\n    n = len(x)\n    size"),
 "law of the groups limited to the fractions seen": ("b_low, b_high = y - p[:, None], np.zeros(len(p)), 1 / p", "b_low, b_high = y - p[:, None], np.zeros(len(p)), 0.5 / p"),
 "single rows without error": ("falling = rows * (p - seen)", "falling = 1e9 * (p - seen)"),
 "single rows without their weights": ("rows = np.minimum(effective_groups(v), np.divide(", "rows = np.full(len(cuts), float(len(v))) + 0 * np.minimum(effective_groups(v), np.divide("),
 "variance of the weights not used": ("    rows = np.minimum(effective_groups(v), np.divide(", "    rows = effective_groups(v) + 0 * np.minimum(1.0, np.divide("),
 "heavy values without their own cuts": ("np.concatenate([deciles, heavy, heavy - 1])", "deciles"),
 "deciles also for few values": ("    if len(values) <= FEW_VALUES:\n        return values[:-1]\n", ""),
 "fractions of many groups rounded": ("part = np.divide(h - points[i][right - 1], width, out=np.ones(n), where=width > 0)", "part = np.ones(n)"),
 "undetectable loss not listed": ("(d <= limit or missed_by_chance(h, len(few[\"values\"])))", "d <= limit"),
 "no remark for an undecided distance": ("for f in (*drivers, *missed) if", "for f in drivers if"),
}
source = (root / "skills/hep-ml/scripts/domain_shift_report.py").read_text()


def one(item):
    k, (name, (old, changed)) = item
    if source.count(old) != 1:
        return f"BAD VARIANT {name}: {source.count(old)} matches"
    d = work / f"m{k}"
    for part in ("core", "contracts", "tests/skills/hep_ml", "skills/hep-ml/scripts"):
        shutil.copytree(root / part, d / part, ignore=shutil.ignore_patterns("fixtures", "__pycache__"))
    for p in ("tests", "tests/skills"):
        if (root / p / "__init__.py").exists():
            shutil.copy(root / p / "__init__.py", d / p)
    (d / "skills/hep-ml/scripts/domain_shift_report.py").write_text(source.replace(old, changed))
    hit, m = [], "tests.skills.hep_ml.test_domain_shift_verdict."
    for tests in (["GroupsInOneSample", "Verdict.test_missing_heavy_value_is_marked"], ["GroupsInOneSampleOracle"]):
        r = subprocess.run([sys.executable, "-B", "-m", "unittest", *(m + t for t in tests)], cwd=d, capture_output=True, text=True)
        hit += sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+) ", r.stderr, re.M)))
        if hit or not re.search(r"^Ran \d+", r.stderr, re.M):
            break
    shutil.rmtree(d)
    return f"{'caught  ' if hit else 'not caught'} {name}: {', '.join(hit) or r.stderr.strip()[-60:]}"


work.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as pool:
    for line in pool.map(one, enumerate(VARIANTS.items())):
        print(line, flush=True)
