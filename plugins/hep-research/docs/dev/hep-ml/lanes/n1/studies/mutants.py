"""Broken variants of domain_shift_report.py (lane N1): which tests catch each. Usage: mutants.py PLUGIN_ROOT WORK_DIR [THREADS [TEXT IN THE NAME]]"""
import re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
root, work = Path(sys.argv[1]), Path(sys.argv[2])
MUTANTS = {
 "N1 revert: no products of pairs": ("return [(i, j) for i in range(n_features) for j in range(i + 1, n_features)]", "return []"),
 "N1 degrees of freedom from the total number of groups": ("dof = sum(variances) ** 2 / sum(v ** 2 / f for v, f in zip(variances, freedom))", "dof = sum(groups) - 2"),
 "N1 variance from rows, not groups": ("g = np.unique(codes, return_inverse=True)[1].ravel()", "g = np.arange(len(codes))"),
 "N1 variance without n / (n - 1)": ("* (n - 1) / n\n        variances", "\n        variances"),
 "N1 ties do not count half": ("return (cumulative[low] + cumulative[high]) / (2 * cumulative[-1])", "return cumulative[low] / cumulative[-1]"),
 "N1 shared groups drawn separately": ("held[in_both] = side", "held[in_both] = halves(len(side))"),
 "N1 zero variance not handled": ("if sum(variances) == 0:", "if False:"),
 "N1 no smallest number of groups": ("MIN_GROUPS = 8", "MIN_GROUPS = 2"),
 "N1 pairs dropped silently above 50 features": ("            return None\n        return [(i", "            return []\n        return [(i"),
 "N1 a test that did not run counts as no shift": ("else None if not_run else False", "else False"),
 "N1 each test at the full alpha": ("share = alpha / 2 ", "share = alpha "),
 "N1 fit accepted without convergence": ("        beta, score, value = beta + size * step, score + size * move, reached\n    return None", "        beta, score, value = beta + size * step, score + size * move, reached\n    return beta"),
 "N2 revert: row-level p-values on grouped data": ('ks.update(p=drawn["ks"], cells', 'ks.update(cells'),
 "N2 resamples not centred": ("* (left_out - left_out.mean(axis=0))", "* left_out"),
 "R1 variance without leaving the group out": ("/ w.sum() / (1 - share)\n", "/ w.sum()\n"),
 "R1 bootstrap without leaving the group out": ("* self.observed) / (1 - share)", "* self.observed)"),
 "R1 bootstrap without the chi2 factor": ("return draws * np.sqrt(self.freedom / self.rng.chisquare(self.freedom, size=(m, 1)))", "return draws"),
 "R1 minimum counts labels": ("return effective_groups(w, codes) >= MIN_GROUPS * (1 - 1e-9)", "return len(w if codes is None else np.unique(codes)) >= MIN_GROUPS"),
 "R3 single rows beside groups not checked": ('((("reference", wr, kr), ("target", wt, kt)), dof_needed)', '([t for t in (("reference", wr, kr), ("target", wt, kt)) if not resamples or t[2] is not None], dof_needed)'),
 "R3 single rows without groups not checked": ('((("reference", wr, kr), ("target", wt, kt)), dof_needed)', '((("reference", wr, kr), ("target", wt, kt)) if resamples else (), dof_needed)'),
 "R3 single rows not checked for the classifier": ('(("reference", wr, None if gr is None else kr), ("target", wt, None if gt is None else kt)), 0)', '[t for t in (("reference", wr, gr if gr is None else kr), ("target", wt, gt if gt is None else kt)) if t[2] is not None], 0)'),
 "R3 distances without the row-level test": ("    if row_rng is not None:", "    if False:"),
 "R4 row-level reference from the Kolmogorov distribution": ('ks.update(p=drawn["ks"], cells=drawn["cells"], critical_d=drawn["critical_d"])', 'ks.update(p=max(drawn["ks"], ks["p"]), cells=drawn["cells"], critical_d=max(drawn["critical_d"], ks["critical_d"]))'),
 "R4 p-value cut off at the level": ("            distances[i] = tuple(map(max, distances[i], by_rows))", "            distances[i] = (max(distances[i][0], min(by_rows[0], level)), max(distances[i][1], by_rows[1]))"),
 "R4 only one sample drawn on the row level": ("draw_reference(m) - draw_target(m)", "draw_reference(m) - 0 * draw_target(m)"),
 "R4 each sample drawn from its own fractions": ("draw_reference, draw_target = drawing(", "pooled = np.bincount(*[samples[1][0], samples[1][1]], minlength=len(pooled)) / samples[1][1].sum()\n    draw_reference, draw_target = drawing("),
 "R4 weights taken as independent of the feature": ("    if (w == w[0]).all():\n        return pooled, pooled / n\n", "    if True:\n        return pooled, pooled / n\n"),
 "R4 weights of a missing value not taken from the other sample": ("np.maximum(other, 1.0)", "1.0"),
 "R4 squares of the weights no lower limit": ("np.maximum(squares, pooled * np.where(own > 0, own, np.maximum(other, 1.0)) / n)", "pooled * np.where(own > 0, own, np.maximum(other, 1.0)) / n"),
 "R4 variance from the pooled fractions only": ("    variance = np.maximum(squares, pooled * np.where(own > 0, own, np.maximum(other, 1.0)) / n)\n    return np.maximum(content, pooled), variance / (variance.sum() * n)", "    return pooled, pooled * np.where(own > 0, own, np.maximum(other, 1.0)) / n"),
 "R4 row-level draws skipped always": ("if limit[0] <= distances[i][0] and limit[1] <= distances[i][1]:", "if True:"),
 "R4 rare cells merged": ("    if len(content) <= MAX_ROW_CELLS:", "    if len(content) <= 2:"),
 "R4 ties without groups left to the asymptotic p-value": ("if not (grouped or short) and rows.max()", "if False and rows.max()"),
 "R4 number of values without its critical distance": ("if h > 0 and d <= limit])", "if h > 0])"),
 "R4 constant feature with a critical distance": ("        if len(values) == 1:", "        if False:"),
 "R4 rank-sum test without the weights of the score": ("float(cell_spread(*sample, *other, content / content.sum())[1] @ square)", "float(content @ square / content.sum() / effective_groups(sample[1]))"),
 "R4 effective training rows not explained": ("for name, rows in out[\"n_eff_train_rows_per_sample\"].items() if rows <", "for name, rows in () if rows <"),
 "R5 absent values never marked": ("    if not found or not all(", "    if True or not all("),
 "R5 absent values marked with equal weights": ("        if w.max() <= w.min() * (1 + 1e-9):", "        if False:"),
 "R5 every gap of a sample counts as absent": ("< math.log(level / (len(own) + 1)))[place]", "<= 0)[place]"),
 "R5 absent values marked when the shift stays without them": ('["d"] <= critical_d else None', '["d"] <= 2 else None'),
 "R5 remark not in the block": ('        result["remark"] = out["remark"]', "        pass"),
 "R5 loss of a value taken as its fraction": ("out.append(h * max(below, rest - below) / rest if rest > 0 else 1.0)", "out.append(h)"),
 "R5 few_values with limits when nothing ran": ("if few and not short and limit is not None:", "if few and limit is not None:"),
 "R5 deciding p-value always the asymptotic one": ('"ks.p" if ks["p_ties"] is None else "ks.p_ties"', '"ks.p"'),
 "R4 period of weight zero": ("            if not wt[m].sum() > 0:", "            if False:"),
 "R3 classifier without the rank-sum test": ("    if critical_rows is not None:", "    if False:"),
 "R3 training rows not effective": ("name: effective_groups(w[~held]) if", "name: float((~held).sum()) if"),
 "R1 degrees of freedom from labels": ("freedom.append(_variance_dof(share))", "freedom.append(n - 1)"),
 "R1 small sample hidden by a large one": ("].items() if rows < n_columns * (1 - 1e-9)]", "].items() if rows < 0]"),
 "R1 nan accepted as a label": ('in ("", "nan") for v', 'in ("",) for v'),
 "R2 minimum degrees of freedom of the distances not applied": ("    if dof < dof_needed * (1 - 1e-9):", "    if False:"),
 "R2 minimum degrees of freedom of the classifier not applied": ("    if dof < needed * (1 - 1e-9):", "    if False:"),
 "R2 unreachable critical distance counts as run": ("    if blind and not short:", "    if False:"),
 "R2 unreachable critical AUC counts as run": ('result["critical_auc"] >= 1:', "False:"),
 "R2 critical distance one draw off": ("[-1 - allowed])", "[-2 - allowed])"),
 "R2 power of 50% in the rule": ("POWER = 0.95", "POWER = 0.5"),
 "R2 no remark beside an open verdict": ('if args.outcome == "no-shift" and', "if False and"),
 "N2 normal draws without the squared weights": ("np.sqrt(np.bincount(cells, w ** 2, minlength=n_cells))", "np.sqrt(np.bincount(cells, w, minlength=n_cells))"),
 "N2 rows resampled instead of groups": ("            n = int(codes.max()) + 1\n            if n", "            codes = np.arange(len(cells))\n            n = int(codes.max()) + 1\n            if n"),
 "N2 reference taken as fixed": ("moved = ref.deviations(m)", "moved = 0 * ref.deviations(m)"),
 "N2 number of resamples not checked": ("if resamples is not None and resamples < fewest:", "if False:"),
 "N2 period with few groups gets a p-value": (" and not _shortage(v, wt[m], None if kt is None else kt[m], dof_needed)]", "]"),
}
ONLY = sys.argv[4] if len(sys.argv) > 4 else ""
MUTANTS = {k: v for k, v in MUTANTS.items() if ONLY in k}
source = (root / "skills/hep-ml/scripts/domain_shift_report.py").read_text()
def one(item):
    k, (name, (old, changed)) = item
    if source.count(old) != 1:
        return f"BAD MUTANT {name}: {source.count(old)} matches"
    d = work / f"m{k}"
    for part in ("core", "contracts", "tests/skills/hep_ml", "skills/hep-ml/scripts"):
        shutil.copytree(root / part, d / part, ignore=shutil.ignore_patterns("fixtures", "__pycache__"))
    for p in ("tests", "tests/skills"):
        if (root / p / "__init__.py").exists(): shutil.copy(root / p / "__init__.py", d / p)
    (d / "skills/hep-ml/scripts/domain_shift_report.py").write_text(source.replace(old, changed).replace("def _enough_groups(w, codes=None) -> bool:\n", "def _enough_groups(w, codes=None) -> bool:\n    import numpy as np\n"))
    r = subprocess.run([sys.executable, "-B", "-m", "unittest", "tests.skills.hep_ml.test_domain_shift_verdict"], cwd=d, capture_output=True, text=True)
    hit = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+) ", r.stderr, re.M)))
    shutil.rmtree(d)
    return f"{'killed  ' if hit else 'SURVIVED'} {name}: {', '.join(hit) or r.stderr[-200:]}"
work.mkdir(parents=True, exist_ok=True)
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as pool:
    for line in pool.map(one, enumerate({"unchanged": ("MAX_PAIR_DRIVERS = 10", "MAX_PAIR_DRIVERS = 10"), **MUTANTS}.items())): print(line, flush=True)
