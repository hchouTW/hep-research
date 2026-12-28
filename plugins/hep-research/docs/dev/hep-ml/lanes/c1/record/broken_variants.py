#!/usr/bin/env python3
"""Broken variants of apply_bdt.py and the tests that must catch them (W3 of lane C1).

Run in plugins/hep-research: python3 docs/dev/hep-ml/lanes/c1/record/broken_variants.py FOLDER [K/N]
Each variant is one replacement in a copy of the plugin parts that the tests need, made in FOLDER. Prints one line per variant.
Exit 0 when every variant is caught by the named test and the unchanged copy passes all of them.
"""
import shutil
import subprocess
import sys
from pathlib import Path

RULES = "tests.skills.hep_ml.test_apply_bdt.RuleTests."
REAL = "tests.skills.hep_ml.test_apply_bdt.RealRunTests."
ARGUMENTS = "tests.skills.hep_ml.test_apply_bdt.ArgumentTests."
VARIANTS = [
    ("unchanged", "", "", ""),
    ("average as default", '"fold_rule": "own-fold", "on', '"fold_rule": "average", "on',
     REAL + "test_training_sample_gets_its_out_of_fold_scores"),
    ("method derived again from the new sample", "run.k, run.key_forms, run.method)", "run.k)", RULES + "test_text_keys_of_the_run_stay_text"),
    ("all trees instead of the recorded number", "iteration_range=(0, run.rounds[k])", "iteration_range=(0, 0)",
     REAL + "test_training_sample_gets_its_out_of_fold_scores"),
    ("best_iteration of an older run ignored", "n if b is None else int(b) + 1", "n",
     REAL + "test_training_sample_gets_its_out_of_fold_scores"),
    ("no hash check", 'if digest(b"".join(contents)) == expected:', "if True:", RULES + "test_moved_and_changed_files"),
    ("average of simulated training events allowed", 'args.sample_kind == "simulation" and self.training_events:', "False:",
     RULES + "test_training_events_and_the_average"),
    ("average of data allowed for any run", 'training.sample_kind != "simulation":', "False:",
     RULES + "test_average_of_data_needs_a_run_trained_on_simulation"),
    ("a data event is taken for the simulated one with its number", 'args.sample_kind == "simulation" and self.training_events:',
     "self.training_events:", RULES + "test_training_events_and_the_average"),
    ("fallback on the group instead of the event key", "for key, k in zip(keys, folds)]", "for key, k in zip(groups, folds)]",
     RULES + "test_manifest_gives_known_groups_their_fold_and_hashes_the_event_of_others"),
    ("fallback by the event number, not the hash", "[fold_rules.event_fold(key, run.k) if k is None",
     "[fold_rules.event_fold(fold_rules.event_number(key), run.k) if k is None", RULES + "test_single_integer_key_is_hashed_as_text_in_the_fallback"),
    ("group hash without the salt", "fold_rules.group_fold(g, run.salt, run.k) for", 'fold_rules.group_fold(g, "", run.k) for',
     RULES + "test_group_hash_gives_new_runs_their_fold"),
    ("region not required", 'args.sample_kind == "data" and args.region is None', "False",
     ARGUMENTS + "test_region_is_declared_for_data_and_never_blinded"),
    ("any region accepted", '"--region", choices=REGIONS', '"--region"', ARGUMENTS + "test_region_is_declared_for_data_and_never_blinded"),
    ("scores written under their final name before the last check", 'path.with_name(f".{path.name}.{os.getpid()}.part") for path',
     "path for path", RULES + "test_unusable_tables"),
    ("temporary file left behind", "path.unlink(missing_ok=True)", "pass", RULES + "test_domain_flags"),
    ("sentinels not replaced", "x[x[:, j] == sentinel, j] = np.nan", "pass", REAL + "test_training_sample_gets_its_out_of_fold_scores"),
    ("domain by the ranges only", "for i, status, why in zip(rows,", 'for i, status, why in zip(rows, ["inside"] * len(rows), rows) if rows is None else (\n                    (i, "inside", why) for i, _, why in zip(rows,',
     RULES + "test_domain_flags"),
    ("moved training events not seen", "if trained is not None and trained != k:", "if False:",
     RULES + "test_simulated_training_event_with_another_fold"),
    ("kept columns pass through float", "return value if isinstance(value, str) else", "return repr(float(value)) if value.isdigit() else value if isinstance(value, str) else",
     RULES + "test_ids_and_kept_columns"),
    ("prior shift ignored", "self.logit(scores) + self.shift", "self.logit(scores)", RULES + "test_calibration_maps"),
    ("repeated ids accepted", "if not suspects:", "if True:", RULES + "test_repeated_and_empty_ids"),
    ("rule not compared with the manifest", "        if wrong:\n", "        if False:\n", RULES + "test_recorded_rule_must_fit_the_manifest"),
]


def main():
    folder = Path(sys.argv[1]).resolve()
    part, parts = map(int, (sys.argv[2] if len(sys.argv) > 2 else "1/1").split("/"))
    copy = folder / f"copy{part}"
    for name in ("core", "skills/hep-ml", "tests/skills/hep_ml"):
        shutil.copytree(name, copy / name, ignore=shutil.ignore_patterns("__pycache__"))
    for name in ("tests/__init__.py", "tests/skills/__init__.py"):
        shutil.copy(name, copy / name)
    script = copy / "skills/hep-ml/scripts/apply_bdt.py"
    original, survived = script.read_text(), 0
    for name, old, changed, catcher in VARIANTS[part - 1::parts]:
        text = original
        if old:
            assert original.count(old) == 1, (name, original.count(old))
            text = original.replace(old, changed)
        if name == "domain by the ranges only":
            text = text.replace("*model.classify(x[np.ix_(rows, ~pattern)])):", "*model.classify(x[np.ix_(rows, ~pattern)]))):")
        if name.startswith("scores written under"):
            text = text.replace("path.unlink(missing_ok=True)", "pass").replace("path.replace(final_path)", "pass")
        compile(text, name, "exec")
        script.write_text(text)
        tests = [catcher] if catcher else sorted({v[3] for v in VARIANTS[1:]})
        res = subprocess.run([sys.executable, "-B", "-m", "unittest", *tests], cwd=copy, capture_output=True, text=True)
        good = (res.returncode == 0) == (not old)
        survived += not good
        last = [line for line in res.stderr.splitlines() if line.startswith(("AssertionError", "KeyError", "TypeError"))]
        print(f"{'ok ' if good else 'BAD'} {name}: {'passes' if res.returncode == 0 else 'caught'} by {catcher.rsplit('.', 1)[-1] or 'all tests'}"
              + (f" ({last[0][:110]!r})" if last else ""), flush=True)
    return 1 if survived else 0


if __name__ == "__main__":
    sys.exit(main())
