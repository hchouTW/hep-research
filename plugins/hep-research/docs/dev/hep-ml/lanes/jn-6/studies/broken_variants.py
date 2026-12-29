"""Deliberate faults in the code of join JN-6: each one must make a test fail. The variants of F2 and JN-7 whose lines moved here are repeated.

Usage: broken_variants.py PLUGIN_ROOT REPORT.json [JOBS] [FILE ...]    (FILE: name without suffix, default all; one report for each file)
"""
import importlib.util
import sys
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("variants_of_f2", Path(__file__).resolve().parents[2] / "f2/broken_variants.py")
program = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(program)
READER, INPUTS, EVALUATION, RECORDS = "assets/table_reader.py", "assets/bdt_inputs.py", "assets/bdt_evaluation.py", "assets/bdt_records.py"
APPLY, CORRECT, INFERENCE = "scripts/apply_bdt.py", "scripts/correct_inputs.py", "assets/inference.py"
TESTS = "tests.skills.hep_ml."
MODULES = {  # the tests that look for the faults of each file
    READER: ("test_table_reader_columnar", "test_bdt_inputs_and_backends", "test_training_data_columnar", "test_join_split_test"),
    INPUTS: ("test_bdt_inputs_and_backends",), EVALUATION: ("test_bdt_evaluation",), RECORDS: ("test_bdt_records",),
    APPLY: ("test_apply_bdt_formats", "test_join_split_test", "test_apply_bdt.RuleTests.test_a_signal_whose_exception_python_drops", "test_apply_bdt.RuleTests.test_the_rule_of_the_training_for_sentinels",
            "test_join_bdt_chain.OtherManifestTests.test_bursts_in_milliseconds",
            "test_join_bdt_chain.OtherManifestTests.test_chance_does_not_make_new_time_stamps_training_events"),
    CORRECT: ("test_join_split_test", "test_correct_inputs.KnownPairTests"),
    INFERENCE: ("test_inference_set_models.TableModelTests.test_an_undecided_map_of_two_classes_is_named",)}
VARIANTS = {
    # readers
    "first leaf of an ambiguous name": (READER, "        if len(found) > 1:\n", "        if False:\n"),
    "short name before the exact one": (READER, "found = [name] if name in header else [full", "found = [full"),
    "result under the name of the leaf": (READER, "block[name] = branch_array(found, leaves[name]", "block[leaves[name]] = branch_array(found, leaves[name]"),
    "short names not in as_stored": (READER, '*(leaf_names(path, header, stored) if kind == ".root" else ())', ""),
    "dot of an RNTuple field as a path": (READER, 'if found.classname == "ROOT::RNTuple" and set(name)', "if False and set(name)"),
    "chunks of an RNTuple from the start": (READER, '"entry_start": start, "entry_stop"', '"entry_start": 0, "entry_stop"'),
    "short branch accepted": (READER, "for name, count in counts.items() if count != last - first}:", "for name, count in counts.items() if False}:"),
    "late field not seen": (READER, "if column.first_element_index:", "if False:"),
    "late field inside another not seen": (READER, "while fields[number].parent_field_id != number:", "while False:"),
    "partitions of a folder lost": (READER, "fragment.to_batches(schema=table.schema, columns=wanted", "fragment.to_batches(columns=wanted"),
    "folder by file name": (READER, "            for fragment in table.fragments:\n                for batch", '            for fragment in sorted(table.fragments, key=lambda f: f.path.rpartition("/")[2]):\n                for batch'),
    "column that a part lacks becomes nulls": (READER, "if name not in own]) and fragment.count_rows():", "if name not in own]) and False:"),
    "part without rows refused": (READER, "if name not in own]) and fragment.count_rows():", "if name not in own]):"),
    "partition keys not counted as columns": (READER, "*get_partition_keys(fragment.partition_expression)}", "}"),
    "folder without checksums": (READER, "ParquetDataset(path, page_checksum_verification=True)", "ParquetDataset(path)"),
    "folder without rows gives nothing": (READER, "            if not found:\n                yield", "            if False:\n                yield"),
    "rows of a folder numbered from 0 in each part": (READER, "        yield first, chunk\n        first += len(part)\n", "        yield first, chunk\n"),
    "schema of a folder unread": (READER, "    if Path(path).is_dir():\n        return _parquet_folder(path).schema\n", ""),
    "folder in one piece": (READER, "_, parts = parquet_batches(path, wanted, chunk_rows or 100_000)", "_, parts = parquet_batches(path, wanted, 100_000)"),
    "late fields not announced by the trainer": (INPUTS, 'table_reader.late_fields(path, tree, list(leaves.values())) if suffix == ".root" else []', "[]"),
    "parts of any type": (READER, "if not _keeps_values(stored, common) and fragment.count_rows():", "if False:"),
    "type of a part without rows": (READER, "if not _keeps_values(stored, common) and fragment.count_rows():", "if not _keeps_values(stored, common):"),
    "double precision to single": (READER, "return stored.bit_width <= common.bit_width", "return True"),
    "single precision to double refused": (READER, "return stored.bit_width <= common.bit_width", "return False"),
    "text to number": (READER, "        return all(text)\n", "        return True\n"),
    "number to truth value": (READER, "    if kinds.is_boolean(common):\n        return False\n", ""),
    "types inside lists not compared": (READER, "return all(lists) and _keeps_values(stored.value_type, common.value_type)", "return all(lists)"),
    "coded text refused": (READER, "(t.value_type if kinds.is_dictionary(t) else t for t in (stored, common))", "(stored, common)"),
    "every other type refused": (READER, "return all(numbers) or stored.id == common.id", "return stored.id == common.id"),
    # sentinels
    "no form in single precision": (READER, "return [value] if other == value else [value, other]", "return [value]"),
    "short decimal of a sentinel ignored": (READER, "other = float(str(single)) if float(single) == value and not value.is_integer() else float(single)", "other = float(single)"),
    "zero for a sentinel that is too small": (READER, "if not abs(float(single) - value) <= 2.0 ** -24 * abs(value):", "if False:"),
    "bin column with the declared number only": (EVALUATION, "is_sentinel(values, [sentinels[column]])", "values == float(sentinels[column])"),
    "apply ignores the rule of the training": (APPLY, 'self.single_precision = step.get("single_precision") is True', "self.single_precision = False"),
    "apply follows the rule for older runs": (APPLY, 'self.single_precision = step.get("single_precision") is True', "self.single_precision = True"),
    "other forms stay numbers": (APPLY, "                        missing |= found\n", ""),
    "declared number stays a number": (APPLY, "missing = x[:, j] == declared\n", "missing = x[:, j] != x[:, j]\n"),
    "other forms not announced": (APPLY, 'if count and name not in (training.summary.get("rounded_sentinels") or {}):', "if False:"),
    "other forms announced though the training knew them": (APPLY, 'if count and name not in (training.summary.get("rounded_sentinels") or {}):', "if count:"),
    # apply_bdt.py
    "repetitions only without near misses": (APPLY, "        if 2 * inside < len(everything):\n", "        if not among and 2 * inside < len(everything):\n"),
    "repetitions instead of neighbors": (APPLY, "            among += self._unknown_rows", "            among = self._unknown_rows"),
    "repetitions counted for copies": (APPLY, "        if 2 * inside < len(everything):\n", "        if True:\n"),
    "folder refused": (APPLY, 'if not (path.is_dir() and path.suffix.lower() == ".parquet"):', "if True:"),
    "any folder accepted": (APPLY, 'if not (path.is_dir() and path.suffix.lower() == ".parquet"):', "if not path.is_dir():"),
    "scores among the parts": (APPLY, "if path.resolve() in out.resolve().parents:", "if False:"),
    "scores below the parts": (APPLY, "if path.resolve() in out.resolve().parents:", "if path.resolve() == out.resolve().parent:"),
    "hash without the names of the parts": (APPLY, "{p.relative_to(path).as_posix()}", ""),
    "files behind links left out": (APPLY, "sorted(map(Path, table_reader.parquet_files(path)))", 'sorted(p for p in path.rglob("*.parquet") if p.is_file())'),
    "scores behind a link": (APPLY, "    folders = {path, *(q for part in table_files(path) for q in part.parents if path in q.parents)}", "    folders = {path}"),
    "signal of an earlier run kept at the start": (APPLY, "    Interrupted.received.clear()  # the record", "    # the record"),
    "changed part not noticed": (APPLY, "or table_state(events) != before:", "or False:"),
    "short names unknown to apply": (APPLY, 'header = with_short_names(events, table_reader.table_columns(events, tree=args.tree), training, args)', "header = table_reader.table_columns(events, tree=args.tree)"),
    "short names of keys unknown to apply": (APPLY, "for name in [*run.key_columns, *filter(None, [run.id_name])]:", "for name in []:"),
    "ambiguous key taken": (APPLY, "for full in header) == 1:", "for full in header) >= 1:"),
    "late fields not announced by apply": (APPLY, 'if events.suffix.lower() == ".root" else []:', "if False else []:"),
    "dropped signal forgotten": (APPLY, "    Interrupted.received.append(signal.Signals(number).name)\n    raise Interrupted(Interrupted.received[0])", "    raise Interrupted(signal.Signals(number).name)"),
    "signal kept for the next run": (APPLY, "        Interrupted.received.clear()  # so", "        # so"),
    "dropped signal not seen by the chunks": (APPLY, "        end_if_interrupted()\n", ""),
    "dropped signal not seen before the output": (APPLY, "    ignore_signals()\n    end_if_interrupted()\n", "    ignore_signals()\n"),
    # correction, calibration, one class, folder
    "split test left out": (CORRECT, "    from domain_shift_report import split_test\n", '    return {"status": "not-run", "reason": "not-available"}\n'),
    "split test without weights": (CORRECT, 'np.column_stack([target["C"], target["Y"]]), target["w"]', 'np.column_stack([target["C"], target["Y"]]), np.ones(len(target["w"]))'),
    "undecided map not named": (INFERENCE, 'if not judged and doc.get("inconclusive_tests"):', "if False:"),
    "decided map called undecided": (INFERENCE, 'if not judged and doc.get("inconclusive_tests"):', "if not judged:"),
    "rare feature announced": (INPUTS, "if expected >= EXPECTED_VALUES:", "if True:"),
    "one-class feature not announced": (INPUTS, "if expected >= EXPECTED_VALUES:", "if False:"),
    "share of the wrong class": (INPUTS, "(0 if signal else 1)).mean()", "(1 if signal else 0)).mean()"),
    "one-class feature with the wrong class": (INPUTS, "{'background' if signal else 'signal'}", "{'signal' if signal else 'background'}"),
    "feature of both classes announced": (INPUTS, "        if bool(signal) == bool(background):\n            continue\n", ""),
    "folder with the name of a result": (INPUTS, "            if path.is_dir() and not path.is_symlink():", "            if False:"),
    "old words for rounded sentinels": (RECORDS, 'in single "', 'in another "'),
}

if __name__ == "__main__":
    target, wrong = Path(sys.argv[2]), 0
    chosen = sys.argv[4:] or [Path(file).stem for file in MODULES]
    for file, tests in MODULES.items():
        if Path(file).stem in chosen:
            sys.argv[2] = str(target.with_suffix(f".{Path(file).stem}.json"))
            wrong |= program.main({k: v for k, v in VARIANTS.items() if v[0] == file}, tuple(TESTS + name for name in tests))
    sys.exit(wrong)
