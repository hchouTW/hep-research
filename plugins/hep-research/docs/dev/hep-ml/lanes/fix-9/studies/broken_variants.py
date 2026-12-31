"""Breaks each repair of FIX-9 on purpose, in a copy of the plugin, and runs the tests that must notice it.

python3 broken_variants.py PLUGIN_ROOT [--part K/N]    one line of JSON per variant; exit 1 when one is not noticed or a copy
without a change fails. All events are synthetic. Standard library only; the tests need PyTorch, XGBoost, SciPy and pyarrow.
"""
import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DOMAIN, COMPARE = "skills/hep-ml/scripts/check_surrogate_domain.py", "skills/hep-ml/scripts/compare_model_runs.py"
RECORDS, TRAINER, INFERENCE = (f"skills/hep-ml/assets/{name}.py" for name in ("training_data", "train_classifier", "inference"))
INPUTS, READER, EVALUATION, WEIGHTS = (f"skills/hep-ml/assets/{name}.py" for name in ("bdt_inputs", "table_reader", "bdt_evaluation", "bdt_weights"))
WRITER = "skills/hep-ml/scripts/write_ml_artifact.py"
UNITS, OLD = "test_check_surrogate_domain.UnitsOfTheFeatures", "test_check_surrogate_domain.RecordsOfEarlierVersions"
CHAIN, BEST = "test_train_classifier_tasks.DomainUnitsTests", "test_compare_model_runs_direction.BestOfNTests"
SEEDS, CONFIG = "test_audit_small_corrections.SmallSeedComparisonTests", "test_train_classifier_tasks.RefusalTests.test_a_configuration_file_that_holds_no_map_is_bad_input"
FAULTS = "test_train_bdt_extensions.FaultsOfReleasedTrainers"
MARKERS = " ".join(f"{FAULTS}.{t}" for t in ("test_every_marker_with_one_decimal", "test_markers_against_the_missing_argument_of_xgboost",
                                              "test_the_precision_of_the_column_does_not_matter"))
LISTS = " ".join(f"{FAULTS}.{t}" for t in ("test_missing_values_of_every_other_kind_is_refused", "test_no_run_scores_a_listed_marker_as_a_number",
                                            "test_the_number_that_marks_a_missing_value_does_not_matter"))
PARTS = " ".join(f"{FAULTS}.{t}" for t in ("test_every_pair_of_number_types", "test_scores_belong_to_the_stored_values", "test_the_order_of_the_parts_does_not_matter"))
LATE = " ".join(f"{FAULTS}.{t}" for t in ("test_every_use_of_a_late_branch", "test_scores_belong_to_the_events_of_the_target", "test_the_format_of_the_file_does_not_matter",
                                           "test_a_late_branch_is_named"))
SEARCH = "test_search_hyperparameters.SearchWithAStub.test_bad_configurations_are_refused"
REGRESSION, LABELS = "test_bdt_evaluation.RegressionWithNegativeWeights", "test_bdt_evaluation.TextSignalLabel"
VERDICTS = "test_write_ml_artifact.WriteMlArtifactTests"
# name, file, text, text of the variant, tests
VARIANTS = [
    ("revert: axes in the units of the table", DOMAIN, "self.spread = largest * (xa / largest).std(axis=0, ddof=1)", "self.spread = np.ones(xa.shape[1])", f"{UNITS} {CHAIN}"),
    ("revert: a constant is judged against 1", DOMAIN, "magnitude = np.abs(x).max(axis=0)", "magnitude = np.maximum(np.abs(x).max(axis=0), 1.0)", UNITS),
    ("the spread of very small values vanishes", DOMAIN, "largest = np.abs(xa).max(axis=0)", "largest = np.ones(xa.shape[1])", UNITS),
    ("residuals in the units of the table", DOMAIN, "self.null = evecs[:, ~keep] / self.spread[:, None]", "self.null = evecs[:, ~keep]", UNITS),
    ("no warning for a relation", DOMAIN, "if related := white.in_dropped_directions():", "if False:", f"{UNITS} {CHAIN}"),
    ("the spread is not stored", DOMAIN, 'out["spread"] = self.spread.tolist()', "pass", OLD),
    ("an older record says nothing about dropped directions", DOMAIN, "places = np.flatnonzero(change)", "places = np.flatnonzero(small)", f"{OLD} {CHAIN}"),
    ("an older record says nothing about small constants", DOMAIN, "change[small] = white.constant_tol[small]", "change[small] = 0", OLD),
    ("a record of train_bdt.py counts as an older one", DOMAIN, "if not self.residual_floor:", "if False:", OLD),
    ("a relation counts as blindness", DOMAIN, "NOTICEABLE = 0.25", "NOTICEABLE = 0.0", OLD),
    ("a lost relation of small features is no matter", DOMAIN, "NOTICEABLE = 0.25", "NOTICEABLE = 7.0", OLD),
    ("features of the kept axes are named", DOMAIN, "~described & ", "", OLD),
    ("the change that is not seen is too small", DOMAIN, "> NOTICEABLE * kept), np.minimum(along_kept, along_dropped), 0)", "> NOTICEABLE * kept), 0.5 * np.minimum(along_kept, along_dropped), 0)", OLD),
    ("a constant in single precision is another value", DOMAIN, "CONSTANT_TOLERANCE = 2.5e-7", "CONSTANT_TOLERANCE = 1e-9", UNITS),
    ("a constant may change by a part in ten thousand", DOMAIN, "CONSTANT_TOLERANCE = 2.5e-7", "CONSTANT_TOLERANCE = 1e-4", UNITS),
    ("no training point stands alone", DOMAIN, "ONE_POINT = 0.01", "ONE_POINT = -1", UNITS),
    ("usual samples have a point that stands alone", DOMAIN, "ONE_POINT = 0.01", "ONE_POINT = 0.999", UNITS),
    ("a stored model forgets the point that stands alone", DOMAIN, 'out["alone"] = self.alone.tolist()', "pass", UNITS),
    ("an early record says nothing about a relation", RECORDS, "    if related.any():", "    if False:", OLD),
    ("the trainer keeps the relation to itself", TRAINER, '**({"domain_warnings": domain_notes} if domain_notes else {})', "**{}", CHAIN),
    ("inference.py keeps the domain warnings to itself", INFERENCE, "warnings = domain_notes", "warnings = []", CHAIN),
    ("the emulator keeps the relation to itself", "skills/hep-ml/scripts/train_emulator.py", "if self.domain is not None else []", "if False else []",
     "test_train_emulator.TrainEmulatorCli"),
    ("a record with mean and covariance says nothing", RECORDS, "values <= 1e-15 * values.max()", "values < 0 * values.max()", OLD),
    ("revert: best of n from the largest scores", COMPARE, 'best = "min" if lower_is_better else "max"', 'best = "max"', BEST),
    ("best of n from the smallest scores always", COMPARE, 'best = "min" if lower_is_better else "max"', 'best = "min"', BEST),
    ("revert: the quantile ends at 1000", COMPARE, "if tail < 1e-7 or not", "if False and not", SEEDS),
    ("the far quantile without its sign", COMPARE, "return math.copysign(0.5 * (lo + hi), p - 0.5)", "return 0.5 * (lo + hi)", SEEDS),
    ("a tail that a float cannot hold is taken", COMPARE, "if not tail >= SMALLEST_TAIL:", "if False:", SEEDS),
    ("revert: only the marker as written", READER, "return [value] if other == value else [value, other]", "return [value]", MARKERS),
    ("the neighbours of a marker count as missing", INPUTS, "x[x[:, j] == declared, j] = np.nan", "x[np.abs(x[:, j] - declared) <= 1e-3, j] = np.nan", MARKERS),
    ("revert: missing_values that is no map is ignored", INPUTS, 'raise InputError("missing_values must map features to numbers")', 'cfg["missing_values"] = {}', LISTS),
    ("revert: parts are cast to the first type", READER, "if not _keeps_values(stored, common) and fragment.count_rows():", "if False:", PARTS),
    ("a wider floating-point part is taken", READER, "return stored.bit_width <= common.bit_width", "return True", PARTS),
    ("an integer part is cast to half precision", READER, "return stored.bit_width == 8", "return True", "test_table_reader_columnar.ParquetTests.test_parts_with_other_types"),
    ("a regression says signed weights", WEIGHTS, 'int(neg.sum()), state["regression"])', "int(neg.sum()))", REGRESSION),
    ("the record of a regression says signed weights", WEIGHTS, '"absolute values of the physical weights" if state["regression"] else ', "", REGRESSION),
    ("the two mean biases are not compared", EVALUATION, "if warning := signed_bias_warning(", "if False and signed_bias_warning(", REGRESSION),
    ("every difference of the mean biases is named", EVALUATION, "max(BIAS_DIFFERENCE * error,", "max(0 * error,", REGRESSION),
    ("rows of one event count as independent", EVALUATION, "_event_sums(np, unit, change) ** 2", "change ** 2", REGRESSION),
    ("revert: values of a late branch stand beside the first events", INPUTS, '        raise InputError(f"{path}: the columns differ in their number of rows, {rows} in one piece of the table: values and events cannot be matched")',
     "        chunk.update({name: chunk[name][:min(rows.values())] for name in rows})\n        return min(rows.values())", LATE),
    ("the metrics have the bias with absolute weights only", EVALUATION, '"mean_bias_signed_weights": signed_mean_bias(np, res, w),', '"mean_bias_signed_weights": float(np.average(res, weights=np.abs(w))),', REGRESSION),
    ("no positive sum of the weights is no matter", EVALUATION, "return None if net <= ROUNDING * float(np.abs(w).sum()) else", "return", REGRESSION),
    ("a text without a value as signal_label is refused", READER, "    return text, None\n", "    raise TableError(text)\n", LABELS),
    ("a signal_label of any kind", READER, "if not isinstance(signal_label, (bool, int, float, str)) or not wanted or value != value:", "if False:", LABELS),
    ("revert: an empty label is background", READER, "known[label] = None if label is None or not text or number != number else", "known[label] =", f"{FAULTS} {LABELS} {SEARCH}"),
    ("NaN as a label is background", READER, "or not text or number != number else", "or not text else", LABELS),
    ("revert: a number is compared with two texts only", READER, "(number is not None and number == value)", "(value is not None and text == str(value))", f"{FAULTS} {LABELS}"),
    ("labels in other capitals are not named", READER, "    if not near:\n", "    if True:\n", f"{LABELS} {SEARCH}"),
    ("labels in other capitals count as signal", READER, "else text == wanted or (", "else text.casefold() == wanted.casefold() or (", LABELS),
    ("the trainer keeps labels in other capitals to itself", INPUTS, 'table_reader.signal_look_alikes(columns[label], y, cfg["signal_label"])):', "None):", LABELS),
    ("the search keeps labels in other capitals to itself", "skills/hep-ml/scripts/search_hyperparameters.py", 'table_reader.signal_look_alikes(table[cfg["label"]], y, cfg["signal_label"]))', "None)", SEARCH),
    ("numbers are compared as texts", READER, "text == wanted or (number is not None and number == value)", "text == wanted", f"{LABELS} {SEARCH}"),
    ("several spellings of the signal are not named", READER, "if len(texts) < 2:", "if True:", f"{LABELS} {SEARCH}"),
    ("the trainer keeps the spellings to itself", INPUTS, "for found in (table_reader.signal_spellings(columns[label], y), ", "for found in (None, ", LABELS),
    ("the search keeps the spellings to itself", "skills/hep-ml/scripts/search_hyperparameters.py", 'out = list(document.get("warnings", []))', "out = []", SEARCH),
    ("1_0 counts as 10", READER, 'kind("" if "_" in text else text)', "kind(text)", "test_bdt_inputs_and_backends.Reading.test_the_value_or_the_text_of_a_label_decides"),
    ("a list as configuration", TRAINER, "if not isinstance(raw, dict):", "if False:", CONFIG),
    ("an empty value counts as no configuration", TRAINER, "raw = {} if raw is None else raw", "raw = raw or {}", CONFIG),
    ("the writer names no verdict", WRITER, 'if key.endswith("_validation"):', "if False:", VERDICTS),
    ("the writer reads the first level only", WRITER, '                else:\n                    look(entry, f"{path}.{key}")\n', "", VERDICTS),
    ("the writer does not name the status of the run", WRITER, 'for key in ("run_status", "verdict", "reasons", "reason")', 'for key in ("verdict", "reasons", "reason")', VERDICTS),
]


def failed_tests(plugin: Path, change, tests: str) -> list[str]:
    """Names of the tests that fail in a copy with this change."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugins" / "hep-research"
        copy.mkdir(parents=True)
        for part in (".claude-plugin", "skills/hep-ml", "core", "contracts", "adapters/cr-propagation", "tests/skills/hep_ml"):
            shutil.copytree(plugin / part, copy / part, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("tests/__init__.py", "tests/skills/__init__.py", "tests/skills/base.py"):
            if (plugin / name).exists():
                shutil.copy(plugin / name, copy / name)
        if change:
            path, old, broken = copy / change[0], change[1], change[2]
            text = path.read_text(encoding="utf-8")
            if old not in text:
                raise SystemExit(f"{change[0]} has no {old!r}")
            path.write_text(text.replace(old, broken), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"tests.skills.hep_ml.{t}" for t in tests.split())], cwd=copy,
                              capture_output=True, text=True, timeout=1800)
        names = sorted({line.split()[1] for line in done.stderr.splitlines() if line.startswith(("FAIL:", "ERROR:"))})
        return names or (["(no result)"] if done.returncode else [])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("plugin", type=Path)
    parser.add_argument("--part", default="0/1", help="K/N: every Nth variant from K on; part 0 also runs the copy without a change")
    args = parser.parse_args()
    part, parts = map(int, args.part.split("/"))
    good = True
    if part == 0:
        every = " ".join(dict.fromkeys(word for v in VARIANTS for word in v[4].split()))
        found = failed_tests(args.plugin, None, every)
        good &= not found
        print(json.dumps({"variant": "none", "failed": found}), flush=True)
    for name, path, old, broken, tests in VARIANTS[part::parts]:
        found = failed_tests(args.plugin, (path, old, broken), tests)
        good &= bool(found) and found != ["(no result)"]
        print(json.dumps({"variant": name, "file": path, "failed": found}), flush=True)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
