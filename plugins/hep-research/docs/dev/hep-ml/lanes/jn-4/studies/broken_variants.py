"""One defect at a time in a copy of the plugin; every one must be caught by the named tests, by a failed assertion or an error.
Usage: broken_variants.py PLUGIN_ROOT OUT.json [PART PARTS]"""
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

root, report_file = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
part, parts = (int(v) for v in sys.argv[3:5]) if len(sys.argv) > 3 else (0, 1)
SEARCH, COMPARE = "search_hyperparameters.py", "compare_model_runs.py"
RULES, UNIT = "test_search_hyperparameters.NumbersAndFolds", "test_compare_model_runs_test_sample"
BDT, REGRESSION, NETWORK = "test_join_search_bdt.ClassificationBdt", "test_join_search_bdt.RegressionBdt", "test_join_search_torch.ClassificationNetwork"
CONFIRM, FOLDS, INFLUENCE, CHUNKS = (f".test_{n}" for n in (
    "confirmation_with_the_scores_of_each_event", "folds_follow_the_record_of_the_manifest",
    "events_of_an_outer_fold_do_not_influence_its_search", "chunks_and_local_run_give_the_same_table"))
THREADS = "test_search_hyperparameters.SearchOfANetwork"
DEFECTS = [
    # changed lines
    ("resample refused", SEARCH, 'not in bdt_weights.POLICIES:', 'not in ("reject", "abs-train-signed-eval", "drop"):', BDT + FOLDS),
    ("policies not named in the message", SEARCH, 'negative_weights: {bdt_weights.policy_names()} (no default)', 'negative_weights (no default)', RULES),
    ("resample not offered for signed weights", SEARCH, 'Choose resample, abs-train', 'Choose abs-train', RULES),
    ("groups never the places", SEARCH, 'inside.sum() >= max(', 'False and inside.sum() >= max(', RULES),
    ("groups the places after one repetition", SEARCH, 'max(REPEATED_BY_GROUPS * shared.sum(), 1)', '1', RULES),
    ("groups the places without a repetition", SEARCH, 'max(REPEATED_BY_GROUPS * shared.sum(), 1)', '0', RULES),
    ("groups the places although values repeat inside them", SEARCH, ' and len(np.unique(value * (int(group.max()) + 1) + group)) == len(value):', ':', RULES),
    ("smaller limit taken", SEARCH, 'np.array([max(chance_of_both', 'np.array([min(chance_of_both', RULES),
    ("repetition inside the other table ignored", SEARCH, '((searched_times > 1) | (times - searched_times > 1))', '(searched_times > 1)', RULES),
    ("repetition inside the searched table ignored", SEARCH, '((searched_times > 1) | (times - searched_times > 1))', '(times - searched_times > 1)', RULES),
    ("old message on copies", SEARCH, 'Independent rows do not explain so many', 'Chance does not explain so many', RULES),
    ("no way out in the refusal", SEARCH, 'or with nested: true; contents are not compared there', 'elsewhere', RULES),
    ("test split not named as a way out", SEARCH, '"split_manifest, this sample as its test split, or with', '"', RULES),
    ("threads of a network not recorded", SEARCH, 'record["threads"] = f"OMP', '_ = f"OMP', THREADS),
    ("MKL threads not recorded", SEARCH, ", MKL {limits['MKL_NUM_THREADS']}", "", THREADS),
    ("failed trials count for the warning", SEARCH, ' and r["status"] == "ok"})', '})', RULES),
    ("empty split not named", SEARCH, 'if empty := report.get("empty_splits"):', 'if empty := []:', RULES),
    ("missing groups not named", SEARCH, 'if missing := coverage.get("missing_ids"):', 'if missing := []:', RULES),
    ("leaking group not named", SEARCH, 'if groups := report.get("group_leakage"):', 'if groups := {}:', RULES),
    ("shared event not named", SEARCH, 'if shared := report.get("overlaps_between_splits"):', 'if shared := {}:', RULES),
    ("error of the split check lost", SEARCH, '[str(report["error"])] if report.get("error") else []', '[]', RULES),
    ("another number of threads not noticed in run", SEARCH, '    if mixed := threads_warning(records):', '    if mixed := []:', THREADS),
    ("another number of threads not noticed in collect", SEARCH, ' + threads_warning(report["trials"])', '', THREADS),
    ("warning with one number of threads", SEARCH, 'if len(found) > 1 else []', 'if found else []', THREADS),
    ("equal results refused for another number of threads", SEARCH, 'not in ("seconds", "threads")', 'not in ("seconds",)', RULES),
    ("old message on fewer copies", SEARCH, 'This rule cannot tell "\n                       "them from values that repeat inside the tables, so the number', 'Chance can explain it, so the number"\n                       "', RULES),
    ("detectable effect not widened", SEARCH, 'widening * result["minimum_detectable_effect"]', 'result["minimum_detectable_effect"]', RULES),
    ("detectable effect at 5% at every level", COMPARE, 'detectable = half + _t_quantile(0.80, dof) * error', 'detectable = (_t_quantile(0.975, dof) + _t_quantile(0.80, dof)) * error', UNIT),
    ("detectable effect with 50 percent", COMPARE, 'detectable = half + _t_quantile(0.80, dof) * error', 'detectable = half', UNIT),
    ("level rounded in the verdict", COMPARE, "the {result['level'] * 100:g}% interval on", "the {result['level'] * 100:.0f}% interval on", UNIT),
    ("level rounded in the table", COMPARE, "{'g' if per_event else '.0f'}", ".0f", UNIT),
    ("5 percent in the text at every level", COMPARE, "100 * (1 - result['level']) if per_event else 5", "5", UNIT),
    ("level in the text of seed scores", COMPARE, "100 * (1 - result['level']) if per_event else 5", "100 * (1 - result['level'])", UNIT),
    # faults at the join
    ("outer fold inside the searched events", SEARCH, '(parts != n, parts == n) for n', '(everything, parts == n) for n', BDT + INFLUENCE),
    ("outer fold inside the searched events, folds", SEARCH, '(parts != n, parts == n) for n', '(everything, parts == n) for n', BDT + FOLDS),
    ("folds of a network by rows", SEARCH, 'rows].tolist() for part, rows in split.items()}', 'np.roll(rows, 1)].tolist() for part, rows in split.items()}', NETWORK + CONFIRM),
    ("absolute weights in the files of the comparison", SEARCH, '(("label", "y"), ("weight", "w"), ("group", "group"))}}\n', '(("label", "y"), ("weight", "w"), ("group", "group"))}}\n    columns["weight"] = abs(columns["weight"])\n', BDT + CONFIRM),
    ("no groups in the files of the comparison", SEARCH, '(("label", "y"), ("weight", "w"), ("group", "group"))}}\n', '(("label", "y"), ("weight", "w"))}}\n', REGRESSION + CONFIRM),
    ("labels of other events", SEARCH, '(("label", "y"), ("weight", "w"), ("group", "group"))}}\n', '(("label", "y"), ("weight", "w"), ("group", "group"))}}\n    columns["label"] = np.roll(columns["label"], 1)\n', BDT + CONFIRM),
    ("raw scores of the outer folds pooled", SEARCH, 'ranks(scores[n][r]["s"]) if pooled else', 'scores[n][r]["s"] if pooled else', BDT + CONFIRM),
    ("arms exchanged", SEARCH, 'target / "reference-events.npz", "--variant-events",\n                     target / "winner-events.npz"', 'target / "winner-events.npz", "--variant-events",\n                     target / "reference-events.npz"', REGRESSION + CONFIRM),
    ("chunk records shifted", SEARCH, 'planned = trials[chunk["start"]:chunk.get("stop")]', 'planned = trials[:chunk.get("stop") - chunk["start"]]', BDT + CHUNKS),
]

rows = []
with tempfile.TemporaryDirectory() as name:
    copy = Path(name) / "plugin"
    for folder in ("skills/hep-ml", "core", "contracts", "adapters", "tests/skills/hep_ml", "tests/adapters", ".claude-plugin"):
        if (root / folder).is_dir():
            shutil.copytree(root / folder, copy / folder, ignore=shutil.ignore_patterns("__pycache__"))
    for path in [*root.glob("tests/*.py"), *root.glob("tests/skills/*.py")]:
        shutil.copy(path, copy / path.relative_to(root))
    scripts = copy / "skills/hep-ml/scripts"
    sources = {s: (scripts / s).read_text() for s in (SEARCH, COMPARE)}

    def tests(*names):
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"tests.skills.hep_ml.{n}" for n in names)], cwd=copy,
                              capture_output=True, text=True, timeout=1500)
        return done.returncode, sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M))), "skipped" in done.stderr

    if part == 0:
        code, failed, skipped = tests(RULES, UNIT, BDT, REGRESSION, NETWORK)
        rows.append({"variant": "none (the scripts as they are)", "exit": code, "failed_tests": failed, "ok": code == 0 and not skipped})
    for title, script, correct, broken, target in DEFECTS[part::parts]:
        if sources[script].count(correct) != 1:
            rows.append({"variant": title, "ok": False, "problem": f"found {sources[script].count(correct)} times"})
            continue
        (scripts / script).write_text(sources[script].replace(correct, broken))
        code, failed, _ = tests(target)
        (scripts / script).write_text(sources[script])
        rows.append({"variant": title, "exit": code, "failed_tests": failed, "ok": code != 0 and bool(failed)})
report_file.write_text(json.dumps({"variants": len(rows) - (part == 0), "caught": sum(r["ok"] for r in rows[part == 0:]), "rows": rows}, indent=1))
print(json.dumps([r for r in rows if not r["ok"]], indent=1))
sys.exit(not all(r["ok"] for r in rows))
