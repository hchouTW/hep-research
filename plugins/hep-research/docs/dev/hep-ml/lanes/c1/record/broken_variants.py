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
    ("average of simulated training events allowed", 'average and args.sample_kind == "simulation" and self.training_events:', "False:",
     RULES + "test_training_events_and_the_average"),
    ("average of data allowed for any run", 'training.sample_kind != "simulation":', "False:",
     RULES + "test_average_of_data_needs_a_run_trained_on_simulation"),
    ("a data event is taken for the simulated one with its number", '{args.sample_kind, run.sample_kind} == {"simulation", "data"}', "False",
     RULES + "test_names_shared_between_simulation_and_data"),
    ("fallback on the group instead of the event key", "for key, k in zip(keys, folds)]", "for key, k in zip(groups, folds)]",
     RULES + "test_manifest_gives_known_groups_their_fold_and_hashes_the_event_of_others"),
    ("fallback by the event number, not the hash", "[fold_rules.event_fold(key, run.k) if k is None",
     "[fold_rules.event_fold(fold_rules.event_number(key), run.k) if k is None", RULES + "test_single_integer_key_is_hashed_as_text_in_the_fallback"),
    ("group hash without the salt", "fold_rules.group_fold(g, run.salt, run.k) for", 'fold_rules.group_fold(g, "", run.k) for',
     RULES + "test_group_hash_gives_new_runs_their_fold"),
    ("region not required", 'args.sample_kind == "data" and args.region is None', "False",
     ARGUMENTS + "test_region_is_declared_for_data_and_never_blinded"),
    ("any region accepted", '"--region", choices=REGIONS', '"--region"', ARGUMENTS + "test_region_is_declared_for_data_and_never_blinded"),
    ("scores written under their final name before the last check", 'path.with_name(f".{path.name}.{uuid.uuid4().hex[:12]}.part") for path',
     "path for path", RULES + "test_unusable_tables"),
    ("temporary file left behind", "path.unlink(missing_ok=True)", "pass", RULES + "test_domain_flags"),
    ("sentinels not replaced", "x[x[:, j] == sentinel, j] = np.nan", "pass", REAL + "test_training_sample_gets_its_out_of_fold_scores"),
    ("domain by the ranges only", "for i, status, why in zip(rows,", 'for i, status, why in zip(rows, ["inside"] * len(rows), rows) if rows is None else (\n                    (i, "inside", why) for i, _, why in zip(rows,',
     RULES + "test_domain_flags"),
    ("moved training events not seen", "if fold is not None and fold != k]", "if False]",
     RULES + "test_simulated_training_event_with_another_fold"),
    ("kept columns pass through float", "return value if isinstance(value, str) else", "return repr(float(value)) if value.isdigit() else value if isinstance(value, str) else",
     RULES + "test_ids_and_kept_columns"),
    ("prior shift ignored", "self.logit(scores) + self.shift", "self.logit(scores)", RULES + "test_calibration_maps"),
    ("repeated ids accepted", "if not suspects:", "if True:", RULES + "test_repeated_and_empty_ids"),
    ("event key not looked up", "        if self.look_up_key:\n", "        if False:\n",
     RULES + "test_changed_run_number_with_event_keys_as_manifest_ids"),
    ("id not looked up", "        if self.look_up_id:\n", "        if False:\n", RULES + "test_changed_event_number_with_the_id_kept"),
    ("row numbers taken for ids", "self.ids_are_rows = not ids_are_the_keys and", "self.ids_are_rows = False and",
     RULES + "test_row_numbers_as_manifest_ids_say_nothing"),
    ("event numbers taken for row numbers", "self.ids_are_rows = not ids_are_the_keys and", "self.ids_are_rows =",
     RULES + "test_event_numbers_as_ids_of_a_formula_run"),
    ("one precision limit for all float types", "limit = 2.0 ** (np.finfo(values.dtype).nmant + 1)", "limit = 2.0 ** 53",
     RULES + "test_float_columns_that_no_longer_name_an_event"),
    ("range failures counted as flags of the full model", '"flagged": scorer.full_flagged', '"flagged": flags["1"]', RULES + "test_domain_flags"),
    ("existing output replaced", "os.link(part, final_path)", "os.replace(part, final_path)", RULES + "test_two_runs_with_one_output"),
    ("signals not handled", "{name: signal.signal(name, interrupt) for name in (signal.SIGTERM, signal.SIGINT)}", "{}",
     RULES + "test_a_signal_leaves_nothing"),
    ("fractions in a narrow type accepted", "if fractions and (known is None or text not in known.texts) or", "if",
     RULES + "test_other_names_in_doubtful_types"),
    ("other spellings accepted", "if other is not None:", "if False:", RULES + "test_every_stored_type_gives_the_training_fold_or_is_refused"),
    ("flags accepted as names", 'if values.dtype.kind == "b":', "if False:", RULES + "test_other_names_in_doubtful_types"),
    ("names not compared by value", "abs(near - number) <= max(NAME_TOLERANCE * abs(near), self._step)", "near == number",
     RULES + "test_random_forms_of_training_groups_get_their_fold_or_are_refused"),
    ("no absolute part near zero", "max(NAME_TOLERANCE * abs(near), self._step)", "NAME_TOLERANCE * abs(near)",
     RULES + "test_random_forms_of_training_groups_get_their_fold_or_are_refused"),
    ("half precision not compared", "for kind in (np.float32, np.float16):", "for kind in (np.float32,):",
     RULES + "test_random_forms_of_training_groups_get_their_fold_or_are_refused"),
    ("whole numbers compared with a tolerance", "        if isinstance(number, int):  # neigh", "        if False:  # neigh",
     RULES + "test_new_groups_on_the_training_grid"),
    ("column merged by half precision not seen", "        if not lost:\n", "        if True:\n",
     RULES + "test_rounding_that_gives_another_training_text"),
    ("unknown groups not counted", "g for g in groups if g not in run.training_groups)", "g for g in ())",
     RULES + "test_events_in_unknown_groups_are_always_stated"),
    ("average warns for other folds only", "count = self.uncertain_events if average else self.moved_events", "count = self.moved_events",
     RULES + "test_average_warns_for_every_match_with_numbers_that_may_be_rows"),
    ("recorded meaning of the ids ignored", '(record["kind"], record.get("name")) if record else (None, None)', "(None, None)", RULES + "test_recorded_meaning_of_the_ids"),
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
            text = text.replace("path.unlink(missing_ok=True)", "pass").replace("        publish(part, part_sidecar, out, sidecar)", "        pass")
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
