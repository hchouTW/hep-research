"""Broken variants of the lines of hidden_groups_test and its use (unit FIX-2, all rounds), and the tests that catch them. Usage: broken_variants.py PLUGIN_ROOT WORK_DIR [THREADS]
The quick test class runs first; the class with the toys only for a variant that it does not catch."""
import re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root, work = Path(sys.argv[1]), Path(sys.argv[2])
VARIANTS = {
 "unchanged": ("MAX_PAIR_DRIVERS = 10", "MAX_PAIR_DRIVERS = 10"),
 "revert, distances": ("    if side:\n        out.update(side=side", "    if False:\n        out.update(side=side"),
 "revert, classifier": ("    if side:\n        # a higher score", "    if False:\n        # a higher score"),
 "only for a grouped target": ('None if several[0] == several[1] else "reference" if several[0] else "target"', '"target" if several[1] and not several[0] else None'),
 "also for two grouped samples": ("None if several[0] == several[1] else", "None if not any(several) else"),
 "a column of single rows counts as groups": ("k is not None and np.bincount(k).max() > 1", "k is not None"),
 "undecided distance counts as no shift": ("    elif missed:\n", "    elif False:\n"),
 "undecided classifier counts as no shift": ("    if missed:\n        return {**out, **result", "    if False:\n        return {**out, **result"),
 "p-value of the distance not raised": ('out["ks"], out["chi2"] = max(out["ks"], out["hidden"]), max(chi2_p, out["hidden"])', "pass"),
 "p-value of chi2 not raised": ('max(chi2_p, out["hidden"])', "chi2_p"),
 "p-value of the classifier raised only at its level": ('        result["p"] = max(result["p"], p_hidden)  #', '        result["p"] = max(result["p"], p_hidden if missed else 0.0)  #'),
 "period not checked": ("[max(p, hidden(rows)[0]) if p < level and few(rows) else p for", "[p for"),
 "directions of the score exchanged": ('1 if side == "reference" else -1, others)', '-1 if side == "reference" else 1, others)'),
 "no Bonferroni factor": ("len(sides) * len(cuts) * math.exp(-best)", "math.exp(-best)"),
 "rows count instead of groups": ("    n = int(codes.max()) + 1\n    size = np", "    codes = np.arange(len(x))\n    n = len(x)\n    size = np"),
 "law of the groups limited to the fractions seen": ("b_low, b_high = y - p[:, None], np.zeros(len(p)), 1 / p", "b_low, b_high = y - p[:, None], np.zeros(len(p)), 0.5 / p"),
 "single rows without error": ("falling = rows * (p - seen)", "falling = 1e9 * (p - seen)"),
 "single rows without their weights": ("rows = np.minimum(effective_groups(v), np.divide(", "rows = np.full(len(cuts), float(len(v))) + 0 * np.minimum(effective_groups(v), np.divide("),
 "variance of the weights not used": ("    rows = np.minimum(effective_groups(v), np.divide(", "    rows = effective_groups(v) + 0 * np.minimum(1.0, np.divide("),
 "heavy values without their own cuts": ("np.concatenate([deciles, heavy, heavy - 1])", "deciles"),
 "deciles also for few values": ("    if len(values) <= FEW_VALUES:\n        return values[:-1]\n", ""),
 "fractions of many groups rounded": ("part = np.divide(h - points[i][right - 1], width, out=np.ones(n), where=width > 0)", "part = np.ones(n)"),
 "undetectable loss not listed": ("(d <= limit or missed_by_chance(h, len(few[\"values\"])))", "d <= limit"),
 # groups in both samples (round 2)
 "revert, two grouped samples": ("    ratio = effective_groups(wt, kt) / effective_groups(wr, kr)\n", "    ratio = 1.0\n"),
 "limit 3": ("RATIO_OF_GROUPS = 1.5", "RATIO_OF_GROUPS = 3"),
 "at every ratio": ("RATIO_OF_GROUPS = 1.5", "RATIO_OF_GROUPS = 1.0"),
 "only a reference with few groups": ('"target" if 1 / ratio >= RATIO_OF_GROUPS * (1 - 1e-9) else None', "None"),
 "only a target with few groups": ('return "reference" if ratio >= RATIO_OF_GROUPS * (1 - 1e-9) else "target"', 'return "target"'),
 "numbers of groups without weights": ("ratio = effective_groups(wt, kt) / effective_groups(wr, kr)", "ratio = (kt.max() + 1) / (kr.max() + 1)"),
 "rows of the many groups as single rows, distances": ("other_codes=None if grouped_side(kr, kt) else other[2])", "other_codes=None)"),
 "rows of the many groups as single rows, classifier": ("others = None if grouped_side(*labels) else others", "others = None"),
 "samples exchanged, distances": ('samples if few(rows) == "reference" else samples[::-1]', 'samples if few(rows) == "target" else samples[::-1]'),
 "period with the numbers of the whole samples": ("return side_with_few_groups(wr, kr, wt[rows], codes_of(rows), same_kind)", "return side_with_few_groups(wr, kr, wt, kt, same_kind)"),
 "slope of the other sample": ("falling = other[1].sum(axis=1) * c < groups * b", "falling = c < b"),
 "likelihood of the other sample left out": ("out[open_cuts] = value + other_value", "out[open_cuts] = value + (0 if other else other_value)"),
 "law of the other sample limited": ("_largest_likelihood(1 - other[0], other[1], 1 - p)", "_largest_likelihood(1 - other[0], other[1], np.minimum(1.0, 1.5 * (1 - p)))"),
 "groups without their weights": ("    if weighted:\n        share", "    if False:\n        share"),
 "variance of dependent weights not used": ("count = np.minimum(1.0, np.divide(alike, found, out=np.ones(len(cuts)), where=found > 0))[:, None] * share", "count = np.ones((len(cuts), 1)) * share"),
 "binned groups without their counts": ("np.bincount(right, count[i] * part, minlength=points.shape[1])", "np.bincount(right, part, minlength=points.shape[1])"),
 "other direction with the wrong fractions": ("(others if side == 1 else 1 - others, other_count)", "(others, other_count)"),
 "undetectable loss as beside single rows": ("        if many is None:\n", "        if True:\n"),
 # groups of different kinds (round 3)
 "kind not used": ("    if not same_kind and max(", "    if False and max("),
 "different kinds always": ("    if not same_kind and max(", "    if max("),
 "single rows of different kinds as groups": ("if not same_kind and max(np.bincount(kr).max(), np.bincount(kt).max()) > 1:", "if not same_kind:"),
 "kind not used for the distances": ("codes_of(rows), same_kind)", "codes_of(rows))"),
 "kind not handed to the bootstrap": ("level, row_rng, same_kind)", "level, row_rng)"),
 "kind not handed to the p-values": ("thr, needed, same_group_kind)", "thr, needed)"),
 "kind not used in the split test": ("side_with_few_groups(wr, labels[0], wt, labels[1], same_group_kind)", "side_with_few_groups(wr, labels[0], wt, labels[1])"),
 "undetectable loss without the kind": ("codes[1], same_group_kind)", "codes[1])"),
 "undetectable loss only for fewer target groups": (' or (few and not same_group_kind and not grouped_side(*codes))', ""),
 "text of the ratio for different kinds": ("    if many < few * RATIO_OF_GROUPS * (1 - 1e-9):", "    if False:"),
 "text for one sample in groups": ("if other_codes is None or grouped_side(codes, other_codes):", "if True:"),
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
    for tests in (["GroupsInOneSample", "UnequalNumbersOfGroups", "GroupsOfDifferentKinds", "Verdict.test_missing_heavy_value_is_marked"], ["GroupsInOneSampleOracle", "UnequalNumbersOfGroupsOracle", "GroupsOfDifferentKindsOracle"]):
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
