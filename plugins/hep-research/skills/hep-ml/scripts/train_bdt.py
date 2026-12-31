#!/usr/bin/env python3
"""Cross-trained BDT for an analysis: k folds by event number, xgboost (primary) or scikit-learn (fallback) (ML3), for
a classifier or a regression.

Purpose: the executable path for a boosted-decision-tree classifier in a physics analysis, with the choices that bias
results made explicit: every event is scored only by a model whose fit never used it, hyperparameters are chosen on
validation events of the training folds and reported on the test folds, negative event weights are handled by a
declared policy, and the run summary is the input of write_ml_artifact.py. See
<plugin root>/skills/hep-ml/references/multivariate-analysis-bdt-nn.md, "XGBoost in an analysis".

Method:
  folds    each event goes to fold (event number mod K) when the event key is one integer column, else to
           sha256(key) mod K for a composite key such as (run, event); rows that share a key share a fold. Integers are
           used exactly, also above 2^53. Each key column has one form, integer or text, before it is hashed: 1, 1.0
           and "1.0" are one key, "007" stays text (folds.key_forms). The fold
           manifest (fold0..foldK-1, groups) is checked with check_split_integrity.py before training. With "fold_manifest" the
           folds and the validation parts follow the groups of a manifest of make_grouped_splits.py --folds K; every validation part
           holds at least two whole groups, drawn within each class when every group has one class. The run writes
           fold_manifest.json into --out-dir, so a manifest of yours at that place is refused. Whenever folds follow groups,
           choose an "id" that names the event in every file (run and event number as text, not a row number): apply_bdt.py
           recognizes training events by it, and can otherwise compare the names of the groups only.
  training for test fold k the model trains on the other folds; a validation part of those folds (sha256 of the key,
           fraction validation_fraction) drives early stopping, never the test fold.
           With no fold's validation part holding both classes the run is refused before training (exit 2).
  selection every grid point of "hyperparameters" is trained for every fold; the point with the best mean objective
           on the validation parts of all folds is kept (so the other folds' validation parts, which include test-fold
           k's events, inform the choice for fold k; not nested cross-validation): weighted AUC ("auc") or the Asimov
           significance Z_A = sqrt(2((s+b) ln(1+s/b) - s)) maximized over the score cut ("asimov", s and b =
           physical-weight sums above the cut times asimov_scale). Test-fold metrics are reported once, for that point.
           Only distinct scores are cuts, so the row order of the file does not matter. asimov_best_cut gives the cut
           on the out-of-fold scores with s, b and the background's n_eff above it; the run warns when n_eff < 10.
           The selection sees one validation part at a time, about validation_fraction * (K-1)/K of the sample (16% for 0.2 and 5
           folds), with the same asimov_scale: mean_objective is the significance at that smaller luminosity, and the points are
           ranked there, while asimov_z_best_cut has the yields of the whole sample. The two numbers are not comparable, and
           where the best cut depends strongly on the luminosity the ranking can be another one than at the full yields.
           asimov_min_background_neff leaves out cuts below that n_eff, in the selection and in the report.
  weights  --negative-weights has no default: reject (exit 3 when a negative weight is present; XGBoost refuses
           negative weights since 1.3.0), abs-train-signed-eval (train on |w|, evaluate with signed w) or drop (drop
           negative-weight events from training; evaluation keeps every event with its signed weight) or resample (cell_resample of
           assets/hep_metrics.py on the signed weights, within each class, separately in the training and in the validation part
           of each fold; needs "resample_scale"; evaluation keeps the signed weights; incomplete when a negative weight is left).
           A regression is selected and evaluated with the signed weights too; a warning gives the mean bias with |w| as well
           when it differs by more than 3 standard deviations. Training and
           physical weights are recorded separately, with the fraction and sum of negative weights. The policies abs-train-signed-eval
           and drop distort the training density (|w|, or the positive-weight events only, instead of the signed
           weights): with negative weights present the output warns, and the effect must be shown against a
           signed-weight or resampled training (references/ml-analysis-weights.md, "Negative weights", options 3-4).
           class_balancing "equal-sum" (classification) multiplies the training weights of each class, fold by fold, so
           that both classes have the same sum; it needs a positive sum in each class. It changes the prior, by a
           slightly different factor in each fold (class_factors_per_fold): use calibration.py on the out-of-fold scores
           before reading them as probabilities. Evaluation keeps the physical weights.
           training_weight_scale "mean-one" (default) then divides the training weights of each fold by their mean |w|
           (recorded per fold) and rounds them to float32, so that a constant factor on all weights changes nothing.
           Both backends compare weight sums with absolute limits: min_child_weight and reg_lambda (xgboost) and
           reg_lambda (sklearn) refer to these normalized weights, while min_child_weight of the sklearn backend is
           min_samples_leaf, a number of rows. An integer weight equals that many copies of the event only with "none".
           The run warns when the lighter class of a fold keeps too little weight to be split off, and fails when a
           selected fold model has no split at all.
  checks   overtraining: the weighted Kolmogorov distance between the training and test score distributions per
           class and the effective entries n_eff = (sum w)^2 / sum w^2; a distance, never a p-value. Working points: score
           cuts at the target signal efficiencies, from the out-of-fold scores with physical weights (simulation), with the
           efficiency reached, the uncertainty of each efficiency for a given and for a chosen cut, raw and effective entries,
           and the mark statistics-limited below 10 effective entries; with working_point_bins also per bin of a column.
  importance (xgboost) gain, cover and TreeSHAP: the mean |pred_contribs| of the test-fold events, without weights. With more than
           "importance_events" events it is estimated from a random subsample of that many (tree_shap_events), and
           tree_shap_standard_error is the error of this draw against the value for all events. It covers nothing else: not
           another training, nor the statistics of the simulated sample. It is null for a feature whose value rests on fewer
           than 25 drawn events (tree_shap_carriers), for example a flag that is rarely set: use "all" for it. A few far values that the draw misses are not noticed. When a conclusion rests on the order of features whose
           values differ by less than about two errors, set "importance_events": "all"; it takes time in proportion.
           Models, scores, selection and metrics do not depend on it.
  regression  "task": "regression" fits the numeric "label" column (for example an energy calibration) with squared
           error; "objective" must be "rmse" (the hyperparameter point with the lowest weighted validation RMSE is kept).
           The selection and all metrics use the signed weights (releases up to 0.101.0: |weight|). With negative weights a number can be
           undefined and is then null, with a warning: every metric when the weights have no positive sum, an RMSE when the mean square is
           negative, a response or resolution in a bin with too few effective events. A quantile is the middle between the first and
           the last crossing of the cumulative weight, as in train_classifier.py. mean_bias_signed_weights repeats mean_bias.
           A hyperparameter point with an undefined validation RMSE is not chosen; when no point has one, only a run with one point works.
           A warning says when the choice is noisy (fewer than 100 effective validation events, (sum w)^2 / sum w^2, added over the folds). The Kolmogorov distance of the residuals uses |weight|.
           A warning gives the mean bias with |weight| when it differs by more than 3 standard deviations; with about 10 or fewer
           events of negative weight it can miss any difference, because the error holds the fluctuation of their number.
           The test folds give the RMSE, the mean bias and the ml-artifact regression checks: response (median of
           prediction / target) and resolution (half the central 68% width of that ratio) in bins of the true and of the
           predicted value, the outlier fraction (|ratio - median| beyond 5 resolutions), and closure on another truth
           spectrum, which needs a second sample and is recorded as not run. No working points.
  sculpting with "mass_column" (classification): the Jensen-Shannon distance (base 2, in [0, 1]) between the background
           mass shapes that pass and fail each working-point cut (or the median score cut without working points), on
           "mass_bins" quantile bins of the background mass, with |physical weights|; 0 means no sculpting.
  records  for apply_bdt.py the run summary has rounds_per_fold, missing_rates, id_column (what the ids are: a column, or row
           numbers), training_sample_kind as declared (null when not), and domain models: for each frequent pattern of missing
           features one model of check_surrogate_domain.py (domain_model_<n>.json), fitted without weights on a seeded subsample
           of at most domain_events rows. It describes the training sample as a whole, not the training part of one fold. The 1%
           thresholds come from held-out rows; a pattern with fewer than 400 rows has none and gets no model
           (domain_not_modelled). flagged_fraction gives the expected fraction of flagged events of the same population and its
           95% limit, including 3 / (rows + 1) for each feature that is constant in training. After a
           small training sample the check is weaker: with 600 rows it flagged 0.38% of the usual events, not 1%, and 53.8% of the
           events of a changed sample, where a check at 1.04% found 57.1%. Relations between features that hold to within the rounding
           of float32 are checked to that precision only. When features have an exact relation, such as c = a + b, store new
           events with at least 9 digits or as float32 or float64: with 6 digits 42 to 75% of good events were flagged.
  labels   --status and every --label go into the run summary ("status"); calibration.py, apply_bdt.py and write_ml_artifact.py carry
           them on. Without either the summary has none, and write_ml_artifact.py then asks for one. A --status that is not among the
           labels given with --label gives a warning; both are kept. observed together with synthetic or asimov is refused before the
           training (exit 2), because no artifact can carry both.
  models   xgboost models are saved with save_model as JSON or UBJSON (model_fold<k>.json|ubj); model_hash is the
           sha256 of those files. scikit-learn has no pickle-free format: its models are not saved, and model_hash is
           the sha256 of the tree node arrays. No pickle is written or read.
Input:
  --data FILE    CSV (header row), .npz (one array per column; loaded without pickle), .parquet (pyarrow) or .root
                 (uproot; config "tree"). A .parquet folder of parts is one table, in the order of pyarrow, with its hive
                 partitions as columns; a part with rows that lacks a needed column is refused. A leaf of a split ROOT branch is
                 "branch/leaf", or "leaf" when no other one has that name. Needed ROOT branches with different
                 numbers of entries below that of the tree are refused; when all of them have equally few, the rows that exist are used, with a
                 warning that gives both numbers. Entries beyond those of the tree are never read.
                 Only the needed columns are read and checked. NaN and a null in a feature count as missing, and so does the
                 number declared in "missing_values", also as stored in single precision (-999.1 is -999.0999755859375 in a float32
                 column); with such a number declared, its short form -999.1 as well. An integer above 2^24 then also matches its
                 neighbor in single precision (16777217 and 16777216). apply_bdt.py follows the same rule. Refused: a null in
                 the id, label, key, weight or mass; an empty or NaN label; a needed name that the table has twice; a CSV row whose number of cells is
                 not that of the header (empty cells after the last column may be there, the same number in every row) or
                 with an open quote. The xgboost backend refuses features that are infinite in single precision
  --config JSON  {"features": [...], "label": COL, "signal_label": 1 (or a text), "weight": COL, "event_number": COL or [COLS],
                  "folds": K, "backend": "xgboost"|"sklearn", "hyperparameters": {"max_depth": [...],
                  "learning_rate": [...], "n_estimators": [...]}, "objective": "auc"|"asimov",
                  optional: "id" (row id column; default the row index), "missing_values": {feature: sentinel},
                  "mass_column", "seed" (0), "n_threads" (1), "early_stopping_rounds" (0 = off),
                  "validation_fraction" (0.2), "working_point_efficiencies" ([]),
                  "working_point_bins" ({"column": COL, "edges": [...]}; needs working_point_efficiencies; a cut per bin,
                  low <= value < high), "tree_method" (xgboost, "hist"),
                  "model_format" ("json"|"ubj"), "asimov_scale" (1.0), "units" ({feature: unit}), "tree" (ROOT),
                  "class_balancing" ("none"|"equal-sum"), "training_weight_scale" ("mean-one"|"none"),
                  "asimov_min_background_neff" (not set), "importance_events" (20000; at least 1000, or "all"),
                  "device" (xgboost: "cpu"|"cuda"|"cuda:<n>"; the run ends when XGBoost finds no such GPU),
                  "resample_scale" ({feature: number} for every feature, or "std"; required with resample),
                  "resample_missing" ({feature: {"fill": number, "indicator_distance": number}}),
                  "fold_manifest" (path; needs "id"; copy it out of --out-dir first), "fold_group_columns" (list; not needed when
                  the manifest has the record "assignment"),
                  "training_sample_kind" ("simulation"|"data"|"mixed"; default: not declared), "domain_events" (10000; 0 for
                  no domain models, otherwise at least 400), "domain_max_patterns" (20)}
signal_label: a label is signal when its text is the same, or when both are numbers of one value (1, 1.0, "1.0" and "01"); every other label
is background, and an empty one is refused. A warning names the texts when the signal is written in more than one way, and background
labels that differ from signal_label only by upper and lower case.
Output (--out-dir): fold_manifest.json, split_report.json, scores.csv (id, fold, label, weight, score), the models, domain_model_<n>.json,
run_summary.json (accepted by write_ml_artifact.py); JSON on stdout with "status", "status_label", "inputs",
"defaults_used", metrics, working points and "working_point_definition" (with bins also "working_points_per_bin", in the summary
too), overtraining, "domain_check", importance, weights and "warnings" (the negative-weight
policy's training density, when negative weights are present; a feature that no event of one class has; a
number that equals a sentinel only in single precision; a class with too little training weight;
an Asimov cut with few background events). A run without a result removes the files that it added, except a split report
with its manifest; files of an earlier run in the folder stay, but some may have been replaced. Refused at
the start: --data, --config or fold_manifest that is itself one of these files, a link in the folder under one of their names,
and an --out-dir inside a folder of Parquet parts.
Validity: binary classification; deterministic for a fixed seed and thread count on one machine and library version. A GPU
gives other models than the CPU; no GPU run of this tool has been tested.
Exit codes: 0 ok; 1 failed (a selected fold model has no split; no run_summary.json is left); 2 bad input (missing
column, bad config, missing --negative-weights, a fold or all validation parts too small, a training that the backend
refuses, physical weights of a class that sum to 0 in the sample or in a fold, a fold_manifest that is leaky, incomplete or
does not fit the table, an input that the run would write over); 3 incomplete (no GPU for "device"; negative weights under
reject or left after resample) or a missing dependency (numpy, scipy, xgboost or scikit-learn, pyarrow, uproot: the output
gives the pip command).
Run: python3 <plugin root>/skills/hep-ml/scripts/train_bdt.py --data events.csv --config bdt.json \
       --negative-weights abs-train-signed-eval --out-dir bdt_run
"""
from __future__ import annotations
if __name__ == "__main__":  # hep-research interpreter guard (tests/tools/test_python_compat.py)
    import sys as _sys
    from pathlib import Path as _Path
    _sys.dont_write_bytecode = True
    _root = str(_Path(__file__).resolve().parents[3])
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    try:
        from core.interpreter_guard import guard as _guard
    except ImportError:  # copied outside the plugin
        pass
    else:
        _guard()

import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # importing siblings and plugin packages leaves no __pycache__ (F-10)
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "assets"))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[2]))  # the plugin root
import bdt_backends  # noqa: E402  the parts of this tool; how they work together: bdt_inputs.py
import bdt_evaluation  # noqa: E402
import bdt_folds  # noqa: E402
import bdt_inputs  # noqa: E402
import bdt_records  # noqa: E402
import bdt_weights  # noqa: E402
import hand_over  # noqa: E402
from bdt_evaluation import asimov_warnings, asimov_z, best_asimov, best_asimov_cut  # noqa: E402, F401  used by importers
from bdt_folds import event_keys, is_validation, key_column  # noqa: E402, F401
from bdt_inputs import InputError, Stop  # noqa: E402
from bdt_weights import mean_one_weights, negative_weight_warning  # noqa: E402, F401
from core.status import add_status_argument, exit_code  # noqa: E402

MODULES = (bdt_inputs, bdt_folds, bdt_weights, bdt_backends, bdt_evaluation, bdt_records)  # order of checks and columns


class JsonArgumentParser(argparse.ArgumentParser):
    """argparse that also prints the reason as JSON on stdout: exit 2 = invalid input."""

    def error(self, message):
        print(json.dumps({"status": "rejected", "error": message}, indent=1))
        self.print_usage(sys.stderr)
        self.exit(2, f"{self.prog}: error: {message}\n")


OUTPUT_FILES = (*bdt_records.RESULT_FILES, "fold_manifest.json", "split_report.json", "run_summary.json")


def run(args) -> tuple[str, dict]:
    with bdt_inputs.removes_new_files(args.out_dir, OUTPUT_FILES):
        return train(args)


def train(args) -> tuple[str, dict]:
    state = bdt_inputs.read_configuration(args, MODULES)
    bdt_inputs.keep_inputs(args, state["cfg"])
    bdt_backends.open_backend(args, state)
    bdt_inputs.read_events(args, state)
    bdt_weights.apply_policy(args, state)
    bdt_folds.assign_folds(args, state)
    bdt_backends.check_features(args, state)
    bdt_records.open_output(args, state)
    bdt_folds.check_folds(args, state)
    bdt_weights.weigh_folds(args, state)
    bdt_backends.train_and_select(args, state)
    bdt_backends.score_events(args, state)
    bdt_records.write_scores(args, state)
    bdt_evaluation.evaluate(args, state)
    bdt_backends.add_importance(args, state)
    bdt_backends.record_environment(args, state)
    bdt_records.save_models(args, state)
    bdt_records.write_summary(args, state)
    return "ok", {**bdt_records.run_result(args, state), "defaults_used_config": state["defaults_used"]}


def main(argv=None) -> int:
    ap = JsonArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", required=True, help="events: CSV, .npz, .parquet (pyarrow) or .root (uproot)")
    ap.add_argument("--config", required=True, help="JSON configuration (see the docstring)")
    ap.add_argument("--negative-weights", required=True, choices=tuple(bdt_weights.POLICIES),
                    help=f"no default: {bdt_weights.policy_names()}")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--label", action="append", help="further artifact status label for the run summary (repeatable)")
    add_status_argument(ap, help_text="status label of the events, echoed as status_label (default unvalidated); when given, also in the "
                        "run summary, from which the later tools take it")
    args = hand_over.parse_with_label(ap, argv)
    given = {tok.split("=")[0] for tok in (sys.argv[1:] if argv is None else argv) if tok.startswith("--")}
    inputs = {k: v for k, v in vars(args).items() if k not in ("status", "named_status")}
    head = {"status_label": args.status, "inputs": inputs}
    try:
        if conflict := hand_over.label_conflict([*(args.label or []), args.named_status]):
            raise InputError(f"--label and --status: {conflict}")
        status, out = run(args)
        defaults = (["status"] if "--status" not in given else []) + out.pop("defaults_used_config")
        print(json.dumps({"status": status, **head, "defaults_used": defaults, **out}, indent=1, allow_nan=False))
        return exit_code(status)
    except InputError as exc:
        print(json.dumps({"status": "rejected", **head, "error": str(exc)}, indent=1))
        return exit_code("rejected")
    except Stop as stop:
        print(json.dumps({"status": stop.status, **head, **stop.fields}, indent=1))
        return exit_code(stop.status)


if __name__ == "__main__":
    sys.exit(main())
