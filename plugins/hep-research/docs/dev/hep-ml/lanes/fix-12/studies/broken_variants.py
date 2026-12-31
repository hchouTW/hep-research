"""Breaks each repair of FIX-12 on purpose, in a copy of the plugin, and runs the tests that must notice it.

python3 broken_variants.py PLUGIN_ROOT [--part K/N]    one line of JSON per variant; exit 1 when one is not noticed or the copy
without a change fails. All events are synthetic. Standard library only; the tests need SciPy, XGBoost and PyTorch.
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

COMPARE, SYSTEMATICS, UNFOLD, INPUTS, SHIFT, GENERATIVE = (f"skills/hep-ml/scripts/{name}.py" for name in ("compare_model_runs", "score_systematics", "omnifold_train", "correct_inputs", "domain_shift_report", "generative_report"))
READER, SETS, TRAINER, PULSES, CALIBRATION, TABLES, INFERENCE = (f"skills/hep-ml/assets/{name}.py" for name in ("table_reader", "set_classifier", "train_classifier", "waveform_regressor", "calibration", "training_data", "inference"))
SEEDS = "test_audit_small_corrections.SmallSeedComparisonTests"
EFFECT = " ".join(f"{SEEDS}.test_detectable_effect_{t}" for t in ("against_the_noncentral_t_distribution", "against_the_integral_of_sympy", "far_out_against_the_closed_form", "of_the_default_level_is_that_of_the_table",
                                                                  "grows_with_the_level_and_with_the_spread", "is_seen_with_80_percent_at_every_level"))
LEVEL_TEXT = "test_compare_model_runs_test_sample.CommandLine.test_the_text_names_the_level_of_the_interval_and_of_the_effect"
EVENTS = " ".join(f"test_compare_model_runs_test_sample.Uncertainty.test_detectable_effect_{t}" for t in ("against_scipy", "against_the_integral_of_sympy", "beyond_the_half_width_does_not_depend_on_the_level"))
EQUAL = f"{SEEDS}.test_scores_equal_up_to_rounding_are_equal {SEEDS}.test_sums_in_another_order_against_decimal_numbers"
CONSTANT, SET_MODEL = "test_table_reader.ConstantColumns", "test_set_classifier.NoTorch test_constant_columns_oracles"
# name, file, text, text of the variant, tests
LARGE = "test_constant_columns_oracles.ConstantFeaturesOfLargeTables"
LEVEL_CONSTANT = "test_omnifold_train.NothingBehindItTests.test_a_constant_feature_does_not_tell_two_samples_apart"
STORED = "test_training_data_columnar.PreprocessingTests.test_a_stored_rounding_error_gives_a_warning"
VARIANTS = [
    ("revert: features of the trainer", TABLES, "~varying(x_train) | (std", "(std", LARGE),
    ("the trainer refuses a spread of 1e-2 as constant", TABLES, "(std <= 1e-12 *", "(std <= 1e-2 *", LARGE),
    ("revert: classifier test of two samples", SHIFT, "np.where(varying(X), self._scale(X.std(axis=0), np.abs(X).max(axis=0)), np.inf)", "self._scale(X.std(axis=0), np.abs(X).max(axis=0))", "test_domain_shift_verdict.ConstantFeatureOfALargeTable"),
    ("revert: correlations of two samples", SHIFT, "varying(X) & (spread", "(spread", "test_domain_shift_verdict.ConstantFeatureOfALargeTable"),
    ("revert: distances of generated samples", GENERATIVE, "table_reader.varying(X_r) & (spread", "(spread", "test_generative_report.DistanceTests.test_a_constant_feature_of_a_large_table_is_left_out"),
    ("revert: tests at detector level", UNFOLD, "if error > 0 and text not in constant:", "if error > 0:", LEVEL_CONSTANT),
    ("a feature that is constant in one sample is left out", UNFOLD, "spread = np.any(", "spread = np.all(", LEVEL_CONSTANT),
    ("two different constants are not tested", UNFOLD, "if varies[j] and not spread[j]]", "if False]", "test_omnifold_train.NothingBehindItTests.test_two_different_constants_always_fail"),
    ("a std from another tool is called a rounding error", TABLES, "if small and not varying(", "if not varying(", STORED),
    ("the floor of releases before 0.10.0 is not seen", TABLES, "small = s <= 1e-9 * max(abs(m), 1.0)", "small = s <= 1e-9 * abs(m)", STORED),
    ("revert: shift of a constant at particle level", UNFOLD, "min(sizes) if varies[j] and sizes", "min(sizes) if sizes", LEVEL_CONSTANT),
    ("revert: change per iteration of a constant", UNFOLD, "(variance > 0).all() and table_reader.varying(values)", "(variance > 0).all()", "test_omnifold_train.NothingBehindItTests.test_a_constant_feature_never_moves"),
    ("a stored 1 gives a warning in set models", SETS, " & (s != 1))", ")", SET_MODEL),
    ("a stored 1 gives a warning in the trainer", TABLES, " and s != 1:", ":", STORED),
    ("the training range does not decide", TABLES, "if f in known:", "if False:", STORED),
    ("inference is silent about stored constants", INFERENCE, "    domain_notes += preprocessing_warnings(", "    preprocessing_warnings(", "test_inference_set_models.TableModelTests.test_a_model_with_a_constant_feature_of_an_earlier_release_is_named"),
    ("revert: scores per event, the effect of 95% at every level", COMPARE, "half + _t_quantile(0.80, dof) * error", "(_t_quantile(0.975, dof) + _t_quantile(0.80, dof)) * error", EVENTS),
    ("scores per event, 70% probability instead of 80%", COMPARE, "half + _t_quantile(0.80, dof) * error", "half + _t_quantile(0.70, dof) * error", EVENTS),
    ("revert: best of n of equal arms", COMPARE, "mean_difference = low = high = best_difference = 0.0", "mean_difference = low = high = 0.0", EQUAL),
    ("a range that underflows varies", READER, "np.abs(high)), 1e-150)", "np.abs(high)), 0)", f"{CONSTANT} {SET_MODEL}"),
    ("integers are compared as floats", READER, 'if values.dtype.kind in "biu":', "if False:", CONSTANT),
    ("no warning for a stored rounding error", SETS, "    if len(rounding):", "    if False:", SET_MODEL),
    ("revert: the effect of 95% at every level", COMPARE, "if level == 0.95 or effect == 0:", "if True:", EFFECT),
    ("the normal distribution for few seeds", COMPARE, "    if n < SMALL_SAMPLE:\n        critical, df = -", "    if n < 0:\n        critical, df = -", EFFECT),
    ("Student's interval from 10 seeds on", COMPARE, "critical, df = -statistics.NormalDist().inv_cdf(tail) * math.sqrt((n - 1) / n)", "critical, df = -student_t_quantile(tail, n - 1)", EFFECT),
    ("the default level without the table", COMPARE, "if level == 0.95 or effect == 0:\n        return effect", "if effect == 0:\n        return effect\n    effect *= 1.001", EFFECT),
    ("70% probability instead of 80%", COMPARE, "(middle, critical, df) < 0.8", "(middle, critical, df) < 0.7", EFFECT),
    ("revert: the text says 5% at every level", COMPARE, 'size = f"{100 * (1 - result[\'level\']):g}"', 'size = "5"', LEVEL_TEXT),
    ("revert: a sum in another order is a better model", COMPARE, "if max(abs(low), abs(high)) <= ROUNDING *", "if max(abs(low), abs(high)) < 0 *", EQUAL),
    ("a real difference counts as rounding", COMPARE, "ROUNDING = 1e-12", "ROUNDING = 1e-6", EQUAL),
    ("the standard deviation decides", READER, "return high - low > np.maximum(1e-14 * np.maximum(np.abs(low), np.abs(high)), 1e-150)", "return values.std(axis=0) > 0", CONSTANT),
    ("a variation of one part in a million is none", READER, "np.maximum(1e-14 *", "np.maximum(1e-6 *", CONSTANT),
    ("revert: set models", SETS, '_sibling("table_reader").varying(allp)', "std > 0", SET_MODEL),
    ("revert: protected column", TRAINER, "if not varying(protected[tr]):", "if not width > 0:", "test_train_classifier_tasks.RefusalTests.test_a_constant_protected_column_is_refused_whatever_its_last_digit"),
    ("revert: pulses", PULSES, "if not varying(x.ravel()):", "if not scale > 0:", "test_waveform_regressor.RefusalTests.test_constant_waveforms_are_refused_whatever_their_last_digit"),
    ("revert: network of the unfolding", UNFOLD, "spread[~table_reader.varying(X)] = 1.0", "spread[~(spread > 0)] = 1.0", "test_omnifold_train.BackendTests.test_a_constant_feature_is_not_scaled"),
    ("revert: scale of a condition", INPUTS, "np.where(table_reader.varying(both), ", "np.where(both.std(axis=0) > 0, ", "test_correct_inputs.ChainTests.test_a_constant_condition_has_one_scale_whatever_its_last_digit"),
    ("revert: correlation of constants", SYSTEMATICS, "bool(table_reader.varying(a) and table_reader.varying(b))", "a.std() > 0 and b.std() > 0", "test_score_systematics.ConstantScores"),
    ("revert: rounding counts as a change", CALIBRATION, "        after = before\n", "        pass\n", "test_calibration.RoundingIsNoChange"),
    ("a real change counts as rounding", CALIBRATION, "<= 1e-6 * np.maximum(np.abs(before), 1.0)", "<= 1.0 * np.maximum(np.abs(before), 1.0)", "test_calibration.RoundingIsNoChange"),
]


def run(root: Path, tests: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", "-m", "unittest", *(f"tests.skills.hep_ml.{t}" for t in tests.split())], cwd=root, capture_output=True, text=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    parser.add_argument("--part", default="1/1")
    args = parser.parse_args()
    k, n = map(int, args.part.split("/"))
    missed = 0
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "plugin"
        shutil.copytree(args.root, root, ignore=shutil.ignore_patterns("docs", "release-manifests", "__pycache__"))
        for name, file, text, broken, tests in VARIANTS[k - 1::n]:
            source = (root / file).read_text()
            if source.count(text) != 1:
                print(json.dumps({"variant": name, "problem": f"the text stands {source.count(text)} times in {file}"}), flush=True)
                missed += 1
                continue
            sound = run(root, tests)
            (root / file).write_text(source.replace(text, broken))
            done = run(root, tests)
            (root / file).write_text(source)
            failed = sorted(set(re.findall(r"^(?:FAIL|ERROR): (\w+)", done.stderr, re.M)))
            by_assertion = "AssertionError" in done.stderr
            good = sound.returncode == 0 and "skipped" not in sound.stderr and done.returncode != 0 and by_assertion
            missed += not good
            print(json.dumps({"variant": name, "file": file, "unchanged_passes": sound.returncode == 0, "noticed": good, "by": failed}), flush=True)
    return int(missed > 0)


if __name__ == "__main__":
    sys.exit(main())
