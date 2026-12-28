"""Every broken variant of the card must fail the test that targets it. Run from the plugin folder; works on a copy.

python3 broken_variants.py --out FOLDER [--share K/N]"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

LOOP, EVENTS, SETS, TRAINER = "training_loop.py", "training_data.py", "set_classifier.py", "train_classifier.py"
TASKS, TABLES = "tests.skills.hep_ml.test_train_classifier_tasks.", "tests.skills.hep_ml.test_training_data_columnar."
VARIANTS = {
    "resume without the loader generator": (
        LOOP, 'state["generator"].set_state(record["generator"].cpu())', "pass", TASKS + "ResumeTests.test_table_model_with_dropout"),
    "resume without the random states": (
        LOOP, '    _restore_random_states(record["random_states"])\n', "", TASKS + "ResumeTests.test_table_model_with_dropout"),
    "resume without the optimizer": (
        LOOP, '    state["optimizer"].load_state_dict(checkpoint["optimizer_state_dict"])\n', "",
        TASKS + "ResumeTests.test_table_model_with_dropout"),
    "resume without the scheduler": (
        LOOP, '    state["scheduler"].load_state_dict(checkpoint["scheduler_state_dict"])\n', "",
        TASKS + "ResumeTests.test_table_model_with_dropout"),
    "resume without the patience counter": (
        LOOP, 'epochs_without_improvement=record["epochs_without_improvement"]', "epochs_without_improvement=0",
        TASKS + "ResumeTests.test_early_stopping_and_its_counter"),
    "DisCo on all events": (
        LOOP, "background = targets == 0", "background = targets >= 0",
        TASKS + "PhysicsOptionTests.test_penalty_against_the_numpy_reference"),
    "DisCo left out of the selection": (
        TRAINER, 'value += strength * parts["val_distance_correlation_sq"]', "pass",
        TASKS + "PhysicsOptionTests.test_decorrelation"),
    "quantile loss with the sign exchanged": (
        LOOP, "torch.maximum(quantile * u, (quantile - 1.0) * u)", "torch.maximum(-quantile * u, (1.0 - quantile) * u)",
        TASKS + "RegressionTests.test_losses_against_their_formulas"),
    "fill value from all rows": (
        TRAINER, "fit_missing_values(x[tr], missing, features)", "fit_missing_values(x, missing, features)",
        TASKS + "PhysicsOptionTests.test_missing_values_recover_the_filled_sample"),
    "domain from the stored sentinel": (
        TRAINER, "seen = x_filled  #", "seen = x  #", TASKS + "PhysicsOptionTests.test_missing_values_recover_the_filled_sample"),
    "domain of a set model from the stored sentinel": (
        TRAINER, "particle_names, x_filled, features)", "particle_names, x, features)",
        TASKS + "PhysicsOptionTests.test_missing_event_feature_of_a_set_model"),
    "indicators standardized": (
        EVENTS, "np.concatenate([x, indicators], axis=1)",
        "np.concatenate([x, (indicators - indicators.mean(axis=0)) / indicators.std(axis=0)], axis=1)",
        TABLES + "PreprocessingTests.test_missing_values_on_a_hand_made_table"),
    "parameter drawn uniformly over the grid": (
        EVENTS, "p=net / net.sum()", "p=None", TABLES + "PreprocessingTests.test_background_parameters_follow_the_net_signal_weight"),
    "mask cast with bool": (
        EVENTS, 'if mask.dtype.kind in "iu" and np.isin(mask, (0, 1)).all():', 'if mask.dtype.kind in "iuf":',
        TABLES + "ParticleColumnTests.test_masks_of_zeros_and_ones"),
    "event features ignored": (
        SETS, "event.to(pooled.dtype)]", "0 * event.to(pooled.dtype)]",
        TASKS + "SetModelTests.test_scores_do_not_depend_on_order_or_padding"),
    "attention sees the padding": (
        SETS, "mask[:, None, None, :])", "torch.ones_like(mask)[:, None, None, :])",
        TASKS + "SetModelTests.test_scores_do_not_depend_on_order_or_padding"),
    "in-memory batches without shuffling": (
        LOOP, "order = torch.tensor(list(self.row_order))",
        "order = torch.arange(len(self.columns[0]))", TASKS + "BatchTests.test_memory_batches_equal_those_of_the_dataloader"),
    "order that depends on the workers": (
        LOOP, "sampler=row_order, num_workers", "shuffle=True, num_workers",
        TASKS + "BatchTests.test_memory_batches_equal_those_of_the_dataloader"),
    "regression report with |w|": (
        LOOP, "truth[used], w[used]", "truth[used], np.abs(w[used])",
        TASKS + "SignedReportTests.test_signed_weights_of_a_known_distribution"),
    "first crossing only": (
        LOOP, "0.5 * (points[np.argmax(above)] + points[last])", "points[np.argmax(above)]",
        TASKS + "SignedReportTests.test_quantiles_by_hand"),
    "closure sample left out of the check": (
        TRAINER, '**({"--closure-data": closure["x"]} if closure else {})', "",
        TASKS + "RefusalTests.test_closure_sample_is_checked_before_the_training"),
    "abbreviations without their short forms": (
        TRAINER, '"--r", "--re", "--res", ', "", TASKS + "RefusalTests.test_earlier_abbreviations_still_work"),
    "summary of an earlier run kept": (
        TRAINER, "(output_dir / name).unlink(missing_ok=True)", "pass",
        TASKS + "RefusalTests.test_a_broken_off_training_leaves_no_old_summary"),
    "penalty in a batch with few background events": (
        LOOP, "background.sum() < max(min_events, 2)", "background.sum() < 2",
        TASKS + "PhysicsOptionTests.test_penalty_against_the_numpy_reference"),
    "net weight per class for one target": (
        LOOP, "if (settings.n_classes or 0) > 1", "if settings.n_classes", TASKS + "BatchTests.test_extra_columns_with_every_kind_of_target"),
}


def outcome(plugin: Path, case: str) -> tuple[bool, str]:
    done = subprocess.run([sys.executable, "-B", "-m", "unittest", case], cwd=plugin, capture_output=True, text=True,
                          env={**os.environ, "OMP_NUM_THREADS": "1"})
    return done.returncode == 0, done.stderr.strip().splitlines()[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--share", default="1/1")
    options = parser.parse_args()
    part, parts = map(int, options.share.split("/"))
    plugin = Path(__file__).resolve().parents[6]
    rows = []
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "plugin"
        shutil.copytree(plugin, copy, ignore=shutil.ignore_patterns("docs", "release-manifests", "examples", "__pycache__"))
        for name, (file, before, after, case) in list(VARIANTS.items())[part - 1::parts]:
            path = copy / "skills" / "hep-ml" / "assets" / file
            right = path.read_text()
            assert right.count(before) == 1, (name, right.count(before))
            passes, _ = outcome(copy, case)
            path.write_text(right.replace(before, after))
            survives, line = outcome(copy, case)
            path.write_text(right)
            rows.append({"variant": name, "test": case.split("hep_ml.")[1], "unchanged_code_passes": passes, "caught": not survives,
                         "last_line": line})
            print(rows[-1], flush=True)
    Path(options.out, f"broken_variants.{part}.json").write_text(json.dumps(rows, indent=1))
    return 0 if all(r["unchanged_code_passes"] and r["caught"] for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
