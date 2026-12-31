#!/usr/bin/env python3
"""Broken variants of the lines that join JN-1 changed, and the tests that must catch them.

Run in plugins/hep-research: python3 docs/dev/hep-ml/lanes/jn-1/studies/broken_variants.py FOLDER [JOBS] [TEST,TEST...]
Each variant is one replacement in its own copy of the plugin parts that the tests need, made in FOLDER. Prints one line per variant.
With a list of tests only the variants that these tests must catch are run, and the unchanged copy with these tests.
Exit 0 when every variant is caught by the named test (an assertion or an error in it) and the unchanged copy passes all of them.
"""
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ML = "tests.skills.hep_ml."
HASH, OTHER, NULLS = (ML + "test_join_bdt_chain." + c for c in ("HashManifestTests.", "OtherManifestTests.", "NullGroupTests."))
FORMATS = ML + "test_join_bdt_chain_formats.ChainFormatsTests."
RULES = ML + "test_apply_bdt.RuleTests."
CHECKER = ML + "test_make_grouped_splits_hash.CheckerTests."
INPUTS = ML + "test_check_training_inputs."
FOLDS = ML + "test_bdt_folds_and_weights."
APPLY, RECORDS, WEIGHTS = "scripts/apply_bdt.py", "assets/bdt_records.py", "assets/bdt_weights.py"
READER, INTEGRITY, SPLITS, CHECKS = ("assets/table_reader.py", "scripts/check_split_integrity.py", "scripts/make_grouped_splits.py",
                                     "scripts/check_training_inputs.py")
OWN, BALANCED, REFUSED = (NULLS + n for n in ("test_own_group_with_a_hash_manifest", "test_own_group_with_balanced_folds",
                                              "test_events_without_a_group_that_cannot_be_placed"))
CHANCE, DENSE = OTHER + "test_chance_does_not_make_new_time_stamps_training_events", OTHER + "test_a_dense_run_in_a_long_sample_is_no_noise"
LARGE = OTHER + "test_a_large_sample_of_time_stamps"
STAMPS, NOISE = OTHER + "test_time_stamps_as_names_of_events", OTHER + "test_names_of_events_with_rounding_noise_are_still_refused"
RUNS = INPUTS + "FeatureTests.test_flags_of_whole_runs_are_judged_by_the_number_of_runs"
# (name, file under skills/hep-ml, old, changed, test)
VARIANTS = [
    ("unchanged", APPLY, "", "", ""),
    ("the event without a group named by the row", APPLY, "return null_group(canonical_key(cells[run.id_name][row], run.case_sensitive))",
     "return null_group(str(row))", OWN),
    ("one group for all events without one", APPLY, 'return f"<null>:{event_id}"', 'return "<null>:"', OWN),
    ("events without a group allowed after any training", APPLY, "        if not run.null_groups:\n", "        if False:\n", REFUSED),
    ("a missing id column gives a traceback", APPLY, 'if run.id_kind != "column" or run.id_name not in cells:', "if False:", REFUSED),
    ("events without a group counted as unknown groups", APPLY, "if g not in run.training_groups and g not in self.null_names)",
     "if g not in run.training_groups)", OWN),
    ("events without a group counted as training groups found", APPLY, "if g in run.training_groups and g not in run.null_groups)",
     "if g in run.training_groups)", OWN),
    ("training events without a group not counted", APPLY, "self.null_training_events += texts[-1] in self.run.null_groups", "pass", OWN),
    ("the text of a null in the event key follows the file", APPLY, "if name in run.group_columns and any(map(is_null_group, values)):", "if False:",
     BALANCED),
    ("nulls of Parquet not passed on", APPLY, "nulls_allowed=groups):", "nulls_allowed=()):", FORMATS + "test_parquet"),
    ("group names alone: not in not_checked", APPLY, 'self.not_checked = [GROUP_NAMES_ALONE] if self.names_alone else []',
     "self.not_checked = []", OTHER + "test_group_names_alone"),
    ("group names alone: not on stderr", APPLY, "        print(GROUP_NAMES_ALONE, file=sys.stderr)\n", "        pass\n", OTHER + "test_group_names_alone"),
    ("group names alone: always said", APPLY, '    if sample.names_alone:\n', "    if True:\n", OTHER + "test_group_names_alone"),
    ("relative tolerance for time stamps", APPLY, "self._relative = 0.0 if self.events and len(steps) else NAME_TOLERANCE",
     "self._relative = NAME_TOLERANCE", CHANCE),
    ("rounded forms of time stamps at any distance", APPLY, "if not spacing > coarsest]", "if True]", CHANCE),
    ("a column of single-precision stamps accepted", APPLY, "        if known.events:\n", "        if False:\n", STAMPS),
    ("no step tolerance for events", APPLY, "np.maximum(self._relative * np.abs(centres), self._step)", "self._relative * np.abs(centres)", NOISE),
    ("one near miss is enough", APPLY, '"clear": clear,', '"clear": True,', CHANCE),
    ("near misses never refused", APPLY, '"clear": clear,', '"clear": False,', NOISE),
    ("events in bursts not considered", APPLY, "binomial_tail(count, count + among, odds / (1 + odds)) < CHANCE", "True", CHANCE),
    ("the numbers beside not considered", APPLY, "binomial_tail(count, count + beside, 1 / REACH) < CHANCE", "True", DENSE),
    ("repetitions of coarse names not counted", APPLY, "            among = self._unknown_rows - len(everything)\n", "            pass\n", CHANCE),
    ("repetitions counted for a copy too", APPLY, "if not among and 2 * inside < len(everything):", "if not among:", CHANCE),
    ("near misses not stated", APPLY, "        warnings += sample.near_misses\n", "        pass\n", LARGE),
    ("near misses not in not_checked", APPLY, "    sample.not_checked += sample.near_misses\n", "", NOISE),
    ("noise refused between data and simulation", APPLY, 'if near["clear"] and not opposed:', 'if near["clear"]:', NOISE),
    ("only the last chunk counted", APPLY, "                self._unknown.append((kind is int, np.array(found)))\n",
     "                self._unknown = [(kind is int, np.array(found))]\n", CHANCE),
    ("group names alone: also between data and simulation", APPLY,
     'self.compared_by == ["group"] and {args.sample_kind, run.sample_kind} != {"simulation", "data"}', 'self.compared_by == ["group"]',
     OTHER + "test_group_names_alone"),
    ("no single-precision forms", APPLY, "                forms.append((float(narrow), spacing))\n", "                pass\n", NOISE),
    ("no relative tolerance for groups", APPLY, "else NAME_TOLERANCE\n        coarsest", "else 0.0\n        coarsest",
     RULES + "test_random_forms_of_training_groups_get_their_fold_or_are_refused"),
    ("flags not counted by pattern", APPLY, "                    count[1] += 1\n", "", OTHER + "test_expected_fraction_of_flags"),
    ("expected fraction not read", APPLY, "{n: expected.get(n) for n", "{n: None for n", OTHER + "test_expected_fraction_of_flags"),
    ("the manifest of the user replaced", RECORDS, "        keep_manifest(manifest.path, out_dir)\n", "        pass\n",
     FOLDS + "FoldsOfAManifest.test_the_manifest_of_the_user_is_never_replaced"),
    ("links not followed", RECORDS, "written.samefile(path)", "str(written) == str(path)",
     FOLDS + "FoldsOfAManifest.test_the_manifest_of_the_user_is_never_replaced"),
    ("every file of the folder refused", RECORDS, "if RUN_FILE.fullmatch(written.name) and", "if",
     FOLDS + "FoldsOfAManifest.test_the_manifest_of_the_user_is_never_replaced"),
    ("an unused validation part ends the run", WEIGHTS, '(stops or c["part"] == "training")', "True",
     FOLDS + "Resampling.test_an_unused_validation_part_does_not_end_the_run"),
    ("a used validation part is not looked at", WEIGHTS, '(stops or c["part"] == "training")', 'c["part"] == "training"',
     FOLDS + "Resampling.test_an_unused_validation_part_does_not_end_the_run"),
    *((f"a rest of {limit:.0%} taken for rounding", WEIGHTS, "ROUNDING = 1e-12", f"ROUNDING = {limit}",
       FOLDS + "Resampling.test_a_small_negative_rest_is_not_taken_for_rounding") for limit in (0.03, 0.1, 0.5)),
    ("no status label for rejected input", INTEGRITY, '"status_label": args.status, "error"', '"error"',
     CHECKER + "test_rejected_input_carries_the_status_label"),
    ("the event key not looked up", APPLY, "self.look_up_key = run.ids_can_be_keys and bool(self.key_columns)", "self.look_up_key = False",
     HASH + "test_a_changed_run_number_is_noticed_by_the_event"),
    ("the model of the next fold", APPLY, "run.boosters[k].predict(table", "run.boosters[k - 1].predict(table", HASH + "test_no_training_event_is_scored_by_a_model_that_saw_it"),
    ("a null is an empty cell in every column", READER, "if nulls_allowed and stored and", "if stored and",
     ML + "test_table_reader_columnar.ParquetTests.test_nulls_that_are_allowed"),
    ("a null flag is false", READER, ' and column.values.dtype.kind != "b"', "", ML + "test_table_reader_columnar.ParquetTests.test_nulls_that_are_allowed"),
    ("a null number keeps its filler", READER, "        values = values.copy()\n        values[column.null] = np.nan\n", "",
     ML + "test_table_reader_columnar.ParquetTests.test_nulls_that_are_allowed"),
    ("ids without a group called verified", INTEGRITY, "verified=not wrong and not without_group", "verified=not wrong",
     CHECKER + "test_ids_without_a_group_are_not_called_verified"),
    ("the text calls them verified", INTEGRITY, '        elif rule.get("ids_without_group"):\n', "        elif False:\n",
     CHECKER + "test_ids_without_a_group_are_not_called_verified"),
    ("the case rule of the record ignored", INTEGRITY, "case_sensitive = case_sensitive or rule_of_record", "pass",
     CHECKER + "test_the_case_rule_of_the_record_holds_for_the_leakage_check"),
    ("the case rule of an unusable record used", INTEGRITY, 'record.get("mode") in ASSIGNMENT_MODES', "True",
     CHECKER + "test_the_case_rule_of_the_record_holds_for_the_leakage_check"),
    ("a huge number gives a traceback", INTEGRITY, "    except OverflowError:", "    except KeyError:", CHECKER + "test_unusable_records_fail"),
    ("a warning for temporal manifests", SPLITS, 'if old is not None and mode != "temporal":', "if old is not None:",
     ML + "test_make_grouped_splits_hash.ExtensionTests.test_temporal_boundaries_hold"),
    ("class-only counts rows", CHECKS, "(findings if chance < math.log(CHANCE) else undecided)", "findings", RUNS),
    ("doubtful features dropped", CHECKS, '["class-only-may-be-chance"] * bool(undecided)', "[]", RUNS),
    ("class-only counts groups for every feature", CHECKS, "    independent = len(inside_groups) / (1 + (own_per_group - 1) * correlation)\n",
     "    independent = len(inside_groups) / own_per_group\n", RUNS),
    ("no summary line", CHECKS, '    if "verdict" in report:\n', "    if False:\n", INPUTS + "ContractTests.test_command_line"),
    ("rows without a split not named", CHECKS, 'if name == "split" and 0 < record.get("share_without_split", 0) <= MAX_UNSPLIT:', "if False:",
     INPUTS + "RecognitionTests.test_split_manifest"),
]


def main():
    folder, jobs = Path(sys.argv[1]).resolve(), int(sys.argv[2]) if len(sys.argv) > 2 else 2
    chosen = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    variants = [v for v in VARIANTS if not v[4] or chosen is None or v[4].rsplit(".", 1)[-1] in chosen]
    for _, file, old, _, _ in VARIANTS:
        assert not old or (Path("skills/hep-ml") / file).read_text().count(old) == 1, (file, old)

    def judge(numbered):
        number, (name, file, old, changed, catcher) = numbered
        copy = folder / f"variant{number}"
        for part in ("core", "skills/hep-ml", "tests/skills/hep_ml"):
            shutil.copytree(part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for part in ("tests/__init__.py", "tests/skills/__init__.py"):
            shutil.copy(part, copy / part)
        if old:
            script = copy / "skills/hep-ml" / file
            text = script.read_text().replace(old, changed)
            compile(text, name, "exec")
            script.write_text(text)
        tests = [catcher] if catcher else sorted({v[4] for v in variants[1:]})
        res = subprocess.run([sys.executable, "-B", "-m", "unittest", *tests], cwd=copy, capture_output=True, text=True)
        ran = "_FailedTest" not in res.stderr and "skipped" not in res.stderr
        good = ran and (res.returncode == 0) == (not old)
        shutil.rmtree(copy)
        cause = [line for line in res.stderr.splitlines() if "Error: " in line]
        print(f"{'ok ' if good else 'BAD'} {name}: {'passes' if res.returncode == 0 else 'caught'} by {catcher.rsplit('.', 1)[-1] or 'all tests'}"
              + (f" ({cause[0][:110]!r})" if cause else ""), flush=True)
        return good

    with ThreadPoolExecutor(jobs) as pool:
        verdicts = list(pool.map(judge, enumerate(variants)))
    print(f"{sum(verdicts)} of {len(verdicts)} as expected")
    return int(not all(verdicts))


if __name__ == "__main__":
    sys.exit(main())
