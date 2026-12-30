"""Broken variants of FIX-5 and the tests that catch them. Usage: broken_variants.py PLUGIN_ROOT EMPTY_FOLDER [PARALLEL [NAME]]
Each variant replaces one piece of text in a copy; a variant that no test catches is a failure of this study."""
import json, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
G, C, T, T2 = "generative_report", "domain_shift_report", "check_training_inputs", "check_training_inputs, in the chain"
TESTS = {G: ("generative_report", ["names_of"]), C: ("domain_shift_verdict", ["dealt", "one_population", "which_condition", "flags_of_whole_runs", "draws_when", "perfect_deal", "different_size"]), T: ("check_training_inputs", ["split"]), T2: ("join_split_test", ["different_size"])}
FILE = {T2: T}
VARIANTS = [
    ("control", G, "", ""), ("control", C, "", ""), ("control", T, "", ""), ("control", T2, "", ""),
    ("option on by default", C, "same_group_kind=True, one_population=False) -> dict:", "same_group_kind=True, one_population=True) -> dict:"),
    ("two kinds accepted with one population", C, "if one_population and not same_group_kind:", "if False:"),
    ("option without an effect", C, "deal = (side and one_population and", "deal = (side and False and"),
    ("permutation without the option", C, "deal = (side and one_population and", "deal = (side and"),
    ("permutation at every ratio", C, "deal = (side and one_population and", "deal = (one_population and"),
    ("no limit for the number of groups", C, '<= MAX_DEALT_GROUPS and', '<= 10 ** 9 and'),
    ("limit for the groups one lower", C, '<= MAX_DEALT_GROUPS and', '< MAX_DEALT_GROUPS and'),
    ("no limit for the number of draws", C, " and 50 / alpha <= MAX_DEALS)", ")"),
    ("condition used is not named", C, '"permutation" if deal else "missed-groups"', '"permutation"'),
    ("named although not needed", C, "    if one_population and side:", "    if one_population:"),
    ("p-value of the permutation left out", C, '            result["p"] = max(result["p"], dealt[0])\n', ""),
    ("no rejection although the permutation rejects", C, '["rejects"] and result["p"] < alpha', '["rejects"] and False'),
    ("permutation without a say in the verdict", C, '["rejects"] and result["p"] < alpha', '["rejects"]'),
    ("critical AUC of the permutation left out", C, 'max(result["critical_auc"] or 0.0, dealt[1])', 'result["critical_auc"]'),
    ("ok although the test cannot reject", C, "    if ways <= 1 / alpha:\n        return None\n", ""),
    ("one way fewer is enough", C, "if ways <= 1 / alpha:", "if ways < 1 / alpha:"),
    ("reason of the few ways lost", C, "    if detail is None and dof <", "    if dof <"),
    ("weights scaled by sample", C, "np.concatenate([wr, wt])  # not scaled", "np.concatenate([wr / wr.sum(), wt / wt.sum()])  # not scaled"),
    ("weights ignored", C, "np.concatenate([wr, wt])  # not scaled", "np.ones(len(wr) + len(wt))  # not scaled"),
    ("ties not counted as half", C, "(np.cumsum(held) - held / 2)", "np.cumsum(held)"),
    ("groups of the wrong sample chosen as target", C, "(np.arange(n) >= n_r)", "(np.arange(n) < n_t)"),
    ("other number of groups dealt", C, "np.argpartition(place, n_t - 1, axis=1)[:, :n_t]", "np.argpartition(place, n_r - 1, axis=1)[:, :n_r]"),
    ("ties of the AUC not counted", C, "drawn >= observed - 1e-12", "drawn > observed + 1e-12"),
    ("one not added to the p-value", C, "return (1 + int(np.sum(drawn", "return (0 + int(np.sum(drawn"),
    ("critical AUC at the other end", C, "np.sort(drawn)[draws - 1 - allowed]", "np.sort(drawn)[allowed]"),
    ("fewer draws than the level needs", C, "max(MIN_RESAMPLES, math.ceil(50 / alpha))", "MIN_RESAMPLES"),
    ("fewer draws although the other tests reject", C, 'coarse=not result["rejects"])', "coarse=True)"),
    ("always all draws", C, 'coarse=not result["rejects"])', "coarse=False)"),
    ("fewer draws with few ways to deal", C, "if coarse and ways > 1000 / alpha else", "if coarse else"),
    ("a perfect deal among few draws ends the test", C, "        if critical < 1:\n            break\n", "        break\n"),
    ("place of the critical AUC below zero", C, "allowed = max(0, math.ceil(alpha * (1 + draws)) - 2)", "allowed = math.ceil(alpha * (1 + draws)) - 2"),
    ("number of draws not named", C, '        out["permutation_draws"] = None if dealt is None else dealt[2]\n', ""),
    ("ratio of the sizes not named", C, "    if ratio < NAMED_SIZE_RATIO * (1 - 1e-9):", "    if True:"),
    ("ratio of the sizes always named", C, "    if ratio < NAMED_SIZE_RATIO * (1 - 1e-9):", "    if False:"),
    ("larger side exchanged", C, "if size_r > size_t else", "if size_r < size_t else"),
    ("weights not in the sizes", C, "float(wt.sum() / (kt.max() + 1))", "float(len(wt) / (kt.max() + 1))"),
    ("note not in the finding", T2, 'if "group_size_note" in result else', "if False else"),
    ("caller does not use the option", T, ", one_population=True)", ")"),
    ("kind always one", G, 'config["same_group_kind"] = None in group or group[0] == group[1]', 'config["same_group_kind"] = True'),
    ("kind always two", G, 'config["same_group_kind"] = None in group or group[0] == group[1]', 'config["same_group_kind"] = False'),
    ("groups in one file taken for two kinds", G, "None in group or group[0]", "group[0]"),
    ("word of the user ignored", G, 'config["kind_from_names"] = config["same_group_kind"] is None', 'config["kind_from_names"] = True'),
    ("note although the user decided", G, ' and config["kind_from_names"]:', ":"),
    ("note for one name", G, "names_of_groups[0] != names_of_groups[1] and", ""),
    ("value not reported", G, '"same_group_kind": None if reference["groups"] is None or generated["groups"] is None else config["same_group_kind"]', '"same_group_kind": None'),
    ("value reported without groups", G, '"same_group_kind": None if reference["groups"] is None or generated["groups"] is None else', '"same_group_kind":'),
    ("numbers taken for true and false", G, 'if config["same_group_kind"] is not None and not isinstance(config["same_group_kind"], bool):', "if False:"),
]


def check(item):
    number, (name, script, piece, instead) = item
    copy = work / str(number)
    for part in ("core", "contracts", "skills/hep-ml", "tests/skills/hep_ml", "references", ".claude-plugin"):
        if (root / part).exists():
            shutil.copytree(root / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
    for package in ("tests/__init__.py", "tests/skills/__init__.py"):
        if (root / package).exists():
            shutil.copy(root / package, copy / package)
    path = copy / f"skills/hep-ml/scripts/{FILE.get(script, script)}.py"
    text = path.read_text()
    if piece and text.count(piece) != 1:
        return {"variant": name, "script": script, "error": f"text found {text.count(piece)} times"}
    path.write_text(text.replace(piece, instead) if piece else text)
    ran = subprocess.run([sys.executable, "-B", "-m", "unittest", f"tests.skills.hep_ml.test_{TESTS[script][0]}", *(a for k in TESTS[script][1] for a in ("-k", k))],
                         cwd=copy, capture_output=True, text=True, env={**os.environ, "OMP_NUM_THREADS": "1"})
    shutil.rmtree(copy)
    failed = sorted({line.split()[1] for line in ran.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
    return {"variant": name, "script": script, "as_wanted": (ran.returncode == 0) == (name == "control"), "failing_tests": failed, "last": ran.stderr.splitlines()[-1:]}


with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv) > 3 else 2) as pool:
    results = list(pool.map(check, ((n, v) for n, v in enumerate(VARIANTS) if len(sys.argv) < 5 or sys.argv[4] in v[0])))
print(json.dumps(results, indent=1))
sys.exit(not all(r.get("as_wanted") for r in results))
